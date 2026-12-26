"""Studio 07 release suite. Use a fresh runs/ dir. Never modify originals."""
import argparse,csv,hashlib,json,os,platform,statistics,subprocess,sys
from pathlib import Path
from paired import root,checksum,invoke,need,load
sys.path.insert(0,str(root))
from lab.raw_record import read_record

def attrs(p):
    s=p.stat()
    return (s.st_birthtime_ns,s.st_mtime_ns,s.st_file_attributes&33)

def inputs():
    cr=[(root/'samples'/r['name'],r) for r in load('results/base/sources.csv') if r['name'] not in ('mRAW.CR2','sRAW.CR2')]
    other=[(root/'samples/multi07'/r['name'],r) for r in load('benchmarks/07/cameras.csv')]
    need(len(cr)==10 and len(other)==8 and sum(f.stat().st_size for f,r in cr)==307496437,'Invalid manifest')
    for f,r in cr+other:
        need(f.stat().st_size==int(r['bytes']) and checksum(f)==r['sha256'],f)
    return cr,other

def bench(exe,d):
    cr,extra=inputs()
    d.mkdir(parents=True,exist_ok=False)
    need(subprocess.check_output([exe,'--archive-version']).strip() in (b'RARC1',b'RARC2'),'New engine required')
    env=dict(host=platform.platform(),cpu=platform.processor(),logical=os.cpu_count(),
             threads=os.getenv('CR2C_THREADS'),python=platform.python_version(),exe_sha256=checksum(exe))
    (d/'environment.json').write_text(json.dumps(env,indent=2),encoding='utf8')
    ref={(r['source'],r['mode']):r['archive_sha256'] for r in load('evidence/fixed5d3/proof/runs.csv')}
    with (d/'runs.csv').open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow('set mode round source orig_B archive_B pack_s unpack_s pack_KiB unpack_KiB record_B prefix_B source_sha256 archive_sha256 restored_sha256 body_sha256 created_100ns modified_100ns accessed_100ns attributes cmp times'.split())
        for n in range(1,4):
            for i,(src,item) in enumerate(cr+extra):
                series='5d3' if i<len(cr) else 'multi'
                modes=['archive','archive-balanced'] if series=='5d3' else ['archive']
                if (n+i)%2:modes.reverse()
                for mode in modes:
                    work=d/str(n)/mode
                    work.mkdir(parents=True,exist_ok=True)
                    archive=work/(src.stem+'.CR2C.JPG' if series=='5d3' else src.name+'.RAWARC.JPG')
                    original=src.read_bytes()
                    need(hashlib.sha256(original).hexdigest()==item['sha256'],src)
                    before=attrs(src)
                    if item.get('expected')=='reject-no-jpeg':
                        r=subprocess.run([exe,mode,src,archive],capture_output=True)
                        need(r.returncode and b'No suitable embedded' in r.stderr and not archive.exists(),src)
                        w.writerow([series,mode,n,src.name,len(original)]+['']*15+['REJECT_NO_JPEG','N/A'])
                        f.flush();continue
                    pe,pm=invoke(exe,mode,src,archive)
                    out=work/('decode-'+src.name);out.mkdir()
                    copy=out/'output.raw'
                    de,dm=invoke(exe,'unpack',archive,copy,cwd=out)
                    need(attrs(copy)==before==attrs(src),'File times or attributes '+src.name)
                    restored=checksum(copy)
                    need(original==copy.read_bytes() and item['sha256']==restored,src)
                    rec=read_record(archive)
                    need(rec and rec['filename']==src.name and rec['source_sha256']==restored and
                         rec['created']*100-11644473600000000000==before[0] and
                         rec['modified']*100-11644473600000000000==before[1] and rec['attributes']==before[2],rec)
                    b=archive.read_bytes()
                    body=hashlib.sha256(b[:-rec['record_B']]).hexdigest()
                    if series=='5d3':
                        need(body==ref[src.name,('pack-refine' if mode=='archive' else 'pack-balanced')],src)
                    w.writerow([series,mode,n,src.name,len(original),len(b),pe,de,pm,dm,rec['record_B'],rec['prefix_B'],
                                item['sha256'],checksum(archive),restored,body,rec['created'],rec['modified'],rec['accessed'],
                                rec['attributes'],'PASS','PASS'])
                    f.flush()
                    print('MATCH',series,n,mode,src.name,len(b),flush=True)
    inputs()

def preview(d):
    import rawpy,io
    from PIL import Image
    def probe(*files):
        out=subprocess.check_output([sys.executable,root/'tools/digikam92.py',*files])
        result={}
        for line in out.decode().splitlines():
            f,request,w,h,sha=line.split('\t')
            result[Path(f),int(request)]=(w+'x'+h,sha)
        return result
    cr,extra=inputs()
    sources={p.name:p for p,_ in cr+extra}
    expected={(r['archive'],int(r['request'])):(r['decoded'],r['reference_RGB_SHA256']) for r in load('results/base/previews-5D3.csv')}
    # Independent LibRaw thumbnail and an exact original-range check on every
    # generic camera. Cache by prefix, not by extension or source filename alone.
    references={}
    with (d/'preview.csv').open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow('source mode round archive_sha256 request decoded RGB_SHA256 status'.split())
        rows=[r for r in load(d/'runs.csv') if r['cmp']=='PASS']
        for i in range(0,len(rows),8):
            group=rows[i:i+8];files=[]
            for r in group:
                s=sources[r['source']]
                p=d/r['round']/r['mode']/(s.stem+'.CR2C.JPG' if r['set']=='5d3' else s.name+'.RAWARC.JPG')
                need(checksum(p)==r['archive_sha256'],p)
                files.append(p)
                if r['set']=='5d3':continue
                rec=read_record(p)
                start=rec['offset'];n=rec['prefix_B']
                original=s.read_bytes()[start:start+n]
                need(p.read_bytes().startswith(original),s)
                key=hashlib.sha256(original).hexdigest()
                if key not in references:
                    ref=d/(s.name+'.camera.jpg')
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

