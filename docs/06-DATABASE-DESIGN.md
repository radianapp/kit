# Database & Local State Design — radian-kit

| Version | Status | Date | Owner |
|---|---|---|---|
| 1.0 | Reviewed | 2026-12-13 | Rahadian Hadi |

`radian-kit` menerapkan arsitektur penyimpanan hibrida *local-first* (**ADR-02**):
1. **Berkas di Repositori Proyek Target (ikut Git):** `kit.yaml` (resep deklaratif) dan `kit.lock.toml` (versi terpasang + checksum SHA-256 tiap file salinan).
2. **Database SQLite Lokal (`~/.radian-kit/state.db`):** Menyimpan indeks katalog lintas workspace, daftar proyek lokal, dan riwayat audit terpusat untuk pencarian cepat di Visual Board, CLI, dan MCP.

## Entities

### 1. `workspaces` (Modul: Multi-Workspace)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | `INTEGER PK` | Identitas unik workspace |
| `namespace` | `TEXT UNIQUE NOT NULL` | Prefix unik (mis. `local`, `official`, `community-x`) |
| `display_name` | `TEXT NOT NULL` | Nama ramah di UI |
| `trust_level` | `TEXT NOT NULL` | `local` / `official` / `community` |
| `source_type` | `TEXT NOT NULL` | `directory` / `git` |
| `source_uri` | `TEXT NOT NULL` | Path lokal atau URL repo Git |
| `last_synced_at` | `TEXT` | Timestamp ISO-8601 sinkronisasi terakhir |

### 2. `kit_objects` (Modul: Kontrak & Indeks Objek)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | `INTEGER PK` | Identitas unik objek |
| `workspace_id` | `INTEGER FK` | Merujuk `workspaces.id` |
| `slug` | `TEXT NOT NULL` | Nama pendek objek dalam namespace |
| `version` | `TEXT NOT NULL` | SemVer (mis. `1.2.0`) |
| `object_type` | `TEXT NOT NULL` | `template` / `package` / `ui-copy` / `command` / `utility` |
| `title` | `TEXT NOT NULL` | Judul bahasa manusia untuk kartu UI |
| `summary` | `TEXT NOT NULL` | Penjelasan singkat bebas jargon |
| `manifest_json` | `TEXT NOT NULL` | Kontrak lengkap (parameter, dependensi, stack, env contract) |
| `manifest_sha256` | `TEXT NOT NULL` | Sidik jari integritas manifest |

### 3. `managed_projects` (Modul: Proyek Target)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | `INTEGER PK` | Identitas proyek lokal |
| `name` | `TEXT NOT NULL` | Nama proyek |
| `root_path` | `TEXT UNIQUE NOT NULL` | Path absolut folder proyek di mesin lokal |
| `base_template_ref` | `TEXT NOT NULL` | Referensi Template Utama (mis. `@official/django-web@1.0.0`) |
| `health_status` | `TEXT NOT NULL` | `healthy` / `modified_local` / `needs_attention` / `missing` |
| `last_verified_at` | `TEXT` | Timestamp pemeriksaan terakhir |

### 4. `installed_objects` (Modul: Lockfile Mirror & Drift Check)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | `INTEGER PK` | Identitas relasi |
| `project_id` | `INTEGER FK` | Merujuk `managed_projects.id` |
| `object_ref` | `TEXT NOT NULL` | `@namespace/slug` |
| `installed_version` | `TEXT NOT NULL` | Versi terpasang saat ini |
| `is_ejected` | `INTEGER DEFAULT 0` | `1` jika dilepas dari pelacakan upgrade (v0.2) |
| `files_checksum_json` | `TEXT NOT NULL` | Peta `{relative_path: sha256}` untuk deteksi modifikasi lokal |
| `installed_at` | `TEXT NOT NULL` | Timestamp pemasangan |

### 5. `audit_events` (Modul: Jejak Audit & Laporan)
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | `INTEGER PK` | Identitas kejadian |
| `project_id` | `INTEGER FK` | Merujuk `managed_projects.id` (nullable untuk aksi workspace) |
| `actor` | `TEXT NOT NULL` | `ui` / `cli` / `mcp-agent` |
| `action` | `TEXT NOT NULL` | `init` / `add` / `remove` / `verify` / `upgrade` / `eject` / `rollback` / `harvest` |
| `status` | `TEXT NOT NULL` | `success` / `blocked` / `failed` / `rolled_back` |
| `summary` | `TEXT NOT NULL` | Ringkasan bahasa manusia untuk tab Riwayat Audit |
| `detail_json` | `TEXT NOT NULL` | Daftar file, paket, dan hasil cek (tanpa nilai rahasia/env) |
| `created_at` | `TEXT NOT NULL` | Timestamp ISO-8601 |

## Relationships

```text
workspaces (1) ──────< (N) kit_objects
managed_projects (1) ──< (N) installed_objects
managed_projects (1) ──< (N) audit_events
```

## Indexing Strategy
- `UNIQUE(workspace_id, slug, version)` pada `kit_objects` untuk mencegah duplikasi versi dalam satu namespace.
- `INDEX idx_kit_objects_type_slug ON kit_objects(object_type, slug)` untuk pencarian instan di katalog Visual Board dan MCP.
- `INDEX idx_installed_project_ref ON installed_objects(project_id, object_ref)` untuk *drift check* dan pengecekan kompatibilitas cepat.
- `INDEX idx_audit_project_time ON audit_events(project_id, created_at DESC)` untuk menampilkan riwayat audit terbaru secara instan.

## Retention and Deletion
Selaras dengan [`docs/09-LEGAL-COMPLIANCE.md`](09-LEGAL-COMPLIANCE.md):
- Seluruh data berada 100% di mesin lokal pengguna; tidak ada data pribadi pihak ketiga yang dikirim ke server pengelola.
- Tidak ada nilai variabel lingkungan rahasia (`.env`, API key, token) yang boleh masuk ke `audit_events.detail_json` atau `kit.lock.toml`.
- Retensi log audit default: **disimpan lokal tanpa batas waktu** atau dapat dipangkas otomatis oleh pengguna (opsi: 90 hari / 365 hari / hapus semua lewat `radian-kit audit prune`).
- Menghapus proyek dari daftar (`projects forget`) menghapus baris di `managed_projects`, `installed_objects`, dan `audit_events` terkait secara *cascade* tanpa menghapus folder kode proyek di disk.

## Migration Notes
- Mode SQLite menggunakan `PRAGMA journal_mode=WAL` dan `PRAGMA foreign_keys=ON` agar akses bersamaan dari CLI, UI lokal, dan MCP server tidak saling mengunci (*database locked*).
- Skema dikelola dengan nomor versi `PRAGMA user_version` dan skrip migrasi SQL deterministik yang otomatis berjalan saat `radian-kit` diperbarui versinya, didahului salinan cadangan `state.db.bak` sebelum migrasi naik versi.
