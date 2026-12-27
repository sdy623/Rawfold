"""Exercise the real compact Qt workflow; all writes stay under a fresh runs/ child."""
import argparse
import os
import shutil
import sys
import time
import traceback
from pathlib import Path, PureWindowsPath
from unittest.mock import patch

native = '--native' in sys.argv
os.environ['QT_QPA_PLATFORM'] = 'windows:fontengine=freetype' if native else 'offscreen'
from PySide6.QtCore import QEventLoop, QMimeData, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QFontDatabase, QFontInfo, QTextLayout
from PySide6.QtWidgets import QApplication, QMenu
from PySide6.QtTest import QTest
from paired import root, need, checksum, load
sys.path.insert(0, str(root))
from lab import studio, studio_batch, studio_recycle as recycle


def failure(t, v, tb):
    traceback.print_exception(t, v, tb)
    os._exit(2)


def wait(test, sec=90):
    end = time.monotonic()+sec
    if test():
        return
    loop = QEventLoop()
    timer = QTimer()
    timer.timeout.connect(lambda: loop.quit() if test() or time.monotonic()>end else None)
    timer.start(20)
    loop.exec()
    timer.stop()
    need(test(), 'timeout')


def settled():
    wait(lambda: not (w.waitingCheck or w.scan or w.thumbs.isActive()))
    QTest.qWait(250)


def click(b):
    need(b.isVisible() and b.isEnabled(), (b.text(), b.isVisible(), b.isEnabled()))
    QTest.mouseClick(b, Qt.LeftButton)


def menu(b, title):
    if native:
        def pick(menu,*args):
            item=next(a for a in menu.actions() if a.text()==title)
            need(item.isEnabled(),title)
            if item.isCheckable():item.setChecked(not item.isChecked())
            return item
        class HiddenMenu(QMenu):
            exec=pick
        with patch.object(studio,'QMenu',HiddenMenu), patch('lab.studio_batch.QMenu',HiddenMenu):
            click(b)
        settled()
        return
    def choose():
        m = app.activePopupWidget()
        need(isinstance(m, QMenu), 'menu')
        a = next(a for a in m.actions() if title == a.text())
        need(a.isEnabled(), title)
        QTest.mouseClick(m, Qt.LeftButton, pos=m.actionGeometry(a).center())
    QTimer.singleShot(65, choose)
    click(b)
    settled()


def check_type(large):
    # Check actual glyph runs, including the unused batch view and results.
    cjk='Rawfold Sans'
    samples=((w.dropTitle,26,600),(w.dropHint,15,400),(w.include,14,400),
             (w.folderPick,16,500),(w.pick,16,400),(w.dropSafety,14,400),
             (w.nav['pack'],15,400),(w.trial,14,400),
             (q.title,20,600),(q.meta,14,400),(q.levelTitle,15,500),
             (q.hint,14,400),(q.picker,15,500),(q.folder.name,14,400),
             (q.assurance,14,400),(q.primary,16,500),(q.saved,14,400),
             (q.stage,17,500),(q.amount,22,500),(q.location,14,400))
    for widget, size, weight in samples:
        widget.ensurePolished()
        font=widget.font()
        need(font.pixelSize()==size+(2 if large else 0) and font.weight()==weight,
             ('type scale',widget.objectName(),font.pixelSize(),font.weight()))
        layout=QTextLayout('无损归档还原校验 RAW 21.10% 東京湾／秋葉原 · 摄影备份·旅行人像精选',font)
        layout.beginLayout()
        layout.createLine()
        layout.endLayout()
        runs=layout.glyphRuns()
        need(runs and all(0 not in g.glyphIndexes() for g in runs), ('missing glyph',widget))
        faces={g.rawFont().familyName() for g in runs}
        need(faces=={cjk}, ('font shaping',widget.objectName(),faces,cjk))
    print('PASS',len(samples),'type roles:',cjk,'mixed-script 400/500/600, large:',large,flush=True)


