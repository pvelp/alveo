"""Authenticated MCP 2026-07-28 over local stdio."""

import json
import sqlite3
import sys
from collections import Counter
from contextvars import ContextVar
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, BinaryIO, Final, Literal, TextIO

import anyio
from mcp import types
from mcp.server import Server, ServerRequestContext
from mcp.server.context import CallNext, HandlerResult
from mcp.server.stdio import stdio_server
from mcp.shared.exceptions import MCPError
from pydantic import Field, StringConstraints, ValidationError

from alveo.bootstrap.project import compile_plan
from alveo.config import BootstrapManifest
from alveo.config.loader import _json_mapping, _reject_json_constant, _validate_text
from alveo.config.models import ConfigModel, StableId
from alveo.providers.specs.speckit import _read_task_context, read_speckit_context

from .auth import (
    Authenticator,
    BoundProject,
    Confirmation,
    Digest,
    ServiceError,
    TokenConfig,
    _read_private,
    bind_projects,
    load_sidecar_config,
)
from .reviews import Approval, Reviews

_PROTOCOL: Final = "2026-07-28"
_SDK: Final = "2.3.0"
_MAX_FRAME = 64 * 1024
_MAX_RESULT = 32 * 1024
type _Role = Literal["reader", "operator"]
type _RelativePath = Annotated[str, StringConstraints(min_length=1, max_length=4096)]


class _Empty(ConfigModel):
    pass


class _ProjectInput(ConfigModel):
    tenant: StableId
    project: StableId


class _ContextInput(_ProjectInput):
    feature: Annotated[str, StringConstraints(min_length=1, max_length=1024)] | None = None


class _PreviewInput(_ProjectInput):
    manifest: BootstrapManifest


class _DecisionInput(_ProjectInput):
    confirmation: Confirmation


class _ProjectGrant(_ProjectInput):
    role: _Role


class _Profile(ConfigModel):
    protocol: Literal["2026-07-28"] = _PROTOCOL
    sdk_version: Literal["2.3.0"] = _SDK
    transport: Literal["stdio"] = "stdio"
    run_plan_confirmation: bool
    effect_approvals: Literal["unsupported"] = "unsupported"
    projects: Annotated[tuple[_ProjectGrant, ...], Field(max_length=32)]


class _Artifact(ConfigModel):
    kind: StableId
    path: _RelativePath
    sha256: Digest


class _ContextOutput(ConfigModel):
    provider: Literal["spec-kit"] = "spec-kit"
    version: str | None
    integration: str | None
    installed_integrations: Annotated[tuple[str, ...], Field(max_length=64)]
    feature: _RelativePath | None
    feature_source: Literal["explicit", "marker"] | None
    artifacts: Annotated[tuple[_Artifact, ...], Field(max_length=4)]
    missing_artifacts: Annotated[tuple[_RelativePath, ...], Field(max_length=2)]


class _PreviewOutput(ConfigModel):
    status: Literal["preview"] = "preview"
    provider: StableId
    observed_providers: Annotated[tuple[StableId, ...], Field(max_length=16)]
    provider_inventory_complete: bool
    lifecycle: StableId
    changes: Annotated[tuple[Literal[".alveo/project.json"], ...], Field(max_length=1)]
    digest: Digest


class _FeatureInput(_ProjectInput):
    feature: Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class _Status(ConfigModel):
    completed: int
    open: int


class _Blockers(ConfigModel):
    missing_artifacts: int
    reasons: dict[
        Literal[
            "in-progress",
            "restricted",
            "manual",
            "scope",
            "missing",
            "cycle",
            "order",
            "dependency",
        ],
        int,
    ]
    truncated: bool


class _Teams(ConfigModel):
    templates: tuple[StableId, ...]


type _Catalog = dict[str, tuple[type[ConfigModel], type[ConfigModel], str]]

_WORKFORCE: _Catalog = {
    "project_status": (_FeatureInput, _Status, "Count completed and open Spec Kit feature tasks."),
    "project_blockers": (
        _FeatureInput,
        _Blockers,
        "Count missing artifacts and advisory Spec Kit forecast blockers, excluding live activity.",
    ),
    "team_templates": (_ProjectInput, _Teams, "List packaged team template IDs."),
}


_TOOL_MODELS: _Catalog = {
    "alveo_profile": (_Empty, _Profile, "Inspect this MCP profile and your project grants."),
    "project_context": (
        _ContextInput,
        _ContextOutput,
        "Inspect authorized Spec Kit artifact references.",
    ),
    "bootstrap_preview": (
        _PreviewInput,
        _PreviewOutput,
        "Preview the shared bootstrap plan for a registered project.",
    ),
}


