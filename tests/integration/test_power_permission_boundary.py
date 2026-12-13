"""Install authority never crosses into a scoped local Power read."""

import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from test_locked_skill_lifecycle import owner as owner
from test_power_authoring import author_source, invoke, trusted

from alveo.config.models import CredentialRef
from alveo.domain.roles import DefinitionRef
from alveo.registry.lifecycle import BundleInputs, RegistryLifecycle
from alveo.security.authority import (
    AuthorityAssignment,
    AuthorityRole,
    AuthorityRoster,
    IdentityKind,
)
from alveo.security.policy import Disposition, PolicyContext, PolicyRule, Principal
from alveo.storage import supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
READ = {"capability": "mcp", "operation": "read", "scope": "component"}
COMPONENT = DefinitionRef(namespace="studio", id="status", version="1.0.0")
DECLARATION = b'{"operation":"read"}'


def package(base, version="1.0.0", *, operation="read", required=False):
    base.mkdir()
    root, proposal, assets = author_source(base)
    power = json.loads(assets["power.json"])
    power["identity"]["version"] = version
    power["permissions"] = []
    power["components"].append(
        {
            "kind": "mcp",
            "ref": COMPONENT.model_dump(),
            "required": required,
            "permissions": [{**READ, "operation": operation}],
        }
    )
    content = json.dumps(power).encode()
    (root / "power.json").write_bytes(content)
    pin = proposal["root"]
    pin.update(identity=power["identity"], sha256=hashlib.sha256(content).hexdigest())
    proposal["provenance"].update(version=version, revision_sha256=pin["sha256"])
    (root / "status.json").write_bytes(DECLARATION)
    digest = hashlib.sha256(DECLARATION).hexdigest()
    proposal["pins"].append(
        {
            **pin,
            "kind": "mcp",
            "identity": COMPONENT.model_dump(),
            "path": "status.json",
            "sha256": digest,
        }
    )
    proposal["dependencies"] = [
        *proposal["dependencies"],
        {
            **proposal["provenance"],
            "package": "status",
            "version": "1.0.0",
            "revision_sha256": digest,
        },
    ]
    proposal["notices"].append({**proposal["notices"][0], "package": "status"})
    (root / "request.json").write_text(json.dumps(proposal))
    target = base / "bundle"
    base.chmod(0o700)
    args = ["package", "request.json", "--root", str(root), "--target", str(target)]
    result = invoke([*args, "--approve", invoke(args)["digest"]])
    trusted(target, result["lock_sha256"])
    return BundleInputs(target / "bundle.tar", target / "bundle.lock.json", target / "trust.json")


def install(registry, inputs):
    plan = registry.plan_install(inputs)
    registry.apply(plan, plan.digest, inputs=inputs)
    return plan


def test_install_and_update_show_requests_without_authorizing_them(owner, tmp_path):
    registry = RegistryLifecycle(*owner)
    inputs = package(tmp_path / "source")
    preview = registry.preview(registry.plan_install(inputs))
    assert preview["permission_delta"] == {"before": [], "after": [READ]}
    assert preview["granted_permissions"] == []
    install(registry, inputs)
    changed = package(tmp_path / "update", "2.0.0", operation="write")
    update = registry.preview(registry.plan_install(changed))
    assert update["permission_delta"] == {
        "before": [READ],
        "after": [{**READ, "operation": "write"}],
    }
    assert update["granted_permissions"] == []


@pytest.fixture
def installed(owner, tmp_path):
    registry = RegistryLifecycle(*owner)
    plan = install(registry, package(tmp_path / "source"))
    return registry, plan.locks.entries[0].root.identity


def prepare(installed, *, operation=None):
    from alveo.security.activation import PowerBroker, PowerEndpoint, PowerGrant

    registry, power = installed
    actor = Principal(tenant_id="local", project_id="registry-fixture", actor_id="worker")
    endpoint = PowerEndpoint(
        component=COMPONENT,
        sha256=hashlib.sha256(DECLARATION).hexdigest(),
        server="approved",
        credential=CredentialRef(store="native", id="local-read"),
    )
    grants = []
    calls = []

    def read(server, credential, target):
        calls.append((server, credential, target))
        if operation:
            return operation(grants)
        return b'{"target":"ticket","status":"open"}'

    broker = PowerBroker(
        registry,
        registry.generation_reference(),
        power,
        actor,
        lambda: grants[0] if grants else None,
        endpoint,
        read,
    )
    scope = broker.scope("ticket")
    rule = PolicyRule("read", scope, Disposition.ALLOW, ())
    policy = PolicyContext(
        revision="policy",
        platform=(rule,),
        user_org=(rule,),
        project=(rule,),
        role=(rule,),
        skills_powers=(rule,),
        task=(rule,),
    )
    roster = AuthorityRoster(
        tenant_id="local",
        project_id="registry-fixture",
        assignments=(AuthorityAssignment(actor, AuthorityRole.EXECUTOR, IdentityKind.SERVICE),),
    )
    grant = PowerGrant(roster, policy, datetime.now(UTC) + timedelta(minutes=1))
    return broker, grants, grant, calls


