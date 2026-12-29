"""Private formatting proposals from owner-selected examples. No Skill issuance."""

from unicodedata import normalize

from alveo.bootstrap.professions import _METHODS, _TOOLS, Record, digest, key, line
from alveo.bootstrap.role_library import playbook
from alveo.bootstrap.universal import _find
from alveo.learning.sanitize import _screen
from alveo.orchestration.employee_profile import assignment

_LABELS = {
    name.casefold(): name
    for name in (
        "Title Description Source Date Price Currency Expiry Supplier Destination "
        "SKU Capacity Dimensions Stock Cue Timing Duration Rights Channel Audience "
        "Goal Input Steps Output Result Evidence Owner Deadline Action Status Check"
    ).split()
}


def _sample(text: str) -> dict[str, str]:
    """Parse the example in memory. Only the canonical labels enter the recipe."""
    text = normalize("NFKC", line(text))
    if _screen(text, set(), vocabulary=False) - {"unrecognized-text"}:
        raise ValueError("Provide a safe fictional example without personal information.")
    fields: dict[str, str] = {}
    for entry in text.split(";"):
        label, _, value = entry.partition(":")
        name = _LABELS.get(label.strip().casefold())
        if not name or name in fields or not value.strip() or len(fields) >= 12:
            raise ValueError("Use distinct supported fields such as Price: 40 USD; Expiry: Friday.")
        fields[name] = " ".join(line(value).split())
    return fields


def _case(workspace: str, sample: dict[str, str]) -> str:
    """Changing field order, case or spacing does not create an unseen case."""
    return digest([workspace, {k: v.casefold() for k, v in sample.items()}])


def _recipe(fields: list[str]) -> Record:
    if (
        not 2 <= len(fields) <= 12
        or len(set(fields)) != len(fields)
        or any(name not in _LABELS.values() for name in fields)
    ):
        raise ValueError("Provide at least two distinct supported fields.")
    return dict(
        procedure="Read the approved source. Copy these fields in order, once each: "
        + ", ".join(fields)
        + ". Flag missing values for review.",
        checks=[f"{name} matches the expected value." for name in fields]
        + ["Only the required fields appear, in order."],
    )


def _baseline(role: str, skill: Record) -> str:
    """Recheck the installed guidance without running availability probes."""
    origin = skill.get("origin")
    if origin == "alveo/professions" and role in _METHODS:
        method, tool = _METHODS[role], _TOOLS.get(role)
        if skill.get("procedure") == method and skill.get("tool") == tool:
            return digest([role, method, tool])
    if origin == "alveo/role-library":
        book = playbook(role)
        if skill.get("procedure") == book["procedure"] and skill.get("criteria") == " ".join(
            book["criteria"]
        ):
            return digest(book)
    if origin == "owner":
        return digest({k: line(skill.get(k)) for k in ("duties", "limits", "criteria")})
    raise ValueError("Review updated professional guidance before teaching.")


def _proposal(state: Record, name: str, role: str, fields: list[str], source: str) -> Record:
    person = _find(state["employees"], role, "role")
    _find(state["employees"], person["id"])
    project = person["department"]
    skill = state["skills"].get(role)
    if (
        state.get("roles", []).count(role) != 1
        or person.get("assignable", True) is not True
        or "progress" in state
        or _find(state["projects"], project)["status"] != "open"
        or not skill
        or skill.get("sha256") != _baseline(role, skill)
        or not skill.get("version")
    ):
        raise ValueError("Select an assigned professional with a current procedure.")
    proposal = dict(
        id=name,
        workspace=state["id"],
        role=role,
        assignment=assignment(state, person, project),
        baseline_sha256=skill["sha256"],
        baseline_version=skill["version"],
        fields=fields,
        example_sha256=source,
    )
    pin = digest(["teaching-v1", proposal, skill, _recipe(fields)])
    return dict(proposal, candidate_sha256=pin)


def _compare(state: Record, row: Record, req: Record) -> Record:
    expected = _sample(req["expected"])
    if list(expected) != row["fields"]:
        raise ValueError("Provide the expected values in the taught field order.")
    case = _case(state["id"], expected)
    if any(t["case"] == case for t in row["trials"]):
        raise ValueError("Choose a new held-out example.")
    trial = dict(
        case=case,
        baseline_sha256=row["baseline_sha256"],
        candidate_sha256=row["candidate_sha256"],
        observations_sha256=digest([state["id"], req]),
    )
    for side in ("baseline", "candidate"):
        observed = _sample(req[side])
        if row["example_sha256"] in (case, _case(state["id"], observed)):
            raise ValueError("Keep the worked example separate from the held-out comparison.")
        trial[side] = [observed.get(k) == v for k, v in expected.items()] + [
            list(observed) == list(expected)
        ]
    return dict(trial, receipt=digest(trial))


