import hashlib
import json

import pytest

from alveo.domain.roles import DefinitionRef
from alveo.registry import RegistryError
from alveo.registry.resolution import (
    CatalogSource,
    RegistryAudience,
    RevisionPin,
    resolve_local_registry,
)

AUDIENCE = RegistryAudience(tenant="studio", project="demo", user="maintainer")


def source(tmp, name, visibility, **ownership):
    folder = tmp / name
    folder.mkdir()
    return CatalogSource(id=name, namespace=name, visibility=visibility, root=folder, **ownership)


def revision(origin, name, *, kind="power", fields=None, namespace=None, version="1.0.0"):
    identity = DefinitionRef(namespace=namespace or origin.namespace, id=name, version=version)
    file = origin.root / f"{name}-{version}.json"
    record = {"schema_version": 1, "identity": identity.model_dump()}
    if kind == "power":
        record.update(plugin_api=1, summary="Scope fixture.")
    else:
        record.update(mission="Scope fixture.")
    file.write_text(json.dumps(record | (fields or {})))
    return RevisionPin(
        source=origin.id,
        kind=kind,
        identity=identity,
        path=file.name,
        sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
    )


def test_duplicate_names_never_shadow_explicit_source_and_tenants_do_not_leak(tmp_path):
    base = tmp_path.resolve()
    shared = source(base, "common", "public")
    project = source(base, "draft", "project", tenant="studio", project="demo")
    other = source(base, "private", "user", tenant="studio", user="other")
    canonical = revision(shared, "review")
    override = revision(project, "review")
    private = revision(other, "review")
    captured = resolve_local_registry(
        AUDIENCE, (other, project, shared), (canonical, override, private), root=canonical
    )
    assert captured.ordered == (canonical,)
    assert resolve_local_registry(
        AUDIENCE, (shared, project), (override, canonical), root=override
    ).ordered == (override,)
    with pytest.raises(RegistryError, match="scope"):
        resolve_local_registry(AUDIENCE, (other,), (private,), root=private)


def test_scoped_dependencies_are_digest_pinned_deterministic_and_narrowing(tmp_path):
    base = tmp_path.resolve()
    shared = source(base, "common", "public")
    project = source(base, "draft", "project", tenant="studio", project="demo")
    leaf = revision(shared, "review")
    main = revision(project, "workflow", fields={"dependencies": [leaf.identity.model_dump()]})
    first = resolve_local_registry(AUDIENCE, (shared, project), (main, leaf), root=main)
    second = resolve_local_registry(AUDIENCE, (project, shared), (leaf, main), root=main)
    assert first == second and first.ordered == (leaf, main) and len(first.digest) == 64
    (shared.root / leaf.path).write_bytes((shared.root / leaf.path).read_bytes() + b" ")
    with pytest.raises(RegistryError, match="digest"):
        resolve_local_registry(AUDIENCE, (shared, project), (main, leaf), root=main)


def test_untrusted_or_local_package_cannot_replace_trusted_dependency(tmp_path):
    base = tmp_path.resolve()
    shared = source(base, "common", "public")
    project = source(base, "draft", "project", tenant="studio", project="demo")
    impostor = revision(project, "review", namespace="common")
    dependent = revision(
        shared, "workflow", fields={"dependencies": [impostor.identity.model_dump()]}
    )
    with pytest.raises(RegistryError):
        resolve_local_registry(AUDIENCE, (shared, project), (dependent, impostor), root=dependent)
    local = revision(project, "review")
    dependent = revision(shared, "workflow", fields={"dependencies": [local.identity.model_dump()]})
    with pytest.raises(RegistryError, match="scope"):
        resolve_local_registry(AUDIENCE, (shared, project), (dependent, local), root=dependent)


