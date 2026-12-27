"""Three paired Windows runs: JPEG-assisted CR3 and HEVC preview support.

Use fresh outputs under runs/. A repeated command resumes completed trials
only if the inputs, binaries, references, modes and test harness still agree.
No previous archive sizes or timings are substituted for fresh measurements.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile

import cr3_bench as bench
from cr3_bench import (REF, RESERVE, RUNS, checksum, file_times, invoke, load,
                       need, probe, read_record, regular, root, save, sha, sidecars)

REQUESTS = (1280, 16384)
HISTORY = root / 'benchmarks/cr3/profiles.csv'
MODES = ('archive', 'archive-balanced')


def references(items, lengths, rgb, heic_csv, mode):
    """JPEG controls come from the original corpus, HEIC from independent remuxes."""
    modes = {r['source']: r for r in load(REF/'modes.csv')}
    heic = {}
    if any(not lengths[item['source']] for item in items):
        for r in load(heic_csv):
            n = r['source']
            need(n not in heic and lengths.get(n) == 0, (n, 'unexpected HEVC reference'))
            heic[n] = (int(r['offset']), int(r['size']), r['track_sha256'])
            for q in REQUESTS:
                rgb[n,q] = r[f'decoded_{q}'], r[f'RGB_SHA256_{q}']
        need(len(heic) == 4, 'Need all four HEVC references')
    cached = {}
    for r in load(HISTORY):
        if r['round'] != '1' or r['status'] != 'PASS' or r['mode'] != mode:
            continue
        n = r['source']
        need(r['preview'] == r['cmp'] == 'PASS' and r['source_sha256'] == r['restored_sha256']
             and int(r['jpeg_B']) == lengths[n] and all(
                 (r[f'decoded_{q}'], r[f'RGB_SHA256_{q}']) == rgb[n,q] for q in REQUESTS), n)
        cached[n] = (r['source_sha256'], r['body_sha256'], r['jpeg_sha256'])
    for item in items:
        n = item['source']
        need(rgb[n,16384][0] == modes[n]['width']+'x'+modes[n]['height'], (n,'full size'))
        for q in REQUESTS:
            need(len(bytes.fromhex(rgb[n,q][1])) == 32, (n,q,'RGB reference'))
    return heic, cached


def preview(row, source, arc, data, rec, length, heic):
    """Test the bytes carried by the complete archive, not an extracted proxy."""
    n = row['source']
    offset, count = rec['offset'], rec['prefix_B']
    prefix = data[:count]
    row.update(prefix_B=count, prefix_sha256=sha(prefix), preview_offset=offset,
               body_sha256=sha(data[:-rec['record_B']]), jpeg_sha256='')
    if length:
        need(count == length and prefix == source[offset:offset+length]
             and prefix.startswith(b'\xff\xd8') and prefix.endswith(b'\xff\xd9'), arc)
        row.update(container='JPEG', jpeg_B=count, jpeg_sha256=row['prefix_sha256'])
    else:
        start, size, digest = heic[n]
        need(start == offset and start > 0 and 0 < size <= len(source)-start, arc)
        payload = source[start:start+size]
        need(prefix[4:8] == b'ftyp' and sha(payload) == digest and payload in prefix,
             (arc,'HEVC track must be identical'))
        row.update(container='HEIC', hevc_B=size, hevc_sha256=digest, wrapper_B=count-size)


def proof(row, history, previous, force):
    """Classify each preview comparison; never count a cached check as live."""
    n = row['source']
    ident = (row['source_sha256'], row['body_sha256'], row['prefix_sha256'])
    if previous:
        need(all(previous[k] == row[k] for k in
                 ('source_sha256','body_sha256','prefix_sha256','prefix_B','archive_B',
                  'codec','kind','preview_offset')), (n, 'nondeterministic archive body'))
    if force:
        return 'live'
    if row['variant'] == 'baseline' and history.get(n) == ident:
        return 'profiles.csv'
    if previous and previous['preview_check'] == 'live':
        return 'round1'
    return 'live'


def measure(row, p, exe, work, length, rgb, heic, history, previous, force):
    if not length and row['variant'] == 'baseline':
        # Execute and verify the original refusal (including no partial file).
        return bench.measure(row, p, exe, work, 0, rgb)
    source, stamp = p.read_bytes(), file_times(p)
    need(not sidecars(p) and sha(source) == row['source_sha256'] and
         all(row[k] == v for k, v in stamp.items()), p)
    arc = work/(p.name + ('.RAWARC.JPG' if length else '.RAWARC.HEIC'))
    row['pack_s'], row['pack_KiB'] = invoke(exe, row['mode'], p, arc)
    arc_stat = regular(arc)
    iso = work/'isolated'
    iso.mkdir()
    restored = iso/'restored.CR3'
    row['unpack_s'], row['unpack_KiB'] = invoke(exe,'unpack',arc,restored,cwd=iso)
    raw_stat = regular(restored)
    rec, data = read_record(arc), arc.read_bytes()
    need(rec and rec['filename'] == p.name and rec['source_B'] == len(source) and
         not rec['sidecars'] and rec['codec'] != 'Unknown', arc)
    digest = checksum(restored)
    need(restored.read_bytes() == source == p.read_bytes() and
         digest == row['source_sha256'] == rec['source_sha256'], restored)
    need(file_times(p) == stamp == file_times(restored) and
         all(rec[k] == v for k, v in stamp.items()), restored)
    row.update(codec=rec['codec'], kind=rec['kind'], archive_B=len(data), record_B=rec['record_B'],
               archive_sha256=sha(data), restored_sha256=digest, cmp='PASS', times='PASS')
    if rec['kind'] == 3:
        pos = rec['prefix_B']
        row['packet'] = int.from_bytes(data[pos:pos+4], 'little')
    preview(row, source, arc, data, rec, length, heic)
    row['preview_check'] = proof(row, history, previous, force)
    if row['preview_check'] == 'live':
        decoded = probe(arc)
        for q in REQUESTS:
            need(decoded[arc,q] == rgb[p.name,q], (arc, q, decoded[arc,q], rgb[p.name,q]))
    for q in REQUESTS:
        row[f'decoded_{q}'], row[f'RGB_SHA256_{q}'] = rgb[p.name,q]
    row.update(status='PASS', preview='PASS', saved_pct=100*(1-len(data)/len(source)),
               reclaimed_B=len(data)+len(source))
    for op in ('pack','unpack'):
        row[op+'_MBps'] = len(source)/row[op+'_s']/1e6
    return [(restored, raw_stat, digest), (arc, arc_stat, row['archive_sha256'])]


def trial(out, key, row, p, exe, length, rgb, heic, history, previous, force):
    result = out/(key+'.json')
    if result.exists():
        regular(result)
        done = json.loads(result.read_text(encoding='utf8'))
        expected = 'REJECT' if not length and row['variant'] == 'baseline' else 'PASS'
        need(all(done[k] == v for k,v in row.items()) and done['status'] == expected, key)
        if expected == 'PASS':
            need(done['restored_sha256'] == row['source_sha256'] and
                 done['cmp'] == done['times'] == done['preview'] == 'PASS' and
                 done['preview_check'] == proof(done,history,previous,force) and
                 all((done[f'decoded_{q}'],done[f'RGB_SHA256_{q}']) == rgb[p.name,q]
                     for q in REQUESTS), key)
        else:
            need('No suitable embedded camera JPEG' in done['reason'], key)
        return done
    need(shutil.disk_usage(out).free > RESERVE + 4*row['orig_B'], 'Insufficient scratch space')
    work = Path(tempfile.mkdtemp(prefix='scratch-'+key+'-', dir=out))
    pending = work/'measurement.json'
    try:
        copies = measure(row,p,exe,work,length,rgb,heic,history,previous,force)
        save(pending,row)
        for path, st, digest in copies:
            bench.remove_copy(path,work,st,digest)
        if copies:
            (work/'isolated').rmdir()
        pending.rename(result)
        work.rmdir()
    except BaseException as error:
        save(work/'failure.json',dict(attempt=row,error=repr(error)))
        print('FAILED; retained',work,flush=True)
        raise
    print(key,p.name,row['status'],row.get('codec',''),row.get('archive_B',''),
          row.get('preview_check',''),flush=True)
    return row


def report(out, rows, rounds):
    bench.report(out,rows,rounds)
    # Compute paired deltas on identical files, not on 23 vs 27 denominators.
    totals = []
    for variant in ('baseline','candidate'):
        subset = [r for r in rows if r['variant'] == variant]
        for label in ('JPEG','HEIC','all'):
            part = [r for r in subset if label == 'all' or r.get('container','HEIC') == label]
            if not part:
                continue
            first = [r for r in part if r['round']==1]
            source = sum(r['orig_B'] for r in first)
            occupied = sum(r.get('archive_B', r['orig_B']) for r in first)
            accepted = [r for r in first if r['status']=='PASS']
            checks = Counter(r['preview_check'] for r in part if r['status']=='PASS')
            stats = dict(variant=variant, subset=label, rounds=rounds, attempted=len(first),
                         accepted=len(accepted), source_B=source, occupied_B=occupied,
                         retained_B=sum(r['orig_B'] for r in first if r['status']=='REJECT'),
                         saved_pct=round(100*(1-occupied/source),5), over_20pct=5*occupied<4*source,
                         live_requests=2*checks['live'], cached_requests=2*(checks['profiles.csv']+checks['round1']))
            if accepted:
                for op in ('pack','unpack'):
                    sec = sum(statistics.median(r[op+'_s'] for r in part if r['source']==a['source'])
                              for a in accepted)
                    stats[op+'_s'] = round(sec,4)
                    stats[op+'_MBps'] = round(sum(a['orig_B'] for a in accepted)/sec/1e6,4)
                    peak = max(r[op+'_KiB'] for r in part if r['status']=='PASS')
                    stats[op+'_peak_MiB'] = round(peak/1024,3)
            totals.append(stats)
            print(stats)
    bench.table(out/'storage.csv',totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples',type=Path,default=root/'samples/canon10')
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--exe',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--heic-ref',type=Path,default=root/'benchmarks/cr3-jpeg/heic.csv')
    parser.add_argument('--mode',choices=MODES,default='archive')
    parser.add_argument('--probe-all',action='store_true',help='Never reuse matching preview evidence')
    parser.add_argument('--smoke',choices=('jpeg','heic'),help='Diagnostic only: first pair in this format')
    args = parser.parse_args()
    sys.stdout.reconfigure(errors='backslashreplace')
    need(os.name=='nt','Windows required')
    folder = args.samples.resolve(strict=True)
    items, lengths, rgb = bench.inputs(folder)
    rounds = 1 if args.smoke else 3
    if args.smoke:
        items = [item for item in items if bool(lengths[item['source']]) == (args.smoke=='jpeg')][:1]
        print('DIAGNOSTIC ONLY:',args.smoke)
    heic, history = references(items,lengths,rgb,args.heic_ref,args.mode)
    exes = dict(baseline=args.baseline.resolve(strict=True), candidate=args.exe.resolve(strict=True))
    hashes = {k:checksum(v) for k,v in exes.items()}
    need(args.smoke or len(set(hashes.values()))==2,'Expected distinct builds')
    for exe in exes.values():
        need(subprocess.check_output([exe,'--archive-version']).strip()==b'RARC2',exe)
    out = args.out.absolute()
    need(out.resolve()==out and RUNS in out.parents and not out.is_relative_to(folder)
         and not folder.is_relative_to(out) and ':' not in str(out.relative_to(RUNS)),out)
    scratch = 4*max(r['orig_B'] for r in items)
    need(shutil.disk_usage(root).free>RESERVE+scratch,'Need 20 GiB free plus scratch')
    print('Peak scratch budget (bytes):',scratch,flush=True)
    controls = [REF/f for f in ('inputs.csv','modes.csv','runs.csv','preview.csv')] + [HISTORY]
    if heic:
        controls.append(args.heic_ref)
    env = dict(host=platform.platform(), cpu=platform.processor(), logical=os.cpu_count(),
               python=platform.python_version(), threads=os.getenv('CR2C_THREADS'),
               encoders=hashes, script=checksum(Path(__file__)), mode=args.mode,
               references={p.name:checksum(p) for p in controls}, probe_all=args.probe_all,
               rounds=rounds, smoke=args.smoke, inputs=items)
    marker = out/'environment.json'
    if out.exists():
        need(regular(marker) and json.loads(marker.read_text(encoding='utf8'))==env,
             'Environment changed; use a new runs/ subdirectory')
    else:
        out.mkdir(parents=True)
        save(marker,env)
    import msvcrt
    with marker.open('rb') as lock:
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        rows, first = [], {}
        for n in range(1,rounds+1):
            for i,item in enumerate(items):
                name = item['source']
                for pos,v in enumerate(list(exes)[::1 if (i+n)%2 else -1],1):
                    need(checksum(exes[v])==hashes[v],v)
                    row = dict(**item,round=n,position=pos,variant=v,mode=args.mode)
                    key = f'{n}-{i+1:02}-{pos}-{v}'
                    row = trial(out,key,row,folder/name,exes[v],lengths[name],rgb,heic,history,
                                first.get((v,name)),args.probe_all)
                    rows.append(row)
                    if n==1:
                        first[v,name] = row
        report(out,rows,rounds)


if __name__=='__main__':
    main()
