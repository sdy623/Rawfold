"""Exercise Windows file records with distinctive 100 ns times on scratch copies only."""
from pathlib import Path
import sys,ctypes as c,subprocess,tempfile,argparse,os
from ctypes import wintypes as w
from paired import root,need,checksum
sys.path.insert(0,str(root))
from lab.raw_record import file_times,read_record
from lab.studio_proof import encode
p=argparse.ArgumentParser()
p.add_argument('--bin',type=Path,required=True)
p.add_argument('--old',type=Path,required=True)
a=p.parse_args();exe=a.bin.resolve();old=a.old.resolve()
k=c.WinDLL('kernel32',use_last_error=True)
k.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE]
k.CreateFileW.restype=w.HANDLE
k.SetFileTime.argtypes=[w.HANDLE]+[c.POINTER(c.c_uint64)]*3
k.CloseHandle.argtypes=[w.HANDLE]
k.SetFileAttributesW.argtypes=[w.LPCWSTR,w.DWORD]
def set_info(path,attrs):
    t=[c.c_uint64(x) for x in (131800000000000057,131900000000000061,132360000000000123)]
    h=k.CreateFileW(str(path),256,0,None,3,0,None)
    need(h!=w.HANDLE(-1).value,c.get_last_error())
    try:need(k.SetFileTime(h,*(c.byref(x) for x in t)),c.get_last_error())
    finally:k.CloseHandle(h)
    need(k.SetFileAttributesW(str(path),attrs or 128),c.get_last_error())
    expected=dict(created=t[0].value,modified=t[2].value,attributes=attrs)
    need(expected==file_times(path),file_times(path))
    return expected
def call(ok,*args):
    r=subprocess.run([exe,*args],capture_output=True)
    need((r.returncode==0)==ok,(args,r.stderr))
    return r
def damage(archive,idx,target):
    b=bytearray(archive.read_bytes());b[idx]^=2
    bad=target.with_suffix('.bad');bad.write_bytes(b)
    call(False,'unpack',bad,target);need(not target.exists(),'damaged output')
original=root/'samples/multi07/RPU898.NEF'
with tempfile.TemporaryDirectory(prefix='RAW 验证 ',dir=root/'runs') as scratch:
    folder=Path(scratch)
    for attrs in (0,1,32,33):
        staging=folder/f'{attrs}';staging.mkdir()
        src=staging/'照片 🌙.NEF'
        src.write_bytes(original.read_bytes());expected=set_info(src,attrs)
        arc=staging/'归档.RAWARC.JPG'
        phases=[];receipt=encode(exe,'pack-refine',src,arc,phases.append)
        need(phases==['encode','restore','compare'] and receipt['filesystem']['checked']=='PASS',receipt)
        meta=read_record(arc)
        need(all(meta[k]==v for k,v in expected.items()) and meta['filename']==src.name,meta)
        need(meta['source_sha256']==checksum(original),'source checksum')
        alone=staging/'empty';alone.mkdir()
        renamed=alone/'a.jpg';renamed.write_bytes(arc.read_bytes())
        restore=alone/'exact.nef'
        r=subprocess.run([exe,'unpack',renamed,restore],cwd=alone,capture_output=True)
        need(r.returncode==0 and file_times(restore)==expected,(r.stderr,attrs))
        need(restore.read_bytes()==src.read_bytes() and file_times(src)==expected,'bytes and attributes')
        call(False,'unpack',renamed,restore)
        need(file_times(restore)==expected and checksum(restore)==checksum(original),'existing destination modified')
        damage(arc,-90,staging/'clock.raw');damage(arc,4000,staging/'body.raw')
        need(subprocess.run([old,'verify',arc],capture_output=True).returncode!=0,'old accepted RARC1')
        print('100 ns creation/modification + flags',attrs,'renamed isolated decode, byte compare, SHA-256, overwrite guard, tamper refusal PASS',flush=True)
    classic=folder/'PB05.CR2C.JPG'
    call(True,'pack-refine',root/'samples/PB05.CR2',classic)
    for src in (root/'lab/example/RPU771.CR2C.JPG',classic):
        output=folder/(src.stem+'.CR2')
        call(True,'unpack',src,output)
        need(read_record(src) is None and checksum(output)==checksum(root/'samples'/(src.stem.split('.')[0]+'.CR2')),src)
        print('legacy restored; no fabricated time claims',src.name)
    print('PASS')
