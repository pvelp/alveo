"""Plain-folder review journeys with synthetic media and fictional facts."""

import base64
import io
import json
import os
import wave
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from alveo.domain.deliverables import operate

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
# Local FFmpeg colour source, silent 16x16 blue at 1 fps.
MP4 = (Path(__file__).parent / "fixtures" / "office-blue-30s.mp4").read_bytes()
sound = io.BytesIO()
with wave.open(sound, "wb") as track:
    track.setparams((1, 1, 8000, 0, "NONE", ""))
    track.writeframes(bytes([128]) * 8000)
CASES = {
    "marketplace": (
        {"capacity_l": 20},
        {
            "copy.txt": b"Backpack 20 L",
            "attributes.json": b'{"capacity_l":20}',
            "cover.png": PNG,
            "image2.png": PNG,
            "image3.png": PNG,
        },
        "cover",
        "attributes",
        25,
    ),
    "video": (
        {"cut_seconds": 10},
        {
            "preview.mp4": MP4,
            "soundtrack.wav": sound.getvalue(),
            "captions.vtt": b"WEBVTT\n\n00:00:10.000 --> 00:00:12.000\nOpening",
            "title.mp4": MP4,
        },
        "captions",
        "captions",
        12,
    ),
    "travel": (
        {"price": 350, "valid_until": "2099-12-31"},
        {
            "quote.md": b"Tour $350",
            "post.md": b"From $350",
            "page.md": b"Price $350",
            "itinerary.md": b"Lake district",
            "prices.csv": b"Tour,Price\nLake,350",
        },
        "post",
        "quote",
        400,
    ),
}


@pytest.mark.parametrize("domain", CASES)
def test_review_correct_and_reopen(tmp_path: Path, domain: str) -> None:
    facts, files, target, missing, change = CASES[domain]
    state: dict[str, Any] = {
        "domain": domain,
        "roles": ["maker", "expert", "checker"],
        "sources": {},
        "deliverables": {},
    }

    def run(action: str, **args: Any) -> dict[str, Any]:
        return operate(tmp_path, state, {"action": action, "id": "one", **args})

    parts: dict[str, Any] = {}
    for path, data in files.items():
        (tmp_path / path).write_bytes(data)
        parts[Path(path).stem] = {"path": path}
    parts[target]["author"] = "expert"
    if domain == "marketplace":
        parts["cover"]["capacity_l"] = 20
    elif domain == "video":
        parts["preview"]["duration_seconds"] = 30
        parts["title"]["cut_seconds"] = 10
    sheet = tmp_path / "facts.json"
    sheet.write_text(json.dumps(facts))
    source = run("source", path=sheet.name)

    def submit() -> dict[str, Any]:
        return run("submit", source="one", author="maker", components=parts)

    if domain == "travel":
        sheet.write_text(json.dumps(dict(facts, valid_until="2000-01-01")))
        source = run("source", path=sheet.name, previous=source["revision"])
    elif domain == "video":
        (tmp_path / "captions.vtt").unlink()
    else:
        (tmp_path / "attributes.json").write_text("{}")
    failed = submit()
    assert failed["status"] == "returned" and failed["defects"][0]["component"] == missing
    if domain == "travel":
        sheet.write_text(json.dumps(facts))
        source = run("source", path=sheet.name, previous=source["revision"])
        (tmp_path / "post.md").write_text("From $300")
    elif domain == "video":
        (tmp_path / "captions.vtt").write_bytes(files["captions.vtt"].replace(b"10.", b"11."))
    else:
        parts["cover"]["capacity_l"] = 25
        (tmp_path / "attributes.json").write_bytes(files["attributes.json"])
    bad = submit()
    assert bad["defects"][0]["component"] == target
    assert bad["defects"][0]["author"] == "expert"
    if domain == "video":
        assert "11" in bad["defects"][0]["reason"]
    path = parts[target]["path"]
    (tmp_path / path).write_bytes(files[path])
    if domain == "marketplace":
        parts["cover"]["capacity_l"] = 20
    pending = submit()
    assert pending["version"] == 3 and pending["status"] == "pending"
    assert pending["revision"] == source["revision"]
    assert run("inspect")["components"][target]["sha256"]
    if domain == "travel":
        assert "Lake" in run("inspect")["components"]["prices"]["preview"]
    with pytest.raises(ValueError):
        run("review", version=3, reviewer="expert", decision="accept")
    with pytest.raises(ValueError):
        run("review", version=2, reviewer="checker", decision="accept")
    assert run("review", version=3, reviewer="checker", decision="accept")["status"] == "accepted"
    (tmp_path / "other.json").write_text(json.dumps(facts))
    run("source", id="two", path="other.json")
    run("submit", id="two", source="two", author="maker", components=parts)
    other = deepcopy(state["deliverables"]["two"])
    sheet.write_text(json.dumps({**facts, next(iter(facts)): change}))
    with pytest.raises(ValueError):
        run("source", path=sheet.name)
    run("source", path=sheet.name, previous=source["revision"])
    assert state["deliverables"]["one"][-1]["status"] == "stale"
    stale = run("inspect")
    expected = {
        "marketplace": {"copy", "attributes", "cover"},
        "video": {"preview", "captions", "title", "soundtrack"},
        "travel": {"quote", "page", "post", "prices"},
    }
    assert set(stale["recheck"]) == expected[domain]
    assert state["deliverables"]["two"] == other
    returned = run(
        "review",
        id="two",
        version=1,
        reviewer="checker",
        decision="return",
        component=target,
        comment="Check against updated brief",
    )
    assert returned["defects"][0]["author"] == "expert"
    assert returned["status"] == "returned"
    assert state["deliverables"]["one"][1]["defects"] == bad["defects"]


