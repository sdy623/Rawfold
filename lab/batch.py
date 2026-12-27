"""Local intake: never follow links, never move originals, keep source hierarchy."""
if __package__:
    from .studio_i18n import tr
else:
    from studio_i18n import tr
import os, stat, collections, shutil
from pathlib import Path
from PySide6.QtCore import QThread, Signal, QObject, QRunnable, QSize
if __package__:
    from .raw_record import is_raw,is_archive,target_name,read_record,sidecars,side_path,side_snapshot
    from .studio_ui import image_data
else:
    from raw_record import is_raw,is_archive,target_name,read_record,sidecars,side_path,side_snapshot
    from studio_ui import image_data

def linked(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st,'st_file_attributes',0)&0x400)

def child_dir(folder,relative):
    if not folder:return None
    if relative.is_absolute() or relative.drive or '..' in relative.parts:raise ValueError(tr('无效的子目录'))
    p=folder
    if not p.is_dir():raise ValueError(tr('输出目录不存在'))
    for component in relative.parts:
        p=p/component
        p.mkdir(exist_ok=True)
        if linked(p.lstat()) or not p.is_dir():raise ValueError(tr('目标存在链接或目录冲突'))
    return p

def root_name(folder,used):
    if folder in used:return used[folder]
    base=folder.name or 'DCIM'
    name=base
    names=set(used.values())
    index=2
    while Path(name) in names:
        name=f'{base} ({index})';index+=1
    used[folder]=Path(name)
    return Path(name)

class Scan(QThread):
    progress=Signal(int,int)
    def __init__(self,inputs,recursive,packing,roots,known):
        super().__init__()
        self.inputs=inputs;self.recursive=recursive;self.packing=packing
        self.known=set(known);self.roots=dict(roots)
        self.rows={};self.excluded=collections.Counter()
        self.visited=0;self.stopped=False;self.xmp=set()
    def run(self):
        for path in self.inputs:
            if self.isInterruptionRequested():break
            try:
                s=path.lstat()
                if linked(s):self.excluded[tr('链接')]+=1;continue
                if not stat.S_ISDIR(s.st_mode):
                    self.add(path,Path(),s,True);continue
                dest=root_name(path,self.roots)
                stack=[(path,dest)]
                while stack and not self.isInterruptionRequested():
                    current,relative=stack.pop()
                    try:
                        with os.scandir(current) as it:
                            children=[]
                            for e in it:
                                if self.isInterruptionRequested():break
                                self.visited+=1
                                if self.visited%128==0:self.progress.emit(len(self.rows),self.visited)
                                try:
                                    p=Path(e.path);s=e.stat(follow_symlinks=False)
                                    if linked(s):self.excluded[tr('链接')]+=1
                                    elif stat.S_ISDIR(s.st_mode):
                                        if self.recursive and not e.name.startswith('.cr2c-'):
                                            children.append((p,relative/e.name))
                                        else:self.excluded[tr('子目录')]+=1
                                    else:self.add(p,relative,s,False)
                                except OSError:self.excluded[tr('无法读取')]+=1
                            stack.extend(reversed(sorted(children)))
                    except OSError:self.excluded[tr('无法读取')]+=1
            except OSError:self.excluded[tr('无法读取')]+=1
        self.stopped=self.isInterruptionRequested()
        if not self.stopped:
            self.rows=dict(sorted(self.rows.items()))
            if self.xmp:
                for p in (*self.known,*self.rows):
                    if is_raw(p):
                        for k in (1,2):self.xmp.discard(side_path(p,k))
                if self.xmp:self.excluded[tr('未配对 XMP')]=len(self.xmp)
    def add(self,p,relative,s,explicit):
        if self.packing and p.suffix.lower()=='.xmp':self.xmp.add(p);return
        if not stat.S_ISREG(s.st_mode) or not (is_raw(p) or is_archive(p)):
            self.excluded[tr('其他文件')]+=1
        elif not explicit and self.packing!=is_raw(p):
            self.excluded[tr('非当前任务')]+=1
        elif p in self.known or p in self.rows:self.excluded[tr('重复')]+=1
        else:self.rows[p]=(relative,s.st_size)

