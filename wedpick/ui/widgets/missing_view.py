"""Tampilan daftar foto tidak ditemukan lengkap dengan salin clipboard & ekspor TXT."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from wedpick.ui.theme import ThemePalette


class MissingFilesView(QFrame):
    """Panel daftar nama file yang tidak ditemukan dalam koleksi foto."""

    exported_txt = Signal(str)  # path file txt hasil ekspor

    def __init__(self, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("card", "true")
        self._palette = palette
        self._missing_names: list[str] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # Header
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)

        self._title_label = QLabel("Daftar Foto Tidak Ditemukan", self)
        self._title_label.setObjectName("SectionTitle")

        self._subtitle_label = QLabel(
            "Nama file di bawah ini tidak ditemukan pada folder foto aktif beserta seluruh subfoldernya.",
            self,
        )
        self._subtitle_label.setObjectName("MutedCaption")
        self._subtitle_label.setWordWrap(True)

        title_col.addWidget(self._title_label)
        title_col.addWidget(self._subtitle_label)

        self._count_badge = QLabel("0 file", self)
        self._count_badge.setObjectName("StatBadge")

        self._copy_btn = QPushButton("Salin Daftar", self)
        self._copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_btn.clicked.connect(self.copy_to_clipboard)

        self._export_btn = QPushButton("Ekspor ke TXT", self)
        self._export_btn.setProperty("variant", "primary")
        self._export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_btn.clicked.connect(self.export_to_txt_dialog)

        header.addLayout(title_col, 1)
        header.addWidget(self._count_badge, 0)
        header.addWidget(self._copy_btn, 0)
        header.addWidget(self._export_btn, 0)
        root.addLayout(header)

        # Daftar nama file tidak ditemukan
        self._list_widget = QListWidget(self)
        self._list_widget.setAlternatingRowColors(False)
        self._list_widget.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        root.addWidget(self._list_widget, 1)

        self.apply_palette(palette)

    @property
    def missing_names(self) -> list[str]:
        return list(self._missing_names)

    def set_missing_names(self, names: list[str]) -> None:
        self._missing_names = list(names)
        self._list_widget.clear()
        for idx, name in enumerate(self._missing_names, start=1):
            item = QListWidgetItem(f"{idx:02d}.   {name}")
            item.setData(Qt.ItemDataRole.UserRole, name)
            self._list_widget.addItem(item)

        count = len(self._missing_names)
        self._count_badge.setText(f"{count:,} file")
        self._copy_btn.setEnabled(count > 0)
        self._export_btn.setEnabled(count > 0)

    def get_plain_text(self) -> str:
        return "\n".join(self._missing_names)

    def copy_to_clipboard(self) -> bool:
        if not self._missing_names:
            return False
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.get_plain_text())
        self._copy_btn.setText("Tersalin ✓")
        QTimer.singleShot(1600, lambda: self._copy_btn.setText("Salin Daftar"))
        return True

    def write_txt_file(self, destination: Path) -> Path:
        """Menyimpan daftar nama file tidak ditemukan ke file TXT (UTF-8)."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        content = self.get_plain_text() + ("\n" if self._missing_names else "")
        destination.write_text(content, encoding="utf-8")
        return destination

    def export_to_txt_dialog(self) -> None:
        if not self._missing_names:
            return
        default_path = str(Path.home() / "foto_tidak_ditemukan.txt")
        chosen, _ = QFileDialog.getSaveFileName(
            self,
            "Simpan Daftar Foto Tidak Ditemukan",
            default_path,
            "Text Files (*.txt);;All Files (*)",
        )
        if not chosen:
            return

        target = Path(chosen)
        if target.suffix.lower() != ".txt":
            target = target.with_suffix(".txt")
        try:
            self.write_txt_file(target)
        except OSError as exc:
            QMessageBox.warning(self, "Gagal Menyimpan Berkas", f"Tidak dapat menulis berkas TXT:\n{exc}")
            return

        self.exported_txt.emit(str(target))
        QMessageBox.information(
            self,
            "Berhasil Diekspor",
            f"Daftar {len(self._missing_names):,} foto tidak ditemukan telah disimpan ke:\n{target}",
        )

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._count_badge.setStyleSheet(
            f"background-color: {palette.error_soft}; color: {palette.error}; "
            f"border-radius: 6px; padding: 3px 8px; font-size: 11px; font-weight: 600;"
        )
        self._list_widget.setStyleSheet(
            f"QListWidget {{ background-color: {palette.surface_alt}; border: 1px solid {palette.border}; "
            f"border-radius: 8px; padding: 6px; font-size: 13px; color: {palette.text_primary}; outline: none; }}"
            f"QListWidget::item {{ padding: 6px 10px; border-radius: 6px; }}"
            f"QListWidget::item:hover {{ background-color: {palette.surface_hover}; }}"
            f"QListWidget::item:selected {{ background-color: {palette.accent_soft}; color: {palette.text_primary}; }}"
        )
