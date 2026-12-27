"""Windows paired CR3 benchmark. Re-run the same command to resume.

python -B tools/cr3_bench.py --samples samples/canon10 --baseline OLD.exe \
    --exe NEW.exe --mode archive-balanced --out runs/Cr3Study

Requires the Canon 10 tables and digiKam 9.2 (tools/digikam92.py). The frozen
ExifTool JPEG lengths and digiKam RGB hashes are independent preview controls;
no archived sizes or timings are reused. A failed trial retains its files.
"""
import argparse
import csv
import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import statistics
import subprocess
import sys
import tempfile
import time

from canon10 import (audit, checksum, file_times, invoke, load, need, probe,
                     read_record, root, sidecars, sources, target_name)


REF = root / 'benchmarks/10'
RUNS = root / 'runs'
RESERVE = 20 * 1024**3


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inputs(folder):
    print('Checking historical reference tables ONLY:', flush=True)
    audit(REF)
    tags = {r['source']: r for r in load(REF / 'modes.csv')}
    sizes = {r['source']: int(r['jpeg_B'] or 0) for r in load(REF / 'runs.csv')}
    rgb = {(r['source'], int(r['request'])): (r['decoded'], r['reference_RGB_SHA256'])
           for r in load(REF / 'preview.csv')}
    items = []
    for r in sources():
        name = r['name']
        if not name.endswith('.CR3'):
            continue
        p = folder / name
        need(p.resolve(strict=True) == p and not sidecars(p) and checksum(p) == r['sha256'], p)
        items.append(dict(source=name, camera=r['camera'], series=r['series'],
                          quality=tags[name]['quality'], source_sha256=r['sha256'],
                          orig_B=p.stat().st_size, **file_times(p)))
    size = sum(r['orig_B'] for r in items)
    need(len(items) == 27 and size == 696867144, 'Expected the complete CR3 set')
    print('Current CR3 inputs: 27 SHA-256 PASS,', size, 'bytes', flush=True)
    return items, sizes, rgb


def regular(p):
    st = p.lstat()
    need(stat.S_ISREG(st.st_mode) and not st.st_file_attributes & 1024
         and st.st_nlink == 1 and p.resolve(strict=True) == p, p)
    return st


def remove_copy(p, work, before, digest):
    """Delete only this newly created copy, via the same exclusive handle checked."""
    import msvcrt
    need(p.is_relative_to(work) and work.is_relative_to(RUNS) and regular(p), p)
    k = c.WinDLL('kernel32', use_last_error=True)
    create = k.CreateFileW
    create.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
    create.restype = w.HANDLE
    h = create(str(p), 0x80010000, 0, None, 3, 0x00200000, None)  # read + delete, no sharing
    if h == c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    with os.fdopen(msvcrt.open_osfhandle(h, os.O_RDONLY | os.O_BINARY), 'rb') as f:
        handle = w.HANDLE(h)
        streams = c.create_string_buffer(1024)
        if not k.GetFileInformationByHandleEx(handle, 7, streams, len(streams)):
            raise c.WinError(c.get_last_error())
        need(streams.raw[:4] == bytes(4) and c.wstring_at(c.addressof(streams)+24, 7) == '::$DATA', p)
        now = os.fstat(f.fileno())
        need(os.path.samestat(before, now) and now.st_nlink == 1 and
             all(getattr(before, key) == getattr(now, key) for key in
                 ('st_size', 'st_mtime_ns', 'st_birthtime_ns', 'st_file_attributes')) and
             hashlib.file_digest(f, 'sha256').hexdigest() == digest, p)
        delete = w.BOOL(1)
        if not k.SetFileInformationByHandle(handle, 4, c.byref(delete), c.sizeof(delete)):
            raise c.WinError(c.get_last_error())


def save(p, data):
    with p.open('x', encoding='utf8') as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())


