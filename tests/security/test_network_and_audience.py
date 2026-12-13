"""Authenticated object, Workspace and transport checks. No external connections."""

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from alveo.security import network


@pytest.mark.parametrize("host", ["localhost", "[::1]:8000", "127.0.0.1:65535"])
def test_loopback_requires_unique_host_and_matching_optional_origin(host):
    assert network.loopback_status([host], []) == 200
    assert network.loopback_status([host], ["http://" + host]) == 200
    assert network.loopback_status([host], ["https://" + host]) == 403
    assert network.loopback_status([host], ["http://" + host] * 2) == 403
    assert network.loopback_status([host, host], []) == 400


@pytest.mark.parametrize("host", ["localhost:65536", "127.0.0.1:0", "evil", "127.1", "localhost."])
def test_loopback_rejects_bad_ports_and_aliases(host):
    assert network.loopback_status([host], []) == 400


@pytest.mark.parametrize("mode", ["work-desktop", "work-cloud"])
def test_both_work_modes_require_explicit_recipient_class_and_live_policy(mode, access):
    active = access(mode)
    item = active.item
    network.require_access(item, lambda: active)
    for changed in (
        replace(active, provider_approved=False),
        replace(active, owner_classes=frozenset()),
        replace(active, employer_classes=frozenset()),
        replace(active, expires_at=datetime.now(UTC)),
        replace(active, policy=replace(active.policy, revision="p2")),
        replace(active, policy=replace(active.policy, project=())),
        replace(active, item=replace(item, classification="private")),
        replace(active, item=replace(item, workspace="personal")),
        replace(active, item=replace(item, task="different")),
        access("work-desktop" if mode == "work-cloud" else "work-cloud"),
        None,
    ):
        with pytest.raises(PermissionError):
            network.require_access(item, lambda: changed)


@pytest.mark.parametrize("operation", ["api", "stream", "reconnect", "search", "output"])
def test_no_stale_or_other_project_object_can_be_read_or_returned(operation, access):
    current = access("local", operation)
    item = current.item
    assert network.read_authorized(item, lambda: current, lambda: b"one") == b"one"
    for field in ("object_id", "tenant_id", "project_id", "audience", "version"):
        wrong = replace(item.scope.resource, **{field: "other"})
        with pytest.raises(PermissionError):
            network.read_authorized(
                replace(item, scope=replace(item.scope, resource=wrong)),
                lambda: current,
                lambda: pytest.fail("read outside scope"),
            )

    def read():
        nonlocal current
        current = replace(current, item=replace(item, classification="private"))
        return b"unmarked confidential prose"

    with pytest.raises(PermissionError):
        network.read_authorized(item, lambda: current, read)


_URL = "https://work.example.test/v1/read"
_IP = "8.8.8.8"


def route(access):
    return replace(
        access("work-cloud", "api"),
        endpoints=(_URL, _URL + "/next"),
        addresses=frozenset({_IP}),
    )


def test_exact_https_host_and_peer_are_bound_and_every_redirect_is_rechecked(access):
    active = route(access)
    answers = iter([(_IP,), (_IP,), ("127.0.0.1",)])
    policy = network.RoutePolicy(lambda: active, resolve=lambda host: next(answers))
    peer = policy.pin(active.item, _URL)
    assert (peer.address, peer.tls_name, peer.port, peer.path) == (
        _IP,
        "work.example.test",
        443,
        "/v1/read",
    )
    redirected = policy.pin(active.item, _URL + "/next", previous=peer)
    assert redirected.path == "/v1/read/next"
    with pytest.raises(PermissionError):
        policy.pin(active.item, _URL, previous=redirected)


@pytest.mark.parametrize(
    "url",
    [
        "https://other.example.test/v1/read",
        "http://work.example.test/v1/read",
        "https://user@work.example.test/v1/read",
        "https://work.example.test/v1/../read",
        "https://work.example.test/v1/%2e/read",
        _URL + "?key=private",
        _URL + "#fragment",
        "https://work.example.test:0/read",
        "https://work.example.test\\@other.test/read",
        "https://work.example.test/\nread",
        "/relative",
        "//other.test/read",
    ],
)
def test_unapproved_or_ambiguous_redirect_is_rejected_before_dns(url, access):
    active = route(access)
    peer = network.RoutePolicy(lambda: active, lambda host: (_IP,)).pin(active.item, _URL)
    active = replace(active, endpoints=(_URL, url))
    with pytest.raises(PermissionError):
        network.RoutePolicy(lambda: active, lambda host: pytest.fail("unexpected DNS")).pin(
            active.item, url, previous=peer
        )


