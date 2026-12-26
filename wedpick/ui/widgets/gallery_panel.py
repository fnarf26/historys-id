"""Panel utama (kanan): toolbar filter hasil, kontrol pemilihan, galeri virtual, dan daftar hilang."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from wedpick.config.constants import DEFAULT_THUMBNAIL_SIZE
from wedpick.models.photo import PhotoEntry, SearchResult, SearchResultItem
from wedpick.ui.dialogs.preview_dialog import PhotoPreviewDialog
from wedpick.ui.icons import load_svg_icon, load_svg_pixmap
from wedpick.ui.theme import ThemePalette
from wedpick.ui.widgets.missing_view import MissingFilesView
from wedpick.ui.widgets.photo_grid import PhotoGridModel, PhotoGridView
from wedpick.workers.thumbnail_worker import ThumbnailManager


class _EmptyStateView(QFrame):
    """Tampilan keadaan kosong yang bersih, tenang, dan memandu pengguna."""

    def __init__(
        self,
        icon_name: str,
        title: str,
        description: str,
        steps: list[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("EmptyStateCard")
        self._icon_name = icon_name

        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 32, 32, 32)
        outer.addStretch(1)

        center_box = QWidget(self)
        center_box.setFixedWidth(480)
        box_layout = QVBoxLayout(center_box)
        box_layout.setContentsMargins(0, 0, 0, 0)
        box_layout.setSpacing(12)

        self._icon_label = QLabel(center_box)
        self._icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_label.setFixedSize(48, 48)
        box_layout.addWidget(self._icon_label, 0, Qt.AlignmentFlag.AlignHCenter)

        self._title_label = QLabel(title, center_box)
        self._title_label.setObjectName("EmptyStateTitle")
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box_layout.addWidget(self._title_label)

        self._desc_label = QLabel(description, center_box)
        self._desc_label.setObjectName("EmptyStateDesc")
        self._desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._desc_label.setWordWrap(True)
        self._desc_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        box_layout.addWidget(self._desc_label)

        if steps:
            box_layout.addSpacing(8)
            for idx, step_text in enumerate(steps, start=1):
                step_row = QFrame(center_box)
                step_row.setObjectName("StepRow")
                row_layout = QHBoxLayout(step_row)
                row_layout.setContentsMargins(12, 10, 14, 10)
                row_layout.setSpacing(10)

                num_lbl = QLabel(str(idx), step_row)
                num_lbl.setObjectName("StepNumBadge")
                num_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                num_lbl.setFixedSize(22, 22)

                text_lbl = QLabel(step_text, step_row)
                text_lbl.setObjectName("StepText")
                text_lbl.setWordWrap(True)
                text_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

                row_layout.addWidget(num_lbl, 0, Qt.AlignmentFlag.AlignTop)
                row_layout.addWidget(text_lbl, 1)
                box_layout.addWidget(step_row)

        outer.addWidget(center_box, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(1)

    def set_text(self, title: str, description: str) -> None:
        self._title_label.setText(title)
        self._desc_label.setText(description)

    def apply_palette(self, palette: ThemePalette, accent_color: str | None = None) -> None:
        color = accent_color or palette.secondary
        self._icon_label.setPixmap(load_svg_pixmap(self._icon_name, size=42, color=color))


class GalleryPanel(QFrame):
    """Panel kanan yang memuat filter hasil, kontrol pemilihan, galeri virtual, dan daftar hilang."""

    FILTER_ALL = "all"
    FILTER_FOUND = "found"
    FILTER_DUPLICATE = "duplicate"
    FILTER_MISSING = "missing"

    _BASE_FILTER_LABELS = {
        FILTER_ALL: "Semua",
        FILTER_FOUND: "Ditemukan",
        FILTER_DUPLICATE: "Duplikat",
        FILTER_MISSING: "Tidak Ditemukan",
    }

    filter_changed = Signal(str)
    select_all_requested = Signal()
    deselect_all_requested = Signal()
    selection_changed = Signal(int)
    status_message = Signal(str)

    def __init__(
        self,
        palette: ThemePalette,
        parent: QWidget | None = None,
        thumbnail_manager: ThumbnailManager | None = None,
        thumbnail_size: int = DEFAULT_THUMBNAIL_SIZE,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("GalleryPanel")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._palette = palette
        self._current_filter = self.FILTER_ALL
        self._search_result: SearchResult | None = None
        self._selected_paths: set[Path] = set()
        self._entry_lookup: dict[Path, PhotoEntry] = {}

        self._thumb_mgr = (
            thumbnail_manager if thumbnail_manager is not None else ThumbnailManager(parent=self)
        )
        self._grid_model = PhotoGridModel(self)
        self._grid_model.set_shared_selection(self._selected_paths)
        self._grid_model.selection_changed.connect(self._on_model_selection_changed)
        self._thumb_mgr.thumbnail_ready.connect(self._on_thumbnail_ready)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 16, 16, 16)
        root.setSpacing(10)

        # === Toolbar Atas Galeri ===
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(10)

        seg_frame = QFrame(self)
        seg_frame.setObjectName("SegmentedContainer")
        seg_layout = QHBoxLayout(seg_frame)
        seg_layout.setContentsMargins(3, 3, 3, 3)
        seg_layout.setSpacing(2)

        self._filter_group = QButtonGroup(self)
        self._filter_group.setExclusive(True)

        self._filter_buttons: dict[str, QPushButton] = {}
        for key in (
            self.FILTER_ALL,
            self.FILTER_FOUND,
            self.FILTER_DUPLICATE,
            self.FILTER_MISSING,
        ):
            btn = QPushButton(self._BASE_FILTER_LABELS[key], seg_frame)
            btn.setCheckable(True)
            btn.setProperty("segment", "true")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, k=key: self._on_filter_clicked(k))
            self._filter_group.addButton(btn)
            seg_layout.addWidget(btn)
            self._filter_buttons[key] = btn

        self._filter_buttons[self.FILTER_ALL].setChecked(True)
        toolbar.addWidget(seg_frame, 0)

        toolbar.addStretch(1)

        # Kontrol pemilihan galeri
        self._select_all_btn = QPushButton("Pilih Semua", self)
        self._select_all_btn.setProperty("variant", "ghost")
        self._select_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._select_all_btn.setEnabled(False)
        self._select_all_btn.clicked.connect(self._on_select_all_clicked)

        self._deselect_all_btn = QPushButton("Batalkan Semua", self)
        self._deselect_all_btn.setProperty("variant", "ghost")
        self._deselect_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._deselect_all_btn.setEnabled(False)
        self._deselect_all_btn.clicked.connect(self._on_deselect_all_clicked)

        toolbar.addWidget(self._select_all_btn, 0)
        toolbar.addWidget(self._deselect_all_btn, 0)

        root.addLayout(toolbar, 0)

        # === Banner Kontekstual (Duplikat / Info Tidak Ditemukan) ===
        self._info_banner = QFrame(self)
        self._info_banner.setObjectName("StepRow")
        banner_layout = QHBoxLayout(self._info_banner)
        banner_layout.setContentsMargins(12, 8, 12, 8)
        banner_layout.setSpacing(10)

        self._banner_label = QLabel("", self._info_banner)
        self._banner_label.setObjectName("MutedCaption")
        self._banner_label.setWordWrap(True)

        self._banner_action_btn = QPushButton("", self._info_banner)
        self._banner_action_btn.setProperty("variant", "ghost")
        self._banner_action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._banner_action_btn.clicked.connect(self._on_banner_action)

        banner_layout.addWidget(self._banner_label, 1)
        banner_layout.addWidget(self._banner_action_btn, 0)
        self._info_banner.hide()
        self._banner_action_mode = ""
        root.addWidget(self._info_banner, 0)

        # === Stacked Content Area ===
        self._stack = QStackedWidget(self)

        self._empty_gallery = _EmptyStateView(
            icon_name="image_placeholder",
            title="Siap Mengumpulkan Foto Wedding",
            description=(
                "Temukan foto pilihan klien dari ribuan file di berbagai folder secara cepat "
                "tanpa mengubah foto asli Anda."
            ),
            steps=[
                "Pilih folder utama yang berisi seluruh koleksi foto dan subfolder.",
                "Tempel daftar nama file dari klien pada panel kiri, lalu klik Cari Foto.",
                "Tinjau hasil di galeri, pilih foto yang diinginkan, dan salin ke folder baru.",
            ],
            parent=self._stack,
        )

        self._empty_found = _EmptyStateView(
            icon_name="image_placeholder",
            title="Belum Ada Foto Ditemukan",
            description="Hasil foto yang cocok dengan daftar nama file klien akan tampil dalam grid thumbnail di sini.",
            parent=self._stack,
        )

        self._empty_duplicate = _EmptyStateView(
            icon_name="layers",
            title="Tidak Ada Foto Duplikat",
            description=(
                "Jika terdapat lebih dari satu foto dengan nama file yang sama di subfolder berbeda, "
                "lokasi masing-masing file akan ditampilkan di sini agar Anda dapat memilihnya."
            ),
            parent=self._stack,
        )

        self._empty_missing = _EmptyStateView(
            icon_name="alert_circle",
            title="Belum Ada Daftar Foto Tidak Ditemukan",
            description=(
                "Nama file yang tidak tersedia di folder foto akan dirangkum di sini lengkap dengan "
                "tombol salin daftar dan ekspor ke berkas TXT."
            ),
            parent=self._stack,
        )

        self._grid_view = PhotoGridView(
            model=self._grid_model,
            thumbnail_manager=self._thumb_mgr,
            palette=palette,
            thumbnail_size=thumbnail_size,
            parent=self._stack,
        )
        self._grid_view.preview_requested.connect(self.open_preview_at)

        self._missing_view = MissingFilesView(palette, self._stack)
        self._missing_view.exported_txt.connect(
            lambda path: self.status_message.emit(f"Daftar tidak ditemukan diekspor ke: {path}")
        )

        self._stack.addWidget(self._empty_gallery)    # 0
        self._stack.addWidget(self._empty_found)      # 1
        self._stack.addWidget(self._empty_duplicate)  # 2
        self._stack.addWidget(self._empty_missing)    # 3
        self._stack.addWidget(self._grid_view)        # 4
        self._stack.addWidget(self._missing_view)     # 5

        root.addWidget(self._stack, 1)

        self.apply_palette(palette)

    @property
    def current_filter(self) -> str:
        return self._current_filter

    @property
    def grid_model(self) -> PhotoGridModel:
        return self._grid_model

    @property
    def grid_view(self) -> PhotoGridView:
        return self._grid_view

    @property
    def missing_view(self) -> MissingFilesView:
        return self._missing_view

    @property
    def thumbnail_manager(self) -> ThumbnailManager:
        return self._thumb_mgr

    @property
    def selected_count(self) -> int:
        return len(self._selected_paths)

    def set_active_filter(self, filter_key: str) -> None:
        if filter_key not in self._filter_buttons:
            return
        self._filter_buttons[filter_key].setChecked(True)
        self._on_filter_clicked(filter_key)

    def set_selection_controls_enabled(self, can_select_all: bool, can_deselect_all: bool) -> None:
        self._select_all_btn.setEnabled(can_select_all)
        self._deselect_all_btn.setEnabled(can_deselect_all)

    def set_thumbnail_size(self, size: int) -> None:
        self._thumb_mgr.cancel_pending()
        self._grid_view.set_thumbnail_size(size)

    def set_folder_ready(self, folder_name: str, photo_count: int) -> None:
        """Memperbarui panduan empty state ketika folder sudah selesai dipindai."""
        self._empty_gallery.set_text(
            f"Folder Siap — {photo_count:,} Foto Terindeks",
            f"Koleksi di '{folder_name}' telah siap. Tempel daftar nama file dari klien di panel kiri lalu klik Cari Foto.",
        )

    def show_folder_entries(self, entries: list[PhotoEntry]) -> None:
        """Menampilkan seluruh foto dalam folder yang baru dipindai ke galeri."""
        self._thumb_mgr.cancel_pending()
        self._search_result = None
        self._selected_paths.clear()
        self._entry_lookup.clear()

        items = [SearchResultItem(query=e.filename, entry=e) for e in entries]
        for item in items:
            self._entry_lookup[item.entry.path] = item.entry

        self._filter_buttons[self.FILTER_ALL].setText(f"Semua ({len(items):,})")
        self._filter_buttons[self.FILTER_FOUND].setText(self._BASE_FILTER_LABELS[self.FILTER_FOUND])
        self._filter_buttons[self.FILTER_DUPLICATE].setText(self._BASE_FILTER_LABELS[self.FILTER_DUPLICATE])
        self._filter_buttons[self.FILTER_MISSING].setText(self._BASE_FILTER_LABELS[self.FILTER_MISSING])
        self._missing_view.set_missing_names([])

        self._info_banner.hide()
        self._banner_action_mode = ""

        self._current_filter = self.FILTER_ALL
        self._filter_buttons[self.FILTER_ALL].setChecked(True)
        self._grid_model.set_items(items)
        if items:
            self._stack.setCurrentIndex(4)
            self._grid_view.scrollToTop()
        else:
            self._stack.setCurrentIndex(0)
        self._update_selection_buttons()
        self.selection_changed.emit(0)

    def set_search_result(self, result: SearchResult | None) -> None:
        """Memuat hasil pencarian baru ke galeri dan memperbarui tab filter."""
        self._thumb_mgr.cancel_pending()
        self._search_result = result
        self._selected_paths.clear()
        self._entry_lookup.clear()

        if result is None:
            for key, base in self._BASE_FILTER_LABELS.items():
                self._filter_buttons[key].setText(base)
            self._grid_model.set_items([])
            self._missing_view.set_missing_names([])
            self._empty_found.set_text(
                "Belum Ada Foto Ditemukan",
                "Hasil foto yang cocok dengan daftar nama file klien akan tampil dalam grid thumbnail di sini.",
            )
            self._empty_duplicate.set_text(
                "Tidak Ada Foto Duplikat",
                "Jika terdapat lebih dari satu foto dengan nama file yang sama di subfolder berbeda, "
                "lokasi masing-masing file akan ditampilkan di sini agar Anda dapat memilihnya.",
            )
            self._empty_missing.set_text(
                "Belum Ada Daftar Foto Tidak Ditemukan",
                "Nama file yang tidak tersedia di folder foto akan dirangkum di sini lengkap dengan "
                "tombol salin daftar dan ekspor ke berkas TXT.",
            )
        else:
            for item in result.all_items:
                self._entry_lookup[item.entry.path] = item.entry

            self._filter_buttons[self.FILTER_ALL].setText(f"Semua ({len(result.all_items):,})")
            self._filter_buttons[self.FILTER_FOUND].setText(f"Ditemukan ({len(result.unique_items):,})")
            self._filter_buttons[self.FILTER_DUPLICATE].setText(f"Duplikat ({len(result.duplicate_items):,})")
            self._filter_buttons[self.FILTER_MISSING].setText(
                f"Tidak Ditemukan ({len(result.missing_queries):,})"
            )
            self._missing_view.set_missing_names(result.missing_queries)

            if result.total_found_files == 0:
                self._empty_found.set_text(
                    "Tidak Ada Foto yang Cocok",
                    "Tidak ada file foto yang cocok dengan daftar nama yang dimasukkan. "
                    "Periksa kembali penulisan nama file atau buka tab Tidak Ditemukan.",
                )
            elif len(result.unique_items) == 0 and len(result.duplicate_items) > 0:
                self._empty_found.set_text(
                    "Semua Foto Ditemukan Memiliki Duplikat",
                    "Buka tab Semua atau Duplikat untuk memilih versi foto yang diinginkan.",
                )

            if len(result.duplicate_items) == 0:
                self._empty_duplicate.set_text(
                    "Tidak Ada Foto Duplikat",
                    "Semua foto yang cocok pada pencarian ini bersifat unik tanpa nama ganda di subfolder lain.",
                )

            if len(result.missing_queries) == 0:
                self._empty_missing.set_text(
                    "Semua Foto Ditemukan!",
                    "Seluruh nama file dalam daftar klien berhasil ditemukan di folder foto Anda.",
                )

        self._refresh_current_view()
        self.selection_changed.emit(0)

    def get_selected_entries(self) -> list[PhotoEntry]:
        """Mengembalikan daftar PhotoEntry terpilih dalam urutan tampilan."""
        if not self._selected_paths:
            return []
        ordered: list[PhotoEntry] = []
        seen: set[Path] = set()
        source_items = (
            self._search_result.all_items
            if self._search_result is not None
            else self._grid_model.items()
        )
        for item in source_items:
            p = item.entry.path
            if p in self._selected_paths and p not in seen:
                ordered.append(item.entry)
                seen.add(p)
        return ordered

    def select_all_visible(self) -> None:
        self._grid_model.select_all_visible()
        self._update_selection_buttons()

    def deselect_all_visible(self) -> None:
        self._grid_model.deselect_all_visible()
        self._update_selection_buttons()

    def clear_all_selection(self) -> None:
        if not self._selected_paths:
            return
        self._selected_paths.clear()
        if self._grid_model.rowCount() > 0:
            self._grid_model.dataChanged.emit(
                self._grid_model.index(0, 0),
                self._grid_model.index(self._grid_model.rowCount() - 1, 0),
            )
        self._update_selection_buttons()
        self.selection_changed.emit(0)

    def select_latest_per_duplicate_group(self) -> None:
        """Memilih otomatis satu foto terbaru (berdasarkan mtime) dari setiap grup duplikat."""
        if self._search_result is None or not self._search_result.duplicate_items:
            return
        groups: dict[str, list[SearchResultItem]] = {}
        for item in self._search_result.duplicate_items:
            groups.setdefault(item.query.lower(), []).append(item)

        picked = 0
        for group_items in groups.values():
            for it in group_items:
                self._selected_paths.discard(it.entry.path)
            latest = max(group_items, key=lambda x: x.entry.mtime)
            self._selected_paths.add(latest.entry.path)
            picked += 1

        if self._grid_model.rowCount() > 0:
            self._grid_model.dataChanged.emit(
                self._grid_model.index(0, 0),
                self._grid_model.index(self._grid_model.rowCount() - 1, 0),
            )
        self._update_selection_buttons()
        self.selection_changed.emit(len(self._selected_paths))
        self.status_message.emit(f"Memilih otomatis {picked:,} versi terbaru dari tiap grup duplikat.")

    def open_preview_at(self, row: int) -> None:
        items = self._grid_model.items()
        if not items or not (0 <= row < len(items)):
            return
        dialog = PhotoPreviewDialog(
            items=items,
            start_index=row,
            selected_paths=self._selected_paths,
            palette=self._palette,
            parent=self,
        )
        dialog.selection_toggled.connect(self._on_preview_selection_toggled)
        dialog.exec()

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._select_all_btn.setIcon(load_svg_icon("check_all", size=15, color=palette.text_secondary))
        self._deselect_all_btn.setIcon(load_svg_icon("clear_check", size=15, color=palette.text_secondary))
        self._empty_gallery.apply_palette(palette, palette.secondary)
        self._empty_found.apply_palette(palette, palette.success)
        self._empty_duplicate.apply_palette(palette, palette.warning)
        self._empty_missing.apply_palette(palette, palette.error)
        self._grid_view.apply_palette(palette)
        self._missing_view.apply_palette(palette)

    def shutdown(self) -> None:
        self._thumb_mgr.shutdown()

    def _on_filter_clicked(self, key: str) -> None:
        self._current_filter = key
        self._refresh_current_view()
        self.filter_changed.emit(key)

    def _refresh_current_view(self) -> None:
        key = self._current_filter
        result = self._search_result

        self._info_banner.hide()
        self._banner_action_mode = ""

        if result is None:
            empty_index = {
                self.FILTER_ALL: 0,
                self.FILTER_FOUND: 1,
                self.FILTER_DUPLICATE: 2,
                self.FILTER_MISSING: 3,
            }.get(key, 0)
            self._grid_model.set_items([])
            self._stack.setCurrentIndex(empty_index)
            self._update_selection_buttons()
            return

        if key == self.FILTER_MISSING:
            self._grid_model.set_items([])
            if result.missing_queries:
                self._stack.setCurrentIndex(5)
            else:
                self._stack.setCurrentIndex(3)
            self._update_selection_buttons()
            return

        if key == self.FILTER_ALL:
            items = result.all_items
            empty_idx = 1 if result.raw_query_count > 0 else 0
            if result.missing_queries:
                self._banner_label.setText(
                    f"{len(result.missing_queries):,} nama file tidak ditemukan dalam folder aktif."
                )
                self._banner_action_btn.setText("Lihat Tidak Ditemukan")
                self._banner_action_mode = "goto_missing"
                self._info_banner.show()
        elif key == self.FILTER_FOUND:
            items = result.unique_items
            empty_idx = 1
        elif key == self.FILTER_DUPLICATE:
            items = result.duplicate_items
            empty_idx = 2
            if result.duplicate_items:
                self._banner_label.setText(
                    f"Ditemukan {result.duplicate_query_count:,} nama file dengan duplikat "
                    f"({len(result.duplicate_items):,} file). Periksa subfolder di tiap kartu lalu pilih."
                )
                self._banner_action_btn.setText("Pilih 1 Terbaru per Grup")
                self._banner_action_mode = "pick_latest_dup"
                self._info_banner.show()
        else:
            items = result.all_items
            empty_idx = 0

        self._grid_model.set_items(items)
        if items:
            self._stack.setCurrentIndex(4)
            self._grid_view.scrollToTop()
        else:
            self._stack.setCurrentIndex(empty_idx)
        self._update_selection_buttons()

    def _update_selection_buttons(self) -> None:
        visible_items = self._grid_model.items()
        if not visible_items or self._current_filter == self.FILTER_MISSING:
            self.set_selection_controls_enabled(False, False)
            return

        visible_selected = sum(1 for it in visible_items if it.entry.path in self._selected_paths)
        can_select_all = visible_selected < len(visible_items)
        can_deselect_all = visible_selected > 0
        self.set_selection_controls_enabled(can_select_all, can_deselect_all)

    def _on_select_all_clicked(self) -> None:
        self.select_all_visible()
        self.select_all_requested.emit()

    def _on_deselect_all_clicked(self) -> None:
        self.deselect_all_visible()
        self.deselect_all_requested.emit()

    def _on_banner_action(self) -> None:
        if self._banner_action_mode == "goto_missing":
            self.set_active_filter(self.FILTER_MISSING)
        elif self._banner_action_mode == "pick_latest_dup":
            self.select_latest_per_duplicate_group()

    def _on_model_selection_changed(self, total_selected: int) -> None:
        self._update_selection_buttons()
        self.selection_changed.emit(total_selected)

    def _on_preview_selection_toggled(self, path: Path, _selected: bool) -> None:
        row = self._grid_model.row_for_path(path)
        if row is not None:
            idx = self._grid_model.index(row, 0)
            self._grid_model.dataChanged.emit(idx, idx)
        self._update_selection_buttons()
        self.selection_changed.emit(len(self._selected_paths))

    def _on_thumbnail_ready(self, path_str: str, _target_size: int) -> None:
        self._grid_model.notify_thumbnail_ready(path_str)
