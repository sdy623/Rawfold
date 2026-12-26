"""Qt native intake and batch safety. The 1,024 entries measure UI scale, never compression."""
import os,sys,argparse,time,traceback,shutil
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
from paired import root,need,checksum,load
sys.path.insert(0,str(root))
from lab import studio
from lab.raw_record import sidecars
from PySide6.QtCore import QTimer,QEventLoop,QPointF,QUrl,QMimeData,Qt
from PySide6.QtGui import QFontDatabase,QDropEvent,QDragEnterEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
def fail(t,v,tb):
    traceback.print_exception(t,v,tb);os._exit(2)
sys.excepthook=fail
p=argparse.ArgumentParser()
p.add_argument('--out',required=True,type=Path)
p.add_argument('--bin',type=Path)
p.add_argument('--process',action='store_true')
a=p.parse_args()
dest=a.out.resolve()
need(dest.is_relative_to(root/'runs'),'Only use project runs')
dest.mkdir(exist_ok=False,parents=True)
app=QApplication([])
for n in ('msyh.ttc','msyhbd.ttc','segoeui.ttf','segoeuib.ttf','seguisb.ttf'):
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+n)
if a.bin:studio.EXE,studio.ISA=studio.engine(a.bin.resolve())
w=studio.Studio();w.show()
need(w.fsEnabled,'metadata-aware engine required')
def wait(cond,sec=40):
    if cond():return
    end=time.monotonic()+sec
    loop=QEventLoop();timer=QTimer()
    def step():
        if cond() or time.monotonic()>end:loop.quit()
    timer.timeout.connect(step);timer.start(15)
    loop.exec();timer.stop()
    need(cond(),'timeout')
def click(widget):
    need(widget.isVisible() and widget.isEnabled(),widget)
    QTest.mouseClick(widget,Qt.LeftButton)
def clear_queue():
    def choose():
        m=app.activePopupWidget()
        item=next(a for a in m.actions() if a.data()=='clear')
        QTest.mouseClick(m,Qt.LeftButton,pos=m.actionGeometry(item).center())
    QTimer.singleShot(25,choose)
    click(w.queueMenu)
def shot(tag):
    QTest.qWait(220)
    need(w.grab().save(str(dest/(tag+'.png'))),tag)
def drag(paths):
    urls=QMimeData();urls.setUrls([QUrl.fromLocalFile(str(f)) for f in paths])
    for cls in (QDragEnterEvent,QDropEvent):
        event=cls(QPointF(200,240),Qt.CopyAction,urls,Qt.LeftButton,Qt.NoModifier)
        app.sendEvent(w,event)
        need(event.isAccepted(),'drop')
def imported():
    wait(lambda:w.scan is None)
    wait(lambda:not w.thumbs.isActive())
def start(count):
    wait(lambda:not w.waitingCheck)
    click(w.go)
    need(w.worker is not None,'queue')
    wait(lambda:w.worker is None,240)
    need(len(w.outputs)==count,[w.table.item(i,2).text() for i in range(len(w.paths))])
    return dict(w.outputs)
shot('welcome')
need(w.folderPick.isVisible() and w.include.isChecked(),'primary folder')
# Hardlinks point only to a new fixture, never to a user original.
roll=dest/'Scale'/'DCIM'
roll.mkdir(parents=True)
f=dest/'fixture.CR2';shutil.copyfile(root/'samples/PB05.CR2',f)
second=dest/'fixture2.CR2';shutil.copyfile(root/'samples/PB08.CR2',second)
for i in range(1024):os.link(f if i%2 else second,roll/f'IMG_{i:04d}.CR2')
(roll/'notes.txt').write_text('not an input')
drag([roll]);need(w.scan is not None,'scanner')
w.cancel_scan();imported();need(not w.paths,'cancel discards discovery')
t=time.monotonic();drag([roll]);wait(lambda:w.scan is None)
print('Folder to queue',round(time.monotonic()-t,3),'s',flush=True)
shot('compact-thousand');click(w.quick.files);w.resize(1400,874);QTest.qWait(240)
imported()
need(w.stack.currentIndex()==2 and len(w.paths)==1024 and len(w.cache)<=96 and w.batchbar.isVisible(),'large list')
shot('thousand')
for n in range(50,1024,71):
    w.table.scrollToItem(w.table.item(n,0));imported()
