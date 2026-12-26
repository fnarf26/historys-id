"""Jendela utama aplikasi desktop WedPick."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox, QSplitter, QVBoxLayout, QWidget

from wedpick.config.constants import (
    APP_DISPLAY_NAME,
    APP_TAGLINE,
    DEFAULT_WINDOW_HEIGHT,
    DEFAULT_WINDOW_WIDTH,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
)
from wedpick.config.settings import AppSettings
from wedpick.core.search_engine import search_index
from wedpick.models.photo import PhotoIndex, SearchResult
from wedpick.ui.dialogs.export_dialog import ExportDialog
from wedpick.ui.dialogs.settings_dialog import SettingsDialog
from wedpick.ui.icons import load_app_logo_icon
from wedpick.ui.theme import ThemeManager, ThemePalette
from wedpick.ui.widgets.action_bar import ActionBar
from wedpick.ui.widgets.gallery_panel import GalleryPanel
from wedpick.ui.widgets.header_bar import HeaderBar
from wedpick.ui.widgets.left_panel import LeftPanel
from wedpick.workers.scan_worker import ScanWorker


class MainWindow(QMainWindow):
    """Jendela utama WedPick dengan Header, Area Kerja 2-Kolom, dan Action Bar."""

    def __init__(self, theme_manager: ThemeManager, settings: AppSettings) -> None:
        super().__init__()
        self._theme_manager = theme_manager
        self._settings = settings
        self._selected_folder: Path | None = None
        self._photo_index: PhotoIndex | None = None
        self._last_search_result: SearchResult | None = None
        self._scan_worker: ScanWorker | None = None
        self._auto_search_after_scan = False

        self.setWindowTitle(f"{APP_DISPLAY_NAME} — {APP_TAGLINE}")
        self.setWindowIcon(load_app_logo_icon(size=64))
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        self.resize(DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT)

        palette = self._theme_manager.palette
        self._build_ui(palette)
        self._connect_signals()
        self._setup_shortcuts()
        self._restore_window_state()

    @property
    def photo_index(self) -> PhotoIndex | None:
        return self._photo_index

    @property
    def last_search_result(self) -> SearchResult | None:
        return self._last_search_result

    def _build_ui(self, palette: ThemePalette) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 1. Header Bar
        self.header_bar = HeaderBar(palette, central)
        root.addWidget(self.header_bar, 0)

        # 2. Area Kerja Utama (2 Kolom Responsif)
        self._splitter = QSplitter(Qt.Orientation.Horizontal, central)
        self._splitter.setObjectName("WorkspaceSplitter")
        self._splitter.setHandleWidth(1)
        self._splitter.setChildrenCollapsible(False)

        self.left_panel = LeftPanel(palette, self._splitter)
        self.gallery_panel = GalleryPanel(
            palette,
            self._splitter,
            thumbnail_size=self._settings.thumbnail_size,
        )

        self._splitter.addWidget(self.left_panel)
        self._splitter.addWidget(self.gallery_panel)
        self._splitter.setStretchFactor(0, 0)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setSizes([350, 930])

        root.addWidget(self._splitter, 1)

        # 3. Action Bar Bawah
        self.action_bar = ActionBar(palette, central)
        root.addWidget(self.action_bar, 0)

    def _connect_signals(self) -> None:
        self.header_bar.theme_toggle_requested.connect(self._toggle_theme)
        self.header_bar.settings_requested.connect(self._open_settings)

        self.left_panel.select_folder_requested.connect(self._choose_photo_folder)
        self.left_panel.rescan_requested.connect(self._rescan_current_folder)
        self.left_panel.search_requested.connect(self._on_search_requested)
        self.left_panel.summary_filter_clicked.connect(self.gallery_panel.set_active_filter)

        self.gallery_panel.filter_changed.connect(self._on_filter_changed)
        self.gallery_panel.selection_changed.connect(self._on_selection_changed)
        self.gallery_panel.status_message.connect(self.action_bar.set_status_hint)

        self.action_bar.clear_selection_requested.connect(self.gallery_panel.clear_all_selection)
        self.action_bar.export_requested.connect(self._on_export_requested)

    def _setup_shortcuts(self) -> None:
        search_sc = QShortcut(QKeySequence("Ctrl+Return"), self)
        search_sc.activated.connect(self._trigger_search_shortcut)
        search_sc_enter = QShortcut(QKeySequence("Ctrl+Enter"), self)
        search_sc_enter.activated.connect(self._trigger_search_shortcut)

    def _restore_window_state(self) -> None:
        geometry = self._settings.load_window_geometry()
        if geometry is not None:
            self.restoreGeometry(geometry)

        splitter_state = self._settings.load_splitter_state()
        if splitter_state is not None:
            self._splitter.restoreState(splitter_state)

    def apply_theme(self, theme_name: str) -> None:
        """Menerapkan tema baru, menyimpan preferensi, dan menyegarkan seluruh ikon UI."""
        palette = self._theme_manager.apply_theme(theme_name)
        self._settings.theme = palette.name
        self.header_bar.apply_palette(palette)
        self.left_panel.apply_palette(palette)
        self.gallery_panel.apply_palette(palette)
        self.action_bar.apply_palette(palette)

    def _toggle_theme(self) -> None:
        palette = self._theme_manager.toggle_theme()
        self._settings.theme = palette.name
        self.header_bar.apply_palette(palette)
        self.left_panel.apply_palette(palette)
        self.gallery_panel.apply_palette(palette)
        self.action_bar.apply_palette(palette)

    def _open_settings(self) -> None:
        dialog = SettingsDialog(
            settings=self._settings,
            current_theme=self._theme_manager.current_theme,
            parent=self,
        )
        dialog.theme_changed.connect(self.apply_theme)
        dialog.thumbnail_size_changed.connect(self.gallery_panel.set_thumbnail_size)
        dialog.exec()

    def _choose_photo_folder(self) -> None:
        start_dir = str(self._selected_folder) if self._selected_folder else self._settings.last_folder
        if not start_dir or not Path(start_dir).exists():
            start_dir = str(Path.home())

        chosen = QFileDialog.getExistingDirectory(
            self,
            "Pilih Folder Utama Foto Wedding",
            start_dir,
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks,
        )
        if not chosen:
            return

        self.load_folder(Path(chosen))

    def _rescan_current_folder(self) -> None:
        if self._selected_folder is not None:
            auto_re_search = self._last_search_result is not None and bool(
                self.left_panel.get_cleaned_filenames()
            )
            self.load_folder(self._selected_folder, auto_search=auto_re_search)

    def load_folder(self, folder: Path, auto_search: bool = False) -> None:
        """Memilih folder foto dan memulai pemindaian rekursif di background."""
        self._cancel_active_scan()

        resolved = Path(folder)
        self._selected_folder = resolved
        self._photo_index = None
        self._last_search_result = None
        self._auto_search_after_scan = auto_search
        self._settings.last_folder = resolved

        self.header_bar.set_folder_info(resolved)
        self.left_panel.set_folder_state(resolved, total_photos=None)
        self.left_panel.set_search_summary(0, 0, 0)
        self.left_panel.set_scanning(True, f"Memindai folder: {resolved.name}...")
        self.gallery_panel.set_search_result(None)
        self.action_bar.set_selected_count(0)
        self.action_bar.set_status_hint(f"Sedang memindai koleksi foto di '{resolved.name}'...")

        worker = ScanWorker(resolved, parent=self)
        worker.progress.connect(self._on_scan_progress)
        worker.index_ready.connect(self._on_scan_finished)
        worker.failed.connect(self._on_scan_failed)
        worker.cancelled.connect(self._on_scan_cancelled)
        self._scan_worker = worker
        worker.start()

    def _cancel_active_scan(self) -> None:
        if self._scan_worker is not None:
            worker = self._scan_worker
            self._scan_worker = None
            worker.cancel()
            try:
                worker.progress.disconnect()
                worker.index_ready.disconnect()
                worker.failed.disconnect()
                worker.cancelled.disconnect()
            except RuntimeError:
                pass
            if worker.isRunning():
                worker.wait(1500)

    def _on_scan_progress(self, photo_count: int, folder_count: int, current_dir: str) -> None:
        self.left_panel.update_scan_progress(photo_count, folder_count, current_dir)
        self.action_bar.set_status_hint(
            f"Memindai: {photo_count:,} foto ditemukan di {folder_count:,} folder ({current_dir})..."
        )

    def _on_scan_finished(self, index: PhotoIndex) -> None:
        self._scan_worker = None
        self._photo_index = index

        self.header_bar.set_folder_info(index.root_folder, index.total_count)
        self.left_panel.set_folder_state(index.root_folder, total_photos=index.total_count)
        self.left_panel.set_scanning(False)
        self.gallery_panel.set_folder_ready(index.root_folder.name, index.total_count)

        skip_note = f" ({index.skipped_errors:,} item tidak dapat diakses)" if index.skipped_errors else ""
        self.action_bar.set_status_hint(
            f"Selesai memindai {index.total_count:,} foto dari {index.folder_count:,} folder "
            f"dalam {index.scan_duration_ms:.0f} ms{skip_note}."
        )

        if self._auto_search_after_scan:
            self._auto_search_after_scan = False
            names = self.left_panel.get_cleaned_filenames()
            if names:
                self.run_search(names)
                return

        self.gallery_panel.show_folder_entries(index.entries)

    def _on_scan_failed(self, error_msg: str) -> None:
        self._scan_worker = None
        self.left_panel.set_scanning(False, "Gagal memindai folder.")
        self.action_bar.set_status_hint(f"Pemindaian gagal: {error_msg}")
        QMessageBox.warning(
            self,
            "Gagal Memindai Folder",
            f"Tidak dapat memindai folder foto yang dipilih:\n{error_msg}",
        )

    def _on_scan_cancelled(self) -> None:
        self._scan_worker = None
        self.left_panel.set_scanning(False)

    def _trigger_search_shortcut(self) -> None:
        names = self.left_panel.get_cleaned_filenames()
        if names and self._scan_worker is None:
            self._on_search_requested(names)

    def _on_search_requested(self, filenames: list[str]) -> None:
        if self._selected_folder is None:
            QMessageBox.information(
                self,
                "Pilih Folder Terlebih Dahulu",
                "Silakan pilih folder utama yang berisi koleksi foto wedding sebelum melakukan pencarian.",
            )
            return

        if self._scan_worker is not None and self._scan_worker.isRunning():
            self.action_bar.set_status_hint("Pemindaian folder masih berlangsung — mohon tunggu hingga selesai.")
            return

        if self._photo_index is None:
            self.load_folder(self._selected_folder, auto_search=True)
            return

        self.run_search(filenames)

    def run_search(self, filenames: list[str]) -> SearchResult | None:
        """Menjalankan pencarian O(1) terhadap PhotoIndex aktif dan memperbarui UI."""
        if self._photo_index is None:
            return None

        result = search_index(self._photo_index, filenames)
        self._last_search_result = result

        self.left_panel.set_search_summary(
            found=result.total_found_files,
            duplicate=result.total_duplicate_files,
            missing=result.total_missing,
        )
        self.gallery_panel.set_search_result(result)

        if result.total_found_files == 0 and result.total_missing > 0:
            self.gallery_panel.set_active_filter(GalleryPanel.FILTER_MISSING)
        else:
            self.gallery_panel.set_active_filter(GalleryPanel.FILTER_ALL)

        self.action_bar.set_selected_count(0)
        self.action_bar.set_status_hint(
            f"Pencarian selesai ({result.elapsed_ms:.1f} ms): "
            f"{result.total_found_files:,} foto ditemukan • "
            f"{result.total_duplicate_files:,} duplikat • "
            f"{result.total_missing:,} tidak ditemukan — klik untuk memilih, klik ganda untuk pratinjau."
        )
        return result

    def _on_filter_changed(self, filter_key: str) -> None:
        label_map = {
            GalleryPanel.FILTER_ALL: "Menampilkan semua foto hasil pencarian",
            GalleryPanel.FILTER_FOUND: "Filter aktif: Foto Ditemukan (unik)",
            GalleryPanel.FILTER_DUPLICATE: "Filter aktif: Foto Duplikat di beberapa subfolder",
            GalleryPanel.FILTER_MISSING: "Filter aktif: Daftar Foto Tidak Ditemukan",
        }
        self.action_bar.set_status_hint(label_map.get(filter_key, ""))

    def _on_selection_changed(self, count: int) -> None:
        self.action_bar.set_selected_count(count)

    def _on_export_requested(self) -> None:
        entries = self.gallery_panel.get_selected_entries()
        if not entries:
            return

        default_parent = self._selected_folder.parent if self._selected_folder else None
        dialog = ExportDialog(
            entries=entries,
            settings=self._settings,
            default_parent_dir=default_parent,
            parent=self,
        )
        dialog.exec()

        report = dialog.report
        if report is not None:
            if report.was_cancelled:
                self.action_bar.set_status_hint(
                    f"Penyalinan dibatalkan — {report.success_count:,} foto berhasil disalin ke {report.destination_dir.name}."
                )
            else:
                self.action_bar.set_status_hint(
                    f"Selesai menyalin {report.success_count:,} foto ke '{report.destination_dir}' "
                    f"(foto asli tetap aman)."
                )

    def closeEvent(self, event: QCloseEvent) -> None:
        self._cancel_active_scan()
        self.gallery_panel.shutdown()
        self._settings.save_window_geometry(self.saveGeometry())
        self._settings.save_splitter_state(self._splitter.saveState())
        super().closeEvent(event)
