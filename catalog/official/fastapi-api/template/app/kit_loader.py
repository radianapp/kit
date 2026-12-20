"""Pemuat registry radian-kit. Milik template; ``app/kit_registry.py`` dikelola radian-kit, jangan disunting."""

from __future__ import annotations

import importlib
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI

from app import kit_registry

LifespanHook = Callable[[FastAPI], Awaitable[None]]


def import_string(path: str) -> Any:
    module, _, attr = path.rpartition(".")
    if not module:
        raise ImportError(f"Path impor tidak valid: {path!r}")
    return getattr(importlib.import_module(module), attr)


def load_kit(app: FastAPI) -> None:
    """Pasang semua router dan middleware yang terdaftar di registry."""
    for module, symbol, prefix in kit_registry.KIT_ROUTERS:
        app.include_router(getattr(importlib.import_module(module), symbol), prefix=prefix)
    for path in kit_registry.KIT_MIDDLEWARES:
        app.add_middleware(import_string(path))


def lifespan_hooks() -> list[LifespanHook]:
    return [import_string(path) for path in kit_registry.KIT_LIFESPAN_HOOKS]
