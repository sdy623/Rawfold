"""Windows/Linux. Use a new output folder for each run. Never writes into the input set."""
import argparse,csv,hashlib,os,re,statistics,subprocess,tempfile,time,urllib.request
import ctypes,platform,struct,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def load(name):
    with (root/name).open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))
def checksum(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(cond,info):
    if not cond:raise ValueError(info)
def invoke(*args,cwd=None):
    t=time.perf_counter()
    with subprocess.Popen(args,cwd=cwd) as proc:
        if os.name=='nt':
            proc.wait()
            elapsed=time.perf_counter()-t
            # PROCESS_MEMORY_COUNTERS, including the high water mark even for short CLI runs.
            class Counters(ctypes.Structure):
                _fields_=[('cb',ctypes.c_uint32),('faults',ctypes.c_uint32),('peak',ctypes.c_size_t),
                          ('other',ctypes.c_size_t*7)]
            c=Counters()
            c.cb=ctypes.sizeof(c)
            need(ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(int(proc._handle)),ctypes.byref(c),c.cb),
                 'GetProcessMemoryInfo failed')
            peak=c.peak//1024
        else:
            _,status,usage=os.wait4(proc.pid,0)
            elapsed=time.perf_counter()-t
            proc.returncode=os.waitstatus_to_exitcode(status)
            peak=usage.ru_maxrss//(1024 if platform.system()=='Darwin' else 1)
        if proc.returncode:raise subprocess.CalledProcessError(proc.returncode,args)
        return elapsed,peak
