"""Portable bootstrap assets and a manifest draft for assisted or manual setup."""

from importlib.resources import files
from pathlib import Path
from typing import Literal

from alveo.bootstrap.project import compile_plan
from alveo.config import BootstrapManifest
from alveo.config.models import RuntimeId, SpecProviderId

type BootstrapKind = Literal["software", "standalone"]
type BootstrapRuntime = Literal["codex", "claude-code"]
BOOTSTRAP_SKILL_ID = "alveo-bootstrap"
NATIVE_LAYOUT = {"codex": ("AGENTS.md", ".agents"), "claude-code": ("CLAUDE.md", ".claude")}


def bootstrap_skill() -> bytes:
    return files("alveo").joinpath("catalog", "skills", BOOTSTRAP_SKILL_ID, "SKILL.md").read_bytes()


def draft_manifest(
    project_id: str,
    kind: BootstrapKind,
    *,
    runtime: RuntimeId | None = None,
    provider: SpecProviderId | None = None,
) -> BootstrapManifest:
    draft: dict[str, object] = {
        "schema_version": 1,
        "project": {"id": project_id, "kind": kind, "roots": ["."]},
    }
    if runtime is not None:
        draft["runtime"] = {"default": runtime}
    if provider is not None:
        draft["specification"] = {
            "provider": provider,
            "required": provider != "none" and kind == "software",
        }
    return BootstrapManifest.model_validate(draft)


def draft_report(
    manifest: BootstrapManifest, *, preview_root: Path | None = None
) -> dict[str, object]:
    result: dict[str, object] = {"manifest": manifest.model_dump(mode="json", exclude_none=True)}
    if preview_root is not None:
        result["preview"] = compile_plan(manifest, preview_root).to_dict()
    return result


def guide(runtime: BootstrapRuntime) -> dict[str, object]:
    """Return packaged static instructions and validated manual examples."""
    assets = files("alveo").joinpath("bootstrap", "assets")
    instruction_name, skill_root = NATIVE_LAYOUT[runtime]
    return {
        "runtime": runtime,
        "files": {
            instruction_name: assets.joinpath("AGENTS.md").read_text(encoding="utf-8"),
            "BOOTSTRAP.md": assets.joinpath("BOOTSTRAP.md").read_text(encoding="utf-8"),
            f"{skill_root}/skills/{BOOTSTRAP_SKILL_ID}/SKILL.md": bootstrap_skill().decode("utf-8"),
        },
        "manual_examples": [
            draft_manifest("example", "software").model_dump(mode="json", exclude_none=True),
            draft_manifest("personal", "standalone").model_dump(mode="json", exclude_none=True),
        ],
    }
