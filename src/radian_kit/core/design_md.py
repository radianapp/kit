"""``DESIGN.md`` untuk AI coding agent: parser, validator, dan generator/merger berbasis design tokens objek UI.

Berkas ``DESIGN.md`` proyek target memuat satu *blok terkelola* yang dibatasi penanda
``<!-- radian-kit:design:begin -->`` / ``<!-- radian-kit:design:end -->``. Isi blok dibangkitkan
secara deterministik (urutan sumber tetap, tanpa cap waktu) dari ``design_md`` di ``kit-object.yaml``;
teks di luar blok adalah milik developer dan tidak pernah disentuh. SHA-256 blok dicatat di
``kit.lock.toml`` (``[design_md]``) sehingga suntingan tangan di dalam blok terdeteksi sebelum ditimpa.
"""

from __future__ import annotations

import contextlib
import hashlib
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from radian_kit.core.db import StateDB
from radian_kit.core.fsutil import replace_file
from radian_kit.core.planner import LOCK_FILE, PlanError, load_project_state, object_source_dir
from radian_kit.core.schemas import (
    SECRET_LIKE_RE,
    DesignMdSpec,
    LockedDesignMd,
    dump_lockfile,
    load_lockfile,
)
from radian_kit.core.workspaces import CatalogEntry, CatalogError, get_object

DESIGN_FILE = "DESIGN.md"
BEGIN = "<!-- radian-kit:design:begin -->"
END = "<!-- radian-kit:design:end -->"
MAX_FRAGMENT_BYTES = 64 * 1024
MAX_TOKEN_VALUE = 200

# Judul bab wajib pada blok terkelola (urutan tetap).
SEC_COLORS = "Palet Warna"
SEC_TYPO = "Tipografi"
SEC_SPACING = "Spacing"
SEC_COMPONENTS = "Pola Komponen"
SEC_DO_DONT = "Do & Don't"
REQUIRED_SECTIONS = (SEC_COLORS, SEC_TYPO, SEC_SPACING, SEC_COMPONENTS, SEC_DO_DONT)

# Alias kunci token -> kunci kanonik.
_ALIASES = {
    "color": "colors",
    "colors": "colors",
    "colour": "colors",
    "palette": "colors",
    "palet": "colors",
    "typography": "typography",
    "typo": "typography",
    "font": "typography",
    "fonts": "typography",
    "tipografi": "typography",
    "spacing": "spacing",
    "space": "spacing",
    "radius": "spacing",
    "components": "components",
    "component": "components",
    "komponen": "components",
    "do": "do",
    "dos": "do",
    "dont": "dont",
    "donts": "dont",
    "don't": "dont",
}
_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\- /]{0,63}$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_ACTIVE_HTML_RE = re.compile(r"<\s*(script|iframe|object|embed)\b|\bjavascript:", re.IGNORECASE)


class DesignMdError(Exception):
    """Operasi ``DESIGN.md`` gagal atau ditolak."""


# =============================================================================
# Model
# =============================================================================


@dataclass(frozen=True)
class DesignTokens:
    """Token ternormalisasi: setiap bagian berupa ``nama -> nilai`` (teks satu baris) atau daftar butir."""

    colors: dict[str, str] = field(default_factory=dict)
    typography: dict[str, str] = field(default_factory=dict)
    spacing: dict[str, str] = field(default_factory=dict)
    components: dict[str, str] = field(default_factory=dict)
    do: tuple[str, ...] = ()
    dont: tuple[str, ...] = ()
    extra: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        parts = (self.colors, self.typography, self.spacing, self.components, self.do, self.dont, self.extra)
        return not any(parts)


@dataclass(frozen=True)
class DesignFragment:
    """Kontribusi satu objek terhadap ``DESIGN.md``."""

    object_id: str  # @ns/slug
    ref: str  # @ns/slug@versi
    title: str
    trust_label: str
    tokens: DesignTokens
    body: str = ""


@dataclass
class MergeResult:
    block: str
    sources: list[str]
    conflicts: list[str] = field(default_factory=list)

    @property
    def sha256(self) -> str:
        return block_sha256(self.block)


