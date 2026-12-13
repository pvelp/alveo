"""Read-only adapters for reviewed upstream Learning Loop records.

The native release sources are core/tools/aidlc-learnings.ts, aidlc-audit.ts,
aidlc-learned-date.ts and aidlc-state.ts at NATIVE. The collaborative event and
ID calculation are defined in lambda/agentcore/commands/record-learning.js at
COLLAB. The owner supplies the crosswalk to the reviewed local attempt because
neither Learning Loop event carries an ALVEO package identity.
"""

import hashlib
import json
import re
from datetime import datetime
from pathlib import PurePosixPath
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator

from alveo.bootstrap.discovery import _safe_relative
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, StableId
from alveo.domain.roles import SchemaV1
from alveo.learning.experience import _digest
from alveo.orchestration.profile import read_upstream_catalog

type Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
type Provider = Literal["native", "collaborative"]
type Trigger = Literal["reviewed-gate", "operation", "operation-completed"]
type Key = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}$")]
type Number = Annotated[int, Field(ge=1, le=1_000_000)]
type Label = Annotated[str, StringConstraints(min_length=1, max_length=512)]
NATIVE = "a278ff752ef08068e491adaebd191767e4e203d9"
COLLAB = "21f0d7d565c9577a5d2e2d420fa0f2a4a0aa1891"


class EvolutionImportError(ValueError):
    """Safe diagnostic independent of the original project content."""


class InputRef(ConfigModel):
    path: Label
    sha256: Digest

    @field_validator("path")
    @classmethod
    def _relative(cls, value: str) -> str:
        path = _safe_relative(value)
        if path.as_posix() != value or any(p.startswith(".") for p in path.parts):
            raise ValueError("An exact visible project-local reference is required.")
        return value


class Origin(ConfigModel):
    intent: Key
    stage: StableId
    space: StableId | None = None
    project: Key | None = None
    execution: Key | None = None
    stage_instance: Key | None = None


class CaptureGrant(ConfigModel):
    schema_version: SchemaV1
    binding: Digest
    actor: Literal["local-evolution-owner"]
    retain_private_receipt: bool
    upstream: Provider
    release: Label
    commit: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{40}$")]
    trigger: Trigger
    selection: Literal["learning", "no-learning"] = "learning"
    feature: Label
    task: Annotated[str, StringConstraints(pattern=r"^T[0-9]{3,}$")]
    local_attempt: Number
    upstream_attempt: Number
    accepted_event: Annotated[str, StringConstraints(pattern=r"^scheduler-[a-f0-9]{32}$")]
    accepted_sha256: Digest
    origin: Origin
    receipt: InputRef
    corroboration: InputRef
    completion: InputRef | None = None


def _fields(block: str, heading: str, event: str) -> dict[str, str]:
    lines = block.strip().splitlines()
    if not lines or lines[0] != f"## {heading}" or lines[-1] != "---":
        raise EvolutionImportError("The selected upstream audit block is invalid.")
    fields = {}
    for line in lines[1:-1]:
        if not line:
            continue
        match = re.fullmatch(r"\*\*([A-Za-z -]{1,40})\*\*: ([^\r\n]{1,2048})", line)
        if match is None or match[1] in fields:
            raise EvolutionImportError("The selected upstream audit fields are ambiguous.")
        fields[match[1]] = match[2]
    stamp = fields.pop("Timestamp", "")
    if fields.pop("Event", None) != event or not re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?Z", stamp
    ):
        raise EvolutionImportError("The selected audit event has no supported identity.")
    datetime.fromisoformat(stamp)
    return fields


def _native(grant: CaptureGrant, receipt: bytes, rule: bytes) -> str:
    origin = grant.origin
    if not origin.space or any((origin.project, origin.execution, origin.stage_instance)):
        raise EvolutionImportError("Native capture needs the exact intent and space.")
    fields = _fields(receipt.decode(), "Rule Learned", "RULE_LEARNED")
    path = f"aidlc/spaces/{origin.space}/memory/project.md"
    if (
        set(fields) != {"Stage", "Candidate-ID", "Content-Hash", "Destination", "Heading", "Source"}
        or fields["Stage"] != origin.stage
        or fields["Source"] not in ("orchestrator", "user_addition")
        or fields["Destination"] != "<project-dir>/" + path
        or grant.corroboration.path != path
        or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", fields["Candidate-ID"])
        or not re.fullmatch("[a-f0-9]{64}", fields["Content-Hash"])
    ):
        raise EvolutionImportError("The native learning is outside the authorized source.")
    cid = f"<!-- cid:{origin.intent}:{origin.stage}:{fields['Content-Hash']} -->"
    section = None
    matches = 0
    for line in rule.decode().splitlines():
        if line.startswith("## "):
            section = line
        if not line.endswith(" " + cid):
            continue
        body = line[: -len(cid) - 1]
        match = re.fullmatch(
            r"- (.{1,4096}) (?:\(learned \d{4}-\d\d-\d\d\)|<!-- learned \d{4}-\d\d-\d\d -->)", body
        )
        if (
            section != fields["Heading"]
            or not match
            or hashlib.sha256(match[1].encode()).hexdigest() != fields["Content-Hash"]
        ):
            raise EvolutionImportError("The native correction disagrees with its durable rule.")
        matches += 1
    if matches != 1:
        raise EvolutionImportError("The authorized native rule is absent or ambiguous.")
    return _digest([origin.space, origin.intent, origin.stage, fields["Content-Hash"]])