need(len(w.cache)<=96 and not w.table.item(n,0).icon().isNull(),('scroll',len(w.cache),n))
w.table.scrollToTop();clear_queue();QTest.qWait(130)
need(not w.paths and not w.pending and not w.cache and w.table.rowCount()==0,'stale generation')
print('1024 synthetic hardlinks; cancel, bounded 96-thumbnail cache, scroll and clear PASS',flush=True)
roots=[dest/'Card A'/'DCIM',dest/'Card B'/'DCIM']
for path in roots:(path/'100_旅途').mkdir(parents=True)
sources=[root/'samples'/f for f in ('PB05.CR2','PB08.CR2')]+sorted((root/'samples/multi07').iterdir())
need(len(sources)==10,'mixed fixture')
for i,path in enumerate(sources):
    out=roots[i%2]/'100_旅途'/(('IMG_0001' if i<2 else f'IMG_{i:04d}')+path.suffix)
    shutil.copyfile(path,out)
(roots[0]/'100_旅途'/'IMG_0001.xmp').write_text('XMP 08 checksum')
w.include.setChecked(False);drag(roots);imported();need(not w.paths,'exclude nested')
w.include.setChecked(True);drag(roots+[roots[0]]);imported()
click(w.quick.files);w.resize(1400,874);QTest.qWait(200)
need(len(w.paths)==10 and len(set(w.rel[p] for p in w.paths))==2,'duplicate root handling')
src=list(w.paths)
wait(lambda:not w.waitingCheck)
need(w.stack.currentIndex()==2 and w.totals.isVisible() and sum(w.xmpCounts.values())==1 and w.side.isVisible() and w.sourceRail.isVisible(),'queue and XMP')
QTest.mouseClick(w.sources.viewport(),Qt.LeftButton,pos=w.sources.visualItemRect(w.sources.item(1)).center())
need(len(w.filteredRows)==5 and all(w.grid.isRowHidden(i)==(i>=5) for i in range(10)),'source scope')
need(len(w.selection())==5 and '筛选' in w.status.text() and not w.go.isEnabled(),'explicit source scope and destination')
need('Card A' in w.sources.item(1).text() and 'Card B' in w.sources.item(2).text(),'card labels')
shot('source')
QTest.keyClick(w,Qt.Key_Escape)
need(len(w.filteredRows)==10,'reset source')

occupied=dest/'冲突';occupied.mkdir()
sentinel=occupied/w.rel[src[0]]/studio.target_name(src[0],'pack')
sentinel.parent.mkdir(parents=True);sentinel.write_text('keep')
w.set_dest(occupied);wait(lambda:not w.waitingCheck)
need(0 in w.conflicts and sentinel.read_text()=='keep','preflight conflict')
QTest.keyClick(w,Qt.Key_F,Qt.ControlModifier)
need(w.query.hasFocus(),'keyboard search')
QTest.keyClicks(w.query,'IMG_0001')
need(sum(not w.table.isRowHidden(i) for i in range(10))==2,'find both cards')
QTest.keyClick(w.query,Qt.Key_Escape)
need(not w.query.text(),'escape clears search')
folder=dest/'归档';folder.mkdir();w.set_dest(folder)
wait(lambda:not w.waitingCheck and len(w.badPreview)==1)
need(not w.conflicts and sentinel.read_text()=='keep','target refresh')
print('search across two cards and asynchronous destination conflicts PASS',flush=True)
need(all(w.table.item(i,0).text()!=p.name for i,p in enumerate(src)),'relative paths')
need(len(w.sideInfo)==1,'preflight XMP snapshot')
linked=next(iter(w.sideInfo))
q=sidecars(linked)[1]
backup=q.with_suffix('.test-staged')
q.rename(backup)
try:
    try:studio.run_one(linked,'pack-balanced',folder,expected=w.sideInfo[linked])
    except ValueError as e:need('XMP' in str(e),'unexpected failure')
    else:raise AssertionError('silent loss after preflight')
