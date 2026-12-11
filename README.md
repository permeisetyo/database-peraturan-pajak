# Database Peraturan Pajak — pengecek & penerbit otomatis

Repositori ini menjalankan dua pekerjaan di GitHub Actions, tanpa server milik Anda:

1. **Cek peraturan baru** (setiap hari pukul 06.07 WIB) — membaca JDIH Kemenkeu, mengambil peraturan pajak dan bea masuk yang baru, mengunduh PDF-nya, memecahnya per pasal, mengusulkan topik, lalu menaruhnya di folder `inbox/` dengan status `tinjau` dan mengirim notifikasi ke Telegram/email Anda.
2. **Terbitkan** (otomatis setiap kali Anda menyetujui) — memasukkan peraturan yang disetujui ke database induk (`data/db_dasar.json`), lalu menerbitkan aplikasi + `db.json` + `versi.json` di GitHub Pages. Aplikasi yang dibuka dari alamat Pages mengecek `versi.json` di latar belakang dan memperbarui dirinya sendiri.

```
JDIH Kemenkeu ──(cek harian)──▶ inbox/pmk-80-2026/  ──(Anda: "status": "setuju")──▶ data/db_dasar.json ──▶ GitHub Pages
                                  meta.json, pasal.json                                                      index.html, db.json, versi.json
```

## Pemasangan (sekali saja, ±15 menit)

1. **Buat repositori baru** di GitHub, misalnya `database-peraturan-pajak`, lalu unggah semua isi folder ini (termasuk folder tersembunyi `.github`).
   - Gunakan repositori **publik**: GitHub Pages untuk repositori privat memerlukan paket berbayar. Isinya peraturan publik, jadi tidak ada data rahasia.
2. **Izinkan workflow menulis ke repositori:** *Settings → Actions → General → Workflow permissions →* pilih **Read and write permissions** → Save.
3. **Aktifkan GitHub Pages:** *Settings → Pages → Build and deployment → Source:* pilih **GitHub Actions**.
4. **Notifikasi Telegram** (disarankan):
   - Di Telegram, buka **@BotFather** → kirim `/newbot` → ikuti langkahnya → salin **token**.
   - Kirim pesan apa saja ke bot Anda, lalu buka `https://api.telegram.org/bot<TOKEN>/getUpdates` di browser dan salin angka `"chat":{"id": ...}`.
   - Di GitHub: *Settings → Secrets and variables → Actions → New repository secret*, tambahkan `TELEGRAM_TOKEN` dan `TELEGRAM_CHAT_ID`.
   - (Opsional) email: tambahkan `SMTP_HOST`, `SMTP_PORT` (465), `SMTP_USER`, `SMTP_PASS`, `EMAIL_KE`.
5. **Jalankan pertama kali:** tab *Actions → Cek peraturan baru → Run workflow*, centang **inisialisasi**. Skrip mencatat nomor PMK/PP/UU terakhir tahun ini tanpa mengisi inbox, lalu mengirim pesan "pemantauan aktif". Mulai besok, yang terbit di atas nomor itu akan dilaporkan.
6. **Terbitkan aplikasi:** *Actions → Terbitkan database & aplikasi → Run workflow*. Alamatnya muncul di hasil workflow, misalnya `https://<akun-anda>.github.io/database-peraturan-pajak/`.

## Pemakaian sehari-hari

- **Notifikasi masuk** → buka `inbox/<kode>/meta.json` di GitHub (ikon pensil untuk mengedit):
  - periksa `judul`, `relasi`, dan `topik` (daftar ID topik; lihat tabel di bawah), perbaiki bila perlu;
  - buka `pasal.json` untuk melihat hasil pemecahan pasal;
  - ubah `"status": "tinjau"` menjadi `"status": "setuju"` → *Commit changes*.
  - Workflow *Terbitkan* berjalan sendiri; folder pindah ke `arsip/` dan pengguna aplikasi mendapat versi baru.
- **Tidak relevan?** Hapus folder inbox-nya.
- **Ambil peraturan tertentu** (misalnya yang lama, atau yang terlewat): *Actions → Cek peraturan baru → Run workflow*, isi **kode** `PMK 168 TAHUN 2023`.

### ID topik

| Induk | Subtopik |
|---|---|
| PPh (1) | 11 PPh 21/26 · 12 PPh 22 · 13 PPh 23 · 14 PPh 4(2)/Final · 15 PPh 25/29 · 16 PPh Badan · 17 PPh OP · 18 PPh Final UMKM · 19 Tax Treaty/P3B |
| PPN & PPnBM (2) | 21 Tarif & DPP · 22 Faktur Pajak · 23 Fasilitas PPN · 24 PPnBM · 25 PPN PMSE |
| KUP (3) | 31 NPWP & PKP · 32 SPT · 33 Pembayaran & Bunga/Sanksi · 34 Pemeriksaan · 35 Keberatan & Banding · 36 Ketetapan (STP & SKP) · 37 Coretax |
| Penagihan (6) | 61 Surat Teguran · 62 Surat Paksa · 63 Penyitaan · 64 Lelang · 65 Pencegahan · 66 Penyanderaan |
| PBB (4) | 41 PBB-P5L · 42 PBB-P2 · 43 NJOP |
| Bea Masuk (7) | 71 Tarif & Klasifikasi (BTKI) · 72 Nilai Pabean · 73 Fasilitas Kepabeanan · 74 Barang Kiriman · 75 Pembebasan & Keringanan · 76 BM Tambahan |

