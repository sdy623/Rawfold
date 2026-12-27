"""Offline audit of the two paired CR3 studies. No samples or Windows APIs needed."""
import csv
from collections import defaultdict
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parents[1]/'benchmarks'


def rows(name):
    with (HERE/name).open(encoding='utf8', newline='') as f:
        return list(csv.DictReader(f))


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def main():
    sources = {s['name']:s for s in rows('10/inputs.csv') if s['name'].endswith('.CR3')}
    modes = {s['source']:s for s in rows('10/modes.csv')}
    rgb = {(s['source'],s['request']):(s['decoded'],s['reference_RGB_SHA256'])
           for s in rows('10/preview.csv')}
    old = {s['source']:s for s in rows('10/runs.csv')}
    require(len(sources)==27 and sum(int(old[n]['orig_B']) for n in sources)==696867144, 'input set')
    controls = {}
    for study in ('first','profiles'):
        groups = defaultdict(list)
        for r in rows(f'cr3/{study}.csv'):
            n,v = r['source'],r['variant']
            require(n in sources and v in ('baseline','candidate'), (n,v))
            m = modes[n]
            require((r['camera'],r['series'],r['quality'],r['source_sha256'],r['orig_B']) ==
                    (sources[n]['camera'],sources[n]['series'],m['quality'],sources[n]['sha256'],old[n]['orig_B']), n)
            require(r['mode']==('archive-balanced' if (study,v)==('profiles','baseline') else 'archive'), n)
            groups[n,v].append(r)
            if not old[n]['jpeg_B']:
                require(r['status']=='REJECT' and 'No suitable embedded camera JPEG' in r['reason']
                        and not r['archive_B'], (study,n,'refusal'))
                continue
            require(all(r[k]=='PASS' for k in ('status','cmp','times','preview'))
                    and r['restored_sha256']==r['source_sha256'], (study,n,'proof'))
            require(r['jpeg_B']==old[n]['jpeg_B'] and int(r['jpeg_B'])<int(r['archive_B'])
                    and 0<int(r['record_B'])<int(r['archive_B']), (study,n,'size'))
            for q in ('1280','16384'):
                require((r[f'decoded_{q}'],r[f'RGB_SHA256_{q}'])==rgb[n,q], (study,n,'preview'))
            require(r['decoded_16384']==m['width']+'x'+m['height'], (n,'dimensions'))
            require(all(float(r[k])>0 for k in ('pack_s','unpack_s','pack_KiB','unpack_KiB')),n)
            if (study,v)==('first','baseline'):
                require(r['body_sha256']==old[n]['body_sha256'] and r['archive_B']==old[n]['archive_B'],n)
            else:
                if m['quality']=='RAW':
                    code='CR3 CRX NN' if v=='candidate' else 'CR3 CRX rANS'
                else:
                    code='CR3 Guided rANS' if (study,v)==('profiles','candidate') else 'CR3 Wavelet rANS'
                require(r['codec']==code and r['kind']=='3', (n,code))
            for key in ('body_sha256','archive_B','jpeg_sha256'):
                identity=(n,key,'' if key=='jpeg_sha256' else r['codec'])
                require(controls.setdefault(identity,r[key])==r[key],identity)
        for n in sources:
            for v in ('baseline','candidate'):
                require(sorted(r['round'] for r in groups[n,v])==['1','2','3'],(n,v))
            for i in ('1','2','3'):
                require({r['position'] for v in ('baseline','candidate') for r in groups[n,v]
                         if r['round']==i}=={'1','2'},(n,i))
        for v in ('baseline','candidate'):
            ok=[g for (n,var),g in groups.items() if var==v and g[0]['status']=='PASS']
            require(len(ok)==23, 'coverage')
            for label in ('all','RAW','CRAW','EOS R'):
                part=[g for g in ok if label in ('all',g[0]['quality'],g[0]['series'])]
                a=sum(int(g[0]['orig_B']) for g in part)
                b=sum(int(g[0]['archive_B']) for g in part)
                times=[sum(statistics.median(float(r[op+'_s']) for r in g) for g in part)
                       for op in ('pack','unpack')]
                print(f'{study:8} {v:9} {label:5} n={len(part):2} {a:>10} -> {b:>10} '
                      f'{100*(1-b/a):7.4f}%  {times[0]:.3f}/{times[1]:.3f}s')
    detail = {n for n in sources if modes[n]['quality']=='CRAW'}
    cross = {r['source']:r for r in rows('cr3/cross.csv')}
    ratio = {r['source']:r for r in rows('cr3/ratio.csv')}
    require(set(cross)==set(ratio)==detail, 'detail coverage')
    for n in detail:
        for k in ('baseline','area'):
            require(cross[n][k]==ratio[n][k], (n,k))
        if old[n]['jpeg_B']:
            delta=int(controls[n,'archive_B','CR3 Wavelet rANS'])-int(controls[n,'archive_B','CR3 Guided rANS'])
            require(delta==int(ratio[n]['baseline'])-int(ratio[n]['strong']), (n,'ablation'))
    require({(r['source'],int(r['plane'])) for r in rows('cr3/stats.csv')}==
            {(n,i) for n in set(sources)-detail for i in range(4)}, 'histogram coverage')
    print('PASS: 27 locked files, 2 paired studies x 3 rounds; offline records only.')


if __name__=='__main__':
    main()
