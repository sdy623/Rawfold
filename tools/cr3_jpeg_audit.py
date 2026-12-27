"""Reconcile saved CR3 results without any RAW files or installed decoders."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path
import statistics

REF = Path(__file__).resolve().parents[1] / 'benchmarks'


def read(path):
    with path.open(newline='', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def check(ok, key):
    if not ok:
        raise ValueError(key)


def study(stage, folder, inputs, before, heic, modes):
    trials = read(folder/'runs.csv')
    index = {(r['source'], r['variant'], int(r['round'])): r for r in trials}
    check(len(index) == len(trials) == 27*2*3, 'expected three full pairs')
    storage = {(r['variant'], r['subset']): r for r in read(folder/'storage.csv')}
    quality = {(r['variant'], r['quality']): r for r in read(folder/'summary.csv') if r['series']=='all'}
    result = {}
    for variant in ('baseline','candidate'):
        for i,(name,src) in enumerate(inputs.items()):
            first = index[name,variant,1]
            for n in range(1,4):
                r = index[name,variant,n]
                key = (stage,name,variant,n)
                check(src['sha256'] == r['source_sha256'] and src['camera']==r['camera'] and
                      r['quality']==modes[name]['quality'] and r['mode']=='archive', key)
                check(int(r['position']) == 1+int(bool((n+i)%2) == (variant=='candidate')), key)
                orig = int(r['orig_B'])
                check(orig == int(before[name]['orig_B']) and float(r['pack_s'])>0, key)
                if variant=='baseline' and name in heic:
                    check(r['status']=='REJECT' and not r['archive_B'] and
                          'No suitable embedded camera JPEG' in r['reason'], key)
                    continue
                check(r['status']==r['times']==r['preview']==r['cmp']=='PASS' and
                      r['source_sha256']==r['restored_sha256'] and r['kind']=='3', key)
                check(all(r[k]==first[k] for k in ('codec','packet','prefix_sha256','archive_B',
                      'orig_B','body_sha256','created','modified','attributes')), key)
                check(int(r['reclaimed_B']) == orig+int(r['archive_B']) and
                      int(r['archive_B']) > int(r['prefix_B'])+int(r['record_B']), key)
                for op in ('pack','unpack'):
                    check(float(r[op+'_s'])>0 and int(r[op+'_KiB'])>0 and
                          abs(float(r[op+'_MBps'])*float(r[op+'_s'])*1e6-orig)<0.01, key)
                raw = r['quality']=='RAW'
                base = '23' if raw else '9'
                alt = '24' if raw else ('11' if stage=='phase' else '10')
                if name in heic:
                    ref = heic[name]
                    check(r['container']=='HEIC' and r['packet']==base and
                          r['hevc_sha256']==ref['track_sha256'] and r['preview_offset']==ref['offset']
                          and r['hevc_B']==ref['size'] and int(r['prefix_B'])-int(ref['size'])
                          ==int(r['wrapper_B'])==(1541 if r['camera']=='EOS R5 Mark II' else 1014), key)
                else:
                    ref = before[name]
                    check(r['container']=='JPEG' and r['prefix_sha256']==ref['jpeg_sha256'] and
                          r['prefix_B']==ref['jpeg_B'] and r['packet'] in (base,alt), key)
                    check(int(r['archive_B'])<=int(ref['archive_B']), key)
                    if variant=='baseline':
                        check(r['packet']==base and r['body_sha256']==ref['body_sha256'], key)
                for size in ('1280','16384'):
                    for prefix in ('decoded_','RGB_SHA256_'):
                        check(r[prefix+size]==ref[prefix+size],key)
                check(r['decoded_16384']==modes[name]['width']+'x'+modes[name]['height'],key)
                if variant=='candidate':
                    check(r['preview_check']==('live' if n==1 else 'round1'),key)
                    result[name] = r
        for subset in ('JPEG','HEIC','all','RAW','CRAW'):
            rows = [index[x,variant,1] for x in inputs if subset in
                    ('all', 'HEIC' if x in heic else 'JPEG', modes[x]['quality'])]
            accepted = [r for r in rows if r['status']=='PASS']
            whole = subset in ('JPEG','HEIC','all')
            summary = (storage if whole else quality)[variant, subset]
            source = sum(int(r['orig_B']) for r in (rows if whole else accepted))
            kept = sum(int(r['archive_B'] or r['orig_B']) for r in (rows if whole else accepted))
            check(len(rows)==int(summary['attempted']) and len(accepted)==int(summary['accepted'])
                  and int(summary['source_B'])==source and int(summary['rounds'])==3
                  and int(summary['occupied_B' if whole else 'archive_B'])==kept
                  and float(summary['saved_pct'])==round(100*(1-kept/source),5), summary)
            if not accepted:
                continue
            for op in ('pack','unpack'):
                t = sum(statistics.median(float(index[r['source'],variant,n][op+'_s'])
                                          for n in (1,2,3)) for r in accepted)
                peak = max(int(index[r['source'],variant,n][op+'_KiB']) for r in accepted for n in (1,2,3))
                check(round(t,4)==float(summary[op+'_s']) and round(peak/1024,3)==float(summary[op+'_peak_MiB'])
                      and round(sum(int(r['orig_B']) for r in accepted)/1e6/t,4)==float(summary[op+'_MBps']), summary)
    original = sum(int(r['orig_B']) for r in result.values())
    archive = sum(int(r['archive_B']) for r in result.values())
    check(original==696867144 and len(result)==27, stage)
    print(stage, original, '->', archive, f'{100*(1-archive/original):.5f}%',
          'further bytes required:',max(0,archive-(4*original-1)//5), Counter(r['packet'] for r in result.values()))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for s in ('cell','phase'):
        p.add_argument('--'+s, type=Path, default=REF/'cr3-jpeg'/s)
    p.add_argument('--parts', type=Path, default=REF/'cr3-jpeg/parts.csv')
    args = p.parse_args()
    inputs = {r['name']:r for r in read(REF/'10/inputs.csv') if r['name'].endswith('.CR3')}
    modes = {r['source']:r for r in read(REF/'10/modes.csv')}
    heic = {r['source']:r for r in read(REF/'cr3-jpeg/heic.csv')}
    before = {r['source']:r for r in read(REF/'cr3/profiles.csv') if
              r['variant']=='candidate' and r['mode']=='archive' and r['round']=='1'}
    check(len(inputs)==27 and set(inputs)==set(before) and len(heic)==4 and
          heic.keys()=={n for n in inputs if before[n]['status']=='REJECT'}, 'historical coverage')
    tiles=json.loads((REF/'cr3-jpeg/tiles.json').read_text(encoding='utf8'))
    check(len(tiles)==4 and {r['source'] for r in tiles}==heic.keys(),'HEVC controls')
    for row in tiles:
        name=row['source']
        n,h=(24,960) if inputs[name]['camera']=='EOS R5 Mark II' else (12,1024)
        frames=row['ffmpeg_tile_sha256']
        check(heic[name]['track_sha256']==row['track'] and len(frames)==n and
              all(size==2048*h*4 and len(bytes.fromhex(digest))==32 for size,digest in frames), name)
    cell, phase = (study(s, getattr(args,s), inputs, before, heic, modes) for s in ('cell','phase'))
    for name in inputs:
        if name in heic or modes[name]['quality']=='RAW':
            check(cell[name]['body_sha256']==phase[name]['body_sha256'],name)
    rows=read(args.parts)
    check(len(rows)==27 and {r['source'] for r in rows}==inputs.keys(), 'packet breakdown')
    fields=('prefix_B','header_directory_B','shell_B','aux_B','main_B','record_B')
    for row in rows:
        name=row['source']
        result=phase[name]
        check(all(row[k]==result[k] for k in
                  ('body_sha256','archive_B','packet','prefix_B','record_B')),name)
        check(sum(int(row[k]) for k in fields)==int(row['archive_B']) and
              0<=int(row['selected'])<=int(row['eligible']) and
              (int(row['selected'])>0)==(row['packet'] in ('11','24')),name)
    print('Final engine, same bodies:',{k:sum(int(r[k]) for r in rows) for k in fields})
    aux=read(REF/'cr3-jpeg/auxiliary.csv')
    check(len(aux)==13 and {r['source'] for r in aux}==
          {n for n in inputs if n not in heic and modes[n]['quality']=='RAW'}, 'auxiliary controls')
    parts={r['source']:r for r in rows}
    for r in aux:
        check(r['exact']=='PASS' and int(r['base_B'])+4==int(parts[r['source']]['aux_B']), r['source'])
    print('PASS: 324 attempts; only JPEG C-RAW bodies may differ. Table checks, not live decodes.')


if __name__=='__main__':
    main()
