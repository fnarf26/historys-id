"""Worker background Qt untuk pemindaian folder rekursif tanpa membekukan UI."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from wedpick.core.scanner import ScanCancelledError, scan_folder


class ScanWorker(QThread):
    """Thread pemindaian folder yang melaporkan progres dan hasil PhotoIndex."""

    progress = Signal(int, int, str)  # photos_found, folders_scanned, current_folder
    index_ready = Signal(object)      # PhotoIndex
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, root_folder: Path, parent=None) -> None:
        super().__init__(parent)
        self._root_folder = Path(root_folder)
        self._cancel_event = threading.Event()

    @property
    def root_folder(self) -> Path:
        return self._root_folder

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            index = scan_folder(
                root_folder=self._root_folder,
                cancel_event=self._cancel_event,
                progress_callback=self._on_progress,
            )
        except ScanCancelledError:
            self.cancelled.emit()
            return
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
            return

        if self._cancel_event.is_set():
            self.cancelled.emit()
            return

        self.index_ready.emit(index)

    def _on_progress(self, photo_count: int, folder_count: int, current_dir: str) -> None:
        if not self._cancel_event.is_set():
            self.progress.emit(photo_count, folder_count, current_dir)
