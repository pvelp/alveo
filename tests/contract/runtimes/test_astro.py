"""Reviewed npm bytes and selected static sources only."""

import base64
import hashlib
import io
import json
import os
import platform
import tarfile

import pytest
from typer.testing import CliRunner

from alveo.cli import app
from alveo.providers.runtimes import testbox, web_tools

# A protocol double for the CLI, deliberately unrelated to the real compiler.
_FAKE = b"""
import fs from 'node:fs';
import { networkInterfaces } from 'node:os';
if (process.argv[2] !== 'build' || process.env.ASTRO_TELEMETRY_DISABLED !== '1' ||
    process.getuid() !== 65534 || Object.keys(networkInterfaces()).some(n => n !== 'lo') ||
    fs.existsSync('hook') || fs.existsSync('.env') || fs.existsSync('astro.config.mjs') ||
    JSON.parse(fs.readFileSync('package.json')).scripts) process.exit(1);
const page = fs.readFileSync('src/pages/index.astro','utf8');
if (page === 'broken') process.exit(1);
fs.mkdirSync('dist');
if (page === 'link') fs.symlinkSync('/etc/passwd','dist/index.html');
else fs.writeFileSync('dist/index.html', page);
"""


@pytest.fixture
def site(tmp_path):
    root, cache = tmp_path.resolve() / "site", tmp_path.resolve() / "cache"
    page = root / "src/pages/index.astro"
    page.parent.mkdir(parents=True)
    page.write_text("<h1>Test</h1>")
    (root / ".env").write_text("private")
    (root / "astro.config.mjs").write_text("throw Error()")
    version = "0.0.0-fixture"
    info = {"name": "astro", "version": version, "scripts": {"postinstall": "exit 1"}}
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w:gz") as archive:
        for path, data in [("package.json", json.dumps(info).encode()), ("bin/astro.mjs", _FAKE)]:
            entry = tarfile.TarInfo("package/" + path)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    raw = payload.getvalue()
    digest = hashlib.sha512(raw)
    key = digest.hexdigest()
    blob = cache / "_cacache/content-v2/sha512" / key[:2] / key[2:4] / key[4:]
    blob.parent.mkdir(parents=True)
    blob.write_bytes(raw)
    package = {
        "version": version,
        "resolved": f"https://registry.npmjs.org/astro/-/astro-{version}.tgz",
        "integrity": "sha512-" + base64.b64encode(digest.digest()).decode(),
        "hasInstallScript": True,
    }
    manifest = {"dependencies": {"astro": version}}
    (root / "package.json").write_text(json.dumps({**manifest, "scripts": {"build": "exit 1"}}))
    lock = root / "package-lock.json"
    packages = {"": manifest, "node_modules/astro": package}
    lock.write_text(json.dumps({"lockfileVersion": 3, "packages": packages}))
    args = ["team", "astro", "--root", str(root), "--npm-cache", str(cache), "--file"]
    return args + ["src/pages/index.astro"], lock, page, blob


def invoke(args, *, error=False):
    result = CliRunner().invoke(app, args)
    if error:
        assert result.exit_code == 2, result.output
        return result.output
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def test_preview_only_verifies_approved_bytes_and_reports_missing(site):
    args, _, _, blob = site
    plan = invoke(args)
    assert plan["state"] == "preview"
    assert len(plan["digest"]) == 64 and not plan["missing"]
    assert plan["packages"][0]["name"] == "astro" and "sha512" in str(plan)
    assert "Test" not in str(plan) and "exit 1" not in str(plan)
    blob.unlink()
    unavailable = invoke(args)
    assert unavailable["state"] == "unavailable" and "digest" not in unavailable
    assert unavailable["missing"] == ["node_modules/astro"]
    invoke(args + ["--approve-plan", plan["digest"]], error=True)
    assert not blob.exists()


@pytest.mark.parametrize("change", ["lock", "manifest", "source", "cache", "link", "hardlink"])
def test_stale_plan_and_cache_aliases_cannot_run(site, change):
    args, lock, page, blob = site
    approval = invoke(args)["digest"]
    if change in {"link", "hardlink"}:
        original = blob.rename(blob.with_name("copy"))
        if change == "link":
            blob.symlink_to(original)
        else:
            os.link(original, blob)
    else:
        path = {
            "lock": lock,
            "manifest": lock.parent / "package.json",
            "source": page,
            "cache": blob,
        }[change]
        path.write_bytes(path.read_bytes() + b" ")
    reason = invoke(args + ["--approve-plan", approval], error=True)
    assert "Docker" not in reason


