from __future__ import annotations

import pytest

from radian_kit.core.resolver import (
    InstalledObject,
    ProjectContext,
    VersionSpec,
    parse_requirement,
    parse_version,
    resolve_additions,
    resolve_removals,
)

CTX = ProjectContext(stack="django", runtime={"python": "3.12.4", "django": "6.0"})


def ids(entries):
    return [f"@{e.namespace}/{e.slug}" for e in entries]


def kinds(res):
    return sorted(c.kind for c in res.conflicts)


# --- SemVer ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("spec", "version", "expected"),
    [
        (">=1.0.0", "1.0.0", True),
        (">=1.0.0", "0.9.9", False),
        (">=5.2,<7.0", "6.0", True),
        (">=5.2,<7.0", "7.0", False),
        (">=5.2,<7.0", "5.1.9", False),
        ("1.2.3", "1.2.3", True),
        ("==1.2", "1.2.0", True),
        ("!=1.0.0", "1.0.0", False),
        (">1.0.0", "1.0.0", False),
        ("<=2", "2.0.0", True),
        ("", "9.9.9", True),
        ("*", "0.0.1", True),
        (">=1.0.0", "1.0.0-rc.1", False),  # pre-release < rilis
        (">=1.10.0", "1.9.0", False),  # numerik, bukan leksikografis
    ],
)
def test_version_spec(spec, version, expected):
    assert VersionSpec(spec).matches(version) is expected


@pytest.mark.parametrize("bad", ["~>1.0", ">=abc", ">=1.0,,", "latest"])
def test_version_spec_invalid(bad):
    with pytest.raises(ValueError, match="tidak valid"):
        VersionSpec(bad)


def test_parse_helpers():
    assert parse_version("1.10") > parse_version("1.9.9")
    assert parse_version("1.0.0") > parse_version("1.0.0-rc.1")
    rid, spec = parse_requirement("@official/dasa-ui-base@>=1.0.0")
    assert rid == "@official/dasa-ui-base" and spec.matches("1.2.0")
    assert parse_requirement("@a/b")[1].matches("0.0.1")
    with pytest.raises(ValueError):
        parse_requirement("dasa-ui-base")


# --- penambahan ---------------------------------------------------------------------------


def test_prerequisites_added_automatically_in_topological_order(env):
    res = resolve_additions(env["db"], ["@official/modal-crud-htmx"], CTX)
    assert res.ok
    assert ids(res.order) == ["@official/dasa-ui-base", "@official/modal-crud-htmx"]
    assert ids(res.auto_added) == ["@official/dasa-ui-base"]
    assert res.requested == ["@official/modal-crud-htmx"]


def test_chain_and_dedupe_and_deterministic_order(env):
    res = resolve_additions(env["db"], ["audit-log", "modal-crud-htmx", "auth-rbac"], CTX)
    assert res.ok
    order = ids(res.order)
    assert order.index("@official/auth-rbac") < order.index("@official/audit-log")
    assert order.index("@official/dasa-ui-base") < order.index("@official/modal-crud-htmx")
    assert len(order) == len(set(order)) == 4
    assert order == ids(resolve_additions(env["db"], ["auth-rbac", "modal-crud-htmx", "audit-log"], CTX).order)


def test_unknown_object_and_missing_prerequisite(env, add_object):
    res = resolve_additions(env["db"], ["@official/ghost"], CTX)
    assert not res.ok and "ghost" in res.missing[0]
    add_object("needs-ghost", requires=["@official/ghost@>=1.0.0"])
    res = resolve_additions(env["db"], ["needs-ghost"], CTX)
    assert not res.ok and "@official/ghost@>=1.0.0" in res.missing[0]


def test_prerequisite_version_not_satisfiable_is_missing(env, add_object):
    add_object("wants-new-ui", requires=["@official/dasa-ui-base@>=2.0.0"])
    res = resolve_additions(env["db"], ["wants-new-ui"], CTX)
    assert not res.ok and res.missing


