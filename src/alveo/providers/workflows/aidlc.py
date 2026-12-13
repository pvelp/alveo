"""AWS Labs AI-DLC 2.12.0 evidence and single-owner native intent dispatch.

The trusted host measures the installed release and supplies isolated CLI results
and live authorization. Neither a validation result nor a checkpoint grants access.
"""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Literal, Protocol

from alveo.bootstrap.discovery import _directory, _read, discover_project
from alveo.bootstrap.project import _lock_project
from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.context.feature import _digest
from alveo.orchestration.profile import read_upstream_catalog
from alveo.orchestration.runs import _journal_id, _Project, _project
from alveo.providers.specs.aidlc_bridge import _read_native_state
from alveo.storage import EventInput, LocalEventStore

_REVISION = "a278ff752ef08068e491adaebd191767e4e203d9"
_SHA = re.compile("[0-9a-f]{64}")
_NAME = re.compile("[a-z0-9][a-z0-9-]{0,80}")
_UUID = re.compile("[a-f0-9]{8}-[a-f0-9]{4}-7[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}")
# Verified full-runtime assets from the signed v2.12.0 release inventory.
_DISTRIBUTION = "8d860e5e4bc367d13590442e9a615a2e42016a21eff68d25e5f759c5e34ff2cc"
_BINARIES = {
    "5f281d11ca4e008bbecc43de65fd8ec72f28e025d09a55a86a4367e567f8554f",
    "bab757263f73f783aed364f5c87e63348d6ebe7d170af3c3ff8941b0800ef2b0",
    "f7fd811befc7b4ae9daab3aa9685897094ede1eb0d8251d4d48c9fa2bd227930",
    "4894929eb259ce5f119cee40a40e68b60c3c976cc1c61086e6b9e65ffa4e42a7",
}


def _stages() -> dict[str, str]:
    catalog = json.loads(read_upstream_catalog())
    if catalog["release"] != "2.12.0" or catalog["commit"] != _REVISION:
        raise ValueError("Unsupported AI-DLC catalog.")
    return {stage["id"]: stage["phase"] for stage in catalog["stages"]}


@dataclass(frozen=True)
class Release:
    binary: str
    distribution: str


@dataclass(frozen=True)
class Profile:
    release: Release
    revision: str = _REVISION

    def __post_init__(self) -> None:
        if (
            self.revision != _REVISION
            or self.release.binary not in _BINARIES
            or self.release.distribution != _DISTRIBUTION
        ):
            raise ValueError("The reviewed AI-DLC release is unsupported.")


def qualify(expected: Release, observed: Release, code: int, stdout: bytes) -> Profile:
    """Bind the host's measured pins to the captured 'aidlc version' response."""
    if expected != observed or code != 0 or stdout.strip() != b"aidlc 2.12.0 (runtime 2.12.0)":
        raise ValueError("AI-DLC release qualification failed.")
    _stages()
    return Profile(observed)


type Status = Literal["success", "failure", "blocked", "skipped", "not-run"]


@dataclass(frozen=True)
class Evidence:
    profile: Profile
    source: str
    input_sha256: str
    code: int
    response_sha256: str
    upstream: str | None
    status: Status
    approves_gate: Literal[False] = False


def _json(raw: bytes) -> object:
    if len(raw) > 65536:
        raise ValueError("Oversized AI-DLC response.")
    return json.loads(
        raw.decode(), object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
    )


def plugin_evidence(profile: Profile, plugin_sha256: str, code: int, raw: bytes) -> Evidence:
    """Normalize 'plugin validate <root> --json' for a measured, isolated input."""
    status: Status = "blocked"
    upstream = None
    try:
        data = _json(raw)
        if (
            _SHA.fullmatch(plugin_sha256)
            and isinstance(data, dict)
            and set(data) == {"valid", "errors", "warnings"}
            and all(isinstance(data[k], list) for k in ("errors", "warnings"))
            and all(
                isinstance(row, dict)
                and set(row) == {"file", "rule", "message", "fix"}
                and all(isinstance(v, str) for v in row.values())
                for row in data["errors"] + data["warnings"]
            )
        ):
            if data["valid"] is True:
                upstream = "valid"
                if code == 0 and not data["errors"]:
                    status = "success"
            elif data["valid"] is False:
                upstream = "invalid"
                if code == 1 and data["errors"]:
                    status = "failure"
    except (ValueError, RecursionError):
        pass
    return Evidence(
        profile,
        "plugin.validate",
        plugin_sha256,
        code,
        hashlib.sha256(raw).hexdigest(),
        upstream,
        status,
    )


