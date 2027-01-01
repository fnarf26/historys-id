"""Decoder foto & kamera RAW terpadu (LibRaw/rawpy + Pillow dengan plugin HEIF/JXL/AVIF)."""

from __future__ import annotations

import io
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from wedpick.config.constants import RAW_IMAGE_EXTENSIONS

# Izinkan gambar beresolusi sangat tinggi (kamera medium format / panorama wedding)
Image.MAX_IMAGE_PIXELS = 250_000_000

_PLUGIN_LOCK = threading.Lock()
_PLUGINS_REGISTERED = False

_EXIF_ORIENTATION_TAG = 274
_ALPHA_MODES = frozenset({"RGBA", "LA", "PA", "RGBa", "La"})
_BG_COLOR = (245, 245, 242)

# Pemetaan orientasi LibRaw (dcraw flip) ke rotasi CCW Pillow Transpose
_RAW_FLIP_MAP = {
    3: Image.Transpose.ROTATE_180,
    5: Image.Transpose.ROTATE_90,
    6: Image.Transpose.ROTATE_270,
}


def ensure_image_plugins_registered() -> None:
    """Mendaftarkan plugin Pillow tambahan (HEIF/HEIC/HIF dan JPEG XL) sekali secara thread-safe."""
    global _PLUGINS_REGISTERED
    if _PLUGINS_REGISTERED:
        return
    with _PLUGIN_LOCK:
        if _PLUGINS_REGISTERED:
            return
        try:
            import pillow_heif

            pillow_heif.register_heif_opener()
        except Exception:  # noqa: BLE001
            pass
        try:
            import pillow_jxl  # noqa: F401
        except Exception:  # noqa: BLE001
            pass
        _PLUGINS_REGISTERED = True


def flatten_to_rgb(img: Image.Image) -> Image.Image:
    """Mengonversi berbagai mode warna Pillow (termasuk alpha, 16-bit, integer, float) ke RGB 8-bit."""
    mode = img.mode
    if mode == "RGB":
        return img
    if mode in _ALPHA_MODES or (mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, _BG_COLOR)
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    if mode.startswith("I;16"):
        return _scale_16bit_to_rgb(img)
    if mode == "I":
        return _scale_int_to_rgb(img)
    if mode == "F":
        return _scale_float_to_rgb(img)
    return img.convert("RGB")


def _scale_16bit_to_rgb(img: Image.Image) -> Image.Image:
    """Mengubah mode 16-bit (I;16, I;16L, I;16B, dll.) ke RGB 8-bit tanpa clipping putih."""
    try:
        return img.point(lambda v: v * (1.0 / 256.0), mode="L").convert("RGB")
    except Exception:  # noqa: BLE001
        import numpy as np

        arr = np.asarray(img)
        if arr.dtype.itemsize >= 2:
            scaled = (arr.astype(np.uint32) >> 8).clip(0, 255).astype(np.uint8)
        else:
            scaled = arr.astype(np.uint8)
        return Image.fromarray(scaled, mode="L").convert("RGB")


def _scale_int_to_rgb(img: Image.Image) -> Image.Image:
    """Mengubah mode integer 32-bit Pillow ('I') ke RGB 8-bit."""
    extrema = img.getextrema()
    if not isinstance(extrema, tuple) or len(extrema) != 2:
        return img.convert("L").convert("RGB")
    lo, hi = float(extrema[0]), float(extrema[1])
    if hi <= 255.0 and lo >= 0.0:
        return img.convert("L").convert("RGB")
    if hi <= 65535.0 and lo >= 0.0:
        return img.point(lambda v: v * (1.0 / 256.0), mode="L").convert("RGB")
    span = hi - lo
    if span <= 0.0:
        return Image.new("RGB", img.size, (0, 0, 0))
    scale = 255.0 / span
    return img.point(lambda v: (v - lo) * scale, mode="L").convert("RGB")


def _scale_float_to_rgb(img: Image.Image) -> Image.Image:
    """Mengubah mode float Pillow ('F') ke RGB 8-bit dengan penanganan nilai non-finite."""
    import numpy as np

    arr = np.asarray(img, dtype=np.float32)
    finite_mask = np.isfinite(arr)
    if not np.any(finite_mask):
        return Image.new("RGB", img.size, (0, 0, 0))
    vals = arr[finite_mask]
    lo = float(vals.min())
    hi = float(vals.max())
    if hi <= lo:
        return Image.new("RGB", img.size, (0, 0, 0))
    norm = np.where(finite_mask, arr, lo)
    scaled = ((norm - lo) * (255.0 / (hi - lo))).clip(0, 255).astype(np.uint8)
    return Image.fromarray(scaled, mode="L").convert("RGB")