def shot(tag):
    QTest.qWait(240)
    need(not w.workspace.isVisible(), 'surprise expansion: '+tag)
    if w.welcome.isVisible():
        for item in (w.dropTitle, w.dropHint, w.dropIcon, w.include):
            need(abs(item.mapTo(w, item.rect().center()).x()-w.rect().center().x())<=1,(tag,'centering',item))
            need(w.rect().contains(item.mapTo(w, item.rect().bottomRight())), (tag, item))
        for item in (w.dropTitle,w.dropHint,w.dropSafety):
            need(item.fontMetrics().horizontalAdvance(item.text())<=item.width()+1, (tag,item.text()))
    if q.isVisible():
        for item in (q.primary, q.files, q.title, q.notice, q.assurance):
            if item.isVisible():
                need(w.rect().contains(item.mapTo(w, item.rect().bottomRight())), (tag, item))
    if q.isVisible() and q.options.isVisible():
        for item in (q.level, q.place):
            if item.isVisible():
                need(q.options.rect().contains(item.geometry()),(tag, 'cropped row',item.geometry(),q.options.rect()))
        if q.segment.isVisible():
            x=lambda b:b.mapTo(w,b.rect().topLeft()).x()
            need(x(q.segment)==x(q.primary) and q.segment.width()==q.primary.width(),
                 (tag,'preset and action alignment'))
            if q.picker.isVisible():
                need(x(q.picker)==x(q.primary) and q.picker.width()+q.destMenu.width()==q.primary.width(),
                     (tag,'split picker alignment'))
        for item in (q.hint,q.levelTitle,q.levelIcon):
            need(q.level.rect().contains(item.geometry()),(tag,'cropped setting',item.geometry()))
        need(q.hint.y()-q.levelTitle.geometry().bottom() in range(1,7), (tag,'setting label gap'))
    for b in (w.folderPick,w.pick,q.picker,q.primary,q.files,q.add,q.next,q.saved,*w.nav.values(),*q.presets.values()):
        if b.isVisible() and b.text():
            actual=b.fontMetrics().horizontalAdvance(b.text())
            if not b.icon().isNull():actual+=b.iconSize().width()+8
            if b in (w.folderPick,w.pick,q.primary,q.next):
                need(b.height()==(52 if w.reading else 48) and actual<=b.width()-24,
                     (tag,'action content',b.text(),actual,b.width()))
                if not b.icon().isNull():
                    need(b.iconSize().width()==(22 if w.reading else 20), (tag,'icon size'))
            need(actual<=b.width()-4,(tag,b.text(),actual,b.width()))
    capture=w.grab()
    if tag in ('welcome','large-start','ready','large'):
        # Sample in physical pixels. A square QSS fill behind the custom
        # button, or an invisible primary, should fail even if it clicks.
        primary=w.folderPick if w.welcome.isVisible() else q.primary
        pixels=capture.toImage()
        scale=capture.devicePixelRatio()
        top=primary.mapTo(w, primary.rect().topLeft())
        def color(dx,dy):
            return pixels.pixelColor(round((top.x()+dx)*scale),round((top.y()+dy)*scale)).name()
        need(color(3,3)==color(-2,3) and color(6,primary.height()//2) in (studio.AMBER,'#ffbe78'),
             (tag,'round action fill'))
    if native and tag=='ready':
        # Measure neutral path text with the actual Windows paint engine.
        origin=q.folder.name.mapTo(w,q.folder.name.rect().topLeft())
        end=q.folder.name.mapTo(w,q.folder.name.rect().bottomRight())
        ink=[pixels.pixelColor(x,y) for y in range(round(origin.y()*scale),round(end.y()*scale))
             for x in range(round(origin.x()*scale),round(end.x()*scale))]
        bright=[c for c in ink if c.green()>=80]
        colored=sum(abs(c.red()-c.blue())>30 for c in bright)
        need(len(bright)>100 and colored==0,('RGB fringing on neutral text',colored,len(bright)))
        print('PASS path text:',colored,'colored edge pixels of',len(bright),'bright pixels',flush=True)
    need(capture.save(str(out/(tag+'.png'))), tag)


def check_recycle_guards(tickets):
    # Real, matching Windows fixtures and locks, but never invoke the Shell.
    from types import SimpleNamespace
    from dataclasses import replace
    identities = {t.row:(t.original,t.published) for t in tickets}
    batch = dict(recycle=True,mode=w.completedMode,skipped=False,skip={},
                 rows=w.jobRows,paths=w.paths,identities=identities)
    def eligible(**changes):
        return recycle.complete_batch(SimpleNamespace(**(batch|changes)),w.outputs,w.proofs)
    need(eligible()==tickets,'ticket set bound to active receipts')
    for changes in ({'recycle':False},{'mode':'unpack'},{'skipped':True},{'skip':{1:'duplicate'}},
                    {'rows':(0,1)},{'identities':{}},{'paths':[xmp,*w.paths[1:]]}):
        need(not eligible(**changes),('unexpected offer',changes))
    last=tickets[-1]
    mismatches=[replace(last,original=last.original[:2]+(0,)+last.original[3:]),
                replace(last,published=last.published[:2]+(0,)+last.published[3:]),
                replace(last,proof=last.proof|{'source_sha256':'0'*64}),
                replace(last,proof=last.proof|{'archive_sha256':'0'*64})]
    with patch.object(recycle,'to_recycle_bin') as move:
        for bad in mismatches:
            job=recycle.RecycleJob((*tickets[:-1],bad))
            job.run()
            need(job.problem and not move.called,'last mismatch vetoes all moves')
        for name in ('local_file','check_sidecars'):
            with patch.object(recycle,name,side_effect=OSError('unavailable')):
                job=recycle.RecycleJob(tickets)
                job.run()
                need(job.problem and not move.called,name)
        with patch.object(recycle,'supported',return_value=False):
            job=recycle.RecycleJob(tickets)
            job.run()
            need(job.problem and not move.called,'no bin')
        move.side_effect=[None,ValueError('test failure')]
        job=recycle.RecycleJob(tickets)
        job.run()
        need(job.problem and job.moved==[0] and move.call_count==2,'stop on second Shell error')
    print('PASS missing receipt, changed RAW/archive, unsupported drive or bin, XMP failure, skip, stop, partial simulated move',flush=True)


def destination(path):
    with patch.object(studio.QFileDialog, 'getExistingDirectory', return_value=str(path)) as picker:
        click(q.primary if w.destinationError else q.picker)
        picker.assert_called_once()
    settled()
    need(not w.worker, 'choosing the folder must not start the job')


def drag(path):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path))])
    for cls in (QDragEnterEvent, QDropEvent):
        e = cls(QPointF(220,175), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
        app.sendEvent(w, e)
        need(e.isAccepted(), 'drop')
        if cls==QDragEnterEvent:
            shot('drag')
    settled()


sys.excepthook = failure
p = argparse.ArgumentParser()
p.add_argument('--bin', type=Path, required=True)
p.add_argument('--out', type=Path, required=True)
p.add_argument('--process', action='store_true')
p.add_argument('--review', action='store_true',help='Test optional recycle review; the OS move is replaced with a recorder')
p.add_argument('--native', action='store_true',help='Windows Qt client renders without visible windows or native menus')
p.add_argument('--fonts', choices=['system','windows','bundled'], default='system')
a = p.parse_args()
if a.review:
    need(a.process and recycle.supported(),'--review requires --process on Windows')
out = a.out.resolve()
need(out.is_relative_to(root/'runs'), 'Use a new folder in runs/')
out.mkdir(exist_ok=False, parents=True)
app = QApplication([])
# The offscreen plugin does not discover installed Windows families by itself.
if not native and a.fonts!='bundled':
    for font in ('msyh.ttc','msyhbd.ttc','segoeui.ttf','segoeuib.ttf','seguisb.ttf'):
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+font)
if not native and a.fonts=='system':
    for weight in ('Regular','Medium','Semibold'):
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/PingFangSC-'+weight+'.otf')
studio.EXE,studio.ISA = studio.engine(a.bin.resolve())
need(studio.ISA!='reference', 'packaged core')
w = studio.Studio()
q = w.quick
if native:
    need(app.platformName()=='windows' and a.fonts=='system','native Windows plugin')
    w.setAttribute(Qt.WA_DontShowOnScreen)
