# Product Requirements Document (PRD) — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

## Scope

### In-Scope (Berdasarkan Phased Roadmap D-01)
- **Fase 1 (v0.1 — MVP):** Manajemen multi-workspace, kontrak manifest objek terstandar, pemilihan beberapa Template Utama, pemasangan 3 jenis objek (paket fitur, halaman/komponen UI salin-milik, perintah/utilitas), Visual Board lokal sederhana (*drag kartu* + *Preset 1-klik* + sinkronisasi 2-arah ke file resep), Dry-Run Diff Preview, isolasi pendaftaran konfigurasi proyek target, lockfile + catatan audit lokal, verifikasi proyek (`verify`), serta konektor AI lokal dasar + sinkronisasi panduan AI.
- **Fase 2 (v0.2 — Lifecycle & Komunitas):** Upgrade objek berbasis pengecekan kompatibilitas, deteksi modifikasi lokal + *eject/pin*, *Git-aware safety check & rollback*, serta validator sandbox bagi kontributor open-source.
- **Fase 3 (v0.3 — Reverse Loop & AI Penuh):** Ekstraksi otomatis (*Auto-Harvest*) fitur dari proyek lama berbantuan AI, bantuan *3-way merge* AI pada konflik upgrade, Visual Canvas *node-graph* penuh, dan pembuatan laporan audit naratif oleh AI.

### Out-of-Scope
- Hosting kode proyek di cloud atau manajemen akun multi-tenant terpusat.
- Eksekusi skrip instalasi sewenang-wenang dari paket komunitas tanpa persetujuan eksplisit pengguna.
- Dukungan bahasa pemrograman di luar ekosistem target utama pada rilis v0.1–v0.2.

## Functional Requirements

| ID | Modul | Deskripsi Kebutuhan | Prioritas (MoSCoW) | Fase |
|---|---|---|---|---|
| FR-01 | Multi-Workspace | Mengelola minimal 3 ruang kerja terpisah (*Milik Saya*, *Resmi*, *Komunitas*) ber-namespace unik sehingga objek dari developer lain tidak bentrok nama/versi, lengkap dengan label tingkat kepercayaan. | Must | v0.1 |
| FR-02 | Kontrak Objek | Setiap objek kit wajib mendefinisikan aturan deklaratif: jenis objek, deskripsi bahasa manusia, cara instal, cara pakai, parameter, prasyarat dependensi, dan kompatibilitas stack. | Must | v0.1 |
| FR-03 | Multi-Template Utama | Mendukung lebih dari satu Template Utama sebagai fondasi proyek target, beserta parameterisasi saat inisialisasi proyek baru. | Must | v0.1 |
| FR-04 | Visual Board & Resep | Menyediakan antarmuka desktop lokal sederhana untuk menyusun proyek via *drag-and-drop* kartu objek atau Preset 1-klik, tersinkronisasi 2-arah dengan file resep proyek dan perintah CLI. | Must | v0.1 |
| FR-05 | Dependency & Conflict Resolver | Mendeteksi prasyarat objek yang belum terpasang, menawarkan pemasangan otomatis, dan memblokir konflik (bentrok nama, rute, atau versi stack) sebelum eksekusi. | Must | v0.1 |
| FR-06 | Dry-Run Preview & Audit | Menampilkan ringkasan perubahan yang mudah dibaca (dan diff kode di panel detail) sebelum menulis ke proyek target, lalu mencatat setiap aksi ke lockfile proyek dan riwayat audit lokal. | Must | v0.1 |
| FR-07 | Isolasi Wiring Proyek | Mendaftarkan fitur/rute objek ke file registrasi terisolasi pada proyek target tanpa menyunting file konfigurasi inti milik developer secara langsung. | Must | v0.1 |
| FR-08 | Mutasi Objek & Verifikasi | Memungkinkan tambah/cabut objek setelah proyek berjalan, serta verifikasi kesesuaian proyek (checksum file, kontrak variabel lingkungan, wiring, dan versi) dengan status bahasa manusia. | Must | v0.1 |
| FR-09 | Konektor AI & Skills | Menyediakan antarmuka lokal terstruktur agar AI coding agent dapat mencari katalog, memasang objek, dan memverifikasi proyek, serta menyinkronkan file panduan proyek untuk AI. | Must | v0.1 |
| FR-10 | Upgrade & Kompatibilitas | Memperbarui objek terpasang ke versi baru setelah menjalankan *pre-flight compatibility check* (versi stack, dependensi, dan deteksi file lokal yang telah diubah). | Should | v0.2 |
| FR-11 | Eject & Git Rollback | Memungkinkan developer melepas file salinan UI dari pelacakan kit (*eject*) agar tidak tertimpa, serta membatalkan operasi mutasi lewat *Git-aware rollback* satu perintah. | Should | v0.2 |
| FR-12 | Kit Validator Sandbox | Menyediakan perintah validasi otomatis bagi kontributor untuk memeriksa skema manifest, keamanan deklaratif, dan simulasi pemasangan ke proyek kosong. | Should | v0.2 |
| FR-13 | Auto-Harvest AI | Membantu mengekstrak fitur, halaman, atau fungsi dari proyek berjalan menjadi draf objek kit baru lengkap dengan aturan manifestnya untuk masuk ke workspace pribadi. | Could | v0.3 |
| FR-14 | AI Merge & Laporan Audit | Menggunakan AI untuk membantu resolusi konflik file lokal saat upgrade (*3-way merge*) dan merangkum log audit/kesehatan proyek menjadi laporan naratif siap bagikan. | Could | v0.3 |