@pytest.mark.parametrize("damage", ["path", "url", "sri", "version", "link", "graph", "root", "v2"])
def test_rejects_non_registry_ambiguous_or_incomplete_lock(site, damage):
    args, lock, _, _ = site
    value = json.loads(lock.read_bytes())
    packages = value["packages"]
    row = packages["node_modules/astro"]
    if damage == "path":
        packages["node_modules/../a"] = row
    if damage == "url":
        # Keep the canonical tarball path and isolate the userinfo rejection.
        row["resolved"] = row["resolved"].replace("://", "://fixture:example@", 1)
    if damage == "sri":
        row["integrity"] = "sha512-AAAA"
    if damage == "version":
        row["version"] = "1.2.3"
        row["resolved"] = "https://registry.npmjs.org/astro/-/astro-1.2.3.tgz"
    if damage == "link":
        row["link"] = True
    if damage == "graph":
        row["dependencies"] = {"absent": "^1.0.0"}
    if damage == "root":
        packages[""]["dependencies"] = {}
    if damage == "v2":
        value["lockfileVersion"] = 2
    lock.write_text(json.dumps(value))
    assert "secrethere" not in invoke(args, error=True)


def test_never_reads_aliases_controls_or_credentials_as_sources(site):
    args, lock, page, _ = site
    invoke(args + ["--file", "astro.config.mjs"], error=True)
    page.write_text('const secret = "sensitive"')
    assert "sensitive" not in invoke(args, error=True)
    page.unlink()
    page.symlink_to(lock)
    invoke(args, error=True)


@pytest.mark.skipif(os.getenv("ALVEO_ASTRO_DOCKER") != "1", reason="requires local pinned image")
def test_real_docker_protocol_fixture(site):
    args, lock, page, _ = site
    for markup, state in [("<h1>Test</h1>", "passed"), ("broken", "failed"), ("link", "failed")]:
        page.write_text(markup)
        result = invoke(args + ["--approve-plan", invoke(args)["digest"]])
        assert result["state"] == state
        assert not (lock.parent / "node_modules").exists()
        assert not (lock.parent / "dist").exists()


def test_installed_preview_loads_runner_and_validates_cache(site, wheel_cli, installed_command):
    args, _, _, _ = site
    plan = json.loads(installed_command(wheel_cli, *args))
    assert plan["state"] == "preview"
    assert plan["packages"][0]["version"] == "0.0.0-fixture"
    if os.getenv("ALVEO_ASTRO_DOCKER") == "1":
        result = json.loads(installed_command(wheel_cli, *args, "--approve-plan", plan["digest"]))
        assert result == {"state": "passed", "pages": 1, "digest": plan["digest"]}


def test_platform_pruning_nested_packages_and_exact_version(site):
    args, lock, _, _ = site
    value = json.loads(lock.read_bytes())
    packages = value["packages"]
    row = packages["node_modules/astro"]
    row.update(dependencies={"tiny": "1.0.0"}, optionalDependencies={"native": "1.0.0"})
    small = {
        "version": "1.0.0",
        "resolved": "https://registry.npmjs.org/tiny/-/tiny-1.0.0.tgz",
        "integrity": "sha512-" + base64.b64encode(b"b" * 64).decode(),
    }
    packages["node_modules/astro/node_modules/tiny"] = small
    packages["node_modules/native"] = {
        **small,
        "resolved": "https://registry.npmjs.org/native/-/native-1.0.0.tgz",
        "os": ["darwin"],
        "optional": True,
    }
    lock.write_text(json.dumps(value))
    assert invoke(args)["missing"] == ["node_modules/astro/node_modules/tiny"]
    row["dependencies"]["tiny"] = "2.0.0"
    lock.write_text(json.dumps(value))
    invoke(args, error=True)


@pytest.mark.parametrize("field", ["hasInstallScript", "peerDependenciesMeta"])
def test_invalid_metadata_cannot_carry_arbitrary_data(site, field):
    args, lock, _, _ = site
    value = json.loads(lock.read_bytes())
    value["packages"]["node_modules/astro"][field] = {"extra": {"private": "must not send"}}
    lock.write_text(json.dumps(value))
    invoke(args, error=True)


_LOADER = "src/content.config.ts"
_POST = "src/content/blog/post.md"
_DRAFT = "src/content/blog/draft.md"
_ASSERTIONS = {
    "route": "/blog/",
    "published": "Visible",
    "draft": "Hidden",
    "empty": "No posts",
    "absent_routes": ["/blog/draft/"],
}


