"""Mesin penyalinan foto aman lintas platform (tidak pernah mengubah foto asli)."""

from __future__ import annotations

import re
import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path

from wedpick.models.photo import ConflictPolicy, ExportReport, PhotoEntry

CopyProgressCallback = Callable[[int, int, str], None]

_INVALID_FOLDER_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


def sanitize_folder_name(name: str, default: str = "Foto_Terpilih") -> str:
    """Membersihkan nama folder agar valid di Windows maupun macOS."""
    cleaned = _INVALID_FOLDER_CHARS.sub("_", name.strip())
    cleaned = cleaned.rstrip(". ").strip()
    if not cleaned or cleaned in (".", ".."):
        return default
    if cleaned.upper() in _WINDOWS_RESERVED_NAMES:
        cleaned = f"{cleaned}_folder"
    return cleaned


def check_disk_space(parent_dir: Path, required_bytes: int) -> tuple[bool, int]:
    """Memeriksa apakah ruang kosong disk cukup untuk menyalin semua foto terpilih."""
    target = parent_dir
    while not target.exists() and target.parent != target:
        target = target.parent
    try:
        free_bytes = shutil.disk_usage(target).free
    except OSError:
        return True, -1
    # Beri margin keamanan 16 MB
    return free_bytes >= (required_bytes + 16 * 1024 * 1024), free_bytes


def resolve_non_conflicting_path(target_path: Path) -> Path:
    """Menghasilkan path baru dengan akhiran _1, _2, dst. yang belum ada di disk."""
    stem = target_path.stem
    suffix = target_path.suffix
    parent = target_path.parent
    counter = 1
    while True:
        candidate = parent / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def _is_same_file(src: Path, dst: Path) -> bool:
    try:
        return dst.exists() and src.resolve() == dst.resolve()
    except OSError:
        return False


def export_photos(
    entries: list[PhotoEntry],
    destination_dir: str | Path,
    conflict_policy: ConflictPolicy = ConflictPolicy.RENAME,
    preserve_subfolders: bool = False,
    cancel_event: threading.Event | None = None,
    progress_callback: CopyProgressCallback | None = None,
) -> ExportReport:
    """Menyalin foto terpilih ke folder tujuan secara aman tanpa mengubah berkas asli.

    Menggunakan `shutil.copy2` untuk mempertahankan metadata timestamp file.
    """
    start_time = time.perf_counter()
    dest_root = Path(destination_dir)
    dest_root.mkdir(parents=True, exist_ok=True)

    report = ExportReport(
        destination_dir=dest_root,
        total_requested=len(entries),
    )

    total = len(entries)
    for idx, entry in enumerate(entries, start=1):
        if cancel_event is not None and cancel_event.is_set():
            report.was_cancelled = True
            break

        if progress_callback is not None:
            progress_callback(idx - 1, total, entry.filename)

        src_path = entry.path
        if not src_path.exists() or not src_path.is_file():
            report.failed_items.append((src_path, "Berkas sumber tidak ditemukan."))
            continue

        if preserve_subfolders:
            target_path = dest_root / Path(entry.relative_path)
            try:
                target_path.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                report.failed_items.append((src_path, f"Gagal membuat subfolder: {exc}"))
                continue
        else:
            target_path = dest_root / entry.filename

        renamed = False
        if target_path.exists():
            same_file = _is_same_file(src_path, target_path)
            if same_file:
                # Jangan pernah menimpa file sumber itu sendiri
                if conflict_policy == ConflictPolicy.RENAME:
                    target_path = resolve_non_conflicting_path(target_path)
                    renamed = True
                else:
                    report.skipped_count += 1
                    continue
            else:
                if conflict_policy == ConflictPolicy.SKIP:
                    report.skipped_count += 1
                    continue
                elif conflict_policy == ConflictPolicy.RENAME:
                    target_path = resolve_non_conflicting_path(target_path)
                    renamed = True
                elif conflict_policy == ConflictPolicy.OVERWRITE:
                    pass

        try:
            shutil.copy2(src_path, target_path)
            if renamed:
                report.renamed_count += 1
            else:
                report.copied_count += 1
            report.total_bytes_copied += entry.size_bytes
        except OSError as exc:
            report.failed_items.append((src_path, str(exc)))

    if progress_callback is not None and not report.was_cancelled:
        progress_callback(total, total, "Selesai")

    report.elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    return report
