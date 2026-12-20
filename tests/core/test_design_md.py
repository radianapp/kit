from __future__ import annotations

import tomllib

import pytest

from radian_kit.core import design_md as dm
from radian_kit.core.installer import Installer
from radian_kit.core.planner import plan_change, plan_init
from radian_kit.core.schemas import load_lockfile

UI_COPY = {"copy_files": [{"src": "files/x.html", "dest": "templates/x.html"}]}
BASE_TOKENS = {
    "color": {"primary": "#1d4ed8", "surface": {"light": "#ffffff", "dark": "#0b1220"}},
    "typography": {"body": "Inter 16/24"},
    "spacing": {"unit": "8dp"},
    "do": ["Pakai token warna"],
    "dont": ["Jangan hard-code hex"],
}
FRAGMENT = "# Tombol\n\nGunakan `btn--primary`.\n\n```\n# bukan heading\n```\n"


@pytest.fixture
def designed(env, add_object):
    """Proyek init dengan dasa-ui-base (bertoken desain) + modal-crud-htmx."""
    add_object(
        "dasa-ui-base",
        "ui-copy",
        UI_COPY,
        files={"files/x.html": "x\n", "DESIGN.fragment.md": FRAGMENT},
        design_md={"path": "DESIGN.fragment.md", "tokens": BASE_TOKENS},
    )
    a = env["adapter"]()
    plan = plan_init(env["db"], env["project"], a, template="@official/django-web", name="Portal", add=["dasa-ui-base"])
    Installer(env["db"], a).apply(plan, actor="cli")
    env["adapter_obj"] = a
    return env


def sync(env, **kw):
    return dm.sync_project(env["db"], env["project"], **kw)


# --- token & merger ----------------------------------------------------------------------------


def test_normalize_aliases_flatten_and_sort():
    t = dm.normalize_tokens(BASE_TOKENS)
    assert t.colors == {"primary": "#1d4ed8", "surface.dark": "#0b1220", "surface.light": "#ffffff"}
    assert t.typography == {"body": "Inter 16/24"} and t.spacing == {"unit": "8dp"}
    assert t.do == ("Pakai token warna",) and t.dont == ("Jangan hard-code hex",)


def test_normalize_scalar_section_and_extra():
    t = dm.normalize_tokens({"spacing": 8, "shadow": {"card": "0 1px 2px"}})
    assert t.spacing == {"spacing": "8"} and t.extra == {"shadow": {"card": "0 1px 2px"}}


@pytest.mark.parametrize(
    "bad",
    [
        {"color": {"a": ""}},
        {"color": {"a": "x" * 201}},
        {"color": {"a": "<script>alert(1)</script>"}},
        {"color": {"a": "AKIAABCDEFGHIJKLMNOP"}},
        {"color": {"bad\nkey": "#fff"}},
        {"color": {"a": True}},
    ],
)
def test_normalize_rejects_unsafe(bad):
    with pytest.raises(dm.DesignMdError):
        dm.normalize_tokens(bad)


def _frag(oid, tokens, body="", title=None):
    return dm.DesignFragment(oid, f"{oid}@1.0.0", title or oid, "Resmi", dm.normalize_tokens(tokens), body)


def test_merge_is_deterministic_and_valid():
    f = [_frag("@o/a", {"color": {"primary": "#111"}}), _frag("@o/b", {"color": {"accent": "#222"}, "do": ["X"]})]
    one, two = dm.merge_fragments("Portal", f), dm.merge_fragments("Portal", list(f))
    assert one.block == two.block and one.sha256 == two.sha256
    assert dm.validate_design_md(one.block + "\n") == []
    assert one.block.index("`accent`") < one.block.index("`primary`")  # urut alfabet
    assert one.sources == ["@o/a@1.0.0", "@o/b@1.0.0"]


def test_merge_conflict_first_wins_and_reported():
    r = dm.merge_fragments("P", [_frag("@o/a", {"color": {"p": "#111"}}), _frag("@o/b", {"color": {"p": "#222"}})])
    assert "#111" in r.block and "#222" not in r.block
    assert len(r.conflicts) == 1 and "@o/b" in r.conflicts[0]


def test_merge_dedupes_same_object_and_dedupes_bullets():
    a = _frag("@o/a", {"do": ["X"]})
    r = dm.merge_fragments("P", [a, a, _frag("@o/b", {"do": ["X"]})])
    assert r.sources == ["@o/a@1.0.0", "@o/b@1.0.0"] and r.block.count("- X ") == 1


def test_merge_empty_still_has_all_required_sections():
    r = dm.merge_fragments("P", [])
    assert dm.validate_design_md(r.block) == [] and "_Belum ada token._" in r.block


