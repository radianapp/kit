# Object Catalog Taxonomy, Authoring & Lifecycle Guide — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.1 | Reviewed | 2026-12-13 | Rahadian Hadi |

Dokumen ini melengkapi `11-SCHEMA-SPEC.md` dan `05-WIREFRAME.md` dengan taksonomi resmi 7 kategori katalog UI, sistem 3 label kartu, panduan pembuatan **Base Template** dan **Komponen** (`radian-kit new-object`) beserta 3 contoh nyata (`landing-legal-pages`, `dashboard-shell`, dan `settings-hub`), serta alur lengkap adopsi proyek lama dan pelepasan *zero lock-in*.

## 1. Taksonomi 7 Kategori Katalog UI
Seluruh objek di Visual Board dan CLI dikelompokkan ke dalam **7 kategori ramah manusia**:

| # | Kategori di UI | Tipe Teknis | Contoh Objek Starter | Prasyarat & Parameter Khas |
|---|---|---|---|---|
| 1 | **Template Utama** | `template` (Copier) | *Web App Django + HTMX*, *API Service DRF*, *Internal Tool Ringan* | `project_name`, `database`, `use_docker`, `use_celery` |
| 2 | **Fondasi UI & Layout** | `ui-copy` | *Fondasi Dasa UI v3*, *Dashboard Shell (Sidebar/Navbar/Right Panel)*, *Auth Layout* | `default_theme`, `sidebar_collapsible`, `enable_right_panel` |
| 3 | **Halaman Publik & Legal** | `ui-copy` + wiring | *Landing + About + Terms + Privacy*, *Halaman Harga*, *Maintenance Page* | `requires: dasa-ui-base`; param: `brand_name`, `contact_email`, `lang` |
| 4 | **Komponen UI Interaktif** | `ui-copy` | *Modal Form & Tabel CRUD HTMX*, *Toast Notifikasi*, *Search & Filter Bar*, *Halaman Settings* | `requires: dasa-ui-base`; param: `app_name`, `enable_search`, `default_density` |
| 5 | **Fitur Inti Backend** | `package` (`uv`) | *Autentikasi & RBAC*, *Multi-Tenant / Organisasi*, *Catatan Audit*, *Object Storage* | `allow_signup`, `retention_days`, kontrak env (`S3_BUCKET`, `MAIL_HOST`) |
| 6 | **Modul AI & Background** | `package` (`uv`) | *LLM Gateway (Ollama/LiteLLM) + Usage Ledger*, *Celery Worker Setup*, *Webhook Receiver* | `default_model`, `budget_cap`, kontrak env (`LLM_API_BASE`, `REDIS_URL`) |
| 7 | **Perintah Kerja & DevOps** | `command` / `utility` | *Justfile Harian*, *Pytest + Factory Setup*, *GitHub Actions CI*, *Docker/Nginx Deploy* | `python_version`, `domain`, `enable_ssl` |

### 1a. Gelombang 2 (8 komponen)

Gelombang 2 (W-032) menambah 8 komponen `@official` yang melengkapi kategori di atas. Semuanya lolos `kit validate`, terpasang di kedua Template Utama, dan diuji di Django nyata (CI job `e2e-django`). *Multi-Tenant/Organisasi*, *LLM Gateway*, *Webhook Receiver*, *Halaman Harga*, dan *Docker/Nginx Deploy* ditunda ke gelombang berikutnya.

| Slug | Kategori | Tipe | Isi |
|---|---|---|---|
| `auth-layout` | Fondasi UI & Layout | `ui-copy` | Layout kartu tengah untuk masuk/daftar (`<c-auth.layout>`) |
| `search-filter-bar` | Komponen UI Interaktif | `ui-copy` | `<c-search-bar>` HTMX + helper `apply_search` |
| `settings-hub` | Komponen UI Interaktif | `ui-copy` | Halaman `/settings/` dengan registry bagian pengaturan |
| `maintenance-page` | Halaman Publik & Legal | `ui-copy` | Halaman 503 + middleware `MAINTENANCE_MODE` |
| `object-storage` | Fitur Inti Backend | `package` | S3/MinIO lewat django-storages; `build_storages(env)` dengan fallback disk |
| `celery-worker` | Modul AI & Background | `package` | Aplikasi Celery + broker Redis + tugas contoh `ping` |
| `github-actions-ci` | Perintah Kerja & DevOps | `command` | CI GitHub Actions: uv, ruff, pytest |
| `pytest-factory-setup` | Perintah Kerja & DevOps | `command` | Fixture `user`/`auth_client` + `UserFactory` (factory-boy) |

