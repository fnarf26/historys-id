"""Panel kiri: pemilihan folder, input daftar nama file, tombol pencarian, dan ringkasan hasil."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from wedpick.core.search_engine import parse_query_tokens
from wedpick.ui.icons import load_svg_icon
from wedpick.ui.theme import ThemePalette


class _StatMiniCard(QFrame):
    """Kartu ringkasan angka kecil (Ditemukan / Duplikat / Tidak Ditemukan) yang dapat diklik."""

    clicked = Signal()

    def __init__(self, label: str, tone: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("statCard", "true")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(2)

        self._value_label = QLabel("0", self)
        self._value_label.setProperty("statValue", tone)
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self._caption_label = QLabel(label, self)
        self._caption_label.setProperty("statLabel", "true")
        self._caption_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(self._value_label)
        layout.addWidget(self._caption_label)

    def set_value(self, value: int) -> None:
        self._value_label.setText(f"{value:,}")

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class LeftPanel(QFrame):
    """Panel kontrol utama di sisi kiri area kerja."""

    select_folder_requested = Signal()
    rescan_requested = Signal()
    search_requested = Signal(list)
    filenames_count_changed = Signal(int)
    summary_filter_clicked = Signal(str)

    def __init__(self, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("LeftPanel")
        self.setMinimumWidth(310)
        self.setMaximumWidth(460)

        self._palette = palette
        self._has_folder = False

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 12, 16)
        root.setSpacing(12)

        # === 1. Kartu Pemilihan Folder ===
        folder_card = QFrame(self)
        folder_card.setProperty("card", "true")
        folder_layout = QVBoxLayout(folder_card)
        folder_layout.setContentsMargins(14, 14, 14, 14)
        folder_layout.setSpacing(10)

        folder_header = QHBoxLayout()
        folder_header.setContentsMargins(0, 0, 0, 0)
        folder_title = QLabel("Folder Foto", folder_card)
        folder_title.setObjectName("SectionTitle")

        self._photo_count_badge = QLabel("0 foto", folder_card)
        self._photo_count_badge.setObjectName("StatBadge")

        folder_header.addWidget(folder_title)
        folder_header.addStretch(1)
        folder_header.addWidget(self._photo_count_badge)
        folder_layout.addLayout(folder_header)

        self._folder_path_label = QLabel("Pilih folder utama yang berisi koleksi foto wedding.", folder_card)
        self._folder_path_label.setObjectName("MonoPathLabel")
        self._folder_path_label.setWordWrap(True)
        folder_layout.addWidget(self._folder_path_label)

        self._scan_progress = QProgressBar(folder_card)
        self._scan_progress.setRange(0, 0)
        self._scan_progress.setTextVisible(False)
        self._scan_progress.hide()
        folder_layout.addWidget(self._scan_progress)

        folder_actions = QHBoxLayout()
        folder_actions.setContentsMargins(0, 0, 0, 0)
        folder_actions.setSpacing(6)

        self._select_folder_btn = QPushButton("Pilih Folder Foto", folder_card)
        self._select_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._select_folder_btn.clicked.connect(self.select_folder_requested.emit)

        self._rescan_btn = QPushButton("Pindai Ulang", folder_card)
        self._rescan_btn.setProperty("variant", "ghost")
        self._rescan_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rescan_btn.setToolTip("Pindai ulang folder foto saat ini")
        self._rescan_btn.hide()
        self._rescan_btn.clicked.connect(self.rescan_requested.emit)

        folder_actions.addWidget(self._select_folder_btn, 1)
        folder_actions.addWidget(self._rescan_btn, 0)
        folder_layout.addLayout(folder_actions)

        root.addWidget(folder_card, 0)

        # === 2. Kartu Input Daftar Nama File ===
        input_card = QFrame(self)
        input_card.setProperty("card", "true")
        input_card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        input_layout = QVBoxLayout(input_card)
        input_layout.setContentsMargins(14, 14, 14, 14)
        input_layout.setSpacing(10)

        input_header = QHBoxLayout()
        input_header.setContentsMargins(0, 0, 0, 0)
        input_header.setSpacing(6)

        input_title = QLabel("Daftar Nama File", input_card)
        input_title.setObjectName("SectionTitle")

        self._line_count_label = QLabel("0 nama", input_card)
        self._line_count_label.setObjectName("MutedCaption")

        self._clear_input_btn = QPushButton("Hapus", input_card)
        self._clear_input_btn.setProperty("variant", "ghost")
        self._clear_input_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_input_btn.setToolTip("Hapus seluruh daftar nama file")
        self._clear_input_btn.setEnabled(False)
        self._clear_input_btn.clicked.connect(self.clear_filenames)

        input_header.addWidget(input_title)
        input_header.addWidget(self._line_count_label)
        input_header.addStretch(1)
        input_header.addWidget(self._clear_input_btn)
        input_layout.addLayout(input_header)

        self._filenames_edit = QPlainTextEdit(input_card)
        self._filenames_edit.setPlaceholderText(
            "Tempel daftar nama atau nomor foto (satu per baris)\n\n"
            "Format file yang didukung:\n"
            "HISTORYSID32\n"
            "HISTORYS.ID  (2)\n"
            "HISTORYS 1\n"
            "HISTORYS (1)\n\n"
            "Contoh filter (cukup angkanya atau daftar bernomor):\n"
            "1\n"
            "2\n"
            "50. historysid 198"
        )
        self._filenames_edit.textChanged.connect(self._on_text_changed)
        input_layout.addWidget(self._filenames_edit, 1)

        self._search_btn = QPushButton("Cari Foto", input_card)
        self._search_btn.setProperty("variant", "primary")
        self._search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._search_btn.setMinimumHeight(38)
        self._search_btn.setEnabled(False)
        self._search_btn.clicked.connect(self._emit_search)
        input_layout.addWidget(self._search_btn)

        root.addWidget(input_card, 1)

        # === 3. Kartu Ringkasan Hasil Pencarian ===
        summary_card = QFrame(self)
        summary_card.setProperty("card", "true")
        summary_layout = QVBoxLayout(summary_card)
        summary_layout.setContentsMargins(14, 12, 14, 14)
        summary_layout.setSpacing(10)

        summary_title = QLabel("Ringkasan Pencarian", summary_card)
        summary_title.setObjectName("SectionTitle")
        summary_layout.addWidget(summary_title)

        stats_row = QHBoxLayout()
        stats_row.setContentsMargins(0, 0, 0, 0)
        stats_row.setSpacing(8)

        self._stat_found = _StatMiniCard("Ditemukan", "found", summary_card)
        self._stat_duplicate = _StatMiniCard("Duplikat", "duplicate", summary_card)
        self._stat_missing = _StatMiniCard("Tidak Ada", "missing", summary_card)

        self._stat_found.setToolTip("Klik untuk menampilkan semua foto ditemukan")
        self._stat_duplicate.setToolTip("Klik untuk menampilkan foto duplikat")
        self._stat_missing.setToolTip("Klik untuk menampilkan daftar foto tidak ditemukan")

        self._stat_found.clicked.connect(lambda: self.summary_filter_clicked.emit("all"))
        self._stat_duplicate.clicked.connect(lambda: self.summary_filter_clicked.emit("duplicate"))
        self._stat_missing.clicked.connect(lambda: self.summary_filter_clicked.emit("missing"))

        stats_row.addWidget(self._stat_found, 1)
        stats_row.addWidget(self._stat_duplicate, 1)
        stats_row.addWidget(self._stat_missing, 1)
        summary_layout.addLayout(stats_row)

        root.addWidget(summary_card, 0)

        self.apply_palette(palette)

    def get_cleaned_filenames(self) -> list[str]:
        """Mengambil daftar target bersih (tanpa nomor urut depan, spasi berlebih, atau baris kosong)."""
        return parse_query_tokens(self._filenames_edit.toPlainText())

    def clear_filenames(self) -> None:
        self._filenames_edit.clear()

    def set_folder_state(
        self,
        folder_path: str | Path | None,
        total_photos: int | None = None,
        status_note: str | None = None,
    ) -> None:
        """Memperbarui tampilan kartu folder."""
        if folder_path:
            self._has_folder = True
            path_str = str(Path(folder_path))
            self._folder_path_label.setText(status_note if status_note else path_str)
            self._folder_path_label.setToolTip(path_str)
            self._select_folder_btn.setText("Ganti Folder Foto")
            self._rescan_btn.show()
            if total_photos is not None:
                self._photo_count_badge.setText(f"{total_photos:,} foto")
            else:
                self._photo_count_badge.setText("Memindai...")
        else:
            self._has_folder = False
            self._folder_path_label.setText("Pilih folder utama yang berisi koleksi foto wedding.")
            self._folder_path_label.setToolTip("")
            self._select_folder_btn.setText("Pilih Folder Foto")
            self._rescan_btn.hide()
            self._photo_count_badge.setText("0 foto")
        self._refresh_search_button()

    def set_scanning(self, is_scanning: bool, message: str | None = None) -> None:
        self._scan_progress.setVisible(is_scanning)
        self._select_folder_btn.setEnabled(not is_scanning)
        self._rescan_btn.setEnabled(not is_scanning and self._has_folder)
        if message:
            self._folder_path_label.setText(message)
        self._refresh_search_button()

    def update_scan_progress(self, photo_count: int, folder_count: int, current_dir: str) -> None:
        self._photo_count_badge.setText(f"{photo_count:,} foto")
        self._folder_path_label.setText(f"Memindai ({folder_count:,} folder): {current_dir}")

    def set_search_summary(self, found: int, duplicate: int, missing: int) -> None:
        self._stat_found.set_value(found)
        self._stat_duplicate.set_value(duplicate)
        self._stat_missing.set_value(missing)

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._select_folder_btn.setIcon(load_svg_icon("folder", size=16, color=palette.primary))
        self._clear_input_btn.setIcon(load_svg_icon("trash", size=14, color=palette.text_secondary))
        search_icon_color = palette.primary_text if self._search_btn.isEnabled() else palette.text_muted
        self._search_btn.setIcon(load_svg_icon("search", size=16, color=search_icon_color))

    def _on_text_changed(self) -> None:
        names = self.get_cleaned_filenames()
        count = len(names)
        self._line_count_label.setText(f"{count:,} nama")
        self._clear_input_btn.setEnabled(bool(self._filenames_edit.toPlainText()))
        self._refresh_search_button(has_input=bool(names))
        self.filenames_count_changed.emit(count)

    def _refresh_search_button(self, has_input: bool | None = None) -> None:
        if has_input is None:
            has_input = bool(self.get_cleaned_filenames())
        enabled = has_input and not self._scan_progress.isVisible()
        self._search_btn.setEnabled(enabled)
        search_icon_color = self._palette.primary_text if enabled else self._palette.text_muted
        self._search_btn.setIcon(load_svg_icon("search", size=16, color=search_icon_color))

    def _emit_search(self) -> None:
        names = self.get_cleaned_filenames()
        if names:
            self.search_requested.emit(names)
