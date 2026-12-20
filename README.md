# radian-kit — Product & Architecture Blueprint

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.5 | Reviewed | 2026-12-13 | Rahadian Hadi |

> Situs proyek: **[kit.radian.web.id](https://kit.radian.web.id)** (sumber di `site/`, dideploy lewat GitHub Pages) · Repo: [github.com/radianapp/kit](https://github.com/radianapp/kit)

## Executive Summary
`radian-kit` adalah **visual project composer & lifecycle manager lokal (open-source)** yang **stack-agnostic di level Core** (dengan **Django** sebagai Stack Adapter perdana di v0.1, diikuti **FastAPI, Flutter, Next.js/React, dan Laravel**). Produk ini menyatukan **CLI deterministik** dan **aplikasi desktop lokal yang sederhana dan menyenangkan** agar proyek, fitur/app, halaman UI, perintah, dan fungsi utilitas lintas proyek dapat dirakit secara *plug-and-play*, diaudit secara transparan, diverifikasi kesesuaiannya, diperbarui dengan pengecekan kompatibilitas, serta dikolaborasikan dua arah bersama AI coding agent.

Seluruh kerumitan teknis (*lockfile*, *checksum*, *dependency graph*, *wiring*, *MCP*) disembunyikan di balik antarmuka bahasa manusia (*Progressive Disclosure* 2 lapis) dan tetap tersedia lewat satu klik detail teknis. Rancangan telah melalui stress-test (Fase 2) dengan verdict **`layak-dengan-syarat`** yang seluruh syaratnya telah diterapkan ke arsitektur dan roadmap 3 fase.

## Architecture Overview
Sistem dibangun sebagai **monolit modular lokal (*local-first*)** dengan satu *Core Engine* deterministik yang dipanggil seragam oleh tiga pintu masuk: **CLI**, **Visual Board/Canvas Desktop Lokal**, dan **MCP Server Lokal** untuk AI coding agent, lalu dihubungkan ke framework proyek melalui **Stack Adapter** tipis.

```text
[ Multi-Workspace Katalog: Milik Saya | Resmi | Komunitas ]
                          │
            (kit-object.yaml deklaratif v1.1)
                          ▼
   ┌───────────────────────────────────────────────────┐
   │             Pintu Masuk (Shared Core)             │
   │  Visual Board/Canvas  ↔  kit.yaml & CLI  ↔  MCP   │
   └─────────────────────────┬─────────────────────────┘
                             ▼
   [ Resolver & Cek Kompatibilitas ] → [ Preview Diff & Izin ]
                             ▼
   [ Stack Adapter: Django (v0.1) | FastAPI/Flutter (v0.2) | Next.js/Laravel (v0.3) ]
                             ▼
   [ Proyek Target + Isolated Registry + kit.lock.toml + Audit SQLite ]
                             │
           (v0.3: AI Auto-Harvest + Laporan Audit)
                             └───────────────► Katalog Milik Saya
```

Lihat versi interaktif di [`docs/10-WORKFLOW-DIAGRAM.html`](docs/10-WORKFLOW-DIAGRAM.html) dan prototipe Visual Board di [`docs/13-VISUAL-BOARD-PROTOTYPE.html`](docs/13-VISUAL-BOARD-PROTOTYPE.html).

## Tech Stack
Setiap pilihan teknologi di bawah merujuk pada keputusan resmi di [`docs/04-ADR.md`](docs/04-ADR.md) dan [`DECISIONS.md`](DECISIONS.md):

| Lapisan | Pilihan Utama | Rujukan ADR / Decision |
|---|---|---|
| Bahasa & Distribusi | Python 3.12+ didistribusikan via `uv tool install` (katalog `@official` ikut di wheel dan terdaftar otomatis) | ADR-01 |
| Antarmuka Desktop Lokal | Server lokal `127.0.0.1` + jendela desktop ringan (`pywebview` / app-mode) | ADR-01 |
| UI & Visual Board | HTML/CSS modern (Dasa UI v3), HTMX, Alpine.js + Canvas ringan | ADR-01, ADR-06 |
| CLI & Validasi Skema | Typer + Rich + Pydantic v2 (skema v1.1 stack-agnostic) | ADR-02, D-07 |
| Mesin Scaffold & Paket | Copier (template utama), Package Manager per Stack Adapter, Copy-Own Registry (UI) | ADR-02, D-07 |
| Isolasi Wiring Multi-Stack | Isolated Registry per stack (Django: `config/kit_apps.py` & `config/kit_urls.py`; lihat `17-STACK-ADAPTER-CONTRACT.md`) | ADR-03, D-07 |
| Keamanan & Multi-Workspace | Manifest deklaratif default + namespace (`@local`, `@official`, `@community`) + label kepercayaan | ADR-04 |
| Penyimpanan Lokal | Filesystem (`kit.yaml`, `kit.lock.toml`) + SQLite (indeks katalog & audit log) | ADR-02 |
| Konektor AI & Ekstensi | Local MCP Server (`stdio`), Agent Skills sync, LLM Connector & plugin `radian_kit.adapters` | ADR-05, D-07 |

## Phased Roadmap

### Fase 1 — v0.1 (MVP: Fondasi Plug-and-Play, StackAdapter Core & Visual Board)
- **Kriteria selesai:** Developer dapat memasang `radian-kit` via `uv tool`, mengelola multi-workspace (*Milik Saya*, *Resmi*, *Komunitas*), memilih 1 dari 2 Base Template Django (`django-web`, `django-api`) dengan kontrak `StackAdapter` & skema v1.1 sudah siap multi-stack, merakit 8 komponen Gelombang 1 lewat Visual Board (drag kartu + Preset 1-klik) atau CLI dengan Dry-Run Diff Preview, memasang objek secara deterministik dengan *registry wiring* terisolasi, memeriksa kesehatan proyek (`verify`), mencatat audit ke `kit.lock.toml` + SQLite, dan menghubungkan AI coding agent via 5 tool MCP lokal.

### Fase 2 — v0.2 (Lifecycle, Ekosistem Komunitas & Multi-Stack Pertama)
- **Kriteria selesai:** Target proyek dapat melakukan *upgrade* objek dengan *pre-flight compatibility check*, melakukan *eject/pin* untuk file UI yang dimodifikasi lokal, menjalankan *Git-aware rollback* satu perintah, melengkapi 8 komponen Gelombang 2, merilis **FastAPI Adapter** & **Flutter Adapter**, serta kontributor open-source dapat menguji objek kitnya lewat `validate` di sandbox proyek kosong.

### Fase 3 — v0.3 (Reverse Loop, AI Penuh & Ekosistem 5 Stack)
- **Kriteria selesai:** Fitur atau halaman dari proyek *vibe coding* lama dapat diekstrak menjadi draf objek kit baru lewat *Auto-Harvest* berbantuan AI, konflik file lokal saat upgrade dibantu *AI 3-way merge*, Visual Canvas ditingkatkan ke mode *node-graph* penuh, **Next.js/React Adapter** & **Laravel Adapter** tersedia bersama SDK plugin komunitas (`radian_kit.adapters`), dan laporan audit naratif dapat diekspor satu klik.

## Document Map

| # | Berkas | Ringkasan Isi | Status |
|---|---|---|---|
| 00 | `README.md` | Ringkasan eksekutif, arsitektur, stack, roadmap, open questions | Reviewed |
| - | `DISCOVERY.md` | Discovery Brief v0.4 yang telah dikonfirmasi | Confirmed |
| - | `DECISIONS.md` | Decision Log resmi (`D-01`–`D-07`) & verdict stress-test | Active |
| 01 | `docs/01-VISION-MISSION.md` | Visi, tesis pasar, persona, keberlanjutan open-source, anti-goals | Reviewed |
| 02 | `docs/02-PRD.md` | Scope 3 fase, FR (`FR-01`–`FR-14`), MoSCoW, NFR, edge cases | Reviewed |
| 03 | `docs/03-USER-STORIES.md` | Aktor, epic, user stories (`US-01`–`US-14`), keterlacakan FR | Reviewed |
| 04 | `docs/04-ADR.md` | 6 ADR bernomor (`ADR-01`–`ADR-06`) dengan opsi & trade-off | Reviewed |
| 05 | `docs/05-WIREFRAME.md` | Spesifikasi layar Visual Board, 4 state wajib, Progressive Disclosure | Reviewed |
| 06 | `docs/06-DATABASE-DESIGN.md` | Skema SQLite lokal & struktur lockfile/manifest, indeks, retensi | Reviewed |
| 07 | `docs/07-QA-UAT.md` | Piramida tes, matriks test case (`TC-01`–`TC-15`), release gate | Reviewed |
| 08 | `docs/08-DEPLOYMENT-CICD.md` | Rilis PyPI/GitHub, CI lintas OS, backup lokal, estimasi biaya | Reviewed |
| 09 | `docs/09-LEGAL-COMPLIANCE.md` | Privasi local-first, lisensi open-source, keamanan supply-chain | Reviewed |
| 10 | `docs/10-WORKFLOW-DIAGRAM.html` | Diagram alur interaktif 4 zona dengan panel inspektor | Reviewed |
| 11 | `docs/11-SCHEMA-SPEC.md` | Spesifikasi kontrak `kit-object.yaml`, `kit.yaml`, `kit.lock.toml` | Reviewed |
| 12 | `docs/12-SPRINT-PLAN-V01.md` | Rencana sprint implementasi v0.1 (Milestone 1–4 + Exit Criteria) | Reviewed |
| 13 | `docs/13-VISUAL-BOARD-PROTOTYPE.html` | Prototipe HTML interaktif Visual Board bertema Dasa UI v3 | Reviewed |
| 14 | `docs/14-OBJECT-CATALOG-TAXONOMY.md` | Taksonomi 7 kategori, panduan Base & Komponen (`settings-hub`), & zero lock-in | Reviewed |
| 15 | `docs/15-MCP-DB-AND-STARTER-CATALOG.md` | Kontrak 5 tool MCP, aturan migrasi DB, & 2 Base + 16 Komponen Starter | Reviewed |
| 16 | `docs/16-GLOSSARY.md` | Glosarium lengkap istilah produk, teknis, ekosistem, & Base vs Komponen | Reviewed |
| 17 | `docs/17-STACK-ADAPTER-CONTRACT.md` | Kontrak `StackAdapter` multi-stack (Django, FastAPI, Flutter, Next.js, Laravel) & D-07 | Reviewed |
| 21 | `docs/21-AKSES-AI-MCP-CLI-SKILL.md` | Akses AI ke radian-kit: MCP (jalur utama), CLI (cadangan), skill `tool-radian-kit-use`, pasang & uji | Reviewed |
| - | `schemas/models.py` | Implementasi validator Pydantic v2 teruji (skema v1.1 stack-agnostic) | Verified |

## Open Questions
Daftar tunggal seluruh asumsi terbuka beserta cara memverifikasinya:

| ID | Asumsi | Cara Memverifikasi |
|---|---|---|
| OQ-01 | Nama resmi proyek sementara adalah `radian-kit`. | Cek ketersediaan nama di PyPI dan GitHub sebelum inisialisasi repo publik. |
| OQ-02 | Lisensi open-source memakai MIT (atau Apache-2.0 untuk perlindungan paten). | Putuskan sebelum commit pertama ke repositori publik. |
| OQ-03 | Kapasitas tim inti adalah 1 developer dibantu AI coding agent. | Evaluasi ulang jadwal v0.2/v0.3 bila ada kontributor aktif setelah rilis v0.1. |
| OQ-04 | Kebutuhan adopsi awal difokuskan pada ekosistem Django 5.2+/6.0+, lalu diperluas ke FastAPI/Flutter. | Validasi melalui uji coba internal di 2–3 proyek aktif dan survei singkat komunitas developer. |
| OQ-05 | Estimasi adopsi 12 bulan: 100–500 developer aktif, 5–20 kontributor workspace komunitas. | Ukur melalui statistik unduhan PyPI dan bintang/issue GitHub pada 90 hari pertama pasca v0.1. |

## Changelog
- **1.5 (2026-12-13):** Membekukan keputusan **D-07** (`17-STACK-ADAPTER-CONTRACT.md`) dan memperbarui `schemas/models.py` ke skema v1.1 yang *stack-agnostic* untuk 5 stack terencana (Django, FastAPI, Flutter, Next.js/React, Laravel) dengan pola Isolated Registry dan plugin entry-point `radian_kit.adapters`.
- **1.4 (2026-12-13):** Menambahkan Glosarium lengkap (`16-GLOSSARY.md`) serta memperbarui `14-OBJECT-CATALOG-TAXONOMY.md` dengan panduan pembuatan Base Template dan contoh komponen `settings-hub`.
- **1.3 (2026-12-13):** Mengunci kontrak 5 tool MCP lokal & template `AGENTS.md`, aturan aman migrasi DB Django (`add`/`remove`), serta daftar lengkap 2 Base Templates + 16 Komponen Starter `@official` Gelombang 1 & 2 (`15-MCP-DB-AND-STARTER-CATALOG.md`).
- **1.2 (2026-12-13):** Menambahkan taksonomi 7 kategori objek, sistem 3 label, panduan authoring (`landing-legal-pages`, `dashboard-shell`), aturan delimiter `[[ ... ]]` untuk UI Django, serta alur greenfield/brownfield/zero lock-in (`14-OBJECT-CATALOG-TAXONOMY.md`).
- **1.1 (2026-12-13):** Menambahkan spesifikasi skema & model Pydantic v2 (`11-SCHEMA-SPEC.md`, `schemas/models.py`), rencana sprint v0.1 (`12-SPRINT-PLAN-V01.md`), dan prototipe HTML interaktif Visual Board Dasa UI v3 (`13-VISUAL-BOARD-PROTOTYPE.html`).
- **1.0 (2026-12-13):** Rilis perdana paket blueprint lengkap (`00`–`10`) hasil konfirmasi Discovery Brief v0.4, Stress-Test (`layak-dengan-syarat`), Decision Log (`D-01`–`D-06`), dan Diagram Alur Interaktif.
