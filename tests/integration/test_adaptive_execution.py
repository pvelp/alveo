"""Check local authorship recommendations independently of host permissions."""

import pytest
from test_balanced import REQUEST, SOURCE, TEST, call, configured, order

from alveo.orchestration.chat_strategy import local_author_eligible, select
from alveo.providers.runtimes.chat_code import Scope


def test_guided_cannot_acquire_balanced_extensions(tmp_path):
    p = configured(tmp_path)
    for extra in ({"coordinator_author": True}, {"mutation_checks": True}, {"repair_limit": 2}):
        call(p, {**order(p), **extra}, deny=True)


def test_local_role_is_limited_to_one_existing_source_and_read_only_tests():
    scope = Scope(editable=["app.py"], context=["test_app.py"])
    assert local_author_eligible("light", scope)
    assert not local_author_eligible("full", scope)
    assert not local_author_eligible("light", Scope(editable=["app.py", "test_app.py"]))
    assert not local_author_eligible("light", Scope(editable=["test_app.py"], context=["app.py"]))


@pytest.mark.parametrize(
    ("objective", "eligible"),
    [
        ("Calculate the remaining word count", True),
        ("Change access rules for drafts", False),
        ("Adjust payment rounding", False),
        ("Fix it", False),
    ],
)
def test_risk_and_uncertainty_override_simple_scope(tmp_path, objective, eligible):
    p = configured(tmp_path)
    (p[0] / REQUEST).write_text(objective)
    command = {**order(p), "mode": "balanced", "assigned": {REQUEST: "backend"}}
    scope = Scope.model_validate(command["code"][REQUEST])
    plan = call(p, command)
    strategy = select(objective.encode(), scope, {"app.py": SOURCE, "test_app.py": TEST})
    assert plan["delivery"] == strategy
    assert local_author_eligible(strategy["path"], scope) is eligible
    assert not call(p)["pending"]


@pytest.mark.parametrize("path", ["tests/helpers.py", "test/factory.py", "rules_test.py"])
def test_conventional_test_helpers_stay_out_of_local_scope(path):
    scope = Scope(editable=[path], context=["test_app.py"])
    assert not local_author_eligible("light", scope)
