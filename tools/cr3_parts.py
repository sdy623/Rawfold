"""Measure actual CRX packet components on the locked 27 (not a timed study).

Run the Windows archive proof, then compare the packet body with a complete
paired run. Keep only verified measurements. Count the prefix and trailer once.
"""
import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

from cr3_bench import (RUNS, RESERVE, checksum, file_times, inputs, load, need, read_record, regular,
                       remove_copy, save, sha, table, target_name)
from lab.raw_record import _boxes


def split(data, source, rec):
    p = rec['prefix_B']
    packet, off, removed, width, height, tracks, z, directory = struct.unpack_from('<8I',data,p)
    need(tracks==2 and off==rec['offset'] and removed>0, 'unexpected CRX layout')
    # The locked set has one auxiliary track, with a single tile, before the
    # main track. Read and check both CMP1 geometries, not camera/model names.
    bands = []
    for track in _boxes(next(_boxes(memoryview(source), b'moov')), b'trak'):
        for tag in (b'mdia',b'minf',b'stbl',b'stsd'):
            track=next(_boxes(track,tag))
        entry=next(_boxes(track[8:],b'CRAW'),b'')
        if entry[78:80]!=b'\0\1':
            continue
        cmp=next(_boxes(entry[82:],b'CMP1'))
        w,h,tw,th=struct.unpack_from('>4I',cmp,8)
        levels=cmp[26]&15
        need(th==h and levels in (0,3) and (not bands or (width,height)==(w,h)), 'CMP1')
        bands.append(4*(1+3*levels)*((w+tw-1)//tw))
    need(len(bands)==2 and sum(bands)*8==directory, 'band counts')
    header=32+directory
    p+=z+header
    start=p
    mask=0
    wave=packet in (9,10,11)
    for i,nb in enumerate(bands):
        if i==1:
            aux=p-start
            if packet in (10,11):
                size=(nb+7)//8
                mask=int.from_bytes(data[p:p+size],'little')
                p+=size
        for _ in range(nb if wave else 1):
            n,=struct.unpack_from('<I',data,p)
            p+=4
            if i==1 and packet==24:
                mask=int.from_bytes(data[p:p+3],'little')
            p+=n
    need(p+rec['record_B']==len(data) and mask.bit_length()<=(bands[-1] if wave else 24), 'length')
    return dict(prefix_B=rec['prefix_B'],header_directory_B=header,shell_B=z,aux_B=aux,
                main_B=p-start-aux,record_B=rec['record_B'],selected=mask.bit_count(),
                eligible=bands[-1] if wave else 24)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('samples','exe','out','reference'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--decoder', type=Path,
                        help='Also unpack each archive with this release engine and check bytes and file information')
    a=parser.parse_args()
    out=a.out.absolute()
    folder=a.samples.resolve(strict=True)
    exe=a.exe.resolve(strict=True)
    signature=checksum(exe)
    decoder=a.decoder.resolve(strict=True) if a.decoder else None
    decoder_signature=checksum(decoder) if decoder else None
    need(out.resolve()==out and RUNS in out.parents and not out.is_relative_to(folder)
         and not folder.is_relative_to(out) and ':' not in str(out.relative_to(RUNS)),out)
    items,_,_=inputs(folder)
    if a.reference.is_dir():
        first=[json.loads(p.read_text(encoding='utf8')) for p in a.reference.glob('1-*-candidate.json')]
    else:
        first=[r for r in load(a.reference.resolve(strict=True)) if
               r['round']=='1' and r['variant']=='candidate']
    ref={r['source']:r for r in first}
    need(len(ref)==len(first)==len(items)==27,'missing paired records')
    out.mkdir(parents=True)
    rows=[]
    for item in items:
        name=item['source']
        r=ref[name]
        p=folder/name
        need(shutil.disk_usage(out).free>RESERVE+4*item['orig_B'] and checksum(exe)==signature, p)
        work=Path(tempfile.mkdtemp(prefix='scratch-',dir=out))
        arc=work/target_name(p,'pack')
        log=subprocess.check_output([exe,'archive',p,arc],cwd=work)
        need(all(v in log for v in (b'cmp=PASS',b'checked=PASS',b'byte-verified')),log)
        st=regular(arc)
        rec=read_record(arc)
        data=arc.read_bytes()
        digest=sha(data)
        source=p.read_bytes()
        body=sha(data[:-rec['record_B']])
        need(rec['source_sha256']==r['restored_sha256']==item['source_sha256']==sha(source)
             and r['body_sha256']==body and int(r['archive_B'])==len(data)
             and all(rec[k]==v==item[k] for k,v in file_times(p).items())
             and digest.encode() in log, name)
        fields=split(data,source,rec)
        need(sum(v for k,v in fields.items() if k.endswith('_B'))==len(data),name)
        row=dict(source=name,packet=r['packet'],archive_B=len(data),**fields,
                 body_sha256=body,archive_sha256=digest,engine_sha256=signature)
        if decoder:
            restored=work/'restored.CR3'
            need(checksum(decoder)==decoder_signature, decoder)
            subprocess.run([decoder,'unpack',arc,restored],cwd=work,check=True,stdout=subprocess.PIPE)
            restored_stat=regular(restored)
            restored_hash=checksum(restored)
            need(restored.read_bytes()==source==p.read_bytes() and
                 restored_hash==item['source_sha256'] and checksum(arc)==digest and
                 file_times(restored)==file_times(p) and
                 all(item[k]==v for k,v in file_times(restored).items()), name)
            row.update(decoder_sha256=decoder_signature,restored_sha256=restored_hash,cmp='PASS',times='PASS')
        save(out/(name+'.json'),row)
        if decoder:
            remove_copy(restored,work,restored_stat,restored_hash)
        remove_copy(arc,work,st,digest)
        work.rmdir()
        rows.append(row)
        print(name,rec['codec'],fields['selected'],fields['eligible'],flush=True)
    table(out/'parts.csv',rows)
    print({k:sum(row[k] for row in rows) for k in rows[0] if k.endswith('_B')})


if __name__=='__main__':
    main()
