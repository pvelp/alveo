import asyncio
import hashlib
import json
import secrets
import subprocess
import sys
from pathlib import Path

import pytest

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.config import BootstrapManifest

pytest.importorskip("mcp")
from mcp import Client, StdioServerParameters, types
from mcp.shared.exceptions import MCPError

_TOKEN = secrets.token_urlsafe(32)
_FEATURE = "specs/001-accounts"


def _private(path: Path, content: str) -> Path:
    path.touch(mode=0o600)
    path.write_text(content, encoding="utf-8")
    return path


@pytest.fixture
def launch(tmp_path: Path) -> tuple[list[str], Path, dict[str, object]]:
    projects = []
    grants = []
    manifest: dict[str, object] = {
        "schema_version": 1,
        "project": {"id": "accounts", "kind": "software", "roots": ["."]},
    }
    for tenant, slug in (("primary", "accounts"), ("private", "other")):
        root = tmp_path / slug
        feature = root / _FEATURE
        feature.mkdir(parents=True)
        constitution = root / ".specify/memory/constitution.md"
        constitution.parent.mkdir(parents=True)
        constitution.write_text("# Project rules\n")
        (feature / "spec.md").write_text(f"# {slug} spec\n")
        setup = compile_plan(
            BootstrapManifest.model_validate(
                {"schema_version": 1, "project": {"id": slug, "kind": "software", "roots": ["."]}}
            ),
            root,
        )
        apply_plan(setup, str(setup.to_dict()["digest"]))
        journal = tmp_path / f"{slug}-journal"
        journal.mkdir(mode=0o700)
        projects.append(
            {"tenant": tenant, "project": slug, "root": str(root), "store": str(journal)}
        )
        token = _TOKEN if tenant == "primary" else secrets.token_urlsafe(32)
        grants.append(
            {
                "id": tenant,
                "token_sha256": hashlib.sha256(token.encode()).hexdigest(),
                "tenant": tenant,
                "projects": [slug],
                "role": "operator",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        )
    key = _private(tmp_path / "key", secrets.token_hex(32))
    config = _private(
        tmp_path / "config.json",
        json.dumps(
            {
                "schema_version": 1,
                "cursor_key_file": str(key),
                "projects": projects,
                "tokens": grants,
            }
        ),
    )
    credential = _private(tmp_path / "credential", _TOKEN + "\n")
    args = [
        "-m",
        "alveo",
        "sidecar",
        "mcp",
        "--config",
        str(config),
        "--token-file",
        str(credential),
    ]
    return args, tmp_path / "accounts", manifest


def test_pinned_sdk_discovers_profiles_and_calls_scoped_read_only_tools(launch) -> None:
    args, root, manifest = launch
    registration = root / ".alveo/project.json"
    existing = registration.read_bytes()

    async def verify() -> None:
        async with Client(
            StdioServerParameters(command=sys.executable, args=args), read_timeout_seconds=5
        ) as client:
            assert client.protocol_version == "2026-07-28"
            tools = await client.list_tools()
            assert _contract_digest(tools.tools) == (
                "4eb172cc048fb8aadd4d4f2c76d1c74c28b04804b04900aa7355f4ae5a6a022a"
            )
            assert {tool.name for tool in tools.tools} == {
                "alveo_profile",
                "project_context",
                "bootstrap_preview",
            }
            profile = await client.call_tool("alveo_profile", {})
            assert profile.structured_content["projects"] == [
                {"tenant": "primary", "project": "accounts", "role": "operator"},
            ]
            assert profile.structured_content["effect_approvals"] == "unsupported"

            scope = {"tenant": "primary", "project": "accounts"}
            context = await client.call_tool("project_context", {**scope, "feature": _FEATURE})
            assert context.structured_content["feature"] == _FEATURE
            assert context.structured_content["provider"] == "spec-kit"
            assert any(
                item["path"] == f"{_FEATURE}/spec.md"
                for item in context.structured_content["artifacts"]
            )

            plan = await client.call_tool("bootstrap_preview", {**scope, "manifest": manifest})
            assert plan.structured_content["changes"] == []
            assert plan.structured_content["status"] == "preview"
            assert "root" not in plan.structured_content

            forbidden_context = await client.call_tool(
                "project_context", {"tenant": "private", "project": "other", "feature": _FEATURE}
            )
            assert forbidden_context.is_error
            assert "not found" in forbidden_context.content[0].text
            denied_mutation = await client.call_tool(
                "bootstrap_apply", {**scope, "manifest": manifest}
            )
            assert denied_mutation.is_error

    asyncio.run(verify())
    assert registration.read_bytes() == existing


@pytest.mark.parametrize("options", [[], ["--workforce"]])
def test_sdk_legacy_client_is_rejected_without_transport_fallback(launch, options) -> None:
    args, _, _ = launch
    args = [*args, *options]

    async def verify() -> None:
        client = Client(
            StdioServerParameters(command=sys.executable, args=args),
            mode="legacy",
            read_timeout_seconds=5,
        )
        with pytest.RaisesGroup(
            pytest.RaisesExc(MCPError, match="2026-07-28"), flatten_subgroups=True
        ):
            async with client:
                pytest.fail("Legacy handshake was accepted")

    asyncio.run(verify())


def test_overlong_stdin_frame_closes_without_reflecting_input(launch) -> None:
    args, _, _ = launch
    result = subprocess.run(
        [sys.executable, *args],
        input=b"x" * (128 * 1024 + 1) + b"\n",
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert b"xxxxx" not in result.stdout
    assert b"xxxxx" not in result.stderr


def test_unsupported_modern_revision_is_rejected_by_the_sdk_envelope(launch) -> None:
    args, _, _ = launch
    raw = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/list",
            "params": {
                "_meta": {
                    types.PROTOCOL_VERSION_META_KEY: "2099-01-01",
                    types.CLIENT_CAPABILITIES_META_KEY: {},
                }
            },
        }
    )
    result = subprocess.run(
        [sys.executable, *args],
        input=raw + "\n",
        text=True,
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    response = json.loads(result.stdout)
    assert response["id"] == 7
    assert response["error"]["code"] == types.UNSUPPORTED_PROTOCOL_VERSION


def test_live_stdio_cannot_keep_a_revoked_project_grant(launch) -> None:
    args, _, _ = launch

    async def verify() -> None:
        connection = StdioServerParameters(command=sys.executable, args=args)
        async with Client(connection, read_timeout_seconds=5) as client:
            initial = await client.call_tool(
                "project_context", {"tenant": "primary", "project": "accounts", "feature": _FEATURE}
            )
            assert not initial.is_error
            config = Path(args[args.index("--config") + 1])
            body = json.loads(config.read_text(encoding="utf-8"))
            body["tokens"][0]["expires_at"] = "2000-01-01T00:00:00Z"
            config.write_text(json.dumps(body), encoding="utf-8")
            with pytest.raises(MCPError, match="authorization changed"):
                await client.call_tool(
                    "project_context",
                    {"tenant": "primary", "project": "accounts", "feature": _FEATURE},
                )

    asyncio.run(verify())


def test_mcp_launch_refuses_a_nonprivate_credential_without_echoing_it(launch) -> None:
    args, _, _ = launch
    Path(args[-1]).chmod(0o644)
    result = subprocess.run(
        [sys.executable, *args],
        input=b"",
        capture_output=True,
        timeout=5,
        check=False,
    )
    assert result.returncode != 0
    assert b"owner-private MCP credential" in result.stderr
    assert _TOKEN.encode() not in result.stdout + result.stderr


def test_mcp_requires_exact_owner_confirmation_and_records_one_decision(launch):
    from alveo.orchestration.runs import plan_run
    from alveo.server.auth import bind_projects, load_sidecar_config
    from alveo.server.reviews import DECISION, DeferredPlan, Reviews
    from alveo.storage import LocalEventStore, supports_fixed_wal

    if not supports_fixed_wal():
        pytest.skip("SQLite runtime needs WAL fix")
    args, root, _ = launch
    path = Path(args[args.index("--config") + 1])
    data = json.loads(path.read_text())
    operator = data["tokens"][0]
    data["tokens"].append(
        {
            **operator,
            "id": "author",
            "token_sha256": secrets.token_hex(32),
        }
    )
    path.write_text(json.dumps(data))
    (root / _FEATURE / "plan.md").write_text("# Accounts\n")
    (root / _FEATURE / "tasks.md").write_text("- [ ] T001 Deliver accounts\n")
    config = load_sidecar_config(path)
    bound = bind_projects(config)["primary", "accounts"]
    author = Reviews(bound, config.tokens[-1], config, lambda: load_sidecar_config(path))
    digest = plan_run(root, _FEATURE, "T001", bound.journal[0]).digest
    approval = author.offer(
        DeferredPlan(
            feature=_FEATURE,
            task_id="T001",
            approve_plan=digest,
            thread_id="one",
            request_id="initial",
        )
    )
    confirmation = {
        "confirm_plan": digest,
        "approval_id": approval.approval_id,
        "decision": "approve",
    }
    operator["mcp_confirmation"] = confirmation
    path.write_text(json.dumps(data))

    async def verify():
        async with Client(
            StdioServerParameters(command=sys.executable, args=args), read_timeout_seconds=5
        ) as client:
            tools = await client.list_tools()
            name = "decide_run_plan"
            tool = next(t for t in tools.tools if t.name == name)
            assert _contract_digest([tool]) == (
                "1086b8c9696d3e6d9877ee7df91fb6bc817ab88ebe33b2888b401713290027b0"
            )
            assert tool.annotations.read_only_hint is False
            scope = {"tenant": "primary", "project": "accounts"}
            args_ok = scope | {"confirmation": confirmation}
            for denied in (
                scope,
                args_ok | {"tenant": "private", "project": "other"},
                scope | {"confirmation": confirmation | {"decision": "reject"}},
                scope | {"confirmation": confirmation | {"approval_id": "0" * 64}},
            ):
                assert (await client.call_tool(name, denied)).is_error
            first = await client.call_tool(name, args_ok)
            assert first.structured_content["status"] == "approved"
            again = await client.call_tool(name, args_ok)
            assert first.structured_content == again.structured_content

    asyncio.run(verify())
    store = LocalEventStore(bound.journal[0], create=False)
    assert len(store.read_events(author.scope, kinds=(DECISION,))) == 1
    assert store.get_event(author.scope, digest) is None


def test_workforce_reader_gets_only_aggregate_results_and_packaged_templates(launch):
    from alveo.registry.catalog import load_builtin_catalog

    args, root, _ = launch
    path = Path(args[args.index("--config") + 1])
    config = json.loads(path.read_text())
    config["tokens"][0]["role"] = "reader"
    path.write_text(json.dumps(config))
    tasks = root / _FEATURE / "tasks.md"
    tasks.write_text("- [x] T001 Private prose\n- [ ] T002 Depends on T999\n")
    scope = {"tenant": "primary", "project": "accounts"}
    query = scope | {"feature": _FEATURE}

    async def verify():
        connection = StdioServerParameters(command=sys.executable, args=[*args, "--workforce"])
        async with Client(connection, read_timeout_seconds=5) as client:
            tools = (await client.list_tools()).tools
            assert _contract_digest(tools) == (
                "36d4f7a726f0a3a4dbba5ecd1bbb9a3dcd5c5eceb7ccd6947d0849e5669186fb"
            )
            assert {t.name for t in tools} == {
                "project_status",
                "project_blockers",
                "team_templates",
            }
            assert all(t.annotations.read_only_hint for t in tools)
            for name in (
                "decide_run_plan",
                "project_context",
                "alveo_profile",
                "bootstrap_preview",
            ):
                denied = await client.call_tool(name, {})
                assert denied.is_error and "unavailable" in denied.content[0].text
            for tool in tools:
                params = scope if tool.name == "team_templates" else query
                for other in ({"project": "other"}, {"tenant": "private", "project": "other"}):
                    denial = await client.call_tool(tool.name, params | other)
                    assert denial.is_error and "not found" in denial.content[0].text
            for feature in (str(root / _FEATURE), "../other/" + _FEATURE):
                invalid = await client.call_tool("project_status", scope | {"feature": feature})
                assert invalid.is_error and feature not in invalid.content[0].text

            status = await client.call_tool("project_status", query)
            blockers = await client.call_tool("project_blockers", query)
            teams = await client.call_tool("team_templates", scope)
            assert status.structured_content == {"completed": 1, "open": 1}
            assert blockers.structured_content == {
                "missing_artifacts": 1,
                "reasons": {"missing": 1},
                "truncated": False,
            }
            assert teams.structured_content == {
                "templates": [t.identity.id for t in load_builtin_catalog().teams]
            }
            for result in (status, blockers, teams):
                assert json.loads(result.content[0].text) == result.structured_content
            tasks.write_text("- [x] T001 Private prose\n")
            updated = await client.call_tool("project_status", query)
            assert updated.structured_content == {"completed": 1, "open": 0}
            config["tokens"][0]["expires_at"] = "2000-01-01T00:00:00Z"
            path.write_text(json.dumps(config))
            with pytest.raises(MCPError, match="authorization changed"):
                await client.call_tool("project_status", query)

    asyncio.run(verify())


def test_workforce_discards_result_if_grant_expires_during_call(launch, monkeypatch):
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from alveo.server import mcp

    args, _, _ = launch
    config = Path(args[args.index("--config") + 1])
    tools = mcp._Tools(config, f"Bearer {_TOKEN}", workforce=True)
    ctx = SimpleNamespace(method="tools/call", protocol_version="2026-07-28")
    params = types.CallToolRequestParams(
        name="team_templates", arguments={"tenant": "primary", "project": "accounts"}
    )

    async def dispatch(context):
        result = await tools.call(context, params)
        assert not result.is_error
        expired = datetime(2099, 1, 1, tzinfo=UTC)
        monkeypatch.setattr(mcp, "datetime", SimpleNamespace(now=lambda tz: expired))
        return result

    with pytest.raises(MCPError, match="valid bearer"):
        asyncio.run(tools.authorize(ctx, dispatch))


def _contract_digest(tools):
    schemas = {tool.name: [tool.input_schema, tool.output_schema] for tool in tools}
    assert len(schemas) == len(tools)
    raw = json.dumps(schemas, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()
