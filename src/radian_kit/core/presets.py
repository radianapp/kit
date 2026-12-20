"""Preset proyek: paket bernama berisi Template Utama + komponen awal (mis. ``django``).

Preset bawaan ada di kode; preset buatan pengguna disimpan di ``presets.json`` di samping ``state.db``
(satu berkas, mudah dibaca/disalin). Preset pengguna dengan id yang sama menimpa preset bawaan.
Preset hanya menyimpan slug; ``resolve`` mengubahnya menjadi ``@namespace/slug`` dari katalog yang terindeks.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from radian_kit.core.db import StateDB

PRESET_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SLUG_RE = re.compile(r"^(?:@[a-z0-9-]+/)?[a-z0-9]+(?:-[a-z0-9]+)*$")
FILE_NAME = "presets.json"


class PresetError(Exception):
    """Galat preset yang aman ditampilkan ke pengguna."""


@dataclass(frozen=True)
class Preset:
    id: str
    title: str
    summary: str = ""
    template: str | None = None  # slug/ref Template Utama; None = hanya komponen (dipakai di Papan)
    slugs: list[str] = field(default_factory=list)
    builtin: bool = False


BUILTIN: tuple[Preset, ...] = (
    Preset(
        "django",
        "Django Lengkap",
        "Django + HTMX + Cotton, Dasa UI, halaman awal & legal, login, modal CRUD, toast, audit, dan perintah just.",
        "django-web",
        [
            "dasa-ui-base",
            "landing-legal-pages",
            "auth-rbac",
            "modal-crud-htmx",
            "toast-notifications",
            "audit-log",
            "just-commands",
        ],
        True,
    ),
    Preset(
        "django-minimal",
        "Django Minimal",
        "Django + HTMX dengan fondasi Dasa UI saja.",
        "django-web",
        ["dasa-ui-base"],
        True,
    ),
    Preset(
        "django-api",
        "Django API",
        "Django REST (DRF + OpenAPI) dengan autentikasi, catatan audit, dan perintah just.",
        "django-api",
        ["auth-rbac", "audit-log", "just-commands"],
        True,
    ),
    Preset(
        "portal-internal",
        "Portal Internal",
        "Fondasi UI, autentikasi, dan catatan audit untuk aplikasi internal.",
        None,
        ["dasa-ui-base", "auth-rbac", "audit-log"],
        True,
    ),
    Preset(
        "crud-cepat",
        "CRUD Cepat",
        "Fondasi UI dan modal form + tabel CRUD siap pakai.",
        None,
        ["dasa-ui-base", "modal-crud-htmx"],
        True,
    ),
)


def presets_file(db: StateDB) -> Path:
    return db.path.with_name(FILE_NAME)


def _validate(p: Preset) -> None:
    if not PRESET_ID_RE.match(p.id):
        raise PresetError(f"Id preset '{p.id}' tidak valid (huruf kecil, angka, tanda hubung).")
    if not p.title.strip():
        raise PresetError("Judul preset wajib diisi.")
    if p.template is not None and not _SLUG_RE.match(p.template):
        raise PresetError(f"Template '{p.template}' tidak valid.")
    for s in p.slugs:
        if not _SLUG_RE.match(s):
            raise PresetError(f"Komponen '{s}' tidak valid.")
    if len(set(p.slugs)) != len(p.slugs):
        raise PresetError("Daftar komponen preset berisi duplikat.")


def load_user(db: StateDB) -> dict[str, Preset]:
    f = presets_file(db)
    if not f.is_file():
        return {}
    try:
        raw = json.loads(f.read_text(encoding="utf-8"))
        items = raw["presets"]
        out = {
            x["id"]: Preset(
                builtin=False, **{k: x[k] for k in ("id", "title", "summary", "template", "slugs") if k in x}
            )
            for x in items
        }
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PresetError(f"{f} rusak atau tidak terbaca: {exc}") from exc
    for p in out.values():
        _validate(p)
    return out


def list_presets(db: StateDB) -> list[Preset]:
    merged = {p.id: p for p in BUILTIN}
    merged.update(load_user(db))
    return list(merged.values())


def get_preset(db: StateDB, preset_id: str) -> Preset:
    for p in list_presets(db):
        if p.id == preset_id:
            return p
    raise PresetError(f"Preset '{preset_id}' tidak ditemukan. Lihat: kit preset list")


def save_preset(db: StateDB, preset: Preset) -> Preset:
    preset = Preset(
        preset.id, preset.title.strip(), preset.summary.strip(), preset.template or None, list(preset.slugs), False
    )
    _validate(preset)
    user = load_user(db)
    user[preset.id] = preset
    _write(db, user)
    return preset


def remove_preset(db: StateDB, preset_id: str) -> None:
    user = load_user(db)
    if preset_id not in user:
        if any(p.id == preset_id for p in BUILTIN):
            raise PresetError(
                f"Preset '{preset_id}' adalah bawaan dan tidak bisa dihapus (buat versi sendiri untuk menimpanya)."
            )
        raise PresetError(f"Preset '{preset_id}' tidak ditemukan.")
    del user[preset_id]
    _write(db, user)


def _write(db: StateDB, user: dict[str, Preset]) -> None:
    f = presets_file(db)
    f.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {"presets": [{k: v for k, v in asdict(p).items() if k != "builtin"} for p in user.values()]}
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(f)


def resolve(db: StateDB, preset: Preset) -> tuple[str | None, list[str]]:
    """Ubah slug preset menjadi ``(@ns/template | None, [@ns/slug, ...])``; galat bila ada yang tidak ada di katalog."""
    from radian_kit.core import workspaces as ws

    by_slug: dict[str, list[Any]] = {}
    for e in ws.search_objects(db, ""):
        by_slug.setdefault(e.slug, []).append(e)

    def one(ref: str) -> str:
        if ref.startswith("@"):
            return ref
        cands = sorted(by_slug.get(ref, []), key=lambda e: e.trust_level != "official")
        if not cands:
            raise PresetError(
                f"Preset '{preset.id}' butuh '{ref}' yang tidak ada di katalog. "
                "Daftarkan workspace-nya (kit workspace list)."
            )
        return f"@{cands[0].namespace}/{ref}"

    return (one(preset.template) if preset.template else None), [one(s) for s in preset.slugs]