## Non-functional Requirements

| Kategori | Target Terukur | Asal / Dasar |
|---|---|---|
| Kesederhanaan UX | Tugas umum (buat proyek dari preset + tambah 2 fitur) selesai dalam kurang dari 5 klik tanpa wajib membaca istilah teknis. | Prinsip UX inti (D-06) |
| Kecepatan Lokal | Waktu buka UI lokal kurang dari 2 detik; operasi `verify` pada proyek berukuran hingga 50 objek selesai dalam kurang dari 3 detik *(asumsi mesin laptop standar SSD)*. | Kenyamanan penggunaan harian |
| Determinisme | Eksekusi resep `kit.yaml` yang sama pada versi workspace sama menghasilkan struktur file dan checksum identik 100%. | Prinsip deterministik dulu (D-05) |
| Keamanan Lokal | 0 eksekusi skrip shell otomatis dari workspace komunitas tanpa persetujuan eksplisit pengguna; 0 rahasia/nilai `.env` disimpan di katalog atau log audit. | Mitigasi supply-chain (D-04) |
| Portabilitas | Berjalan di Windows 11, macOS, dan Linux dengan satu perintah instalasi tanpa server database eksternal. | Target komunitas open-source (D-02) |

## Edge Cases
1. **File UI sudah diedit manual oleh developer lalu terjadi upgrade:** Checksum tidak cocok; sistem menandai file sebagai *"Sudah diubah lokal"*, tidak menimpa diam-diam, dan menawarkan opsi *Pertahankan Versi Lokal (Eject)*, *Lihat Perbedaan*, atau *Timpa*.
2. **Working tree Git proyek target kotor saat akan upgrade/cabut objek:** Sistem memberi peringatan ramah sebelum eksekusi dan menyarankan *commit*/simpan perubahan dulu agar fitur rollback tetap aman.
3. **Dua workspace memiliki objek dengan nama slug sama (mis. `auth`):** Sistem membedakan mutlak lewat namespace (`@local/auth` vs `@community-x/auth`) dan mencegah keduanya mengklaim rute atau tabel yang sama lewat Conflict Resolver.
4. **Koneksi internet mati (offline):** Seluruh operasi terhadap workspace lokal, cache katalog, Visual Board, `verify`, dan model AI lokal tetap berjalan penuh; hanya sinkronisasi repo remote yang memberi pesan status offline secara ramah.
5. **Kegagalan di tengah proses pemasangan objek:** Karena operasi menulis didahului *dry-run* dan dicatat per langkah, sistem membersihkan perubahan parsial atau mengembalikan snapshot terakhir agar proyek tidak berada dalam kondisi rusak separuh.
