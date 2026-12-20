"""FastApiAdapter: wiring lewat satu registry terisolasi ``app/kit_registry.py``, tanpa menyunting ``main.py`` (ADR-03).

Registry hanya berisi *string* import path (tidak mengimpor apa pun), sehingga aman dibaca dan ditulis tanpa
menjalankan kode proyek. ``app/kit_loader.py`` milik template yang memuatnya saat aplikasi start:

- ``KIT_ROUTERS``        -> ``(modul, simbol, prefix)`` untuk ``app.include_router``
- ``KIT_MIDDLEWARES``    -> path kelas middleware ASGI untuk ``app.add_middleware``
- ``KIT_LIFESPAN_HOOKS`` -> path fungsi ``async def hook(app)`` yang dijalankan saat start

Setiap objek memiliki satu blok bermarka ``# >>> radian-kit: @ns/slug`` ... ``# <<< radian-kit: @ns/slug`` per
daftar; file dibangkitkan ulang secara deterministik. Parser bersifat ketat: isi tak dikenal tidak pernah ditimpa.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from radian_kit.adapters.base import (
    AdapterError,
    CheckResult,
    CommandPlan,
    DetectionResult,
    FileChange,
    FileDiffPlan,
    check_object_id,
)
from radian_kit.adapters.django import PACKAGE_RE, Runner, _run
from radian_kit.core.fsutil import replace_file
from radian_kit.core.schemas import FASTAPI_REGISTRY, FASTAPI_REGISTRY_PATH, FastApiWiringSpec

HEADER = "# Managed by radian-kit - jangan edit manual."
_DOTTED = r"([A-Za-z_][A-Za-z0-9_.]*)"
_BEGIN_RE = re.compile(r"^    # >>> radian-kit: (@[a-z0-9-]+/[a-z0-9-]+)$")
_END_RE = re.compile(r"^    # <<< radian-kit: (@[a-z0-9-]+/[a-z0-9-]+)$")
_ROUTER_RE = re.compile(rf'^    \("{_DOTTED}", "([A-Za-z_][A-Za-z0-9_]*)", "((?:/[A-Za-z0-9_-]+)*)"\),$')
_DOTTED_RE = re.compile(rf'^    "{_DOTTED}",$')

Blocks = dict[str, list[Any]]  # object_id -> entri (urutan sisip dipertahankan)


@dataclass(frozen=True)
class _Section:
    field: str  # nama bidang pada FastApiWiringSpec
    symbol: str
    annotation: str
    entry_re: re.Pattern[str]

    def render_entry(self, entry: Any) -> str:
        if self.field == "routers":
            module, symbol, prefix = entry
            return f'    ("{module}", "{symbol}", "{prefix}"),'
        return f'    "{entry}",'

    def conflict_key(self, entry: Any) -> str:
        if self.field == "routers":
            module, symbol, prefix = entry
            return prefix or f"{module}:{symbol}"
        return str(entry)

    @property
    def open_re(self) -> re.Pattern[str]:
        return re.compile(rf"^{self.symbol}: {re.escape(self.annotation)} = \[$")

    @property
    def empty_re(self) -> re.Pattern[str]:
        return re.compile(rf"^{self.symbol}: {re.escape(self.annotation)} = \[\]$")


_SECTIONS: tuple[_Section, ...] = (
    _Section("routers", FASTAPI_REGISTRY["routers"], "list[tuple[str, str, str]]", _ROUTER_RE),
    _Section("middlewares", FASTAPI_REGISTRY["middlewares"], "list[str]", _DOTTED_RE),
    _Section("lifespan_hooks", FASTAPI_REGISTRY["lifespan_hooks"], "list[str]", _DOTTED_RE),
)

Registry = dict[str, Blocks]  # field -> blok


def _bad(n: int, why: str) -> AdapterError:
    return AdapterError(f"{FASTAPI_REGISTRY_PATH}:{n}: {why}; file ini dikelola radian-kit dan tidak ditimpa.")


def _entry(sec: _Section, line: str) -> Any | None:
    m = sec.entry_re.match(line)
    if not m:
        return None
    return tuple(m.groups()) if sec.field == "routers" else m.group(1)


def _parse(text: str) -> Registry:
    """Parse ketat isi registry; ``AdapterError`` bila ada baris yang tidak dikenali."""
    lines = text.splitlines()
    registry: Registry = {s.field: {} for s in _SECTIONS}
    i = 0

    def skip_blank() -> None:
        nonlocal i
        while i < len(lines) and (not lines[i].strip() or lines[i] == HEADER):
            i += 1

    for sec in _SECTIONS:
        skip_blank()
        if i >= len(lines):
            if not text.strip():
                return registry  # file kosong (mis. dari template) = registry kosong
            raise _bad(len(lines), f"simbol {sec.symbol} tidak ditemukan")
        if sec.empty_re.match(lines[i]):
            i += 1
            continue
        if not sec.open_re.match(lines[i]):
            raise _bad(i + 1, f"baris tak dikenal; diharapkan {sec.symbol}")
        i += 1
        current: str | None = None
        closed = False
        while i < len(lines):
            line = lines[i]
            if current is None:
                if line == "]":
                    closed = True
                    i += 1
                    break
                m = _BEGIN_RE.match(line)
                if not m:
                    raise _bad(i + 1, "entri di luar blok objek")
                if m.group(1) in registry[sec.field]:
                    raise _bad(i + 1, f"blok ganda untuk {m.group(1)}")
                current = m.group(1)
                registry[sec.field][current] = []
            else:
                m = _END_RE.match(line)
                if m:
                    if m.group(1) != current:
                        raise _bad(i + 1, "penutup blok tidak cocok")
                    current = None
                else:
                    entry = _entry(sec, line)
                    if entry is None:
                        raise _bad(i + 1, "entri tidak dikenal")
                    registry[sec.field][current].append(entry)
            i += 1
        if not closed or current is not None:
            raise _bad(len(lines), "registry tidak ditutup dengan benar")
    skip_blank()
    if i < len(lines):
        raise _bad(i + 1, "isi tak dikenal setelah registry")
    return registry


def _render(registry: Registry) -> str:
    out = [HEADER]
    for sec in _SECTIONS:
        blocks = registry[sec.field]
        if not blocks:
            out.append(f"{sec.symbol}: {sec.annotation} = []")
            continue
        out.append(f"{sec.symbol}: {sec.annotation} = [")
        for oid, entries in blocks.items():
            out.append(f"    # >>> radian-kit: {oid}")
            out.extend(sec.render_entry(e) for e in entries)
            out.append(f"    # <<< radian-kit: {oid}")
        out.append("]")
    return "\n".join(out) + "\n"


def _entries(sec: _Section, wiring: FastApiWiringSpec) -> list[Any]:
    if sec.field == "routers":
        return [(r.module, r.symbol, r.prefix) for r in wiring.routers]
    return list(getattr(wiring, sec.field))


class FastApiAdapter:
    name = "fastapi"
    default_runtime = "0.115"

    def __init__(
        self, project_root: Path | str | None = None, *, runner: Runner = _run, run_checks: bool = True
    ) -> None:
        self.project_root = Path(project_root) if project_root is not None else None
        self._runner = runner
        self._run_checks = run_checks

    # -- deteksi ---------------------------------------------------------------

    def detect(self, project_root: Path) -> DetectionResult:
        root = Path(project_root)
        evidence, missing = [], []
        for marker in ("pyproject.toml", "app/main.py"):
            (evidence if (root / marker).is_file() else missing).append(marker)
        version = None
        pyproject = root / "pyproject.toml"
        if pyproject.is_file():
            try:
                deps = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {}).get("dependencies", [])
            except (tomllib.TOMLDecodeError, OSError, UnicodeDecodeError):
                deps = []
            for dep in deps:
                m = re.match(r"^fastapi(?:\[[^\]]*\])?(?![\w.-])\s*(.*)$", str(dep).strip(), re.IGNORECASE)
                if m:
                    version = m.group(1).strip() or "*"
                    evidence.append("dependency:fastapi")
                    break
            else:
                missing.append("dependency:fastapi")
        return DetectionResult(
            matched=not missing,
            stack=self.name,
            runtime_version=version,
            evidence=tuple(evidence),
            missing=tuple(missing),
        )

    # -- validasi & paket ------------------------------------------------------

    def validate_wiring(self, raw_wiring: dict[str, Any]) -> BaseModel:
        return FastApiWiringSpec.model_validate(raw_wiring)

    def sync_packages(self, add: list[str], remove: list[str], dev: bool = False, dry_run: bool = True) -> CommandPlan:
        for pkg in [*add, *remove]:
            if not PACKAGE_RE.match(pkg):
                raise AdapterError(f"Spesifikasi paket tidak valid: {pkg!r}")
        cmds: list[tuple[str, ...]] = []
        flag = ("--dev",) if dev else ()
        if add:
            cmds.append(("uv", "add", *flag, *add))
        if remove:
            cmds.append(("uv", "remove", *flag, *remove))
        desc = "; ".join(" ".join(c) for c in cmds) or "tidak ada perubahan paket"
        if dry_run or not cmds:
            return CommandPlan(tuple(cmds), desc, dry_run=dry_run, executed=False)
        if self.project_root is None:
            raise AdapterError("project_root wajib diberikan ke FastApiAdapter untuk menjalankan perintah paket.")
        for cmd in cmds:
            code, output = self._runner(list(cmd), self.project_root, 600)
            if code != 0:
                raise AdapterError(f"'{' '.join(cmd)}' gagal (kode {code}): {output[-500:]}")
        return CommandPlan(tuple(cmds), desc, dry_run=False, executed=True)

    # -- wiring ---------------------------------------------------------------------

    def apply_wiring(self, project_root: Path, object_id: str, wiring: BaseModel, dry_run: bool = True) -> FileDiffPlan:
        check_object_id(object_id)
        spec = (
            wiring if isinstance(wiring, FastApiWiringSpec) else FastApiWiringSpec.model_validate(wiring.model_dump())
        )
        root = Path(project_root)
        before = self._read(root)
        registry = _parse(before or "")
        touched = False
        for sec in _SECTIONS:
            blocks = registry[sec.field]
            new_entries = _entries(sec, spec)
            for other, entries in blocks.items():
                if other == object_id:
                    continue
                clash = {sec.conflict_key(e) for e in entries} & {sec.conflict_key(e) for e in new_entries}
                if clash:
                    raise AdapterError(f"{sec.field}: {sorted(clash)} sudah didaftarkan oleh {other}")
            if len({sec.conflict_key(e) for e in new_entries}) != len(new_entries):
                raise AdapterError(f"{sec.field}: entri ganda dalam satu objek")
            if new_entries:
                blocks[object_id] = new_entries
                touched = True
            elif object_id in blocks:
                del blocks[object_id]
                touched = True
        if not touched:
            return self._finish(root, [], dry_run)  # tidak ada yang perlu ditulis: jangan membuat/memformat ulang file
        after = _render(registry)
        changes = [FileChange(FASTAPI_REGISTRY_PATH, before, after)] if after != before else []
        return self._finish(root, changes, dry_run)

    def revert_wiring(self, project_root: Path, object_id: str, dry_run: bool = True) -> FileDiffPlan:
        check_object_id(object_id)
        root = Path(project_root)
        before = self._read(root)
        if before is None:
            return self._finish(root, [], dry_run)
        registry = _parse(before)
        found = False
        for sec in _SECTIONS:
            if object_id in registry[sec.field]:
                del registry[sec.field][object_id]
                found = True
        if not found:
            return self._finish(root, [], dry_run)
        return self._finish(root, [FileChange(FASTAPI_REGISTRY_PATH, before, _render(registry))], dry_run)

    # -- doctor ----------------------------------------------------------------------

    def doctor(self, project_root: Path) -> list[CheckResult]:
        root = Path(project_root)
        det = self.detect(root)
        if not det.matched:
            return [CheckResult("deteksi", "fail", f"Bukan proyek FastAPI (tidak ada: {', '.join(det.missing)}).")]
        results = [CheckResult("deteksi", "ok", f"Proyek FastAPI terdeteksi (fastapi {det.runtime_version or '?'}).")]
        text = self._read(root)
        if text is None:
            results.append(CheckResult(f"registry:{FASTAPI_REGISTRY_PATH}", "warn", "Belum ada registry."))
        else:
            try:
                n = len({oid for blocks in _parse(text).values() for oid in blocks})
            except AdapterError as exc:
                results.append(CheckResult(f"registry:{FASTAPI_REGISTRY_PATH}", "fail", str(exc)))
            else:
                results.append(CheckResult(f"registry:{FASTAPI_REGISTRY_PATH}", "ok", f"Valid, {n} objek terdaftar."))
        loader = root / "app" / "kit_loader.py"
        main = root / "app" / "main.py"
        hooked = main.is_file() and "kit_loader" in main.read_text("utf-8", "replace")
        if loader.is_file() and hooked:
            results.append(CheckResult("pengait:app/main.py", "ok", "Pemuat registry terpasang."))
        else:
            results.append(
                CheckResult(
                    "pengait:app/main.py",
                    "warn",
                    "Pemuat belum ada; tambahkan app/kit_loader.py dan panggil load_kit(app, ...) di app/main.py.",
                )
            )
        if self._run_checks:
            results.append(self._command_check(root, "impor app", ("uv", "run", "python", "-c", "import app.main")))
            results.append(self._command_check(root, "pytest", ("uv", "run", "pytest", "-q"), no_tests_ok=True))
        return results

    def _command_check(self, root: Path, name: str, cmd: tuple[str, ...], *, no_tests_ok: bool = False) -> CheckResult:
        code, output = self._runner(list(cmd), root, 900)
        if code == 0:
            return CheckResult(name, "ok", "Lulus.", cmd)
        if no_tests_ok and code == 5:
            return CheckResult(name, "warn", "Tidak ada tes yang ditemukan.", cmd)
        return CheckResult(name, "fail", f"Gagal (kode {code}): {output[-300:]}", cmd)

    # -- I/O ---------------------------------------------------------------------------

    @staticmethod
    def _target(root: Path) -> Path:
        target = root / FASTAPI_REGISTRY_PATH
        if not target.resolve().is_relative_to(root.resolve()):
            raise AdapterError(f"{FASTAPI_REGISTRY_PATH} keluar dari root proyek.")
        return target

    def _read(self, root: Path) -> str | None:
        target = self._target(root)
        if not target.is_file():
            return None
        return target.read_bytes().decode("utf-8").replace("\r\n", "\n")

    def _finish(self, root: Path, changes: list[FileChange], dry_run: bool) -> FileDiffPlan:
        if dry_run or not changes:
            return FileDiffPlan(tuple(changes), dry_run=dry_run, applied=False)
        target = self._target(root)
        for change in changes:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".tmp")
            tmp.write_bytes(change.after.encode("utf-8"))
            replace_file(tmp, target)
        return FileDiffPlan(tuple(changes), dry_run=False, applied=True)