def audit(d,write=False):
    rows=load(d/'runs.csv');seen=load(d/'preview.csv')
    manifest={r['name']:r for r in load('results/base/sources.csv')+load('benchmarks/07/cameras.csv')
              if r['name'] not in ('sRAW.CR2','mRAW.CR2')}
    need(len(rows)==84 and len(seen)==162 and len(manifest)==18,'Coverage')
    results={(r['source'],r['mode'],r['round'],r['archive_sha256'],r['request']) for r in seen if r['status']=='PASS'}
    need(len(results)==162,'Preview duplicates or missing results')
    digests={(r['archive'],r['request']):(r['decoded'],r['reference_RGB_SHA256']) for r in load('results/base/previews-5D3.csv')}
    prior={(r['source'],r['mode']):r['archive_sha256'] for r in load('evidence/fixed5d3/proof/runs.csv')}
    comparison={}
    for r in seen:
        src=r['source'];request=r['request']
        decoded=r['decoded'],r['RGB_SHA256']
        need(len(decoded[1])==64 and decoded[0] and decoded==comparison.setdefault((src,request),decoded),src)
        if src.endswith('.CR2'):
            need(decoded==digests[(Path(src).stem+'.CR2C.JPG',request)],src)
    summary=[]
    for series,mode in [('5d3','archive'),('5d3','archive-balanced'),('multi','archive')]:
        tests=[r for r in rows if r['set']==series and r['mode']==mode]
        names=[n for n in manifest if (n.endswith('.CR2'))==(series=='5d3')]
        times=[[],[]];raw=enc=0;ratios=[];cover=[]
        for name in names:
            arr=[r for r in tests if r['source']==name]
            need(sorted(r['round'] for r in arr)==['1','2','3'],name)
            need(all(r['orig_B']==manifest[name]['bytes'] for r in arr),name)
            if manifest[name].get('expected')=='reject-no-jpeg':
                need(all(r['cmp']=='REJECT_NO_JPEG' and not r['archive_B'] for r in arr),name)
                continue
            need(len({(r['archive_B'],r['body_sha256']) for r in arr})==1,name)
            for r in arr:
                need(int(r['record_B'])==120+len(name.encode('utf-8')) and
                     0<int(r['prefix_B'])<int(r['archive_B'])-int(r['record_B']) and
                     int(r['attributes']) in (0,1,32,33) and all(int(r[k])>0 for k in
                     ('created_100ns','modified_100ns','accessed_100ns','pack_KiB','unpack_KiB')) and
                     len(r['archive_sha256'])==len(r['body_sha256'])==64,name)
                if series=='5d3':
                    refmode='pack-refine' if mode=='archive' else 'pack-balanced'
                    need(r['body_sha256']==prior[name,refmode],name)
                need(r['cmp']==r['times']=='PASS' and r['orig_B']==manifest[name]['bytes'] and
                     r['source_sha256']==r['restored_sha256']==manifest[name]['sha256'],name)
                for size in ('1280','5760'):
                    need((name,mode,r['round'],r['archive_sha256'],size) in results,name)
                cover.append(r)
            before=int(arr[0]['orig_B']);after=int(arr[0]['archive_B'])
            raw+=before;enc+=after;ratios.append(100*(1-after/before))
            for samples,col in zip(times,('pack_s','unpack_s')):
                samples.append(statistics.median(float(r[col]) for r in arr))
        if series=='5d3':need(raw==307496437 and len(ratios)==10 and 5*enc<4*raw,'5D3 release gate')
        values=[series,mode,len(ratios),len(names),raw,enc,round(100*(1-enc/raw),6),round(statistics.mean(ratios),6)]
        for samples,peak in zip(times,('pack_KiB','unpack_KiB')):
            values.extend([round(statistics.mean(samples),4),round(raw/1e6/sum(samples),4),round(max(int(r[peak]) for r in cover)/1024,3)])
        print(*values);summary.append(list(map(str,values)))
    header='set mode accepted requested source_B archive_B saved_pct mean_pct pack_s pack_MBps pack_peak_MiB unpack_s unpack_MBps unpack_peak_MiB'.split()
    if write:
        with (d/'summary.csv').open('x',encoding='utf8',newline='') as f:
            w=csv.writer(f,lineterminator='\n');w.writerow(header);w.writerows(summary)
    else:need(load(d/'summary.csv')==[dict(zip(header,row)) for row in summary],'Summary mismatch')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--exe',type=Path)
    p.add_argument('--step',choices=['run','preview','audit'],required=True)
    a=p.parse_args();d=a.out.resolve()
    if a.step=='run' and not a.exe:p.error('Pass --exe for a measurement run')
    if a.step=='audit':audit(d)
    else:
        need(d.is_relative_to(root/'runs'),'Use a fresh project runs/ directory')
        if a.step=='run':bench(a.exe.resolve(),d)
        else:preview(d);audit(d,True)