def test_body_headings_demoted_below_object_heading():
    r = dm.merge_fragments("P", [_frag("@o/a", {}, body=dm._demote_headings(FRAGMENT), title="Dasa")])
    assert "#### Tombol" in r.block and "# bukan heading" in r.block
    assert [t for lvl, t in dm.parse_design_md(r.block).headings if lvl == 1] == ["DESIGN.md — P"]


def test_table_cell_pipe_escaped():
    r = dm.merge_fragments("P", [_frag("@o/a", {"color": {"x": "a|b"}})])
    assert "a\\|b" in r.block


# --- parser & validator ------------------------------------------------------------------------


def test_validate_reports_missing_and_duplicate_sections():
    problems = dm.validate_design_md("# T\n\n## Palet Warna\n\n## Palet Warna\n")
    assert any("Tipografi" in p for p in problems) and any("lebih dari sekali" in p for p in problems)
    assert dm.validate_design_md("") == ["DESIGN.md kosong."]
    assert any("level 1" in p for p in dm.validate_design_md("## x\n"))


def test_validate_flags_active_content_and_broken_markers():
    block = dm.merge_fragments("P", []).block
    assert any("konten aktif" in p for p in dm.validate_design_md(block + "\n<script>x</script>"))
    assert any("Penanda" in p for p in dm.validate_design_md(block + "\n" + dm.BEGIN))


def test_parse_ignores_headings_in_code_fences():
    p = dm.parse_design_md("# A\n```\n## Palet Warna\n```\n")
    assert p.sections == [] and not p.has_block


def test_compose_preserves_text_outside_block_and_requires_adopt():
    block = dm.merge_fragments("P", []).block
    first = dm.compose_document(None, block)
    edited = "Catatan awal\n\n" + first + "\nCatatan akhir\n"
    new_block = dm.merge_fragments("P", [_frag("@o/a", {"color": {"p": "#111"}})]).block
    out = dm.compose_document(edited, new_block)
    assert out.startswith("Catatan awal") and out.rstrip().endswith("Catatan akhir") and "#111" in out
    with pytest.raises(dm.DesignMdError, match="--adopt"):
        dm.compose_document("# Milikku\n", block)
    adopted = dm.compose_document("# Milikku\n", block, adopt=True)
    assert adopted.startswith("# Milikku\n\n") and dm.BEGIN in adopted


# --- fragmen dari katalog ----------------------------------------------------------------------


def test_fragment_from_entry_reads_body_and_tokens(designed):
    from radian_kit.core.workspaces import get_object

    f = dm.fragment_from_entry(designed["db"], get_object(designed["db"], "dasa-ui-base"))
    assert f.object_id == "@official/dasa-ui-base" and f.trust_label == "Resmi"
    assert f.tokens.colors["primary"] == "#1d4ed8" and "#### Tombol" in f.body


@pytest.mark.parametrize(
    ("body", "msg"),
    [
        ("<script>x</script>", "konten aktif"),
        (f"a {dm.BEGIN}", "penanda"),
        ("x" * (dm.MAX_FRAGMENT_BYTES + 1), "terlalu besar"),
    ],
)
def test_fragment_body_rejected(env, add_object, body, msg):
    from radian_kit.core.workspaces import get_object

    add_object("evil", "ui-copy", UI_COPY, files={"files/x.html": "x", "f.md": body}, design_md={"path": "f.md"})
    with pytest.raises(dm.DesignMdError, match=msg):
        dm.fragment_from_entry(env["db"], get_object(env["db"], "evil"))


def test_fragment_missing_file_and_no_design(env, add_object):
    from radian_kit.core.workspaces import get_object

    add_object("ghost", "ui-copy", UI_COPY, files={"files/x.html": "x"}, design_md={"path": "nope.md"})
    with pytest.raises(dm.DesignMdError, match="tidak ditemukan"):
        dm.fragment_from_entry(env["db"], get_object(env["db"], "ghost"))
    with pytest.raises(dm.DesignMdError, match="tidak mendeklarasikan"):
        dm.fragment_from_entry(env["db"], get_object(env["db"], "django-web"))


# --- sync ke proyek, lockfile, audit -----------------------------------------------------------


def test_sync_creates_design_md_lock_and_audit(designed):
    r = sync(designed)
    root = designed["project"]
    text = (root / "DESIGN.md").read_text(encoding="utf-8")
    assert r.action == "created" and r.sources == ["@official/dasa-ui-base@1.0.0"] and r.audit_event_id
    assert dm.validate_design_md(text) == [] and "# DESIGN.md — Portal" in text and "`primary`" in text
    lock = load_lockfile(root / "kit.lock.toml")
    assert lock.design_md.sha256 == r.sha256 and lock.design_md.sources == r.sources
    assert "design_md" in tomllib.loads((root / "kit.lock.toml").read_text(encoding="utf-8"))
    ev = designed["db"].list_audit_events()[0]
    assert "design_md" in ev["detail_json"] and ev["summary"].startswith("DESIGN.md sinkron")


