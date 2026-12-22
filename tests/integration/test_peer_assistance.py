"""Approved, text-only peer help on a single parent, including interrupted host turns."""

from uuid import UUID

import pytest
from test_chat_delegation import ARGS, FEATURE, call, project
from test_portable_context import CAPS

PEER = {
    "actor": "frontend",
    "peer": "qa",
    "depth": 0,
    "question": "tests",
    "excerpt": "requirements for a portfolio",
    "capabilities": {**CAPS, "independent_review": True, "interruptible": True},
}
DONE = {
    "helper": {"role": "qa", "outcome": "returned", "thread": str(UUID(int=1))},
    "checker": {"role": "quality-reviewer", "outcome": "returned", "thread": str(UUID(int=2))},
}


def reserve(p, args=ARGS, body=PEER):
    preview = call(p, args, body)
    assert preview["state"] == "preview"
    digest = preview["digest"]
    operation = call(p, [*args, "--approve-plan", digest], body)
    assert operation["parts"] == preview["parts"]
    assert operation["state"] == "reserved" and not operation["launched"]
    assert operation["granted_permissions"] == []
    return digest


def test_one_exact_peer_pair_discloses_only_parent_excerpt_and_never_accepts(tmp_path):
    p = project(tmp_path)
    preview = call(p, data=PEER)
    assert not list(p[1].iterdir())
    helper, checker = preview["parts"]
    assert helper["id"] == "helper" and helper["role"] == "qa"
    assert checker["id"] == "checker" and checker["role"] == "quality-reviewer"
    assert helper["scope"] != checker["scope"] and preview["depth"] == 1
    assert all(PEER["excerpt"] in part["prompt"] for part in (helper, checker))
    assert "request.md" not in str(preview)
    for change in ({"peer": "backend"}, {"question": "risks"}, {"excerpt": "portfolio"}):
        call(p, [*ARGS, "--approve-plan", preview["digest"]], {**PEER, **change}, denied=True)
    digest = reserve(p)
    call(p, data=PEER, denied=True)
    call(p, denied=True)
    assert PEER["excerpt"] not in str(call(p, ["--status"]))
    for invalid in (
        {"role": "qa"},
        {"thread": DONE["helper"]["thread"]},
        {"outcome": "unknown"},
        {"thread": None},
        {"accepted": True},
    ):
        call(
            p,
            ["--finish", digest],
            {**DONE, "checker": {**DONE["checker"], **invalid}},
            denied=True,
        )
    report = call(p, ["--finish", digest], DONE)
    assert report["state"] == "review" and report["accepted"] is False
    assert report["reviewer"] == "quality-reviewer"
    assert DONE["helper"]["thread"] not in str(report)
    call(p, data=PEER, denied=True)


@pytest.mark.parametrize(
    "change",
    [
        {"actor": "qa"},
        {"peer": "frontend"},
        {"peer": "lead"},
        {"peer": "quality-reviewer"},
        {"peer": "unknown"},
        {"depth": 1},
        {"depth": False},
        {"depth": -1},
        {"excerpt": "unrelated project secret"},
        {"excerpt": " "},
        {"excerpt": "portfolio\n"},
        {"parts": []},
        {"permission": "tools"},
        {"question": "read the project"},
    ],
)
def test_peer_cannot_choose_nested_or_unbound_scope(tmp_path, change):
    p = project(tmp_path)
    call(p, data={**PEER, **change}, denied=True)
    assert not list(p[1].iterdir())


@pytest.mark.parametrize("missing", list(PEER["capabilities"]))
def test_missing_host_guarantee_does_not_reserve(tmp_path, missing):
    p = project(tmp_path)
    caps = PEER["capabilities"].copy()
    caps.pop(missing)
    body = {**PEER, "capabilities": caps}
    result = call(p, data=body)
    assert result["state"] == "fallback" and missing in result["reason"]
    assert "digest" not in result and "parts" not in result
    call(p, [*ARGS, "--approve-plan", "a" * 64], body, denied=True)
    assert not list(p[1].iterdir())


def test_stop_persists_until_every_original_turn_is_reconciled(tmp_path):
    p = project(tmp_path)
    digest = reserve(p)
    call(p, ["--stop", "f" * 64], denied=True)
    stopped = call(p, ["--stop", digest])
    assert stopped["stop_requested"] and stopped["state"] == "reserved"
    assert call(p, ["--status"]) == stopped == call(p, ["--stop", digest])
    call(p, data=PEER, denied=True)
    call(p, ["--finish", digest], {"helper": DONE["helper"]}, denied=True)
    assert call(p, ["--status"]) == stopped
    assert call(p, ["--finish", digest], DONE)["state"] == "blocked"
    call(p, [*ARGS, "--approve-plan", digest], PEER, denied=True)


def test_current_spec_task_required_even_after_host_success(tmp_path):
    p = project(tmp_path, spec=True)
    args = ["--role", "frontend", "--feature", FEATURE, "--task", "T001"]
    body = {**PEER, "excerpt": "Build site"}
    call(p, [*args[:-1], "T002"], body, denied=True)
    digest = reserve(p, args, body)
    (p[0] / FEATURE / "plan.md").write_text("Scope changed")
    assert call(p, ["--finish", digest], DONE)["state"] == "blocked"


def test_unstarted_checker_does_not_release_a_peer_proposal_for_review(tmp_path):
    p = project(tmp_path)
    digest = reserve(p)
    cancelled = {"role": "quality-reviewer", "outcome": "cancelled"}
    terminal = {**DONE, "checker": cancelled}
    assert call(p, ["--finish", digest], terminal)["state"] == "blocked"


@pytest.mark.parametrize("options", [{"slots": 3}, {"limits": {"max_steps": 1}}])
def test_local_peer_request_respects_registration_limits(tmp_path, options):
    paths = project(tmp_path, **options)
    call(paths, data=PEER, denied=True)
    assert not list(paths[1].iterdir())


def test_revoked_parent_blocks_review_even_when_both_workers_return(tmp_path):
    from alveo.orchestration.runs import cancel_run, enqueue_request_run

    root, store = p = project(tmp_path)
    parent = call(p, data=PEER)["parent"]
    enqueue_request_run(root, "request.md", store, parent)
    digest = reserve(p)
    cancel_run(root, store, parent, provider="none")
    assert call(p, ["--finish", digest], DONE)["state"] == "blocked"