def test_installed_prerequisite_is_reused_or_mismatch_detected(env, add_object):
    base = InstalledObject("official", "dasa-ui-base", "1.0.0")
    ctx = ProjectContext("django", CTX.runtime, (base,))
    res = resolve_additions(env["db"], ["modal-crud-htmx"], ctx)
    assert res.ok and ids(res.order) == ["@official/modal-crud-htmx"] and not res.auto_added
    add_object("wants-new-ui", requires=["@official/dasa-ui-base@>=2.0.0"])
    res = resolve_additions(env["db"], ["wants-new-ui"], ctx)
    assert kinds(res) == ["version_mismatch"]


def test_selected_prerequisite_version_mismatch(env, add_object):
    add_object("wants-new-ui", requires=["@official/dasa-ui-base@>=2.0.0"])
    res = resolve_additions(env["db"], ["dasa-ui-base", "wants-new-ui"], CTX)
    assert kinds(res) == ["version_mismatch"]


def test_already_installed(env):
    same = InstalledObject("official", "auth-rbac", "1.0.0")
    res = resolve_additions(env["db"], ["auth-rbac"], ProjectContext("django", CTX.runtime, (same,)))
    assert res.ok and res.already_installed == ["@official/auth-rbac"] and res.order == []
    older = InstalledObject("official", "auth-rbac", "0.9.0")
    res = resolve_additions(env["db"], ["auth-rbac"], ProjectContext("django", CTX.runtime, (older,)))
    assert kinds(res) == ["already_installed"]


def test_stack_and_runtime_compatibility(env, add_object):
    add_object("fast-thing", compatibility={"stack": "fastapi"})
    assert kinds(resolve_additions(env["db"], ["fast-thing"], CTX)) == ["stack_mismatch"]
    add_object("new-django", compatibility={"stack": "django", "runtime": {"django": ">=7.0", "python": ">=3.12"}})
    res = resolve_additions(env["db"], ["new-django"], CTX)
    assert kinds(res) == ["runtime_incompatible"] and "django" in res.conflicts[0].message
    ok_ctx = ProjectContext("django", {"python": "3.12.4", "django": "7.1"})
    assert resolve_additions(env["db"], ["new-django"], ok_ctx).ok
    unknown_ctx = ProjectContext("django", {})  # versi tak diketahui -> tidak memblokir
    assert resolve_additions(env["db"], ["new-django"], unknown_ctx).ok


def test_template_cannot_be_added_to_existing_project(env):
    res = resolve_additions(env["db"], ["django-web"], CTX)
    assert kinds(res) == ["template_not_addable"]
    assert resolve_additions(env["db"], ["django-web"], CTX, allow_template=True).ok


def test_declared_conflicts(env, add_object):
    add_object("rival", conflicts=["@official/auth-rbac@>=1.0.0"])
    assert kinds(resolve_additions(env["db"], ["rival", "auth-rbac"], CTX)) == ["declared_conflict"]
    installed = ProjectContext("django", CTX.runtime, (InstalledObject("official", "auth-rbac", "1.0.0"),))
    assert kinds(resolve_additions(env["db"], ["rival"], installed)) == ["declared_conflict"]
    add_object("rival-old", conflicts=["@official/auth-rbac@<1.0.0"])
    assert resolve_additions(env["db"], ["rival-old", "auth-rbac"], CTX).ok  # versi di luar rentang


