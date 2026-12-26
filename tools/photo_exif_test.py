"""Offline EXIF preview regressions. These synthetic headers are not valid archives."""
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab import photo_exif as photo
from lab.raw_record import FIXED


def tiff(order, *tags):
    # Layout an IFD, including both inline values and offset values.
    head = b'II' if order == '<' else b'MM'
    head += struct.pack(order + 'HIH', 42, 8, len(tags))
    start = 14 + 12 * len(tags)
    extra = b''
    for key, kind, count, value in tags:
        if len(value) > 4:
            value, extra = struct.pack(order + 'I', start + len(extra)), extra + value
        head += struct.pack(order + 'HHI4s', key, kind, count, value)
    return head + bytes(4) + extra


def nikon():
    spec = struct.pack('>8I', 350, 10, 350, 10, 18, 10, 18, 10)
    note = b'Nikon\0\x02\x11\0\0' + tiff('>', (0x84, 5, 4, spec), (0x25, 7, 14, b'<' + bytes(13)))
    return tiff('<', (272, 2, 11, b'NIKON D750\0'), (0x927C, 7, len(note), note),
                (37386, 5, 1, struct.pack('<II', 350, 10)),
                (33437, 5, 1, struct.pack('<II', 18, 10)),
                (33434, 5, 1, struct.pack('<II', 10, 300)))


def wrapped(kind, header):
    jpeg = b'\xff\xd8\xff\xd9'
    name = b'test.NEF'
    body = header if kind == 2 else zlib.compress(header)
    if kind == 3:
        body = struct.pack('<8I', 20, len(header) + 4, 1, 2, 2, 0, len(body), 0) + body + b'x'
    record = FIXED.pack(kind, len(header) + 4 + int(kind == 3), 4, len(header), len(name), 0, 1, 1, 1,
                        bytes(32), b'RARC\x01\r\n\x1a', bytes(32))
    return jpeg + body + name + record


class PreviewExif(unittest.TestCase):
    def test_archive_no_app1_no_neighbour(self):
        expected = photo.Shot('NIKON D750', '35 mm f/1.8', '35 mm', 'f/1.8', '1/30 s', '100')
        with tempfile.TemporaryDirectory() as tmp:
            for kind in (1, 2, 3):
                arc = Path(tmp) / f'{kind}.RAWARC.JPG'
                arc.write_bytes(wrapped(kind, nikon()))
                with patch.object(zlib, 'decompressobj', side_effect=AssertionError('thumbnail inflated')):
                    self.assertEqual(photo.shooting_info(arc, quick=True), photo.Shot())
                self.assertEqual(photo.shooting_info(arc), expected)
                self.assertEqual(arc.read_bytes(), wrapped(kind, nikon()))
            self.assertEqual(len(list(Path(tmp).iterdir())), 3)

    def test_rarc2_trailer_is_not_part_of_the_image(self):
        # Empty sidecar directory; image fields come from the original header.
        body = wrapped(3, nikon())
        pos = len(body) - FIXED.size - len(b'test.NEF')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'renamed.RAWARC.JPG'
            path.write_bytes(body[:pos] + struct.pack('<II', 0, 8) +
                             body[pos:].replace(b'RARC\x01', b'RARC\x02'))
            self.assertEqual(photo.shooting_info(path).lens, '35 mm f/1.8')

    def test_big_endian_jpeg_after_app0(self):
        t = tiff('>', (272, 2, 4, b'Cam\0'), (34855, 3, 1, b'\x01\x90'),
                 (0xA434, 2, 10, b'Lens Test\0'), (33434, 5, 1, struct.pack('>II', 4, 10)))
        jpeg = (b'\xff\xd8\xff\xe0\0\x04AB\xff\xe1' + struct.pack('>H', len(t) + 8) +
                b'Exif\0\0' + t + b'\xff\xd9')
        self.assertEqual(photo._jpeg(jpeg), photo.Shot('Cam', 'Lens Test', '', '', '0.4 s', '400'))

    def test_unknown_values_and_invalid_makernote(self):
        header = tiff('<', (272, 2, 6, b'NIKON\0'), (0xA434, 2, 5, b'----\0'),
                      (0x927C, 7, 12, b'Nikon\0\x02' + bytes(5)),
                      (33434, 5, 1, struct.pack('<II', 1, 0)))
        self.assertEqual(photo._header(header), photo.Shot('NIKON'))

    def test_no_unbounded_inflate(self):
        limit = photo._LIMIT
        stream = io.BytesIO(bytes(4) + zlib.compress(bytes(limit * 8)))
        rec = dict(kind=1, prefix_B=4, offset=limit * 8, source_B=limit * 8 + 4)
        self.assertEqual(len(photo._shell(stream, len(stream.getvalue()), rec)), limit)
        rec['offset'] = 0  # zlib interprets max_length=0 as unlimited
        self.assertEqual(photo._shell(stream, len(stream.getvalue()), rec), b'')

    def test_replaced_or_truncated_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'photo.NEF'
            path.write_bytes(nikon())
            self.assertEqual(photo.shooting_info(path).iso, '100')
            path.write_bytes(b'II*\0\xff\xff\xff\xff')
            self.assertEqual(photo.shooting_info(path), photo.Shot())
            bad = Path(tmp) / 'bad.RAWARC.JPG'
            bad.write_bytes(wrapped(1, nikon()).replace(b'x\x9c', b'xx', 1))
            self.assertEqual(photo.shooting_info(bad), photo.Shot())


if __name__ == '__main__':
    unittest.main()
