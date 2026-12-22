"""Foreground notices. Only fixed labels and aggregate counts leave the observer."""

from collections import Counter
from collections.abc import Iterable, Iterator
from typing import Any

from alveo.orchestration.runs import _digest

_MESSAGES = {
    "milestone": "Milestone applied. Check the acceptance receipt.",
    "blocked": "Work needs attention. Inspect the original project before continuing.",
    "patch": "A verified patch is ready for owner review.",
    "review": "Work is ready for review.",
    "decision": "A decision is needed. Check team resume --decisions.",
}


def _attention_key(report: dict[str, Any]) -> str:
    """Track only the evidence for the current decision, independent of row order."""
    decision = report["decision"]
    action = decision["action"]
    evidence: object
    if action in ("reconcile", "inspect"):
        issues = report.get("context", [])
        pending = [
            _digest(row)
            for row in report["pending"]
            if row["state"] == "reserved"
            or report.get("watchdog", {}).get(row["role"]) in {"unknown", "overdue"}
        ]
        evidence = [
            sorted(decision["blockers"]),
            sorted(decision["signals"]),
            sorted(pending),
            sorted(map(_digest, issues)),
            report.get("context_remaining", 0),
        ]
    elif action == "patch":
        evidence = sorted(decision["patches"])
    elif action in ("test", "repair", "review", "integrate"):
        guided = sorted(
            _digest(row)
            for row in report.get("delivery", [])
            if row["mode"] == "guided" and row["state"] == action
        )
        evidence = [guided, sorted(map(_digest, report["review"])) if action == "review" else []]
    elif action == "roster":
        evidence = sorted(report["staffing"]["roles"])
    elif action == "verify":
        evidence = sorted(report["in_progress"])
    else:
        evidence = [sorted(report["ready"]), report.get("code_limit")]
    return _digest([report["feature"], action, evidence])


def notices(
    reports: Iterable[dict[str, Any]], *, quiet: bool = False
) -> Iterator[list[dict[str, object]]]:
    """Notify on entry, again after resolution, and once per new applied milestone."""
    previous: dict[str, str] = {}
    seen: Counter[str] = Counter()
    for report in reports:
        decision = report["decision"]
        action = decision["action"]
        batches = decision["checkpoints"]
        active = {}
        events = []
        completed = Counter(
            _digest([b["features"], b["tasks"], b["waves"]])
            for b in batches
            if b["wave"]
            and b["wave"] == b["waves"]
            and b["steps"] == {"applied": len(b["tasks"])}
            and (not report["feature"] or report["feature"] in b["features"])
        )
        if not quiet and completed - seen:
            events.append(
                {
                    "kind": "milestone",
                    "message": _MESSAGES["milestone"],
                    "count": (completed - seen).total(),
                }
            )
        seen |= completed
        if decision["owner_required"] and action != "done":
            blocked = action in ("reconcile", "inspect")
            kind = "blocked" if blocked else "decision"
            label = kind if blocked else action if action in ("patch", "review") else "decision"
            active[kind] = _attention_key(report)
            if previous.get(kind) != active[kind]:
                events.append({"kind": kind, "message": _MESSAGES[label], "count": 1})
        previous = active
        yield events
