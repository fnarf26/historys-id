"""Pengujian dukungan semua format file foto & kamera RAW (scan, search, decode, Qt)."""

from __future__ import annotations

import io
import os
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pillow_heif
import pillow_jxl  # noqa: F401
import rawpy
from PIL import Image

from wedpick.app import create_application
from wedpick.config.constants import (
    RAW_IMAGE_EXTENSIONS,
    STANDARD_IMAGE_EXTENSIONS,
    SUPPORTED_IMAGE_EXTENSIONS,
)
from wedpick.config.settings import AppSettings
from wedpick.core.image_loader import (
    ensure_image_plugins_registered,
    flatten_to_rgb,
)
from wedpick.core.scanner import scan_folder
from wedpick.core.search_engine import search_index
from wedpick.core.thumbnail_cache import generate_thumbnail_bytes, load_preview_image_bytes
from wedpick.models.photo import SearchResultItem
from wedpick.ui.dialogs.preview_dialog import PhotoPreviewDialog
from wedpick.ui.theme import get_palette
from wedpick.workers.thumbnail_worker import ThumbnailManager

pillow_heif.register_heif_opener()


def _tiff_entry(tag: int, typ: int, count: int, val: int | bytes) -> bytes:
    if isinstance(val, bytes):
        assert len(val) <= 4
        raw_val = val.ljust(4, b"\x00")
    elif typ == 3 and count == 1:
        raw_val = struct.pack("<HH", val, 0)
    elif typ == 4 and count == 1:
        raw_val = struct.pack("<I", val)
    else:
        raw_val = struct.pack("<I", val)
    return struct.pack("<HHI", tag, typ, count) + raw_val


def _build_synthetic_dng(
    width: int = 64,
    height: int = 40,
    orientation: int = 1,
    embed_jpeg: bool = False,
    jpeg_size: tuple[int, int] | None = None,
    jpeg_color: tuple[int, int, int] = (40, 120, 200),
    make: bytes = b"NIKONTEST\x00",
    model: bytes = b"Z6TEST\x00",
) -> bytes:
    """Membangun berkas DNG/TIFF-EP Bayer 16-bit uncompressed minimal yang valid untuk LibRaw."""
    bayer = np.zeros((height, width), dtype="<u2")
    # Pola RGGB dengan gradien halus agar demosaic & orientasi mudah diverifikasi
    yy, xx = np.indices((height, width))
    base = ((xx * 500) + (yy * 400)).clip(2000, 50000).astype("<u2")
    bayer[0::2, 0::2] = (base[0::2, 0::2] * 1.1).clip(0, 65000).astype("<u2")
    bayer[0::2, 1::2] = base[0::2, 1::2]
    bayer[1::2, 0::2] = base[1::2, 0::2]
    bayer[1::2, 1::2] = (base[1::2, 1::2] * 0.85).clip(0, 65000).astype("<u2")
    pixel_bytes = bayer.tobytes()

    ifd0_start = 8
    raw_entry_count = 16
    ifd0_next_offset_pos = ifd0_start + 2 + raw_entry_count * 12

    extras = bytearray()
    extras_base = ifd0_next_offset_pos + 4

    def add_extra(blob: bytes) -> int:
        off = extras_base + len(extras)
        extras.extend(blob)
        if len(extras) % 2:
            extras.append(0)
        return off

    make_off = add_extra(make)
    model_off = add_extra(model)
    pix_off = add_extra(pixel_bytes)

    ifd1_offset = 0
    ifd1_blob = b""
    if embed_jpeg:
        jsize = jpeg_size or (width, height)
        jbuf = io.BytesIO()
        thumb_img = Image.new("RGB", jsize, jpeg_color)
        thumb_img.save(jbuf, format="JPEG", quality=90)
        jpeg_bytes = jbuf.getvalue()

        jpeg_off = add_extra(jpeg_bytes)
        ifd1_offset = extras_base + len(extras)
        ifd1_entries = [
            (254, 4, 1, 1),                # NewSubfileType = reduced resolution
            (259, 3, 1, 6),                # Compression = JPEG (old-style for LibRaw IFD1)
            (513, 4, 1, jpeg_off),         # JPEGInterchangeFormat
            (514, 4, 1, len(jpeg_bytes)),  # JPEGInterchangeFormatLength
        ]
        ifd1_entries.sort(key=lambda e: e[0])
        ifd1_blob = (
            struct.pack("<H", len(ifd1_entries))
            + b"".join(_tiff_entry(t, tp, c, v) for t, tp, c, v in ifd1_entries)
            + struct.pack("<I", 0)
        )

    entries: list[tuple[int, int, int, int | bytes]] = [
        (254, 4, 1, 0),                           # NewSubfileType = full resolution
        (256, 4, 1, width),                       # ImageWidth
        (257, 4, 1, height),                      # ImageLength
        (258, 3, 1, 16),                          # BitsPerSample
        (259, 3, 1, 1),                           # Compression = None
        (262, 3, 1, 32803),                       # PhotometricInterpretation = CFA
        (271, 2, len(make), make_off),            # Make
        (272, 2, len(model), model_off),          # Model
        (273, 4, 1, pix_off),                     # StripOffsets
        (274, 3, 1, orientation),                 # Orientation
        (277, 3, 1, 1),                           # SamplesPerPixel
        (278, 4, 1, height),                      # RowsPerStrip
        (279, 4, 1, len(pixel_bytes)),            # StripByteCounts
        (33421, 3, 2, struct.pack("<HH", 2, 2)),  # CFARepeatPatternDim
        (33422, 1, 4, b"\x00\x01\x01\x02"),       # CFAPattern = RGGB
        (50706, 1, 4, b"\x01\x04\x00\x00"),       # DNGVersion = 1.4.0.0
    ]
    entries.sort(key=lambda e: e[0])
    assert len(entries) == raw_entry_count

    header = b"II\x2a\x00" + struct.pack("<I", ifd0_start)
    ifd0 = (
        struct.pack("<H", len(entries))
        + b"".join(_tiff_entry(t, tp, c, v) for t, tp, c, v in entries)
        + struct.pack("<I", ifd1_offset)
    )
    return header + ifd0 + bytes(extras) + ifd1_blob


