"""RARC1/RARC2 directory fields. Only the native decoder checks content by SHA-256."""
if __package__:
    from .studio_i18n import tr
else:
    from studio_i18n import tr
import os,struct
from functools import lru_cache
from pathlib import Path
from datetime import datetime,timezone

TYPES=('.cr2','.cr3','.nef','.arw','.raf','.rw2','.dng','.orf','.pef','.srw','.nrw')
ARCHIVES=('.cr2c.jpg','.rawarc.jpg','.rawarc.heic')
FIXED=struct.Struct('<6I3Q32s8s32s')
ATTR_MASK=0x2023
XMP=struct.Struct('<IIQQQIII32s')
def side_path(path,form):
    if form==1:return path.with_suffix('.xmp')
    if form==2:return Path(str(path)+'.xmp')
    raise ValueError(tr('无效的 XMP 类型'))
def sidecars(path):
    return {k:side_path(path,k) for k in (1,2) if os.path.lexists(side_path(path,k))}
def side_snapshot(path):
    # Lightweight queue guard. Native code additionally compares the complete
    # file, not just this snapshot, during each actual encoding operation.
    return {form:(p.stat().st_size,file_times(p)) for form,p in sidecars(path).items()}
def is_raw(path):
    return path.suffix.lower() in TYPES
def is_archive(path):
    return path.name.lower().endswith(ARCHIVES)

def _boxes(data,name):
    """Yield matching bounded BMFF payloads. Never search inside image bytes."""
    while len(data)>=8:
        n,kind=struct.unpack_from('>I4s',data)
        header=8
        if n==1:
            if len(data)<16:return
            n=struct.unpack_from('>Q',data,8)[0]
            header=16
        if not n:n=len(data)
        if not header<=n<=len(data):return
        if kind==name:yield data[header:n]
        data=data[n:]

@lru_cache(maxsize=2048)
def _cr3_heic(path,mtime,size):
    # Naming hint only. The native encoder checks the HEVC grid and tiles;
    # the desktop checks the staged prefix again before publishing the file.
    with path.open('rb') as f:
        if f.read(12)[4:]!=b'ftypcrx ':return False
        pos=0
        for _ in range(64):
            if pos+8>size:return False
            f.seek(pos)
            box=f.read(16)
            if len(box)<8:return False
            n,kind=struct.unpack_from('>I4s',box)
            header=8
            if n==1:
                if len(box)<16:return False
                n=struct.unpack_from('>Q',box,8)[0]
                header=16
            if not header<=n<=size-pos:return False
            if kind==b'moov':
                if n>4<<20:return False
                f.seek(pos+header)
                movie=memoryview(f.read(n-header))
                for track in _boxes(movie,b'trak'):
                    stream=track
                    for tag in (b'mdia',b'minf',b'stbl',b'stsd'):
                        stream=next(_boxes(stream,tag),b'')
                    if stream[:8]!=b'\0\0\0\0\0\0\0\1':continue
                    entry=next(_boxes(stream[8:],b'CRAW'),b'')
                    if entry[78:80]==b'\0\4' and next(_boxes(entry[82:],b'HEVC'),None):
                        return True
                return False
            pos+=n
    return False

def heic_preview(path):
    if path.suffix.lower()=='.cr3':
        st=path.stat()
        return _cr3_heic(path,st.st_mtime_ns,st.st_size)
    return path.suffix.lower()=='.heic'