def _get_exif_orientation(img: Image.Image) -> int:
    try:
        exif = img.getexif()
        val = exif.get(_EXIF_ORIENTATION_TAG, 1)
        return int(val) if val else 1
    except Exception:  # noqa: BLE001
        return 1


def _apply_raw_flip(
    img: Image.Image,
    flip: int,
    sensor_size: tuple[int, int],
) -> Image.Image:
    """Menerapkan orientasi sensor RAW hanya bila belum diputar oleh EXIF atau kamera."""
    transpose = _RAW_FLIP_MAP.get(flip)
    if transpose is None:
        return img
    if flip in (5, 6):
        raw_w, raw_h = sensor_size
        if raw_w > 0 and raw_h > 0 and raw_w != raw_h and img.width != img.height:
            # Hindari rotasi ganda jika kamera sudah menyimpan preview JPEG dalam orientasi akhir
            if (img.width > img.height) != (raw_w > raw_h):
                return img
    return img.transpose(transpose)


def _encode_jpeg_bytes(
    img: Image.Image,
    max_dim: int,
    jpeg_quality: int,
) -> bytes:
    if max(img.width, img.height) > max_dim:
        img = img.copy()
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    rgb = flatten_to_rgb(img)
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=jpeg_quality)
    return buf.getvalue()


@contextmanager
def _open_rawpy(path: Path, rawpy_mod: Any) -> Iterator[Any]:
    """Membuka file RAW secara aman termasuk path Unicode pada Windows."""
    try:
        raw = rawpy_mod.imread(str(path))
    except (OSError, UnicodeEncodeError, rawpy_mod.LibRawError):
        with open(path, "rb") as fh:
            raw = rawpy_mod.imread(fh)
    try:
        yield raw
    finally:
        raw.close()


def _raw_full_dimensions(sizes: Any, flip: int) -> tuple[int, int]:
    """Menentukan dimensi akhir gambar RAW setelah memperhitungkan orientasi LibRaw."""
    iwidth = int(getattr(sizes, "iwidth", 0) or 0)
    iheight = int(getattr(sizes, "iheight", 0) or 0)
    width = int(getattr(sizes, "width", 0) or 0)
    height = int(getattr(sizes, "height", 0) or 0)

    base_w, base_h = (iwidth, iheight) if (iwidth > 0 and iheight > 0) else (width, height)
    if base_w <= 0 or base_h <= 0:
        return (0, 0)
    # Pada rawpy 0.28 / LibRaw 0.22, iwidth/iheight tetap dalam orientasi sensor sebelum flip
    if flip in (5, 6):
        return (base_h, base_w)
    return (base_w, base_h)


