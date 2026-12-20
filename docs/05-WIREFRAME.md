# Wireframe & UX Specification — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

## UX Principles (Bahasa Manusia & Progressive Disclosure)
Seluruh layar UI desktop lokal (`radian-kit ui`) berpegang pada prinsip **ADR-06**: menyembunyikan kerumitan teknis agar terasa sederhana dan menyenangkan dipakai harian, sambil tetap menyediakan kendali penuh lewat tombol **Lihat Detail**.

| Istilah Teknis (Di Balik Layar) | Label Ramah di Permukaan UI |
|---|---|
| `Copier base template` | **Template Utama** |
| `kit verify` / `kit doctor` | **Periksa Proyek** |
| `SHA-256 mismatch (dirty)` | **Sudah diubah lokal** |
| `Pre-flight compatibility check` | **Cek Kecocokan** |
| `Dry-run diff preview` | **Pratinjau Perubahan** |
| `Eject from lockfile` | **Pertahankan Versi Saya** |
| `Git-aware rollback` | **Batalkan Perubahan Terakhir** |

## Screens

### 1. Beranda Proyek (*Projects Home*)
- **Tujuan:** Melihat seluruh proyek lokal yang dikelola `radian-kit` beserta status kesehatannya sekilas, lalu membuat proyek baru atau membuka proyek berjalan.
- **Elemen Kunci (urutan prioritas):** Tombol utama **+ Proyek Baru**, daftar kartu proyek (nama, Template Utama, jumlah komponen, lencana status *Siap Dipakai* / *Ada Pembaruan* / *Perlu Diperiksa*), pencarian cepat, dan tombol **Periksa Semua**.
- **Empat State Wajib:**
  - *Empty:* Ilustrasi ringan + 2 tombol besar: **Buat Proyek Pertama** dan **Hubungkan Proyek yang Sudah Ada**.
  - *Loading:* Kartu *skeleton* ringan (kurang dari 300 ms saat membaca indeks SQLite lokal).
  - *Error:* Pesan ramah bila folder proyek sudah dipindah/dihapus (*"Folder proyek tidak ditemukan — pilih lokasi baru atau hapus dari daftar"*).
  - *Success:* Grid kartu proyek rapi dengan aksi 1-klik **Buka Papan Proyek** atau **Periksa Proyek**.

### 2. Visual Board & Canvas Perakitan (*Project Composer*)
- **Tujuan:** Merakit proyek baru maupun menambah/mengurangi objek pada proyek aktif secara visual lewat *drag-and-drop* kartu atau **Preset 1-klik** (sinkron 2-arah ke `kit.yaml`).
- **Elemen Kunci:**
  - *Panel Kiri (Katalog):* Filter Workspace (*Milik Saya*, *Resmi*, *Komunitas*), tab kategori (*Template Utama*, *Fitur*, *Halaman UI*, *Perintah*), dan pencarian cepat.
  - *Area Tengah (Papan Proyek / Canvas):* Slot **Template Utama** di atas, dikelilingi zona **Fitur Terpasang**, **Halaman & UI**, dan **Perintah Kerja** tempat kartu bisa di-drag masuk/keluar; tombol **Gunakan Preset** di pojok atas.
  - *Panel Kanan (Inspektor Kartu):* Penjelasan bahasa manusia tentang kartu yang diklik, form parameter sederhana, prasyarat yang otomatis ditambahkan, dan tautan **Lihat Detail Teknis**.
  - *Bar Bawah:* Ringkasan jumlah perubahan + tombol utama **Pratinjau & Terapkan**.
- **Empat State Wajib:**
  - *Empty:* Slot Template Utama menyorot pilihan 2–3 template siap pakai + tombol Preset 1-klik.
  - *Loading:* Indikator halus saat mengecek kecocokan (*Cek Kecocokan...*).
  - *Error:* Peringatan visual pada kartu yang bentrok (*"Fitur ini membutuhkan Autentikasi — klik untuk tambah otomatis"*); tombol Terapkan dinonaktifkan hingga konflik beres.
  - *Success:* Semua kartu bertanda hijau *Cocok* dan tombol **Pratinjau & Terapkan** aktif.

### 3. Modal Pratinjau Perubahan & Konfirmasi (*Dry-Run Preview*)
- **Tujuan:** Menjamin transparansi dan keamanan sebelum satu file pun ditulis ke proyek target.
- **Elemen Kunci:** Ringkasan bahasa manusia (*"3 fitur akan dipasang, 4 halaman UI akan disalin, 0 file utama diubah"*), peringatan khusus bila ada objek dari workspace *Komunitas*, panel lipat **Lihat Detail Kode (Diff)**, serta tombol **Terapkan Sekarang** dan **Batal**.
- **Empat State Wajib:**
  - *Empty:* Pesan *"Proyek Anda sudah sesuai dengan rancangan saat ini — tidak ada perubahan yang perlu diterapkan."*
  - *Loading:* Progress bar langkah demi langkah (*Menyiapkan kerangka → Memasang fitur → Mencatat audit*).
  - *Error:* Pesan kegagalan jelas + tombol **Pulihkan Kondisi Sebelumnya** jika proses terhenti di tengah jalan.
  - *Success:* Konfirmasi ceria + 2 aksi lanjut: **Buka Status Proyek** atau **Salin Perintah untuk AI Agent**.

