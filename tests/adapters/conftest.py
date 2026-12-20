from __future__ import annotations

import pytest

MANAGE = '#!/usr/bin/env python\nimport os\nos.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")\n'
SETTINGS = 'ROOT_URLCONF = "config.urls"\nINSTALLED_APPS = ["django.contrib.admin"]\nMIDDLEWARE = []\n'
URLS = "from django.urls import path\nurlpatterns = []\n"
PYPROJECT = '[project]\nname = "demo"\nversion = "0.1.0"\ndependencies = ["Django>=5.2,<7.0", "httpx"]\n'


@pytest.fixture
def project(tmp_path):
    """Proyek Django dummy: manage.py, pyproject, config/settings.py, config/urls.py."""
    root = tmp_path / "proj"
    (root / "config").mkdir(parents=True)
    (root / "manage.py").write_text(MANAGE, encoding="utf-8")
    (root / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (root / "config" / "__init__.py").write_text("", encoding="utf-8")
    (root / "config" / "settings.py").write_text(SETTINGS, encoding="utf-8")
    (root / "config" / "urls.py").write_text(URLS, encoding="utf-8")
    return root