def _build_minimal_psd(width: int = 24, height: int = 16, rgb: tuple[int, int, int] = (200, 90, 50)) -> bytes:
    """Membangun berkas Adobe PSD RGB 8-bit uncompressed minimal yang valid untuk Pillow."""
    header = struct.pack(">4sH6sHIIHH", b"8BPS", 1, b"\x00" * 6, 3, height, width, 8, 3)
    color_mode_data = struct.pack(">I", 0)
    image_resources = struct.pack(">I", 0)
    layer_and_mask = struct.pack(">I", 0)
    compression = struct.pack(">H", 0)
    plane_size = width * height
    planes = bytes([rgb[0]]) * plane_size + bytes([rgb[1]]) * plane_size + bytes([rgb[2]]) * plane_size
    return header + color_mode_data + image_resources + layer_and_mask + compression + planes


class TestPhotoFormats(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        ensure_image_plugins_registered()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_extension_registry_covers_standard_and_raw_only(self) -> None:
        expected_standard = {
            ".jpg", ".jpeg", ".jpe", ".jfif", ".jif", ".jfi", ".mpo",
            ".png", ".apng", ".webp", ".bmp", ".dib", ".tif", ".tiff", ".gif",
            ".heic", ".heif", ".heics", ".heifs", ".hif",
            ".avif", ".avifs", ".jxl",
            ".jp2", ".j2k", ".j2c", ".jpc", ".jpf", ".jpx",
            ".tga", ".ppm", ".pgm", ".pbm", ".pnm", ".psd",
            ".qoi", ".pcx", ".sgi",
        }
        expected_raw = {
            ".nef", ".nrw",
            ".cr2", ".cr3", ".crw",
            ".arw", ".srf", ".sr2",
            ".dng", ".raf", ".orf", ".ori",
            ".rw2", ".raw", ".pef", ".ptx",
            ".srw", ".rwl", ".3fr", ".fff",
            ".iiq", ".x3f",
            ".dcr", ".kdc", ".k25", ".dcs", ".drf",
            ".mrw", ".mdc", ".erf", ".mef", ".mos", ".gpr",
        }
        self.assertTrue(expected_standard.issubset(STANDARD_IMAGE_EXTENSIONS))
        self.assertTrue(expected_raw.issubset(RAW_IMAGE_EXTENSIONS))
        self.assertEqual(SUPPORTED_IMAGE_EXTENSIONS, STANDARD_IMAGE_EXTENSIONS | RAW_IMAGE_EXTENSIONS)
        self.assertTrue(all(ext == ext.lower() and ext.startswith(".") for ext in SUPPORTED_IMAGE_EXTENSIONS))

        for non_photo in (".txt", ".pdf", ".mp4", ".mov", ".xmp", ".db", ".ini", ".zip", ".ps", ".eps"):
            self.assertNotIn(non_photo, SUPPORTED_IMAGE_EXTENSIONS)

    def test_scanner_recognizes_raw_and_modern_case_insensitively_and_ignores_junk(self) -> None:
        photos = self.root / "koleksi"
        (photos / "Kamera_Nikon").mkdir(parents=True)
        (photos / "Kamera_Lain").mkdir(parents=True)

        valid_rel_paths = [
            "Kamera_Nikon/DSC_0001.NEF",
            "Kamera_Nikon/DSC_0001.JPG",
            "Kamera_Nikon/dsc_0002.nef",
            "Kamera_Nikon/HISTORYSID1042.Nef",
            "Kamera_Lain/IMG_0002.CR2",
            "Kamera_Lain/img_0002.cr3",
            "Kamera_Lain/SONY_01.ARW",
            "Kamera_Lain/EDIT_01.DNG",
            "Kamera_Lain/FUJI_01.RAF",
            "Kamera_Lain/OLY_01.ORF",
            "Kamera_Lain/PANA_01.RW2",
            "Kamera_Lain/IOS_01.HEIC",
            "Kamera_Lain/WEB_01.AVIF",
            "Kamera_Lain/MOD_01.JXL",
            "Kamera_Lain/J2K_01.JP2",
            "Kamera_Lain/ANIM_01.WEBP",
            "Kamera_Lain/ART_01.PSD",
            "Kamera_Lain/OLD_01.TGA",
            "Kamera_Lain/NET_01.PPM",
            "Kamera_Lain/GIF_01.GIF",
            "Kamera_Lain/BMP_01.BMP",
            "Kamera_Lain/TIF_01.TIF",
        ]
        for rel in valid_rel_paths:
            (photos / rel).write_bytes(b"placeholder")

        # File sampah / metadata / non-foto harus diabaikan
        junk_rel_paths = [
            "Kamera_Nikon/._DSC_0001.NEF",
            "Kamera_Nikon/.DS_Store",
            "Kamera_Nikon/Thumbs.db",
            "Kamera_Nikon/ehthumbs.db",
            "Kamera_Nikon/desktop.ini",
            "Kamera_Nikon/DSC_0001.xmp",
            "Kamera_Lain/notes.txt",
            "Kamera_Lain/clip.mp4",
        ]
        for rel in junk_rel_paths:
            (photos / rel).write_bytes(b"junk")

        index = scan_folder(photos)
        self.assertEqual(index.total_count, len(valid_rel_paths))
        found_names = {e.filename for e in index.entries}
        for rel in valid_rel_paths:
            self.assertIn(Path(rel).name, found_names)
        for rel in junk_rel_paths:
            self.assertNotIn(Path(rel).name, found_names)

        # Pencarian stem menemukan pasangan RAW + JPG sebagai duplikat
        stem_res = search_index(index, ["DSC_0001"])
        self.assertEqual(stem_res.total_found_files, 2)
        self.assertEqual(stem_res.total_duplicate_files, 2)

        # Pencarian dengan ekstensi case-insensitive
        exact_res = search_index(index, ["dsc_0001.nef", "DSC_0002.NEF", "IMG_0002.CR3"])
        self.assertEqual(
            {item.entry.filename for item in exact_res.all_items},
            {"DSC_0001.NEF", "dsc_0002.nef", "img_0002.cr3"},
        )
        self.assertEqual(exact_res.missing_queries, [])

        # Pencarian angka di akhir nama file RAW
        num_res = search_index(index, ["1042"])
        self.assertEqual([item.entry.filename for item in num_res.all_items], ["HISTORYSID1042.Nef"])

    def test_raw_embedded_preview_decode_nef_upper_and_lower(self) -> None:
        raw_bytes = _build_synthetic_dng(
            width=64,
            height=40,
            orientation=1,
            embed_jpeg=True,
            jpeg_size=(64, 40),
            jpeg_color=(20, 140, 210),
        )
        # Pastikan LibRaw benar-benar mengekstrak embedded thumbnail pada fixture ini
        with rawpy.imread(io.BytesIO(raw_bytes)) as raw:
            thumb = raw.extract_thumb()
            self.assertEqual(thumb.format, rawpy.ThumbFormat.JPEG)

        cache_dir = self.root / "raw_cache"
        for name in ("DSC_0010.NEF", "dsc_0011.nef"):
            path = self.root / name
            path.write_bytes(raw_bytes)
            st = path.stat()

            with mock.patch("rawpy.imread", wraps=rawpy.imread) as spy:
                thumb_bytes = generate_thumbnail_bytes(path, st.st_size, st.st_mtime, 160, cache_dir=cache_dir)
                self.assertGreaterEqual(spy.call_count, 1)

            self.assertIsNotNone(thumb_bytes)
            assert thumb_bytes is not None
            with Image.open(io.BytesIO(thumb_bytes)) as decoded:
                self.assertEqual(decoded.format, "JPEG")
                self.assertEqual(decoded.size, (64, 40))
                pixel = decoded.convert("RGB").getpixel((32, 20))
                self.assertGreater(pixel[2], pixel[0])

            # Pembacaan kedua harus dari disk cache
            cached = generate_thumbnail_bytes(path, st.st_size, st.st_mtime, 160, cache_dir=cache_dir)
            self.assertEqual(thumb_bytes, cached)

            preview_bytes, orig_size = load_preview_image_bytes(path, max_dimension=1200)
            self.assertIsNotNone(preview_bytes)
            assert preview_bytes is not None
            self.assertEqual(orig_size, (64, 40))
            with Image.open(io.BytesIO(preview_bytes)) as pimg:
                self.assertEqual(pimg.format, "JPEG")
                self.assertEqual(pimg.size, (64, 40))

    def test_raw_full_demosaic_fallback_without_embedded_thumb(self) -> None:
        raw_bytes = _build_synthetic_dng(width=64, height=40, orientation=1, embed_jpeg=False)
        for name in ("SHOT_01.DNG", "SHOT_02.ARW", "SHOT_03.NEF"):
            path = self.root / name
            path.write_bytes(raw_bytes)
            st = path.stat()

            thumb_bytes = generate_thumbnail_bytes(path, st.st_size, st.st_mtime, 160, cache_dir=self.root / "fb_cache")
            self.assertIsNotNone(thumb_bytes, f"Thumbnail fallback gagal untuk {name}")
            assert thumb_bytes is not None
            with Image.open(io.BytesIO(thumb_bytes)) as decoded:
                self.assertEqual(decoded.format, "JPEG")
                self.assertGreater(decoded.width, 0)
                self.assertGreater(decoded.height, 0)

            preview_bytes, orig_size = load_preview_image_bytes(path, max_dimension=1200)
            self.assertIsNotNone(preview_bytes, f"Preview fallback gagal untuk {name}")
            assert preview_bytes is not None
            self.assertEqual(orig_size, (64, 40))
            with Image.open(io.BytesIO(preview_bytes)) as pimg:
                self.assertEqual(pimg.format, "JPEG")
                self.assertEqual(pimg.size, (64, 40))

    def test_raw_portrait_orientation_applied_for_both_paths(self) -> None:
        # Sensor landscape 64x40 dengan Orientation=6 (rotasi 90° CW) -> hasil portrait 40x64
        no_thumb_bytes = _build_synthetic_dng(width=64, height=40, orientation=6, embed_jpeg=False)
        no_thumb_path = self.root / "PORTRAIT_DEMOSAIC.DNG"
        no_thumb_path.write_bytes(no_thumb_bytes)
        st1 = no_thumb_path.stat()

        thumb1 = generate_thumbnail_bytes(no_thumb_path, st1.st_size, st1.st_mtime, 160)
        assert thumb1 is not None
        with Image.open(io.BytesIO(thumb1)) as img1:
            self.assertGreater(img1.height, img1.width)

        prev1, orig1 = load_preview_image_bytes(no_thumb_path)
        assert prev1 is not None
        self.assertEqual(orig1, (40, 64))
        with Image.open(io.BytesIO(prev1)) as img1p:
            self.assertGreater(img1p.height, img1p.width)

        # Embedded JPEG masih berorientasi sensor (64x40) tanpa tag EXIF -> harus diputar via raw.sizes.flip
        with_thumb_bytes = _build_synthetic_dng(
            width=64,
            height=40,
            orientation=6,
            embed_jpeg=True,
            jpeg_size=(64, 40),
        )
        with_thumb_path = self.root / "PORTRAIT_EMBED.NEF"
        with_thumb_path.write_bytes(with_thumb_bytes)
        st2 = with_thumb_path.stat()

        thumb2 = generate_thumbnail_bytes(with_thumb_path, st2.st_size, st2.st_mtime, 160)
        assert thumb2 is not None
        with Image.open(io.BytesIO(thumb2)) as img2:
            self.assertGreater(img2.height, img2.width)

        prev2, orig2 = load_preview_image_bytes(with_thumb_path)
        assert prev2 is not None
        self.assertEqual(orig2, (40, 64))
        with Image.open(io.BytesIO(prev2)) as img2p:
            self.assertGreater(img2p.height, img2p.width)

    def test_modern_and_classic_raster_formats_decode(self) -> None:
        rgb = Image.new("RGB", (64, 48), (150, 100, 70))
        rgba = Image.new("RGBA", (64, 48), (120, 80, 180, 160))
        gray = Image.new("L", (64, 48), 128)
        mono = Image.new("1", (64, 48), 1)
        im16 = Image.fromarray(np.full((48, 64), 32768, dtype=np.uint16))

        samples: dict[str, bytes] = {}

        def save_to_bytes(img: Image.Image, fmt: str, **kwargs) -> bytes:
            buf = io.BytesIO()
            img.save(buf, format=fmt, **kwargs)
            return buf.getvalue()

        samples["sample.heic"] = save_to_bytes(rgb, "HEIF")
        samples["sample.heif"] = save_to_bytes(rgb, "HEIF")
        samples["sample.hif"] = save_to_bytes(rgb, "HEIF")
        samples["sample.avif"] = save_to_bytes(rgb, "AVIF")
        samples["sample.jxl"] = save_to_bytes(rgb, "JXL")
        samples["sample.jp2"] = save_to_bytes(rgb, "JPEG2000")
        samples["sample.j2k"] = save_to_bytes(rgb, "JPEG2000")
        samples["sample.webp"] = save_to_bytes(rgb, "WEBP")
        samples["sample.bmp"] = save_to_bytes(rgb, "BMP")
        samples["sample_8bit.tif"] = save_to_bytes(rgb, "TIFF")
        samples["sample_16bit.tif"] = save_to_bytes(im16, "TIFF")
        samples["sample.gif"] = save_to_bytes(rgb.convert("P"), "GIF")
        samples["sample.tga"] = save_to_bytes(rgb, "TGA")
        samples["sample.ppm"] = save_to_bytes(rgb, "PPM")
        samples["sample.pgm"] = save_to_bytes(gray, "PPM")
        samples["sample.pbm"] = save_to_bytes(mono, "PPM")
        samples["sample.psd"] = _build_minimal_psd(24, 16)
        samples["sample.png"] = save_to_bytes(rgba, "PNG")
        samples["sample.jfif"] = save_to_bytes(rgb, "JPEG")
        samples["sample.jpe"] = save_to_bytes(rgb, "JPEG")

        for filename, content in samples.items():
            path = self.root / filename
            path.write_bytes(content)
            st = path.stat()

            thumb = generate_thumbnail_bytes(path, st.st_size, st.st_mtime, 120)
            self.assertIsNotNone(thumb, f"Gagal generate thumbnail untuk {filename}")
            assert thumb is not None
            with Image.open(io.BytesIO(thumb)) as timg:
                self.assertEqual(timg.format, "JPEG")
                self.assertGreater(timg.width, 0)
                self.assertGreater(timg.height, 0)

            preview, orig_size = load_preview_image_bytes(path, max_dimension=1200)
            self.assertIsNotNone(preview, f"Gagal decode preview untuk {filename}")
            self.assertGreater(orig_size[0], 0, f"Lebar asli nol untuk {filename}")
            self.assertGreater(orig_size[1], 0, f"Tinggi asli nol untuk {filename}")

        # Pastikan flatten 16-bit tidak menjadi putih penuh (32768 >> 8 == 128)
        rgb16 = flatten_to_rgb(im16)
        self.assertEqual(rgb16.mode, "RGB")
        self.assertAlmostEqual(rgb16.getpixel((10, 10))[0], 128, delta=2)

    def test_corrupt_and_empty_files_fail_safely_without_caching(self) -> None:
        raw_valid = _build_synthetic_dng(width=32, height=24, embed_jpeg=False)
        bad_files = {
            "empty.NEF": b"",
            "garbage.NEF": b"not-a-real-nikon-nef-file",
            "truncated.DNG": raw_valid[:48],
            "garbage.CR3": b"\x00\x00\x00\x18ftypcrx invalid",
            "garbage.HEIC": b"\x00\x00\x00\x18ftypheicinvalid",
            "garbage.JXL": b"\xff\x0a\x00badjxl",
            "garbage.AVIF": b"\x00\x00\x00\x18ftypavifinvalid",
            "garbage.JPG": b"\xff\xd8\xff\xe0truncated",
        }
        cache_dir = self.root / "bad_cache"
        for name, data in bad_files.items():
            path = self.root / name
            path.write_bytes(data)
            st = path.stat()

            thumb = generate_thumbnail_bytes(path, st.st_size, st.st_mtime, 160, cache_dir=cache_dir)
            self.assertIsNone(thumb, f"File rusak seharusnya gagal thumbnail: {name}")

            preview, orig_size = load_preview_image_bytes(path)
            self.assertIsNone(preview, f"File rusak seharusnya gagal preview: {name}")
            self.assertEqual(orig_size, (0, 0), f"Dimensi file rusak seharusnya (0,0): {name}")

        # Tidak boleh ada berkas cache yatim untuk file gagal
        self.assertFalse(cache_dir.exists() and any(cache_dir.glob("*.jpg")))

    def test_qt_thumbnail_manager_and_preview_dialog_with_nef(self) -> None:
        photos = self.root / "qt_nef"
        photos.mkdir()
        (photos / "VALID_01.NEF").write_bytes(
            _build_synthetic_dng(width=64, height=40, embed_jpeg=True, jpeg_size=(64, 40))
        )
        (photos / "CORRUPT_02.NEF").write_bytes(b"corrupt-nef-bytes")

        settings = AppSettings(self.root / "qt_settings.ini")
        app, window = create_application(["wedpick-raw-test"], settings=settings)
        try:
            index = scan_folder(photos)
            self.assertEqual(index.total_count, 2)
            valid_entry = next(e for e in index.entries if e.filename == "VALID_01.NEF")
            corrupt_entry = next(e for e in index.entries if e.filename == "CORRUPT_02.NEF")

            mgr = ThumbnailManager(cache_dir=self.root / "qt_cache")
            try:
                self.assertIsNone(mgr.get_thumbnail(valid_entry, 180))
                self.assertIsNone(mgr.get_thumbnail(corrupt_entry, 180))

                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    app.processEvents()
                    if mgr.memory_cache_count >= 1 and mgr.is_failed(corrupt_entry, 180):
                        break
                    time.sleep(0.02)

                pixmap = mgr.get_thumbnail(valid_entry, 180)
                self.assertIsNotNone(pixmap)
                assert pixmap is not None
                self.assertFalse(pixmap.isNull())
                self.assertTrue(mgr.is_failed(corrupt_entry, 180))
            finally:
                mgr.shutdown()

            items = [
                SearchResultItem(query=valid_entry.filename, entry=valid_entry),
                SearchResultItem(query=corrupt_entry.filename, entry=corrupt_entry),
            ]
            dlg = PhotoPreviewDialog(
                items=items,
                start_index=0,
                selected_paths=set(),
                palette=get_palette("dark"),
                parent=window,
            )
            try:
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    app.processEvents()
                    if dlg._current_pixmap is not None:
                        break
                    time.sleep(0.02)
                self.assertIsNotNone(dlg._current_pixmap)
                assert dlg._current_pixmap is not None
                self.assertFalse(dlg._current_pixmap.isNull())

                dlg.show_next()
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    app.processEvents()
                    if "Tidak dapat menampilkan gambar" in dlg._image_label.text():
                        break
                    time.sleep(0.02)
                self.assertIsNone(dlg._current_pixmap)
                self.assertIn("Tidak dapat menampilkan gambar", dlg._image_label.text())
            finally:
                dlg.close()
        finally:
            window.close()
            app.processEvents()


if __name__ == "__main__":
    unittest.main()
