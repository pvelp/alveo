"""Private task text checks use synthetic data only."""

import hashlib
import pickle
from dataclasses import asdict, replace

import pytest

from alveo.config.models import CredentialRef
from alveo.security import secrets
from alveo.security.secrets import validate_task_text


@pytest.mark.parametrize(
    "unsafe",
    [
        "api_key: synthetic-key",
        "Bearer synthetic",
        "ghp_abcdefgh1234",
        "-----BEGIN OPENSSH PRIVATE KEY-----",
        '{"client_secret": "synthetic"}',
        "authToken: synthetic",
        "apiToken: synthetic",
        "sessionToken: synthetic",
        "secret_key=synthetic",
        "passphrase: synthetic",
        "refresh-token: synthetic",
        "clientSecret: synthetic",
        "accessToken = synthetic",
        'OPENAI_API_KEY="synthetic"',
        "credential_secret_ref: owner-ref",
        "credential:owner-ref",
        "keychain:account",
        "secret://example",
        "${GITHUB_TOKEN}",
        "${PASSWORD}",
        "env:OWNER_ACCESS",
        "credential_ref=owner",
        "read .env.local",
        "use [settings](.env)",
        "https&#58;//example.invalid",
        "owner@example.invalid",
        "ssh://example.invalid",
        "ａｐｉ＿ｋｅｙ＝synthetic",
        "`/Users/owner/work`",
        "/home/owner/private",
        "[local](/tmp/file)",
        "~/notes",
        "$HOME/Documents/example",
        "${HOME}/notes",
        r"%USERPROFILE%\Documents",
        r"C:\Users\owner\notes",
        r"\\host\share",
        r"notes\..\private",
        "docs/../private",
        "[up](%2e%2e%2fprivate)",
        "[up](%252e%252e%252fprivate)",
        "[up](docs/..#section)",
        "foo\x1b[0m",
        "foo\u202ebar",
        "foo\x00",
        "foo\ud800",
        "[link](https://example.invalid)",
        "[link](//example.invalid/path)",
        "[ref]:\n  custom:open",
        "[run](java&#x73;cript:alert(1))",
        "[run](javascript%3Aalert(1))",
        r"[run](javascript\:alert(1))",
        "[run](java&Tab;script:alert(1))",
        "[open](file:notes)",
        "[data](data:text/html;base64,SGVsbG8=)",
        "www.example.invalid",
        "![preview](local.png)",
        "![preview][ref]\n\n[ref]: local.png",
        "![[local.png]]",
        "<img src='local.png'>",
        "<script>test()</script>",
        "<!-- hidden -->",
        "```txt\nAPI_KEY=synthetic\n```",
    ],
)
def test_task_text_rejects_risky_content_without_echoing_it(unsafe: str) -> None:
    with pytest.raises(ValueError) as error:
        validate_task_text("sensitive fixture\n" + unsafe)
    assert "sensitive fixture" not in str(error.value)
    assert unsafe not in str(error.value)
    assert error.value.__context__ is None


def test_task_text_accepts_technical_markdown() -> None:
    validate_task_text(
        "# Scope\r\nПроверь [план](./docs/план.md#этап) и `src/app.py`.\n"
        "## Acceptance\n- [ ] See [tests][ref]. Check password handling.\n"
        "[ref]: tests/unit.py\n"
        "Use Python >=3.12. Check input/output and [notes](#notes).\n"
        "Check docs/тест-1.md and [links](<docs/guide.md>).\n"
        "```python\ndef half(x: int) -> int:\n\treturn x // 2 if x < 42 else 0\n```"
    )


def document(active, raw=b"Only this approved paragraph.", kind="task-markdown"):
    return secrets.ExportDocument(active.item, kind, hashlib.sha256(raw).hexdigest())


