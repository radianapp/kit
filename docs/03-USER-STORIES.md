# User Stories — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

## Actors
- **Developer:** Pengguna utama yang merakit, memverifikasi, memelihara, dan memutakhirkan proyek target di mesin lokal.
- **Kontributor Kit:** Developer open-source yang membuat dan membagikan objek kit di workspace terpisah.
- **AI Coding Agent:** Agen pemrograman eksternal yang berinteraksi dengan mesin kit lewat konektor lokal dan file panduan proyek.

## Epics
- **EP-01:** Multi-Workspace & Katalog Objek Terstandar (`v0.1`)
- **EP-02:** Visual Composer, Preview Transparan & Pemasangan Aman (`v0.1`)
- **EP-03:** Verifikasi Proyek, Mutasi Pasca-Rilis & Integrasi AI (`v0.1`)
- **EP-04:** Lifecycle Upgrade, Rollback & Validasi Kontributor (`v0.2`)
- **EP-05:** Auto-Harvest & Co-Pilot Laporan AI (`v0.3`)

## Stories

### US-01 — Mengelola Workspace Terpisah (FR-01)
**Sebagai** Developer, **saya ingin** menambahkan dan memisahkan workspace pribadi, resmi, dan komunitas dengan namespace masing-masing **agar** objek buatan developer lain tidak pernah bentrok dengan koleksi saya.
- **Given** saya sudah memiliki objek `@local/auth`,
- **When** saya menambahkan repo komunitas yang juga memiliki objek bernama `auth`,
- **Then** sistem menyimpannya sebagai `@community-x/auth` dengan label kepercayaan *Komunitas* tanpa menimpa `@local/auth`.

### US-02 — Membaca Kartu Aturan Objek (FR-02)
**Sebagai** Developer, **saya ingin** melihat penjelasan sederhana setiap objek (fungsi, cara pakai, parameter, dan kecocokan stack) di UI maupun CLI **agar** saya langsung paham cara memakainya tanpa membongkar kode sumbernya.
- **Given** sebuah objek memiliki manifest `kit-object.yaml` yang valid,
- **When** saya mengklik kartu objek tersebut di Visual Board atau menjalankan perintah `info`,
- **Then** tampil ringkasan bahasa manusia, daftar parameter wajib/opsional, prasyarat objek lain, dan contoh pemakaian.

### US-03 — Memilih Template Utama (FR-03)
**Sebagai** Developer, **saya ingin** memilih satu dari beberapa Template Utama saat memulai proyek baru **agar** fondasi proyek langsung sesuai jenis aplikasi yang saya bangun.
- **Given** terdapat minimal 2 Template Utama di katalog (mis. *Web App Dasar* dan *API Service*),
- **When** saya memilih salah satunya dan mengisi nama proyek serta parameter dasar,
- **Then** sistem menyiapkan rencana kerangka proyek berdasarkan template terpilih dan mencatatnya di resep proyek.

### US-04 — Merakit Proyek di Visual Board & Sinkron ke Resep (FR-04)
**Sebagai** Developer, **saya ingin** menarik kartu fitur/halaman UI ke Visual Board atau memilih Preset 1-klik **agar** menyusun proyek terasa cepat dan menyenangkan tanpa menghafal sintaks CLI.
- **Given** saya membuka layar Visual Board untuk proyek baru,
- **When** saya menarik kartu objek atau memilih Preset 1-klik,
- **Then** papan menampilkan susunan objek secara visual dan file resep `kit.yaml` diperbarui otomatis agar identik dengan perintah CLI.

### US-05 — Deteksi Prasyarat & Konflik Otomatis (FR-05)
**Sebagai** Developer, **saya ingin** sistem otomatis mendeteksi dependensi yang kurang atau konflik antar objek sebelum pemasangan **agar** proyek tidak rusak di tengah jalan.
- **Given** objek `invoice` mensyaratkan objek `auth-org` yang belum dipilih,
- **When** saya menambahkan `invoice` ke Visual Board atau CLI,
- **Then** sistem menampilkan notifikasi ramah untuk menambahkan `auth-org` secara otomatis dan memblokir tombol *Pasang* jika masih ada konflik tak terselesaikan.

### US-06 — Preview Perubahan & Catatan Audit (FR-06)
**Sebagai** Developer, **saya ingin** melihat daftar perubahan sebelum diterapkan dan menyimpan jejak audit otomatis **agar** saya tahu pasti apa yang masuk ke proyek saya.
- **Given** susunan objek sudah lolos cek kecocokan,
- **When** saya menekan *Terapkan*,
- **Then** sistem menampilkan ringkasan bahasa manusia (dan diff baris kode di panel *Lihat Detail*) terlebih dahulu; setelah dikonfirmasi, sistem memasang objek, menulis `kit.lock.toml` beserta checksum, dan mencatat riwayat ke log audit lokal.

### US-07 — Pemasangan Terisolasi Tanpa Merusak Konfigurasi Utama (FR-07)
**Sebagai** Developer, **saya ingin** pemasangan fitur mendaftarkan aplikasi dan rutenya di file registry khusus **agar** kustomisasi saya di file konfigurasi utama tidak pernah rusak.
- **Given** proyek target dibuat dari Template Utama yang memiliki file registry terisolasi,
- **When** saya memasang atau mencabut objek fitur,
- **Then** hanya file registry khusus yang diperbarui dan file konfigurasi utama milik saya tidak berubah.