def _decode_raw_to_jpeg(
    path: Path,
    max_dim: int,
    jpeg_quality: int,
    prefer_embedded: bool,
) -> tuple[bytes | None, tuple[int, int]]:
    """Mendecode file kamera RAW melalui LibRaw (prioritas embedded preview, fallback postprocess)."""
    try:
        import rawpy
    except ImportError:
        return None, (0, 0)

    try:
        with _open_rawpy(path, rawpy) as raw:
            sizes = raw.sizes
            flip = int(getattr(sizes, "flip", 0) or 0)
            sensor_size = (
                int(getattr(sizes, "width", 0) or 0),
                int(getattr(sizes, "height", 0) or 0),
            )
            full_size = _raw_full_dimensions(sizes, flip)
            max_full = max(full_size) if full_size[0] > 0 and full_size[1] > 0 else 0

            fallback_img: Image.Image | None = None
            fallback_orig_size: tuple[int, int] = (0, 0)

            # Jalur cepat: ekstrak embedded thumbnail / preview JPEG atau BITMAP di dalam file RAW
            try:
                thumb = raw.extract_thumb()
            except Exception:  # noqa: BLE001
                thumb = None

            if thumb is not None:
                thumb_img: Image.Image | None = None
                try:
                    if thumb.format == rawpy.ThumbFormat.JPEG:
                        with Image.open(io.BytesIO(thumb.data)) as parsed:
                            exif_orient = _get_exif_orientation(parsed)
                            parsed = ImageOps.exif_transpose(parsed)
                            if exif_orient == 1:
                                parsed = _apply_raw_flip(parsed, flip, sensor_size)
                            thumb_img = parsed.copy()
                    elif thumb.format == rawpy.ThumbFormat.BITMAP:
                        parsed_bmp = Image.fromarray(thumb.data)
                        thumb_img = _apply_raw_flip(parsed_bmp, flip, sensor_size)
                except Exception:  # noqa: BLE001
                    thumb_img = None

                if thumb_img is not None and thumb_img.width > 0 and thumb_img.height > 0:
                    thumb_max = max(thumb_img.width, thumb_img.height)
                    if prefer_embedded:
                        min_acceptable = min(max_dim // 2, 240)
                    else:
                        min_acceptable = min(max_dim, 1200)
                    if max_full > 0:
                        min_acceptable = min(min_acceptable, max_full)

                    if thumb_max >= max(1, min_acceptable):
                        data = _encode_jpeg_bytes(thumb_img, max_dim=max_dim, jpeg_quality=jpeg_quality)
                        report_size = full_size if full_size[0] > 0 and full_size[1] > 0 else (thumb_img.width, thumb_img.height)
                        return data, report_size

                    fallback_img = thumb_img
                    fallback_orig_size = (thumb_img.width, thumb_img.height)

            # Jalur fallback / resolusi penuh: LibRaw demosaic (LibRaw otomatis menerapkan sizes.flip)
            try:
                use_half = prefer_embedded or (max_full >= max_dim * 2 if max_full > 0 else False)
                rgb = raw.postprocess(use_camera_wb=True, half_size=use_half, output_bps=8)
                decoded = Image.fromarray(rgb)
                if decoded.width > 0 and decoded.height > 0:
                    if full_size == (0, 0):
                        scale = 2 if use_half else 1
                        full_size = (decoded.width * scale, decoded.height * scale)
                    data = _encode_jpeg_bytes(decoded, max_dim=max_dim, jpeg_quality=jpeg_quality)
                    return data, full_size
            except Exception:  # noqa: BLE001
                if fallback_img is not None:
                    data = _encode_jpeg_bytes(fallback_img, max_dim=max_dim, jpeg_quality=jpeg_quality)
                    report_size = full_size if full_size[0] > 0 and full_size[1] > 0 else fallback_orig_size
                    return data, report_size
    except Exception:  # noqa: BLE001
        return None, (0, 0)

    return None, (0, 0)


def _decode_pillow_to_jpeg(
    path: Path,
    max_dim: int,
    jpeg_quality: int,
    use_jpeg_draft: bool,
) -> tuple[bytes | None, tuple[int, int]]:
    """Mendecode gambar standar & modern melalui Pillow + plugin HEIF/JXL/AVIF."""
    ensure_image_plugins_registered()
    try:
        with Image.open(path) as img:
            # draft() mempercepat decoding JPEG resolusi besar 4-8x
            if use_jpeg_draft and img.format == "JPEG":
                try:
                    img.draft("RGB", (max_dim * 2, max_dim * 2))
                except Exception:  # noqa: BLE001
                    pass

            # Hormati rotasi EXIF agar foto potret tidak miring
            img = ImageOps.exif_transpose(img)
            if img.width <= 0 or img.height <= 0:
                return None, (0, 0)
            orig_size = (img.width, img.height)
            data = _encode_jpeg_bytes(img, max_dim=max_dim, jpeg_quality=jpeg_quality)
            return data, orig_size
    except Exception:  # noqa: BLE001
        return None, (0, 0)


def decode_thumbnail_jpeg(
    path: Path,
    pixel_target: int,
    quality: int = 84,
) -> bytes | None:
    """Mendecode thumbnail foto/RAW menjadi bytes JPEG siap tampil di QImage."""
    is_raw = path.suffix.lower() in RAW_IMAGE_EXTENSIONS
    if is_raw:
        data, _ = _decode_raw_to_jpeg(path, max_dim=pixel_target, jpeg_quality=quality, prefer_embedded=True)
        if data:
            return data
        data, _ = _decode_pillow_to_jpeg(path, max_dim=pixel_target, jpeg_quality=quality, use_jpeg_draft=True)
        return data

    data, _ = _decode_pillow_to_jpeg(path, max_dim=pixel_target, jpeg_quality=quality, use_jpeg_draft=True)
    if data:
        return data
    data, _ = _decode_raw_to_jpeg(path, max_dim=pixel_target, jpeg_quality=quality, prefer_embedded=True)
    return data


def decode_preview_jpeg(
    path: Path,
    max_dimension: int = 2200,
    quality: int = 92,
) -> tuple[bytes | None, tuple[int, int]]:
    """Mendecode pratinjau resolusi tinggi foto/RAW menjadi bytes JPEG beserta dimensi asli."""
    is_raw = path.suffix.lower() in RAW_IMAGE_EXTENSIONS
    if is_raw:
        result = _decode_raw_to_jpeg(path, max_dim=max_dimension, jpeg_quality=quality, prefer_embedded=False)
        if result[0]:
            return result
        return _decode_pillow_to_jpeg(path, max_dim=max_dimension, jpeg_quality=quality, use_jpeg_draft=False)

    result = _decode_pillow_to_jpeg(path, max_dim=max_dimension, jpeg_quality=quality, use_jpeg_draft=False)
    if result[0]:
        return result
    return _decode_raw_to_jpeg(path, max_dim=max_dimension, jpeg_quality=quality, prefer_embedded=False)
