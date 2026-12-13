"""Read canonical Spec Kit references from an explicitly scoped project."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

from alveo.bootstrap.discovery import (
    _directory,
    _read,
    _root_path,
    _spec_feature_path,
    _unique_spec_fields,
)
from alveo.domain.canonical import ArtifactRef as ArtifactRef

_ARTIFACT_LIMIT = 1024 * 1024
_METADATA_LIMIT = 64 * 1024
_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}")
_OPTIONAL_FEATURE_ARTIFACTS = ("plan", "tasks")
_TASK_ID_FORMAT = r"T(?:00[1-9]|0[1-9][0-9]|[1-9][0-9]{2,})"
_TASK_ID = re.compile(_TASK_ID_FORMAT)
_TASK_ROW = re.compile(
    rf" {{0,3}}-[ \t]+\[(?P<state>[ xX])\][ \t]+(?P<id>{_TASK_ID_FORMAT})"
    r"(?:[ \t]+(?P<parallel>\[P\])(?=$|[ \t]))?"
    r"(?:[ \t]+\[(?P<story>US[0-9]+)\](?=$|[ \t]))?"
    r"(?:[ \t]+(?P<summary>.*))?"
)
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
_COMMENT_MARKUP = re.compile(r"(<!--|--!?>|`+)")
_SPEC_KIT_REVISIONS = {
    "1.1.3": "0282d03eb6fc3091b3deaa3a855d4030dc40cd6c",
    "1.5.0": "5e688358d1b016b4ea9ff0c06d463e0a526bdecf",
}
_CORE_STAGES = (
    "constitution",
    "specify",
    "clarify",
    "plan",
    "checklist",
    "tasks",
    "analyze",
    "implement",
    "converge",
)
_STAGE_HOSTS = {"codex": (".agents", "$"), "claude": (".claude", "/")}
_HEX_SHA = re.compile(r"[0-9a-f]{64}")


class SpecKitContextError(ValueError):
    """The project's Spec Kit context could not be read safely."""


class _MissingArtifactError(SpecKitContextError):
    """An expected path did not exist."""


@dataclass(frozen=True, slots=True)
class SpecKitStage:
    stage: str
    invocation: str
    artifact: ArtifactRef
    integrity: Literal["untracked", "matches-manifest", "locally-modified"]


@dataclass(frozen=True, slots=True)
class SpecKitCapabilities:
    version: str | None
    version_source: str | None
    reference_revision: str | None
    default_integration: str | None
    installed_integrations: tuple[str, ...]
    selected_integration: str | None
    stages: tuple[SpecKitStage, ...]
    unavailable_stages: tuple[str, ...]
    limitations: tuple[str, ...]
    execution: Literal["unverified"] = "unverified"

    def to_dict(self) -> dict[str, object]:
        return {"provider": "spec-kit", **asdict(self)}


@dataclass(frozen=True)
class SpecKitContext:
    """Current references and observed installation metadata for one project."""

    feature: str | None
    feature_source: Literal["explicit", "marker"] | None
    version: str | None
    integration: str | None
    installed_integrations: tuple[str, ...]
    artifacts: tuple[ArtifactRef, ...]
    missing_artifacts: tuple[str, ...]
    version_source: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "provider": "spec-kit",
            "version": self.version,
            "integration": self.integration,
            "installed_integrations": list(self.installed_integrations),
            "feature": self.feature,
            "feature_source": self.feature_source,
            "artifacts": [artifact.to_dict() for artifact in self.artifacts],
            "missing_artifacts": list(self.missing_artifacts),
        }


@dataclass(frozen=True)
class SpecKitTask:
    """A task from one canonical checklist."""

    id: str
    completed: bool
    summary: str
    parallel: bool
    story_id: str | None = None


@dataclass(frozen=True)
class SpecKitTaskSnapshot:
    """A task paired with the context digest for its exact source bytes."""

    context: SpecKitContext
    task: SpecKitTask


@dataclass(frozen=True)
class SpecKitTaskList:
    """Canonical source digest and ordered parsed tasks from the same read."""

    feature: str
    sha256: str
    tasks: tuple[SpecKitTask, ...]


def _feature_path(value: object, root: Path) -> PurePosixPath:
    try:
        return _spec_feature_path(value, root)
    except ValueError as exc:
        raise SpecKitContextError(
            "Invalid feature directory. Select a path within the project."
        ) from exc


