"""Loader ikon SVG ringan dengan pewarnaan dinamis sesuai tema."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from wedpick.config.constants import ICONS_DIR


@lru_cache(maxsize=64)
def _read_svg_source(name: str) -> str:
    svg_path = ICONS_DIR / f"{name}.svg"
    if not svg_path.exists():
        return ""
    return svg_path.read_text(encoding="utf-8")


@lru_cache(maxsize=256)
def load_svg_pixmap(
    name: str,
    size: int = 20,
    color: str | None = None,
    dpr: float = 2.0,
) -> QPixmap:
    """Merender SVG ke QPixmap tajam (mendukung HiDPI Windows & macOS)."""
    svg_text = _read_svg_source(name)
    if not svg_text:
        return QPixmap()

    if color:
        svg_text = svg_text.replace("currentColor", color)

    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))
    pixel_size = max(1, int(round(size * dpr)))
    pixmap = QPixmap(pixel_size, pixel_size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter, QRectF(0, 0, pixel_size, pixel_size))
    painter.end()

    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def load_svg_icon(name: str, size: int = 18, color: str | None = None) -> QIcon:
    """Mengembalikan QIcon dari aset SVG dengan warna opsional."""
    pixmap = load_svg_pixmap(name=name, size=size, color=color)
    return QIcon(pixmap)


@lru_cache(maxsize=32)
def load_app_logo_pixmap(size: int = 36, dpr: float = 2.0) -> QPixmap:
    """Memuat logo aplikasi resolusi tinggi dari logo.png (fallback ke logo.svg)."""
    png_path = ICONS_DIR / "logo.png"
    if png_path.exists():
        raw = QPixmap(str(png_path))
        if not raw.isNull():
            pixel_size = max(1, int(round(size * dpr)))
            scaled = raw.scaled(
                pixel_size,
                pixel_size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            scaled.setDevicePixelRatio(dpr)
            return scaled
    return load_svg_pixmap("logo", size=size, dpr=dpr)


def load_app_logo_icon(size: int = 64) -> QIcon:
    """Mengembalikan QIcon logo aplikasi untuk jendela dan taskbar/dock."""
    png_path = ICONS_DIR / "logo.png"
    if png_path.exists():
        icon = QIcon()
        for px in (32, 64, 128, 256):
            icon.addPixmap(load_app_logo_pixmap(size=px, dpr=1.0))
        if not icon.isNull():
            return icon
    return load_svg_icon("logo", size=size)
