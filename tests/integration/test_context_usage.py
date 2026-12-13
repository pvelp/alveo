import json

import pytest
from test_workspace_context import add, bind, extend
from test_workspace_context import setup as setup
from typer.testing import CliRunner

from alveo.cli import app


def test_measurements_are_separate_and_scope_bound(setup, tmp_path):
    resolver, request, _, store, root = setup
    path = tmp_path / "request.json"
    request = extend(request, add(root, "second", "brief-copy", "Accounts"))
    path.write_text(request.model_dump_json())
    args = ["knowledge", "context", str(path), "--store", str(store)]

    def invoke(*extra, code=0):
        result = CliRunner().invoke(app, [*args, *extra])
        assert result.exit_code == code, (result.output, result.exception)
        return json.loads(result.stdout) if not code else result.output

    preview = invoke()
    assert "fragments" not in preview and "Never ship" not in str(preview)
    reviewed = ("--reviewed", preview["digest"])
    summary = invoke(*reviewed)
    assert summary["scope"]["project"] == "app" and summary["duplicates"] == 1
    assert summary["scope"]["employee"] == "alex" and summary["scope"]["runtime"] == "codex"
    assert summary["estimate"]["initial_tokens"] > 0 and summary["estimate"]["method"].endswith(
        "v1"
    )
    assert summary["observed"]["input_tokens"] is None
    assert "Never ship" not in str(summary)
    assert "Never ship" in str(invoke(*reviewed, "--include-text"))
    assert invoke(*reviewed, "--source", "brief")["text"] == "Accounts"
    usage = tmp_path / "usage.json"
    report = {
        "schema_version": 1,
        "context_sha256": summary["context_sha256"],
        "adapter": "codex",
        "input_tokens": 0,
        "output_tokens": 7,
        "cached_input_tokens": 0,
        "credits_micros": 0,
    }
    usage.write_text(json.dumps(report))

    def observe():
        return invoke(*reviewed, "--report", str(usage))

    first = observe()
    assert first["observed"]["input_tokens"] == first["observed"]["credits_micros"] == 0
    assert first["observed"]["output_tokens"] == 7 and first["observed"]["cost_usd_micros"] is None
    assert first["estimate"] == summary["estimate"] and first["fragments"] == summary["fragments"]
    for field, value in [
        ("input_tokens", True),
        ("output_tokens", -1),
        ("context_sha256", "b" * 64),
        ("adapter", "claude-code"),
    ]:
        usage.write_text(json.dumps(report | {field: value}))
        invoke(*reviewed, "--report", str(usage), code=2)
    bind(store, root, policy_revision="revised")
    invoke(*reviewed, code=2)


def test_metrics_cache_and_denied_sources(setup):
    from alveo.knowledge.usage import metrics

    resolver, request, denied, *_ = setup
    denied.add("extra")
    report = metrics(resolver.resolve(request))
    assert "extra" not in report["selected"] and "extra" in report["skipped"]
    denied.clear()
    cold = metrics(resolver.resolve(request))
    warm = metrics(resolver.resolve(request))
    assert warm["cache_hits"] > 0
    assert warm["context_sha256"] == cold["context_sha256"] != report["context_sha256"]
    assert warm["estimate"] == cold["estimate"]
    assert warm["assembly_ns"] >= 0
    denied.add("rules")
    with pytest.raises(ValueError):
        metrics(resolver.resolve(request))
