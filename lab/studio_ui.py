"""Local, native motion and bounded in-memory CR2 previews. No browser or catalog."""
if __package__:
    from .studio_i18n import tr
else:
    from studio_i18n import tr
import os,struct,subprocess,tempfile
from pathlib import Path
from functools import lru_cache
if __package__:
    from .raw_record import is_raw,read_record
    from .studio_heic import LIMIT,decode_heic
    from .studio_design import mark, capsule, AMBER
else:
    from raw_record import is_raw,read_record
    from studio_heic import LIMIT,decode_heic
    from studio_design import mark, capsule, AMBER
from PySide6.QtCore import (QBuffer,QIODevice,QRect,QVariantAnimation,QEasingCurve,Qt,
                            QRectF,QPropertyAnimation)
from PySide6.QtGui import (QImageReader,QColor,QPainter,QPen,QTransform,
                            QPixmap)
from PySide6.QtWidgets import QPushButton,QGraphicsOpacityEffect,QComboBox,QDialog

def motion_enabled():
    if os.environ.get('CR2C_REDUCE_MOTION')=='1': return False
    if os.name=='nt':
        import ctypes as c
        enabled=c.c_int()
        if c.windll.user32.SystemParametersInfoW(0x1042,0,c.byref(enabled),0):
            return bool(enabled.value)
    return True

# Non-visual action model; keep the original indices for existing callers.
Modes=QComboBox

class Button(QPushButton):
    def __init__(self,text):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self.tap=QVariantAnimation(self)
        self.tap.setDuration(135)
        self.tap.setEasingCurve(QEasingCurve.OutCubic)
        self.tap.setStartValue(0.0)
        self.tap.setEndValue(1.0)
        self.tap.valueChanged.connect(lambda _:self.update())
        self.tap.finished.connect(self.update)
    def focusInEvent(self,event):
        super().focusInEvent(event)
        # A mouse click, or focus reassigned by hiding the previous view,
        # must not look like an additional selected task.
        keyboard=(self.window().testAttribute(Qt.WA_KeyboardFocusChange) or
                  event.reason()==Qt.ShortcutFocusReason)
        if self.property('keyFocus')!=keyboard:
            self.setProperty('keyFocus',keyboard)
            self.style().unpolish(self);self.style().polish(self)
    def keyPressEvent(self,event):
        if (event.key() in (Qt.Key_Return,Qt.Key_Enter) and not event.modifiers()
                and not isinstance(self.window(),QDialog)):
            if not event.isAutoRepeat():self.click()
            event.accept()
            return
        super().keyPressEvent(event)
    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton and motion_enabled():
            self.tap.stop()
            self.tap.start()
        super().mousePressEvent(event)
    def paint_capsule(self,role):
        # QPushButton still owns shortcuts, focus, accessible name and clicks.
        # Paint icon and text as one centered unit without whitespace padding.
        w,h=self.width(),self.height()
        edge={'chooseTarget':'left','whereMenu':'right'}.get(role,'both')
        shape=capsule(w,h,edge)
        secondary=role=='secondary' or self.property('stop') or self.property('busy')
        if not self.isEnabled():
            bg,fg='#2f3137','#a4a7b1'
        elif role=='recycle':
            bg,fg=('#603832' if self.isDown() else '#533630' if self.underMouse() else '#422e2b'),'#ffb7a8'
        elif secondary or role=='path':
            base='#282a2f' if role=='path' else '#313338'
            bg,fg=('#46494f' if self.isDown() else '#3c3f46' if self.underMouse() else base),'#f3f3f5'
        else:
            bg,fg=('#ed973f' if self.isDown() else '#ffbe78' if self.underMouse() else AMBER),'#20160c'
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(shape,QColor(bg))
        if self.tap.state()==QVariantAnimation.Running:
            p.fillPath(shape,QColor(255,255,255,round((1-self.tap.currentValue())*28)))
        if edge=='right':
            p.fillRect(0,8,1,h-16,QColor(0,0,0,55))
        if self.hasFocus() and self.property('keyFocus'):
            p.setClipPath(shape)
            p.setPen(QPen(QColor('#ffe0b9' if secondary or role in ('path','recycle') else '#40260d'),2))
            p.save();p.translate(3,3)
            p.drawPath(capsule(w-6,h-6,edge))
            p.restore()
        label=self.text().strip()
        side=0 if self.icon().isNull() else self.iconSize().width()
        width=self.fontMetrics().horizontalAdvance(label)
        if label and width+side+8>w-14:
            side=0
        gap=8 if side and label else 0
        left=round((w-width-side-gap)/2)
        if side:
            self.icon().paint(p,QRect(left,(h-side)//2,side,side))
        if label:
            p.setPen(QColor(fg))
            # The batch CTA often sits on a half-pixel row at 150% DPI.
            # Keep the optical axis through the icon and the CJK cap centre.
            y=-1 if role=='mainAction' and side else 0
            p.drawText(QRect(left+side+gap-2,y,width+4,h),Qt.AlignCenter|Qt.TextSingleLine,label)
        p.end()

    def paintEvent(self,event):
        role=self.objectName()
        if role in ('primary','secondary','mainAction','go','chooseTarget','whereMenu','path','recycle'):
            self.paint_capsule(role)
            return
        super().paintEvent(event)
        if self.tap.state()!=QVariantAnimation.Running:return
        p=QPainter(self)
        # A short, quiet tint instead of a large ripple over small labels.
        p.setRenderHint(QPainter.Antialiasing)
        t=self.tap.currentValue()
        tint=QColor(255,255,255,round((1-t)*28))
        p.setBrush(tint);p.setPen(Qt.NoPen)
        r=min(16,self.height()/2)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),r,r)
        p.end()