@dataclass(frozen=True)
class Sensor:
    fire_id: str
    sensor_id: str
    stage: str
    output_path: str
    sha256: str

    def __post_init__(self) -> None:
        path = PurePosixPath(self.output_path)
        if (
            not re.fullmatch("[a-f0-9]{8}", self.fire_id)
            or self.sensor_id not in {"required-sections", "traceability", "upstream-coverage"}
            or self.stage not in _stages()
            or not _SHA.fullmatch(self.sha256)
            or not self.output_path.startswith("aidlc/spaces/")
            or ".." in path.parts
            or path.as_posix() != self.output_path
            or not self.output_path.isprintable()
            or "\\" in self.output_path
        ):
            raise ValueError("Unsupported Sensor binding.")

    @property
    def argv(self) -> tuple[str, ...]:
        return (
            "engine",
            "sensor",
            "fire",
            self.sensor_id,
            "--stage",
            self.stage,
            "--output-path",
            self.output_path,
            "--fire-id",
            self.fire_id,
        )


def sensor_evidence(
    profile: Profile, root: Path, sensor: Sensor, code: int, raw: bytes
) -> Evidence:
    """A trusted sandbox supplies the actual response for this exact invocation."""
    status: Status = "blocked"
    upstream = None
    try:
        data = _json(raw)
        if not isinstance(data, dict):
            raise ValueError
        result = data.get("result")
        if isinstance(result, str) and _NAME.fullmatch(result):
            upstream = result
        identity = {k: getattr(sensor, k) for k in ("fire_id", "sensor_id", "stage", "output_path")}
        if (
            code != 0
            or any(data.get(k) != v for k, v in identity.items())
            or "detail_path" not in data
            or set(data) - set(identity) - {"result", "detail_path", "note"}
            or ("note" in data and (not isinstance(data["note"], str) or not data["note"].strip()))
        ):
            raise ValueError
        with _directory(None, root.resolve(strict=True).parts[1:]) as fd:
            observed = _read(fd, PurePosixPath(sensor.output_path), 1024 * 1024)
        if hashlib.sha256(observed).hexdigest() != sensor.sha256:
            raise ValueError
        if result == "failed" and isinstance(data["detail_path"], str):
            status = "failure"
        elif data["detail_path"] is None:
            if result == "passed":
                status = "not-run" if "note" in data else "success"
            elif result == "could-not-run":
                status = "not-run"
            elif result == "budget-override":
                status = "skipped"
    except (ValueError, OSError, RecursionError):
        pass
    return Evidence(
        profile,
        "sensor." + sensor.sensor_id + "." + sensor.fire_id,
        _digest(asdict(sensor)),
        code,
        hashlib.sha256(raw).hexdigest(),
        upstream,
        status,
    )


@dataclass(frozen=True)
class NativeRequest:
    root: Path
    registration: str
    journal: str
    profile: Profile
    space: str
    intent: str
    directory: str
    parent: str
    state_sha256: str
    binding_sha256: str
    completed: bool
    command: Literal["/aidlc"] = "/aidlc"

    @property
    def digest(self) -> str:
        return _digest({**asdict(self), "root": str(self.root)})


class NativeHost(Protocol):
    """Recheck pins, active intent, human gates, isolation and grants at invocation.

    Dispatch only to the scoped native harness. Return its observed state digest.
    Never dispatch a shell command or accept an unverified worker's state claim.
    """

    def authorize(self, request: NativeRequest) -> bool: ...
    def invoke(self, request: NativeRequest) -> str: ...


