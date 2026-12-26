"""Assemble three Windows x64 packages from one tools/package.py --onefile build."""
import argparse
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile

import pefile
from PyInstaller.archive.readers import CArchiveReader
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lab.app_version import VERSION, BUILD, FILE_VERSION, DISPLAY_VERSION, PACKAGE
from lab.studio_design import ensure_type, mark

UPGRADE = uuid.UUID('2eb1c5a3-24ed-4180-ba9f-93d371ac1f02')
PREFIX = PACKAGE+'-Windows-x64'


def check_layouts(source, exe):
    """Reject stale or mixed builds before creating a versioned installer."""
    for p in (source/'Rawfold.exe',exe):
        with pefile.PE(str(p),fast_load=True) as pe:
            pe.parse_data_directories([pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_RESOURCE']])
            fields = pe.FileInfo[0][0].StringTable[0].entries
            if (pe.FILE_HEADER.Machine!=0x8664 or pe.OPTIONAL_HEADER.Subsystem!=2 or
                    fields.get(b'ProductName')!=b'Rawfold' or
                    fields.get(b'FileVersion')!=FILE_VERSION.encode('ascii') or
                    fields.get(b'ProductVersion')!=VERSION.encode('ascii')):
                raise ValueError(f'Expected Rawfold {VERSION} Windows x64 GUI: {p}')
    reader = CArchiveReader(str(exe))
    internal = source/'_internal'
    count = 0
    for p in source.rglob('*'):
        if not p.is_file() or p==source/'Rawfold.exe':
            continue
        key = str(p.relative_to(internal if p.is_relative_to(internal) else source))
        data = reader.extract(key)
        if key=='base_library.zip':
            # PyInstaller may traverse stdlib modules in a different order.
            with zipfile.ZipFile(p) as a, zipfile.ZipFile(io.BytesIO(data)) as b:
                same = (sorted(a.namelist())==sorted(b.namelist()) and
                        all(a.read(n)==b.read(n) for n in a.namelist()))
        else:
            same = p.read_bytes()==data
        if not same:
            raise ValueError(f'Standalone and folder payload differ: {key}')
        count += 1
    print(f'PASS Rawfold {DISPLAY_VERSION}: x64 GUI metadata and {count} matching resources '
          '(base_library.zip compared by member).')


def installer_art(directory):
    """WiX's reserved left 164px and right 58px; keep the text area blank."""
    if ensure_type() < 0:
        raise RuntimeError('Missing UI fonts')
    for name, h in (('welcome',312), ('banner',58)):
        img = QImage(493,h,QImage.Format_RGB32)
        img.fill(Qt.white)
        p = QPainter(img)
        if name=='welcome':
            p.fillRect(0,0,164,h,QColor('#18191c'))
            p.drawPixmap(52,98,mark(60))
            font=QFont('Inter')
            font.setWeight(QFont.DemiBold)
            font.setPixelSize(21)
            p.setFont(font)
            p.setPen(Qt.white)
            p.drawText(0,166,164,28,Qt.AlignCenter,'Rawfold')
            font.setPixelSize(12)
            font.setWeight(QFont.Normal)
            p.setFont(font)
            p.setPen(QColor('#c3c6cf'))
            p.drawText(0,195,164,21,Qt.AlignCenter,DISPLAY_VERSION)
        else:
            p.drawPixmap(443,11,mark(36))
        p.end()
        if not img.save(str(directory/(name+'.bmp'))):
            raise RuntimeError('Cannot write installer artwork')


def payload_xml(source, directory):
    """Stable directory components. Only registered files and empty app dirs uninstall."""
    xml = ET.Element('Wix', xmlns='http://schemas.microsoft.com/wix/2006/wi')
    fragment = ET.SubElement(xml, 'Fragment')
    root = ET.SubElement(fragment,'DirectoryRef', Id='APPDIR')
    group = ET.SubElement(fragment,'ComponentGroup', Id='Payload')

    def visit(folder, node):
        rel = folder.relative_to(source).as_posix()
        guid = uuid.uuid5(UPGRADE, 'folder/'+rel)
        key = 'C'+guid.hex
        comp = ET.SubElement(node,'Component',Id=key,Guid=str(guid),Win64='yes')
        ET.SubElement(group,'ComponentRef',Id=key)
        ET.SubElement(comp,'RegistryValue',Root='HKCU',Key=r'Software\Rawfold\Components',
                      Name=key,Type='string',Value=FILE_VERSION,KeyPath='yes')
        if folder == source:
            for field, value in (('Version', VERSION), ('Build', str(BUILD))):
                ET.SubElement(comp, 'RegistryValue', Root='HKCU', Key=r'Software\Rawfold',
                              Name=field, Type='string', Value=value)
        ET.SubElement(comp,'RemoveFolder',Id='Remove'+key,On='uninstall')
        for path in sorted(folder.iterdir()):
            if (path.is_symlink() or path.is_junction() or path.resolve()!=path or
                    path.name=='__pycache__' or path.suffix.lower() in ('.cr2','.cr3','.arw','.nef','.raf','.xmp','.dng')):
                raise ValueError('Unexpected distribution input: '+str(path))
            token = uuid.uuid5(UPGRADE, path.relative_to(source).as_posix()).hex
            if path.is_dir():
                visit(path,ET.SubElement(node,'Directory',Id='D'+token,Name=path.name))
            else:
                ident = 'RawfoldExe' if path==source/'Rawfold.exe' else 'F'+token
                item = ET.SubElement(comp,'File',Id=ident,Name=path.name,Source=str(path))
                if path.suffix.lower()=='.ttf':
                    # Private app resources, not fonts registered in Windows.
                    item.set('DefaultLanguage','0')
                if ident=='RawfoldExe':
                    ET.SubElement(comp,'Shortcut',Id='StartRawfold',Name='Rawfold',
                                  Directory='ProgramMenuFolder',Target='[#RawfoldExe]',
                                  WorkingDirectory='APPDIR',Icon='Rawfold.ico',
                                  Description='Lossless camera RAW archive')
    visit(source,root)
    ET.indent(xml)
    ET.ElementTree(xml).write(directory/'files.wxs', encoding='utf-8', xml_declaration=True)


def installer(build, wix, work, target):
    installer_art(work)
    payload_xml(build/'dist/Rawfold',work)
    # Rebuilds of a release share a three-field MSI version but are separate
    # products. Keep the UpgradeCode (including for the original Build 15).
    product = uuid.uuid5(UPGRADE, FILE_VERSION)
    subprocess.run([wix/'candle.exe','-nologo','-arch','x64',f'-dVersion={VERSION}',f'-dBuild={BUILD}',
                    f'-dProductCode={product}',f'-dUpgradeCode={UPGRADE}',f'-dIcon={build/"studio.ico"}',
                    ROOT/'tools/Rawfold.wxs','files.wxs'],cwd=work,check=True)
    subprocess.run([wix/'light.exe','-nologo','-ext',wix/'WixUIExtension.dll','-cultures:en-us',
                    '-spdb','-out',target,'Rawfold.wixobj','files.wixobj'],cwd=work,check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build',type=Path,help='Folder created with tools/package.py --onefile')
    parser.add_argument('--wix',type=Path,required=True,help='Extracted WiX 3.14.1 tools')
    parser.add_argument('--out',type=Path,default=ROOT/'build'/PREFIX)
    args = parser.parse_args()
    build, wix, dest = (p.resolve() for p in (args.build,args.wix,args.out))
    if (sys.platform!='win32' or dest.parent!=ROOT/'build' or build.parent!=ROOT/'build'
            or dest.exists() or not (wix/'WixUIExtension.dll').is_file()):
        parser.error('Use a fresh build/ child on Windows and an extracted WiX 3 distribution')
    if shutil.disk_usage(build).free < 22*1024**3:
        raise OSError('Keep at least 20 GiB free after packaging')
    source = build/'dist/Rawfold'
    exe = build/'standalone/dist/Rawfold.exe'
    files = sorted(p for p in source.rglob('*') if p.is_file())
    if not exe.is_file() or not (source/'Rawfold.exe').is_file():
        parser.error('Both --onedir and --onefile builds required')
    check_layouts(source,exe)
    app = QApplication([])
    work = Path(tempfile.mkdtemp(prefix='msi-',dir=build))
    installer(build,wix,work,work/(PREFIX+'-Setup.msi'))
    dest.mkdir(exist_ok=False)
    msi, single, portable = (dest/(PREFIX+suffix) for suffix in
                             ('-Setup.msi','-Standalone.exe','-Portable.zip'))
    shutil.copy2(work/msi.name,msi)
    shutil.copy2(exe,single)
    with zipfile.ZipFile(portable,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for path in files:
            z.write(path,path.relative_to(source.parent).as_posix())
    with (dest/'SHA256SUMS.txt').open('x',encoding='ascii',newline='\n') as sums:
        for path in (single,msi,portable):
            with path.open('rb') as f:
                digest=hashlib.file_digest(f,'sha256').hexdigest()
            sums.write(f'{digest}  {path.name}\n')
            print(path.name,path.stat().st_size,'bytes')
    print('Output:',dest)


if __name__=='__main__':
    main()
