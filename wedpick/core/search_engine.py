"""Mesin pencarian foto cepat O(1) berbasis hash-map untuk koleksi besar."""

from __future__ import annotations

import os
import time
from pathlib import Path

from wedpick.config.constants import SUPPORTED_IMAGE_EXTENSIONS
from wedpick.models.photo import PhotoEntry, PhotoIndex, SearchResult, SearchResultItem


def normalize_query_token(raw: str) -> str:
    """Membersihkan satu baris input nama file dari spasi, kutip, tanda baca akhir, dan path."""
    cleaned = raw.strip().strip("\"'").rstrip(",;").strip().strip("\"'")
    if not cleaned:
        return ""
    if "/" in cleaned or "\\" in cleaned:
        cleaned = cleaned.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return cleaned


def search_index(
    index: PhotoIndex,
    raw_queries: list[str],
    extensions: frozenset[str] = SUPPORTED_IMAGE_EXTENSIONS,
) -> SearchResult:
    """Mencari daftar nama file dalam PhotoIndex dengan kompleksitas O(1) per nama.

    Mendukung:
    - Nama tanpa ekstensi (mis. `IMG_1024` -> cocok dengan `IMG_1024.JPG`, `IMG_1024.png`, dll.)
    - Nama dengan ekstensi (mis. `IMG_1024.JPG` -> cocok persis tanpa peka huruf besar/kecil)
    - Nama file yang mengandung titik non-ekstensi (mis. `Akad.001` -> cocok dengan `Akad.001.JPG`)
    - Deteksi duplikat (lebih dari satu file cocok untuk satu nama)
    - Deteksi file tidak ditemukan
    """
    start_time = time.perf_counter()

    # Bersihkan & deduplikasi query secara case-insensitive sambil mempertahankan urutan asli
    unique_queries: list[str] = []
    seen_queries: set[str] = set()
    raw_count = 0

    for raw in raw_queries:
        token = normalize_query_token(raw)
        if not token:
            continue
        raw_count += 1
        key = token.lower()
        if key not in seen_queries:
            seen_queries.add(key)
            unique_queries.append(token)

    all_items: list[SearchResultItem] = []
    unique_items: list[SearchResultItem] = []
    duplicate_items: list[SearchResultItem] = []
    missing_queries: list[str] = []

    seen_paths: set[Path] = set()
    found_query_count = 0
    duplicate_query_count = 0

    by_filename = index.by_filename
    by_stem = index.by_stem
    by_trailing_number = index.by_trailing_number

    for query in unique_queries:
        matches = _lookup_single_query(query, by_filename, by_stem, by_trailing_number, extensions)
        if not matches:
            missing_queries.append(query)
            continue

        found_query_count += 1
        is_dup = len(matches) > 1
        if is_dup:
            duplicate_query_count += 1

        # Urutkan hasil per query berdasarkan relative_path agar konsisten & mudah dibandingkan
        ordered_matches = sorted(matches, key=lambda e: e.relative_path.lower()) if is_dup else matches

        for entry in ordered_matches:
            if entry.path in seen_paths:
                continue
            seen_paths.add(entry.path)
            item = SearchResultItem(
                query=query,
                entry=entry,
                is_duplicate=is_dup,
                duplicate_group_size=len(ordered_matches),
            )
            all_items.append(item)
            if is_dup:
                duplicate_items.append(item)
            else:
                unique_items.append(item)

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    return SearchResult(
        raw_query_count=raw_count,
        unique_query_count=len(unique_queries),
        all_items=all_items,
        unique_items=unique_items,
        duplicate_items=duplicate_items,
        missing_queries=missing_queries,
        found_query_count=found_query_count,
        duplicate_query_count=duplicate_query_count,
        elapsed_ms=elapsed_ms,
    )


def _lookup_single_query(
    query: str,
    by_filename: dict[str, list[PhotoEntry]],
    by_stem: dict[str, list[PhotoEntry]],
    by_trailing_number: dict[str, list[PhotoEntry]],
    extensions: frozenset[str],
) -> list[PhotoEntry]:
    """Melakukan pencarian O(1) pada indeks untuk satu query tunggal."""
    q_lower = query.lower()
    _stem, ext = os.path.splitext(q_lower)

    # Jika query berakhiran ekstensi gambar yang didukung, cari kecocokan nama file persis
    if ext and ext in extensions:
        exact = by_filename.get(q_lower)
        if exact:
            return exact
        return []

    # Jika tidak berakhiran ekstensi gambar, cari berdasarkan stem (nama dasar tanpa ekstensi)
    stem_hits = by_stem.get(q_lower)
    if stem_hits:
        return stem_hits

    # Jika query berupa angka saja (mis. "32" untuk "HISTORYSID32"), cocokkan angka di akhir nama file
    if q_lower.isdigit():
        num_hits = by_trailing_number.get(q_lower)
        if num_hits:
            return num_hits
        stripped = q_lower.lstrip("0") or "0"
        if stripped != q_lower:
            num_hits = by_trailing_number.get(stripped)
            if num_hits:
                return num_hits

    # Fallback: siapa tahu pengguna memasukkan nama lengkap dengan ekstensi tidak umum
    return by_filename.get(q_lower, [])
