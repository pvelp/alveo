import hashlib
import json
from pathlib import Path

import pytest
from test_locked_skill_lifecycle import bundle

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.registry.lifecycle import BundleInputs


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data))
    path.chmod(0o600)
    return digest(path.read_bytes())


def endpoint(tmp_path, name):
    from alveo.registry.portable import PortableRegistry

    root = tmp_path / name
    store = tmp_path / (name + "-private")
    root.mkdir()
    store.mkdir(mode=0o700)
    config = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": name, "kind": "standalone", "roots": ["."]}}
    )
    plan = compile_plan(config, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    return PortableRegistry(root, store)


def test_scoped_scrubbed_round_trip_and_no_overwrite(tmp_path):
    ed = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    source = endpoint(tmp_path, "first-project")
    target = endpoint(tmp_path, "other-project")
    inputs, _ = bundle(tmp_path, "1.0.0", variant="Review", power=True, dependency_license="MIT")
    # Bytes outside the selected closed definition graph never travel.
    export = {
        "schema_version": 1,
        "operation": "export",
        "source": source.binding,
        "target": target.binding,
        "source_lock_sha256": digest(inputs.lock.read_bytes()),
        "trust_sha256": digest(inputs.trust.read_bytes()),
        "share_definitions": True,
        "notice_sha256": digest(b"Reviewed file notice\n"),
    }
    pin = write(source.store / "portable-export-authority.json", export)
    preview = source.export(inputs, pin)
    assert preview["status"] == "preview"
    exported = source.export(inputs, pin, approve=preview["digest"])
    directory = Path(exported["directory"])
    assert {p.name for p in directory.iterdir()} == {"portable.tar", "portable.lock.json"}
    raw = (directory / "portable.tar").read_bytes()
    assert b"Reviewed file notice" in raw and str(tmp_path).encode() not in raw
    with pytest.raises(ValueError):
        source.export(inputs, pin, approve=preview["digest"])
    key = ed.Ed25519PrivateKey.generate()
    sig = tmp_path / "origin.sig"
    lock = directory / "portable.lock.json"
    sig.write_bytes(key.sign(lock.read_bytes()))
    trust = target.store / "portable-intake.json"
    trust_pin = write(
        trust,
        {
            "schema_version": 1,
            "lock_sha256": digest(lock.read_bytes()),
            "signing_public_key": key.public_key().public_bytes_raw().hex(),
            "dependencies": json.loads(lock.read_bytes())["dependencies"],
        },
    )
    transfer = BundleInputs(directory / "portable.tar", lock, trust, sig)
    grant = {
        **export,
        "operation": "import",
        "trust_sha256": trust_pin,
        "export_lock_sha256": digest(lock.read_bytes()),
    }
    target_pin = write(target.store / "portable-import-authority.json", grant)
    with pytest.raises(ValueError):
        target.import_bundle(
            BundleInputs(transfer.archive, transfer.lock, transfer.trust), target_pin
        )
    sig.write_bytes(ed.Ed25519PrivateKey.generate().sign(lock.read_bytes()))
    with pytest.raises(ValueError):
        target.import_bundle(transfer, target_pin)
    sig.write_bytes(key.sign(lock.read_bytes()))
    plan = target.import_bundle(transfer, target_pin)
    from typer.testing import CliRunner

    from alveo.cli import app

    approved = CliRunner().invoke(
        app,
        [
            "registry",
            "portable",
            "import",
            str(transfer.archive),
            "--lock",
            str(lock),
            "--trust",
            str(trust),
            "--signature",
            str(sig),
            "--root",
            str(target.root),
            "--store",
            str(target.store),
            "--grant-sha256",
            target_pin,
            "--approve",
            plan["digest"],
        ],
    )
    assert approved.exit_code == 0, approved.output
    staged = Path(json.loads(approved.stdout)["directory"])
    assert (staged / "catalog-index.json").exists()
    assert not (target.store / "events.sqlite3").exists()
    with pytest.raises(ValueError):
        target.import_bundle(transfer, target_pin, approve=plan["digest"])
    foreign = endpoint(tmp_path, "wrong-project")
    write(foreign.store / "portable-import-authority.json", grant)
    with pytest.raises(ValueError):
        foreign.import_bundle(transfer, target_pin)


def team_bundle(path, *, mission="Review the expected result.", hidden=True):
    import io
    import tarfile

    def identity(name):
        return {"namespace": "studio", "id": name, "version": "1.0.0"}

    role = {"schema_version": 1, "identity": identity("reviewer"), "mission": mission}
    team = {
        "schema_version": 1,
        "identity": identity("review-team"),
        "mission": "Review work.",
        "members": [{"id": "worker", "role": identity("reviewer"), "duty": "worker"}],
        "mode": "solo",
        "default_workflow": "review",
        "review_policy": "human",
        "max_parallel_agents": 1,
        "max_total_agents": 1,
    }
    files = {}
    provenance = []
    pins = []
    for kind, body in (("role", role), ("team", team)):
        name = f"{kind}.json"
        raw = json.dumps(body).encode()
        files[name] = raw
        pins.append(
            {
                "path": name,
                "kind": kind,
                "identity": body["identity"],
                "sha256": digest(raw),
                "source": "studio",
            }
        )
        provenance.append(
            {
                "package": body["identity"]["id"],
                "version": "1.0.0",
                "source": "studio",
                "license": "CC0-1.0",
                "revision_sha256": digest(raw),
            }
        )
    files["catalog-index.json"] = json.dumps(
        {"schema_version": 1, "root": pins[1], "pins": pins}
    ).encode()
    if hidden:
        files["audit.json"] = b"private-episode-marker"
        files["credentials.txt"] = b"private-credential-marker"
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, raw in files.items():
            item = tarfile.TarInfo(name)
            item.size = len(raw)
            tar.addfile(item, io.BytesIO(raw))
    path.mkdir()
    inputs = BundleInputs(path / "incoming.tar", path / "lock.json", path / "trust.json")
    inputs.archive.write_bytes(archive.getvalue())
    pin = write(
        inputs.lock,
        {
            "schema_version": 1,
            "archive_sha256": digest(archive.getvalue()),
            "provenance": provenance[1],
            "dependencies": provenance[:1],
            "files": [
                {"path": name, "size": len(raw), "sha256": digest(raw)}
                for name, raw in files.items()
            ],
        },
    )
    write(
        inputs.trust,
        {
            "schema_version": 1,
            "lock_sha256": pin,
            "allow_unsigned_local": True,
            "dependencies": provenance[:1],
        },
    )
    return inputs


def grant_to(source, target, inputs, **kwargs):
    return write(
        source.store / "portable-export-authority.json",
        {
            "schema_version": 1,
            "operation": "export",
            "source": source.binding,
            "target": target.binding,
            "source_lock_sha256": digest(inputs.lock.read_bytes()),
            "trust_sha256": digest(inputs.trust.read_bytes()),
            "share_definitions": True,
            **kwargs,
        },
    )


def test_typed_team_role_portability_excludes_private_history_and_credentials(tmp_path):
    import io
    import tarfile

    source = endpoint(tmp_path, "first-project")
    target = endpoint(tmp_path, "other-project")
    inputs = team_bundle(tmp_path / "sources")
    pin = grant_to(source, target, inputs)
    preview = source.export(inputs, pin)
    archive = (
        Path(source.export(inputs, pin, approve=preview["digest"])["directory"]) / "portable.tar"
    )
    raw = archive.read_bytes()
    assert b"private-episode-marker" not in raw and b"private-credential-marker" not in raw
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        assert set(tar.getnames()) == {
            "portable-manifest.json",
            "catalog-index.json",
            "definitions/team/review-team/definition.json",
            "definitions/role/reviewer/definition.json",
        }
    assert not (source.store / "events.sqlite3").exists()


@pytest.mark.parametrize(
    "mission",
    [
        "api_key=synthetic-secret-marker",
        "Inspect first-project results.",
        "Contact person@example.invalid.",
        "Read /private/scope/history.",
    ],
)
def test_sensitive_definition_blocks_export_without_leaking_input(tmp_path, mission):
    source = endpoint(tmp_path, "first-project")
    target = endpoint(tmp_path, "another-project")
    inputs = team_bundle(tmp_path / "sources", mission=mission)
    pin = grant_to(source, target, inputs)
    with pytest.raises(ValueError) as err:
        source.export(inputs, pin)
    assert mission not in str(err.value)
    assert not list(source.store.glob("registry-export-*"))


def test_known_immutable_registry_revision_cannot_be_substituted(tmp_path):
    from alveo.storage import supports_fixed_wal

    if not supports_fixed_wal():
        pytest.skip("Requires fixed SQLite WAL")
    source = endpoint(tmp_path, "first-project")
    target = endpoint(tmp_path, "other-project")
    original, _ = bundle(tmp_path, "1.0.0", variant="Review")
    plan = source.registry.plan_install(original)
    source.registry.apply(plan, plan.digest, inputs=original)
    modified, _ = bundle(tmp_path, "1.0.0", variant="Verify")
    pin = grant_to(source, target, modified, notice_sha256=digest(b"Reviewed file notice\n"))
    with pytest.raises(ValueError, match="immutable"):
        source.export(modified, pin)
    revoke = source.registry.plan_revoke(plan.locks.entries[0].root.sha256)
    source.registry.apply(revoke, revoke.digest)
    original_pin = grant_to(
        source, target, original, notice_sha256=digest(b"Reviewed file notice\n")
    )
    with pytest.raises(ValueError, match="revoked"):
        source.export(original, original_pin)


def test_withdrawn_grant_during_staging_cannot_publish(tmp_path, monkeypatch):
    from alveo.registry import portable

    source = endpoint(tmp_path, "first-project")
    target = endpoint(tmp_path, "other-project")
    inputs = team_bundle(tmp_path / "sources")
    pin = grant_to(source, target, inputs)
    preview = source.export(inputs, pin)
    publish = portable._publish

    def changed(*args):
        publish(*args)
        write(source.store / "portable-export-authority.json", {})

    monkeypatch.setattr(portable, "_publish", changed)
    with pytest.raises(ValueError):
        source.export(inputs, pin, approve=preview["digest"])
    assert not Path(preview["directory"]).exists()


def test_cli_context_and_exact_opt_in_for_export(tmp_path):
    from typer.testing import CliRunner

    from alveo.cli import app

    source = endpoint(tmp_path, "first-project")
    target = endpoint(tmp_path, "other-project")
    inputs = team_bundle(tmp_path / "sources")
    runner = CliRunner()
    common = ["--store", str(source.store), "--root", str(source.root)]
    result = runner.invoke(app, ["registry", "portable", "context", *common])
    assert result.exit_code == 0 and json.loads(result.stdout)["binding"] == source.binding
    pin = grant_to(source, target, inputs)
    args = [
        "registry",
        "portable",
        "export",
        str(inputs.archive),
        "--lock",
        str(inputs.lock),
        "--trust",
        str(inputs.trust),
        "--grant-sha256",
        pin,
        *common,
    ]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    preview = json.loads(result.stdout)
    assert not Path(preview["directory"]).exists()
    blocked = runner.invoke(app, [*args, "--approve", "0" * 64])
    assert blocked.exit_code == 2
    approved = runner.invoke(app, [*args, "--approve", preview["digest"]])
    assert approved.exit_code == 0, approved.output


def test_explicit_opt_in_is_an_exact_boolean(tmp_path):
    source = endpoint(tmp_path, "first-project")
    target = endpoint(tmp_path, "other-project")
    inputs = team_bundle(tmp_path / "sources")
    for value in (False, 1):
        pin = grant_to(source, target, inputs, share_definitions=value)
        with pytest.raises(ValueError):
            source.export(inputs, pin)


def test_exact_local_input_archive_trust_and_lock_revocations_block_export(tmp_path):
    from alveo.storage import supports_fixed_wal

    if not supports_fixed_wal():
        pytest.skip("Requires fixed SQLite WAL")
    target = endpoint(tmp_path, "receiving-project")
    inputs = team_bundle(tmp_path / "sources")
    for label, file in (
        ("raw-lock", inputs.lock),
        ("raw-archive", inputs.archive),
        ("intake-trust", inputs.trust),
    ):
        source = endpoint(tmp_path, label)
        pin = grant_to(source, target, inputs)
        preview = source.export(inputs, pin)
        revoke = source.registry.plan_revoke(digest(file.read_bytes()))
        source.registry.apply(revoke, revoke.digest)
        with pytest.raises(ValueError, match="revoked"):
            source.export(inputs, pin, approve=preview["digest"])
        assert not Path(preview["directory"]).exists()