@dataclass
class ParsedDesignMd:
    """Hasil parse struktur ``DESIGN.md``."""

    headings: list[tuple[int, str]]
    has_block: bool
    block: str | None
    before: str
    after: str
    problems: list[str] = field(default_factory=list)

    @property
    def sections(self) -> list[str]:
        return [t for lvl, t in self.headings if lvl == 2]


@dataclass
class SyncResult:
    path: Path
    action: str  # created | updated | unchanged
    sources: list[str]
    conflicts: list[str]
    sha256: str
    audit_event_id: int | None = None


# =============================================================================
# Normalisasi token
# =============================================================================


def _text(value: Any, where: str) -> str:
    if isinstance(value, bool) or value is None or isinstance(value, (dict, list, tuple, set)):
        raise DesignMdError(f"Nilai token '{where}' harus berupa teks atau angka.")
    s = " ".join(str(value).split())
    if not s:
        raise DesignMdError(f"Nilai token '{where}' kosong.")
    if len(s) > MAX_TOKEN_VALUE:
        raise DesignMdError(f"Nilai token '{where}' terlalu panjang (>{MAX_TOKEN_VALUE} karakter).")
    if SECRET_LIKE_RE.search(s) or _ACTIVE_HTML_RE.search(s):
        raise DesignMdError(f"Nilai token '{where}' ditolak (tampak rahasia atau konten aktif).")
    return s


def _flatten(prefix: str, value: Any, out: dict[str, str]) -> None:
    if isinstance(value, Mapping):
        for k in sorted(value, key=str):
            key = str(k)
            if not _KEY_RE.match(key):
                raise DesignMdError(f"Nama token tidak valid: {key!r}")
            _flatten(f"{prefix}.{key}" if prefix else key, value[k], out)
    elif isinstance(value, (list, tuple)):
        out[prefix] = ", ".join(_text(v, prefix) for v in value)
    else:
        out[prefix] = _text(value, prefix)


def _mapping_section(raw: Any, name: str) -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(raw, Mapping):
        _flatten("", raw, out)
    else:  # skalar/daftar tanpa nama: jadikan satu entri bernama sesuai bagian
        _flatten(name, raw, out)
    return dict(sorted(out.items()))


def _bullets(raw: Any, name: str) -> tuple[str, ...]:
    items = raw if isinstance(raw, (list, tuple)) else [raw]
    return tuple(_text(i, name) for i in items)


def normalize_tokens(raw: Mapping[str, Any] | None) -> DesignTokens:
    """Normalisasi ``design_md.tokens`` bebas-bentuk menjadi ``DesignTokens`` deterministik."""
    if not raw:
        return DesignTokens()
    mapped: dict[str, Any] = {}
    extra: dict[str, dict[str, str]] = {}
    for key in sorted(raw, key=str):
        name = str(key)
        canon = _ALIASES.get(name.lower())
        if canon is None:
            if not _KEY_RE.match(name):
                raise DesignMdError(f"Nama bagian token tidak valid: {name!r}")
            extra[name] = _mapping_section(raw[key], name)
        elif canon in ("do", "dont"):
            mapped[canon] = (*mapped.get(canon, ()), *_bullets(raw[key], name))
        else:
            merged = {**mapped.get(canon, {}), **_mapping_section(raw[key], name)}
            mapped[canon] = dict(sorted(merged.items()))
    return DesignTokens(
        colors=mapped.get("colors", {}),
        typography=mapped.get("typography", {}),
        spacing=mapped.get("spacing", {}),
        components=mapped.get("components", {}),
        do=mapped.get("do", ()),
        dont=mapped.get("dont", ()),
        extra=extra,
    )


# =============================================================================
# Fragmen dari objek katalog
# =============================================================================


def _demote_headings(text: str, floor: int = 4) -> str:
    """Geser heading fragmen agar selalu di bawah heading objek (level >= ``floor``)."""
    out: list[str] = []
    fenced = False
    for line in text.splitlines():
        if _FENCE_RE.match(line):
            fenced = not fenced
        m = None if fenced else _HEADING_RE.match(line)
        if m:
            level = min(max(len(m.group(1)) + 3, floor), 6)
            line = f"{'#' * level} {m.group(2)}"
        out.append(line)
    return "\n".join(out).strip()


