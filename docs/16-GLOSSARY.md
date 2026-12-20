# Glossary & Terminology — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.1 | Reviewed | 2026-12-19 | Rahadian Hadi |

Glosarium ini menyatukan seluruh istilah yang digunakan dalam desain, antarmuka pengguna, kode sumber, dan ekosistem pendukung `radian-kit` agar developer, kontributor open-source, dan AI coding agent memakai bahasa yang sama.

## 1. Perbedaan Base vs Komponen
- **Base / Template Utama (`template`):** Kerangka fondasi proyek (hanya dipilih **1 kali** saat proyek baru dibuat). Mencakup struktur folder, `pyproject.toml`, settings berlapis (`base/dev/prod/test`), konfigurasi database, Docker, `pytest`, serta dua titik registrasi terisolasi (`config/kit_apps.py` dan `config/kit_urls.py`).
- **Komponen / Objek Kit (`package`, `ui-copy`, `command`, `utility`):** Modul satuan yang dipasang di atas Base—jumlahnya bisa banyak dan dapat ditambah, dicabut, atau diperbarui kapan saja bahkan setelah proyek berjalan.

## 2. Istilah Inti Produk & UX

| Istilah | Arti Sederhana |
|---|---|
| **Base / Template Utama** | Kerangka fondasi proyek (1 per proyek) yang dipakai untuk memulai proyek baru. |
| **Komponen / Objek Kit** | Modul satuan (fitur, halaman UI, perintah, utilitas) yang dapat dipasang/dicabut secara *plug-and-play*. |
| **Visual Board / Canvas** | Papan visual di aplikasi desktop lokal untuk merakit proyek dengan *drag-and-drop* kartu objek. |
| **Preset 1-Klik** | Lihat **Preset** di bagian 2a. |
| **Multi-Workspace & Namespace** | Pemisahan ruang koleksi objek (`@local`, `@official`, `@community-x`) agar karya developer lain tidak bentrok nama. Penjelasan lengkap di bagian 2a. |
| **Label Kepercayaan** | Tanda asal objek di UI: *Milik Saya*, *Resmi*, atau *Komunitas*. |
| **Paket Terkelola (`package`)** | Komponen backend yang dipasang sebagai paket Python via `uv` sehingga mudah di-upgrade terpusat. |
| **Salin-Milik (`ui-copy`)** | Komponen halaman/UI yang filenya disalin langsung ke proyek agar bebas diubah sesuai kebutuhan desain. |
| **Resep Proyek (`kit.yaml`)** | File daftar Template Utama, komponen, dan parameter proyek yang sinkron 2-arah antara Visual Board, CLI, dan AI. |
| **Lockfile (`kit.lock.toml`)** | Catatan jejak versi pasti, asal workspace, dan sidik jari file (*checksum*) yang terpasang di proyek target. |
| **Pratinjau Perubahan (Dry-Run)** | Layar simulasi yang menunjukkan apa saja yang akan ditambah/diubah sebelum satu file pun ditulis. |
| **Periksa Proyek (`verify`)** | Pengecekan kesehatan proyek: apakah file salinan berubah, env var lengkap, dan wiring sesuai. |
| **Sudah Diubah Lokal (*Dirty*)** | Status file salinan UI yang sudah diedit manual sehingga tidak akan ditimpa diam-diam saat upgrade. |
| **Pertahankan Versi Saya (*Eject*)** | Melepas file tertentu dari pelacakan upgrade agar kustomisasi lokal aman selamanya. |
| **Auto-Harvest** | Menarik fitur atau halaman bagus dari proyek yang sedang berjalan menjadi komponen baru di katalog pribadi (v0.3). |
| **Progressive Disclosure** | Prinsip UX 2 lapis: layar utama memakai bahasa manusia yang bersih, detail teknis dibuka lewat 1 klik. |
| **Zero Lock-In (`detach`)** | Jaminan bahwa proyek Django tetap berjalan 100% normal meski berhenti memakai `radian-kit`. |

