import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.domain.roles import DefinitionRef
from alveo.registry.lifecycle import BundleInputs, RegistryLifecycle, RegistryLifecycleError
from alveo.storage import LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def owner(tmp_path: Path):
    root = tmp_path.resolve() / "project"
    store = tmp_path.resolve() / "private"
    root.mkdir()
    store.mkdir(mode=0o700)
    config = BootstrapManifest.model_validate(
        {
            "schema_version": 1,
            "project": {"id": "registry-fixture", "kind": "standalone", "roots": ["."]},
        }
    )
    setup = compile_plan(config, root)
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    return root, store


def bundle(
    tmp_path: Path,
    version: str,
    *,
    signed: bool = False,
    variant: str = "Example",
    missing=False,
    power: bool = False,
    dependency_version: str | None = None,
    resource: bytes | None = None,
    dependency_license: str | None = None,
    source_name: str = "studio",
):
    origin = tmp_path.resolve() / (version + "-" + variant)
    origin.mkdir()
    identity = {"namespace": "studio", "id": "review", "version": dependency_version or version}
    path = "review/SKILL.md"
    skill = f"---\nname: review\ndescription: Check work.\n---\n{variant}\n".encode()
    if resource is not None:
        skill += b"\n[Policy notes](references/policy.md)\n"
    pin = {
        "kind": "skill",
        "identity": identity,
        "path": path,
        "sha256": sha(skill),
        "source": source_name,
    }
    files = {"LICENSE": b"Reviewed file notice\n"}
    if resource is not None:
        resource_path = "references/policy.md"
        pin["resources"] = [{"path": resource_path, "sha256": sha(resource)}]
        files["review/" + resource_path] = resource
    if not missing:
        files[path] = skill
    primary = pin
    pins = [pin]
    dependencies = []
    if power:
        if dependency_license is not None:
            dependencies.append(
                {
                    "package": identity["id"],
                    "version": identity["version"],
                    "source": source_name,
                    "revision_sha256": sha(skill),
                    "license": dependency_license,
                }
            )
        identity = {**identity, "id": "review-power", "version": version}
        content = json.dumps(
            {
                "schema_version": 1,
                "plugin_api": 1,
                "identity": identity,
                "summary": "Review documented local work.",
                "components": [{"kind": "skill", "ref": pin["identity"]}],
            }
        ).encode()
        files["power.json"] = content
        primary = {
            "kind": "power",
            "identity": identity,
            "path": "power.json",
            "sha256": sha(content),
            "source": source_name,
        }
        pins.append(primary)
    files["catalog-index.json"] = json.dumps(
        {"schema_version": 1, "root": primary, "pins": pins}
    ).encode()
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, data in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            member.mode = 0o777
            tar.addfile(member, io.BytesIO(data))
    provenance = {
        "package": identity["id"],
        "version": version,
        "source": source_name,
        "revision_sha256": primary["sha256"],
        "license": "MIT",
    }
    lock = json.dumps(
        {
            "schema_version": 1,
            "archive_sha256": sha(output.getvalue()),
            "provenance": provenance,
            "dependencies": dependencies,
            "files": [
                {"path": name, "size": len(bytes_), "sha256": sha(bytes_)}
                for name, bytes_ in files.items()
            ],
        }
    ).encode()
    trust = {
        "schema_version": 1,
        "lock_sha256": sha(lock),
        "allow_unsigned_local": not signed,
        "dependencies": dependencies,
    }
    signature = None
    if signed:
        ed25519 = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
        signer = ed25519.Ed25519PrivateKey.generate()
        trust["signing_public_key"] = signer.public_key().public_bytes_raw().hex()
        signature = origin / "bundle.sig"
        signature.write_bytes(signer.sign(lock))
    archive_path, lock_path, trust_path = (
        origin / name for name in ("bundle.tar", "bundle.lock.json", "trust.json")
    )
    archive_path.write_bytes(output.getvalue())
    lock_path.write_bytes(lock)
    trust_path.write_text(json.dumps(trust))
    return BundleInputs(
        archive_path, lock_path, trust_path, signature
    ), DefinitionRef.model_validate(identity)


