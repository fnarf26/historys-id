"""Galeri foto virtualized berkinerja tinggi berbasis QListView + QStyledItemDelegate."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import (
    QAbstractListModel,
    QEvent,
    QModelIndex,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QListView,
    QMenu,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from wedpick.config.constants import DEFAULT_THUMBNAIL_SIZE
from wedpick.models.photo import SearchResultItem
from wedpick.ui.icons import load_svg_pixmap
from wedpick.ui.theme import ThemePalette
from wedpick.workers.thumbnail_worker import ThumbnailManager

ROLE_ITEM = Qt.ItemDataRole.UserRole + 1
ROLE_SELECTED = Qt.ItemDataRole.UserRole + 2


def reveal_in_file_manager(file_path: Path) -> None:
    """Membuka file manager sistem (Finder/Explorer) dan menyorot berkas foto."""
    resolved = file_path.resolve()
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(resolved)])
        elif sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(resolved)])
        else:
            subprocess.Popen(["xdg-open", str(resolved.parent)])
    except OSError:
        pass


class PhotoGridModel(QAbstractListModel):
    """Model virtual untuk ribuan item foto dengan pelacakan pemilihan berbasis path."""

    selection_changed = Signal(int)  # total foto terpilih secara global

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._items: list[SearchResultItem] = []
        self._path_to_row: dict[str, int] = {}
        self._selected_paths: set[Path] = set()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        return len(self._items)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._items)):
            return None
        item = self._items[index.row()]
        if role == ROLE_ITEM:
            return item
        if role == ROLE_SELECTED:
            return item.entry.path in self._selected_paths
        if role == Qt.ItemDataRole.DisplayRole:
            return item.entry.filename
        if role == Qt.ItemDataRole.ToolTipRole:
            dup_note = f"\nStatus: Duplikat ({item.duplicate_group_size} file)" if item.is_duplicate else ""
            return (
                f"{item.entry.filename}\n"
                f"Folder: {item.entry.parent_relative}\n"
                f"Ukuran: {item.entry.size_formatted}"
                f"{dup_note}\n"
                f"Klik untuk memilih • Klik ganda untuk pratinjau"
            )
        return None

    def set_items(self, items: list[SearchResultItem]) -> None:
        self.beginResetModel()
        self._items = list(items)
        self._path_to_row = {str(it.entry.path): idx for idx, it in enumerate(self._items)}
        self.endResetModel()

    def items(self) -> list[SearchResultItem]:
        return list(self._items)

    def item_at(self, row: int) -> SearchResultItem | None:
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def row_for_path(self, path: str | Path) -> int | None:
        return self._path_to_row.get(str(path))

    def set_shared_selection(self, selected_paths: set[Path]) -> None:
        """Menghubungkan model ke himpunan pemilihan bersama lintas filter."""
        self._selected_paths = selected_paths
        if self._items:
            top = self.index(0, 0)
            bottom = self.index(len(self._items) - 1, 0)
            self.dataChanged.emit(top, bottom, [ROLE_SELECTED])

    def is_selected(self, path: Path) -> bool:
        return path in self._selected_paths

    def toggle_row(self, row: int) -> bool:
        item = self.item_at(row)
        if item is None:
            return False
        path = item.entry.path
        if path in self._selected_paths:
            self._selected_paths.remove(path)
            now_selected = False
        else:
            self._selected_paths.add(path)
            now_selected = True
        idx = self.index(row, 0)
        self.dataChanged.emit(idx, idx, [ROLE_SELECTED])
        self.selection_changed.emit(len(self._selected_paths))
        return now_selected

    def set_row_selected(self, row: int, selected: bool) -> None:
        item = self.item_at(row)
        if item is None:
            return
        path = item.entry.path
        changed = False
        if selected and path not in self._selected_paths:
            self._selected_paths.add(path)
            changed = True
        elif not selected and path in self._selected_paths:
            self._selected_paths.remove(path)
            changed = True
        if changed:
            idx = self.index(row, 0)
            self.dataChanged.emit(idx, idx, [ROLE_SELECTED])
            self.selection_changed.emit(len(self._selected_paths))

    def set_path_selected(self, path: Path, selected: bool) -> None:
        changed = False
        if selected and path not in self._selected_paths:
            self._selected_paths.add(path)
            changed = True
        elif not selected and path in self._selected_paths:
            self._selected_paths.remove(path)
            changed = True
        if changed:
            row = self._path_to_row.get(str(path))
            if row is not None:
                idx = self.index(row, 0)
                self.dataChanged.emit(idx, idx, [ROLE_SELECTED])
            self.selection_changed.emit(len(self._selected_paths))

    def select_range(self, start_row: int, end_row: int, selected: bool = True) -> None:
        if not self._items:
            return
        lo = max(0, min(start_row, end_row))
        hi = min(len(self._items) - 1, max(start_row, end_row))
        for row in range(lo, hi + 1):
            path = self._items[row].entry.path
            if selected:
                self._selected_paths.add(path)
            else:
                self._selected_paths.discard(path)
        self.dataChanged.emit(self.index(lo, 0), self.index(hi, 0), [ROLE_SELECTED])
        self.selection_changed.emit(len(self._selected_paths))

    def select_all_visible(self) -> None:
        if not self._items:
            return
        for item in self._items:
            self._selected_paths.add(item.entry.path)
        self.dataChanged.emit(self.index(0, 0), self.index(len(self._items) - 1, 0), [ROLE_SELECTED])
        self.selection_changed.emit(len(self._selected_paths))

    def deselect_all_visible(self) -> None:
        if not self._items:
            return
        for item in self._items:
            self._selected_paths.discard(item.entry.path)
        self.dataChanged.emit(self.index(0, 0), self.index(len(self._items) - 1, 0), [ROLE_SELECTED])
        self.selection_changed.emit(len(self._selected_paths))

    def notify_thumbnail_ready(self, path_str: str) -> None:
        row = self._path_to_row.get(path_str)
        if row is not None:
            idx = self.index(row, 0)
            self.dataChanged.emit(idx, idx, [Qt.ItemDataRole.DecorationRole])


class PhotoCardDelegate(QStyledItemDelegate):
    """Delegate kustom yang menggambar kartu foto bersih, minimalis, dan cepat."""

    CARD_PADDING = 6
    INNER_PAD = 8
    META_HEIGHT = 44

    def __init__(
        self,
        thumbnail_manager: ThumbnailManager,
        palette: ThemePalette,
        thumbnail_size: int = DEFAULT_THUMBNAIL_SIZE,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._thumb_mgr = thumbnail_manager
        self._palette = palette
        self._thumb_size = thumbnail_size
        self._hovered_row = -1

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette

    def set_thumbnail_size(self, size: int) -> None:
        self._thumb_size = max(140, min(320, int(size)))

    def set_hovered_row(self, row: int) -> None:
        self._hovered_row = row

    def card_size(self) -> QSize:
        width = self._thumb_size + (self.INNER_PAD * 2) + (self.CARD_PADDING * 2)
        thumb_h = int(round(self._thumb_size * 0.78))
        height = thumb_h + self.META_HEIGHT + (self.INNER_PAD * 2) + (self.CARD_PADDING * 2)
        return QSize(width, height)

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        return self.card_size()

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        item: SearchResultItem | None = index.data(ROLE_ITEM)
        if item is None:
            return

        is_selected = bool(index.data(ROLE_SELECTED))
        is_hovered = index.row() == self._hovered_row or bool(option.state & QStyle.StateFlag.State_MouseOver)
        is_focused = bool(option.state & QStyle.StateFlag.State_HasFocus)

        p = self._palette
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        card_rect = QRectF(option.rect).adjusted(
            self.CARD_PADDING,
            self.CARD_PADDING,
            -self.CARD_PADDING,
            -self.CARD_PADDING,
        )

        # 1. Latar & Border Kartu
        bg_color = QColor(p.accent_soft if is_selected else (p.surface_hover if is_hovered else p.surface))
        border_color = QColor(
            p.primary if is_selected else (p.accent if is_focused else (p.border_strong if is_hovered else p.border))
        )
        border_width = 2.0 if is_selected else 1.0

        card_path = QPainterPath()
        card_path.addRoundedRect(card_rect, 11.0, 11.0)
        painter.fillPath(card_path, bg_color)
        painter.setPen(QPen(border_color, border_width))
        painter.drawPath(card_path)

        # 2. Area Thumbnail
        thumb_h = int(round(self._thumb_size * 0.78))
        thumb_rect = QRectF(
            card_rect.left() + self.INNER_PAD,
            card_rect.top() + self.INNER_PAD,
            card_rect.width() - (self.INNER_PAD * 2),
            thumb_h,
        )

        thumb_clip = QPainterPath()
        thumb_clip.addRoundedRect(thumb_rect, 8.0, 8.0)
        painter.fillPath(thumb_clip, QColor(p.surface_alt))

        pixmap: QPixmap | None = self._thumb_mgr.get_thumbnail(item.entry, self._thumb_size)
        if pixmap is not None and not pixmap.isNull():
            painter.save()
            painter.setClipPath(thumb_clip)
            dpr = pixmap.devicePixelRatio() or 1.0
            logical_w = pixmap.width() / dpr
            logical_h = pixmap.height() / dpr
            if logical_w > 0 and logical_h > 0:
                scale = min(thumb_rect.width() / logical_w, thumb_rect.height() / logical_h)
                draw_w = logical_w * scale
                draw_h = logical_h * scale
                target_x = thumb_rect.left() + (thumb_rect.width() - draw_w) / 2.0
                target_y = thumb_rect.top() + (thumb_rect.height() - draw_h) / 2.0
                painter.drawPixmap(QRectF(target_x, target_y, draw_w, draw_h), pixmap, QRectF(pixmap.rect()))
            painter.restore()
        else:
            # Placeholder halus saat thumbnail sedang dimuat atau tidak dapat dibaca
            failed = self._thumb_mgr.is_failed(item.entry, self._thumb_size)
            icon_name = "alert_circle" if failed else "image_placeholder"
            icon_color = p.error if failed else p.text_muted
            ph = load_svg_pixmap(icon_name, size=28, color=icon_color)
            if not ph.isNull():
                px = thumb_rect.center().x() - 14
                py = thumb_rect.center().y() - 14
                painter.drawPixmap(QPointF(px, py), ph)

        # 3. Badge Checkbox Pemilihan (Kiri Atas)
        check_rect = QRectF(thumb_rect.left() + 8, thumb_rect.top() + 8, 22, 22)
        if is_selected:
            painter.setBrush(QColor(p.primary))
            painter.setPen(QPen(QColor(p.surface), 1.5))
            painter.drawRoundedRect(check_rect, 6.0, 6.0)

            # Tanda centang putih tajam
            check_pen = QPen(QColor(p.primary_text), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
            painter.setPen(check_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            cx = check_rect.left()
            cy = check_rect.top()
            check_path = QPainterPath()
            check_path.moveTo(cx + 5.5, cy + 11.2)
            check_path.lineTo(cx + 9.4, cy + 15.0)
            check_path.lineTo(cx + 16.5, cy + 7.2)
            painter.drawPath(check_path)
        else:
            box_bg = QColor(p.surface)
            box_bg.setAlpha(215 if is_hovered else 175)
            painter.setBrush(box_bg)
            painter.setPen(QPen(QColor(p.primary if is_hovered else p.border_strong), 1.5))
            painter.drawRoundedRect(check_rect, 6.0, 6.0)

        # 4. Badge Duplikat (Kanan Atas)
        if item.is_duplicate:
            badge_text = f"Duplikat ({item.duplicate_group_size})"
            badge_font = QFont(option.font)
            badge_font.setPixelSize(10)
            badge_font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(badge_font)
            fm = QFontMetrics(badge_font)
            tw = fm.horizontalAdvance(badge_text)
            bw = tw + 12
            bh = 20
            badge_rect = QRectF(thumb_rect.right() - bw - 8, thumb_rect.top() + 8, bw, bh)

            painter.setBrush(QColor(p.warning_soft))
            painter.setPen(QPen(QColor(p.warning), 1.0))
            painter.drawRoundedRect(badge_rect, 6.0, 6.0)
            painter.setPen(QColor(p.warning))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_text)

        # 5. Nama File & Info Subfolder + Ukuran
        meta_top = thumb_rect.bottom() + 8
        meta_left = card_rect.left() + self.INNER_PAD
        meta_width = int(card_rect.width() - (self.INNER_PAD * 2))

        name_font = QFont(option.font)
        name_font.setPixelSize(12)
        name_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(name_font)
        painter.setPen(QColor(p.text_primary))
        name_fm = QFontMetrics(name_font)
        elided_name = name_fm.elidedText(item.entry.filename, Qt.TextElideMode.ElideMiddle, meta_width)
        painter.drawText(
            QRectF(meta_left, meta_top, meta_width, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            elided_name,
        )

        sub_font = QFont(option.font)
        sub_font.setPixelSize(11)
        sub_font.setWeight(QFont.Weight.Normal)
        painter.setFont(sub_font)
        painter.setPen(QColor(p.text_secondary))
        sub_fm = QFontMetrics(sub_font)
        sub_text = f"{item.entry.parent_relative}  •  {item.entry.size_formatted}"
        elided_sub = sub_fm.elidedText(sub_text, Qt.TextElideMode.ElideMiddle, meta_width)
        painter.drawText(
            QRectF(meta_left, meta_top + 19, meta_width, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            elided_sub,
        )

        painter.restore()


class PhotoGridView(QListView):
    """Grid galeri virtualized responsif dengan multi-select satu klik, Shift-range, dan pratinjau."""

    preview_requested = Signal(int)  # row index pada model saat ini

    def __init__(
        self,
        model: PhotoGridModel,
        thumbnail_manager: ThumbnailManager,
        palette: ThemePalette,
        thumbnail_size: int = DEFAULT_THUMBNAIL_SIZE,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("PhotoGridView")
        self._grid_model = model
        self._thumb_mgr = thumbnail_manager
        self._palette = palette
        self._last_clicked_row: int | None = None
        self._last_click_toggled_row: int | None = None

        self._delegate = PhotoCardDelegate(thumbnail_manager, palette, thumbnail_size, self)
        self.setModel(model)
        self.setItemDelegate(self._delegate)

        self.setViewMode(QListView.ViewMode.IconMode)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setUniformItemSizes(True)
        self.setSpacing(4)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setMouseTracking(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

        self._update_grid_size()
        self.setStyleSheet("QListView#PhotoGridView { background: transparent; border: none; outline: none; }")

    def apply_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._delegate.set_palette(palette)
        self.viewport().update()

    def set_thumbnail_size(self, size: int) -> None:
        self._delegate.set_thumbnail_size(size)
        self._update_grid_size()
        self.doItemsLayout()
        self.viewport().update()

    def _update_grid_size(self) -> None:
        card = self._delegate.card_size()
        self.setGridSize(QSize(card.width() + 4, card.height() + 4))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        idx = self.indexAt(event.position().toPoint())
        hovered = idx.row() if idx.isValid() else -1
        if hovered != self._delegate._hovered_row:
            self._delegate.set_hovered_row(hovered)
            self.setCursor(
                Qt.CursorShape.PointingHandCursor if hovered >= 0 else Qt.CursorShape.ArrowCursor
            )
            self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        if self._delegate._hovered_row != -1:
            self._delegate.set_hovered_row(-1)
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.viewport().update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self.indexAt(event.position().toPoint())
            if idx.isValid():
                row = idx.row()
                self.setCurrentIndex(idx)
                modifiers = event.modifiers()
                if (modifiers & Qt.KeyboardModifier.ShiftModifier) and self._last_clicked_row is not None:
                    item = self._grid_model.item_at(self._last_clicked_row)
                    target_state = (
                        self._grid_model.is_selected(item.entry.path) if item is not None else True
                    )
                    self._grid_model.select_range(self._last_clicked_row, row, selected=target_state)
                    self._last_click_toggled_row = None
                else:
                    self._grid_model.toggle_row(row)
                    self._last_clicked_row = row
                    self._last_click_toggled_row = row
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            idx = self.indexAt(event.position().toPoint())
            if idx.isValid():
                row = idx.row()
                # Batalkan toggle klik pertama dari klik ganda agar membuka pratinjau tidak mengubah status pilihan
                if self._last_click_toggled_row == row:
                    self._grid_model.toggle_row(row)
                    self._last_click_toggled_row = None
                self.preview_requested.emit(row)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        idx = self.currentIndex()
        if event.key() == Qt.Key.Key_Space and idx.isValid():
            self._grid_model.toggle_row(idx.row())
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and idx.isValid():
            self.preview_requested.emit(idx.row())
            event.accept()
            return
        super().keyPressEvent(event)

    def _show_context_menu(self, pos: QPoint) -> None:
        idx = self.indexAt(pos)
        if not idx.isValid():
            return
        row = idx.row()
        item = self._grid_model.item_at(row)
        if item is None:
            return

        selected = self._grid_model.is_selected(item.entry.path)
        menu = QMenu(self)

        preview_act = menu.addAction("Pratinjau Foto")
        toggle_act = menu.addAction("Batalkan Pilihan" if selected else "Pilih Foto")
        menu.addSeparator()
        reveal_label = "Tampilkan di Finder" if sys.platform == "darwin" else "Tampilkan di File Explorer"
        reveal_act = menu.addAction(reveal_label)
        copy_name_act = menu.addAction("Salin Nama File")
        copy_path_act = menu.addAction("Salin Path Lengkap")

        chosen = menu.exec(self.viewport().mapToGlobal(pos))
        if chosen == preview_act:
            self.preview_requested.emit(row)
        elif chosen == toggle_act:
            self._grid_model.toggle_row(row)
        elif chosen == reveal_act:
            reveal_in_file_manager(item.entry.path)
        elif chosen == copy_name_act:
            clipboard = QApplication.clipboard()
            if clipboard is not None:
                clipboard.setText(item.entry.filename)
        elif chosen == copy_path_act:
            clipboard = QApplication.clipboard()
            if clipboard is not None:
                clipboard.setText(str(item.entry.path))
