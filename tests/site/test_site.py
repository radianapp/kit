"""Situs statis kit.radian.web.id (W-020): berkas lengkap, mandiri tanpa CDN, App Launcher memuat Radian Kit."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from radian_kit.ui.brand import LOGO_SVG, logo_data_uri

SITE = Path(__file__).resolve().parents[2] / "site"


def read(name: str) -> str:
    return (SITE / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["index.html", "favicon.svg", "apps.json", "launcher.js", "CNAME", ".nojekyll"])
def test_site_files_exist(name):
    assert (SITE / name).is_file()


def test_cname_points_to_kit_domain():
    assert read("CNAME").strip() == "kit.radian.web.id"


def test_favicon_is_the_shared_logo_and_valid_svg():
    svg = read("favicon.svg").strip()
    assert svg == LOGO_SVG
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg") and root.get("viewBox") == "0 0 64 64"
    assert logo_data_uri().startswith("data:image/svg+xml,%3Csvg")


def test_apps_json_lists_the_ecosystem_with_kit():
    data = json.loads(read("apps.json"))
    apps = {a["id"]: a for a in data["apps"]}
    assert {"design", "skill", "kit"} <= set(apps)
    kit = apps["kit"]
    assert kit["url"] == "https://kit.radian.web.id" and kit["name"] == "Radian Kit"
    assert ET.fromstring(kit["icon_svg"].replace("'", '"')).get("viewBox") == "0 0 64 64"
    assert all(a["url"].startswith("https://") for a in data["apps"])


def test_launcher_fallback_includes_kit():
    js = read("launcher.js")
    assert 'id: "kit"' in js and "https://kit.radian.web.id" in js
    assert 'customElements.define("radian-app-launcher"' in js


def test_index_uses_launcher_and_local_assets_only():
    html = read("index.html")
    assert '<radian-app-launcher current="kit" src="./apps.json">' in html
    assert '<script src="./launcher.js" defer></script>' in html
    assert 'rel="icon" type="image/svg+xml" href="./favicon.svg"' in html
    # Mandiri: tidak ada skrip, stylesheet, font, atau gambar dari luar (tautan <a> biasa boleh).
    assert not re.search(r'<(script|img|iframe)[^>]+src="https?:', html)
    assert not re.search(r'<link[^>]+href="https?:', html)
    assert "@import" not in html and "fonts.googleapis" not in html


def test_index_tells_the_story_in_both_languages():
    html = read("index.html")
    for section in ('id="why"', 'id="ecosystem"', 'id="how"', 'id="install"', 'id="features"', 'id="info"'):
        assert section in html
    assert "https://github.com/radianapp/kit" in html
    keys = set(re.findall(r'data-i18n="([a-z0-9_]+)"', html))
    en_block = html.split("en: {", 1)[1].split("\n      }\n", 1)[0]
    en_keys = set(re.findall(r"^\s+([a-z0-9_]+):", en_block, re.M))
    assert keys and keys <= en_keys, sorted(keys - en_keys)


def test_pages_workflow_deploys_site_folder():
    wf = (SITE.parent / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert 'path: "site"' in wf and "actions/deploy-pages" in wf