## Isi repositori

| Berkas | Fungsi |
|---|---|
| `scripts/cek_harian.py` | Menebak alamat nomor berikutnya (`/dok/pmk-<n>-tahun-<tahun>`) sampai 6 nomor berturut-turut kosong. Nomor yang terlewat dicek ulang selama 90 hari. Jeda 3 detik antar-permintaan. |
| `scripts/jdih.py` | Membaca halaman detail JDIH Kemenkeu: judul, tanggal, tautan PDF, dan baris relasi ("Dokumen ini mencabut …", "Mengubah …", "Dicabut dengan …"). |
| `scripts/pecah_pasal.py` | Memecah teks PDF per pasal, termasuk peraturan perubahan (Pasal I angka n). Format sama dengan yang dibaca aplikasi. |
| `scripts/pecah_lampiran.py` | Memotong lampiran menjadi satu PDF per contoh formulir (mis. PMK 71/2026 → 82 formulir) dan merender tiap halamannya menjadi PNG kecil untuk pratinjau di aplikasi (WebView Android tidak bisa menampilkan PDF). Hasilnya di `lampiran/<kode>/` dan ikut terbit di GitHub Pages. Di aplikasi, mengetuk formulir langsung membukanya, dengan tombol Bagikan dan Unduh. |
| `scripts/topik.py` | Usulan topik dari kata kunci judul. Hanya usulan. |
| `scripts/terbitkan.py` | Menggabungkan yang disetujui, membuat `dist/db.json` dan `dist/versi.json`. |
| `scripts/notifikasi.py` | Telegram dan/atau email. |
| `data/db_dasar.json` | Database induk (format sama dengan impor di aplikasi). |
| `lampiran/` | PDF formulir per peraturan (contoh: `lampiran/pmk-71-2026/01.pdf` … `82.pdf`, beserta pratinjau `01-p1.png`, …). |
| `data/status_cek.json` | Nomor terakhir yang sudah dicek, dibuat otomatis. |
| `app/index.html` | Aplikasinya. Ubah berkas ini untuk memperbarui tampilan; workflow *Terbitkan* ikut berjalan. |
| `tests/` | Uji pemecah pasal (memakai PMK 71/2026) dan pembaca halaman JDIH. Jalankan `pip install pytest && pytest`. |

## Batasan yang perlu diketahui

- **Pembaca halaman JDIH disusun dari struktur halaman yang terlihat saat ini dan belum diuji langsung ke situsnya.** Bila JDIH mengubah tampilan, judul atau relasi bisa tidak terbaca. Skrip tidak diam saja: catatan peringatan muncul di notifikasi, dan HTML halaman yang gagal dibaca disimpan sebagai artefak workflow `html-gagal-dibaca` untuk diperbaiki.
- **Akses dari server luar negeri bisa diblokir.** GitHub Actions berjalan di pusat data luar negeri. Bila cek selalu gagal dengan kode 403, jalankan workflow di komputer/VPS di Indonesia sebagai *self-hosted runner* (*Settings → Actions → Runners*), tanpa mengubah skrip.
- **Hanya JDIH Kemenkeu (UU, PP, PMK).** PER dan SE Dirjen Pajak serta peraturan DJBC di luar PMK belum dipantau.
- **PDF hasil pindai** tidak bisa dipecah tanpa OCR; notifikasi akan menandainya.
- **Pemecah formulir** mengenali judul berhuruf kapital "CONTOH FORMAT …" di bagian atas halaman. Periksa jumlah formulir di notifikasi; bila ada yang terlewat atau tergabung, perbaiki `lampiran.json` di inbox sebelum menyetujui.
- **Bagikan** memakai menu berbagi bawaan ponsel (Web Share di browser, plugin Capacitor Share di APK). Di komputer yang tidak mendukungnya, formulir diunduh saja.
- **Lihat, bagikan, dan unduh formulir** hanya berfungsi di alamat GitHub Pages dan di APK (di APK memakai plugin Capacitor Filesystem & Share bila terpasang). Pratinjau di claude.ai memblokir unduhan.
- **Relasi dan status tetap perlu Anda periksa** sebelum menyetujui. Itulah gunanya tahap `tinjau`.
- **Penyimpanan di aplikasi** saat ini memakai localStorage (sekitar 5 MB). Cukup untuk ratusan peraturan dengan teks pasal; untuk ribuan, pindahkan ke IndexedDB/SQLite saat dibungkus APK.