def _read_body(source_dir: Path, rel: str, ref: str) -> str:
    path = (source_dir / rel).resolve()
    if not path.is_relative_to(source_dir.resolve()):
        raise DesignMdError(f"design_md.path '{rel}' pada {ref} keluar dari folder objek.")
    if not path.is_file():
        raise DesignMdError(f"design_md.path '{rel}' pada {ref} tidak ditemukan.")
    raw = path.read_bytes()
    if len(raw) > MAX_FRAGMENT_BYTES:
        raise DesignMdError(f"Fragmen DESIGN.md {ref} terlalu besar (>{MAX_FRAGMENT_BYTES // 1024} KB).")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DesignMdError(f"Fragmen DESIGN.md {ref} bukan UTF-8.") from exc
    if BEGIN in text or END in text:
        raise DesignMdError(f"Fragmen DESIGN.md {ref} memuat penanda blok radian-kit.")
    if _ACTIVE_HTML_RE.search(text) or SECRET_LIKE_RE.search(text):
        raise DesignMdError(f"Fragmen DESIGN.md {ref} ditolak (konten aktif atau tampak rahasia).")
    return _demote_headings(text.replace("\r\n", "\n"))


def has_design(entry: CatalogEntry) -> bool:
    return bool(entry.manifest.get("design_md"))


def fragment_from_entry(db: StateDB, entry: CatalogEntry) -> DesignFragment:
    """Bangun fragmen dari ``design_md`` objek katalog; galat jika objek tidak mendeklarasikannya."""
    raw = entry.manifest.get("design_md")
    if not raw:
        raise DesignMdError(f"{entry.ref} tidak mendeklarasikan design_md.")
    try:
        spec = DesignMdSpec.model_validate(raw)
    except ValidationError as exc:
        raise DesignMdError(f"design_md pada {entry.ref} tidak valid: {str(exc).splitlines()[1].strip()}") from exc
    body = ""
    if spec.path:
        try:
            body = _read_body(object_source_dir(db, entry), spec.path, entry.ref)
        except PlanError as exc:
            raise DesignMdError(str(exc)) from exc
    return DesignFragment(
        object_id=f"@{entry.namespace}/{entry.slug}",
        ref=entry.ref,
        title=entry.title,
        trust_label=entry.trust_label,
        tokens=normalize_tokens(spec.tokens),
        body=body,
    )


# =============================================================================
# Merger / generator
# =============================================================================


def _esc(value: str) -> str:
    return value.replace("|", "\\|").replace("`", "'")


def _table(rows: Iterable[tuple[str, str, str]], head: tuple[str, str, str]) -> list[str]:
    lines = [f"| {head[0]} | {head[1]} | {head[2]} |", "| --- | --- | --- |"]
    lines += [f"| `{_esc(n)}` | {_esc(v)} | {_esc(s)} |" for n, v, s in rows]
    return lines


def _merge_map(
    fragments: Sequence[DesignFragment], attr: str, conflicts: list[str], label: str
) -> list[tuple[str, str, str]]:
    """Gabungkan peta token; definisi pertama menang, nilai berbeda dilaporkan sebagai konflik."""
    seen: dict[str, tuple[str, str]] = {}
    for f in fragments:
        for name, value in getattr(f.tokens, attr).items():
            if name not in seen:
                seen[name] = (value, f.object_id)
            elif seen[name][0] != value:
                conflicts.append(
                    f"{label} '{name}': {seen[name][1]} = {seen[name][0]!r} dipakai; "
                    f"{f.object_id} = {value!r} diabaikan"
                )
    return [(n, v, s) for n, (v, s) in sorted(seen.items())]


def _merge_bullets(fragments: Sequence[DesignFragment], attr: str) -> list[tuple[str, str]]:
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for f in fragments:
        for item in getattr(f.tokens, attr):
            if item not in seen:
                seen.add(item)
                out.append((item, f.object_id))
    return out


