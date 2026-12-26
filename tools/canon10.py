"""Frozen Canon RAW controls. Reuse R6, never replace an input or sample by size."""
import argparse,hashlib,os,re,subprocess,sys,time,urllib.request
import csv,json,platform,statistics,struct
from collections import defaultdict
from pathlib import Path
from paired import root,load,need,checksum,invoke
sys.path.insert(0,str(root))
from lab.raw_record import read_record,file_times,sidecars,target_name
modes={'balanced':'archive-balanced','refine':'archive'}


manifest='benchmarks/10/inputs.csv'
samples=root/'samples/canon10'

def sources():
    items=load(manifest)
    need(len(items)==len({r['name'] for r in items})==len({r['sha256'] for r in items})==34,'Canon manifest')
    for r in items:
        name=r['name']
        need(re.fullmatch(r'RPU[0-9]+\.CR[23]',name) and name.split('.')[0]=='RPU'+r['id'] and
             r['url'].startswith('https://raw.pixls.us/getfile.php/'+r['id']+'/nice/'),name)
    return items

def fetch():
    samples.mkdir(exist_ok=True,parents=True)
    failed=[]
    for r in sources():
        name=r['name'];out=samples/name;old=root/'samples/multi07'/name
        if out.exists():
            need(checksum(out)==r['sha256'],name)
            continue
        try:
            if old.is_file():data=old.read_bytes()
            else:
                time.sleep(1)
                with urllib.request.urlopen(r['url'],timeout=100) as response:
                    data=response.read(96*1024*1024+1)
            need(hashlib.sha256(data).hexdigest()==r['sha256'],'wrong SHA-256')
            with out.open('xb') as f:f.write(data)
            print('OK',name,r['camera'],len(data),flush=True)
        except (OSError,ValueError) as e:
            print(name,e,flush=True);failed.append(name)
            if len(failed)>=3 and not any(samples.iterdir()):break
    need(not failed,failed)

def verified():
    items=sources()
    for r in items:
        p=samples/r['name']
        need(checksum(p)==r['sha256'] and not sidecars(p),p)
    return items

def table(f,head):
    w=csv.writer(f,lineterminator='\n')
    w.writerow(head.split())
    return w

def meta(d,exif):
    items=verified()
    d.mkdir(parents=True,exist_ok=False)
    cmd=[exif,'-j','-Model','-Quality','-DualPixelRaw','-ImageWidth','-ImageHeight','-ISO']
    tags=json.loads(subprocess.check_output(cmd+[samples/r['name'] for r in items]))
    need(len(tags)==len(items),'ExifTool metadata')
    with (d/'modes.csv').open('x',encoding='utf8',newline='') as f:
        w=table(f,'source camera quality width height ISO dual_pixel')
        for t,r in zip(tags,items):
            need(t['Model'].replace('m2',' Mark II')=='Canon '+r['camera'] and Path(t['SourceFile']).name==r['name'],(r,t))
            q=t['Quality']
            field='-JpgFromRaw' if r['name'].endswith('.CR3') else '-PreviewImage'
            jpg=subprocess.check_output([exif,'-b',field,samples/r['name']])
            if jpg:
                with (d/(r['name']+'.jpg')).open('xb') as out:out.write(jpg)
            need(q in ('RAW','CRAW'),t)
            w.writerow([r['name'],r['camera'],q,t['ImageWidth'],t['ImageHeight'],t['ISO'],t.get('DualPixelRaw','-')])
            print(r['name'],r['camera'],q,t.get('DualPixelRaw','-'),len(jpg),flush=True)

def arc(d,n,mode,p):
    return d/str(n)/mode/target_name(p,'pack')