@pytest.fixture
def collection(site, monkeypatch):
    args, lock, _, _ = site
    root = lock.parent
    store = root.parent / "web"
    store.mkdir(mode=0o700)
    (root / _POST).parent.mkdir(parents=True)
    (root / _POST).write_text("# Visible\nPRIVATE body")
    (root / _DRAFT).write_text("# Hidden")
    (root / _LOADER).write_text("export const collections = {}")
    (root / "src/content/blog/unselected.md").write_text("PRIVATE unselected")
    args = [*args, "--file", _LOADER, "--file", _POST, "--file", _DRAFT]

    def forbidden(*args, **kwargs):
        pytest.fail("A preview or rejected request attempted an external action")

    monkeypatch.setattr(web_tools, "_docker", forbidden)
    monkeypatch.setattr(testbox, "_container", forbidden)
    monkeypatch.setattr(web_tools, "_download", forbidden)
    monkeypatch.setattr(
        web_tools, "_cached", lambda location, selected: {p.name: b"fixture" for p in selected}
    )
    return [*args, "--collections", "--store", str(store)], root, store


def _collections(args, data=_ASSERTIONS, *, deny=False):
    body = json.dumps(data) if isinstance(data, dict) else data
    result = CliRunner().invoke(app, args, input=body)
    if deny:
        assert result.exit_code == 2, (result.output, result.exception)
        assert not result.stdout and "PRIVATE" not in result.output
        assert "No such option" not in result.output
        return
    assert result.exit_code == 0, (result.output, result.exception)
    return json.loads(result.stdout)


def _offline_builds(monkeypatch, outputs, *, drift=None):
    headers = []

    def inspect(*args, timeout):
        assert args[:2] == ("image", "inspect")
        arm = platform.machine().lower() in {"arm64", "aarch64"}
        return 0, b"linux/arm64\n" if arm else b"linux/amd64\n", b""

    def container(root, payload, current, entry, timeout):
        current()
        assert {"--network=none", "--pull=never", "--read-only"} <= set(entry)
        assert not any(arg.startswith(("--mount", "--volume", "-v")) for arg in entry)
        headers.append(json.loads(payload.split(b"\n", 1)[0]))
        if drift:
            drift(len(headers))
        current()
        return outputs[len(headers) - 1]

    monkeypatch.setattr(web_tools, "_docker", inspect)
    monkeypatch.setattr(testbox, "_container", container)
    return headers


def test_collection_review_binds_two_offline_builds_and_only_selected_inputs(
    collection, monkeypatch
):
    args, root, store = collection
    plan = _collections(args)
    assert plan["state"] == "preview" and plan["collection"] == _ASSERTIONS
    assert plan["builds"] == ["populated", "empty"]
    assert "PRIVATE" not in json.dumps(plan)
    assert _collections(args, dict(reversed(list(_ASSERTIONS.items())))) == plan
    expected = {
        key: (root / key).read_text() for key in ["src/pages/index.astro", _LOADER, _POST, _DRAFT]
    }
    assert set(plan["files"]) == set(expected)
    headers = _offline_builds(monkeypatch, [b"passed 3\n", b"passed 2\n"])
    result = _collections([*args, "--approve-plan", plan["digest"]])
    assert result == {"state": "passed", "digest": plan["digest"], "pages": 3, "empty_pages": 2}
    populated, empty = headers
    assert populated["sources"] == expected
    assert empty["sources"] == {k: v for k, v in expected.items() if not k.endswith(".md")}
    for header, variant in zip(headers, ("populated", "empty"), strict=True):
        assert set(header["parser"]) == {"parse5", "entities"}
        assert header["collection"] == {
            **_ASSERTIONS,
            "variant": variant,
            "directories": ["src/content/blog"],
        }
        assert "PRIVATE unselected" not in str(header)
    assert all((root / key).read_text() == value for key, value in expected.items())
    assert not list(store.iterdir())


def test_collection_checks_require_opt_in_and_complete_private_selection(collection, site):
    args, root, _ = collection
    sources = args[:-3]
    nested = root / "web"
    nested.mkdir(mode=0o700)
    for incomplete in (
        sources,
        [*site[0], "--store", args[-1]],
        [*sources, "--collections"],
        [*sources, "--store", args[-1]],
        [*args[:-1], str(nested)],
        [*args[:-1], str(root.parent / "missing")],
        [*args, "--file", _POST],
    ):
        _collections(incomplete, deny=True)
    for required in ("src/pages/index.astro", _LOADER, _DRAFT):
        i = args.index(required)
        _collections(args[: i - 1] + args[i + 1 :], deny=True)


@pytest.mark.parametrize(
    "name",
    [
        "src/content.config.js",
        "src/content/config.ts",
        "src/pages/content.config.ts",
        "src/astro.config.mjs",
        "src/content/blog/.hidden.md",
        "src/content/blog/password.md",
        "src/content/blog/example.mdx",
        "src/content-alt/note.md",
        "src/pages/note.md",
        "src/content/../note.md",
    ],
)
def test_collection_excludes_alternate_loaders_and_unapproved_markdown(collection, name):
    args, root, _ = collection
    file = root / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("PRIVATE")
    _collections([*args, "--file", name], deny=True)


