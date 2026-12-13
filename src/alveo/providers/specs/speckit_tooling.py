"""Inspect Spec Kit tooling and serve the approved, local references hook."""

import hashlib
import re
from pathlib import Path, PurePosixPath

import yaml

from alveo.bootstrap.discovery import _directory, _read, _root_path
from alveo.config.loader import _load_yaml
from alveo.context.feature import _digest, bind_speckit_task
from alveo.domain.canonical import ArtifactRef
from alveo.orchestration.runs import _project
from alveo.providers.specs.speckit import (
    _CORE_STAGES,
    SpecKitContextError,
    read_speckit_capabilities,
)
from alveo.security.authority import AuthorityRole, AuthorityRoster, authorize_action
from alveo.security.policy import (
    Action,
    Disposition,
    PolicyContext,
    PolicyScope,
    Principal,
    Resource,
)

_HOOK_CONFIG = PurePosixPath(".specify/extensions.yml")
_HOOK_EVENTS = {f"{edge}_{stage}" for edge in ("before", "after") for stage in _CORE_STAGES}
_COMMAND = re.compile(r"speckit\.[a-z][a-z0-9.-]{0,119}")
_MCP_READ_TOOLS = ("specify_artifact_info", "specify_artifact_list", "specify_workflow_list")
_TOOLING_REVISION = "5e688358d1b016b4ea9ff0c06d463e0a526bdecf"
REFERENCE_ACTION = Action(capability="speckit.alveo.references", operation="after_analyze")


def _reference_hook(
    root: Path, feature: str, task: str
) -> tuple[Resource, tuple[ArtifactRef, ...]]:
    project = _project(root)
    binding, snapshot = bind_speckit_task(project.root, feature, task)
    capabilities = read_speckit_capabilities(project.root)
    stage = next((s for s in capabilities.stages if s.stage == "analyze"), None)
    try:
        with _directory(None, project.root.parts[1:]) as fd:
            raw = _read(fd, _HOOK_CONFIG, 64 * 1024)
        hooks = _configured_hooks(raw)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise SpecKitContextError("Invalid Spec Kit extension configuration.") from exc
    if (
        capabilities.reference_revision != _TOOLING_REVISION
        or stage is None
        or not any(hook["local_reference"] for hook in hooks)
    ):
        raise SpecKitContextError("The requested reference hook is unsupported.")
    digest = _digest(
        [
            REFERENCE_ACTION.capability,
            REFERENCE_ACTION.operation,
            _TOOLING_REVISION,
            project.registration_instance,
            binding.to_dict(),
            task,
            stage.artifact.to_dict(),
            hashlib.sha256(raw).hexdigest(),
        ]
    )
    return Resource(
        tenant_id=project.scope.tenant_id,
        project_id=project.scope.project_id,
        object_id=f"{binding.feature}/{task}",
        version=digest,
        audience="local",
    ), snapshot.context.artifacts


def preview_reference_hook(root: Path, feature: str, task: str) -> Resource:
    """Return the exact scope and digest to present to the owner."""
    return _reference_hook(root, feature, task)[0]


def dispatch_reference_hook(
    root: Path,
    feature: str,
    task: str,
    *,
    approver: Principal,
    approved_sha256: str,
    roster: AuthorityRoster,
    policy: PolicyContext,
) -> tuple[ArtifactRef, ...]:
    """Use trusted identity and policy inputs for one explicit, read-only local export."""
    current, references = _reference_hook(root, feature, task)
    decision = authorize_action(
        approver,
        PolicyScope(approver, current, REFERENCE_ACTION),
        current,
        REFERENCE_ACTION,
        AuthorityRole.HUMAN_APPROVER,
        roster,
        policy,
    )
    if approved_sha256 != current.version or decision.disposition is not Disposition.ALLOW:
        raise SpecKitContextError("Current owner approval and local read permission required.")
    return references


def _configured_hooks(data: bytes) -> list[dict[str, object]]:
    config = _load_yaml(data.decode("utf-8-sig"))
    if not isinstance(config, dict) or not isinstance(hooks := config.get("hooks", {}), dict):
        raise ValueError("Invalid hooks mapping")
    result: list[dict[str, object]] = []
    for event, entries in hooks.items():
        if not isinstance(entries, list):
            raise ValueError("Invalid hook list")
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("Invalid hook")
            command = entry.get("command")
            enabled = entry.get("enabled", True)
            optional = entry.get("optional", True)
            if type(enabled) is not bool or type(optional) is not bool:
                raise ValueError("Invalid hook flags")
            if event not in _HOOK_EVENTS:
                status = "unsupported-event"
            elif not isinstance(command, str) or not _COMMAND.fullmatch(command):
                status = "unsupported-command"
            elif not enabled:
                status = "disabled"
            elif entry.get("condition") not in (None, ""):
                status = "conditional"
            else:
                status = "requires-approved-local-dispatch"
            result.append(
                {
                    "event": event if event in _HOOK_EVENTS else None,
                    "command": (
                        command
                        if isinstance(command, str) and _COMMAND.fullmatch(command)
                        else None
                    ),
                    "optional": optional,
                    "status": status,
                    "local_reference": (
                        event == REFERENCE_ACTION.operation
                        and status == "requires-approved-local-dispatch"
                        and len(entries) == 1
                        and entry.get("extension") == "alveo"
                        and command == REFERENCE_ACTION.capability
                        and optional
                        and entry.keys()
                        <= {"extension", "command", "optional", "enabled", "condition"}
                    ),
                }
            )
    return result


def inspect_speckit_tooling(root: Path, *, integration: str | None = None) -> dict[str, object]:
    """Report pinned read-only capabilities without executing hooks or contacting a server."""
    root = _root_path(root)
    capabilities = read_speckit_capabilities(root, integration=integration)
    pinned = capabilities.reference_revision == _TOOLING_REVISION
    status = "unsupported-version"
    reference = None
    hooks = []
    if pinned:
        try:
            with _directory(None, root.parts[1:]) as root_fd:
                data = _read(root_fd, _HOOK_CONFIG, 64 * 1024)
            hooks = _configured_hooks(data)
            reference = ArtifactRef(
                "extensions", str(_HOOK_CONFIG), hashlib.sha256(data).hexdigest()
            ).to_dict()
            status = "observed"
        except FileNotFoundError:
            status = "not-configured"
        except (OSError, ValueError, yaml.YAMLError) as exc:
            raise SpecKitContextError("Invalid Spec Kit extension configuration.") from exc
    return {
        **capabilities.to_dict(),
        "extensions": {
            "status": status,
            "configuration": reference,
            "hooks": hooks,
            "dispatch": (
                "owner-approved-local-references"
                if any(hook["local_reference"] for hook in hooks)
                and any(stage.stage == "analyze" for stage in capabilities.stages)
                else "unsupported"
            ),
        },
        "mcp": {
            "transport": "stdio" if pinned else None,
            "allowed_after_discovery": _MCP_READ_TOOLS if pinned else (),
            "requires_discovery": True,
            "execution": "unverified",
        },
    }
