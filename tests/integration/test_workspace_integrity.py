"""One damaged record must never rewrite another project in the same private store."""

import json
import os
import stat
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_team_chat import bind, site

from alveo.bootstrap.start_environment import default_store
from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice

CREATE = {"domain": "travel", "idea": "Туры · 日本"}
READ = {"action": "status"}


def _create(root):
    root.mkdir()
    return workspace(root, CREATE, workspace(root, CREATE)["digest"])


@pytest.fixture
def family(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    first = tmp_path / "first"
    _create(first)
    return first, tmp_path / ".alveo-workspaces-v1.json"


@pytest.mark.parametrize(
    "corruption",
    [
        b'"revision":5,',
        b'"revi\\u0073ion":9,',
        b'"unknown":{"x":1,"x":2},',
        b'"unknown":NaN,',
        b'"unknown":Infinity,',
        b'"unknown":-Infinity,',
        b'"unknown":1e999,',
        b'"unknown":-1e999,',
        b'"unknown":-1e-999,',
        b'"unknown":1e-9999999999999999999999999,',
        b'"unknown":9007199254740993.0,',
        b'"unknown":0.10000000000000001,',
        b'"unknown":"\\udc00",',
        b'"\\ud800":1,',
        b'"unknown":"\\ud800",',
        b'"unknown":"\xff",',
        b'"unknown":' + b"[" * 1500 + b"]" * 1500 + b",",
    ],
)
def test_ambiguous_record_blocks_reads_and_other_project_writes(family, corruption):
    first, journal = family
    other = first.parent / "other"
    other.mkdir()
    plan = workspace(other, CREATE)
    original = journal.read_bytes()
    marker = b'"revision":'
    damaged = original.replace(marker, b'"private-marker":"do not echo",' + corruption + marker, 1)
    assert damaged != original
    journal.write_bytes(damaged)
    for project, req, approval in [(first, READ, None), (other, CREATE, plan["digest"])]:
        with pytest.raises(ValueError, match="workspace journal") as err:
            workspace(project, req, approval)
        assert "private-marker" not in str(err.value)
        assert journal.read_bytes() == damaged
    journal.write_bytes(original)
    assert workspace(other, CREATE, plan["digest"])["changed"]
    assert workspace(first, READ)["state"] == "resume"


def test_repeated_workspace_identifier_never_selects_last_record(family):
    first, journal = family
    original = journal.read_bytes()
    damaged = original[:-1] + b"," + original[1:]
    journal.write_bytes(damaged)
    with pytest.raises(ValueError, match="workspace journal"):
        LiveOffice(first)
    assert journal.read_bytes() == damaged


def test_native_office_rechecks_the_store_before_confirming(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root, _ = site(tmp_path, spec=True)
    store = default_store(root)
    store.mkdir(mode=0o700)
    bind((root, store))
    office = LiveOffice(root)
    try:

        def preview():
            return office(
                dict(
                    op="preview",
                    revision=office({"op": "state"})["revision"],
                    action="create",
                    role="backend",
                    project="software",
                    title="A draft",
                )
            )

        assert office(dict(op="confirm", digest=preview()["digest"]))["task"]
        plan = preview()
        journal = tmp_path / ".alveo-office-v1.json"
        original = journal.read_bytes()
        damaged = original.replace(b'"tasks":', b'"tasks":["private-marker"],"tasks":', 1)
        assert damaged != original
        journal.write_bytes(damaged)
        result = office(dict(op="confirm", digest=plan["digest"]))
        assert "error" in result and "private-marker" not in str(result)
        assert journal.read_bytes() == damaged
        journal.write_bytes(original)
        assert len(office(dict(op="state"))["tasks"]) == 1
        assert not (tmp_path / ".alveo-workspaces-v1.json").exists()
    finally:
        office.close()


@pytest.mark.parametrize("event", ["edit", "replace", "disappear", "appear", "permissions"])
def test_observed_external_change_survives_write(family, event, monkeypatch):
    first, path = family
    other = first.parent / "other"
    other.mkdir()
    if event == "appear":
        path.unlink()
    token = workspace(other, CREATE)["digest"]
    previous = set(first.parent.iterdir()) - {path}
    sync = os.fsync
    changed = False
    expected = None

    def change_journal(fd):
        nonlocal changed, expected
        sync(fd)
        if changed or not stat.S_ISREG(os.fstat(fd).st_mode):
            return
        changed = True
        if event == "disappear":
            path.unlink()
            return
        if event == "edit":
            original = path.read_bytes()
            updated = original.replace(b'"revision": 1', b'"revision": 7', 1)
            assert original != updated and len(original) == len(updated)
            path.write_bytes(updated)
            timestamp = path.stat().st_mtime_ns + 2_000_000_000
            os.utime(path, ns=(timestamp, timestamp))
        elif event in ("replace", "appear"):
            replacement = path.with_suffix(".replacement")
            replacement.write_bytes(b"{}")
            replacement.chmod(0o600)
            replacement.replace(path)
        else:
            path.chmod(0o644)
        expected = path.read_bytes(), path.stat().st_ino, path.stat().st_mode

    monkeypatch.setattr(os, "fsync", change_journal)
    with pytest.raises(ValueError, match="journal changed"):
        workspace(other, CREATE, token)
    assert changed
    if expected is None:
        assert not path.exists()
    else:
        assert (path.read_bytes(), path.stat().st_ino, path.stat().st_mode) == expected
    assert set(first.parent.iterdir()) - {path} == previous


def test_store_limit_is_distinct_from_manifest_limit(family):
    first, path = family
    stored = json.loads(path.read_bytes())
    row = next(iter(stored.values()))
    row["fixture"] = ["資料 🗂️" * 64] * 2400
    data = json.dumps(stored, ensure_ascii=False).encode()
    assert 1_048_576 < len(data) < 16_777_216
    path.write_bytes(data)
    other = first.parent / "other"
    _create(other)
    assert workspace(first, READ)["workspace"]["fixture"] == row["fixture"]
    oversized = data.ljust(16_777_217, b" ")
    path.write_bytes(oversized)
    with pytest.raises(ValueError, match="Unsafe workspace store"):
        workspace(first, READ)
    assert path.read_bytes() == oversized


def test_unambiguous_json_numbers_survive_reserialization(family):
    first, path = family
    raw = path.read_bytes()
    values = b"[1e-5,1.2300,0.30000000000000004,5e-324,1.7976931348623157e308]"
    path.write_bytes(raw.replace(b'"revision":', b'"example":' + values + b',"revision":', 1))
    _create(first.parent / "other")
    assert workspace(first, READ)["workspace"]["example"] == json.loads(values)


@pytest.mark.parametrize("stage", ["flush", "replace"])
def test_failed_save_is_retryable_and_leaves_no_temporary_file(family, monkeypatch, stage):
    first, path = family
    other = first.parent / "other"
    other.mkdir()
    token = workspace(other, CREATE)["digest"]
    before = path.read_bytes(), set(first.parent.iterdir())

    def interrupt(*args):
        raise OSError("Temporary storage unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync" if stage == "flush" else "replace", interrupt)
        with pytest.raises(OSError, match="Temporary storage unavailable"):
            workspace(other, CREATE, token)
    assert (path.read_bytes(), set(first.parent.iterdir())) == before
    assert workspace(other, CREATE, token)["changed"]
    assert len(json.loads(path.read_bytes())) == 2


def test_writers_keep_other_workspaces_and_valid_unicode(family):
    first, path = family
    roots = [first.parent / f"project-{i}" for i in range(6)]
    with ThreadPoolExecutor(4) as pool:
        assert all(result["changed"] for result in pool.map(_create, roots))
    assert len(json.loads(path.read_bytes())) == len(roots) + 1
    for root in [first, *roots]:
        assert workspace(root, READ)["workspace"]["intent"] == CREATE["idea"]
