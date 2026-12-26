"""Model data utama WedPick untuk entri foto, indeks, hasil pencarian, dan ekspor."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

_TRAILING_DIGITS_RE = re.compile(r"(?:\((\d+)\)|(\d+))\s*$")


def format_file_size(size_bytes: int) -> str:
    """Memformat ukuran byte menjadi string mudah dibaca (B, KB, MB, GB)."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    kb = size_bytes / 1024.0
    if kb < 1024.0:
        return f"{kb:.1f} KB"
    mb = kb / 1024.0
    if mb < 1024.0:
        return f"{mb:.1f} MB"
    gb = mb / 1024.0
    return f"{gb:.2f} GB"


@dataclass(frozen=True, slots=True)
class PhotoEntry:
    """Representasi satu berkas foto yang ditemukan saat pemindaian folder."""

    path: Path
    relative_path: str
    filename: str
    stem: str
    extension: str
    filename_lower: str
    stem_lower: str
    size_bytes: int
    mtime: float

    @property
    def parent_relative(self) -> str:
        """Lokasi subfolder relatif terhadap folder akar."""
        parent = Path(self.relative_path).parent
        parent_str = parent.as_posix()
        return "(Folder Utama)" if parent_str in ("", ".") else parent_str

    @property
    def size_formatted(self) -> str:
        return format_file_size(self.size_bytes)

    @property
    def cache_key_parts(self) -> tuple[str, int, float]:
        return (str(self.path), self.size_bytes, self.mtime)


@dataclass
class PhotoIndex:
    """Indeks hash-map O(1) untuk seluruh foto dalam folder akar."""

    root_folder: Path
    entries: list[PhotoEntry] = field(default_factory=list)
    by_filename: dict[str, list[PhotoEntry]] = field(default_factory=dict)
    by_stem: dict[str, list[PhotoEntry]] = field(default_factory=dict)
    by_trailing_number: dict[str, list[PhotoEntry]] = field(default_factory=dict)
    folder_count: int = 0
    skipped_errors: int = 0
    scan_duration_ms: float = 0.0

    @property
    def total_count(self) -> int:
        return len(self.entries)

    @classmethod
    def from_entries(
        cls,
        root_folder: Path,
        entries: list[PhotoEntry],
        folder_count: int = 0,
        skipped_errors: int = 0,
        scan_duration_ms: float = 0.0,
    ) -> PhotoIndex:
        """Membangun indeks O(1) berdasarkan nama file lengkap dan nama dasar (stem)."""
        by_filename: dict[str, list[PhotoEntry]] = {}
        by_stem: dict[str, list[PhotoEntry]] = {}
        by_trailing_number: dict[str, list[PhotoEntry]] = {}

        for entry in entries:
            by_filename.setdefault(entry.filename_lower, []).append(entry)
            by_stem.setdefault(entry.stem_lower, []).append(entry)
            m = _TRAILING_DIGITS_RE.search(entry.stem_lower)
            if m:
                digits = m.group(1) or m.group(2)
                by_trailing_number.setdefault(digits, []).append(entry)
                stripped = digits.lstrip("0") or "0"
                if stripped != digits:
                    by_trailing_number.setdefault(stripped, []).append(entry)

        return cls(
            root_folder=root_folder,
            entries=entries,
            by_filename=by_filename,
            by_stem=by_stem,
            by_trailing_number=by_trailing_number,
            folder_count=folder_count,
            skipped_errors=skipped_errors,
            scan_duration_ms=scan_duration_ms,
        )


@dataclass(frozen=True, slots=True)
class SearchResultItem:
    """Satu item foto hasil pencarian beserta metadata kecocokan."""

    query: str
    entry: PhotoEntry
    is_duplicate: bool = False
    duplicate_group_size: int = 1


@dataclass
class SearchResult:
    """Hasil lengkap dari pencarian daftar nama file klien."""

    raw_query_count: int = 0
    unique_query_count: int = 0
    all_items: list[SearchResultItem] = field(default_factory=list)
    unique_items: list[SearchResultItem] = field(default_factory=list)
    duplicate_items: list[SearchResultItem] = field(default_factory=list)
    missing_queries: list[str] = field(default_factory=list)
    found_query_count: int = 0
    duplicate_query_count: int = 0
    elapsed_ms: float = 0.0

    @property
    def total_found_files(self) -> int:
        return len(self.all_items)

    @property
    def total_duplicate_files(self) -> int:
        return len(self.duplicate_items)

    @property
    def total_missing(self) -> int:
        return len(self.missing_queries)


class ConflictPolicy(str, Enum):
    """Strategi penanganan bila file dengan nama sama sudah ada di folder tujuan."""

    RENAME = "rename"
    SKIP = "skip"
    OVERWRITE = "overwrite"


@dataclass
class ExportReport:
    """Ringkasan hasil proses penyalinan foto terpilih."""

    destination_dir: Path
    total_requested: int = 0
    copied_count: int = 0
    renamed_count: int = 0
    skipped_count: int = 0
    failed_items: list[tuple[Path, str]] = field(default_factory=list)
    total_bytes_copied: int = 0
    elapsed_ms: float = 0.0
    was_cancelled: bool = False

    @property
    def success_count(self) -> int:
        return self.copied_count + self.renamed_count

    @property
    def failed_count(self) -> int:
        return len(self.failed_items)
