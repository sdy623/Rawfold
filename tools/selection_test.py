"""Native input-scope regression. Named public fixtures only; never write next to originals."""
import argparse,os,sys,shutil,time,traceback
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
os.environ['QT_QPA_PLATFORM']='offscreen'
from paired import root,need,checksum,load
sys.path.insert(0,str(root))
from lab import studio
from PySide6.QtCore import QTimer,QEventLoop,QPoint,Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

def fail(t,v,tb):
    traceback.print_exception(t,v,tb);os._exit(2)
sys.excepthook=fail
p=argparse.ArgumentParser()
p.add_argument('--out',type=Path,required=True)
p.add_argument('--bin',type=Path)
p.add_argument('--process',action='store_true')
a=p.parse_args()
dest=a.out.resolve()
need(dest.is_relative_to(root/'runs'),'Use new directory under runs/')
dest.mkdir(exist_ok=False,parents=True)
app=QApplication([])
for name in ('msyh.ttc','msyhbd.ttc','segoeui.ttf','segoeuib.ttf','seguisb.ttf'):
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+name)
if a.bin:studio.EXE,studio.ISA=studio.engine(a.bin.resolve())
def wait(condition,sec=40):
    end=time.monotonic()+sec
    if condition():return
    loop=QEventLoop()
    timer=QTimer()
    def poll():
        if condition() or time.monotonic()>end:loop.quit()
    timer.timeout.connect(poll);timer.start(20);loop.exec();timer.stop()
    need(condition(),'timeout')
def click(b):
    need(b.isVisible() and b.isEnabled(),b)
    QTest.mouseClick(b,Qt.LeftButton)
def shot(tag):
    QTest.qWait(245)
    need(w.grab().save(str(dest/(tag+'.png'))),tag)
def tile(i,shift=False):
    index=w.grid.model().index(i,0)
    r=w.grid.visualRect(index)
    QTest.mouseClick(w.grid.viewport(),Qt.LeftButton,Qt.ShiftModifier if shift else Qt.NoModifier,r.topLeft()+QPoint(24,24))
def import_done():
    wait(lambda:not w.scan and not w.waitingCheck and not w.thumbs.isActive())
def card(i):
    QTest.mouseClick(w.sources.viewport(),Qt.LeftButton,pos=w.sources.visualItemRect(w.sources.item(i)).center())

w=studio.Studio();w.show()
shot('welcome')
w.resize(552,388);shot('compact-welcome');w.resize(624,416);QTest.qWait(180)
need(not w.go.isEnabled() and not w.workspace.isVisible() and w.folderPick.isVisible(),'empty drop surface')
names=[851,1312,1541,4144,898,2512,5418,2251,1976,2414,2029,750]
manifest={int(x['id']):x for x in load('benchmarks/08/inputs.csv')}
def original(n):
    rec=manifest[n]
    path=root/'samples/brands08'/rec['name']
    need(checksum(path)==rec['sha256'],path)
    return path
