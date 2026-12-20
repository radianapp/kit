# Schema & Contract Specification — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

Dokumen ini menetapkan kontrak data resmi untuk tiga berkas inti `radian-kit` v0.1 beserta implementasi validator **Pydantic v2** di [`schemas/models.py`](../schemas/models.py). Seluruh aturan keamanan (`ADR-04`), isolasi wiring (`ADR-03`), dan sinkronisasi 2-arah Visual Board (`ADR-06`) ditegakkan langsung pada lapisan skema.

## 1. `kit-object.yaml` — Kontrak Deklaratif Objek di Workspace
Setiap objek (Template Utama, Paket Fitur, Halaman/Komponen UI, Perintah, atau Utilitas) wajib memiliki satu berkas `kit-object.yaml` di root foldernya.

### Contoh Nyata (Objek UI Salin-Milik + Wiring)
```yaml
schema_version: "1.0"
namespace: official
slug: modal-crud-htmx
version: 1.0.0
type: ui-copy

meta:
  title: Modal Form & Tabel CRUD
  summary: Halaman daftar data dengan pencarian langsung dan modal tambah/ubah tanpa reload halaman.
  category: Halaman & UI
  author: Rahadian Hadi
  license: MIT
  tags: [htmx, cotton, dasa-ui]

compatibility:
  python: ">=3.12"
  django: ">=5.2,<7.0"
  stack_tags: [htmx-2, django-cotton, dasa-ui-v3]

requires:
  - "@official/dasa-ui-base@>=1.0.0"

conflicts: []

parameters:
  - name: app_name
    label: Nama Modul Tujuan
    type: string
    required: true
    default: items
    help_text: Folder app Django tempat komponen dan partial akan disalin.
  - name: enable_search
    label: Aktifkan Pencarian Langsung
    type: bool
    default: true

install:
  copy_files:
    - src: templates/cotton/modal_form.html
      dest: templates/cotton/modal_form.html
    - src: templates/partials/crud_table.html
      dest: apps/{{ app_name }}/templates/{{ app_name }}/partials/crud_table.html
  wiring:
    django_apps: []
    url_includes: []
  env_contract: []
  hooks_policy: forbidden

usage:
  quick_start: |
    Gunakan `<c-modal-form>` pada template daftar dan arahkan `hx-post` ke endpoint view Anda.
  ai_hint: Gunakan komponen Cotton `c-modal-form` yang sudah terpasang; jangan buat modal kustom baru.
```

### Aturan Validasi Wajib (Ditegakkan Pydantic v2)
- **Anti Path-Traversal (`TC-15`):** `install.copy_files[].src` dan `dest` wajib relatif terhadap root proyek; path absolut (`/etc/...`, `C:\...`) atau `..` langsung ditolak.
- **Anti Rahasia Bocor (`ADR-04`):** `env_contract[].key` wajib `HURUF_BESAR_SNAKE_CASE`, dan `example` menolak pola private key/API key nyata.
- **Deklaratif Default:** `hooks_policy` default `forbidden`; objek komunitas yang mengajukan `explicit-approval` memicu layar konfirmasi keamanan terpisah.

## 2. `kit.yaml` — Resep Proyek Target (Sinkron 2-Arah Visual Board ↔ CLI)
Disimpan di root repositori proyek target dan ikut di-commit ke Git. Drag kartu di Visual Board atau perintah `radian-kit add` sama-sama memperbarui file ini.

```yaml
schema_version: "1.0"
project:
  name: Portal Inventaris
  slug: portal-inventaris
  django_version: "6.0"
  preset: internal-app

template:
  ref: "@official/django-web@1.0.0"
  answers:
    use_celery: true
    database: postgresql

workspaces:
  - namespace: local
    trust_level: local
  - namespace: official
    trust_level: official

objects:
  - ref: "@official/dasa-ui-base@1.0.0"
    enabled: true
  - ref: "@official/audit-log@1.2.0"
    params:
      retention_days: 365
    enabled: true
  - ref: "@official/modal-crud-htmx@1.0.0"
    params:
      app_name: inventory
      enable_search: true
    enabled: true

ai:
  sync_agents_md: true
  mcp_enabled: true
```

## 3. `kit.lock.toml` — Lockfile & Jejak Integritas
Dihasilkan otomatis oleh mesin deterministik setiap kali `apply`, `add`, `remove`, atau `upgrade` berhasil dijalankan. Menjadi sumber kebenaran untuk `radian-kit verify` (*Periksa Proyek*) dan deteksi file *"Sudah diubah lokal"*.

```toml
schema_version = "1.0"
generated_by = "radian-kit 0.1.0"
generated_at = "2026-12-13T09:30:00+07:00"

[template]
ref = "@official/django-web@1.0.0"
version = "1.0.0"
manifest_sha256 = "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2"

[[objects]]
ref = "@official/audit-log@1.2.0"
namespace = "official"
slug = "audit-log"
version = "1.2.0"
type = "package"
trust_level = "official"
manifest_sha256 = "1122334455667788112233445566778811223344556677881122334455667788"
installed_at = "2026-12-13T09:30:00+07:00"
installed_by = "ui"
is_ejected = false
wiring_apps = ["kit_audit"]
wiring_urls = ["audit/:kit_audit.urls"]
env_keys = ["AUDIT_RETENTION_DAYS"]
files = []

[[objects]]
ref = "@official/modal-crud-htmx@1.0.0"
namespace = "official"
slug = "modal-crud-htmx"
version = "1.0.0"
type = "ui-copy"
trust_level = "official"
manifest_sha256 = "9988776655443322998877665544332299887766554433229988776655443322"
installed_at = "2026-12-13T09:30:00+07:00"
installed_by = "ui"
is_ejected = false
wiring_apps = []
wiring_urls = []
env_keys = []

[[objects.files]]
path = "templates/cotton/modal_form.html"
sha256 = "abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789"
is_ejected = false
```

## 4. Kontrak File Registry Django Terisolasi (`ADR-03`)
Agar `radian-kit` tidak pernah menyunting `settings.py` atau `urls.py` utama milik developer, Template Utama hanya menambahkan 1 baris import ke file registry yang dikelola penuh oleh mesin kit:

```python
# config/kit_apps.py (Managed by radian-kit — jangan edit manual)
KIT_INSTALLED_APPS: list[str] = [
    "kit_audit",
]
```

```python
# config/kit_urls.py (Managed by radian-kit — jangan edit manual)
from django.urls import include, path

KIT_URLPATTERNS = [
    path("audit/", include("kit_audit.urls")),
]
```
