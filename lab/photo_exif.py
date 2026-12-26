"""Read-only shooting data for a single preview, never proof of recovery.

Look only at the front of the original metadata stream. A RARC JPEG may have
no EXIF at all; the original TIFF is in the compressed shell, not the sensor
stream. Never restore pixels, consult a neighbouring file or trust a stored
filename. Missing or malformed tags must not stop previewing.
"""
import struct
import zlib
from datetime import datetime
from functools import lru_cache
from typing import NamedTuple

if __package__:
    from .raw_record import is_archive, read_record
else:
    from raw_record import is_archive, read_record


class Shot(NamedTuple):
    camera: str = ''
    lens: str = ''
    focal: str = ''
    aperture: str = ''
    shutter: str = ''
    iso: str = ''
    captured: str = ''

    def summary(self):
        lens = '' if self.lens == f'{self.focal} {self.aperture}'.strip() else self.lens
        values = '    '.join(v for v in (self.focal, self.aperture, self.shutter,
                            'ISO ' + self.iso if self.iso else '') if v)
        return '    ·    '.join(v for v in (self.camera, lens, values) if v)


# Bound input and decompressed output independently, even for a corrupt file.
_LIMIT = 256 * 1024
_FOOT = struct.Struct('<8s13I64x')
_ERRORS = (OSError, ValueError, OverflowError, struct.error, zlib.error)


def _shell(f, end, rec):
    """Locate just the original header, before the removed preview.

    See rawarc.hpp::Entry, camera08.hpp::expand and cr2c.cpp::restore. A
    shortened input buffer here is intentional: no full-stream flush/check.
    """
    if rec and rec['kind']:
        start, length = rec['prefix_B'], rec['offset']
        if not (4 <= start < end and 0 < length <= rec['source_B'] - start):
            return b''
        f.seek(start)
        if rec['kind'] == 2:  # RAW Store
            return f.read(min(_LIMIT, length, end - start))
        if rec['kind'] == 3:  # Sensor packet: geometry, compressed shell, extras, pixels
            *_, packed, extra = struct.unpack('<8I', f.read(32))
            start += 32
            if start + packed + extra >= end:
                return b''
            end = start + packed
    else:  # Legacy CR2C, with or without a RARC file-information trailer
        if end < _FOOT.size:
            return b''
        f.seek(end - _FOOT.size)
        magic, version, mode, _, app, length, jpeg, *rest = _FOOT.unpack(f.read(_FOOT.size))
        if (magic != b'CR2C\r\n\x1a\n' or mode > 32 or
                version not in (1, 2, 0x80000003, 0x80000004) or
                (rec and app + jpeg != rec['prefix_B'])):
            return b''
        start = app + jpeg
        stop = start + rest[-1]
        if not (4 <= start < stop <= end - _FOOT.size):
            return b''
        end = stop
        # Skip the variable JPEG repair data and the RGB predictor/packet.
        for skip in (mode >= 11, mode >= 30):
            if skip:
                if start + 4 > end:
                    return b''
                f.seek(start)
                start += 4 + struct.unpack('<I', f.read(4))[0]
        if 9 <= mode < 30:
            start += 24
    if start >= end or not length:
        return b''
    f.seek(start)
    return zlib.decompressobj().decompress(f.read(min(_LIMIT, end - start)), min(_LIMIT, length))


class _IFD:
    """Classic TIFF directory, limited to explicitly requested scalar/ASCII fields."""
    def __init__(self, data, offset=None):
        self.data = data
        self.order = {b'II*\0': '<', b'MM\0*': '>'}.get(data[:4])
        if not self.order:
            raise ValueError('Not TIFF')
        if offset is None:
            offset = struct.unpack_from(self.order + 'I', data, 4)[0]
        n = struct.unpack_from(self.order + 'H', data, offset)[0]
        end = offset + 2 + 12 * n
        if offset < 8 or n > 512 or end > len(data):
            raise ValueError('Invalid directory')
        self.tags = {tag: (kind, count, value) for tag, kind, count, value in
                     struct.iter_unpack(self.order + 'HHI4s', data[offset + 2:end])}

    def field(self, tag, kind, width, count=None):
        fmt, n, value = self.tags.get(tag, (0, 0, b''))
        if fmt != kind or not n or (count is not None and n != count):
            return b''
        size = n * width
        if size <= 4:
            return value[:size]
        pos = struct.unpack(self.order + 'I', value)[0]
        if kind == 7:  # Only the start of a Nikon MakerNote is needed.
            size = min(size, 32 * 1024)
        elif size > 256 or pos + size > len(self.data):
            return b''
        return self.data[pos:pos + size]

    def text(self, tag):
        raw = self.field(tag, 2, 1).split(b'\0', 1)[0]
        # Keep untrusted strings plain (including in Qt tooltips).
        return ' '.join(''.join(chr(c) if 32 <= c < 127 and c not in b'<>' else ' '
                                for c in raw).split())

    def integer(self, tag):
        for kind, fmt, width in ((3, 'H', 2), (4, 'I', 4)):
            b = self.field(tag, kind, width, 1)
            if b:
                return struct.unpack(self.order + fmt, b)[0]
        return 0

    def ratios(self, tag, n=1):
        b = self.field(tag, 5, 8, n)
        return [a / d if d else 0 for a, d in struct.iter_unpack(self.order + 'II', b)] or [0] * n


