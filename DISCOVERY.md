# Discovery Brief — radian-kit

*Version: 0.4 | Status: Confirmed | Date: 2026-12-13 | Owner: Rahadian Hadi*

## Problem
Developer Django (beserta stack pendamping seperti HTMX, Django-Cotton, Dasa UI, Celery, Docker, dan `uv`) masih sering membangun proyek baru dari nol atau menyalin kode secara manual lintas proyek meski sudah memakai AI coding agent dan pustaka skill. Skill hanya menyimpan instruksi, bukan kode teruji; akibatnya struktur proyek tidak konsisten, aturan pakai tiap komponen tidak terdokumentasi secara mesin, dan tidak ada mekanisme aman untuk meng-upgrade, menambah, mencabut, atau mengaudit kesesuaian proyek terhadap standar kit.

## Users and Buyers
- **Users:** Developer Django (solo developer, tech lead, tim kecil) dan kontributor open-source yang merakit, memelihara, dan membagikan template, fitur, halaman UI, perintah, dan utilitas secara modular di mesin lokal (Windows/macOS/Linux).
- **Buyers / Model Rilis:** Open-source gratis untuk komunitas developer Django/AI (asumsi lisensi permisif MIT atau Apache-2.0).

## Core Value
Sebuah **visual project composer & lifecycle manager lokal** (CLI + jendela desktop lokal ringan berbasis Visual Board/Canvas *drag-and-drop*) yang menyembunyikan kerumitan teknis di balik antarmuka sederhana dan menyenangkan. Seluruh objek kit diatur oleh kontrak manifest terstandar—mulai dari memilih template utama, merakit objek ke proyek target dengan preview diff & audit transparan, verifikasi kesesuaian, tambah/cabut/upgrade berbasis pengecekan kompatibilitas lintas workspace open-source, hingga kolaborasi dua arah dengan AI coding agent melalui MCP lokal dan Agent Skills.

## Constraints
- **Tim & Kapasitas:** 1 developer inti dibantu AI coding agent *(asumsi)*; rilis dipecah 3 fase (v0.1, v0.2, v0.3).
- **Lingkungan Eksekusi:** Local-first di notebook/desktop (Windows/macOS/Linux), terdistribusi sebagai satu paket via `uv tool install` dengan jendela UI lokal (`pywebview` / app-mode ke `127.0.0.1`).
- **Isolasi Open-Source:** Mendukung multi-workspace / namespace (*Milik Saya*, *Resmi*, *Komunitas*) agar objek dari developer lain tidak bentrok dan aman (manifest deklaratif secara default).
- **Prinsip UX:** Progressive Disclosure 2 lapis—permukaan default bebas jargon teknis berbelit; detail teknis (diff kode, checksum, log audit, perintah CLI) tersedia 1 klik di panel detail.
- **Biaya Operasional:** Rp 0 untuk server pengguna; distribusi kit melalui Git repository/registry.

## Anti-goals
- Bukan layanan cloud/SaaS multi-tenant yang menyimpan kode pengguna di server terpusat.
- Bukan pengganti IDE penuh, Git client umum, atau package registry publik seperti PyPI.
- Bukan generator kode berbasis AI semata; semua eksekusi file, lockfile, wiring, dan audit harus deterministik dan dapat direproduksi.
- Bukan dukungan multi-bahasa pemrograman generik (Node/Go/PHP) pada v0.1—fokus tajam pada ekosistem Django terlebih dahulu.

## Assumptions
- **Nama kerja sementara:** `radian-kit` *(verifikasi: konfirmasi nama resmi sebelum rilis publik)*.
- **Kapasitas tim:** 1 developer inti *(verifikasi: sesuaikan estimasi bila ada kontributor tambahan)*.
- **Lisensi open-source:** MIT atau Apache-2.0 *(verifikasi: tetapkan sebelum rilis repo publik)*.
- **Penyimpanan lokal:** Filesystem (manifest YAML/TOML + `kit.lock.toml` di proyek target) + SQLite lokal untuk indeks katalog dan audit log.
