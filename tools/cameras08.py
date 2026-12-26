"""Frozen 14-bit, six-camera pairs plus the existing D750 control. No performance selection."""
import re,json,csv,hashlib,sys,urllib.parse,urllib.request,time
from pathlib import Path
from paired import root,checksum,need
IDS={'Sony':[(851,967),(1313,1312),(1542,1541),(2418,2414),(4145,4144),(5417,5418)],
     'Nikon':[(2251,2249),(1974,1976),(2514,2512),(755,750),(2032,2029),(1842,1840),(0,898)],
     'Fujifilm':[(864,865),(1680,1681),(2784,2783),(3068,3069),(2538,2537),(3913,3914)]}
manifest=root/'benchmarks/08/inputs.csv'
def freeze(index):
    db=json.loads(Path(index).read_text(encoding='utf8'))['data']
    rows=[]
    for brand,pairs in IDS.items():
        for u,c in pairs:
            models=set()
            for i in (u,c):
                if not i:continue
                r,=[z for z in db if f'getfile.php/{i}/nice/' in z[7]]
                need(brand==r[0] and '/zero/1.0/' in r[5] and '14bit' in r[2],r[:3])
                need(('uncompressed' in r[2])==(i==u),i)
                models.add(r[1])
                url=re.search(r"href='([^']+)'",r[7])[1]
                ext={'Sony':'ARW','Nikon':'NEF','Fujifilm':'RAF'}[brand]
                need(url.startswith(f'https://raw.pixls.us/getfile.php/{i}/nice/') and url.upper().endswith('.'+ext),i)
                sha=re.search(r'>([0-9a-f]{64})</span>',r[7])[1]
                rows.append([brand,r[1],'uncompressed' if i==u else 'compressed',i,f'RPU{i}.{ext}',sha,urllib.parse.quote(url,safe=':/()%-')])
            need(len(models)==1,models)
    need(len(rows)==37 and len({r[5] for r in rows})==37,'manifest')
    manifest.parent.mkdir(exist_ok=True,parents=True)
    with manifest.open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow('brand camera coding id name sha256 url'.split());w.writerows(rows)
def fetch():
    dest=root/'samples/brands08';dest.mkdir(parents=True,exist_ok=True)
    with manifest.open(encoding='utf8') as f:rows=list(csv.DictReader(f))
    failed=[]
    for r in rows:
        name=r['name'];url=r['url']
        need(re.fullmatch(r'RPU[0-9]+\.(NEF|ARW|RAF)',name) and url.startswith('https://raw.pixls.us/getfile.php/'+r['id']+'/nice/'),r['id'])
        out=dest/name;old=root/'samples/multi07'/name
        if out.exists():
            need(checksum(out)==r['sha256'],name);continue
        try:
            if old.is_file():data=old.read_bytes()
            else:
                time.sleep(1)
                with urllib.request.urlopen(url,timeout=90) as resp:
                    data=resp.read(96*1024*1024+1)
            need(hashlib.sha256(data).hexdigest()==r['sha256'],'checksum')
            with out.open('xb') as fp:fp.write(data)
            print(name,len(data),'SHA-256 OK',flush=True)
        except (OSError,ValueError) as e:
            print(name,str(e),flush=True);failed.append(name)
            if len(failed)>=3 and len(list(dest.iterdir()))==0:break
    need(not failed,failed)
if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze(sys.argv[2])
    elif sys.argv[1]=='fetch':fetch()
    else:raise SystemExit('freeze INDEX.json | fetch')