@pytest.mark.parametrize("mode", ["work-desktop", "work-cloud"])
def test_only_selected_content_reaches_private_export_and_opt_in_counts(
    mode, access, tmp_path, caplog, capsys
):
    active = access(mode)
    files = {"brief": b"Only this approved paragraph.", "notes": b"unrelated private history"}
    source = document(active)
    writer = secrets.PrivateExport(
        source, lambda: active, lambda key: files[key], tmp_path.resolve()
    )
    preview = writer.preview()
    assert preview.audience == f"{mode}:selected"
    assert preview.provider_exposure is True
    assert "paragraph" not in repr(asdict(preview))
    assert not list(tmp_path.iterdir())
    assert writer.telemetry() == {}
    writer.publish(preview.digest)
    assert writer.telemetry() == {}
    assert writer.telemetry(opt_in=True) == {"published": 1}
    (path,) = tmp_path.iterdir()
    assert not path.stat().st_mode & 0o077
    assert path.read_bytes() == files["brief"]
    assert not any(
        term in caplog.text + str(capsys.readouterr()) for term in ("unrelated", "paragraph")
    )


@pytest.mark.parametrize("kind", ["archive", "credential-ref", "notes", "git", "attachment"])
def test_export_allowlist_denies_unrelated_or_opaque_objects_before_read(access, tmp_path, kind):
    active = access()
    writer = secrets.PrivateExport(
        document(active, kind=kind), lambda: active, lambda key: pytest.fail("read"), tmp_path
    )
    with pytest.raises(PermissionError):
        writer.preview()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "raw",
    [
        b"credential_ref: owner-record",
        b"api_key: synthetic-marker",
        b"PK\x03\x04archive",
        b"\xff",
        b"large" * 55000,
        b"vault:personal-entry",
        b"unmarked confidential prose",
    ],
)
def test_export_denial_omits_rejected_text_and_has_no_output(access, tmp_path, raw, caplog):
    private = raw.startswith(b"unmarked")
    active = access(classification="private" if private else "internal")

    def read(key):
        assert not private, "denied classification was read"
        return raw

    writer = secrets.PrivateExport(document(active, raw), lambda: active, read, tmp_path)
    with pytest.raises(PermissionError) as error:
        writer.preview()
    assert error.value.__context__ is None
    assert repr(raw) not in str(error.value)
    assert not list(tmp_path.iterdir())
    assert not caplog.text


def test_recheck_content_outbox_and_employer_policy_after_preview(access, tmp_path):
    active = access()
    raw = b"Only this approved paragraph."
    target = tmp_path.resolve() / "outbox"
    target.mkdir(mode=0o700)
    writer = secrets.PrivateExport(document(active), lambda: active, lambda key: raw, target)
    preview = writer.preview()
    with pytest.raises(PermissionError):
        writer.publish("0" * 64)
    raw = b"new content"
    with pytest.raises(PermissionError):
        writer.publish(preview.digest)
    raw = b"Only this approved paragraph."
    previous = active
    active = replace(active, employer_classes=frozenset())
    with pytest.raises(PermissionError):
        writer.publish(preview.digest)
    active = previous
    target.rename(target.with_name("reviewed"))
    target.mkdir(mode=0o700)
    with pytest.raises(PermissionError):
        writer.publish(preview.digest)
    assert not list(target.iterdir())
    assert not list(target.with_name("reviewed").iterdir())


def test_credential_resolution_requires_current_owner_binding_and_never_returns_value(
    access, caplog, capsys
):
    active = access(operation="credential")
    ref = CredentialRef(store="native", id="owner-record")
    store = {ref.id: "synthetic-marker"}
    consumed = []
    binding = None

    def apply_local(bound, item):
        assert item == active.item and bound == ref
        consumed.append(hashlib.sha256(store[bound.id].encode()).digest())
        return store[bound.id]

    broker = secrets.CredentialBroker(lambda: active, lambda item: binding, apply_local)
    with pytest.raises(PermissionError):
        broker.resolve(active.item)
    binding = ref
    handle = broker.resolve(active.item)
    with pytest.raises(TypeError):
        pickle.dumps(handle)
    assert broker.consume(handle) is None
    with pytest.raises(PermissionError):
        broker.consume(handle)
    assert consumed == [hashlib.sha256(b"synthetic-marker").digest()]
    for text in ("owner-record", "synthetic-marker"):
        assert text not in repr(handle) + repr(broker) + caplog.text + str(capsys.readouterr())