def _observe(
    project: _Project,
    store: LocalEventStore,
    profile: Profile,
    space: str,
    intent: str,
    parent: str,
    *,
    allow_completion: bool = False,
) -> NativeRequest:
    if (
        project.provider != "none"
        or project.kind != "software"
        or project.lifecycle != "ai-dlc"
        or not isinstance(profile, Profile)
        or not _NAME.fullmatch(space)
        or not _UUID.fullmatch(intent)
        or not _NAME.fullmatch(parent)
    ):
        raise ValueError("Only an explicit AI-DLC-owned software intent can resume.")
    inventory = discover_project(project.root)
    if inventory.root_providers or not inventory.provider_inventory_complete:
        raise ValueError("Reconcile canonical provider ownership before native delegation.")
    base = PurePosixPath("aidlc/spaces") / space / "intents"
    with _directory(None, project.root.parts[1:]) as fd:
        try:
            pin = _read(fd, PurePosixPath(".aidlc-version"), 256).decode().strip()
        except FileNotFoundError:
            pin = None
        if pin is not None and pin != "2.12.0":
            raise ValueError("An incompatible project release is pinned.")
        try:
            active = _read(fd, PurePosixPath("aidlc/active-space"), 256).decode().strip()
        except FileNotFoundError:
            active = "default"
        selected = _read(fd, base / "active-intent", 256).decode().strip()
        rows = _json(_read(fd, base / "intents.json", 65536))
    if active != space or not _NAME.fullmatch(selected) or not isinstance(rows, list):
        raise ValueError("The active native intent changed.")
    matching = [
        r
        for r in rows
        if isinstance(r, dict) and (r.get("uuid") == intent or r.get("dirName") == selected)
    ]
    if (
        len(matching) != 1
        or matching[0].get("uuid") != intent
        or matching[0].get("dirName") != selected
        or matching[0].get("repos")
    ):
        raise ValueError("An unambiguous in-flight local intent is required.")
    state = _read_native_state(project.root, str(base / selected / "aidlc-state.md"))
    catalog = _stages()
    complete = state.status == "Completed" and matching[0].get("status") == "complete"
    running = state.writable and matching[0].get("status") == "in-flight"
    if (
        not (running or (allow_completion and complete))
        or {r.stage for r in state.rows} != set(catalog)
        or (complete and any(r.status not in {"completed", "skipped"} for r in state.rows))
        or any(catalog.get(r.stage) != r.phase or r.status == "unsupported" for r in state.rows)
    ):
        raise ValueError("Unsupported native state. Reconciliation required.")
    return NativeRequest(
        project.root,
        project.registration_instance,
        _journal_id(store.location),
        profile,
        space,
        intent,
        selected,
        parent,
        state.source.sha256,
        _digest([pin, {k: v for k, v in matching[0].items() if k != "status"}]),
        complete,
    )


def preview_native(
    root: Path, store: LocalEventStore, profile: Profile, space: str, intent: str, parent: str
) -> NativeRequest:
    """Select an existing child. The native harness remains its only checkpoint writer."""
    project = _project(root, provider="none")
    request = _observe(project, store, profile, space, intent, parent)
    last = store.latest_event(project.scope, kind="aidlc.claimed", correlation_id=intent)
    if last:
        observed = store.get_event(project.scope, _digest(["aidlc.observed", last.event_id]))
        current = json.loads(last.payload_json)
        if observed is None:
            raise ValueError("Unknown native outcome requires reconciliation.")
        if (
            current["owner"] != _owner(request)
            or observed.kind != "aidlc.observed"
            or observed.causation_id != last.event_id
            or json.loads(observed.payload_json)["state"] != request.state_sha256
        ):
            raise ValueError("The native checkpoint or its owner changed.")
    return request


def _owner(request: NativeRequest) -> str:
    fields = asdict(request)
    del fields["state_sha256"]
    del fields["completed"]
    return _digest({**fields, "root": str(request.root)})


def resume_native(
    store: LocalEventStore, host: NativeHost, request: NativeRequest, *, approval: str
) -> str:
    """Advance one approved segment. Interrupted or unobserved segments stay blocked."""
    root = request.root
    project = _project(root, provider="none")
    args = (request.profile, request.space, request.intent, request.parent)
    with _lock_project(project.root):
        head = store.head_sequence(project.scope)
        if (
            approval != request.digest
            or preview_native(root, store, *args) != request
            or host.authorize(request) is not True
        ):
            raise ValueError("A current reviewed native checkpoint is required.")
        claim = store.append(
            project.scope,
            EventInput(
                event_id=_digest(["aidlc.claimed", request.digest]),
                kind="aidlc.claimed",
                correlation_id=request.intent,
                causation_id=request.parent,
                actor_id="aidlc-coordinator",
                payload={"owner": _owner(request), "state": request.state_sha256},
            ),
            expected_sequence=head,
        )
        if (
            claim.sequence <= head
            or _observe(_project(root, provider="none"), store, *args) != request
        ):
            raise ValueError("An earlier attempt requires reconciliation.")
    digest = host.invoke(request)
    after = _observe(_project(root, provider="none"), store, *args, allow_completion=True)
    if (
        digest == request.state_sha256
        or digest != after.state_sha256
        or _owner(after) != _owner(request)
    ):
        raise ValueError("Native progress requires reconciliation.")
    store.append(
        project.scope,
        EventInput(
            event_id=_digest(["aidlc.observed", claim.event_id]),
            kind="aidlc.observed",
            correlation_id=request.intent,
            causation_id=claim.event_id,
            actor_id="aidlc-coordinator",
            payload={"state": digest, "completed": after.completed},
        ),
    )
    return digest