class Ready(QObject):
    result=Signal(int,int,object,str)
    checked=Signal(int,object)
    full=Signal(int,object,object)

class FullPreview(QRunnable):
    """HEVC can be slow in software. Decode the primary frame off the UI thread."""
    def __init__(self,path,epoch,ready,engine):
        super().__init__()
        self.path=path;self.epoch=epoch;self.ready=ready;self.engine=engine
    def run(self):
        try:result=image_data(self.path,None,self.engine)
        except Exception as error:result=(None,type(error))
        self.ready.full.emit(self.epoch,self.path,result)

class Preflight(QRunnable):
    def __init__(self,paths,subdirs,folder,mode,epoch,ready,*,check_targets):
        super().__init__()
        self.paths=list(paths);self.subdirs=subdirs;self.folder=folder
        self.mode=mode;self.epoch=epoch;self.ready=ready
        self.check_targets=check_targets
    def run(self):
        issues={};seen={};counts={};snapshots={};sizes={};free={};volumes={}
        # Resolve the actual volume in the worker, not in a paint event or per keystroke.
        disks={}
        for i,path in enumerate(self.paths):
            try:
                folder=self.folder/self.subdirs[path] if self.folder else path.parent
                location=self.folder or path.parent
                if self.check_targets and location not in disks:
                    try:
                        # Treat a missing destination as such, not as its parent disk.
                        if not location.is_dir():raise OSError
                        device=location.stat().st_dev
                        if device not in free:free[device]=shutil.disk_usage(location).free
                        disks[location]=device
                    except OSError:disks[location]=None
                if self.check_targets:volumes[i]=disks[location]
                target=folder/target_name(path,self.mode)
                targets=[target]
                if self.mode.startswith('pack'):
                    companions=sidecars(path)
                    if companions:counts[i]=len(companions)
                    if any(linked(p.lstat()) or not p.is_file() for p in companions.values()):
                        issues[i]=tr('XMP 为链接或不可读，整组跳过')
                    elif companions:
                        snap=side_snapshot(path)
                        if set(snap)!=set(companions):issues[i]=tr('XMP 已改变，请重新添加')
                        elif any(size>16<<20 for size,_ in snap.values()):issues[i]=tr('XMP 超过 16 MiB，整组跳过')
                        else:snapshots[path]=snap
                    if path.stat().st_size>96<<20:issues[i]=tr('RAW 超过 96 MiB，整组跳过')
                elif self.mode=='unpack':
                    rec=read_record(path)
                    if rec:sizes[i]=rec['source_B']+sum(s['source_B'] for s in rec['sidecars'])
                    if rec and rec['sidecars']:
                        counts[i]=len(rec['sidecars'])
                        targets.extend(side_path(target,s['form']) for s in rec['sidecars'])
                # A missing destination is *not* consent to use the source folder.
                if not self.check_targets:continue
                for t in targets:
                    if t in seen:
                        issues[i]=issues[seen[t]]=tr('目标重名，请分开保存')
                    elif os.path.lexists(t):issues[i]=tr('同名文件已存在，已跳过') if t==target else tr('XMP 已存在，整组跳过')
                    seen[t]=i
            except (ValueError,OSError):issues[i]=tr('无法读取文件信息')
        self.ready.checked.emit(self.epoch,(issues,counts,snapshots,sizes,free,volumes))

class Thumbnail(QRunnable):
    def __init__(self,path,index,epoch,ready,engine):
        super().__init__()
        self.path=path;self.index=index;self.epoch=epoch
        self.ready=ready;self.engine=engine
    def run(self):
        reason=''
        try:img=image_data(self.path,QSize(480,320),self.engine)[0]
        except Exception as exc:
            img=None
            if str(exc)==tr('没有可用的机内预览'):reason=tr('无可用机内预览，将跳过')
        self.ready.result.emit(self.epoch,self.index,img,reason)