finally:backup.rename(q)
need(not list(folder.iterdir()),'nothing published after loss of XMP')
print('Missing XMP between preflight and worker blocks publication PASS')
shot('batch')
w.resize(872,540);shot('batch-small')
need(w.rect().contains(w.go.mapTo(w,w.go.rect().bottomRight())),'compact action')
w.resize(1400,874);QTest.qWait(200)
click(w.gridbtn);shot('contact')
click(w.gridbtn);w.switch_view(2)
print('two DCIM roots, duplicate filenames, nested import, non-RAW exclusion, compact action PASS',flush=True)
if a.process:
    click(w.go);wait(lambda:w.processed>=1)
    need('将跳过' in w.table.item(next(iter(w.badPreview)),2).text(),'preflight result not lost')
    need('跳过 1' in w.liveStats.text(),'skip count')
    shot('processing');wait(lambda:w.worker is None,180)
    print('archive results',[w.table.item(i,2).text() for i in range(len(w.paths))],flush=True)
    need(len(w.outputs)==9 and w.lastReport['times_checked']==9 and w.issues.isVisible(),'mixed failures')
    need(w.progress.value()==900 and '未归档 1' in w.summary.text(),'no false 100%')
    archives=dict(w.outputs)
    need(len(set(archives.values()))==9,'distinct output paths')
    for i,arc in archives.items():
        need(arc.parent==folder/w.rel[src[i]] and w.proofs[i]['archive_sha256']==checksum(arc),'preserve structure')
    w.export_report(dest/'batch.json')
    need(w.lastReport['xmp_checked']==1 and w.locate.isVisible() and w.table.verticalHeader().logicalIndex(0) in w.problems,'verdict and XMP')
    shot('verdict');click(w.issues)
    shot('issues')
    need(sum(not w.table.isRowHidden(i) for i in range(10))==1 and not w.showProof.isVisible(),'issue filter')
    need('显示 1 / 共 10' in w.sourceSummary.text() and '全部 10' in w.clearbtn.text(),'clear scope')
    def cancel():
        box=app.activeModalWidget()
        need(box is not None,'clear confirmation')
        box.reject()
    QTimer.singleShot(120,cancel);clear_queue();need(len(w.paths)==10,'cancel clear')
    click(w.issues);w.select(0);shot('completed')
    w.resize(872,540);w.select(0);shot('completed-small')
    w.resize(1400,874)
    click(w.useOutputs)
    need(len(w.paths)==9 and w.action.currentData()=='verify','open successes only')
    start(9)
    click(w.nav['unpack']);restored=dest/'还原';restored.mkdir();w.set_dest(restored)
    copies=start(9)
    for (i,archive),b in zip(archives.items(),copies.values()):
        need(b.parent==restored/w.rel[archive] and b.suffix.lower()==src[i].suffix.lower() and
             studio.file_times(b)==studio.file_times(src[i]) and b.read_bytes()==src[i].read_bytes(),b)
    need(w.omitted.isVisible() and '1 张未归档' in w.omitted.text(),'keep warning through restore')
    for (i,archive),b in zip(archives.items(),copies.values()):
        for form,q in sidecars(src[i]).items():
            side=studio.side_path(b,form)
            need(side.read_bytes()==q.read_bytes() and studio.file_times(side)==studio.file_times(q),'XMP not restored')
    if w.details.isVisible() and not w.details.isChecked():click(w.details)
    need(w.stored.isVisible() and 'UTC' in w.storedTimes.text() and '已核验' in w.storedHeading.text(),'stored metadata')
    need(not w.go.isVisible() and w.finishAction.isVisible(),'no repeat restore')
    need('本张保存至' in w.delivered.original and str(w.outputs[w.table.currentRow()].parent) in w.delivered.original,'active output directory')
    shot('restored')
    need(len(list(folder.rglob('*.JPG')))==9,'no leaked output')
    print('XMP bytes, creation, modification, attributes checked; 9 native archive, verify, separate restore and times; 1 no-preview rejection; issue-only filter PASS')
print('PASS',flush=True);w.close()
