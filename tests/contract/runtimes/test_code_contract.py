"""Private, synthetic code snapshots and untrusted proposal checks."""

import json
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from alveo.providers.runtimes import code_contract as contract


@pytest.fixture
def root(tmp_path: Path) -> Iterator[int]:
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        yield fd
    finally:
        os.close(fd)


def test_snapshot_is_exact_and_create_does_not_write(tmp_path: Path, root: int) -> None:
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib/app.py").write_bytes(b"def half(x):\r\n    return x // 2")
    (tmp_path / "other.py").write_bytes(b"password = 'unsafe'")
    assert contract.read_sources(root, ("lib/app.py",), ("tests/test_app.py",)) == {
        "lib/app.py": "def half(x):\r\n    return x // 2"
    }
    assert not (tmp_path / "tests").exists()
    with pytest.raises(ValueError):
        contract.read_sources(root, (), ("lib/app.py",))


@pytest.mark.parametrize(
    "path",
    [
        "/app.py",
        "../app.py",
        "src/./app.py",
        "src//app.py",
        r"src\app.py",
        ".git/app.py",
        "src/.hidden/app.py",
        ".env",
        "summary.md",
        "hooks/app.py",
        "keys/credentials.py",
        "secret_config.py",
        "api_key.py",
        "sitecustomize.py",
        "name\nline.py",
        "folder/app.py/",
        "a.py/sub.py",
    ],
)
def test_create_scope_rejects_unsafe_paths(root: int, path: str) -> None:
    with pytest.raises(ValueError):
        contract.read_sources(root, (), (path,))


def test_links_nonregular_files_and_aliases_are_rejected(tmp_path: Path, root: int) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg/src.py").touch()
    (tmp_path / "alias").symlink_to("pkg")
    (tmp_path / "link.py").symlink_to("pkg/src.py")
    (tmp_path / "broken.py").symlink_to("absent")
    os.mkfifo(tmp_path / "pipe.py")
    for path in ("alias/src.py", "link.py", "pipe.py", "missing.py"):
        with pytest.raises(ValueError):
            contract.read_sources(root, (path,), ())
    for create in (("alias/new.py",), ("broken.py",), ("new.py", "New.py"), ("a.py", "a.py")):
        with pytest.raises(ValueError):
            contract.read_sources(root, (), create)
    (tmp_path / "hard.py").hardlink_to(tmp_path / "pkg/src.py")
    with pytest.raises(ValueError):
        contract.read_sources(root, ("hard.py",), ())


@pytest.mark.parametrize(
    "data",
    [
        b"\xff",
        b"a=1\x00",
        b"a" * 24_001,
        b"\x1b[31m",
        b"DB_PASSWORD = 'must-stay-private'",
        b"aws_secret_access_key = 'must-stay-private'",
        b"key = 'ghp_Abcd12345'",
        b"url = 'https://name:%s@localhost'" % b"must-stay-private",
        b"key = 'glpat-must-stay-private'",
    ],
)
def test_unsafe_sources_do_not_leak_in_errors(tmp_path: Path, root: int, data: bytes) -> None:
    (tmp_path / "budget.py").write_bytes(data)
    with pytest.raises(ValueError) as error:
        contract.read_sources(root, ("budget.py",), ())
    assert "must-stay-private" not in str(error.value)
    assert "budget.py" not in str(error.value)


FILES = {"lib/app.py": "return_value = 0\n", "test_app.py": "assert True\n"}
EDITABLE = ("lib/app.py", "lib/new.py")
OBJECTIVE = b"Fix the return value."
REPORT: dict[str, object] = {"status": "passed", "tests": 1}


def test_prompts_bind_the_complete_snapshot_and_the_grants() -> None:
    worker = contract.change_prompt(OBJECTIVE, FILES, EDITABLE, "unittest")
    change = {"lib/new.py": "from .app import return_value"}
    review = contract.review_prompt(OBJECTIVE, FILES, change, REPORT)
    for prompt in worker, review:
        assert 0 < len(prompt) <= 24_000
        assert OBJECTIVE in prompt
        assert b"lib/new.py" in prompt
        assert b"return_value = 0" in prompt
        assert b"assert True" in prompt
    assert b"unittest" in worker
    assert b"from .app import return_value" in review
    assert b"passed" in review
    assert worker != contract.change_prompt(OBJECTIVE, FILES, ("lib/app.py",), "unittest")


def test_prompt_rejects_excess_bytes_sensitive_text_and_unsupported_commands() -> None:
    for objective in (b"secret = unsafe", b"\xff", "界".encode() * 8000):
        with pytest.raises(ValueError):
            contract.change_prompt(objective, FILES, EDITABLE, "unittest")
    with pytest.raises(ValueError):
        contract.change_prompt(OBJECTIVE, FILES, EDITABLE, "unittest -v")
    for content in ("x" * 24_000, "password = 'unsafe'"):
        with pytest.raises(ValueError):
            contract.review_prompt(OBJECTIVE, FILES, {"lib/app.py": content}, REPORT)
    with pytest.raises(ValueError):
        contract.review_prompt(OBJECTIVE, FILES, {"lib/app.py": "x=1"}, {**REPORT, "log": "inner"})


def test_proposal_returns_only_changed_editable_files() -> None:
    answer = json.dumps(
        {
            "files": [
                {"path": "lib/app.py", "content": "return_value = 1\n"},
                {"path": "lib/new.py", "content": "assert True"},
            ],
            "test": "unittest",
        }
    )
    assert contract.parse_change(answer, FILES, EDITABLE, "unittest") == {
        "lib/app.py": "return_value = 1\n",
        "lib/new.py": "assert True",
    }


