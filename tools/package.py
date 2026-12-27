"""Build a fresh, relocatable Windows Rawfold folder. No install/registry changes."""
import os,shutil,subprocess,sys,argparse,hashlib,csv
from pathlib import Path
from importlib.metadata import distribution
from PySide6.QtWidgets import QApplication

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from lab.app_version import DISPLAY_VERSION
from windows_freeze import resources,freeze
from windows_inputs import inputs, check, SAMPLE

p=argparse.ArgumentParser()
p.add_argument('name',help='New folder under build/')
p.add_argument('--stage',help='Use an isolated tools/build.py --stage for all three CPU variants')
p.add_argument('--onefile',action='store_true',help='Also build the standalone GUI with its own embedded engines')
p.add_argument('--bench-head',action='store_true',help='Use committed offline measurement readers, not local work in progress')
args=p.parse_args()
name=args.name
cores=root/'build'
if args.stage:
    if not args.stage.isascii() or not args.stage.replace('-','').isalnum():p.error('Use an alphanumeric stage name')
    cores/=args.stage
if not name.isascii() or not name.replace('-','').isalnum() or sys.platform!='win32':
    raise ValueError('Windows only; expected new alphanumeric folder name')
os.chdir(root)
pins=inputs()
for key,expected in pins.items():
    check((root/'lab' if key==SAMPLE else cores/'windows')/key,expected)
dest=root/'build'/name
dest.mkdir(exist_ok=False)
os.environ['PYINSTALLER_CONFIG_DIR']=str(dest/'cache')
app=QApplication([])
resources(dest)
freeze(root,dest)
folder=dest/'dist'/'Rawfold'
bin=folder/'bin';bin.mkdir()
for key in pins:
    if key.endswith('.dll'):shutil.copy2(cores/'windows'/key,bin/key)
for isa in ('portable','avx2','vnni'):
    source=cores/('windows' if isa=='portable' else 'windows-'+isa)/'cr2c-lab.exe'
    shutil.copy2(source,bin/('cr2c-lab.exe' if isa=='portable' else 'cr2c-'+isa+'.exe'))
for name in ('Unpack','PreviewOnly','Check','SelfTest'):
    body=(root/'lab'/(name+'.cmd')).read_text(encoding='ascii')
    body=body.replace(' pack ',' archive-fast ').replace(' pack-nn ',' archive-nn ')
    body=body.replace('CR2C.JPG archives','CR2C.JPG, RAWARC.JPG or RAWARC.HEIC archives')
    (bin/(name+'.cmd')).write_text(body,encoding='ascii',newline='\r\n')
template=(root/'lab/Pack-NN.cmd').read_text().replace('Canon EOS CR2','camera RAW')
jobs={'Pack':'archive-fast','Pack-NN':'archive-nn','Archive':'archive'}
jobs.update({'Pack-'+cmd:'archive-'+cmd for cmd in ('max','swift','balanced','refine')})
for name,profile in jobs.items():
    body=template.replace(' pack-nn ',' '+profile+' ')
    (bin/(name+'.cmd')).write_text(body,encoding='ascii',newline='\r\n')
shutil.copytree(root/'lab/licenses',folder/'licenses')
shutil.copy2(root/'LICENSE',folder/'LICENSE.txt')
# Carry an offline, optional Codex skill; never include caches or feedback files.
for rel in ('SKILL.md','agents/openai.yaml','scripts/rawfold_feedback.py'):
    target=folder/'Skills/rawfold-report'/rel
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(root/'skills/rawfold-report'/rel,target)
sample='RPU771.CR2C.JPG'
(bin/'example').mkdir()
shutil.copy2(root/'lab/example'/sample,bin/'example'/sample)
# Optional second *real* trial, bound to the exact tested CC0 camera file.
trial='RPU898.NEF.RAWARC.JPG'
source=cores/'example'/trial
if source.is_file():
    with (root/'benchmarks/08/runs.csv').open(encoding='utf8') as f:
        expected=next(r for r in csv.DictReader(f) if r['source']=='RPU898.NEF' and r['mode']=='refine' and r['round']=='1')
    if hashlib.sha256(source.read_bytes()).hexdigest()!=expected['archive_sha256']:
        raise ValueError('Unapproved trial archive')
    subprocess.run([bin/'cr2c-lab.exe','verify',source],check=True)
    shutil.copy2(source,bin/'example'/trial)
fmt=(root/'FORMAT-LAB.md').read_text(encoding='utf8').replace('](benchmarks/','](Bench/benchmarks/')
(folder/'FORMAT-LAB.md').write_text(fmt,encoding='utf8')
guide=(root/'lab/STUDIO.md').read_text(encoding='utf8').replace('../benchmarks/18/BENCHMARK.md','BENCHMARK.md')
(folder/'STUDIO.md').write_text(guide,encoding='utf8')
# Bench is isolated from the app and never required by the decoder. Only
# ship explicit code, manifests and measurements, not the benchmark photos.
bench=folder/'Bench'
for rel in ('tools/canon10.py','tools/benchmark_figures.py','docs/savings-10.svg','docs/savings-10-zh.svg',
            'tools/cr3_audit.py','tools/cr3_jpeg_audit.py','tools/cr3_bench.py','tools/cr3_jpeg_bench.py',
            'tools/cr3_parts.py','tools/cr3_test.py','lab/photo_exif.py','FORMAT-LAB.md','docs/BUILD.md',
            'docs/cr3-18.svg','docs/cr3-18-zh.svg','benchmarks/18/BENCHMARK.md',
            'docs/canon-10.svg','docs/canon-10-zh.svg','tools/audit_studio08.py','tools/brand_benchmark.py','tools/fuji_guidance.py','tools/cameras08.py','tools/release08_check.py','lab/studio_proof.py',
            'tools/release_benchmark.py','tools/digikam92.py','tools/paired.py','lab/raw_record.py','lab/studio_i18n.py',
            'results/base/sources.csv','results/base/previews-5D3.csv','evidence/fixed5d3/proof/runs.csv',
            'benchmarks/07/cameras.csv','benchmarks/07/environment.json','benchmarks/07/runs.csv',
            'benchmarks/07/summary.csv','benchmarks/07/preview.csv','benchmarks/07/BENCHMARK.md',
            'benchmarks/07/record07-final.log','benchmarks/07/vault07r-races.log'):
    (bench/rel).parent.mkdir(parents=True,exist_ok=True)
    if args.bench_head and rel.startswith('tools/'):
        (bench/rel).write_bytes(subprocess.check_output(['git','show','HEAD:'+rel],cwd=root))
    else:
        shutil.copy2(root/rel,bench/rel)
