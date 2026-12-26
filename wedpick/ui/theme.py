"""Sistem tema Light Mode dan Dark Mode untuk WedPick."""

from __future__ import annotations

import sys
from dataclasses import dataclass

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from wedpick.config.constants import THEME_DARK, THEME_LIGHT


@dataclass(frozen=True)
class ThemePalette:
    """Definisi token warna konsisten untuk satu mode tema."""

    name: str
    background: str
    surface: str
    surface_alt: str
    surface_hover: str
    primary: str
    primary_hover: str
    primary_pressed: str
    primary_text: str
    secondary: str
    accent: str
    accent_soft: str
    text_primary: str
    text_secondary: str
    text_muted: str
    border: str
    border_strong: str
    error: str
    error_soft: str
    success: str
    success_soft: str
    warning: str
    warning_soft: str
    scrollbar_thumb: str
    scrollbar_thumb_hover: str


LIGHT_PALETTE = ThemePalette(
    name=THEME_LIGHT,
    background="#F8F6F1",
    surface="#FFFFFF",
    surface_alt="#F2EFE7",
    surface_hover="#EAE5D9",
    primary="#8C6A36",
    primary_hover="#77592C",
    primary_pressed="#614722",
    primary_text="#FFFFFF",
    secondary="#B38D4D",
    accent="#D6BC8B",
    accent_soft="#F4ECDC",
    text_primary="#1F1C18",
    text_secondary="#7A7265",
    text_muted="#A09788",
    border="#E7E1D5",
    border_strong="#D4CBB8",
    error="#B84B44",
    error_soft="#F8EAE9",
    success="#4E7A5B",
    success_soft="#EAF2EC",
    warning="#B87D2B",
    warning_soft="#F8F0E0",
    scrollbar_thumb="#D3C9B6",
    scrollbar_thumb_hover="#B9AE9A",
)

DARK_PALETTE = ThemePalette(
    name=THEME_DARK,
    background="#12100E",
    surface="#1B1815",
    surface_alt="#231F1B",
    surface_hover="#2C2721",
    primary="#D4B47B",
    primary_hover="#E2C693",
    primary_pressed="#BD9D63",
    primary_text="#14110E",
    secondary="#B89355",
    accent="#E5CCA0",
    accent_soft="#2D261C",
    text_primary="#F3EFE6",
    text_secondary="#A69D8E",
    text_muted="#756E62",
    border="#2E2922",
    border_strong="#423A30",
    error="#E07870",
    error_soft="#34201E",
    success="#7CA886",
    success_soft="#1F2D22",
    warning="#E0AD5C",
    warning_soft="#33291A",
    scrollbar_thumb="#3D362C",
    scrollbar_thumb_hover="#544A3C",
)


def get_palette(theme_name: str) -> ThemePalette:
    """Mengembalikan palet sesuai nama tema."""
    return DARK_PALETTE if theme_name == THEME_DARK else LIGHT_PALETTE


def resolve_app_font_family() -> str:
    """Memilih font sans-serif modern terbaik lintas platform (Windows & macOS)."""
    available = set(QFontDatabase.families())
    if sys.platform == "darwin":
        candidates = ["Inter", "SF Pro Text", ".AppleSystemUIFont", "Helvetica Neue"]
    elif sys.platform == "win32":
        candidates = ["Inter", "Segoe UI Variable Text", "Segoe UI", "Arial"]
    else:
        candidates = ["Inter", "Noto Sans", "DejaVu Sans"]

    for family in candidates:
        if family in available:
            return family
    return QApplication.font().family()


def configure_app_font(app: QApplication) -> str:
    """Mengatur tipografi dasar aplikasi agar konsisten dan mudah dibaca."""
    family = resolve_app_font_family()
    base_size = 13 if sys.platform == "darwin" else 10
    font = QFont(family)
    if sys.platform == "darwin":
        font.setPixelSize(base_size)
    else:
        font.setPointSize(base_size)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    return family


