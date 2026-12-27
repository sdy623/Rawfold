"""Small-window presentation of Studio's queue. No second worker or output plan."""
if __package__:
    from .studio_i18n import tr
else:
    from studio_i18n import tr
from itertools import islice
from PySide6.QtCore import Qt, QRectF, QSize, QPoint
from PySide6.QtGui import QIcon, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QMenu, QProgressBar, QSizePolicy, QDialog, QListWidget, QListWidgetItem
if __package__:
    from .studio_design import DIM, LIGHT, MINT, AMBER, Elide, TabStrip, glyph, icon
    from .studio_ui import Button, motion_enabled
    from . import studio_recycle as recycle
else:
    from studio_design import DIM, LIGHT, MINT, AMBER, Elide, TabStrip, glyph, icon
    from studio_ui import Button, motion_enabled
    import studio_recycle as recycle


def layout(widget=None, vertical=False, gap=8):
    box = (QVBoxLayout if vertical else QHBoxLayout)(widget)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(gap)
    return box


def text(name):
    item = Elide('', name)
    item.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    return item


def style(item, key, value):
    if item.property(key) != value:
        item.setProperty(key, value)
        item.style().unpolish(item)
        item.style().polish(item)


def button(title, slot, name='quiet', art=None):
    item = Button(title)
    item.setObjectName(name)
    if art:
        item.setIconSize(QSize(18, 18))
        item.setIcon(icon(art, LIGHT, 18))
    item.setFixedHeight(32)
    item.clicked.connect(slot)
    return item


def row(parent):
    widget = QWidget()
    parent.addWidget(widget)
    widget.setFixedHeight(62)
    box = layout(widget, gap=12)
    box.setContentsMargins(0, 0, 0, 0)
    return widget, box


def short_path(path, metrics, width):
    # One clickable destination, not links for individual path components.
    full = str(path)
    if not path.anchor or metrics.horizontalAdvance(full)<=width:
        return metrics.elidedText(full, Qt.ElideMiddle, width)
    for start in range(2,len(path.parts)):
        part = str(type(path)(path.anchor, '…', *path.parts[start:]))
        if metrics.horizontalAdvance(part)<=width:
            return part
    return metrics.elidedText(full, Qt.ElideMiddle, width)


class Destination(Button):
    def __init__(self, slot):
        super().__init__('')
        self.path = None
        self.setObjectName('path')
        self.clicked.connect(slot)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setFixedHeight(40)
        box = layout(self, gap=6)
        box.setContentsMargins(16, 0, 14, 0)
        self.name = QLabel()
        self.name.setObjectName('targetPath')
        self.name.setTextFormat(Qt.PlainText)
        self.name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        arrow = QLabel()
        arrow.setPixmap(glyph('down', LIGHT, 18))
        for child in (self.name,arrow):
            child.setAttribute(Qt.WA_TransparentForMouseEvents)
            box.addWidget(child, 1 if child is self.name else 0)

    def describe(self, path):
        self.path = path
        self.name.setText(short_path(path, self.name.fontMetrics(), max(80,self.width()-56))
                          if path else tr('各自的原文件夹'))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.describe(self.path)


class BatchThumb(QWidget):
    """One unframed thumbnail; keep the queue's existing preflight window."""
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.rows = ()
        self.setFixedSize(78, 56)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        film = self.owner.film
        item = film.item(self.rows[0]) if self.rows else None
        if not item or item.icon().isNull():
            p.drawPixmap(27, 16, glyph('camera', DIM, 24))
        else:
            pix = item.icon().pixmap(QSize(240, 180))
            size = pix.size().scaled(self.size(), Qt.KeepAspectRatioByExpanding)
            target = QRectF(0, 0, size.width(), size.height())
            target.moveCenter(QRectF(self.rect()).center())
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(self.rect()), 10, 10)
            p.setClipPath(clip)
            p.drawPixmap(target, pix, QRectF(pix.rect()))
        p.end()


