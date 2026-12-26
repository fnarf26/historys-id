"""Manajemen pengaturan persisten lintas platform (Windows & macOS) berbasis INI."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings, QStandardPaths

from wedpick.config.constants import (
    APP_NAME,
    DEFAULT_THEME,
    DEFAULT_THUMBNAIL_SIZE,
    THEME_DARK,
    THEME_LIGHT,
)


class AppSettings:
    """Wrapper terstruktur untuk preferensi pengguna WedPick."""

    KEY_THEME = "appearance/theme"
    KEY_THUMBNAIL_SIZE = "appearance/thumbnail_size"
    KEY_WINDOW_GEOMETRY = "window/geometry"
    KEY_SPLITTER_STATE = "window/splitter_state"
    KEY_LAST_FOLDER = "workspace/last_folder"
    KEY_LAST_EXPORT_DIR = "workspace/last_export_dir"

    def __init__(self, config_path: Path | None = None) -> None:
        self._config_path = config_path if config_path is not None else self.get_default_config_path()
        self._config_path.parent.mkdir(parents=True, exist_ok=True)
        self._settings = QSettings(str(self._config_path), QSettings.Format.IniFormat)

    @property
    def config_path(self) -> Path:
        return self._config_path

    @property
    def theme(self) -> str:
        value = str(self._settings.value(self.KEY_THEME, DEFAULT_THEME)).lower()
        return value if value in (THEME_LIGHT, THEME_DARK) else DEFAULT_THEME

    @theme.setter
    def theme(self, value: str) -> None:
        normalized = value.lower()
        if normalized not in (THEME_LIGHT, THEME_DARK):
            normalized = DEFAULT_THEME
        self._settings.setValue(self.KEY_THEME, normalized)
        self._settings.sync()

    @property
    def thumbnail_size(self) -> int:
        raw = self._settings.value(self.KEY_THUMBNAIL_SIZE, DEFAULT_THUMBNAIL_SIZE)
        try:
            size = int(raw)
        except (TypeError, ValueError):
            size = DEFAULT_THUMBNAIL_SIZE
        return max(140, min(320, size))

    @thumbnail_size.setter
    def thumbnail_size(self, value: int) -> None:
        clamped = max(140, min(320, int(value)))
        self._settings.setValue(self.KEY_THUMBNAIL_SIZE, clamped)
        self._settings.sync()

    @property
    def last_folder(self) -> str:
        return str(self._settings.value(self.KEY_LAST_FOLDER, ""))

    @last_folder.setter
    def last_folder(self, path: str | Path) -> None:
        self._settings.setValue(self.KEY_LAST_FOLDER, str(path))
        self._settings.sync()

    @property
    def last_export_dir(self) -> str:
        return str(self._settings.value(self.KEY_LAST_EXPORT_DIR, ""))

    @last_export_dir.setter
    def last_export_dir(self, path: str | Path) -> None:
        self._settings.setValue(self.KEY_LAST_EXPORT_DIR, str(path))
        self._settings.sync()

    def save_window_geometry(self, geometry: QByteArray) -> None:
        self._settings.setValue(self.KEY_WINDOW_GEOMETRY, geometry)
        self._settings.sync()

    def load_window_geometry(self) -> QByteArray | None:
        val = self._settings.value(self.KEY_WINDOW_GEOMETRY)
        return val if isinstance(val, QByteArray) and not val.isEmpty() else None

    def save_splitter_state(self, state: QByteArray) -> None:
        self._settings.setValue(self.KEY_SPLITTER_STATE, state)
        self._settings.sync()

    def load_splitter_state(self) -> QByteArray | None:
        val = self._settings.value(self.KEY_SPLITTER_STATE)
        return val if isinstance(val, QByteArray) and not val.isEmpty() else None

    @staticmethod
    def get_default_config_path() -> Path:
        """Mengembalikan path berkas settings.ini standar lintas platform."""
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
        if base:
            candidate = Path(base) / "settings.ini"
        else:
            candidate = Path.home() / f".{APP_NAME.lower()}" / "settings.ini"
        try:
            candidate.parent.mkdir(parents=True, exist_ok=True)
            return candidate
        except OSError:
            fallback = Path.cwd() / ".wedpick_settings.ini"
            fallback.parent.mkdir(parents=True, exist_ok=True)
            return fallback

    @staticmethod
    def get_cache_dir() -> Path:
        """Mengembalikan direktori cache thumbnail lintas platform (Windows/macOS)."""
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
        cache_path = Path(base) / "thumbnails" if base else Path.home() / ".wedpick_cache" / "thumbnails"
        try:
            cache_path.mkdir(parents=True, exist_ok=True)
            return cache_path
        except OSError:
            fallback = Path.cwd() / ".wedpick_cache" / "thumbnails"
            fallback.mkdir(parents=True, exist_ok=True)
            return fallback
