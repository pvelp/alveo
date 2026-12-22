"""Local assignment outcomes. No provider inference, scores or transcript access."""

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from alveo.bootstrap.start_team import _binding
from alveo.orchestration.chat_delivery import _practices, replay
from alveo.orchestration.chat_events import chat_history
from alveo.orchestration.chat_protocol import CodePin
from alveo.orchestration.coordinator import _results
from alveo.providers.specs.speckit import list_speckit_tasks


@dataclass
class _Sample:
    role: str
    kind: str
    outcome: str
    pin: CodePin | None
    repairs: int = 0
    checks: Counter[str] = field(default_factory=Counter)


def _guidance(pin: CodePin | None, role: str) -> tuple[str, ...]:
    # The receipt binds the author and reviewer guidance, not actual skill use.
    if role != "coordinator" and pin and pin.focus and pin.practices:
        try:
            if _practices(pin.focus, pin.author) == pin.practices:
                return _binding(pin.focus, role)[0]
        except (OSError, ValueError):
            pass
    return ()


def quality(root: Path, store: Path, feature: str | None) -> dict[str, Any]:
    with chat_history(root, store) as log:
        if feature is not None:
            list_speckit_tasks(log.project.root, feature)
        board = replay(log)
        states: dict[str, str] = {}
        _results(log, store, board, [], outcomes=states)
        pending = sum(
            bool(job.task) and (feature is None or job.feature == feature)
            for job in board.pending.values()
        )
        samples: dict[str, _Sample] = {}
        roots: dict[str, str] = {}
        for record in board.results:
            if not record["task"] or (feature is not None and record["feature"] != feature):
                continue
            token = str(record["token"])
            if token in roots or record["state"] == "not-sent":
                continue
            pin = CodePin.model_validate(record["code"]) if record["code"] else None
            role = "coordinator" if record["thread"] == board.coordinator else str(record["role"])
            recorded = str(record["state"])
            outcome = states.get(token, "superseded" if recorded == "review" else recorded)
            if pin and pin.stage == "repair":
                if not pin.previous or pin.previous not in roots:
                    raise ValueError("Check the original repair receipt.")
                roots[token] = roots[pin.previous]
                sample = samples[roots[token]]
                sample.repairs += 1
                sample.outcome = outcome
            else:
                roots[token] = token
                kind = "text" if not pin else "review" if pin.stage == "review" else "code"
                sample = samples[token] = _Sample(role, kind, outcome, pin)
            attempt = board.attempts.get(token)
            if attempt and attempt.test and attempt.test.state in ("passed", "failed"):
                sample.checks[attempt.test.state] += 1
            if attempt and attempt.replacement and token not in states:
                sample.outcome = "superseded"

    grouped: dict[tuple[str, str, tuple[str, ...]], list[_Sample]] = {}
    for sample in samples.values():
        key = sample.role, sample.kind, _guidance(sample.pin, sample.role)
        grouped.setdefault(key, []).append(sample)
    rows = []
    for (role, kind, guidance), entries in sorted(grouped.items()):
        checks: Counter[str] = Counter()
        for entry in entries:
            checks.update(entry.checks)
        rows.append(
            {
                "role": role,
                "type": kind,
                "model": None,
                "guidance": list(guidance) or None,
                "samples": len(entries),
                "outcomes": dict(Counter(e.outcome for e in entries)),
                "repairs": sum(e.repairs for e in entries) if kind == "code" else None,
                "checks": dict(checks) or None,
            }
        )
    return {"groups": rows, "pending": pending}


def describe(report: dict[str, Any]) -> str:
    lines = [f"Recorded assignments · {report['pending']} pending · no rankings"]
    for row in report["groups"]:
        guidance = ", ".join(row["guidance"] or ["unknown"])
        outcomes = ", ".join(f"{n} {name}" for name, n in sorted(row["outcomes"].items()))
        lines.append(f"{row['role']} · {row['type']} · n={row['samples']} · {outcomes}")
        lines.append(f"  model unknown · guidance {guidance}")
        if row["type"] == "code":
            checks = ", ".join(f"{n} {k}" for k, n in sorted((row["checks"] or {}).items()))
            lines.append(f"  repairs {row['repairs']} · checks {checks or 'unknown'}")
    return "\n".join(lines)