class _BoundedStdin(anyio.AsyncFile[str]):
    """Stop the stdio transport at a malformed, partial or oversized UTF-8 frame."""

    def __init__(self, stream: TextIO, binary: BinaryIO) -> None:
        super().__init__(stream)
        self._stream = binary
        self._stopped = False

    async def readline(self) -> str:
        return await anyio.to_thread.run_sync(self._readline)

    def _readline(self) -> str:
        if self._stopped:
            return ""
        raw = self._stream.readline(_MAX_FRAME + 1)
        if not raw:
            return ""
        try:
            if len(raw) > _MAX_FRAME or not raw.endswith(b"\n"):
                raise ValueError("Invalid frame boundary.")
            line = raw.decode("utf-8")
            value: object = json.loads(
                line, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
            )
            if not isinstance(value, dict):
                raise ValueError("MCP frames must be JSON objects.")
            _validate_text(value)
            return line
        except (ValueError, RecursionError):
            self._stopped = True
            return ""


def _credential(path: Path) -> str:
    try:
        token = _read_private(path.absolute(), 129).decode("ascii").removesuffix("\n")
    except (OSError, ValueError):
        raise ValueError("Cannot load the owner-private MCP credential.") from None
    return f"Bearer {token}"


def _failure(message: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=message)], is_error=True
    )


def _success(result: ConfigModel) -> types.CallToolResult:
    data = result.model_dump(mode="json")
    encoded = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    if len(encoded.encode("ascii")) > _MAX_RESULT:
        return _failure("The MCP result exceeds the size limit.")
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=encoded)],
        structured_content=data,
    )


