"""Mesin pencarian foto cepat O(1) berbasis hash-map untuk koleksi besar."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

from wedpick.config.constants import SUPPORTED_IMAGE_EXTENSIONS
from wedpick.models.photo import PhotoEntry, PhotoIndex, SearchResult, SearchResultItem

_ZERO_WIDTH_CHARS = "\ufeff\u200b\u200c\u200d"
_STRIP_CHARS = " \t\r\n" + _ZERO_WIDTH_CHARS

# Awalan nomor urut daftar di depan baris yang diikuti target.
# Wajib memiliki pemisah eksplisit agar nama file seperti "50.jpg", "0050.NEF",
# "50.001", "2026-01-01_198.jpg", "01-198.jpg", "(50).jpg", dan "12:30" tidak tersentuh.
_LIST_INDEX_PREFIX_RE = re.compile(
    r"^(?:"
    r"(?:#\s*)?[0-9]+\s*\.\s+"
    r"|(?:#\s*)?[0-9]+\s*\)(?:\s+|(?=[^.\s]))"
    r"|\(\s*[0-9]+\s*\)\s+"
    r"|(?:#\s*)?[0-9]+(?:\s*:\s+|\s+:\s*)"
    r"|(?:#\s*)?[0-9]+(?:\s*[-–—]\s+|\s+[-–—]\s*)"
    r"|#\s*[0-9]+\s+"
    r")"
)
_BARE_LIST_INDEX_RE = re.compile(r"^(?:#\s*)?[0-9]+\s*(?:\.|\)|:|[-–—])\s*$")
_LEADING_POST_INDEX_SEP_RE = re.compile(r"^[-–—•]+\s*")
_TRAILING_NUMBER_RE = re.compile(r"(?:\(([0-9]+)\)|([0-9]+))\s*$")


def _strip_outer_wrappers(text: str) -> str:
    return text.strip(_STRIP_CHARS).strip("\"'").rstrip(",;").strip(_STRIP_CHARS).strip("\"'")


def _split_delimited_line(line: str) -> list[str]:
    """Memecah satu baris berdasarkan koma/titik koma sambil menghormati kutip pembuka segmen."""
    if "," not in line and ";" not in line:
        return [line]

    parts: list[str] = []
    buf: list[str] = []
    quote_char: str | None = None
    at_segment_start = True

    for ch in line:
        if quote_char is not None:
            buf.append(ch)
            if ch == quote_char:
                quote_char = None
            continue

        if at_segment_start:
            if ch in _STRIP_CHARS:
                buf.append(ch)
                continue
            if ch in ("'", '"'):
                quote_char = ch
                at_segment_start = False
                buf.append(ch)
                continue
            if ch in (",", ";"):
                segment = "".join(buf)
                if segment.strip(_STRIP_CHARS):
                    parts.append(segment)
                buf.clear()
                continue
            at_segment_start = False
            buf.append(ch)
            continue

        if ch in (",", ";"):
            segment = "".join(buf)
            if segment.strip(_STRIP_CHARS):
                parts.append(segment)
            buf.clear()
            at_segment_start = True
            continue

        buf.append(ch)

    tail = "".join(buf)
    if tail.strip(_STRIP_CHARS):
        parts.append(tail)
    return parts


def normalize_query_token(
    raw: str,
    extensions: frozenset[str] = SUPPORTED_IMAGE_EXTENSIONS,
) -> str:
    """Membersihkan satu segmen input nama/nomor foto dari nomor urut depan, kutip, tanda baca akhir, dan path."""
    cleaned = _strip_outer_wrappers(raw)
    if not cleaned or _BARE_LIST_INDEX_RE.match(cleaned):
        return ""

    had_list_prefix = False
    prefix_match = _LIST_INDEX_PREFIX_RE.match(cleaned)
    if prefix_match:
        had_list_prefix = True
        cleaned = _strip_outer_wrappers(cleaned[prefix_match.end():])
        cleaned = _LEADING_POST_INDEX_SEP_RE.sub("", cleaned)
        cleaned = _strip_outer_wrappers(cleaned)
        if not cleaned or _BARE_LIST_INDEX_RE.match(cleaned):
            return ""

    had_path = False
    if "/" in cleaned or "\\" in cleaned:
        had_path = True
        cleaned = _strip_outer_wrappers(cleaned.replace("\\", "/").rsplit("/", 1)[-1])
        if not cleaned:
            return ""

    if had_list_prefix and not had_path:
        _stem, ext = os.path.splitext(cleaned.lower())
        if not (ext and ext in extensions):
            trailing_match = _TRAILING_NUMBER_RE.search(cleaned.rstrip("."))
            if trailing_match:
                return trailing_match.group(1) or trailing_match.group(2)

    return cleaned


def parse_query_tokens(
    raw_text: str,
    extensions: frozenset[str] = SUPPORTED_IMAGE_EXTENSIONS,
) -> list[str]:
    """Mem-parse teks input multi-baris atau daftar pisah koma/titik koma menjadi token target bersih."""
    if not raw_text:
        return []
    if "\n" not in raw_text and "\r" not in raw_text and "," not in raw_text and ";" not in raw_text:
        token = normalize_query_token(raw_text, extensions=extensions)
        return [token] if token else []

    tokens: list[str] = []
    for line in raw_text.splitlines():
        if not line.strip(_STRIP_CHARS):
            continue
        for segment in _split_delimited_line(line):
            token = normalize_query_token(segment, extensions=extensions)
            if token:
                tokens.append(token)
    return tokens


def search_index(
    index: PhotoIndex,
    raw_queries: list[str],
    extensions: frozenset[str] = SUPPORTED_IMAGE_EXTENSIONS,
) -> SearchResult:
    """Mencari daftar nama file dalam PhotoIndex dengan kompleksitas O(1) per nama.

    Mendukung:
    - Daftar bernomor urut (mis. `50. historysid 198` -> mengabaikan `50.`, mencari angka belakang `198`)
    - Daftar pisah baris, koma, maupun titik koma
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
        for token in parse_query_tokens(raw, extensions=extensions):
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

    # Jika query berupa angka saja (mis. "198"), cocokkan semua file dengan angka tersebut di akhir nama
    # sebelum fallback stem agar "198.jpg" tidak menutupi "DSC_0198.NEF" atau "historysid 198.JPG".
    if q_lower.isascii() and q_lower.isdigit():
        num_hits = by_trailing_number.get(q_lower)
        if num_hits:
            return num_hits
        stripped = q_lower.lstrip("0") or "0"
        if stripped != q_lower:
            num_hits = by_trailing_number.get(stripped)
            if num_hits:
                return num_hits
        return []

    # Jika tidak berakhiran ekstensi gambar, cari berdasarkan stem (nama dasar tanpa ekstensi)
    stem_hits = by_stem.get(q_lower)
    if stem_hits:
        return stem_hits

    # Fallback: siapa tahu pengguna memasukkan nama lengkap dengan ekstensi tidak umum
    return by_filename.get(q_lower, [])
