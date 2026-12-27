"""Rawfold archive queue. Optional recycling is separate from all codec operations."""
if __package__:
    from . import studio_i18n as i18n
    from .studio_i18n import tr
else:
    import studio_i18n as i18n
    from studio_i18n import tr
import json, os, sys, tempfile, subprocess, time, struct
from collections import OrderedDict, Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

# Use the Qt Windows plugin (native windows, pickers, scaling) with grayscale
# glyphs at the final device scale. Respect explicit test/platform overrides.
if __name__=='__main__' and os.name=='nt':
    os.environ.setdefault('QT_QPA_PLATFORM','windows:fontengine=freetype')

from PySide6.QtCore import QLocale, QSettings, Qt, QThread, Signal, QTimer, QVariantAnimation, QEasingCurve, QSize, QPoint, QUrl, QThreadPool
from PySide6.QtGui import QFont, QPixmap, QIcon, QColor, QShortcut, QKeySequence, QDesktopServices
from PySide6.QtWidgets import (QApplication,QMessageBox,QWidget,QLabel,QTableWidget,QTableWidgetItem,
    QHeaderView,QAbstractItemView,QVBoxLayout,QHBoxLayout,QFileDialog,QProgressBar,QSizePolicy,QStackedLayout,
    QDialog,QMenu,QListWidget,QListWidgetItem,QButtonGroup,QScrollArea,QSlider,QCheckBox,QLineEdit,QPlainTextEdit)
if __package__:
    from .photo_exif import Shot,shooting_info
    from .studio_ui import Button,Modes,fade,mark,motion_enabled,preview
    from .studio_design import ensure_type,READING_STYLE,Tick,TabStrip,Backdrop,StatusDelegate,FileDelegate,STYLE,AMBER,DIM,LIGHT,MINT,Film,Elide,icon,glyph,Scope,PanArea,Contact,SizeBars,Glass
    from .app_version import VERSION,BUILD,DISPLAY_VERSION
    from .studio_batch import BatchView
    from . import studio_recycle as recycle
    from .studio_proof import encode,publish,digest,check_sidecars,vault_supported
    from .raw_record import is_raw,is_archive,read_record,target_name,file_times,display_time,side_path,side_snapshot,TYPES,heic_preview
    from .batch import Scan,Thumbnail,Ready,Preflight,child_dir,linked,root_name,FullPreview
    from .studio_heic import HeicUnavailable
else:
    from photo_exif import Shot,shooting_info
    from studio_ui import Button,Modes,fade,mark,motion_enabled,preview
    from studio_design import ensure_type,READING_STYLE,Tick,TabStrip,Backdrop,StatusDelegate,FileDelegate,STYLE,AMBER,DIM,LIGHT,MINT,Film,Elide,icon,glyph,Scope,PanArea,Contact,SizeBars,Glass
    from app_version import VERSION,BUILD,DISPLAY_VERSION
    from studio_batch import BatchView
    import studio_recycle as recycle
    from studio_proof import encode,publish,digest,check_sidecars,vault_supported
    from raw_record import is_raw,is_archive,read_record,target_name,file_times,display_time,side_path,side_snapshot,TYPES,heic_preview
    from batch import Scan,Thumbnail,Ready,Preflight,child_dir,linked,root_name,FullPreview
    from studio_heic import HeicUnavailable

HERE=Path(__file__).resolve().parent
# The CLI skill and the desktop share the same allowlist and accounting.
if getattr(sys,'frozen',False):
    import rawfold_feedback as feedback
else:
    sys.path.insert(0,str(HERE.parent/'skills/rawfold-report/scripts'))
    try:
        import rawfold_feedback as feedback
    finally:
        sys.path.pop(0)
# PyInstaller one-file: __file__ is inside its private extraction directory.
# One-folder: the payload is beside _internal. Never let a neighbouring bin/
# override the embedded engine of a self-contained download.
BUNDLE = HERE.parent if HERE.name=='_internal' and HERE.parent==Path(sys.executable).parent else HERE
LICENSE = BUNDLE/'LICENSE.txt' if getattr(sys,'frozen',False) else HERE.parent/'LICENSE'

