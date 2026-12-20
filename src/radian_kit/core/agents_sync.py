"""Sinkronisasi blok ``AGENTS.md`` di proyek target: aturan kerja radian-kit + petunjuk & jejak ``DESIGN.md``.

Blok dibatasi ``<!-- radian-kit:agents:begin -->`` / ``<!-- radian-kit:agents:end -->`` dan dibangkitkan
deterministik; teks developer di luar blok tidak pernah diubah. ``CLAUDE.md`` dan berkas lain tidak disentuh.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from radian_kit.core.fsutil import replace_file
from radian_kit.core.planner import PlanError, load_project_state

AGENTS_FILE = "AGENTS.md"
BEGIN = "<!-- radian-kit:agents:begin -->"
END = "<!-- radian-kit:agents:end -->"


class AgentsSyncError(Exception):
    """Sinkronisasi ``AGENTS.md`` ditolak atau gagal."""


@dataclass
class AgentsSyncResult:
    path: Path
    action: str  # created | updated | unchanged | disabled
    design_sha256: str | None = None


RULES = """## Panduan Proyek Dikelola radian-kit
Proyek ini menggunakan `radian-kit` (lihat `kit.yaml` dan `kit.lock.toml`).
1. Sebelum menulis fitur, halaman UI, atau perintah baru dari nol, panggil tool MCP `search_objects` untuk \
memeriksa apakah komponen sudah tersedia di katalog.
2. Jangan menyunting manual file `config/kit_apps.py`, `config/kit_urls.py`, dan `config/kit_middleware.py`; \
ketiganya dikelola otomatis oleh `radian-kit`.
3. Untuk memasang atau mencabut objek, selalu jalankan `plan_project` terlebih dahulu, tampilkan \
`human_summary`-nya, lalu minta konfirmasi pengguna sebelum `apply_project` dengan `plan_id` dari rencana itu. \
Objek dari workspace Komunitas memerlukan persetujuan eksplisit pengguna (`approve_community`).
4. Sebelum menyatakan pekerjaan selesai, jalankan `verify_project` untuk memastikan integritas komponen dan \
variabel lingkungan.
5. Jangan menjalankan `manage.py migrate` atau menghapus data database tanpa izin pengguna."""


RULES_FASTAPI = (
    RULES.replace(
        "ketiganya dikelola otomatis oleh `radian-kit`.",
        "dikelola otomatis oleh `radian-kit`.",
    )
    .replace(
        "`config/kit_apps.py`, `config/kit_urls.py`, dan `config/kit_middleware.py`",
        "`app/kit_registry.py` (router, middleware, dan hook lifespan didaftarkan lewat `radian-kit`, bukan "
        "`app/main.py`)",
    )
    .replace(
        "Jangan menjalankan `manage.py migrate` atau menghapus data database tanpa izin pengguna.",
        "Jangan menjalankan migrasi basis data (mis. `alembic upgrade`) atau menghapus data tanpa izin pengguna.",
    )
)
RULES_FLUTTER = RULES.replace(
    "`config/kit_apps.py`, `config/kit_urls.py`, dan `config/kit_middleware.py`; ketiganya dikelola otomatis",
    "`lib/kit/kit_routes.dart` dan `lib/kit/kit_providers.dart`; keduanya dikelola otomatis",
).replace(
    "Jangan menjalankan `manage.py migrate` atau menghapus data database tanpa izin pengguna.",
    "Ikuti konvensi skill `stack-flutter` (feature-first, Riverpod, GoRouter); jalankan `flutter analyze` dan "
    "`flutter test` sebelum menyatakan selesai, dan laporkan bila SDK tidak tersedia.",
)
_RULES_BY_STACK = {"fastapi": RULES_FASTAPI, "flutter": RULES_FLUTTER}


def _design_section(design_sha: str | None, sources: list[str]) -> str:
    lines = ["## Panduan Desain (`DESIGN.md`)"]
    if design_sha is None:
        lines += [
            "Proyek ini belum memiliki `DESIGN.md` terkelola. Bila memakai objek UI bertoken desain, jalankan "
            "`radian-kit design sync`.",
        ]
        return "\n".join(lines)
    lines += [
        "Sebelum membuat atau mengubah tampilan, baca `DESIGN.md` di root proyek (atau panggil tool MCP "
        "`get_design_md`). Pakai token warna, tipografi, dan spacing di dalamnya; jangan mengarang nilai baru.",
        "Blok terkelola `DESIGN.md` dibangkitkan `radian-kit design sync`; jangan disunting di dalam blok itu.",
        f"- Versi blok (SHA-256): `{design_sha}`",
    ]
    lines += [f"- Sumber: `{s}`" for s in sources] or ["- Sumber: (belum ada)"]
    return "\n".join(lines)


def build_block(design_sha: str | None = None, sources: list[str] | None = None, stack: str = "django") -> str:
    return "\n".join(
        [
            BEGIN,
            "<!-- Dibangkitkan radian-kit (`radian-kit agents sync`). Jangan sunting di dalam blok ini. -->",
            "",
            _RULES_BY_STACK.get(stack, RULES),
            "",
            _design_section(design_sha, list(sources or [])),
            END,
        ]
    )


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    replace_file(tmp, path)


def compose(existing: str | None, block: str) -> str:
    if existing is None or not existing.strip():
        return block + "\n"
    existing = existing.replace("\r\n", "\n")
    b, e = existing.count(BEGIN), existing.count(END)
    if b == 0 and e == 0:
        return existing.rstrip("\n") + "\n\n" + block + "\n"
    if b == 1 and e == 1 and existing.index(BEGIN) < existing.index(END):
        start, stop = existing.index(BEGIN), existing.index(END) + len(END)
        return existing[:start] + block + existing[stop:]
    raise AgentsSyncError("Penanda blok radian-kit di AGENTS.md rusak (harus tepat satu pasang begin/end berurutan).")


def sync_agents_md(project_root: Path | str, *, force: bool = False, dry_run: bool = False) -> AgentsSyncResult:
    """Tulis/perbarui blok ``AGENTS.md``. ``force`` mengabaikan ``ai.sync_agents_md: false`` di ``kit.yaml``."""
    root = Path(project_root).resolve()
    try:
        state = load_project_state(root)
    except PlanError as exc:
        raise AgentsSyncError(str(exc)) from exc
    if state.recipe is None or state.lock is None:
        raise AgentsSyncError(f"{root} bukan proyek radian-kit (tidak ada kit.yaml / kit.lock.toml).")
    target = root / AGENTS_FILE
    if not state.recipe.ai.sync_agents_md and not force:
        return AgentsSyncResult(target, "disabled")
    design = state.lock.design_md
    block = build_block(design.sha256 if design else None, design.sources if design else [], state.recipe.project.stack)
    existing = target.read_text(encoding="utf-8") if target.is_file() else None
    document = compose(existing, block)
    action = (
        "created" if existing is None else ("unchanged" if document == existing.replace("\r\n", "\n") else "updated")
    )
    if action != "unchanged" and not dry_run:
        _atomic_write(target, document)
    return AgentsSyncResult(target, action, design.sha256 if design else None)


def is_current(project_root: Path | str) -> bool:
    """True bila blok ``AGENTS.md`` sudah sama dengan keadaan proyek (aturan + jejak ``DESIGN.md`` terbaru)."""
    try:
        return sync_agents_md(project_root, force=True, dry_run=True).action == "unchanged"
    except AgentsSyncError:
        return False
