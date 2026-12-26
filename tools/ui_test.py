"""Native Qt offscreen input, action and safety checks on the verified pair."""
import argparse, os, sys, tempfile, time
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from PySide6.QtCore import Qt,QTimer,QVariantAnimation
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog,QLabel
from lab import studio
from paired import checksum,load,need

p=argparse.ArgumentParser()
p.add_argument('--exe',type=Path,required=True)
p.add_argument('--shot',type=Path)
a=p.parse_args()
app=QApplication([])
for name in ('msyh','msyhbd'):
    font=Path('C:/Windows/Fonts')/(name+'.ttc')
    if font.is_file():QFontDatabase.addApplicationFont(str(font))
studio.EXE=a.exe.resolve()
m={row['name']:row['sha256'] for row in load('results/base/sources.csv')}
files=[root/'samples'/name for name in ('RPU771.CR2','RS.CR2')]
for src in files:need(checksum(src)==m[src.name],src)
w=studio.Studio()
w.show()
def click(b):
    need(b.isVisible() and b.isEnabled(),b)
    QTest.mouseClick(b,Qt.LeftButton)
def expand():
    click(w.quick.files);w.resize(1336,850);QTest.qWait(180)
def wait(condition):
    start=time.monotonic()
    while not condition():
        app.processEvents()
        time.sleep(.02)
        need(time.monotonic()-start<120,'timeout')
def finish():
    wait(lambda:w.worker is None)
    QTest.qWait(320)
    print(w.action.currentData(),w.counter.text(),w.status.text(),flush=True)
def run(mode,n):
    w.action.setCurrentIndex(w.action.findData(mode))
    need(w.action.currentData()==mode,mode)
    wait(lambda:not w.waitingCheck)
    click(w.go)
    need(not w.clearbtn.isEnabled() and not w.action.isEnabled(),'busy controls')
    finish()
    need(w.processed==len(w.paths),'queue incomplete')
    # The bar is the share of successful results, not the number visited.
    need(len(w.outputs)==n and w.progress.value()==round(1000*n/len(w.paths)),
         [w.table.item(i,2).text() for i in range(len(w.paths))])
    return list(w.outputs.values())
