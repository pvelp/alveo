"""Explicit web grants remain separate from Python at every snapshot boundary."""

import json
import subprocess
from pathlib import Path

import pytest

from alveo.providers.runtimes import chat_worktree
from alveo.providers.runtimes import code_contract as contract
from alveo.providers.runtimes.chat_code import Scope, combine, disjoint, repair_prompt, snapshot
from alveo.providers.runtimes.exchange import CodeScope

OBJECTIVE = b"Fix the displayed count."
FILES = {"app.ts": "export const count = 0;\n", "app.test.ts": "import './app.ts';\n"}
CHANGES = {"app.ts": "export const count = 1;\n", "style.css": "body { color: blue }"}
REPORT: dict[str, object] = {"status": "passed", "tests": 1}
REVIEW: dict[str, object] = {
    "verdict": "request_changes",
    "findings": [{"path": "style.css", "line": 1, "message": "Improve contrast."}],
}


@pytest.mark.parametrize("ext", ["js", "mjs", "cjs", "ts", "mts", "cts", "html", "css"])
def test_web_files_require_an_explicit_chat_profile(ext: str) -> None:
    path = f"site/main.{ext}"
    assert Scope(profile="web", create=[path]).targets == (path,)
    with pytest.raises(ValueError):
        Scope(create=[path])
    with pytest.raises(ValueError):
        contract.code_path(path)
    with pytest.raises(ValueError):
        contract.change_prompt(OBJECTIVE, {}, (path,), "unittest")


def test_python_default_and_separate_client_grant_stay_restricted() -> None:
    assert Scope(create=["app.py"]).profile == "unittest"
    with pytest.raises(ValueError):
        CodeScope.model_validate_json(
            '{"profile":"web","editable":["app.js"],"context":[],"create":[]}'
        )
    with pytest.raises(ValueError):
        contract.change_prompt(OBJECTIVE, {}, ("app.py",), "web")
    with pytest.raises(ValueError):
        contract.change_prompt(OBJECTIVE, {}, ("app.js",), "npm test")


@pytest.mark.parametrize(
    "path",
    [
        "app.py",
        "package.json",
        "package-lock.json",
        "tsconfig.json",
        "app.sh",
        "web/.npmrc",
        "node_modules/lib/index.js",
        "web/Node_Modules/app.js",
        "../app.ts",
        "web//app.ts",
        "web/.git/app.ts",
        "src/api_key.test.ts",
        "app.env.js",
        "private/token.css",
        "app..ts",
        "APP.TEST.TS",
        "App.test.ts",
    ],
)
def test_web_rejects_foreign_unsafe_or_aliased_context(path: str) -> None:
    with pytest.raises(ValueError):
        Scope(profile="web", create=["app.test.ts"], context=[path])


def test_web_reads_exact_existing_files_and_screens_secrets_and_links(tmp_path: Path) -> None:
    for path, content in FILES.items():
        (tmp_path / path).write_text(content)
    (tmp_path / "other.ts").write_text("const password = 'private-material';")
    (tmp_path / "linked.ts").symlink_to("app.ts")
    scope = Scope(profile="web", editable=["app.ts"], create=["style.css"], context=["app.test.ts"])
    assert snapshot(tmp_path, scope) == FILES
    assert not (tmp_path / "style.css").exists()
    for path in ("other.ts", "linked.ts"):
        with pytest.raises(ValueError) as error:
            snapshot(tmp_path, Scope(profile="web", editable=[path]))
        assert "private-material" not in str(error.value)