def test_sync_is_idempotent(designed):
    sync(designed)
    root = designed["project"]
    before = ((root / "DESIGN.md").read_bytes(), (root / "kit.lock.toml").read_bytes())
    n = len(designed["db"].list_audit_events())
    assert sync(designed).action == "unchanged"
    assert ((root / "DESIGN.md").read_bytes(), (root / "kit.lock.toml").read_bytes()) == before
    assert len(designed["db"].list_audit_events()) == n


def test_sync_dry_run_writes_nothing(designed):
    r = sync(designed, dry_run=True)
    assert r.action == "created" and not (designed["project"] / "DESIGN.md").exists()
    assert load_lockfile(designed["project"] / "kit.lock.toml").design_md is None


def test_sync_refuses_manual_edit_inside_block_unless_force(designed):
    sync(designed)
    path = designed["project"] / "DESIGN.md"
    path.write_text(path.read_text(encoding="utf-8").replace("#1d4ed8", "#ff0000"), encoding="utf-8")
    with pytest.raises(dm.DesignMdError, match="diubah manual"):
        sync(designed)
    assert "#ff0000" in path.read_text(encoding="utf-8")  # tidak tersentuh
    assert sync(designed, force=True).action == "updated" and "#1d4ed8" in path.read_text(encoding="utf-8")


def test_sync_keeps_edits_outside_block(designed):
    sync(designed)
    path = designed["project"] / "DESIGN.md"
    path.write_text("Catatan tim\n\n" + path.read_text(encoding="utf-8") + "\nPenutup\n", encoding="utf-8")
    sync(designed)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("Catatan tim") and text.rstrip().endswith("Penutup")


def test_sync_existing_file_without_block_needs_adopt(designed):
    path = designed["project"] / "DESIGN.md"
    path.write_text("# Punya sendiri\n", encoding="utf-8")
    with pytest.raises(dm.DesignMdError, match="--adopt"):
        sync(designed)
    assert sync(designed, adopt=True).action == "updated"
    assert path.read_text(encoding="utf-8").startswith("# Punya sendiri")


def test_sync_follows_objects_added_after_init(designed, add_object):
    add_object(
        "toast",
        "ui-copy",
        {"copy_files": [{"src": "files/t.html", "dest": "templates/t.html"}]},
        files={"files/t.html": "t"},
        design_md={"tokens": {"color": {"ok": "#16a34a"}}},
    )
    plan = plan_change(designed["db"], designed["project"], designed["adapter_obj"], add=["toast"])
    Installer(designed["db"], designed["adapter_obj"]).apply(plan, actor="cli")
    r = sync(designed)
    assert r.sources == ["@official/dasa-ui-base@1.0.0", "@official/toast@1.0.0"]
    assert "`ok`" in (designed["project"] / "DESIGN.md").read_text(encoding="utf-8")


def test_pull_persists_and_survives_sync(designed, add_object):
    add_object("extra", "ui-copy", UI_COPY, files={"files/x.html": "e"}, design_md={"tokens": {"color": {"e": "#abc"}}})
    r = sync(designed, extra_refs=["@official/extra"], action_label="pull")
    assert r.sources[-1] == "@official/extra@1.0.0"
    assert load_lockfile(designed["project"] / "kit.lock.toml").design_md.pulled == ["@official/extra"]
    assert "@official/extra@1.0.0" in sync(designed).sources  # sync berikutnya tetap menyertakan hasil pull


def test_sync_not_managed_project_and_unknown_ref(designed, tmp_path):
    with pytest.raises(dm.DesignMdError, match="bukan proyek radian-kit"):
        dm.sync_project(designed["db"], tmp_path / "kosong")
    with pytest.raises(dm.DesignMdError, match="tidak ditemukan"):
        sync(designed, extra_refs=["@official/hantu"])


def test_sync_rolls_back_design_file_when_lock_write_fails(designed, monkeypatch):
    path = designed["project"] / "DESIGN.md"
    lock_before = (designed["project"] / "kit.lock.toml").read_bytes()

    def boom(_):
        raise OSError("disk penuh")

    monkeypatch.setattr(dm, "dump_lockfile", boom)
    with pytest.raises(OSError, match="disk penuh"):
        sync(designed)
    assert not path.exists() and (designed["project"] / "kit.lock.toml").read_bytes() == lock_before


def test_manifest_rejects_secret_like_tokens(manifest_factory):
    from pydantic import ValidationError

    from radian_kit.core.schemas import KitObjectManifest

    with pytest.raises(ValidationError, match="rahasia"):
        KitObjectManifest.model_validate(manifest_factory(design_md={"tokens": {"k": "AKIAABCDEFGHIJKLMNOP"}}))
