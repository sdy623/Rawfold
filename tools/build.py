"""Build into build/<target> without changing bundled reference executables."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
os.chdir(root)
p = argparse.ArgumentParser()
p.add_argument('--flz',action='store_true',help='Also build Windows FLZ single-file benchmark adapter')
p.add_argument('--stage',help='Optional isolated subdirectory of build/ for paired experiments')
p.add_argument('--simd',choices=('portable','avx2','vnni'),default='portable',
               help='Specialized benchmark build, requires matching CPU. Never replaces portable binary.')
p.add_argument('--target', choices=('windows','linux'), default='windows' if os.name=='nt' else 'linux')
args=p.parse_args()
base=Path('build')
if args.stage:
    if not args.stage.isascii() or not args.stage.replace('-','').isalnum():p.error('Use an alphanumeric stage name')
    base/=args.stage
dest = base / (args.target if args.simd=='portable' else args.target+'-'+args.simd)
dest.mkdir(parents=True,exist_ok=True)
common=['-std=c++20','-O3','-DNDEBUG','-Iflz/src','-Iflz/include']
src='lab/src/cr2c.cpp'

def run(*cmd):
    print(subprocess.list2cmdline([str(c) for c in cmd]),flush=True)
    subprocess.run(cmd,check=True)

if args.simd!='portable':
    generated=dest/'model'
    run(sys.executable,'vnni.py','flz',generated,args.simd)
    common=['-I'+str(generated/'src'),'-mavx2',*common]
    if args.simd=='vnni':
        common.extend(['-mavx512f','-mavx512vnni'])
        if args.target=='windows':common.append('-mevex512') # Zig 0.13 / Clang 18

if args.target=='windows':
    if os.name=='nt':
        from windows_inputs import prepare, NAMES
        prepare(None,runtime_only=True)
    zig=shutil.which(os.environ.get('ZIG','zig'))
    if not zig:
        sys.exit('Zig 0.13.0 required. Set ZIG to the path of zig.exe or add it to PATH.')
    ver=subprocess.check_output([zig,'version'],text=True).strip()
    if ver!='0.13.0':
        print('Tested with Zig 0.13.0. Found '+ver+' instead.',flush=True)
    target=['-target','x86_64-windows-gnu']
    z=Path('third_party/zlib-1.3.1')
    j=Path('third_party/jxl')
    objects=[]
    for name in 'adler32 crc32 compress deflate trees zutil inflate inftrees inffast uncompr'.split():
        obj=dest/(name+'.o')
        run(zig,'cc',*target,'-O3','-I'+str(z),'-c',z/(name+'.c'),'-o',obj)
        objects.append(obj)
    exe=dest/'cr2c-lab.exe'
    run(zig,'c++',*target,*common,'-s','-municode','-I'+str(z),'-I'+str(j/'include'),
        src,*objects,j/'lib/libjxl.dll.a',j/'lib/libjxl_threads.dll.a','-lbcrypt','-o',exe)
    if os.name=='nt':
        for name in NAMES:
            if name.endswith('.dll'):
                shutil.copyfile(root/'lab'/name,dest/name)
    if args.flz:
        run(zig,'c++',*target,*common,'-s','-municode','flz/src/encoder.cpp','flz/src/decoder.cpp',
            'flz/src/container.cpp','tools/flz_file.cpp','-o',dest/'flz-file.exe')
elif sys.platform.startswith('linux'):
    exe=dest/'cr2c-lab'
    run(os.environ.get('CXX','g++'),*common,'-pthread','-Ithird_party/jxl/linux',src,
        '-lz','-lcrypto','-l:libjxl.so.0.11','-l:libjxl_threads.so.0.11','-o',exe)
else:
    sys.exit('Linux target requires a Linux host. For Windows use --target windows.')
print('Built',exe)
