"""Contract checks with disposable npm bytes and the offline transport fixture."""

import json

import pytest
from test_astro import _ASSERTIONS, _DRAFT, _LOADER, _POST, _offline_builds
from test_astro import collection as collection
from test_astro import site as site

from alveo.providers.runtimes import astro, web_tools
from alveo.providers.runtimes.astro_collections import CollectionCheck

_PAGE = "src/pages/index.astro"


@pytest.fixture
def assignment(collection):
    _, root, store = collection
    inputs = (root, root.parent / "cache", store, CollectionCheck.model_validate(_ASSERTIONS))
    sources = {
        _PAGE: "<h1>Proposed</h1>",
        _LOADER: "export const collections = {blog: {}}",
        _POST: "# Visible",
        _DRAFT: "# Hidden",
    }
    return inputs, sources


def test_inventory_is_independent_of_checkout_sources(assignment, monkeypatch):
    inputs, sources = assignment
    root, _, _, checks = inputs
    plan = astro.reviewed_inputs(*inputs)
    assert plan["files"] == {} and plan["collection"] == _ASSERTIONS
    assert plan["builds"] == ["populated", "empty"]
    assert str(root.parent) not in json.dumps(plan)
    (root / _LOADER).unlink()
    (root / _PAGE).write_text('const secret = "PRIVATE"')
    assert astro.reviewed_inputs(*inputs) == plan
    other = checks.model_copy(update={"route": "/other/"})
    assert astro.reviewed_inputs(*inputs[:-1], other)["digest"] != plan["digest"]
    headers = _offline_builds(monkeypatch, [b"passed 3\n", b"passed 1\n"])
    result = astro.run_snapshot(*inputs, plan["digest"], sources, lambda: None)
    assert result == {"status": "passed", "tests": 2}
    assert [h["collection"]["variant"] for h in headers] == ["populated", "empty"]
    assert headers[0]["sources"] == sources
    assert headers[1]["sources"] == {_PAGE: sources[_PAGE], _LOADER: sources[_LOADER]}
    assert headers[1]["collection"]["directories"] == ["src/content/blog"]
    assert "PRIVATE" not in str(headers)
    assert not (root / _LOADER).exists()


def test_missing_checks_and_revoked_approval_never_reach_docker(assignment):
    inputs, sources = assignment
    digest = astro.reviewed_inputs(*inputs)["digest"]

    def revoked():
        raise PermissionError("PRIVATE")

    with pytest.raises(ValueError) as err:
        astro.run_snapshot(*inputs, digest, sources, revoked)
    assert "PRIVATE" not in str(err.value)
    with pytest.raises(ValueError):
        astro.run_snapshot(*inputs[:-1], None, digest, sources, lambda: None)
    with pytest.raises(ValueError):
        astro.run_snapshot(*inputs, digest, {}, lambda: None)


@pytest.mark.parametrize("damage", ["archive", "manifest", "parser", "runner", "approval"])
def test_inventory_drift_denied_before_docker(assignment, site, damage, monkeypatch):
    inputs, sources = assignment
    approval = astro.reviewed_inputs(*inputs)["digest"]
    if damage == "archive":
        site[-1].unlink()
    if damage == "manifest":
        with (inputs[0] / "package.json").open("a") as stream:
            stream.write(" ")
    if damage == "parser":
        monkeypatch.setattr(web_tools, "_cached", lambda *_: {})
    if damage == "runner":
        before = astro._entry
        monkeypatch.setattr(astro, "_entry", lambda flag: (*before(flag), "changed"))
    if damage == "approval":
        approval = None
    if damage in {"archive", "parser"}:
        with pytest.raises(ValueError):
            astro.reviewed_inputs(*inputs)
    with pytest.raises(ValueError):
        astro.run_snapshot(*inputs, approval, sources, lambda: None)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        (_PAGE, None),
        (_LOADER, None),
        (_DRAFT, None),
        ("src/content/config.ts", "bad"),
        ("src/content/../draft.md", "bad"),
        ("src/pages/post.md", "bad"),
        ("src/node_modules/other.js", "bad"),
        ("src/pages/INDEX.astro", "duplicate"),
        (_POST, 'password = "PRIVATE"'),
        (_PAGE, "é" * 131072),
        (_PAGE, 42),
    ],
)
def test_invalid_proposal_never_reaches_docker(assignment, key, value):
    inputs, sources = assignment
    approval = astro.reviewed_inputs(*inputs)["digest"]
    if value is None:
        del sources[key]
    else:
        sources[key] = value
    with pytest.raises(ValueError) as err:
        astro.run_snapshot(*inputs, approval, sources, lambda: None)
    assert "PRIVATE" not in str(err.value)


@pytest.mark.parametrize("phase", [1, 2])
@pytest.mark.parametrize("change", ["current", "lock", "postimage"])
def test_revocation_and_inventory_changes_block_both_reports(
    assignment, site, monkeypatch, phase, change
):
    inputs, sources = assignment
    digest = astro.reviewed_inputs(*inputs)["digest"]
    revoked = False

    def current():
        if revoked:
            raise ValueError("PRIVATE")

    def drift(index):
        nonlocal revoked
        if index != phase:
            return
        if change == "current":
            revoked = True
        elif change == "lock":
            site[1].write_bytes(site[1].read_bytes() + b" ")
        else:
            sources[_POST] = "changed"

    headers = _offline_builds(monkeypatch, [b"passed 2\n"] * 2, drift=drift)
    with pytest.raises(ValueError) as err:
        astro.run_snapshot(*inputs, digest, sources, current)
    assert len(headers) == phase and "PRIVATE" not in str(err.value)


@pytest.mark.parametrize("passed", [0, 1])
@pytest.mark.parametrize("last", [b"failed\n", b"passed 513\n", b"passed 1\nPRIVATE\n", None])
def test_failed_build_and_unverified_result_are_distinct(assignment, monkeypatch, passed, last):
    inputs, sources = assignment
    digest = astro.reviewed_inputs(*inputs)["digest"]
    headers = _offline_builds(monkeypatch, [b"passed 1\n"] * passed + [last])
    if last == b"failed\n":
        result = astro.run_snapshot(*inputs, digest, sources, lambda: None)
        assert result == {"status": "failed", "tests": passed}
    else:
        with pytest.raises(ValueError) as err:
            astro.run_snapshot(*inputs, digest, sources, lambda: None)
        assert "PRIVATE" not in str(err.value)
    assert len(headers) == passed + 1