def test_only_current_grant_allows_a_specific_read(installed):
    broker, grants, grant, calls = prepare(installed)
    assert broker.preview("ticket") == {
        "requested_permissions": [READ],
        "missing_permissions": [READ],
    }
    with pytest.raises(PermissionError):
        broker.read_mcp(b'{"target":"ticket"}')
    assert not calls
    grants.append(grant)
    assert broker.preview("ticket")["missing_permissions"] == []
    assert broker.read_mcp(b'{"target":"ticket"}') == {"target": "ticket", "status": "open"}
    assert calls == [("approved", CredentialRef(store="native", id="local-read"), "ticket")]
    grants.clear()
    with pytest.raises(PermissionError):
        broker.read_mcp(b'{"target":"ticket"}')
    assert len(calls) == 1


@pytest.mark.parametrize(
    "change", ["expiry", "policy", "gated", "other", "server", "credential", "hash"]
)
def test_scoped_gates_deny_before_call(installed, change):
    broker, grants, grant, calls = prepare(installed)
    if change == "expiry":
        grant = replace(grant, expires_at=datetime.now(UTC))
    elif change in ("policy", "gated"):
        rule = replace(
            grant.policy.platform[0],
            disposition=Disposition.DENY if change == "policy" else Disposition.NEEDS_APPROVAL,
        )
        grant = replace(grant, policy=replace(grant.policy, platform=(rule,)))
    elif change != "other":
        updates = {
            "server": "other",
            "credential": CredentialRef(store="vault", id="changed"),
            "hash": "1" * 64,
        }
        broker = replace(
            broker,
            endpoint=broker.endpoint.model_copy(
                update={"sha256" if change == "hash" else change: updates[change]}
            ),
        )
    grants.append(grant)
    with pytest.raises(PermissionError):
        broker.read_mcp(b'{"target":"other"}' if change == "other" else b'{"target":"ticket"}')
    assert not calls


@pytest.mark.parametrize(
    "bad",
    [
        b'{"target":"ticket","operation":"write"}',
        b'{"target":"../file"}',
        b'{"target":"ticket","target":"ticket"}',
        b'{"target":"ticket","token":"PRIVATE"}',
        b'{"target":"ticket","status":"open","token":"PRIVATE"}',
        b'{"target":"other","status":"open"}',
        b'{"target":"ticket","status":"PRIVATE"}',
    ],
)
def test_mcp_input_and_result_are_strict_and_bounded(installed, bad):
    broker, grants, grant, calls = prepare(installed, operation=lambda _: bad)
    grants.append(grant)
    with pytest.raises(ValueError) as caught:
        broker.read_mcp(bad)
    assert "PRIVATE" not in str(caught.value) and not calls
    with pytest.raises(ValueError) as caught:
        broker.read_mcp(b'{"target":"ticket"}')
    assert "PRIVATE" not in str(caught.value)


def test_revocation_during_call_withholds_result(installed):
    def revoke(grants):
        grants.clear()
        return b'{"target":"ticket","status":"closed"}'

    broker, grants, grant, calls = prepare(installed, operation=revoke)
    grants.append(grant)
    with pytest.raises(PermissionError):
        broker.read_mcp(b'{"target":"ticket"}')
    assert len(calls) == 1


def test_generation_revocation_and_resource_replacement_block_use(installed):
    registry, _ = installed
    broker, grants, grant, calls = prepare(installed)
    grants.append(grant)
    resource = next(registry.location[0].glob("registry-content-*/review/references/policy.md"))
    old = resource.read_bytes()
    resource.write_bytes(b"Changed after install")
    with pytest.raises(ValueError):
        broker.read_mcp(b'{"target":"ticket"}')
    resource.write_bytes(old)
    revoke = registry.plan_revoke(hashlib.sha256(DECLARATION).hexdigest())
    registry.apply(revoke, revoke.digest)
    with pytest.raises(ValueError):
        broker.read_mcp(b'{"target":"ticket"}')
    assert not calls


def test_revoke_while_resolving_grant_blocks_local_operation(installed):
    broker, _, grant, calls = prepare(installed)
    registry, _ = installed

    def resolve():
        revoke = registry.plan_revoke(hashlib.sha256(DECLARATION).hexdigest())
        registry.apply(revoke, revoke.digest)
        return grant

    broker = replace(broker, current=resolve)
    with pytest.raises(ValueError):
        broker.read_mcp(b'{"target":"ticket"}')
    assert not calls


def test_allow_with_outstanding_gate_cannot_dispatch(installed):
    from alveo.security.policy import GateDeclaration, GateKind

    broker, grants, grant, calls = prepare(installed)
    gate = GateDeclaration("owner", GateKind.DANGEROUS_ACTION)
    rule = replace(grant.policy.platform[0], required_gates=(gate,))
    grants.append(replace(grant, policy=replace(grant.policy, platform=(rule,))))
    with pytest.raises(PermissionError):
        broker.read_mcp(b'{"target":"ticket"}')
    assert not calls
