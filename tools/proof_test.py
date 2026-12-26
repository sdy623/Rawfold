"""Exercise interruption races using only scratch copies of the locked CC0 file."""
import argparse,os,sys,subprocess,tempfile
from pathlib import Path
from paired import checksum,root,load,need
sys.path.insert(0,str(root))
from lab import studio_proof as proof

p=argparse.ArgumentParser()
p.add_argument('--exe',type=Path,required=True)
p.add_argument('--legacy',type=Path,required=True)
p.add_argument('--mode',choices=['archive','pack-refine'],default='pack-refine')
a=p.parse_args()
original=root/'samples/RPU771.CR2'
ref=next(x['sha256'] for x in load('results/base/sources.csv') if x['name']==original.name)
need(checksum(original)==ref,'sample')
exe=a.exe.resolve()
with tempfile.TemporaryDirectory(prefix='回验 06 ',dir=root/'runs') as tmp:
    folder=Path(tmp)
    cases=['changed_input','changed_archive','collision','killed_decoder_input','normal']
    if a.mode=='archive':cases.insert(1,'changed_time')
    for kind in cases:
        base=folder/kind
        base.mkdir()
        src=base/'source copy.CR2';src.write_bytes(original.read_bytes())
        out=base/'新归档.CR2C.JPG'
        proc=subprocess.Popen([exe,a.mode,src,out],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        log=[]
        for line in proc.stdout:
            msg=line.decode(errors='replace').strip()
            log.append(msg)
            if msg!='STAGE restore':continue
            need(not out.exists(),'premature publish')
            staged,=base.glob('.cr2c-*/candidate.part')
            if kind=='changed_input':
                with src.open('r+b') as f:f.seek(-17,2);f.write(b'\x11'*8)
            if kind=='changed_time':os.utime(src,(1010000000,1010000000))
            if kind=='changed_archive':
                with staged.open('r+b') as f:f.seek(-10,2);f.write(b'\x17'*8)
            if kind=='collision':out.write_bytes(b'Never replace this file')
            if kind=='killed_decoder_input':staged.rename(base/'removed.part')
        rc=proc.wait()
        need('STAGE restore' in log,log)
        if kind=='normal':
            need(rc==0 and out.is_file() and 'STAGE compare' in log and
                 any('source_sha256='+ref in t and 'restored_sha256='+ref in t and
                     'archive_sha256='+checksum(out) in t and 'cmp=PASS' in t for t in log),log)
        else:
            need(rc and not any(t.startswith(('OK ','PROOF ')) for t in log),log)
            if kind=='collision':need(out.read_bytes()==b'Never replace this file','overwritten')
            else:need(not out.exists(),'published despite failure')
        need(not list(base.glob('.cr2c-*')),'temporary directory not cleaned up')
        print(kind,'PASS',rc,log[-1],flush=True)
    old=folder/'legacy.part'
    stages=[]
    rec=proof.encode(a.legacy.resolve(),'pack',original,old,stages.append)
    need(rec['restored_sha256']==ref and stages==['encode','restore','compare'],'legacy proof')
    print('Legacy independent proof PASS')
    need(checksum(original)==ref,'fixture changed')
print('PASS')
