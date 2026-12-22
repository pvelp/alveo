"""Contract checks use only author-independent reference strings and public inputs."""

import ast
from pathlib import Path

import pytest
from multifile_026 import BASE, COUNT, GOALS, HIDDEN, REFERENCE, SCOPE, snapshot

from alveo.providers.runtimes import chat_code, code_contract


def test_independent_tasks_share_only_the_public_contract():
    scopes = [chat_code.Scope.model_validate(value) for value in SCOPE.values()]
    chat_code.disjoint(scopes)
    assert set(snapshot("T001")) & set(snapshot("T002")) == {"parcel.py"}
    assert len(BASE) == 7
    assert len(REFERENCE) == 4
    assert set(BASE).isdisjoint(HIDDEN)
    assert set(REFERENCE) == {path for scope in scopes for path in scope.editable}
    for path, content in REFERENCE.items():
        assert content != BASE[path]
    for path, text in (BASE | REFERENCE | HIDDEN).items():
        if Path(path).stem.startswith("test_"):
            methods = [n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef)]
            assert len(methods) == COUNT
        compile(text, path, "exec")


@pytest.mark.parametrize("task", ["T001", "T002"])
def test_prompt_excludes_oracles(task):
    files = snapshot(task)
    scope = chat_code.Scope.model_validate(SCOPE[task])
    prompt = code_contract.change_prompt(GOALS[task].encode(), files, scope.targets, "unittest")
    assert len(scope.targets) == 2 and len(scope.context) == 2
    assert all(text.encode() not in prompt for text in REFERENCE.values())
    assert b"test_hidden" not in prompt
    assert all(name.encode() in prompt for name in files)
    assert all(name.encode() not in prompt for name in set(BASE) - files.keys())


def test_task_text_forms_one_parallel_wave():
    from alveo.orchestration.batch_selection import _ready

    tasks = "".join(f"- [ ] {task} [P] {goal}\n" for task, goal in GOALS.items())
    assert _ready(tasks).keys() == GOALS.keys()
