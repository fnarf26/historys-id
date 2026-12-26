"""Manajer thumbnail asinkron berbasis QThreadPool + cache LRU memori & disk."""

from __future__ import annotations

import os
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QSize, QThreadPool, Signal
from PySide6.QtGui import QImage, QImageReader, QPixmap

from wedpick.config.constants import THUMBNAIL_MEMORY_CACHE_MAX
from wedpick.config.settings import AppSettings
from wedpick.core.thumbnail_cache import generate_thumbnail_bytes
from wedpick.models.photo import PhotoEntry

CacheKey = tuple[str, int, float, int]


class _ThumbnailSignals(QObject):
    finished = Signal(object, int, object, bool)  # key, generation, QImage, success


class _ThumbnailTask(QRunnable):
    """Tugas pemuatan satu thumbnail pada thread pool."""

    def __init__(
        self,
        entry: PhotoEntry,
        target_size: int,
        cache_dir: Path,
        key: CacheKey,
        generation: int,
        signals: _ThumbnailSignals,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._entry = entry
        self._target_size = target_size
        self._cache_dir = cache_dir
        self._key = key
        self._generation = generation
        self._signals = signals

    def run(self) -> None:
        image = self._decode_image()
        ok = image is not None and not image.isNull()
        try:
            self._signals.finished.emit(self._key, self._generation, image if ok else QImage(), ok)
        except RuntimeError:
            # Objek receiver sudah dihapus saat aplikasi ditutup
            pass

    def _decode_image(self) -> QImage | None:
        data = generate_thumbnail_bytes(
            path=self._entry.path,
            size_bytes=self._entry.size_bytes,
            mtime=self._entry.mtime,
            target_size=self._target_size,
            cache_dir=self._cache_dir,
            dpr=2,
        )
        if data:
            img = QImage()
            if img.loadFromData(data, "JPG") and not img.isNull():
                return img

        # Fallback: QImageReader bawaan Qt (mis. format tertentu yang didukung plugin OS)
        try:
            reader = QImageReader(str(self._entry.path))
            reader.setAutoTransform(True)
            orig = reader.size()
            px = max(120, self._target_size * 2)
            if orig.isValid() and (orig.width() > px or orig.height() > px):
                scaled = orig.scaled(QSize(px, px), mode=Qt.AspectRatioMode.KeepAspectRatio)  # type: ignore[name-defined]
                reader.setScaledSize(scaled)
            img = reader.read()
            if not img.isNull():
                return img
        except Exception:  # noqa: BLE001
            pass

        return None


# Import Qt untuk fallback aspect ratio mode di atas
from PySide6.QtCore import Qt  # noqa: E402


class ThumbnailManager(QObject):
    """Mengelola cache LRU memori, disk cache, dan antrean pemuatan thumbnail asinkron."""

    thumbnail_ready = Signal(str, int)  # path_str, target_size

    def __init__(
        self,
        cache_dir: Path | None = None,
        max_memory_items: int = THUMBNAIL_MEMORY_CACHE_MAX,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._cache_dir = cache_dir if cache_dir is not None else AppSettings.get_cache_dir()
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._max_memory_items = max(50, max_memory_items)

        self._memory_cache: OrderedDict[CacheKey, QPixmap] = OrderedDict()
        self._in_flight: set[CacheKey] = set()
        self._failed_keys: set[CacheKey] = set()
        self._generation = 0

        self._pool = QThreadPool(self)
        cpu = os.cpu_count() or 2
        self._pool.setMaxThreadCount(min(4, max(2, cpu)))

        self._signals = _ThumbnailSignals(self)
        self._signals.finished.connect(self._on_task_finished)

    @property
    def cache_dir(self) -> Path:
        return self._cache_dir

    @property
    def memory_cache_count(self) -> int:
        return len(self._memory_cache)

    def get_thumbnail(self, entry: PhotoEntry, target_size: int) -> QPixmap | None:
        """Mengembalikan QPixmap jika tersedia di memori; jika belum, menjadwalkan pemuatan asinkron."""
        key = self._make_key(entry, target_size)

        pixmap = self._memory_cache.get(key)
        if pixmap is not None:
            self._memory_cache.move_to_end(key)
            return pixmap

        if key in self._failed_keys or key in self._in_flight:
            return None

        self._in_flight.add(key)
        task = _ThumbnailTask(
            entry=entry,
            target_size=target_size,
            cache_dir=self._cache_dir,
            key=key,
            generation=self._generation,
            signals=self._signals,
        )
        self._pool.start(task)
        return None

    def is_failed(self, entry: PhotoEntry, target_size: int) -> bool:
        return self._make_key(entry, target_size) in self._failed_keys

    def cancel_pending(self) -> None:
        """Membatalkan antrean thumbnail lama (mis. saat ganti pencarian atau ukuran thumbnail)."""
        self._generation += 1
        self._in_flight.clear()
        self._pool.clear()

    def clear_memory_cache(self) -> None:
        self._memory_cache.clear()
        self._failed_keys.clear()

    def shutdown(self) -> None:
        """Menghentikan antrean worker secara aman saat aplikasi ditutup."""
        self.cancel_pending()
        self._pool.waitForDone(1500)

    def _on_task_finished(self, key: CacheKey, generation: int, image: QImage, ok: bool) -> None:
        self._in_flight.discard(key)
        if generation != self._generation:
            return

        path_str = key[0]
        target_size = key[3]

        if ok and not image.isNull():
            pixmap = QPixmap.fromImage(image)
            pixmap.setDevicePixelRatio(2.0)
            self._memory_cache[key] = pixmap
            self._memory_cache.move_to_end(key)
            while len(self._memory_cache) > self._max_memory_items:
                self._memory_cache.popitem(last=False)
        else:
            self._failed_keys.add(key)

        self.thumbnail_ready.emit(path_str, target_size)

    @staticmethod
    def _make_key(entry: PhotoEntry, target_size: int) -> CacheKey:
        return (str(entry.path), entry.size_bytes, entry.mtime, int(target_size))
