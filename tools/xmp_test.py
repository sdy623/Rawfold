"""Real Windows companion restore with two naming conventions, no source supplied to the decoder."""
import os,sys,shutil,subprocess,argparse,ctypes as c
from pathlib import Path
from paired import root,need,checksum
sys.path.insert(0,str(root))
from lab.raw_record import file_times,side_path,read_record
from lab.studio_proof import encode,check_sidecars
a=argparse.ArgumentParser()
a.add_argument('--exe',required=True,type=Path)
a.add_argument('--out',required=True,type=Path)
a.add_argument('--old',required=True,type=Path)
args=a.parse_args()
exe=args.exe.resolve()
outdir=args.out.resolve()
need(outdir.is_relative_to(root/'runs'),'scratch only')
outdir.mkdir(parents=True,exist_ok=False)
def call(good,*args,cwd=None):
    proc=subprocess.run([exe,*args],capture_output=True,cwd=cwd)
    need((proc.returncode==0)==good,(args,proc.stderr.decode(errors='replace')))
    return proc.stdout
flags=c.windll.kernel32.SetFileAttributesW
flags.argtypes=[c.c_wchar_p,c.c_uint32]
for i,name in enumerate(('RPU2414.ARW','RPU898.NEF','RPU2783.RAF','RPU771.CR2')):
    d=outdir/str(i);d.mkdir()
    src=d/('撮影 你好'+Path(name).suffix)
    shutil.copyfile(root/'samples'/('brands08' if i<3 else '')/name,src)
    a=src.with_suffix('.XMP');b=Path(str(src)+'.xmp')
    a.write_bytes(b'\xef\xbb\xbf<?xpacket begin=" "?>\r\n'+('评级 5 / レンズ'.encode()*200)+b'\r\n')
    b.write_bytes(b'' if i==0 else b'\xff\xfeX\x00M\x00P\x00\x00\x01\xff')
    for j,item in enumerate((src,a,b)):
        os.utime(item,ns=(1550000000000003700,1550000010000000400+100*j))
        need(flags(str(item),[0x2002,3,33][j]),'set flags')
    original=[(f.read_bytes(),file_times(f)) for f in (src,a,b)]
    arc=d/'case.JPG'
    receipt=encode(exe,'pack-balanced',src,arc,lambda s:None)
    need(receipt['xmp_checked']==2 and receipt['xmp_B']==a.stat().st_size+b.stat().st_size,'receipt')
    rec=read_record(arc);need(rec['version']==2 and rec['sidecars'][0]['filename']==a.name,'name')
    isolated=d/'alone';isolated.mkdir()
    clone=isolated/'renamed.jpg';shutil.copyfile(arc,clone)
    need(subprocess.run([args.old.resolve(),'verify',clone],cwd=isolated,capture_output=True).returncode,'legacy accepted')
    dest=isolated/('new'+src.suffix)
    call(True,'unpack',clone,dest,cwd=isolated);check_sidecars(dest,rec)
    for f,(body,stamp) in zip((dest,side_path(dest,1),side_path(dest,2)),original):
        need(f.read_bytes()==body and file_times(f)==stamp,('mismatch',f.name,stamp,file_times(f)))
    keep=isolated/'taken.NEF';taken=side_path(keep,2);taken.write_bytes(b'existing')
    call(False,'unpack',clone,keep,cwd=isolated)
    need(taken.read_bytes()==b'existing' and not keep.exists() and not side_path(keep,1).exists(),'partial restore')
    damaged=bytearray(clone.read_bytes());damaged[-rec['record_B']+15]^=1
    bad=isolated/'damage.jpg';bad.write_bytes(damaged)
    call(False,'unpack',bad,isolated/'bad.nef',cwd=isolated)
    need(not (isolated/'bad.nef').exists() and not (isolated/'bad.xmp').exists(),'corruption')
    need(not list(d.rglob('.cr2c-*')),'temporary leak')
    print(name,'2 XMP + RAW isolated bytes, SHA, flags, times, old refusal, collision, corruption PASS')
for kind in ('mutate','remove','add'):
    d=outdir/kind;d.mkdir()
    src=d/'input.ARW';shutil.copyfile(root/'samples/brands08/RPU2414.ARW',src)
    side=src.with_suffix('.xmp')
    if kind!='add':side.write_bytes(b'fixed')
    dest=d/'out.jpg'
    proc=subprocess.Popen([exe,'archive-balanced',src,dest],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    for msg in proc.stdout:
        if msg.strip()==b'STAGE restore':
            if kind=='remove':side.rename(d/'saved.before')
            else:side.write_bytes(b'changed')
    need(proc.wait()!=0 and not dest.exists() and not list(d.glob('.cr2c-*')),kind)
    print('XMP',kind,'during independent check blocks publication PASS')
print('PASS')