def bench(d,exe):
    items=verified()
    exe=exe.resolve()
    need(subprocess.check_output([exe,'--archive-version']).strip()==b'RARC2','Need current encoder')
    with (d/'environment.json').open('x',encoding='utf8') as f:
        json.dump(dict(host=platform.platform(),cpu=platform.processor(),logical=os.cpu_count(),python=platform.python_version(),
            threads=os.getenv('CR2C_THREADS'),encoder=checksum(exe),binary=exe.parent.name),f,indent=2)
    with (d/'runs.csv').open('x',encoding='utf8',newline='') as f:
        w=table(f,'source round mode codec orig_B archive_B jpeg_B record_B pack_s unpack_s pack_KiB unpack_KiB source_sha256 restored_sha256 archive_sha256 body_sha256 created modified attributes cmp times')
        for n in range(1,4):
            for i,r in enumerate(items):
                p=samples/r['name']
                for m in list(modes)[::1 if (i+n)%2 else -1]:
                    path=arc(d,n,m,p);iso=path.parent/('decode-'+p.name)
                    iso.mkdir(parents=True,exist_ok=False)
                    before=file_times(p);original=p.read_bytes()
                    need(hashlib.sha256(original).hexdigest()==r['sha256'],p)
                    try:pe,pm=invoke(exe,modes[m],p,path)
                    except subprocess.CalledProcessError as err:
                        need(not path.exists() and err.returncode==1,err)
                        w.writerow([p.name,n,m,'-',len(original)]+['']*7+[r['sha256']]+['']*6+['REJECT','N/A'])
                        f.flush();print('REJECT',n,m,p.name,flush=True);continue
                    restored=iso/'restored.raw'
                    de,dm=invoke(exe,'unpack',path,restored,cwd=iso)
                    rec=read_record(path);rawsha=checksum(restored);b=path.read_bytes()
                    need(original==restored.read_bytes() and r['sha256']==rawsha==rec['source_sha256'],p)
                    need(rec['filename']==p.name and not rec['sidecars'] and before==file_times(p)==file_times(restored)
                         and all(rec[k]==v for k,v in before.items()),p)
                    body=b[:-rec['record_B']]
                    codec={1:'Deflate',2:'Store'}.get(rec['kind'])
                    if not rec['kind']:
                        mode=struct.unpack_from('<I',body,len(body)-124+12)[0]
                        codec={0:'Opaque',2:'rANS'}[mode]
                    need(codec,path)
                    w.writerow([p.name,n,m,codec,len(original),len(b),rec['prefix_B'],rec['record_B'],pe,de,pm,dm,
                        r['sha256'],rawsha,checksum(path),hashlib.sha256(body).hexdigest(),
                        before['created'],before['modified'],before['attributes'],'PASS','PASS'])
                    f.flush()
                    print('MATCH',p.name,n,m,codec,len(b),flush=True)
    verified()

def probe(*files):
    result={}
    out=subprocess.check_output([sys.executable,root/'tools/digikam92.py','--full',*files])
    for line in out.decode().splitlines():
        f,q,w,h,sha=line.split('\t')
        result[Path(f),int(q)]=(w+'x'+h,sha)
    return result

def preview(d):
    from PIL import Image
    import io
    items=verified()
    rows=load(d/'runs.csv');need(len(rows)==len(items)*6,'finish benchmark')
    with (d/'preview.csv').open('x',encoding='utf8',newline='') as f:
        w=table(f,'source round mode archive_sha256 request decoded RGB_SHA256 reference_RGB_SHA256 status')
        for item in items:
            p=samples/item['name']
            group=[r for r in rows if r['source']==p.name and r['cmp']=='PASS']
            if not group:continue
            paths=[arc(d,r['round'],r['mode'],p) for r in group]
            src=p.read_bytes()
            # ExifTool's extracted camera preview is independent of the encoder.
            ref=d/(p.name+'.jpg')
            jpg=ref.read_bytes()
            need(jpg and jpg in src,p)
            with Image.open(io.BytesIO(jpg)) as im:dim='x'.join(map(str,im.size))
            for path,r in zip(paths,group):
                need(checksum(path)==r['archive_sha256'],path)
                head=path.read_bytes()[:int(r['jpeg_B'])]
                if p.suffix=='.CR2':
                    need(head[2:4]==b'\xff\xe1',p)
                    head=head[:2]+head[4+int.from_bytes(head[4:6],'big'):]
                need(head==jpg,('different camera JPEG',p,len(head),len(jpg)))
            result=probe(ref,*paths)
            need(result[ref,16384][0]==dim,(ref,dim,result[ref,16384]))
            for path,r in zip(paths,group):
                need(checksum(path)==r['archive_sha256'],path)
                for q in (1280,16384):
                    value=result[path,q];expect=result[ref,q]
                    need(value==expect,(path,q,value,expect))
                    w.writerow([p.name,r['round'],r['mode'],r['archive_sha256'],q,*value,expect[1],'PASS'])
            f.flush()
            print('PREVIEW',p.name,dim,len(paths),flush=True)