w.show()
print('Qt platform',app.platformName(), 'DPR',w.devicePixelRatioF(),flush=True)
shot('welcome')
need(not w.dropIcon.pixmap().isNull() and not w.windowIcon().isNull() and w.width()==624 and w.height()==416, 'compact startup')
need(not w.side.isVisible() and w.include.isChecked(), 'no settings sidebar on launch')
need(studio.ensure_type()>=0 and QFontInfo(w.dropHint.font()).family()=='Rawfold Sans', 'offline UI fonts')
check_type(False)
menu(w.info, '放大概览文字')
need(w.reading and w.dropHint.font().pixelSize()==17 and w.width()>=656, 'reading size')
shot('large-start')
check_type(True)
menu(w.info, '放大概览文字')
need(not w.reading and w.size().toTuple()==(624,416) and w.dropHint.font().pixelSize()==15, 'size toggle reversible')
for mode in ('unpack','verify','pack'):
    click(w.nav[mode])
    shot('empty-'+mode)
    need(w.tabs.current is w.nav[mode] and w.tabs.slot==w.nav[mode].geometry(),
         ('task underline tracks current label',mode))
    need(not w.dropIcon.pixmap().isNull(),mode)
click(w.trial)
settled()
need(not w.worker and not w.destChosen and w.action.currentData()=='verify', 'safe example')
need(not w.nav['pack'].property('keyFocus') and w.nav['verify'].isChecked(), 'no stale task highlight')
shot('read-only')
if not native:  # a hidden window cannot receive native focus
    QTest.keyClick(w, Qt.Key_Tab)
    need(w.focusWidget().property('keyFocus'), 'keyboard focus is visible')