## 2a. Katalog, Workspace, Objek, dan Preset (cara kerja)

Alur singkatnya: **Workspace** (folder di disk) berisi **Objek** → radian-kit mengindeks semuanya ke **Katalog** di `state.db` → Anda memilih objek atau **Preset** untuk merakit proyek.

| Istilah | Arti Sederhana |
|---|---|
| **Workspace** | Folder (atau repo Git) berisi kumpulan objek. Didaftarkan dengan `kit workspace add <folder>`. Contoh: folder `catalog/official` di repo radian-kit. |
| **Namespace** | Nama pendek sebuah workspace, ditulis `@nama` (`@official`, `@local`, `@komunitas-x`). Dua workspace boleh punya objek bernama sama karena ref lengkapnya berbeda: `@official/auth` dan `@local/auth`. |
| **Objek** | Satu paket siap pasang berupa subfolder: berkas `kit-object.yaml` (judul, ringkasan, prasyarat, parameter, daftar berkas) plus folder `files/` atau `template/` berisi kodenya. Tipenya: `template`, `package`, `ui-copy`, `command`, `utility`. |
| **Katalog** | Daftar gabungan semua objek dari semua workspace terdaftar. Hanya indeks di `state.db`; objek aslinya tetap di folder workspace. |
| **Sinkronkan (`workspace sync`)** | Memuat ulang indeks katalog dari folder workspace. Jalankan setelah mengubah `kit-object.yaml` atau berkas objek. |
| **Ref objek** | Alamat objek: `@namespace/slug` atau `@namespace/slug@versi`. Slug saja diterima bila tidak ambigu. |
| **Tingkat Kepercayaan** | `Resmi` (@official), `Milik Saya` (@local), `Komunitas` (pihak lain; hook memerlukan persetujuan `--approve-hooks`). |
| **Preset** | Paket bernama berisi Template Utama + komponen awal, mis. `django` = `django-web` + Dasa UI + login + modal CRUD + toast + audit + just. Dipakai dengan `kit init . --preset django`. Preset bawaan ada di kode; preset buatan sendiri disimpan di `presets.json` di samping `state.db` dan dapat dikelola di UI (Pengaturan & AI). |
| **Pratinjau DESIGN.md** | Menampilkan token desain (warna, tipografi, spasi) yang dibawa sebuah objek UI dan akan digabung ke `DESIGN.md` proyek saat dipasang. Hanya objek yang membawa token desain yang memilikinya. |
| **`DESIGN.md` terkelola** | `DESIGN.md` proyek berisi blok yang dibangkitkan radian-kit (`radian-kit:design:begin/end`). Catatan sendiri ditulis di luar blok. |
| **`state.db`** | Database lokal global (`~/.radian-kit/state.db`): daftar workspace, katalog, daftar proyek, dan riwayat audit. Dipakai bersama oleh CLI, Visual Board, dan MCP. |
| **Folder repo vs folder proyek** | Folder repo radian-kit hanya dipakai untuk memasang dan mengambil katalog. Folder proyek (mis. `C:\kerja\proyek-saya`) dibuat oleh `kit init` dan tempat kerja sehari-hari. |
| **`kit`** | Singkatan perintah `radian-kit` (program yang sama). |
| **Mengubah objek** | Lewat berkasnya, bukan lewat UI. Salin objek ke workspace `@local`, ubah `kit-object.yaml` atau `files/`, lalu Sinkronkan. Jangan mengubah `@official` langsung. |

## 3. Istilah Teknis Arsitektur & Keamanan