@pytest.mark.parametrize(
    "answer",
    [
        '{"files":[],"test":"unittest"}',
        '{"files":[{"path":"lib/app.py","content":"x=1"}],"test":"unittest","test":"unittest"}',
        '{"files":[{"path":"lib/app.py","content":"x=1","mode":7}],"test":"unittest"}',
        '{"files":[{"path":"lib/app.py","content":"x=1"}],"test":"unittest","cmd":"run"}',
        '{"files":[{"path":"lib/app.py","content":"x=1"}],"test":"unittest -v"}',
        '{"files":[{"path":"lib/app.py","content":"x=1"}],"test":"unittest"} trailing',
        '{"files":[{"path":"test_app.py","content":"x=1"}],"test":"unittest"}',
        '{"files":[{"path":"lib/App.py","content":"x=1"}],"test":"unittest"}',
        '{"files":[{"path":"lib/app.py","content":true}],"test":"unittest"}',
        json.dumps({"files": [{"path": "lib/app.py", "content": "x=1"}] * 2, "test": "unittest"}),
        *(
            json.dumps(
                {"files": [{"path": "lib/app.py", "content": content}], "test": "unittest"},
                ensure_ascii=False,
            )
            for content in (
                "return_value = 0\n",
                "password='must-stay-private'",
                "x=1\x00",
                "界" * 8000,
            )
        ),
    ],
)
def test_invalid_proposal_fails_closed(answer: str) -> None:
    with pytest.raises(ValueError) as error:
        contract.parse_change(answer, FILES, EDITABLE, "unittest")
    assert "must-stay-private" not in str(error.value)


def test_review_targets_only_the_postimage() -> None:
    approve = '{"verdict":"approve","findings":[]}'
    assert contract.parse_review(approve, FILES) == {"verdict": "approve", "findings": []}
    review = {
        "verdict": "request_changes",
        "findings": [{"path": "lib/new.py", "line": 2, "message": "Off by one."}],
    }
    new = {**FILES, "lib/new.py": "a = 1\nb = 2"}
    assert contract.parse_review(json.dumps(review), new) == review


@pytest.mark.parametrize(
    "override",
    [
        {"line": True},
        {"line": 0},
        {"line": 2},
        {"line": "1"},
        {"path": "app.py"},
        {"message": "secret=unsafe"},
        {"message": " "},
        {"message": "界" * 8000},
        {"action": "execute"},
    ],
)
def test_invalid_finding_is_rejected(override: dict[str, object]) -> None:
    finding = {"path": "lib/app.py", "line": 1, "message": "Off by one.", **override}
    with pytest.raises(ValueError):
        contract.parse_review(
            json.dumps({"verdict": "request_changes", "findings": [finding]}), FILES
        )


@pytest.mark.parametrize(
    "answer",
    [
        '{"verdict":"approve","findings":[{"path":"lib/app.py","line":1,"message":"Bug."}]}',
        '{"verdict":"request_changes","findings":[]}',
        '{"verdict":"approved","findings":[]}',
        '{"verdict":"approve","verdict":"approve","findings":[]}',
        '{"verdict":"approve","findings":[],"accept":true}',
        '{"verdict":"approve","findings":[]}' + " " * 24_000,
    ],
)
def test_ambiguous_verdict_is_rejected(answer: str) -> None:
    with pytest.raises(ValueError):
        contract.parse_review(answer, FILES)


def test_patch_round_trips_new_and_existing_files(tmp_path: Path) -> None:
    base = {
        "lib/app.py": "one\r\ntwo\r\n",
        "old.py": "no newline",
        "add.py": "",
        "clear.py": "old\n",
        "same.py": "untouched",
    }
    changes = {
        "lib/app.py": "one\r\nthree\r\n",
        "old.py": "now has newline\n",
        "add.py": "no newline",
        "clear.py": "",
        "tests/test_app.py": "# π\n",
        "tests/__init__.py": "",
    }
    (tmp_path / "lib").mkdir()
    for path, content in base.items():
        (tmp_path / path).write_bytes(content.encode())
    patch = contract.make_patch(base, changes)
    assert b"untouched" not in patch
    subprocess.run(
        ["git", "apply", "-"],
        input=patch,
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"},
        check=True,
        timeout=5,
    )
    for path, content in (base | changes).items():
        assert (tmp_path / path).read_bytes() == content.encode()


def test_patch_rejects_an_unsafe_or_empty_change() -> None:
    for change in ({"../a.py": "x"}, {"lib/app.py": "token = 'unsafe'"}, {}, FILES):
        with pytest.raises(ValueError):
            contract.make_patch(FILES, change)


@pytest.mark.parametrize(
    "report",
    [
        {"status": "passed", "tests": 0},
        {"status": "passed", "tests": True},
        {"status": "failed", "tests": 1_000_000},
    ],
)
def test_review_rejects_an_impossible_test_report(report: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        contract.review_prompt(OBJECTIVE, FILES, {"lib/app.py": "x=1"}, report)


def test_failed_discovery_can_be_reviewed() -> None:
    report: dict[str, object] = {"status": "failed", "tests": 0}
    assert b"failed" in contract.review_prompt(OBJECTIVE, FILES, {"lib/app.py": "x=1"}, report)


@pytest.mark.parametrize("name", ["glpat-XYZ0987654.py", "test_id_rsa.py", "db_passwords.py"])
def test_sensitive_filenames_are_never_transferred(name: str) -> None:
    with pytest.raises(ValueError):
        contract.change_prompt(OBJECTIVE, FILES, (name,), "unittest")