def audit(d,write=False):
    items=sources()
    tags=load(d/'modes.csv');rows=load(d/'runs.csv');renders=load(d/'preview.csv')
    need([r['source'] for r in tags]==[s['name'] for s in items],'ExifTool records')
    info={s['name']:s for s in items}
    tags={t['source']:t for t in tags}
    cases={};checked=set();refs={}
    for r in rows:
        name=r['source'];key=name,r['mode'],r['round']
        need(key not in cases and key[1] in modes and key[2] in '123' and len(key[2])==1,key)
        need(info[name]['sha256']==r['source_sha256'] and int(r['orig_B'])>0,key)
        if r['cmp']=='PASS':
            need(r['restored_sha256']==r['source_sha256'] and r['times']=='PASS',key)
            need(all(re.fullmatch('[0-9a-f]{64}',r[k]) for k in ('archive_sha256','body_sha256')),key)
            need(0<int(r['record_B'])<int(r['jpeg_B'])<int(r['archive_B']),key)
            need(all(0<float(r[x+'_'+y])<float('inf') for x in ('pack','unpack') for y in ('s','KiB')),key)
        else:
            need(r['cmp']=='REJECT' and not any(r[k] for k in ('archive_B','archive_sha256','restored_sha256')),key)
        cases[key]=r
    for r in renders:
        name=r['source'];key=name,r['mode'],r['round'];q=r['request']
        need(q in ('1280','16384') and (key,q) not in checked,key)
        need(cases[key]['cmp']=='PASS' and r['archive_sha256']==cases[key]['archive_sha256'],key)
        result=r['decoded'],r['RGB_SHA256']
        need(r['status']=='PASS' and result[1]==r['reference_RGB_SHA256'] and len(result[1])==64 and
             refs.setdefault((name,q),result)==result,key)
        checked.add((key,q))
    need(len(cases)==204 and len(checked)==2*sum(r['cmp']=='PASS' for r in rows),'incomplete pairs')
    # This command audits the recorded build, not arbitrary future format support.
    need({r['source'] for r in rows if r['cmp']=='REJECT'}==
         {n for n,s in info.items() if s['camera'] in ('EOS R5 Mark II','EOS R8')},'unexpected coverage change')
    groups=defaultdict(list)
    for name,s in info.items():
        t=tags[name];q=t['quality'];ext=name[-3:]
        need(t['camera']==s['camera'] and q in ('RAW','CRAW') and t['dual_pixel'] in ('Off','-'),name)
        group=[cases[name,m,str(n)] for n in range(1,4) for m in modes]
        need(len({(r['orig_B'],r['cmp'],r['codec']) for r in group})==1,name)
        if group[0]['cmp']=='PASS':
            if ext=='CR3':need(len({r['body_sha256'] for r in group})==1,('CR3 fallback mismatch',name))
            need(refs[name,'16384'][0]==t['width']+'x'+t['height'],name)
        family='EOS R series' if s['series']=='EOS R' else s['series']
        for g in ((family,ext,q),(family,ext,'all'),(s['camera'],ext,q)):
            groups[g].append(name)
    head='series format input mode accepted attempted attempted_B source_B archive_B saved_pct mean_pct pack_s unpack_s pack_MBps unpack_MBps pack_peak_MiB unpack_peak_MiB'
    report=[]
    for (series,ext,q),names in groups.items():
        need(len(names)==len(set(names)),(series,ext,q,'duplicate inputs'))
        for m in modes:
            files=[[cases[name,m,str(n)] for n in range(1,4)] for name in names]
            success=[g for g in files if g[0]['cmp']=='PASS']
            for g in success:
                need(all(len({r[k] for r in g})==1 for k in
                    ('archive_B','body_sha256','jpeg_B','created','modified','attributes')),g[0]['source'])
            line=[series,ext,q,m,len(success),len(files),sum(int(g[0]['orig_B']) for g in files)]
            if not success:
                report.append(line+['']*10)
                continue
            a=sum(int(g[0]['orig_B']) for g in success);b=sum(int(g[0]['archive_B']) for g in success)
            mean=statistics.mean(100*(1-int(g[0]['archive_B'])/int(g[0]['orig_B'])) for g in success)
            secs=[sum(statistics.median(float(r[k+'_s']) for r in g) for g in success) for k in ('pack','unpack')]
            peaks=[max(int(r[k+'_KiB']) for g in success for r in g)/1024 for k in ('pack','unpack')]
            report.append(line+[a,b,f'{100*(1-b/a):.4f}',f'{mean:.4f}']+
                          [f'{v:.3f}' for v in [*secs,*[a/t/1e6 for t in secs],*peaks]])
    if write:
        with (d/'summary.csv').open('x',encoding='utf8',newline='') as f:table(f,head).writerows(report)
    need(load(d/'summary.csv')==[dict(zip(head.split(),map(str,row),strict=True)) for row in report],'summary mismatch')
    print('PASS:',len(info),'inputs,',len(cases),'attempts,',len(checked)//2,'isolated restores,',len(checked),'digiKam comparisons')

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('step',choices=('fetch','meta','run','preview','summary','audit'))
    cli.add_argument('--exe',type=Path)
    cli.add_argument('--exif',type=Path,default=Path(r'C:\Program Files\digiKam\exiftool.exe'))
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    if args.step=='fetch':fetch()
    else:
        if not args.out:cli.error('Specify --out DIR')
        d=args.out.resolve()
        if args.step!='audit':need(d.is_relative_to(root/'runs'),'Use a new runs/ subdirectory')
        if args.step=='run' and not args.exe:cli.error('Specify --exe FILE')
        if args.step=='meta':meta(d,args.exif)
        elif args.step=='run':bench(d,args.exe)
        elif args.step=='preview':preview(d)
        else:audit(d,args.step=='summary')