def measure(row, p, exe, work, jpg_size, refs):
    source = p.read_bytes()
    stamp = file_times(p)
    need(not sidecars(p) and sha(source) == row['source_sha256'] and
         all(row[k] == v for k, v in stamp.items()), p)
    arc = work / target_name(p, 'pack')
    if not jpg_size:
        # Still execute every missing-preview case. Do not count a crash or
        # an unrelated refusal as an expected unsupported input.
        t = time.perf_counter()
        proc = subprocess.run([exe, row['mode'], p, arc], capture_output=True)
        reason = proc.stderr.decode(errors='replace').strip()
        row.update(pack_s=time.perf_counter()-t, reason=reason)
        need(proc.returncode == 1 and not list(work.iterdir()) and
             'No suitable embedded camera JPEG' in reason, (p, proc.returncode, reason))
        need(file_times(p) == stamp and checksum(p) == row['source_sha256'], p)
        row.update(status='REJECT', reclaimed_B=0)
        return []

    row['pack_s'], row['pack_KiB'] = invoke(exe, row['mode'], p, arc)
    arc_stat = regular(arc)
    iso = work / 'isolated'
    iso.mkdir()
    restored = iso / 'restored.CR3'
    row['unpack_s'], row['unpack_KiB'] = invoke(exe, 'unpack', arc, restored, cwd=iso)
    raw_stat = regular(restored)
    rec = read_record(arc)
    data = arc.read_bytes()
    need(rec and rec['filename'] == p.name and rec['source_B'] == len(source) and
         rec['prefix_B'] == jpg_size and not rec['sidecars'], arc)
    rawsha = checksum(restored)
    need(restored.read_bytes() == source == p.read_bytes() and
         rawsha == row['source_sha256'] == rec['source_sha256'], restored)
    need(file_times(p) == stamp == file_times(restored) and
         all(rec[k] == v for k, v in stamp.items()), restored)
    jpg = data[:jpg_size]
    start = rec['offset']
    need(jpg == source[start:start+jpg_size] and jpg.startswith(b'\xff\xd8') and
         jpg.endswith(b'\xff\xd9'), arc)
    decoded = probe(arc)
    for request in (1280, 16384):
        need(decoded[arc, request] == refs[p.name, request], (arc, request, decoded))
        row[f'decoded_{request}'], row[f'RGB_SHA256_{request}'] = decoded[arc, request]
    row.update(status='PASS', cmp='PASS', times='PASS', preview='PASS',
               codec=rec['codec'], kind=rec['kind'], archive_B=len(data), jpeg_B=jpg_size,
               record_B=rec['record_B'], archive_sha256=sha(data), restored_sha256=rawsha,
               body_sha256=sha(data[:-rec['record_B']]), jpeg_sha256=sha(jpg),
               saved_pct=100*(1-len(data)/len(source)), reclaimed_B=len(data)+len(source))
    for op in ('pack', 'unpack'):
        row[op+'_MBps'] = len(source)/row[op+'_s']/1e6
    return [(restored, raw_stat, rawsha), (arc, arc_stat, row['archive_sha256'])]


def trial(out, key, row, p, exe, jpg_size, refs):
    result = out / (key+'.json')
    if result.exists():
        regular(result)
        done = json.loads(result.read_text(encoding='utf8'))
        need(all(done[k] == v for k, v in row.items()) and
             done['status'] == ('PASS' if jpg_size else 'REJECT'), key)
        if jpg_size:
            need(done['cmp'] == done['times'] == done['preview'] == 'PASS' and
                 done['restored_sha256'] == row['source_sha256'] and done['jpeg_B'] == jpg_size and
                 all((done[f'decoded_{q}'], done[f'RGB_SHA256_{q}']) == refs[p.name, q]
                     for q in (1280, 16384)), key)
        return done
    need(shutil.disk_usage(out).free > RESERVE + 4*row['orig_B'], 'Insufficient scratch space')
    work = Path(tempfile.mkdtemp(prefix='scratch-'+key+'-', dir=out))
    pending = work / 'measurement.json'
    try:
        copies = measure(row, p, exe, work, jpg_size, refs)
        save(pending, row)
        for path, st, digest in copies:
            remove_copy(path, work, st, digest)
        if copies:
            (work / 'isolated').rmdir()
        pending.rename(result)
        work.rmdir()
    except BaseException as e:
        save(work / 'failure.json', dict(attempt=row, error=repr(e)))
        print('FAILED; retained', work, flush=True)
        raise
    print(key, row['source'], row['status'], row.get('codec', ''), row.get('archive_B', ''), flush=True)
    return row


def table(path, rows):
    # Publish only complete tables, and never clobber an earlier run.
    import io
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, dict.fromkeys(k for r in rows for k in r), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    data = out.getvalue().encode('utf8')
    if path.exists():
        need(regular(path) and path.read_bytes() == data, path)
    else:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        Path(f.name).rename(path)


