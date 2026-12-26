"""Conformance, not a speed benchmark: final EXE with private test sidecars."""
import argparse,csv,hashlib,subprocess,sys,shutil
from pathlib import Path
from brand_benchmark import root,inputs,load,need,table,checksum,read_record,file_times
from lab.studio_proof import encode,check_sidecars
from lab.raw_record import side_path
def integration(exe,d):
    d.mkdir(exist_ok=False,parents=True)
    refs=load('benchmarks/08/runs.csv')
    rgb={(r['source'],r['request']):(r['decoded'],r['RGB_SHA256']) for r in load('benchmarks/08/preview.csv')}
    with (d/'conformance.csv').open('x',encoding='utf8',newline='') as f:
        w=table(f,'source source_B xmp_n xmp_B archive_B source_sha256 restored_sha256 body_sha256 archive_sha256 xmp_sha256 xmp2_sha256 bytes times preview1280 preview5760')
        for i,item in enumerate(inputs()):
            name=item['name'];folder=d/str(i)
            isolate=folder/'empty';isolate.mkdir(parents=True)
            src=folder/name
            shutil.copyfile(root/'samples/brands08'/name,src)
            # Fixtures contain no metadata taken from another file or private library.
            sides=[]
            for form in [(1,),(2,),(1,2)][i%3]:
                p=side_path(src,form)
                text=f'<x:xmpmeta xmlns:x="adobe:ns:meta/"><sample>{name} / {form} / 写真</sample></x:xmpmeta>\r\n'
                p.write_bytes(text.encode('utf-8-sig'))
                sides.append((form,p))
            arc=isolate/'independent.jpg'
            receipt=encode(exe,'pack-refine',src,arc,lambda x:None)
            need(receipt['xmp_checked']==len(sides) and receipt['source_sha256']==item['sha256'],src)
            meta=read_record(arc)
            body=hashlib.sha256(arc.read_bytes()[:-meta['record_B']]).hexdigest()
            paired=[r for r in refs if r['mode']=='refine' and r['source']==name]
            need(len(paired)==3 and all(body==r['body_sha256'] for r in paired),'changed sensor payload: '+name)
            target=isolate/('restored'+src.suffix)
            subprocess.run([exe,'unpack',arc,target],cwd=isolate,check=True)
            need(src.read_bytes()==target.read_bytes() and checksum(target)==item['sha256'] and file_times(src)==file_times(target),name)
            check_sidecars(target,meta)
            for form,x in sides:
                restored=side_path(target,form)
                need(restored.read_bytes()==x.read_bytes() and file_times(x)==file_times(restored) and checksum(restored)==checksum(x),x)
            data=subprocess.check_output([sys.executable,root/'tools/digikam92.py',arc])
            requests=set()
            for line in data.decode().splitlines():
                _,size,x,y,sha=line.split('\t')
                need(rgb[name,size]==(x+'x'+y,sha),name)
                requests.add(size)
            need(requests=={'1280','5760'} and checksum(arc)==receipt['archive_sha256'],name)
            w.writerow([name,receipt['source_B'],len(sides),receipt['xmp_B'],arc.stat().st_size,item['sha256'],checksum(target),
                        body,checksum(arc),*[checksum(side_path(src,k)) if side_path(src,k).exists() else '' for k in (1,2)],
                        'PASS','PASS','PASS','PASS'])
            f.flush();print('CONFORM',name,flush=True)
    inputs()
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--exe',required=True,type=Path)
    parser.add_argument('--out',required=True,type=Path)
    a=parser.parse_args()
    need(a.out.resolve().is_relative_to(root/'runs'),'scratch only')
    integration(a.exe.resolve(),a.out.resolve())
