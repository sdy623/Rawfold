"""Decode an in-memory full-size camera HEIC using Windows Imaging Component."""
import ctypes as c
import os
import struct
from threading import Lock
from uuid import UUID

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage

LIMIT=96*1024**2
_lock=Lock()  # A full 45 MP frame can take 180 MB before scaling.
_P,_U=c.c_void_p,c.c_uint
_OUT=c.POINTER(_P)
_FACTORY=UUID('cacaf262-9370-4615-a13b-9f5539da4c0a').bytes_le
_IID=UUID('ec5ec8a9-c395-4314-9c77-54d7a935ff70').bytes_le
_BGRA=UUID('6fddc324-4e03-4bfe-b185-3d77768dc90f').bytes_le

class HeicUnavailable(ValueError):
    """The preview cannot be displayed here; not an archive validation failure."""

def _check(hr):
    if hr<0:raise HeicUnavailable(f'WIC 0x{hr&0xffffffff:08X}')

def _call(obj,slot,*types):
    table=c.cast(obj,c.POINTER(c.POINTER(_P))).contents
    return c.WINFUNCTYPE(c.c_long,_P,*types)(table[slot])

def decode_heic(data,box):
    # The native CR3 wrapper always puts the primary grid at the start
    # of mdat. Bound its output before calling WIC, then require the decoder
    # to return that entire grid (not the first tile or a thumbnail).
    if not (56<=len(data)<=LIMIT and data[:12]==b'\0\0\0\x18ftypheix' and
            data[28:32]==b'meta' and data[-8:]==b'\0\0\0\0free'):raise ValueError()
    at=24+struct.unpack_from('>I',data,24)[0]
    if not (36<=at<=len(data)-24 and data[at+4:at+10]==b'mdat\0\0' and
            struct.unpack_from('>I',data,at)[0]==len(data)-8-at):raise ValueError()
    width,height=struct.unpack_from('>HH',data,at+12)
    if not (0<width<=16384 and 0<height<=16384 and width*height<=64000000):raise ValueError()
    if os.name!='nt':raise HeicUnavailable()
    with _lock:
        try:return _decode_wic(data,box,width,height)
        except (AttributeError,OSError,MemoryError) as error:
            raise HeicUnavailable() from error

def _decode_wic(data,box,width,height):
    # Use the OS codec on an isolated preview stream, never the RAW/recovery
    # payload. Each QRunnable has its own COM apartment and owns its references.
    ole=c.WinDLL('ole32',winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    stream_from_bytes=c.WinDLL('shlwapi',winmode=0x800).SHCreateMemStream
    stream_from_bytes.argtypes=(c.c_char_p,_U)
    stream_from_bytes.restype=_P
    convert=c.WinDLL('windowscodecs',winmode=0x800).WICConvertBitmapSource
    convert.argtypes=(c.c_char_p,_P,_OUT)
    ole.CoCreateInstance.argtypes=(c.c_char_p,_P,_U,c.c_char_p,_OUT)
    factory,decoder,frame,converted,scaler=(_P() for _ in range(5))
    stream=None
    hr=ole.CoInitializeEx(None,0)
    if hr!=-2147417850:_check(hr)  # RPC_E_CHANGED_MODE: already initialized STA
    try:
        stream=stream_from_bytes(data,len(data))
        if not stream:raise HeicUnavailable()
        _check(ole.CoCreateInstance(_FACTORY,None,1,_IID,c.byref(factory)))
        # IWICImagingFactory::CreateDecoderFromStream, IWICBitmapDecoder::GetFrame
        _check(_call(factory,4,_P,_P,_U,_OUT)(factory,stream,None,0,c.byref(decoder)))
        _check(_call(decoder,13,_U,_OUT)(decoder,0,c.byref(frame)))
        w,h=_U(),_U()
        _check(_call(frame,3,_P,_P)(frame,c.byref(w),c.byref(h)))
        if (w.value,h.value)!=(width,height):raise HeicUnavailable()
        size=QSize(w.value,h.value)
        _check(convert(_BGRA,frame,c.byref(converted)))
        source=converted
        if box is not None and (size.width()>box.width() or size.height()>box.height()):
            size=size.scaled(box,Qt.KeepAspectRatio)
            if size.isEmpty():raise HeicUnavailable()
            # Scale the primary frame for display only; never ask for a thumbnail.
            _check(_call(factory,11,_OUT)(factory,c.byref(scaler)))
            _check(_call(scaler,8,_P,_U,_U,_U)(scaler,converted,size.width(),size.height(),3))
            source=scaler
        img=QImage(size,QImage.Format_ARGB32)
        if img.isNull():raise HeicUnavailable()
        pixels=c.addressof(c.c_ubyte.from_buffer(img.bits()))
        _check(_call(source,7,_P,_U,_U,_P)(source,None,img.bytesPerLine(),img.sizeInBytes(),pixels))
        return img,f'{w.value} × {h.value}'
    finally:
        for obj in (scaler,converted,frame,decoder,factory,stream):
            if obj:_call(obj,2)(obj)  # IUnknown::Release
        if hr>=0:ole.CoUninitialize()
