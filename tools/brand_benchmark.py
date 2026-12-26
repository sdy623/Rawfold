"""Three paired orders per source. Runs only against project-controlled fixtures."""
from pathlib import Path
import argparse,csv,json,os,statistics,sys,subprocess,hashlib,platform,struct
from paired import root,load,invoke,checksum,need
sys.path.insert(0,str(root))
from lab.raw_record import file_times,read_record
MANIFEST='benchmarks/08/inputs.csv'
MODES={'general07':'archive','balanced':'archive-balanced','refine':'archive'}
CODECS=['','ARW-Bayer','ARW2-block','NEF-Bayer','NEF-Huffman','RAF-XTrans','RAF-Rice']
def inputs(fuji=False):
    items=load(MANIFEST)
    need(len(items)==len({r['sha256'] for r in items})==37,'manifest')
    for r in items:
        p=root/'samples/brands08'/r['name']
        need(checksum(p)==r['sha256'],p)
        need(not p.with_suffix('.xmp').exists() and not Path(str(p)+'.xmp').exists(),p)
    return [r for r in items if r['brand']=='Fujifilm' and r['coding']=='compressed'] if fuji else items
def table(f,head):
    w=csv.writer(f,lineterminator='\n')
    w.writerow(head.split())
    return w
def path(d,n,m,name):return d/str(n)/m/(name+'.RAWARC.JPG')
def bench(d,exe,old,fuji=False):
    items=inputs(fuji)
    d.mkdir(exist_ok=False,parents=True)
    (d/'environment.json').write_text(json.dumps(dict(host=platform.platform(),python=platform.python_version(),
      threads=os.getenv('CR2C_THREADS'),logical=os.cpu_count(),exe=checksum(exe),base=checksum(old)),indent=2))
    with (d/'runs.csv').open('x',encoding='utf8',newline='') as f:
        w=table(f,'brand camera coding source round mode codec orig_B archive_B jpeg_B sensor_B payload_B record_B pack_s unpack_s pack_KiB unpack_KiB source_sha256 restored_sha256 archive_sha256 body_sha256 created modified attributes cmp times')
        for n in range(1,4):
            for i,r in enumerate(items):
                name=r['name'];src=root/'samples/brands08'/name
                order=list(MODES);k=(i+n)%len(order)
                for m in order[k:]+order[:k]:
                    binary=old if m=='general07' else exe
                    arc=path(d,n,m,name);out=arc.parent/('isolated-'+name)
                    out.mkdir(parents=True,exist_ok=False)
                    original=src.read_bytes();before=file_times(src)
                    need(hashlib.sha256(original).hexdigest()==r['sha256'],name)
                    pe,pm=invoke(binary,MODES[m],src,arc)
                    copy=out/'output.raw'
                    de,dm=invoke(binary,'unpack',arc,copy,cwd=out)
                    rec=read_record(arc);restored=checksum(copy)
                    need(original==copy.read_bytes() and r['sha256']==restored==rec['source_sha256'],name)
                    need(rec['filename']==src.name and before==file_times(src)==file_times(copy) and
                         all(rec[k]==v for k,v in before.items()),name)
                    b=arc.read_bytes();j=rec['prefix_B'];off=rec['offset']
                    need(b[:j]==original[off:off+j],name)
                    sensor=payload=0;codec=['','deflate','store','packet'][rec['kind']]
                    if rec['kind']==3:
                        t,_,sensor,_,_,_,shell,extras=struct.unpack_from('<8I',b,j)
                        payload=len(b)-rec['record_B']-j-32-shell-extras
                        codec=CODECS[t&15]+('-NN' if t&16 else '')+('-cal' if t&32 else '')
                    body=hashlib.sha256(b[:-rec['record_B']]).hexdigest()
                    w.writerow([r['brand'],r['camera'],r['coding'],name,n,m,codec,len(original),len(b),j,sensor,payload,
                      rec['record_B'],pe,de,pm,dm,r['sha256'],restored,checksum(arc),body,before['created'],before['modified'],
                      before['attributes'],'PASS','PASS'])
                    f.flush()
                    print('MATCH',name,n,m,codec,len(b),flush=True)
    inputs()
