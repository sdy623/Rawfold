"""Offline acceptance checks for an extracted CR2C project. Standard library only."""
import argparse, csv, hashlib, os, struct, subprocess, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def require(test,msg):
    if not test:raise RuntimeError(msg)
def read(file):
    with (root/file).open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))
def hashbytes(b):return hashlib.sha256(b).hexdigest()
def sha(p):return hashbytes(p.read_bytes())
def run(*args):
    subprocess.run(args,check=True)

cli=argparse.ArgumentParser()
cli.add_argument('--exe',type=Path,help='Executable built for the current OS')
cli.add_argument('--mode',choices=('records','preview','restore','full'),default='records')
a=cli.parse_args()
exe=a.exe.resolve() if a.exe else root/'lab'/('cr2c-lab.exe' if os.name=='nt' else 'cr2c-lab')
source={x['name']:x for x in read('results/base/sources.csv') if x['name'] not in ('mRAW.CR2','sRAW.CR2')}
data=read('results/hybrid.csv')+read('results/flz.csv')
require(len(data)==40 and len(source)==10,'Wrong sample count')
total=sum(int(r['bytes']) for r in source.values())
require(total==307496437,'Incorrect input size')
for name,expected in [('pack',262918772),('pack-nn',255560126),('flzr',264037663),('flzy',246911716)]:
    records=[r for r in data if r['mode']==name]
    require(len(records)==10 and set(r['source'] for r in records)==source.keys(),name+' corpus')
    for r in records:
        ref=source[r['source']]
        require(r['cmp']=='PASS' and r['original_sha256']==r['restored_sha256']==ref['sha256']
                and ref['bytes']==r['orig_B'],str(r['source'])+' mismatch')
    n=sum(int(r['archive_B']) for r in records)
    require(n==expected,'Archive total for '+name)
    print(f'{name:9s}  {n:,} B   saved {100*(1-n/total):.4f}%')
preview=read('results/preview.csv')
require(len(preview)==20 and {(row['archive'],row['request']) for row in preview}==
        {(Path(f).stem+'.CR2C.JPG',s) for f in source for s in ('1280','5760')},'Preview coverage')
require(all(x['same_pixels']==x['same_JPEG_bytes']=='PASS' for x in preview),'Preview mismatch')
sample=root/'lab/example/RPU771.CR2C.JPG'
snap=next(r for r in data if r['mode']=='pack-nn' and r['source']=='RPU771.CR2')
require(sha(sample)==snap['archive_sha256'],'Supplied sample has changed')
b=sample.read_bytes()
h=struct.unpack_from('<13I',b,len(b)-116)
require(h[:2]==(0x80000003,7) and hashlib.sha256(b[:-32]).digest()==b[-32:],'Footer mismatch')
ref=next(r for r in preview if r['archive']==sample.name)
require(hashbytes(b[:h[3]+h[5]])==ref['JPEG_prefix_SHA256'],'Prefix mismatch')
print('Records and archive integrity PASS. Historical logs only, no new 10-file run.',flush=True)
if a.mode=='records':raise SystemExit(0)
with tempfile.TemporaryDirectory() as d:
    tmp=Path(d)
    pic=tmp/'preview.jpg'
    run(exe,'preview',sample,pic)
    require(pic.read_bytes()==b[:h[3]+h[5]],'Exported JPEG mismatch')
    if a.mode!='preview':
        original=tmp/'RPU771.CR2'
        run(exe,'unpack',sample,original)
        require(sha(original)==snap['original_sha256'],'Sample raw mismatch')
    if a.mode=='full':
        for m in ['pack','pack-nn']:
            arch=tmp/(m+'.CR2C.JPG')
            new=tmp/(m+'.CR2')
            run(exe,m,original,arch)
            run(exe,'unpack',arch,new)
            require(new.read_bytes()==original.read_bytes(),'Byte comparison failed for '+m)
            if m=='pack-nn':
                require(struct.unpack_from('<II',arch.read_bytes(),-116)==(0x80000003,7),'Mode 7 not exercised')
                print('Same archive as VNNI run:',sha(arch)==snap['archive_sha256'])
    require(sha(sample)==snap['archive_sha256'],'Input changed')
    print('Live test PASS:',a.mode)
