"""Offline checks for what the licensed deployment readback may attest."""

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest
from alveo.orchestration.runs import enqueue_run, plan_run
from alveo.providers.runtimes.openbot import RunRef
from alveo.server.auth import Confirmation, ProjectConfig, SidecarConfig, TokenConfig, bind_projects
from alveo.server.reviews import DeferredPlan, Resume, ReviewHistory, Reviews
from alveo.storage import LocalEventStore, supports_fixed_wal


@pytest.fixture
def live(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3]))
    from tests.live.sidecar import test_openbot

    return test_openbot


@pytest.fixture
def config(tmp_path):
    base = tmp_path.resolve()
    return SidecarConfig(
        schema_version=1,
        cursor_key_file=base / "cursor",
        projects=(
            ProjectConfig(tenant="team", project="shop", root=base / "repo", store=base / "store"),
        ),
        tokens=tuple(
            TokenConfig(
                id=name,
                token_sha256=hashlib.sha256(name.encode()).hexdigest(),
                tenant="team",
                projects=("shop",),
                role="operator",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
            for name in ("requester", "reviewer")
        ),
    )


def test_uses_only_the_verified_sidecar_bytes(live, config, tmp_path, monkeypatch):
    path = tmp_path.resolve() / "sidecar.json"
    path.touch(mode=0o600)
    data = config.model_dump_json().encode()
    path.write_bytes(data)
    original = live._read_private

    def replace_after_read(path, limit):
        raw = original(path, limit)
        path.write_text("{}")
        return raw

    monkeypatch.setattr(live, "_read_private", replace_after_read)
    assert live._verified_config(path, hashlib.sha256(data).hexdigest()) == config
    assert path.read_text() == "{}"


def test_rejects_duplicate_configuration_keys_even_with_matching_digest(live, config, tmp_path):
    path = tmp_path.resolve() / "sidecar.json"
    path.touch(mode=0o600)
    data = b'{"schema_version":1,' + config.model_dump_json().encode()[1:]
    path.write_bytes(data)
    with pytest.raises(ValueError):
        live._verified_config(path, hashlib.sha256(data).hexdigest())


@pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
@pytest.mark.parametrize(
    "case", ["resumed", "rejected", "early", "foreign", "rejected-but-enqueued"]
)
def test_observation_requires_ordered_matching_reviewer_effect(live, config, case):
    root, directory = config.projects[0].root, config.projects[0].store
    feature = "specs/001-shop"
    directory.mkdir(mode=0o700)
    for path in (
        ".specify/memory/constitution.md",
        *(feature + "/" + name for name in ("spec.md", "plan.md", "tasks.md")),
    ):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("- [ ] T001 Confirm registration\n")
    install = compile_plan(
        BootstrapManifest.model_validate(
            {"schema_version": 1, "project": {"id": "shop", "kind": "software", "roots": ["."]}}
        ),
        root,
    )
    apply_plan(install, str(install.to_dict()["digest"]))
    project = bind_projects(config)["team", "shop"]
    requester, reviewer = (Reviews(project, token, config, lambda: None) for token in config.tokens)
    run = RunRef(thread_id="one", run_id=plan_run(root, feature, "T001", directory).digest)
    offer = requester.offer(
        DeferredPlan(
            feature=feature,
            task_id="T001",
            approve_plan=run.run_id,
            thread_id=run.thread_id,
            request_id="initial",
        )
    )
    if case == "early":
        enqueue_run(root, feature, "T001", directory, run.run_id, actor_id="sidecar.reviewer")
    rejected = case.startswith("rejected")
    decision = reviewer.decide(
        run.run_id,
        Confirmation(
            approval_id=offer.approval_id,
            confirm_plan=run.run_id,
            decision="reject" if rejected else "approve",
        ),
    )
    if case == "resumed":
        requester.resume(
            run.run_id, Resume(approval_id=decision.approval_id, decision_id=decision.decision_id)
        )
    if case in ("foreign", "rejected-but-enqueued"):
        enqueue_run(root, feature, "T001", directory, run.run_id)
    args = (
        ReviewHistory(project),
        LocalEventStore(directory, create=False),
        run,
        "rejected" if rejected else "planned",
    )
    if case in ("resumed", "rejected"):
        assert live._verified_review(*args) == offer.approval_id
    else:
        with pytest.raises(ValueError):
            live._verified_review(*args)