@pytest.mark.parametrize("target", [_LOADER, _POST])
def test_collection_rejects_aliases_and_credential_text(collection, target):
    args, root, _ = collection
    path = root / target
    path.write_text('const secret = "PRIVATE"')
    _collections(args, deny=True)
    path.write_text("safe")
    peer = path.rename(root / "peer")
    path.symlink_to(peer)
    _collections(args, deny=True)
    path.unlink()
    os.link(peer, path)
    _collections(args, deny=True)


def test_collection_requires_exact_bounded_json_without_ambiguous_checks(collection):
    args, _, _ = collection
    for data in (
        "",
        b"\xffPRIVATE",
        "NaN",
        "[]",
        '{"route":"/PRIVATE/",' + json.dumps(_ASSERTIONS)[1:],
        json.dumps(_ASSERTIONS) + " " * 65536,
        "[" * 10000,
        {**_ASSERTIONS, "script": "PRIVATE"},
        {**_ASSERTIONS, "published": ""},
        {**_ASSERTIONS, "published": _ASSERTIONS["draft"]},
        {**_ASSERTIONS, "draft": True},
        {**_ASSERTIONS, "empty": "PRIVATE\nbody"},
        {**_ASSERTIONS, "route": "/blog/../draft/"},
        {**_ASSERTIONS, "route": "/%2e%2e/"},
        {**_ASSERTIONS, "route": "//outside/"},
        {**_ASSERTIONS, "route": "/blog/?query"},
        {**_ASSERTIONS, "absent_routes": ["/blog/"]},
        {**_ASSERTIONS, "absent_routes": ["/blog/draft/"] * 2},
        {**_ASSERTIONS, "absent_routes": ["/draft.html"]},
        {key: value for key, value in _ASSERTIONS.items() if key != "empty"},
    ):
        _collections(args, data, deny=True)


def test_collection_does_not_transfer_an_approval_to_other_assertions_or_store(collection):
    args, _, store = collection
    approval = ["--approve-plan", _collections(args)["digest"]]
    for change in (
        {"published": "Changed"},
        {"draft": "Changed"},
        {"empty": "Changed"},
        {"route": "/new/"},
        {"absent_routes": ["/new/"]},
    ):
        other = {**_ASSERTIONS, **change}
        assert _collections(args, other)["digest"] != approval[-1]
        _collections(args + approval, other, deny=True)
    store.rename(store.with_suffix(".before"))
    store.mkdir(mode=0o700)
    _collections(args + approval, deny=True)


@pytest.mark.parametrize("change", [_LOADER, _DRAFT, "parser", "archive"])
def test_collection_rechecks_the_reviewed_inventory(collection, site, monkeypatch, change):
    args, root, _ = collection
    approval = ["--approve-plan", _collections(args)["digest"]]
    if change == "parser":
        monkeypatch.setattr(web_tools, "_cached", lambda location, selected: {"parse5": b"fixture"})
    elif change == "archive":
        site[-1].write_bytes(b"PRIVATE")
    else:
        (root / change).write_text("PRIVATE changed")
    _collections(args + approval, deny=True)


@pytest.mark.parametrize("phase", [1, 2])
def test_collection_rechecks_original_draft_during_both_builds(collection, monkeypatch, phase):
    args, root, _ = collection
    approval = ["--approve-plan", _collections(args)["digest"]]

    def drift(index):
        if index == phase:
            (root / _DRAFT).write_text("PRIVATE changed")

    headers = _offline_builds(monkeypatch, [b"passed 3\n", b"passed 2\n"], drift=drift)
    _collections(args + approval, deny=True)
    assert len(headers) == phase


@pytest.mark.parametrize(
    "outputs,variant",
    [([b"failed\n"], "populated"), ([b"passed 3\n", b"failed\n"], "empty")],
)
def test_collection_reports_the_failed_build_without_partial_success(
    collection, monkeypatch, outputs, variant
):
    args, _, _ = collection
    digest = _collections(args)["digest"]
    _offline_builds(monkeypatch, outputs)
    result = _collections([*args, "--approve-plan", digest])
    assert result == {"state": "failed", "digest": digest, "variant": variant}


@pytest.mark.parametrize("report", [b"passed 0\n", b"passed 513\n", b"passed 1\nPRIVATE\n"])
def test_collection_never_accepts_invalid_second_report(collection, monkeypatch, report):
    args, _, _ = collection
    digest = _collections(args)["digest"]
    _offline_builds(monkeypatch, [b"passed 2\n", report])
    _collections([*args, "--approve-plan", digest], deny=True)
