"""DjangoAdapter: wiring lewat isolated registry, tanpa menyunting ``settings.py``/``urls.py`` (ADR-03).

Hanya tiga file milik kit yang pernah ditulis:

- ``config/kit_apps.py``       -> ``KIT_INSTALLED_APPS``
- ``config/kit_urls.py``        -> ``KIT_URLPATTERNS``
- ``config/kit_middleware.py``  -> ``KIT_MIDDLEWARE``

Setiap objek memiliki satu blok bermarka ``# >>> radian-kit: @ns/slug`` ... ``# <<< radian-kit: @ns/slug``;
file dibangkitkan ulang secara deterministik dari blok-blok itu. Parser bersifat ketat: file dengan isi
tak dikenal tidak pernah ditimpa.
"""

from __future__ import annotations

import os
import re
import subprocess
import tomllib
from collections.abc import Callable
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
from radian_kit.core.fsutil import replace_file
from radian_kit.core.schemas import DJANGO_REGISTRY, DjangoWiringSpec

HEADER = "# Managed by radian-kit - jangan edit manual."
PACKAGE_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]*(\[[A-Za-z0-9,._-]+\])?"
    r"([<>=!~]=?[A-Za-z0-9.*+!-]+(,[<>=!~]=?[A-Za-z0-9.*+!-]+)*)?$"
)
Runner = Callable[[list[str], Path, int], tuple[int, str]]


def _run(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env={**os.environ, "NO_COLOR": "1"}
        )
    except FileNotFoundError:
        return 127, f"perintah tidak ditemukan: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"melebihi batas waktu {timeout} detik"
    return proc.returncode, (proc.stdout + proc.stderr).strip()


# =============================================================================
# Model registry
# =============================================================================


@dataclass(frozen=True)
class _Registry:
    field: str  # nama bidang pada DjangoWiringSpec
    path: str
    symbol: str
    prelude: tuple[str, ...]
    entry_re: re.Pattern[str]

    def render(self, entry: Any) -> str:
        if self.field == "url_includes":
            prefix, module = entry
            return f'    path("{prefix}", include("{module}")),'
        return f'    "{entry}",'

    def parse(self, line: str) -> Any | None:
        m = self.entry_re.match(line)
        if not m:
            return None
        return tuple(m.groups()) if self.field == "url_includes" else m.group(1)

    def conflict_key(self, entry: Any) -> str:
        return entry[0] if self.field == "url_includes" else entry

    @property
    def open_re(self) -> re.Pattern[str]:
        return re.compile(rf"^{self.symbol}(?::\s*list(?:\[[^\]]*\])?)?\s*=\s*\[\s*$")

    @property
    def empty_re(self) -> re.Pattern[str]:
        return re.compile(rf"^{self.symbol}(?::\s*list(?:\[[^\]]*\])?)?\s*=\s*\[\s*\]\s*$")


_DOTTED = r"([A-Za-z_][A-Za-z0-9_.]*)"
_REGISTRIES: tuple[_Registry, ...] = (
    _Registry(
        "django_apps",
        *DJANGO_REGISTRY["django_apps"],
        (HEADER,),
        re.compile(rf'^    "{_DOTTED}",$'),
    ),
    _Registry(
        "url_includes",
        *DJANGO_REGISTRY["url_includes"],
        (HEADER, "from django.urls import include, path", ""),
        re.compile(rf'^    path\("([A-Za-z0-9_/-]*)", include\("{_DOTTED}"\)\),$'),
    ),
    _Registry(
        "middleware",
        *DJANGO_REGISTRY["middleware"],
        (HEADER,),
        re.compile(rf'^    "{_DOTTED}",$'),
    ),
)
_ALLOWED_PATHS = frozenset(r.path for r in _REGISTRIES)
_BEGIN_RE = re.compile(r"^    # >>> radian-kit: (@[a-z0-9-]+/[a-z0-9-]+)$")
_END_RE = re.compile(r"^    # <<< radian-kit: (@[a-z0-9-]+/[a-z0-9-]+)$")
_PRELUDE_RE = re.compile(r"^(\s*|#.*|from django\.urls import [\w, ]+)$")

Blocks = dict[str, list[Any]]  # object_id -> entri (urutan sisip dipertahankan)


