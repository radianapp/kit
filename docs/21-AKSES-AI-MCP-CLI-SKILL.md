# 21 — Akses AI: MCP, CLI, dan Skill

*Status: Aktif | Tanggal: 2026-12-20 | Tiket: W-042*

Dokumen ini menjelaskan tiga cara agen AI (dan pengembang) memakai radian-kit, kapan memilih yang mana, dan cara memasang serta mengujinya. Ketiganya memakai mesin yang sama, jadi hasilnya identik.

## 1. Ringkasan: pilih jalur

| Jalur | Peran | Pakai saat |
|---|---|---|
| **MCP** (`kit mcp`) | Jalur utama untuk agen AI | Mencari, merencanakan, memasang, dan memverifikasi komponen lewat alat terstruktur |
| **CLI** (`kit ...`) | Cadangan dan operasi lanjutan | Agen tanpa MCP, skrip, CI, serta `eject`, `pin`, `unpin`, `rollback`, `validate`, `detach` |
| **Skill** (`tool-radian-kit-use`) | Aturan main agen | Agar agen tahu kapan dan bagaimana memakai MCP atau CLI |

Tidak ada yang wajib. Namun kombinasi yang disarankan: **MCP + skill**, dengan CLI sebagai cadangan. MCP memberi alat, skill memberi disiplin: cari di katalog dulu, rencanakan, minta konfirmasi manusia, pasang, lalu verifikasi.

> Batas peran: radian-kit merakit fondasi dan komponen kode. Pengelolaan tiket, lease, dan gerbang mutu adalah tugas RAKIT, bukan radian-kit.

## 2. MCP

### 2.1 Apa itu

`kit mcp` menjalankan server lokal via stdio (JSON-RPC 2.0, satu pesan JSON per baris). Tidak ada akses jaringan dan tidak ada tool shell bebas. Server hanya melayani `initialize`, `ping`, `tools/list`, dan `tools/call`.

### 2.2 Enam tool

| Tool | Fungsi |
|---|---|
| `search_objects` | Cari objek katalog per kata kunci atau stack |
| `get_object_info` | Detail satu objek: versi, parameter, prasyarat, kunci env, wiring |
| `plan_project` | Susun rencana; mengembalikan `plan_id`, tidak mengubah disk |
| `apply_project` | Terapkan rencana berdasarkan `plan_id` (rollback otomatis bila gagal) |
| `verify_project` | Periksa checksum, wiring registry, dan kontrak env |
| `get_design_md` | Baca DESIGN.md dan token desain proyek |

### 2.3 Urutan kerja wajib

1. `search_objects`, lalu `get_object_info` untuk objek yang dipilih.
2. `plan_project`. Tampilkan ringkasan ke manusia dan **tunggu persetujuan**.
3. `apply_project` dengan `plan_id` yang sama, hanya setelah persetujuan.
4. `verify_project`, lalu laporkan hasilnya apa adanya.

`plan_id` disimpan di memori server. Bila server restart, `apply_project` menolak dan rencana harus dibuat ulang.

### 2.4 Pasang di Claude Code

Dengan `kit` terpasang global:

~~~bash
claude mcp add --scope user radian-kit -- kit mcp
~~~

Tanpa instalasi global, arahkan ke folder repo radian-kit:

~~~bash
claude mcp add --scope user radian-kit -- uv run --no-sync --directory <folder-radian-kit> kit mcp
~~~

`--no-sync` mencegah `uv` mengubah lingkungan saat server dijalankan. Untuk satu proyek saja, ganti `--scope user` dengan `--scope project`.

Klien lain (Cursor, Antigravity, dan sejenisnya) memakai bentuk `mcpServers`:

~~~json
{ "mcpServers": { "radian-kit": { "command": "kit", "args": ["mcp"] } } }
~~~

### 2.5 Uji koneksi

- Claude Code: `claude mcp list` harus menampilkan `radian-kit ... Connected`. Di sesi yang sedang berjalan, buka `/mcp` lalu reconnect.
- Visual Board: Pengaturan & AI, bagian MCP, tombol **Uji MCP** menjalankan server sungguhan lalu menampilkan daftar alatnya.

### 2.6 Catatan Windows

Saat server berjalan dari `.venv` repo, `radian-kit.exe` terkunci. Bila `pyproject.toml` berubah, atau `uv run` dan `rakit verify` gagal, tutup dulu sesi yang memegang MCP (sama seperti Visual Board).

## 3. CLI

### 3.1 Perintah utama