w.start_over()
if not native:
    w.include.setFocus(Qt.TabFocusReason)
    QTest.keyClick(w.include, Qt.Key_Space)
    need(not w.include.isChecked(),'Space toggles focused checkbox')
    QTest.keyClick(w.include, Qt.Key_Space)
    with patch.object(studio.QFileDialog,'getExistingDirectory',return_value='') as picker:
        w.folderPick.setFocus(Qt.TabFocusReason)
        QTest.keyClick(w.folderPick, Qt.Key_Space)
        QTest.keyClick(w.folderPick, Qt.Key_Return)
        need(picker.call_count==2,'Space and Enter activate focused button')
folder = out/'DCIM'/'100NIKON'
folder.mkdir(parents=True)
lookup = {r['name']:r for r in load('benchmarks/08/inputs.csv')}
for i, n in enumerate((898, 1976, 2251), 1):
    f = root/'samples'/'brands08'/f'RPU{n}.NEF'
    need(checksum(f)==lookup[f.name]['sha256'], f)
    shutil.copyfile(f, folder/f'DSC_{i:04}.NEF')
xmp = folder/'DSC_0001.xmp'
xmp.write_bytes(b'<?xpacket begin="test"?>\r\n')
drag(folder)
need(w.batchReady==3 and w.batchXmp==1 and not w.conflicts and not w.destChosen, 'intake')
need(q.destMenu.isVisible() and q.place.isVisible() and q.picker.isVisible()
     and not q.primary.isEnabled() and not q.folder.isVisible(), 'single destination prompt before any writes')
initial = [b.mapTo(w, b.rect().topLeft()) for b in (q.level, q.place, q.primary)]
shot('added')
menu(w.info,'放大概览文字')
shot('large-added')
need(q.hint.font().pixelSize()==16 and not q.primary.isEnabled(),'reading size keeps destination consent')
menu(w.info,'放大概览文字')
destination('')
need(not w.destChosen and not w.outputs, 'cancel')
# An old file beside the source must not imply the card is the destination.
existing = folder/'DSC_0001.NEF.RAWARC.JPG'
existing.write_bytes(b'keep this file')
menu(q.destMenu, '保存在每张原文件旁')
need(w.destChosen and w.folder is None and w.batchReady==2 and w.batchSkipped==1, 'adjacent conflict')
need('共 3 张' in q.meta.original and '重名' in q.files.text() and '其余 2 张' in q.primary.text(),'preserve input count with skips')
need('DSC_0001.NEF' in q.notice.original, 'first conflicting source named')
shot('conflict')
click(q.files)
need(w.table.currentRow()==0 and len(w.selection())==3, 'show conflict without filtering')
click(w.returnBatch)
settled()
menu(q.folder, '取消保存位置')
need(not w.destChosen and not w.conflicts and not w.go.isEnabled(), 'revoked')
click(q.presets['pack-balanced'])
settled()
need(w.action.currentData()=='pack-balanced' and q.presets['pack-balanced'].isChecked(), 'Standard')
click(q.presets['pack-refine'])
settled()
need(w.action.currentData()=='pack-refine' and q.presets['pack-refine'].isChecked(), 'High')
target = out/'Archive'
target.mkdir()
destination(target)
need(w.destChosen and not q.destMenu.isVisible() and q.folder.isVisible() and not q.picker.isVisible(), 'chosen')
need(initial==[b.mapTo(w, b.rect().topLeft()) for b in (q.level,q.place,q.primary)],'stable controls')
need('Archive' in q.folder.name.text() and str(target) in q.folder.toolTip(),'readable target and exact path')
need(q.primary.isEnabled() and '3 张' in q.primary.text(), 'go')
shot('ready')
menu(w.info, '放大概览文字')
need(w.destChosen and w.folder==target and w.selection()==(0,1,2), 'reading preserves scope')
shot('large')
menu(w.info, '放大概览文字')
need(w.size().toTuple()==(624,416), 'returns from large')
private=PureWindowsPath('E:/2026/東京 & 旅拍/照片备份/很长的目录名','a'*115,'交付 & 归档')
q.folder.describe(private)
need(q.folder.name.text().endswith('交付 & 归档') and q.folder.name.text().startswith('E:'), 'elide path components only')
q.folder_caption()
w.resize(552,388)
shot('small')
need('1 份 XMP' in q.meta.text() and w.pretty_size(w.batchBytes) in q.meta.text(), 'size and sidecar count in narrow view')
w.resize(624,416)
QTest.keyClick(w, Qt.Key_Delete)
QTest.keyClick(w, Qt.Key_X)
need(w.selection()==(0,1,2), 'invisible row commands cannot affect a batch')
if native:
    w.find_in_queue()
    need(w.table.isVisible(),'find discloses list in hidden Windows client')