class RecycleDialog(QDialog):
    """Only an explicit click can start a one-shot job; Esc and Return keep the files."""
    def __init__(self, owner, tickets):
        super().__init__(owner)
        self.setWindowTitle('Rawfold')
        self.setObjectName('recycleReview')
        self.tickets = tickets
        self.job = None
        self.resize(542, 372)
        content = layout(self, vertical=True, gap=12)
        content.setContentsMargins(24, 24, 24, 24)
        self.heading = QLabel(tr('将 {0:,} 张原片移至回收站？',len(tickets)).format(len(tickets)))
        self.heading.setObjectName('title')
        content.addWidget(self.heading)
        note = QLabel(tr('只移动已验证的 RAW，归档和 XMP 不动。请先确认有独立备份。'))
        note.setWordWrap(True)
        note.setObjectName('intro')
        content.addWidget(note)
        files = self.files = QListWidget()
        files.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        files.setFocusPolicy(Qt.StrongFocus)
        files.setAccessibleName(tr('将移至系统回收站的原片完整路径'))
        files.setUniformItemSizes(True)
        files.setTextElideMode(Qt.ElideMiddle)
        files.setSelectionMode(QListWidget.NoSelection)
        for t in tickets:
            item = QListWidgetItem(t.source.name+'    '+str(t.source.parent))
            item.setToolTip(str(t.source))
            item.setData(Qt.AccessibleTextRole, str(t.source))
            files.addItem(item)
        content.addWidget(files, 1)
        self.status = QLabel(tr('确认后再次核对。移入回收站不会立即释放磁盘空间。'))
        self.status.setObjectName('plain')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        content.addWidget(self.status)
        actions = layout(gap=10)
        actions.addStretch()
        self.keep = button(tr('保留原片'), self.reject, 'secondary')
        self.keep.setFixedSize(max(120,self.keep.sizeHint().width()), 44)
        self.keep.setDefault(True)
        self.keep.setFocus()
        actions.addWidget(self.keep)
        self.confirm = button(tr('移至回收站'), self.begin, 'recycle')
        self.confirm.setAutoDefault(False)
        self.confirm.setFixedSize(148, 44)
        actions.addWidget(self.confirm)
        content.addLayout(actions)

    def begin(self):
        owner = self.parentWidget()
        if (self.job or owner.worker or owner.scan or not self.tickets or
                self.tickets is not owner.recyclePlan or not owner.completedMode.startswith('pack')):
            return
        self.confirm.setEnabled(False)
        self.confirm.hide()
        self.keep.setText(tr('停止'))
        self.heading.setText(tr('正在核对本批原片'))
        self.job = recycle.RecycleJob(self.tickets)
        self.job.progress.connect(self.progress)
        self.job.finished.connect(self.accept)
        self.job.start()

    def progress(self, phase, i):
        self.heading.setText(phase)
        self.files.scrollToItem(self.files.item(i))
        self.status.setText(f'{i+1:,} / {len(self.tickets):,}   ·   '+self.tickets[i].source.name)

    def reject(self):
        if self.job:
            self.job.requestInterruption()
            self.keep.setEnabled(False)
            self.keep.setText(tr('正在停止'))
        else:
            super().reject()


