# Sprint & Implementation Plan (v0.1 MVP) — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

Rencana implementasi ini memecah lingkup **v0.1 (MVP)** (`D-01`, `FR-01`–`FR-09`) menjadi **4 Milestone berurutan** yang realistis untuk **1 developer inti dibantu AI coding agent**. Kemajuan diukur dari **kriteria selesai (Exit Criteria)** dan kelulusan test case (`07-QA-UAT.md`), bukan tanggal kaku.

## Repository Layout Target
```text
radian-kit/
├── pyproject.toml                 # uv package + entry points (radian-kit)
├── src/radian_kit/
│   ├── core/                      # Shared deterministic engine (CLI, UI, MCP)
│   │   ├── schemas.py             # Pydantic v2 models (dari schemas/models.py)
│   │   ├── db.py                  # SQLite WAL + PRAGMA user_version migrations
│   │   ├── workspaces.py          # Multi-workspace sync & indexer
│   │   ├── resolver.py            # Dependency & conflict resolver
│   │   ├── planner.py             # Dry-run diff & human summary builder
│   │   ├── installer.py           # Copier, uv, copy-own UI, lockfile & audit
│   │   └── verifier.py            # Checksum, env contract, & wiring verifier
│   ├── adapters/
│   │   ├── django.py              # Managed registry (kit_apps.py, kit_urls.py)
│   │   └── llm.py                 # Optional BYOK / Ollama connector
│   ├── cli/                       # Typer + Rich commands
│   ├── ui/                        # Local HTTP server (127.0.0.1) + pywebview + Dasa UI v3
│   └── mcp/                       # Local MCP stdio server + AGENTS.md sync
└── tests/                         # Unit, integration (tmp_path), & security tests
```

## Milestone 1 (Sprint 1) — Fondasi Core, Skema & Multi-Workspace
**Tujuan:** Repositori berdiri rapi, kontrak skema tervalidasi, SQLite lokal berjalan, dan multi-workspace dapat diindeks tanpa bentrok namespace.

| Task ID | Pekerjaan Teknis | Rujukan | Estimasi |
|---|---|---|---|
| M1-01 | Inisialisasi proyek Python 3.12+ dengan `uv`, konfigurasi `pytest`, `ruff`, dan struktur paket `src/radian_kit/`. | ADR-01 | 0.5 hari |
| M1-02 | Integrasikan `schemas/models.py` (`KitObjectManifest`, `ProjectRecipe`, `ProjectLockfile`) + unit test validasi positif & negatif (path traversal, secret). | FR-02, TC-02, TC-15 | 1 hari |
| M1-03 | Bangun lapisan SQLite lokal (`~/.radian-kit/state.db`) mode WAL dengan 5 tabel inti (`06-DATABASE-DESIGN.md`) dan mekanisme migrasi `user_version` + backup `.bak`. | ADR-02 | 1 hari |
| M1-04 | Implementasi manajemen Multi-Workspace (`@local`, `@official`, `@community`): tambah repo lokal/Git, sinkronisasi indeks `kit_objects`, dan label kepercayaan. | FR-01, TC-01 | 1.5 hari |
| M1-05 | Implementasi perintah CLI dasar (`workspace add/list/sync`, `catalog search/info`) memakai Typer + Rich. | FR-01, FR-02 | 1 hari |

- **Exit Criteria M1:** `TC-01`, `TC-02`, dan `TC-15` lulus; dua workspace berbeda dengan objek slug sama (`auth`) terindeks aman tanpa bentrok.

## Milestone 2 (Sprint 2) — Resolver, Dry-Run, Installer 3-Lapis & Verifier
**Tujuan:** Mesin deterministik mampu merakit proyek dari nol, memasang/mencabut objek secara aman dengan wiring terisolasi, mencatat audit, dan memverifikasi kesehatan proyek.

| Task ID | Pekerjaan Teknis | Rujukan | Estimasi |
|---|---|---|---|
| M2-01 | Bangun `resolver.py`: topological dependency sort, pengecekan SemVer Django/Python, deteksi konflik URL prefix & izin keamanan komunitas. | FR-05, TC-05 | 1.5 hari |
| M2-02 | Bangun `planner.py`: generator *Dry-Run Preview* yang menghasilkan ringkasan bahasa manusia sekaligus diff baris kode untuk panel detail. | FR-06, TC-06 | 1 hari |
| M2-03 | Bangun `adapters/django.py`: writer & parser file registry terisolasi (`config/kit_apps.py`, `config/kit_urls.py`) + mode adopsi `init --adopt`. | FR-07, ADR-03, TC-07 | 1 hari |
| M2-04 | Bangun `installer.py`: eksekusi 3 lapis (Copier untuk Template Utama, `uv add` untuk paket fitur, Copy-Own + SHA-256 untuk UI), penulisan `kit.lock.toml`, dan pencatatan `audit_events`. | FR-03, FR-06, ADR-02 | 2 hari |
| M2-05 | Bangun `verifier.py` (`radian-kit verify`) dan mutasi pasca-buat (`add`, `remove`): cek checksum file salinan, kontrak `.env`, wiring registry, dan status bahasa manusia. | FR-08, TC-08 | 1.5 hari |

