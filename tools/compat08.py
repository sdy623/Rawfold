"""Read-only compatibility test: matching RAW bytes via verify. Use lab test outputs only."""
import argparse,subprocess,sys
from pathlib import Path
from paired import root,checksum,need,load
sys.path.insert(0,str(root))
from lab.raw_record import read_record

p=argparse.ArgumentParser()
p.add_argument('--bin',required=True,type=Path)
p.add_argument('--matrix',required=True,type=Path)
p.add_argument('--fuji',required=True,type=Path)
p.add_argument('--integration',required=True,type=Path)
a=p.parse_args()
def verify(binary,archive):
    r=subprocess.run([binary,'verify',archive],capture_output=True)
    need(r.returncode==0,(binary,archive,r.stderr[:200]))
portable=a.bin/'cr2c-lab.exe'
need(subprocess.check_output([portable,'--capabilities']).strip()==b'cr2c-lab4 vnni','test requires VNNI and AVX2 support')
archives=[]
for mode in ['refine','balanced']:
    codecs=set()
    for row in load('benchmarks/08/runs.csv'):
        if row['mode']==mode and row['round']=='1' and row['codec'] not in codecs:
            archive=a.matrix/'1'/mode/(row['source']+'.RAWARC.JPG')
            need(checksum(archive)==row['archive_sha256'] and read_record(archive)['kind']==3,archive)
            archives.append(archive);codecs.add(row['codec'])
    need(len(codecs)==6,codecs)
archives.extend([a.matrix/'1/general07/RPU898.NEF.RAWARC.JPG',a.fuji/'1/cal/RPU3914.RAF.RAWARC.JPG',
                 a.integration/'2/empty/independent.jpg',root/'lab/example/RPU771.CR2C.JPG'])
for name in ('cr2c-lab.exe','cr2c-avx2.exe','cr2c-vnni.exe'):
    for archive in archives:verify(a.bin/name,archive)
    print(name,len(archives),'archive verifications: 12 packet cases, 07 wrapper, calibrated RAF, two XMPs and legacy CR2 PASS',flush=True)
