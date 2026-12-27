"""Convert one local Rawfold v3 receipt into a shareable compression report.

Uses only the standard library. Does not open paths referenced by the receipt.
"""
import argparse
from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import re

TYPES = {'CR2','CR3','ARW','NEF','RAF','ORF','RW2','DNG','PEF','SRW','NRW'}
CODECS = {'CR2','ARW Bayer','ARW2 Block','NEF Bayer','NEF Huffman','RAF X-Trans',
          'RAF Rice','ARW Bayer NN','NEF Bayer NN','NEF Huffman NN','RAF X-Trans NN',
          'RAF IS NN','RAF IS Cal','RAW · Deflate','RAW · Store',
          'CR3 CRX rANS','CR3 CRX NN','CR3 Wavelet rANS','CR3 Guided rANS',
          'CR3-JPEG-wavelet','CR3-JPEG-phase','CR3-JPEG-NN'}
PRESETS = {'pack-refine':'High','pack-balanced':'Standard','pack':'Fast','pack-nn':'NN',
           'pack-max':'Max','pack-swift':'Swift'}
SHA = re.compile('[0-9a-fA-F]{64}')


def number(n, minimum=0):
    return type(n) is int and minimum <= n <= 2**40


def label(value, allowed):
    return value if type(value) is str and value in allowed else 'Unknown'


@dataclass
class Counts:
    count: int = 0
    raw: int = 0
    xmp: int = 0
    archive: int = 0
    growth: int = 0
    below: int = 0

    def add(self, raw, xmp, archived):
        self.count += 1
        self.raw += raw
        self.xmp += xmp
        self.archive += archived
        self.growth += archived > raw+xmp
        self.below += 5*archived >= 4*(raw+xmp)

    @property
    def savings(self):
        before = self.raw+self.xmp
        return f'{100*(before-self.archive)/before:.2f}%' if before else 'N/A'


def metrics(row):
    if not isinstance(row,dict) or row.get('verified') is not True:
        return None
    p = row.get('proof')
    if not isinstance(p,dict) or p.get('cmp')!='PASS':
        return None
    raw, xmp, arc = p.get('source_B'), p.get('xmp_B',0), p.get('archive_B')
    if not (number(raw,1) and number(xmp) and number(arc,1) and
            number(p.get('restored_B'),1) and p['restored_B']==raw):
        return None
    digest = p.get('source_sha256')
    if (not isinstance(digest,str) or not SHA.fullmatch(digest)
            or digest!=p.get('restored_sha256')):
        return None
    fs = p.get('filesystem',{})
    if not isinstance(fs,dict) or (fs and fs.get('checked')!='PASS'):
        return None
    name = row.get('file','')
    ext = name.rpartition('.')[2].upper() if isinstance(name,str) and '.' in name else ''
    return (label(ext,TYPES),label(fs.get('codec'),CODECS)), (raw,xmp,arc)


def summarize(receipt):
    """Project only enums, counts and measured lengths. Never echo input strings."""
    if not isinstance(receipt,dict) or receipt.get('version')!=3 or not isinstance(receipt.get('files'),list):
        raise ValueError('Expected a Rawfold v3 batch receipt')
    rows = receipt['files']
    mode = label(receipt.get('mode'),PRESETS)
    version, build = receipt.get('app_version'), receipt.get('build')
    identity = 'not recorded'
    if isinstance(version,str) and re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,5}',version) and number(build,1) and build<=65535:
        identity = f'{version} · Build {build}'
    groups, total = defaultdict(Counts), Counts()
    for row in rows:
        value = metrics(row)
        if value is None:
            continue
        key, lengths = value
        groups[key].add(*lengths)
        total.add(*lengths)
    return identity, PRESETS.get(mode,'Unknown'), len(rows), total, groups


def render(receipt):
    identity, preset, n, total, groups = summarize(receipt)
    lines = ['# Rawfold · Compression feedback', '',
             f'App: {identity}  ', f'Preset: {preset}  ',
             f'Batch: {n} · Matched: {total.count} · Excluded / unverified: {n-total.count}', '',
             f'**Savings: {total.savings}** · Grew: {total.growth} · Saved ≤20%: {total.below}', '',
             'Savings use total RAW + XMP input and complete archives, including the camera preview.',
             'Counts come from the batch receipt, not a new verification. 20% is a reference, not a guarantee.','']
    if groups:
        lines.extend(['| RAW | Codec | Files | RAW B | XMP B | Archive B | Saved | Grew | ≤20% |',
                      '|---|---|---:|---:|---:|---:|---:|---:|---:|'])
        for (ext,codec),v in sorted(groups.items()):
            lines.append(f'| {ext} | {codec} | {v.count} | {v.raw} | {v.xmp} | {v.archive} | {v.savings} | {v.growth} | {v.below} |')
        lines.append('')
        if any(c in ('RAW · Deflate','RAW · Store') for _,c in groups):
            lines.extend(['Generic wrapping was reported for at least one group. Check for a dedicated codec before comparing presets.',''])
    lines += ['## 压缩效果反馈','',
              f'记录匹配 {total.count}/{n} 张，节省率 {total.savings}。其中 {total.growth} 张变大，{total.below} 张节省不超过 20%。',
              '按原片与 XMP 合计、完整归档计量。未核验项不计入节省率。仅汇总本批，不代表相机整体表现。','']
    return '\n'.join(lines)


def save(path, text):
    with Path(path).open('x',encoding='utf-8',newline='\n') as f:
        f.write(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt',type=Path)
    parser.add_argument('--out',type=Path,help='Write a new Markdown file instead of stdout')
    args = parser.parse_args()
    try:
        if args.receipt.suffix.lower()!='.json' or not args.receipt.is_file() or args.receipt.stat().st_size>128*1024**2:
            raise ValueError()
        text = render(json.loads(args.receipt.read_text(encoding='utf-8-sig')))
        if args.out:
            save(args.out,text)
        else:
            print(text,end='')
    except FileExistsError:
        parser.exit(2,'Output already exists. Choose a new filename.\n')
    except (OSError,ValueError,RecursionError):
        parser.exit(2,'Cannot process this local receipt. Check v3 JSON (max 128 MiB) and output permissions.\n')


if __name__=='__main__':
    main()