def _collaborative(grant: CaptureGrant, receipt: bytes, context: bytes) -> str:
    origin = grant.origin
    row = decode_document(receipt, as_json=True)
    call = decode_document(context, as_json=True)
    if (
        origin.space
        or not all((origin.execution, origin.project, origin.stage_instance))
        or not isinstance(row, dict)
        or not isinstance(call, dict)
        or set(row)
        != {
            "type",
            "executionId",
            "stageInstanceId",
            "unitSlug",
            "sectionIndex",
            "actor",
            "summary",
            "detail",
        }
        or set(call)
        - {
            "projectId",
            "intentId",
            "executionId",
            "stageInstanceId",
            "stageId",
            "unitSlug",
            "sectionIndex",
            "learnings",
            "recordedBy",
            "recordedByName",
        }
    ):
        raise EvolutionImportError("The selected collaborative gate event is invalid.")
    text = call.get("learnings")
    if (
        not isinstance(text, str)
        or not text.strip()
        or len(text.strip().encode("utf-16-le")) > 8000
    ):
        raise EvolutionImportError(
            "The selected collaborative learning is outside supported bounds."
        )
    value = text.strip()
    first_line = next(line for line in re.split(r"\r?\n", value) if line.strip())
    title = re.split(r"(?<=[.!?])\s", first_line, maxsplit=1)[0].strip()
    if len(title.encode("utf-16-le")) > 160:
        title = title.encode("utf-16-le")[:158].decode("utf-16-le") + "…"
    author = call.get("recordedByName") or "Someone"
    summary = f"{author} recorded a learning at the {origin.stage} gate: {title}"
    ident = (
        f"gate-learning-{origin.stage}-"
        + hashlib.sha256(f"{origin.stage_instance}\x00{value}".encode()).hexdigest()[:12]
    )
    if (
        call.get("projectId") != origin.project
        or call.get("intentId") != origin.intent
        or call.get("executionId") != origin.execution
        or row.get("executionId") != origin.execution
        or call.get("stageInstanceId") != origin.stage_instance
        or row.get("stageInstanceId") != origin.stage_instance
        or call.get("stageId") != origin.stage
        or row.get("type") != "v2.learning.recorded"
        or row.get("summary") != summary
        or row.get("detail") != {"id": ident, "layer": "project-learnings"}
        or row.get("actor") != (call.get("recordedByName") or call.get("recordedBy") or "human")
        or row.get("unitSlug") != call.get("unitSlug")
        or row.get("sectionIndex") != call.get("sectionIndex")
    ):
        raise EvolutionImportError(
            "The durable event disagrees with its selected gate and project."
        )
    return _digest(
        [
            origin.project,
            origin.intent,
            origin.execution,
            origin.stage_instance,
            origin.stage,
            value,
        ]
    )