def test_url_prefix_app_and_middleware_collisions(env, add_object):
    wiring = {
        "url_includes": [{"prefix": "audit/", "module": "x.urls"}],
        "django_apps": ["kit_audit"],
        "middleware": ["a.B"],
    }
    add_object("collider", install={"packages": [], "wiring": wiring})
    res = resolve_additions(env["db"], ["collider", "audit-log", "auth-rbac"], CTX)
    assert kinds(res) == ["app_name", "url_prefix"]
    assert any("audit/" in c.message for c in res.conflicts)
    installed = InstalledObject(
        "official", "other", "1.0.0", {"url_includes": [{"prefix": "items/", "module": "o.urls"}]}
    )
    res = resolve_additions(env["db"], ["modal-crud-htmx"], ProjectContext("django", CTX.runtime, (installed,)))
    assert "url_prefix" in kinds(res)


def test_community_hooks_blocked_until_approved(env, add_object):
    from catalog_builder import build_catalog

    from radian_kit.core.workspaces import add_workspace, sync_workspace

    root = build_catalog(env["tmp"] / "community-ws", ns="community")
    from catalog_builder import manifest, put_object

    put_object(
        root, "hooky", manifest("community", "hooky", "package", {"packages": [], "hooks_policy": "explicit-approval"})
    )
    add_workspace(env["db"], str(root), namespace="community", trust_level="community")
    sync_workspace(env["db"], "community")
    res = resolve_additions(env["db"], ["@community/hooky"], CTX)
    assert not res.ok and res.blocked_hooks == ["@community/hooky@1.0.0"]
    assert resolve_additions(env["db"], ["@community/hooky"], CTX, approved_hooks=["@community/hooky"]).ok
    assert resolve_additions(env["db"], ["@community/hooky"], CTX, approved_hooks=["@community/hooky@1.0.0"]).ok
    # objek resmi/lokal dengan explicit-approval tidak diblokir
    add_object("official-hooky", install={"packages": [], "hooks_policy": "explicit-approval"})
    assert resolve_additions(env["db"], ["official-hooky"], CTX).ok


def test_cycle_detected(env, add_object):
    add_object("cyc-a", requires=["@official/cyc-b"])
    add_object("cyc-b", requires=["@official/cyc-a"])
    res = resolve_additions(env["db"], ["cyc-a"], CTX)
    assert kinds(res) == ["cycle"]


def test_bad_requires_reported(env, add_object):
    add_object("bad-req", requires=["not a ref"])
    assert kinds(resolve_additions(env["db"], ["bad-req"], CTX)) == ["bad_requires"]


# --- pencabutan --------------------------------------------------------------------------------


def test_removal_blocked_when_required_by_remaining(env):
    inst = (
        InstalledObject("official", "auth-rbac", "1.0.0"),
        InstalledObject("official", "audit-log", "1.0.0"),
    )
    ctx = ProjectContext("django", CTX.runtime, inst)
    res = resolve_removals(env["db"], ["@official/auth-rbac"], ctx)
    assert kinds(res) == ["required_by"] and "audit-log" in res.conflicts[0].message
    assert resolve_removals(env["db"], ["@official/auth-rbac", "@official/audit-log"], ctx).ok
    assert resolve_removals(env["db"], ["@official/audit-log"], ctx).ok


def test_removal_of_unknown_and_uncatalogued(env):
    ctx = ProjectContext("django", CTX.runtime, (InstalledObject("official", "audit-log", "1.0.0"),))
    res = resolve_removals(env["db"], ["@official/nope"], ctx)
    assert not res.ok and "tidak terpasang" in res.missing[0]
    gone = ProjectContext(
        "django",
        CTX.runtime,
        (InstalledObject("official", "auth-rbac", "1.0.0"), InstalledObject("official", "vanished", "1.0.0")),
    )
    res = resolve_removals(env["db"], ["auth-rbac"], gone)  # slug polos diterima
    assert res.ok and res.requested == ["@official/auth-rbac"] and any("vanished" in w for w in res.warnings)
    twice = ProjectContext(
        "django", CTX.runtime, (InstalledObject("official", "x-y", "1.0.0"), InstalledObject("local", "x-y", "1.0.0"))
    )
    assert "ambigu" in resolve_removals(env["db"], ["x-y"], twice).missing[0]