def test_no_escape_or_stale_acceptance(tmp_path: Path) -> None:
    state: dict[str, Any] = {
        "domain": "custom",
        "roles": ["writer", "reviewer"],
        "sources": {},
        "deliverables": {},
    }

    def run(action: str, **args: Any) -> dict[str, Any]:
        return operate(tmp_path, state, {"action": action, "id": "brief", **args})

    (tmp_path / "a.json").write_text('{"job":1}')
    (tmp_path / "link.json").symlink_to(tmp_path / "a.json")
    (tmp_path / "linked").symlink_to(tmp_path)
    os.mkfifo(tmp_path / "pipe.json")
    for path in [
        "../a.json",
        "link.json",
        "linked/a.json",
        "pipe.json",
        ".env",
        str(tmp_path / "a.json"),
    ]:
        with pytest.raises(ValueError):
            run("source", path=path)
    run("source", path="a.json")
    (tmp_path / "work.md").write_text("draft")
    run("submit", source="brief", author="writer", components={"draft": {"path": "work.md"}})
    (tmp_path / "work.md").write_text("changed")
    assert run("review", version=1, reviewer="reviewer", decision="accept")["status"] == "stale"


def test_identity_pins_and_role_changes(tmp_path: Path) -> None:
    state: dict[str, Any] = {
        "domain": "custom",
        "roles": ["writer", "reviewer"],
        "employees": [{"role": "writer", "id": "a"}, {"role": "reviewer", "id": "a"}],
        "sources": {},
        "deliverables": {},
    }

    def run(action: str, **args: Any) -> dict[str, Any]:
        return operate(tmp_path, state, {"action": action, "id": "brief", **args})

    (tmp_path / "a.json").write_text('{"job":1}')
    run("source", path="a.json")
    (tmp_path / "work.md").write_text("draft")
    run("submit", source="brief", author="writer", components={"draft": {"path": "work.md"}})
    with pytest.raises(ValueError):
        run("review", version=1, reviewer="reviewer", decision="accept")
    state["employees"][1]["id"] = "b"
    assert run("review", version=1, reviewer="reviewer", decision="accept")["status"] == "accepted"
    state["employees"][0]["id"] = "c"
    assert run("inspect")["status"] == "stale"