photos=[original(n) for n in names]
w.add(photos);import_done()
need(w.selection()==tuple(range(12)) and not w.go.isEnabled(),'cannot silently write to source')
shot('summary');click(w.quick.files);w.resize(1416,872);QTest.qWait(220)
need(w.stack.currentIndex()==2 and w.totals.isVisible() and w.stats[0][1].text()=='12','file queue by default')
need(set(w.cards)=={'pack-balanced','pack-refine'},'two compression levels')
shot('originals')
click(w.gridbtn);shot('optional-grid')
QTest.keyClick(w,Qt.Key_A,Qt.ControlModifier|Qt.ShiftModifier);need(not w.selection(),'deselect shortcut')
QTest.keyClick(w,Qt.Key_A,Qt.ControlModifier);need(len(w.selection())==12,'select shortcut')
safe=dest/'Archive';safe.mkdir();w.set_dest(safe);import_done()
need(w.go.isEnabled() and '可用' in w.diskLine.text(),'selected volume')
shot('ready')
tile(0)
need(w.selection()==tuple(range(1,12)),('tile check',w.selection()))
tile(2,True)
need(w.selection()==tuple(range(3,12)),('range check',w.selection()))
click(w.markedOnly)
need(w.filteredRows==list(range(3,12)),'only picked photos')
click(w.markedOnly);click(w.markAll)
need(len(w.selection())==12,'mark all')
click(w.markAll)
need(not w.selection() and not w.go.isEnabled(),'uncheck all')
click(w.markAll);w.select(3);QTest.keyClick(w,Qt.Key_X)
need(3 not in w.selection(),'X toggles current photo')
w.switch_view(2)
r=w.table.visualItemRect(w.table.item(3,0))
QTest.mouseClick(w.table.viewport(),Qt.LeftButton,pos=QPoint(r.left()+24,r.center().y()))
need(3 in w.selection(),'list and grid share checks')
w.query.setText('no-such-file')
need(not w.go.isEnabled() and not w.selection() and w.noMatches.isVisible(),'zero matches')
w.start()
need(not w.worker and not list(safe.iterdir()),'zero matches must never act on the whole queue')
need(not w.pickbar.isVisible() and not w.destSample.isVisible() and '无结果' in w.summary.original,'zero-match guidance')
shot('none');click(w.unfilter)
w.query.setFocus();QTest.keyClicks(w.query,'x')
need(w.query.text()=='x' and not w.unchecked,'shortcuts must not steal text input')
w.query.clear();w.switch_view(3)
click(w.samePlace);import_done()
need(w.folder is None and w.destChosen and w.samePlace.isChecked(),'explicit original location')
click(w.samePlace);import_done()
need(not w.go.isEnabled() and not w.destChosen,'revoke source destination')
with patch('shutil.disk_usage',return_value=SimpleNamespace(free=1)):
    w.set_dest(safe);import_done()
    need(not w.go.isEnabled() and '空间不足' in w.status.text(),'simulated 1-byte destination')
    shot('low-space')
w.set_dest(safe);import_done()
with patch('shutil.disk_usage',return_value=SimpleNamespace(free=1)):
    w.start()
    need(not w.worker and not w.go.isEnabled() and not list(safe.iterdir()),'space dropped before click')
print('PASS: checkboxes, Shift, X, list, visible selection, zero hits, explicit destination and simulated space loss',flush=True)

w.clear()
w.add(photos[:9]);import_done();w.set_dest(safe);import_done()
w.query.setText('1976')
one=w.paths.index(photos[8])
need(w.selection()==(one,), 'one search hit before append')
w.add([photos[9]]);import_done()
need(w.selection()==(one,) and photos[9] in w.unchecked,'append cannot broaden a scoped job')
click(w.nav['verify']);import_done();click(w.nav['pack']);import_done()
need(w.selection()==(one,) and w.query.text()=='1976' and photos[9] in w.unchecked
     and w.destChosen and w.folder==safe,'pending selection and target survive queue changes')
w.query.setText('no-such-file')
click(w.nav['verify']);import_done();click(w.nav['pack']);import_done()
need(not w.selection() and not w.go.isEnabled() and w.quick.primary.text()=='查看文件明细',
     'switch cannot turn zero hits into a full job')
click(w.quick.primary)
need(w.noMatches.isVisible() and not w.worker and not list(safe.iterdir()),'zero-hit action opens details only')
print('PASS: filtered append, pending target, checked state and zero matches across tabs',flush=True)

