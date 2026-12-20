"""Dependency & conflict resolver: topological sort, SemVer, bentrok rute/nama, izin hook komunitas.

Resolver murni (tanpa efek samping): membaca katalog di ``state.db`` dan keadaan proyek (``ProjectContext``),
lalu mengembalikan ``Resolution`` yang menjelaskan urutan pasang, prasyarat otomatis, yang hilang, dan konflik.
"""

from __future__ import annotations

import heapq
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from radian_kit.core.db import StateDB
from radian_kit.core.workspaces import CatalogEntry, CatalogError, get_object, search_objects

REQ_RE = re.compile(r"^@(?P<ns>[a-z0-9-]+)/(?P<slug>[a-z0-9-]+)(?:@(?P<spec>.+))?$")
_CLAUSE_RE = re.compile(r"^(>=|<=|==|!=|>|<|=)?\s*(\d+(?:\.\d+){0,2}(?:-[0-9A-Za-z.-]+)?)$")


# =============================================================================
# SemVer
# =============================================================================


def parse_version(version: str) -> tuple[Any, ...]:
    """Kunci urut SemVer: 3 angka (dipadatkan), rilis stabil > pre-release, lalu penanda pre-release."""
    core, _, pre = version.strip().partition("-")
    nums = [int(p) for p in core.split(".")]
    nums += [0] * (3 - len(nums))
    return (*nums[:3], 1 if not pre else 0, pre)


class VersionSpec:
    """Spesifikasi versi: klausa dipisah koma (AND); operator ``>= <= > < == != =``; angka polos = tepat."""

    def __init__(self, text: str | None):
        self.text = (text or "").strip()
        self.clauses: list[tuple[str, tuple[Any, ...]]] = []
        if self.text in ("", "*"):
            return
        for raw in self.text.split(","):
            m = _CLAUSE_RE.match(raw.strip())
            if not m:
                raise ValueError(f"Spesifikasi versi tidak valid: {text!r}")
            self.clauses.append((m.group(1) or "==", parse_version(m.group(2))))

    def matches(self, version: str) -> bool:
        key = parse_version(version)
        for op, ref in self.clauses:
            ok = {
                ">=": key >= ref,
                "<=": key <= ref,
                ">": key > ref,
                "<": key < ref,
                "==": key == ref,
                "=": key == ref,
                "!=": key != ref,
            }[op]
            if not ok:
                return False
        return True

    def __str__(self) -> str:
        return self.text or "*"


# =============================================================================
# Model
# =============================================================================


@dataclass(frozen=True)
class InstalledObject:
    namespace: str
    slug: str
    version: str
    wiring: Mapping[str, Any] = field(default_factory=dict)

    @property
    def object_id(self) -> str:
        return f"@{self.namespace}/{self.slug}"

    @property
    def ref(self) -> str:
        return f"{self.object_id}@{self.version}"


@dataclass(frozen=True)
class ProjectContext:
    stack: str = "django"
    runtime: Mapping[str, str] = field(default_factory=dict)  # versi nyata, mis. {"python": "3.12.4", "django": "6.0"}
    installed: tuple[InstalledObject, ...] = ()

    def installed_by_id(self) -> dict[str, InstalledObject]:
        return {o.object_id: o for o in self.installed}


@dataclass(frozen=True)
class Conflict:
    kind: str
    message: str
    refs: tuple[str, ...] = ()


@dataclass
class Resolution:
    order: list[CatalogEntry] = field(default_factory=list)  # urutan pasang (prasyarat dahulu)
    requested: list[str] = field(default_factory=list)  # object_id yang diminta pengguna
    auto_added: list[CatalogEntry] = field(default_factory=list)  # prasyarat yang ditawarkan otomatis
    missing: list[str] = field(default_factory=list)
    conflicts: list[Conflict] = field(default_factory=list)
    blocked_hooks: list[str] = field(default_factory=list)  # ref yang butuh persetujuan eksplisit
    already_installed: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.missing or self.conflicts or self.blocked_hooks)


def entry_id(entry: CatalogEntry) -> str:
    return f"@{entry.namespace}/{entry.slug}"


def parse_requirement(text: str) -> tuple[str, VersionSpec]:
    m = REQ_RE.match(text.strip())
    if not m:
        raise ValueError(f"Format requires/conflicts tidak valid: {text!r}")
    return f"@{m['ns']}/{m['slug']}", VersionSpec(m["spec"])


