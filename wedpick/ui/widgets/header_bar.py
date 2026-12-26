"""Header bar utama WedPick: logo, status folder aktif, toggle tema, dan pengaturan."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from wedpick.config.constants import APP_DISPLAY_NAME, APP_TAGLINE, THEME_DARK
from wedpick.ui.icons import load_app_logo_pixmap, load_svg_icon, load_svg_pixmap
from wedpick.ui.theme import ThemePalette


class _ElidedLabel(QLabel):
    """QLabel yang memotong teks panjang dari tengah agar path folder tetap terbaca."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(80)

    def setFullText(self, text: str) -> None:
        self._full_text = text
        self._update_elided()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._update_elided()

    def _update_elided(self) -> None:
        metrics = QFontMetrics(self.font())
        available = max(40, self.width() - 4)
        elided = metrics.elidedText(self._full_text, Qt.TextElideMode.ElideMiddle, available)
        super().setText(elided)


class HeaderBar(QFrame):
    """Bilah atas aplikasi WedPick."""

    theme_toggle_requested = Signal()
    settings_requested = Signal()

    def __init__(self, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HeaderBar")
        self.setFixedHeight(60)

        self._palette = palette
        self._active_folder: str | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 0, 20, 0)
        layout.setSpacing(16)

        # Kiri: Logo + Nama Aplikasi
        brand_container = QWidget(self)
        brand_layout = QHBoxLayout(brand_container)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(10)

        self._logo_label = QLabel(brand_container)
        self._logo_label.setFixedSize(36, 36)
        self._logo_label.setPixmap(load_app_logo_pixmap(size=36))

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(0)

        self._title_label = QLabel(APP_DISPLAY_NAME, brand_container)
        self._title_label.setObjectName("AppTitleLabel")

        self._subtitle_label = QLabel(APP_TAGLINE, brand_container)
        self._subtitle_label.setObjectName("AppSubtitleLabel")

        title_col.addWidget(self._title_label)
        title_col.addWidget(self._subtitle_label)

        brand_layout.addWidget(self._logo_label)
        brand_layout.addLayout(title_col)
        layout.addWidget(brand_container, 0)

        layout.addSpacing(8)

        # Tengah: Pill Informasi Folder Aktif
        self._folder_pill = QFrame(self)
        self._folder_pill.setObjectName("FolderPill")
        self._folder_pill.setMaximumWidth(560)
        self._folder_pill.setMinimumHeight(34)
        self._folder_pill.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        pill_layout = QHBoxLayout(self._folder_pill)
        pill_layout.setContentsMargins(12, 4, 12, 4)
        pill_layout.setSpacing(8)

        self._folder_icon = QLabel(self._folder_pill)
        self._folder_icon.setFixedSize(16, 16)

        self._folder_text = _ElidedLabel("Belum ada folder foto dipilih", self._folder_pill)
        self._folder_text.setObjectName("FolderPillText")
        self._folder_text.setProperty("active", "false")

        pill_layout.addWidget(self._folder_icon, 0)
        pill_layout.addWidget(self._folder_text, 1)

        layout.addWidget(self._folder_pill, 1)
        layout.addStretch(0)

        # Kanan: Tombol Ganti Tema & Pengaturan
        actions_layout = QHBoxLayout()
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(8)

        self._theme_btn = QPushButton(self)
        self._theme_btn.setProperty("variant", "icon")
        self._theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme_btn.clicked.connect(self.theme_toggle_requested.emit)

        self._settings_btn = QPushButton(self)
        self._settings_btn.setProperty("variant", "icon")
        self._settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._settings_btn.setToolTip("Pengaturan")
        self._settings_btn.clicked.connect(self.settings_requested.emit)

        actions_layout.addWidget(self._theme_btn)
        actions_layout.addWidget(self._settings_btn)
        layout.addLayout(actions_layout, 0)

        self.apply_palette(palette)

    def set_folder_info(self, folder_path: str | Path | None, photo_count: int | None = None) -> None:
        """Memperbarui indikator folder aktif pada header."""
        if folder_path:
            path_str = str(Path(folder_path))
            self._active_folder = path_str
            display = f"{path_str}  •  {photo_count:,} foto" if photo_count is not None else path_str
            self._folder_text.setFullText(display)
            self._folder_text.setToolTip(path_str)
            self._folder_text.setProperty("active", "true")
        else:
            self._active_folder = None
            self._folder_text.setFullText("Belum ada folder foto dipilih")
            self._folder_text.setToolTip("")
            self._folder_text.setProperty("active", "false")

        self._folder_text.style().unpolish(self._folder_text)
        self._folder_text.style().polish(self._folder_text)

    def apply_palette(self, palette: ThemePalette) -> None:
        """Memperbarui ikon SVG sesuai tema Light/Dark yang sedang aktif."""
        self._palette = palette
        is_dark = palette.name == THEME_DARK

        self._folder_icon.setPixmap(load_svg_pixmap("folder", size=15, color=palette.secondary))
        theme_icon_name = "sun" if is_dark else "moon"
        self._theme_btn.setIcon(load_svg_icon(theme_icon_name, size=17, color=palette.text_primary))
        self._theme_btn.setToolTip("Beralih ke Light Mode" if is_dark else "Beralih ke Dark Mode")
        self._settings_btn.setIcon(load_svg_icon("settings", size=17, color=palette.text_primary))
