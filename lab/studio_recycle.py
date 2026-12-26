"""One-shot, post-confirmation Windows recycling. No delete or shell-command fallback."""
if __package__:
    from .studio_i18n import tr
else:
    from studio_i18n import tr
import os
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QFile, QThread, Signal

if __package__:
    from .raw_record import is_raw, target_name, read_record, file_times
    from .studio_proof import digest, check_sidecars
else:
    from raw_record import is_raw, target_name, read_record, file_times
    from studio_proof import digest, check_sidecars


def supported():
    return os.name == 'nt' and getattr(QFile, 'supportsMoveToTrash', lambda: False)()


def stamp(path):
    """Bind a receipt to the file object, not only a reusable path."""
    s = path.lstat()
    if (not stat.S_ISREG(s.st_mode) or not s.st_ino or s.st_nlink != 1
            or getattr(s, 'st_file_attributes', 0) & 0x400):
        raise ValueError(tr('不是独立的本地文件'))
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns,
            getattr(s, 'st_birthtime_ns', None), getattr(s, 'st_file_attributes', None))


def try_stamp(path):
    # An ineligible source must not make a normal archive fail.
    try:
        return stamp(path)
    except (ValueError, OSError):
        return None


@dataclass(frozen=True)
class Ticket:
    row: int
    source: Path
    archive: Path
    original: tuple
    published: tuple
    proof: dict


def complete_batch(queue, outputs, proofs):
    """Only called for the active queue, never reconstruct this from a report."""
    if (not queue.recycle or not queue.mode.startswith('pack') or queue.skipped
            or queue.skip or not queue.rows or set(queue.rows) != set(range(len(queue.paths)))
            or set(queue.rows) != outputs.keys() or outputs.keys() != proofs.keys()
            or len(set(outputs.values())) != len(queue.rows)
            or len(set(queue.paths)) != len(queue.rows)):
        return ()
    tickets = []
    for row in queue.rows:
        source, archive, proof = queue.paths[row], outputs[row], proofs[row]
        raw, packed = queue.identities.get(row, (None, None))
        record = proof.get('filesystem') or {}
        if (not raw or not packed or not is_raw(source) or archive.name != target_name(source, 'pack')
                or proof.get('mode') != queue.mode or proof.get('cmp') != 'PASS'
                or record.get('checked') != 'PASS' or record.get('version') not in (1, 2)
                or record.get('filename') != source.name or record.get('source_B') != raw[2]
                or proof.get('source_B') != raw[2] or proof.get('restored_B') != raw[2]
                or proof.get('archive_B') != packed[2] or not proof.get('archive_sha256')
                or not proof.get('source_sha256') or proof['source_sha256'] != proof.get('restored_sha256')
                or proof['source_sha256'] != record.get('source_sha256')
                or proof.get('xmp_checked') != len(record.get('sidecars', ()))):
            return ()
        tickets.append(Ticket(row, source, archive, raw, packed, proof))
    return tuple(tickets)


def local_file(path, source):
    import ctypes as c
    # Don't follow reparse points, including parent junctions. Only fixed local
    # drives are eligible; memory cards, shares and devices are deliberately out.
    if (not path.is_absolute() or len(path.drive) != 2 or ':' in str(path)[2:]
            or '..' in path.parts or c.windll.kernel32.GetDriveTypeW(path.anchor) != 3
            or any(parent.lstat().st_file_attributes & 0x400 for parent in path.parents)
            or path.resolve(strict=True) != path):
        raise ValueError(tr('仅支持本地固定磁盘上的普通文件'))
    if source:
        # Read-only, system, offline and encrypted originals stay in place.
        if path.lstat().st_file_attributes & (1 | 4 | 0x1000 | 0x4000):
            raise ValueError(tr('原片受保护或未保存在本地'))
        # RARC does not store NTFS alternate streams. Refuse even if the
        # default stream compares exactly; do not silently discard extra data.
        from ctypes import wintypes as wt
        class Stream(c.Structure):
            _fields_ = [('size', c.c_longlong), ('name', c.c_wchar * 296)]
        kernel = c.WinDLL('kernel32', use_last_error=True)
        first = kernel.FindFirstStreamW
        first.restype = wt.HANDLE
        entry = Stream()
        h = first(str(path), 0, c.byref(entry), 0)
        if h == wt.HANDLE(-1).value:
            raise ValueError(tr('无法确认原片的数据流'))
        try:
            if (entry.name != '::$DATA' or kernel.FindNextStreamW(wt.HANDLE(h), c.byref(entry))
                    or c.get_last_error() != 38):  # ERROR_HANDLE_EOF
                raise ValueError(tr('原片含未归档的数据流'))
        finally:
            kernel.FindClose(wt.HANDLE(h))