def _nikon(ex):
    # Nikon type 3: a self-contained TIFF after the ten-byte signature.
    note = ex.field(0x927C, 7, 1)
    if note.startswith(b'Nikon\0\x02'):
        try:
            return _IFD(note[10:])
        except (ValueError, struct.error):
            pass


def _lens(ex, camera, nikon):
    name = ex.text(0xA434)
    if not name and camera.startswith('Canon'):
        # Older CR2: Canon's IFD uses offsets relative to the original TIFF.
        kind, size, raw = ex.tags.get(0x927C, (0, 0, b''))
        if kind == 7 and size > 4:
            pos = struct.unpack(ex.order + 'I', raw)[0]
            try:
                name = _IFD(ex.data[:pos + size], pos).text(0x95)
            except (ValueError, struct.error):
                pass
    if any(c.isalnum() for c in name):
        return name
    spec = ex.ratios(0xA432, 4)
    if not spec[0] and nikon:
        # Optical specifications, not a unique commercial name.
        spec = nikon.ratios(0x84, 4)
    lo, hi, a, b = spec
    if not 0 < lo <= hi < 100000:
        return ''
    def span(x, y):
        return f'{x:g}' if x == y else f'{x:g}–{y:g}'
    return span(lo, hi) + ' mm' + (' f/' + span(a, b) if 0 < a <= b < 256 else '')


def _shot(root, ex=None):
    make, model = root.text(271), root.text(272)
    if make and not model.upper().startswith(make.split()[0].upper()):
        model = (make + ' ' + model).strip()
    if ex is None:
        ptr = root.integer(34665)
        try:
            ex = _IFD(root.data, ptr) if ptr else root
        except (ValueError, struct.error):
            ex = root
    nikon = _nikon(ex) if model.upper().startswith('NIKON') else None
    iso = ex.integer(34855)
    if iso in (0, 65535):
        iso = ex.integer(0x8833)
    if not iso and nikon:
        # Some extended low ISO settings omit PhotographicSensitivity.
        info = nikon.field(0x25, 7, 1)
        if len(info) == 14 and 0 < info[0] < 255:
            iso = round(100 * 2 ** ((info[0] - 60) / 12))
    mm, aperture, t = (ex.ratios(k)[0] for k in (37386, 33437, 33434))
    speed = ''
    if 0 < t <= 86400:
        reciprocal = round(1 / t)
        speed = f'1/{reciprocal} s' if t < .5 and abs(t * reciprocal - 1) < .01 else f'{t:.4g} s'
    try:
        captured = str(datetime.strptime(ex.text(36867), '%Y:%m:%d %H:%M:%S'))
    except ValueError:
        captured = ''
    return Shot(model, _lens(ex, model, nikon), f'{mm:g} mm' if 0 < mm < 100000 else '',
                f'f/{aperture:g}' if 0 < aperture < 256 else '', speed,
                str(iso) if 0 < iso < 100000000 else '', captured)


def _jpeg(data):
    if not data.startswith(b'\xff\xd8'):
        return Shot()
    pos = 2
    for _ in range(64):
        if pos + 4 > len(data) or data[pos] != 255 or data[pos + 1] in (0xDA, 0xD9):
            break
        n = int.from_bytes(data[pos + 2:pos + 4], 'big')
        end = pos + 2 + n
        if n < 2 or end > len(data):
            break
        if data[pos + 1] == 0xE1 and data[pos + 4:pos + 10] == b'Exif\0\0':
            return _shot(_IFD(data[pos + 10:end]))
        pos = end
    return Shot()


def _box(data, tag):
    """Walk direct ISO BMFF children, not arbitrary byte matches in a photo."""
    pos = 0
    for _ in range(64):
        if pos + 8 > len(data):
            break
        size, kind = struct.unpack_from('>I4s', data, pos)
        if size < 8:
            break
        if kind == tag:
            return data[pos + 8:pos + size]
        pos += size
    return b''


def _header(data):
    if data.startswith(b'FUJIFILMCCD-RAW'):
        pos, size = struct.unpack_from('>II', data, 84)
        return _jpeg(data[pos:pos + size])
    if data[4:12] == b'ftypcrx ':
        canon = _box(_box(data, b'moov'), b'uuid')[16:]
        return _shot(_IFD(_box(canon, b'CMT1')), _IFD(_box(canon, b'CMT2')))
    return _shot(_IFD(data))


@lru_cache(maxsize=160)
def _read(path, stamp, size, inode, quick):
    with path.open('rb') as f:
        if not is_archive(path):
            return _header(f.read(65536 if quick else _LIMIT))
        if not quick:
            try:
                rec = read_record(path)
                end = size - (rec['record_B'] if rec else 0)
                shot = _header(_shell(f, end, rec))
                if any(shot):
                    return shot
            except _ERRORS:
                pass
            f.seek(0)
        return _jpeg(f.read(65536 if quick else _LIMIT))


def shooting_info(path, *, quick=False):
    """Filmstrip thumbnails skip decompression. Only formatted strings are cached."""
    try:
        st = path.stat()
        return _read(path, st.st_mtime_ns, st.st_size, st.st_ino, quick)
    except _ERRORS:
        return Shot()