w.clear()
cr3=root/'samples/multi07/RPU4660.CR3'
need(checksum(cr3)==next(r['sha256'] for r in load('benchmarks/07/cameras.csv') if r['name']==cr3.name),cr3)
w.add([cr3]);import_done()
need(w.quick.segment.isVisible() and '无损压缩' in w.quick.levelTitle.text(),'Build 18+ CR3 presets')
shot('compact-cr3');click(w.quick.files);w.resize(1416,872);QTest.qWait(180)
need(w.stack.currentIndex()==2 and w.choices.isVisible() and 'CR3' in w.batchHint.text(),'dedicated CR3 preview guidance')
shot('cr3')
w.clear()
cards=[dest/c/'DCIM' for c in ('Card A','Card B')]
for i,src in enumerate(photos[:8]):
    d=cards[i//4];d.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(src,d/src.name)
(cards[1]/'RPU2512.xmp').write_bytes(b'<?xpacket test?>')
w.set_dest(safe);w.add(cards);import_done()
click(w.quick.files);w.resize(1416,872);QTest.qWait(180)
need(len(w.paths)==8 and len(w.xmpCounts)==1,'DCIM fixtures')
shot('sheet');click(w.gridbtn)
card(2);wait(lambda:len(w.filteredRows)==4)
need(w.selection()==(4,5,6,7) and '4 张' in w.go.text(),'card B only')
click(w.returnBatch);click(w.nav['verify']);import_done();click(w.nav['pack']);import_done()
need(w.selection()==(4,5,6,7) and w.scopeKey==w.sourceData[2], 'preserve card filter across tabs')
click(w.quick.files);w.resize(1416,872);QTest.qWait(180);click(w.gridbtn)
w.query.setText('NEF')
need(len(w.selection())>=2,'filter intersects source')
i=next(i for i in w.selection() if w.paths[i].name=='RPU2512.NEF')
for j in w.selection():
    if i!=j:tile(j)
need(w.selection()==(i,) and '1 张' in w.go.text(),'single checked item within filter')
w.select(next(j for j in w.filteredRows if j!=i))
need('RPU2512.NEF.RAWARC.JPG' in w.destSample.original and w.destSample.isVisible(),'output follows checks, not the preview cursor')
w.switch_view(2);shot('target')
need(all(w.table.item(j,2).text()=='本次不处理' for j in w.filteredRows if j!=i),'excluded files are not shown as pending')
need(w.stats[0][1].text()=='1' and w.stats[2][1].text()=='1','scoped input and sidecar counts')
if a.process:
    click(w.go);need(w.worker and w.worker.rows==(i,),'frozen selection')
    need(not w.query.isEnabled() and not w.sources.isEnabled(),'locked controls')
    wait(lambda:w.worker is None,180)
    need(set(w.outputs)=={i} and w.processed==1 and not w.problems,'only selected file processed')
    need(w.lastReport['matched']==1 and len(w.lastReport['files'])==1 and w.lastReport['xmp_checked']==1,'scoped receipt')
    need(list(safe.rglob('*.JPG'))==[w.outputs[i]] and w.outputs[i].parent.name=='DCIM (2)','only card B written')
    need(w.proofs[i]['source_sha256']==checksum(w.paths[i]),'correct source row')
    need(w.stack.currentIndex()==2 and w.table.currentRow()==i and w.stats[0][1].text()=='1 / 1','verified queue, not photo viewer')
    need(w.stats[2][1].text()==w.pretty_size(w.outputs[i].stat().st_size) and w.table.item(i,4).text().endswith('MB'),'verified size in queue')
    need(w.destinationReceipt.isVisible() and w.receiptName.original==w.outputs[i].name and
         w.receiptFolder.original==str(w.outputs[i].parent),'archive location in receipt')
    need(w.stats[1][1].text()==w.pretty_size(w.bytes[w.paths[i]]+w.proofs[i]['xmp_B']) and 'ARW' not in w.typesLine.original,'receipt uses actual run totals')
    shot('receipt')
    click(w.single);QTest.qWait(150)
    need(w.ordinal.text()=='01 / 01','optional preview limited to receipt scope')
    shot('detail')
    click(w.resume);import_done()
    need(len(w.paths)==8 and i in w.conflicts and w.jobRows is None,'return to queue, no overwrite')
    print('PASS: only one visible checked NEF + XMP published to second DCIM, isolated recovery and scoped receipt',flush=True)
w.close();app.processEvents()
print('PASS',flush=True)
