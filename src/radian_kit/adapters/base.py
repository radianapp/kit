"""Kontrak ``StackAdapter`` (docs/17-STACK-ADAPTER-CONTRACT.md) dan penemuan plugin.

Core radian-kit stack-agnostic: seluruh pengetahuan framework berada di modul adapter.
Adapter eksternal didaftarkan lewat entry-point group ``radian_kit.adapters``.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel

ENTRY_POINT_GROUP = "radian_kit.adapters"
OBJECT_ID_RE = re.compile(r"^@[a-z0-9-]+/[a-z0-9-]+$")


class AdapterError(Exception):
    """Kesalahan adapter (input tidak valid, registry rusak, konflik, perintah gagal)."""


@dataclass(frozen=True)
class DetectionResult:
    matched: bool
    stack: str
    runtime_version: str | None = None  # spesifikasi versi framework dari proyek, bila diketahui
    evidence: tuple[str, ...] = ()  # berkas/penanda yang ditemukan
    missing: tuple[str, ...] = ()  # penanda yang tidak ada


@dataclass(frozen=True)
class CommandPlan:
    """Rencana perintah package manager; ``executed`` True bila benar-benar dijalankan."""

    commands: tuple[tuple[str, ...], ...]
    description: str
    dry_run: bool = True
    executed: bool = False


@dataclass(frozen=True)
class FileChange:
    path: str  # relatif terhadap root proyek, gaya POSIX
    before: str | None  # None = file belum ada
    after: str

    @property
    def diff(self) -> str:
        a = (self.before or "").splitlines(keepends=True)
        b = self.after.splitlines(keepends=True)
        return "".join(
            difflib.unified_diff(
                a,
                b,
                fromfile="/dev/null" if self.before is None else f"a/{self.path}",
                tofile=f"b/{self.path}",
            )
        )


@dataclass(frozen=True)
class FileDiffPlan:
    changes: tuple[FileChange, ...] = ()
    dry_run: bool = True
    applied: bool = False

    @property
    def changed(self) -> bool:
        return bool(self.changes)

    @property
    def paths(self) -> tuple[str, ...]:
        return tuple(c.path for c in self.changes)

    @property
    def diff(self) -> str:
        return "".join(c.diff for c in self.changes)


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: Literal["ok", "warn", "fail"]
    message: str
    command: tuple[str, ...] | None = None

    @property
    def ok(self) -> bool:
        return self.status != "fail"


@runtime_checkable
class StackAdapter(Protocol):
    name: str

    def detect(self, project_root: Path) -> DetectionResult: ...

    def validate_wiring(self, raw_wiring: dict[str, Any]) -> BaseModel: ...

    def sync_packages(
        self, add: list[str], remove: list[str], dev: bool = False, dry_run: bool = True
    ) -> CommandPlan: ...

    def apply_wiring(
        self, project_root: Path, object_id: str, wiring: BaseModel, dry_run: bool = True
    ) -> FileDiffPlan: ...

    def revert_wiring(self, project_root: Path, object_id: str, dry_run: bool = True) -> FileDiffPlan: ...

    def doctor(self, project_root: Path) -> list[CheckResult]: ...


@dataclass
class AdapterRegistry:
    """Hasil penemuan adapter: nama -> kelas/pabrik, plus galat plugin yang gagal dimuat."""

    adapters: dict[str, Any] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


def _builtin_adapters() -> dict[str, Any]:
    from radian_kit.adapters.django import DjangoAdapter
    from radian_kit.adapters.fastapi import FastApiAdapter
    from radian_kit.adapters.flutter import FlutterAdapter

    return {"django": DjangoAdapter, "fastapi": FastApiAdapter, "flutter": FlutterAdapter}


def discover_adapters() -> AdapterRegistry:
    """Gabungkan adapter bawaan dengan plugin entry-point; plugin tidak boleh menimpa bawaan."""
    registry = AdapterRegistry(adapters=_builtin_adapters())
    for ep in sorted(entry_points(group=ENTRY_POINT_GROUP), key=lambda e: e.name):
        if ep.name in registry.adapters:
            registry.errors[ep.name] = "nama adapter bentrok dengan adapter bawaan/terdaftar"
            continue
        try:
            factory = ep.load()
        except Exception as exc:  # plugin pihak ketiga tidak boleh merusak core
            registry.errors[ep.name] = f"{type(exc).__name__}: {exc}"
            continue
        registry.adapters[ep.name] = factory
    return registry


def get_adapter(name: str, **kwargs: Any) -> StackAdapter:
    """Buat instance adapter berdasarkan nama stack."""
    registry = discover_adapters()
    factory = registry.adapters.get(name)
    if factory is None:
        known = ", ".join(sorted(registry.adapters)) or "-"
        detail = f" ({registry.errors[name]})" if name in registry.errors else ""
        raise AdapterError(f"Adapter '{name}' tidak tersedia{detail}; terpasang: {known}")
    adapter = factory(**kwargs)
    if not isinstance(adapter, StackAdapter):
        raise AdapterError(f"Adapter '{name}' tidak memenuhi kontrak StackAdapter.")
    return adapter  # type: ignore[no-any-return]


def check_object_id(object_id: str) -> str:
    if not OBJECT_ID_RE.match(object_id):
        raise AdapterError(f"object_id harus berbentuk '@namespace/slug': {object_id!r}")
    return object_id