### US-08 — Menambah/Mencabut Objek & Verifikasi Kesehatan Proyek (FR-08)
**Sebagai** Developer, **saya ingin** tetap bisa menambah/mencabut objek setelah proyek berjalan dan menekan *Periksa Proyek* **agar** saya tahu apakah proyek masih sesuai standar kit dan siap dijalankan.
- **Given** sebuah proyek target sudah berjalan selama beberapa minggu,
- **When** saya menjalankan *Periksa Proyek* (`verify`),
- **Then** sistem menampilkan status ramah (*Siap Dipakai* / *Ada Perubahan Lokal* / *Variabel Lingkungan Kurang*) beserta daftar item spesifik di panel detail.

### US-09 — Kolaborasi AI Coding Agent Lewat Konektor Lokal (FR-09)
**Sebagai** AI Coding Agent, **saya ingin** mengakses katalog objek, memasang objek, dan menjalankan verifikasi lewat konektor lokal **agar** saya menggunakan komponen teruji alih-alih menulis ulang dari nol.
- **Given** proyek target memiliki panduan AI yang tersinkronisasi dan konektor lokal aktif,
- **When** developer meminta AI menambahkan fitur yang tersedia di katalog,
- **Then** AI menemukan objek lewat pencarian katalog, mengajukan pemasangan deterministik, dan menjalankan verifikasi sebelum melapor selesai.

### US-10 — Upgrade Objek dengan Pengecekan Kompatibilitas (FR-10)
**Sebagai** Developer, **saya ingin** memperbarui objek terpasang ke versi lebih baru dengan cek kompatibilitas terlebih dahulu **agar** perbaikan bug dari kit dapat diterapkan tanpa merusak proyek berjalan.
- **Given** versi baru dari objek terpasang tersedia di workspace,
- **When** saya menekan *Cek Pembaruan*,
- **Then** sistem memeriksa kecocokan versi stack, dependensi, dan status modifikasi file lokal sebelum menawarkan tombol *Perbarui*.

### US-11 — Eject File Lokal & Rollback Aman (FR-11)
**Sebagai** Developer, **saya ingin** melepas file UI yang sudah saya ubah dari pelacakan kit (*eject*) dan membatalkan perubahan jika terjadi masalah **agar** saya bebas berkreasi tanpa takut kehilangan kode.
- **Given** file halaman UI telah dimodifikasi lokal dan status Git bersih sebelum mutasi,
- **When** saya memilih *Pertahankan Versi Lokal (Eject)* atau menjalankan *Rollback*,
- **Then** file yang di-eject tidak lagi disentuh saat upgrade berikutnya, dan perintah rollback mengembalikan proyek ke kondisi persis sebelum aksi terakhir.

### US-12 — Validasi Sandbox untuk Kontributor Kit (FR-12)
**Sebagai** Kontributor Kit, **saya ingin** menjalankan satu perintah validasi otomatis pada objek buatan saya **agar** saya yakin paket tersebut valid, aman, dan bisa dipasang di mesin developer lain.
- **Given** saya selesai membuat folder objek kit baru beserta manifestnya,
- **When** saya menjalankan perintah `validate`,
- **Then** sistem memeriksa kelengkapan skema, memastikan tidak ada rahasia atau skrip tak dideklarasikan, dan menguji pemasangannya pada proyek kosong sementara.

### US-13 — Auto-Harvest Fitur dari Proyek Lama (FR-13)
**Sebagai** Developer, **saya ingin** menarik fitur atau halaman bagus dari proyek berjalan menjadi objek kit baru dibantu AI **agar** katalog saya terus bertumbuh dari kerja nyata.
- **Given** saya memilih satu folder fitur di proyek aktif untuk di-harvest,
- **When** saya menjalankan alur *Harvest*,
- **Then** AI menyusun draf versi generik dan manifest `kit-object.yaml`, lalu saya dapat meninjau dan menyimpannya ke workspace *Milik Saya*.

### US-14 — Bantuan Merge & Laporan Audit Naratif oleh AI (FR-14)
**Sebagai** Developer, **saya ingin** mendapatkan bantuan resolusi konflik saat upgrade dan ringkasan laporan audit dalam bahasa yang rapi **agar** pemeliharaan banyak proyek tetap ringan.
- **Given** terdapat konflik file lokal saat upgrade atau riwayat audit proyek sudah terkumpul,
- **When** saya mengaktifkan bantuan AI pada konflik atau menekan *Buat Laporan*,
- **Then** AI menyajikan usulan penggabungan untuk saya setujui dan menyusun ringkasan kondisi proyek yang siap dibagikan.

## Traceability Matrix

| FR ID | Prioritas | User Story | Fase |
|---|---|---|---|
| FR-01 | Must | US-01 | v0.1 |
| FR-02 | Must | US-02 | v0.1 |
| FR-03 | Must | US-03 | v0.1 |
| FR-04 | Must | US-04 | v0.1 |
| FR-05 | Must | US-05 | v0.1 |
| FR-06 | Must | US-06 | v0.1 |
| FR-07 | Must | US-07 | v0.1 |
| FR-08 | Must | US-08 | v0.1 |
| FR-09 | Must | US-09 | v0.1 |
| FR-10 | Should | US-10 | v0.2 |
| FR-11 | Should | US-11 | v0.2 |
| FR-12 | Should | US-12 | v0.2 |
| FR-13 | Could | US-13 | v0.3 |
| FR-14 | Could | US-14 | v0.3 |
