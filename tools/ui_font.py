"""Optional rebuild of the checked-in UI font. No network, no system installation.

Use fontTools 4.60.1 and NotoSansSC[wght].ttf version 2.004 (Google Fonts).
Keep lab/licenses/RawfoldSans-OFL.txt with any distributed subset.
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'lab/RawfoldSans.ttf'


def repertoire():
    # Common UI punctuation, Latin, digits, Chinese copy. User filenames are
    # never scanned; Qt falls back to platform fonts for other characters.
    chars = set(range(32, 127)) | {ord(c) for c in '°×·—…→‹›〈〉✓–−，。：？！、；（）「」'}
    for path in sorted((ROOT/'lab').glob('*.py')):
        chars.update(ord(c) for c in path.read_text(encoding='utf-8') if ord(c) > 127)
    return chars


def main():
    from fontTools import subset
    from fontTools.ttLib import TTFont
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('original', type=Path)
    a = ap.parse_args()
    face = TTFont(a.original, recalcTimestamp=False)
    names = face['name']
    if names.getDebugName(16) != 'Noto Sans SC' or not names.getDebugName(5).startswith('Version 2.004'):
        ap.error('Expected Noto Sans SC version 2.004')
    options = subset.Options()
    options.name_IDs = ['*']
    options.layout_features = ['kern', 'tnum', 'pnum', 'locl']
    part = subset.Subsetter(options)
    part.populate(unicodes=sorted(repertoire()))
    part.subset(face)
    # New family identity prevents collisions with a full system installation.
    for name in names.names:
        if name.nameID in (1, 3, 4, 6, 16, 25):
            value = name.toUnicode().replace('Noto Sans SC', 'Rawfold Sans').replace('NotoSansSC', 'RawfoldSans')
            name.string = value.encode(name.getEncoding())
    face.save(TARGET)
    print(TARGET, len(face.getBestCmap()), 'characters,', TARGET.stat().st_size, 'bytes')


if __name__ == '__main__':
    main()
