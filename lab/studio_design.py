"""Rawfold: native archive controls and optional preview views."""
if __package__:
    from .studio_i18n import tr
else:
    from studio_i18n import tr
from functools import lru_cache
from math import cos, sin, pi
from PySide6.QtCore import Qt, QSize, QRectF, QPointF, QRect, QEvent, QVariantAnimation, QEasingCurve
from PySide6.QtGui import (QColor, QPainter, QPixmap, QIcon, QPainterPath, QPen, QImage,
                            QFontDatabase)
from pathlib import Path
from PySide6.QtWidgets import (QLabel, QWidget, QStyledItemDelegate, QStyle, QListWidget,
                                QListView, QAbstractItemView, QScrollArea, QCheckBox)
from PySide6.QtSvg import QSvgRenderer

@lru_cache(maxsize=1)
def ensure_type():
    # The Windows offscreen font engine can reject non-ASCII filenames even
    # when Qt can read the same font bytes. Leave user paths to OS fallback.
    for file, family in (('Inter.ttf', 'Inter'), ('RawfoldSans.ttf', 'Rawfold Sans')):
        try:
            data = Path(__file__).with_name(file).read_bytes()
        except OSError:
            return -1
        font_id = QFontDatabase.addApplicationFontFromData(data)
        if family not in QFontDatabase.applicationFontFamilies(font_id):
            return -1
    return font_id


AMBER='#ffad54'
LIGHT='#edf0f3'
DIM='#a6adb6'
MINT='#7cdab6'

# Simple 24-unit, stroke-only icons. No icon font or online resource dependency.
PATHS={
'import':'M8 3H5Q3 3 3 5V8 M16 3H19Q21 3 21 5V8 M3 16V19Q3 21 5 21H8 M16 21H19Q21 21 21 19V16 M12 7V17 M8 13L12 17L16 13',
'frame':'M3 5h18v14H3z M8 9h8v6H8z',
'grid':'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
'loupe':'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6 M7 10h6 M10 7v6',
'target':'M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0 M2 12h5 M17 12h5 M12 2v5 M12 17v5',
'report':'M5 3h9l5 5v13H5z M14 3v6h5 M8 13h8 M8 17h5',
'copy':'M8 8h12v13H8z M4 16V3h12',
'next':'M9 6l6 6-6 6',
'archive':'M3 4h18v4H3z M5 8v12h14V8 M10 12h4',
'more':'M4 12h.25 M12 12h.25 M20 12h.25',
'sliders':'M3 7h10m5 0h3M3 17h3m5 0h10 M13 7a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0 M6 17a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0',
'unpack':'M3 9v11h18V9 M8 6l4-4 4 4 M12 2v12 M8 14h8',
'verify':'M12 2l8 3v6c0 6-5 9-8 11-3-2-8-5-8-11V5z M8.5 11.5l2.5 2.5 4.5-5',
'preview':'M3 5h18v15H3z M3 17l5-5 4 4 4-5 5 6 M14 9a1.4 1.4 0 1 1-2.8 0 1.4 1.4 0 1 1 2.8 0',
'plus':'M5 12h14 M12 5v14',
'folder':'M2.5 17.5V6.2A2.2 2.2 0 0 1 4.7 4H9l2.6 2.7h7.7A2.2 2.2 0 0 1 21.5 9v8.5a2.3 2.3 0 0 1-2.3 2.3H4.8a2.3 2.3 0 0 1-2.3-2.3Z',
'file':'M6 2.5h8l5 5v12a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4.5Q5 2.5 6 2.5Z M13.5 3v5h5 M9 13h6 M9 16.5h4',
'bolt':'M14 2L4 14h7l-1 8 10-12h-7z',
'balance':'M3 7h4 M11 7h10 M3 17h10 M17 17h4 M11 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M17 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
'diamond':'M3 9l5-5h8l5 5-9 12z M3 9h18 M9 9l3 12 3-12 M9 9l3-5 3 5',
'list':'M4 6h1 M9 6h11 M4 12h1 M9 12h11 M4 18h1 M9 18h11',
'film':'M2 5h20v14H2z M8 5v14 M16 5v14',
'info':'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 11v5 M12 7.5v.5',
'expand':'M4 10V4h6 M14 4h6v6 M20 14v6h-6 M10 20H4v-6',
'left':'M15 5l-7 7 7 7',
'right':'M9 5l7 7-7 7',
'down':'M6 9l6 6 6-6',
'arrow':'M3 12h17 M14 6l6 6-6 6',
'delete':'M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7',
'reset':'M4 4v6h6 M4 10a8 8 0 1 1 1 7',
'tick':'M5 12l5 5L19 7',
'remove':'M6 6l12 12 M18 6L6 18',
'stop':'M6 6h12v12H6z',
'upload':'M3 15v5h18v-5 M12 3v12 M6 9l6-6 6 6',
'camera':'M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
'chip':'M6 6h12v12H6z M10 10h4v4h-4z M9 3v3 M15 3v3 M9 18v3 M15 18v3 M3 9h3 M3 15h3 M18 9h3 M18 15h3',
}

@lru_cache(maxsize=150)
def glyph(name,color=DIM,size=18,scale=3):
    path=PATHS['archive' if name=='pack' else name]
    stroke=3.5 if name=='more' else 1.45 if name=='import' else 1.8
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" fill="none" stroke="{color}" stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    side=round(size*scale)
    pix=QPixmap(side,side);pix.fill(Qt.transparent)
    p=QPainter(pix);QSvgRenderer(svg.encode()).render(p);p.end()
    pix.setDevicePixelRatio(scale)
    return pix

