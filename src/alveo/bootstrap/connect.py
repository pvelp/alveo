"""Chat setup uses the same wizard answers, discovery and approval checks as setup."""

import hashlib
import hmac
from pathlib import Path
from typing import Literal

from alveo.bootstrap.discovery import _discovery_root, _root_path
from alveo.bootstrap.project import (
    BootstrapError,
    _identity,
    _json_bytes,
    apply_plan,
    compile_plan,
    registered_manifest,
    registration_status,
)
from alveo.bootstrap.recommendations import Focus, recommend
from alveo.bootstrap.team import SOFTWARE_STARTER
from alveo.bootstrap.wizard import WizardSession, _starter_provider
from alveo.config import BootstrapManifest
from alveo.config.models import RuntimeId, SpecProviderId

type Team = Literal["starter", "solo"]


def _configuration(
    root: Path, team: Team | None, runtime: RuntimeId | None, provider: SpecProviderId | None
) -> BootstrapManifest:
    if provider == "auto":
        provider = None
    if registration_status(root)["status"] == "registered":
        manifest, owner, _ = registered_manifest(root)
        if manifest.project.kind != "software":
            raise BootstrapError("Use setup for a standalone project.")
        if (
            (provider is not None and owner != provider)
            or (
                runtime is not None
                and (not manifest.runtime or manifest.runtime.default != runtime)
            )
            or (
                team == "starter"
                and (manifest.team.template != SOFTWARE_STARTER or manifest.team.mode == "solo")
            )
            or (team == "solo" and manifest.team.mode != "solo")
        ):
            raise BootstrapError("The selection conflicts with the registered project. Run status.")
        return manifest

    wizard = WizardSession.start(root)
    wizard.answer("software")
    wizard.answer("skip")
    wizard.answer(provider or _starter_provider(root))
    wizard.answer(runtime or "skip")
    wizard.answer("defaults" if team == "solo" else "starter")
    return wizard.manifest()


def project_connection(
    root: Path,
    *,
    team: Team | None,
    runtime: RuntimeId | None,
    provider: SpecProviderId | None,
    focus: Focus,
    approval: str | None,
) -> dict[str, object]:
    root = _root_path(root)
    with _discovery_root(root) as project:
        manifest = _configuration(root, team, runtime, provider)
        plan = compile_plan(manifest, root)
        if plan.root_identity != _identity(project):
            raise BootstrapError("Project root changed during preview.")
    preview = plan.to_dict()
    result: dict[str, object] = {
        "project_id": manifest.project.id,
        "runtime": manifest.runtime.default if manifest.runtime else None,
        "team_mode": manifest.team.mode,
        "focus": focus,
        "recommendations": recommend(manifest, focus),
        "preview": preview,
        "task_sent": False,
    }
    # Bind the advice shown in chat as well as the exact setup operation.
    # Local availability can change without altering the registration.
    digest = hashlib.sha256(_json_bytes(result)).hexdigest()
    changed = False
    if approval is not None:
        if not approval.isascii() or not hmac.compare_digest(digest, approval):
            raise BootstrapError("Approval does not match the current connection preview.")
        changed = apply_plan(plan, str(preview["digest"]))
    return {**result, "digest": digest, "changed": changed, "status": registration_status(root)}
