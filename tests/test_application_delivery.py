"""Private, real local chat-to-Office agreement. No chat host or live service."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_universal_start import invoke

from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice

PRODUCER = (
    Path(__file__).resolve().parents[1] / "specs/037-business-portfolio/contracts/example_export.py"
)
FILTERS = dict(room="business", project="sales", channel="website", period="30")
IMPORT = dict(command="business-import", project="sales", channel="website", path="bookings.json")


def launch(home, idea, teams):
    root = home / "Туры 日本"
    root.mkdir()
    goal = dict(work=dict(action="company", idea=idea, teams=teams))
    preview = invoke(root, goal)
    invoke(root, goal, preview["digest"])
    report = invoke(root, dict(work=dict(action="company-view", **FILTERS)))["reports"]
    payload = subprocess.check_output(
        [sys.executable, "-I", PRODUCER, "--dataset", report["dataset"], "--channel", "website"],
        cwd=root,
        timeout=10,
    )
    (root / "bookings.json").write_bytes(payload)
    return root, json.loads(payload)


@pytest.mark.parametrize(
    ("idea", "teams"),
    [
        ("Travel agency", ["sales", "website", "social"]),
        ("Wedding Hub", ["product", "sales", "social", "marketing", "video"]),
    ],
)
def test_owner_can_review_in_either_client_and_undo_without_resending(
    tmp_path, monkeypatch, idea, teams
):
    monkeypatch.setenv("HOME", str(tmp_path))
    root, data = launch(tmp_path, idea, teams)
    request = dict(work=dict(action="company-work", **IMPORT))

    def compare():
        report = invoke(root, dict(work=dict(action="company-view", **FILTERS)))
        assert page(dict(op="room", **FILTERS)) == report
        return report["reports"]

    page = LiveOffice(root)
    plan = invoke(root, request)
    preview = dict(
        op="preview",
        action="business-import",
        revision=1,
        channel="website",
        project="sales",
        path="bookings.json",
    )
    via_office = page(preview)
    assert via_office["digest"] == plan["digest"]
    assert via_office["counts"] == dict(added=7, corrected=0, duplicates=1, conflicts=0)
    assert via_office["projected"] == plan["result"]["projected"]
    assert not compare()["sources"]
    assert page(dict(op="confirm", digest=via_office["digest"]))["ok"]
    first = compare()
    assert first["funnel"]["conversion_rate"] == 2 / 3 and first["money"][0]["net"] == "80.00"
    assert first["sources"][0]["source"] == data["source"]
    assert first["metrics"]["cash"]["EUR"]["status"] == "complete"
    assert not any(e["id"] in json.dumps(first) for e in data["events"])
    conflict = page(
        dict(
            op="preview",
            revision=2,
            action="business-record",
            project="sales",
            channel="website",
            kind="receipt",
            value="11.00",
            currency="EUR",
            id="entry-1234567890abcdef",
            subject="",
            date=data["events"][-1]["time"][:10],
        )
    )
    assert "covered by an application source" in conflict["error"]
    assert "digest" not in conflict
    assert "digest" not in page(dict(preview, revision=2))
    assert page(dict(preview, revision=2))["reason"] == "unchanged"
    assert page(dict(op="state"))["revision"] == 2
    page.close()
    (root / "bookings.json").unlink()
    page = LiveOffice(root)
    assert compare() == first
    for revision, cmd in enumerate(["business-disable", "business-exclude"], 2):
        operation = dict(work=dict(action="company-work", command=cmd, source=data["source"]))
        chat_plan = invoke(root, operation)
        response = page(dict(op="preview", revision=revision, action=cmd, source=data["source"]))
        assert response["digest"] == chat_plan["digest"]
        if revision == 2:
            invoke(root, operation, chat_plan["digest"])
            assert compare()["metrics"]["funnel"]["status"] == "stale"
            assert "error" in page(dict(op="confirm", digest=response["digest"]))
        else:
            assert page(dict(op="confirm", digest=response["digest"]))["ok"]
    final = compare()
    assert not final["money"] and not final["events"]
    assert len(final["sources"][0]["history"]) == 3
    assert not list(root.iterdir())
    page.close()


def test_no_application_file_open_for_registered_code_or_wrong_target(tmp_path, monkeypatch):
    from alveo.orchestration import application_export

    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "code"
    root.mkdir()
    goal = dict(idea="Build a site", focus="web", roles=["frontend", "quality-reviewer"])
    invoke(root, goal, invoke(root, goal)["digest"])

    def fail(*args, **kwargs):
        pytest.fail("No access to a software workspace")

    monkeypatch.setattr(application_export, "read_export", fail)
    page = LiveOffice(root)
    assert page(dict(op="room", room="business"))["read_only"]
    assert "error" in page(
        dict(
            op="preview",
            action="business-import",
            revision=1,
            project="software",
            channel="website",
            path="bookings.json",
        )
    )
    with pytest.raises(ValueError):
        workspace(root, dict(action="company-work", **IMPORT))
    page.close()


def test_office_import_reads_only_the_requested_file(tmp_path, monkeypatch):
    from test_application_import import put, sample
    from test_office_activity import register
    from test_office_operations import start

    from alveo.domain import deliverables

    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    register(root)
    page = LiveOffice(root)
    batch = sample(root)
    put(root, batch)
    revision = page(dict(op="state"))["revision"]
    read = deliverables._read
    paths = []

    def watch(folder, path):
        paths.append(path)
        return read(folder, path)

    monkeypatch.setattr(deliverables, "_read", watch)
    scope = dict(project="sales", channel="website", revision=revision)
    try:
        command = dict(op="preview", action="business-import", path="orders.json", **scope)
        token = page(command)["digest"]
        assert paths == ["orders.json"]
        assert page(dict(op="confirm", digest=token))["ok"]
        assert paths == ["orders.json", "orders.json"]
        assert "error" in page(command)
        assert len(paths) == 2
        paths.clear()
        scope.update(op="dataset", revision=revision + 1)
        assert page(scope) == {"dataset": batch["dataset"]}
        for wrong in (
            dict(channel="private"),
            dict(project="closed"),
            dict(revision=revision),
            dict(revision=True),
            dict(path="orders.json"),
        ):
            assert "error" in page(scope | wrong)
        assert paths == []
    finally:
        page.close()
