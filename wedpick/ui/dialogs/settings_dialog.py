"""Dialog pengaturan WedPick: tema Light/Dark, ukuran thumbnail, dan informasi sistem."""

from __future__ import annotations

import platform

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from wedpick.config.constants import (
    APP_DISPLAY_NAME,
    APP_VERSION,
    SUPPORTED_IMAGE_EXTENSIONS,
    THEME_DARK,
    THEME_LIGHT,
)
from wedpick.config.settings import AppSettings


class SettingsDialog(QDialog):
    """Dialog preferensi aplikasi yang langsung menerapkan perubahan tema."""

    theme_changed = Signal(str)
    thumbnail_size_changed = Signal(int)

    def __init__(
        self,
        settings: AppSettings,
        current_theme: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Pengaturan — {APP_DISPLAY_NAME}")
        self.setModal(True)
        self.setFixedWidth(450)

        self._settings = settings

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        # === Kartu Tema ===
        theme_card = QFrame(self)
        theme_card.setProperty("card", "true")
        theme_layout = QVBoxLayout(theme_card)
        theme_layout.setContentsMargins(16, 14, 16, 14)
        theme_layout.setSpacing(10)

        theme_title = QLabel("Tampilan & Tema", theme_card)
        theme_title.setObjectName("SectionTitle")
        theme_desc = QLabel("Pilih nuansa warna yang paling nyaman untuk sesi kurasi foto Anda.", theme_card)
        theme_desc.setObjectName("MutedCaption")
        theme_desc.setWordWrap(True)

        self._light_radio = QRadioButton("Light Mode — Ivory & Antique Gold", theme_card)
        self._dark_radio = QRadioButton("Dark Mode — Obsidian & Champagne Gold", theme_card)

        if current_theme == THEME_DARK:
            self._dark_radio.setChecked(True)
        else:
            self._light_radio.setChecked(True)

        self._light_radio.toggled.connect(self._on_theme_toggled)
        self._dark_radio.toggled.connect(self._on_theme_toggled)

        theme_layout.addWidget(theme_title)
        theme_layout.addWidget(theme_desc)
        theme_layout.addWidget(self._light_radio)
        theme_layout.addWidget(self._dark_radio)
        root.addWidget(theme_card)

        # === Kartu Ukuran Thumbnail ===
        thumb_card = QFrame(self)
        thumb_card.setProperty("card", "true")
        thumb_layout = QVBoxLayout(thumb_card)
        thumb_layout.setContentsMargins(16, 14, 16, 14)
        thumb_layout.setSpacing(10)

        thumb_header = QHBoxLayout()
        thumb_title = QLabel("Ukuran Thumbnail Galeri", thumb_card)
        thumb_title.setObjectName("SectionTitle")

        self._thumb_value_label = QLabel(f"{settings.thumbnail_size} px", thumb_card)
        self._thumb_value_label.setObjectName("StatBadge")

        thumb_header.addWidget(thumb_title)
        thumb_header.addStretch(1)
        thumb_header.addWidget(self._thumb_value_label)
        thumb_layout.addLayout(thumb_header)

        self._thumb_slider = QSlider(Qt.Orientation.Horizontal, thumb_card)
        self._thumb_slider.setRange(140, 320)
        self._thumb_slider.setSingleStep(20)
        self._thumb_slider.setValue(settings.thumbnail_size)
        self._thumb_slider.valueChanged.connect(self._on_thumb_size_changed)
        thumb_layout.addWidget(self._thumb_slider)

        thumb_note = QLabel("Digunakan saat menampilkan thumbnail pada galeri foto.", thumb_card)
        thumb_note.setObjectName("MutedCaption")
        thumb_layout.addWidget(thumb_note)
        root.addWidget(thumb_card)

        # === Kartu Informasi & Format ===
        info_card = QFrame(self)
        info_card.setProperty("card", "true")
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(16, 14, 16, 14)
        info_layout.setSpacing(6)

        info_title = QLabel("Informasi Aplikasi", info_card)
        info_title.setObjectName("SectionTitle")

        formats_text = ", ".join(ext.lstrip(".").upper() for ext in sorted(SUPPORTED_IMAGE_EXTENSIONS))
        cache_dir = str(AppSettings.get_cache_dir())

        version_lbl = QLabel(f"{APP_DISPLAY_NAME} v{APP_VERSION}  •  {platform.system()} {platform.release()}", info_card)
        version_lbl.setObjectName("MutedCaption")

        formats_lbl = QLabel(f"Format didukung: {formats_text}", info_card)
        formats_lbl.setObjectName("MutedCaption")
        formats_lbl.setWordWrap(True)

        cache_lbl = QLabel(f"Lokasi cache: {cache_dir}", info_card)
        cache_lbl.setObjectName("MutedCaption")
        cache_lbl.setWordWrap(True)

        info_layout.addWidget(info_title)
        info_layout.addWidget(version_lbl)
        info_layout.addWidget(formats_lbl)
        info_layout.addWidget(cache_lbl)
        root.addWidget(info_card)

        # === Footer ===
        footer = QHBoxLayout()
        footer.addStretch(1)
        close_btn = QPushButton("Tutup", self)
        close_btn.setProperty("variant", "primary")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setMinimumWidth(96)
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)
        root.addLayout(footer)

    def _on_theme_toggled(self, checked: bool) -> None:
        if not checked:
            return
        selected = THEME_DARK if self._dark_radio.isChecked() else THEME_LIGHT
        self.theme_changed.emit(selected)

    def _on_thumb_size_changed(self, value: int) -> None:
        snapped = round(value / 10) * 10
        self._thumb_value_label.setText(f"{snapped} px")
        self._settings.thumbnail_size = snapped
        self.thumbnail_size_changed.emit(snapped)
