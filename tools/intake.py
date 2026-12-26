"""Stage only explicitly named files from the locked ten. No scan or replacement."""
import argparse,hashlib,os,subprocess,tempfile
from pathlib import Path
from paired import load,checksum,need,root

def stage(path,exe,dest,refs):
    need(path.is_file() and path.stat().st_size<=96*1024*1024,'Expected one file up to 96 MiB')
    with tempfile.TemporaryDirectory(dir=dest) as work:
        tmp=Path(work)/'candidate.CR2'
        if path.suffix.lower() in ('.jpg','.jpeg'):
            subprocess.run([exe,'unpack',path.resolve(),tmp],cwd=work,check=True)
        else:
            need(path.suffix.lower()=='.cr2','Expected CR2 or CR2C JPEG archive')
            b=path.read_bytes()
            need(hashlib.sha256(b).hexdigest() in refs,'Not a fixed-set original')
            tmp.write_bytes(b)
        sha=checksum(tmp)
        need(sha in refs,'Restored file not in fixed set')
        row=refs[sha]
        name=row['name']
        need(Path(name).name==name and name.endswith('.CR2') and tmp.stat().st_size==int(row['bytes']),name)
        target=dest/name
        if os.path.lexists(target):
            need(target.is_file() and checksum(target)==sha,'Existing target differs; not replaced')
            print(name,'already present, SHA-256 PASS')
            return
        if os.name=='nt':os.rename(tmp,target)  # refuses existing path
        else:os.link(tmp,target)
        need(checksum(target)==sha,'Read-back failure')
        print(name,'staged, SHA-256 PASS')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--exe',type=Path,required=True)
    p.add_argument('paths',nargs='+',type=Path)
    a=p.parse_args()
    refs={r['sha256']:r for r in load('results/base/sources.csv') if r['name'] not in ('mRAW.CR2','sRAW.CR2')}
    need(len(refs)==10 and sum(int(r['bytes']) for r in refs.values())==307496437,'Invalid manifest')
    dest=root/'samples'
    dest.mkdir(exist_ok=True)
    need(dest.resolve()==dest,'Expected local samples directory')
    failed=False
    for path in a.paths:
        try:stage(path,a.exe.resolve(),dest,refs)
        except (OSError,ValueError,subprocess.CalledProcessError) as e:
            failed=True
            print(path.name,'NOT imported:',e)
    missing=[r['name'] for k,r in refs.items() if not (dest/r['name']).is_file() or checksum(dest/r['name'])!=k]
    print('Missing or mismatched:',missing)
    raise SystemExit(int(failed))
