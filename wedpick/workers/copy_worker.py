"""Worker background Qt untuk menyalin foto terpilih dengan progress bar & pembatalan aman."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from wedpick.core.exporter import export_photos
from wedpick.models.photo import ConflictPolicy, PhotoEntry


class CopyWorker(QThread):
    """Thread penyalinan foto agar antarmuka tetap responsif pada ribuan berkas."""

    progress = Signal(int, int, str)  # completed, total, current_filename
    finished_report = Signal(object)  # ExportReport
    failed = Signal(str)

    def __init__(
        self,
        entries: list[PhotoEntry],
        destination_dir: Path,
        conflict_policy: ConflictPolicy = ConflictPolicy.RENAME,
        preserve_subfolders: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._entries = list(entries)
        self._destination_dir = Path(destination_dir)
        self._conflict_policy = conflict_policy
        self._preserve_subfolders = preserve_subfolders
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            report = export_photos(
                entries=self._entries,
                destination_dir=self._destination_dir,
                conflict_policy=self._conflict_policy,
                preserve_subfolders=self._preserve_subfolders,
                cancel_event=self._cancel_event,
                progress_callback=self._on_progress,
            )
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
            return

        self.finished_report.emit(report)

    def _on_progress(self, completed: int, total: int, filename: str) -> None:
        self.progress.emit(completed, total, filename)
