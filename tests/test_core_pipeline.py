"""Pengujian inti Tahap 2, 3, dan 5: pemindaian rekursif, pencarian O(1), performa, dan ekspor aman."""

from __future__ import annotations

import hashlib
import tempfile
import threading
import time
import unittest
from pathlib import Path

from wedpick.core.exporter import export_photos, sanitize_folder_name
from wedpick.core.scanner import ScanCancelledError, scan_folder
from wedpick.core.search_engine import normalize_query_token, parse_query_tokens, search_index
from wedpick.models.photo import ConflictPolicy, PhotoEntry, PhotoIndex


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestScannerAndSearch(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "wedding_collection"
        (self.root / "Akad" / "Kamera_A").mkdir(parents=True)
        (self.root / "Resepsi" / "Kamera_B").mkdir(parents=True)
        (self.root / ".hidden_dir").mkdir(parents=True)
        (self.root / "__MACOSX").mkdir(parents=True)

        # Foto valid di berbagai subfolder
        (self.root / "IMG_1001.JPG").write_bytes(b"root-photo-1001")
        (self.root / "Akad" / "Kamera_A" / "IMG_1024.jpg").write_bytes(b"akad-1024-v1")
        (self.root / "Resepsi" / "Kamera_B" / "IMG_1024.JPG").write_bytes(b"resepsi-1024-v2")
        (self.root / "Akad" / "Kamera_A" / "DSC_2048.png").write_bytes(b"dsc-2048-png")
        (self.root / "Resepsi" / "Kamera_B" / "Akad.001.jpeg").write_bytes(b"dot-stem-photo")

        # File non-foto & metadata macOS yang harus diabaikan
        (self.root / "Akad" / "catatan.txt").write_text("bukan foto", encoding="utf-8")
        (self.root / "Akad" / "._IMG_1024.jpg").write_bytes(b"apple-double-junk")
        (self.root / ".hidden_dir" / "IMG_9999.jpg").write_bytes(b"hidden-ignored")
        (self.root / "__MACOSX" / "IMG_8888.jpg").write_bytes(b"macosx-ignored")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_recursive_scan_indexes_only_valid_photos(self) -> None:
        progress_calls: list[tuple[int, int, str]] = []
        index = scan_folder(
            self.root,
            progress_callback=lambda c, f, d: progress_calls.append((c, f, d)),
            progress_interval=1,
        )

        self.assertEqual(index.total_count, 5)
        self.assertGreaterEqual(index.folder_count, 3)
        self.assertTrue(progress_calls)
        self.assertNotIn("._img_1024.jpg", index.by_filename)
        self.assertNotIn("img_9999", index.by_stem)
        self.assertNotIn("img_8888", index.by_stem)
        self.assertEqual(len(index.by_stem["img_1024"]), 2)

    def test_scan_cancellation(self) -> None:
        ev = threading.Event()
        ev.set()
        with self.assertRaises(ScanCancelledError):
            scan_folder(self.root, cancel_event=ev)

    def test_search_engine_matches_unique_duplicates_and_missing(self) -> None:
        index = scan_folder(self.root)
        result = search_index(
            index,
            [
                "  img_1001  ",
                '"DSC_2048.PNG",',
                "IMG_1024",
                "IMG_1024",  # duplikat query harus dideduplikasi
                "Akad.001",
                "C:\\folder\\IMG_1001.JPG",  # sudah cocok lewat img_1001, file tidak boleh ganda
                "MISSING_999",
                "   ",
            ],
        )

        self.assertEqual(result.total_found_files, 5)
        self.assertEqual(len(result.unique_items), 3)
        self.assertEqual(result.total_duplicate_files, 2)
        self.assertEqual(result.duplicate_query_count, 1)
        self.assertEqual(result.missing_queries, ["MISSING_999"])
        self.assertTrue(all(item.is_duplicate for item in result.duplicate_items))
        self.assertTrue(all(item.duplicate_group_size == 2 for item in result.duplicate_items))

    def test_normalize_query_token(self) -> None:
        self.assertEqual(normalize_query_token('  "IMG_1024.JPG", '), "IMG_1024.JPG")
        self.assertEqual(normalize_query_token("folder/sub/DSC_001.png;"), "DSC_001.png")
        self.assertEqual(normalize_query_token(r"D:\Wedding\Akad\IMG_002"), "IMG_002")

    def test_search_by_trailing_number_only(self) -> None:
        (self.root / "Akad" / "HISTORYSID32.JPG").write_bytes(b"hist-32")
        (self.root / "Akad" / "HISTORYID0045.JPG").write_bytes(b"hist-45")
        (self.root / "Akad" / "HISTORYS.ID  (2).JPG").write_bytes(b"hist-id-2")
        (self.root / "Akad" / "HISTORYS 1.JPG").write_bytes(b"hist-s-1")
        (self.root / "Resepsi" / "HISTORYS (1).JPG").write_bytes(b"hist-s-paren-1")
        index = scan_folder(self.root)

        result = search_index(index, ["1", "2", "32", "45", "99999"])
        found_names = {item.entry.filename for item in result.all_items}
        self.assertEqual(
            found_names,
            {
                "Akad.001.jpeg",
                "HISTORYS 1.JPG",
                "HISTORYS (1).JPG",
                "HISTORYS.ID  (2).JPG",
                "HISTORYSID32.JPG",
                "HISTORYID0045.JPG",
            },
        )
        self.assertEqual(result.missing_queries, ["99999"])

    def test_owner_numbered_list_parsing_and_search(self) -> None:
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
        expected_targets = [
            "535",
            "529",
            "527",
            "528",
            "523",
            "195",
            "198",
            "202",
            "203",
            "207",
            "208",
            "228",
        ]
        self.assertEqual(parse_query_tokens(owner_text), expected_targets)

        folder = self.root / "owner_numbered_test"
        folder.mkdir()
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
            "historysid 44.jpg",
            "DSC_0050.NEF",
            "historysid 50.jpg",
            "50.jpg",
            "0050.NEF",
            "DSC_0055.NEF",
            "historysid 55.jpg",
        ]
        for name in target_files + decoy_files:
            (folder / name).write_bytes(b"img-bytes")

        index = scan_folder(folder)
        result = search_index(index, owner_text.splitlines())

        self.assertEqual(result.raw_query_count, 12)
        self.assertEqual(result.unique_query_count, 12)
        self.assertEqual(result.found_query_count, 12)
        self.assertEqual(result.missing_queries, [])

        found_names = {item.entry.filename for item in result.all_items}
        self.assertEqual(found_names, set(target_files))
        for variant_198 in (
            "historysid 198.JPG",
            "historysid_198.NEF",
            "DSC_0198.NEF",
            "IMG_0198.JPG",
            "198.jpg",
        ):
            self.assertIn(variant_198, found_names)
        for decoy in decoy_files:
            self.assertNotIn(decoy, found_names)

        # Verifikasi panggilan langsung dengan string multi-baris tunggal juga didukung
        direct_result = search_index(index, [owner_text])
        self.assertEqual({item.entry.filename for item in direct_result.all_items}, set(target_files))
        self.assertEqual(direct_result.missing_queries, [])

    def test_numbered_list_delimiter_variations_and_compatibility(self) -> None:
        numbered_cases = [
            ("50. historysid 198", "198"),
            ("50) historysid 198", "198"),
            ("50: historysid 198", "198"),
            ("50 - historysid 198", "198"),
            ("50 – historysid 198", "198"),
            ("#50. historysid 198", "198"),
            ("#50 historysid 198", "198"),
            ("(50) historysid 198", "198"),
            ("50. 198", "198"),
            ("50. HISTORYS.ID (198)", "198"),
            ("50. - historysid 198", "198"),
            ("50)historysid 198", "198"),
        ]
        for raw, expected in numbered_cases:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_query_token(raw), expected)

        for bare in ("50.", "50)", "50:", "50 -", "#50.", "#50)", "44. -"):
            with self.subTest(bare=bare):
                self.assertEqual(normalize_query_token(bare), "")

        preserved_cases = [
            ("IMG_001.jpg", "IMG_001.jpg"),
            ("50.jpg", "50.jpg"),
            ("0050.NEF", "0050.NEF"),
            ("2026-01-01_198.jpg", "2026-01-01_198.jpg"),
            ("01-198.jpg", "01-198.jpg"),
            ("50.001", "50.001"),
            ("12:30", "12:30"),
            ("(50).jpg", "(50).jpg"),
            ("1. 50.jpg", "50.jpg"),
            ("50. DSC_0198.NEF", "DSC_0198.NEF"),
            (r'1. "D:\Wedding, Akad\IMG_002.JPG"', "IMG_002.JPG"),
            ("Andi's_1.jpg", "Andi's_1.jpg"),
        ]
        for raw, expected in preserved_cases:
            with self.subTest(preserved=raw):
                self.assertEqual(normalize_query_token(raw), expected)

        delimited = '44. historysid 535, 50. historysid 198; "D:\\Wedding, Akad\\IMG_001.jpg", 50.jpg; 0050.NEF'
        self.assertEqual(
            parse_query_tokens(delimited),
            ["535", "198", "IMG_001.jpg", "50.jpg", "0050.NEF"],
        )

        folder = self.root / "compat_files"
        folder.mkdir()
        for name in ("50.jpg", "0050.NEF", "2026-01-01_198.jpg", "DSC_0050.NEF"):
            (folder / name).write_bytes(b"compat")

        index = scan_folder(folder)
        exact_res = search_index(index, ["50.jpg", "0050.NEF", "2026-01-01_198.jpg"])
        self.assertEqual(
            {item.entry.filename for item in exact_res.all_items},
            {"50.jpg", "0050.NEF", "2026-01-01_198.jpg"},
        )
        self.assertEqual(exact_res.missing_queries, [])

    def test_o1_search_performance_large_collection(self) -> None:
        # Simulasikan 20.000 foto terindeks & 2.000 pencarian nama file
        root = Path("/virtual/wedding")
        entries = [
            PhotoEntry(
                path=root / f"folder_{i % 20}" / f"IMG_{i:05d}.JPG",
                relative_path=f"folder_{i % 20}/IMG_{i:05d}.JPG",
                filename=f"IMG_{i:05d}.JPG",
                stem=f"IMG_{i:05d}",
                extension=".jpg",
                filename_lower=f"img_{i:05d}.jpg",
                stem_lower=f"img_{i:05d}",
                size_bytes=4_500_000,
                mtime=1700000000.0 + i,
            )
            for i in range(20_000)
        ]
        index = PhotoIndex.from_entries(root, entries, folder_count=20)
        queries = [f"IMG_{i * 10:05d}" for i in range(1800)] + [f"NOPE_{i:05d}" for i in range(200)]

        t0 = time.perf_counter()
        result = search_index(index, queries)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertEqual(result.total_found_files, 1800)
        self.assertEqual(result.total_missing, 200)
        self.assertLess(elapsed_ms, 500.0, f"Pencarian terlalu lambat: {elapsed_ms:.1f} ms")