def merge_fragments(project_name: str, fragments: Sequence[DesignFragment]) -> MergeResult:
    """Susun blok terkelola dari fragmen berurutan. Hasil identik untuk masukan identik."""
    ordered: list[DesignFragment] = []
    seen_ids: set[str] = set()
    for f in fragments:  # urutan masukan dipertahankan; objek ganda hanya dihitung sekali
        if f.object_id not in seen_ids:
            seen_ids.add(f.object_id)
            ordered.append(f)

    conflicts: list[str] = []
    name = " ".join(project_name.split()) or "proyek"
    lines: list[str] = [
        BEGIN,
        "<!-- Dibangkitkan radian-kit dari design tokens objek UI. Jangan sunting di dalam blok ini;",
        "     jalankan `radian-kit design sync`. Catatan sendiri tulis di luar blok. -->",
        "",
        f"# DESIGN.md — {name}",
        "",
        "Panduan desain untuk developer dan AI coding agent. Gunakan token di bawah ini, jangan "
        "mengarang warna, font, atau jarak baru.",
        "",
        f"## {SEC_COLORS}",
        "",
    ]

    def section(rows: list[tuple[str, str, str]], head: str) -> None:
        if rows:
            lines.extend(_table(rows, (head, "Nilai", "Sumber")))
        else:
            lines.append("_Belum ada token._")
        lines.append("")

    section(_merge_map(ordered, "colors", conflicts, "Warna"), "Token")
    lines += [f"## {SEC_TYPO}", ""]
    section(_merge_map(ordered, "typography", conflicts, "Tipografi"), "Token")
    lines += [f"## {SEC_SPACING}", ""]
    section(_merge_map(ordered, "spacing", conflicts, "Spacing"), "Token")

    extra_names = sorted({k for f in ordered for k in f.tokens.extra})
    lines += [f"## {SEC_COMPONENTS}", ""]
    comp = _merge_map(ordered, "components", conflicts, "Komponen")
    if comp:
        lines.extend(_table(comp, ("Komponen", "Pola", "Sumber")))
        lines.append("")
    bodies = [f for f in ordered if f.body]
    for f in bodies:
        lines += [f"### {f.title} ({f.object_id}) — {f.trust_label}", "", f.body, ""]
    if not comp and not bodies:
        lines += ["_Belum ada pola komponen._", ""]

    for extra in extra_names:
        rows: dict[str, tuple[str, str]] = {}
        for f in ordered:
            for n, v in f.tokens.extra.get(extra, {}).items():
                if n not in rows:
                    rows[n] = (v, f.object_id)
                elif rows[n][0] != v:
                    conflicts.append(f"{extra} '{n}': {rows[n][1]} dipakai; {f.object_id} diabaikan")
        lines += [f"## Token: {extra}", ""]
        lines.extend(_table([(n, v, s) for n, (v, s) in sorted(rows.items())], ("Token", "Nilai", "Sumber")))
        lines.append("")

    lines += [f"## {SEC_DO_DONT}", ""]
    dos, donts = _merge_bullets(ordered, "do"), _merge_bullets(ordered, "dont")
    lines.append("**Do**")
    lines += [f"- {_esc(t)} _({s})_" for t, s in dos] or ["- _Belum ada._"]
    lines += ["", "**Don't**"]
    lines += [f"- {_esc(t)} _({s})_" for t, s in donts] or ["- _Belum ada._"]
    lines += ["", END]
    return MergeResult(block="\n".join(lines), sources=[f.ref for f in ordered], conflicts=conflicts)


def block_sha256(block: str) -> str:
    return hashlib.sha256(block.encode("utf-8")).hexdigest()


# =============================================================================
# Parser & validator
# =============================================================================


def parse_design_md(text: str) -> ParsedDesignMd:
    """Uraikan ``DESIGN.md``: heading (di luar blok kode), lokasi blok terkelola, dan masalah struktur."""
    text = text.replace("\r\n", "\n")
    problems: list[str] = []
    b, e = text.count(BEGIN), text.count(END)
    block = before = after = None
    if b == 0 and e == 0:
        before = text
    elif b == 1 and e == 1 and text.index(BEGIN) < text.index(END):
        start = text.index(BEGIN)
        stop = text.index(END) + len(END)
        before, block, after = text[:start], text[start:stop], text[stop:]
    else:
        problems.append("Penanda blok radian-kit rusak (harus tepat satu pasang begin/end berurutan).")
        before = text

    headings: list[tuple[int, str]] = []
    fenced = False
    for line in (block if block is not None else text).splitlines():
        if _FENCE_RE.match(line):
            fenced = not fenced
            continue
        m = None if fenced else _HEADING_RE.match(line)
        if m:
            headings.append((len(m.group(1)), m.group(2).strip()))
    return ParsedDesignMd(
        headings=headings,
        has_block=block is not None,
        block=block,
        before=before or "",
        after=after or "",
        problems=problems,
    )