@contextmanager
def hold(path, expected, *, source=False):
    """Deny writes. Only the RAW must allow the Shell's rename to the bin."""
    import ctypes as c
    from ctypes import wintypes as wt
    if stamp(path) != expected:
        raise ValueError(tr('原片或归档已变化'))
    local_file(path, source)
    kernel = c.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.restype = wt.HANDLE
    create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
    # GENERIC_READ, FILE_SHARE_READ (+ FILE_SHARE_DELETE for the RAW),
    # OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT.
    h = create(str(path), 0x80000000, 5 if source else 1, None, 3, 0x00200000, None)
    if h == wt.HANDLE(-1).value:
        raise ValueError(tr('文件正被占用或无法锁定'))
    try:
        if stamp(path) != expected:
            raise ValueError(tr('文件已被替换'))
        yield
    finally:
        kernel.CloseHandle(wt.HANDLE(h))


def to_recycle_bin(ticket):
    # Qt 6.12 Windows uses IFileOperation + FOFX_RECYCLEONDELETE and vetoes
    # non-recycle operations in PreDeleteItem. Never substitute remove/unlink.
    if (not supported() or not is_raw(ticket.source) or stamp(ticket.source) != ticket.original
            or stamp(ticket.archive) != ticket.published):
        raise ValueError(tr('原片变化或回收站不可用'))
    item = QFile(str(ticket.source))
    if not item.moveToTrash():
        raise ValueError(tr('系统未完成移入，请检查原位置和回收站'))
    if not item.fileName() or os.path.lexists(ticket.source):
        raise ValueError(tr('移动结果不明，请检查原位置和回收站'))


class RecycleJob(QThread):
    progress = Signal(str, int)

    def __init__(self, tickets):
        super().__init__()
        self.tickets = tickets
        self.moved = []
        self.problem = ''
        self.uncertain = None

    def run(self):
        if not supported() or not self.tickets:
            self.problem = tr('系统回收站不可用')
            return
        # First check the whole set. A stale last file blocks even the first.
        # Recheck one pair under locks immediately before handing it to Qt.
        # Do not hold thousands of handles or assume the Shell is transactional.
        for moving in (False, True):
            for i, t in enumerate(self.tickets):
                try:
                    self.progress.emit(tr('移至回收站') if moving else tr('重新核对原片和归档'), i)
                    if self.isInterruptionRequested():
                        self.problem = tr('已停止')
                        return
                    with hold(t.archive, t.published), hold(t.source, t.original, source=True):
                        rec = t.proof['filesystem']
                        if (digest(t.archive) != t.proof['archive_sha256']
                                or digest(t.source) != t.proof['source_sha256']
                                or read_record(t.archive) != {k:v for k,v in rec.items() if k!='checked'}
                                or any(rec[k] != v for k,v in file_times(t.source).items())
                                or stamp(t.archive) != t.published or stamp(t.source) != t.original):
                            raise ValueError(tr('文件与核验记录不符'))
                        check_sidecars(t.source, rec, True)
                        if self.isInterruptionRequested():
                            self.problem = tr('已停止')
                            return
                        if moving:
                            self.uncertain = t.row
                            to_recycle_bin(t)
                            self.moved.append(t.row)
                            self.uncertain = None
                except Exception as exc:
                    reason = str(exc) if isinstance(exc, ValueError) else tr('无法重新核对文件')
                    self.problem = t.source.name + ' · ' + reason
                    return
