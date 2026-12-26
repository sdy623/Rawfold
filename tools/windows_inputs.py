"""Offline setup for a source checkout: validate or stage only the listed Windows runtime and test inputs."""
import argparse
import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = 'example/RPU771.CR2C.JPG'
NAMES = ('libbrotlicommon.dll', 'libbrotlidec.dll', 'libbrotlienc.dll',
         'libgcc_s_seh-1.dll', 'libhwy.dll', 'libjxl.dll', 'libjxl_cms.dll',
         'libjxl_threads.dll', 'liblcms2-2.dll', 'libstdc++-6.dll',
         'libwinpthread-1.dll', SAMPLE)


def inputs():
    manifest = (ROOT / 'windows-inputs.sha256').read_text(encoding='utf-8').splitlines()
    records = {line[66:]: line[:64] for line in manifest if line[64:66] == '  '}
    return {name: records['lab/' + name] for name in NAMES}


def check(path, expected):
    if not path.is_file() or path.is_symlink():
        raise SystemExit(f'Missing regular input: {path}\n'
                         'Provide the extracted Rawfold bin directory with --from-bin, '
                         'or use the Windows source kit.')
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != expected:
            raise SystemExit(f'Unexpected input, not replacing it: {path}')


def prepare(source, runtime_only=False):
    expected = inputs()
    if runtime_only:
        del expected[SAMPLE]
    pending = []
    # Verify the whole set before writing. No executable or user RAW is imported.
    for name, sha in expected.items():
        target = ROOT / 'lab' / name
        if target.resolve() != target:
            raise SystemExit(f'Refusing redirected destination: {target}')
        if os.path.lexists(target) or not source:
            check(target, sha)
        else:
            check(source / name, sha)
            pending.append((source / name, target, sha))
    for origin, target, sha in pending:
        target.parent.mkdir(parents=True, exist_ok=True)
        with origin.open('rb') as src, target.open('xb') as dest:
            shutil.copyfileobj(src, dest)
        check(target, sha)
    scope = '11 runtime DLLs' if runtime_only else '11 runtime DLLs and one CC0 self-test archive'
    print(f'PASS: {scope}. Added {len(pending)} files.')


def export(dest):
    """Write just committed HEAD plus the validated ignored inputs, never the worktree."""
    dest = dest.resolve()
    if dest.suffix.lower() != '.zip' or not dest.is_relative_to((ROOT / 'build').resolve()):
        raise SystemExit('Use a new .zip file under build/.')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('xb') as out:
        subprocess.run(['git', 'archive', '--format=zip', '--prefix=Rawfold/', 'HEAD'],
                       stdout=out, check=True, cwd=ROOT)
    with ZipFile(dest, 'a', compression=ZIP_DEFLATED) as archive:
        for name in NAMES:
            archive.write(ROOT / 'lab' / name, 'Rawfold/lab/' + name)
    with ZipFile(dest) as archive:
        if archive.testzip() or len(set(archive.namelist())) != len(archive.namelist()):
            raise SystemExit('Source archive verification failed.')
        for name, digest in inputs().items():
            if hashlib.sha256(archive.read('Rawfold/lab/' + name)).hexdigest() != digest:
                raise SystemExit(f'Unexpected packaged input: {name}')
    print(f'{dest.name}: committed source + Windows inputs. No Git history.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-bin', type=Path, help='Extracted Rawfold bin/ directory')
    parser.add_argument('--runtime-only',action='store_true',help='Prepare just the DLLs; do not require the CC0 demo')
    parser.add_argument('--export-source', type=Path, help='Create Windows source ZIP from Git HEAD')
    args = parser.parse_args()
    if args.export_source and args.runtime_only:
        parser.error('Source kits need all inputs, including the test archive')
    prepare(args.from_bin, args.runtime_only)
    if args.export_source:
        export(args.export_source)
