"""Owner-selected previews and evaluation of professional procedures."""

import base64
import hashlib
import json
from copy import deepcopy
from pathlib import Path

from alveo.bootstrap.discovery import _discovery_root, _read, _safe_relative
from alveo.bootstrap.professions import Record
from alveo.learning.evaluate import EvaluationPlan, RunObservation, compare, paired_summary


def evaluate(state: Record, req: Record) -> Record:
    """Compare reported runs. Activation still requires the separate promotion protocol."""
    role = req["role"]
    plan = EvaluationPlan.model_validate_json(json.dumps(req["plan"]))
    if (
        plan.baseline.sha256 != state["skills"][role]["sha256"]
        or plan.baseline.kind != "skill"
        or plan.candidate.kind != "skill"
    ):
        raise ValueError("Compare the current role procedure with another Skill.")
    result = compare(
        plan, [RunObservation.model_validate_json(json.dumps(row)) for row in req["observations"]]
    )
    return {
        "passed": result.passed,
        "issues": [x.code for x in result.issues],
        "comparison": paired_summary(plan, result),
        "activation": False,
        "plan": plan.sha256,
    }


def office(root: Path, state: Record, req: Record, others: Record) -> Record:
    from alveo.ui.universal_office import render

    view = deepcopy(state)
    drafts = req.get("drafts", [])
    if not isinstance(drafts, list) or any(t not in view.get("drafts", {}) for t in drafts):
        raise ValueError("Select recorded task drafts.")
    view["visible_drafts"] = drafts
    include = req.get("include", [])
    if not isinstance(include, list) or len(set(include)) != len(include) or len(include) > 20:
        raise ValueError("Choose distinct workspaces.")
    # Selection is explicit. Never follow files belonging to other workspaces.
    budget = 8 * 1024 * 1024
    for item in req.get("images", []):
        version = item["version"]
        if type(version) is not int or version < 1:
            raise ValueError("Choose a reviewed version.")
        component = view["deliverables"][item["id"]][version - 1]["components"][item["name"]]
        path = _safe_relative(component["path"])
        mime = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg"}[path.suffix.lower()]
        with _discovery_root(root) as folder:
            data = _read(folder, path, budget)
        if hashlib.sha256(data).hexdigest() != component["sha256"]:
            raise ValueError("Image changed. Review it again.")
        budget -= len(data)
        component["preview"] = f"data:image/{mime};base64," + base64.b64encode(data).decode()
    snapshots = [view]
    for uid in include:
        if uid == state["id"]:
            continue
        record = deepcopy(others[uid])
        record["name"] += " (historical snapshot)"
        record["revision"] = None
        snapshots.append(record)
    return {"html": render(snapshots)}
