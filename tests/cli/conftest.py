from __future__ import annotations

import pytest


def write_object(root, namespace, slug, *, version="1.0.0", type_="package", title=None, summary=None, **extra):
    """Tulis folder objek valid ke workspace ``root`` dan kembalikan path manifest."""
    import yaml

    data = {
        "schema_version": "1.1",
        "namespace": namespace,
        "slug": slug,
        "version": version,
        "type": type_,
        "meta": {
            "title": title or slug.title(),
            "summary": summary or f"Ringkasan bahasa manusia untuk {slug}.",
            "category": "Fitur Inti Backend",
            "author": "Tester",
            "tags": ["htmx", "auth"],
        },
        "install": {"packages": []},
        "usage": {"quick_start": "Pakai saja.", "ai_hint": "Hint."},
        **extra,
    }
    folder = root / slug
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "kit-object.yaml"
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture
def make_object():
    return write_object
