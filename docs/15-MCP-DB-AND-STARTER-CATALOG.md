# MCP Contract, Django Migration Safety & Starter Catalog — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

Dokumen ini mengunci 3 bagian akhir spesifikasi pra-implementasi: (1) kontrak 5 tool **MCP Server lokal** dan template standar `AGENTS.md`, (2) aturan aman **migrasi database Django** saat `add`/`remove`, serta (3) daftar lengkap **Base Templates dan Komponen Starter `@official`** agar proyek baru langsung siap pakai tanpa mulai dari nol.

## 1. Kontrak 5 Tool MCP Lokal (`radian-kit mcp`)
Server MCP berjalan lokal via `stdio` dan memanggil *Core Service Layer* yang sama dengan CLI dan Visual Board (`ADR-05`). Seluruh tool mengembalikan JSON terstruktur dengan field `status` (`ok` | `blocked` | `error`) dan `human_summary`.

| Tool MCP | Input Utama (JSON) | Output Utama (JSON) | Sifat |
|---|---|---|---|
| `search_objects` | `{query, category?, workspace?, type?}` | `{items: [{ref, title, summary, type, trust_level, requires, ai_hint}]}` | Read-only |
| `get_object_info` | `{ref}` | `{ref, title, summary, parameters, requires, conflicts, env_contract, quick_start, ai_hint}` | Read-only |
| `plan_project` | `{project_path, add?: [ref], remove?: [ref], params?: {}}` | `{status, human_summary, missing_deps, conflicts, files_to_add, wiring_changes, needs_migration}` | Dry-run (Read-only) |
| `apply_project` | `{project_path, plan_id, approve_community?: bool}` | `{status, human_summary, lockfile_updated, next_manual_steps}` | Mutasi (wajib lewat `plan_project`) |
| `verify_project` | `{project_path}` | `{health_status, modified_files, missing_env_keys, wiring_ok, human_summary}` | Read-only |

### Template Standar `AGENTS.md` (Disinkronkan Otomatis ke Proyek Target)
```markdown
## Panduan Proyek Dikelola radian-kit
Proyek ini menggunakan `radian-kit` (lihat `kit.yaml` dan `kit.lock.toml`).
1. Sebelum menulis fitur, halaman UI, atau perintah baru dari nol, panggil tool MCP `search_objects` untuk memeriksa apakah komponen sudah tersedia di katalog.
2. Jangan menyunting manual file `config/kit_apps.py` dan `config/kit_urls.py`; keduanya dikelola otomatis oleh `radian-kit`.
3. Untuk memasang atau mencabut objek, selalu jalankan `plan_project` terlebih dahulu lalu minta konfirmasi pengguna sebelum `apply_project`.
4. Sebelum menyatakan pekerjaan selesai, jalankan `verify_project` untuk memastikan integritas komponen dan variabel lingkungan.
```

## 2. Aturan Aman Migrasi Database Django (`add` & `remove`)
- **Saat `add` paket bermodel (mis. `@official/audit-log`):**
  - Manifest mendeklarasikan `has_migrations: true`.
  - Mesin `radian-kit` **tidak menjalankan `manage.py migrate` secara diam-diam** ke database produksi/lokal tanpa izin.
  - Setelah `apply` selesai, UI dan CLI menampilkan langkah lanjutan yang jelas: *"Komponen ini membawa tabel database baru — jalankan `uv run python manage.py migrate` (atau klik tombol Jalankan Migrasi di mode lokal)."*
- **Saat `remove` paket bermodel:**
  - Mesin kit mencabut app dari `config/kit_apps.py`, rute dari `config/kit_urls.py`, dan paket dari `pyproject.toml`, **tetapi tidak pernah menjalankan `DROP TABLE` atau menghapus data database secara otomatis**.
  - UI menampilkan catatan ramah: *"Fitur sudah dilepas dari aplikasi. Data tabel lama di database tetap disimpan aman; hapus manual melalui migrasi jika benar-benar tidak dibutuhkan."*

## 3. Daftar Lengkap Base Templates & Komponen Starter (`@official`)
Agar proyek baru langsung bisa berjalan nyata tanpa mulai dari nol, katalog resmi `@official` terdiri dari **2 Base Templates** dan **16 Komponen Starter**, dibagi menjadi **Gelombang 1 (Wajib v0.1)** dan **Gelombang 2 (Pelengkap v0.1.x / v0.2)**.