def _parse(reg: _Registry, text: str) -> Blocks:
    """Parse ketat isi registry; ``RegistryError`` bila ada baris yang tidak dikenali."""

    def bad(n: int, why: str) -> AdapterError:
        return AdapterError(f"{reg.path}:{n}: {why}; file ini dikelola radian-kit dan tidak ditimpa.")

    lines = text.splitlines()
    i = 0
    while i < len(lines) and _PRELUDE_RE.match(lines[i]) and not reg.open_re.match(lines[i]):
        if reg.empty_re.match(lines[i]):
            break
        i += 1
    if not lines or i >= len(lines):
        if not text.strip():
            return {}  # file kosong (mis. dari template) = registry kosong
        raise bad(len(lines), f"simbol {reg.symbol} tidak ditemukan")
    if reg.empty_re.match(lines[i]):
        rest = lines[i + 1 :]
        if any(ln.strip() for ln in rest):
            raise bad(i + 2, "isi tak dikenal setelah registry kosong")
        return {}
    if not reg.open_re.match(lines[i]):
        raise bad(i + 1, "baris tak dikenal sebelum simbol registry")

    blocks: Blocks = {}
    i += 1
    current: str | None = None
    closed = False
    while i < len(lines):
        line = lines[i]
        if current is None:
            if line == "]":
                closed = True
                break
            m = _BEGIN_RE.match(line)
            if not m:
                raise bad(i + 1, "entri di luar blok objek")
            if m.group(1) in blocks:
                raise bad(i + 1, f"blok ganda untuk {m.group(1)}")
            current = m.group(1)
            blocks[current] = []
        else:
            m = _END_RE.match(line)
            if m:
                if m.group(1) != current:
                    raise bad(i + 1, "penutup blok tidak cocok")
                current = None
            else:
                entry = reg.parse(line)
                if entry is None:
                    raise bad(i + 1, "entri tidak dikenal")
                blocks[current].append(entry)
        i += 1
    if not closed or current is not None:
        raise bad(len(lines), "registry tidak ditutup dengan benar")
    if any(ln.strip() for ln in lines[i + 1 :]):
        raise bad(i + 2, "isi tak dikenal setelah registry")
    return blocks


def _render(reg: _Registry, blocks: Blocks) -> str:
    out = [*reg.prelude, f"{reg.symbol}{': list[str]' if reg.field != 'url_includes' else ''} = ["]
    for oid, entries in blocks.items():
        out.append(f"    # >>> radian-kit: {oid}")
        out.extend(reg.render(e) for e in entries)
        out.append(f"    # <<< radian-kit: {oid}")
    out.append("]")
    return "\n".join(out) + "\n"


def _entries(reg: _Registry, wiring: DjangoWiringSpec) -> list[Any]:
    if reg.field == "url_includes":
        return [(r.prefix, r.module) for r in wiring.url_includes]
    return list(getattr(wiring, reg.field))


# =============================================================================
# Adapter
# =============================================================================


@dataclass(frozen=True)
class HookSuggestion:
    """Pengait 1-baris yang perlu ada di berkas milik developer (hanya disarankan, tidak pernah ditulis)."""

    path: str | None
    lines: tuple[str, ...]
    present: bool


@dataclass(frozen=True)
class AdoptPlan:
    files: FileDiffPlan
    hooks: tuple[HookSuggestion, ...]


