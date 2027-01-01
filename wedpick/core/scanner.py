"""Pemindai folder rekursif cepat lintas platform untuk koleksi foto besar."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from pathlib import Path

from wedpick.config.constants import SUPPORTED_IMAGE_EXTENSIONS
from wedpick.models.photo import PhotoEntry, PhotoIndex

# Direktori sistem / sampah OS yang dilewati saat pemindaian
IGNORED_DIR_NAMES: frozenset[str] = frozenset(
    {
        ".git",
        ".svn",
        ".hg",
        ".trash",
        ".trashes",
        ".spotlight-v100",
        ".fseventsd",
        ".temporaryitems",
        "__macosx",
        "$recycle.bin",
        "system volume information",
        ".wedpick_cache",
    }
)

# Berkas sistem / thumbnail cache OS yang dilewati saat pemindaian (lowercase)
IGNORED_FILE_NAMES: frozenset[str] = frozenset(
    {
        ".ds_store",
        "thumbs.db",
        "ehthumbs.db",
        "desktop.ini",
    }
)

ProgressCallback = Callable[[int, int, str], None]


class ScanCancelledError(Exception):
    """Dilempar ketika pemindaian folder dibatalkan oleh pengguna."""


def _is_ignored_dir(name: str) -> bool:
    lower = name.lower()
    return lower in IGNORED_DIR_NAMES or lower.startswith(".")


def _is_ignored_file(name: str) -> bool:
    # Abaikan berkas metadata AppleDouble (._IMG_001.JPG), berkas tersembunyi, dan sampah OS
    return name.startswith("._") or name.startswith(".") or name.lower() in IGNORED_FILE_NAMES


def scan_folder(
    root_folder: str | Path,
    extensions: frozenset[str] = SUPPORTED_IMAGE_EXTENSIONS,
    cancel_event: threading.Event | None = None,
    progress_callback: ProgressCallback | None = None,
    progress_interval: int = 150,
) -> PhotoIndex:
    """Memindai folder secara rekursif menggunakan os.scandir dan membangun PhotoIndex O(1).

    Tidak pernah memodifikasi berkas apa pun. Aman terhadap error izin akses subfolder.
    """
    start_time = time.perf_counter()
    root_path = Path(root_folder).resolve()

    if not root_path.exists() or not root_path.is_dir():
        raise FileNotFoundError(f"Folder tidak ditemukan atau tidak valid: {root_path}")

    entries: list[PhotoEntry] = []
    folder_count = 0
    skipped_errors = 0
    last_reported = 0
    last_report_time = start_time

    # Gunakan stack iteratif untuk menghindari batas rekursi Python pada folder sangat dalam
    stack: list[Path] = [root_path]
    visited_dirs: set[str] = set()

    while stack:
        if cancel_event is not None and cancel_event.is_set():
            raise ScanCancelledError("Pemindaian dibatalkan.")

        current_dir = stack.pop()
        try:
            real_dir = os.path.realpath(current_dir)
        except OSError:
            real_dir = str(current_dir)

        if real_dir in visited_dirs:
            continue
        visited_dirs.add(real_dir)
        folder_count += 1

        try:
            rel_dir_display = (
                current_dir.name
                if current_dir == root_path
                else current_dir.relative_to(root_path).as_posix()
            )
        except ValueError:
            rel_dir_display = current_dir.name

        try:
            with os.scandir(current_dir) as it:
                subdirs: list[Path] = []
                for dirent in it:
                    if cancel_event is not None and cancel_event.is_set():
                        raise ScanCancelledError("Pemindaian dibatalkan.")

                    name = dirent.name
                    try:
                        if dirent.is_dir(follow_symlinks=False):
                            if not _is_ignored_dir(name):
                                subdirs.append(Path(dirent.path))
                            continue

                        if not dirent.is_file(follow_symlinks=True):
                            continue

                        if _is_ignored_file(name):
                            continue

                        stem, ext = os.path.splitext(name)
                        ext_lower = ext.lower()
                        if ext_lower not in extensions:
                            continue

                        stat_res = dirent.stat(follow_symlinks=True)
                        file_path = Path(dirent.path)
                        rel_path = file_path.relative_to(root_path).as_posix()

                        entries.append(
                            PhotoEntry(
                                path=file_path,
                                relative_path=rel_path,
                                filename=name,
                                stem=stem,
                                extension=ext_lower,
                                filename_lower=name.lower(),
                                stem_lower=stem.lower(),
                                size_bytes=stat_res.st_size,
                                mtime=stat_res.st_mtime,
                            )
                        )
                    except OSError:
                        skipped_errors += 1
                        continue

                # Push terbalik agar urutan penelusuran tetap alfabetis alami
                if subdirs:
                    subdirs.sort(key=lambda p: p.name.lower(), reverse=True)
                    stack.extend(subdirs)

        except OSError:
            skipped_errors += 1
            continue

        if progress_callback is not None:
            now = time.perf_counter()
            if (len(entries) - last_reported) >= progress_interval or (now - last_report_time) >= 0.12:
                last_reported = len(entries)
                last_report_time = now
                progress_callback(len(entries), folder_count, rel_dir_display)

    # Urutkan entri secara konsisten berdasarkan path relatif
    entries.sort(key=lambda e: e.relative_path.lower())

    duration_ms = (time.perf_counter() - start_time) * 1000.0
    if progress_callback is not None:
        progress_callback(len(entries), folder_count, root_path.name)

    return PhotoIndex.from_entries(
        root_folder=root_path,
        entries=entries,
        folder_count=folder_count,
        skipped_errors=skipped_errors,
        scan_duration_ms=duration_ms,
    )