## 2. Sistem 3 Label Kartu di Visual Board
- **Label Kepercayaan (otomatis dari workspace):** `Milik Saya` (`local`), `Resmi` (`official`), `Komunitas` (`community`).
- **Label Sifat Edit (otomatis dari tipe):** `Paket Terkelola` (terkelola via `uv`, mendukung upgrade penuh) vs `Salin-Milik` (bebas diedit lokal, dilindungi fitur *Eject*).
- **Tag Stack (pencarian & filter):** `htmx`, `cotton`, `dasa-ui`, `celery`, `postgresql`, `ai-ready`.

## 3. Cara Membuat Base Template (`type: template`)
Base Template hanya dipilih **1 kali** per proyek sebagai fondasi utama. Cara membuatnya di workspace lokal Anda:
1. Buat folder di `@local/<nama-base>/` dengan `radian-kit new-object <nama-base> --type template`.
2. Susun kerangka Copier di bawah `template/` beserta `copier.yml` (berisi pertanyaan dasar seperti `project_name`, `database`, `use_docker`).
3. **Syarat wajib kontrak Django (`ADR-03`):** Pastikan kerangka template menyertakan file kosong `config/kit_apps.py` dan `config/kit_urls.py`, serta 1 baris import di `settings/base.py` dan `config/urls.py` agar seluruh komponen *plug-and-play* dapat langsung terpasang tanpa menyunting file utama.
4. Isi `kit-object.yaml` dengan `type: template` dan `install.copier_source: "./template"`, lalu jalankan `radian-kit workspace sync`.

## 4. Cara Membuat Komponen (`package` / `ui-copy` / `command`)
Setiap komponen baru dibuat dalam 4 langkah:
1. Tentukan tipenya: **`package`** jika berupa fitur backend/model yang ingin di-upgrade terpusat via `uv`, atau **`ui-copy`** (+ opsional `wiring`) jika berupa halaman/komponen UI yang ingin bebas diedit lokal per proyek.
2. Buat folder di workspace lokal (`radian-kit new-object <slug>`) dan letakkan file sumber di bawah `files/`.
3. Isi `kit-object.yaml` dengan **4 aturan wajib UX**: (a) judul & ringkasan bahasa manusia, (b) syarat `requires`/`conflicts` dan versi stack, (c) nilai `default` pada semua parameter agar tetap mendukung pasang 1-klik, dan (d) satu kalimat `ai_hint` bagi AI coding agent.
4. Jalankan `radian-kit workspace sync` (dan `radian-kit validate` di v0.2) agar kartu langsung tampil di Visual Board.

> **Catatan Delimiter Template UI:** File `ui-copy` yang menyertakan parameter (seperti nama merek atau nama modul) menggunakan delimiter kustom `[[ param_name ]]` saat dirender oleh installer, agar tidak pernah bentrok dengan sintaks `{{ ... }}` milik Django Template maupun Django-Cotton.

### Contoh 1 — Bundel Halaman Publik (`landing-legal-pages`)
```yaml
schema_version: "1.0"
namespace: local
slug: landing-legal-pages
version: 1.0.0
type: ui-copy

meta:
  title: Halaman Landing & Legal
  summary: Bundel halaman utama, Tentang Kami, Syarat & Ketentuan, dan Kebijakan Privasi siap pakai.
  category: Halaman Publik & Legal
  author: Rahadian Hadi
  license: MIT
  tags: [dasa-ui, cotton, public-pages]

requires:
  - "@official/dasa-ui-base@>=1.0.0"

parameters:
  - name: brand_name
    label: Nama Produk / Perusahaan
    type: string
    required: true
    default: Nama Aplikasi
  - name: contact_email
    label: Email Kontak Legal
    type: string
    required: true
    default: hello@example.com
  - name: lang
    label: Bahasa Awal
    type: choice
    choices: [id, en]
    default: id

install:
  copy_files:
    - src: files/apps/pages/views.py
      dest: apps/pages/views.py
    - src: files/apps/pages/urls.py
      dest: apps/pages/urls.py
    - src: files/templates/pages/landing.html
      dest: templates/pages/landing.html
    - src: files/templates/pages/about.html
      dest: templates/pages/about.html
    - src: files/templates/pages/terms.html
      dest: templates/pages/terms.html
    - src: files/templates/pages/privacy.html
      dest: templates/pages/privacy.html
  wiring:
    django_apps: []
    url_includes:
      - prefix: ""
        module: apps.pages.urls
  hooks_policy: forbidden

usage:
  quick_start: Sunting teks di `templates/pages/` sesuai produk Anda; rute `/`, `/about/`, `/terms/`, dan `/privacy/` otomatis aktif.
  ai_hint: Halaman publik dan legal berada di `templates/pages/` dengan rute di `apps/pages/urls.py`; perbarui teks di sana tanpa membuat app halaman baru.
```