def validate_design_md(text: str) -> list[str]:
    """Daftar masalah struktur; kosong berarti valid dan siap dibaca AI agent."""
    parsed = parse_design_md(text)
    problems = list(parsed.problems)
    if not text.strip():
        return ["DESIGN.md kosong."]
    if not parsed.headings or parsed.headings[0][0] != 1:
        problems.append("DESIGN.md harus diawali heading level 1 ('# ...').")
    titles = parsed.sections
    for req in REQUIRED_SECTIONS:
        if req not in titles:
            problems.append(f"Bab wajib '## {req}' tidak ada.")
        elif titles.count(req) > 1:
            problems.append(f"Bab '## {req}' muncul lebih dari sekali.")
    if _ACTIVE_HTML_RE.search(text):
        problems.append("DESIGN.md memuat konten aktif (script/iframe/javascript:).")
    if SECRET_LIKE_RE.search(text):
        problems.append("DESIGN.md memuat teks yang tampak seperti rahasia.")
    return problems


# =============================================================================
# Penulisan ke proyek target
# =============================================================================


def compose_document(existing: str | None, block: str, *, adopt: bool = False) -> str:
    """Sisipkan/ganti blok terkelola; teks di luar blok dipertahankan persis."""
    if existing is None or not existing.strip():
        return block + "\n"
    existing = existing.replace("\r\n", "\n")
    parsed = parse_design_md(existing)
    if parsed.problems:
        raise DesignMdError(parsed.problems[0])
    if parsed.has_block:
        return parsed.before + block + parsed.after
    if not adopt:
        raise DesignMdError(
            f"{DESIGN_FILE} sudah ada tanpa blok radian-kit; gunakan --adopt untuk menambahkan blok terkelola "
            "di akhir berkas (isi lama tidak diubah)."
        )
    return existing.rstrip("\n") + "\n\n" + block + "\n"


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    replace_file(tmp, path)


def collect_installed(db: StateDB, root: Path) -> tuple[list[DesignFragment], list[str]]:
    """Fragmen dari objek terpasang yang mendeklarasikan ``design_md`` (urutan kunci lockfile) + proyeknya."""
    try:
        state = load_project_state(root)
    except PlanError as exc:
        raise DesignMdError(str(exc)) from exc
    if state.lock is None or state.recipe is None:
        raise DesignMdError(f"{root} bukan proyek radian-kit (tidak ada kit.yaml / kit.lock.toml).")
    fragments: list[DesignFragment] = []
    for obj in state.lock.objects:
        fragments.append(_fragment_for_ref(db, obj.ref, optional=True))
    return [f for f in fragments if f is not None], [state.recipe.project.name]  # type: ignore[misc]


def _fragment_for_ref(db: StateDB, ref: str, *, optional: bool = False) -> DesignFragment | None:
    try:
        entry = get_object(db, ref)
    except CatalogError as exc:
        raise DesignMdError(f"{exc} (jalankan 'workspace sync' bila katalog berubah).") from exc
    if optional and not has_design(entry):
        return None
    return fragment_from_entry(db, entry)


def resolve_refs(db: StateDB, refs: Sequence[str]) -> list[DesignFragment]:
    return [f for f in (_fragment_for_ref(db, r) for r in refs) if f is not None]