| Perintah | Fungsi |
|---|---|
| `kit init <folder> --preset <id>` | Proyek baru dari Template Utama dan komponen awal (`--dry-run` untuk pratinjau) |
| `kit add <@ns/slug> -p <proyek>` | Pasang objek beserta prasyaratnya (`--dry-run`, `--yes`, `--param k=v`) |
| `kit remove <slug> -p <proyek>` | Cabut objek (berkas yang Anda ubah tidak dihapus) |
| `kit verify -p <proyek>` | Checksum, wiring registry, kontrak env |
| `kit upgrade -p <proyek>` | Upgrade dengan pre-flight; berkas yang Anda ubah tidak ditimpa |
| `kit pin` / `kit unpin` | Tahan berkas dari `upgrade` |
| `kit eject` | Lepas objek atau berkas; milik Anda sepenuhnya |
| `kit rollback -p <proyek>` | Balikkan operasi terakhir lewat riwayat Git (`--dry-run`, `--yes`, `--force`) |
| `kit validate <objek>` | Uji objek di sandbox (untuk kontributor) |
| `kit detach -p <proyek>` | Lepas proyek dari radian-kit |
| `kit catalog`, `kit preset list` | Jelajahi katalog dan preset |
| `kit design`, `kit agents` | Kelola DESIGN.md dan sinkronkan AGENTS.md |
| `kit workspace restore-official` | Daftarkan ulang katalog `@official` bawaan |

Opsi lengkap tiap perintah: `kit <perintah> --help`.

### 3.2 Contoh alur

~~~bash
kit init ./proyek-baru --preset django-minimal
kit add @official/auth-rbac -p ./proyek-baru --dry-run
kit add @official/auth-rbac -p ./proyek-baru
kit verify -p ./proyek-baru
~~~

### 3.3 Stack yang didukung

Django, FastAPI, dan Flutter (satu adapter per stack). Pada Windows tanpa instalasi global, awali dengan `uv run --directory <folder-radian-kit>`.

## 4. Skill

### 4.1 Fungsi

Skill `tool-radian-kit-use` memberi agen aturan main memakai radian-kit: katalog dulu, plan lalu konfirmasi lalu apply, verify sesudahnya, jangan menyentuh `.env*` dan registry terkelola. Ia memilih antara MCP dan CLI sesuai kebutuhan.

Skill ini berbeda dari `tool-radian-kit-author`, yang dipakai untuk **membuat** objek katalog baru, bukan memakai komponen.

### 4.2 Pasang