### A. Base Templates (`template` — Copier)
| # | Referensi | Nama Ramah UI | Isi Utama | Gelombang |
|---|---|---|---|---|
| B1 | `@official/django-web` | **Web App Django + HTMX** | Struktur modular, settings berlapis (`base/dev/prod/test`), `uv`, PostgreSQL/SQLite, `pytest-django`, CSP ketat, Docker Compose, registry `kit_apps.py`/`kit_urls.py` | Gelombang 1 (v0.1) |
| B2 | `@official/django-api` | **Layanan API (DRF)** | Django REST Framework, envelope response standar, token auth, throttling, OpenAPI (`drf-spectacular`), registry `kit_apps.py`/`kit_urls.py` | Gelombang 1 (v0.1) |

### B. Komponen Starter (`@official`) Lintas 7 Kategori
| # | Referensi | Kategori | Tipe | Ringkasan Manfaat | Prasyarat (`requires`) | Gelombang |
|---|---|---|---|---|---|---|
| C01 | `@official/dasa-ui-base` | Fondasi UI & Layout | `ui-copy` | Token & CSS Dasa UI v3 (terang/gelap), `base.html`, setup HTMX + Alpine CSP | - | Gelombang 1 |
| C02 | `@official/dashboard-shell` | Fondasi UI & Layout | `ui-copy` | `<c-dashboard.shell>` berbasis slot (*sidebar*, *navbar*, *content*, *right panel*) | `dasa-ui-base` | Gelombang 1 |
| C03 | `@official/auth-layout` | Fondasi UI & Layout | `ui-copy` | Layout halaman Login, Daftar, Lupa Sandi, & Verifikasi Email | `dasa-ui-base` | Gelombang 2 |
| C04 | `@official/landing-legal-pages` | Halaman Publik & Legal | `ui-copy` + wiring | Bundel 4 halaman (`/`, `/about/`, `/terms/`, `/privacy/`) siap edit | `dasa-ui-base` | Gelombang 1 |
| C05 | `@official/error-maintenance-pages` | Halaman Publik & Legal | `ui-copy` | Halaman 403, 404, 500, dan mode pemeliharaan ramah pengguna | `dasa-ui-base` | Gelombang 2 |
| C06 | `@official/modal-crud-htmx` | Komponen UI Interaktif | `ui-copy` | `<c-modal-form>` (validasi 422 HTMX) + tabel CRUD & live search | `dasa-ui-base` | Gelombang 1 |
| C07 | `@official/toast-notifications` | Komponen UI Interaktif | `ui-copy` | Notifikasi toast via `HX-Trigger` tanpa reload halaman | `dasa-ui-base` | Gelombang 1 |
| C08 | `@official/empty-filter-states` | Komponen UI Interaktif | `ui-copy` | Kartu *empty state*, *loading skeleton*, dan bar filter responsif | `dasa-ui-base` | Gelombang 2 |
| C09 | `@official/auth-rbac` | Fitur Inti Backend | `package` (`uv`) | Autentikasi email, peran dasar (Admin/Staff/Member), & mixin otorisasi | - | Gelombang 1 |
| C10 | `@official/org-multitenant` | Fitur Inti Backend | `package` (`uv`) | Manajemen organisasi/tim, undangan anggota, & isolasi data tenant | `auth-rbac` | Gelombang 2 |
| C11 | `@official/audit-log` | Fitur Inti Backend | `package` (`uv`) | Pencatatan otomatis aktivitas pengguna & halaman riwayat audit | `auth-rbac` | Gelombang 1 |
| C12 | `@official/object-storage` | Fitur Inti Backend | `package` (`uv`) | Integrasi S3-agnostik (`django-storages` / Garage) + *presigned URL* | - | Gelombang 2 |
| C13 | `@official/celery-worker` | Modul AI & Background | `package` (`uv`) | Setup Celery 5 aman (`acks_late`, retry backoff, Redis, polling HTMX) | - | Gelombang 2 |
| C14 | `@official/llm-gateway` | Modul AI & Background | `package` (`uv`) | Adapter Ollama/LiteLLM + *usage ledger* token & batas anggaran | `auth-rbac` | Gelombang 2 |
| C15 | `@official/just-commands` | Perintah Kerja & DevOps | `command` | `Justfile` seragam (`dev`, `test`, `lint`, `migrate`, `check`) | - | Gelombang 1 |
| C16 | `@official/ci-deploy-vps` | Perintah Kerja & DevOps | `command` | GitHub Actions (`pytest` + `ruff`) + template Nginx/Gunicorn/Docker VPS | - | Gelombang 2 |
