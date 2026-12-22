"""Measure repeated reads on a real review refresh, isolating the runner."""

import os

import pytest
from test_balanced import change, configured, result, runner, start
from test_team_chat import COORD

from alveo.orchestration.chat_cycle import Cycle, progress
from alveo.orchestration.chat_session import Session, request
from alveo.registry import catalog


def ready(tmp_path, monkeypatch):
    paths = configured(tmp_path)
    group, op = start(paths)
    result(paths, op, change())
    checked = runner(monkeypatch, "passed")
    session = Session()
    cycle = Cycle(coordinator=COORD, group=group)

    def refresh():
        with request(session, None):
            return progress(*paths, cycle)

    first = refresh()
    assert first["step"] == "review" and first["state"] == "refresh"
    return refresh, first, checked


def local_catalog(tmp_path, monkeypatch):
    for kind in ("agents", "teams"):
        path = tmp_path / "catalog" / kind / "core.json"
        path.parent.mkdir(parents=True)
        raw = (catalog.files("alveo") / "catalog" / kind / "core.json").read_bytes()
        # Equivalent definitions with a unique byte identity for the first lookup.
        path.write_bytes(raw + b"\n")
    monkeypatch.setattr(catalog, "files", lambda package: tmp_path)


def test_refresh_reuses_only_exact_catalog_decoding(tmp_path, monkeypatch):
    refresh, first, checked = ready(tmp_path, monkeypatch)
    local_catalog(tmp_path, monkeypatch)
    reads, decodes = [], []
    read = catalog.read_bounded
    decode = catalog.decode_definition

    def counted_read(*args, **kwargs):
        reads.append(args[0].name)
        return read(*args, **kwargs)

    def counted_decode(*args, **kwargs):
        decodes.append(kwargs["label"])
        return decode(*args, **kwargs)

    monkeypatch.setattr(catalog, "read_bounded", counted_read)
    monkeypatch.setattr(catalog, "decode_definition", counted_decode)
    for _ in range(4):
        assert refresh() == first
    assert len(checked) == 1
    assert len(reads) == 8
    assert decodes == ["built-in roles", "built-in teams"]


@pytest.mark.parametrize("kind", ["agents", "teams"])
def test_changed_packaged_definition_blocks_review_even_with_same_metadata(
    tmp_path, monkeypatch, kind
):
    refresh, first, checked = ready(tmp_path, monkeypatch)
    local_catalog(tmp_path, monkeypatch)
    assert refresh() == first
    path = tmp_path / "catalog" / kind / "core.json"
    stat = path.stat()
    raw = path.read_bytes()
    marker = b'"mission": "'
    index = raw.index(marker) + len(marker)
    changed = raw[:index] + b"Z" + raw[index + 1 :]
    assert changed != raw
    path.write_bytes(changed)
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    with pytest.raises(ValueError):
        refresh()
    path.write_bytes(raw)
    assert refresh() == first
    assert len(checked) == 1


def test_catalog_clients_never_share_mutable_model_state():
    original = catalog.load_builtin_catalog()
    current = catalog.load_builtin_catalog()
    assert current == original
    assert current.roles[0].model_fields_set is not original.roles[0].model_fields_set
    assert current.teams[0].members[0] is not original.teams[0].members[0]
