"""Measure paired cold retrieval on pinned synthetic inputs. No provider or network."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

from alveo.bootstrap.workspace import bind_workspace
from alveo.config.workspace import WorkspaceManifest
from alveo.context.resolver import (
    ESTIMATOR,
    PRESETS,
    ContextRequest,
    ContextResolver,
    Source,
    _select,
    estimate,
)
from alveo.knowledge.provenance import ArtifactReader
from alveo.knowledge.usage import metrics


def grade(expected, documents, passages):
    covered = set()
    invalid = 0
    for name, first, last, text in passages:
        lines = documents.get(name, "").splitlines(keepends=True)
        if not (1 <= first <= last <= len(lines)) or "".join(lines[first - 1 : last]) != text:
            invalid += 1
        elif name in expected and expected[name] in text:
            covered.add(name)
    return {
        "constraints": len(expected),
        "missing": sorted(set(expected) - covered),
        "completeness": len(covered) / len(expected),
        "invalid_citations": invalid,
        "source_accuracy": 1 - invalid / len(passages) if passages else None,
    }


def _measure(request, resolver, documents, expected, baseline):
    counts = Counter()
    read = ArtifactReader.read_current

    def counted(reader, ref):
        counts[ref.artifact.path] += 1
        return read(reader, ref)

    with patch.object(ArtifactReader, "read_current", counted):
        start = perf_counter_ns()
        if baseline:
            passages = []
            seen = set()
            tokens = 0
            for name in documents:
                text = resolver.fetch(request, name).decode()
                if text in seen:
                    continue
                seen.add(text)
                tokens += estimate(text)
                if tokens > request.budget:
                    raise ValueError("Full baseline must fit the identical budget.")
                passages.append((name, 1, len(text.splitlines()), text))
            elapsed = perf_counter_ns() - start
        else:
            bundle = resolver.resolve(request)
            elapsed = perf_counter_ns() - start
            tokens = metrics(bundle)["estimate"]["initial_tokens"]
            passages = [
                (name, p.start_line, p.end_line, p.text)
                for p in bundle.selected
                for name in p.source_ids
            ]
    return {
        "estimated_tokens": tokens,
        "assembly_ns": elapsed,
        "model_calls": 0,
        "cost_usd_micros": None,
        "observed_tokens": None,
        "document_reads": counts.total(),
        "repeated_reads": counts.total() - len(counts),
        "citations": [list(p[:3]) for p in passages],
        "quality": grade(expected, documents, passages),
    }


def _case(store, root, preset, case):
    documents = {
        "policy": "Cite original sources. Do not publish private drafts.",
        "brief": "Atlas is a local service for independent teams.",
        "task": case["task"],
    }
    expected = documents.copy()
    assert set(case["facts"]) == set(PRESETS[preset])
    for name, (fact, heading, history) in case["facts"].items():
        documents[name] = f"# Summary\n{fact}\n\n# {heading}\n{history}\n"
        expected[name] = fact
    sources = []
    for name, text in documents.items():
        path = name + ".md"
        (root / path).write_bytes(text.encode())
        sources.append(
            Source(
                id=name,
                kind=name,
                path=path,
                root="notes",
                sha256=hashlib.sha256(text.encode()).hexdigest(),
            )
        )
    request = ContextRequest(
        task=preset,
        preset=preset,
        budget=4000,
        workspace="studio",
        project="app",
        employee="alex",
        runtime="codex",
        sources=tuple(sources),
    )
    selection = _select(store, request)
    documents["role"] = expected["role"] = selection.raw.decode()
    resolver = ContextResolver(
        store,
        authorize=lambda current, item: current == selection.scope and item in request.sources,
    )
    baseline = _measure(request, resolver, documents, expected, True)
    selected = _measure(request, resolver, documents, expected, False)
    return {
        "preset": preset,
        "budget": request.budget,
        "sha256": {s.id: s.sha256 for s in (*sources, selection.role)},
        "baseline": baseline,
        "selected": selected,
        "reduction": 1 - selected["estimated_tokens"] / baseline["estimated_tokens"],
    }


def run(directory):
    store = directory / "store"
    store.mkdir(mode=0o700)
    root = directory / "notes"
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
    roots = {"notes": root}
    pin = bind_workspace(manifest, store, roots)
    bind_workspace(manifest, store, roots, approval=pin["digest"])
    data = Path(__file__).parents[1] / "fixtures/context_benchmark.json"
    pairs = [_case(store, root, key, case) for key, case in json.loads(data.read_bytes()).items()]
    return {
        "schema_version": 1,
        "estimator": ESTIMATOR,
        "baseline": "all authorized full documents once, same budget",
        "pairs": pairs,
        "median_reduction": median(pair["reduction"] for pair in pairs),
    }


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        print(json.dumps(run(Path(directory).resolve()), indent=2))
