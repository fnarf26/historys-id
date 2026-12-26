<p align="center">
  <img src="assets/icons/logo.png" alt="HISTORYS.ID Logo" width="120" />
</p>

# HISTORYS.ID — Aplikasi Desktop Pemilihan Foto Wedding

**HISTORYS.ID** adalah aplikasi desktop lintas platform (**Windows 10/11** dan **macOS**) berbasis Python 3, PySide6, dan Pillow untuk membantu fotografer wedding mencari, meninjau, memilih, dan menyalin foto klien secara cepat dari ribuan file di berbagai subfolder tanpa mengubah foto asli.

## Fitur Utama

- **Pemindaian Folder Rekursif & Indexing Cepat**: Memindai seluruh subfolder secara non-blocking dengan `os.scandir` + background worker, otomatis mengabaikan berkas sistem/metadata (`._*`, `.DS_Store`, `__MACOSX`, dll.), dan mendukung pembatalan serta pindai ulang.
- **Mesin Pencarian O(1)**: Mencari ribuan nama file dalam hitungan milidetik — mendukung nama dengan atau tanpa ekstensi, tidak peka huruf besar/kecil, toleran tanda baca/kutip/path, dan otomatis memisahkan hasil **Ditemukan**, **Duplikat**, serta **Tidak Ditemukan**.
- **Galeri Foto Virtualized & Thumbnail Cache**: Grid responsif berbasis `QListView` + `QStyledItemDelegate` yang tetap ringan untuk ribuan foto, didukung cache thumbnail 2-tingkat (LRU memori + disk cache) dengan koreksi rotasi EXIF otomatis.
- **Pratinjau Resolusi Tinggi (Lightbox) & Multi-Select**: Klik satu kali untuk memilih foto, `Shift+Klik` untuk memilih rentang, klik ganda atau `Enter` untuk membuka pratinjau dengan zoom (`+`/`-`/`0`), navigasi `←`/`→`, dan tombol pilih cepat (`Spasi`).
- **Daftar Tidak Ditemukan**: Rangkuman nama file yang tidak tersedia lengkap dengan tombol **Salin Daftar** ke clipboard dan **Ekspor ke TXT**.
- **Penyalinan Foto Aman**: Membuat folder baru dan menyalin foto terpilih menggunakan `shutil.copy2` di background thread dengan progress bar, proteksi file asli, pilihan struktur subfolder, serta penanganan konflik (**Ganti nama otomatis**, **Lewati**, atau **Timpa**).
- **Tema Light Mode & Dark Mode**: Tampilan modern minimalis dengan preferensi persisten lintas sesi.

## Instalasi & Menjalankan

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

### macOS (Terminal)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 main.py
```

## Menjalankan Pengujian

```bash
python3 -m unittest discover -s tests -v
```

## Build Aplikasi macOS (`.app` & `.dmg`)

```bash
./build/macos/build_macos.sh
```

Hasil build akan tersimpan di folder `dist/`:
- `dist/HISTORYS.ID.app` — aplikasi macOS siap pakai
- `dist/HISTORYS.ID-0.1.0-macOS.dmg` — installer DMG (*drag & drop* ke `Applications`)

## Build Aplikasi Windows (`.exe`)

Jalankan di **Windows 10/11 (PowerShell)**:

```powershell
powershell -ExecutionPolicy Bypass -File .\build\windows\build_windows.ps1
```

Hasil build akan tersimpan di `dist\HISTORYS.ID.exe`.  
*(Tersedia juga GitHub Actions workflow `.github/workflows/release.yml` untuk membangun `.exe` dan `.dmg` otomatis di runner Windows & macOS.)*

## Status Pengembangan

- [x] **Tahap 1 — Fondasi dan Desain**: Struktur modular, konfigurasi PySide6 lintas platform, jendela utama 2-kolom, sistem tema Light Mode & Dark Mode, dan dialog pengaturan.
- [x] **Tahap 2 — Pemindaian Folder**: Pemilihan folder, pemindaian rekursif asinkron, dan indexing O(1) nama file.
- [x] **Tahap 3 — Mesin Pencarian**: Pencarian cepat O(1), hasil ditemukan, tidak ditemukan (salin & ekspor TXT), dan deteksi duplikat.
- [x] **Tahap 4 — Galeri Foto**: Thumbnail caching (memori + disk + EXIF), virtual grid, preview lightbox, dan multi-select.
- [x] **Tahap 5 — Pengelolaan Foto**: Pembuatan folder baru, penyalinan aman di background, progress bar, dan penanganan konflik.
- [x] **Tahap 6 — Packaging & Distribusi (macOS)**: Build paket rilis macOS (`HISTORYS.ID.app` dan `HISTORYS.ID-0.1.0-macOS.dmg`) terverifikasi.