### Contoh 2 — Komponen Layout Dashboard (`dashboard-shell`)
```yaml
schema_version: "1.0"
namespace: local
slug: dashboard-shell
version: 1.0.0
type: ui-copy

meta:
  title: Dashboard Shell Modular
  summary: Kerangka dashboard siap pakai dengan sidebar, navbar, area konten, dan panel kanan berbasis slot.
  category: Fondasi UI & Layout
  author: Rahadian Hadi
  license: MIT
  tags: [cotton, dasa-ui, layout]

requires:
  - "@official/dasa-ui-base@>=1.0.0"

parameters:
  - name: sidebar_collapsible
    label: Sidebar Bisa Diciutkan
    type: bool
    default: true
  - name: enable_right_panel
    label: Aktifkan Panel Kanan
    type: bool
    default: true

install:
  copy_files:
    - src: files/templates/cotton/dashboard/shell.html
      dest: templates/cotton/dashboard/shell.html
    - src: files/templates/cotton/dashboard/sidebar.html
      dest: templates/cotton/dashboard/sidebar.html
    - src: files/templates/cotton/dashboard/navbar.html
      dest: templates/cotton/dashboard/navbar.html
    - src: files/templates/cotton/dashboard/right_panel.html
      dest: templates/cotton/dashboard/right_panel.html
  hooks_policy: forbidden

usage:
  quick_start: Bungkus halaman internal dengan `<c-dashboard.shell>` dan isi slot `sidebar`, `navbar`, `content`, serta `right_panel`.
  ai_hint: Gunakan komponen `<c-dashboard.shell>` untuk seluruh halaman dashboard; jangan membuat layout sidebar atau navbar terpisah.
```

### Contoh 3 — Bundel Halaman Settings (`settings-hub`)
```yaml
schema_version: "1.0"
namespace: local
slug: settings-hub
version: 1.0.0
type: ui-copy

meta:
  title: Halaman Pengaturan & Tampilan
  summary: Bundel halaman Profil, Tampilan (tema, warna, kepadatan narrow/default), dan Tentang Aplikasi siap pakai.
  category: Komponen UI Interaktif
  author: Rahadian Hadi
  license: MIT
  tags: [dasa-ui, cotton, settings]

requires:
  - "@official/dasa-ui-base@>=1.0.0"
  - "@official/auth-rbac@>=1.0.0"

parameters:
  - name: app_name
    label: Nama Aplikasi
    type: string
    default: Aplikasi Saya
  - name: default_density
    label: Kepadatan Tampilan Awal
    type: choice
    choices: [default, narrow]
    default: default
  - name: allow_palette_switch
    label: Izinkan Ganti Palet Warna
    type: bool
    default: true

install:
  copy_files:
    - src: files/apps/settings_hub/views.py
      dest: apps/settings_hub/views.py
    - src: files/apps/settings_hub/urls.py
      dest: apps/settings_hub/urls.py
    - src: files/templates/settings_hub/layout.html
      dest: templates/settings_hub/layout.html
    - src: files/templates/settings_hub/profile.html
      dest: templates/settings_hub/profile.html
    - src: files/templates/settings_hub/appearance.html
      dest: templates/settings_hub/appearance.html
    - src: files/templates/settings_hub/about.html
      dest: templates/settings_hub/about.html
  wiring:
    django_apps: []
    url_includes:
      - prefix: "settings/"
        module: apps.settings_hub.urls
  hooks_policy: forbidden

usage:
  quick_start: Akses `/settings/profile/`, `/settings/appearance/`, dan `/settings/about/`; preferensi tema, warna, dan density Dasa UI tersimpan otomatis di browser.
  ai_hint: Halaman pengaturan profil, tampilan Dasa UI (tema/warna/density), dan tentang aplikasi sudah tersedia di `/settings/`.
```

## 5. Siklus Hidup Proyek: Greenfield, Brownfield & Zero Lock-In
- **Proyek Baru (Greenfield):** `radian-kit ui` → pilih Template Utama / Preset 1-Klik → drag kartu → Pratinjau & Terapkan → lanjut *vibe coding* dengan AI (MCP + `AGENTS.md`) → `radian-kit verify`.
- **Proyek Sudah Berjalan (Brownfield):** Pastikan Git bersih → jalankan `radian-kit init --adopt` (non-destruktif; hanya membuat `kit.yaml`, `kit.lock.toml`, `config/kit_apps.py`, `config/kit_urls.py`, dan preview diff 2 baris import).
- **Zero Lock-In (Uninstall / Detach):**
  - Cabut 1 objek: `radian-kit remove <ref>` (file UI yang sudah diedit lokal tidak dihapus diam-diam).
  - Lepas proyek dari kit tanpa menghapus kode: `radian-kit detach` (menghapus `kit.yaml` & `kit.lock.toml`; aplikasi Django tetap berjalan 100% normal).
  - Hapus aplikasi kit dari mesin lokal: `uv tool uninstall radian-kit` (proyek yang sudah dibuat tidak terpengaruh sama sekali).