for group in ('','fuji','regression'):
    for filename in ('runs.csv','preview.csv','environment.json','summary.csv'):
        rel=Path('benchmarks/08')/group/filename
        (bench/rel).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(root/rel,bench/rel)
for filename in ('inputs.csv','guidance.csv','conformance.csv','BENCHMARK.md','xmp-final.log','races.log'):
    rel=Path('benchmarks/08')/filename
    shutil.copy2(root/rel,bench/rel)
for filename in ('inputs.csv','modes.csv','runs.csv','preview.csv','environment.json','summary.csv',
                 'rejections.log','compat.log','BENCHMARK.md','regression/environment.json','regression/summary.csv',
                 'regression/runs.csv','regression/preview.csv'):
    rel=Path('benchmarks/10')/filename
    (bench/rel).parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(root/rel,bench/rel)
studies={
    'cr3':('README.md','cross.csv','first.csv','profiles.csv','ratio.csv','savings.svg','stats.csv'),
    'cr3-jpeg':('README.md','auxiliary.csv','bayer-sample.csv','heic.csv','idct.csv','online-sample.csv',
                'parts.csv','phase-ablation.csv','tiles.json','wavelet.csv','guards/bayer2.json',
                'guards/hdr3.json','guards/hdrGui.json','guards/wave2.json',
                *(stage+'/'+f for stage in ('cell','phase')
                  for f in ('environment.json','runs.csv','storage.csv','summary.csv')))
}
for study,files in studies.items():
    for filename in files:
        rel=Path('benchmarks')/study/filename
        (bench/rel).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(root/rel,bench/rel)
report=(bench/'benchmarks/18/BENCHMARK.md').read_text(encoding='utf8')
report=report.replace('](../../docs/','](Bench/docs/').replace('](../','](Bench/benchmarks/')
(folder/'BENCHMARK.md').write_text(report,encoding='utf8')
if subprocess.check_output([bin/'cr2c-lab.exe','--archive-version']).strip()!=b'RARC2':
    raise RuntimeError('Use a current RARC2 core')
subprocess.run([sys.executable,'-B','tools/release_benchmark.py','--step','audit',
                '--out','benchmarks/07'],check=True,cwd=bench)
subprocess.run([sys.executable,'-B','tools/release_benchmark.py','--step','audit',
                '--out','benchmarks/08/regression'],check=True,cwd=bench)
for task,extra in (('audit',[]),('conformance',[]),('audit',['--fuji'])):
    subprocess.run([sys.executable,'-B','tools/brand_benchmark.py','--step',task,
                    '--out','benchmarks/08'+('/fuji' if extra else ''),*extra],check=True,cwd=bench)
subprocess.run([sys.executable,'-B','tools/canon10.py','audit','--out','benchmarks/10'],check=True,cwd=bench)
subprocess.run([sys.executable,'-B','tools/release_benchmark.py','--step','audit','--out','benchmarks/10/regression'],check=True,cwd=bench)
subprocess.run([sys.executable,'-B','tools/benchmark_figures.py'],check=True,cwd=bench)
for audit in ('cr3_audit.py','cr3_jpeg_audit.py'):
    subprocess.run([sys.executable,'-B','tools/'+audit],check=True,cwd=bench)
licenses=folder/'licenses'
shutil.copy2(Path(sys.base_prefix)/'LICENSE.txt',licenses/'Python.txt')
notices=[]
for lib in ('PySide6-Essentials','shiboken6','pyinstaller'):
    d=distribution(lib)
    notices.append(f"{lib} {d.version}: {d.metadata.get('License-Expression') or d.metadata.get('License')}")
    for f in d.files or []:
        if '.dist-info/licenses/' in str(f) or str(f).lower().endswith('license.txt'):
            target=licenses/lib/f.name
            target.parent.mkdir(exist_ok=True)
            shutil.copy2(d.locate_file(f),target)
(licenses/'GUI.txt').write_text('\n'.join(notices)+'\nRawfold '+DISPLAY_VERSION+' for Windows x64. GPL-3.0-only (see LICENSE.txt). Qt DLLs dynamically loaded.\n'
   'Qt and Qt for Python: https://code.qt.io/cgit/pyside/pyside-setup.git/ and https://code.qt.io/cgit/qt/qtbase.git/\n'
   'GNU LGPL v3: LGPL-3.0-only.txt; GNU GPL v3: gcc-libs/COPYING3.\n'
   'Matching upstream sources: https://download.qt.io/official_releases/QtForPython/ and https://download.qt.io/official_releases/qt/\n',encoding='utf-8')
if args.onefile:
    freeze(root,dest,folder)
print(folder,flush=True)
