"""A reviewed chat team must not change registration or authorize Desktop work."""

import shutil

import pytest
from runtime_clients import app as app
from runtime_clients import listener as listener
from test_team_chat import FEATURE, site

from alveo.bootstrap.agent import draft_manifest
from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.orchestration.batch_selection import _policy, select
from alveo.orchestration.chat_routing import route
from alveo.orchestration.chat_team import binding


def legacy(tmp_path):
    root, store = site(tmp_path, spec=True)
    (root / ".alveo/project.json").unlink()
    m = draft_manifest("blog", "software", runtime="openbot", provider="spec-kit")
    m = m.model_copy(update={"team": m.team.model_copy(update={"mode": "elastic"})})
    plan = compile_plan(m, root)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    return root, store


def test_explicit_chat_only_roles(tmp_path):
    root, store = legacy(tmp_path)
    original = (root / ".alveo/project.json").read_bytes()
    roles = ["frontend", "quality-reviewer"]
    plan = binding(root, store, roles)
    assert not list(store.iterdir())
    with pytest.raises(ValueError):
        binding(root, store, ["qa"], plan["digest"])
    with pytest.raises(ValueError):
        _policy(root, chat_store=store)
    binding(root, store, roles, plan["digest"])
    assert _policy(root, chat_store=store).roles == tuple(roles)
    assert (root / ".alveo/project.json").read_bytes() == original
    assert binding(root, store, roles)["operation"] == "reuse"
    with pytest.raises(ValueError):
        binding(root, store, ["backend"])
    with pytest.raises(ValueError):
        _policy(root)
    with pytest.raises(ValueError):
        select(root, FEATURE, store, {"T001": "frontend"})

    def assign(role):
        return route(
            root,
            store,
            feature=FEATURE,
            request=None,
            roles=(role,),
            assigned={"T001": role},
            limit=1,
        )

    assert assign("frontend")[0].role == "frontend"
    with pytest.raises(ValueError):
        assign("backend")


def test_stale_registration_and_copied_binding_fail(tmp_path):
    root, store = legacy(tmp_path)
    roles = ["frontend"]
    binding(root, store, roles, binding(root, store, roles)["digest"])
    duplicate = tmp_path / "copied"
    shutil.copytree(store, duplicate)
    with pytest.raises(ValueError):
        _policy(root, chat_store=duplicate)
    reg = root / ".alveo/project.json"
    data = reg.read_bytes()
    reg.unlink()
    reg.write_bytes(data)
    reg.chmod(0o600)
    with pytest.raises(ValueError):
        _policy(root, chat_store=store)


def test_changed_roles_cannot_extend_the_approved_subset(tmp_path):
    root, store = legacy(tmp_path)
    roles = ["frontend"]
    binding(root, store, roles, binding(root, store, roles)["digest"])
    path = next(store.glob(".chat-team-*"))
    path.write_bytes(path.read_bytes().replace(b'"frontend"', b'"backend"'))
    with pytest.raises(ValueError):
        _policy(root, chat_store=store)


def test_binding_is_also_anchored_in_reserved_chat_history(tmp_path):
    import json

    from test_team_chat import COORD, PROJECT

    from alveo.bootstrap.start import StartRequest, start
    from alveo.orchestration.chat_protocol import Status
    from alveo.orchestration.chat_team import _digest, _json_bytes
    from alveo.orchestration.project_chats import coordinate

    root, store = legacy(tmp_path)
    request = StartRequest.model_validate(
        {"host": {"coordinator": COORD, "projectId": PROJECT}, "roles": ["frontend"]}
    )
    start(root, store, request, start(root, store, request)["digest"])
    path = next(store.glob(".chat-team-*"))
    row = json.loads(path.read_bytes())
    del row["payload_sha256"]
    row["roles"].append("backend")
    path.write_bytes(_json_bytes({**row, "payload_sha256": _digest(row)}))
    with pytest.raises(ValueError, match="history"):
        coordinate(root, store, Status(action="status"))
    path.unlink()
    with pytest.raises(ValueError, match="history"):
        coordinate(root, store, Status(action="status"))


def test_advisor_beside_full_legacy_selection(tmp_path, listener):
    from test_team_chat import COORD, PROJECT, TURN, call, thread

    from alveo.orchestration.portable_team import bridge, inspect_team

    pair = legacy(tmp_path)
    root, store = pair
    original = (root / ".alveo/project.json").read_bytes()
    roles = ["frontend", "quality-reviewer"]
    binding(root, store, roles, binding(root, store, roles)["digest"])
    source = thread(pair, COORD, TURN, "active")

    def tid(n):
        return "a0000000-0000-0000-0000-" + str(n).zfill(12)

    native = {
        "action": "roster",
        "roles": roles,
        "coordinator": COORD,
        "projectId": PROJECT,
        "attach": {role: thread(pair, tid(i)) for i, role in enumerate(roles)},
    }
    call(pair, native, call(pair, native)["digest"])
    command = {
        "action": "team",
        "source": source,
        "employees": [{"role": "openbot-advisor", "agent": "r_1"}],
    }
    plan = bridge(root, store, command)
    assert len(plan["calls"]) == 1
    bridge(root, store, command, plan["digest"])
    bridge(
        root,
        store,
        {
            "action": "observe",
            "source": source,
            "agent": "r_1",
            "chat": thread(pair, tid(9)),
            "reply": plan["calls"][0]["token"],
        },
    )
    assert bridge(root, store, command)["calls"] == []
    assert (root / ".alveo/project.json").read_bytes() == original
    assert _policy(root, chat_store=store).roles == tuple(roles)
    assert sorted(inspect_team(root, store)["members"]) == roles
    assert not [r for r in listener.calls if r[0] == "POST"]
    with pytest.raises(ValueError):
        select(root, FEATURE, store, {"T001": "openbot-advisor"})