@lru_cache(maxsize=96)
def icon(name,color=DIM,size=18):
    # Render once at the actual pixel sizes rather than resampling a 3x
    # pixmap twice on fractional-scale Windows displays.
    result=QIcon()
    for scale in (1,1.25,1.5,1.75,2,3):
        result.addPixmap(glyph(name,color,size,scale))
    return result

def mark(size=128):
    """One solid R with a cut through the stem. Also used for the Windows icon."""
    pix=QPixmap(size,size);pix.fill(Qt.transparent)
    p=QPainter(pix);p.setRenderHint(QPainter.Antialiasing)
    p.scale(size/128,size/128)
    path=QPainterPath()
    path.moveTo(9,10);path.lineTo(73,10)
    path.cubicTo(117,10,129,63,90,81)
    path.lineTo(120,118);path.lineTo(82,118);path.lineTo(54,81)
    path.lineTo(54,57);path.lineTo(72,57)
    path.cubicTo(89,57,89,36,72,36)
    path.lineTo(9,36);path.closeSubpath()
    path.addRect(9,48,31,70)
    p.fillPath(path,QColor(AMBER))
    p.end()
    return pix


# Each end is half a superellipse, |x/a|^n + |y/b|^n = 1, n=2.4.
# Its curvature tends to zero at the straight edges. Share the same outline
# between the buttons, the moving preset selection and keyboard feedback.
@lru_cache(maxsize=96)
def capsule(width, height, edge='both'):
    path=QPainterPath()
    ry=height/2
    rx=min(width/2, height*.57)
    def end(x, sign):
        if edge not in ('both', 'right' if sign==1 else 'left'):
            path.lineTo(x, ry*(1-sign))
            path.lineTo(x, ry*(1+sign))
            return
        for step in range(-20,21):
            angle=step*pi/40
            dx=rx*(1-cos(angle)**(2/2.4))
            dy=ry*abs(sin(angle))**(2/2.4)
            path.lineTo(x-sign*dx,ry+sign*(dy if step>=0 else -dy))
    path.moveTo(0 if edge=='right' else rx,0)
    end(width,1)
    end(0,-1)
    path.closeSubpath()
    return path


class TabStrip(QWidget):
    """Keep the active task visible as the workspace changes."""
    def __init__(self,motion,*,preset=False):
        super().__init__()
        self.preset=preset
        self.setObjectName('switch' if preset else 'tabs');self.motion=motion;self.current=None;self.slot=QRect()
        self.slide=QVariantAnimation(self);self.slide.setDuration(170)
        self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(self.position)
    def position(self,rect):
        self.slot=rect;self.update()
    def move_to(self,button):
        if button is self.current:return
        self.current=button;self.slide.stop()
        if self.isVisible() and self.motion() and self.slot.isValid():
            self.slide.setStartValue(self.slot);self.slide.setEndValue(button.geometry());self.slide.start()
        else:self.position(button.geometry())
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if self.preset:
            p.setBrush(QColor('#2a2c31'))
            p.drawPath(capsule(self.width(),self.height()))
        if self.current:
            if self.slide.state()!=QVariantAnimation.Running:self.slot=self.current.geometry()
            if self.preset:
                p.setBrush(QColor('#484b52'))
                p.setPen(QPen(QColor('#a6acb7'),1.1))
                p.translate(self.slot.topLeft())
                p.translate(1,1)
                p.drawPath(capsule(self.slot.width()-2,self.slot.height()-2))
            else:
                width=self.current.fontMetrics().horizontalAdvance(self.current.text())
                x=self.slot.x()+(self.slot.width()-width)//2
                p.fillRect(x,self.height()-2,width,2,QColor(AMBER))
        p.end()


class Backdrop(QWidget):
    """Flat canvas. Only a live drag changes its colour."""
    def __init__(self,motion):
        super().__init__();self.motion=motion;self.spread=0.;self.state='empty'
        self.anim=QVariantAnimation(self);self.anim.setDuration(170)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self.position)
    def position(self,v):
        self.spread=v;self.update()
    def expand(self,on):
        self.anim.stop()
        v=1. if on else 0.
        if not self.motion():self.position(v);return
        self.anim.setStartValue(self.spread);self.anim.setEndValue(v);self.anim.start()
    def set_state(self,state):
        if self.state!=state:self.state=state;self.update()
    def paintEvent(self,event):
        if self.state=='files':return
        p=QPainter(self)
        p.fillRect(self.rect(),QColor('#18191c'))
        if self.spread:
            p.setRenderHint(QPainter.Antialiasing)
            p.setOpacity(self.spread)
            p.setPen(QPen(QColor(AMBER),2));p.setBrush(QColor('#26221f'))
            p.drawRoundedRect(self.rect().adjusted(7,7,-8,-8),6,6)
        p.end()


def checkmark(p,r,on,hover=False,partial=False):
    p.save();p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(AMBER if on or partial else '#202226'))
    p.setPen(QPen(QColor(AMBER if on or partial else '#ffffff' if hover else '#9399a2'),1.15))
    p.drawRoundedRect(r,5,5)
    if partial:
        p.setPen(QPen(QColor('#242021'),2));p.drawLine(r.left()+4,r.center().y(),r.right()-4,r.center().y())
    elif on:p.drawPixmap(r.left()+1,r.top()+1,glyph('tick','#21170c',r.width()-2))
    p.restore()

