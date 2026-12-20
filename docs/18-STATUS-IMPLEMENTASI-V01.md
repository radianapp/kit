# Status Implementasi v0.1 — radian-kit

| Versi | Status | Tanggal | Pemilik |
|---|---|---|---|
| 1.0 | Draf (menunggu UAT) | 2026-12-19 | Rahadian Hadi |

Dokumen ini mensinkronkan spesifikasi (`02-PRD`, `05-WIREFRAME`, `15-MCP-DB-AND-STARTER-CATALOG`, `17-STACK-ADAPTER-CONTRACT`) dengan kode v0.1 yang benar-benar ada, termasuk simpangan yang disengaja.

## Ringkasan Tiket

| Tiket | Fitur | Modul utama |
|---|---|---|
| W-001 | Skema v1.1 & `state.db` | `core/schemas.py`, `core/db.py` |
| W-002 | Multi-workspace & katalog | `core/workspaces.py`, `cli/workspace.py`, `cli/catalog.py` |
| W-003 | `StackAdapter` & Django | `adapters/base.py`, `adapters/django.py` |
| W-004 | Resolver, planner, installer, verifier | `core/resolver.py`, `planner.py`, `installer.py`, `verifier.py` |
| W-005 | `DESIGN.md` & design tokens | `core/design_md.py`, `cli/design.py` |
| W-006 | Visual Board desktop lokal | `ui/` |
| W-007 | MCP, `AGENTS.md`, LLM | `mcp/`, `core/agents_sync.py`, `adapters/llm.py` |
| W-008 | Katalog `@official`, CI, rilis | `catalog/official/`, `.github/workflows/`, `scripts/` |

## Perintah CLI v0.1

`init`, `add`, `remove`, `verify`, `detach`, `new-object`, `workspace add|list|sync|remove`, `catalog search|info`,
`design search|pull|sync|export`, `agents sync`, `projects forget`, `audit prune`, `ui`, `mcp`.

Simpangan dari dokumen lama: `radian-kit apply --dry-run` pada `05-WIREFRAME` dipetakan ke `add/remove --dry-run`;
`radian-kit projects list`, `backup export|restore`, `upgrade`, `rollback`, dan `harvest` belum ada (v0.2/v0.3).

## DESIGN.md

- Objek UI mendeklarasikan `design_md` (`path` fragmen Markdown dan/atau `tokens`) di `kit-object.yaml`.
- `design sync` menulis satu blok terkelola di `DESIGN.md` (dibatasi penanda `radian-kit:design:begin/end`); teks developer di luar blok tidak diubah.
- SHA-256 blok dicatat di `kit.lock.toml` (`[design_md]`); suntingan tangan di dalam blok ditolak kecuali `--force`.
- Sinkron otomatis saat `add`/`init` **belum** ada; jalankan `design sync` setelahnya.

## Visual Board

- `radian-kit ui` membuka server `127.0.0.1` (port acak, token sesi, cookie `SameSite=Strict`, cek Host/Origin, CSP bernonce).
- Jendela memakai `pywebview` bila terpasang (tidak menjadi dependensi wajib), selain itu Edge/Chrome `--app`, lalu peramban biasa.
- Halaman memakai CSS bergaya Dasa UI v3 dan JavaScript murni tanpa CDN; **bukan** bundel Dasa UI/HTMX resmi.
- Belum ada: upgrade, rollback, harvest.

## MCP Server & AGENTS.md

- `radian-kit mcp` (stdio, JSON-RPC 2.0, tanpa dependensi tambahan) menyediakan 6 tool: `search_objects`, `get_object_info`, `plan_project`, `apply_project`, `verify_project`, `get_design_md`. Dokumen `15` menyebut 5 tool; `get_design_md` ditambahkan oleh W-007.
- `apply_project` menolak mutasi tanpa `plan_id` valid dari `plan_project` pada sesi yang sama; objek Komunitas perlu `approve_community=true`.
- `radian-kit agents sync` menulis blok `AGENTS.md` (aturan kerja + jejak SHA-256 `DESIGN.md`); `verify_project` melaporkan `agents_md_current`.
- `adapters/llm.py`: `off` (default), Ollama lokal (hanya loopback), BYOK (https, kunci dari variabel lingkungan). Operasi inti tidak memanggilnya.

## Katalog `@official` v0.1

2 Base Template (`django-web`, `django-api`) dan 8 komponen Gelombang 1 (`dasa-ui-base`, `dashboard-shell`,
`landing-legal-pages`, `modal-crud-htmx`, `toast-notifications`, `auth-rbac`, `audit-log`, `just-commands`).

Diverifikasi dengan Django nyata (lihat CI job `e2e-django`): `manage.py check`, tes bawaan template, skema OpenAPI
tanpa peringatan, render halaman landing, dan `migrate` dengan seluruh komponen Gelombang 1.

Catatan jujur:

- **CSP ketat** pada `django-web` belum diterapkan (tidak diverifikasi pada Django 5.2 maupun 6); header keamanan dasar `SecurityMiddleware` aktif pada produksi.
- `dasa-ui-base` berisi token/CSS ringkas bergaya Dasa UI v3, bukan seluruh pustaka; HTMX tidak ikut dibundel (petunjuk memasangnya ada di `base.html`).
- `auth-rbac` memasang `django-allauth`; peran Admin/Staff/Member dibuat sebagai Group Django oleh developer (belum ada mixin otorisasi).
- Teks `landing-legal-pages` hanya kerangka; wajib ditinjau penasihat hukum.

## CI & Rilis

- `ci.yml`: matriks `ubuntu/macos/windows` × Python 3.12/3.13 — `ruff`, tes paralel (`pytest-xdist`, `-n auto`) dengan cakupan Core ≥ 85 %, E2E smoke paralel; job `e2e-django` terpisah.
- Verifikasi lokal: `rakit verify` per tiket memakai tes terarah (`verify_targeted: true`); suite penuh paralel sebelum rilis (G3). Terukur: suite penuh serial 255 detik → paralel 87 detik (551 tes, 8 inti).
- `release.yml`: tag `vX.Y.Z` → uji → `uv build` → PyPI lewat OIDC Trusted Publishing (tanpa token statis) → GitHub Release. Tag harus sama dengan `radian_kit.__version__`.
- Versi aksi GitHub dipin per mayor (`@v4`, `@v6`, `@release/v1`), belum per SHA; workflow **belum pernah dijalankan** di GitHub dan perlu dilihat hijau sekali sebelum rilis.
- `uv tool install radian-kit` baru dapat dicoba setelah rilis pertama ke PyPI (lingkungan `pypi` dan Trusted Publisher perlu dikonfigurasi pemilik repo).

## Batas yang Diketahui

- Audit event design/MCP memakai aksi `add` (CHECK `audit_events.action` belum memuat `design`); perlu migrasi `state.db` v2.
- `plan_id` MCP/UI hanya hidup di memori proses.
- Hook komunitas hanya dapat disetujui lewat CLI (`--approve-hooks`).