def _metadata(specify_fd: int, name: str) -> dict[str, object] | None:
    try:
        data = _read(specify_fd, PurePosixPath(name), _METADATA_LIMIT)
        record = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_spec_fields)
        if not isinstance(record, dict):
            raise ValueError("Expected a JSON object")
        return record
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError) as exc:
        raise SpecKitContextError(
            f"Unable to read valid Spec Kit metadata .specify/{name}."
        ) from exc


def _label(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, str) and _LABEL.fullmatch(value):
        return value
    raise SpecKitContextError("Invalid recorded Spec Kit version or integration metadata.")


def _installation(specify_fd: int) -> tuple[str | None, str | None, tuple[str, ...], str | None]:
    record = _metadata(specify_fd, "integration.json")
    if record is None:
        legacy = _metadata(specify_fd, "init-options.json") or {}
        version = _label(legacy.get("speckit_version"))
        integration = _label(legacy.get("integration")) or _label(legacy.get("ai"))
        return version, integration, (), ".specify/init-options.json" if version else None

    values = record.get("installed_integrations", [])
    if not isinstance(values, list):
        raise SpecKitContextError("Invalid recorded Spec Kit installed integrations.")
    installed = tuple(_label(value) for value in values)
    if any(value is None for value in installed):
        raise SpecKitContextError("Invalid recorded Spec Kit installed integrations.")
    keys = list(dict.fromkeys(value for value in installed if value is not None))
    default = _label(record.get("default_integration")) or _label(record.get("integration"))
    if default is None and keys:
        default = keys[0]
    if default is not None and default not in keys:
        keys.insert(0, default)
    version = _label(record.get("version"))
    return version, default, tuple(keys), ".specify/integration.json" if version else None


def _read_artifact(
    directory_fd: int, parent: PurePosixPath, name: str, kind: str
) -> tuple[ArtifactRef, bytes]:
    path = (parent / name).as_posix()
    try:
        data = _read(directory_fd, PurePosixPath(name), _ARTIFACT_LIMIT)
    except FileNotFoundError as exc:
        raise _MissingArtifactError(f"Required Spec Kit artifact is missing: {path}") from exc
    except (OSError, ValueError) as exc:
        raise SpecKitContextError(f"Unable to safely read Spec Kit artifact {path}.") from exc
    return ArtifactRef(kind, path, hashlib.sha256(data).hexdigest()), data


def _read_context(
    root: Path, feature: str | None, *, expected_root: tuple[int, int] | None = None
) -> tuple[SpecKitContext, bytes | None]:
    try:
        project = _root_path(root)
    except ValueError as exc:
        raise SpecKitContextError("Select an explicit Spec Kit project root.") from exc

    source: Literal["explicit", "marker"] | None = None
    selected: PurePosixPath | None = None
    artifacts: list[ArtifactRef] = []
    missing: list[str] = []
    task_bytes: bytes | None = None
    try:
        with _directory(None, project.parts[1:]) as root_fd:
            if expected_root is not None:
                info = os.fstat(root_fd)
                if (info.st_dev, info.st_ino) != expected_root:
                    raise SpecKitContextError("The selected Spec Kit checkout changed.")
            with _directory(root_fd, (".specify",)) as specify_fd:
                artifacts.append(
                    _read_artifact(
                        specify_fd,
                        PurePosixPath(".specify"),
                        "memory/constitution.md",
                        "constitution",
                    )[0]
                )
                version, integration, installed, version_source = _installation(specify_fd)
                if feature is not None:
                    selected = _feature_path(feature, project)
                    source = "explicit"
                elif (marker := _metadata(specify_fd, "feature.json")) is not None:
                    selected = _feature_path(marker.get("feature_directory"), project)
                    source = "marker"

            if selected is not None:
                try:
                    with _directory(root_fd, selected.parts) as feature_fd:
                        artifacts.append(_read_artifact(feature_fd, selected, "spec.md", "spec")[0])
                        for kind in _OPTIONAL_FEATURE_ARTIFACTS:
                            name = f"{kind}.md"
                            try:
                                artifact, data = _read_artifact(feature_fd, selected, name, kind)
                            except _MissingArtifactError:
                                missing.append((selected / name).as_posix())
                                continue
                            artifacts.append(artifact)
                            if kind == "tasks":
                                task_bytes = data
                except OSError as exc:
                    raise SpecKitContextError(
                        f"Unable to open Spec Kit feature directory {selected.as_posix()}."
                    ) from exc
    except OSError as exc:
        raise SpecKitContextError("Unable to open the Spec Kit project root or .specify.") from exc

    return SpecKitContext(
        selected.as_posix() if selected is not None else None,
        source,
        version,
        integration,
        installed,
        tuple(artifacts),
        tuple(missing),
        version_source,
    ), task_bytes