def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--exe',type=Path,default=root/'lab'/('cr2c-lab.exe' if os.name=='nt' else 'cr2c-lab'))
    cli.add_argument('--samples',type=Path,default=root/'samples')
    cli.add_argument('--fetch',action='store_true',help='Fetch missing public CR2s matching the locked checksums.')
    cli.add_argument('--check-only',action='store_true')
    cli.add_argument('--one',action='store_true',help='Use the included RPU771 archive only. Not a 10-photo run.')
    cli.add_argument('--available',action='store_true',help='Diagnostic only: every present manifest input, never a target run')
    cli.add_argument('--flz-exe',type=Path,help='Windows tools/flz_file.cpp adapter')
    cli.add_argument('--modes',nargs='+',default=['pack','pack-nn'])
    cli.add_argument('--rounds',type=int,default=1)
    cli.add_argument('--out',type=Path)
    a=cli.parse_args()
    need(sum((a.one,a.available,a.fetch))<=1,'Choose only one input override')
    need(a.rounds>=1 and len(set(a.modes))==len(a.modes),'Check modes and rounds')
    need(all(re.fullmatch(r'pack(?:-[a-zA-Z0-9]+)*',m) or
             (a.flz_exe and re.fullmatch('flz[rxy]?',m)) for m in a.modes),'Expected pack[-*] or flz[rxy] with --flz-exe')
    exe=a.exe.resolve()
    manifest=load('results/base/sources.csv')
    rows=[d for d in manifest if d['name'] not in ('mRAW.CR2','sRAW.CR2')]
    need(len(rows)==10 and len({r['name'] for r in rows})==10,'Expected 10 original records')
    need(sum(int(r['bytes']) for r in rows)==307496437,'Manifest size')
    if a.available:
        missing=[r['name'] for r in rows if not (a.samples/r['name']).is_file()]
        print('DIAGNOSTIC ONLY. Missing:',missing,flush=True)
        rows=[r for r in rows if r['name'] not in missing]
        need(rows,'No samples')
    if a.one:
        rows=[d for d in rows if d['name']=='RPU771.CR2']
        need(len(rows)==1,'Missing bundled sample metadata')
    paths={}
    (root/'runs').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root/'runs') as tmp:
        for r in rows:
            name=r['name']
            need(Path(name).name==name and name.endswith('.CR2'),'Invalid sample name')
            f=(Path(tmp) if a.one else a.samples.resolve())/name
            if a.one:
                invoke(exe,'unpack',root/'lab/example/RPU771.CR2C.JPG',f)
            elif not f.exists() and a.fetch:
                f.parent.mkdir(exist_ok=True,parents=True)
                need(r['url'].startswith('https://'),'Expected HTTPS')
                with urllib.request.urlopen(r['url'],timeout=180) as stream:
                    b=stream.read(int(r['bytes'])+1)
                need(hashlib.sha256(b).hexdigest()==r['sha256'],'Source changed '+name)
                with f.open('xb') as file:file.write(b)
            need(f.is_file(),f'Missing {f}. Supply the file or add --fetch.')
            need(f.stat().st_size==int(r['bytes']) and checksum(f)==r['sha256'],'Wrong input '+name)
            print('SHA-256 PASS',name,flush=True)
            paths[name]=f
        if a.check_only:return
        base=a.out if a.out else root/'runs'/time.strftime('%Y%m%d-%H%M%S')
        base=base.resolve()
        base.mkdir(parents=True,exist_ok=False)
        meta=dict(system=platform.platform(),cpu=platform.processor(),threads=os.cpu_count(),python=platform.python_version(),
            diagnostic=a.one or a.available,sources=list(paths),modes=a.modes,rounds=a.rounds,
            env={k:v for k,v in os.environ.items() if k.startswith('CR2C_')},exe_sha256=checksum(exe))
        if a.flz_exe:meta['flz_sha256']=checksum(a.flz_exe)
        (base/'environment.json').write_text(json.dumps(meta,indent=2))
        result={m:{} for m in a.modes}
        with (base/'runs.csv').open('x',newline='',encoding='utf-8') as log:
            writer=csv.writer(log)
            writer.writerow('source mode round orig_B archive_B pack_s unpack_s orig_sha256 archive_sha256 restored_sha256 cmp pack_RSS_KiB unpack_RSS_KiB prefix_B shell_B sensor_B footer_B format_mode external_check_s'.split())
            for k in range(a.rounds):
                for i,r in enumerate(rows):
                    name=r['name']; f=paths[name]
                    original=f.read_bytes()
                    need(hashlib.sha256(original).hexdigest()==r['sha256'],'Changed input')
                    shift=(i+k)%len(a.modes)
                    for m in a.modes[shift:]+a.modes[:shift]:
                        folder=base/f'round-{k+1}'/m
                        folder.mkdir(parents=True,exist_ok=True)
                        flz=m.startswith('flz')
                        tool=a.flz_exe.resolve() if flz else exe
                        arc=folder/(f.stem+('.flz' if flz else '.CR2C.JPG'))
                        with tempfile.TemporaryDirectory(dir=base) as work:
                            restored=Path(work)/'restored.CR2'
                            enc,ep=invoke(tool,m,f,arc)
                            dec,dp=invoke(tool,'unpack',arc,restored,cwd=work)
                            start=time.perf_counter()
                            need(restored.read_bytes()==original,'Restoration mismatch '+name)
                            compare=([Path(os.environ['SystemRoot'])/'System32/fc.exe','/b'] if os.name=='nt' else ['cmp'])
                            subprocess.run([*compare,f,restored],check=True,stdout=subprocess.DEVNULL)
                            digest=checksum(restored)
                            need(digest==r['sha256'],'SHA-256 mismatch '+name)
                            arcdigest=checksum(arc)
                            n=arc.stat().st_size
                            sizes=['']*5
                            if not flz:
                                with arc.open('rb') as stream:
                                    stream.seek(-124,2)
                                    h=struct.unpack('<8s13I64s',stream.read())
                                need(h[0]==b'CR2C\r\n\x1a\n','Missing footer')
                                prefix=h[4]+h[6]
                                sizes=[prefix,h[13],n-prefix-h[13]-124,124,h[2]]
                            writer.writerow([name,m,k+1,len(original),n,enc,dec,r['sha256'],arcdigest,digest,'PASS',ep,dp,*sizes,
                                             time.perf_counter()-start])
                            print(name,m,k+1,n,round(enc,3),round(dec,3),ep,dp,flush=True)
                            log.flush()
                            previous=result[m].setdefault(name,[])
                            if previous:need(arcdigest==previous[0][3],'Non-deterministic archive '+name)
                            previous.append((n,enc,dec,arcdigest))
        total=sum(int(r['bytes']) for r in rows)
        for m,runs in result.items():
            size=sum(v[0][0] for v in runs.values())
            saved=100*(1-size/total)
            avg=statistics.mean(100*(1-runs[r['name']][0][0]/int(r['bytes'])) for r in rows)
            med=lambda i:statistics.mean(statistics.median(t[i] for t in v) for v in runs.values())
            print(m,len(rows),'files',size,'bytes',f'saved {saved:.4f}% / mean {avg:.4f}% / pack {med(1):.3f} s / unpack {med(2):.3f} s')
            print('Diagnostic / control only' if a.one or a.available or m.startswith('flz') or a.rounds<3
                  else '20% size target '+('PASS' if 5*size<4*total else 'FAIL'))
        print('Separate digiKam preview and metadata tests still required.',base)
if __name__=='__main__':main()