class BatchView(QWidget):
    """The entire default workflow fits here. Only the disclosure opens the list."""
    def __init__(self, owner):
        super().__init__()
        self.setObjectName('batch')
        self.owner = owner
        shell = layout(self, vertical=True, gap=0)
        shell.setContentsMargins(26, 0, 26, 26)
        inner = QWidget()
        inner.setMaximumWidth(670)
        surround = layout(gap=0)
        shell.addLayout(surround)
        surround.addStretch(1)
        surround.addWidget(inner, 100)
        surround.addStretch(1)
        inner.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        main = layout(inner, vertical=True, gap=0)
        main.addStretch(2)
        summary = layout(gap=12)
        main.addLayout(summary)
        self.thumb = BatchThumb(owner)
        summary.addWidget(self.thumb)
        caption = layout(vertical=True, gap=2)
        summary.addLayout(caption, 1)
        self.title = text('batchTitle')
        self.meta = text('batchMeta')
        caption.addStretch()
        caption.addWidget(self.title)
        caption.addWidget(self.meta)
        caption.addStretch()
        self.add = button('', self.add_menu, 'append', 'plus')
        self.files = button(tr('文件明细'), self.open_files, 'quiet', 'right')
        self.files.setLayoutDirection(Qt.RightToLeft)
        self.files.setFixedHeight(36)
        self.add.setFixedSize(36,36)
        self.add.setAccessibleName(tr('继续添加文件或文件夹'))
        self.add.setToolTip(tr('继续添加文件或文件夹'))
        summary.addWidget(self.add)
        summary.addWidget(self.files)
        # Keep the summary, settings and action stationary when conflicts appear.
        main.addSpacing(20)

        self.options = QWidget()
        self.options.setObjectName('options')
        self.options.setAttribute(Qt.WA_StyledBackground)
        main.addWidget(self.options)
        opts = layout(self.options, vertical=True, gap=0)
        self.level, first = row(opts)
        self.levelIcon = QLabel()
        first.addWidget(self.levelIcon)
        description = layout(vertical=True, gap=2)
        description.addStretch()
        first.addLayout(description, 1)
        self.levelTitle = QLabel(tr('无损压缩'))
        self.levelTitle.setObjectName('setting')
        description.addWidget(self.levelTitle)
        self.hint = text('helper')
        description.addWidget(self.hint)
        description.addStretch()
        self.segment = TabStrip(motion_enabled, preset=True)
        self.segment.setFixedHeight(40)
        self.segment.setAccessibleName(tr('无损压缩方式'))
        levels = layout(self.segment, gap=0)
        levels.setContentsMargins(3, 3, 3, 3)
        self.presets = {}
        for key, original in owner.cards.items():
            choice = button(original.text(), original.click, 'level')
            choice.setCheckable(True)
            choice.setFixedSize(92, 34)
            choice.setToolTip(original.toolTip())
            choice.setAccessibleDescription(original.toolTip())
            levels.addWidget(choice)
            self.presets[key] = choice
        first.addWidget(self.segment)
        self.divider = QLabel()
        self.divider.setObjectName('line')
        self.divider.setFixedHeight(1)
        opts.addWidget(self.divider)
        self.place, to = row(opts)
        folder = QLabel()
        folder.setPixmap(glyph('folder', LIGHT, 20))
        to.addWidget(folder)
        target = QLabel(tr('保存位置'))
        target.setObjectName('setting')
        to.addWidget(target)
        self.folder = Destination(self.location_menu)
        to.addWidget(self.folder, 1)
        self.emptySpace = QWidget()
        to.addWidget(self.emptySpace, 1)
        actions = layout(gap=0)
        to.addLayout(actions)
        self.picker = button(tr('选择文件夹'), owner.change_dest, 'chooseTarget')
        self.picker.setFixedSize(146, 40)
        self.picker.setToolTip(tr('选择归档或还原的保存位置，不会立即开始'))
        self.picker.setAccessibleName(tr('选择保存位置'))
        actions.addWidget(self.picker)
        self.destMenu = button('', self.location_menu, 'whereMenu')
        self.destMenu.setIcon(icon('down', '#26180d'))
        self.destMenu.setIconSize(QSize(18, 18))
        self.destMenu.setFixedSize(44, 40)
        self.destMenu.setAccessibleName(tr('其他保存位置'))
        self.destMenu.setToolTip(tr('其他保存位置，包括原文件旁'))
        actions.addWidget(self.destMenu)

        self.outcome = QWidget()
        self.outcome.setObjectName('outcome')
        self.outcome.setAttribute(Qt.WA_StyledBackground)
        self.outcome.setFixedHeight(135)
        main.addWidget(self.outcome)
        result = layout(self.outcome, vertical=True, gap=12)
        result.setContentsMargins(0, 0, 0, 0)
        result.addStretch()
        top = layout()
        result.addLayout(top)
        self.stage = text('stage')
        self.amount = QLabel()
        self.amount.setObjectName('amount')
        # Tabular figures have no descender; centre the ink, not the line box.
        self.amount.setContentsMargins(0, 0, 0, 3)
        top.addWidget(self.stage, 1)
        top.addWidget(self.amount)
        self.meter = QProgressBar()
        self.meter.setRange(0, 1000)
        self.meter.setFixedHeight(6)
        self.meter.setAccessibleName(tr('整批处理进度，包括失败和跳过项'))
        self.meter.setTextVisible(False)
        result.addWidget(self.meter)
        owner.progress.valueChanged.connect(self.meter.setValue)
        self.location = text('batchMeta')
        result.addWidget(self.location)
        result.addStretch()

        self.feedback = layout(gap=8)
        main.addLayout(self.feedback)
        self.notice = text('notice')
        self.notice.setFixedHeight(32)
        self.feedback.addWidget(self.notice, 1)
        self.saved = button('', owner.next_task, 'quiet')
        self.feedback.addWidget(self.saved)
        bottom = layout(gap=0)
        main.addLayout(bottom)
        self.badge = QLabel()
        bottom.addWidget(self.badge)
        bottom.addSpacing(6)
        self.policy = button('', self.source_policy, 'policy', 'down')
        self.policy.setLayoutDirection(Qt.RightToLeft)
        self.policy.setFixedHeight(36)
        bottom.addWidget(self.policy)
        self.assurance = text('assurance')
        self.assurance.setContentsMargins(6,0,0,0)
        bottom.addWidget(self.assurance, 1)
        self.next = button(tr('下一批'), owner.start_over, 'secondary')
        bottom.addWidget(self.next)
        bottom.addSpacing(12)
        self.primary = button('', self.act, 'mainAction')
        bottom.addWidget(self.primary)
        main.addStretch(1)
        self.set_reading(owner.reading)

    def set_reading(self, large):
        height = 52 if large else 48
        option_width = 100 if large else 92
        column = 2*option_width+6  # same left and right edges through all states
        self.outcome.setFixedHeight(145 if large else 135)
        self.title.setFixedHeight(32 if large else 28)
        self.meta.setFixedHeight(24 if large else 21)
        self.hint.setFixedHeight(24 if large else 21)
        self.primary.setFixedSize(column, height)
        side = 22 if large else 20
        self.primary.setIconSize(QSize(side, side))
        self.next.setFixedSize(118 if large else 106, height)
        for choice in self.presets.values():
            choice.setFixedWidth(option_width)
        self.picker.setFixedWidth(column-self.destMenu.width())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.owner.paths:
            self.render_batch()

    def folder_caption(self):
        w = self.owner
        self.folder.describe(w.folder)
        full = str(w.folder) if w.folder else tr('各自的原文件夹')
        self.folder.setToolTip(full+'\n'+w.diskLine.text())
        self.folder.setAccessibleName(tr('保存位置：')+full)
        self.folder.setAccessibleDescription(w.diskLine.text())

    def location_menu(self):
        w = self.owner
        if w.worker or w.scan or w.completedMode:
            return
        b = self.sender()
        menu = QMenu(self)
        choose = menu.addAction(icon('folder'), tr('更换文件夹…') if w.destChosen else tr('选择文件夹…'))
        near = menu.addAction(tr('保存在每张原文件旁'))
        near.setCheckable(True)
        near.setChecked(w.samePlace.isChecked())
        menu.addSeparator()
        copy = menu.addAction(tr('复制完整路径')) if w.folder and w.destChosen else None
        clear = menu.addAction(tr('取消保存位置'))
        clear.setEnabled(w.destChosen)
        hint = menu.sizeHint()
        picked = menu.exec(b.mapToGlobal(QPoint(b.width()-hint.width(), -hint.height()-4)))
        if picked == choose:
            w.change_dest()
        elif picked == near:
            w.samePlace.click()
        elif copy and picked == copy:
            self.clipboard_path()
        elif picked == clear:
            w.set_dest(None, chosen=False)
        menu.deleteLater()

    def clipboard_path(self):
        from PySide6.QtWidgets import QApplication
        if self.owner.folder:
            QApplication.clipboard().setText(str(self.owner.folder))

    def source_policy(self):
        w = self.owner
        if w.worker or w.scan or not w.action.currentData().startswith('pack'):
            return
        if not w.completedMode:
            menu = QMenu(self)
            keep = menu.addAction(tr('保留原片'))
            ask = menu.addAction(tr('整批验证后再确认移至回收站'))
            for action, checked in ((keep, not w.askRecycle), (ask, w.askRecycle)):
                action.setCheckable(True)
                action.setChecked(checked)
            ask.setEnabled(w.can_review_originals())
            choice = menu.exec(self.policy.mapToGlobal(QPoint(0, -menu.sizeHint().height()-4)))
            if choice == keep or choice == ask:
                w.askRecycle = choice == ask and ask.isEnabled()
                self.render_batch()
            menu.deleteLater()
            return
        if not w.recyclePlan:
            return
        review = RecycleDialog(w, w.recyclePlan)
        if w.testAttribute(Qt.WA_DontShowOnScreen):
            review.setAttribute(Qt.WA_DontShowOnScreen)
        review.exec()
        if review.job:
            review.job.wait()
            w.record_recycle(review.job)
        else:
            w.recyclePlan = ()
            w.recycleNote = tr('原片已保留')
            self.render_batch()
        review.deleteLater()

    def add_menu(self):
        w = self.owner
        menu = QMenu(self)
        folder = menu.addAction(icon('folder'), tr('添加文件夹…'))
        files = menu.addAction(icon('plus'), tr('添加文件…'))
        menu.addSeparator()
        recursive = menu.addAction(tr('包含子文件夹'))
        recursive.setCheckable(True)
        recursive.setChecked(w.recursive)
        menu.addSeparator()
        clear = menu.addAction(tr('清空本批，不删除文件'))
        choice = menu.exec(self.add.mapToGlobal(self.add.rect().bottomLeft()))
        if choice == folder:
            w.choose_folder()
        elif choice == files:
            w.choose()
        elif choice == recursive:
            w.include.setChecked(recursive.isChecked())
        elif choice == clear:
            w.ask_clear()
        menu.deleteLater()

    def open_files(self):
        w = self.owner
        w.show_files()
        if w.completedMode and w.problems:
            w.jump_failure()
        elif not w.worker and w.batchSkipped:
            # Reveal the first conflict without changing the user's processing scope.
            row = next((i for i in w.selection() if i in w.problems), None)
            if row is not None:
                w.select(row)
                w.table.scrollToItem(w.table.item(row, 0))

    def act(self):
        w = self.owner
        if w.scan:
            return
        if w.completedMode:
            if w.problems:
                w.prepare_missing()
            elif w.outputs:
                w.next_task()
            else:
                self.open_files()
        elif w.worker:
            w.start()
        elif not w.batchReady:
            self.open_files()
        elif w.action.currentData() != 'verify' and not w.destChosen:
            return
        elif w.destinationError:
            w.change_dest()
        else:
            w.start()

    def primary_action(self, title, *, enabled=True, stop=False, art=None):
        b = self.primary
        b.setText(title)
        b.setAccessibleName(title)
        b.setEnabled(enabled and not self.owner.scan)
        # Long batch counts take precedence over decorative icons.
        side = b.iconSize().width()
        if b.fontMetrics().horizontalAdvance(title)+side+8 > b.width()-32:
            art = None
        b.setIcon(icon(art, '#20160c' if b.isEnabled() else DIM, side) if art else QIcon())
        style(b, 'stop', stop)

    def render_batch(self):
        w = self.owner
        mode = w.action.currentData()
        packing = mode.startswith('pack')
        finished, busy = bool(w.completedMode), bool(w.worker)
        planning = not (busy or finished)
        self.options.setVisible(planning and not w.scan)
        self.options.setEnabled(not w.scan)
        self.outcome.setVisible(not planning)
        self.feedback.setContentsMargins(0, 0, 0, 0 if planning else 6)
        self.add.setVisible(planning)
        self.add.setEnabled(not w.scan)
        self.files.setEnabled(not w.scan)
        wide = self.width()>=610 and not w.batchSkipped
        self.add.setText(tr(' 添加') if wide else '')
        self.add.setFixedWidth((84 if w.reading else 78) if wide else 36)
        self.files.setText(tr('文件明细 ') if not finished else tr('查看明细 '))
        partial = finished and bool(w.problems)
        style(self.title,'warning',partial)
        self.saved.setVisible(partial and bool(w.outputs))
        self.primary.setToolTip(w.retry_hint() if partial else '')
        self.primary.setAccessibleDescription(self.primary.toolTip())
        self.next.setVisible(finished)
        self.notice.setText('')
        style(self.title,'filename',planning and len(w.batchName)>18)
        self.meter.setValue(w.progress.value())
        self.badge.setPixmap(glyph('verify' if packing or mode=='verify' else mode, AMBER if partial else MINT if packing else DIM, 20))
        if planning:
            self.plan(mode, packing)
        else:
            self.result(mode, packing, busy)
        # A preference is not permission. Keep the original until the review
        # dialog is explicitly confirmed, and never offer it for a partial set.
        pick = planning and packing and w.can_review_originals()
        review = bool(finished and packing and w.recyclePlan)
        self.policy.setVisible(pick or review)
        if pick or review:
            self.policy.setEnabled(not w.scan)
            self.policy.setText(tr('移至回收站…') if review else
                                tr('验证后可移至回收站') if w.askRecycle else tr('归档后保留原片'))
            self.policy.setIcon(QIcon() if review else icon('down', LIGHT, 18))
            self.policy.setToolTip(tr('确认哪些 RAW 移至回收站，XMP 不移动') if review else
                                   tr('仅本批有效，需整批归档并验证通过后再次确认。筛选、跳过或停止时保留原片。'))
            style(self.policy,'review',review)
            self.assurance.setText('')
        elif finished and packing and w.recycleNote:
            self.assurance.setText(w.recycleNote)
            self.assurance.setToolTip(w.recycleNote)
        if review and not self.notice.original:
            self.notice.setText(tr('原片仍在原处，移至回收站前需要确认'))
        if not w.omitted.isHidden():
            self.notice.setText('   ·   '.join(filter(None, [self.notice.original, tr('上一批另有 {0:,} 张未归档，请保留原片').format(w.missed)])))
        if w.batchMessage and (finished or (planning and not (w.batchSkipped or w.destinationError or w.wrongType))):
            self.notice.setText(w.batchMessage)
        warn = (finished and bool(w.problems)) or (planning and w.batchSkipped > 0)
        name = 'alert' if warn else 'quiet'
        if self.files.objectName() != name:
            self.files.setObjectName(name)
            self.files.style().unpolish(self.files)
            self.files.style().polish(self.files)
        self.files.setIcon(icon('right', '#ffca94' if warn else LIGHT, 18))
        # Space for one line is always reserved above the action bar.
        self.notice.setAccessibleName(self.notice.original)
        self.title.setAccessibleName(self.title.original)
        self.meta.setAccessibleName(self.meta.original)
        style(self.notice,'quiet',review or (finished and not partial and not w.batchMessage and w.omitted.isHidden())
              or (planning and not (w.destinationError or w.wrongType or w.batchSkipped)))
        self.thumb.update()

    def plan(self, mode, packing):
        w = self.owner
        n, size, xmp, skipped = w.batchReady, w.inputBytes, w.inputXmp, w.batchSkipped
        scoped = w.filtered() or bool(w.unchecked)
        self.thumb.rows = w.coverRows
        self.title.setText(w.batchName)
        count = n + skipped
        quantity = len(w.paths) if scoped else count
        noun = tr('张',quantity) if packing else tr('份归档',quantity)
        scope = f'{count:,} / {len(w.paths):,} {noun}' if scoped else tr('共 {0:,} {1}').format(count, noun) if skipped else f'{count:,} {noun}'
        tags = [scope, w.pretty_size(size)]
        if xmp:
            tags.append(tr('{0:,} 份 XMP').format(xmp))
        if scoped:
            self.notice.setText(tr('仅处理筛选范围内已勾选的文件') if w.filtered() else tr('仅处理已勾选的文件，可在文件明细中调整'))
        elif packing and not skipped and (not xmp or self.width()>=608):
            tags.append(w.batchTypes)
        sep = '  ·  ' if self.width()>=610 and not xmp else ' · '
        if count:
            # Fit whole units. Never display a byte total like “32.…B”.
            compact = [f'{count:,} / {quantity:,}' if scoped else f'{count:,} {noun}', w.pretty_size(size)]
            self.meta.setText(sep.join(filter(None,tags)), (
                ' · '.join(compact+([f'XMP {xmp:,}'] if xmp else [])), ' · '.join(compact),
                f'{count:,} · '+w.pretty_size(size)))
        else:
            self.meta.setText(tr('打开文件明细，调整筛选或勾选照片'))
        generic = packing and not w.batchHint.isHidden()
        writes = mode != 'verify'
        self.place.setVisible(writes)
        self.divider.setVisible(writes)
        self.folder.setVisible(w.destChosen)
        for item in (self.picker, self.destMenu, self.emptySpace):
            item.setVisible(not w.destChosen)
        self.picker.setEnabled(not w.scan)
        self.destMenu.setEnabled(not w.scan)
        self.level.setFixedHeight((80 if w.reading else 74) if writes else 90)
        self.place.setFixedHeight(64 if w.reading else 60)
        self.segment.setVisible(packing and not w.choices.isHidden())
        self.levelIcon.setPixmap(glyph('sliders' if packing else mode, LIGHT, 20))
        if packing:
            self.levelTitle.setText(tr('通用封装') if generic and w.choices.isHidden() else tr('无损压缩'))
            self.hint.setText(tr('文件不一定变小') if generic and w.choices.isHidden()
                              else tr('更省空间，耗时稍长') if mode=='pack-refine'
                              else tr('处理更快，适合大批量'))
        else:
            self.levelTitle.setText({'verify':tr('只读校验'), 'unpack':tr('还原原片'), 'preview':tr('导出预览')}[mode])
            self.hint.setText({'verify':tr('解码并核对 SHA-256，无需原片'),
                               'unpack':tr('恢复 RAW 和随附的 XMP 边车'),
                               'preview':tr('另存全尺寸机内预览，不含 RAW')}[mode])
        self.hint.setToolTip(w.batchHint.text() if generic else w.description.text() if packing else w.detail.text())
        for key, b in self.presets.items():
            b.setChecked(key == mode)
            if key == mode:
                self.segment.move_to(b)
        if w.destChosen:
            self.folder_caption()
        warnings = [self.notice.original] if self.notice.original else []
        if w.retrying:
            warnings = [tr('仅勾选未完成项，请重新选择保存位置') if writes and not w.destChosen else
                        tr('仅重试勾选项，不重复处理已完成的文件')]
        if skipped:
            reason = tr('{0}，').format(w.skipLabel) if w.skipLabel else ''
            self.files.setText(tr('{0:,} 项{1}将跳过 ').format(skipped, reason))
            if w.skipLabel==tr('重名'):
                warnings = [tr('重名，可更换保存位置')+'  ·  '+w.skipName]
        if generic and not w.choices.isHidden():
            warnings.append(w.batchHint.text().split(tr('。'))[0])
        if w.skippedInfo and packing:
            warnings.append(tr('已忽略：')+w.skippedInfo)
        if warnings:
            self.notice.setText('   ·   '.join(warnings), (warnings[0],))
        elif w.destChosen and writes and n and not w.waitingCheck:
            self.notice.setText(w.diskLine.text())
        if w.destinationError or w.wrongType:
            self.notice.setText(w.destinationError or w.status.text())
        self.assurance.setText((tr('仅处理部分，保留原片') if scoped or skipped else tr('逐张验证，保留原片'))
                               if packing else tr('不改动归档') if mode=='verify' else tr('不覆盖已有文件'))
        self.assurance.setToolTip(w.diskLine.text() if w.destChosen and mode!='verify' else w.safety.text())
        art = 'import' if packing else mode
        if w.waitingCheck:
            self.primary_action(tr('正在检查…'), enabled=False)
        elif not n:
            self.primary_action(tr('查看原因') if skipped else tr('查看文件明细'))
        elif w.destinationError:
            self.primary_action(tr('更换保存位置…'))
        elif writes and not w.destChosen:
            verb = tr('归档') if packing else tr('还原') if mode=='unpack' else tr('导出')
            self.primary_action(tr('{0} {1:,} {2}').format(verb,n,tr('张',n) if packing else tr('份',n)), enabled=False, art=art)
        else:
            title = w.go.text().strip()
            if not packing and title.endswith(' 张'):
                title = title[:-2]+' 份'
            if skipped and packing:
                title = tr('归档其余 {0:,} 张').format(n)
            self.primary_action(title, enabled=w.go.isEnabled(), art=art)

    def result(self, mode, packing, busy):
        w = self.owner
        rows = w.jobRows or ()
        total, done = len(rows), len(w.outputs)
        verb = tr('归档') if packing else {'verify':tr('校验'), 'unpack':tr('还原'), 'preview':tr('导出')}[mode]
        if busy:
            self.thumb.rows = (w.active,) if w.active>=0 else w.coverRows
        elif done<total:
            self.thumb.rows = tuple(islice((i for i in rows if i not in w.outputs),3))
        else:
            self.thumb.rows = rows[:3]
        self.amount.setText(f'{done:,} / {total:,}')
        style(self.amount, 'tone', 'normal')
        self.amount.setVisible(busy or packing or done<total)
        self.meter.setVisible(busy)
        if busy:
            self.title.setText(w.running_title() if w.go.isEnabled() else tr('完成当前文件后停止'))
            phase = {'encode':tr('压缩中'), 'restore':tr('还原检查'), 'compare':tr('逐字节比对'), 'passed':tr('验证通过')}.get(w.phase)
            name = w.paths[w.active].name if w.active>=0 else tr('准备中…')
            self.meta.setText((phase+'  ·  ' if phase else '')+name)
            self.stage.setText(tr('整批进度'))
            self.amount.setText(f'{w.processed:,} / {total:,}')
            verified = tr('已验证 {0:,} 张').format(done) if packing else tr('成功 {0:,}').format(done)
            self.location.setText(verified+'    ·    '+w.liveStats.text())
            self.assurance.setText(tr('移动原片前会再次确认') if packing and w.askRecycle and w.worker.recycle else
                                   tr('停止后保留已完成的文件'))
            self.primary_action(tr('完成本张后停止') if w.go.isEnabled() else tr('正在收尾…'), enabled=w.go.isEnabled(), stop=True)
            return
        missed = total-done
        if missed:
            self.incomplete(mode,packing,verb,missed)
            return
        if packing:
            self.title.setText(tr('已归档并验证 {0:,} 张').format(done),(tr('已验证 {0:,} 张').format(done),))
        elif mode=='preview':
            self.title.setText(tr('已导出 {0:,} 张预览').format(done))
        else:
            self.title.setText((tr('已校验 {0:,} 份归档') if mode=='verify' else tr('已还原 {0:,} 份归档')).format(done))
        if packing:
            before, after = w.matchedBytes, w.packedBytes
            change = tr('节省 ') if before>=after else tr('增加 ')
            self.meta.setText(w.pretty_size(before)+' → '+w.pretty_size(after))
            self.stage.setText(change+w.pretty_size(abs(before-after)))
            self.amount.setText(w.savings.text())
            style(self.amount, 'tone', 'good' if before>=after else 'warn')
        else:
            self.meta.setText(w.batchName)
            if mode=='unpack':
                sidecars = sum(w.xmpCounts.get(i, 0) for i in w.outputs)
                stage = tr('同时还原 {0:,} 份 XMP').format(sidecars) if sidecars else tr('已另存 RAW，未覆盖原文件')
            else:
                stage = tr('归档内置的 SHA-256 一致') if mode=='verify' else tr('导出的预览不含 RAW 数据')
            self.stage.setText(stage)
        if mode!='verify':
            path = (short_path(w.folder, self.location.fontMetrics(), self.location.width()-80)
                    if w.folder else tr('各原文件旁'))
            self.location.setText(tr('保存至  ')+path)
            self.location.setToolTip(str(w.folder or tr('各原文件旁')))
        else:
            self.location.setText(tr('仅校验，不写入文件'))
        self.assurance.setText(tr('原片未改动') if packing else tr('原文件未改动'))
        outside=len(w.paths)-total
        if outside:
            self.notice.setText(tr('另有 {0:,} 项不在本次范围内').format(outside))
        self.primary_action(tr('还原已通过的文件…') if mode=='verify' else tr('打开文件夹'),
                            art='folder' if mode!='verify' else None)

    def incomplete(self,mode,packing,verb,missed):
        w=self.owner
        failed=missed-len(w.jobSkipped)-len(w.jobUntouched)
        self.title.setText(tr('已停止') if w.jobStopped else verb+tr('未完成'))
        self.files.setText(tr('查看原因'))
        self.saved.setText(tr('还原已通过的文件…') if mode=='verify' else tr('打开文件夹'))
        counts=[]
        if failed:counts.append(tr('失败 {0:,} 项').format(failed))
        if w.jobSkipped:counts.append(tr('跳过 {0:,} 项').format(len(w.jobSkipped)))
        if w.jobUntouched:counts.append(tr('未处理 {0:,} 项').format(len(w.jobUntouched)))
        self.meta.setText('  ·  '.join(counts),(' · '.join(counts),))
        self.stage.setText(tr('已归档并验证') if packing else tr('已完成'))
        self.assurance.setText(tr('请保留原片') if packing else tr('请保留原归档'))
        if packing and w.outputs:
            before,after=w.matchedBytes,w.packedBytes
            delta=tr('节省 ') if before>=after else tr('增加 ')
            self.location.setText(w.pretty_size(before)+' → '+w.pretty_size(after)+'    ·    '+delta+w.savings.text())
        else:
            self.location.setText(tr('没有成功的文件') if not w.outputs else w.batchName)
        if missed==1:
            i=self.thumb.rows[0]
            reason=w.table.item(i,2).text()
            self.notice.setText(w.paths[i].name+'  ·  '+reason,(reason,))
        else:
            self.notice.setText(tr('仅重新选择未完成项，不会覆盖已有文件'))
        self.primary_action(w.retry_label(), art='reset')