class Tick(QCheckBox):
    def __init__(self,text):
        super().__init__(text);self.setCursor(Qt.PointingHandCursor)
    def paintEvent(self,event):
        p=QPainter(self)
        if not self.isEnabled():p.setOpacity(.55)
        checkmark(p,QRect(2,(self.height()-16)//2,16,16),self.isChecked(),self.underMouse() or self.hasFocus(),
                  self.checkState()==Qt.PartiallyChecked)
        p.setPen(QColor('#eef0f2' if self.hasFocus() or self.underMouse() else '#cdd1d8'))
        p.drawText(self.rect().adjusted(27,0,0,0),Qt.AlignVCenter|Qt.AlignLeft,self.text())
    def nextCheckState(self):
        self.setChecked(self.checkState()!=Qt.Checked)

class PickDelegate(QStyledItemDelegate):
    """The view's current row is for inspection. This control alone changes inclusion."""
    def area(self,rect):
        if self.parent().objectName()=='contact':return QRect(rect.x()+15,rect.y()+15,18,18)
        return QRect(rect.x()+15,rect.center().y()-9,18,18)
    def editorEvent(self,event,model,opt,index):
        if event.type() in (QEvent.MouseButtonPress,QEvent.MouseButtonRelease,QEvent.MouseButtonDblClick) and event.button()==Qt.LeftButton:
            if index.data(Qt.UserRole+5) is not None and self.area(opt.rect).adjusted(-7,-7,7,7).contains(event.position().toPoint()):
                if event.type()==QEvent.MouseButtonRelease:
                    self.parent().window().toggle_mark(index.row(),bool(event.modifiers()&Qt.ShiftModifier))
                return True
        return False
    def draw_pick(self,p,opt,index):
        on=index.data(Qt.UserRole+5)
        if on is not None:
            rect=self.area(opt.rect)
            p.setPen(Qt.NoPen);p.setBrush(QColor(15,16,18,160))
            p.drawRoundedRect(rect.adjusted(-2,-2,2,2),5,5)
            checkmark(p,rect,on,bool(opt.state&QStyle.State_MouseOver))

class Elide(QLabel):
    def __init__(self,txt='',name='note'):
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self.setObjectName(name)
        self.setMinimumWidth(0)
        self.original=''
        self.setText(txt)
    def setText(self,value,alternatives=()):
        self.original=value
        self.alternatives=alternatives
        self.setToolTip(value)
        for choice in (value,*alternatives):
            if self.fontMetrics().horizontalAdvance(choice)<=self.width():
                super().setText(choice)
                return
        super().setText(self.fontMetrics().elidedText(choice,Qt.ElideMiddle,self.width()))
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.FontChange and hasattr(self,'original'):
            self.setText(self.original,self.alternatives)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.setText(self.original,self.alternatives)

class Glass(QLabel):
    """1 source pixel per physical display pixel. No scaling of the archived JPEG."""
    def __init__(self,loader,dialog):
        super().__init__();self.loader=loader;self.dialog=dialog
        self.enabled=False;self.full=None;self.cursorPos=None
        self.setMouseTracking(True);self.setCursor(Qt.CrossCursor)
    def reset(self):
        self.full=None;self.cursorPos=None
        self.update()
    def point(self,pos):
        if self.pixmap().isNull():return
        area=QRectF(QPointF(),self.pixmap().deviceIndependentSize())
        area.moveCenter(QRectF(self.rect()).center())
        if not area.contains(pos):
            self.cursorPos=None;self.update();return
        if self.full is None:self.full=self.loader()
        if self.full is None:return
        self.cursorPos=pos
        self.x0=(pos.x()-area.left())*self.full.width()/area.width()
        self.y0=(pos.y()-area.top())*self.full.height()/area.height()
        self.update()
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:self.point(e.position())
    def mouseMoveEvent(self,e):
        if self.enabled or e.buttons()&Qt.LeftButton:self.point(e.position())
    def mouseReleaseEvent(self,e):
        if not self.enabled:self.reset()
    def mouseDoubleClickEvent(self,e):
        self.reset();self.dialog()
    def leaveEvent(self,e):
        self.reset();super().leaveEvent(e)
    def paintEvent(self,e):
        super().paintEvent(e)
        if self.cursorPos is None or self.full is None:return
        r=min(112.,self.width()*.18,self.height()*.36)
        if r<24:return
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        px,py=self.cursorPos.x(),self.cursorPos.y()
        x=px+r+22 if px+2*r+24<self.width() else px-r-22
        center=QPointF(max(r+3,min(self.width()-r-3,x)),max(r+3,min(self.height()-r-3,py)))
        clip=QPainterPath();clip.addEllipse(center,r,r)
        p.fillPath(clip,QColor('#101113'));p.save();p.setClipPath(clip)
        d=self.devicePixelRatioF()
        p.drawPixmap(clip.boundingRect(),self.full,QRectF(self.x0-r*d,self.y0-r*d,2*r*d,2*r*d))
        p.restore();p.setPen(QPen(QColor('#101114'),5));p.drawPath(clip)
        p.setPen(QPen(QColor('#ffb265'),1.5));p.drawPath(clip);p.drawEllipse(self.cursorPos,4,4)
        p.end()

class SizeBars(QWidget):
    def __init__(self):
        super().__init__();self.before=0;self.after=0;self.setFixedHeight(56)
    def set_totals(self,before,after):
        self.before=before;self.after=after;self.update()
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w=self.width();maximum=max(self.before,self.after,1)
        rows=[(tr('原片'),self.before,'#9299a2'),(tr('归档'),self.after,MINT)]
        x=max(39,max(p.fontMetrics().horizontalAdvance(name) for name,_,_ in rows)+9)
        for row,(name,n,color) in enumerate(rows):
            y=row*27
            p.setPen(QColor('#c3c7cd'));p.drawText(0,y,x,23,Qt.AlignLeft|Qt.AlignVCenter,name)
            p.drawText(x,y,w-x,23,Qt.AlignRight|Qt.AlignVCenter,f'{n/1e6:,.2f} MB')
            end=w-x-3-max(98,p.fontMetrics().horizontalAdvance(f'{maximum/1e6:,.2f} MB')+10)
            p.setPen(Qt.NoPen);p.setBrush(QColor('#383a40'))
            p.drawRoundedRect(QRectF(x,y+9,end,6),3,3)
            p.setBrush(QColor(color));p.drawRoundedRect(QRectF(x,y+9,end*n/maximum,6),3,3)
        p.end()

class PanArea(QScrollArea):
    def __init__(self):
        super().__init__()
        self.drag=None;self.viewport().setCursor(Qt.OpenHandCursor)
    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.drag=e.position()
            self.viewport().setCursor(Qt.ClosedHandCursor)
            e.accept()
        else:super().mousePressEvent(e)
    def mouseMoveEvent(self,e):
        if self.drag is None:return super().mouseMoveEvent(e)
        v=self.drag-e.position();self.drag=e.position()
        for bar,delta in ((self.horizontalScrollBar(),v.x()),(self.verticalScrollBar(),v.y())):
            bar.setValue(bar.value()+round(delta))
    def mouseReleaseEvent(self,e):
        self.drag=None;self.viewport().setCursor(Qt.OpenHandCursor)
        super().mouseReleaseEvent(e)

class Scope(QWidget):
    """Sample the rendered JPEG, not the raw sensor. One 8-bit bin per channel."""
    def __init__(self):
        super().__init__()
        self.bins=[]
        self.setFixedHeight(96)
        self.setToolTip(tr('机内预览的 RGB 直方图（采样，不代表 RAW 曝光）'))
    def measure(self,pix):
        image=pix.toImage().scaled(234,156,Qt.KeepAspectRatio,Qt.SmoothTransformation)
        image=image.convertToFormat(QImage.Format_RGBA8888)
        data=bytes(image.constBits())
        self.bins=[]
        for c in range(3):
            row=[0]*256
            for value in data[c::4]:row[value]+=1
            self.bins.append(row)
        self.update()
    def paintEvent(self,event):
        if not self.bins:return
        p=QPainter(self);p.setRenderHint(QPainter.Antialiasing)
        w=self.width();h=self.height()
        p.setPen(QColor(DIM));p.drawText(0,0,w,18,Qt.AlignLeft|Qt.AlignVCenter,tr('预览直方图'))
        colors=['#ef7677','#66d9aa','#639cff']
        for i,color in enumerate(colors):
            p.setPen(Qt.NoPen);p.setBrush(QColor(color));p.drawEllipse(QPointF(w-29+i*12,9),3.1,3.1)
        p.setBrush(QColor('#131518'));p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(0,25,w,h-25),5,5)
        p.setPen(QColor('#282b30'))
        for i in range(1,4):p.drawLine(w*i//4,26,w*i//4,h-1)
        peak=max(max(z) for z in self.bins)**.6 or 1
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        for color,values in zip(colors,self.bins):
            path=QPainterPath(QPointF(3,h-3))
            for x,v in enumerate(values):
                path.lineTo(3+(w-6)*x/255,h-3-(h-32)*v**.6/peak)
            path.lineTo(w-3,h-3)
            c=QColor(color);c.setAlpha(108);p.setBrush(c)
            c.setAlpha(175);p.setPen(QPen(c,.8));p.drawPath(path)
        p.end()

def row_background(p,opt):
    selected=bool(opt.state&QStyle.State_Selected)
    p.fillRect(opt.rect,QColor('#30343a' if selected else '#1f2023' if opt.state&QStyle.State_MouseOver else '#131416'))
    p.fillRect(opt.rect.x(),opt.rect.bottom(),opt.rect.width(),1,QColor('#292b2e'))
    return selected


class StatusDelegate(QStyledItemDelegate):
    """One selection stripe per row, not a Windows focus mark on each cell."""
    def paint(self,p,opt,index):
        p.save()
        selected=row_background(p,opt)
        text=index.data() or ''
        if index.column()==2 and opt.fontMetrics.horizontalAdvance(text)>opt.rect.width()-18:
            text=text.split('   ',1)[0]
            if text.startswith(tr('逐字节匹配 · ')) and opt.fontMetrics.horizontalAdvance(text)>opt.rect.width()-18:
                text=tr('匹配  ')+text.partition(' · ')[2]
            text=(text.replace(tr('无可用机内预览，'),tr('无预览 · '))
                      .replace(tr('同名文件已存在，'),tr('同名 · '))
                      .replace(tr('已还原 · 时间与属性一致'),tr('还原与时间一致')))
        brush=index.data(Qt.ForegroundRole)
        color=brush.color() if brush else QColor(DIM)
        p.setPen(QColor(LIGHT) if selected and color==QColor(DIM) else color)
        p.setFont(opt.font)
        area=opt.rect.adjusted(10,0,-8,0)
        p.drawText(area,Qt.AlignLeft|Qt.AlignVCenter,p.fontMetrics().elidedText(text,Qt.ElideRight,area.width()))
        p.restore()

class FileDelegate(PickDelegate):
    """Compact identification only. Full preview is opt-in."""
    def paint(self,p,opt,index):
        p.save();p.setClipRect(opt.rect);p.setRenderHint(QPainter.SmoothPixmapTransform)
        rect=opt.rect
        if row_background(p,opt):p.fillRect(rect.x(),rect.y(),3,rect.height(),QColor(AMBER))
        self.draw_pick(p,opt,index)
        pad=30 if index.data(Qt.UserRole+5) is not None else 0
        well=QRect(rect.x()+pad+14,rect.center().y()-14,42,29)
        p.fillRect(well,QColor('#0d0e10'))
        ico=index.data(Qt.DecorationRole)
        if ico and not ico.isNull():ico.paint(p,well,Qt.AlignCenter)
        else:
            p.setPen(QColor('#ffa76f' if index.data(Qt.UserRole+3) else DIM))
            p.drawText(well,Qt.AlignCenter,'—' if index.data(Qt.UserRole+3) else '···')
        name,folder=index.data(Qt.UserRole+2) or (index.data(),'')
        text=rect.adjusted(69+pad,0,-8,0)
        p.setFont(opt.font)
        p.setPen(QColor(LIGHT))
        p.drawText(text.translated(0,-10 if folder else 0),Qt.AlignLeft|Qt.AlignVCenter,
                   p.fontMetrics().elidedText(name,Qt.ElideMiddle,text.width()))
        if folder:
            font=p.font();font.setPixelSize(12);p.setFont(font);p.setPen(QColor('#b2b6bc'))
            p.drawText(text.translated(0,10),Qt.AlignLeft|Qt.AlignVCenter,
                       p.fontMetrics().elidedText(folder,Qt.ElideRight,text.width()))
        p.restore()

class FilmDelegate(PickDelegate):
    def sizeHint(self,option,index):
        return self.parent().gridSize()
    def paint(self,p,opt,index):
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        selected=bool(opt.state&QStyle.State_Selected)
        hov=bool(opt.state&QStyle.State_MouseOver)
        sheet=self.parent().objectName()=='contact'
        r=QRectF(opt.rect).adjusted(6,6,-6,-44) if sheet else QRectF(opt.rect).adjusted(2,3,-2,-22)
        p.setBrush(QColor('#111214'))
        p.setPen(QPen(QColor('#d9dfe6' if selected else '#858e98' if hov else '#36383d'),2 if selected else .8))
        p.drawRoundedRect(r,5,5)
        image=index.data(Qt.DecorationRole)
        if image:
            area=r.adjusted(3,3,-3,-3)
            clip=QPainterPath();clip.addRoundedRect(area,3,3)
            p.setClipPath(clip)
            q=image.pixmap(QSize(480,320) if sheet else QSize(224,150))
            if not q.isNull():
                # Letterbox vertical frames. Never crop the actual viewer.
                sz=q.size().scaled(area.size().toSize(),Qt.KeepAspectRatio)
                img=QRectF(0,0,sz.width(),sz.height());img.moveCenter(area.center())
                p.drawPixmap(img,q,QRectF(q.rect()))
            p.setClipping(False)
        if not image or image.isNull():
            p.setPen(QColor('#ffb386' if index.data(Qt.UserRole+3) else '#848994'))
            p.drawText(r,Qt.AlignCenter,tr('无可用预览') if index.data(Qt.UserRole+3) else tr('读取中…'))
        if sheet:self.draw_pick(p,opt,index)
        status=index.data(Qt.UserRole)
        if status:
            color={'ok':MINT,'bad':'#ff9278','busy':AMBER,'skip':'#ffc18a'}[status]
            p.setBrush(QColor(color));p.setPen(QPen(QColor('#121315'),1.3))
            center=QPointF(r.right()-11,r.top()+11)
            p.drawEllipse(center,7.7,7.7)
            mark=glyph({'ok':'tick','bad':'remove','busy':'bolt','skip':'info'}[status],'#101113',12)
            p.drawPixmap(center-QPointF(6,6),mark)
        p.setPen(QColor(LIGHT if selected or hov else '#b9c1cb'))
        p.setFont(opt.font)
        extra=index.data(Qt.UserRole+1) if sheet else None
        width=opt.fontMetrics.horizontalAdvance(extra)+12 if extra else 0
        text=opt.fontMetrics.elidedText(index.data(),Qt.ElideMiddle,int(r.width())-3-width)
        caption=QRectF(r.left()+2,r.bottom()+4,r.width()-4,20)
        if sheet:
            if index.data(Qt.UserRole+4):extra='XMP  ·  '+str(index.data(Qt.UserRole+4))
            if status=='skip':extra=tr('将跳过')
            if extra:
                text=opt.fontMetrics.elidedText(index.data(),Qt.ElideMiddle,int(r.width())-14-opt.fontMetrics.horizontalAdvance(extra))
            p.drawText(caption,Qt.AlignLeft|Qt.AlignVCenter,text)
            directory=index.data(Qt.UserRole+2)
            if directory:
                p.setPen(QColor('#9299a3'))
                p.drawText(caption.translated(0,17),Qt.AlignLeft|Qt.AlignVCenter,
                           opt.fontMetrics.elidedText(directory,Qt.ElideRight,int(caption.width())))
            if extra:
                p.setPen(QColor('#ffb386' if status=='skip' else MINT if index.data(Qt.UserRole+4) else '#9aa1ab'))
                p.drawText(caption,Qt.AlignRight|Qt.AlignVCenter,extra)
        else:p.drawText(caption.translated(0,-2),Qt.AlignCenter,text)
        p.restore()

class Film(QListWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('film')
        self.setFlow(QListView.LeftToRight);self.setWrapping(False)
        self.setItemDelegate(FilmDelegate(self))
        self.setUniformItemSizes(True)
        self.setGridSize(QSize(112,86))
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFixedHeight(94)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
    def fit(self):
        width=max(86,min(112,(self.viewport().width()-1)//max(1,self.count())))
        if self.gridSize().width()!=width:
            self.setGridSize(QSize(width,86))
            if self.currentItem():self.scrollToItem(self.currentItem())
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit()
    def wheelEvent(self,e):
        if e.angleDelta().x():return super().wheelEvent(e)
        bar=self.horizontalScrollBar()
        bar.setValue(bar.value()-e.angleDelta().y())
        e.accept()

class Contact(QListView):
    def __init__(self,model):
        super().__init__()
        self.setObjectName('contact');self.setModel(model)
        self.setViewMode(QListView.IconMode);self.setMovement(QListView.Static)
        self.setResizeMode(QListView.Adjust);self.setSpacing(0);self.setWrapping(True)
        self.setUniformItemSizes(True);self.setMouseTracking(True)
        self.setItemDelegate(FilmDelegate(self));self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setGridSize(QSize(240,190))
        self.setCursor(Qt.PointingHandCursor)
        self.scale=240
    def set_scale(self,value):
        self.scale=value
        self.fit()
        self.scrollTo(self.currentIndex())
    def resizeEvent(self,e):
        super().resizeEvent(e)
        self.fit()
    def fit(self):
        width=max(130,self.viewport().width()-10)
        tile=width//max(2,round(width/self.scale))
        if self.gridSize().width()!=tile:self.setGridSize(QSize(tile,round((tile-18)*2/3)+56))

STYLE="""
QWidget {background:transparent;color:#eceef1;font-family:"Rawfold Sans";font-size:14px;}
QWidget#window,QDialog {background:#121315;}
QLineEdit#query {background:#121315;border:1px solid #35373a;border-radius:6px;padding:4px 10px;font-size:13px;color:#edf0f3;selection-background-color:#745231;}
QLineEdit#query:focus {border:1px solid #d59352;}
QPushButton#issue {color:#ffc18a;background:#362920;border:1px solid #5a3f29;font-size:12px;padding:5px 10px;}
QPushButton#issue:hover,QPushButton#issue:checked {color:#ffdda9;background:#543820;}
QWidget#batchbar {background:#191a1d;border-bottom:1px solid #2c2e32;}
QWidget#scanrow {background:#28231f;}
QCheckBox {color:#c4c8cf;spacing:9px;font-size:13px;}
QCheckBox::indicator {width:20px;height:18px;border:1px solid #7c7e84;border-radius:4px;background:#222429;}
QCheckBox::indicator:checked {background:#ffac59;border:1px solid #533c28;width:20px;height:18px;}
QCheckBox:focus {color:#ffc07c;}
QPushButton#flat {font-size:13px;color:#e7e9ee;}
QWidget#view[drop="true"] {background:#211d19;border:2px dashed #f7aa59;}
QWidget#header[files="true"] {background:#191c20;border-bottom:1px solid #303438;}
QWidget#side {background:#1d1f22;border-left:1px solid #333538;}
QWidget#rail {background:#1b1d20;border-top:1px solid #303237;}
QWidget#tabs QPushButton {border:1px solid transparent;border-radius:16px;padding:0;color:#aeb1ba;font-size:15px;}
QWidget#header QPushButton#moreMenu {padding:0;border-radius:18px;}
QWidget#header QPushButton#moreMenu:hover {background:#2d2f34;}
QWidget#header QPushButton#moreMenu[keyFocus="true"]:focus {border-color:#ffcb91;}
QWidget#tabs QPushButton:checked {background:transparent;color:#fff;font-weight:500;}
QWidget#tabs QPushButton:hover:!checked {background:#292b30;color:#fff;}
QWidget#tabs QPushButton[keyFocus="true"]:focus {border:1px solid #f4c28c;}
QListView#contact {border:0;background:#131417;padding:12px;outline:none;font-size:12px;}
QSlider#density::groove:horizontal {height:3px;background:#42464c;border-radius:1px;}
QSlider#density::sub-page:horizontal {background:#d8ab76;}
QSlider#density::handle:horizontal {border-radius:5px;background:#eceef1;width:10px;margin:-4px 0;}
QSlider#density::handle:horizontal:hover {background:#ffb065;}
QLabel#exposure {font-size:13px;color:#d5d8dc;}
QLabel#count {font-size:12px;color:#b6bcc5;}
QLabel#eyebrow {letter-spacing:2px;font-size:11px;font-weight:600;color:#ffb367;}
QLabel#intro {font-size:15px;color:#c3c6cf;}
QLabel#section {font-size:13px;font-weight:600;color:#e6e7eb;}
QLabel#hash {font-size:13px;font-family:"Cascadia Mono","Consolas",monospace;color:#d8dde4;}
QWidget#selectors {background:#131416;border:1px solid #35373b;border-radius:20px;}
QWidget#proof {background:#181a1d;border:1px solid #33373b;border-radius:8px;}
QLabel#passTitle {font-size:16px;color:#88e5be;font-weight:600;}
QLabel#stage {color:#ffb369;font-size:15px;font-weight:600;}
QLabel#stage[done="true"] {color:#80dfbc;}
QPushButton#jump {color:#ffa180;text-align:left;padding:4px;}
QPushButton#jump:hover {background:#402a26;color:#ffbda3;}
QPushButton#preset {color:#aeb4bc;border:0;background:transparent;border-radius:15px;padding:4px;font-size:13px;}
QPushButton#preset:hover {color:#fff;background:#303236;}
QPushButton#preset:checked {color:#ffb771;background:#403329;font-weight:600;}
QPushButton#preset:focus {border:1px solid #ad7c4c;}
QPushButton#detail {background:transparent;color:#fbba77;padding:4px 0px;text-align:left;}
QPushButton#detail:hover {color:white;}
QWidget#bottom {border-top:1px solid #35373a;}
QWidget#row {background:transparent;}
QLabel#brand {font-family:"Inter";font-size:18px;font-weight:600;letter-spacing:-0.4px;color:#f4f5f7;}
QLabel#studio {font-size:13px;font-weight:400;color:#aeb4bd;}
QWidget#totals {background:#191b1e;border-bottom:1px solid #303337;}
QLabel#statValue {font-size:22px;font-weight:600;color:#f0f1f4;}
QLabel#statValue[tone="good"] {color:#83dfbb;}
QLabel#statValue[tone="warn"] {color:#ffb268;}
QLabel#statName {font-size:13px;color:#c0c7cf;}
QLabel#statDivider {background:#34373c;}
QLabel#hero {font-size:26px;font-weight:600;color:#f7f7f8;}
QLabel#title {font-size:19px;font-weight:600;}
QLabel#sub, QLabel#filename {font-size:14px;font-weight:600;}
QLabel#note {font-size:13px;color:#b5bbc4;}
QLabel#muted {font-size:12px;color:#a4aab3;}
QLabel#plain {font-size:13px;color:#d7dadf;}
QLabel#pass {font-size:13px;color:#80dfbc;}
QLabel#metric {font-size:27px;font-weight:600;color:#83dfbb;}
QLabel#metric[growth="true"] {color:#ffc083;}
QLabel#warn {color:#ff9b81;font-size:13px;}
QLabel#chip {color:#b8bdc7;font-size:12px;}
QLabel#line {background:#35373b;}
QPushButton {outline:none;border:1px solid transparent;border-radius:13px;color:#bec2ca;padding:5px 8px;font-size:13px;text-align:center;}
QPushButton:hover {background:#34363b;color:white;}
QPushButton:pressed {background:#424348;}
QPushButton:checked {background:#3b3d42;color:#fafafa;}
QPushButton[keyFocus="true"]:focus {border:1px solid #ffca89;}
QPushButton#outline {border:1px solid #494c52;color:#eceef2;padding:6px 14px;font-weight:500;}
QPushButton#outline:hover {border-color:#8e9298;background:#373a40;}
QPushButton#go, QPushButton#primary {border:0;font-size:15px;font-weight:500;padding:10px 19px;}
QPushButton#link {color:#ffc083;}
QPushButton#destination {border-radius:19px;color:#e9ebef;background:#282b2f;text-align:left;padding:9px 12px;border:1px solid #404349;}
QPushButton#destination:hover {border-color:#787e89;}
QPushButton:disabled {color:#858893;}
QProgressBar {background:#383a40;border-radius:3px;border:0;}
QProgressBar::chunk {background:#ffac59;border-radius:3px;}
QProgressBar[complete="true"]::chunk {background:#7ad7b3;}
QToolTip {color:#eff0f3;background:#2b2d31;border:1px solid #46494e;padding:5px;}
QMenu {background:#292d33;color:#f2f3f4;border:1px solid #454b54;padding:5px;font-size:14px;}
QMenu::item {padding:8px 22px 8px 26px;}
QMenu::item:selected {background:#484f58;border-radius:6px;}
QListWidget#film {background:transparent;border:0;outline:0;font-size:12px;}
QTableWidget,QScrollArea {border:0;outline:0;background:#131416;}
QTableWidget {selection-background-color:#30343a;selection-color:#eef2f6;font-size:14px;}
QTableWidget::item {border-bottom:1px solid #28292c;padding:6px 10px;}
QTableWidget::item:hover:!selected {background:#1f2023;}
QHeaderView::section {border:0;background:#242629;color:#c0c6ce;padding:8px;font-size:13px;font-weight:500;}
QScrollBar {background:transparent;border:0;}
QScrollBar:vertical {width:7px;}
QScrollBar:horizontal {height:5px;}
QScrollBar::handle {background:#484b51;border-radius:2px;min-width:32px;min-height:32px;}
QScrollBar::handle:hover {background:#727781;}
QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0;}

QWidget#sourceRail {background:transparent;}
QWidget#verdict {background:transparent;}
QLabel#verdict {font-size:19px;font-weight:600;}
QListWidget#sources {border:0;background:transparent;outline:none;font-size:13px;}
QListWidget#sources::item {padding:6px 7px;border-radius:5px;color:#d3d7dd;}
QListWidget#sources::item:hover {background:#303236;}
QListWidget#sources::item:selected {background:#3c332b;color:#ffca94;}
QWidget#bottom {background:#1f2125;border-top:1px solid #36383c;}
QWidget#location QPushButton#destination {padding:6px 9px;font-size:14px;background:#272a2e;border-color:#55585e;}
QWidget#location QPushButton#destination:hover {border-color:#ffb870;background:#323337;}
QWidget#location QPushButton#destination[attention="true"] {border-color:#be8c51;background:#362f26;color:#ffd29d;}
QWidget#pickbar {background:#191b1e;border-top:1px solid #303237;}
QWidget#pickbar QPushButton {padding:4px 6px;border-radius:5px;}
QWidget#pickbar QPushButton:checked {background:#373430;color:#ffbf7d;}
QPushButton#sourceMenu {padding:4px 8px;text-align:left;font-weight:600;font-size:14px;}
QPushButton#sourceMenu:checked {background:#403328;color:#ffbf7d;}
QPushButton#issue {font-size:13px;}
QLineEdit#query {font-size:13px;background:#121416;}
QWidget#side QLabel#title {font-size:21px;}
QLabel#section {font-size:14px;}
QWidget#side QLabel#note {color:#bec4cd;font-size:13px;}
QLabel#muted {font-size:13px;color:#adb4bc;}
QWidget#welcome QCheckBox,QLabel#trust {font-size:14px;color:#c3c6cf;}
QWidget#welcome QPushButton#primary,QPushButton#mainAction,QPushButton#secondary {
    font-size:16px;font-weight:500;border:0;padding:4px 10px;
}
QPushButton#secondary {font-weight:400;}
QWidget#welcome QPushButton#trial {border-radius:15px;color:#c1c5ce;font-size:14px;}
QWidget#welcome QPushButton#trial:hover {color:white;background:#2b2d32;}
QWidget#batch QLabel#batchTitle {color:#f6f7fa;font-size:20px;font-weight:600;}
QWidget#batch QLabel#batchTitle[warning="true"] {color:#ffc185;}
QWidget#batch QLabel#batchTitle[filename="true"] {font-size:18px;}
QWidget#batch QLabel#batchMeta,QWidget#batch QLabel#assurance {color:#c3c6cf;font-size:14px;}
QLabel#notice {color:#ffbf7c;font-size:14px;}
QWidget#batch QPushButton#quiet,QWidget#batch QPushButton#append {padding:3px 6px;color:#dfdfe4;font-size:14px;border-radius:18px;}
QWidget#batch QPushButton#append {padding:0;background:#292b30;}
QWidget#batch QPushButton#quiet:hover,QWidget#batch QPushButton#append:hover {background:#303238;color:white;}
QWidget#batch QWidget#options,QWidget#batch QWidget#outcome {border-top:1px solid #35373c;}
QWidget#options QLabel#line {background:#303237;}
QWidget#options QLabel#setting {font-size:15px;font-weight:500;color:#efeff2;}
QWidget#batch QLabel#notice[quiet="true"] {color:#c4cbd3;}
QWidget#options QLabel#helper {font-size:14px;color:#bdc2cb;}
QWidget#options QPushButton#level {padding:0;color:#bbc0ca;background:transparent;border-radius:17px;font-size:14px;}
QWidget#options QPushButton#level:hover:!checked {background:#36373d;color:white;}
QWidget#options QPushButton#level:checked {color:#fff;font-weight:500;}
QWidget#options QLabel#targetPath {font-size:14px;color:#e7e9ee;}
QWidget#options QPushButton#path {padding:0;border:0;}
QWidget#batch QLabel#stage {font-size:17px;font-weight:500;color:#f2f4f6;}
QWidget#batch QLabel#amount {font-size:22px;font-weight:500;}
QWidget#batch QLabel#amount[tone="good"] {color:#88e4bd;font-weight:600;}
QWidget#batch QLabel#amount[tone="warn"] {color:#ffc779;}
QWidget#batch QPushButton#policy {padding:2px 6px;font-size:14px;color:#d4d7df;border-radius:18px;}
QWidget#batch QPushButton#policy[review="true"] {color:#ffbe81;background:#322923;padding:2px 14px;}
QWidget#batch QPushButton#policy:hover {color:white;background:#393b40;}
QDialog#recycleReview {background:#191a1d;}
QDialog#recycleReview QListWidget {background:#222429;border:0;border-radius:12px;padding:6px;color:#d5d9df;}
QDialog#recycleReview QListWidget::item {padding:5px 6px;}
QDialog#recycleReview QPushButton#recycle {font-size:16px;font-weight:500;padding:0;}
QWidget#batch QPushButton#alert {color:#ffbd7d;background:#392b21;padding:3px 12px;font-size:14px;border-radius:18px;}
QWidget#batch QPushButton#alert:hover {background:#543b26;}
QPushButton#chooseTarget {font-size:15px;font-weight:500;padding:0;}
QWidget#batch QPushButton#whereMenu {padding:0;}
QWidget#batch QPushButton[keyFocus="true"]:focus,QWidget#welcome QPushButton[keyFocus="true"]:focus {border:2px solid #ffd7a8;}
QWidget#side QPushButton#outline {font-size:13px;padding:5px 9px;}
QWidget#side QPushButton#flat {padding:4px 6px;}
QPushButton#clearBatch {padding:4px 6px;font-size:12px;color:#b4bac3;}
QPushButton#clearBatch:hover {background:#34363a;color:#fff;}
QLabel#credit {font-size:12px;color:#a7adb4;}
QWidget#batchbar QPushButton {padding:4px 6px;}
QWidget#batchbar QPushButton:checked {background:#373430;color:#ffc28a;}
QListView#contact {padding:11px 14px;background:#121416;font-size:13px;}
QLabel#eyebrow {letter-spacing:2px;font-weight:600;color:#ffbc78;font-size:12px;}
"""

# One optional reading size for the small window. Keep file tables independent:
# their columns, zoom and scrolling belong to the detailed workspace.
READING_STYLE="""
QWidget#welcome QLabel#hero {font-size:28px;}
QWidget#welcome QLabel#intro {font-size:17px;}
QWidget#welcome QCheckBox,QWidget#welcome QLabel#trust,QWidget#welcome QPushButton#trial,
QWidget#batch QLabel#batchMeta,QWidget#batch QLabel#assurance,
QWidget#batch QLabel#notice,QWidget#batch QPushButton#quiet,QWidget#batch QPushButton#append,
QWidget#batch QPushButton#policy,QWidget#batch QPushButton#alert,QWidget#options QLabel#helper,
QWidget#options QLabel#targetPath,QWidget#options QPushButton#level {font-size:16px;}
QWidget#welcome QPushButton#primary,QPushButton#secondary,QWidget#batch QPushButton#mainAction {font-size:18px;}
QWidget#options QLabel#setting,QWidget#options QPushButton#chooseTarget,QWidget#tabs QPushButton {font-size:17px;}
QWidget#batch QLabel#batchTitle {font-size:22px;}
QWidget#batch QLabel#batchTitle[filename="true"] {font-size:20px;}
QWidget#batch QLabel#stage {font-size:19px;}
QWidget#batch QLabel#amount {font-size:24px;}
"""
