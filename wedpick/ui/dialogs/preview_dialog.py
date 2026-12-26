"""Dialog pratinjau foto resolusi tinggi (Lightbox) dengan navigasi, zoom, dan pemilihan."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QImage, QImageReader, QKeyEvent, QPixmap, QResizeEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from wedpick.config.constants import APP_DISPLAY_NAME
from wedpick.core.thumbnail_cache import load_preview_image_bytes
from wedpick.models.photo import SearchResultItem
from wedpick.ui.theme import ThemePalette
from wedpick.ui.widgets.photo_grid import reveal_in_file_manager


class _PreviewSignals(QObject):
    loaded = Signal(int, object, tuple)  # request_id, QImage, (orig_w, orig_h)


class _PreviewLoadTask(QRunnable):
    def __init__(self, request_id: int, path: Path, signals: _PreviewSignals) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._request_id = request_id
        self._path = path
        self._signals = signals

    def run(self) -> None:
        data, orig_size = load_preview_image_bytes(self._path, max_dimension=2400)
        img = QImage()
        if data:
            img.loadFromData(data, "JPG")
        if img.isNull():
            reader = QImageReader(str(self._path))
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid():
                orig_size = (size.width(), size.height())
            img = reader.read()
        try:
            self._signals.loaded.emit(self._request_id, img, orig_size)
        except RuntimeError:
            pass


class PhotoPreviewDialog(QDialog):
    """Dialog pratinjau foto interaktif untuk inspeksi detail sebelum memilih."""

    selection_toggled = Signal(object, bool)  # Path, is_selected

    def __init__(
        self,
        items: list[SearchResultItem],
        start_index: int,
        selected_paths: set[Path],
        palette: ThemePalette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._items = list(items)
        self._current_index = max(0, min(start_index, len(self._items) - 1))
        self._selected_paths = selected_paths
        self._palette = palette

        self._request_id = 0
        self._current_pixmap: QPixmap | None = None
        self._zoom_factor: float = 0.0  # 0.0 berarti mode Fit-to-Window

        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._signals = _PreviewSignals(self)
        self._signals.loaded.connect(self._on_image_loaded)

        self.setWindowTitle(f"Pratinjau Foto — {APP_DISPLAY_NAME}")
        self.setModal(True)
        self.resize(1040, 740)
        self.setMinimumSize(720, 520)

        self._build_ui()
        self._load_current_item()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # === Header Metadata ===
        header_card = QFrame(self)
        header_card.setProperty("card", "true")
        header_layout = QHBoxLayout(header_card)
        header_layout.setContentsMargins(14, 10, 14, 10)
        header_layout.setSpacing(12)

        meta_col = QVBoxLayout()
        meta_col.setContentsMargins(0, 0, 0, 0)
        meta_col.setSpacing(2)

        self._filename_label = QLabel("", header_card)
        self._filename_label.setObjectName("AppTitleLabel")

        self._meta_label = QLabel("", header_card)
        self._meta_label.setObjectName("MutedCaption")

        meta_col.addWidget(self._filename_label)
        meta_col.addWidget(self._meta_label)

        self._dup_badge = QLabel("Duplikat", header_card)
        self._dup_badge.setObjectName("StatBadge")
        self._dup_badge.hide()

        self._counter_label = QLabel("", header_card)
        self._counter_label.setObjectName("StatBadge")

        reveal_label = "Tampilkan di Finder" if sys.platform == "darwin" else "Tampilkan di Explorer"
        self._reveal_btn = QPushButton(reveal_label, header_card)
        self._reveal_btn.setProperty("variant", "ghost")
        self._reveal_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reveal_btn.clicked.connect(self._reveal_current)

        header_layout.addLayout(meta_col, 1)
        header_layout.addWidget(self._dup_badge, 0)
        header_layout.addWidget(self._counter_label, 0)
        header_layout.addWidget(self._reveal_btn, 0)
        root.addWidget(header_card, 0)

        # === Area Kanvas Gambar ===
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setStyleSheet(
            f"QScrollArea {{ background-color: {self._palette.surface_alt}; "
            f"border: 1px solid {self._palette.border}; border-radius: 12px; }}"
        )

        self._image_label = QLabel("Memuat foto...", self._scroll)
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self._scroll.setWidget(self._image_label)
        root.addWidget(self._scroll, 1)

        # === Footer Kontrol ===
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 2, 0, 0)
        footer.setSpacing(8)

        self._prev_btn = QPushButton("← Sebelumnya", self)
        self._prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._prev_btn.clicked.connect(self.show_previous)

        self._next_btn = QPushButton("Berikutnya →", self)
        self._next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_btn.clicked.connect(self.show_next)

        self._zoom_out_btn = QPushButton("−", self)
        self._zoom_out_btn.setFixedWidth(34)
        self._zoom_out_btn.setToolTip("Perkecil (-)")
        self._zoom_out_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_out_btn.clicked.connect(self._zoom_out)

        self._zoom_fit_btn = QPushButton("Pas Layar", self)
        self._zoom_fit_btn.setToolTip("Sesuaikan ukuran jendela (0)")
        self._zoom_fit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_fit_btn.clicked.connect(self._zoom_fit)

        self._zoom_in_btn = QPushButton("+", self)
        self._zoom_in_btn.setFixedWidth(34)
        self._zoom_in_btn.setToolTip("Perbesar (+)")
        self._zoom_in_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._zoom_in_btn.clicked.connect(self._zoom_in)

        self._toggle_select_btn = QPushButton("Pilih Foto Ini (Spasi)", self)
        self._toggle_select_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_select_btn.setMinimumWidth(175)
        self._toggle_select_btn.clicked.connect(self.toggle_current_selection)

        self._close_btn = QPushButton("Tutup", self)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.clicked.connect(self.accept)

        footer.addWidget(self._prev_btn)
        footer.addWidget(self._next_btn)
        footer.addSpacing(8)
        footer.addWidget(self._zoom_out_btn)
        footer.addWidget(self._zoom_fit_btn)
        footer.addWidget(self._zoom_in_btn)
        footer.addStretch(1)
        footer.addWidget(self._toggle_select_btn)
        footer.addWidget(self._close_btn)
        root.addLayout(footer, 0)

    @property
    def current_index(self) -> int:
        return self._current_index

    def current_item(self) -> SearchResultItem:
        return self._items[self._current_index]

    def show_previous(self) -> None:
        if self._current_index > 0:
            self._current_index -= 1
            self._load_current_item()

    def show_next(self) -> None:
        if self._current_index < len(self._items) - 1:
            self._current_index += 1
            self._load_current_item()

    def toggle_current_selection(self) -> None:
        entry = self.current_item().entry
        now_selected = entry.path not in self._selected_paths
        if now_selected:
            self._selected_paths.add(entry.path)
        else:
            self._selected_paths.discard(entry.path)
        self._update_selection_button()
        self.selection_toggled.emit(entry.path, now_selected)

    def _load_current_item(self) -> None:
        item = self.current_item()
        entry = item.entry

        self._zoom_factor = 0.0
        self._current_pixmap = None

        self._filename_label.setText(entry.filename)
        self._meta_label.setText(f"Folder: {entry.parent_relative}  •  Ukuran: {entry.size_formatted}")
        self._counter_label.setText(f"{self._current_index + 1} / {len(self._items)}")

        if item.is_duplicate:
            self._dup_badge.setText(f"Duplikat ({item.duplicate_group_size} file)")
            self._dup_badge.show()
        else:
            self._dup_badge.hide()

        self._prev_btn.setEnabled(self._current_index > 0)
        self._next_btn.setEnabled(self._current_index < len(self._items) - 1)
        self._update_selection_button()

        self._image_label.setPixmap(QPixmap())
        self._image_label.setText("Memuat pratinjau resolusi tinggi...")
        self._scroll.setWidgetResizable(True)

        self._request_id += 1
        task = _PreviewLoadTask(self._request_id, entry.path, self._signals)
        self._pool.start(task)

    def _on_image_loaded(self, request_id: int, image: QImage, orig_size: tuple[int, int]) -> None:
        if request_id != self._request_id:
            return
        entry = self.current_item().entry
        if image.isNull():
            self._current_pixmap = None
            self._image_label.setText(f"Tidak dapat menampilkan gambar:\n{entry.filename}")
            return

        self._current_pixmap = QPixmap.fromImage(image)
        if orig_size[0] > 0 and orig_size[1] > 0:
            self._meta_label.setText(
                f"Folder: {entry.parent_relative}  •  {orig_size[0]:,} × {orig_size[1]:,} px  •  {entry.size_formatted}"
            )
        self._render_pixmap()

    def _render_pixmap(self) -> None:
        if self._current_pixmap is None or self._current_pixmap.isNull():
            return

        viewport_size = self._scroll.viewport().size()
        avail_w = max(120, viewport_size.width() - 24)
        avail_h = max(120, viewport_size.height() - 24)

        if self._zoom_factor <= 0.0:
            self._scroll.setWidgetResizable(True)
            scaled = self._current_pixmap.scaled(
                avail_w,
                avail_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._image_label.setText("")
            self._image_label.setPixmap(scaled)
            self._zoom_fit_btn.setText("Pas Layar")
        else:
            self._scroll.setWidgetResizable(False)
            target_w = max(80, int(round(self._current_pixmap.width() * self._zoom_factor)))
            target_h = max(80, int(round(self._current_pixmap.height() * self._zoom_factor)))
            scaled = self._current_pixmap.scaled(
                target_w,
                target_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._image_label.setText("")
            self._image_label.setPixmap(scaled)
            self._image_label.resize(scaled.size())
            self._zoom_fit_btn.setText(f"{int(round(self._zoom_factor * 100))}%")

    def _zoom_in(self) -> None:
        if self._current_pixmap is None:
            return
        if self._zoom_factor <= 0.0:
            self._zoom_factor = 1.0
        else:
            self._zoom_factor = min(3.0, self._zoom_factor + 0.25)
        self._render_pixmap()

    def _zoom_out(self) -> None:
        if self._current_pixmap is None:
            return
        if self._zoom_factor <= 0.0:
            self._zoom_factor = 0.75
        else:
            self._zoom_factor = max(0.25, self._zoom_factor - 0.25)
        self._render_pixmap()

    def _zoom_fit(self) -> None:
        self._zoom_factor = 0.0
        self._render_pixmap()

    def _update_selection_button(self) -> None:
        selected = self.current_item().entry.path in self._selected_paths
        if selected:
            self._toggle_select_btn.setText("Terpilih ✓ (Spasi)")
            self._toggle_select_btn.setProperty("variant", "primary")
        else:
            self._toggle_select_btn.setText("Pilih Foto Ini (Spasi)")
            self._toggle_select_btn.setProperty("variant", "")
        self._toggle_select_btn.style().unpolish(self._toggle_select_btn)
        self._toggle_select_btn.style().polish(self._toggle_select_btn)

    def _reveal_current(self) -> None:
        reveal_in_file_manager(self.current_item().entry.path)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if self._zoom_factor <= 0.0 and self._current_pixmap is not None:
            self._render_pixmap()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Left:
            self.show_previous()
            return
        if key == Qt.Key.Key_Right:
            self.show_next()
            return
        if key == Qt.Key.Key_Space:
            self.toggle_current_selection()
            return
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self._zoom_in()
            return
        if key == Qt.Key.Key_Minus:
            self._zoom_out()
            return
        if key == Qt.Key.Key_0:
            self._zoom_fit()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        self._request_id += 1
        self._pool.clear()
        self._pool.waitForDone(500)
        super().closeEvent(event)