def _wiring_claims(wiring: Mapping[str, Any]) -> dict[str, set[str]]:
    """Klaim nama dari wiring (semua stack): kunci wiring -> himpunan nilai (prefix URL, app, middleware, simbol)."""
    claims: dict[str, set[str]] = {}
    for key, items in wiring.items():
        values: set[str] = set()
        for item in items or []:
            if isinstance(item, Mapping):
                if key == "url_includes" and "prefix" in item:
                    values.add(str(item["prefix"]))
                elif key == "routes" and "path" in item:
                    values.add(str(item["path"]))
                elif key == "providers" and "symbol" in item:
                    values.add(str(item["symbol"]))
                elif key == "routers" and "module" in item:
                    values.add(f"{item.get('prefix', '')}|{item['module']}:{item.get('symbol', 'router')}")
            else:
                values.add(str(item))
        claims[key] = values
    return claims


_CLAIM_KIND = {
    "django_apps": "app_name",
    "url_includes": "url_prefix",
    "middleware": "middleware",
    "routers": "router",
    "middlewares": "middleware",
    "lifespan_hooks": "lifespan_hook",
    "routes": "route",
    "providers": "provider",
}


def _best_candidate(db: StateDB, object_id: str, spec: VersionSpec) -> CatalogEntry | None:
    ns, slug = object_id[1:].split("/")
    found = [
        e for e in search_objects(db, workspace=ns, all_versions=True) if e.slug == slug and spec.matches(e.version)
    ]
    if not found:
        return None
    return max(found, key=lambda e: ("-" not in e.version, parse_version(e.version)))


# =============================================================================
# Penambahan
# =============================================================================


def resolve_additions(
    db: StateDB,
    wanted: Sequence[str],
    ctx: ProjectContext,
    *,
    approved_hooks: Iterable[str] = (),
    allow_template: bool = False,
) -> Resolution:
    """Susun rencana pasang: prasyarat otomatis, cek SemVer/stack/runtime, konflik, dan izin hook."""
    res = Resolution()
    installed = ctx.installed_by_id()
    approved = set(approved_hooks)  # object_id (@ns/slug) atau ref lengkap (@ns/slug@versi)
    selected: dict[str, CatalogEntry] = {}
    queue: list[tuple[CatalogEntry, bool]] = []

    for ref in wanted:
        try:
            entry = get_object(db, ref)
        except CatalogError as exc:
            res.missing.append(f"{ref} ({exc})")
            continue
        oid = entry_id(entry)
        res.requested.append(oid)
        if oid in installed:
            if installed[oid].version == entry.version:
                res.already_installed.append(oid)
                res.warnings.append(f"{oid} sudah terpasang (v{entry.version}); dilewati.")
            else:
                res.conflicts.append(
                    Conflict(
                        "already_installed",
                        f"{oid} sudah terpasang v{installed[oid].version}; gunakan upgrade untuk v{entry.version}.",
                        (oid,),
                    )
                )
            continue
        if oid not in selected:
            selected[oid] = entry
            queue.append((entry, False))

    # Perluas prasyarat (BFS)
    while queue:
        entry, _ = queue.pop(0)
        for req in entry.manifest.get("requires", []):
            try:
                rid, spec = parse_requirement(req)
            except ValueError as exc:
                res.conflicts.append(Conflict("bad_requires", f"{entry_id(entry)}: {exc}", (entry_id(entry),)))
                continue
            if rid in installed:
                if not spec.matches(installed[rid].version):
                    res.conflicts.append(
                        Conflict(
                            "version_mismatch",
                            f"{entry_id(entry)} butuh {rid}@{spec}, terpasang v{installed[rid].version}.",
                            (entry_id(entry), rid),
                        )
                    )
            elif rid in selected:
                if not spec.matches(selected[rid].version):
                    res.conflicts.append(
                        Conflict(
                            "version_mismatch",
                            f"{entry_id(entry)} butuh {rid}@{spec}, terpilih v{selected[rid].version}.",
                            (entry_id(entry), rid),
                        )
                    )
            else:
                cand = _best_candidate(db, rid, spec)
                if cand is None:
                    res.missing.append(f"{rid}@{spec} (dibutuhkan {entry_id(entry)})")
                    continue
                selected[rid] = cand
                res.auto_added.append(cand)
                queue.append((cand, True))

    _check_entries(res, selected, ctx, installed, approved, allow_template)
    res.order = _toposort(res, selected)
    return res