def build_qpalette(p: ThemePalette) -> QPalette:
    """Membangun QPalette agar dialog sistem dan kontrol standar selaras tema."""
    qpal = QPalette()
    qpal.setColor(QPalette.ColorRole.Window, QColor(p.background))
    qpal.setColor(QPalette.ColorRole.WindowText, QColor(p.text_primary))
    qpal.setColor(QPalette.ColorRole.Base, QColor(p.surface))
    qpal.setColor(QPalette.ColorRole.AlternateBase, QColor(p.surface_alt))
    qpal.setColor(QPalette.ColorRole.Text, QColor(p.text_primary))
    qpal.setColor(QPalette.ColorRole.PlaceholderText, QColor(p.text_secondary))
    qpal.setColor(QPalette.ColorRole.Button, QColor(p.surface))
    qpal.setColor(QPalette.ColorRole.ButtonText, QColor(p.text_primary))
    qpal.setColor(QPalette.ColorRole.Highlight, QColor(p.primary))
    qpal.setColor(QPalette.ColorRole.HighlightedText, QColor(p.primary_text))
    qpal.setColor(QPalette.ColorRole.ToolTipBase, QColor(p.surface))
    qpal.setColor(QPalette.ColorRole.ToolTipText, QColor(p.text_primary))
    return qpal