def read_speckit_context(root: Path, feature: str | None = None) -> SpecKitContext:
    """Read the constitution and a selected feature's available canonical artifacts.

    An explicit feature takes precedence. Without one, the project marker may
    identify a feature for inspection. Ambient environment and directory listings
    never select a feature. A selected feature requires a spec, but a plan or
    tasks may not have been written yet.
    """
    context, _ = _read_context(root, feature)
    return context


def _observed_stages(
    root_fd: int, specify_fd: int, integration: str, limitations: list[str]
) -> tuple[SpecKitStage, ...]:
    directory, prefix = _STAGE_HOSTS[integration]
    manifest_name = f"integrations/{integration}.manifest.json"
    tracked: dict[str, str] = {}
    try:
        manifest = _metadata(specify_fd, manifest_name)
        if manifest is not None:
            files = manifest.get("files")
            if manifest.get("integration") != integration or not isinstance(files, dict):
                raise SpecKitContextError("Invalid integration manifest.")
            tracked = {
                path: digest
                for path, digest in files.items()
                if isinstance(path, str) and isinstance(digest, str) and _HEX_SHA.fullmatch(digest)
            }
    except SpecKitContextError:
        limitations.append(f"Cannot validate recorded files in .specify/{manifest_name}.")

    stages = []
    for stage in _CORE_STAGES:
        skill = f"speckit-{stage}"
        path = f"{directory}/skills/{skill}/SKILL.md"
        try:
            artifact, data = _read_artifact(root_fd, PurePosixPath("."), path, "stage-skill")
        except _MissingArtifactError:
            continue
        except SpecKitContextError:
            limitations.append(f"Cannot inspect stage file {path}.")
            continue
        if not data.strip():
            limitations.append(f"Stage file {path} is empty.")
            continue
        expected = tracked.get(path)
        integrity: Literal["untracked", "matches-manifest", "locally-modified"] = "untracked"
        if expected is not None:
            integrity = "matches-manifest" if expected == artifact.sha256 else "locally-modified"
        stages.append(SpecKitStage(stage, prefix + skill, artifact, integrity))
    return tuple(stages)


def read_speckit_capabilities(root: Path, *, integration: str | None = None) -> SpecKitCapabilities:
    """Report pinned-version host instructions observed on disk without invoking a runtime."""
    limitations = ["Stage files describe manual host invocation. Live execution is unverified."]
    stages: tuple[SpecKitStage, ...] = ()
    try:
        project = _root_path(root)
        with (
            _directory(None, project.parts[1:]) as root_fd,
            _directory(root_fd, (".specify",)) as specify_fd,
        ):
            version, default, installed, version_source = _installation(specify_fd)
            revision = _SPEC_KIT_REVISIONS.get(version) if version is not None else None
            selected = _label(integration) if integration is not None else default
            if revision is None:
                limitations.append("No supported Spec Kit version was recorded.")
            elif selected not in _STAGE_HOSTS:
                limitations.append("The selected integration has no supported stage layout.")
            elif selected not in (installed or (default,)):
                limitations.append("The selected integration is not recorded for this project.")
            elif selected is not None:
                stages = _observed_stages(root_fd, specify_fd, selected, limitations)
    except SpecKitContextError:
        raise
    except (OSError, ValueError) as exc:
        raise SpecKitContextError("Unable to open the Spec Kit project root or .specify.") from exc
    observed = {stage.stage for stage in stages}
    return SpecKitCapabilities(
        version,
        version_source,
        revision,
        default,
        installed,
        selected,
        stages,
        tuple(stage for stage in _CORE_STAGES if stage not in observed),
        tuple(limitations),
    )


def _strip_comments(line: str, comment: bool) -> tuple[str, bool]:
    """Keep visible text and carry open HTML comments across lines."""
    parts = _COMMENT_MARKUP.split(line)
    remaining_ticks = Counter(part for part in parts if part.startswith("`"))
    visible = []
    code = ""
    for part in parts:
        if part.startswith("`"):
            remaining_ticks[part] -= 1
        if comment:
            comment = part not in ("-->", "--!>")
            continue
        if code:
            if part == code:
                code = ""
        elif part == "<!--":
            comment = True
            continue
        elif remaining_ticks[part]:
            code = part
        visible.append(part)
    return "".join(visible), comment


