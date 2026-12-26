"""Konstanta global aplikasi WedPick (lintas platform)."""

from __future__ import annotations

import sys
from pathlib import Path

APP_NAME = "HISTORYS.ID"
APP_DISPLAY_NAME = "HISTORYS.ID"
APP_TAGLINE = "Pemilihan Foto Wedding"
APP_ORG = "HISTORYS.ID"
APP_DOMAIN = "historys.id"
APP_VERSION = "0.1.0"

# Lokasi akar proyek (berfungsi di mode source maupun PyInstaller bundle)
PACKAGE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = Path(getattr(sys, "_MEIPASS", PACKAGE_DIR.parent))
ASSETS_DIR = PROJECT_ROOT / "assets"
ICONS_DIR = ASSETS_DIR / "icons"

# Format gambar fotografi umum (disimpan lowercase dengan titik)
SUPPORTED_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".tif",
        ".tiff",
        ".webp",
        ".bmp",
        ".heic",
        ".heif",
    }
)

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