- **Exit Criteria M2:** `TC-03`, `TC-05`, `TC-06`, `TC-07`, `TC-08` lulus; proyek Django dummy dapat dibuat, ditambah/dicabut objek, diedit lokal, lalu dideteksi akurat oleh `verify` tanpa menyentuh `settings.py` utama.

## Milestone 3 (Sprint 3) — Visual Board Desktop Lokal (`pywebview` + Dasa UI v3)
**Tujuan:** Menghadirkan pengalaman visual yang sederhana, menyenangkan, bebas jargon teknis di permukaan, dan tersinkronisasi 2-arah dengan `kit.yaml`.

| Task ID | Pekerjaan Teknis | Rujukan | Estimasi |
|---|---|---|---|
| M3-01 | Bangun server HTTP lokal (`127.0.0.1` port acak, token sesi acak, `SameSite=Strict`) + peluncur `radian-kit ui` dengan `pywebview` (fallback app-mode browser). | ADR-01 | 1 hari |
| M3-02 | Implementasi **Beranda Proyek** & **Pengaturan Workspace/AI** dengan 4 state wajib (empty, loading, error, success) dan tema terang/gelap Dasa UI v3. | FR-01, 05-WIREFRAME | 1.5 hari |
| M3-03 | Implementasi **Visual Board (Project Composer)**: panel katalog, drag-and-drop kartu objek ke papan, Preset 1-klik, inspektor parameter bahasa manusia, dan sinkronisasi 2-arah ke `kit.yaml`. | FR-04, ADR-06, TC-04 | 2.5 hari |
| M3-04 | Implementasi **Modal Pratinjau Perubahan** (*Progressive Disclosure*: ringkasan ramah + panel lipat diff) & layar **Kesehatan Proyek & Riwayat Audit**. | FR-06, FR-08, ADR-06 | 1.5 hari |

- **Exit Criteria M3:** `TC-04` lulus; alur lengkap (pilih Preset 1-klik → drag 2 kartu → Pratinjau Perubahan → Terapkan → Periksa Proyek) dapat diselesaikan dalam kurang dari 5 klik pada layar `1280px` dan `960px`.

## Milestone 4 (Sprint 4) — MCP Lokal, Starter Kit Resmi, Dogfooding & Rilis v0.1
**Tujuan:** Menghubungkan `radian-kit` ke AI coding agent, menyediakan objek starter resmi, lulus seluruh Release Gate, dan rilis publik v0.1.

| Task ID | Pekerjaan Teknis | Rujukan | Estimasi |
|---|---|---|---|
| M4-01 | Implementasi **Local MCP Server** (`radian-kit mcp` via `stdio`) dengan 5 tool: `search_objects`, `get_object_info`, `plan_project`, `apply_project`, `verify_project`. | FR-09, ADR-05, TC-09 | 1.5 hari |
| M4-02 | Implementasi sinkronisasi otomatis panduan proyek AI (`AGENTS.md` / skill snippet) dan konektor LLM opsional (`adapters/llm.py` untuk Ollama/BYOK). | FR-09, ADR-05 | 1 hari |
| M4-03 | Susun paket katalog resmi perdana (`@official`): 2 Template Utama (`django-web`, `django-api`) + 4 objek inti (`dasa-ui-base`, `audit-log`, `modal-crud-htmx`, `just-commands`). | FR-03 | 1.5 hari |
| M4-04 | Setup CI GitHub Actions (Linux, macOS, Windows), uji pulih backup `state.db`, *dogfooding* pada 2 proyek Django nyata, dan publikasi `v0.1.0` ke PyPI via OIDC. | 07-QA-UAT, 08-DEPLOYMENT | 1.5 hari |

- **Exit Criteria M4 (Release Gate v0.1):** 100% test case v0.1 (`TC-01`–`TC-09`, `TC-15`) hijau di 3 OS, coverage Core Engine minimal **85%**, 2 proyek dogfooding lulus `verify`, dan instalasi `uv tool install radian-kit` terverifikasi di mesin bersih.

## Urutan Prioritas Setelah v0.1
- **v0.2 (Lifecycle & Komunitas):** Upgrade dengan *compatibility check*, *Eject* file lokal, *Git-aware rollback*, dan `radian-kit validate` sandbox (`TC-10`–`TC-12`).
- **v0.3 (Reverse Loop & AI Penuh):** Auto-Harvest AI dari proyek lama, AI *3-way merge*, Visual Canvas *node-graph* penuh, dan laporan audit naratif (`TC-13`–`TC-14`).