def validate_selection(grant: CaptureGrant) -> None:
    versions = {"native": ("2.12.0", NATIVE), "collaborative": ("2.5.1", COLLAB)}
    if (grant.release, grant.commit) != versions[grant.upstream]:
        raise EvolutionImportError("The selected upstream release is unsupported.")

    def exported(ref: InputRef, suffix: str) -> bool:
        path = PurePosixPath(ref.path)
        return path.parent == PurePosixPath("evolution-imports") and path.suffix == suffix

    origin = grant.origin
    audit_parent = PurePosixPath(
        "aidlc", "spaces", origin.space or "", "intents", origin.intent, "audit"
    )

    def shard(ref: InputRef) -> bool:
        path = PurePosixPath(ref.path)
        return path.parent == audit_parent and path.suffix == ".md"

    if grant.selection == "no-learning":
        if (
            grant.upstream != "native"
            or grant.trigger != "operation-completed"
            or not origin.space
            or any((origin.project, origin.execution, origin.stage_instance))
            or not exported(grant.receipt, ".md")
            or not shard(grant.corroboration)
            or grant.completion is not None
        ):
            raise EvolutionImportError("An exact terminal native audit selection is required.")
    elif grant.upstream == "native":
        if (
            not origin.space
            or any((origin.project, origin.execution, origin.stage_instance))
            or not exported(grant.receipt, ".md")
            or grant.corroboration.path != f"aidlc/spaces/{origin.space}/memory/project.md"
        ):
            raise EvolutionImportError("The authorized native source layout is unsupported.")
    elif (
        origin.space
        or not all((origin.execution, origin.project, origin.stage_instance))
        or not exported(grant.receipt, ".json")
        or not exported(grant.corroboration, ".json")
    ):
        raise EvolutionImportError("The authorized collaborative source layout is unsupported.")
    if grant.selection == "learning" and grant.trigger == "operation-completed":
        if grant.upstream != "native" or grant.completion is None or not shard(grant.completion):
            raise EvolutionImportError("A scoped final native workflow audit shard is required.")
    elif grant.completion is not None:
        raise EvolutionImportError("Unexpected final workflow evidence.")
    selected = PurePosixPath(grant.receipt.path)
    if not selected.is_relative_to("evolution-imports") or grant.receipt == grant.corroboration:
        raise EvolutionImportError("Select an explicitly authorized local receipt export.")
    stages = {
        stage["id"]: stage["phase"] for stage in json.loads(read_upstream_catalog())["stages"]
    }
    if grant.upstream == "native" and grant.origin.stage not in stages:
        raise EvolutionImportError("The stage is absent from the pinned native catalog.")
    if (
        grant.trigger in ("operation", "operation-completed")
        and stages.get(grant.origin.stage) != "operation"
    ):
        raise EvolutionImportError("An explicit mapped Operation checkpoint is required.")


# Optional WORKFLOW_COMPLETED metadata from the pinned state and usage emitters.
# It remains in the source shard; only its exact digest enters private provenance.
_USAGE_TOTALS = {"Tokens In", "Tokens Out", "Cache Read", "Cache Write"}
_USAGE_FIELDS = _USAGE_TOTALS | {
    "Cost USD",
    "By Model",
    "By Agent",
    "Tokens By Model",
    "Tokens By Agent",
}


def _terminal(raw: bytes) -> list[str]:
    blocks = raw.decode().strip().split("\n---\n")
    if len(blocks) < 2:
        raise EvolutionImportError("The selected workflow has no supported final Operation proof.")
    phase = _fields(blocks[-2] + "\n---", "Phase Verification", "PHASE_VERIFIED")
    workflow = _fields(blocks[-1], "Workflow Completion", "WORKFLOW_COMPLETED")
    if (
        phase != {"Phase boundary": "operation → end"}
        or not {"Scope", "Details"} <= workflow.keys()
        or workflow.keys() - ({"Scope", "Details", "Reason"} | _USAGE_FIELDS)
        or (
            workflow.keys() & _USAGE_FIELDS
            and not all(re.fullmatch(r"[0-9]+", workflow.get(key, "")) for key in _USAGE_TOTALS)
        )
        or not re.fullmatch(
            r"Scope: " + re.escape(workflow["Scope"]) + r", [1-9][0-9]{0,4} stages completed",
            workflow["Details"],
        )
    ):
        raise EvolutionImportError("The selected workflow has no supported final Operation proof.")
    return [block.strip() + "\n\n---" for block in blocks[:-1]]


def project_receipt(
    grant: CaptureGrant, receipt: bytes, other: bytes, completion: bytes | None
) -> str:
    validate_selection(grant)
    if grant.selection == "no-learning":
        blocks = _terminal(other)
        if blocks[-1] != receipt.decode().strip() or re.search(
            rb"(?m)^(?:- )?\*\*Event\*\*: RULE_LEARNED\s*$", other
        ):
            raise EvolutionImportError(
                "The selected terminal shard is not an empty learning source."
            )
        return _digest([grant.origin.space, grant.origin.intent, grant.corroboration.sha256])
    if grant.trigger == "operation-completed":
        if completion is None or _terminal(completion)[:-1].count(receipt.decode().strip()) != 1:
            raise EvolutionImportError(
                "The final scoped shard does not contain the selected learning."
            )
    if grant.upstream == "native":
        return _native(grant, receipt, other)
    return _collaborative(grant, receipt, other)