else:
    QTest.keyClick(w, Qt.Key_F, Qt.ControlModifier)
    need(w.table.isVisible() and w.query.hasFocus(), 'find discloses list')
w.query.setText('0002')
click(w.returnBatch)
settled()
need(w.size().toTuple()==(624,416) and not w.workspace.isVisible(), 'return geometry')
need(w.selection()==(1,) and q.thumb.rows==(1,) and '筛选' in q.notice.original, 'scope')
shot('filtered')
click(w.nav['verify']);settled()
need(not w.paths and not w.destChosen, 'independent queue and destination')
click(w.nav['pack']);settled()
need(w.selection()==(1,) and w.query.text()=='0002' and w.folder==target and w.destChosen,
     'restore filter and its own destination after switching tabs')
if not native:
    with patch.object(studio.QDialog,'exec',return_value=0) as dialog:
        q.files.setFocus(Qt.TabFocusReason)
        QTest.keyClick(q.files,Qt.Key_Space);settled()
        need(w.expanded and not dialog.called,'Space on Details never zooms')
        click(w.single);settled()
        w.image.setFocus(Qt.OtherFocusReason)
        QTest.keyClick(w.image,Qt.Key_Space)
        need(dialog.call_count==1,'Space on the photo still zooms')
        click(w.returnBatch);settled()
click(q.files)
w.query.setText('never-a-match')
click(w.returnBatch)
settled()
click(q.primary)
need(not w.worker and not list(target.iterdir()) and w.noMatches.isVisible(), 'zero matches')
click(w.unfilter)
click(w.returnBatch)
settled()
need(w.selection()==(0,1,2), 'reset')
with patch('shutil.disk_usage', return_value=type('FakeDisk',(),dict(free=1))()):
    click(q.primary)
    need(not w.worker and '空间不足' in q.notice.original and not list(target.iterdir()), 'space changed')
    shot('no-space')