def report(out, rows, rounds):
    table(out / 'runs.csv', rows)
    groups = {}
    for row in rows:
        key = row['source'], row['variant']
        groups.setdefault(key, []).append(row)
    for g in groups.values():
        need(len(g) == rounds and all(len({r.get(k) for r in g}) == 1 for k in
             ('status', 'codec', 'archive_B', 'body_sha256', 'jpeg_sha256')), g[0]['source'])
    summary = []
    for series in ('all', 'EOS R', 'DSLR'):
        for quality in ('all', 'RAW', 'CRAW'):
            for variant in ('baseline', 'candidate'):
                cases = [g for g in groups.values() if g[0]['variant'] == variant and
                         series in ('all', g[0]['series']) and quality in ('all', g[0]['quality'])]
                if not cases:
                    continue
                passed = [g for g in cases if g[0]['status'] == 'PASS']
                s = dict(series=series, quality=quality, variant=variant, mode=cases[0][0]['mode'],
                         rounds=rounds, attempted=len(cases), accepted=len(passed),
                         attempted_B=sum(g[0]['orig_B'] for g in cases))
                if passed:
                    a = sum(g[0]['orig_B'] for g in passed)
                    b = sum(g[0]['archive_B'] for g in passed)
                    s.update(source_B=a, archive_B=b, saved_pct=round(100*(1-b/a), 5),
                             mean_pct=round(statistics.mean(g[0]['saved_pct'] for g in passed), 5))
                    for op in ('pack', 'unpack'):
                        sec = sum(statistics.median(r[op+'_s'] for r in g) for g in passed)
                        peak = max(r[op+'_KiB'] for g in passed for r in g)
                        s.update({op+'_s': round(sec, 4), op+'_MBps': round(a/sec/1e6, 4),
                                  op+'_peak_MiB': round(peak/1024, 3)})
                summary.append(s)
                if series == quality == 'all':
                    print(s)
    table(out / 'summary.csv', summary)
    print('Verified copies reclaimed (bytes):', sum(r['reclaimed_B'] for r in rows),
          'free GiB:', round(shutil.disk_usage(out).free/1024**3, 2))
    for p in out.glob('scratch-*'):
        print('Retained incomplete attempt:', p)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--samples', type=Path, default=root/'samples/canon10')
    cli.add_argument('--baseline', type=Path)
    cli.add_argument('--exe', type=Path)
    cli.add_argument('--mode', choices=('archive', 'archive-balanced'), default='archive-balanced')
    cli.add_argument('--baseline-mode', choices=('archive', 'archive-balanced'),
                     help='Compare different profiles; default is the same mode as --exe')
    cli.add_argument('--out', type=Path)
    cli.add_argument('--audit', action='store_true', help='Only verify all 27 inputs')
    cli.add_argument('--smoke', action='store_true', help='Diagnostic only: first pair, one round')
    a = cli.parse_args()
    need(os.name == 'nt', 'Requires Windows')
    sys.stdout.reconfigure(errors='backslashreplace')
    folder = a.samples.resolve(strict=True)
    items, sizes, refs = inputs(folder)
    if a.audit:
        return
    if not (a.out and a.baseline and a.exe):
        cli.error('Supply --out runs/NAME, --baseline OLD.exe and --exe NEW.exe')
    out = a.out.absolute()
    need(out.resolve() == out and RUNS in out.parents and not out.is_relative_to(folder)
         and not folder.is_relative_to(out) and ':' not in str(out.relative_to(RUNS)), out)
    exes = dict(baseline=a.baseline.resolve(strict=True), candidate=a.exe.resolve(strict=True))
    hashes = {k: checksum(v) for k, v in exes.items()}
    modes = dict(baseline=a.baseline_mode or a.mode, candidate=a.mode)
    need(a.smoke or len(set(hashes.values())) == 2 or modes['baseline'] != a.mode,
         'Expected distinct encoders or profiles')
    for exe in exes.values():
        need(subprocess.check_output([exe, '--archive-version']).strip() == b'RARC2', exe)
    rounds = 1 if a.smoke else 3
    if a.smoke:
        items = items[:1]
        print('DIAGNOSTIC ONLY: first pair, one round', flush=True)
    scratch = 4*max(r['orig_B'] for r in items)
    need(shutil.disk_usage(root).free > RESERVE + scratch, 'Need 20 GiB free plus scratch')
    print('Peak scratch budget (bytes):', scratch, flush=True)
    env = dict(host=platform.platform(), cpu=platform.processor(), logical=os.cpu_count(),
               python=platform.python_version(), threads=os.getenv('CR2C_THREADS'),
               encoders=hashes, script=checksum(Path(__file__)), modes=modes,
               references={f: checksum(REF/f) for f in ('inputs.csv','modes.csv','runs.csv','preview.csv')},
               rounds=rounds, smoke=a.smoke, inputs=items)
    marker = out/'environment.json'
    if out.exists():
        need(regular(marker) and json.loads(marker.read_text(encoding='utf8')) == env,
             'Run environment changed. Use a fresh runs/ subdirectory.')
    else:
        out.mkdir(parents=True)
        save(marker, env)
    import msvcrt
    with marker.open('rb') as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        rows = []
        for n in range(1, rounds+1):
            for i, item in enumerate(items):
                name = item['source']
                for pos, variant in enumerate(list(exes)[::1 if (i+n)%2 else -1], 1):
                    exe = exes[variant]
                    need(checksum(exe) == hashes[variant], exe)
                    key = f'{n}-{i+1:02}-{pos}-{variant}'
                    row = dict(**item, round=n, position=pos, variant=variant, mode=modes[variant])
                    rows.append(trial(out, key, row, folder/name, exe, sizes[name], refs))
        report(out, rows, rounds)


if __name__ == '__main__':
    main()
