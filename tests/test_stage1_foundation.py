"""Pengujian fondasi Tahap 1: konfigurasi, tema Light/Dark, dan komponen UI utama."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from wedpick.app import create_application
from wedpick.config.constants import (
    SUPPORTED_IMAGE_EXTENSIONS,
    THEME_DARK,
    THEME_LIGHT,
)
from wedpick.config.settings import AppSettings
from wedpick.ui.dialogs.settings_dialog import SettingsDialog
from wedpick.ui.theme import DARK_PALETTE, LIGHT_PALETTE, get_palette
from wedpick.ui.widgets.gallery_panel import GalleryPanel


class TestStage1Foundation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp_dir = tempfile.TemporaryDirectory()
        test_settings = AppSettings(Path(cls._tmp_dir.name) / "settings.ini")
        cls.app, cls.window = create_application(["wedpick-test"], settings=test_settings)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.window.close()
        cls._tmp_dir.cleanup()

    def test_light_palette_matches_spec(self) -> None:
        p = get_palette(THEME_LIGHT)
        self.assertEqual(p, LIGHT_PALETTE)
        self.assertEqual(p.background, "#F8F6F1")
        self.assertEqual(p.surface, "#FFFFFF")
        self.assertEqual(p.primary, "#8C6A36")
        self.assertEqual(p.secondary, "#B38D4D")
        self.assertEqual(p.accent, "#D6BC8B")
        self.assertEqual(p.text_primary, "#1F1C18")
        self.assertEqual(p.text_secondary, "#7A7265")
        self.assertEqual(p.border, "#E7E1D5")
        self.assertEqual(p.error, "#B84B44")
        self.assertEqual(p.success, "#4E7A5B")

    def test_dark_palette_available(self) -> None:
        p = get_palette(THEME_DARK)
        self.assertEqual(p, DARK_PALETTE)
        self.assertNotEqual(p.background, LIGHT_PALETTE.background)

    def test_supported_image_extensions(self) -> None:
        for ext in (".jpg", ".jpeg", ".png", ".tif", ".tiff"):
            self.assertIn(ext, SUPPORTED_IMAGE_EXTENSIONS)

    def test_theme_toggle_and_persistence(self) -> None:
        self.window.apply_theme(THEME_LIGHT)
        self.assertEqual(self.window._theme_manager.current_theme, THEME_LIGHT)

        self.window.header_bar._theme_btn.click()
        self.app.processEvents()
        self.assertEqual(self.window._theme_manager.current_theme, THEME_DARK)
        self.assertEqual(self.window._settings.theme, THEME_DARK)

        # Kembalikan ke Light Mode
        self.window.apply_theme(THEME_LIGHT)
        self.assertEqual(self.window._theme_manager.current_theme, THEME_LIGHT)

    def test_filename_input_cleaning_and_clear_button(self) -> None:
        self.window.left_panel._filenames_edit.setPlainText(
            "  IMG_1024 \n\n  IMG_1025.JPG\n   \nDSC_2048  "
        )
        self.app.processEvents()

        cleaned = self.window.left_panel.get_cleaned_filenames()
        self.assertEqual(cleaned, ["IMG_1024", "IMG_1025.JPG", "DSC_2048"])
        self.assertEqual(self.window.left_panel._line_count_label.text(), "3 nama")
        self.assertTrue(self.window.left_panel._clear_input_btn.isEnabled())
        self.assertTrue(self.window.left_panel._search_btn.isEnabled())

        self.window.left_panel._clear_input_btn.click()
        self.app.processEvents()
        self.assertEqual(self.window.left_panel.get_cleaned_filenames(), [])
        self.assertEqual(self.window.left_panel._line_count_label.text(), "0 nama")
        self.assertFalse(self.window.left_panel._clear_input_btn.isEnabled())
        self.assertFalse(self.window.left_panel._search_btn.isEnabled())

    def test_numbered_list_and_delimited_input_cleaning(self) -> None:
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
        self.window.left_panel._filenames_edit.setPlainText(owner_text)
        self.app.processEvents()

        self.assertEqual(
            self.window.left_panel.get_cleaned_filenames(),
            ["535", "529", "527", "528", "523", "195", "198", "202", "203", "207", "208", "228"],
        )
        self.assertEqual(self.window.left_panel._line_count_label.text(), "12 nama")
        self.assertTrue(self.window.left_panel._search_btn.isEnabled())

        # Baris hanya berisi nomor urut kosong tidak boleh dihitung sebagai target
        self.window.left_panel._filenames_edit.setPlainText("44.\n45)\n46:")
        self.app.processEvents()
        self.assertEqual(self.window.left_panel.get_cleaned_filenames(), [])
        self.assertEqual(self.window.left_panel._line_count_label.text(), "0 nama")
        self.assertFalse(self.window.left_panel._search_btn.isEnabled())
        self.assertTrue(self.window.left_panel._clear_input_btn.isEnabled())

        # Daftar pisah koma/titik koma & nama file berawalan angka tetap utuh
        self.window.left_panel._filenames_edit.setPlainText(
            "50.jpg, 0050.NEF; 2026-01-01_198.jpg, 50) historysid 198"
        )
        self.app.processEvents()
        self.assertEqual(
            self.window.left_panel.get_cleaned_filenames(),
            ["50.jpg", "0050.NEF", "2026-01-01_198.jpg", "198"],
        )
        self.assertEqual(self.window.left_panel._line_count_label.text(), "4 nama")

        self.window.left_panel._clear_input_btn.click()
        self.app.processEvents()

    def test_gallery_filter_switching(self) -> None:
        for key in (
            GalleryPanel.FILTER_FOUND,
            GalleryPanel.FILTER_DUPLICATE,
            GalleryPanel.FILTER_MISSING,
            GalleryPanel.FILTER_ALL,
        ):
            self.window.gallery_panel._filter_buttons[key].click()
            self.app.processEvents()
            self.assertEqual(self.window.gallery_panel.current_filter, key)

    def test_settings_dialog_updates_theme_and_thumbnail_size(self) -> None:
        self.window.apply_theme(THEME_LIGHT)
        dlg = SettingsDialog(
            settings=self.window._settings,
            current_theme=self.window._theme_manager.current_theme,
            parent=self.window,
        )
        dlg.theme_changed.connect(self.window.apply_theme)
        dlg._dark_radio.setChecked(True)
        dlg._thumb_slider.setValue(260)
        self.app.processEvents()

        self.assertEqual(self.window._theme_manager.current_theme, THEME_DARK)
        self.assertEqual(self.window._settings.thumbnail_size, 260)

        dlg.close()
        self.window._settings.thumbnail_size = 220
        self.window.apply_theme(THEME_LIGHT)


if __name__ == "__main__":
    unittest.main()
