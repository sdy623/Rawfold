"""Desktop regressions. Optionally set RAWFOLD_TEST_HEIC to a real .RAWARC.HEIC."""
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QSettings
from PySide6.QtGui import QFont,QRawFont
from PySide6.QtTest import QTest
from lab import batch,raw_record as record,studio,studio_heic,studio_ui


def box(tag,data):
    return struct.pack('>I4s',len(data)+8,tag)+data


def movie(track=b'CRAW'):
    sample=box(track,bytes(78)+b'\0\4\0\0'+box(b'HEVC',bytes(4)))
    table=box(b'stsd',bytes(7)+b'\1'+sample)
    for tag in (b'stbl',b'minf',b'mdia',b'trak',b'moov'):
        table=box(tag,table)
    return box(b'ftyp',b'crx '+bytes(4))+table


def fake_prefix(width=6000,height=4000):
    return (box(b'ftyp',b'heix'+bytes(4)+b'mif1heix')+box(b'meta',bytes(4))+
            box(b'mdat',struct.pack('>IHH',0,width,height))+bytes(4)+b'free')


def packet(prefix,codec):
    name=b'test.CR3'
    trailer=record.FIXED.pack(3,1024,len(prefix),128,len(name),0,0,0,0,bytes(32),
                              b'RARC\1\r\n\x1a',bytes(32))
    return prefix+struct.pack('<I',codec)+bytes(32)+name+trailer


class Desktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=studio.QApplication.instance() or studio.QApplication([])

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_structural_naming(self):
        for i,(data,heic) in enumerate(((movie(),True),(movie()[:-1],False),
                (movie(b'fake'),False),(box(b'mdat',movie()),False),
                (movie().replace(b'HEVC',b'JPEG'),False))):
            raw=self.root/f'{i}.cr3'
            raw.write_bytes(data)
            self.assertEqual(record.target_name(raw,'pack-refine'),
                             raw.name+('.RAWARC.HEIC' if heic else '.RAWARC.JPG'))
        arc=self.root/'test.CR3.rawarc.HeIc'
        arc.write_bytes(packet(fake_prefix(),7))
        self.assertTrue(record.is_archive(arc))
        self.assertFalse(record.is_archive(self.root/'plain.HEIC'))
        self.assertEqual(record.target_name(arc,'unpack'),'test.restored.CR3')
        self.assertEqual(record.target_name(arc,'preview'),'test.CR3.preview.HEIC')
        studio.check_preview_type(arc,arc)
        with self.assertRaises(ValueError):studio.check_preview_type(arc,arc.with_suffix('.JPG'))

    def test_zh_font_coverage(self):
        font=QRawFont((studio.HERE/'RawfoldSans.ttf').read_bytes(),14,QFont.PreferNoHinting)
        self.assertTrue(font.isValid())
        missing={c for key in studio.i18n.EN for c in key if ord(c)>127 and not font.supportsCharacter(ord(c))}
        self.assertFalse(missing)

    def test_prefix_limits_and_codec_labels(self):
        arc=self.root/'test.CR3.RAWARC.HEIC'
        prefix=fake_prefix()
        arc.write_bytes(packet(prefix,7))
        with patch.object(studio_ui,'decode_heic') as decode:
            studio_ui.image_data(arc,None)
            decode.assert_called_once_with(prefix,None)
        for data in (fake_prefix(8200,8200),prefix[:-1],prefix+bytes(32)):
            with self.assertRaises(ValueError):studio_heic.decode_heic(data,None)
        jpg=self.root/'test.CR3.RAWARC.JPG'
        for code,label in ((10,'CR3-JPEG-wavelet'),(11,'CR3-JPEG-phase'),(24,'CR3-JPEG-NN')):
            jpg.write_bytes(packet(b'\xff\xd8\xff\xd9',code))
            self.assertEqual(record.read_record(jpg)['codec'],label)
            self.assertIn(label,studio.feedback.CODECS)

    def window(self,path):
        settings=QSettings(str(self.root/'test.ini'),QSettings.IniFormat)
        with patch.object(studio,'QSettings',return_value=settings):
            window=studio.Studio()
        self.addCleanup(window.close)
        window.show()
        if record.is_archive(path):window.change('verify')
        window.add([path])
        window.show_files()
        window.switch_view(1)
        window.show_photo()
        return window

    def wait(self,ready):
        end=time.monotonic()+120
        while not ready():
            self.assertLess(time.monotonic(),end)
            QTest.qWait(25)

    def test_missing_decoder_does_not_skip_original(self):
        raw=self.root/'test.CR3'
        raw.write_bytes(movie())
        with patch.object(batch,'image_data',side_effect=studio.HeicUnavailable):
            w=self.window(raw)
            self.wait(lambda:w.heicPath==raw and 0 in w.cache and not w.waitingCheck)
            self.assertIn('HEVC',w.image.text())
            self.assertTrue(w.zoom.isHidden())
            self.assertFalse(w.badPreview)
            self.assertFalse(w.problems)

    @unittest.skipUnless(os.environ.get('RAWFOLD_TEST_HEIC'),'requires Windows HEIF + HEVC and a real archive')
    def test_real_archive(self):
        arc=Path(os.environ['RAWFOLD_TEST_HEIC']).resolve()
        self.assertTrue(record.is_archive(arc))
        w=self.window(arc)
        self.wait(lambda:w.heicPath==arc)
        self.assertTrue(w.zoom.isVisible(),w.image.text())
        frame=w.load_full()
        self.assertIn(frame.size().toTuple(),((6000,4000),(8192,5464)))
        self.assertFalse(w.image.pixmap().isNull())
        self.assertTrue(w.shot.camera)
        print(arc.name,w.dims,w.shot.camera)


if __name__=='__main__':
    unittest.main()
