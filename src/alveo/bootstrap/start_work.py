"""Small, non-authorizing view of the first deliverable in its canonical source."""

import hashlib
from pathlib import Path
from typing import Any

from alveo.bootstrap.project import _json_bytes
from alveo.bootstrap.start_idea import Proposal


def _feature(root: Path, limit: int) -> dict[str, Any]:
    from alveo.orchestration.batch_selection import dependency_groups, references
    from alveo.orchestration.coordinator_waves import forecast
    from alveo.providers.specs.speckit import _read_context

    # Only the project marker may select a feature on first use. Never guess a directory.
    try:
        context, raw = _read_context(root, None)
    except ValueError:
        return {"state": "inspect-existing"}
    revision = hashlib.sha256(_json_bytes(context.to_dict())).hexdigest()
    if not context.feature:
        return {"state": "select-feature", "revision": revision}
    if raw is None or any(path.endswith("/plan.md") for path in context.missing_artifacts):
        return {"state": "inspect-existing", "revision": revision}
    try:
        text = raw.decode("utf-8-sig")
        projection = forecast(text, set(), max(1, limit))
        groups, accepted = dependency_groups(text)
    except ValueError:
        return {"state": "inspect-existing", "revision": revision}
    # Avoid copying private summaries and criteria into a second task list.
    tasks = {name: task for group in groups for name, task in group.items()}
    path = context.feature + "/tasks.md"
    return {
        "state": "canonical",
        "source": path,
        "revision": revision,
        **projection,
        "deliverables": [
            {
                "id": name,
                "outcome": f"{path} · {name}",
                "acceptance": f"{context.feature}/spec.md · {name}",
                "after": sorted(references(tasks[name]) - accepted),
            }
            for wave in projection["waves"]
            for name in wave
        ],
    }


def first_work(
    root: Path, provider: str, docs: dict[str, Any], proposal: Proposal, limit: int
) -> dict[str, Any]:
    """Reuse the reviewed request or a Spec Kit projection, never both."""
    result: dict[str, Any] = {
        "decision": "review-setup",
        "advisory": True,
        "state": "inspect-existing",
        "source": provider if provider != "none" else "existing",
        "deliverables": [],
        "waves": [],
    }
    if provider == "spec-kit":
        result.update(_feature(root, limit))
    elif provider == "none":
        for file in docs["files"]:
            if file["path"] == "request.md":
                result["source"] = file["path"]
                if file["operation"] == "create":
                    result.update(
                        state="proposal",
                        deliverables=proposal.deliverables,
                        waves=[[step["id"]] for step in proposal.deliverables],
                    )
    return result