def read_record(path):
    """Read a bounded trailer; never trust embedded names to choose paths."""
    with path.open('rb') as f:
        size=f.seek(0,os.SEEK_END)
        if size<=FIXED.size:return None
        f.seek(-FIXED.size,os.SEEK_END)
        kind,raw,prefix,pos,length,attrs,c,m,a,original,magic,_=FIXED.unpack(f.read(FIXED.size))
        if magic not in (b'RARC\x01\r\n\x1a',b'RARC\x02\r\n\x1a'):return None
        if not (0<length<=1024 and prefix+length+FIXED.size<size and kind<=3 and attrs&~(ATTR_MASK if magic[4]==2 else 33)==0):
            raise ValueError(tr('归档文件信息损坏'))
        f.seek(-FIXED.size-length,os.SEEK_END)
        name=f.read(length).decode('utf8')
        if Path(name).suffix.lower() not in TYPES or any(t in name for t in '/\\:\0'):
            raise ValueError(tr('无效的原始文件名'))
        sides=[];total=FIXED.size+length
        if magic[4]==2:
            stop=size-total-4;f.seek(stop)
            block=int.from_bytes(f.read(4),'little')
            if not 8<=block<=min(size-total-prefix-1,34<<20):raise ValueError(tr('XMP 目录损坏'))
            total+=block;f.seek(size-total)
            count=int.from_bytes(f.read(4),'little')
            if count>2:raise ValueError(tr('XMP 数量异常'))
            for _ in range(count):
                if f.tell()+XMP.size>stop:raise ValueError(tr('XMP 截断'))
                form,attr,ct,mt,at,n,z,s,h=XMP.unpack(f.read(XMP.size))
                if not (form in (1,2) and (not sides or form>sides[-1]['form']) and
                        not attr&~ATTR_MASK and n<=16<<20 and 1<=s<=1024 and f.tell()+s+z<=stop):
                    raise ValueError(tr('XMP 信息损坏'))
                file=f.read(s).decode('utf8')
                if any(t in file for t in '/\\:\0'):raise ValueError(tr('XMP 名称无效'))
                sides.append(dict(form=form,filename=file,created=ct,modified=mt,accessed=at,attributes=attr,
                                  source_B=n,source_sha256=h.hex()))
                f.seek(z,os.SEEK_CUR)
            if f.tell()!=stop:raise ValueError(tr('XMP 目录长度异常'))
        codec={0:'CR2',1:'RAW · Deflate',2:'RAW · Store'}.get(kind)
        if kind==3:
            if size-total-prefix<32:raise ValueError(tr('传感器数据截断'))
            f.seek(prefix);code=int.from_bytes(f.read(4),'little')
            codec={1:'ARW Bayer',2:'ARW2 Block',3:'NEF Bayer',4:'NEF Huffman',5:'RAF X-Trans',
                   6:'RAF Rice',17:'ARW Bayer NN',19:'NEF Bayer NN',20:'NEF Huffman NN',
                   21:'RAF X-Trans NN',22:'RAF IS NN',54:'RAF IS Cal',
                   7:'CR3 CRX rANS',8:'CR3 Wavelet rANS',9:'CR3 Guided rANS',
                   10:'CR3-JPEG-wavelet',11:'CR3-JPEG-phase',
                   23:'CR3 CRX NN',24:'CR3-JPEG-NN'}.get(code,'Unknown')
        return dict(filename=name,kind=kind,codec=codec,record_B=total,source_B=raw,version=magic[4],sidecars=sides,
                    created=c,modified=m,accessed=a,attributes=attrs,offset=pos,prefix_B=prefix,
                    source_sha256=original.hex())
def ticks(ns):
    return ns//100+116444736000000000
def file_times(p):
    st=p.stat()
    return dict(created=ticks(getattr(st,'st_birthtime_ns',st.st_ctime_ns)),modified=ticks(st.st_mtime_ns),
                attributes=st.st_file_attributes&ATTR_MASK)
def display_time(t):
    seconds,frac=divmod(t,10000000)
    stamp=datetime.fromtimestamp(seconds-11644473600,timezone.utc)
    return stamp.strftime('%Y-%m-%d %H:%M:%S')+f'.{frac:07} UTC'
def target_name(p,mode):
    if mode.startswith('pack'):
        if heic_preview(p):return p.name+'.RAWARC.HEIC'
        return p.stem+'.CR2C.JPG' if p.suffix.lower()=='.cr2' else p.name+'.RAWARC.JPG'
    if mode=='verify':return p.name
    if not is_archive(p):raise ValueError(tr('请添加归档文件'))
    base=p.name[:-len(next(s for s in ARCHIVES if p.name.lower().endswith(s)))]
    if mode=='preview':return base+('.preview.HEIC' if heic_preview(p) else '.preview.JPG')
    rec=read_record(p)
    ext=Path(rec['filename']).suffix if rec else '.CR2'
    if rec and rec['kind'] and base.lower().endswith(ext.lower()):base=base[:-len(ext)]
    return base+'.restored'+ext