def test_author_reviewer_and_repair_bind_web_and_exact_paths() -> None:
    scope = Scope(profile="web", editable=["app.ts"], create=["style.css"], context=["app.test.ts"])
    author = contract.change_prompt(OBJECTIVE, FILES, scope.targets, "web")
    answer = json.dumps(
        {"files": [{"path": k, "content": v} for k, v in CHANGES.items()], "test": "web"}
    )
    assert contract.parse_change(answer, FILES, scope.targets, "web") == CHANGES
    reviewer = contract.review_prompt(OBJECTIVE, FILES, CHANGES, REPORT, profile="web")
    review = contract.parse_review(json.dumps(REVIEW), FILES | CHANGES, profile="web")
    assert review == REVIEW
    repair = repair_prompt(OBJECTIVE, FILES, scope, CHANGES, REPORT, review)
    retry = repair_prompt(OBJECTIVE, FILES, scope, CHANGES, {"status": "failed", "tests": 0}, None)
    for prompt in (author, reviewer, repair, retry):
        instructions, payload = prompt.split(b"\n", 1)
        assert b"app.py" not in instructions and b"unittest" not in instructions
        data = json.loads(payload)
        assert data["test"] == "web"
        assert data["files"] == FILES
        if prompt != reviewer:
            assert data["editable"] == ["app.ts", "style.css"]
        if prompt != author:
            assert data["changes"] == CHANGES
    assert json.loads(repair.split(b"\n", 1)[1])["review"] == REVIEW
    with pytest.raises(ValueError):
        contract.parse_review(json.dumps(REVIEW), FILES | CHANGES)
    with pytest.raises(ValueError):
        contract.parse_review(json.dumps(REVIEW), FILES, profile="web")


@pytest.mark.parametrize(
    ("path", "test", "content"),
    [
        ("app.ts", "unittest", "x"),
        ("app.ts", "npm test", "x"),
        ("app.test.ts", "web", "x"),
        ("App.ts", "web", "x"),
        ("other.ts", "web", "x"),
        ("app.ts", "web", "const password = 'private-material';"),
    ],
)
def test_web_refuses_test_substitution_extra_edits_and_secrets(
    path: str, test: str, content: str
) -> None:
    answer = json.dumps({"files": [{"path": path, "content": content}], "test": test})
    with pytest.raises(ValueError):
        contract.parse_change(answer, FILES, ("app.ts",), "web")


def test_independent_profiles_can_coexist_but_never_combine() -> None:
    python = Scope(create=["app.py"])
    web = Scope(profile="web", create=["app.js"])
    disjoint([python, web])
    with pytest.raises(ValueError):
        combine([(python, {}, {"app.py": "x = 0"}), (web, {}, {"app.js": "const x = 1;"})])
    with pytest.raises(ValueError):
        disjoint([web, Scope(profile="web", create=["new.ts"], context=["App.js"])])


def test_combined_web_patch_matches_private_git_snapshot(tmp_path: Path) -> None:
    files, changes = combine(
        [
            (
                Scope(profile="web", editable=["app.ts"], context=["app.test.ts"]),
                FILES,
                {"app.ts": CHANGES["app.ts"]},
            ),
            (Scope(profile="web", create=["style.css"]), {}, {"style.css": CHANGES["style.css"]}),
        ]
    )
    assert (files, changes) == (FILES, CHANGES)
    store = tmp_path.resolve() / "store"
    store.mkdir(mode=0o700)
    key = "a" * 64
    with pytest.raises(ValueError):
        contract.make_patch(files, changes)
    with pytest.raises(ValueError):
        chat_worktree.materialize(store, key, files, changes)
    with pytest.raises(ValueError):
        chat_worktree.materialize(store, key, files, {"extra.py": "x = 0"}, profile="web")
    assert not list(store.iterdir())
    tree = chat_worktree.materialize(store, key, files, changes, profile="web")
    chat_worktree.verify(tree, FILES | CHANGES, profile="web")
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, FILES | CHANGES)
    subprocess.run(
        ["/usr/bin/git", "apply", "--reverse", "--check", "-"],
        input=contract.make_patch(files, changes, profile="web"),
        cwd=tree,
        env={"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"},
        check=True,
        timeout=10,
    )
    (tree / "style.css").write_text("body {}")
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, FILES | CHANGES, profile="web")


def test_shared_directory_spelling_is_portable_even_with_distinct_basenames():
    with pytest.raises(ValueError):
        Scope(profile="web", editable=["src/lib/view.ts"], context=["src/Lib/view.test.ts"])
    first = Scope(profile="web", editable=["ui/view.ts"])
    second = Scope(profile="web", editable=["UI/main.js"])
    with pytest.raises(ValueError):
        disjoint([first, second])
    with pytest.raises(ValueError):
        combine(
            [
                (first, {"ui/view.ts": "a"}, {"ui/view.ts": "b"}),
                (second, {"UI/main.js": "a"}, {"UI/main.js": "b"}),
            ]
        )
