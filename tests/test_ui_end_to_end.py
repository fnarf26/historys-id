"""Pengujian UI & End-to-End Tahap 2–5: scan, pencarian, galeri, thumbnail, pratinjau, dan ekspor."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image

from wedpick.app import create_application
from wedpick.config.settings import AppSettings
from wedpick.core.thumbnail_cache import generate_thumbnail_bytes, load_preview_image_bytes
from wedpick.ui.dialogs.export_dialog import ExportDialog
from wedpick.ui.dialogs.preview_dialog import PhotoPreviewDialog
from wedpick.ui.widgets.gallery_panel import GalleryPanel


def _make_sample_jpeg(path: Path, color: tuple[int, int, int], size: tuple[int, int] = (640, 480)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, color)
    img.save(path, format="JPEG", quality=90)


class TestUIEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp_dir = tempfile.TemporaryDirectory()
        cls._root = Path(cls._tmp_dir.name)
        cls._photos_dir = cls._root / "photos"
        cls._export_parent = cls._root / "exports"
        cls._export_parent.mkdir(parents=True)

        _make_sample_jpeg(cls._photos_dir / "Akad" / "IMG_1024.JPG", (120, 160, 130), (800, 600))
        _make_sample_jpeg(cls._photos_dir / "Resepsi" / "IMG_1024.JPG", (190, 140, 110), (600, 800))
        _make_sample_jpeg(cls._photos_dir / "Resepsi" / "DSC_2048.jpg", (90, 110, 160), (1024, 768))

        settings = AppSettings(cls._root / "settings.ini")
        cls.app, cls.window = create_application(["wedpick-e2e"], settings=settings)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.window.close()
        cls.app.processEvents()
        cls._tmp_dir.cleanup()

    def _wait_until(self, predicate, timeout_sec: float = 5.0) -> bool:
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            self.app.processEvents()
            if predicate():
                return True
            time.sleep(0.02)
        self.app.processEvents()
        return bool(predicate())

    def test_thumbnail_disk_cache_and_preview_decode(self) -> None:
        sample = self._photos_dir / "Resepsi" / "DSC_2048.jpg"
        st = sample.stat()
        cache_dir = self._root / "thumb_cache"

        data1 = generate_thumbnail_bytes(sample, st.st_size, st.st_mtime, 200, cache_dir=cache_dir)
        self.assertIsNotNone(data1)
        cached_files = list(cache_dir.glob("*.jpg"))
        self.assertEqual(len(cached_files), 1)

        # Panggilan kedua harus terbaca dari disk cache
        data2 = generate_thumbnail_bytes(sample, st.st_size, st.st_mtime, 200, cache_dir=cache_dir)
        self.assertEqual(data1, data2)

        preview_bytes, orig_size = load_preview_image_bytes(sample)
        self.assertIsNotNone(preview_bytes)
        self.assertEqual(orig_size, (1024, 768))

    def test_full_workflow_scan_search_select_preview_and_export(self) -> None:
        # 1. Pindai folder foto
        self.window.load_folder(self._photos_dir)
        scanned = self._wait_until(lambda: self.window.photo_index is not None)
        self.assertTrue(scanned, "Pemindaian folder tidak selesai tepat waktu")
        assert self.window.photo_index is not None
        self.assertEqual(self.window.photo_index.total_count, 3)

        # 2. Masukkan daftar nama file klien dan jalankan pencarian
        self.window.left_panel._filenames_edit.setPlainText(
            "DSC_2048\nIMG_1024\nFOTO_HILANG_001\n"
        )
        self.app.processEvents()
        self.window.left_panel._search_btn.click()
        self.app.processEvents()

        result = self.window.last_search_result
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.total_found_files, 3)
        self.assertEqual(result.total_duplicate_files, 2)
        self.assertEqual(result.total_missing, 1)

        # 3. Verifikasi filter galeri & tab tidak ditemukan
        self.assertEqual(self.window.gallery_panel.grid_model.rowCount(), 3)

        self.window.gallery_panel.set_active_filter(GalleryPanel.FILTER_FOUND)
        self.app.processEvents()
        self.assertEqual(self.window.gallery_panel.grid_model.rowCount(), 1)

        self.window.gallery_panel.set_active_filter(GalleryPanel.FILTER_DUPLICATE)
        self.app.processEvents()
        self.assertEqual(self.window.gallery_panel.grid_model.rowCount(), 2)

        self.window.gallery_panel.set_active_filter(GalleryPanel.FILTER_MISSING)
        self.app.processEvents()
        self.assertEqual(self.window.gallery_panel.missing_view.missing_names, ["FOTO_HILANG_001"])

        # Ekspor TXT daftar tidak ditemukan
        missing_txt = self._root / "missing.txt"
        self.window.gallery_panel.missing_view.write_txt_file(missing_txt)
        self.assertEqual(missing_txt.read_text(encoding="utf-8").strip(), "FOTO_HILANG_001")

        # 4. Pilih semua foto di tab Semua dan verifikasi sinkronisasi ActionBar
        self.window.gallery_panel.set_active_filter(GalleryPanel.FILTER_ALL)
        self.app.processEvents()
        self.window.gallery_panel.select_all_visible()
        self.app.processEvents()
        self.assertEqual(self.window.gallery_panel.selected_count, 3)
        self.assertEqual(self.window.action_bar._count_label.text(), "3 foto terpilih")
        self.assertTrue(self.window.action_bar._export_btn.isEnabled())

        # 5. Uji dialog pratinjau: navigasi & toggle pilihan
        preview = PhotoPreviewDialog(
            items=self.window.gallery_panel.grid_model.items(),
            start_index=0,
            selected_paths=self.window.gallery_panel._selected_paths,
            palette=self.window._theme_manager.palette,
            parent=self.window,
        )
        preview.selection_toggled.connect(self.window.gallery_panel._on_preview_selection_toggled)
        preview.show_next()
        self.assertEqual(preview.current_index, 1)
        preview.toggle_current_selection()
        self.app.processEvents()
        self.assertEqual(self.window.gallery_panel.selected_count, 2)
        preview.toggle_current_selection()
        self.app.processEvents()
        self.assertEqual(self.window.gallery_panel.selected_count, 3)
        preview.close()

        # 6. Uji dialog ekspor: salin 3 foto ke folder baru
        selected_entries = self.window.gallery_panel.get_selected_entries()
        self.assertEqual(len(selected_entries), 3)

        dlg = ExportDialog(
            entries=selected_entries,
            settings=self.window._settings,
            default_parent_dir=self._export_parent,
            parent=self.window,
        )
        dlg._folder_name_edit.setText("Pilihan_Klien_Test")
        dlg.start_export()
        done = self._wait_until(lambda: dlg.report is not None)
        self.assertTrue(done, "Proses ekspor tidak selesai tepat waktu")
        assert dlg.report is not None
        self.assertEqual(dlg.report.success_count, 3)
        self.assertEqual(dlg.report.renamed_count, 1)
        self.assertEqual(dlg.report.failed_count, 0)
        self.assertTrue((self._export_parent / "Pilihan_Klien_Test" / "DSC_2048.jpg").exists())
        self.assertTrue((self._export_parent / "Pilihan_Klien_Test" / "IMG_1024.JPG").exists())
        self.assertTrue((self._export_parent / "Pilihan_Klien_Test" / "IMG_1024_1.JPG").exists())
        dlg.close()

    def test_virtual_grid_renders_thumbnails_and_duplicate_helper(self) -> None:
        # Pastikan folder terpindai & hasil pencarian aktif
        if self.window.photo_index is None:
            self.window.load_folder(self._photos_dir)
            self.assertTrue(self._wait_until(lambda: self.window.photo_index is not None))

        self.window.run_search(["DSC_2048", "IMG_1024"])
        self.window.gallery_panel.show()
        self.window.gallery_panel.resize(900, 600)
        self.window.gallery_panel.grid_view.grab()

        # Tunggu thumbnail asinkron selesai dimuat ke memori cache
        loaded = self._wait_until(
            lambda: self.window.gallery_panel.thumbnail_manager.memory_cache_count >= 3,
            timeout_sec=5.0,
        )
        self.assertTrue(loaded, "ThumbnailManager gagal memuat thumbnail ke cache memori")

        # Uji repaint setelah thumbnail siap + ubah ukuran thumbnail secara dinamis
        self.window.gallery_panel.grid_view.grab()
        self.window.gallery_panel.set_thumbnail_size(260)
        self.app.processEvents()
        self.window.gallery_panel.grid_view.grab()

        # Uji tombol bantu pilih 1 terbaru per grup duplikat
        self.window.gallery_panel.clear_all_selection()
        self.window.gallery_panel.select_latest_per_duplicate_group()
        self.app.processEvents()
        self.assertEqual(self.window.gallery_panel.selected_count, 1)

        # Kembalikan ukuran thumbnail default
        self.window.gallery_panel.set_thumbnail_size(220)

    def test_numbered_list_owner_workflow_ignores_prefix_and_preserves_numeric_filenames(self) -> None:
        numbered_dir = self._root / "photos_owner_numbered"
        numbered_dir.mkdir(parents=True, exist_ok=True)

        target_files = [
            "historysid 535.JPG",
            "historysid_529.NEF",
            "DSC_0527.NEF",
            "IMG_0528.JPG",
            "523.jpg",
            "HISTORYS.ID (195).JPG",
            "historysid 198.JPG",
            "historysid_198.NEF",
            "DSC_0198.NEF",
            "IMG_0198.JPG",
            "198.jpg",
            "DSC_0202.NEF",
            "IMG_0203.JPG",
            "historysid 207.JPG",
            "historysid_208.NEF",
            "228.jpg",
        ]
        decoy_files = [
            "DSC_0044.NEF",
            "DSC_0050.NEF",
            "historysid 50.jpg",
            "50.jpg",
            "0050.NEF",
            "historysid 55.jpg",
        ]
        for idx, name in enumerate(target_files + decoy_files):
            path = numbered_dir / name
            if path.suffix.lower() in (".jpg", ".jpeg"):
                _make_sample_jpeg(path, ((idx * 17) % 255, (idx * 31) % 255, (idx * 47) % 255), (320, 240))
            else:
                path.write_bytes(b"raw-placeholder")

        owner_text = "\n".join(
            [
                "44. historysid 535",
                "45. historysid 529",
                "46. historysid 527",
                "47. historysid 528",
                "48. historysid 523",
                "49. historysid 195",
                "50. historysid 198",
                "51. historysid 202",
                "52. historysid 203",
                "53. historysid 207",
                "54. historysid 208",
                "55. historysid 228",
            ]
        )

        try:
            self.window.load_folder(numbered_dir)
            self.assertTrue(
                self._wait_until(
                    lambda: self.window.photo_index is not None
                    and self.window.photo_index.root_folder == numbered_dir.resolve()
                ),
                "Pemindaian folder photos_owner_numbered tidak selesai tepat waktu",
            )

            self.window.left_panel._filenames_edit.setPlainText(owner_text)
            self.app.processEvents()
            self.assertEqual(self.window.left_panel._line_count_label.text(), "12 nama")
            self.assertEqual(
                self.window.left_panel.get_cleaned_filenames(),
                ["535", "529", "527", "528", "523", "195", "198", "202", "203", "207", "208", "228"],
            )

            self.window.left_panel._search_btn.click()
            self.app.processEvents()

            result = self.window.last_search_result
            self.assertIsNotNone(result)
            assert result is not None
            self.assertEqual(result.found_query_count, 12)
            self.assertEqual(result.missing_queries, [])
            found_names = {item.entry.filename for item in result.all_items}
            self.assertEqual(found_names, set(target_files))
            for decoy in decoy_files:
                self.assertNotIn(decoy, found_names)

            # Nama file berawalan angka tetap dapat dicari secara normal melalui UI
            self.window.left_panel._filenames_edit.setPlainText("50.jpg\n0050.NEF")
            self.app.processEvents()
            self.assertEqual(self.window.left_panel._line_count_label.text(), "2 nama")
            self.window.left_panel._search_btn.click()
            self.app.processEvents()

            numeric_res = self.window.last_search_result
            self.assertIsNotNone(numeric_res)
            assert numeric_res is not None
            self.assertEqual({item.entry.filename for item in numeric_res.all_items}, {"50.jpg", "0050.NEF"})
            self.assertEqual(numeric_res.missing_queries, [])
        finally:
            self.window.left_panel._filenames_edit.clear()
            self.window.load_folder(self._photos_dir)
            self._wait_until(
                lambda: self.window.photo_index is not None
                and self.window.photo_index.root_folder == self._photos_dir.resolve()
            )


if __name__ == "__main__":
    unittest.main()