| Istilah | Arti Sederhana |
|---|---|
| **Manifest Deklaratif (`kit-object.yaml`)** | Kartu aturan objek yang hanya menyatakan daftar file, paket, dan wiring—tanpa menjalankan skrip shell tersembunyi. |
| **Isolated Wiring / Managed Registry** | Pemisahan pendaftaran app & URL Django ke `config/kit_apps.py` dan `config/kit_urls.py` agar `settings.py` utama tidak disentuh. |
| **Dependency & Conflict Resolver** | Mesin pengecek otomatis sebelum pemasangan untuk mendeteksi prasyarat yang kurang atau bentrok rute/versi. |
| **Checksum SHA-256** | Sidik jari kriptografis tiap file untuk mendeteksi perubahan sekecil apa pun secara akurat. |
| **Path Traversal** | Celah keamanan saat paket mencoba menulis file keluar folder proyek (`../../`); diblokir otomatis di skema. |
| **Supply-Chain Security** | Perlindungan agar kode/paket dari pihak ketiga (komunitas) tidak membahayakan mesin lokal developer. |
| **Pre-Flight Compatibility Check** | Pengecekan kecocokan versi Python/Django dan konflik file sebelum menjalankan upgrade (v0.2). |
| **3-Way Merge** | Penggabungan cerdas antara versi lama, editan lokal developer, dan versi baru saat upgrade (v0.3). |
| **Git-Aware Rollback** | Pembatalan perubahan kit dengan memanfaatkan kondisi Git bersih/snapshot agar proyek selalu bisa pulih (v0.2). |
| **SQLite WAL Mode** | Mode database lokal (*Write-Ahead Logging*) agar CLI, UI desktop, dan MCP bisa membaca/menulis bersamaan tanpa macet. |
| **Delimiter `[[ ... ]]`** | Penanda variabel khusus pada file `ui-copy` agar tidak bentrok dengan sintaks `{{ ... }}` milik Django Template. |

## 4. Istilah Ekosistem Pendukung (Django, Tooling & AI)

| Istilah | Arti Sederhana |
|---|---|
| **Copier** | Alat *scaffolding* proyek yang mendukung pembaruan template ke proyek lama (`copier update`). |
| **`uv` / `uv tool`** | Manajer paket & environment Python super cepat; `uv tool install` memasang aplikasi CLI/desktop secara global dan terisolasi. |
| **`pywebview`** | Pembungkus ringan untuk menampilkan antarmuka web lokal sebagai jendela aplikasi desktop mandiri memakai webview bawaan OS. |
| **Pydantic v2** | Pustaka Python untuk memvalidasi struktur data dan aturan skema manifest secara ketat. |
| **Django-Cotton** | Pustaka komponen template Django bergaya tag HTML (`<c-nama-komponen>`) yang mendukung *slot*. |
| **HTMX** | Pustaka ringan untuk membuat halaman Django terasa interaktif (modal, live search, toast) tanpa SPA JavaScript berat. |
| **Dasa UI v3** | Design system dengan token warna, tipografi, tema terang/gelap, dan kepadatan (*density*) yang dipakai di proyek ini. |
| **SemVer** | Format penomoran versi `MAJOR.MINOR.PATCH` (mis. `1.2.0`) untuk menandai *breaking change*, fitur baru, dan perbaikan bug. |
| **Greenfield vs Brownfield** | *Greenfield* = memulai proyek baru dari nol; *Brownfield* = menerapkan alat pada proyek lama yang sudah berjalan. |
| **MCP (Model Context Protocol)** | Protokol standar lokal agar AI coding agent dapat memanggil fungsi aplikasi (`radian-kit`) secara langsung dan terstruktur. |
| **Agent Skills / `AGENTS.md`** | Berkas panduan terstruktur yang dibaca AI coding agent agar mengikuti aturan dan katalog proyek. |
| **BYOK / Ollama / LiteLLM** | *BYOK* (*Bring Your Own Key*) = memakai API key AI milik sendiri; *Ollama/LiteLLM* = menjalankan model AI lokal di mesin sendiri. |
| **Dogfooding** | Memakai produk buatan sendiri di proyek nyata sebelum merilisnya ke publik untuk menemukan kekurangan lebih awal. |
