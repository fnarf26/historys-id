"""Action bar bawah: jumlah foto terpilih, batalkan pilihan, dan Buat Folder Foto Terpilih."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from wedpick.config.constants import APP_DISPLAY_NAME
from wedpick.ui.icons import load_svg_icon
from wedpick.ui.theme import ThemePalette


class ActionBar(QFrame):
    """Bilah aksi bawah untuk mengelola foto terpilih."""

    clear_selection_requested = Signal()
    export_requested = Signal()

    def __init__(self, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ActionBar")
        self.setFixedHeight(64)

        self._palette = palette
        self._selected_count = 0

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 10, 20, 10)
        layout.setSpacing(12)

        # Kiri: Status Pilihan
        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(2)
        info_col.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self._count_label = QLabel("0 foto terpilih", self)
        self._count_label.setObjectName("SelectedCountLabel")

        self._hint_label = QLabel(
            f"Foto asli selalu aman — {APP_DISPLAY_NAME} hanya menyalin file terpilih",
            self,
        )
        self._hint_label.setObjectName("SelectedSubLabel")

        info_col.addWidget(self._count_label)
        info_col.addWidget(self._hint_label)
        layout.addLayout(info_col, 1)

        # Kanan: Tombol Aksi
        self._clear_btn = QPushButton("Batalkan Pilihan", self)
        self._clear_btn.setProperty("variant", "ghost")
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.setEnabled(False)
        self._clear_btn.clicked.connect(self.clear_selection_requested.emit)

        self._export_btn = QPushButton("Buat Folder Foto Terpilih", self)
        self._export_btn.setProperty("variant", "primary")
        self._export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_btn.setMinimumHeight(38)
        self._export_btn.setEnabled(False)
        self._export_btn.clicked.connect(self.export_requested.emit)

        layout.addWidget(self._clear_btn, 0)
        layout.addWidget(self._export_btn, 0)

        self.apply_palette(palette)

    def set_selected_count(self, count: int) -> None:
        self._selected_count = max(0, count)
        self._count_label.setText(f"{self._selected_count:,} foto terpilih")
        has_selection = self._selected_count > 0
        self._clear_btn.setEnabled(has_selection)
        self._export_btn.setEnabled(has_selection)
        self._update_export_icon()

    def set_status_hint(self, text: str) -> None:
        self._hint_label.setText(text)

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._update_export_icon()

    def _update_export_icon(self) -> None:
        icon_color = self._palette.primary_text if self._export_btn.isEnabled() else self._palette.text_muted
        self._export_btn.setIcon(load_svg_icon("export_folder", size=16, color=icon_color))
