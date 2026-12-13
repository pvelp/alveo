"""Code proposals use opt-in framing over disposable operator clients."""

import json

import pytest
from runtime_clients import ROUTE, TOKEN
from runtime_clients import app as app
from runtime_clients import listener as listener
from runtime_clients import worker as worker


def _reply(size=24000):
    source = "def half(n):\n    return n//2\n# " + "ж" * 11500
    text = json.dumps({"src/half.py": source}, indent=2, ensure_ascii=False)
    return text.ljust(size - len(text.encode()) + len(text))


def test_desktop_code_is_exact_read_only_and_separate_from_text(listener):
    client = listener.client
    pins = client.identity("r_1")
    pending = listener.replies[ROUTE + "/pending"][1]
    pending["approvals"] = [{"private": "decision"}]
    assert client.status_code("r_1", "d-42", pins) == {
        "delivery_id": "d-42",
        "status": "needs-person",
    }
    answer = _reply()
    delivery = listener.replies[ROUTE + "/deliveries/d-42"][1]
    delivery.update(status="completed", answer=answer)
    assert client.status_code("r_1", "d-42", pins) == {
        "delivery_id": "d-42",
        "status": "completed",
        "answer": answer,
    }
    delivery["answer"] = '{"src/half.py":"n//2"}'
    with pytest.raises(ValueError):
        client.status("r_1", "d-42", pins)
    delivery.update(status="failed", answer="private diagnostics")
    assert client.status_code("r_1", "d-42", pins) == {"delivery_id": "d-42", "status": "failed"}
    assert all(method == "GET" for method, *_ in listener.calls)


@pytest.mark.parametrize(
    "answer",
    [
        "[]",
        '{"nested":{"x":1,"x":2}}',
        '{"number":1e999}',
        '{"number":NaN}',
        "{} {}",
        r'{"text":"\ud800"}',
        '{"text":"' + TOKEN.replace("A", r"\u0041") + '"}',
        _reply(24001),
    ],
    ids=["array", "duplicate", "overflow", "nan", "multiple", "surrogate", "token", "size"],
)
def test_desktop_code_rejects_ambiguous_or_unsafe_answers(listener, answer):
    pins = listener.client.identity("r_1")
    listener.replies[ROUTE + "/deliveries/d-42"][1].update(status="completed", answer=answer)
    with pytest.raises(ValueError) as error:
        listener.client.status_code("r_1", "d-42", pins)
    assert answer not in str(error.value)


def test_desktop_code_rejects_changed_recipient(listener):
    pins = listener.client.identity("r_1")
    listener.replies[ROUTE + "/deliveries/d-42"][1].update(
        recipientAgentId="other", status="completed", answer="{}"
    )
    with pytest.raises(ValueError):
        listener.client.status_code("r_1", "d-42", pins)


def test_codex_code_roundtrips_exact_approved_bytes_and_usage(worker):
    root = worker.home.parent
    answer = _reply()
    (root / "response").write_text(answer)
    prompt = b"Review src/half.py\nreturn n//2\n".ljust(24000)
    assert worker.send_code(prompt, worker.identity(), current=lambda: None) == {
        "status": "proposed",
        "answer": answer,
        "input_tokens": "11",
        "output_tokens": "5",
    }
    assert (root / "prompt").read_bytes() == prompt
    with pytest.raises(ValueError):
        worker.send(b"Review", worker.identity(), current=lambda: None)


def test_codex_code_blocked_does_not_return_untrusted_summary(worker):
    assert worker.send_code(b"blocked", worker.identity(), current=lambda: None) == {
        "status": "blocked",
        "input_tokens": "11",
        "output_tokens": "5",
    }


@pytest.mark.parametrize(
    "answer", ['{"x":0,"x":1}', "[]", _reply(24001)], ids=["duplicate", "array", "size"]
)
def test_codex_code_invalid_answer_has_no_private_diagnostics(worker, answer):
    (worker.home.parent / "response").write_text(answer)
    with pytest.raises(ValueError) as error:
        worker.send_code(b"Review", worker.identity(), current=lambda: None)
    assert answer not in str(error.value)
    assert "private diagnostics" not in str(error.value)


@pytest.mark.parametrize("prompt", [b"bad", b"failed", b"truncated"])
def test_codex_code_requires_valid_wrapper_and_terminal_success(worker, prompt):
    (worker.home.parent / "response").write_text("{}")
    with pytest.raises(ValueError):
        worker.send_code(prompt, worker.identity(), current=lambda: None)


@pytest.mark.parametrize(
    "prompt", [b"\xff", b" ", b"\0", b"x" * 24001], ids=["utf8", "empty", "nul", "size"]
)
def test_codex_invalid_code_prompt_never_disclosed(worker, prompt):
    with pytest.raises(ValueError):
        worker.send_code(prompt, worker.identity(), current=lambda: None)
    assert not (worker.home.parent / "sent").exists()


@pytest.mark.parametrize("failure", ["revoked", "stale", "no-denial"])
def test_codex_code_must_pass_fresh_boundary_and_authority_checks(worker, failure):
    root = worker.home.parent
    pins = worker.identity()
    if failure == "stale":
        worker.boundary.write_text("changed")
    elif failure == "no-denial":
        (root / "no-denial").touch()

    def current():
        assert failure == "revoked" and any(root.glob("*/private-sibling"))
        raise PermissionError("private grant details")

    with pytest.raises(ValueError) as error:
        worker.send_code(b"Review", pins, current=current)
    assert "private grant details" not in str(error.value)
    assert not (root / "sent").exists()
