"""Generator & cache thumbnail berbasis Pillow dengan dukungan orientasi EXIF."""

from __future__ import annotations

import hashlib
import io
import os
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

# Izinkan gambar beresolusi sangat tinggi (kamera medium format / panorama wedding)
Image.MAX_IMAGE_PIXELS = 250_000_000


def compute_thumbnail_cache_key(
    path: str | Path,
    size_bytes: int,
    mtime: float,
    target_size: int,
) -> str:
    """Menghasilkan hash deterministik unik untuk berkas foto + ukuran thumbnail."""
    raw = f"{Path(path)}|{size_bytes}|{mtime:.6f}|{target_size}"
    return hashlib.sha1(raw.encode("utf-8", errors="replace")).hexdigest()


def get_disk_cache_path(cache_dir: Path, cache_key: str) -> Path:
    """Mengembalikan path berkas thumbnail di disk cache."""
    return cache_dir / f"{cache_key}.jpg"


def _flatten_to_rgb(img: Image.Image) -> Image.Image:
    """Mengonversi berbagai mode warna Pillow ke RGB yang aman untuk disimpan sebagai JPEG."""
    if img.mode == "RGB":
        return img
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (245, 245, 242))
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    return img.convert("RGB")


def generate_thumbnail_bytes(
    path: Path,
    size_bytes: int,
    mtime: float,
    target_size: int,
    cache_dir: Path | None = None,
    dpr: int = 2,
) -> bytes | None:
    """Memuat thumbnail JPEG dari disk cache atau membuatnya secara efisien dengan Pillow.

    Mengembalikan bytes JPEG siap muat ke QImage, atau None jika format tidak didukung Pillow.
    """
    pixel_target = max(120, int(target_size) * max(1, dpr))
    disk_path: Path | None = None

    if cache_dir is not None:
        key = compute_thumbnail_cache_key(path, size_bytes, mtime, pixel_target)
        disk_path = get_disk_cache_path(cache_dir, key)
        try:
            if disk_path.exists() and disk_path.stat().st_size > 0:
                return disk_path.read_bytes()
        except OSError:
            pass

    try:
        with Image.open(path) as img:
            # draft() mempercepat decoding JPEG resolusi besar 4-8x
            if img.format == "JPEG":
                try:
                    img.draft("RGB", (pixel_target * 2, pixel_target * 2))
                except Exception:  # noqa: BLE001
                    pass

            # Hormati rotasi EXIF agar foto potret tidak miring
            img = ImageOps.exif_transpose(img)
            img.thumbnail((pixel_target, pixel_target), Image.Resampling.LANCZOS)
            rgb = _flatten_to_rgb(img)

            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=84)
            data = buf.getvalue()
    except Exception:  # noqa: BLE001
        return None

    if disk_path is not None:
        _atomic_write_bytes(disk_path, data)

    return data


def load_preview_image_bytes(
    path: Path,
    max_dimension: int = 2200,
) -> tuple[bytes | None, tuple[int, int]]:
    """Memuat gambar berkualitas tinggi untuk dialog pratinjau beserta resolusi aslinya."""
    try:
        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img)
            orig_size = (img.width, img.height)

            if max(orig_size) > max_dimension:
                img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

            rgb = _flatten_to_rgb(img)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=92)
            return buf.getvalue(), orig_size
    except Exception:  # noqa: BLE001
        return None, (0, 0)


def _atomic_write_bytes(target_path: Path, data: bytes) -> None:
    """Menulis file cache secara atomik agar aman untuk akses multi-thread."""
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".thumb_", suffix=".tmp", dir=str(target_path.parent))
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp_name, target_path)
        except OSError:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    except OSError:
        pass