class _Tools:
    def __init__(self, path: Path, credential: str, *, workforce: bool = False) -> None:
        self.workforce = workforce
        self.config_path = path
        self.config = load_sidecar_config(path)
        # Preflight the local launch credential before reading any bound project.
        Authenticator(self.config).authenticate((credential,))
        self.projects = bind_projects(self.config)
        self.auth = Authenticator(self.config)
        self.bearer = credential
        self.principal: ContextVar[TokenConfig] = ContextVar("alveo_stdio_principal")

    def _check_config(self) -> None:
        try:
            current = load_sidecar_config(self.config_path)
        except (OSError, ValueError):
            raise MCPError(code=-32000, message="Sidecar authorization is unavailable.") from None
        if current != self.config:
            raise MCPError(
                code=-32000, message="Sidecar authorization changed. Restart after owner review."
            )

    async def authorize(self, ctx: ServerRequestContext, call_next: CallNext) -> HandlerResult:
        if ctx.protocol_version != _PROTOCOL or ctx.method == "initialize":
            raise MCPError(
                code=types.UNSUPPORTED_PROTOCOL_VERSION,
                message="ALVEO stdio serves only MCP 2026-07-28.",
                data={"supported": [_PROTOCOL], "requested": ctx.protocol_version},
            )
        try:
            principal = self.auth.authenticate((self.bearer,))
        except ServiceError as exc:
            raise MCPError(code=-32000, message=str(exc)) from None
        self._check_config()
        token = self.principal.set(principal)
        try:
            result = await call_next(ctx)
            self._check_config()
            if datetime.now(UTC) >= principal.expires_at:
                raise MCPError(code=-32000, message="A valid bearer token is required.")
            return result
        except ValidationError:
            raise MCPError(
                code=types.INVALID_PARAMS, message="Invalid MCP request parameters."
            ) from None
        finally:
            self.principal.reset(token)

    def _project(self, request: _ProjectInput, *, operator: bool = False) -> BoundProject:
        principal = self.principal.get()
        if request.tenant != principal.tenant or request.project not in principal.projects:
            raise ServiceError(404, "Project was not found.")
        if operator and principal.role != "operator":
            raise ServiceError(403, "The project grant does not allow this operation.")
        bound = self.projects[request.tenant, request.project]
        bound.recheck()
        return bound

    def _profile(self) -> _Profile:
        principal = self.principal.get()
        return _Profile(
            run_plan_confirmation=principal.mcp_confirmation is not None,
            projects=tuple(
                _ProjectGrant(tenant=principal.tenant, project=project, role=principal.role)
                for project in sorted(set(principal.projects))
            ),
        )

    def _context(self, request: _ContextInput) -> _ContextOutput:
        bound = self._project(request)
        if request.feature is not None and request.feature.startswith("/"):
            raise ServiceError(400, "The feature must be a project-relative path.")
        context = read_speckit_context(bound.root, request.feature)
        bound.recheck()
        return _ContextOutput(
            version=context.version,
            integration=context.integration,
            installed_integrations=context.installed_integrations,
            feature=context.feature,
            feature_source=context.feature_source,
            artifacts=tuple(_Artifact.model_validate(item.to_dict()) for item in context.artifacts),
            missing_artifacts=context.missing_artifacts,
        )

    def _preview(self, request: _PreviewInput) -> _PreviewOutput:
        bound = self._project(request, operator=True)
        if request.manifest.project.id != bound.project:
            raise ServiceError(400, "The manifest project must match the authorized project.")
        plan = compile_plan(request.manifest, bound.root)
        if plan.root_identity != bound.root_identity:
            raise ServiceError(409, "The project binding changed. Restart after owner review.")
        bound.recheck()
        return _PreviewOutput.model_validate(
            {
                "provider": plan.provider,
                "observed_providers": plan.observed_providers,
                "provider_inventory_complete": plan.provider_inventory_complete,
                "lifecycle": plan.lifecycle,
                "changes": (".alveo/project.json",) if plan.needs_create else (),
                "digest": plan.to_dict()["digest"],
            }
        )

    def _workforce(self, name: str, arguments: dict[str, object]) -> types.CallToolResult:
        from alveo.orchestration.batch_selection import dependency_groups
        from alveo.orchestration.coordinator_waves import forecast
        from alveo.registry.catalog import load_builtin_catalog

        if name not in _WORKFORCE:
            return _failure("Tool is unavailable.")
        result: ConfigModel
        if name == "team_templates":
            bound = self._project(_ProjectInput.model_validate(arguments))
            result = _Teams(templates=tuple(t.identity.id for t in load_builtin_catalog().teams))
        else:
            request = _FeatureInput.model_validate(arguments)
            bound = self._project(request)
            if request.feature.startswith("/"):
                raise ValueError("Use a project-relative feature.")
            context, text = _read_task_context(
                bound.root, request.feature, expected_root=bound.root_identity
            )
            if name == "project_status":
                groups, accepted = dependency_groups(text)
                result = _Status(completed=len(accepted), open=sum(map(len, groups)))
            else:
                projection = forecast(text, set(), 1)
                result = _Blockers(
                    missing_artifacts=len(context.missing_artifacts),
                    reasons=Counter(item["reason"] for item in projection["blocked"]),
                    truncated=projection["truncated"],
                )
        bound.recheck()
        return _success(result)

    async def list(
        self, _ctx: ServerRequestContext, params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        if params is not None and params.cursor is not None:
            raise MCPError(code=types.INVALID_PARAMS, message="Unknown tool catalog cursor.")
        catalog = (_WORKFORCE if self.workforce else _TOOL_MODELS).copy()
        if not self.workforce and self.principal.get().mcp_confirmation is not None:
            catalog["decide_run_plan"] = (
                _DecisionInput,
                Approval,
                "Record exactly the owner-confirmed review of one deferred plan. No execution.",
            )
        return types.ListToolsResult(
            tools=[
                types.Tool(
                    name=name,
                    description=description,
                    input_schema=input_model.model_json_schema(),
                    output_schema=output_model.model_json_schema(),
                    annotations=types.ToolAnnotations(read_only_hint=name != "decide_run_plan"),
                )
                for name, (input_model, output_model, description) in catalog.items()
            ]
        )

    async def call(
        self, _ctx: ServerRequestContext, params: types.CallToolRequestParams
    ) -> types.CallToolResult:
        arguments = params.arguments if params.arguments is not None else {}
        try:
            if self.workforce:
                return self._workforce(params.name, arguments)
            match params.name:
                case "alveo_profile":
                    _Empty.model_validate(arguments)
                    return _success(self._profile())
                case "project_context":
                    request = _ContextInput.model_validate(arguments)
                    return _success(self._context(request))
                case "bootstrap_preview":
                    preview = _PreviewInput.model_validate(arguments)
                    return _success(self._preview(preview))
                case "decide_run_plan" if self.principal.get().mcp_confirmation is not None:
                    decision = _DecisionInput.model_validate(arguments)
                    principal = self.principal.get()
                    bound = self._project(decision, operator=True)
                    if decision.confirmation != principal.mcp_confirmation:
                        return _failure("An exact owner confirmation is required.")
                    reviews = Reviews(bound, principal, self.config, self._check_config)
                    return _success(
                        reviews.decide(decision.confirmation.confirm_plan, decision.confirmation)
                    )
                case _:
                    return _failure("Tool is unavailable.")
        except ServiceError as exc:
            return _failure(str(exc))
        except ValidationError:
            return _failure("Invalid MCP tool arguments or result.")
        except (OSError, ValueError, RecursionError, sqlite3.Error):
            return _failure("The current project could not produce the requested result.")


async def _serve(config: Path, token_file: Path, workforce: bool) -> None:
    tools = _Tools(config, _credential(token_file), workforce=workforce)
    server = Server("ALVEO", version="1", on_list_tools=tools.list, on_call_tool=tools.call)
    server.middleware.insert(0, tools.authorize)
    stdin = _BoundedStdin(sys.stdin, sys.stdin.buffer)
    async with stdio_server(stdin=stdin) as (incoming, outgoing):
        await server.run(incoming, outgoing, server.create_initialization_options())


def run_stdio(config: Path, token_file: Path, *, workforce: bool = False) -> None:
    """Serve the pinned stdio profile. Stdout carries only SDK protocol frames."""
    if version("mcp") != _SDK or types.LATEST_PROTOCOL_VERSION != _PROTOCOL:
        raise ValueError("ALVEO MCP stdio requires SDK 2.3.0 and protocol 2026-07-28.")
    anyio.run(_serve, config, token_file, workforce)