def preview(d,fuji=False):
    import rawpy,io
    from PIL import Image
    def probe(*files):
        out=subprocess.check_output([sys.executable,root/'tools/digikam92.py',*files])
        result={}
        for line in out.decode().splitlines():
            f,request,w,h,sha=line.split('\t')
            result[Path(f),int(request)]=(w+'x'+h,sha)
        return result
    sources={r['name']:root/'samples/brands08'/r['name'] for r in inputs(fuji)}
    expected={}
    # Independent LibRaw thumbnail and an exact original-range check on every
    # generic camera. Cache by prefix, not by extension or source filename alone.
    references={}
    with (d/'preview.csv').open('x',encoding='utf8',newline='') as f:
        w=table(f,'source mode round archive_sha256 request decoded RGB_SHA256 status')
        rows=[r for r in load(d/'runs.csv') if r['cmp']=='PASS']
        need(len(rows)==len(sources)*3*len(MODES),'complete all rounds first')
        for i in range(0,len(rows),6):
            group=rows[i:i+6];files=[]
            for r in group:
                s=sources[r['source']]
                p=path(d,r['round'],r['mode'],s.name)
                need(checksum(p)==r['archive_sha256'],p)
                files.append(p)
                rec=read_record(p)
                start=rec['offset'];n=rec['prefix_B']
                original=s.read_bytes()[start:start+n]
                need(p.read_bytes().startswith(original),s)
                key=hashlib.sha256(original).hexdigest()
                if key not in references:
                    ref=d/(s.name+'.camera.jpg')
                    if ref.exists():need(ref.read_bytes()==original,s)
                    else:
                        with ref.open('xb') as out:out.write(original)
                    with rawpy.imread(str(s)) as raw:
                        jpg=raw.extract_thumb().data
                        with Image.open(io.BytesIO(jpg)) as a,Image.open(ref) as b:
                            need(a.size==b.size and a.convert('RGB').tobytes()==b.convert('RGB').tobytes(),s)
                    references[key]=(ref,probe(ref))
                ref,refhash=references[key]
                for size in (1280,5760):expected[p.name,size]=refhash[ref,size]
            result=probe(*files)
            for r,p in zip(group,files):
                need(checksum(p)==r['archive_sha256'],p)
                for size in (1280,5760):
                    dims,sha=result[p,size]
                    need((dims,sha)==expected[p.name,size],(p,size,dims,expected[p.name,size]))
                    w.writerow([r['source'],r['mode'],r['round'],r['archive_sha256'],size,dims,sha,'PASS'])
                f.flush()
            print('Preview checked:',i+len(group),flush=True)