def _task_line_offsets(text: str, *, include_headings: bool = False) -> Iterator[tuple[int, str]]:
    fence = ""
    comment = False
    for source in re.finditer(r"[^\r\n]*(?:\r\n?|\n|$)", text):
        line = source[0].rstrip("\r\n")
        match = _FENCE.fullmatch(line)
        if fence:
            if match and match[1].startswith(fence) and not match[2].strip(" \t"):
                fence = ""
            continue
        if not comment:
            if match and (match[1].startswith("~") or "`" not in match[2]):
                fence = match[1]
                continue
            if line[:4].expandtabs(4).startswith("    "):
                continue
        if comment or "<!--" in line:
            # Comment removal cannot turn a piece of other Markdown into a task row.
            was_task_row = not comment and _TASK_ROW.fullmatch(line) is not None
            line, comment = _strip_comments(line, comment)
            if not was_task_row and not (
                include_headings and re.match(r" {0,3}#{1,2}(?:[ \t]|$)", line)
            ):
                continue
        yield source.start(), line


def _task_lines(text: str) -> Iterator[str]:
    for _, line in _task_line_offsets(text):
        yield line


def _read_task_context(
    root: Path, feature: str, *, expected_root: tuple[int, int] | None = None
) -> tuple[SpecKitContext, str]:
    if not isinstance(feature, str):
        raise SpecKitContextError("Select an explicit feature directory to inspect a task.")

    context, task_bytes = _read_context(root, feature, expected_root=expected_root)
    if task_bytes is None:
        raise SpecKitContextError(f"Spec Kit artifact is missing: {context.feature}/tasks.md")
    try:
        return context, task_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise SpecKitContextError("Spec Kit tasks.md must be UTF-8.") from exc


def _parsed_task_rows(text: str) -> Iterator[tuple[SpecKitTask, int]]:
    seen: set[str] = set()
    for offset, line in _task_line_offsets(text):
        match = _TASK_ROW.fullmatch(line)
        if not match:
            continue
        identifier = match["id"]
        if identifier in seen:
            raise SpecKitContextError(f"Duplicate Spec Kit task ID {identifier} in tasks.md.")
        seen.add(identifier)
        task = SpecKitTask(
            identifier,
            match["state"] != " ",
            (match["summary"] or "").strip(),
            match["parallel"] is not None,
            match["story"],
        )
        yield task, offset + match.start("state")


def _parsed_tasks(text: str) -> Iterator[SpecKitTask]:
    for task, _ in _parsed_task_rows(text):
        yield task


def list_speckit_tasks(root: Path, feature: str) -> SpecKitTaskList:
    """Return one bounded canonical task snapshot without changing the source file."""
    context, text = _read_task_context(root, feature)
    tasks: list[SpecKitTask] = []
    for task in _parsed_tasks(text):
        if len(tasks) == 4096:
            raise SpecKitContextError("Spec Kit task listing exceeds the supported task limit.")
        if not task.summary:
            raise SpecKitContextError(f"Spec Kit task {task.id} needs a visible summary.")
        tasks.append(task)
    source = next(ref for ref in context.artifacts if ref.kind == "tasks")
    if context.feature is None:
        raise SpecKitContextError("Select an explicit feature directory to inspect tasks.")
    return SpecKitTaskList(context.feature, source.sha256, tuple(tasks))


def read_speckit_task_snapshot(
    root: Path, feature: str, task_id: str, *, expected_root: tuple[int, int] | None = None
) -> SpecKitTaskSnapshot:
    """Select an unambiguous canonical task with the digest of its source bytes."""
    if not isinstance(task_id, str) or not _TASK_ID.fullmatch(task_id):
        raise SpecKitContextError("Invalid Spec Kit task ID. Use a canonical ID such as T001.")
    context, text = _read_task_context(root, feature, expected_root=expected_root)
    task = None
    for parsed in _parsed_tasks(text):
        if parsed.id == task_id:
            task = parsed
    if task is None:
        raise SpecKitContextError(f"Spec Kit task {task_id} was not found in tasks.md.")
    if not task.summary:
        raise SpecKitContextError(f"Spec Kit task {task_id} is missing a summary in tasks.md.")
    return SpecKitTaskSnapshot(context, task)
