"""Cross-process exchange with a disposable external consumer and no network."""

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from alveo.bootstrap.universal import workspace

CASES = (
    ("marketplace", "listing-submit", "copywriter", "editor"),
    ("video", "upload", "video-editor", "reviewer"),
    ("travel", "channel-send", "travel-agent", "editor"),
)


@pytest.mark.parametrize("domain,effect,role,reviewer", CASES)
@pytest.mark.parametrize("interrupt", [False, True])
def test_exchange(tmp_path, monkeypatch, domain, effect, role, reviewer, interrupt):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / domain
    root.mkdir()

    def save(**request):
        preview = workspace(root, request)
        assert preview["state"] == "preview"
        return workspace(root, request, preview["digest"])["result"]

    video = domain == "video"
    asset = root / ("draft.mp4" if video else "draft.txt")
    save(
        idea="Local trial",
        domain=domain,
        outputs={"draft": {"format": "video" if video else "document"}},
    )
    (root / "facts.json").write_text('{"private":"not for the service"}')
    if video:
        asset.write_bytes((Path(__file__).parent / "fixtures/office-blue-30s.mp4").read_bytes())
    else:
        asset.write_text("Approved example")
    save(action="source", id="facts", path="facts.json")
    save(
        action="submit",
        author=role,
        source="facts",
        id="one",
        components={"draft": {"path": asset.name}},
    )
    save(action="review", reviewer=reviewer, id="one", version=1, decision="accept")
    args = dict(action="operations", adapter="exchange", id="handoff")
    scope = dict(**args, effect=effect, deliverable="one", version=1, recipient="local-test")
    save(**scope, op="grant", expires="2099-01-01T00:00Z")
    with pytest.raises(ValueError):
        save(**scope, op="simulate", outcome="confirmed")
    preview = workspace(root, dict(scope, op="handoff"))
    assert "envelope" not in preview["result"]
    if interrupt:
        sync = os.fsync

        def fail(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError("interrupted sync")
            sync(fd)

        monkeypatch.setattr(os, "fsync", fail)
        with pytest.raises(OSError, match="interrupted sync"):
            save(**scope, op="handoff")
        with pytest.raises(ValueError):
            save(**scope, op="handoff")
        return
    with pytest.raises(ValueError):
        save(**scope, op=" handoff ")
    result = save(**scope, op="handoff")
    message = json.dumps(result["envelope"])
    assert (
        "private" not in message
        and "draft.txt" not in message
        and "Approved example" not in message
    )
    assert result["status"] == "uncertain"
    with pytest.raises(ValueError):
        save(**scope, op="handoff")
    with pytest.raises(ValueError):
        save(**dict(scope, id="other"), op="grant", expires="2099-01-01T00:00Z")
    save(
        action="submit",
        author=role,
        source="facts",
        id="two",
        components={"draft": {"path": asset.name}},
    )
    save(action="review", reviewer=reviewer, id="two", version=1, decision="accept")
    with pytest.raises(ValueError):
        save(**dict(scope, id="other", deliverable="two"), op="grant", expires="2099-01-01T00:00Z")
    receipt = root / "reply.json"
    subprocess.run(
        [sys.executable, "-I", "-c", CONSUMER, str(receipt), str(asset)],
        input=message,
        text=True,
        check=True,
        timeout=10,
    )
    response = json.loads(receipt.read_text())
    request = dict(**args, op="reconcile", path="reply.json")
    for change in ({"reference": "wrong"}, {"outcome": "unknown"}, {"bytes": 1}):
        receipt.write_text(json.dumps(response | change))
        with pytest.raises(ValueError):
            save(**request)
    receipt.write_text(json.dumps(response))
    plan = workspace(root, request)
    receipt.write_text(json.dumps(response | {"outcome": "failed"}))
    with pytest.raises(ValueError):
        workspace(root, request, plan["digest"])
    receipt.write_text(json.dumps(response))
    assert save(**request)["status"] == "confirmed"
    with pytest.raises(ValueError):
        save(**request)


CONSUMER = """
import sys,json,hashlib
msg=json.load(sys.stdin)
assert msg["schema"]=="alveo.exchange.v1"
with open(sys.argv[2],"rb") as source:
    data=source.read()
assert hashlib.sha256(data).hexdigest()==msg["files"][0]["sha256"]
with open(sys.argv[1],"x") as f:
    json.dump({"reference":msg["reference"],"bytes":len(data),
               "outcome":"confirmed"},f)
"""
