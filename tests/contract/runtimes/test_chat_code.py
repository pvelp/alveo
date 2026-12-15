"""The persistent chat bridge uses the same restricted Python contract as delivery."""

import json
from pathlib import Path

import pytest

from alveo.providers.runtimes.chat_code import Scope, combine, disjoint, repair_prompt, snapshot


def test_snapshot_only_reads_named_files_and_reserves_absent_paths(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_bytes(b"x = 1\r\n")
    (tmp_path / "test_app.py").write_text("assert True")
    (tmp_path / "other.py").write_text("password='private'")
    scope = Scope(editable=["app.py"], create=["lib/new.py"], context=["test_app.py"])
    assert scope.targets == ("app.py", "lib/new.py")
    assert snapshot(tmp_path, scope) == {"app.py": "x = 1\r\n", "test_app.py": "assert True"}
    assert not (tmp_path / "lib").exists()
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib/new.py").touch()
    with pytest.raises(ValueError):
        snapshot(tmp_path, scope)


def test_snapshot_refuses_linked_or_unscreened_inputs(tmp_path: Path) -> None:
    (tmp_path / "app.py").touch()
    (tmp_path / "link.py").symlink_to("app.py")
    (tmp_path / "private.py").write_text("password = 'do-not-repeat'")
    (tmp_path / "alias").symlink_to(tmp_path)
    for path in ("missing.py", "link.py", "private.py"):
        with pytest.raises(ValueError) as error:
            snapshot(tmp_path, Scope(create=["new.py"], context=[path]))
        assert "do-not-repeat" not in str(error.value)
    with pytest.raises(ValueError):
        snapshot(tmp_path / "alias", Scope(editable=["app.py"]))


@pytest.mark.parametrize(
    "values",
    [
        {"context": ["app.py"]},
        {"editable": ["app.py"], "context": ["App.py"]},
        {"create": ["app.py"], "editable": ["app.py"]},
        {"create": ["../app.py"]},
        {"create": ["app.py"], "context": ["keys.py"]},
        {"editable": ["app.py"], "profile": "pytest"},
        {"create": ["app.py"], "reviewer": "developer"},
    ],
)
def test_empty_ambiguous_or_expanded_scope_is_invalid(values: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        Scope.model_validate(values)


def test_writes_are_exclusive_even_if_omitted_from_the_proposal() -> None:
    first = Scope(editable=["app.py"], create=["new.py"], context=["test.py"])
    for other in (
        Scope(create=["App.py"]),
        Scope(editable=["test.py"]),
        Scope(create=["src.py"], context=["NEW.py"]),
    ):
        with pytest.raises(ValueError):
            disjoint([first, other])


def test_merge_keeps_shared_context_once_and_preserves_originals() -> None:
    files = {"app.py": "x = 0", "test.py": "assert True"}
    original, changes = combine(
        [
            (Scope(editable=["app.py"], context=["test.py"]), files, {"app.py": "x = 1"}),
            (
                Scope(create=["new.py"], context=["test.py"]),
                {"test.py": "assert True"},
                {"new.py": "x = 2"},
            ),
        ]
    )
    assert original == {"app.py": "x = 0", "test.py": "assert True"}
    assert changes == {"app.py": "x = 1", "new.py": "x = 2"}
    assert files["app.py"] == "x = 0"


@pytest.mark.parametrize(
    ("files", "changes"),
    [
        ({"test.py": "stale"}, {"new.py": "x = 2"}),
        ({"test.py": "", "new.py": "old"}, {"new.py": "x = 2"}),
        ({}, {"new.py": "x = 2"}),
        ({"test.py": ""}, {}),
        ({"test.py": ""}, {"test.py": "pass"}),
        ({"test.py": ""}, {"other.py": "pass"}),
        ({"test.py": ""}, {"new.py": "token = 'private'"}),
        ({"test.py": ""}, {"new.py": "界" * 8000}),
    ],
)
def test_merge_refuses_stale_foreign_missing_or_unsafe_data(
    files: dict[str, str], changes: dict[str, str]
) -> None:
    with pytest.raises(ValueError):
        combine(
            [
                (Scope(create=["app.py"], context=["test.py"]), {"test.py": ""}, {"app.py": "x"}),
                (Scope(create=["new.py"], context=["test.py"]), files, changes),
            ]
        )


def test_merge_rechecks_duplicate_scopes_and_patch_compatibility() -> None:
    item = Scope(editable=["app.py"]), {"app.py": "x"}, {"app.py": "y"}
    with pytest.raises(ValueError):
        combine([item, item])
    with pytest.raises(ValueError):
        combine([(Scope(editable=["app.py"]), {"app.py": "x"}, {"app.py": "x"})])
    with pytest.raises(ValueError):
        combine([])


FAILED: dict[str, object] = {"status": "failed", "tests": 0}
PASSED: dict[str, object] = {"status": "passed", "tests": 1}
REVIEW: dict[str, object] = {
    "verdict": "request_changes",
    "findings": [{"path": "app.py", "line": 2, "message": "Handle zero."}],
}


def repair(report: dict[str, object], review: dict[str, object] | None) -> bytes:
    return repair_prompt(
        b"Fix the calculation.",
        {"app.py": "x = 0", "test.py": "assert True"},
        Scope(editable=["app.py"], create=["new.py"], context=["test.py"]),
        {"app.py": "x = 1\ny = 1 / x"},
        report,
        review,
    )


@pytest.mark.parametrize(("report", "review"), [(FAILED, None), (PASSED, REVIEW)])
def test_repair_supplies_the_original_and_the_tested_revision_separately(
    report: dict[str, object], review: dict[str, object] | None
) -> None:
    prompt = repair(report, review)
    assert len(prompt) <= 24_000
    data = json.loads(prompt.split(b"\n", 1)[1])
    assert data["objective"] == "Fix the calculation."
    assert data["files"] == {"app.py": "x = 0", "test.py": "assert True"}
    assert data["changes"] == {"app.py": "x = 1\ny = 1 / x"}
    assert data["editable"] == ["app.py", "new.py"]
    assert data["test"] == "unittest"
    assert data["test_report"] == report
    assert data.get("review") == review


@pytest.mark.parametrize(
    ("report", "review"),
    [
        (FAILED, REVIEW),
        (PASSED, None),
        ({**PASSED, "tests": 0}, REVIEW),
        ({**FAILED, "tests": True}, None),
        ({**FAILED, "output": "private"}, None),
        (PASSED, {"verdict": "approve", "findings": []}),
        (PASSED, {"verdict": "request_changes", "findings": []}),
        (
            PASSED,
            {
                "verdict": "request_changes",
                "findings": [{"path": "app.py", "line": 3, "message": "Handle zero."}],
            },
        ),
    ],
)
def test_repair_requires_failure_or_verified_review_objection(
    report: dict[str, object], review: dict[str, object] | None
) -> None:
    with pytest.raises(ValueError):
        repair(report, review)


def test_malformed_report_never_echoes_private_diagnostics() -> None:
    with pytest.raises(ValueError) as error:
        repair({**FAILED, "do-not-repeat": "private output"}, None)
    assert "do-not-repeat" not in str(error.value)