class DjangoAdapter:
    name = "django"

    def __init__(
        self, project_root: Path | str | None = None, *, runner: Runner = _run, run_checks: bool = True
    ) -> None:
        self.project_root = Path(project_root) if project_root is not None else None
        self._runner = runner
        self._run_checks = run_checks

    # -- deteksi -----------------------------------------------------------

    def detect(self, project_root: Path) -> DetectionResult:
        root = Path(project_root)
        evidence, missing = [], []
        for marker in ("manage.py", "pyproject.toml"):
            (evidence if (root / marker).is_file() else missing).append(marker)
        version = None
        pyproject = root / "pyproject.toml"
        if pyproject.is_file():
            try:
                deps = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {}).get("dependencies", [])
            except (tomllib.TOMLDecodeError, OSError, UnicodeDecodeError):
                deps = []
            for dep in deps:
                m = re.match(r"^django(?![\w.-])\s*(.*)$", str(dep).strip(), re.IGNORECASE)
                if m:
                    version = m.group(1).strip() or "*"
                    evidence.append("dependency:django")
                    break
        return DetectionResult(
            matched=not missing,
            stack=self.name,
            runtime_version=version,
            evidence=tuple(evidence),
            missing=tuple(missing),
        )

    # -- validasi & paket -----------------------------------------------------

    def validate_wiring(self, raw_wiring: dict[str, Any]) -> BaseModel:
        return DjangoWiringSpec.model_validate(raw_wiring)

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
            raise AdapterError("project_root wajib diberikan ke DjangoAdapter untuk menjalankan perintah paket.")
        for cmd in cmds:
            code, output = self._runner(list(cmd), self.project_root, 600)
            if code != 0:
                raise AdapterError(f"'{' '.join(cmd)}' gagal (kode {code}): {output[-500:]}")
        return CommandPlan(tuple(cmds), desc, dry_run=False, executed=True)

    # -- wiring -------------------------------------------------------------------

    def apply_wiring(self, project_root: Path, object_id: str, wiring: BaseModel, dry_run: bool = True) -> FileDiffPlan:
        check_object_id(object_id)
        spec = wiring if isinstance(wiring, DjangoWiringSpec) else DjangoWiringSpec.model_validate(wiring.model_dump())
        root = Path(project_root)
        changes: list[FileChange] = []
        for reg in _REGISTRIES:
            before = self._read(root, reg)
            blocks = _parse(reg, before or "")
            new_entries = _entries(reg, spec)
            for other, entries in blocks.items():
                if other == object_id:
                    continue
                clash = {reg.conflict_key(e) for e in entries} & {reg.conflict_key(e) for e in new_entries}
                if clash:
                    raise AdapterError(f"{reg.field}: {sorted(clash)} sudah didaftarkan oleh {other}")
            if len({reg.conflict_key(e) for e in new_entries}) != len(new_entries):
                raise AdapterError(f"{reg.field}: entri ganda dalam satu objek")
            if new_entries:
                blocks[object_id] = new_entries
            elif object_id in blocks:
                del blocks[object_id]
            else:
                continue  # tidak ada yang perlu ditulis: jangan membuat/memformat ulang file
            after = _render(reg, blocks)
            if after != before:
                changes.append(FileChange(reg.path, before, after))
        return self._finish(root, changes, dry_run)

    def revert_wiring(self, project_root: Path, object_id: str, dry_run: bool = True) -> FileDiffPlan:
        check_object_id(object_id)
        root = Path(project_root)
        changes: list[FileChange] = []
        for reg in _REGISTRIES:
            before = self._read(root, reg)
            if before is None:
                continue
            blocks = _parse(reg, before)
            if object_id not in blocks:
                continue
            del blocks[object_id]
            changes.append(FileChange(reg.path, before, _render(reg, blocks)))
        return self._finish(root, changes, dry_run)

    # -- adopsi proyek lama -----------------------------------------------------------

    def adopt(self, project_root: Path, dry_run: bool = True) -> AdoptPlan:
        """``init --adopt``: buat registry yang belum ada dan sarankan pengait (berkas developer tak disentuh)."""
        root = Path(project_root)
        detection = self.detect(root)
        if not detection.matched:
            raise AdapterError(f"Bukan proyek Django (tidak ada: {', '.join(detection.missing)}).")
        changes = []
        for reg in _REGISTRIES:
            current = self._read(root, reg)
            if current is None:
                changes.append(FileChange(reg.path, None, _render(reg, {})))
            else:
                _parse(reg, current)  # file yang ada harus bisa dikelola; jangan ditimpa
        plan = self._finish(root, changes, dry_run)
        return AdoptPlan(plan, tuple(self._hooks(root)))

    def _hooks(self, root: Path) -> list[HookSuggestion]:
        settings_mod = self._settings_module(root)
        settings_path = self._module_file(root, settings_mod, ("base",)) if settings_mod else None
        urls_path = None
        if settings_path:
            m = re.search(
                r"""ROOT_URLCONF\s*=\s*["']([\w.]+)["']""", (root / settings_path).read_text("utf-8", "replace")
            )
            urls_path = self._module_file(root, m.group(1), ()) if m else None
        sp_text = (root / settings_path).read_text("utf-8", "replace") if settings_path else ""
        up_text = (root / urls_path).read_text("utf-8", "replace") if urls_path else ""
        return [
            HookSuggestion(
                settings_path,
                (
                    "from config.kit_apps import KIT_INSTALLED_APPS",
                    "from config.kit_middleware import KIT_MIDDLEWARE",
                    "INSTALLED_APPS += KIT_INSTALLED_APPS",
                    "MIDDLEWARE += KIT_MIDDLEWARE",
                ),
                "kit_apps" in sp_text and "kit_middleware" in sp_text,
            ),
            HookSuggestion(
                urls_path,
                ("from config.kit_urls import KIT_URLPATTERNS", "urlpatterns += KIT_URLPATTERNS"),
                "kit_urls" in up_text,
            ),
        ]

    @staticmethod
    def _settings_module(root: Path) -> str | None:
        manage = root / "manage.py"
        if not manage.is_file():
            return None
        m = re.search(r"""DJANGO_SETTINGS_MODULE["']\s*,\s*["']([\w.]+)["']""", manage.read_text("utf-8", "replace"))
        return m.group(1) if m else None

    @staticmethod
    def _module_file(root: Path, module: str, package_candidates: tuple[str, ...]) -> str | None:
        base = Path(*module.split("."))
        candidates = [base.with_suffix(".py"), *[base / f"{c}.py" for c in package_candidates], base / "__init__.py"]
        for cand in candidates:
            if (root / cand).is_file():
                return cand.as_posix()
        return None

    # -- doctor ----------------------------------------------------------------------

    def doctor(self, project_root: Path) -> list[CheckResult]:
        root = Path(project_root)
        results: list[CheckResult] = []
        det = self.detect(root)
        if not det.matched:
            return [CheckResult("deteksi", "fail", f"Bukan proyek Django (tidak ada: {', '.join(det.missing)}).")]
        results.append(CheckResult("deteksi", "ok", f"Proyek Django terdeteksi (django {det.runtime_version or '?'})."))
        for reg in _REGISTRIES:
            text = self._read(root, reg)
            if text is None:
                results.append(CheckResult(f"registry:{reg.path}", "warn", "Belum ada; jalankan init --adopt."))
                continue
            try:
                n = len(_parse(reg, text))
            except AdapterError as exc:
                results.append(CheckResult(f"registry:{reg.path}", "fail", str(exc)))
            else:
                results.append(CheckResult(f"registry:{reg.path}", "ok", f"Valid, {n} objek terdaftar."))
        for hook in self._hooks(root):
            label = hook.path or "settings/urls"
            if hook.path is None:
                results.append(
                    CheckResult(f"pengait:{label}", "warn", "Berkas tidak ditemukan; pasang pengait manual.")
                )
            elif hook.present:
                results.append(CheckResult(f"pengait:{label}", "ok", "Pengait registry terpasang."))
            else:
                results.append(
                    CheckResult(f"pengait:{label}", "warn", "Pengait belum ada; tambahkan: " + " ; ".join(hook.lines))
                )
        if self._run_checks:
            results.append(self._command_check(root, "manage.py check", ("uv", "run", "python", "manage.py", "check")))
            results.append(self._command_check(root, "pytest", ("uv", "run", "pytest", "-q"), no_tests_ok=True))
        return results

    def _command_check(self, root: Path, name: str, cmd: tuple[str, ...], *, no_tests_ok: bool = False) -> CheckResult:
        code, output = self._runner(list(cmd), root, 900)
        tail = output[-300:]
        if code == 0:
            return CheckResult(name, "ok", "Lulus.", cmd)
        if no_tests_ok and code == 5:
            return CheckResult(name, "warn", "Tidak ada tes yang ditemukan.", cmd)
        return CheckResult(name, "fail", f"Gagal (kode {code}): {tail}", cmd)

    # -- I/O ---------------------------------------------------------------------------

    @staticmethod
    def _target(root: Path, reg: _Registry) -> Path:
        if reg.path not in _ALLOWED_PATHS:  # pagar terakhir: hanya registry milik kit
            raise AdapterError(f"Penulisan ke {reg.path} tidak diizinkan.")
        target = root / reg.path
        resolved_root = root.resolve()
        if not target.resolve().is_relative_to(resolved_root):
            raise AdapterError(f"{reg.path} keluar dari root proyek.")
        return target

    def _read(self, root: Path, reg: _Registry) -> str | None:
        target = self._target(root, reg)
        if not target.is_file():
            return None
        return target.read_bytes().decode("utf-8").replace("\r\n", "\n")

    def _finish(self, root: Path, changes: list[FileChange], dry_run: bool) -> FileDiffPlan:
        if dry_run or not changes:
            return FileDiffPlan(tuple(changes), dry_run=dry_run, applied=False)
        by_path = {r.path: r for r in _REGISTRIES}
        targets = [(self._target(root, by_path[c.path]), c) for c in changes]  # validasi semua sebelum menulis
        for target, change in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".tmp")
            tmp.write_bytes(change.after.encode("utf-8"))
            replace_file(tmp, target)
        return FileDiffPlan(tuple(changes), dry_run=False, applied=True)