def audit(d,write=False,fuji=False):
    baseline=load(MANIFEST)
    inputs_by_name={r['name']:r for r in baseline}
    need(len(inputs_by_name)==len({r['sha256'] for r in baseline})==37,'input count')
    if fuji:
        baseline=[r for r in baseline if r['brand']=='Fujifilm' and r['coding']=='compressed']
        inputs_by_name={r['name']:r for r in baseline}
        need(len(inputs_by_name)==6,'Fuji lossless set')
    rows=load(d/'runs.csv'); previews=load(d/'preview.csv')
    seen={};ref={};rendered=set()
    for r in rows:
        key=(r['source'],r['mode'],r['round'])
        src=inputs_by_name[key[0]]
        need(key not in seen and key[1] in MODES and key[2] in ('1','2','3'),key)
        need(r['source_sha256']==src['sha256']==r['restored_sha256'] and r['cmp']==r['times']=='PASS',key)
        need(all(r[k]==src[k] for k in ('coding','camera','brand')),key)
        need(0<int(r['jpeg_B'])<int(r['archive_B']) and int(r['record_B'])>120,key)
        need(all(0<float(r[t+'_'+unit])<float('inf') for t in ('pack','unpack') for unit in ('s','KiB')),key)
        seen[key]=r
    for r in previews:
        key=(r['source'],r['mode'],r['round'])
        request=r['request']
        need(request in ('1280','5760') and (key,request) not in rendered,key)
        need(r['archive_sha256']==seen[key]['archive_sha256'] and r['status']=='PASS',key)
        result=(r['decoded'],r['RGB_SHA256'])
        need(ref.setdefault((key[0],request),result)==result and len(result[1])==64,key)
        rendered.add((key,request))
    need(len(seen)==len(baseline)*3*len(MODES) and len(rendered)==2*len(seen),'incomplete matrix')
    header='brand coding mode n original_B archive_B saved_pct mean_image_pct pack_s unpack_s pack_MBps unpack_MBps pack_peak_MiB unpack_peak_MiB'
    report=[]
    for brand in (('Fujifilm',) if fuji else ('Sony','Nikon','Fujifilm','All')):
        for coding in (('compressed',) if fuji else ('compressed','uncompressed','both')):
            names=[r['name'] for r in baseline if (brand=='All' or brand==r['brand']) and (coding=='both' or coding==r['coding'])]
            if not names:continue
            for mode in MODES:
                groups=[[seen[s,mode,n] for n in ('1','2','3')] for s in names]
                for g in groups:
                    for field in ('orig_B','archive_B','body_sha256','jpeg_B','payload_B','codec','created','modified','attributes'):
                        need(len({r[field] for r in g})==1,(field,g[0]['source']))
                raw=sum(int(g[0]['orig_B']) for g in groups);arc=sum(int(g[0]['archive_B']) for g in groups)
                secs=[sum(statistics.median(float(r[t+'_s']) for r in g) for g in groups) for t in ('pack','unpack')]
                peaks=[max(int(r[t+'_KiB']) for g in groups for r in g)/1024 for t in ('pack','unpack')]
                stats=[brand,coding,mode,len(names),raw,arc,f'{100*(1-arc/raw):.4f}']
                stats.append(f"{statistics.mean(100*(1-int(g[0]['archive_B'])/int(g[0]['orig_B'])) for g in groups):.4f}")
                stats.extend(f'{n:.3f}' for n in [*secs,*[raw/s/1e6 for s in secs],*peaks])
                report.append(dict(zip(header.split(),map(str,stats))))
    if write:
        with (d/'summary.csv').open('x',encoding='utf8',newline='') as f:
            w=table(f,header);w.writerows(r.values() for r in report)
    need(load(d/'summary.csv')==report,'summary mismatch')
    print(f'PASS: {len(baseline)} sources, {len(seen)} isolated restores, {len(rendered)} preview comparisons; summary reproduced')
def audit_conformance(d):
    cases=load(d/'conformance.csv')
    refs={r['source']:r for r in load(d/'runs.csv') if r['mode']=='refine' and r['round']=='1'}
    need(len(cases)==len({r['source'] for r in cases})==len(refs)==37,'conformance set')
    for r in cases:
        ref=refs[r['source']]
        need(ref['source_sha256']==r['source_sha256']==r['restored_sha256'] and
             ref['body_sha256']==r['body_sha256'] and ref['orig_B']==r['source_B'],r['source'])
        need(int(r['archive_B'])>int(ref['archive_B']) and len(r['archive_sha256'])==64 and
             int(r['xmp_B'])>0 and int(r['xmp_n'])==sum(len(r[k])==64 for k in ('xmp_sha256','xmp2_sha256')),r['source'])
        need(all(r[k]=='PASS' for k in ('bytes','times','preview1280','preview5760')),r['source'])
    need(sum(int(r['xmp_n']) for r in cases)==49,'companion coverage')
    print('PASS: 37 production-encoder bodies, 49 test sidecars and 74 preview checks')

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--step',choices=('run','preview','summary','audit','conformance'),required=True)
    cli.add_argument('--exe',type=Path);cli.add_argument('--old',type=Path)
    cli.add_argument('--out',required=True,type=Path)
    cli.add_argument('--fuji',action='store_true',help='Separate experiment: all six camera-compressed RAFs')
    args=cli.parse_args()
    if args.fuji:MODES={'refine':'archive','cal':'archive-max'}
    d=args.out.resolve()
    if args.step in ('run','preview','summary'):need(d.is_relative_to(root/'runs'),'use a new directory in runs/')
    if args.step=='run':
        if not args.exe or (not args.fuji and not args.old):cli.error('provide --exe and, for 37 RAWs, --old')
        bench(d,args.exe.resolve(),(args.old or args.exe).resolve(),args.fuji)
    elif args.step=='conformance':audit_conformance(d)
    elif args.step=='preview':preview(d,args.fuji)
    else:audit(d,args.step=='summary',args.fuji)
