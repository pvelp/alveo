"""Private per-source journals and conditional comparisons."""

from collections import Counter
from decimal import Decimal

from alveo.bootstrap.professions import Record, key, line
from alveo.bootstrap.universal import _find
from alveo.knowledge.project_brain import _date, _history
from alveo.orchestration import missions


def _identifier(value: object) -> str:
    screened = key(value)
    if screened != value:
        raise ValueError("Check the original identifier.")
    return screened


def _measurement(value: object) -> float:
    if type(value) not in (int, float):
        raise ValueError("Expected a numeric reading.")
    # Reapply mission precision limits to JSON numbers, including exponent notation.
    return missions._number(format(Decimal(str(value)), "f").removesuffix(".0"))


def _in_scope(row: Record, mission: Record) -> bool:
    return all(
        row.get(field, mission[source]) == mission[source]
        for field, source in (("workspace", "workspace"), ("project", "project"), ("mission", "id"))
    )


def _fact(state: Record, project: str, fid: str) -> Record:
    owner = _find(state["projects"], _identifier(project))
    if owner.get("workspace", state["id"]) != state["id"] or owner["status"] not in (
        "open",
        "closed",
    ):
        raise ValueError("Check the project.")
    versions = _history(state, project, fid)
    events = [
        dict(
            kind="revision",
            order=row["version"],
            version=row["version"],
            date=row["recorded"],
            detail=f"Revision {row['version']} · {row['recorded']}",
        )
        for row in versions
    ]
    return dict(
        kind="fact",
        project=project,
        id=fid,
        label=f"Fact · {project} / {fid}",
        detail=f"Recorded revisions · {len(events)}",
        events=events,
    )


def _mission(state: Record, mid: str, mission: Record) -> Record:
    project = _identifier(mission["project"])
    deadline = _date(mission["deadline"])
    today = missions._today()
    if (
        _identifier(mid) != mission["id"]
        or mission["workspace"] != state["id"]
        or _identifier(mission["role"]) != mission["role"]
        or line(mission["title"]) != mission["title"]
        or line(mission["hypothesis"]) != mission["hypothesis"]
        or not missions._current(state, mission, history=True)
        or _measurement(mission["baseline"]) == _measurement(mission["target"])
    ):
        raise ValueError("Check the mission scope and objective.")
    samples = mission["samples"]
    trials = mission["experiments"]
    counts = [trial["count"] for trial in trials]
    if (
        len(counts) > 3
        or any(type(c) is not int or not 1 <= c <= len(samples) for c in counts)
        or counts != sorted(set(counts))
        or any(
            not _in_scope(t, mission) or not _in_scope(_find(state["tasks"], t["id"]), mission)
            for t in trials
        )
    ):
        raise ValueError("Check the experiment journal.")
    accepted, review = missions._reviews(state, mission)
    if review == "blocked":
        raise ValueError("Check the experiment evidence.")

    events: list[Record] = []
    previous = None
    for index, row in enumerate(samples, 1):
        sample = _identifier(row["sample"])
        value = _measurement(row["value"])
        minutes = None if row["minutes"] is None else _measurement(row["minutes"])
        observed = _date(row["date"])
        if observed > min(today, deadline) or (previous and observed < previous):
            raise ValueError("Check the observation dates.")
        previous = observed
        when = observed.isoformat()
        if (
            set(row)
            - {
                "sample",
                "value",
                "date",
                "minutes",
                "source",
                "verified",
                "workspace",
                "project",
                "mission",
            }
            or not _in_scope(row, mission)
            or row["verified"] is not False
            or line(row["source"]) != row["source"]
            or (minutes is not None and minutes <= 0)
        ):
            raise ValueError("Check the original owner observation.")
        effort = "effort unknown" if minutes is None else f"{minutes} min"
        events.append(
            dict(
                kind="observation",
                order=len(events) + 1,
                sample=sample,
                date=when,
                value=value,
                minutes=minutes,
                verified=False,
                detail=f"{when} · {sample} · {value} · owner report, unverified · {effort}",
            )
        )
        # Only the observation count anchors a trial. No trial timestamp is stored.
        if index in counts:
            trial_number = counts.index(index) + 1
            status = "accepted" if trial_number <= accepted else "pending-review"
            events.append(
                dict(
                    kind="experiment",
                    order=len(events) + 1,
                    sample=sample,
                    date=None,
                    status=status,
                    detail=f"Experiment {trial_number} after {sample} · {status} · date unknown",
                )
            )
    detail = f"{mission['baseline']} → {mission['target']}"
    if not samples:
        detail += " · latest value and progress unknown"
    return dict(
        kind="mission",
        project=project,
        id=mid,
        label=f"Mission · {project} / {mid}",
        detail=detail,
        events=events,
    )


def _scenarios(mission: Record) -> list[Record]:
    if not mission["samples"]:
        return []
    mid = mission["id"]
    latest = mission["samples"][-1]["value"]
    target = mission["target"]
    progress = missions._progress(mission, latest)
    gap = Decimal(str(target)) - Decimal(str(latest))
    if not gap:
        return []
    rows = []
    for direction, delta in (("toward", gap / 2), ("away", -gap / 2)):
        exact = Decimal(str(latest)) + delta
        simulated = float(exact)
        if Decimal(str(simulated)) != exact:
            raise ValueError("The half step would lose precision.")
        result = missions._progress(mission, simulated)
        assumption = f"Assume a change of {delta:+f}, half the gap to {target}."
        label = "Move toward target" if direction == "toward" else "Move away from target"
        rows.append(
            dict(
                id=f"{mid}:{direction}",
                mission=mid,
                project=mission["project"],
                label=f"{mid} · {label}",
                assumption=assumption,
                latest=latest,
                target=target,
                progress=progress,
                simulated=simulated,
                simulated_progress=result,
                detail=f"{assumption} Reported {latest} ({progress:.2f}%). "
                f"Conditional result {simulated} ({result:.2f}%).",
            )
        )
    return rows


def replay(state: Record) -> Record:
    """Keep recorded order within each source. Never infer a cross-source clock."""
    histories = []
    scenarios = []
    incomplete = False
    for project, entries in state.get("facts", {}).items():
        for fid in entries:
            try:
                histories.append(_fact(state, project, fid))
            except (ValueError, KeyError, TypeError, AttributeError):
                incomplete = True

    journals = mission_journals(state)
    incomplete |= len(journals) != len(state.get("missions", {}))
    for mid, journal in journals.items():
        mission = state["missions"][mid]
        histories.append(journal)
        try:
            scenarios.extend(_scenarios(mission))
        except ValueError:
            journal["detail"] += " · insufficient precision for a comparison"
            incomplete = True
    return dict(histories=histories, scenarios=scenarios, incomplete=incomplete)


def mission_journals(state: Record) -> dict[str, Record]:
    """The same scope and uniqueness boundary applies to reporting and new work."""
    journals: dict[str, Record] = {}
    samples: Counter[str] = Counter()
    for mid, mission in state.get("missions", {}).items():
        try:
            if mission["workspace"] != state["id"]:
                continue
            samples.update(
                row["sample"] for row in mission["samples"] if isinstance(row.get("sample"), str)
            )
            journals[mid] = _mission(state, mid, mission)
        except (ValueError, KeyError, TypeError, AttributeError, ArithmeticError, IndexError):
            continue
    return {
        mid: journal
        for mid, journal in journals.items()
        if all(samples[row["sample"]] == 1 for row in state["missions"][mid]["samples"])
    }