def fade(label):
    opacity=QGraphicsOpacityEffect(label);opacity.setOpacity(1)
    label.setGraphicsEffect(opacity)
    a=QPropertyAnimation(opacity,b'opacity',label)
    a.setDuration(175);a.setStartValue(.45);a.setEndValue(1.)
    a.setEasingCurve(QEasingCurve.OutCubic)
    return a

@lru_cache(maxsize=1024)
def embedded(exe,path,mtime,size):
    r=subprocess.run([exe,'embedded',path],timeout=20,capture_output=True,
                     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if r.returncode:
        if b'No suitable embedded' in r.stderr:raise ValueError(tr('没有可用的机内预览'))
        raise ValueError(tr('当前文件预览不可读'))
    parts=r.stdout.split()
    offset,length,width,height=map(int,parts[:4])
    if not (0<length<=LIMIT and width>0 and height>0 and width*height<=64000000):raise ValueError()
    if parts[4:]==[b'HEIC'] and offset==0 and path.suffix.lower()=='.cr3':
        return offset,length
    if len(parts)!=4 or not 0<offset<offset+length<=size:raise ValueError()
    return offset,length

def _extract_heic(exe,file,n):
    # HEVC tiles in a CR3 do not form a stand-alone image byte range.
    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)/'camera.heic'
        r=subprocess.run([exe,'embedded-heic',file,out],timeout=20,capture_output=True,
                         creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if r.returncode or out.stat().st_size!=n:raise ValueError()
        with out.open('rb') as f:return f.read(n)

def preview(file,box,exe=None):
    image,dims=image_data(file,box,exe)
    return QPixmap.fromImage(image),dims

def image_data(file,box,exe=None):
    # Only read bounded camera previews. Never decode RAW in the GUI and
    # never save to the source's directory for a preview.
    rotation=1
    if file.suffix.lower()=='.cr2':
        with file.open('rb') as f:
            head=f.read(16)
            if head[:4]!=b'II*\0' or head[8:12]!=b'CR\x02\x00': raise ValueError()
            f.seek(struct.unpack_from('<I',head,4)[0])
            n=struct.unpack('<H',f.read(2))[0]
            if n>256:raise ValueError()
            tags={tag:v for tag,t,count,v in struct.iter_unpack('<HHII',f.read(n*12))
                  if t in (3,4) and count==1}
            offset,length=tags[273],tags[279]
            rotation=tags.get(274,1)
            if not 0<length<24*1024**2:raise ValueError()
            f.seek(offset)
            buffer=QBuffer();buffer.setData(f.read(length));buffer.open(QIODevice.ReadOnly)
        reader=QImageReader(buffer,b'jpeg')
    elif is_raw(file):
        st=file.stat()
        if not exe or st.st_size>96*1024**2:raise ValueError()
        try:
            at,n=embedded(exe,file,st.st_mtime_ns,st.st_size)
            if at==0:return decode_heic(_extract_heic(exe,file,n),box)
        except subprocess.TimeoutExpired:raise ValueError(tr('读取预览超时'))
        with file.open('rb') as f:
            f.seek(at)
            buffer=QBuffer();buffer.setData(f.read(n));buffer.open(QIODevice.ReadOnly)
        reader=QImageReader(buffer,b'jpeg');reader.setAutoTransform(True)
        if box is not None and reader.transformation().value & 4:box=box.transposed()
    elif file.suffix.lower()=='.heic':
        rec=read_record(file)
        if not rec or rec['kind']!=3 or not 0<rec['prefix_B']<=LIMIT:raise ValueError()
        with file.open('rb') as f:data=f.read(rec['prefix_B'])
        if len(data)!=rec['prefix_B']:raise ValueError()
        return decode_heic(data,box)
    else:
        reader=QImageReader(str(file),b'jpeg')
        reader.setAutoTransform(True)
        # Use the displayed aspect when fitting a portrait archive.
        if box is not None and reader.transformation().value & 4:
            box=box.transposed()
    size=reader.size()
    if not size.isValid() or size.width()*size.height()>64000000:raise ValueError()
    if box is not None:
        if rotation in (5,6,7,8):box=box.transposed()
        reader.setScaledSize(size.scaled(box,Qt.KeepAspectRatio))
    img=reader.read()
    if img.isNull():raise ValueError()
    if rotation in (2,4,5,7):
        img=img.transformed(QTransform().scale(-1,1))
    turn={3:180,4:180,5:270,6:90,7:90,8:270}.get(rotation)
    if turn:img=img.transformed(QTransform().rotate(turn))
    if (img.width()>img.height())!=(size.width()>size.height()):size.transpose()
    return img,f'{size.width()} × {size.height()}'