def test_expired_rotated_or_revoked_credential_handle_cannot_reach_store(access, monkeypatch):
    now = 0
    monkeypatch.setattr(secrets, "monotonic", lambda: now)
    active = access(operation="credential")
    ref = CredentialRef(store="keychain", id="old")
    broker = secrets.CredentialBroker(
        lambda: active, lambda item: ref, lambda *args: pytest.fail("store accessed")
    )
    for change in ("expiry", "binding", "recipient"):
        handle = broker.resolve(active.item)
        if change == "expiry":
            now += 60
        elif change == "binding":
            ref = CredentialRef(store="keychain", id="new")
        else:
            active = access("work-cloud", operation="credential")
        with pytest.raises(PermissionError):
            broker.consume(handle)


def test_native_error_is_consumed_and_cannot_leak_or_retry(access, caplog):
    active = access(operation="credential")

    def native_failure(*args):
        raise RuntimeError("synthetic-marker")

    broker = secrets.CredentialBroker(
        lambda: active, lambda item: CredentialRef(store="vault", id="example"), native_failure
    )
    handle = broker.resolve(active.item)
    with pytest.raises(PermissionError) as caught:
        broker.consume(handle)
    assert "synthetic-marker" not in str(caught.value) + caplog.text
    assert caught.value.__context__ is None
    with pytest.raises(PermissionError):
        broker.consume(handle)


def test_private_local_rebinding_and_wrong_resource_refuse_credential_use(access, tmp_path):
    from alveo.server.auth import _read_private

    active = access(operation="credential")
    item = active.item
    file = tmp_path.resolve() / "native-binding"
    file.touch(mode=0o600)
    file.write_text('{"store":"native","id":"selected"}')
    calls = []

    def binding(requested):
        if requested == item:
            return CredentialRef.model_validate_json(_read_private(file, 1024))
        return None

    broker = secrets.CredentialBroker(
        lambda: active, binding, lambda ref, current: calls.append((ref.id, current))
    )
    foreign = replace(
        item,
        scope=replace(item.scope, resource=replace(item.scope.resource, object_id="unrelated")),
    )
    with pytest.raises(PermissionError):
        broker.resolve(foreign)
    old = broker.resolve(item)
    file.write_text('{"store":"native","id":"replacement"}')
    with pytest.raises(PermissionError):
        broker.consume(old)
    valid = broker.resolve(item)
    broker.consume(valid)
    assert calls == [("replacement", item)]
    file.chmod(0o644)
    with pytest.raises(PermissionError):
        broker.resolve(item)


@pytest.mark.parametrize("where", ["source", "policy", "credential-binding"])
def test_callback_failures_cannot_leak_diagnostics(access, tmp_path, where):
    active = access(operation="credential" if where != "source" else "export")

    def fail(*args):
        raise RuntimeError("private diagnostic")

    with pytest.raises(PermissionError) as error:
        if where == "source":
            secrets.PrivateExport(document(active), lambda: active, fail, tmp_path).preview()
        else:
            secrets.CredentialBroker(
                fail if where == "policy" else lambda: active, fail, fail
            ).resolve(active.item)
    assert "private diagnostic" not in repr(error.value)
    assert error.value.__context__ is None


def test_revoke_at_publication_removes_staged_file(access, tmp_path):
    active = access()

    def policy():
        if any(tmp_path.iterdir()):
            return None
        return active

    writer = secrets.PrivateExport(
        document(active), policy, lambda key: b"Only this approved paragraph.", tmp_path
    )
    preview = writer.preview()
    with pytest.raises(PermissionError):
        writer.publish(preview.digest)
    assert not list(tmp_path.iterdir())
    assert writer.telemetry(opt_in=True) == {"published": 0}


@pytest.mark.parametrize("store", ["native", "keychain", "vault"])
def test_serialized_native_reference_cannot_enter_task_or_export(store):
    raw = CredentialRef(store=store, id="owner-record").model_dump_json()
    with pytest.raises(ValueError) as error:
        validate_task_text(f"Use this configuration.\n{raw}")
    assert "owner-record" not in repr(error.value)
