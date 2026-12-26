"""Shared Windows resources and PyInstaller invocation for both GUI layouts."""
import os
import struct
import subprocess
import sys

from PySide6.QtCore import QBuffer, QIODevice
from PyInstaller.utils.win32.versioninfo import (
    VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable, StringStruct, VarFileInfo, VarStruct,
)
from lab.app_version import VERSION, FILE_VERSION, BUILD
from lab.studio_design import mark


def resources(dest):
    # Rasterise the actual app mark at each shell size, including fractional DPI.
    images = {}
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if not mark(size).save(buf, 'PNG'):
            raise RuntimeError('Icon rendering failed')
        images[size] = bytes(buf.data())
    with (dest/'studio.ico').open('xb') as icon:
        icon.write(struct.pack('<HHH', 0, 1, len(images)))
        offset = 6+16*len(images)
        for n, data in images.items():
            icon.write(struct.pack('<4B2H2I', n%256, n%256, 0, 0, 1, 32, len(data), offset))
            offset += len(data)
        icon.write(b''.join(images.values()))

    triple = tuple(map(int, VERSION.split('.')))
    fields = dict(FileDescription='Rawfold - Lossless camera RAW archive', FileVersion=FILE_VERSION,
                  InternalName='Rawfold', OriginalFilename='Rawfold.exe', ProductName='Rawfold',
                  ProductVersion=VERSION)
    info = VSVersionInfo(FixedFileInfo(filevers=triple+(BUILD,), prodvers=triple+(0,)), [
        StringFileInfo([StringTable('040904B0', [StringStruct(k, v) for k,v in fields.items()])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])])
    (dest/'version.txt').write_text(str(info), encoding='utf-8')


def freeze(root, dest, payload=None):
    stage = dest/'standalone' if payload else dest
    stage.mkdir(exist_ok=True)
    command = [sys.executable,'-m','PyInstaller','--onefile' if payload else '--onedir',
               '--windowed','--noupx','--name','Rawfold','--icon',dest/'studio.ico',
               '--version-file',dest/'version.txt','--specpath',stage,
               '--workpath',stage/'work','--distpath',stage/'dist','--paths',root/'lab',
               '--paths',root/'skills/rawfold-report/scripts',
               '--exclude-module','numpy','--exclude-module','PIL','--exclude-module','rawpy']
    for font in ('Inter.ttf','RawfoldSans.ttf'):
        command += ['--add-data',str(root/'lab'/font)+os.pathsep+'.']
    if payload:
        # No searching next to a standalone EXE. Embed only the approved data
        # directories, not the previously frozen application or a working tree.
        for name in ('bin','licenses','Bench','Skills','LICENSE.txt','BENCHMARK.md','STUDIO.md','FORMAT-LAB.md'):
            src = payload/name
            command += ['--add-data',str(src)+os.pathsep+(name if src.is_dir() else '.')]
    subprocess.run([*command,root/'lab/studio.py'],check=True,cwd=root)