def test_install_update_remove_and_rollback_preserve_exact_scoped_lock_history(tmp_path, owner):
    first, ref = bundle(tmp_path, "1.0.0")
    second, newer = bundle(tmp_path, "2.0.0")
    registry = RegistryLifecycle(*owner)
    plan = registry.plan_install(first)
    assert plan.digest == registry.plan_install(first).digest
    assert registry.inspect()["entries"] == []
    assert not list(owner[1].glob("registry-content-*"))
    initial = registry.apply(plan, plan.digest, inputs=first)
    reopened = RegistryLifecycle(*owner)
    assert reopened.apply(plan, plan.digest, inputs=first) == initial
    skill_lock = Path(initial["locks"]["skills"])
    power_lock = Path(initial["locks"]["powers"])
    skill_bytes = skill_lock.read_bytes()
    assert skill_lock.name == "skills.lock" and power_lock.name == "powers.lock"
    assert json.loads(skill_bytes)["entries"][0]["root"]["identity"] == ref.model_dump(mode="json")
    assert json.loads(power_lock.read_bytes())["entries"] == []
    replace = reopened.plan_install(second)
    assert replace.operation == "update"
    revised = reopened.apply(replace, replace.digest, inputs=second)
    assert revised["entries"][0]["root"]["identity"] == newer.model_dump(mode="json")
    assert skill_lock.read_bytes() == skill_bytes
    remove = reopened.plan_remove("skill", newer)
    assert reopened.apply(remove, remove.digest)["entries"] == []
    rollback = reopened.plan_rollback(initial["revision"])
    restored = reopened.apply(rollback, rollback.digest)
    assert restored["entries"] == initial["entries"]
    assert restored["revision"] != initial["revision"]
    assert Path(restored["locks"]["skills"]).read_bytes() == skill_bytes


def test_missing_pin_signature_and_same_version_drift_fail_before_lock_change(tmp_path, owner):
    signed, _ = bundle(tmp_path, "1.0.0", signed=True)
    registry = RegistryLifecycle(*owner)
    good = registry.plan_install(signed)
    assert signed.signature is not None
    signature = signed.signature.read_bytes()
    signed.signature.write_bytes(b"not a matching signature")
    with pytest.raises(ValueError, match="signature"):
        registry.apply(good, good.digest, inputs=signed)
    assert registry.inspect()["entries"] == []
    signed.signature.write_bytes(signature)
    registry.apply(good, good.digest, inputs=signed)
    changed, _ = bundle(tmp_path, "1.0.0", variant="Altered")
    with pytest.raises(RegistryLifecycleError, match="immutable"):
        registry.plan_install(changed)
    missing, _ = bundle(tmp_path, "2.0.0", missing=True)
    with pytest.raises((ValueError, OSError), match="pin|read|exist"):
        registry.plan_install(missing)


def test_interrupted_activation_reuses_verified_staging_and_keeps_stale_plans_closed(
    tmp_path, owner, monkeypatch
):
    registry = RegistryLifecycle(*owner)
    first, _ = bundle(tmp_path, "1.0.0")
    second, _ = bundle(tmp_path, "2.0.0")
    plan = registry.plan_install(first)
    stale = registry.plan_install(second)
    append = LocalEventStore.append

    def interrupt(*args, **kwargs):
        raise OSError("simulated stop before lock activation")

    monkeypatch.setattr(LocalEventStore, "append", interrupt)
    with pytest.raises(OSError, match="simulated stop"):
        registry.apply(plan, plan.digest, inputs=first)
    assert RegistryLifecycle(*owner).inspect()["entries"] == []
    monkeypatch.setattr(LocalEventStore, "append", append)
    recovered = RegistryLifecycle(*owner)
    assert len(recovered.apply(plan, plan.digest, inputs=first)["entries"]) == 1
    with pytest.raises(RegistryLifecycleError, match="revision|preimage"):
        recovered.apply(stale, stale.digest, inputs=second)


def test_revoked_content_cannot_be_restored_or_laundered_as_a_new_install(tmp_path, owner):
    registry = RegistryLifecycle(*owner)
    first, _ = bundle(tmp_path, "1.0.0")
    plan = registry.plan_install(first)
    initial = registry.apply(plan, plan.digest, inputs=first)
    revision = initial["entries"][0]["bundle"]["archive_sha256"]
    revoke = registry.plan_revoke(revision)
    assert registry.apply(revoke, revoke.digest)["entries"] == []
    with pytest.raises(RegistryLifecycleError, match="revoked"):
        registry.plan_install(first)
    with pytest.raises(RegistryLifecycleError, match="revoked"):
        registry.plan_rollback(initial["revision"])


def test_cli_power_install_commits_both_lock_projections_as_one_generation(tmp_path, owner):
    from alveo.cli import app

    root, store = owner
    source, identity = bundle(tmp_path, "1.0.0", power=True)
    runner = CliRunner()
    scope = ["--root", str(root), "--store", str(store)]
    args = [
        "registry",
        "locks",
        "install",
        str(source.archive),
        "--lock",
        str(source.lock),
        "--trust",
        str(source.trust),
        *scope,
    ]
    preview = runner.invoke(app, args)
    assert preview.exit_code == 0, preview.output
    commit = [*args, "--approve", json.loads(preview.stdout)["digest"]]
    result = runner.invoke(app, commit)
    assert result.exit_code == 0, result.output
    receipt = json.loads(result.stdout)
    skills, powers = (
        json.loads(Path(receipt["locks"][kind]).read_bytes()) for kind in ("skills", "powers")
    )
    assert skills["entries"] == [] and skills["required_pins"][0]["identity"]["id"] == "review"
    assert powers["entries"][0]["root"]["identity"] == identity.model_dump(mode="json")
    assert Path(receipt["locks"]["skills"]).parent == Path(receipt["locks"]["powers"]).parent
    assert json.loads(runner.invoke(app, commit).stdout) == receipt
    assert (
        json.loads(runner.invoke(app, ["registry", "locks", "inspect", *scope]).stdout) == receipt
    )