def _check_entries(
    res: Resolution,
    selected: dict[str, CatalogEntry],
    ctx: ProjectContext,
    installed: dict[str, InstalledObject],
    approved: set[str],
    allow_template: bool,
) -> None:
    for oid, e in sorted(selected.items()):
        if e.stack != ctx.stack:
            res.conflicts.append(
                Conflict("stack_mismatch", f"{oid} untuk stack '{e.stack}', proyek '{ctx.stack}'.", (oid,))
            )
        for key, spec_text in e.manifest.get("compatibility", {}).get("runtime", {}).items():
            have = ctx.runtime.get(key)
            if have is None:
                continue
            try:
                ok = VersionSpec(spec_text).matches(have)
            except ValueError:
                res.conflicts.append(
                    Conflict("bad_runtime_spec", f"{oid}: spesifikasi {key} '{spec_text}' tidak valid.", (oid,))
                )
                continue
            if not ok:
                res.conflicts.append(
                    Conflict("runtime_incompatible", f"{oid} butuh {key} {spec_text}, proyek memakai {have}.", (oid,))
                )
        if e.type == "template" and not allow_template:
            res.conflicts.append(
                Conflict("template_not_addable", f"{oid} adalah Template Utama; hanya untuk 'init'.", (oid,))
            )
        for raw in e.manifest.get("conflicts", []):
            try:
                cid, cspec = parse_requirement(raw)
            except ValueError as exc:
                res.conflicts.append(Conflict("bad_conflicts", f"{oid}: {exc}", (oid,)))
                continue
            if cid in selected:
                other: str | None = selected[cid].version
            else:
                other = installed[cid].version if cid in installed else None
            if other is not None and cid != oid and cspec.matches(other):
                res.conflicts.append(Conflict("declared_conflict", f"{oid} bentrok dengan {cid} v{other}.", (oid, cid)))
        needs_approval = (
            e.manifest["install"].get("hooks_policy") == "explicit-approval" and e.trust_level == "community"
        )
        if needs_approval and oid not in approved and e.ref not in approved:
            res.blocked_hooks.append(e.ref)

    # Bentrok nama/rute lintas objek (terpilih + terpasang)
    owners: dict[tuple[str, str], str] = {}
    for oid, inst in sorted(installed.items()):
        for key, values in _wiring_claims(inst.wiring).items():
            for v in values:
                owners.setdefault((key, v), oid)
    for oid, e in sorted(selected.items()):
        wiring = e.manifest["install"].get("wiring") or {}
        for key, values in _wiring_claims(wiring).items():
            for v in sorted(values):
                other = owners.get((key, v))
                if other is not None and other != oid:
                    label = f"'{v}'" if v else "(root)"
                    res.conflicts.append(
                        Conflict(
                            _CLAIM_KIND[key], f"{_CLAIM_KIND[key]} {label} dipakai {other} dan {oid}.", (other, oid)
                        )
                    )
                else:
                    owners[(key, v)] = oid


def _toposort(res: Resolution, selected: dict[str, CatalogEntry]) -> list[CatalogEntry]:
    deps: dict[str, set[str]] = {oid: set() for oid in selected}
    for oid, e in selected.items():
        for req in e.manifest.get("requires", []):
            try:
                rid, _ = parse_requirement(req)
            except ValueError:
                continue
            if rid in selected and rid != oid:
                deps[oid].add(rid)
    ready = [oid for oid, d in deps.items() if not d]
    heapq.heapify(ready)
    order: list[str] = []
    while ready:
        oid = heapq.heappop(ready)
        order.append(oid)
        for other, d in deps.items():
            if oid in d:
                d.discard(oid)
                if not d and other not in order and other not in ready:
                    heapq.heappush(ready, other)
    if len(order) != len(selected):
        cyc = tuple(sorted(set(selected) - set(order)))
        res.conflicts.append(Conflict("cycle", f"Dependensi melingkar: {', '.join(cyc)}.", cyc))
    return [selected[oid] for oid in order]


# =============================================================================
# Pencabutan
# =============================================================================


def resolve_removals(db: StateDB, ids: Sequence[str], ctx: ProjectContext) -> Resolution:
    """Cek pencabutan: harus terpasang, dan tidak boleh dibutuhkan objek lain yang tetap terpasang."""
    res = Resolution()
    installed = ctx.installed_by_id()
    targets: list[str] = []
    for raw in ids:
        m = REQ_RE.match(raw.strip())
        if m:
            oid = f"@{m['ns']}/{m['slug']}"
        else:  # slug polos: harus cocok tepat satu objek terpasang
            matches = [i for i in installed if i.endswith(f"/{raw.strip()}")]
            if len(matches) > 1:
                res.missing.append(f"{raw} (ambigu: {', '.join(sorted(matches))})")
                continue
            oid = matches[0] if matches else raw.strip()
        if oid not in installed:
            res.missing.append(f"{raw} (tidak terpasang)")
        elif oid not in targets:
            targets.append(oid)
    res.requested = targets
    for oid, inst in sorted(installed.items()):
        if oid in targets:
            continue
        try:
            manifest = get_object(db, inst.ref).manifest
        except CatalogError:
            res.warnings.append(
                f"Manifest {inst.ref} tidak ada di katalog; kebutuhan dependensinya tidak bisa diperiksa."
            )
            continue
        for req in manifest.get("requires", []):
            try:
                rid, _ = parse_requirement(req)
            except ValueError:
                continue
            if rid in targets:
                res.conflicts.append(Conflict("required_by", f"{rid} masih dibutuhkan {oid}.", (rid, oid)))
    return res