destination(target)
print('PASS embedded typography, standard / larger type, stable rows, folder label and button geometry',flush=True)
print('PASS compact intake, cancel, explicit adjacent opt-in and revocation, no default writes, no hidden selection, scoped return, zero hits, capacity recheck', flush=True)
if a.process:
    sources = list(w.paths)
    need(not w.askRecycle and not w.recyclePlan, 'recycling must be off by default')
    if a.review:
        menu(q.policy, '整批验证后再确认移至回收站')
        w.toggle_mark(0);settled()
        need(not w.askRecycle and not q.policy.isVisible() and '保留原片' in q.assurance.text(),
             'partial selection revokes the opt-in immediately')
        w.toggle_mark(0);settled()
        need(not w.askRecycle and q.policy.isVisible(), 'return to full scope does not revive consent')
        menu(q.policy, '整批验证后再确认移至回收站')
        need(w.askRecycle and not w.recyclePlan and not w.worker, 'one batch opt-in only')
        shot('opt-in')
    click(q.primary)
    need(w.worker and not q.add.isVisible() and not w.tabs.isEnabled(), 'locked running state')
    wait(lambda: 0 < len(w.outputs) < 3)
    shot('running')
    need(not w.recyclePlan and not q.policy.isVisible(), 'no recycle action while archiving')
    need('进度' in q.stage.original and '已验证' in q.location.original and '跳过 0' not in q.location.original, 'clear progress scope')
    wait(lambda: w.worker is None)
    need(len(w.proofs)==3 and len(w.outputs)==3 and w.lastReport['xmp_checked']==1, 'published and matched')
    need(q.amount.text()==w.savings.text() and not q.meter.isVisible() and '验证' in q.title.original, 'receipt')
    shot('verified')
    if a.review:
        need(len(w.recyclePlan)==3 and not w.askRecycle and q.policy.isVisible(), 'complete review only')
        need(all(f.is_file() for f in [*sources,xmp]), 'no automatic move')
        tickets = w.recyclePlan
        check_recycle_guards(tickets)
        with patch.object(recycle,'to_recycle_bin') as move:
            # Use a real modal; neither Cancel nor the default key may move files.
            for key in (Qt.Key_Escape,Qt.Key_Return):
                d=studio_batch.RecycleDialog(w,tickets)
                d.setAttribute(Qt.WA_DontShowOnScreen)
                QTimer.singleShot(70,lambda:QTest.keyClick(d,key))
                d.exec()
                need(not d.job and not move.called,'safe default')
                d.deleteLater()
            def confirm():
                d = next(x for x in app.topLevelWidgets() if isinstance(x,studio_batch.RecycleDialog) and x.isVisible())
                need(d.keep.isDefault() and d.confirm.isEnabled() and not move.called,'requires positive click')
                need(d.files.count()==3 and all(d.files.item(i).text().startswith(f.name) for i,f in enumerate(sources)), 'confirm file names readable')
                need(d.grab().save(str(out/'confirm.png')), 'confirmation capture')
                click(d.confirm)
            QTimer.singleShot(120,confirm)
            click(q.policy)
            need([call.args[0].source for call in move.call_args_list]==sources,('RAW only',w.batchMessage))
        need(not w.recyclePlan and w.lastReport['recycle']['moved']==3,'one-shot recorder')
        need(all(f.is_file() for f in [*sources,xmp]), 'recorder never touches inputs')
        print('PASS opt-in, no automatic move, Esc/Return keep, confirm rechecks RAW/archive/XMP; simulated Shell move for 3 RAW only',flush=True)
    else:
        need(not q.policy.isVisible() and not w.recyclePlan, 'default completion has no recycle action')
    archives = list(w.outputs.values())
    click(w.nav['verify'])
    settled()
    need(not q.policy.isVisible() and not w.recyclePlan, 'never recycle on verify')
    need(w.paths==archives and w.action.currentData()=='verify', 'verify outputs')
    click(q.primary)
    wait(lambda: w.worker is None)
    need(len(w.outputs)==3 and q.primary.text().startswith('还原'), 'verified restore affordance')
    click(q.primary)
    settled()
    need(not w.worker and w.action.currentData()=='unpack', 'restore not automatic')
    need(not w.destChosen and not q.primary.isEnabled(),'restore requires its own destination')
    restore = out/'Restore'
    restore.mkdir()
    destination(restore)
    click(q.primary)
    wait(lambda: w.worker is None)
    need(len(w.outputs)==3, 'restored file count')
    for i, src in enumerate(sources):
        f = w.outputs[i]
        need(f.is_relative_to(restore) and f.read_bytes()==src.read_bytes() and checksum(src)==checksum(f), f)
        need(studio.file_times(src)==studio.file_times(f), f)
    side = list(restore.rglob('*.xmp'))
    need(len(side)==1 and side[0].read_bytes()==xmp.read_bytes() and studio.file_times(side[0])==studio.file_times(xmp), 'sidecar')
    need('1 份 XMP' in q.stage.original, 'sidecar total preserved in the receipt')
    shot('restored')
    click(q.next)
    need(not w.paths and not w.destChosen and w.welcome.isVisible(), 'next batch')
    w.add(sources[:2])
    settled()
    partial = out/'Partial'
    partial.mkdir()
    sentinel = partial/archives[1].name
    sentinel.write_bytes(b'keep')
    destination(partial)
    need(w.batchSkipped==1 and w.batchReady==1, 'one conflict')
    need(not w.askRecycle and not w.recyclePlan,'preference not remembered')
    click(q.primary)
    wait(lambda: w.worker is None)
    need(not q.meter.isVisible() and q.amount.text()=='1 / 2' and '跳过 1 项' in q.meta.text(), 'partial not 100%')
    need(not w.recyclePlan and not q.policy.isVisible(), 'no recycling on partial receipt')
    shot('partial')
    need(q.primary.text()=='重试 1 张' and q.saved.isVisible() and q.saved.text()=='打开文件夹'
         and q.files.text()=='查看原因', 'retry, not Open Folder, owns the primary action')
    need('同名' in q.notice.original and '0002' in q.notice.original,'inline conflict explanation')
    w.resize(552,388)
    shot('partial-small')
    need(q.primary.isEnabled() and '同名' in q.notice.text(), 'compact error and retry')
    need(q.primary.mapTo(w,q.primary.rect().topLeft()).y()-q.saved.mapTo(w,q.saved.rect().bottomLeft()).y()>=6,
         'retry separated from the main action')
    need(q.location.text().startswith(w.pretty_size(w.matchedBytes)+' → '+w.pretty_size(w.packedBytes))
         and q.location.text().endswith(w.savings.text()) and q.location.text()==q.location.original,
         'never elide either measured size or the percentage')
    w.resize(624,416)
    click(q.files)
    need(w.table.currentRow()==1 and w.table.isVisible() and not w.hashBox.isVisible(), 'inspect failure')
    need(existing.read_bytes()==b'keep this file' and sentinel.read_bytes()==b'keep', 'no overwrite')
    click(w.returnBatch)
    settled()
    previous = w.outputs[0]
    kept = checksum(previous)
    click(q.primary)
    settled()
    need(not w.worker and not w.destChosen and w.selection()==(1,) and w.batchReady==1, 'retry scopes misses without writing')
    need('勾选' in q.notice.original and not q.primary.isEnabled(), 'retry cannot start automatically')
    shot('retry')
    new = out/'Retry'
    new.mkdir()
    destination(new)
    click(q.primary)
    wait(lambda: w.worker is None)
    need(len(w.outputs)==1 and w.outputs[1].is_relative_to(new) and w.proofs[1]['source_sha256']==checksum(sources[1]),'only the missed file')
    need(sentinel.read_bytes()==b'keep' and checksum(previous)==kept and len(list(new.rglob('*.JPG')))==1,'preserved earlier batch')
    print('PASS name collision shown before writing; retry only the missing file with new destination and explicit click')
    print('PASS compact 3 NEF + XMP, per-file proof, explicit verify and restore, original bytes/SHA-256/times, next batch, partial receipt and conflict navigation', flush=True)

    # Stop during a real encode. Untouched rows are not failed files, and
    # resuming must neither replace the first output nor start on its own.
    click(q.next)
    w.add(sources);settled()
    interrupted=out/'Interrupted'
    interrupted.mkdir()
    destination(interrupted)
    if a.review:
        menu(q.policy, '整批验证后再确认移至回收站')
    click(q.primary)
    wait(lambda: w.active==0 and w.phase=='encode')
    click(q.primary)
    wait(lambda: w.worker is None)
    need(w.jobStopped and w.jobUntouched=={1,2} and set(w.outputs)=={0}, 'only active file finished')
    need(q.primary.text()=='继续 2 张' and '未处理 2 项' in q.meta.text()
         and not w.recyclePlan and not q.policy.isVisible(), 'stopped batch is not a failure or a recycle offer')
    shot('stopped')
    first=w.outputs[0]
    before=(checksum(first),studio.file_times(first))
    click(q.primary);settled()
    need(w.selection()==(1,2) and not w.destChosen and not w.worker, 'resume prepares only untouched rows')
    destination(interrupted)
    need(w.batchReady==2 and not w.batchSkipped and not w.askRecycle,'same folder is safe to resume')
    click(q.primary)
    wait(lambda: w.worker is None)
    need(set(w.outputs)=={1,2} and (checksum(first),studio.file_times(first))==before,
         'resume preserved original result')
    need(all(w.proofs[i]['source_sha256']==checksum(sources[i]) for i in (1,2)), 'resumed proofs')
    shot('resumed')
    print('PASS stop after current file, keep first output and explicitly resume only two untouched files')
w.close()
print('PASS')
