"""Offline: verify the committed tables, then reproduce README totals from unique inputs."""
import subprocess
import sys
from paired import load, need, root


def audit(script, out, *extra):
    subprocess.run([sys.executable, '-B', root/'tools'/script, '--out', out, *extra],
                   cwd=root, check=True)


def totals(label, rows, expected):
    need(len(rows) == len({row['source_sha256'] for row in rows}) == expected, label)
    original = sum(int(row['orig_B']) for row in rows)
    archived = sum(int(row['archive_B']) for row in rows)
    print(f'{label:<28} {expected:2} files  {original:>13,} -> {archived:>13,} B  '
          f'{100*(original-archived)/original:7.4f}% saved')


def main():
    base = 'benchmarks/08'
    audit('brand_benchmark.py', base, '--step', 'audit')
    audit('brand_benchmark.py', base+'/fuji', '--step', 'audit', '--fuji')
    audit('brand_benchmark.py', base, '--step', 'conformance')
    audit('release_benchmark.py', base+'/regression', '--step', 'audit')
    # One row per image, not the sum of three identical size measurements.
    # Exclude the overlapping eight-camera check and all sidecar fixtures.
    canon = [r for r in load(base+'/regression/runs.csv')
             if r['set']=='5d3' and r['mode']=='archive' and r['round']=='1']
    extra = [r for r in load(base+'/runs.csv') if r['mode']=='refine' and r['round']=='1']
    compressed = [r for r in extra if r['coding']=='compressed']
    print('\nStudio 08 Refine, stored evidence only. No new encodes or preview loads.')
    totals('Canon EOS 5D Mark III', canon, 10)
    for camera, n in [('Sony',6), ('Nikon',7), ('Fujifilm',6)]:
        totals(camera+' compressed', [r for r in compressed if r['brand']==camera], n)
    totals('In-camera compressed', canon+compressed, 29)
    totals('Uncompressed', [r for r in extra if r['coding']=='uncompressed'], 18)
    totals('Combined (two studies)', canon+extra, 47)


if __name__ == '__main__':
    main()