def build_for_project(db: StateDB, root: Path, *, extra_refs: Sequence[str] = ()) -> tuple[MergeResult, list[str]]:
    """Bangun blok: objek terpasang + ``pulled`` di lockfile + ``extra_refs``. Kembalikan (hasil, pulled)."""
    root = Path(root).resolve()
    fragments, names = collect_installed(db, root)
    state = load_project_state(root)
    assert state.lock is not None
    pulled = list(dict.fromkeys([*(state.lock.design_md.pulled if state.lock.design_md else []), *extra_refs]))
    have = {f.object_id for f in fragments}
    for f in resolve_refs(db, pulled):
        if f.object_id not in have:
            fragments.append(f)
            have.add(f.object_id)
    return merge_fragments(names[0], fragments), pulled


def sync_project(
    db: StateDB,
    root: Path,
    *,
    extra_refs: Sequence[str] = (),
    adopt: bool = False,
    force: bool = False,
    dry_run: bool = False,
    actor: str = "cli",
    action_label: str = "sinkron",
) -> SyncResult:
    """Tulis/perbarui blok ``DESIGN.md`` di proyek, catat di ``kit.lock.toml`` dan ``audit_events``."""
    root = Path(root).resolve()
    result, pulled = build_for_project(db, root, extra_refs=extra_refs)
    target = root / DESIGN_FILE
    state = load_project_state(root)
    assert state.lock is not None
    existing = target.read_text(encoding="utf-8") if target.is_file() else None

    locked = state.lock.design_md
    if existing is not None and locked and not force:
        parsed = parse_design_md(existing)
        if parsed.has_block and parsed.block is not None and block_sha256(parsed.block) != locked.sha256:
            raise DesignMdError(
                f"Blok radian-kit di {DESIGN_FILE} diubah manual sejak sinkron terakhir; "
                "gunakan --force untuk menimpa atau pindahkan catatanmu ke luar blok."
            )

    document = compose_document(existing, result.block, adopt=adopt)
    problems = validate_design_md(document)
    if problems:
        raise DesignMdError("DESIGN.md hasil tidak valid: " + problems[0])
    action = "created" if existing is None else ("unchanged" if document == existing else "updated")
    lock_same = (
        locked is not None
        and locked.sha256 == result.sha256
        and locked.sources == result.sources
        and locked.pulled == pulled
    )
    out = SyncResult(target, action, result.sources, result.conflicts, result.sha256)
    if dry_run or (action == "unchanged" and lock_same):
        return out

    lock_path = root / LOCK_FILE
    old_lock = lock_path.read_bytes()
    old_design = target.read_bytes() if target.is_file() else None
    try:
        if action != "unchanged":
            _atomic_write(target, document)
        new_lock = load_lockfile(lock_path)
        new_lock.design_md = LockedDesignMd(
            path=DESIGN_FILE,
            sha256=result.sha256,
            sources=result.sources,
            pulled=pulled,
            synced_at=datetime.now(UTC).replace(microsecond=0),
        )
        _atomic_write(lock_path, dump_lockfile(new_lock))
    except Exception:
        lock_path.write_bytes(old_lock)  # pulihkan: lockfile & DESIGN.md konsisten
        if old_design is None:
            target.unlink(missing_ok=True)
        else:
            target.write_bytes(old_design)
        with contextlib.suppress(OSError):
            target.with_name(target.name + ".tmp").unlink()
            lock_path.with_name(lock_path.name + ".tmp").unlink()
        raise

    out.audit_event_id = _audit(db, root, actor, action_label, result, pulled)
    return out


def _audit(db: StateDB, root: Path, actor: str, label: str, result: MergeResult, pulled: list[str]) -> int | None:
    # CHECK audit_events.action belum punya nilai 'design'; dicatat sebagai 'add' + detail.kind (lihat catatan W-005).
    row = db.conn.execute("SELECT id FROM managed_projects WHERE root_path = ?", (str(root),)).fetchone()
    try:
        return db.add_audit_event(
            actor=actor,
            action="add",
            status="success",
            summary=f"DESIGN.md {label}: {len(result.sources)} sumber, {len(result.conflicts)} konflik.",
            project_id=int(row[0]) if row else None,
            detail={
                "kind": "design_md",
                "operation": label,
                "sources": result.sources,
                "pulled": pulled,
                "block_sha256": result.sha256,
                "conflicts": result.conflicts,
            },
        )
    except Exception:  # audit tidak boleh menggagalkan berkas yang sudah benar
        return None
