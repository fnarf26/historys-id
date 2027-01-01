"""Konstanta global aplikasi WedPick (lintas platform)."""

from __future__ import annotations

import sys
from pathlib import Path

APP_NAME = "HISTORYS.ID"
APP_DISPLAY_NAME = "HISTORYS.ID"
APP_TAGLINE = "Pemilihan Foto Wedding"
APP_ORG = "HISTORYS.ID"
APP_DOMAIN = "historys.id"
APP_VERSION = "0.2.2"

# Lokasi akar proyek (berfungsi di mode source maupun PyInstaller bundle)
PACKAGE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = Path(getattr(sys, "_MEIPASS", PACKAGE_DIR.parent))
ASSETS_DIR = PROJECT_ROOT / "assets"
ICONS_DIR = ASSETS_DIR / "icons"

# Format gambar fotografi standar & modern (disimpan lowercase dengan titik)
STANDARD_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {
        # JPEG family
        ".jpg",
        ".jpeg",
        ".jpe",
        ".jfif",
        ".jif",
        ".jfi",
        ".mpo",
        # PNG / APNG
        ".png",
        ".apng",
        # WebP
        ".webp",
        # BMP / DIB
        ".bmp",
        ".dib",
        # TIFF
        ".tif",
        ".tiff",
        # GIF
        ".gif",
        # HEIF / HEIC / Camera HIF
        ".heic",
        ".heif",
        ".heics",
        ".heifs",
        ".hif",
        # AVIF
        ".avif",
        ".avifs",
        # JPEG XL
        ".jxl",
        # JPEG 2000
        ".jp2",
        ".j2k",
        ".j2c",
        ".jpc",
        ".jpf",
        ".jpx",
        # TGA
        ".tga",
        # Netpbm
        ".ppm",
        ".pgm",
        ".pbm",
        ".pnm",
        # Photoshop
        ".psd",
        # Format raster standar lainnya yang didukung Pillow
        ".qoi",
        ".pcx",
        ".sgi",
    }
)

# Format kamera RAW (disimpan lowercase dengan titik)
RAW_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {
        # Nikon
        ".nef",
        ".nrw",
        # Canon
        ".cr2",
        ".cr3",
        ".crw",
        # Sony
        ".arw",
        ".srf",
        ".sr2",
        # Universal / Adobe / Apple / Leica / DJI DNG
        ".dng",
        # Fujifilm
        ".raf",
        # Olympus / OM System
        ".orf",
        ".ori",
        # Panasonic / Lumix
        ".rw2",
        ".raw",
        # Pentax / Ricoh
        ".pef",
        ".ptx",
        # Samsung
        ".srw",
        # Leica
        ".rwl",
        # Hasselblad
        ".3fr",
        ".fff",
        # Phase One
        ".iiq",
        # Sigma
        ".x3f",
        # Kodak
        ".dcr",
        ".kdc",
        ".k25",
        ".dcs",
        ".drf",
        # Minolta / Konica Minolta
        ".mrw",
        ".mdc",
        # Epson
        ".erf",
        # Mamiya
        ".mef",
        # Leaf
        ".mos",
        # GoPro
        ".gpr",
        # Format RAW kamera LibRaw lainnya
        ".bay",
        ".rwz",
        ".sti",
    }
)

# Seluruh format gambar yang dikenali & dipindai aplikasi
SUPPORTED_IMAGE_EXTENSIONS: frozenset[str] = STANDARD_IMAGE_EXTENSIONS | RAW_IMAGE_EXTENSIONS

# Konfigurasi tampilan & performa default
DEFAULT_WINDOW_WIDTH = 1280
DEFAULT_WINDOW_HEIGHT = 820
MIN_WINDOW_WIDTH = 960
MIN_WINDOW_HEIGHT = 640

DEFAULT_THUMBNAIL_SIZE = 220
THUMBNAIL_MEMORY_CACHE_MAX = 400

THEME_LIGHT = "light"
THEME_DARK = "dark"
DEFAULT_THEME = THEME_DARK
