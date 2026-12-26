"""Verify a staged CR2C, including the legacy CLI path. RAW and XMP remain independently verifiable."""
if __package__:
    from .studio_i18n import tr
else:
    from studio_i18n import tr
import hashlib
import os
import subprocess
import time
from pathlib import Path
from functools import lru_cache
if __package__:
    from .raw_record import file_times,read_record,sidecars,side_path
else:
    from raw_record import file_times,read_record,sidecars,side_path

FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def independent(exe,source,archive,work,step):
    """Old engines do not supply a receipt; make them unpack into a private file."""
    step('restore')
    recovered=work/'recovered.tmp'
    r=subprocess.run([exe,'unpack',archive,recovered],cwd=work,capture_output=True,creationflags=FLAGS)
    if r.returncode:raise RuntimeError(tr('独立还原失败，未生成归档。'))
    step('compare')
    orig=hashlib.sha256();other=hashlib.sha256();count=0
    with source.open('rb') as a,recovered.open('rb') as b:
        while True:
            x=a.read(1024*1024);y=b.read(1024*1024)
            if x!=y:raise ValueError(tr('还原内容与原片不一致，未生成归档。'))
            if not x:break
            orig.update(x);other.update(y);count+=len(x)
    return dict(source_B=count,restored_B=count,source_sha256=orig.hexdigest(),
                restored_sha256=other.hexdigest(),archive_sha256=digest(archive),cmp='PASS')

@lru_cache(maxsize=12)
def vault_supported(exe):
    if os.name!='nt':return False
    try:
        r=subprocess.run([exe,'--archive-version'],capture_output=True,timeout=4,creationflags=FLAGS)
        return r.returncode==0 and r.stdout.strip() in (b'RARC1',b'RARC2')
    except (OSError,subprocess.TimeoutExpired):return False

def check_sidecars(path,record,source=False):
    expected={f['form']:f for f in record['sidecars']}
    if source and set(sidecars(path))!=set(expected):
        raise ValueError(tr('XMP 数量改变或核心未保护 XMP，请保留原片'))
    for k,f in expected.items():
        q=side_path(path,k)
        if q.stat().st_size!=f['source_B'] or digest(q)!=f['source_sha256'] or any(
              f[key]!=v for key,v in file_times(q).items()):
            raise ValueError(tr('XMP 内容或文件时间不一致'))
    return len(expected)

def encode(exe,mode,source,partial,step):
    modern=vault_supported(exe)
    command=('archive-fast' if mode=='pack' else 'archive'+mode[4:]) if modern else mode
    if modern and mode=='pack-refine':command='archive'
    if not modern and sidecars(source):raise ValueError(tr('旧版核心无法保护 XMP'))
    if not modern and source.suffix.lower()!='.cr2':raise ValueError(tr('该相机格式需要新版归档引擎'))
    filecheck=None
    step('encode')
    receipt=None
    stages=[]
    errors=[]
    with subprocess.Popen([exe,command,source,partial],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                          creationflags=FLAGS) as proc:
        for data in proc.stdout:
            line=data.decode('utf-8','replace').strip()
            if line.startswith('STAGE '):
                stage=line[6:]
                stages.append(stage)
                if stage in ('restore','compare'):step(stage)
            elif line.startswith('FILESYSTEM '):
                filecheck=dict(entry.split('=',1) for entry in line.split()[1:])
            elif line.startswith('PROOF '):
                if receipt is not None:raise ValueError(tr('重复的还原记录。'))
                receipt=dict(entry.split('=',1) for entry in line[6:].split())
            elif line:errors.append(line)
        if proc.wait():
            msg=errors[-1] if errors else tr('编码器异常退出。')
            for text,hint in (('Original changed',tr('原片在处理期间发生变化。')),
                              ('XMP',tr('XMP 无法读取、过大或已改变，请保留原片及边车。')),
                              ('No suitable embedded',tr('无可直接预览的机内 JPEG，已保留原片。')),
                              ('Unexpected RAW',tr('文件头与相机格式不匹配。')),
                              ('larger than 96',tr('空文件或超过当前 96 MiB 限制。')),
                              ('Malformed',tr('无法解析此 RAW 文件。')),
                              ('Independent restore',tr('独立还原失败，请检查输出盘可用空间。')),
                              ('Archive changed',tr('归档在验证时有变化。')),
                              ('Restored bytes',tr('还原内容与原片不一致。')),
                              ('Write failed',tr('写入失败，请检查空间和目标目录。'))):
                if text in msg:msg=hint;break
            raise RuntimeError(msg)
    if not modern and receipt is None and not stages:
        receipt=independent(exe,source,partial,partial.parent,step)
    elif not receipt or stages!=['restore','compare']:
        raise ValueError(tr('缺少完整的还原记录。'))
    # Re-check both ends before the final no-replace move. Never trust a badge,
    # filename, file size alone, or the decoder's success exit code alone.
    n=source.stat().st_size
    if (not n or receipt.get('cmp')!='PASS' or int(receipt.get('source_B',-1))!=n
        or int(receipt.get('restored_B',-1))!=n
        or receipt.get('source_sha256')!=receipt.get('restored_sha256')
        or receipt.get('source_sha256')!=digest(source)
        or receipt.get('archive_sha256')!=digest(partial)):
        raise ValueError(tr('字节数、摘要或文件已变化，未保存归档。'))
    if modern:
        rec=read_record(partial)
        if (not rec or not filecheck or filecheck.get('checked')!='PASS' or
            rec['source_sha256']!=receipt['source_sha256'] or rec['filename']!=source.name or
            any(rec[k]!=int(filecheck.get(k,-1)) for k in ('created','modified','accessed','attributes')) or
            any(rec[k]!=v for k,v in file_times(source).items())):
            raise ValueError(tr('文件时间或属性比对失败，未保存归档。'))
        count=check_sidecars(source,rec,True)
        if count!=int(filecheck.get('xmp',0)):raise ValueError(tr('XMP 核验记录不完整'))
        receipt['filesystem']=dict(rec,checked='PASS')
        receipt['xmp_checked']=count
        receipt['xmp_B']=sum(f['source_B'] for f in rec['sidecars'])
    return dict(receipt,source_B=n,restored_B=n,archive_B=partial.stat().st_size,
                mode=mode,verified_at=time.strftime('%Y-%m-%dT%H:%M:%S%z'))

def publish(partial,target):
    if os.name=='nt':os.rename(partial,target)
    else:os.link(partial,target)
