import hashlib
import json
from pathlib import Path

import pytest
from test_locked_skill_lifecycle import owner as owner
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest
from alveo.registry.lifecycle import RegistryLifecycle
from alveo.storage import supports_fixed_wal


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def author_source(tmp_path: Path):
    root = tmp_path / "author"
    root.mkdir()
    for folder in ("review/references", "licenses"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    root_identity = {"namespace": "studio", "id": "scoped-review", "version": "1.0.0"}
    skill_identity = {**root_identity, "id": "review"}
    manifest = {
        "schema_version": 1,
        "plugin_api": 1,
        "identity": root_identity,
        "summary": "Review documented local work.",
        "components": [{"kind": "skill", "ref": skill_identity}],
        "permissions": [{"capability": "artifact", "operation": "read", "scope": "project"}],
    }
    assets = {
        "power.json": json.dumps(manifest).encode(),
        "review/SKILL.md": (
            b"---\nname: review\ndescription: Check work.\n---\n[Notes](references/policy.md)\n"
        ),
        "review/references/policy.md": b"Owner review notes.\n",
        "licenses/LICENSE.power": b"Copyright local owner\n",
        "licenses/NOTICE.skill": b"Copyright independent author\n",
    }
    for name, value in assets.items():
        (root / name).write_bytes(value)
    power = {
        "kind": "power",
        "identity": root_identity,
        "path": "power.json",
        "source": "studio-local",
        "sha256": sha(assets["power.json"]),
    }
    skill = {
        "kind": "skill",
        "identity": skill_identity,
        "path": "review/SKILL.md",
        "source": "studio-local",
        "sha256": sha(assets["review/SKILL.md"]),
        "resources": [
            {"path": "references/policy.md", "sha256": sha(assets["review/references/policy.md"])}
        ],
    }
    origins = tuple(
        {
            "package": pin["identity"]["id"],
            "version": "1.0.0",
            "source": "studio-local",
            "revision_sha256": pin["sha256"],
            "license": "MIT",
        }
        for pin in (power, skill)
    )
    proposal = {
        "schema_version": 1,
        "root": power,
        "pins": [skill, power],
        "provenance": origins[0],
        "dependencies": origins[1:],
        "notices": [
            {
                "package": origins[0]["package"],
                "path": "licenses/LICENSE.power",
                "sha256": sha(assets["licenses/LICENSE.power"]),
            },
            {
                "package": origins[1]["package"],
                "path": "licenses/NOTICE.skill",
                "sha256": sha(assets["licenses/NOTICE.skill"]),
            },
        ],
    }
    (root / "request.json").write_text(json.dumps(proposal))
    return root, proposal, assets


def invoke(args, *, code=0):
    result = CliRunner().invoke(app, ["registry", "powers", *args])
    assert result.exit_code == code, result.output
    return json.loads(result.stdout) if code == 0 else result


def packaged(tmp_path: Path):
    root, proposal, assets = author_source(tmp_path)
    private = tmp_path / "packages"
    private.mkdir(mode=0o700)
    target = private / "review"
    validation = invoke(["validate", "request.json", "--root", str(root)])
    assert validation["status"] == "validated"
    base = ["package", "request.json", "--root", str(root), "--target", str(target)]
    preview = invoke(base)
    assert preview["status"] == "preview" and not target.exists()
    assert invoke(base)["digest"] == preview["digest"]
    assert invoke([*base, "--approve", "e" * 64], code=2)
    assert not target.exists()
    result = invoke([*base, "--approve", preview["digest"]])
    assert result["status"] == "packaged"
    return root, proposal, assets, target, result


def trusted(target: Path, lock_digest: str, *, signed: bool = False):
    lock, archive, trust = (
        target / name for name in ("bundle.lock.json", "bundle.tar", "trust.json")
    )
    parsed = json.loads(lock.read_text())
    authority = {
        "schema_version": 1,
        "lock_sha256": lock_digest,
        "allow_unsigned_local": not signed,
        "dependencies": parsed["dependencies"],
    }
    flags = [str(archive), "--lock", str(lock), "--trust", str(trust)]
    if signed:
        ed = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
        key = ed.Ed25519PrivateKey.generate()
        authority["signing_public_key"] = key.public_key().public_bytes_raw().hex()
        signature = target / "bundle.sig"
        signature.write_bytes(key.sign(lock.read_bytes()))
        flags.extend(["--signature", str(signature)])
    trust.write_text(json.dumps(authority))
    return flags


def test_authoring_stages_reproducible_inert_package_preserving_notices_and_pins(tmp_path):
    import tarfile

    root, _, assets, target, result = packaged(tmp_path)
    assert result["archive_sha256"] == sha((target / "bundle.tar").read_bytes())
    assert result["lock_sha256"] == sha((target / "bundle.lock.json").read_bytes())
    with tarfile.open(target / "bundle.tar", "r:") as tar:
        assert {member.name for member in tar} == {
            *assets,
            "catalog-index.json",
            "power-authoring.json",
        }
        for path, value in assets.items():
            assert tar.extractfile(path).read() == value
            assert tar.getmember(path).mode == 0o600
    base = ["package", "request.json", "--root", str(root), "--target", str(target)]
    with (target / "owner-note.md").open("x") as file:
        file.write("Keep my note.")
    invoke([*base, "--approve", result["digest"]], code=2)
    assert (target / "owner-note.md").read_text() == "Keep my note."
    plan = invoke(
        ["package", "request.json", "--root", str(root), "--target", str(target.with_name("other"))]
    )
    assert plan["archive_sha256"] == result["archive_sha256"]
    assert plan["lock_sha256"] == result["lock_sha256"] and plan["digest"] != result["digest"]


def test_validate_refuses_missing_notice_and_tampered_skill_resource(tmp_path):
    root, proposal, _ = author_source(tmp_path)
    proposal["notices"] = proposal["notices"][:1]
    (root / "request.json").write_text(json.dumps(proposal))
    assert (
        "notice" in invoke(["validate", "request.json", "--root", str(root)], code=2).output.lower()
    )
    proposal["notices"].append(
        {
            "package": "review",
            "path": "licenses/NOTICE.skill",
            "sha256": sha((root / "licenses/NOTICE.skill").read_bytes()),
        }
    )
    (root / "request.json").write_text(json.dumps(proposal))
    (root / "review/references/policy.md").write_text("Edited after reviewing pins.")
    assert (
        "digest" in invoke(["validate", "request.json", "--root", str(root)], code=2).output.lower()
    )


def test_detached_sign_inspect_and_static_test_require_exact_bundle(tmp_path):
    _, _, _, target, result = packaged(tmp_path)
    signed = trusted(target, result["lock_sha256"], signed=True)
    sign = invoke(["sign", *signed])
    assert sign["status"] == "signature-verified" and sign["trust_mode"] == "ed25519"
    inspected = invoke(["inspect", *signed])
    assert inspected["root"]["identity"]["id"] == "scoped-review"
    assert inspected["granted_permissions"] == []
    tested = invoke(["test", *signed])
    assert tested["status"] == "tested" and tested["runtime_execution"] == "not-run"
    assert tested["requested_permissions"] == [
        {"capability": "artifact", "operation": "read", "scope": "project"}
    ]
    invoke(["test", *signed, "--plugin-api", "2"], code=2)
    signature = target / "bundle.sig"
    signature.write_bytes(b"x" * 64)
    assert "signature" in invoke(["sign", *signed], code=2).output.lower()
    assert "signature" in invoke(["test", *signed], code=2).output.lower()


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
def test_register_uses_exact_owner_scoped_review_and_writes_only_inert_power_lock(tmp_path, owner):
    origin = tmp_path / "work"
    origin.mkdir()
    _, _, _, target, result = packaged(origin)
    inputs = trusted(target, result["lock_sha256"])
    root, store = owner
    args = ["register", *inputs, "--root", str(root), "--store", str(store)]
    plan = invoke(args)
    assert RegistryLifecycle(root, store).inspect()["entries"] == []
    invoke([*args, "--approve", "b" * 64], code=2)
    assert RegistryLifecycle(root, store).inspect()["entries"] == []
    other = tmp_path / "other-project"
    other.mkdir()
    setup = compile_plan(
        BootstrapManifest.model_validate(
            {
                "schema_version": 1,
                "project": {"id": "registry-fixture", "kind": "standalone", "roots": ["."]},
            }
        ),
        other,
    )
    apply_plan(setup, str(setup.to_dict()["digest"]))
    invoke(
        [
            "register",
            *inputs,
            "--root",
            str(other),
            "--store",
            str(store),
            "--approve",
            plan["digest"],
        ],
        code=2,
    )
    assert RegistryLifecycle(other, store).inspect()["entries"] == []
    archive = target / "bundle.tar"
    original = archive.read_bytes()
    archive.write_bytes(original + b"tampered")
    invoke([*args, "--approve", plan["digest"]], code=2)
    assert RegistryLifecycle(root, store).inspect()["entries"] == []
    archive.write_bytes(original)
    registered = invoke([*args, "--approve", plan["digest"]])
    assert registered["entries"][0]["root"]["kind"] == "power"
    assert invoke([*args, "--approve", plan["digest"]]) == registered
    assert json.loads(Path(registered["locks"]["skills"]).read_text())["entries"] == []


def test_authoring_refuses_recognized_credentials_without_echoing_member_text(tmp_path):
    root, proposal, _ = author_source(tmp_path)
    body = b'{"api_key":"syntheticcredentialvalue"}\n'
    path = "review/references/policy.md"
    (root / path).write_bytes(body)
    proposal["pins"][0]["resources"][0]["sha256"] = sha(body)
    (root / "request.json").write_text(json.dumps(proposal))
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    result = invoke(
        ["package", "request.json", "--root", str(root), "--target", str(private / "review")],
        code=2,
    )
    assert "credential-shaped" in result.output and "syntheticcredentialvalue" not in result.output
    assert list(private.iterdir()) == []


def test_inspection_refuses_credential_text_in_an_independently_pinned_bundle(tmp_path):
    import tarfile

    from alveo.registry.portable import _archive

    _, _, _, target, _ = packaged(tmp_path)
    archive_path, lock_path = target / "bundle.tar", target / "bundle.lock.json"
    with tarfile.open(archive_path, "r:") as source:
        files = {item.name: source.extractfile(item).read() for item in source}
    marker = b"Example matches token: syntheticcredentialvalue\n"
    path = "review/references/policy.md"
    files[path] = marker
    for metadata in ("catalog-index.json", "power-authoring.json"):
        record = json.loads(files[metadata])
        skill = next(pin for pin in record["pins"] if pin["kind"] == "skill")
        skill["resources"][0]["sha256"] = sha(marker)
        files[metadata] = json.dumps(record).encode()
    archive_path.write_bytes(_archive(files))
    lock = json.loads(lock_path.read_bytes())
    lock["archive_sha256"] = sha(archive_path.read_bytes())
    lock["files"] = [
        {"path": name, "sha256": sha(body), "size": len(body)} for name, body in files.items()
    ]
    lock_path.write_text(json.dumps(lock))
    inputs = trusted(target, sha(lock_path.read_bytes()))
    result = invoke(["inspect", *inputs], code=2)
    assert "credential-shaped" in result.output and "syntheticcredentialvalue" not in result.output


def test_plain_digests_and_opaque_binary_bytes_remain_distinct_from_screened_text(tmp_path):
    root, proposal, _ = author_source(tmp_path)
    resource = b"Expected digest: " + b"b" * 64 + b"\n"
    binary = b"\x89PNG\r\n\x1a\n\x00\xff"
    (root / "review/references/policy.md").write_bytes(resource)
    (root / "review/references/sample.bin").write_bytes(binary)
    skill = proposal["pins"][0]
    skill["resources"][0]["sha256"] = sha(resource)
    skill["resources"].append({"path": "references/sample.bin", "sha256": sha(binary)})
    (root / "request.json").write_text(json.dumps(proposal))
    result = invoke(["validate", "request.json", "--root", str(root)])
    assert result["binary_members_unchecked"] == 1
    assert result["runtime_execution"] == "not-run"