def test_missing_pin_link_and_dependency_cycle_refuse_resolution(tmp_path):
    shared = source(tmp_path.resolve(), "common", "public")
    a = revision(shared, "one")
    b = revision(shared, "two", fields={"dependencies": [a.identity.model_dump()]})
    a = revision(shared, "one", fields={"dependencies": [b.identity.model_dump()]})
    for pins in ((a,), (a, b)):
        with pytest.raises(RegistryError):
            resolve_local_registry(AUDIENCE, (shared,), pins, root=a)
    path = shared.root / b.path
    elsewhere = shared.root / "original"
    path.rename(elsewhere)
    path.symlink_to(elsewhere)
    with pytest.raises(RegistryError):
        resolve_local_registry(AUDIENCE, (shared,), (a, b), root=b)


def test_scopes_cannot_alias_private_files_through_a_shared_catalog(tmp_path):
    base = tmp_path.resolve()
    shared = source(base, "common", "public")
    private = source(shared.root, "private", "user", tenant="studio", user="maintainer")
    pin = revision(shared, "review")
    with pytest.raises(RegistryError, match="overlap"):
        resolve_local_registry(AUDIENCE, (shared, private), (pin,), root=pin)


def test_same_namespace_in_two_scopes_requires_owner_selected_source(tmp_path):
    base = tmp_path.resolve()
    shared = source(base, "common", "public")
    local = source(base, "local", "project", tenant="studio", project="demo").model_copy(
        update={"namespace": "common"}
    )
    other = source(base, "team", "project", tenant="studio", project="demo")
    a, b = revision(shared, "check"), revision(local, "check")
    consumer = revision(other, "workflow", fields={"dependencies": [a.identity.model_dump()]})
    with pytest.raises(RegistryError, match="unambiguous"):
        resolve_local_registry(AUDIENCE, (shared, local, other), (a, b, consumer), root=consumer)
    chosen = resolve_local_registry(AUDIENCE, (shared, local, other), (b, consumer), root=consumer)
    assert chosen.ordered == (b, consumer)


def test_skill_resource_bytes_are_pinned_and_never_activated(tmp_path):
    from alveo.registry.resolution import ResourcePin

    origin = source(tmp_path.resolve(), "common", "public")
    ident = DefinitionRef(namespace="common", id="review", version="1.0.0")
    skill = origin.root / "review"
    (skill / "scripts").mkdir(parents=True)
    file = skill / "SKILL.md"
    file.write_text("---\nname: review\ndescription: Check.\n---\nscripts/check.py\n")
    script = skill / "scripts/check.py"
    script.write_bytes(b"raise RuntimeError('not executed')")
    rp = ResourcePin(
        path="scripts/check.py", sha256=hashlib.sha256(script.read_bytes()).hexdigest()
    )
    pin = RevisionPin(
        kind="skill",
        source=origin.id,
        identity=ident,
        path="review/SKILL.md",
        sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
        resources=(rp,),
    )
    member = revision(origin, "reader", kind="role", fields={"skills": [ident.model_dump()]})
    assert resolve_local_registry(AUDIENCE, (origin,), (member, pin), root=member).ordered == (
        pin,
        member,
    )
    with pytest.raises(RegistryError, match="reviewed pin"):
        resolve_local_registry(
            AUDIENCE, (origin,), (member, pin.model_copy(update={"resources": ()})), root=member
        )
    script.write_bytes(b"owner edit")
    with pytest.raises(RegistryError, match="digest"):
        resolve_local_registry(AUDIENCE, (origin,), (member, pin), root=member)


def test_shipped_power_resolves_as_data_with_its_existing_compiler(tmp_path):
    from importlib.resources import files

    origin = source(tmp_path.resolve(), "alveo", "public")
    name = "local-finance-reports.json"
    raw = files("alveo").joinpath("catalog", "powers", name).read_bytes()
    (origin.root / name).write_bytes(raw)
    identity = DefinitionRef.model_validate(json.loads(raw)["identity"])
    pin = RevisionPin(
        source=origin.id,
        kind="power",
        identity=identity,
        path=name,
        sha256=hashlib.sha256(raw).hexdigest(),
    )
    result = resolve_local_registry(AUDIENCE, (origin,), (pin,), root=pin)
    assert result.ordered == (pin,) and result.omitted_optional == ()