def engine(bin_dir=None):
    name='cr2c-lab.exe' if os.name=='nt' else 'cr2c-lab'
    if bin_dir is not None:
        root=Path(bin_dir)
    elif getattr(sys,'frozen',False):
        root=BUNDLE/'bin'
    else:
        root=HERE.parent/'build'/('windows' if os.name=='nt' else 'linux')
        for stage in ('cr3jpeg','cr3guided','raw10'):
            latest=root.parent/stage/root.name
            if (latest/name).is_file():
                root=latest
                break
        if not (root/name).is_file():return HERE/name,'reference'
    exe=root/name
    try:
        r=subprocess.run([exe,'--capabilities'],capture_output=True,timeout=6,
                         creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        marker,isa=r.stdout.decode().split()
        if marker=='cr2c-lab4' and isa in ('avx2','vnni'):
            optimized=root/('cr2c-'+isa+exe.suffix)
            if optimized.is_file():return optimized,isa
        if marker=='cr2c-lab4':return exe,'portable'
    except (ValueError,OSError,subprocess.TimeoutExpired):pass
    return exe,'reference'
EXE,ISA=engine()

def check_preview_type(staged,target):
    # Reject stale naming hints or renamed archives before publishing.
    with staged.open('rb') as f:head=f.read(12)
    if not (head[4:12]==b'ftypheix' if target.suffix.lower()=='.heic' else head.startswith(b'\xff\xd8')):
        raise ValueError(tr('机内预览与目标格式不符，未保存。'))


def run_one(p,mode,folder,step=lambda _:None,proof=lambda _:None,expected=None):
    raw=mode.startswith('pack')
    if raw and not is_raw(p):raise ValueError(tr('请添加相机 RAW 原片'))
    if not raw and not is_archive(p):raise ValueError(tr('请添加 .CR2C.JPG、.RAWARC.JPG 或 .RAWARC.HEIC 归档'))
    if linked(p.lstat()):raise ValueError(tr('跳过文件链接'))
    verify=mode=='verify'
    target=(folder or p.parent)/target_name(p,mode)
    if not verify and os.path.lexists(target): raise FileExistsError(tr('同名文件已存在，已跳过'))
    with tempfile.TemporaryDirectory(dir=None if verify else target.parent) as tmp:
        partial=Path(tmp)/'result'
        if raw:
            if expected is not None and side_snapshot(p)!=expected:
                raise ValueError(tr('排队期间 XMP 已改变，请重新检查'))
            record=encode(EXE,mode,p,partial,step)
            check_preview_type(partial,target)
            if expected is not None and side_snapshot(p)!=expected:
                raise ValueError(tr('归档期间 XMP 已改变，请保留原片和边车'))
            publish(partial,target)
            if digest(target)!=record['archive_sha256']:
                raise RuntimeError(tr('归档在发布时发生变化，请保留原片并检查输出。'))
            proof(record)
            pct=100*(1-record['archive_B']/(record['source_B']+record.get('xmp_B',0)))
            return (tr('逐字节匹配 · ')+(tr('节省 {0:.2f}%').format(pct) if pct>=0 else tr('增加 {0:.2f}%').format(-pct))),target
        metadata=read_record(p) if mode=='unpack' else None
        if metadata and any(os.path.lexists(side_path(target,s['form'])) for s in metadata['sidecars']):
            raise FileExistsError(tr('XMP 目标已存在，整组跳过'))
        # RARC unpack performs native no-replace staging and verifies the
        # DOS flags *after* its final rename. A second rename would change them.
        native=bool(metadata and vault_supported(EXE))
        output=target if native else partial
        args=[EXE,mode,p]+([] if verify else [output])
        r=subprocess.run(args,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if r.returncode: raise RuntimeError(r.stderr.decode(errors='replace').strip() or tr('处理失败'))
        if verify:return tr('内置摘要一致'),p
        if mode=='preview':check_preview_type(partial,target)
        if not native:publish(partial,target)
        if mode=='preview':return tr('已导出'),target
        if metadata and os.name=='nt':
            if target.stat().st_size!=metadata['source_B'] or digest(target)!=metadata['source_sha256']:
                raise ValueError(tr('还原文件内容改变，请检查目录'))
            if any(metadata[k]!=v for k,v in file_times(target).items()):
                raise ValueError(tr('目标时间改变，请检查目录'))
            count=check_sidecars(target,metadata)
            return tr('已还原 · 时间与属性一致')+(f' · XMP × {count}' if count else ''),target
        return tr('已还原内容 · 无文件时间核验'),target

class Queue(QThread):
    update=Signal(int,str,str,bool)
    skippedFile=Signal(int)
    stage=Signal(int,str)
    certified=Signal(int,object)
    def __init__(self,paths,mode,folder,subdirs=None,skip=None,snapshots=None,rows=None):
        super().__init__()
        self.paths=list(paths)
        self.rows=tuple(range(len(paths)) if rows is None else rows)
        self.mode=mode
        self.folder=folder
        self.subdirs=dict(subdirs or {});self.skip=dict(skip or {})
        self.skipped=False;self.snapshots=snapshots
        self.recycle=False;self.identities={}
    def run(self):
        for i in self.rows:
            p=self.paths[i]
            if self.isInterruptionRequested():
                self.skipped=True
                break
            if i in self.skip:
                self.update.emit(i,self.skip[i].replace(tr('将跳过'),tr('已跳过')),'',True)
                continue
            self.update.emit(i,tr('处理中…'),'',False)
            try:
                t=time.monotonic()
                directory=child_dir(self.folder,self.subdirs.get(p,Path())) if self.mode!='verify' else None
                before=recycle.try_stamp(p) if self.recycle else None
                msg,out=run_one(p,self.mode,directory,
                                lambda stage:self.stage.emit(i,stage),
                                lambda rec:self.certified.emit(i,rec),
                                self.snapshots.get(p,{}) if self.snapshots is not None else None)
                if before and before==recycle.try_stamp(p):
                    self.identities[i]=(before,recycle.try_stamp(out))
                self.update.emit(i,msg+f'   {time.monotonic()-t:.1f} s',str(out),True)
            except FileExistsError as e:
                self.skippedFile.emit(i)
                self.update.emit(i,str(e) or tr('同名文件已存在，已跳过'),'',True)
            except Exception as e:
                self.update.emit(i,str(e) or tr('失败'),'',True)

# Display strings belong to the app, not the command-line parser.
def configure_language(code):
    i18n.select(code)
    global ACTIONS, TABS, PRESETS, DETAIL
    ACTIONS=[(tr('完整校验'),'verify'),(tr('还原原片'),'unpack'),(tr('导出预览'),'preview')]
    if ISA!='reference':
        ACTIONS.extend([(tr('标准压缩'),'pack-balanced'),(tr('高压缩'),'pack-refine')])
    else:
        ACTIONS.append((tr('标准压缩'),'pack'))
    TABS={'pack':tr('归档'),'unpack':tr('还原'),'verify':tr('校验'),'preview':tr('导出预览')}
    PRESETS={
     'pack-balanced':(tr('标准压缩'),tr('处理更快，适合大批量归档。'),'bolt'),
     'pack-refine':(tr('高压缩'),tr('优先节省空间，处理时间更长。'),'diamond'),
     'pack':(tr('标准压缩'),tr('旧版核心不保留文件系统信息。'),'bolt')}
    DETAIL={
     'verify':(tr('完整校验'),tr('还原数据并核对归档内置的 SHA-256。不需要原片，也不会另存文件。')),
     'unpack':(tr('还原原片'),tr('另存原始 RAW。新版归档同时还原创建与修改时间；旧版只恢复文件内容。')),
     'preview':(tr('导出预览'),tr('另存全尺寸机内预览，不含 RAW。请保留原归档。'))}


def preferred_language():
    override=os.getenv('RAWFOLD_LANG')
    saved=QSettings('Rawfold', 'Desktop').value('language')
    ui=QLocale.system().uiLanguages()
    return i18n.initial(override if override in ('en','zh') else saved, ui[0] if ui else 'en')


configure_language(preferred_language())
ERRORS=(OSError,ValueError,KeyError,OverflowError,struct.error)

def label(txt='',name='note'):
    q=QLabel(txt);q.setObjectName(name);q.setTextFormat(Qt.PlainText);return q

def box(parent,axis=QVBoxLayout,margin=(0,0,0,0),gap=0):
    layout=axis(parent);layout.setContentsMargins(*margin);layout.setSpacing(gap)
    return layout

def container(name):
    q=QWidget();q.setObjectName(name);q.setAttribute(Qt.WA_StyledBackground);return q

def line():
    q=label('','line');q.setFixedHeight(1);return q

def btn(text,func,art=None,style='',tip='',color=DIM,side=17):
    b=Button(text)
    b.setObjectName(style)
    if art:b.setIcon(icon(art,color,side));b.setIconSize(QSize(side,side))
    if tip:b.setToolTip(tip)
    b.setAccessibleName(tip or text)
    b.clicked.connect(func)
    if not text:b.setFixedSize(32,32)
    return b

def restyle(widget,key,value):
    widget.setProperty(key,value)
    widget.style().unpolish(widget);widget.style().polish(widget)

@dataclass
class PendingView:
    query: str
    source: str | None
    marked: bool
    issues: bool
    unchecked: set
    folder: Path | None
    chosen: bool
    retrying: bool
    skipped: str

    def scoped(self):
        return bool(self.query.strip() or self.source is not None or self.marked or
                    self.issues or self.unchecked or self.retrying)


class Studio(QWidget):
    def __init__(self):
        super().__init__()
        ensure_type()
        face=QFont('Rawfold Sans')
        face.setStyleStrategy(QFont.PreferAntialias | QFont.NoSubpixelAntialias)
        face.setHintingPreference(QFont.PreferVerticalHinting)
        self.setFont(face)
        self.setObjectName('window');self.setStyleSheet(STYLE)
        self.setWindowTitle('Rawfold')
        self.setWindowIcon(QIcon(mark()));self.setAcceptDrops(True)
        self.reading=False
        self.normalBatch=QSize(624,416)
        self.setMinimumSize(552,388)
        self.resize(624,416)
        self.expanded=False
        self.batchSize=self.size()
        self.batchPosition=None
        self.fileSizeHint=QSize(1160,732)
        self.batchReady=self.batchSkipped=self.batchBytes=self.batchXmp=0
        self.coverRows=()
        self.inputBytes=self.inputXmp=0
        self.skipLabel='';self.skipName=''
        self.batchName='';self.batchTypes='';self.destinationError='';self.batchMessage=''
        self.compact=None
        self.destChosen=False
        self.freeSpace={};self.volumes={};self.outputSizes={}
        self.unchecked=set();self.jobRows=None;self.readyRows={};self.anchorPath=None
        self.problems=set();self.shown=0;self.wrongType=False
        self.paths=[];self.outputs={};self.folder=None;self.worker=None
        self.scan=None;self.roots={};self.rel={};self.skippedInfo='';self.batch=False
        self.recursive=True;self.fsEnabled=vault_supported(EXE)
        self.thumbPool=QThreadPool(self);self.thumbPool.setMaxThreadCount(2)
        self.ready=Ready(self);self.ready.result.connect(self.thumb_ready)
        self.ready.checked.connect(self.planned)
        self.ready.full.connect(self.full_ready)
        self.heicPending=None;self.heicPath=None;self.heicFrame=None
        self.filteredRows=[];self.checkEpoch=0;self.sideInfo={};self.xmpCounts={};self.conflicts={};self.badPreview={};self.waitingCheck=False
        self.cache=OrderedDict();self.pending=set();self.generation=0
        self.proofs={};self.active=-1;self.phase='';self.lastReport=None;self.batchSuccess=set();self.missed=0
        self.reset_recycle()
        self.saved={True:[],False:[]}
        # The RAW and archive queues have separate, explicit scopes. A tab
        # change must not expand a filtered run or re-use its destination.
        self.pendingViews={}
        self.jobStopped=False
        self.jobSkipped=set()
        self.jobUntouched=set()
        self.retrying=False
        self.lastImage=None;self.lastFit=None;self.bytes={}
        self.lastPack='pack';self.processed=0;self.completedMode=''
        self.action=Modes(self);self.action.hide()
        for txt,m in ACTIONS:self.action.addItem(txt,m)
        if self.action.findData('pack-refine')>=0:self.action.setCurrentIndex(self.action.findData('pack-refine'))
        self.thumbs=QTimer(self);self.thumbs.setInterval(16);self.thumbs.timeout.connect(self.load_thumb)
        self.delay=QTimer(self);self.delay.setSingleShot(True);self.delay.timeout.connect(self.show_photo)
        self.artwork=Backdrop(motion_enabled)
        box(self).addWidget(self.artwork)
        root=box(self.artwork)
        self.header=container('header');self.header.setFixedHeight(68)
        root.addWidget(self.header)
        self.setup_bar()
        self.scanrow=container('scanrow');root.addWidget(self.scanrow);self.scanrow.hide()
        band=box(self.scanrow,QHBoxLayout,(22,6,18,6),15)
        self.scantext=label(tr('正在查找 RAW…'),'plain');band.addWidget(self.scantext)
        self.scanning=QProgressBar();self.scanning.setRange(0,0);self.scanning.setFixedHeight(4)
        self.scanning.setTextVisible(False);band.addWidget(self.scanning,1)
        band.addWidget(btn(tr('取消扫描'),self.cancel_scan,'remove','outline'))
        self.workspace=container('workspace');root.addWidget(self.workspace,1)
        body=box(self.workspace,QHBoxLayout)
        left=QVBoxLayout();left.setSpacing(0);body.addLayout(left,1)
        self.batchbar=container('batchbar');left.addWidget(self.batchbar)
        self.batchbar.setFixedHeight(56)
        bb=box(self.batchbar,QHBoxLayout,(18,0,14,0),10)
        self.batchHeading=label(tr('归档队列'),'filename');bb.addWidget(self.batchHeading)
        self.sourceSummary=Elide('','muted');self.sourceSummary.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        bb.addWidget(self.sourceSummary,1)
        self.query=QLineEdit();self.query.setObjectName('query')
        self.query.setClearButtonEnabled(True);self.query.setFixedSize(175,30)
        self.query.setPlaceholderText(tr('查找文件或目录'));self.query.setAccessibleName(tr('按名称或目录筛选，仅处理当前显示且勾选的文件'))
        self.query.textChanged.connect(self.filter_issues)
        bb.addWidget(self.query)
        self.issues=btn(tr('只看问题'),self.filter_issues,style='issue');self.issues.setCheckable(True)
        self.issues.setFixedHeight(31);bb.addWidget(self.issues)
        self.view=container('view');left.addWidget(self.view,1)
        self.rail=container('rail');left.addWidget(self.rail)
        self.side=container('side');self.side.setFixedWidth(324);body.addWidget(self.side)
        self.setup_viewer();self.setup_rail();self.setup_side()
        self.setup_workspace(root,body,left,bb)
        self.quick=BatchView(self)
        self.batchReveal=fade(self.quick)
        root.addWidget(self.welcome,1)
        root.addWidget(self.quick,1)
        self.workspace.hide();self.quick.hide()
        self.totals=container('totals');self.totals.setFixedHeight(90)
        left.insertWidget(0,self.totals)
        cells=box(self.totals,QHBoxLayout,(23,14,17,14),18)
        self.stats=[]
        for i in range(4):
            if i:
                divider=label('','statDivider');divider.setFixedSize(1,39);cells.addWidget(divider)
            group=QVBoxLayout();group.setSpacing(2);cells.addLayout(group,1)
            title=label('','statName');num=label('','statValue')
            num.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            group.addWidget(title);group.addWidget(num)
            self.stats.append((title,num))
        self.controls=[self.trial,self.samePlace,self.markAll,self.markedOnly,self.selectOne,self.unfilter,self.addfolder,self.folderPick,self.pick,self.include,self.addbtn,self.clearbtn,self.removebtn,self.action,self.where,self.resume,self.nextBatch,
                       self.tabs,self.choices,self.useOutputs]
        self.action.currentIndexChanged.connect(self.mode_changed)
        self.mode_changed()
        self.listKeys=[]
        for preview in (self.image,self.film):
            zoom=QShortcut(QKeySequence('Space'),preview)
            zoom.setContext(Qt.WidgetShortcut);zoom.setAutoRepeat(False)
            zoom.activated.connect(self.enlarge)
        for shortcut,fn in [(QKeySequence.Open,self.choose),('Ctrl+Shift+O',self.choose_folder),
                            ('Left',lambda:self.step(-1)),('Right',lambda:self.step(1)),
                            ('X',self.toggle_mark),('Ctrl+A',lambda:self.mark_visible(True)),('Ctrl+Shift+A',lambda:self.mark_visible(False)),('G',self.grid_view),('P',self.glass_view),('Delete',self.remove),('Ctrl+L',self.toggle_table),('Ctrl+F',self.find_in_queue),('F',self.focus_view),
                            ('Esc',self.escape_view)]:
            key=QKeySequence(shortcut)
            q=QShortcut(key,self);q.activated.connect(fn)
            if shortcut in ('Left','Right','X','Ctrl+A','Ctrl+Shift+A','Delete','P','F'):
                self.listKeys.append(q);q.setEnabled(False)
        self.refresh()
        self.setFocus(Qt.OtherFocusReason)
        # Keep native caption controls, resize, snap and keyboard handling.
        if os.name=='nt' and QApplication.platformName()=='windows':
            import ctypes as c
            try:
                dark=c.c_int(1)  # DWMWA_USE_IMMERSIVE_DARK_MODE
                c.windll.dwmapi.DwmSetWindowAttribute(c.c_void_p(self.winId()),20,c.byref(dark),c.sizeof(dark))
            except (AttributeError,OSError):pass

    def setup_bar(self):
        bar=box(self.header,QHBoxLayout,(30,0,22,0),0)
        self.returnBatch=btn(tr(' 返回概览'),self.show_batch,'left','outline',tr('收起清单，返回本批概览'))
        bar.addWidget(self.returnBatch);self.returnBatch.hide()
        self.wordmark=container('wordmark')
        brand=box(self.wordmark,QHBoxLayout,gap=8)
        logo=label();pix=mark();pix.setDevicePixelRatio(5);logo.setPixmap(pix)
        brand.addWidget(logo);brand.addWidget(label('Rawfold','brand'));bar.addWidget(self.wordmark)
        bar.addStretch()
        self.tabs=TabStrip(motion_enabled);self.tabs.setFixedHeight(38);bar.addWidget(self.tabs)
        tabs=box(self.tabs,QHBoxLayout,(0,3,0,3),0);self.nav={}
        self.group=QButtonGroup(self)
        for mode,title in TABS.items():
            button=btn(title,lambda checked=False,m=mode:self.change(self.lastPack if m=='pack' else m))
            button.setCheckable(True);button.setFixedSize(max(86 if mode=='preview' else 66,button.fontMetrics().horizontalAdvance(title)+20),32)
            self.group.addButton(button);tabs.addWidget(button);self.nav[mode]=button
        bar.addSpacing(10)
        self.fileActions=container('fileActions')
        edit=box(self.fileActions,QHBoxLayout,gap=6);bar.addWidget(self.fileActions)
        self.addfolder=btn(tr(' 添加文件夹'),self.choose_folder,'folder','outline',tr('添加文件夹   Ctrl+Shift+O'),LIGHT,17)
        self.addbtn=btn(tr(' 添加文件'),self.choose,'plus','flat',tr('添加文件   Ctrl+O'),LIGHT,17)
        for b in (self.addfolder,self.addbtn):
            b.setFixedHeight(34);edit.addWidget(b)
        self.info=btn('',self.settings,'more',tip=tr('导出机内预览、核验报告和设置'),color=LIGHT,side=20)
        self.info.setObjectName('moreMenu');self.info.setFixedSize(36,36)
        bar.addWidget(self.info)

    def setup_viewer(self):
        self.stack=QStackedLayout(self.view);self.stack.setContentsMargins(0,0,0,0)
        self.welcome=container('welcome')
        self.stack.addWidget(QWidget())  # preserve viewer indices for shortcuts
        center=box(self.welcome,QVBoxLayout,(32,0,32,18),0)
        center.addStretch(5)
        self.dropIcon=label()
        center.addWidget(self.dropIcon,0,Qt.AlignHCenter)
        center.addSpacing(12)
        self.dropTitle=label('','hero')
        self.dropHint=label('','intro')
        center.addWidget(self.dropTitle,0,Qt.AlignHCenter)
        center.addSpacing(5)
        center.addWidget(self.dropHint,0,Qt.AlignHCenter)
        center.addSpacing(22)
        actions=QHBoxLayout();actions.setSpacing(12);center.addLayout(actions)
        actions.addStretch()
        self.folderPick=btn(tr('添加文件夹'),self.choose_folder,'folder','primary',tr('添加文件夹   Ctrl+Shift+O'),'#20160c',20)
        self.folderPick.setFixedSize(164,48);actions.addWidget(self.folderPick)
        self.pick=btn(tr('选择文件'),self.choose,'file','secondary',tr('选择多个文件   Ctrl+O'),LIGHT,20)
        self.pick.setFixedSize(156 if i18n.language()=='en' else 136,48);actions.addWidget(self.pick)
        actions.addStretch()
        center.addSpacing(12)
        self.include=Tick(tr('包含子文件夹'));self.include.setChecked(True)
        self.include.setFixedHeight(32)
        self.include.toggled.connect(self.set_recursive)
        center.addWidget(self.include,0,Qt.AlignHCenter)
        self.helpLine=label('','notice');self.helpLine.setWordWrap(True)
        self.helpLine.setAlignment(Qt.AlignCenter)
        center.addWidget(self.helpLine)
        center.addStretch(5)
        foot=QHBoxLayout();foot.setSpacing(7);center.addLayout(foot)
        safe=label();safe.setPixmap(glyph('verify',MINT,20));foot.addWidget(safe)
        self.dropSafety=label('','trust')
        foot.addWidget(self.dropSafety);foot.addStretch()
        self.trial=btn(tr('试用示例 '),self.example,'arrow','trial',tr('用内置示例体验校验与还原'),LIGHT,18)
        self.trial.setFixedHeight(34)
        self.trial.setLayoutDirection(Qt.RightToLeft)
        self.trial.setVisible(self.example_path().is_file())
        foot.addWidget(self.trial)
        page=container('page');self.stack.addWidget(page)
        viewer=box(page,QVBoxLayout,(17,6,17,5),5)
        top=QHBoxLayout();top.setSpacing(5);viewer.addLayout(top)
        self.filename=Elide('','filename');self.filename.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.ordinal=label('','count')
        top.addWidget(self.ordinal);top.addSpacing(8);top.addWidget(self.filename,1)
        self.previewStatus=label('','muted');top.addWidget(self.previewStatus)
        top.addSpacing(10)
        self.loupe=btn('',self.glass_view,'loupe',tip=tr('原位放大镜   P'))
        self.loupe.setCheckable(True);top.addWidget(self.loupe)
        self.zoom=btn('100%',self.enlarge,tip=tr('以 100% 查看机内预览   空格'))
        top.addWidget(self.zoom)
        self.focusbtn=btn('',self.focus_view,'expand',tip=tr('专注看图   F'))
        self.focusbtn.setCheckable(True);top.addWidget(self.focusbtn)
        self.image=Glass(self.load_full,self.enlarge)
        self.image.setFocusPolicy(Qt.StrongFocus)
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setWordWrap(True)
        self.image.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        self.image.setMinimumSize(160,122)
        self.image.setToolTip(tr('按住拖动查看原尺寸局部，双击打开 100% 预览'))
        self.reveal=fade(self.image)
        viewer.addWidget(self.image,1)
        under=QHBoxLayout();under.setSpacing(5);viewer.addLayout(under)
        self.meta=Elide('','exposure')
        self.meta.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        under.addWidget(self.meta,1)
        self.fileSize=label('','count');under.addWidget(self.fileSize)
        under.addSpacing(8)
        self.back=btn('',lambda:self.step(-1),'left',tip=tr('上一张   ←'),side=19)
        self.next=btn('',lambda:self.step(1),'right',tip=tr('下一张   →'),side=19)
        under.addWidget(self.back);under.addWidget(self.next)
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels([tr('文件与目录'),tr('文件大小'),tr('状态'),tr('格式'),'XMP'])
        self.table.horizontalHeader().moveSection(3,1)
        self.table.horizontalHeader().moveSection(4,3)
        self.table.setColumnWidth(3,75)
        self.table.setTextElideMode(Qt.ElideMiddle)
        self.table.verticalHeader().hide();self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(49)
        self.table.setIconSize(QSize(68,46));self.table.setWordWrap(False)
        self.table.cellDoubleClicked.connect(self.inspect_item)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setColumnWidth(1,100)
        self.table.setItemDelegateForColumn(0,FileDelegate(self.table))
        self.table.setItemDelegate(StatusDelegate(self.table))
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        self.table.currentCellChanged.connect(self.selected)
        self.stack.addWidget(self.table)

    def setup_rail(self):
        rail=box(self.rail,QVBoxLayout,(12,3,12,5),2)
        toolbar=QHBoxLayout();toolbar.setSpacing(3);rail.addLayout(toolbar)
        self.single=btn('',lambda:self.switch_view(1),'frame',tip=tr('单张查看'))
        self.gridbtn=btn('',self.grid_view,'grid',tip=tr('接触表   G'))
        self.listbtn=btn('',lambda:self.switch_view(2),'list',tip=tr('文件队列   Ctrl+L'))
        for b in (self.single,self.gridbtn,self.listbtn):
            b.setCheckable(True);b.setFixedSize(30,27);toolbar.addWidget(b)
        self.listbtn.setChecked(True)
        self.count=label('','count');toolbar.addSpacing(8);toolbar.addWidget(self.count)
        toolbar.addStretch()
        self.density=container('density')
        self.density.setSizePolicy(QSizePolicy.Maximum,QSizePolicy.Preferred)
        sizes=box(self.density,QHBoxLayout,gap=9)
        sizes.addWidget(label(tr('缩略图'),'muted'))
        self.scale=QSlider(Qt.Horizontal);self.scale.setObjectName('density')
        self.scale.setRange(0,4);self.scale.setValue(2);self.scale.setFixedWidth(104)
        self.scale.setAccessibleName(tr('接触表缩略图大小'))
        sizes.addWidget(self.scale);toolbar.addWidget(self.density);toolbar.addSpacing(9)
        self.follow=btn(tr('跟随进度'),self.track,'target',tip=tr('跟随正在处理的照片'))
        self.follow.setCheckable(True);self.follow.setChecked(True);self.follow.hide()
        toolbar.addWidget(self.follow)
        self.removebtn=btn('',self.remove,'remove',tip=tr('从队列移除选中照片   Delete'))
        toolbar.addWidget(self.removebtn)
        self.clearbtn=btn(tr('清空队列'),self.ask_clear,tip=tr('移出全部项目，不删除磁盘文件'))
        toolbar.addWidget(self.clearbtn)
        self.film=Film();rail.addWidget(self.film)
        self.film.currentRowChanged.connect(self.select)
        self.film.itemDoubleClicked.connect(self.enlarge)
        self.grid=Contact(self.film.model());self.stack.addWidget(self.grid)
        self.grid.set_scale(278)
        self.scale.valueChanged.connect(lambda v:self.grid.set_scale((155,210,278,345,425)[v]))
        for pane in (self.grid,self.film,self.table):
            pane.verticalScrollBar().valueChanged.connect(self.request_thumbs)
            pane.horizontalScrollBar().valueChanged.connect(self.request_thumbs)
        self.grid.clicked.connect(lambda index:self.select(index.row()))
        self.grid.doubleClicked.connect(lambda index:self.switch_view(1))
        self.grid.selectionModel().currentChanged.connect(lambda index,_:self.select(index.row()))

    def setup_side(self):
        shell=box(self.side)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet('QScrollArea{background:transparent;border:0;}')
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        shell.addWidget(self.scroll,1)
        holder=container('inspector');self.scroll.setWidget(holder)
        s=box(holder,QVBoxLayout,(21,19,20,12),14)
        self.heading=label('','title');s.addWidget(self.heading)
        self.omitted=label('','plain');self.omitted.setStyleSheet('color:#ffb474')
        self.omitted.setWordWrap(True);s.addWidget(self.omitted)
        self.coverage=container('coverage');s.addWidget(self.coverage)
        checks=box(self.coverage,gap=8);self.checkedRows=[]
        for name in (tr('逐字节与 SHA-256'),tr('创建与修改时间')):
            row=QHBoxLayout();checks.addLayout(row)
            item=label();item.setFixedWidth(22);row.addWidget(item)
            row.addWidget(label(name,'plain'));row.addStretch()
            count=label('','pass');row.addWidget(count);self.checkedRows.append((item,count))
        checks.addSpacing(3);checks.addWidget(line())
        self.results=container('results');r=box(self.results,gap=5);s.addWidget(self.results)
        metric=QHBoxLayout();r.addLayout(metric)
        self.savings=label('','metric');metric.addWidget(self.savings);metric.addStretch()
        self.ratioTitle=label(tr('空间节省'),'note');metric.addWidget(self.ratioTitle)
        self.reduction=label('','note');r.addWidget(self.reduction)
        self.bars=SizeBars();r.addWidget(self.bars);r.addSpacing(6);r.addWidget(line())

        self.config=container('config');c=box(self.config,gap=12);s.addWidget(self.config)
        self.batchHint=label('','note')
        self.batchHint.setWordWrap(True);c.addWidget(self.batchHint)
        self.choices=container('choices');options=box(self.choices,gap=7);c.addWidget(self.choices)
        title=QHBoxLayout();options.addLayout(title);self.presetTitle=label(tr('压缩级别'),'section');title.addWidget(self.presetTitle);title.addStretch()
        segments=container('selectors');segments.setFixedHeight(40)
        row=box(segments,QHBoxLayout,(4,4,4,4),3);options.addWidget(segments);self.cards={}
        for mode in PRESETS:
            if self.action.findData(mode)<0:continue
            name,hint,_=PRESETS[mode]
            card=btn(name,lambda checked=False,m=mode:self.change(m),style='preset',tip=hint)
            card.setCheckable(True);card.setFixedHeight(30)
            row.addWidget(card,1);self.cards[mode]=card
        self.description=label('','note');options.addWidget(self.description)
        self.detail=label('','plain');self.detail.setWordWrap(True);c.addWidget(self.detail)
        self.location=container('location');d=box(self.location,gap=9)
        loc=QHBoxLayout();d.addLayout(loc);loc.addWidget(label(tr('保存到'),'section'));loc.addStretch()
        self.samePlace=Tick(tr('原文件旁'));self.samePlace.setToolTip(tr('明确允许写在各原文件旁边，不覆盖现有文件'))
        self.samePlace.clicked.connect(self.place_near);loc.addWidget(self.samePlace)
        self.where=btn(tr('  选择目标文件夹…'),self.change_dest,'folder','destination',color='#ffc081',side=18)
        self.where.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed);self.where.setMinimumWidth(0);self.where.setFixedHeight(41)
        d.addWidget(self.where);c.insertWidget(0,self.location)
        self.diskLine=label('','note');self.diskLine.setWordWrap(True);d.addWidget(self.diskLine)
        self.destSample=Elide('','muted');self.destSample.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        d.addWidget(self.destSample);d.addWidget(line())
        self.description.setWordWrap(True)
        self.safety=label('','note');self.safety.setWordWrap(True);c.addWidget(self.safety)
        self.delivered=Elide('','pass');self.delivered.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        c.addWidget(self.delivered);self.delivered.hide()
        self.stored=container('stored');self.stored.hide();stored=box(self.stored,gap=7);c.addWidget(self.stored)
        stored.addWidget(line())
        self.storedHeading=label('','section');stored.addWidget(self.storedHeading)
        self.storedName=Elide('','plain');stored.addWidget(self.storedName)
        self.storedName.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.storedTimes=label('','note');self.storedTimes.setWordWrap(True);stored.addWidget(self.storedTimes)
        self.guarantee=container('guard');g=box(self.guarantee,gap=6);c.addWidget(self.guarantee)
        g.addSpacing(3);g.addWidget(line());g.addSpacing(7)
        head=QHBoxLayout();g.addLayout(head)
        guard=label();guard.setPixmap(glyph('verify',MINT,18));head.addWidget(guard)
        head.addSpacing(8);head.addWidget(label(tr('逐张还原验证'),'section'));head.addStretch()
        head.addWidget(label(tr('始终开启'),'pass'))
        txt=label(tr('还原后核对每个字节、SHA-256、文件时间及属性。验证通过才保存。') if self.fsEnabled else
                  tr('此核心只校验文件内容，不保存文件时间。'),'note')
        txt.setWordWrap(True);g.addWidget(txt)
        self.steps=container('steps');t=box(self.steps,gap=9);s.addWidget(self.steps)
        self.currentJob=Elide('','filename');self.currentJob.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        t.addWidget(self.currentJob);t.addWidget(line())
        self.checkpoints=[]
        for txt in (tr('编码并写入暂存文件'),tr('独立还原 RAW'),tr('核对字节、摘要与文件信息')):
            row=QHBoxLayout();t.addLayout(row);bullet=label();bullet.setFixedWidth(23)
            name=label(txt,'plain');row.addWidget(bullet);row.addWidget(name);row.addStretch()
            self.checkpoints.append((bullet,name))
        self.liveStats=label('','note');t.addSpacing(4);t.addWidget(self.liveStats)
        self.selectedProof=container('selected');panel=box(self.selectedProof,gap=9);s.addWidget(self.selectedProof)
        h=QHBoxLayout();panel.addLayout(h)
        self.proofTitle=Elide('','filename');self.proofTitle.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        h.addWidget(self.proofTitle,1);self.proofState=label('','pass')
        h.addWidget(self.proofState);self.proofBytes=label('','note');self.proofBytes.setWordWrap(True)
        panel.addWidget(self.proofBytes)
        self.fileStat=label('','plain');panel.addWidget(self.fileStat)
        self.fileClock=label('','note');self.fileClock.setWordWrap(True);panel.addWidget(self.fileClock)
        self.hashBox=container('proof');hb=box(self.hashBox,QVBoxLayout,(12,10,12,9),6)
        z=QHBoxLayout();hb.addLayout(z);z.addWidget(label('SHA-256','section'));z.addStretch()
        self.hashMatch=label(tr('一致'),'pass');z.addWidget(self.hashMatch)
        self.digests=[]
        for name in (tr('原片'),tr('还原')):
            row=QHBoxLayout();hb.addLayout(row);row.addWidget(label(name,'muted'));row.addSpacing(13)
            val=label('','hash');val.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            row.addWidget(val,1);self.digests.append(val)
        panel.addWidget(self.hashBox)
        self.photoInfo=container('photoInfo');inf=box(self.photoInfo,gap=9);s.addWidget(self.photoInfo)
        inf.addWidget(line());inf.addSpacing(4)
        self.scope=Scope();inf.addWidget(self.scope)
        self.scope.setToolTip(tr('基于机内预览的 RGB 分布，非 RAW 测光数据'))
        self.shotInfo=container('shotInfo');inf.addWidget(self.shotInfo)
        info=box(self.shotInfo,QVBoxLayout,(0,3,0,0),5)
        self.shotValues=[]
        for name in (tr('相机'),tr('镜头')):
            row=QHBoxLayout();row.setSpacing(14);info.addLayout(row)
            row.addWidget(label(name,'muted'))
            value=Elide('','plain');value.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            value.setAccessibleName(name);row.addWidget(value,1);self.shotValues.append(value)
        info.addSpacing(1)
        settings=QHBoxLayout();settings.setSpacing(6);info.addLayout(settings)
        for name in (tr('焦距'),tr('光圈'),tr('快门'),'ISO'):
            col=QVBoxLayout();col.setSpacing(1);settings.addLayout(col)
            col.addWidget(label(name,'count'))
            value=label('','plain');value.setAccessibleName(name)
            col.addWidget(value);self.shotValues.append(value)
            if name!='ISO':settings.addStretch()
        self.noExif=label(tr('未读取到拍摄信息'),'muted');inf.addWidget(self.noExif)
        self.show_shot(Shot())
        self.scroll.verticalScrollBar().rangeChanged.connect(self.update_caption)
        s.addStretch()
        self.bottom=container('bottom')
        self.summary=Elide('','section');self.counter=label(tr('就绪'),'note')
        self.progress=QProgressBar();self.progress.setTextVisible(False);self.progress.setFixedHeight(5)
        self.progress.setRange(0,1000);self.progress.setValue(0)
        self.slide=QVariantAnimation(self);self.slide.setDuration(190)
        self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(lambda x:self.progress.setValue(int(x)))
        self.status=label('','note');self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.useOutputs=btn(tr(' 校验归档'),self.open_results,'verify','outline',color=MINT,side=17)
        self.useOutputs.setFixedHeight(34)
        self.go=btn(tr(' 开始归档'),self.start,style='go');self.go.setMinimumWidth(151)
        self.go.setSizePolicy(QSizePolicy.Minimum,QSizePolicy.Fixed)
        self.go.setFixedHeight(44)
        self.reportBtn=btn(tr(' 导出核验报告'),self.export_dialog,'report','outline',tip=tr('另存本批逐张比对记录（JSON）'))
        self.reportBtn.setFixedHeight(34)
        self.failures=btn(tr('转到未完成项'),self.jump_failure,'next','jump',tr('在列表中选中下一张未完成的照片'),'#ffa180')
        self.failures.hide()
        self.device=container('device')
        bottom=box(self.device,QHBoxLayout,gap=6);bottom.addStretch()
        chip=label();chip.setPixmap(glyph('chip','#929aa5',14));bottom.addWidget(chip)
        device={'vnni':'AVX-512 VNNI','avx2':'AVX2','portable':'CPU','reference':tr('兼容核心')}[ISA]
        bottom.addWidget(label(tr('本地处理  ·  ')+device,'chip'));bottom.addStretch()
        self.set_dest(None,chosen=False)

    def setup_workspace(self,root,body,left,bb):
        self.backView=2;self.originalOrder=None
        self.scopeKey=None;self.sourceData=[];self.sourceCounts={}
        self.sourceRail=container('sourceRail')
        rail=box(self.sourceRail,gap=6)
        title=QHBoxLayout();rail.addLayout(title)
        title.addWidget(label(tr('来源'),'section'));title.addStretch()
        self.sourceCount=label('','muted');title.addWidget(self.sourceCount)
        self.sources=QListWidget();self.sources.setObjectName('sources')
        self.sources.setIconSize(QSize(16,16));self.sources.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sources.setTextElideMode(Qt.ElideMiddle);self.sources.setAccessibleName(tr('仅处理此来源内的勾选项'))
        self.sources.currentRowChanged.connect(self.filter_source)
        rail.addWidget(self.sources);rail.addWidget(line())
        self.config.layout().insertWidget(0,self.sourceRail)
        self.sourceMenu=btn(tr('全部来源'),self.pick_source,'down','sourceMenu',tr('选择来源，限定处理范围'))
        self.sourceMenu.setLayoutDirection(Qt.RightToLeft)
        self.batchHeading.hide();bb.insertWidget(0,self.sourceMenu)
        self.details=btn('',self.update_scope,'info',tip=tr('拍摄信息与预览直方图'))
        self.details.setCheckable(True);self.details.setChecked(True)
        self.queueMenu=btn('',self.queue_actions,'more',tip=tr('移出项目、清空队列或重做任务'),side=19)
        self.queueMenu.setFixedSize(35,32)
        for b in (self.follow,self.listbtn,self.gridbtn,self.single,self.details,self.queueMenu):bb.addWidget(b)
        self.single.setToolTip(tr('单张查看   ·   Esc 返回'))
        self.table.setAccessibleName(tr('文件与归档状态。X 切换勾选，Shift 点击勾选一段。'))
        self.nav['pack'].setToolTip(tr('添加原片并无损归档'))
        self.noMatches=container('none')
        blank=box(self.noMatches);blank.addStretch()
        blank.addWidget(label(tr('没有符合条件的照片'),'title'),0,Qt.AlignCenter)
        self.unfilter=btn(tr('清除筛选'),self.reset_filter,'reset','outline')
        blank.addSpacing(16);blank.addWidget(self.unfilter,0,Qt.AlignCenter);blank.addStretch()
        left.insertWidget(1,self.noMatches,1);self.noMatches.hide()
        self.pickbar=container('pickbar');self.pickbar.setFixedHeight(49);left.addWidget(self.pickbar)
        picks=box(self.pickbar,QHBoxLayout,(18,0,16,0),12)
        self.markAll=Tick(tr('全选'));self.markAll.clicked.connect(self.mark_visible)
        self.markAll.setToolTip(tr('仅切换当前可见照片。Ctrl+A 全选，Ctrl+Shift+A 取消'))
        self.markedOnly=btn(tr('仅看勾选'),self.filter_issues,tip=tr('只显示已勾选照片'))
        self.markedOnly.setCheckable(True)
        self.selectOne=btn(tr('勾选本张'),self.toggle_mark,'tick',tip=tr('切换当前照片的勾选   X'))
        self.selectOne.setCheckable(True)
        self.count.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        for b in (self.markAll,self.selectOne,self.markedOnly):picks.addWidget(b)
        picks.addWidget(self.count,1)
        self.resetView=btn(tr('清除筛选'),self.reset_filter,'reset','link')
        picks.addWidget(self.resetView)
        self.scale.setFixedWidth(96);picks.addWidget(self.density)
        self.typesLine=Elide('','muted')
        self.typesLine.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.typesLine.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
        picks.addWidget(self.typesLine,1)
        self.device.setToolTip(tr('全部处理均在本机完成'));picks.addWidget(self.device)
        self.banner=container('verdict')
        summary=box(self.banner,gap=9)
        self.verdict=label('','verdict');summary.addWidget(self.verdict)
        self.verdictNote=label('','note');self.verdictNote.setWordWrap(True);summary.addWidget(self.verdictNote)
        self.scroll.widget().layout().insertWidget(1,self.banner)
        self.showProof=btn(tr(' 单张凭证'),self.inspect_proof,'verify','outline')
        self.locate=btn(tr(' 定位原片'),self.locate_original,'folder','outline')
        self.selectedProof.layout().addWidget(self.locate)
        self.selectedProof.layout().addWidget(self.showProof)
        left.insertWidget(1,self.omitted)
        self.omitted.setContentsMargins(18,8,10,8)
        self.omitted.setStyleSheet('color:#ffc18a;background:#30251c')
        self.side.layout().addWidget(self.bottom)
        dock=box(self.bottom,QVBoxLayout,(19,15,19,18),10)
        self.taskLine=container('task');dock.addWidget(self.taskLine)
        live=box(self.taskLine,gap=7)
        self.summary.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        live.addWidget(self.summary);live.addWidget(self.progress);live.addWidget(self.counter)
        live.addWidget(self.status)
        self.status.setWordWrap(True)
        self.finishAction=btn(tr(' 打开目录'),self.finish_action,'folder','primary',color='#25180e')
        self.finishAction.setFixedHeight(43)
        self.nextBatch=btn(tr('下一批'),self.start_over,'plus','outline')
        self.resume=btn(tr('返回队列'),self.retry,'reset','outline')
        self.afterActions=container('afterActions')
        aft=box(self.afterActions,QHBoxLayout,gap=7)
        aft.addWidget(self.resume,1);aft.addWidget(self.nextBatch,1)
        self.saveActions=container('saveActions')
        actions=box(self.saveActions,QHBoxLayout,gap=7)
        actions.addWidget(self.reportBtn,1);actions.addWidget(self.useOutputs,1)
        self.destinationReceipt=container('destinationReceipt')
        to=box(self.destinationReceipt,gap=4)
        to.addWidget(label(tr('当前归档位置'),'muted'))
        self.receiptFolder=Elide('','plain');self.receiptName=Elide('','pass')
        for row in (self.receiptFolder,self.receiptName):
            row.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);to.addWidget(row)
        self.destinationReceipt.hide()
        for w in (self.failures,self.saveActions,self.afterActions,self.destinationReceipt,self.finishAction,self.go):dock.addWidget(w)
        self.clearbtn.hide();self.removebtn.hide()
        self.removebtn.setToolTip(tr('从队列移除当前项，不删除原片'))
        self.rail.layout().setContentsMargins(14,0,15,2)
        self.clearbtn.setObjectName('clearBatch');self.removebtn.setObjectName('clearBatch')

    def start_over(self):
        self.clear()
        self.set_dest(None,chosen=False)
        if True not in self.pendingViews:self.change(self.lastPack)

    def finish_action(self):
        if self.problems:self.prepare_missing()
        else:self.next_task()

    def show_batch(self):
        if not self.expanded:return
        if self.focusbtn.isChecked():self.focus_view()
        self.listbtn.setChecked(True);self.switch_view(2)
        self.set_workspace(False)

    def show_files(self):
        if not self.expanded and self.paths:self.set_workspace(True)

    def batch_minimum(self):
        return QSize(656,444) if self.reading else QSize(552,388)

    def reading_size(self,on):
        if self.reading==on:return
        normal=not self.isMaximized() and not self.isFullScreen()
        if on:self.normalBatch=self.size() if normal and not self.expanded else self.batchSize
        self.reading=on
        # Scale the compact text hierarchy, not the entire Qt application.
        self.setStyleSheet(STYLE+(READING_STYLE if on else ''))
        self.batchSize=self.normalBatch.expandedTo(self.batch_minimum())
        self.folderPick.setFixedWidth(184 if on else 164)
        self.pick.setFixedWidth(156 if on else 136)
        side=22 if on else 20
        for b in (self.folderPick,self.pick):
            b.setFixedHeight(52 if on else 48)
            b.setIconSize(QSize(side,side))
        for key,b in self.nav.items():
            b.setFixedWidth((98 if on else 86) if key=='preview' else 72 if on else 66)
        self.quick.set_reading(on)
        if not self.expanded:
            self.setMinimumSize(self.batch_minimum())
            if normal:self.resize(self.batchSize)
        self.sync_batch()

    def set_workspace(self,expanded):
        normal=not self.isMaximized() and not self.isFullScreen()
        centre=self.geometry().center()
        if normal:
            if expanded:
                self.batchSize=self.size()
                self.batchPosition=(self.screen().availableGeometry(), self.pos())
            else:self.fileSizeHint=self.size()
        self.expanded=expanded
        for key in self.listKeys:key.setEnabled(expanded)
        self.setMinimumSize(QSize(872,540) if expanded else self.batch_minimum())
        self.update_scope()
        if normal:
            screen=self.screen().availableGeometry()
            size=self.fileSizeHint if expanded else self.batchSize
            if not expanded and self.batchPosition and self.batchPosition[0]==screen:
                self.resize(size)
                self.move(self.batchPosition[1])
            else:
                self.resize(size.boundedTo(screen.size()-QSize(32,64)))
                x=centre.x()-self.width()//2;y=centre.y()-self.height()//2
                self.move(max(screen.left(),min(x,screen.right()-self.width()-16)),
                          max(screen.top(),min(y,screen.bottom()-self.height()-48)))
        self.request_thumbs()
        if expanded:self.table.setFocus(Qt.OtherFocusReason)
        else:self.setFocus(Qt.OtherFocusReason)

    def sync_batch(self):
        if self.expanded or not self.paths:return
        self.quick.render_batch()

    def workspace_state(self,busy,complete,packing):
        n=bool(self.paths);focus=self.focusbtn.isChecked();active=n and not focus
        files=self.expanded and n
        reveal=n and not files and self.quick.isHidden() and self.isVisible() and motion_enabled()
        self.artwork.set_state('files' if files else 'batch' if n else 'empty')
        self.workspace.setVisible(files)
        self.welcome.setVisible(not n)
        self.quick.setVisible(n and not files)
        if reveal:self.batchReveal.start()
        self.fileActions.setVisible(files and not busy and not self.completedMode)
        self.wordmark.setVisible(not files)
        self.returnBatch.setVisible(files)
        if self.header.property('files')!=files:restyle(self.header,'files',files)
        narrow=self.width()<1090;single=self.stack.currentIndex()==1
        finished=bool(self.completedMode)
        self.side.setVisible(not focus)
        self.side.setFixedWidth(290 if narrow else 326)
        self.sourceRail.setVisible(len(self.sourceData)>2 and not finished and self.height()>=645)
        self.sourceMenu.setVisible(not finished and not busy and len(self.sourceData)>2)
        self.sourceMenu.setEnabled(not self.scan and len(self.sourceData)>2)
        self.sourceMenu.setIcon(icon('down',DIM) if len(self.sourceData)>2 else QIcon())
        self.batchHeading.setVisible(finished or busy or len(self.sourceData)<=2)
        self.batchbar.setVisible(active)
        headline=active and packing and self.stack.currentIndex()==2 and self.height()>=648
        self.totals.setVisible(headline)
        self.bars.setVisible(not headline);self.reduction.setVisible(not headline)
        self.fileStat.setVisible(self.table.currentRow() in self.proofs and not headline)
        self.pickbar.setVisible(active and self.noMatches.isHidden())
        self.rail.setVisible(active and single and (len(self.jobRows) if self.jobRows is not None else len(self.paths))>1)
        self.heading.setVisible(not complete)
        if not n:self.stored.hide()
        self.banner.setVisible(complete)
        index=self.table.currentRow()
        valid=0<=index<len(self.paths) and not self.table.isRowHidden(index)
        proof=index in self.proofs
        self.showProof.setVisible(complete and valid and proof)
        self.receipt_path(index if valid else -1)
        self.locate.setVisible(complete and valid and not proof)
        if not valid:self.selectedProof.hide();self.stored.hide()
        self.saveActions.setVisible(complete)
        self.afterActions.setVisible(finished)
        other=len(self.paths)-len(self.jobRows or ())
        self.resume.setText(tr('返回队列') if not other else tr('返回队列 +{0:,}').format(other))
        self.resume.setToolTip(tr('返回全部照片并重新检查，不会自动执行操作。'))
        partial=finished and bool(self.problems)
        self.finishAction.setVisible(finished and bool(self.outputs or partial))
        mode=self.action.currentData()
        self.finishAction.setText(tr(' 还原原片…') if mode=='verify' else tr(' 打开还原目录') if mode=='unpack' else
                                  tr(' 打开导出目录') if mode=='preview' else tr(' 打开归档目录'))
        self.finishAction.setIcon(icon('unpack' if mode=='verify' else 'folder','#25180e'))
        if partial:
            self.finishAction.setText(self.retry_label())
            self.finishAction.setIcon(icon('reset','#25180e'))
        self.finishAction.setAccessibleName(self.finishAction.text().strip())
        self.finishAction.setToolTip(self.retry_hint() if partial else '')
        self.go.setVisible(not finished)
        self.progress.setVisible(busy)
        self.counter.setVisible(busy)
        self.summary.setVisible(not complete and (busy or not headline))
        self.failures.setVisible(finished and bool(self.problems))
        self.queueMenu.setEnabled(not self.scan and not busy)
        self.taskLine.setVisible(not complete)
        self.device.setVisible(not narrow and not self.filtered() and (single or finished or not n))
        self.details.setVisible(single)
        self.density.setVisible(self.stack.currentIndex()==3 and not narrow)
        self.typesLine.setVisible(not narrow and self.stack.currentIndex()==2)
        self.query.setVisible(not busy and (not single or self.filtered()))
        self.sourceSummary.setVisible(True)
        self.update_summary()
        self.follow.setVisible(busy)
        self.batchbar.setFixedHeight(52)
        self.batchbar.layout().setSpacing(3 if narrow else 8)
        self.batchbar.layout().setContentsMargins(10 if narrow else 16,0,10 if narrow else 14,0)
        self.sourceMenu.setMaximumWidth(127 if narrow else 210)
        self.issues.setMaximumWidth(100 if narrow else 150)
        self.issues.setVisible((bool(self.problems) or self.issues.isChecked()) and not busy)
        self.query.setFixedWidth(119 if narrow else 174)
        self.clearbtn.setToolTip(tr('移出整个队列，不删除文件'))
        self.table.setColumnWidth(2,139 if narrow else min(270,int(self.width()*.19)))
        self.table.setColumnWidth(1,85 if narrow else 105)
        self.table.setColumnHidden(3,self.width()<1140)
        self.table.setColumnHidden(4,narrow or not packing)
        self.table.setColumnWidth(4,110 if self.jobRows is not None else 75)
        self.delivered.setVisible(finished and not complete and mode!='verify' and valid and index in self.outputs)
        self.detail.setVisible(not packing and not finished)
        self.safety.setVisible(not finished)
        self.location.setVisible(not busy and not finished and mode!='verify')
        self.destSample.setVisible(self.destChosen and valid and bool(self.readyRows) and not self.waitingCheck)
        self.markAll.setVisible(not busy and not finished)
        self.markedOnly.setVisible(not busy and not finished)
        self.selectOne.setVisible(single and not busy and not finished)
        if single and valid:self.selectOne.setChecked(self.paths[index] not in self.unchecked)
        self.resetView.setVisible(not busy and self.filtered() and self.noMatches.isHidden())
        self.where_caption()
        self.scroll.widget().layout().setContentsMargins(17 if narrow else 22,20,17 if narrow else 22,15)
        self.sync_batch()

    def refresh_totals(self):
        formats=self.sourceCounts
        if self.filtered() or self.jobRows is not None:
            formats=Counter(self.paths[i].suffix[1:].upper() if is_raw(self.paths[i]) else tr('归档') for i in self.filteredRows if i<len(self.paths))
        self.typesLine.setText('   '.join(f'{k}  {v:,}' for k,v in formats.items()))
        self.sources.setEnabled(not self.worker and not self.scan)
        current=self.source_label(self.scopeKey)
        self.sourceMenu.setText(' '+self.sourceMenu.fontMetrics().elidedText(current,Qt.ElideMiddle,92 if self.width()<1090 else 168)+'  ')
        self.sourceMenu.setToolTip(self.sourceMenu.text().strip()+tr(' · 选择处理来源'))
        self.resetView.setVisible(not self.worker and self.filtered() and self.noMatches.isHidden())

    def source_label(self,key):
        if key is None:return tr('全部来源') if len(self.sourceData)>2 else tr('全部照片') if self.action.currentData().startswith('pack') else tr('全部归档')
        for root,alias in self.roots.items():
            if str(alias)==key:
                parent=root.parent.name or root.drive
                return f'{parent} / {root.name}' if parent and root.name else root.name or root.drive
        return key

    def rebuild_sources(self):
        roots=Counter();self.sourceCounts=Counter()
        for p in self.paths:
            roots[self.origin(p)]+=1
            self.sourceCounts[p.suffix[1:].upper() if is_raw(p) else tr('归档')]+=1
        self.sources.blockSignals(True);self.sources.clear()
        self.sourceData=[None,*roots]
        self.sourceCount.setText(tr('{0} 处').format(len(roots)))
        allTitle=tr('全部照片') if self.action.currentData().startswith('pack') else tr('全部归档')
        for key in self.sourceData:
            name=allTitle if key is None else key
            k=len(self.paths) if key is None else roots[key]
            if key is not None:
                name=self.source_label(key)
                if key not in (tr('单独添加'),name):name+='   →   '+key
            caption=self.sources.fontMetrics().elidedText(name,Qt.ElideMiddle,175)
            item=QListWidgetItem(icon('grid' if key is None else 'folder',DIM),f' {caption}    {k:,}')
            item.setToolTip(tr('{0}   ·   {1:,} 张').format(name, k))
            self.sources.addItem(item)
        self.sources.setFixedHeight(34*min(4,len(self.sourceData))+2)
        row=self.sourceData.index(self.scopeKey) if self.scopeKey in self.sourceData else -1
        self.sources.setCurrentRow(row);self.sources.blockSignals(False)
        if self.paths:self.filter_issues()
        self.refresh_totals();self.update_scope()

    def origin(self,p):
        parts=self.rel.get(p,Path()).parts
        return parts[0] if parts else tr('单独添加')

    def pick_source(self):
        menu=QMenu(self)
        for i,k in enumerate(self.sourceData):
            act=menu.addAction(self.sources.item(i).text())
            act.setData(i);act.setCheckable(True);act.setChecked(k==self.scopeKey)
        pick=menu.exec(self.sourceMenu.mapToGlobal(self.sourceMenu.rect().bottomLeft()))
        if pick:self.sources.setCurrentRow(pick.data())
        menu.deleteLater()

    def filter_source(self,index):
        if index<0 or self.worker or self.completedMode:return
        self.scopeKey=self.sourceData[index];self.filter_issues()

    def filtered(self):
        return self.scopeKey is not None or self.issues.isChecked() or self.markedOnly.isChecked() or bool(self.query.text().strip())

    def escape_view(self):
        if not self.expanded:return
        if self.focusbtn.isChecked():self.focus_view()
        elif self.filtered() and (self.query.hasFocus() or self.stack.currentIndex()!=1):self.reset_filter()
        elif self.stack.currentIndex()==1 and self.paths:self.switch_view(self.backView)
        else:self.show_batch()

    def inspect_item(self,row,column):
        if row in self.proofs and column==2:self.inspect_proof()
        else:self.switch_view(1)

    def show_verdict(self,n,total):
        missed=total-n
        self.verdict.setText(tr('{0:,} 张已验证').format(n)+(tr('，{0:,} 张未归档').format(missed) if missed else ''))
        self.verdict.setStyleSheet('border:0;color:'+('#ffc18a' if missed else MINT))
        xmp=self.lastReport['xmp_checked']
        self.verdictNote.setText(tr('已校验 {0} 份 XMP').format(xmp) if xmp else tr('独立还原核对完成') if n==total else tr('请保留未完成项的原片与边车。'))
        self.refresh_totals()
        if missed:
            self.switch_view(2)
            header=self.table.verticalHeader()
            # Reorder the visual header only; proof and source indices stay immutable.
            if total<=200:
                self.originalOrder=header.saveState()
                for slot,i in enumerate(sorted(self.problems)):header.moveSection(header.visualIndex(i),slot)
                self.select(min(self.problems));self.table.scrollToTop()
            else:
                self.issues.setChecked(True);self.filter_issues()
            self.status.setText(tr('请保留未归档的原片和边车'));self.status.show()
        else:
            self.switch_view(2);self.table.scrollToTop();self.select(self.jobRows[0])

    def show_destination(self,i):
        # Focus changes the inspector, not the write list. Only promise an actual output.
        self.destSample.hide()
        if not self.destChosen or not self.readyRows or self.jobRows is not None or self.waitingCheck:return
        if i not in self.readyRows:i=next(iter(self.readyRows))
        if not 0<=i<len(self.paths):return
        path=self.paths[i]
        relative=self.subdirs.get(path,Path())
        dest=self.folder/relative if self.folder else path.parent
        try:name=target_name(path,self.action.currentData())
        except (ValueError,OSError):return
        self.destSample.setText((tr('输出  ') if len(self.readyRows)==1 else tr('示例  '))+str(relative/name if self.folder else Path(name)))
        self.destSample.setToolTip(str(dest/name))
        self.destSample.show()

    def receipt_path(self,i):
        out=self.outputs.get(i) if self.completedMode.startswith('pack') else None
        self.destinationReceipt.setVisible(bool(out))
        if out:
            self.receiptFolder.setText(str(out.parent));self.receiptName.setText(out.name)
            self.receiptName.setToolTip(str(out))

    def show_record(self):
        i=self.table.currentRow()
        if not 0<=i<len(self.paths):return
        rec=self.proofs.get(i)
        path=self.paths[i]
        self.receipt_path(i)
        self.proofTitle.setText(self.display_path(path))
        self.show_destination(i)
        if self.completedMode in ('unpack','preview') and i in self.outputs:
            self.delivered.setText(tr('本张保存至  ')+str(self.outputs[i].parent))
        mode=self.action.currentData()
        self.stored.setVisible(mode in ('unpack','verify') and is_archive(path))
        if not self.stored.isHidden():
            ok=i in self.outputs
            self.storedHeading.setText(tr('原始文件信息   ·   ')+(tr('已核验') if ok else tr('待校验')))
            self.storedName.setText(path.name)
            try:
                data=read_record(path)
                if data:
                    self.storedName.setText(data['filename']+(f"    ·    XMP × {len(data['sidecars'])}" if data['sidecars'] else ""))
                    flags=data['attributes']
                    self.storedTimes.setText(data['codec']+tr('\n创建   ')+display_time(data['created'])+
                                             tr('\n修改   ')+display_time(data['modified'])+
                                             tr('\n只读   ')+(tr('是') if flags&1 else tr('否'))+
                                             tr('       存档位   ')+(tr('是') if flags&32 else tr('否'))+
                                             tr('\n隐藏   ')+(tr('是') if flags&2 else tr('否'))+tr('       非索引   ')+(tr('是') if flags&8192 else tr('否')))
                else:
                    self.storedHeading.setText(tr('原始文件信息'))
                    self.storedTimes.setText(tr('未找到文件时间记录。旧版归档仅还原内容。'))
            except (OSError,ValueError,OverflowError,struct.error):
                self.storedHeading.setText(tr('无法读取文件信息'))
                self.storedTimes.setText(tr('请先校验归档。'))
        self.hashBox.setVisible(bool(rec) and self.height()>=795)
        meta=rec.get('filesystem') if rec else None
        self.fileClock.setVisible(bool(rec))
        if meta:
            self.fileClock.setText(meta['codec']+tr('   ·   时间与基本属性一致')+(f"   ·   XMP × {len(meta['sidecars'])}" if meta.get('sidecars') else ''))
            self.fileClock.setToolTip(tr('创建  ')+display_time(meta['created'])+tr('\n修改  ')+display_time(meta['modified']))
        else:self.fileClock.setText(tr('旧版：未核验文件时间'))
        self.proofState.setText(tr('完全匹配') if rec else '')
        self.fileStat.setVisible(bool(rec) and self.totals.isHidden())
        if not rec:
            result=self.table.item(i,2).text()
            self.proofBytes.setToolTip(result);self.proofBytes.setText(result[:120]);return
        self.proofBytes.setToolTip('')
        self.proofBytes.setText(tr('原片与还原文件均为 {0:,} 字节').format(rec['source_B']))
        pct=100*(1-rec['archive_B']/(rec['source_B']+rec.get('xmp_B',0)))
        diff=(tr('节省') if pct>=0 else tr('增加'))+f' {abs(pct):.2f}%'
        self.fileStat.setText(tr('归档  {0:.2f} MB    ·    {1}').format(rec['archive_B']/1e6, diff))
        for key,item in zip(('source_sha256','restored_sha256'),self.digests):
            value=rec[key];item.setToolTip(value)
            item.setText(value[:14]+'…'+value[-9:])

    def inspect_proof(self):
        i=self.table.currentRow()
        record=self.proofs.get(i)
        if not record:return
        panel=QDialog(self);panel.setWindowTitle(tr('独立还原比对'));panel.setFixedWidth(628)
        layout=box(panel,QVBoxLayout,(24,21,24,22),10)
        layout.addWidget(label(tr('逐字节相同，SHA-256 一致'),'passTitle'))
        name=Elide(self.paths[i].name,'filename');layout.addWidget(name)
        name.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        layout.addWidget(label(tr('归档时的验证记录   ·   ')+record['verified_at'],'note'))
        meta=record.get('filesystem')
        if meta:
            layout.addWidget(line())
            for title,key in [(tr('创建时间'),'created'),(tr('修改时间'),'modified'),(tr('访问快照'),'accessed')]:
                layout.addWidget(label(f'{title}     '+display_time(meta[key]),'plain'))
            layout.addWidget(label(meta['codec']+tr('   ·   已核对创建与修改时间及只读、隐藏、存档、非索引位。'),'note'))
            for m in meta.get('sidecars',[]):
                badge=Elide("XMP  ·  "+m['filename']+tr('   {0:,} B   ·   内容与时间一致').format(m['source_B']),'pass')
                badge.setToolTip(m['source_sha256']+tr('\n创建   ')+display_time(m['created'])+tr('\n修改   ')+display_time(m['modified']));layout.addWidget(badge)
        for caption,field in [(tr('原片'),'source'),(tr('独立还原'),'restored'),(tr('归档'),'archive')]:
            layout.addWidget(line())
            layout.addWidget(label(f"{caption}    {record[field+'_B']:,} B    ·    SHA-256",'plain'))
            val=label(record[field+'_sha256'],'hash')
            val.setTextInteractionFlags(Qt.TextSelectableByMouse|Qt.TextSelectableByKeyboard)
            layout.addWidget(val)
        buttons=QHBoxLayout();layout.addLayout(buttons)
        buttons.addWidget(btn(tr('复制本张记录'),lambda:QApplication.clipboard().setText(
            json.dumps(record,indent=2,ensure_ascii=False)),'copy','outline'))
        buttons.addStretch();buttons.addWidget(btn(tr('完成'),panel.accept,style='primary'))
        panel.exec();panel.deleteLater()

    def snapshot_report(self):
        rows=[]
        for i in self.jobRows:
            p=self.paths[i]
            rows.append(dict(index=i+1,file=p.name,relative=self.display_path(p),result=self.table.item(i,2).text(),
                             verified=i in self.proofs,proof=self.proofs.get(i)))
        self.batchSuccess=set(self.outputs.values());self.missed=len(rows)-len(self.proofs)
        self.lastReport=dict(version=3,app_version=VERSION,build=BUILD,xmp_checked=sum(r.get('xmp_checked',0) for r in self.proofs.values()),
                             mode=self.completedMode,matched=len(self.proofs),
                             times_checked=sum('filesystem' in v for v in self.proofs.values()),files=rows)

    def export_report(self,target):
        if self.worker or not self.lastReport:raise ValueError(tr('尚无完整记录'))
        with Path(target).open('x',encoding='utf-8') as f:
            json.dump(self.lastReport,f,indent=2,ensure_ascii=False)

    def export_dialog(self):
        name,_=QFileDialog.getSaveFileName(self,tr('另存核验报告'),'Rawfold-'+time.strftime('%Y%m%d-%H%M%S')+'.json',
                                          'JSON (*.json)',options=QFileDialog.DontConfirmOverwrite)
        if not name:return
        try:self.export_report(name);msg=tr('已导出核验报告。')
        except FileExistsError:msg=tr('同名文件已存在，请换一个文件名。')
        except (OSError,ValueError):msg=tr('无法保存报告，请检查目录。')
        if self.bottom.isVisible():
            self.taskLine.show();self.status.setText(msg);self.status.show()
        else:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(self,tr('核验报告'),msg)

    def about_dialog(self):
        panel=QDialog(self);panel.setWindowTitle(tr('关于 Rawfold'));panel.setFixedWidth(424)
        layout=box(panel,QVBoxLayout,(26,24,26,22),16)
        header=QHBoxLayout();header.setSpacing(14)
        logo=label();pix=mark(96);pix.setDevicePixelRatio(2);logo.setPixmap(pix)
        header.addWidget(logo)
        title=QVBoxLayout();title.setSpacing(3)
        title.addWidget(label('Rawfold','title'))
        title.addWidget(label(DISPLAY_VERSION,'intro'))
        header.addLayout(title);header.addStretch()
        layout.addLayout(header);layout.addWidget(line())
        body=QVBoxLayout();body.setSpacing(6)
        body.addWidget(label(tr('相机 RAW 无损压缩归档'),'intro'))
        body.addWidget(label(tr('本地处理，每张归档都独立还原并核对。'),'plain'))
        body.addWidget(label('GNU GPL v3  ·  GPL-3.0-only','note'))
        layout.addLayout(body)
        actions=QHBoxLayout();actions.setSpacing(8)
        actions.addWidget(btn(tr('查看协议'),lambda:self.show_license(panel),style='outline'))
        notices=BUNDLE/'licenses'
        if notices.is_dir():
            actions.addWidget(btn(tr('第三方许可'),lambda:QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(notices))),style='outline'))
        actions.addStretch();actions.addWidget(btn(tr('完成'),panel.accept,style='primary'))
        layout.addLayout(actions)
        panel.exec();panel.deleteLater()

    def show_license(self,parent):
        panel=QDialog(parent);panel.setWindowTitle('Rawfold  ·  GNU GPL v3');panel.resize(696,508)
        layout=box(panel,QVBoxLayout,(22,20,22,18),14)
        text=QPlainTextEdit();text.setReadOnly(True)
        text.setStyleSheet('QPlainTextEdit{background:#1b1d20;border:0;border-radius:12px;padding:12px;}')
        try:text.setPlainText(LICENSE.read_text(encoding='utf-8'))
        except (OSError,UnicodeError):text.setPlainText(tr('许可文件不可用，请检查程序是否完整。'))
        layout.addWidget(text)
        layout.addWidget(btn(tr('完成'),panel.accept,style='primary'),0,Qt.AlignRight)
        panel.exec();panel.deleteLater()

    def feedback_dialog(self):
        if self.worker or not self.lastReport:return
        info=self.lastReport
        _,_,n,total,groups=feedback.summarize(info)
        panel=QDialog(self);panel.setWindowTitle('Rawfold');panel.setFixedWidth(496)
        layout=box(panel,QVBoxLayout,(26,24,26,22),14)
        layout.addWidget(label(tr('反馈压缩效果'),'title'))
        layout.addWidget(label(tr('最近一批  ·  已核验 {0:,} / {1:,} 张  ·  节省率 {2}').format(total.count, n, total.savings),'intro'))
        layout.addWidget(line())
        if groups:
            breakdown=QScrollArea();breakdown.setWidgetResizable(True)
            breakdown.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            breakdown.setStyleSheet('QScrollArea{border:0;background:#1b1d20;border-radius:12px;}')
            breakdown.setFixedHeight(min(164,20+len(groups)*32))
            scroll=QWidget();grid=box(scroll,QVBoxLayout,(14,10,14,10),0)
            for (fmt,codec),g in sorted(groups.items()):
                kind=fmt if codec in (fmt,'Unknown') else codec if codec.startswith(fmt) else fmt+'  /  '+codec
                row=QHBoxLayout();row.setSpacing(12)
                row.addWidget(label(kind,'plain'),1)
                row.addWidget(label(tr('{0:,} 张').format(g.count),'note'))
                ratio=label(g.savings,'intro');ratio.setMinimumWidth(86)
                ratio.setAlignment(Qt.AlignRight|Qt.AlignVCenter);ratio.setFixedHeight(32)
                row.addWidget(ratio);grid.addLayout(row)
            breakdown.setWidget(scroll);layout.addWidget(breakdown)
            layout.addWidget(label(tr('{0:,} 张节省率不超过 20%，其中 {1:,} 张体积变大。').format(total.below, total.growth),'plain'))
        else:
            layout.addWidget(label(tr('本批没有可计量的归档，仅记录未核验数量。'),'plain'))
        hint=label(tr('报告只含版本、预设、格式、编码方式和分组统计。\n不含照片、文件名或路径。仅保存到本机，不会自动发送。'),'note')
        hint.setWordWrap(True);layout.addWidget(hint)
        def save():
            path,_=QFileDialog.getSaveFileName(panel,tr('保存反馈报告'),'Rawfold-feedback.md',
                'Markdown (*.md)',options=QFileDialog.DontConfirmOverwrite)
            if not path:return
            try:feedback.save(path,feedback.render(info))
            except FileExistsError:hint.setText(tr('同名文件已存在，请换一个文件名。'));return
            except OSError:hint.setText(tr('未能写入，请选择其他位置。'));return
            panel.accept()
        actions=QHBoxLayout()
        actions.addWidget(btn(tr('取消'),panel.reject,style='outline'));actions.addStretch()
        actions.addWidget(btn(tr('保存报告…'),save,style='primary'))
        layout.addLayout(actions)
        panel.exec();panel.deleteLater()

    def switch_language(self, code):
        # Never rebuild an active queue, even when it is hidden by another tab.
        settings=QSettings('Rawfold','Desktop')
        settings.setValue('language',code)
        settings.sync()
        if settings.status()!=QSettings.NoError:
            QMessageBox.warning(self,'Rawfold',tr('无法保存语言设置。'))
            return
        if code==i18n.language():
            return
        if self.paths or any(self.saved.values()) or self.worker or self.scan or self.lastReport or self.waitingCheck:
            QMessageBox.information(self,'Rawfold',tr('下次启动时切换语言。当前任务不受影响。'))
            return
        configure_language(code)
        new=Studio()
        new.reading_size(self.reading)
        new.include.setChecked(self.recursive)
        new.change(self.action.currentData())
        new.setGeometry(self.geometry())
        # Retain the replacement after the original top-level window closes.
        QApplication.instance().studio=new
        new.show()
        self.close()
        self.deleteLater()

    def settings(self):
        menu=QMenu(self)
        export=menu.addAction(icon('preview',DIM),tr('导出机内预览…'));export.setData('preview')
        export.setEnabled(not self.scan and not self.worker)
        menu.addSeparator()
        languages=menu.addMenu('Language / 语言')
        choices={}
        selected=QSettings('Rawfold','Desktop').value('language',i18n.language())
        for code,title in (('en','English'),('zh','简体中文')):
            action=languages.addAction(title)
            action.setCheckable(True)
            action.setChecked(code==selected)
            choices[action]=code
        deep=menu.addAction(tr('导入时包含子文件夹'));deep.setCheckable(True);deep.setChecked(self.recursive)
        deep.setEnabled(not self.scan and not self.worker)
        reading=menu.addAction(tr('放大概览文字'));reading.setCheckable(True);reading.setChecked(self.reading)
        toggle=menu.addAction(tr('减少动效'));toggle.setCheckable(True);toggle.setChecked(not motion_enabled())
        menu.addSeparator()
        previous=menu.addAction(tr('导出最近一批归档报告…'))
        previous.setEnabled(bool(self.lastReport) and self.worker is None)
        report=menu.addAction(tr('反馈压缩效果…'))
        report.setEnabled(previous.isEnabled())
        usage=menu.addAction(tr('如何安全保留原片？'))
        menu.addSeparator()
        about=menu.addAction(tr('关于 Rawfold'))
        what=menu.exec(self.header.mapToGlobal(self.header.rect().topRight()+QPoint(-216,54)))
        menu.deleteLater()
        if what in choices:
            self.switch_language(choices[what])
            return
        if what==export:self.change('preview')
        if what==deep:self.include.setChecked(deep.isChecked())
        if what==reading:self.reading_size(reading.isChecked())
        if what==toggle:
            if toggle.isChecked():os.environ['CR2C_REDUCE_MOTION']='1'
            else:os.environ.pop('CR2C_REDUCE_MOTION',None)
        if what==previous:self.export_dialog()
        if what==report:self.feedback_dialog()
        if what==about:self.about_dialog()
        if what==usage:
            dialog=QDialog(self);dialog.setWindowTitle('Rawfold');dialog.setFixedWidth(434)
            layout=box(dialog,QVBoxLayout,(26,24,26,23),14)
            layout.addWidget(label(tr('原片与备份'),'title'))
            for info in (tr('归档可按 JPEG 或 HEIC 预览，尾部存有还原 RAW 和 XMP 所需的数据。能看到照片，不代表原片仍然完整。'),
                         tr('请保留原片和独立备份。不要旋转、重新保存或直接写标签到归档；评分请用图库或 XMP 边车。'),
                         tr('对受支持的 CR2、CR3、ARW、NEF、RAF 使用专用编码。其他格式保留机内 JPEG，体积不保证减小。新归档保存基本时间及属性，不含权限和其他数据流。请保留本版解码器。')):
                para=label(info,'plain');para.setWordWrap(True);layout.addWidget(para)
            layout.addWidget(btn(tr('知道了'),dialog.accept,style='primary'))
            dialog.exec();dialog.deleteLater()

    def change(self,mode):
        if self.worker or self.scan or self.action.findData(mode)<0:return
        current=self.action.currentData()
        if current==mode:
            if mode in self.cards:self.cards[mode].setChecked(True)
            return
        # RAW inputs and archive inputs have different jobs. Keep each queue
        # intact when switching tasks instead of acting on the wrong files.
        leaving=current.startswith('pack')
        if leaving!=mode.startswith('pack'):
            self.saved[leaving]=[p for i,p in enumerate(self.paths) if i not in self.recycled]
            if self.paths and not self.completedMode:
                self.pendingViews[leaving]=PendingView(self.query.text(),self.scopeKey,self.markedOnly.isChecked(),
                    self.issues.isChecked(),self.unchecked.copy(),self.folder,self.destChosen,self.retrying,self.skippedInfo)
            else:self.pendingViews.pop(leaving,None)
            if leaving and self.completedMode.startswith('pack') and self.outputs and not self.saved[False]:
                self.saved[False]=list(self.outputs.values())
            self.clear(keep_context=True)
            self.unchecked.clear()
            self.assign_destination(None,False)
        self.action.setCurrentIndex(self.action.findData(mode))
        if leaving!=mode.startswith('pack') and self.saved[not leaving]:
            view=self.pendingViews.pop(not leaving,None)
            if view:
                self.scopeKey=view.source
                self.unchecked=view.unchecked
                self.retrying=view.retrying
                self.skippedInfo=view.skipped
                self.assign_destination(view.folder,view.chosen)
                self.markedOnly.setChecked(view.marked)
                self.issues.setChecked(view.issues)
                self.query.setText(view.query)
            self.add(self.saved[not leaving],known_queue=True)
        if not self.paths:self.show_batch()

    def mode_changed(self,*args):
        mode=self.action.currentData()
        packing=mode.startswith('pack')
        tab='pack' if packing else mode
        if packing:self.lastPack=mode
        for key,b in self.nav.items():
            b.setChecked(key==tab)
        self.heading.setText(tr('压缩归档') if packing else DETAIL[mode][0])
        self.detail.setVisible(not packing);self.choices.setVisible(packing)
        self.guarantee.setVisible(packing)
        self.nav['preview'].setVisible(mode=='preview')
        self.location.setVisible(mode!='verify')
        self.safety.setText(tr('仅检查，不改写文件') if mode=='verify' else tr('同名文件自动跳过'))
        self.tabs.move_to(self.nav[tab])
        title,hint,safety={
            'pack':(tr('拖入原片或文件夹'),tr('无损压缩 RAW，保留 XMP 边车'),tr('逐张验证，保留原片')),
            'verify':(tr('拖入要校验的归档'),tr('检查每份归档能否完整还原'),tr('无需原片，不写入文件')),
            'unpack':(tr('拖入要还原的归档'),tr('取回原始 RAW 和随附的 XMP'),tr('另存文件，不覆盖原片')),
            'preview':(tr('拖入归档提取预览'),tr('另存机内预览，不包含 RAW'),tr('仅导出预览，原归档不变'))
        }[tab]
        self.dropIcon.setPixmap(glyph('import' if packing else tab,AMBER,48))
        self.dropTitle.setText(title);self.dropMessage=hint
        self.dropSafety.setText(safety)
        self.trial.setText(tr('试用示例 ') if packing else tr('打开示例归档 '))
        self.dropHint.setText(self.dropMessage)
        self.dropTitle.setToolTip(tr('CR2 · CR3 · NEF · ARW · RAF · DNG 等') if packing else '.CR2C.JPG  /  .RAWARC.JPG  /  .RAWARC.HEIC')
        self.helpLine.clear()
        if packing:
            self.description.setText(PRESETS[mode][1])
            for cmd,b in self.cards.items():b.setChecked(cmd==mode)
        else:self.detail.setText(DETAIL[mode][1])
        self.go.setText(tr(' 开始')+TABS[tab] if mode!='preview' else tr(' 导出预览'))
        self.go.setAccessibleName(self.go.text().strip())
        self.go.setIcon(icon(tab,'#25180e',19));self.go.setIconSize(QSize(19,19))
        if self.completedMode and self.completedMode!=mode:
            # Subsequent archive operations keep the same explicit subset.
            if not packing and self.jobRows is not None:
                selected=set(self.jobRows)
                self.unchecked.update(p for i,p in enumerate(self.paths) if i not in selected)
            self.clear_results()
        self.refresh()

    def reset_recycle(self):
        self.askRecycle=False
        self.recyclePlan=()
        self.recycleNote=''
        self.recycled=set()

    def can_review_originals(self):
        return (self.fsEnabled and self.action.currentData().startswith('pack')
                and bool(self.paths) and not self.filtered() and not self.unchecked
                and not self.waitingCheck and not self.scan and not self.batchSkipped
                and self.batchReady==len(self.paths) and recycle.supported())

    def record_recycle(self,job):
        self.recycled=set(job.moved)
        self.recyclePlan=()
        n=len(job.moved)
        total=len(self.jobRows)
        self.recycleNote=(tr('{0:,} 张已移至回收站').format(n) if n==total else
                          tr('已移入 {0:,} / {1:,} 张').format(n, total) if n else
                          tr('请检查回收站') if job.uncertain is not None else tr('未移动原片'))
        if job.problem:
            self.batchMessage=job.problem
        elif n==total:
            self.batchMessage=tr('XMP 边车保留在原位置') if self.lastReport['xmp_checked'] else ''
        self.lastReport['recycle']={'confirmed':True, 'moved':n, 'total':total, 'problem':job.problem}
        for row in self.lastReport['files']:
            i=row['index']-1
            # An interrupted Shell call is not evidence that a file stayed put.
            row['recycled']=None if i==job.uncertain else i in self.recycled
            if row['recycled']:
                item=self.table.item(i,2)
                item.setText(tr('原片已移至回收站'))
                item.setToolTip(str(self.outputs[i]))
                self.film.item(i).setToolTip(self.paths[i].name+tr(' · 原片已移至回收站'))
        self.verdictNote.setText(self.recycleNote)
        self.safety.setText(self.recycleNote)
        self.sync_batch()

    def clear_results(self):
        self.reset_recycle()
        self.retrying=False
        self.jobStopped=False
        self.jobSkipped.clear();self.jobUntouched.clear()
        if self.originalOrder is not None:
            if self.table.rowCount():self.table.verticalHeader().restoreState(self.originalOrder)
            self.originalOrder=None
        returning=self.jobRows is not None
        self.jobRows=None
        self.completedMode='';self.outputs.clear();self.processed=0
        self.table.horizontalHeaderItem(4).setText('XMP')
        self.proofs.clear();self.active=-1;self.phase=''
        mode=self.action.currentData()
        self.heading.setText(tr('压缩归档') if mode.startswith('pack') else DETAIL[mode][0])
        self.scroll.verticalScrollBar().setValue(0)
        self.slide.stop();self.progress.setValue(0);self.progress.setToolTip(tr('整批处理进度，包括失败和跳过项'))
        restyle(self.progress,'complete',False)
        self.counter.setText(tr('就绪'));self.failures.hide()
        if returning:self.reset_filter(force=True)
        for i in range(len(self.paths)):
            item=self.table.item(i,2)
            item.setText(tr('等待处理'));item.setToolTip('');item.setForeground(QColor(DIM))
            self.film.item(i).setData(Qt.UserRole,None)
            self.paint_pick(i)
            self.film.item(i).setToolTip(str(self.paths[i]))
        self.show_photo()

    def refresh(self):
        n=len(self.paths)
        self.film.fit()
        self.addbtn.setVisible(n>0);self.addfolder.setVisible(n>0)
        self.rail.setVisible(n>0 and not self.focusbtn.isChecked())
        self.details.setEnabled(n>0)
        self.stack.setCurrentIndex(0 if not n else 2 if self.listbtn.isChecked() else 3 if self.gridbtn.isChecked() else 1)
        self.switch_rail(self.stack.currentIndex())
        self.count.setText(tr('{0} 张  ·  {1:,.2f} MB',n).format(n, sum(self.bytes.values())/1e6) if n else '')
        self.summary.setText(tr('共 {0} 张照片').format(n) if n else tr('尚未添加照片'))
        self.trial.setEnabled(not self.worker and not self.scan)
        self.go.show()
        self.go.setEnabled(bool(n));self.pick.setVisible(not n)
        self.progress.setVisible(bool(self.worker or self.completedMode))
        self.results.hide();self.useOutputs.hide()
        if not self.worker and not self.completedMode:
            self.status.setText('')
            self.status.hide()
            mode=self.action.currentData()
            if n and any(is_raw(p)!=mode.startswith('pack') for p in self.paths):
                self.go.setEnabled(False)
                self.status.setText(tr('此操作需要相机 RAW 原片。') if mode.startswith('pack') else tr('此操作需要归档文件。'))
                self.status.show()
        self.plan()
        self.show_photo()
        self.update_scope()
        self.request_thumbs()
        self.delay.start(1)

    @lru_cache(maxsize=2)
    def example_path(self):
        folder=(EXE.parent if getattr(sys,'frozen',False) else HERE.parent/'build/cal08')/'example'
        trial=folder/'RPU898.NEF.RAWARC.JPG'
        if trial.is_file():return trial
        return (EXE.parent if getattr(sys,'frozen',False) else HERE)/'example'/'RPU771.CR2C.JPG'

    def example(self):
        if self.paths or self.worker or self.scan:return
        self.change('verify');self.add([self.example_path()])

    def choose(self):
        if not self.worker and not self.scan:
            patterns=' '.join('*'+ext for ext in TYPES)+' *.CR2C.JPG *.RAWARC.JPG *.RAWARC.HEIC'
            self.add(QFileDialog.getOpenFileNames(self,tr('选择多张照片或归档'),'',f'Camera RAW ({patterns})')[0])

    def choose_folder(self):
        if self.worker or self.scan:return
        directory=QFileDialog.getExistingDirectory(self,tr('添加文件夹 · ')+(tr('包含子文件夹') if self.recursive else tr('仅当前层')))
        if directory:self.add([directory])

    def set_recursive(self,on):
        self.recursive=on

    def intake(self,paths):
        self.scan=Scan(paths,self.recursive,self.action.currentData().startswith('pack'),self.roots,self.paths)
        for b in self.controls+[self.go]:b.setEnabled(False)
        self.scantext.setText(tr('正在查找原片…') if self.action.currentData().startswith('pack') else tr('正在查找归档…'))
        self.scan.progress.connect(self.on_scan)
        self.scan.finished.connect(self.scan_done)
        self.scanrow.show();self.sync_batch();self.scan.start()

    def on_scan(self,n,seen):
        self.scantext.setText(tr('已找到 {0:,} 张    ·    已扫描 {1:,} 个项目').format(n, seen))

    def cancel_scan(self):
        if self.scan:self.scan.requestInterruption();self.scan.discard=True

    def scan_done(self):
        task=self.scan;self.scan=None;task.deleteLater()
        self.scanrow.hide()
        for b in self.controls+[self.go]:b.setEnabled(True)
        self.selection_summary()
        self.update_scope()
        if task.stopped or getattr(task,'discard',False):msg=tr('已取消扫描，原队列未改变。')
        elif not task.rows:msg=tr('没有新增匹配文件。')
        else:
            self.roots=task.roots
            if tr('非当前任务') in task.excluded:
                task.excluded[tr('已有归档') if task.packing else tr('RAW 原片')]=task.excluded.pop(tr('非当前任务'))
            self.skippedInfo=tr('、').join(tr('{0:,} 个{1}').format(n, k) for k,n in task.excluded.items())
            for p,(rel,_) in task.rows.items():self.rel[p]=rel
            self.add(task.rows,known_queue=True,scanned=task.rows)
            return
        if task.excluded:msg+='  '+'   '.join(f'{k} {n:,}' for k,n in task.excluded.items())
        if self.paths:self.notify_batch(msg)
        else:self.helpLine.setText(msg)

    def display_path(self,p):
        return str(self.rel.get(p,Path())/p.name)

    def folders(self):
        # Retain the selected root even for DCIM folders on different cards.
        sub={p:self.rel.get(p,Path()) for p in self.paths}
        if not self.folder:return sub
        collisions=Counter((sub[p],p.name.lower()) for p in self.paths)
        aliases=dict(self.roots)
        if any(v>1 for v in collisions.values()):
            for p in self.paths:
                if collisions[(sub[p],p.name.lower())]>1:sub[p]=root_name(p.parent,aliases)
        return sub

    def plan(self):
        n=len(self.paths);mode=self.action.currentData();packing=mode.startswith('pack')
        self.batch=any(self.rel.get(p,Path()).parts for p in self.paths) or n>24
        self.batchbar.setVisible(n>0 and not self.focusbtn.isChecked())
        self.issues.setEnabled(not self.worker)
        self.sources.setEnabled(not self.worker)
        self.query.setEnabled(not self.worker)
        self.subdirs=self.folders()
        formats=Counter(p.suffix[1:].upper() if packing else 'RAW' for p in self.paths)
        roots={self.rel[p].parts[0] for p in self.paths if p in self.rel and self.rel[p].parts}
        size=sum(self.bytes.values())
        total=f'{size/1e9:,.2f} GB' if size>=10**9 else f'{size/1e6:,.2f} MB'
        scope=(tr('{0} 个文件夹    ·    ').format(len(roots)) if roots else '')+tr('{0:,} 张    ·    {1}',n).format(n, total)
        self.scopeText=scope+(tr('    /    忽略：')+self.skippedInfo if packing and self.skippedInfo else '')
        self.scopeShort=tr('{0:,} 张   ·   {1}',n).format(n, total)
        self.update_summary()
        carry=bool(n and not packing and self.missed and set(self.paths)==self.batchSuccess)
        self.omitted.setVisible(carry)
        if carry:self.omitted.setText(tr('仅含本批成功归档的 {0:,} 张。另有 {1:,} 张未归档，请保留原片。').format(n, self.missed))
        self.count.setText(tr('{0:,} 张    ·    {1}',n).format(n, total))
        self.batchHeading.setText(tr('本次')+TABS['pack' if packing else mode] if self.jobRows is not None else tr('归档队列') if packing else tr('归档文件'))
        self.safety.setText(tr('仅检查，不改写文件') if mode=='verify' else
                            tr('保留来源目录结构，同名不覆盖') if self.batch and self.folder else tr('已有文件不会被覆盖'))
        optimized=sum(formats.get(ext,0) for ext in ('CR2','CR3','NEF','ARW','RAF'));other=n-optimized
        self.presetTitle.setText(tr('压缩级别'))
        self.choices.setVisible(packing and (not n or bool(optimized)))
        self.batchHint.setVisible(packing and bool(other))
        if packing and other:
            desc='   '.join(f'{e} × {k:,}' for e,k in sorted(formats.items()) if e not in ('CR2','CR3','NEF','ARW','RAF'))
            self.batchHint.setToolTip(desc)
        self.checkEpoch+=1
        # Keep the preflight records attached to the completed job until reset.
        if self.completedMode:
            self.plan_counts();self.request_thumbs();return
        self.sideInfo={};self.xmpCounts={};self.conflicts={}
        self.wrongType=any(is_raw(p)!=packing for p in self.paths)
        self.freeSpace={};self.volumes={};self.outputSizes={}
        self.waitingCheck=bool(n and not self.wrongType and not self.completedMode and mode!='verify')
        if self.waitingCheck:
            self.thumbPool.start(Preflight(self.paths,self.subdirs,self.folder,mode,self.checkEpoch,self.ready,
                                          check_targets=self.destChosen),1)
        self.plan_counts()
        self.request_thumbs()

    def update_summary(self,shown=None):
        if not hasattr(self,'scopeText'):return
        n=len(self.paths)
        if shown is None and self.filtered():
            shown=getattr(self,'shown',n)
        if shown is not None:
            self.shown=shown
            summary=tr('显示 {0:,} / 共 {1:,} 张').format(shown, n)
        else:summary=self.scopeShort if self.width()<1120 else self.scopeText
        if self.jobRows is not None:
            count=len(self.jobRows)
            summary=(tr('显示 {0:,} / 共 {1:,} 张').format(shown, count) if shown is not None and shown!=count else
                     tr('{0:,} 张   ·   ',count).format(count)+self.pretty_size(sum(self.bytes[self.paths[i]] for i in self.jobRows if i<len(self.paths))))
        if not self.totals.isHidden() and not self.filtered():
            summary=(tr('忽略：')+self.skippedInfo if self.skippedInfo and self.jobRows is None else '')
        self.sourceSummary.setText(summary);self.sourceSummary.setToolTip(self.scopeText if self.jobRows is None else self.count.text())
        self.clearbtn.setText(tr('移出全部 {0:,} 项').format(n) if shown is not None else tr('清空队列'))

    def planned(self,epoch,result):
        if epoch!=self.checkEpoch or self.worker:return
        self.waitingCheck=False
        issues,self.xmpCounts,self.sideInfo,self.outputSizes,self.freeSpace,self.volumes=result
        self.conflicts=issues
        for i in range(len(self.paths)):
            item=self.table.item(i,2)
            self.film.item(i).setData(Qt.UserRole+4,self.xmpCounts.get(i,0))
            cell=self.table.item(i,4)
            cell.setText(str(self.xmpCounts.get(i) or '—'))
            cell.setToolTip(tr('配对的 XMP 边车数量'))
            cell.setForeground(QColor(MINT if self.xmpCounts.get(i) else DIM))
            err=self.badPreview.get(i) or issues.get(i)
            self.film.item(i).setData(Qt.UserRole,'skip' if err else None)
            item.setText(err.replace(tr('已跳过'),tr('将跳过')) if err else tr('本次不处理') if self.paths[i] in self.unchecked else tr('等待处理'))
            item.setToolTip(item.text())
            item.setForeground(QColor('#ffac83' if err else DIM))
        self.plan_counts()

    def plan_counts(self):
        if self.worker:return
        if self.completedMode:
            self.problems=set(self.jobRows or ())-self.outputs.keys()
        else:self.problems=set(self.badPreview)|set(self.conflicts)
        k=len(self.problems)
        # Zero matches is not consent to remove a filter and include everything.
        self.issues.setVisible(bool(k) or self.issues.isChecked())
        self.issues.setText(tr('显示全部') if self.issues.isChecked() else tr('需注意 {0:,}').format(k))
        self.refresh_totals()
        if self.completedMode:
            self.count.setText(tr('成功 {0:,} / 本次 {1:,} 张').format(len(self.outputs), len(self.jobRows or ())))
            return
        if self.filtered():self.filter_issues()
        else:self.selection_summary()

    def paint_pick(self,i):
        state=(self.paths[i] not in self.unchecked) if self.jobRows is None else None
        self.film.item(i).setData(Qt.UserRole+5,state)
        self.table.item(i,0).setData(Qt.UserRole+5,state)
        status=self.table.item(i,2)
        if state is not None and status.text() in (tr('等待处理'),tr('本次不处理')):
            status.setText(tr('等待处理') if state else tr('本次不处理'))
            status.setToolTip(status.text());status.setForeground(QColor(DIM if state else '#9a9fa6'))
        for item in (self.film.item(i),self.table.item(i,0)):
            item.setData(Qt.AccessibleTextRole,self.paths[i].name+(tr(' 已勾选') if state else tr(' 未勾选') if state is False else ''))

    def visible_scope(self):
        return self.filteredRows if self.filtered() else range(len(self.paths))

    def selection(self):
        return tuple(i for i in self.visible_scope() if self.paths[i] not in self.unchecked)

    def set_picks(self,rows,on):
        if self.worker or self.scan or self.completedMode:return
        self.retrying=False
        self.batchMessage=''
        for i in rows:
            if on:self.unchecked.discard(self.paths[i])
            else:self.unchecked.add(self.paths[i])
            self.paint_pick(i)
        if self.markedOnly.isChecked():self.filter_issues()
        else:self.selection_summary()

    def mark_visible(self,on):
        self.anchorPath=None
        self.set_picks(self.visible_scope(),on)

    def toggle_mark(self,i=None,extend=False):
        if isinstance(i,bool) or i is None:i=self.table.currentRow()
        if self.worker or self.scan or self.completedMode or not 0<=i<len(self.paths) or self.table.isRowHidden(i):return
        on=self.paths[i] in self.unchecked
        targets=[i]
        if extend and self.anchorPath in self.bytes:
            a=self.paths.index(self.anchorPath)
            if not self.table.isRowHidden(a):
                targets=[j for j in self.visible_scope() if min(a,i)<=j<=max(a,i)]
        else:self.anchorPath=self.paths[i]
        self.set_picks(targets,on)

    def capacity(self,rows,recheck=False):
        """Conservative headroom per destination volume; never use the claimed savings."""
        self.spaceShort=False
        if self.action.currentData()=='verify':return True
        if not self.destChosen:
            self.diskLine.setText(tr('不会自动写入存储卡'))
            return False
        if self.waitingCheck:
            self.diskLine.setText(tr('正在检查可用空间和重名文件…'))
            return False
        if not rows:
            self.diskLine.setText(tr('不会覆盖已有文件'))
            return True
        need=Counter();largest=Counter();drive={}
        for i in rows:
            dev=self.volumes.get(i)
            if dev is None:
                self.diskLine.setText(tr('无法读取目标盘，请重新选择目录。'))
                return False
            p=self.paths[i]
            size=self.outputSizes.get(i,self.bytes[p])+sum(v[0] for v in self.sideInfo.get(p,{}).values())
            need[dev]+=size;largest[dev]=max(largest[dev],size)
            drive[dev]=self.folder or p.parent
        if recheck:
            import shutil
            try:
                for dev,path in drive.items():
                    if not path.is_dir() or path.stat().st_dev!=dev:raise OSError
                    self.freeSpace[dev]=shutil.disk_usage(path).free
            except OSError:
                self.volumes={}
                self.diskLine.setText(tr('目标盘不可用，请重新选择。'))
                return False
        dev=min(need,key=lambda k:self.freeSpace[k]-need[k]-largest[k])
        free=self.freeSpace[dev];budget=need[dev]+largest[dev]
        ok=budget<=free
        loc=drive[dev].drive or tr('目标盘')
        self.diskLine.setText((tr('{0} 个卷 · ').format(len(need)) if len(need)>1 else '')+tr('{0} 可用 {1}   /   预留 {2}').format(loc, self.pretty_size(free), self.pretty_size(budget)))
        self.spaceShort=not ok
        self.diskLine.setToolTip(tr('按输入或已知还原大小，加一份最大文件估算暂存空间。多卷显示余量最小的卷，不是压缩体积预测。'))
        return ok

    @staticmethod
    def pretty_size(n):
        return f'{n/1e9:,.2f} GB' if n>=10**9 else f'{n/1e6:,.1f} MB'

    def show_metrics(self,*fields):
        for (title,num),(caption,value,tone) in zip(self.stats,fields):
            title.setText(caption);num.setText(value);num.setToolTip(caption+'  '+value)
            if num.property('tone')!=tone:restyle(num,'tone',tone)

    def queue_metrics(self,n,size,xmp,issues):
        self.show_metrics((tr('可归档文件'),f'{n:,}',''),(tr('原片大小'),self.pretty_size(size),''),
                          (tr('XMP 边车'),'…' if self.waitingCheck else f'{xmp:,}',''),
                          (tr('将跳过'),'…' if self.waitingCheck else f'{issues:,}','warn' if issues else ''))

    def job_metrics(self):
        done=len(self.proofs);total=len(self.jobRows or ())
        a=self.matchedBytes;b=self.packedBytes
        self.show_metrics((tr('已验证 / 本次'),f'{done:,} / {total:,}','good' if done==total else ''),
                          (tr('已验证原片与边车'),self.pretty_size(a) if done else '—',''),
                          (tr('归档大小'),self.pretty_size(b) if done else '—',''),
                          (tr('已节省') if b<=a else tr('已增加'),self.pretty_size(abs(a-b)) if done else '—',
                           'warn' if b>a else 'good' if done else ''))

    def selection_summary(self):
        if self.worker or self.completedMode or self.jobRows is not None:return
        mode=self.action.currentData()
        title=TABS['pack' if mode.startswith('pack') else mode]
        visible=len(self.visible_scope());checked=self.selection()
        ready=[i for i in checked if i not in self.problems]
        n=len(ready);k=len(checked)-n
        i=self.table.currentRow()
        self.markAll.setCheckState(Qt.Unchecked if not checked else Qt.Checked if visible==len(checked) else Qt.PartiallyChecked)
        self.markAll.setEnabled(bool(visible) and not self.scan)
        self.markAll.setText(tr('全选可见') if self.filtered() else tr('全选'))
        if 0<=i<len(self.paths):self.selectOne.setChecked(self.paths[i] not in self.unchecked)
        self.count.setText(tr('勾选 {0:,} / {1:,} 张').format(len(checked), visible))
        self.count.setToolTip(tr('点击照片查看 · X 切换勾选 · Shift 点击勾选框连续选择'))
        size=sum(self.bytes[self.paths[i]] for i in ready)
        xmp=sum(self.xmpCounts.get(i,0) for i in ready)
        self.batchReady,self.batchSkipped,self.batchBytes,self.batchXmp=n,k,size,xmp
        if self.askRecycle and (self.filtered() or self.unchecked or k):
            self.askRecycle=False
        # The summary is the input, not a prediction of the successful output.
        self.coverRows=tuple(checked[:3])
        self.inputBytes=sum(self.bytes[self.paths[i]] for i in checked) if k else size
        self.inputXmp=sum(self.xmpCounts.get(i,0) for i in checked) if k else xmp
        self.skipLabel='';self.skipName=''
        if k:
            skipped=[i for i in checked if i in self.problems]
            self.skipName=self.paths[skipped[0]].name
            warnings=[self.badPreview.get(i) or self.conflicts.get(i,'') for i in skipped]
            if all(msg in (tr('同名文件已存在，已跳过'),tr('目标重名，请分开保存'),tr('XMP 已存在，整组跳过')) for msg in warnings):self.skipLabel=tr('重名')
            elif all(i in self.badPreview for i in skipped):self.skipLabel=tr('无预览')
        self.batchTypes=''
        if checked:
            parents={self.origin(self.paths[j]) if self.rel.get(self.paths[j],Path()).parts else self.paths[j].parent for j in checked}
            key=next(iter(parents))
            self.batchName=(self.paths[checked[0]].name if len(checked)==1 else tr('{0:,} 个来源').format(len(parents)) if len(parents)>1
                            else (key.name or key.drive) if isinstance(key,Path) else self.source_label(key))
        else:self.batchName=tr('没有可处理的文件')
        if mode.startswith('pack'):
            formats=Counter(self.paths[i].suffix[1:].upper() for i in ready)
            kinds=dict.fromkeys(self.paths[i].suffix[1:].upper() for i in checked) if k else formats
            self.batchTypes=' / '.join(kinds) if len(kinds)<=3 else tr('{0} 种格式').format(len(kinds))
            other=n-sum(formats.get(key,0) for key in ('CR2','CR3','NEF','ARW','RAF'))
            cr3=formats.get('CR3',0)
            self.batchHint.setVisible(bool(other or cr3))
            self.batchHint.setText(tr('CR3 × {0} · 保留机内 JPEG 或 HEIC 预览').format(cr3) if cr3 and not other else
                                   tr('{0} 份文件使用通用封装，不保证缩小。').format(other))
            self.choices.setVisible(not self.paths or n>other)
            self.queue_metrics(n,size,xmp,k)
        self.summary.setText((tr('{0:,} 张  ·  {1}',n).format(n, self.pretty_size(size))+(tr('  +  {0:,} 份 XMP').format(xmp) if xmp else ''))
                             if n else tr('请勾选照片') if self.paths else tr('等待添加文件') if mode.startswith('pack') else tr('等待添加归档'))
        ok=self.capacity(ready)
        self.readyRows=dict.fromkeys(ready) if self.destChosen and mode!='verify' else {}
        self.show_destination(i)
        suffix=tr('另有 {0:,} 张将跳过').format(k) if k else ''
        hint=tr('仅处理筛选中已勾选的照片') if self.filtered() and n else ''
        if n and not self.destChosen and mode!='verify':hint=hint or tr('请先选择保存位置')
        self.status.setText('  ·  '.join(x for x in (hint,suffix) if x))
        self.status.setVisible(bool(self.status.text()))
        if self.wrongType:self.status.setText(tr('输入类型不匹配，请切换任务'));self.status.show()
        blocked=bool(self.paths) and self.destChosen and not ok and not self.waitingCheck
        self.destinationError=''
        self.status.setStyleSheet('color:#ffc079' if blocked else '')
        if blocked:
            self.destinationError=(tr('空间不足：')+self.diskLine.text() if self.spaceShort
                                   else tr('无法访问目标盘，请重新选择'))
            self.status.setText(self.destinationError)
            self.status.show()
        if self.paths and not visible:
            self.summary.setText(tr('筛选无结果，没有可处理项'))
        attention=blocked or bool(self.paths and mode!='verify' and not self.destChosen)
        if self.where.property('attention')!=attention:restyle(self.where,'attention',attention)
        self.go.setText(tr(' 正在检查…') if self.waitingCheck else tr(' 查看跳过原因') if not n and k else
                        tr(' {0} {1:,} 张').format(title, n) if n else tr(' 开始')+title)
        self.go.setAccessibleName(self.go.text().strip())
        self.go.setEnabled(bool((n and ok or k and not n) and not self.waitingCheck and not self.scan and not self.wrongType))
        self.counter.setText(tr('本次 {0:,} 张').format(len(checked)))
        self.sync_batch()
        self.request_thumbs()

    def find_in_queue(self):
        if self.paths and not self.worker and not self.scan:
            self.show_files()
            self.switch_view(2);self.query.setFocus();self.query.selectAll()

    def reset_filter(self,*args,force=False):
        if self.worker or (not self.filtered() and not force):return
        self.markedOnly.setChecked(False)
        self.scopeKey=None
        self.sources.blockSignals(True);self.sources.setCurrentRow(0);self.sources.blockSignals(False)
        self.issues.setChecked(False)
        if self.query.text():self.query.clear()
        else:self.filter_issues()

    def filter_issues(self,*args):
        if self.worker or not self.paths:return
        hide=self.issues.isChecked();query=self.query.text().strip().casefold()
        if hide and self.stack.currentIndex()!=2:self.switch_view(2)
        self.issues.setText(tr('取消问题筛选') if hide and self.scopeKey else tr('显示全部') if hide else tr('需注意 {0:,}').format(len(self.problems)))
        self.batchHeading.setText(tr('未完成') if hide and self.completedMode else tr('需注意') if hide else
                                  self.scopeKey or (tr('归档队列') if is_raw(self.paths[0]) else tr('归档文件')))
        if self.jobRows:
            if not hide:self.batchHeading.setText(tr('本次')+TABS['pack' if self.action.currentData().startswith('pack') else self.action.currentData()])
        self.batchHeading.setMaximumWidth(145)
        self.filteredRows=[]
        self.anchorPath=None
        group=set(self.jobRows) if self.jobRows is not None else None
        for i,p in enumerate(self.paths):
            match=((group is None or i in group) and (not self.markedOnly.isChecked() or p not in self.unchecked) and (not hide or i in self.problems) and (not query or query in self.display_path(p).casefold())
                   and (self.scopeKey is None or self.origin(p)==self.scopeKey))
            if self.table.isRowHidden(i)==match:self.table.setRowHidden(i,not match)
            if self.grid.isRowHidden(i)==match:self.grid.setRowHidden(i,not match)
            if self.film.isRowHidden(i)==match:self.film.setRowHidden(i,not match)
            if match:self.filteredRows.append(i)
        shown=len(self.filteredRows)
        self.noMatches.setVisible(not shown)
        self.view.setVisible(bool(shown))
        self.update_summary(shown if self.filtered() or group is not None else None)
        if shown and (self.filtered() or self.table.currentRow() not in self.filteredRows):self.select(self.filteredRows[0])
        if not shown:
            self.showProof.hide();self.locate.hide()
            if self.stack.currentIndex()==1:self.switch_view(2)
        elif not self.filtered():self.update_scope()
        self.refresh_totals()
        self.update_scope()
        if not self.completedMode:self.selection_summary()
        self.request_thumbs()

    def change_dest(self):
        s=QFileDialog.getExistingDirectory(self,tr('选择输出目录'),str(self.folder or ''))
        if s:self.set_dest(Path(s))

    def place_near(self,on):
        self.set_dest(None,chosen=on)

    def where_caption(self):
        txt=str(self.folder) if self.folder else tr('保存在每张原文件旁') if self.destChosen else tr('选择目标文件夹…')
        pixels=max(140,self.where.width()-53)
        self.where.setText('  '+self.where.fontMetrics().elidedText(txt,Qt.ElideMiddle,pixels))
        self.where.setToolTip(txt)
        self.where.setAccessibleName(tr('保存到：')+txt)

    def set_dest(self,d,chosen=True):
        if self.worker or self.scan:return
        if self.completedMode and self.folder!=d:self.clear_results()
        self.assign_destination(d,chosen)
        if hasattr(self,'subdirs'):self.plan();self.show_record();self.update_scope()

    def assign_destination(self,d,chosen):
        self.destChosen=chosen
        self.folder=d
        self.samePlace.setChecked(chosen and d is None)
        self.where_caption()

    def queue_actions(self):
        if self.worker or self.scan:return
        menu=QMenu(self)
        if self.completedMode:
            reset=menu.addAction(tr('重新设置此批任务'))
            reset.setData('retry');menu.addSeparator()
        remove=menu.addAction(tr('移出当前照片    Del'));remove.setData('remove')
        i=self.table.currentRow()
        remove.setEnabled(i>=0 and not self.table.isRowHidden(i))
        clear=menu.addAction(self.clearbtn.text());clear.setData('clear')
        item=menu.exec(self.queueMenu.mapToGlobal(self.queueMenu.rect().bottomLeft()))
        if item:{'remove':self.remove,'clear':self.ask_clear,'retry':self.retry}[item.data()]()
        menu.deleteLater()

    def locate_original(self):
        i=self.table.currentRow()
        if 0<=i<len(self.paths):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.paths[i].parent)))

    def next_task(self):
        if self.completedMode=='verify':
            # A failed check must never silently join a restore job.
            self.unchecked.update(self.paths[i] for i in self.jobRows if i not in self.outputs)
            self.change('unpack')
        else:self.reveal_dir()

    def ask_clear(self):
        if self.filtered():
            from PySide6.QtWidgets import QMessageBox
            if QMessageBox.question(self,tr('移出整个队列？'),
                  tr('将移出全部 {0:,} 项，包括筛选隐藏的项目。不会删除磁盘文件。').format(len(self.paths)),
                  QMessageBox.Yes|QMessageBox.Cancel,QMessageBox.Cancel)!=QMessageBox.Yes:return
        self.clear()

    def clear(self,*args,keep_context=False):
        if self.worker or self.scan:return
        if not keep_context:self.show_batch()
        self.batchMessage=''
        self.reset_filter()
        self.reset_thumbs();self.readyRows={};self.zoom.hide()
        self.checkEpoch+=1;self.badPreview.clear();self.conflicts.clear()
        if self.folder is None:
            self.destChosen=False;self.samePlace.setChecked(False)
        if not keep_context:
            active=self.action.currentData().startswith('pack')
            self.pendingViews.pop(active,None)
            self.saved[active]=[]
            if not self.pendingViews:
                self.roots.clear();self.rel.clear()
                self.saved[not active]=[]
            self.unchecked.clear()
            self.assign_destination(None,False)
        self.skippedInfo=''
        self.paths.clear();self.bytes.clear();self.filteredRows=[];self.noMatches.hide();self.view.show();self.rebuild_sources()
        self.show_shot(Shot())
        self.helpLine.clear()
        self.table.setRowCount(0);self.film.clear()
        self.listbtn.setChecked(True);self.gridbtn.setChecked(False);self.single.setChecked(False)
        self.lastImage=None;self.lastFit=None;self.image.reset()
        self.focusbtn.setChecked(False)
        self.image.clear();self.previewStatus.clear();self.meta.setText('');self.clear_results();self.refresh()

    def remove(self):
        i=self.table.currentRow()
        if self.worker or self.scan or not 0<=i<len(self.paths):return
        if self.table.isRowHidden(i):return
        if len(self.paths)==1:self.clear();return
        self.clear_results();self.reset_thumbs();self.unchecked.discard(self.paths[i]);self.bytes.pop(self.paths.pop(i),None)
        self.badPreview={k-(k>i):v for k,v in self.badPreview.items() if k!=i}
        self.film.blockSignals(True);self.table.blockSignals(True)
        self.table.removeRow(i);self.film.takeItem(i)
        self.film.blockSignals(False);self.table.blockSignals(False)
        self.refresh();self.rebuild_sources();self.select(min(i,len(self.paths)-1))

    def highlight(self,on):
        restyle(self.view,'drop',on);self.artwork.expand(on)
        if self.welcome.isVisible():
            self.dropHint.setText(tr('松开鼠标即可添加，不会改动原文件。') if on else self.dropMessage)

    def notify_batch(self,message):
        self.status.setText(message);self.status.show()
        self.batchMessage=message
        self.quick.notice.setText(message);self.quick.notice.show()

    def dragEnterEvent(self,event):
        if not self.worker and not self.scan and any(u.isLocalFile() for u in event.mimeData().urls()):
            self.highlight(True);event.acceptProposedAction()

    def dragLeaveEvent(self,event):
        self.highlight(False);event.accept()

    def dropEvent(self,event):
        self.highlight(False)
        if self.worker is None:
            self.add(u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile())
            event.acceptProposedAction()

    def add(self,files,known_queue=False,scanned=None):
        if self.worker or self.scan:return
        self.batchMessage=''
        files=[Path(f).absolute() for f in files]
        if not known_queue and (len(files)>24 or any(p.is_dir() for p in files)):
            self.intake(files);return
        valid=[p for p in files if (scanned is not None or p.is_file()) and (is_raw(p) or is_archive(p))]
        if not valid:
            if files:
                msg=tr('请选择相机 RAW、归档文件或文件夹。')
                if not self.paths:self.helpLine.setText(msg)
                else:self.notify_batch(msg)
            return
        raw=is_raw(valid[0])
        if raw!=self.action.currentData().startswith('pack'):self.change(self.lastPack if raw else 'verify')
        other=[p for p in valid if is_raw(p)!=raw]
        if other:
            pending=self.pendingViews.get(not raw)
            if pending and pending.scoped():
                pending.unchecked.update(set(other)-set(self.saved[not raw]))
            self.saved[not raw]=list(dict.fromkeys([*self.saved[not raw],*other]))
        before=len(self.paths)
        self.table.setUpdatesEnabled(False);self.film.setUpdatesEnabled(False)
        for p in valid:
            if p in self.bytes or is_raw(p)!=raw:continue
            try:length=scanned[p][1] if scanned is not None else p.stat().st_size
            except OSError:continue
            if self.completedMode:self.clear_results()
            i=len(self.paths);self.paths.append(p);self.bytes[p]=length;self.table.insertRow(i)
            fmt=p.suffix[1:].upper() if raw else 'CR2C' if p.name.lower().endswith('.cr2c.jpg') else 'RARC'
            display=self.display_path(p)
            for j,txt in enumerate([display,f'{length/1e6:.2f} MB',tr('等待处理'),fmt,'—']):
                item=QTableWidgetItem(txt);item.setToolTip(str(p));self.table.setItem(i,j,item)
                if j>0:item.setForeground(QColor(DIM))
                else:item.setData(Qt.UserRole+2,(p.name,str(self.rel.get(p) or '') if self.rel.get(p,Path()).parts else ''))
            tile=QListWidgetItem(p.name);tile.setToolTip(str(p))
            if self.rel.get(p,Path()).parts:tile.setData(Qt.UserRole+2,str(self.rel[p]))
            self.film.addItem(tile);self.paint_pick(i)
        self.table.setUpdatesEnabled(True);self.film.setUpdatesEnabled(True)
        if len(self.paths)!=before:
            # Preserve the visible predicate. When a subset has been chosen,
            # appended files wait for an explicit check, even on a name match.
            if before:
                self.askRecycle=False
                if self.filtered() or self.unchecked or self.retrying:
                    self.unchecked.update(self.paths[before:])
                    for row in range(before,len(self.paths)):self.paint_pick(row)
                    self.batchMessage=tr('新添加的文件尚未勾选，请在明细中确认')
            self.refresh()
            if not before or len(self.paths)>200 or before==1:
                self.switch_view(2)
            self.rebuild_sources()
            if not before and not self.filtered():self.select(0)
            self.request_thumbs()
        if other:
            self.notify_batch(tr('归档已放入校验队列。') if raw else tr('原片已放入归档队列。'))
        elif len(valid)<len(files):
            self.notify_batch(tr('已忽略 {0} 个不支持或不存在的文件。').format(len(files)-len(valid)))

    def open_selection(self,args):
        mode=args[0][2:] if args and args[0] in ('--verify','--unpack') else None
        if mode:
            args=[x for x in args[1:] if is_archive(Path(x)) or Path(x).is_dir()]
            self.saved[False]=[]
            self.change(mode)
        self.add(args)
        if mode and not self.paths and not self.scan:self.helpLine.setText(tr('未选中归档，未执行任何操作。'))

    def reset_thumbs(self):
        self.thumbs.stop();self.generation+=1
        self.heicPending=None;self.heicPath=None;self.heicFrame=None
        self.thumbPool.clear();self.pending.clear()
        for i in self.cache:
            if i<self.film.count():self.film.item(i).setIcon(QIcon());self.table.item(i,0).setIcon(QIcon())
        self.cache.clear()

    def request_thumbs(self,*args):
        if self.paths and not self.thumbs.isActive():self.thumbs.start()

    def visible_rows(self):
        n=len(self.paths)
        if n<=24:return list(range(n))
        if not self.expanded:return list(self.quick.thumb.rows)
        if self.stack.currentIndex()==2:
            top=max(0,self.table.rowAt(1))
            rows=[self.table.rowAt(y) for y in range(0,self.table.viewport().height(),29)]
            return list(dict.fromkeys(i for i in [top,*rows] if 0<=i<n))
        pane=self.grid if self.stack.currentIndex()==3 else self.film
        tile=pane.gridSize();columns=max(1,pane.viewport().width()//max(1,tile.width()))
        if pane==self.film:
            first=pane.horizontalScrollBar().value()//max(1,tile.width());amount=columns+4
        else:
            first=(pane.verticalScrollBar().value()//max(1,tile.height()))*columns
            amount=columns*(pane.viewport().height()//max(1,tile.height())+3)
        rows=self.filteredRows if self.filtered() or self.jobRows is not None else range(n)
        return list(rows[max(0,first-2):min(n,first+min(88,amount))])

    def load_thumb(self):
        if len(self.pending)>=2:return
        for i in self.visible_rows():
            if i in self.cache:
                self.cache.move_to_end(i);continue
            if i in self.pending:continue
            if self.paths[i]==self.heicPending:continue
            self.pending.add(i)
            self.thumbPool.start(Thumbnail(self.paths[i],i,self.generation,self.ready,EXE))
            if len(self.pending)>=2:return
        if not self.pending:self.thumbs.stop()

    def thumb_ready(self,epoch,i,img,reason):
        if epoch!=self.generation:return
        self.pending.discard(i)
        if not 0<=i<len(self.paths):return
        self.cache[i]=True
        self.table.item(i,0).setData(Qt.UserRole+3,img is None)
        self.film.item(i).setData(Qt.UserRole+3,img is None)
        if reason and not self.completedMode and not self.worker and is_raw(self.paths[i]):
            self.badPreview[i]=reason
            self.film.item(i).setData(Qt.UserRole,'skip')
            item=self.table.item(i,2);item.setText(reason);item.setToolTip(reason);item.setForeground(QColor('#ffac83'))
            self.plan_counts()
        if img is not None:
            thumb=QIcon(QPixmap.fromImage(img));path=self.paths[i]
            self.table.item(i,0).setIcon(thumb);self.film.item(i).setIcon(thumb)
            iso=shooting_info(path,quick=True).iso if is_archive(path) or path.suffix.lower()=='.cr2' else ''
            extra='ISO '+iso if iso else f'{self.bytes[path]/1e6:.1f} MB'
            self.film.item(i).setData(Qt.UserRole+1,extra)
        while len(self.cache)>96:
            j,_=self.cache.popitem(last=False)
            self.table.item(j,0).setIcon(QIcon());self.film.item(j).setIcon(QIcon())
        if i in self.quick.thumb.rows:self.quick.thumb.update()
        self.request_thumbs()

    def step(self,d):
        j=self.table.currentRow()+d
        while 0<=j<len(self.paths) and self.table.isRowHidden(j):j+=d
        self.select(j)

    def select(self,i):
        if not 0<=i<len(self.paths) or self.table.isRowHidden(i):return
        if self.table.currentRow()!=i:self.table.selectRow(i)
        else:self.selected(i)

    def selected(self,i,*args):
        if not 0<=i<len(self.paths):return
        if self.worker and self.active!=i:self.follow.setChecked(False)
        self.film.blockSignals(True)
        self.film.setCurrentRow(i);self.film.scrollToItem(self.film.item(i))
        self.film.blockSignals(False)
        sel=self.grid.selectionModel()
        sel.blockSignals(True)
        self.grid.setCurrentIndex(self.film.model().index(i,0))
        sel.blockSignals(False)
        self.show_photo()

    def track(self,*args):
        if self.follow.isChecked():self.select(self.active)

    def switch_rail(self,index):
        if index!=1 and self.heicPath is not None:
            # The full frame is for the loupe and 100% view only.
            self.image.reset();self.lastImage=None
            self.heicPath=None;self.heicFrame=None
        self.film.setVisible(index==1)
        self.count.show()
        self.batchbar.setVisible(bool(self.paths) and not self.focusbtn.isChecked())
        self.request_thumbs()
        if index==1:self.film.fit()

    def switch_view(self,index):
        if not self.paths:return
        if index==1 and self.filtered() and not self.filteredRows:
            self.single.setChecked(False);return
        if self.focusbtn.isChecked():self.focus_view()
        if index==1 and self.stack.currentIndex() in (2,3):self.backView=self.stack.currentIndex()
        self.stack.setCurrentIndex(index)
        self.switch_rail(index)
        if index==3:self.grid.fit()
        for i,b in enumerate((self.single,self.listbtn,self.gridbtn),1):b.setChecked(i==index)
        self.update_scope()
        if index==1:
            self.delay.start(1)
            if self.expanded and not self.query.hasFocus():self.image.setFocus(Qt.OtherFocusReason)
        if index==3:self.grid.scrollTo(self.grid.currentIndex())

    def toggle_table(self,*args):
        if not self.expanded:self.show_files();return
        self.switch_view(1 if self.stack.currentIndex()==2 else 2)

    def grid_view(self,*args):
        self.show_files()
        self.switch_view(1 if self.stack.currentIndex()==3 else 3)

    def focus_view(self,checked=None):
        if not self.paths or self.stack.currentIndex()!=1:return
        if checked is None:self.focusbtn.toggle()
        self.update_scope()
        self.delay.start(1)

    def glass_view(self,checked=None):
        if checked is None:self.loupe.toggle()
        self.image.enabled=self.loupe.isChecked()
        self.image.reset()

    def load_full(self):
        p=self.current_image()
        if p:
            if p==self.heicPending:return None
            if p==self.heicPath:return self.heicFrame
            try:return preview(p,None,EXE)[0]
            except ERRORS:return None

    def current_image(self):
        i=self.table.currentRow()
        if not 0<=i<len(self.paths):return None
        p=self.paths[i]
        return self.outputs.get(i,p) if is_raw(p) else p

    def enlarge(self,*args):
        p=self.current_image()
        if not p:return
        if p==self.heicPending:return
        if p==self.heicPath:
            if not self.heicFrame:return
            pix,dims=self.heicFrame,self.dims
        else:
            try:pix,dims=preview(p,None,EXE)
            except ERRORS:return
        dialog=QDialog(self);dialog.setWindowTitle(f'{p.name}    ·    {dims}    /    100%')
        dialog.resize(self.size())
        area=PanArea();area.setAlignment(Qt.AlignCenter)
        view=QLabel();view.setPixmap(pix);view.resize(pix.size())
        area.setWidget(view);box(dialog).addWidget(area)
        def center():
            for bar in (area.horizontalScrollBar(),area.verticalScrollBar()):bar.setValue(bar.maximum()//2)
        QTimer.singleShot(0,dialog,center)
        dialog.exec();dialog.deleteLater()

    def show_shot(self,shot):
        self.shot=shot
        available=any(shot[:6])
        self.shotInfo.setVisible(available)
        self.noExif.setVisible(not available)
        for field,text in zip(self.shotValues,shot[:6]):
            field.setText(text or '—')

    def update_caption(self):
        if self.stack.currentIndex()!=1 or self.lastImage is None:return
        # A short inspector can push EXIF below the fold. Keep essential
        # settings beside the image, including in distraction-free mode.
        caption=tr('机内 HEIC') if self.lastImage==self.heicPath else tr('机内 JPEG')
        if self.photoInfo.isHidden() or self.focusbtn.isChecked() or self.scroll.verticalScrollBar().maximum():
            caption=self.shot.summary() or caption
        elif self.shot.captured:
            caption+=tr('    ·    拍摄于  ')+self.shot.captured
        self.meta.setText(caption)

    def full_ready(self,epoch,path,result):
        if epoch!=self.generation:return
        self.heicPending=None
        self.request_thumbs()
        if self.stack.currentIndex()!=1:return
        if path==self.current_image():
            self.heicPath=path
            frame,info=result
            if frame is None:
                self.heicFrame=None;self.heicError=info
            else:
                self.dims=info
                self.heicFrame=QPixmap.fromImage(frame)
                i=self.table.currentRow()
                if self.paths[i]==path and i not in self.pending and i not in self.cache:
                    self.thumb_ready(epoch,i,frame.scaled(480,320,Qt.KeepAspectRatio,Qt.SmoothTransformation),'')
        # A rapid selection change can supersede a running job. Request only
        # the latest frame rather than queueing every photo the user passed.
        self.show_photo()

    def show_photo(self,*args):
        i=self.table.currentRow()
        if not 0<=i<len(self.paths):return
        self.show_record()
        if self.stack.currentIndex()!=1:
            self.update_scope()
            return
        raw=is_raw(self.paths[i])
        p=self.current_image()
        group=self.filteredRows if self.jobRows is not None or self.filtered() else range(len(self.paths))
        if i in group:
            rank=group.index(i)
            self.ordinal.setText(f'{rank+1:02} / {len(group):02}')
            self.back.setEnabled(rank>0);self.next.setEnabled(rank+1<len(group))
        self.filename.setText(self.display_path(self.paths[i]))
        self.fileSize.setText(f'{self.bytes[self.paths[i]]/1e6:.2f} MB')
        try:
            size=self.image.size()
            if p!=self.lastImage or size!=self.lastFit:
                self.image.reset()
                boxsize=size*self.devicePixelRatioF()
                if self.heicPath!=p:
                    self.heicPath=None;self.heicFrame=None
                if heic_preview(p):
                    if self.heicPath!=p:
                        if self.heicPending is None:
                            self.heicPending=p
                            self.thumbPool.start(FullPreview(p,self.generation,self.ready,EXE),2)
                        self.image.setText(tr('正在读取 HEIC 预览…'));self.lastImage=None
                        self.previewStatus.clear();self.meta.setText('');self.zoom.hide();self.loupe.hide()
                        self.update_scope()
                        return
                    if self.heicFrame is None:
                        if self.heicError is HeicUnavailable:raise HeicUnavailable()
                        raise ValueError()
                    pix=self.heicFrame.scaled(boxsize,Qt.KeepAspectRatio,Qt.SmoothTransformation)
                else:pix,self.dims=preview(p,boxsize,EXE)
                pix.setDevicePixelRatio(self.devicePixelRatioF())
                self.image.setPixmap(pix)
                self.scope.measure(pix)
                self.lastFit=size
                if p!=self.lastImage and motion_enabled():
                    self.reveal.stop();self.reveal.start()
                self.lastImage=p
            self.zoom.show();self.loupe.show()
            badge=tr('原片') if raw else tr('仅预览')
            if i in self.proofs:badge=tr('逐字节匹配')
            elif i in self.outputs:
                badge=tr('仅导出') if self.outputs[i].suffix.lower() in ('.jpg','.heic') and self.outputs[i]!=p else tr('内置摘要一致')
            if self.heicPath==p:badge+='    ·    HEIC'
            self.previewStatus.setText(f'{badge}    ·    {self.dims}')
            self.show_shot(shooting_info(p))
        except ERRORS as error:
            self.image.reset();self.lastImage=None
            self.image.setText(tr('无法显示 HEIC 预览。请检查系统的 HEIF 和 HEVC 支持。') if isinstance(error,HeicUnavailable) else tr('无法读取机内预览'))
            self.show_shot(Shot())
            self.previewStatus.clear();self.meta.setText('');self.zoom.hide();self.loupe.hide()
        self.update_scope()

    def update_scope(self,*args):
        packing=self.action.currentData().startswith('pack')
        complete=self.completedMode.startswith('pack')
        busy=self.worker is not None
        self.config.setVisible(not busy and not complete)
        self.steps.setVisible(busy and packing)
        self.coverage.setVisible(complete or (busy and packing))
        self.selectedProof.setVisible(complete or (busy and packing and self.table.currentRow() in self.proofs))
        self.reportBtn.setVisible(complete)
        self.workspace_state(busy,complete,packing)
        self.photoInfo.setVisible(self.details.isChecked() and not busy and
                                  self.stack.currentIndex()==1 and self.lastImage is not None)
        self.update_caption()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        compact=self.height()<730
        if hasattr(self,'device') and self.compact!=compact:
            self.compact=compact
            self.rail.layout().setSpacing(0 if compact else 2)
        if hasattr(self,'scope'):self.update_scope()
        if hasattr(self,'table'):
            narrow=self.width()<1080
            self.query.setPlaceholderText(tr('查找') if narrow else tr('查找文件或目录'))
            self.update_summary()
        if hasattr(self,'thumbPool'):self.request_thumbs()
        if hasattr(self,'delay'):self.delay.start(85)

    def update_coverage(self):
        n=len(self.jobRows) if self.jobRows is not None else len(self.paths)
        times=sum('filesystem' in r for r in self.proofs.values())
        for (mark,count),k in zip(self.checkedRows,(len(self.proofs),times)):
            passed=k==n and n>0
            c=MINT if passed else AMBER if self.completedMode else DIM
            mark.setPixmap(glyph('tick' if passed else 'target',c,17))
            count.setText(f'{k:,} / {n:,}');count.setStyleSheet('color:'+c)
        skip=self.jobSkipped
        pending=sum(i in skip for i in (self.jobRows or ())[self.processed:]) if skip else 0
        failed=max(0,self.processed-len(self.outputs)-len(skip)+pending)
        parts=[tr('剩余 {0:,} 张').format(n-self.processed-pending)]
        if skip:parts.append(tr('跳过 {0:,} 张').format(len(skip)))
        if failed:parts.append(tr('失败 {0:,} 张').format(failed))
        self.liveStats.setText('    ·    '.join(parts))

    def start(self):
        if self.scan:return
        if self.worker:
            self.askRecycle=False
            self.worker.requestInterruption();self.go.setText(tr('正在收尾'));self.go.setEnabled(False)
            self.sync_batch();return
        if not self.paths or self.go.isHidden() or not self.go.isEnabled() or self.waitingCheck:return
        if self.completedMode:
            self.retry();return
        rows=self.selection()
        ready=[i for i in rows if i not in self.problems]
        if not rows:return
        if not ready:
            self.issues.setChecked(True);self.filter_issues()
            self.status.setText(tr('没有可处理的文件。请检查列表中的原因。'));self.status.show()
            return
        if not self.capacity(ready,recheck=True):
            self.selection_summary()
            self.status.show()
            return
        # Preserve immutable row indices for all proof/sidecar lookups. The worker can
        # only visit the checked rows that were visible when the action was invoked.
        self.batchMessage=''
        requested=self.askRecycle and self.can_review_originals()
        self.clear_results()
        self.askRecycle=requested
        self.jobRows=rows
        self.matchedBytes=self.packedBytes=0;self.job_metrics()
        self.table.horizontalHeaderItem(4).setText(tr('归档大小'))
        for i in rows:
            cell=self.table.item(i,4);cell.setText('—');cell.setToolTip(tr('尚无输出'));cell.setForeground(QColor(DIM))
        self.readyRows={}
        self.reset_filter(force=True)
        self.count.setText(tr('本次 {0:,} 张').format(len(rows)))
        for i in rows:self.paint_pick(i)
        self.scroll.verticalScrollBar().setValue(0)
        for b in self.controls:b.setEnabled(False)
        self.progress.show();self.status.show();self.results.hide();self.useOutputs.hide()
        self.counter.setText(tr('已处理 0 / {0:,}').format(len(rows)))
        restyle(self.go,'busy',True);self.go.setIcon(icon('stop',LIGHT));self.go.setText(tr(' 本张后停止'));self.go.setAccessibleName(tr('本张后停止'))
        self.query.setEnabled(False);self.issues.hide();self.sources.setEnabled(False)
        skipped={**self.conflicts,**self.badPreview}
        self.worker=Queue(self.paths,self.action.currentData(),self.folder,self.subdirs,
                          {i:skipped[i] for i in rows if i in skipped},self.sideInfo,rows)
        self.jobSkipped=set(self.worker.skip)
        self.worker.recycle=bool(self.askRecycle and not self.worker.skip and len(rows)==len(self.paths)
                                 and recycle.supported())
        for i,msg in self.worker.skip.items():
            item=self.table.item(i,2)
            item.setText(msg.replace(tr('已跳过'),tr('将跳过')));item.setForeground(QColor('#ffac83'))
        self.update_coverage()
        self.summary.setText(self.running_title())
        self.follow.setChecked(True)
        if self.worker.mode.startswith('pack'):self.heading.setText(tr('正在归档'))
        self.update_scope()
        self.worker.stage.connect(self.on_stage)
        self.worker.skippedFile.connect(self.record_skip)
        self.worker.certified.connect(self.on_certified)
        self.worker.update.connect(self.on_update);self.worker.finished.connect(self.done)
        self.worker.start()

    def record_skip(self,i):
        self.jobSkipped.add(i)

    def running_title(self):
        mode=self.action.currentData()
        if mode.startswith('pack'):return tr('正在归档')
        return {'unpack':tr('正在还原'),'verify':tr('正在校验'),'preview':tr('正在导出')}[mode]

    def on_stage(self,i,stage):
        self.phase=stage
        self.currentJob.setText(self.display_path(self.paths[i]))
        k=('encode','restore','compare','passed').index(stage)
        for j,(dot,name) in enumerate(self.checkpoints):
            dot.setPixmap(glyph('tick' if j<k else 'target',MINT if j<k else AMBER if j==k else DIM,16))
            name.setStyleSheet('color:'+ (MINT if j<k else LIGHT if j==k else DIM))
        self.status.setText((tr('正在压缩'),tr('还原检查'),tr('逐字节比对'),tr('验证通过'))[k]+'    ·    '+self.status.fontMetrics().elidedText(self.paths[i].name,Qt.ElideMiddle,152))
        self.sync_batch()

    def on_certified(self,i,record):
        self.proofs[i]=record
        self.matchedBytes+=record['source_B']+record.get('xmp_B',0)
        self.packedBytes+=record['archive_B']
        self.job_metrics()
        self.on_stage(i,'passed')

    def on_update(self,i,msg,path,done):
        item=self.table.item(i,2);item.setText(msg);item.setToolTip(msg+('\n'+path if path else ''))
        item.setForeground(QColor(MINT if path else '#ff9676' if done else AMBER))
        tile=self.film.item(i)
        tile.setData(Qt.UserRole,'ok' if path else 'bad' if done else 'busy')
        tile.setToolTip(self.paths[i].name+'\n'+msg+('\n'+path if path else ''))
        if done:
            self.processed+=1
            if path:
                out=Path(path);self.outputs[i]=out
                if self.worker.mode.startswith('pack'):
                    self.rel[out]=self.subdirs.get(self.paths[i],Path())
                    if i in self.proofs:
                        cell=self.table.item(i,4);size=self.proofs[i]['archive_B']
                        cell.setText(f'{size/1e6:.2f} MB');cell.setToolTip(tr('{0:,} 字节').format(size));cell.setForeground(QColor(LIGHT))
            self.update_coverage()
            self.counter.setText(tr('已处理 {0:,} / {1:,}    ·    成功 {2:,}').format(self.processed, len(self.jobRows), len(self.outputs)))
            if self.worker.mode.startswith('pack'):self.summary.setText(tr('{0} 张逐字节匹配').format(len(self.proofs)))
            target=round(1000*self.processed/len(self.jobRows))
            if motion_enabled():
                self.slide.stop();self.slide.setStartValue(self.progress.value());self.slide.setEndValue(target);self.slide.start()
            else:self.progress.setValue(target)
            self.show_photo()
        else:
            self.active=i;self.phase=''
            if self.follow.isChecked():self.select(i)
            name=self.status.fontMetrics().elidedText(self.paths[i].name,Qt.ElideMiddle,185)
            self.status.setText(tr('处理中  ·  ')+name)
            self.sync_batch()
            self.request_thumbs()

    def done(self):
        stopped=self.worker.skipped
        self.jobStopped=stopped
        self.jobUntouched=set(self.jobRows[self.processed:])
        self.jobSkipped.difference_update(self.jobUntouched)
        self.completedMode=self.worker.mode
        if self.askRecycle:
            self.recyclePlan=recycle.complete_batch(self.worker,self.outputs,self.proofs)
            if not self.recyclePlan:
                self.recycleNote=tr('原片已保留')
            self.askRecycle=False
        if stopped:
            for i in self.jobUntouched:
                item=self.table.item(i,2)
                item.setText(tr('未处理'));item.setToolTip(item.text())
        self.worker.deleteLater();self.worker=None
        for b in self.controls+[self.go]:b.setEnabled(True)
        restyle(self.go,'busy',False)
        self.mode_changed()
        n=len(self.outputs);total=len(self.jobRows)
        if not self.completedMode.startswith('pack'):
            verb={'verify':tr('校验'),'unpack':tr('还原'),'preview':tr('导出')}[self.completedMode]
            self.heading.setText((tr('已停止 · ') if stopped else '')+tr('{0}成功 {1:,} 张').format(verb, n))
        self.summary.setText((tr('已停止') if stopped else tr('处理完成'))+tr('    ·    成功 {0} 张').format(n))
        self.counter.setText(tr('已处理 {0:,} / {1:,}').format(self.processed, total))
        self.slide.stop();self.progress.setValue(round(1000*n/total) if total else 0)
        self.progress.setToolTip(tr('成功 {0:,} / 共 {1:,} 张').format(n, total))
        restyle(self.progress,'complete',n==total)
        msg=''
        if n<total:
            self.failures.setText(tr('{0:,} 张未完成  ·  查看原因').format(total-n))
            self.failures.show()
        if stopped:msg=tr('剩余 {0} 张未处理。').format(total-self.processed)
        elif n==total and self.completedMode=='verify':msg=tr('归档内置的原片摘要全部一致。')
        if self.completedMode.startswith('pack'):
            self.snapshot_report();self.update_coverage()
            self.heading.setText(tr('已停止') if stopped else tr('归档完成') if n==total else tr('部分未完成') if n else tr('归档未完成'))
            self.summary.setText(tr('{0} 张逐字节匹配').format(len(self.proofs)))
            if n!=total:self.summary.setText(tr('验证通过 {0:,}   ·   未归档 {1:,}').format(n, total-n))
            self.scroll.verticalScrollBar().setValue(0)
            if self.proofs:
                before=sum(r['source_B']+r.get('xmp_B',0) for r in self.proofs.values())
                after=sum(r['archive_B'] for r in self.proofs.values())
                ratio=(before-after)*100/before
                change=tr('节省') if ratio>=0 else tr('增加')
                self.results.show()
                self.ratioTitle.setText(tr('空间节省') if ratio>=0 else tr('体积增加'))
                self.savings.setText(f'{abs(ratio):.2f}%')
                restyle(self.savings,'growth',ratio<0)
                self.bars.set_totals(before,after)
                self.reduction.setText(tr('{0} {1:.2f} MB    ·    {2} 张已归档').format(change, abs(before-after)/1e6, n))
                self.savings.setAccessibleName(f'{change} {abs(ratio):.2f}%')
                self.useOutputs.setText(tr(' 校验 {0} 份归档').format(n));self.useOutputs.show()
                self.go.hide()
            else:
                self.go.setText(tr(' 重新设置'));self.go.setEnabled(True)
        self.status.setText(msg);self.status.setVisible(bool(msg))
        self.refresh_totals()
        if self.completedMode.startswith('pack'):
            self.show_verdict(n,total)
        self.update_scope()
        self.show_photo()

    def jump_failure(self):
        if self.worker or not self.paths:return
        self.reset_filter()
        start=self.table.currentRow()
        for offset in range(1,len(self.paths)+1):
            i=(start+offset)%len(self.paths)
            if i not in self.problems:continue
            self.switch_view(2);self.select(i)
            item=self.table.item(i,2);self.table.scrollToItem(item)
            if not self.completedMode.startswith('pack'):
                self.status.setText(item.text()[:120]);self.status.show()
            return

    def open_results(self):
        if self.worker or not self.outputs:return
        self.pendingViews.pop(False,None)
        self.saved[False]=list(self.outputs.values())
        self.change('verify')

    def retry_label(self):
        n=len(self.problems)
        noun=tr('张',n) if self.completedMode.startswith('pack') else tr('份',n)
        if self.jobUntouched==self.problems:return tr('继续 {0:,} {1}').format(n,noun)
        return tr('重试 {0:,} {1}').format(n,noun)

    def retry_hint(self):
        return tr('只勾选本批未完成的文件。不会自动开始，也不会覆盖已保存的文件。')

    def prepare_missing(self):
        # Never re-enqueue an already published output or widen a filtered run.
        if self.worker or self.scan or not self.completedMode or not self.jobRows:return
        missing=set(self.jobRows).difference(self.outputs)
        if not missing:return
        self.unchecked={p for i,p in enumerate(self.paths) if i not in missing}
        self.anchorPath=None
        self.clear_results()
        self.retrying=True
        # A failed volume, an existing destination or prior adjacent opt-in
        # must not become the implicit output of the next write.
        self.assign_destination(None,False)
        self.refresh()

    def retry(self):
        if not self.worker:
            self.clear_results();self.refresh()

    def reveal_dir(self):
        if not self.outputs:return
        out=self.outputs.get(self.table.currentRow(),next(iter(self.outputs.values())))
        location=self.folder if self.folder and not self.expanded else out.parent
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(location))):
            self.notify_batch(tr('无法打开输出文件夹。'))

    def closeEvent(self,e):
        if self.scan:
            self.cancel_scan();e.ignore();return
        if self.worker:
            self.askRecycle=False
            self.worker.requestInterruption();self.status.setText(tr('当前照片完成后停止，请稍后关闭。'));e.ignore()
        else:
            self.reset_thumbs();self.thumbPool.waitForDone()
            e.accept()

if __name__=='__main__':
    app=QApplication(sys.argv);app.setApplicationDisplayName('Rawfold')
    app.setApplicationVersion(VERSION)
    if sys.argv[1:]==['--self-test']:
        if getattr(sys,'frozen',False):
            if EXE.parent!=BUNDLE/'bin' or ISA=='reference' or not vault_supported(EXE):
                sys.exit(9)
            if not all((BUNDLE/path).is_file() for path in
                       ('LICENSE.txt','licenses/LGPL-3.0-only.txt','licenses/GUI.txt','STUDIO.md','BENCHMARK.md',
                        'Skills/rawfold-report/SKILL.md','Skills/rawfold-report/scripts/rawfold_feedback.py')):
                sys.exit(10)
        # Shipped smoke test. Only the bundled sample and private temporary
        # files; accepts no input or destination paths.
        import hashlib
        sample=(EXE.parent if getattr(sys,'frozen',False) else HERE)/'example'/'RPU771.CR2C.JPG'
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            pix,_=preview(sample,QSize(480,320))
            if pix.isNull():sys.exit(2)
            _,src=run_one(sample,'unpack',folder)
            if hashlib.sha256(src.read_bytes()).hexdigest()!='ec069b178b9383d80c72f8cdc1b79bd54ca451e7c20793b109d8ad73bef6bdf6':
                sys.exit(3)
            # Fail before any background work if the packaged typeface cannot load.
            if ensure_type()<0:sys.exit(8)
            window=Studio();window.setAttribute(Qt.WA_DontShowOnScreen)
            window.set_dest(folder);window.add([src]);window.show();app.processEvents()
            if (window.stack.currentIndex()!=2 or len(window.cards)!=2 or not window.quick.isVisible()
                or window.dropIcon.pixmap().isNull() or window.windowIcon().isNull()):sys.exit(4)
            window.quick.presets['pack-refine'].click()
            window.quick.files.click();window.load_thumb();app.processEvents()
            window.switch_view(1);window.show_photo()
            while window.thumbs.isActive() or window.waitingCheck:
                app.processEvents();time.sleep(.01)
            if (window.action.currentData()!='pack-refine' or window.image.pixmap().isNull()
                or window.film.item(0).icon().isNull() or window.grab().isNull()):sys.exit(4)
            shot=shooting_info(sample)
            if (not all(shot[:6]) or window.shot!=shot or not window.shotInfo.isVisible()
                    or tuple(v.text() for v in window.shotValues)!=shot[:6]):sys.exit(12)
            window.returnBatch.click()
            if not window.quick.primary.isVisible() or not window.quick.primary.isEnabled():sys.exit(4)
            window.quick.primary.click()
            while window.worker is not None:
                app.processEvents()
                time.sleep(.01)
            if not window.quick.outcome.isVisible() or window.quick.meter.isVisible():sys.exit(5)
            window.quick.files.click()
            if (len(window.proofs)!=1 or not window.banner.isVisible() or not window.showProof.isVisible() or
                window.proofs[0]['source_sha256']!=digest(src) or window.proofs[0]['cmp']!='PASS'):sys.exit(5)
            window.export_report(folder/'proof.json')
            receipt=json.loads((folder/'proof.json').read_text(encoding='utf-8'))
            report=feedback.render(receipt)
            if (DISPLAY_VERSION not in report or 'Matched: 1 ' not in report or src.name in report
                    or digest(src) in report or 'Version 3, 29 June 2007' not in LICENSE.read_text(encoding='utf-8')):
                sys.exit(11)
            arc=window.outputs[0]
            if shooting_info(arc)!=shot:sys.exit(12)
            run_one(arc,'verify',folder)
            _,restored=run_one(arc,'unpack',folder)
            if src.read_bytes()!=restored.read_bytes() or digest(arc)!=window.proofs[0]['archive_sha256']:sys.exit(6)
            if os.name=='nt' and (window.proofs[0].get('filesystem',{}).get('checked')!='PASS'
                                   or file_times(src)!=file_times(restored)):sys.exit(7)
            window.close()
        sys.exit(0)
    window=Studio();window.show();window.open_selection(sys.argv[1:])
    sys.exit(app.exec())