Skill adalah folder berisi `SKILL.md` (dan berkas rujukan opsional). Letakkan di `~/.claude/skills/tool-radian-kit-use/` (Windows: `C:\Users\<nama>\.claude\skills\tool-radian-kit-use\`). Isi `SKILL.md` lengkap ada di Lampiran A; berkas rujukan `references/mcp.md` dan `references/cli.md` bersifat opsional karena isinya sudah tercakup di bab 2 dan 3 dokumen ini.

### 4.3 Kapan skill aktif

Agen memuatnya saat proyek punya `kit.yaml` atau `kit.lock.toml`, saat Anda menyebut radian-kit, `kit init`, `kit add`, atau "pasang komponen", atau saat tool MCP radian-kit tersedia.

## 5. Kombinasi yang disarankan untuk proyek aplikasi

1. Pasang MCP di scope user (bab 2.4).
2. Pasang skill (bab 4.2).
3. Jalankan `kit agents` (sinkron AGENTS.md) agar aturan dasar juga ada di proyek target.
4. Biarkan agen bekerja: mencari, merencanakan, meminta konfirmasi Anda, memasang, memverifikasi.
5. Fitur bisnis yang unik dikerjakan agen di atas fondasi itu, dengan tiket dan gerbang mutu dari RAKIT.

## 6. Pemecahan masalah

| Gejala | Penyebab | Tindakan |
|---|---|---|
| `claude mcp list` tidak menampilkan `Connected` | `kit` tidak ada di PATH | Pakai bentuk `uv run --no-sync --directory ...` (bab 2.4) |
| Tool radian-kit tidak muncul di sesi | Sesi dimulai sebelum MCP didaftarkan | Buka `/mcp` lalu reconnect, atau mulai sesi baru |
| `apply_project` menolak `plan_id` | Server restart; rencana hilang | Ulangi `plan_project` |
| `uv run` atau `rakit verify` gagal setelah `pyproject.toml` berubah | `radian-kit.exe` terkunci oleh MCP atau Visual Board | Tutup sesi yang memegang MCP atau Visual Board |
| Katalog `@official` kosong | Workspace dihapus (opt-out) atau katalog bawaan dimatikan | `kit workspace restore-official`; periksa env `RADIAN_KIT_BUNDLED_CATALOG` |
| `kit rollback` menolak | Pohon kerja Git tidak bersih atau berkas berubah | Commit atau simpan perubahan; `--force` hanya bila paham risikonya |

## Lampiran A. Isi `SKILL.md`

~~~~markdown
---
name: tool-radian-kit-use
description: Pakai radian-kit untuk merakit proyek dan komponen (Django, FastAPI, Flutter) lewat MCP (jalur utama) atau CLI (cadangan): cari komponen di katalog, rencanakan, minta konfirmasi manusia, pasang, lalu verifikasi, tanpa menulis ulang boilerplate. Pakai saat proyek punya kit.yaml atau kit.lock.toml, saat user menyebut radian-kit, kit init, kit add, "pasang komponen", "buat proyek dari template", atau saat tool MCP radian-kit (search_objects, plan_project, apply_project) tersedia. Bukan untuk membuat objek katalog baru (pakai tool-radian-kit-author) dan bukan untuk tiket RAKIT (pakai tool-rakit).
metadata:
  version: "1.0.0"
  status: active
  domain: tool
  type: tool
  phase: build
  tags: "radian-kit, mcp, cli, scaffolding, katalog"
  last-reviewed: "2026-12-20"
---
# Tool: Pakai radian-kit

radian-kit merakit fondasi dan komponen kode secara deterministik dan lokal. Bukan manajer tiket (itu RAKIT).

## Prinsip

1. **Katalog dulu, tulis sendiri belakangan.** Sebelum menulis auth, modal CRUD, toast, audit, pengaturan, CI, dst., cari di katalog. Tulis manual hanya bila tidak ada.
2. **Plan, konfirmasi, apply.** Jangan memasang tanpa rencana yang sudah dilihat manusia.
3. **Jangan edit berkas hasil pasang secara diam-diam.** Berkas yang Anda ubah dilindungi `upgrade`, tetapi jangan ubah registry terkelola (`config/kit_*.py`, `app/kit_registry.py`, `lib/kit/*.dart`) selain lewat `add`/`remove`.
4. **Verifikasi setelah setiap perubahan.** Lalu jalankan tes proyek sendiri.
5. **Rahasia.** Jangan membaca atau menulis `.env`; isi hanya `.env.sample`. Kunci env komponen ada di kontrak `env_keys`.

## Jalur utama: MCP (`kit mcp`, stdio, 6 tool, tanpa shell)

Pasang sekali: `claude mcp add radian-kit -- kit mcp` (tanpa instalasi global: `uv run --directory <folder radian-kit> kit mcp`).

Urutan kerja:

1. `search_objects` lalu `get_object_info` untuk memahami param, prasyarat, env, dan berkas yang disentuh.
2. `plan_project` menghasilkan `plan_id` dan ringkasan perubahan. **Tampilkan ke user dan tunggu persetujuan.**
3. `apply_project` dengan `plan_id` itu (hanya setelah "ya").
4. `verify_project` lalu laporkan hasil apa adanya (healthy / perlu perhatian).
5. `get_design_md` untuk token desain sebelum menulis UI.

Detail: `references/mcp.md`.

## Cadangan: CLI

Pakai bila agen tidak mendukung MCP, atau untuk operasi yang belum ada di MCP (`eject`, `pin`, `unpin`, `rollback`, `validate`, `detach`). Selalu pratinjau dengan `--dry-run` bila tersedia. Detail dan contoh: `references/cli.md`.

## Pilih jalur

| Kebutuhan | Pakai |
|---|---|
| Cari, rencanakan, pasang, verifikasi | MCP |
| Agen tanpa MCP, skrip, CI | CLI |
| upgrade | MCP atau CLI |
| eject, pin, rollback, validate, detach | CLI |

## Checklist

- [ ] Katalog dicari sebelum menulis boilerplate
- [ ] Rencana ditunjukkan dan disetujui sebelum apply
- [ ] `verify` dijalankan dan dilaporkan jujur
- [ ] Tidak menyentuh `.env*`; registry terkelola tidak diedit tangan
- [ ] Objek baru untuk katalog dibuat lewat `tool-radian-kit-author`, bukan skill ini

## Keluaran akhir (serah terima)

```yaml
radian_kit_use:
  jalur: "mcp|cli"
  objek_dipasang: ["@ns/slug"]
  plan_dikonfirmasi: true|false
  verify: "healthy|perlu_perhatian|gagal"
  catatan: ""
```
~~~~
