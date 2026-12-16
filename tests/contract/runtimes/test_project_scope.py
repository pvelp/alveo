"""Language-neutral snapshots are for one explicit, reviewed chat assignment."""

import json

import pytest

from alveo.providers.runtimes import chat_worktree, testbox
from alveo.providers.runtimes import code_contract as contract
from alveo.providers.runtimes.chat_code import Scope, combine, repair_prompt, snapshot
from alveo.providers.runtimes.exchange import CodeScope

TASK = b"Return the count."
TEST = "count_test.go"
FILES = {TEST: "package count\n", "go.mod": "module count\n"}
NEW = {"count.go": "package count\nfunc Count() int { return 1 }\n"}


def answer(changes, profile="project"):
    return json.dumps(
        {"files": [{"path": k, "content": v} for k, v in changes.items()], "test": profile}
    )


def test_project_chat_roundtrip(tmp_path):
    scope = Scope(profile="project", create=list(NEW), context=list(FILES))
    for path, content in {**FILES, "other.go": "private-unselected"}.items():
        (tmp_path / path).write_text(content)
    files = snapshot(tmp_path, scope)
    assert files == FILES
    changes = contract.parse_change(answer(NEW), files, scope.targets, "project")
    assert combine([(scope, files, changes)]) == (FILES, NEW)
    review = contract.parse_review(
        '{"verdict":"approve","findings":[]}', files | changes, profile="project"
    )
    assert review["verdict"] == "approve"
    passed = {"status": "passed", "tests": 1}
    for prompt in (
        contract.change_prompt(TASK, files, scope.targets, "project"),
        contract.review_prompt(TASK, files, changes, passed, profile="project"),
        repair_prompt(TASK, files, scope, changes, {"status": "failed", "tests": 0}, None),
    ):
        instruction, payload = prompt.split(b"\n", 1)
        assert b"read-only" in instruction and b"count.go" in instruction
        data = json.loads(payload)
        assert data["test"] == "project" and data["files"] == FILES
        assert b"private-unselected" not in prompt
    patch = contract.make_patch(files, changes, profile="project")
    assert b"new file mode 100644" in patch and b"count.go" in patch
    assert b"go.mod" not in patch and not (tmp_path / "count.go").exists()


def test_project_worktree_keeps_immutable_inputs_and_extensionless_names(tmp_path):
    store = tmp_path.resolve() / "store"
    store.mkdir(mode=0o700)
    original = {"src/Example.java": "class Example {}", "Makefile": "test:\n"}
    changes = {"src/Example.java": "class Example {int count;}"}
    tree = chat_worktree.materialize(store, "b" * 64, original, changes, profile="project")
    chat_worktree.verify(tree, original | changes, profile="project")
    assert (tree / "Makefile").read_text() == original["Makefile"]
    assert (tree.parent / "base/src/Example.java").read_text() == original["src/Example.java"]


@pytest.mark.parametrize(
    "name",
    [
        "src/Main.java",
        "src/lib.rs",
        "Cargo.toml",
        "go.mod",
        "build.gradle.kts",
        "app.mjs",
        "src/index.js",
        "lib.traits.cpp",
        "code.unfamiliar",
        "Makefile",
        "src/main",
    ],
)
def test_project_accepts_selected_visible_text(name):
    scope = Scope(profile="project", editable=[name], context=[TEST])
    edits = {name: "new"}
    files = {name: "old", TEST: "read only"}
    assert contract.parse_change(answer(edits), files, scope.targets, "project") == edits


@pytest.mark.parametrize(
    "name",
    [
        "../x.go",
        ".env",
        ".git/config",
        ".hidden/main",
        "keys",
        "data.env",
        "app.token",
        "file.secret.js",
        "netrc",
        "id_dsa",
        "client.p8",
        "config.ovpn",
        "local.pfx",
        "app.pem.old",
        "picture.png",
        "client.p12",
        "file.bin",
        "db.sqlite",
        "archive.jar",
        "con",
        "src/aux/main",
        "src/.env.go",
        "bad..js",
    ],
)
def test_reject_unsafe_names_even_in_context(name):
    with pytest.raises(ValueError):
        Scope(profile="project", create=["src/main.go"], context=[name])


@pytest.mark.parametrize("raw", [b"\x00", b"\xff", b"password = 'do-not-echo'"])
def test_nontext_and_sensitive_content_stays_local(tmp_path, raw):
    scope = Scope(profile="project", create=["main.rs"], context=["test.rs"])
    (tmp_path / "test.rs").write_bytes(raw)
    with pytest.raises(ValueError) as error:
        snapshot(tmp_path, scope)
    assert "do-not-echo" not in str(error.value)


def test_no_cross_profile_execution_or_implicit_grant():
    scope = Scope(profile="project", create=list(NEW), context=list(FILES))
    with pytest.raises(ValueError):
        CodeScope.model_validate_json(scope.model_dump_json())
    with pytest.raises(ValueError):
        testbox.profile_identity("project")
    with pytest.raises(ValueError):
        Scope.model_validate({**scope.model_dump(), "profile": "web"})
    with pytest.raises(ValueError):
        Scope.model_validate({**scope.model_dump(), "argv": ["go", "test"]})
    with pytest.raises(ValueError):
        contract.parse_change(answer(NEW, "web"), FILES, scope.targets, "project")


def test_exact_context_and_all_new_files_are_required():
    with pytest.raises(ValueError):
        Scope(profile="project", create=["main.rs"])
    with pytest.raises(ValueError):
        contract.change_prompt(TASK, {"main.rs": "original"}, ("main.rs",), "project")
    with pytest.raises(ValueError):
        Scope(profile="project", create=["src", "src/main.go"], context=[TEST])
    scope = Scope(profile="project", create=["count.go", "helper.go"], context=list(FILES))
    for change in (NEW, {**NEW, "helper.go": "more", TEST: "updated"}):
        with pytest.raises(ValueError):
            contract.parse_change(answer(change), FILES, scope.targets, "project")
        with pytest.raises(ValueError):
            combine([(scope, FILES, change)])
    other = Scope(profile="project", create=["extra.go"], context=list(FILES))
    with pytest.raises(ValueError):
        combine([(scope, FILES, {**NEW, "helper.go": "more"}), (other, FILES, {"extra.go": "x"})])
