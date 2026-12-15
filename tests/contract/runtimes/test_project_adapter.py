"""The project, a worker and a displaced journal cannot choose the command."""

import json
import os

import pytest

from alveo.orchestration import chat_project
from alveo.providers.runtimes.chat_code import Scope
from alveo.providers.runtimes.web_tools import IMAGE
from alveo.storage import owner_storage_location


@pytest.fixture
def config(tmp_path):
    store = tmp_path / "journal"
    store.mkdir(mode=0o700)
    path = store / "project-check.json"
    values = {
        "image": IMAGE,
        "argv": ["/usr/local/bin/node", "--test", "--test-reporter=junit", "calc.test.js"],
        "extensions": [".js"],
        "tests": ["calc.test.js"],
    }
    path.write_text(json.dumps(values))
    path.chmod(0o600)
    scope = Scope(profile="project", create=["calc.js"], context=["calc.test.js"])
    return path, values, scope, owner_storage_location(store)


def test_bind_bytes_and_private_inputs(config):
    path, values, scope, location = config
    review = chat_project.review(scope, location)
    assert review.plan["argv"] == values["argv"]
    assert review.plan["tests"] == scope.context
    path.write_text(json.dumps(values, indent=2))
    with pytest.raises(ValueError, match="project-check"):
        chat_project.review(scope, location, review.pin)


@pytest.mark.parametrize(
    "damage", ["mode", "link", "hardlink", "missing", "replace", "large", "duplicate", "encoding"]
)
def test_untrusted_settings(config, damage):
    path, values, scope, location = config
    if damage == "mode":
        path.chmod(0o644)
    elif damage == "link":
        path.symlink_to(path.rename(path.with_suffix(".old")))
    elif damage == "hardlink":
        os.link(path, path.with_suffix(".old"))
    elif damage == "missing":
        path.rename(path.with_suffix(".old"))
    elif damage == "replace":
        path.parent.rename(path.parent.with_suffix(".old"))
        path.parent.mkdir(mode=0o700)
        path.write_text(json.dumps(values))
        path.chmod(0o600)
    elif damage == "large":
        path.write_text(json.dumps(values) + " " * 8193)
    elif damage == "encoding":
        path.write_bytes(b"\xff")
    else:
        path.write_text('{"image":"bad",' + json.dumps(values)[1:])
    with pytest.raises(ValueError, match="project-check"):
        chat_project.review(scope, location)


@pytest.mark.parametrize(
    "changes",
    [
        {"tests": []},
        {"tests": ["calc.js"]},
        {"tests": ["calc.test.js", "calc.test.js"]},
        {"extensions": [".ts"]},
        {"extensions": ["*"]},
        {"image": "node:latest"},
        {"shell": True},
        {"argv": ["/usr/bin/node", "--password=should-not-be-printed"]},
        {"argv": []},
        {"argv": ["node"]},
        {"argv": ["/usr/bin/node", "line\nbreak"]},
    ],
)
def test_contract_denials(config, changes):
    path, values, scope, location = config
    path.write_text(json.dumps(values | changes))
    with pytest.raises(ValueError, match="project-check") as denied:
        chat_project.review(scope, location)
    assert "should-not-be-printed" not in str(denied.value)
