"""W-035: setiap objek katalog @official lolos `kit validate` (sandbox, Copier nyata, `uv add` tidak dijalankan)."""

from __future__ import annotations

import pytest
from e2e_catalog import OFFICIAL

from radian_kit.core.validator import validate_object

SLUGS = sorted(p.name for p in OFFICIAL.iterdir() if (p / "kit-object.yaml").is_file())


@pytest.mark.parametrize("slug", SLUGS)
def test_official_object_passes_validate(lab, slug):
    report = validate_object(lab.db, f"@official/{slug}")
    assert report.ok, report.human_summary
