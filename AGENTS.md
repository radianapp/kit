# AGENTS.md — Panduan Kontributor dan Agen AI

Panduan singkat untuk manusia dan agen AI yang bekerja di repositori `radian-kit`.

## 1. Ringkasan
`radian-kit` adalah komposer proyek dan pengelola siklus hidup komponen yang lokal-first: `init`, `add`, `remove`, `upgrade`, `eject`, `pin`, `rollback`, `verify`, `validate`, dan `detach`, plus Visual Board (`kit ui`) dan MCP server lokal (`kit mcp`). Stack: Python 3.12+, Typer, Pydantic v2, Copier, SQLite. Adapter stack: Django, FastAPI, Flutter. Dokumentasi: [`docs/`](docs/) dan [kit.radian.web.id](https://kit.radian.web.id).

## 2. Perintah
Selalu pakai `uv` (jangan `pip` atau `poetry` langsung).

```bash
uv sync                                  # pasang dependensi
uv run ruff check .                      # lint
uv run pytest -n auto                    # suite penuh paralel
uv run pytest tests/core --no-cov -q     # tes terarah
uv run kit --help                        # CLI
```

Tes E2E dengan framework sungguhan (Django, FastAPI) memakai `uv run --with ...`; daftar paketnya ada di `.github/workflows/ci.yml`.

## 3. Struktur
- `src/radian_kit/core/` — mesin deterministik (planner, installer, resolver, lockfile). Tidak boleh mengimpor `adapters.llm`.
- `src/radian_kit/adapters/` — `StackAdapter` per stack (django, fastapi, flutter).
- `src/radian_kit/cli/`, `ui/`, `mcp/` — antarmuka CLI, Visual Board, dan MCP.
- `catalog/official/` — objek dan template resmi (`kit-object.yaml`).
- `schemas/`, `docs/`, `site/`, `tests/`.

## 4. Aturan
1. Setiap perubahan fungsi disertai tes. Jalankan lint dan tes terkait sebelum commit.
2. Setiap perubahan perilaku, antarmuka, atau dokumentasi menambah satu butir di bagian `## Belum Dirilis` pada `CHANGELOG.md`.
3. Dokumen di `docs/` ditulis sebagai `.md` lalu dirender ke `.html` mandiri (tanpa CDN).
4. Berkas yang tidak boleh dibuka, diubah, atau dikirim: `.env*`, `*.pem`, `*.key`, folder `secrets/`. Contoh variabel hanya di `.env.sample`.
5. Operasi `add`/`remove`/`upgrade` tidak boleh menimpa berkas yang diubah pengguna.

## 5. Memakai radian-kit dari agen AI
Pasang MCP: `claude mcp add radian-kit -- kit mcp`. Urutan kerja: `search_objects`, `get_object_info`, `plan_project`, minta konfirmasi manusia, `apply_project`, `verify_project`. Panduan lengkap: [`docs/21-AKSES-AI-MCP-CLI-SKILL.html`](docs/21-AKSES-AI-MCP-CLI-SKILL.html).

## 6. Batas peran
`radian-kit` merakit fondasi dan komponen kode. Ia bukan manajer tiket atau orkestrator agen.