def build_stylesheet(p: ThemePalette, font_family: str) -> str:
    """Menghasilkan QSS modern, minimalis, elegan tanpa gradien/bayangan berat."""
    return f"""
    /* === Dasar Global === */
    QWidget {{
        font-family: "{font_family}", "Inter", "Segoe UI", "SF Pro Text", sans-serif;
        color: {p.text_primary};
        selection-background-color: {p.accent_soft};
        selection-color: {p.text_primary};
    }}

    QMainWindow, QDialog {{
        background-color: {p.background};
    }}

    QLabel {{
        background: transparent;
    }}

    /* === Header Bar === */
    #HeaderBar {{
        background-color: {p.surface};
        border-bottom: 1px solid {p.border};
    }}

    #AppTitleLabel {{
        font-size: 16px;
        font-weight: 700;
        color: {p.text_primary};
        letter-spacing: -0.2px;
    }}

    #AppSubtitleLabel {{
        font-size: 11px;
        font-weight: 500;
        color: {p.text_secondary};
    }}

    #FolderPill {{
        background-color: {p.surface_alt};
        border: 1px solid {p.border};
        border-radius: 8px;
    }}

    #FolderPillText {{
        font-size: 12px;
        color: {p.text_secondary};
    }}

    #FolderPillText[active="true"] {{
        color: {p.text_primary};
        font-weight: 500;
    }}

    /* === Splitter & Panel === */
    QSplitter#WorkspaceSplitter::handle {{
        background-color: {p.border};
        width: 1px;
    }}

    QSplitter#WorkspaceSplitter::handle:hover {{
        background-color: {p.accent};
    }}

    #LeftPanel {{
        background-color: {p.background};
    }}

    #GalleryPanel {{
        background-color: {p.background};
    }}

    /* === Kartu (Surface Card) === */
    QFrame[card="true"] {{
        background-color: {p.surface};
        border: 1px solid {p.border};
        border-radius: 12px;
    }}

    #SectionTitle {{
        font-size: 12px;
        font-weight: 600;
        color: {p.text_primary};
        letter-spacing: 0.2px;
    }}

    #MutedCaption {{
        font-size: 12px;
        color: {p.text_secondary};
    }}

    #MonoPathLabel {{
        font-size: 12px;
        color: {p.text_secondary};
    }}

    #StatBadge {{
        background-color: {p.accent_soft};
        color: {p.primary};
        border-radius: 6px;
        padding: 3px 8px;
        font-size: 11px;
        font-weight: 600;
    }}

    /* === Stat Mini Cards (Ringkasan Pencarian) === */
    QFrame[statCard="true"] {{
        background-color: {p.surface_alt};
        border: 1px solid {p.border};
        border-radius: 9px;
    }}

    QLabel[statValue="found"] {{
        font-size: 18px;
        font-weight: 700;
        color: {p.success};
    }}

    QLabel[statValue="duplicate"] {{
        font-size: 18px;
        font-weight: 700;
        color: {p.warning};
    }}

    QLabel[statValue="missing"] {{
        font-size: 18px;
        font-weight: 700;
        color: {p.error};
    }}

    QLabel[statLabel="true"] {{
        font-size: 11px;
        color: {p.text_secondary};
        font-weight: 500;
    }}

    /* === Tombol === */
    QPushButton {{
        background-color: {p.surface};
        color: {p.text_primary};
        border: 1px solid {p.border_strong};
        border-radius: 8px;
        padding: 7px 14px;
        font-size: 13px;
        font-weight: 500;
    }}

    QPushButton:hover {{
        background-color: {p.surface_hover};
        border-color: {p.accent};
    }}

    QPushButton:pressed {{
        background-color: {p.surface_alt};
    }}

    QPushButton:disabled {{
        background-color: {p.surface_alt};
        color: {p.text_muted};
        border-color: {p.border};
    }}

    /* Tombol Utama (Primary) */
    QPushButton[variant="primary"] {{
        background-color: {p.primary};
        color: {p.primary_text};
        border: 1px solid {p.primary};
        font-weight: 600;
    }}

    QPushButton[variant="primary"]:hover {{
        background-color: {p.primary_hover};
        border-color: {p.primary_hover};
    }}

    QPushButton[variant="primary"]:pressed {{
        background-color: {p.primary_pressed};
        border-color: {p.primary_pressed};
    }}

    QPushButton[variant="primary"]:disabled {{
        background-color: {p.surface_alt};
        color: {p.text_muted};
        border-color: {p.border};
    }}

    /* Tombol Ghost / Subtil */
    QPushButton[variant="ghost"] {{
        background-color: transparent;
        border: 1px solid transparent;
        color: {p.text_secondary};
        padding: 6px 10px;
    }}

    QPushButton[variant="ghost"]:hover {{
        background-color: {p.surface_hover};
        color: {p.text_primary};
    }}

    QPushButton[variant="ghost"]:disabled {{
        color: {p.text_muted};
        background-color: transparent;
    }}

    /* Tombol Ikon Bulat/Kotak Halus */
    QPushButton[variant="icon"] {{
        background-color: transparent;
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 6px;
        min-width: 32px;
        max-width: 32px;
        min-height: 32px;
        max-height: 32px;
    }}

    QPushButton[variant="icon"]:hover {{
        background-color: {p.surface_hover};
        border-color: {p.border_strong};
    }}

    /* === Segmented Filter Bar === */
    #SegmentedContainer {{
        background-color: {p.surface_alt};
        border: 1px solid {p.border};
        border-radius: 9px;
        padding: 3px;
    }}

    QPushButton[segment="true"] {{
        background-color: transparent;
        border: none;
        border-radius: 6px;
        padding: 5px 12px;
        font-size: 12px;
        font-weight: 500;
        color: {p.text_secondary};
    }}

    QPushButton[segment="true"]:hover {{
        color: {p.text_primary};
        background-color: {p.surface_hover};
    }}

    QPushButton[segment="true"]:checked {{
        background-color: {p.surface};
        color: {p.text_primary};
        font-weight: 600;
        border: 1px solid {p.border};
    }}

    /* === Input Teks === */
    QPlainTextEdit, QLineEdit {{
        background-color: {p.surface_alt};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 8px 10px;
        font-size: 13px;
    }}

    QPlainTextEdit:focus, QLineEdit:focus {{
        background-color: {p.surface};
        border: 1px solid {p.secondary};
    }}

    /* === Action Bar (Bawah) === */
    #ActionBar {{
        background-color: {p.surface};
        border-top: 1px solid {p.border};
    }}

    #SelectedCountLabel {{
        font-size: 13px;
        font-weight: 600;
        color: {p.text_primary};
    }}

    #SelectedSubLabel {{
        font-size: 12px;
        color: {p.text_secondary};
    }}

    /* === Empty State === */
    #EmptyStateCard {{
        background-color: {p.surface};
        border: 1px solid {p.border};
        border-radius: 14px;
    }}

    #EmptyStateTitle {{
        font-size: 16px;
        font-weight: 600;
        color: {p.text_primary};
    }}

    #EmptyStateDesc {{
        font-size: 13px;
        color: {p.text_secondary};
    }}

    #StepRow {{
        background-color: {p.surface_alt};
        border: 1px solid {p.border};
        border-radius: 10px;
    }}

    #StepNumBadge {{
        background-color: {p.accent_soft};
        color: {p.primary};
        border-radius: 11px;
        font-size: 11px;
        font-weight: 700;
    }}

    #StepText {{
        font-size: 12px;
        color: {p.text_secondary};
    }}

    /* === Progress Bar === */
    QProgressBar {{
        background-color: {p.surface_alt};
        border: none;
        border-radius: 3px;
        max-height: 5px;
        text-align: center;
    }}

    QProgressBar::chunk {{
        background-color: {p.secondary};
        border-radius: 3px;
    }}

    /* === Scrollbars Minimalis === */
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px 0px;
    }}

    QScrollBar::handle:vertical {{
        background: {p.scrollbar_thumb};
        border-radius: 4px;
        min-height: 28px;
    }}

    QScrollBar::handle:vertical:hover {{
        background: {p.scrollbar_thumb_hover};
    }}

    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: none;
        height: 0px;
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 0px 2px;
    }}

    QScrollBar::handle:horizontal {{
        background: {p.scrollbar_thumb};
        border-radius: 4px;
        min-width: 28px;
    }}

    QScrollBar::handle:horizontal:hover {{
        background: {p.scrollbar_thumb_hover};
    }}

    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: none;
        width: 0px;
    }}

    /* === Tooltip === */
    QToolTip {{
        background-color: {p.surface};
        color: {p.text_primary};
        border: 1px solid {p.border_strong};
        border-radius: 6px;
        padding: 5px 8px;
        font-size: 12px;
    }}

    /* === Radio / Combo / Slider (Settings) === */
    QRadioButton {{
        spacing: 8px;
        font-size: 13px;
        color: {p.text_primary};
    }}

    QRadioButton::indicator {{
        width: 14px;
        height: 14px;
        border-radius: 8px;
        border: 1.5px solid {p.border_strong};
        background-color: {p.surface};
    }}

    QRadioButton::indicator:checked {{
        width: 8px;
        height: 8px;
        border-radius: 8px;
        border: 5px solid {p.primary};
        background-color: {p.surface};
    }}

    QCheckBox {{
        spacing: 8px;
        font-size: 13px;
        color: {p.text_primary};
    }}

    QCheckBox::indicator {{
        width: 15px;
        height: 15px;
        border-radius: 4px;
        border: 1.5px solid {p.border_strong};
        background-color: {p.surface};
    }}

    QCheckBox::indicator:checked {{
        border: 1.5px solid {p.primary};
        background-color: {p.primary};
    }}

    QMenu {{
        background-color: {p.surface};
        color: {p.text_primary};
        border: 1px solid {p.border_strong};
        border-radius: 8px;
        padding: 4px;
    }}

    QMenu::item {{
        padding: 6px 14px;
        border-radius: 6px;
        font-size: 13px;
    }}

    QMenu::item:selected {{
        background-color: {p.accent_soft};
        color: {p.text_primary};
    }}

    QMenu::separator {{
        height: 1px;
        background: {p.border};
        margin: 4px 8px;
    }}

    QSlider::groove:horizontal {{
        height: 4px;
        background: {p.surface_alt};
        border-radius: 2px;
    }}

    QSlider::sub-page:horizontal {{
        background: {p.secondary};
        border-radius: 2px;
    }}

    QSlider::handle:horizontal {{
        background: {p.primary};
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    """


class ThemeManager:
    """Mengelola tema aktif dan menerapkan stylesheet/palette ke seluruh aplikasi."""

    def __init__(self, app: QApplication, initial_theme: str = THEME_LIGHT) -> None:
        self._app = app
        self._font_family = configure_app_font(app)
        self._current_theme = initial_theme if initial_theme in (THEME_LIGHT, THEME_DARK) else THEME_LIGHT
        self.apply_theme(self._current_theme)

    @property
    def current_theme(self) -> str:
        return self._current_theme

    @property
    def palette(self) -> ThemePalette:
        return get_palette(self._current_theme)

    @property
    def is_dark(self) -> bool:
        return self._current_theme == THEME_DARK

    def apply_theme(self, theme_name: str) -> ThemePalette:
        normalized = THEME_DARK if theme_name == THEME_DARK else THEME_LIGHT
        self._current_theme = normalized
        pal = get_palette(normalized)
        self._app.setPalette(build_qpalette(pal))
        self._app.setStyleSheet(build_stylesheet(pal, self._font_family))
        return pal

    def toggle_theme(self) -> ThemePalette:
        next_theme = THEME_LIGHT if self.is_dark else THEME_DARK
        return self.apply_theme(next_theme)
