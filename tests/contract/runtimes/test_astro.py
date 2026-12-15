"""Reviewed npm bytes and selected static sources only."""

import base64
import hashlib
import io
import json
import os
import tarfile

import pytest
from typer.testing import CliRunner

from alveo.cli import app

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
