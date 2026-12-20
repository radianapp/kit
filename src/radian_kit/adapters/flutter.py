"""FlutterAdapter: wiring lewat dua berkas Dart terisolasi, tanpa menyunting ``app_router.dart``/``app.dart`` (ADR-03).

Hanya dua berkas milik kit yang pernah ditulis:

- ``lib/kit/kit_routes.dart``     -> ``kitRoutes``     (daftar ``GoRoute``; dimuat ``core/router/app_router.dart``)
- ``lib/kit/kit_providers.dart``  -> ``kitProviders``  (penginisialisasi ``(ref) => ref.watch(provider)``
  yang dijalankan ``app.dart`` saat start)

Setiap berkas punya dua area bermarka ``// >>> radian-kit: @ns/slug`` ... ``// <<< radian-kit: @ns/slug``: blok
``import`` di atas dan blok entri di dalam daftar. Berkas dibangkitkan ulang secara deterministik dari blok-blok itu
dan parser bersifat ketat: isi tak dikenal tidak pernah ditimpa.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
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
from radian_kit.adapters.django import Runner
from radian_kit.core.fsutil import replace_file
from radian_kit.core.schemas import FLUTTER_PROVIDERS_PATH, FLUTTER_ROUTES_PATH, FlutterWiringSpec

HEADER = "// Managed by radian-kit - jangan edit manual."
PACKAGE_RE = re.compile(r"^[a-z][a-z0-9_]*(?::\^?[0-9][0-9A-Za-z.+-]*)?$")
_IDENT = r"[A-Za-z_][A-Za-z0-9_]*"
_IMPORT_RE = re.compile(r"^import '(package:[a-z_][a-z0-9_]*(?:/[A-Za-z0-9_.-]+)+\.dart)';$")
_ROUTE_RE = re.compile(
    r"^  GoRoute\(path: '(/[A-Za-z0-9_:/-]*)', builder: \(context, state\) => const ([A-Z][A-Za-z0-9_]*)\(\)\),$"
)
_PROVIDER_RE = re.compile(rf"^  \(ref\) => ref\.watch\(({_IDENT})\),$")
_BEGIN_RE = re.compile(r"^(?:  )?// >>> radian-kit: (@[a-z0-9-]+/[a-z0-9-]+)$")
_END_RE = re.compile(r"^(?:  )?// <<< radian-kit: (@[a-z0-9-]+/[a-z0-9-]+)$")


def _run(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
    exe = shutil.which(cmd[0]) or cmd[0]  # Windows: 'flutter' adalah flutter.bat, tidak ditemukan tanpa which()
    try:
        proc = subprocess.run(
            [exe, *cmd[1:]],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "NO_COLOR": "1", "CI": "true"},
        )
    except FileNotFoundError:
        return 127, f"perintah tidak ditemukan: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"melebihi batas waktu {timeout} detik"
    return proc.returncode, (proc.stdout + proc.stderr).strip()


@dataclass(frozen=True)
class _Registry:
    field: str  # 'routes' | 'providers'
    path: str
    fixed_imports: tuple[str, ...]
    open_line: str
    empty_line: str
    entry_re: re.Pattern[str]

    def render_entry(self, entry: Any) -> str:
        if self.field == "routes":
            path, builder = entry
            return f"  GoRoute(path: '{path}', builder: (context, state) => const {builder}()),"
        return f"  (ref) => ref.watch({entry}),"

    def parse_entry(self, line: str) -> Any | None:
        m = self.entry_re.match(line)
        if not m:
            return None
        return tuple(m.groups()) if self.field == "routes" else m.group(1)

    def conflict_key(self, entry: Any) -> str:
        return entry[0] if self.field == "routes" else str(entry)


_REGISTRIES: tuple[_Registry, ...] = (
    _Registry(
        "routes",
        FLUTTER_ROUTES_PATH,
        ("import 'package:go_router/go_router.dart';",),
        "final List<RouteBase> kitRoutes = <RouteBase>[",
        "final List<RouteBase> kitRoutes = <RouteBase>[];",
        _ROUTE_RE,
    ),
    _Registry(
        "providers",
        FLUTTER_PROVIDERS_PATH,
        ("import 'package:flutter_riverpod/flutter_riverpod.dart';",),
        "final List<void Function(WidgetRef ref)> kitProviders = <void Function(WidgetRef ref)>[",
        "final List<void Function(WidgetRef ref)> kitProviders = <void Function(WidgetRef ref)>[];",
        _PROVIDER_RE,
    ),
)
_BY_PATH = {r.path: r for r in _REGISTRIES}
_ALLOWED_PATHS = frozenset(_BY_PATH)


@dataclass
class _Block:
    imports: list[str]
    entries: list[Any]


Blocks = dict[str, _Block]  # object_id -> blok (urutan sisip dipertahankan)


def _bad(reg: _Registry, n: int, why: str) -> AdapterError:
    return AdapterError(f"{reg.path}:{n}: {why}; file ini dikelola radian-kit dan tidak ditimpa.")


def _parse(reg: _Registry, text: str) -> Blocks:
    """Parse ketat isi registry; ``AdapterError`` bila ada baris yang tidak dikenali."""
    if not text.strip():
        return {}  # berkas kosong (mis. dari template) = registry kosong
    lines = text.splitlines()
    i = 0
    if lines[i] == HEADER:
        i += 1
    for fixed in reg.fixed_imports:
        if i >= len(lines) or lines[i] != fixed:
            raise _bad(reg, i + 1, f"diharapkan baris '{fixed}'")
        i += 1
    blocks: Blocks = {}

    # area impor berakhir di baris deklarasi daftar (kosong atau terbuka)
    while i < len(lines) and lines[i] not in (reg.open_line, reg.empty_line):
        # baca satu blok impor per iterasi
        if not lines[i].strip():
            i += 1
            continue
        m = _BEGIN_RE.match(lines[i])
        if not m:
            raise _bad(reg, i + 1, "baris tak dikenal sebelum deklarasi daftar")
        oid = m.group(1)
        if oid in blocks:
            raise _bad(reg, i + 1, f"blok impor ganda untuk {oid}")
        blocks[oid] = _Block([], [])
        i += 1
        while i < len(lines) and not _END_RE.match(lines[i]):
            im = _IMPORT_RE.match(lines[i])
            if not im:
                raise _bad(reg, i + 1, "impor tidak dikenal")
            blocks[oid].imports.append(im.group(1))
            i += 1
        if i >= len(lines) or _END_RE.match(lines[i]).group(1) != oid:  # type: ignore[union-attr]
            raise _bad(reg, len(lines), "penutup blok impor tidak cocok")
        i += 1
    if i >= len(lines):
        raise _bad(reg, len(lines), "deklarasi daftar tidak ditemukan")
    if lines[i] == reg.empty_line:
        i += 1
    else:
        i += 1
        _read_entries(reg, lines, i, blocks)
        return blocks
    if any(ln.strip() for ln in lines[i:]):
        raise _bad(reg, i + 1, "isi tak dikenal setelah daftar kosong")
    return blocks


def _read_entries(reg: _Registry, lines: list[str], i: int, blocks: Blocks) -> None:
    current: str | None = None
    seen: set[str] = set()
    while i < len(lines):
        line = lines[i]
        if current is None:
            if line == "];":
                if any(ln.strip() for ln in lines[i + 1 :]):
                    raise _bad(reg, i + 2, "isi tak dikenal setelah daftar")
                return
            m = _BEGIN_RE.match(line)
            if not m:
                raise _bad(reg, i + 1, "entri di luar blok objek")
            current = m.group(1)
            if current in seen:
                raise _bad(reg, i + 1, f"blok entri ganda untuk {current}")
            seen.add(current)
            blocks.setdefault(current, _Block([], []))
        else:
            m = _END_RE.match(line)
            if m:
                if m.group(1) != current:
                    raise _bad(reg, i + 1, "penutup blok tidak cocok")
                current = None
            else:
                entry = reg.parse_entry(line)
                if entry is None:
                    raise _bad(reg, i + 1, "entri tidak dikenal")
                blocks[current].entries.append(entry)
        i += 1
    raise _bad(reg, len(lines), "daftar tidak ditutup dengan benar")


def _render(reg: _Registry, blocks: Blocks) -> str:
    out = [HEADER, *reg.fixed_imports]
    for oid, block in blocks.items():
        if block.imports:
            out.append(f"// >>> radian-kit: {oid}")
            out.extend(f"import '{uri}';" for uri in block.imports)
            out.append(f"// <<< radian-kit: {oid}")
    out.append("")
    with_entries = {oid: b for oid, b in blocks.items() if b.entries}
    if not with_entries:
        out.append(reg.empty_line)
    else:
        out.append(reg.open_line)
        for oid, block in with_entries.items():
            out.append(f"  // >>> radian-kit: {oid}")
            out.extend(reg.render_entry(e) for e in block.entries)
            out.append(f"  // <<< radian-kit: {oid}")
        out.append("];")
    return "\n".join(out) + "\n"


def _block_for(reg: _Registry, wiring: FlutterWiringSpec) -> _Block:
    if reg.field == "routes":
        imports = list(dict.fromkeys(r.import_uri for r in wiring.routes))
        return _Block(imports, [(r.path, r.builder) for r in wiring.routes])
    imports = list(dict.fromkeys(p.import_uri for p in wiring.providers))
    return _Block(imports, [p.symbol for p in wiring.providers])


class FlutterAdapter:
    name = "flutter"
    default_runtime = "3.27"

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
        for marker in ("pubspec.yaml", "lib/main.dart"):
            (evidence if (root / marker).is_file() else missing).append(marker)
        version = None
        pubspec = root / "pubspec.yaml"
        if pubspec.is_file():
            try:
                data = yaml.safe_load(pubspec.read_text(encoding="utf-8")) or {}
            except (yaml.YAMLError, OSError, UnicodeDecodeError):
                data = {}
            deps = data.get("dependencies") if isinstance(data, dict) else None
            flutter_dep = deps.get("flutter") if isinstance(deps, dict) else None
            if isinstance(flutter_dep, dict) and flutter_dep.get("sdk") == "flutter":
                evidence.append("dependency:flutter")
                env = data.get("environment") or {}
                version = str(env.get("flutter") or env.get("sdk") or "*")
            else:
                missing.append("dependency:flutter")
        return DetectionResult(
            matched=not missing,
            stack=self.name,
            runtime_version=version,
            evidence=tuple(evidence),
            missing=tuple(missing),
        )

    # -- validasi & paket ------------------------------------------------------

    def validate_wiring(self, raw_wiring: dict[str, Any]) -> BaseModel:
        return FlutterWiringSpec.model_validate(raw_wiring)

    def sync_packages(self, add: list[str], remove: list[str], dev: bool = False, dry_run: bool = True) -> CommandPlan:
        """Paket pub.dev: ``nama`` atau ``nama:^1.2.3``; dev memakai awalan ``dev:`` pada ``flutter pub add``."""
        for pkg in [*add, *remove]:
            if not PACKAGE_RE.match(pkg):
                raise AdapterError(f"Spesifikasi paket tidak valid (pakai 'nama' atau 'nama:^1.2.3'): {pkg!r}")
        cmds: list[tuple[str, ...]] = []
        if add:
            cmds.append(("flutter", "pub", "add", *(f"dev:{p}" if dev else p for p in add)))
        if remove:
            cmds.append(("flutter", "pub", "remove", *(p.split(":")[0] for p in remove)))
        desc = "; ".join(" ".join(c) for c in cmds) or "tidak ada perubahan paket"
        if dry_run or not cmds:
            return CommandPlan(tuple(cmds), desc, dry_run=dry_run, executed=False)
        if self.project_root is None:
            raise AdapterError("project_root wajib diberikan ke FlutterAdapter untuk menjalankan perintah paket.")
        for cmd in cmds:
            code, output = self._runner(list(cmd), self.project_root, 600)
            if code != 0:
                raise AdapterError(f"'{' '.join(cmd)}' gagal (kode {code}): {output[-500:]}")
        return CommandPlan(tuple(cmds), desc, dry_run=False, executed=True)

    # -- wiring ---------------------------------------------------------------------

    def apply_wiring(self, project_root: Path, object_id: str, wiring: BaseModel, dry_run: bool = True) -> FileDiffPlan:
        check_object_id(object_id)
        spec = (
            wiring if isinstance(wiring, FlutterWiringSpec) else FlutterWiringSpec.model_validate(wiring.model_dump())
        )
        root = Path(project_root)
        changes: list[FileChange] = []
        for reg in _REGISTRIES:
            before = self._read(root, reg)
            blocks = _parse(reg, before or "")
            new = _block_for(reg, spec)
            for other, block in blocks.items():
                if other == object_id:
                    continue
                clash = {reg.conflict_key(e) for e in block.entries} & {reg.conflict_key(e) for e in new.entries}
                if clash:
                    raise AdapterError(f"{reg.field}: {sorted(clash)} sudah didaftarkan oleh {other}")
            if len({reg.conflict_key(e) for e in new.entries}) != len(new.entries):
                raise AdapterError(f"{reg.field}: entri ganda dalam satu objek")
            if new.entries:
                blocks[object_id] = new
            elif object_id in blocks:
                del blocks[object_id]
            else:
                continue  # tidak ada yang perlu ditulis: jangan membuat/memformat ulang berkas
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

    # -- doctor ----------------------------------------------------------------------

    def doctor(self, project_root: Path) -> list[CheckResult]:
        root = Path(project_root)
        det = self.detect(root)
        if not det.matched:
            return [CheckResult("deteksi", "fail", f"Bukan proyek Flutter (tidak ada: {', '.join(det.missing)}).")]
        results = [CheckResult("deteksi", "ok", f"Proyek Flutter terdeteksi (flutter {det.runtime_version or '?'}).")]
        for reg in _REGISTRIES:
            text = self._read(root, reg)
            if text is None:
                results.append(CheckResult(f"registry:{reg.path}", "warn", "Belum ada registry."))
                continue
            try:
                n = len(_parse(reg, text))
            except AdapterError as exc:
                results.append(CheckResult(f"registry:{reg.path}", "fail", str(exc)))
            else:
                results.append(CheckResult(f"registry:{reg.path}", "ok", f"Valid, {n} objek terdaftar."))
        for label, rel, needle in (
            ("pengait:app_router", "lib/core/router/app_router.dart", "kit_routes"),
            ("pengait:app", "lib/app.dart", "kit_providers"),
        ):
            target = root / rel
            if target.is_file() and needle in target.read_text("utf-8", "replace"):
                results.append(CheckResult(label, "ok", f"{rel} memuat registry."))
            else:
                results.append(CheckResult(label, "warn", f"{rel} belum memuat {needle}.dart; tambahkan impornya."))
        if self._run_checks:
            results.append(self._command_check(root, "flutter analyze", ("flutter", "analyze")))
            results.append(self._command_check(root, "flutter test", ("flutter", "test"), no_tests_ok=True))
        return results

    def _command_check(self, root: Path, name: str, cmd: tuple[str, ...], *, no_tests_ok: bool = False) -> CheckResult:
        code, output = self._runner(list(cmd), root, 900)
        if code == 0:
            return CheckResult(name, "ok", "Lulus.", cmd)
        if no_tests_ok and ("no tests" in output.lower() or "test directory" in output.lower()):
            return CheckResult(name, "warn", "Tidak ada tes yang ditemukan.", cmd)
        return CheckResult(name, "fail", f"Gagal (kode {code}): {output[-300:]}", cmd)

    # -- I/O ---------------------------------------------------------------------------

    @staticmethod
    def _target(root: Path, reg: _Registry) -> Path:
        if reg.path not in _ALLOWED_PATHS:  # pagar terakhir: hanya registry milik kit
            raise AdapterError(f"Penulisan ke {reg.path} tidak diizinkan.")
        target = root / reg.path
        if not target.resolve().is_relative_to(root.resolve()):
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
        targets = [(self._target(root, _BY_PATH[c.path]), c) for c in changes]  # validasi semua sebelum menulis
        for target, change in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".tmp")
            tmp.write_bytes(change.after.encode("utf-8"))
            replace_file(tmp, target)
        return FileDiffPlan(tuple(changes), dry_run=False, applied=True)