def test_identical_project_ids_do_not_share_active_lock_authority(tmp_path, owner):
    root, store = owner
    other = tmp_path.resolve() / "other-project"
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
    assert apply_plan(setup, str(setup.to_dict()["digest"]))
    first, _ = bundle(tmp_path, "1.0.0")
    registry = RegistryLifecycle(root, store)
    plan = registry.plan_install(first)
    registry.apply(plan, plan.digest, inputs=first)
    separate = RegistryLifecycle(other, store)
    assert separate.inspect()["entries"] == []
    with pytest.raises(RegistryLifecycleError, match="Approval"):
        separate.apply(plan, plan.digest, inputs=first)


def test_inspection_detects_damage_to_retained_package_without_repairing_it(tmp_path, owner):
    registry = RegistryLifecycle(*owner)
    first, _ = bundle(tmp_path, "1.0.0")
    plan = registry.plan_install(first)
    receipt = registry.apply(plan, plan.digest, inputs=first)
    (package,) = owner[1].glob("registry-content-*")
    script = package / "review/SKILL.md"
    before = script.read_bytes()
    assert script.stat().st_mode & 0o777 == 0o600
    edited = before.replace(b"Example", b"Another")
    script.write_bytes(edited)
    with pytest.raises(RegistryLifecycleError, match="immutable file pins"):
        registry.inspect()
    assert script.read_bytes() == edited
    assert Path(receipt["locks"]["skills"]).is_file()


@pytest.mark.parametrize("changed", ["body", "resource", "provenance", "source"])
def test_inactive_transitive_revision_cannot_be_substituted_by_a_new_power_version(
    tmp_path, owner, changed
):
    common = {
        "power": True,
        "dependency_version": "1.0.0",
        "resource": b"original",
        "dependency_license": "MIT",
    }
    original, identity = bundle(tmp_path, "1.0.0", **common)
    registry = RegistryLifecycle(*owner)
    install = registry.plan_install(original)
    registry.apply(install, install.digest, inputs=original)
    remove = registry.plan_remove("power", identity)
    empty = registry.apply(remove, remove.digest)
    mutation = {
        "body": {"variant": "Edited Skill"},
        "resource": {"resource": b"rewritten"},
        "provenance": {"dependency_license": "Apache-2.0"},
        "source": {"source_name": "other-approved-source"},
    }[changed]
    replacement, _ = bundle(tmp_path, "2.0.0", **(common | mutation))
    with pytest.raises(RegistryLifecycleError, match="immutable.*revision"):
        RegistryLifecycle(*owner).plan_install(replacement)
    assert registry.inspect() == empty
    legitimate, _ = bundle(tmp_path, "2.1.0", **common)
    next_plan = registry.plan_install(legitimate)
    assert registry.apply(next_plan, next_plan.digest, inputs=legitimate)["entries"]


def test_revoking_a_companion_resource_blocks_active_and_future_power_closures(tmp_path, owner):
    data = b"reviewed companion resource"
    original, _ = bundle(tmp_path, "1.0.0", power=True, resource=data)
    other, _ = bundle(tmp_path, "2.0.0", power=True, resource=data)
    registry = RegistryLifecycle(*owner)
    install = registry.plan_install(original)
    committed = registry.apply(install, install.digest, inputs=original)
    revoke = registry.plan_revoke(sha(data))
    assert registry.apply(revoke, revoke.digest)["entries"] == []
    with pytest.raises(RegistryLifecycleError, match="revoked"):
        registry.plan_rollback(committed["revision"])
    with pytest.raises(RegistryLifecycleError, match="revoked"):
        registry.plan_install(other)


def test_generation_reference_binds_active_revision_and_both_verified_lock_documents(
    tmp_path, owner
):
    registry = RegistryLifecycle(*owner)
    assert registry.generation_reference() is None
    source, _ = bundle(tmp_path, "1.0.0", power=True)
    plan = registry.plan_install(source)
    result = registry.apply(plan, plan.digest, inputs=source)
    reference = RegistryLifecycle(*owner).generation_reference()
    assert reference is not None
    assert reference.revision == result["revision"]
    assert reference.scope_id == plan.scope_id
    assert reference.state_sha256 == result["state_sha256"]
    assert reference.skills_sha256 == sha(Path(result["locks"]["skills"]).read_bytes())
    assert reference.powers_sha256 == sha(Path(result["locks"]["powers"]).read_bytes())
    Path(result["locks"]["skills"]).write_text("{}\n")
    with pytest.raises(RegistryLifecycleError, match="lock generation"):
        registry.generation_reference()