@pytest.mark.parametrize(
    "answer",
    [
        (),
        ("192.168.1.1",),
        ("169.254.169.254",),
        ("::ffff:127.0.0.1",),
        ("fe80::1%lo0",),
        (_IP, "1.1.1.1"),
        ("224.0.0.1",),
        ("invalid",),
    ],
)
def test_unknown_mixed_private_and_special_addresses_fail_closed(answer, access):
    active = route(access)
    if len(answer) == 1:
        active = replace(active, addresses=frozenset(answer))
    with pytest.raises(PermissionError):
        network.RoutePolicy(lambda: active, lambda host: answer).pin(active.item, _URL)


def test_route_has_no_implicit_external_access_and_rechecks_after_resolution(access):
    active = access("local", "api")
    with pytest.raises(PermissionError):
        network.RoutePolicy(lambda: active, lambda host: pytest.fail("DNS")).pin(active.item, _URL)
    active = route(access)

    def resolve(host):
        nonlocal active
        active = replace(active, employer_classes=frozenset())
        return (_IP,)

    with pytest.raises(PermissionError):
        network.RoutePolicy(lambda: active, resolve).pin(active.item, _URL)


def test_gate_declarations_must_explicitly_allow_ungated_local_use(access):
    from alveo.security.policy import GateDeclaration, GateKind

    active = access()
    rule = active.policy.user_org[0]
    for gates in (None, (GateDeclaration("owner", GateKind.EXTERNAL_WRITE),)):
        policy = replace(active.policy, user_org=(replace(rule, required_gates=gates),))
        with pytest.raises(PermissionError):
            network.require_access(active.item, lambda: replace(active, policy=policy))


def test_http_response_denied_when_token_expires_during_processing(tmp_path, monkeypatch):
    import hashlib
    import secrets
    from datetime import timedelta

    pytest.importorskip("ag_ui")
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from alveo.bootstrap.project import apply_plan, compile_plan
    from alveo.config import BootstrapManifest
    from alveo.server import api
    from alveo.server.app import create_app
    from alveo.server.auth import ProjectConfig, SidecarConfig, TokenConfig

    root = tmp_path / "workspace"
    constitution = root / ".specify/memory/constitution.md"
    constitution.parent.mkdir(parents=True)
    constitution.write_text("# Project rules\n")
    (root / "specs").mkdir()
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "banking", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(manifest, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    store = tmp_path / "journal"
    store.mkdir(mode=0o700)
    key = tmp_path / "key"
    key.touch(mode=0o600)
    key.write_text(secrets.token_hex(32))
    token = secrets.token_urlsafe(32)
    expiry = datetime.now(UTC) + timedelta(days=1)
    config = SidecarConfig(
        schema_version=1,
        cursor_key_file=key,
        projects=(ProjectConfig(tenant="office", project="banking", root=root, store=store),),
        tokens=(
            TokenConfig(
                id="user",
                token_sha256=hashlib.sha256(token.encode()).hexdigest(),
                tenant="office",
                projects=("banking",),
                role="reader",
                expires_at=expiry,
            ),
        ),
    )

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return expiry

    with TestClient(
        create_app(config),
        base_url="http://127.0.0.1",
        headers={"Authorization": "Bearer " + token},
    ) as client:
        assert client.get("/v1/projects").status_code == 200
        assert client.get("/healthz", headers={"Host": "localhost:65536"}).status_code == 400
        monkeypatch.setattr(api, "datetime", Later)
        response = client.get("/v1/projects")
        assert response.status_code == 401
        assert "banking" not in response.text


def test_transport_rejects_malformed_answers_and_suppresses_resolver_diagnostics(access):
    active = route(access)

    def fail(host):
        raise RuntimeError("private diagnostic")

    for resolve in (fail, lambda host: (123,), lambda host: ["8.8.8.8"]):
        with pytest.raises(PermissionError) as error:
            network.RoutePolicy(lambda: active, resolve).pin(active.item, _URL)
        assert error.value.__context__ is None and "private diagnostic" not in repr(error.value)


def test_credential_access_does_not_authorize_content_read_or_route(access):
    active = replace(
        access("work-cloud", "credential"), endpoints=(_URL,), addresses=frozenset({_IP})
    )
    with pytest.raises(PermissionError):
        network.read_authorized(active.item, lambda: active, lambda: pytest.fail("raw access"))
    with pytest.raises(PermissionError):
        network.RoutePolicy(lambda: active, lambda host: (_IP,)).pin(active.item, _URL)
