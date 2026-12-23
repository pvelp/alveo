import json

from test_chat_accept import reviewed_pair
from test_team_chat import FEATURE

from alveo.bootstrap.start import StartRequest, start


def test_other_feature_is_not_the_source_of_an_earlier_patch(tmp_path, monkeypatch):
    (root, store), tasks = reviewed_pair(tmp_path, monkeypatch)
    alt = "specs/009-other"
    (root / alt).mkdir()
    for doc in ("spec.md", "plan.md", "tasks.md"):
        (root / alt / doc).write_text("- [ ] T123 Other work\n")
    (root / ".specify/feature.json").write_text(json.dumps({"feature_directory": alt}))
    request = StartRequest(idea="Continue")
    before = tasks.read_bytes()
    current = start(root, store, request, chat=True, feature=FEATURE)
    assert current["handoff"]["action"] == "patch" and current["handoff"]["feature"] == FEATURE
    auto = start(root, store, request, chat=True)
    assert not auto["changed"] and not auto["task_sent"] and tasks.read_bytes() == before
    assert {row["feature"] for row in auto["status"]["delivery"] if row["state"] == "patch"} == {
        FEATURE
    }
    assert auto["handoff"]["action"] == "select"
    assert auto["handoff"]["approval_required"]
    assert auto["status"]["next"]["action"] == "select"
    assert auto["status"]["decision"]["patches"] == []
    assert auto["first_work"]["decision"] == "select"
    assert current["status"]["decision"]["patches"]
    assert start(root, store, request, chat=True, feature=FEATURE)["handoff"] == current["handoff"]


def test_two_pending_features_offer_only_the_selected_patch():
    from alveo.orchestration.coordinator import _decision, _next

    other = "specs/009-other"
    report = {
        "feature": FEATURE,
        "watchdog": {},
        "pending": [],
        "blockers": [],
        "context": [],
        "review": [],
        "delivery": [
            {"state": "patch", "mode": "guided", "feature": f, "patch_sha256": digest}
            for f, digest in ((FEATURE, "a" * 64), (other, "b" * 64), (FEATURE, "a" * 64))
        ],
    }
    for feature, expected in ((FEATURE, ["a" * 64]), (other, ["b" * 64]), (None, [])):
        report["feature"] = feature
        report["next"] = {"action": _next(report)}
        decision = _decision(report)
        assert decision["patches"] == expected
        assert decision["action"] == ("patch" if expected else "select")
        assert decision["owner_required"]


def test_mixed_patch_cannot_be_offered_by_either_feature():
    from alveo.orchestration.coordinator import _matching_patches

    features = (FEATURE, "specs/009-other")
    rows = [{"state": "patch", "feature": f, "patch_sha256": "a" * 64} for f in features]
    for f in features:
        assert _matching_patches({"delivery": rows, "feature": f}) == []


def test_office_and_incomplete_feature_keep_the_original_patch_separate(tmp_path, monkeypatch):
    from alveo.ui.office import snapshots

    (root, store), tasks = reviewed_pair(tmp_path, monkeypatch)
    alt = "specs/009-other"
    (root / alt).mkdir()
    for doc in ("spec.md", "plan.md", "tasks.md"):
        (root / alt / doc).write_text("- [ ] T123 Other work\n")
    (root / ".specify/feature.json").write_text(json.dumps({"feature_directory": alt}))

    def actions(feature):
        return [r["action"] for r in next(snapshots(root, store, feature=feature))["decisions"]]

    assert "patch" in actions(FEATURE)
    assert "patch" not in actions(alt)
    (root / alt / "tasks.md").unlink()
    resume = start(root, store, StartRequest(idea="Continue"), chat=True)
    assert resume["handoff"]["action"] == "select"
    assert resume["status"]["decision"]["patches"] == []
