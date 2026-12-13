"""Scoped code proposals and advisory review."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING

from alveo.orchestration.runs import _digest
from alveo.storage import StoredEvent

from . import code_contract as contract
from . import testbox
from ._packet_store import read_packet
from ._proposal import CODE_LIMIT
from .delivery import _history, _save

if TYPE_CHECKING:
    from .exchange import CodeScope, Exchange


@dataclass(frozen=True)
class CodeStep:
    stage: str
    scope: "CodeScope"
    files: dict[str, str]
    changes: dict[str, str]
    snapshot: str
    parent: StoredEvent
    details: dict[str, object]
    prompt: bytes
    check: Callable[[], None]

    def observe(self, task: "Exchange", answer: str) -> dict[str, str]:
        result = {}
        if self.stage == "change":
            edits = contract.parse_change(
                answer, self.files, self.scope.targets, self.scope.profile
            )
            patch = contract.make_patch(self.files, edits)
            result["patch_sha256"] = _save(task, patch)
        elif self.stage == "review":
            review = contract.parse_review(answer, self.files | self.changes)
            result["verdict"] = str(review["verdict"])
        else:
            raise ValueError("Unexpected client result.")
        result["reply_sha256"] = _save(task, answer.encode())
        return result

    def execute(self) -> dict[str, str]:
        if self.stage != "test":
            raise ValueError("Select the approved test stage.")
        report = testbox.run_tests(
            self.files | self.changes, self.scope.profile, current=self.check
        )
        return {"status": str(report["status"]), "tests": str(report["tests"])}


def _for_client(prompt: bytes, destination: str) -> bytes:
    if destination == "openbot-desktop":
        from .desktop import validate_prompt

        validate_prompt(prompt, "0" * 64)
        return prompt
    wrapped = (
        b"Set status to proposed and put the requested JSON object in summary "
        b"as an escaped JSON string. If unable, set status to blocked.\n" + prompt
    )
    if len(wrapped) > CODE_LIMIT:
        raise ValueError("Shorten the Codex request.")
    return wrapped


def prepare(
    task: "Exchange",
    ready: StoredEvent,
    objective: bytes,
    stage: str,
    fd: int,
    current: Callable[[], None],
) -> CodeStep:
    policy = task.policy
    scope = policy.code
    if scope is None or stage not in ("change", "test", "review"):
        raise ValueError("Select a code stage and a matching authorized code scope.")
    policy.require(task.plan.scope, "code-change", task.pin)
    if stage != "change":
        policy.require(task.plan.scope, "code-test", task.pin)
    if stage == "review":
        policy.require(task.plan.scope, "code-review", task.pin)
    paths = scope.editable + scope.context
    files = contract.read_sources(fd, paths, scope.create)
    profile = testbox.profile_identity(scope.profile)
    snapshot = _digest([task.pin, task.packet.digest, files, profile])
    details: dict[str, object] = {
        "stage": stage,
        "snapshot_sha256": snapshot,
        "test_profile": profile,
        "editable": scope.editable,
        "create": scope.create,
        "context": scope.context,
        "file_sha256": {path: sha256(data.encode()).hexdigest() for path, data in files.items()},
    }
    folder = task.store.location[0] / "client-replies"
    evidence: list[str] = []

    def check() -> None:
        current()
        if contract.read_sources(fd, paths, scope.create) != files:
            raise ValueError("The reviewed source files changed.")
        for digest in evidence:
            read_packet(folder, digest)

    changes: dict[str, str] = {}
    parent = ready
    prompt = b""
    if stage == "change":
        prompt = _for_client(
            contract.change_prompt(objective, files, scope.targets, scope.profile),
            policy.destination,
        )
    else:
        claim, parent, result, _ = _history(task, ready, "code-change")
        if (
            claim.get("snapshot") != snapshot
            or result.get("status") not in {"proposed", "completed"}
            or not result.get("reply_sha256")
            or not result.get("patch_sha256")
        ):
            raise ValueError("A current verified change proposal is required.")
        answer = read_packet(folder, result["reply_sha256"]).decode()
        changes = contract.parse_change(answer, files, scope.targets, scope.profile)
        patch = result["patch_sha256"]
        if read_packet(folder, patch) != contract.make_patch(files, changes):
            raise ValueError("The patch differs from the proposed changes.")
        evidence.extend((result["reply_sha256"], patch))
        details.update(
            patch=f"client-replies/task-{patch}.md",
            patch_sha256=patch,
            postimage_sha256=_digest(files | changes),
        )
        if stage == "test":
            # Reserve enough wire space for any valid test receipt before executing code.
            _for_client(
                contract.review_prompt(
                    objective, files, changes, {"status": "failed", "tests": 999999}
                ),
                policy.review_destination,
            )
        else:
            claim, parent, result, _ = _history(task, parent, "code-test")
            if (
                claim.get("snapshot") != snapshot
                or result.get("status") not in ("passed", "failed")
                or "tests" not in result
            ):
                raise ValueError("A test result for this proposal is required.")
            report: dict[str, object] = {"status": result["status"], "tests": int(result["tests"])}
            details.update(test_report=report, test_event_id=parent.event_id)
            prompt = _for_client(
                contract.review_prompt(objective, files, changes, report), policy.review_destination
            )
    return CodeStep(stage, scope, files, changes, snapshot, parent, details, prompt, check)
