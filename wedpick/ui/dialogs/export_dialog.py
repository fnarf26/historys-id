"""Dialog ekspor untuk membuat folder baru dan menyalin foto terpilih secara aman."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from wedpick.config.constants import APP_DISPLAY_NAME
from wedpick.config.settings import AppSettings
from wedpick.core.exporter import check_disk_space, sanitize_folder_name
from wedpick.models.photo import ConflictPolicy, ExportReport, PhotoEntry, format_file_size
from wedpick.workers.copy_worker import CopyWorker


class ExportDialog(QDialog):
    """Dialog konfigurasi, progres, dan laporan penyalinan foto terpilih."""

    def __init__(
        self,
        entries: list[PhotoEntry],
        settings: AppSettings,
        default_parent_dir: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Buat Folder Foto Terpilih — {APP_DISPLAY_NAME}")
        self.setModal(True)
        self.setMinimumWidth(520)

        self._entries = list(entries)
        self._settings = settings
        self._total_bytes = sum(e.size_bytes for e in self._entries)
        self._worker: CopyWorker | None = None
        self._report: ExportReport | None = None

        initial_parent = self._resolve_initial_parent(default_parent_dir)
        self._parent_dir = initial_parent

        self._build_ui()
        self._update_destination_preview()

    @property
    def report(self) -> ExportReport | None:
        return self._report

    def _resolve_initial_parent(self, default_parent_dir: Path | None) -> Path:
        last_export = self._settings.last_export_dir
        if last_export:
            p = Path(last_export)
            if p.exists() and p.is_dir():
                return p
        if default_parent_dir is not None and default_parent_dir.exists():
            return default_parent_dir
        return Path.home()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        # === Ringkasan Foto Terpilih ===
        summary_card = QFrame(self)
        summary_card.setProperty("card", "true")
        summary_layout = QHBoxLayout(summary_card)
        summary_layout.setContentsMargins(16, 12, 16, 12)
        summary_layout.setSpacing(12)

        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(2)

        title = QLabel(f"{len(self._entries):,} Foto Siap Disalin", summary_card)
        title.setObjectName("SectionTitle")

        subtitle = QLabel(
            f"Total ukuran: {format_file_size(self._total_bytes)}  •  Foto asli tetap aman dan tidak diubah.",
            summary_card,
        )
        subtitle.setObjectName("MutedCaption")

        info_col.addWidget(title)
        info_col.addWidget(subtitle)
        summary_layout.addLayout(info_col, 1)
        root.addWidget(summary_card)

        # === Pengaturan Folder Tujuan ===
        self._config_card = QFrame(self)
        self._config_card.setProperty("card", "true")
        cfg_layout = QVBoxLayout(self._config_card)
        cfg_layout.setContentsMargins(16, 14, 16, 14)
        cfg_layout.setSpacing(10)

        name_lbl = QLabel("Nama Folder Baru", self._config_card)
        name_lbl.setObjectName("SectionTitle")
        cfg_layout.addWidget(name_lbl)

        default_name = f"Foto_Terpilih_{date.today().strftime('%Y-%m-%d')}"
        self._folder_name_edit = QLineEdit(default_name, self._config_card)
        self._folder_name_edit.setPlaceholderText("Contoh: Pilihan_Klien_Andi_Siti")
        self._folder_name_edit.textChanged.connect(self._update_destination_preview)
        cfg_layout.addWidget(self._folder_name_edit)

        loc_lbl = QLabel("Lokasi Penyimpanan", self._config_card)
        loc_lbl.setObjectName("SectionTitle")
        cfg_layout.addWidget(loc_lbl)

        loc_row = QHBoxLayout()
        loc_row.setContentsMargins(0, 0, 0, 0)
        loc_row.setSpacing(8)

        self._parent_dir_edit = QLineEdit(str(self._parent_dir), self._config_card)
        self._parent_dir_edit.setReadOnly(True)

        self._browse_btn = QPushButton("Pilih Lokasi...", self._config_card)
        self._browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._browse_btn.clicked.connect(self._choose_parent_dir)

        loc_row.addWidget(self._parent_dir_edit, 1)
        loc_row.addWidget(self._browse_btn, 0)
        cfg_layout.addLayout(loc_row)

        self._preview_path_label = QLabel("", self._config_card)
        self._preview_path_label.setObjectName("MutedCaption")
        self._preview_path_label.setWordWrap(True)
        cfg_layout.addWidget(self._preview_path_label)

        root.addWidget(self._config_card)

        # === Opsi Konflik & Struktur ===
        self._options_card = QFrame(self)
        self._options_card.setProperty("card", "true")
        opt_layout = QVBoxLayout(self._options_card)
        opt_layout.setContentsMargins(16, 14, 16, 14)
        opt_layout.setSpacing(8)

        conflict_title = QLabel("Jika Nama File Sudah Ada di Folder Tujuan", self._options_card)
        conflict_title.setObjectName("SectionTitle")
        opt_layout.addWidget(conflict_title)

        self._radio_rename = QRadioButton(
            "Ganti nama otomatis (contoh: IMG_1024_1.JPG) — Disarankan",
            self._options_card,
        )
        self._radio_skip = QRadioButton("Lewati file yang sudah ada", self._options_card)
        self._radio_overwrite = QRadioButton("Timpa file di folder tujuan", self._options_card)
        self._radio_rename.setChecked(True)

        opt_layout.addWidget(self._radio_rename)
        opt_layout.addWidget(self._radio_skip)
        opt_layout.addWidget(self._radio_overwrite)

        self._preserve_subfolders_cb = QCheckBox(
            "Pertahankan struktur subfolder asli di dalam folder tujuan",
            self._options_card,
        )
        self._preserve_subfolders_cb.setChecked(False)
        opt_layout.addSpacing(4)
        opt_layout.addWidget(self._preserve_subfolders_cb)

        root.addWidget(self._options_card)

        # === Kartu Progres & Hasil (Tersembunyi sampai ekspor dimulai) ===
        self._progress_card = QFrame(self)
        self._progress_card.setProperty("card", "true")
        prog_layout = QVBoxLayout(self._progress_card)
        prog_layout.setContentsMargins(16, 14, 16, 14)
        prog_layout.setSpacing(8)

        prog_header = QHBoxLayout()
        self._progress_title = QLabel("Menyalin foto...", self._progress_card)
        self._progress_title.setObjectName("SectionTitle")

        self._progress_count_label = QLabel(f"0 / {len(self._entries):,}", self._progress_card)
        self._progress_count_label.setObjectName("StatBadge")

        prog_header.addWidget(self._progress_title)
        prog_header.addStretch(1)
        prog_header.addWidget(self._progress_count_label)
        prog_layout.addLayout(prog_header)

        self._progress_bar = QProgressBar(self._progress_card)
        self._progress_bar.setRange(0, max(1, len(self._entries)))
        self._progress_bar.setValue(0)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedHeight(7)
        prog_layout.addWidget(self._progress_bar)

        self._progress_detail = QLabel("", self._progress_card)
        self._progress_detail.setObjectName("MutedCaption")
        self._progress_detail.setWordWrap(True)
        prog_layout.addWidget(self._progress_detail)

        self._progress_card.hide()
        root.addWidget(self._progress_card)

        # === Footer Tombol ===
        footer = QHBoxLayout()
        footer.setSpacing(8)

        self._open_folder_btn = QPushButton("Buka Folder Hasil", self)
        self._open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_folder_btn.clicked.connect(self._open_destination_folder)
        self._open_folder_btn.hide()

        self._cancel_btn = QPushButton("Batal", self)
        self._cancel_btn.setProperty("variant", "ghost")
        self._cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_btn.clicked.connect(self._on_cancel_clicked)

        self._start_btn = QPushButton("Mulai Salin Foto", self)
        self._start_btn.setProperty("variant", "primary")
        self._start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start_btn.setMinimumHeight(36)
        self._start_btn.clicked.connect(self.start_export)

        footer.addWidget(self._open_folder_btn)
        footer.addStretch(1)
        footer.addWidget(self._cancel_btn)
        footer.addWidget(self._start_btn)
        root.addLayout(footer)

    def get_conflict_policy(self) -> ConflictPolicy:
        if self._radio_skip.isChecked():
            return ConflictPolicy.SKIP
        if self._radio_overwrite.isChecked():
            return ConflictPolicy.OVERWRITE
        return ConflictPolicy.RENAME

    def get_destination_dir(self) -> Path:
        folder_name = sanitize_folder_name(self._folder_name_edit.text())
        return self._parent_dir / folder_name

    def _choose_parent_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Pilih Lokasi Folder Tujuan",
            str(self._parent_dir),
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks,
        )
        if not chosen:
            return
        self._parent_dir = Path(chosen)
        self._parent_dir_edit.setText(str(self._parent_dir))
        self._update_destination_preview()

    def _update_destination_preview(self) -> None:
        dest = self.get_destination_dir()
        self._preview_path_label.setText(f"Tujuan: {dest}")

    def start_export(self) -> None:
        if not self._entries:
            return

        has_space, free_bytes = check_disk_space(self._parent_dir, self._total_bytes)
        if not has_space and free_bytes >= 0:
            reply = QMessageBox.warning(
                self,
                "Ruang Disk Terbatas",
                f"Ruang kosong pada disk tujuan ({format_file_size(free_bytes)}) lebih kecil dari "
                f"total ukuran foto terpilih ({format_file_size(self._total_bytes)}).\n\n"
                "Apakah Anda tetap ingin melanjutkan?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        dest_dir = self.get_destination_dir()
        self._settings.last_export_dir = self._parent_dir

        # Kunci kontrol konfigurasi saat proses berjalan
        self._config_card.setEnabled(False)
        self._options_card.setEnabled(False)
        self._start_btn.setEnabled(False)
        self._progress_card.show()
        self._progress_bar.setRange(0, max(1, len(self._entries)))
        self._progress_bar.setValue(0)
        self._progress_title.setText("Menyalin foto terpilih...")
        self._progress_detail.setText("Mempersiapkan folder tujuan...")
        self._cancel_btn.setText("Batalkan Penyalinan")

        self._worker = CopyWorker(
            entries=self._entries,
            destination_dir=dest_dir,
            conflict_policy=self.get_conflict_policy(),
            preserve_subfolders=self._preserve_subfolders_cb.isChecked(),
            parent=self,
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_report.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, completed: int, total: int, filename: str) -> None:
        self._progress_bar.setMaximum(max(1, total))
        self._progress_bar.setValue(completed)
        self._progress_count_label.setText(f"{completed:,} / {total:,}")
        if completed < total:
            self._progress_detail.setText(f"Menyalin: {filename}")

    def _on_finished(self, report: ExportReport) -> None:
        self._report = report
        self._worker = None

        parts: list[str] = [f"{report.copied_count:,} disalin"]
        if report.renamed_count:
            parts.append(f"{report.renamed_count:,} diganti nama otomatis")
        if report.skipped_count:
            parts.append(f"{report.skipped_count:,} dilewati")
        if report.failed_count:
            parts.append(f"{report.failed_count:,} gagal")

        if report.was_cancelled:
            self._progress_title.setText("Penyalinan Dibatalkan")
        elif report.failed_count > 0:
            self._progress_title.setText("Penyalinan Selesai dengan Catatan")
        else:
            self._progress_title.setText("Penyalinan Selesai ✓")

        summary_line = "  •  ".join(parts)
        self._progress_detail.setText(
            f"{summary_line}\nFolder tujuan: {report.destination_dir} ({format_file_size(report.total_bytes_copied)})"
        )

        self._open_folder_btn.setVisible(report.destination_dir.exists())
        self._cancel_btn.hide()
        self._start_btn.setText("Tutup")
        self._start_btn.setEnabled(True)
        try:
            self._start_btn.clicked.disconnect()
        except RuntimeError:
            pass
        self._start_btn.clicked.connect(self.accept)

    def _on_failed(self, error_msg: str) -> None:
        self._worker = None
        self._config_card.setEnabled(True)
        self._options_card.setEnabled(True)
        self._start_btn.setEnabled(True)
        self._cancel_btn.setText("Batal")
        self._progress_title.setText("Penyalinan Gagal")
        self._progress_detail.setText(error_msg)
        QMessageBox.critical(self, "Gagal Menyalin Foto", f"Terjadi kesalahan saat menyalin foto:\n{error_msg}")

    def _on_cancel_clicked(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._cancel_btn.setEnabled(False)
            self._progress_title.setText("Membatalkan...")
        else:
            self.reject()

    def _open_destination_folder(self) -> None:
        target = self._report.destination_dir if self._report is not None else self.get_destination_dir()
        if target.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.resolve())))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(2000)
        super().closeEvent(event)