@pytest.mark.parametrize(
    ("domain", "author", "reviewer", "target"),
    [
        ("marketplace", "copywriter", "editor", "cover"),
        ("video", "video-editor", "reviewer", "title"),
        ("travel", "travel-agent", "editor", "post"),
    ],
)
def test_workspace_approval(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    domain: str,
    author: str,
    reviewer: str,
    target: str,
) -> None:
    from alveo.bootstrap.universal import workspace

    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "work"
    root.mkdir()

    def commit(request: dict[str, Any]) -> dict[str, Any]:
        preview = workspace(root, request)
        assert preview and preview["state"] == "preview"
        saved = workspace(root, request, preview["digest"])
        assert saved and saved["changed"]
        return saved["result"]

    commit({"idea": "Prepare a draft", "domain": domain})
    facts, files, *_ = CASES[domain]
    (root / "sheet.json").write_text(json.dumps(facts))
    commit({"action": "source", "id": "source", "path": "sheet.json"})
    parts: dict[str, Any] = {}
    for path, data in files.items():
        (root / path).write_bytes(data)
        parts[Path(path).stem] = {"path": path}
    if domain == "marketplace":
        parts["cover"]["capacity_l"] = 20
    if domain == "video":
        parts["title"]["cut_seconds"] = 10
        parts["preview"]["duration_seconds"] = 30
    submit = {
        "action": "submit",
        "id": "result",
        "source": "source",
        "author": author,
        "components": parts,
    }
    assert commit(submit)["status"] == "pending"
    selection = {"action": "capabilities", "id": "result", "role": author, "version": 1}
    checked = workspace(root, selection)["result"]
    assert checked["verified"] == sorted(parts)
    assert not checked["execution_authorized"]
    with pytest.raises(ValueError):
        workspace(root, dict(selection, version=2))
    with pytest.raises(ValueError):
        workspace(root, dict(selection, role="unknown"))
    review = {"action": "review", "id": "result", "version": 1, "reviewer": reviewer}
    returned = commit(dict(review, decision="return", component=target, comment="Review layout"))
    assert returned["defects"][0]["author"] == author
    path = root / parts[target]["path"]
    if path.suffix == ".md":
        path.write_bytes(path.read_bytes() + b" revised")
    assert commit(submit)["version"] == 2
    accept = dict(review, version=2, decision="accept")
    preview = workspace(root, accept)
    assert preview and preview["result"]["status"] == "accepted"
    path.write_bytes(path.read_bytes() + b" changed")
    with pytest.raises(ValueError):
        workspace(root, accept, preview["digest"])
    assert commit(accept)["status"] == "stale"
    path.write_bytes(files[path.name])
    assert commit(submit)["version"] == 3
    assert commit(dict(accept, version=3))["status"] == "accepted"
    observed = workspace(root, {"action": "inspect", "id": "result"})
    assert observed and not observed["changed"] and observed["result"]["version"] == 3


def test_private_preview_and_comment(tmp_path: Path) -> None:
    state: dict[str, Any] = {
        "domain": "custom",
        "roles": ["writer", "reviewer"],
        "sources": {},
        "deliverables": {},
    }

    def run(action: str, **args: Any) -> dict[str, Any]:
        return operate(tmp_path, state, {"action": action, "id": "brief", **args})

    (tmp_path / "a.json").write_text('{"job":1}')
    run("source", path="a.json")
    (tmp_path / "work.md").write_text("Contact fictional@example.invalid")
    run("submit", source="brief", author="writer", components={"draft": {"path": "work.md"}})
    view = run("inspect")
    assert view["status"] == "pending"
    assert "fictional" not in json.dumps(view)
    with pytest.raises(ValueError):
        run(
            "review", version=1, reviewer="reviewer", decision="accept", comment="password: example"
        )


@pytest.mark.parametrize(
    ("path", "broken"),
    [("video.mp4", MP4[:24]), ("art.png", PNG[:16]), ("voice.wav", sound.getvalue()[:44])],
)
def test_header_only_is_not_a_delivery(tmp_path, path, broken):
    from alveo.domain.deliverables import _read

    (tmp_path / path).write_bytes(broken)
    with pytest.raises(ValueError):
        _read(tmp_path, path)