### 4. Kesehatan Proyek, Pembaruan & Audit (*Project Health & Lifecycle*)
- **Tujuan:** Memverifikasi kesesuaian proyek terhadap kit, melihat riwayat audit, melakukan upgrade ber-cek kompatibilitas (v0.2), dan memicu *Auto-Harvest* / *Laporan AI* (v0.3).
- **Elemen Kunci:** Kartu skor kesehatan proyek, daftar objek terpasang beserta status (*Sesuai*, *Sudah diubah lokal*, *Ada versi baru*), daftar variabel lingkungan yang belum diisi, tab **Riwayat Audit**, serta tombol **Periksa Ulang**, **Perbarui** (v0.2), dan **Batalkan Perubahan Terakhir** (v0.2).
- **Empat State Wajib:**
  - *Empty:* Jika proyek baru saja diadopsi dan belum memiliki objek kit, tampilkan ajakan membuka Papan Proyek.
  - *Loading:* Status pemindaian berkas dan kecocokan versi.
  - *Error:* Peringatan jika *working tree* Git belum bersih sebelum upgrade/rollback (*"Simpan perubahan Git Anda dulu agar fitur pembatalan bekerja aman"*).
  - *Success:* Daftar lengkap status per objek dengan tombol aksi kontekstual (*Pertahankan Versi Saya*, *Lihat Perbedaan*, *Perbarui*).

### 5. Pengaturan Workspace & AI (*Workspaces & AI Settings*)
- **Tujuan:** Mengelola sumber katalog (*Milik Saya*, *Resmi*, *Komunitas*), mengatur konektor AI lokal/cloud (BYOK), dan menyalin konfigurasi MCP untuk AI coding agent.
- **Elemen Kunci:** Daftar workspace dengan tombol **Sinkronkan** dan lencana kepercayaan, form tambah repo Git komunitas, pilihan koneksi AI (*Ollama Lokal* / *API Key Pribadi* / *Matikan AI*), dan tombol 1-klik **Salin Pengaturan MCP**.
- **Empat State Wajib:**
  - *Empty:* Workspace *Milik Saya* otomatis dibuat lokal agar tidak pernah kosong.
  - *Loading:* Indikator sinkronisasi repositori Git.
  - *Error:* Pesan ramah bila offline atau URL repo tidak dapat diakses.
  - *Success:* Jumlah objek terindeks dan waktu sinkronisasi terakhir tampil jelas.

## Navigation
Navigasi sidebar kiri tipis dan konsisten dengan hanya **4 menu utama**:
1. **Proyek Saya** (Beranda & Kesehatan Proyek)
2. **Papan Perakitan** (Visual Board / Canvas proyek aktif)
3. **Katalog & Workspace** (Jelajah objek & sumber komunitas)
4. **Pengaturan & AI** (Koneksi AI, MCP, dan preferensi tema terang/gelap)

## Responsive
- **Desktop utama (`1280px` ke atas):** Tata letak 3 kolom penuh pada Visual Board (Katalog — Papan — Inspektor).
- **Layar notebook ringkas (`960px–1279px`):** Panel Inspektor menjadi laci geser (*slide-over drawer*) di sisi kanan saat kartu diklik agar area Papan tetap lega.
- **Layar sempit (kurang dari `960px`):** Sidebar menciut ke tombol menu, katalog dan papan berpindah lewat tab atas.

## Interaction and Endpoint Map
Seluruh endpoint berjalan lokal di `http://127.0.0.1:<port>` dengan token sesi acak pada header dan hanya memanggil *Core Service Layer* yang sama dengan CLI dan MCP:

| Interaksi UI | Endpoint Lokal | Perintah CLI Ekuivalen |
|---|---|---|
| Muat daftar proyek & status | `GET /api/projects` | `radian-kit projects list` |
| Jelajah katalog lintas workspace | `GET /api/catalog?workspace=&q=` | `radian-kit catalog search` |
| Drag kartu / pilih preset | `POST /api/projects/{id}/recipe` | Edit `kit.yaml` / `radian-kit add` |
| Pratinjau perubahan (Dry-Run) | `POST /api/projects/{id}/plan` | `radian-kit apply --dry-run` |
| Terapkan perubahan & catat audit | `POST /api/projects/{id}/apply` | `radian-kit apply` |
| Periksa kesehatan proyek | `POST /api/projects/{id}/verify` | `radian-kit verify` |
| Cek & jalankan pembaruan (v0.2) | `POST /api/projects/{id}/upgrade` | `radian-kit upgrade` |
| Batalkan perubahan terakhir (v0.2) | `POST /api/projects/{id}/rollback` | `radian-kit rollback` |
| Ekstrak fitur / buat laporan (v0.3) | `POST /api/projects/{id}/harvest` | `radian-kit harvest` |