class TestSafeExporter(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.src = self.base / "originals"
        (self.src / "Akad").mkdir(parents=True)
        (self.src / "Resepsi").mkdir(parents=True)

        self.f1 = self.src / "Akad" / "IMG_1024.JPG"
        self.f2 = self.src / "Resepsi" / "IMG_1024.JPG"
        self.f3 = self.src / "Resepsi" / "IMG_2000.JPG"
        self.f1.write_bytes(b"content-akad-1024")
        self.f2.write_bytes(b"content-resepsi-1024")
        self.f3.write_bytes(b"content-resepsi-2000")

        self.index = scan_folder(self.src)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_sanitize_folder_name(self) -> None:
        self.assertEqual(sanitize_folder_name('Klien: Andi/Siti*?"<>|'), "Klien_ Andi_Siti______")
        self.assertEqual(sanitize_folder_name("   ...  "), "Foto_Terpilih")
        self.assertEqual(sanitize_folder_name("CON"), "CON_folder")

    def test_export_rename_policy_preserves_originals_and_handles_duplicates(self) -> None:
        orig_hashes = {e.path: _sha256(e.path) for e in self.index.entries}
        dest = self.base / "exported_rename"

        report = export_photos(
            self.index.entries,
            dest,
            conflict_policy=ConflictPolicy.RENAME,
            preserve_subfolders=False,
        )

        self.assertEqual(report.copied_count, 2)
        self.assertEqual(report.renamed_count, 1)
        self.assertEqual(report.failed_count, 0)
        self.assertTrue((dest / "IMG_1024.JPG").exists())
        self.assertTrue((dest / "IMG_1024_1.JPG").exists())
        self.assertTrue((dest / "IMG_2000.JPG").exists())

        # Pastikan file asli 100% tidak berubah
        for path, digest in orig_hashes.items():
            self.assertTrue(path.exists())
            self.assertEqual(_sha256(path), digest)

    def test_export_skip_and_overwrite_policies(self) -> None:
        dest = self.base / "exported_skip"
        dest.mkdir()
        existing = dest / "IMG_2000.JPG"
        existing.write_bytes(b"existing-file")

        single = [e for e in self.index.entries if e.filename == "IMG_2000.JPG"]
        report_skip = export_photos(single, dest, conflict_policy=ConflictPolicy.SKIP)
        self.assertEqual(report_skip.skipped_count, 1)
        self.assertEqual(existing.read_bytes(), b"existing-file")

        report_over = export_photos(single, dest, conflict_policy=ConflictPolicy.OVERWRITE)
        self.assertEqual(report_over.copied_count, 1)
        self.assertEqual(existing.read_bytes(), b"content-resepsi-2000")

    def test_export_preserve_subfolders(self) -> None:
        dest = self.base / "exported_tree"
        report = export_photos(
            self.index.entries,
            dest,
            conflict_policy=ConflictPolicy.RENAME,
            preserve_subfolders=True,
        )

        self.assertEqual(report.copied_count, 3)
        self.assertEqual(report.renamed_count, 0)
        self.assertTrue((dest / "Akad" / "IMG_1024.JPG").exists())
        self.assertTrue((dest / "Resepsi" / "IMG_1024.JPG").exists())
        self.assertTrue((dest / "Resepsi" / "IMG_2000.JPG").exists())

    def test_export_same_file_protection(self) -> None:
        # Tidak boleh menimpa atau merusak berkas sumber bila tujuan sama dengan folder sumber
        single = [e for e in self.index.entries if e.path == self.f3.resolve()]
        self.assertEqual(len(single), 1)
        report = export_photos(single, self.f3.parent, conflict_policy=ConflictPolicy.OVERWRITE)
        self.assertEqual(report.skipped_count, 1)
        self.assertEqual(self.f3.read_bytes(), b"content-resepsi-2000")

    def test_export_cancellation(self) -> None:
        dest = self.base / "exported_cancel"
        ev = threading.Event()
        ev.set()
        report = export_photos(self.index.entries, dest, cancel_event=ev)
        self.assertTrue(report.was_cancelled)
        self.assertEqual(report.success_count, 0)


if __name__ == "__main__":
    unittest.main()