with tempfile.TemporaryDirectory(prefix='相片 资料 ',dir=root/'runs') as folder:
    dest=Path(folder)
    w.set_dest(dest)
    w.add([*files,*files])
    expand()
    QTest.qWait(520)
    need(w.table.rowCount()==2 and all(not w.table.item(i,0).icon().isNull() for i in range(2)),'thumbnails')
    click(w.single);click(w.details);QTest.qWait(280)
    need(w.zoom.isVisible() and '5760 × 3840' in w.previewStatus.text(),'raw preview')
    zoom=[]
    def check_zoom():
        dialog=app.activeModalWidget()
        if isinstance(dialog,QDialog):
            zoom.append(dialog.findChild(QLabel).pixmap().size().toTuple())
            dialog.accept()
    QTimer.singleShot(140,check_zoom)
    click(w.zoom)
    need(zoom==[(5760,3840)],zoom)
    print('two thumbnails, duplicate filtering, original 100% zoom PASS')
    archives=run('pack-refine',2)
    click(w.single);QTest.qWait(280)
    need(w.savings.isVisible() and w.savings.text()=='20.15%' and '逐字节匹配' in w.previewStatus.text(),'queue totals')
    if a.shot:
        need(not a.shot.exists() and w.grab().save(str(a.shot)),'screenshot')
    hashes=[checksum(x) for x in archives]
    need(len(w.proofs)==2 and not w.config.isVisible(),'proof replaces configuration')
    w.add(files)
    need(w.useOutputs.isVisible() and not w.go.isVisible(),'do not reset completed results')
    click(w.resume)
    need(w.go.isVisible() and not w.results.isVisible(),'allow explicit retry')
    wait(lambda:not w.waitingCheck);click(w.go)
    need(not w.worker and not w.outputs and len(w.conflicts)==2 and w.issues.isChecked(),'preflight blocked both')
    need(hashes==[checksum(x) for x in archives] and '同名' in w.table.item(1,2).text(),'overwrite')
    need(not w.proofs and not w.hashBox.isVisible() and not w.showProof.isVisible(),'no stale success')
    w.reset_filter();w.clear()
    w.open_selection(['--verify',str(files[0]),*map(str,archives)])
    expand()
    need(w.action.currentData()=='verify' and w.paths==archives and w.worker is None,'plugin action')
    click(w.go)
    wait(lambda:'处理中' in w.table.item(0,2).text())
    click(w.go)
    finish()
    need(len(w.outputs)==1 and w.table.item(1,2).text()=='未处理','stop')
    click(w.finishAction);wait(lambda:not w.waitingCheck)
    need(w.action.currentData()=='unpack' and w.selection()==(0,) and not w.worker,'only verified rows carried into restore')
    w.clear()
    w.open_selection(['--unpack',*map(str,archives)])
    expand()
    need(w.action.currentData()=='unpack' and not w.worker,'restore preselection')
    restored=run('unpack',2)
    for src,out in zip(files,restored):
        need(out.read_bytes()==src.read_bytes() and checksum(out)==m[src.name],'restore')
    os.environ['CR2C_REDUCE_MOTION']='1'
    exported=run('preview',2)
    need(all(arc.read_bytes().startswith(j.read_bytes()) for arc,j in zip(archives,exported)),'preview export')
    click(w.gridbtn);w.clear()
    need(w.gridbtn.tap.state()!=QVariantAnimation.Running,'motion disabled')
    stripped=dest/'普通预览.CR2C.JPG'
    stripped.write_bytes(exported[0].read_bytes())
    w.add([stripped])
    expand()
    need(w.stack.currentIndex()==2,'single-file default remains queue')
    click(w.single);wait(lambda:w.zoom.isVisible() and '仅预览' in w.previewStatus.text())
    need(w.zoom.isVisible() and '仅预览' in w.previewStatus.text(),'JPEG only')
    run('unpack',0)
    need(not (dest/'普通预览.restored.CR2').exists(),'missing footer')
    need(hashes==[checksum(x) for x in archives],'archive modified')
    w.clear()
    bad=dest/'截断.CR2';bad.write_bytes(files[0].read_bytes()[:128])
    batch=dest/'混合';batch.mkdir();w.set_dest(batch)
    w.add([bad,files[0]])
    expand()
    mixed=run('pack-refine',1)
    need(w.proofs.keys()=={1} and w.locate.isVisible() and w.lastReport['matched']==1,'mixed verdict')
    need(not w.lastReport['files'][0]['verified'] and w.lastReport['files'][0]['proof'] is None,'bad receipt')
    need(not (batch/'截断.CR2C.JPG').exists() and len(list(batch.iterdir()))==1,'stage leak')
    click(w.issues)
    need(w.table.currentRow()==0 and w.stack.currentIndex()==2 and not w.hashBox.isVisible(),'failure jump')
    click(w.issues);click(w.single);click(w.details);w.select(1)
    need(w.hashBox.isVisible() and w.proofs[1]['archive_sha256']==checksum(mixed[0]),'real proof')
    w.clear()
    stop=dest/'停止';stop.mkdir();w.set_dest(stop)
    w.add(files)
    expand()
    wait(lambda:not w.waitingCheck);click(w.go);wait(lambda:w.phase=='restore');click(w.go);finish()
    need(w.proofs.keys()=={0} and w.outputs.keys()=={0} and w.lastReport['matched']==1,'stop after verified item')
    skipped=w.lastReport['files'][1]
    need(skipped['result']=='未处理' and not skipped['verified'] and not skipped['proof'],'stopped item')
    need(len(list(stop.iterdir()))==1 and w.heading.text()=='已停止','stop result')
    print('mixed good/bad, skip unverified file, stop during independent restore, no stale proof PASS')
    print('no overwrite, gallery selection, stop, restore, preview-only refusal and reduced motion PASS')
w.close()
print('PASS')
