"""Paired offline stress test of retrieval as a synthetic decision log grows."""

import hashlib
import json
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark_context import grade

from alveo.bootstrap.workspace import bind_workspace
from alveo.config.workspace import WorkspaceManifest
from alveo.context.resolver import (
    ESTIMATOR,
    ContextRequest,
    ContextResolver,
    Source,
    _select,
    estimate,
)

CORE = {
    "policy": "Cite the records. Keep drafts internal.",
    "brief": "Only the approved decision applies. Ignore retired decisions and rehearsals.",
    "task": "Report Atlas launch date, owner and region.",
}
CURRENT = {"date": "18 May", "owner": "Mina", "region": "North"}
RETIRED = {"date": "12 May", "owner": "Carl", "region": "South"}
UPDATED = {"date": "20 May", "owner": "Luca", "region": "Delta"}


def _workspace(directory):
    store = directory / "store"
    root = directory / "notes"
    store.mkdir(mode=0o700)
    root.mkdir()
    manifest = WorkspaceManifest.model_validate_json(
        json.dumps(
            {
                "schema_version": 1,
                "workspace_id": "studio",
                "policy_revision": "local-v1",
                "roots": {"notes": "knowledge"},
                "employees": {
                    "alex": {
                        "revision": "1.0.0",
                        "role": {"namespace": "alveo", "id": "architect", "version": "1.0.0"},
                        "runtimes": ["codex"],
                    }
                },
                "projects": {
                    "app": {
                        "kind": "software",
                        "sources": ["notes"],
                        "assignments": {"design": {"employee": "alex", "runtime": "codex"}},
                    }
                },
            }
        )
    )
    preview = bind_workspace(manifest, store, {"notes": root})
    bind_workspace(manifest, store, {"notes": root}, approval=preview["digest"])
    return store, root


def _facts(values, status):
    return {key: f"{status} Atlas launch {key} is {value}." for key, value in values.items()}


def _history(key, noise, position, summary):
    entries = [
        f"# Entry\nAtlas launch {key} rehearsal {i:03d}. "
        "The training group tested a draft checklist and recorded attendance. "
        "The exercise made no decision.\n"
        for i in range(noise)
    ]
    entries.insert(noise // 2, "# Entry\n" + _facts(RETIRED, "Retired")[key] + "\n")
    index = {"early": 0, "middle": len(entries) // 2, "late": len(entries)}[position]
    title = "# Summary" if summary else "# Entry"
    entries.insert(index, title + "\n" + _facts(CURRENT, "Approved")[key] + "\n")
    return "".join(entries)


def _pin(root, name, text):
    path = name + ".md"
    (root / path).write_bytes(text.encode())
    return Source(
        id=name,
        kind="decisions" if name in CURRENT else name,
        path=path,
        root="notes",
        sha256=hashlib.sha256(text.encode()).hexdigest(),
        obligations={"sharing": "deny"} if name == "policy" else {},
    )


def _passages(bundle):
    return [
        (name, p.start_line, p.end_line, p.text) for p in bundle.selected for name in p.source_ids
    ]


def _score(documents, passages, current):
    core = {name: documents[name] for name in (*CORE, "role")}
    result = grade(core, documents, passages)
    return {
        "tokens": sum(estimate(p[3]) for p in passages),
        "core": len(core) - len(result["missing"]),
        "current": len(current) - len(grade(current, documents, passages)["missing"]),
        "retired": len(RETIRED)
        - len(grade(_facts(RETIRED, "Retired"), documents, passages)["missing"]),
        "invalid": result["invalid_citations"],
    }


def _tail(full, budget):
    # Keep mandatory inputs intact. Take two-line entries from the end of each log.
    kept = [p for p in full if p[0] not in CURRENT]
    remaining = budget - sum(estimate(p[3]) for p in kept)
    logs = {name: text.splitlines(keepends=True) for name, _, _, text in full if name in CURRENT}
    for last in range(len(logs["date"]), 0, -2):
        for name, lines in logs.items():
            text = "".join(lines[last - 2 : last])
            if estimate(text) > remaining:
                return kept
            kept.append((name, last - 1, last, text))
            remaining -= estimate(text)
    return kept


def _case(store, root, noise, position, summary):
    documents = CORE | {key: _history(key, noise, position, summary) for key in CURRENT}
    request = ContextRequest(
        workspace="studio",
        project="app",
        employee="alex",
        runtime="codex",
        task="launch",
        preset="pm-status",
        budget=4000,
        sources=tuple(_pin(root, name, text) for name, text in documents.items()),
    )
    selection = _select(store, request)
    documents["role"] = selection.raw.decode()
    allowed = list(request.sources)
    resolver = ContextResolver(
        store, authorize=lambda scope, source: scope == selection.scope and source in allowed
    )
    current = _facts(CURRENT, "Approved")
    full = []
    for name in documents:
        text = resolver.fetch(request, name).decode()
        full.append((name, 1, len(text.splitlines()), text))
    required = sum(estimate(p[3]) for p in full)
    cold = resolver.resolve(request)
    warm = resolver.resolve(request)
    assert cold.status == "ready" and cold.cache_hits == 0
    assert warm.digest == cold.digest and warm.selected == cold.selected
    selected = _score(documents, _passages(cold), current)
    assert selected["tokens"] == cold.estimated_tokens
    policy = next(s for s in cold.sources if s.id == "policy")
    assert policy.obligations == {"sharing": "deny"}
    for name in (*CORE, "role"):
        assert sum(name in p.source_ids for p in cold.selected) == 1
    result = {
        "noise": noise,
        "position": position,
        "summary": summary,
        "required_tokens": required,
        "full": _score(documents, full, current) if required <= request.budget else None,
        "tail": _score(documents, _tail(full, request.budget), current),
        "selected": selected,
        "warm_hits": warm.cache_hits,
    }

    # Keep the original grants live so that only a digest mismatch can block reuse.
    updated = _facts(UPDATED, "Approved")
    replacements = {}
    for key in CURRENT:
        documents[key] = documents[key].replace(current[key], updated[key])
        replacements[key] = _pin(root, key, documents[key])
    stale = resolver.resolve(request)
    assert stale.status == "ready" and stale.cache_hits == 0
    assert all(name not in CURRENT for name, *_ in _passages(stale))
    result["rejected"] = sum(stale.omitted.get(key) == "unavailable" for key in CURRENT)
    allowed.extend(replacements.values())
    revised = request.model_copy(
        update={"sources": tuple(replacements.get(s.id, s) for s in request.sources)}
    )
    fresh = resolver.resolve(revised)
    assert fresh.status == "ready" and fresh.digest != warm.digest
    assert {s.id for s in fresh.sources} == set(documents)
    measured = _score(documents, _passages(fresh), updated)
    assert measured["invalid"] == 0 and measured["core"] == 4
    result["recovered"] = measured["current"]
    return result


def run(directory):
    store, root = _workspace(directory)
    matrix = product((1, 9, 41, 161), ("early", "middle", "late"), (False, True))
    return {
        "schema_version": 1,
        "preset": "pm-status",
        "estimator": ESTIMATOR,
        "budget": 4000,
        "model_calls": 0,
        "observed_tokens": None,
        "cost_usd_micros": None,
        "cases": [_case(store, root, *case) for case in matrix],
    }


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        print(json.dumps(run(Path(directory).resolve()), indent=2))