def _current(state: Record, name: str, row: Record) -> Record | None:
    """Check both version pins before counting any reported checks."""
    proposal = _proposal(state, name, row["role"], row["fields"], row["example_sha256"])
    trials = row.get("trials")
    if not isinstance(trials, list) or len(trials) > 100 or row != dict(proposal, trials=trials):
        raise ValueError("The assignment or proposed procedure changed.")
    if not trials:
        return None
    counts = {"baseline": 0, "candidate": 0}
    checks = len(row["fields"]) + 1
    seen = {row["example_sha256"]}
    for trial in trials:
        if (
            trial["case"] in seen
            or trial["baseline_sha256"] != row["baseline_sha256"]
            or trial["candidate_sha256"] != row["candidate_sha256"]
            or trial["receipt"] != digest({k: v for k, v in trial.items() if k != "receipt"})
        ):
            raise ValueError("Review the original held-out comparison.")
        seen.add(trial["case"])
        for side in counts:
            results = trial[side]
            if len(results) != checks or not all(type(v) is bool for v in results):
                raise ValueError("Missing or invalid practice result.")
            counts[side] += sum(results)
    return dict(
        **counts,
        total=checks * len(trials),
        cases=len(trials),
        evidence="owner-reported",
        baseline_sha256=row["baseline_sha256"],
        candidate_sha256=row["candidate_sha256"],
    )


def teaching_view(state: Record) -> list[Record]:
    """Rebuild the inert proposal from supported labels, without parsing project notes."""
    items = []
    for name, row in state.get("teaching", {}).items():
        if not isinstance(row, dict) or row.get("workspace") != state["id"]:
            continue
        try:
            comparison = _current(state, name, row)
            status = "compared" if comparison else "untested"
            recipe = _recipe(row["fields"])
            pins = {k: row[k] for k in ("baseline_sha256", "baseline_version", "candidate_sha256")}
        except (ValueError, KeyError, TypeError):
            comparison = None
            status = "stale"
            pins = {}
            recipe = dict(procedure="Review the assignment and create a new proposal.", checks=[])
        items.append(
            dict(
                id=name,
                role=row.get("role"),
                status=status,
                promotion_eligible=False,
                comparison=comparison,
                **pins,
                **recipe,
            )
        )
    return items


def teaching_action(state: Record, req: Record) -> Record:
    """Stage a private proposal on the caller's workspace transaction snapshot."""
    if (
        req.get("action") != "office-plan"
        or req.get("command") not in ("teach", "practice")
        or not all(isinstance(v, str) for v in req.values())
    ):
        raise ValueError("Select one supported local teaching command.")
    fields = (
        ("role", "example") if req["command"] == "teach" else ("baseline", "candidate", "expected")
    )
    if set(req) != {"action", "command", "id", *fields}:
        raise ValueError("Check the fields of the teaching request.")
    name = key(req["id"])
    if req["command"] == "practice":
        row = state.get("teaching", {}).get(name)
        if not row:
            raise ValueError("Select an existing private proposal.")
        _current(state, name, row)
        if len(row["trials"]) >= 100:
            raise ValueError("The proposal has reached the limit of 100 practice cases.")
        trial = _compare(state, row, req)
        total = len(trial["baseline"])
        message = (
            f"Owner-reported case · {name}\n"
            f"Baseline {sum(trial['baseline'])}/{total} · "
            f"Proposal {sum(trial['candidate'])}/{total}\n"
            "Private comparison only. Independent evaluation is still required."
        )
        row["trials"].append(trial)
        return dict(title=message, recipient=row["role"])
    role = key(req["role"])
    if name in state.get("teaching", {}) or len(state.get("teaching", {})) >= 100:
        raise ValueError("Choose a new private candidate ID.")
    sample = _sample(req["example"])
    row = _proposal(state, name, role, list(sample), _case(state["id"], sample))
    recipe = _recipe(row["fields"])
    state.setdefault("teaching", {})[name] = dict(row, trials=[])
    return dict(
        title="\n".join([f"Private proposal · {name}", recipe["procedure"], *recipe["checks"]]),
        recipient=role,
    )
