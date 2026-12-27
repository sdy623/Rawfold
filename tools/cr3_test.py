r"""Windows CR3 packet regression, using only copies of the locked EOS R/R8 samples.

python -B tools/cr3_test.py --baseline BUILD17.exe --exe NEW.exe \
    --samples samples/canon10 --out runs/Cr3Guard
"""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

from cr3_bench import (RUNS, RESERVE, checksum, file_times, need, read_record,
                       regular, remove_copy, save, sha, sources)
from lab.photo_exif import shooting_info
from lab.raw_record import side_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('exe', 'baseline', 'samples', 'out'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--mode', choices=('archive-balanced', 'archive'), default='archive-balanced')
    parser.add_argument('--craw', action='store_true', help='Exercise the C-RAW wavelet packet')
    parser.add_argument('--heic', action='store_true', help='EOS R8 HEVC tiles and default output names')
    parser.add_argument('--gui', action='store_true', help='Run Studio/WIC against the verified HEIC archive')
    parser.add_argument('--prior', type=Path, help='Earlier CRX binary for a backwards-compatibility test')
    parser.add_argument('--prior-jpeg', type=Path, help='First JPEG-assisted CRX binary (ID 10/24)')
    parser.add_argument('--decoder', type=Path, help='Optionally restore with a different ISA build')
    args = parser.parse_args()
    if args.gui and not args.heic:
        parser.error('--gui requires --heic')
    old, new = (p.resolve(strict=True) for p in (args.baseline, args.exe))
    decoder = args.decoder.resolve(strict=True) if args.decoder else new
    need(os.name == 'nt' and checksum(old) != checksum(new), 'Use Build 17 and a new Windows CLI')
    pair = ('RPU6585.CR3','RPU6587.CR3') if args.heic else ('RPU4515.CR3','RPU4543.CR3')
    source = args.samples.resolve(strict=True) / pair[args.craw]
    expected = next(r['sha256'] for r in sources() if r['name'] == source.name)
    need(source.resolve(strict=True) == source and checksum(source) == expected, source)
    initial = file_times(source)
    work = args.out.absolute()
    need(RUNS in work.parents and work.resolve() == work and ':' not in str(work.relative_to(RUNS))
         and not work.is_relative_to(source.parent), 'Use a new folder under runs/')
    budget = 12*source.stat().st_size
    need(shutil.disk_usage(RUNS.parent).free > RESERVE + budget, 'Insufficient space')
    work.mkdir(parents=True, exist_ok=False)
    print('Peak scratch budget (bytes):', budget, flush=True)
    copies = {}
    results = dict(sample_SHA256=expected, baseline_SHA256=checksum(old),
                   candidate_SHA256=checksum(new), decoder_SHA256=checksum(decoder), mode=args.mode, checks={})

    def register(path):
        need(path not in copies and path.is_relative_to(work), path)
        copies[path] = regular(path), checksum(path)

    def write(name, data, attrs=None):
        p = work/name
        with p.open('xb') as f:
            f.write(data)
        if attrs is not None:
            os.utime(p, ns=(1577880000000000100, 1577880000000000200+100*len(copies)))
            need(ctypes.windll.kernel32.SetFileAttributesW(str(p), attrs), 'Setting test attributes')
        register(p)
        return p

    def run(exe, command, src, dst, reject=False):
        result = subprocess.run([exe, command, src, *([dst] if dst else [])],
                                cwd=dst.parent if dst else work, capture_output=True)
        error = result.stderr.decode(errors='replace').strip()
        if reject:
            need(result.returncode == 1 and error.startswith('Error: ') and not list(dst.parent.iterdir()),
                 (command, result.returncode, error, dst))
            return error
        need(result.returncode == 0, (command, error, result.stdout))
        return result.stdout.decode(errors='replace').strip()

    def unpack(arc, case, reject=False, exe=decoder):
        folder = work/case
        folder.mkdir()
        return run(exe, 'unpack', arc, folder/'isolated.CR3', reject)

    raw = source.read_bytes()
    shot = shooting_info(source)
    need(shot.camera == ('Canon EOS R8' if args.heic else 'Canon EOS R') and all(shot), shot)
    results['exif'] = shot._asdict()
    src = write('input.CR3', raw, 32)
    write('input.xmp', b'\xef\xbb\xbf<?xpacket begin=" "?>\n' + '评级'.encode()*500, 0x2002)
    write('input.CR3.xmp', b'\xff\xfeX\x00M\x00P\x00\x00\x01\xff', 32)

    def roundtrip(exe, case, original, sensor):
        arc = work/('input.CR3.RAWARC.HEIC' if args.heic else case+'.RAWARC.JPG')
        log = run(exe, args.mode, original, None if args.heic else arc)
        register(arc)
        rec = read_record(arc)
        need(rec and (rec['kind'] == 3 if sensor else rec['kind'] in (1, 2)), (case, log, rec))
        need('cmp=PASS' in log and 'checked=PASS' in log and 'byte-verified' in log, log)
        if sensor:
            strong = args.mode == 'archive'
            expected_codec = (('CR3 Guided rANS' if strong else 'CR3 Wavelet rANS') if args.craw
                              else ('CR3 CRX NN' if strong else 'CR3 CRX rANS'))
            if strong and not args.heic and case=='sensor':
                expected_codec = 'CR3-JPEG-phase' if args.craw else 'CR3-JPEG-NN'
            if case=='previous_jpeg':
                expected_codec = 'CR3-JPEG-wavelet' if args.craw else 'CR3-JPEG-NN'
            need(rec['codec'] == expected_codec, rec['codec'])
        need(shooting_info(arc) == shot, (case, shooting_info(arc)))
        with arc.open('rb') as f:
            prefix = f.read(rec['prefix_B'])
        off = rec['offset']
        if args.heic:
            from lab.raw_record import target_name
            need(arc.name == target_name(original,'pack') and prefix[4:12]==b'ftypheix', arc)
            need(run(new,'embedded',original,None)==f'0 {len(prefix)} 6000 4000 HEIC', original)
            extracted = work/'original.HEIC'
            exported = work/target_name(arc,'preview')
            run(new,'embedded-heic',original,extracted)
            run(decoder,'preview',arc,None)
            for p in (extracted,exported):
                register(p)
                need(p.read_bytes()==prefix, p)
            need('OK verify' in run(decoder,'verify',arc,None), arc)
        else:
            need(prefix == raw[off:off+len(prefix)] and prefix.startswith(b'\xff\xd8') and
                 prefix.endswith(b'\xff\xd9'), 'Camera JPEG changed')
        count = 2 if original == src else 0
        need(len(rec['sidecars']) == count and rec['version'] == (2 if count else 1),
             'Unexpected XMP count or RARC version')
        unpack(arc, case)
        restored = work/case/'isolated.CR3'
        files = []
        for index, record in enumerate([rec, *rec['sidecars']]):
            before = side_path(original, index) if index else original
            after = side_path(restored, index) if index else restored
            register(after)
            times = file_times(before)
            need(record['filename'] == before.name and record['source_B'] == before.stat().st_size and
                 (not index or record['form'] == index) and after.read_bytes() == before.read_bytes() and
                 copies[after][1] == record['source_sha256'] == copies[before][1] and
                 times == file_times(after) and all(record[k] == v for k, v in times.items()),
                 (case, before, after))
            files.append(dict(name=before.name, sha256=copies[after][1], **times))
        need(shooting_info(restored) == shot and len(list(restored.parent.iterdir())) == 1+count, case)
        results['checks'][case] = dict(codec=rec['codec'], files=files, cmp='PASS',
                                      prefix_sha256=sha(prefix), archive_B=arc.stat().st_size)
        print(case, rec['codec'], 'PASS', flush=True)
        return arc, rec

    if not args.heic:
        roundtrip(old, 'legacy', src, False)
        if args.prior:
            prior=args.prior.resolve(strict=True)
            results['prior_SHA256']=checksum(prior)
            roundtrip(prior, 'previous_crx', src, True)
        if args.prior_jpeg:
            need(args.mode=='archive', 'ID 10 and 24 are High packets')
            older=args.prior_jpeg.resolve(strict=True)
            results['prior_jpeg_SHA256']=checksum(older)
            roundtrip(older, 'previous_jpeg', src, True)
    arc, rec = roundtrip(new, 'sensor', src, True)
    if args.gui:
        subprocess.run([sys.executable,'-B',Path(__file__).with_name('cr3_heic_ui_test.py')],
                       env=dict(os.environ,RAWFOLD_TEST_HEIC=str(arc)),check=True)
        results['gui']='PASS'
    results['checks']['old_refused'] = unpack(arc, 'old_refused', True, old)

    # Keep the RARC digest valid so the CRX bounds checks actually execute.
    bad = bytearray(arc.read_bytes())
    prefix = rec['prefix_B']
    z, d = struct.unpack_from('<II', bad, prefix+24)
    need(d >= 16 and prefix+32+z+d < len(bad)-rec['record_B'], 'Missing band directory')
    struct.pack_into('<I', bad, prefix+32+z, 0xffffffff)
    bad[-32:] = hashlib.sha256(memoryview(bad)[:-32]).digest()
    broken = write('corrupt.RAWARC'+arc.suffix, bad)
    err = unpack(broken, 'directory_refused', True)
    need('Malformed or damaged data' in err, err)
    results['checks']['directory_refused'] = err

    if args.heic:
        # Never mislabel an HEIC payload as JPEG. Deliberately break the HDR
        # grid, then append a valid smaller camera JPEG: it must not be used.
        for op,original in (('preview',arc),('embedded-heic',src)):
            case=op+'_suffix'
            folder=work/case
            folder.mkdir()
            error=run(new,op,original,folder/'wrong.JpG',True)
            need('use .HEIC output' in error,error)
            results['checks'][case]=error
        jpg_source=source.with_name('RPU4515.CR3')
        need(checksum(jpg_source)==next(r['sha256'] for r in sources() if r['name']==jpg_source.name),
             jpg_source)
        at,n,*_=map(int,run(new,'embedded',jpg_source,None).split())
        jpg=jpg_source.read_bytes()[at:at+n]
        damaged=raw.replace(b'GRID',b'GR!D')
        need(damaged!=raw and jpg.startswith(b'\xff\xd8'), 'missing grid or JPEG')
        # A top-level free box keeps the BMFF structurally valid.
        hybrid=write('unsupported.CR3',damaged+struct.pack('>I4s',8+n,b'free')+jpg,32)
        folder=work/'no_downgrade'
        folder.mkdir()
        error=run(new,args.mode,hybrid,folder/'no.RAWARC.JPG',True)
        need('Unsupported or damaged Canon HDR preview' in error,error)
        results['checks']['no_downgrade']=error
        # A valid outer digest must not excuse a modified HEIF item table.
        bad = bytearray(arc.read_bytes())
        pos = bad.index(b'iloc',0,prefix)
        bad[pos+23] ^= 1
        bad[-32:] = hashlib.sha256(memoryview(bad)[:-32]).digest()
        broken = write('damaged.RAWARC.HEIC',bad)
        err = unpack(broken, 'metadata_refused', True)
        need('HEIC metadata or preview track mismatch' in err, err)
        results['checks']['metadata_refused'] = err
    else:
        # Unknown major version on the main CMP1 sample must preserve the bytes.
        changed = bytearray(raw)
        need(changed.count(b'CMP1') == 2, 'Unexpected test fixture')
        pos = changed.rindex(b'CMP1') + 8
        need(changed[pos:pos+2] == b'\x01\x00', 'Unexpected CMP1 version')
        changed[pos] = 0x7f
        fallback = write('unsupported.CR3', changed, 32)
        roundtrip(new, 'fallback', fallback, False)

    need(checksum(source) == expected and file_times(source) == initial, 'Source changed')
    need(not list(work.rglob('.cr2c-*')), 'Staging directory leaked')
    results['verified_temporary_B'] = sum(st.st_size for st, _ in copies.values())
    save(work/'verified.json', results)
    for p, (st, digest) in reversed(copies.items()):
        remove_copy(p, work, st, digest)
    for case in results['checks']:
        (work/case).rmdir()
    print('PASS: old refusal, re-sealed corrupt directory refusal; reclaimed',
          results['verified_temporary_B'], 'bytes. Free GiB:', round(shutil.disk_usage(work).free/1024**3, 2))


if __name__ == '__main__':
    main()
