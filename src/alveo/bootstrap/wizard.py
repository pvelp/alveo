"""Typed, owner-local setup checkpoints before a project is registered."""

import json
import os
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from typing import Annotated, Literal, cast, get_args
from uuid import uuid4

from pydantic import Field, JsonValue, TypeAdapter, ValidationError, model_validator

from alveo.bootstrap.agent import BootstrapKind, draft_manifest
from alveo.bootstrap.discovery import _directory, discover_project
from alveo.bootstrap.project import (
    BootstrapError,
    _decode_registration,
    _identity,
    _project_root,
    _read_managed_file,
    _read_registration,
    _resolve_root,
)
from alveo.bootstrap.team import software_starter
from alveo.config import BootstrapManifest
from alveo.config.loader import decode_document
from alveo.config.models import ConfigModel, RuntimeId, SpecProviderId, StableId
from alveo.config.registry_authoring import AuthoringProposal
from alveo.domain.roles import RoleSlot, SchemaV1, Version
from alveo.domain.runtime import RuntimeMode
from alveo.learning.sanitize import credential_shaped_text
from alveo.storage import StorageLocation, owner_storage_location
from alveo.storage._atomic import rename_no_replace

_PROJECT_ID = TypeAdapter(StableId)
_VERSION = TypeAdapter(Version)
_CREDENTIAL = re.compile(
    r"(?i)(?:^|-)sk-[a-z0-9-]{10,}|(?:^|-)(?:akia|github-pat-|gh[pousr]-|xox[baprs]-)[a-z0-9-]{10,}"
)
_SLOT = re.compile(r"step-([0-9]{4})\.json")
_STAGE = re.compile(r"\.wizard-[0-9a-f]{32}\.tmp")
_MAX_STEPS = 256
_MAX_BYTES = 8192
_DEFAULT = "default"
_PROJECT_PROVIDER_QUESTION = 2
_PROJECT_REQUIRED_QUESTIONS = 3
_PROJECT_RUNTIME_QUESTION = 3
_PROJECT_TEAM_QUESTION = 4
_STARTER = "starter"
type WizardForm = Literal["project", "agent", "team"]


@dataclass(frozen=True, slots=True)
class Question:
    label: str
    default: str
    choices: tuple[str, ...] = ()
    minimum: int | None = None
    maximum: int = 999999
    normalize_value: Callable[[str], str] | None = None

    def normalize(self, value: str) -> str:
        if self.choices:
            if value not in self.choices:
                raise BootstrapError("Choose one of the displayed values.")
        elif self.minimum is not None:
            if value == self.default == _DEFAULT:
                return value
            if value == _DEFAULT:
                value = self.default
            if re.fullmatch(r"[0-9]{1,12}", value) is None or not (
                self.minimum <= int(value) <= self.maximum
            ):
                raise BootstrapError("Enter a number within the displayed bounds or use skip.")
            return str(int(value))
        elif self.normalize_value is not None:
            if len(value) > 5000 or not value.isprintable():
                raise BootstrapError("Use a printable answer within the displayed bounds.")
            if credential_shaped_text(value):
                raise BootstrapError("Use a printable answer without credentials.")
            try:
                return self.normalize_value(value)
            except ValidationError:
                raise BootstrapError("The answer does not match the displayed format.") from None
        else:
            if _CREDENTIAL.search(value) or re.fullmatch(r"[a-f0-9]{32,64}", value):
                raise BootstrapError("Use a non-credential identifier.")
            try:
                _PROJECT_ID.validate_python(value)
            except ValidationError:
                raise BootstrapError(
                    "Use a lowercase identifier with letters, digits or hyphens."
                ) from None
        return value

    @property
    def prompt(self) -> str:
        if self.choices:
            return f"{self.label} ({'/'.join(self.choices)})"
        if self.minimum is not None:
            return f"{self.label} ({self.minimum}–{self.maximum})"
        return self.label


QUESTIONS = (
    Question("Project kind", "software", get_args(BootstrapKind.__value__)),
    Question("Project identifier", "project"),
    Question("Specification provider", _DEFAULT, (_DEFAULT, *get_args(SpecProviderId))),
    Question("Default runtime", _DEFAULT, (_DEFAULT, *get_args(RuntimeId))),
    Question("Team mode", "solo", ("solo", "fixed", "elastic", _STARTER)),
    Question("Scaling recommendations", "disabled", ("disabled", "recommend")),
    Question("Parallel agent limit", _DEFAULT, minimum=1),
    Question("Total agent limit", _DEFAULT, minimum=1),
    Question("Network policy", _DEFAULT, (_DEFAULT, "deny", "allowlist")),
    Question("Private project learning", _DEFAULT, (_DEFAULT, "enabled", "disabled")),
    Question("Repair limit for evidence-gated work", _DEFAULT, minimum=0),
)

_BUDGET_QUESTIONS = {
    "max_steps": Question("Steps per attempt", _DEFAULT, minimum=0, maximum=999_999_999),
    "max_tokens": Question("Tokens per attempt", _DEFAULT, minimum=0, maximum=999_999_999),
    "max_cost_micros": Question(
        "Cost per attempt in micros", _DEFAULT, minimum=0, maximum=999_999_999_999
    ),
    "max_time_ms": Question(
        "Time per attempt in milliseconds", _DEFAULT, minimum=0, maximum=999_999_999
    ),
}
_ADVANCED_QUESTIONS = (
    *QUESTIONS,
    Question("Runtime automation", _DEFAULT, (_DEFAULT, *get_args(RuntimeMode.__value__))),
    *_BUDGET_QUESTIONS.values(),
)


def _mission(value: str) -> str:
    value = value.strip()
    if not 1 <= len(value) <= 512:
        raise BootstrapError("Describe the mission in 1 to 512 characters.")
    return value


def _version(value: str) -> str:
    return _VERSION.validate_python(value)


def _capabilities(value: str) -> str:
    if value == "none":
        return value
    items = tuple(item.strip() for item in value.split(","))
    if not 1 <= len(items) <= 16 or len(set(items)) != len(items):
        raise BootstrapError("Enter up to 16 distinct capability identifiers.")
    return ",".join(_PROJECT_ID.validate_python(item) for item in items)


def _parse_members(value: str) -> tuple[RoleSlot, ...]:
    parts = [tuple(item.strip().split(":")) for item in value.split(",")]
    if not 1 <= len(parts) <= 16 or any(len(item) != 5 for item in parts):
        raise BootstrapError("Enter up to 16 slots as slot:namespace:role:version:duty.")
    return tuple(
        RoleSlot.model_validate(
            {
                "id": slot,
                "role": {"namespace": namespace, "id": role, "version": version},
                "duty": duty,
            }
        )
        for slot, namespace, role, version, duty in parts
    )


def _members(value: str) -> str:
    return ",".join(
        ":".join((item.id, *item.role.key, item.duty)) for item in _parse_members(value)
    )


_FORMS = {
    "project": QUESTIONS,
    "agent": (
        Question("Role namespace", "local"),
        Question("Role identifier", "worker"),
        Question("Role version", "1.0.0", normalize_value=_version),
        Question("Role mission", "Complete approved project work.", normalize_value=_mission),
        Question(
            "Requested capabilities (comma-separated or none)",
            "none",
            normalize_value=_capabilities,
        ),
    ),
    "team": (
        Question("Team namespace", "local"),
        Question("Team identifier", "delivery"),
        Question("Team version", "1.0.0", normalize_value=_version),
        Question("Team mission", "Coordinate approved project work.", normalize_value=_mission),
        Question("Team mode", "solo", ("solo", "fixed", "elastic")),
        Question("Default workflow identifier", "direct"),
        Question("Review policy", "human", ("human", "independent-agent")),
        Question("Parallel agent limit", "1", minimum=1, maximum=64),
        Question("Total agent limit", "1", minimum=1, maximum=64),
        Question(
            "Members (slot:namespace:role:version:duty, comma-separated)",
            "worker:alveo:backend:1.0.0:worker",
            normalize_value=_members,
        ),
    ),
}


def _starter_provider(root: Path) -> str:
    with _project_root(root) as fd:
        current, _ = _read_registration(fd)
    if current is not None:
        manifest, _, _ = _decode_registration(current)
        return manifest.specification.provider
    discovery = discover_project(root)
    if not discovery.provider_inventory_complete or len(discovery.root_providers) > 1:
        raise BootstrapError("Select the specification provider before choosing the starter team.")
    return next(iter(discovery.root_providers), "none")


class _Checkpoint(ConfigModel):
    schema_version: SchemaV1 = 1
    root: str
    root_identity: tuple[int, int]
    journal_identity: tuple[int, int] | None = None
    form: WizardForm = "project"
    advanced: bool = Field(default=False, exclude_if=lambda value: not value)
    revision: Annotated[int, Field(ge=0, lt=_MAX_STEPS)] = 0
    cursor: Annotated[int, Field(ge=0, le=len(_ADVANCED_QUESTIONS))] = 0
    answers: tuple[str | None, ...]

    @property
    def questions(self) -> tuple[Question, ...]:
        return _ADVANCED_QUESTIONS if self.advanced else _FORMS[self.form]

    @model_validator(mode="after")
    def check_answers(self) -> "_Checkpoint":
        if self.advanced and self.form != "project":
            raise ValueError("Advanced prompts require a project wizard.")
        questions = self.questions
        if self.cursor > len(questions) or len(self.answers) != len(questions):
            raise ValueError("A setup checkpoint does not match its wizard.")
        for index, (question, answer) in enumerate(zip(questions, self.answers, strict=True)):
            if answer is None:
                if index < self.cursor:
                    raise ValueError("A setup checkpoint has a missing prior answer.")
            elif question.normalize(answer) != answer:
                raise ValueError("A setup checkpoint has a noncanonical answer.")
        return self


def _slot(revision: int) -> str:
    return f"step-{revision:04d}.json"


@contextmanager
def _journal_dir(location: StorageLocation) -> Iterator[int]:
    path, identity = location
    with _directory(None, path.parts[1:]) as fd:
        if _identity(fd) != identity or owner_storage_location(path) != location:
            raise BootstrapError("The private setup journal directory changed.")
        yield fd


def _latest(fd: int) -> _Checkpoint:
    with os.scandir(fd) as entries:
        names = [entry.name for entry in islice(entries, _MAX_STEPS * 2 + 1)]
    slots = sorted(name for name in names if _SLOT.fullmatch(name))
    if (
        not slots
        or len(names) > _MAX_STEPS * 2
        or any(not (_SLOT.fullmatch(name) or _STAGE.fullmatch(name)) for name in names)
        or slots != [_slot(index) for index in range(len(slots))]
    ):
        raise BootstrapError("The private setup journal is incomplete or conflicting.")
    content, _ = _read_managed_file(fd, slots[-1], private=True)
    if content is None or len(content) > _MAX_BYTES:
        raise BootstrapError("The setup checkpoint is unavailable or too large.")
    try:
        state = _Checkpoint.model_validate_json(json.dumps(decode_document(content, as_json=True)))
    except (ValueError, RecursionError):
        raise BootstrapError("The retained setup checkpoint is invalid.") from None
    if state.revision != len(slots) - 1 or state.journal_identity != _identity(fd):
        raise BootstrapError("The retained setup checkpoint belongs to another journal.")
    return state


def _publish(fd: int, state: _Checkpoint) -> None:
    stage = f".wizard-{uuid4().hex}.tmp"
    descriptor = os.open(
        stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write((state.model_dump_json() + "\n").encode())
            stream.flush()
            os.fsync(stream.fileno())
        try:
            rename_no_replace(fd, stage, fd, _slot(state.revision))
        except FileExistsError:
            raise BootstrapError(
                "The setup journal advanced. Resume it before continuing."
            ) from None
        os.fsync(fd)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(stage, dir_fd=fd)


def _allocate(fd: int, name: str, state: _Checkpoint) -> _Checkpoint:
    stage = f".wizard-session-{uuid4().hex}.tmp"
    os.mkdir(stage, mode=0o700, dir_fd=fd)
    original = os.stat(stage, dir_fd=fd, follow_symlinks=False)
    try:
        with _directory(fd, (stage,)) as journal:
            state = state.model_copy(update={"journal_identity": _identity(journal)})
            _publish(journal, state)
        try:
            rename_no_replace(fd, stage, fd, name)
        except FileExistsError:
            raise BootstrapError("The selected setup journal path already exists.") from None
        os.fsync(fd)
    finally:
        with suppress(FileNotFoundError):
            current = os.stat(stage, dir_fd=fd, follow_symlinks=False)
            if os.path.samestat(original, current):
                with _directory(fd, (stage,)) as journal:
                    with suppress(FileNotFoundError):
                        os.unlink(_slot(0), dir_fd=journal)
                os.rmdir(stage, dir_fd=fd)
    return state


class WizardSession:
    """Keep accepted answers only, with an append-only option for interrupted sessions."""

    def __init__(self, state: _Checkpoint, location: StorageLocation | None) -> None:
        self._state = state
        self._location = location

    @classmethod
    def start(
        cls,
        root: Path,
        destination: Path | None = None,
        *,
        form: WizardForm = "project",
        advanced: bool = False,
    ) -> "WizardSession":
        root = _resolve_root(root)
        with _project_root(root) as project:
            state = _Checkpoint(
                root=str(root),
                root_identity=_identity(project),
                form=form,
                advanced=advanced,
                answers=(None,) * len(_ADVANCED_QUESTIONS if advanced else _FORMS[form]),
            )
        if destination is None:
            return cls(state, None)
        if destination.name in {"", ".", ".."}:
            raise BootstrapError("Choose a new private setup journal directory.")
        parent = owner_storage_location(destination.parent)
        with _journal_dir(parent) as fd:
            state = _allocate(fd, destination.name, state)
        return cls(state, owner_storage_location(parent[0] / destination.name))

    @classmethod
    def resume(cls, root: Path, journal: Path, *, form: WizardForm = "project") -> "WizardSession":
        location = owner_storage_location(journal)
        with _journal_dir(location) as fd:
            state = _latest(fd)
        if state.form != form:
            raise BootstrapError("The setup journal belongs to another wizard.")
        root = _resolve_root(root)
        with _project_root(root) as project:
            if str(root) != state.root or _identity(project) != state.root_identity:
                raise BootstrapError("The setup journal belongs to another project root.")
        return cls(state, location)

    @property
    def complete(self) -> bool:
        return self._state.cursor == len(self._state.questions)

    @property
    def project_binding(self) -> StorageLocation:
        return Path(self._state.root), self._state.root_identity

    @property
    def question(self) -> Question:
        return self._state.questions[self._state.cursor]

    @property
    def suggested(self) -> str:
        return self._state.answers[self._state.cursor] or self.default_answer

    @property
    def default_answer(self) -> str:
        if self._state.form != "project" or self._state.cursor != 1:
            return self.question.default
        stem = re.sub(r"[^a-z0-9]+", "-", Path(self._state.root).name.casefold())[:64].strip("-")
        try:
            return self.question.normalize(stem)
        except BootstrapError:
            return self.question.default

    def answer(self, value: str) -> None:
        cursor = self._state.cursor
        answers = list(self._state.answers)
        questions = self._state.questions
        if value == "back":
            if cursor == 0:
                raise BootstrapError("The setup wizard is already at its first question.")
            cursor -= 1
        elif (
            self._state.form == "project"
            and cursor < len(questions)
            and (
                (value == "defaults" and cursor >= _PROJECT_REQUIRED_QUESTIONS)
                or (value == _STARTER and cursor >= _PROJECT_PROVIDER_QUESTION)
            )
        ):
            if value == _STARTER:
                if cursor > _PROJECT_TEAM_QUESTION or answers[0] != "software":
                    raise BootstrapError(
                        "Choose starter before the team options in a software project."
                    )
                if cursor == _PROJECT_PROVIDER_QUESTION:
                    answers[cursor] = _starter_provider(Path(self._state.root))
                answers[_PROJECT_TEAM_QUESTION] = _STARTER
            end = len(QUESTIONS) if value == _STARTER else len(questions)
            for index in range(cursor, end):
                if answers[index] is None:
                    answers[index] = questions[index].normalize(questions[index].default)
            cursor = end
        else:
            if self.complete:
                raise BootstrapError("Go back before editing a completed setup journal.")
            answers[cursor] = self.question.normalize(
                self.default_answer if value == "skip" else value
            )
            if self._state.advanced and cursor == _PROJECT_RUNTIME_QUESTION:
                if answers[cursor] != self._state.answers[cursor]:
                    answers[len(QUESTIONS)] = None
            cursor += 1
        if (
            self._state.advanced
            and cursor == len(QUESTIONS)
            and (answers[_PROJECT_RUNTIME_QUESTION] == _DEFAULT)
        ):
            answers[cursor] = _DEFAULT
            cursor += -1 if value == "back" else 1
        state = _Checkpoint.model_validate(
            {
                **self._state.model_dump(),
                "cursor": cursor,
                "revision": self._state.revision + 1,
                "answers": tuple(answers),
            }
        )
        if self._location is not None:
            with _journal_dir(self._location) as fd:
                if _latest(fd) != self._state:
                    raise BootstrapError("The setup journal advanced. Resume it before continuing.")
                _publish(fd, state)
        self._state = state

    def require_current(self) -> None:
        with _project_root(Path(self._state.root)) as project:
            if _identity(project) != self._state.root_identity:
                raise BootstrapError("The setup project root changed.")
        if self._location is not None:
            with _journal_dir(self._location) as fd:
                if _latest(fd) != self._state:
                    raise BootstrapError("The setup journal advanced. Resume it before continuing.")

    def manifest(self) -> BootstrapManifest:
        if not self.complete or self._state.form != "project":
            raise BootstrapError("The setup journal is incomplete. Resume it interactively.")
        answers = self._state.answers
        (
            kind,
            identifier,
            provider,
            runtime,
            team,
            scaling,
            parallel,
            total,
            network,
            learning,
            repair,
            *advanced,
        ) = cast("tuple[str, ...]", answers)
        mode = _DEFAULT
        budget = {}
        if advanced:
            mode, *limits = advanced
            budget = {
                name: int(value)
                for name, value in zip(_BUDGET_QUESTIONS, limits, strict=True)
                if value != _DEFAULT
            }
        manifest = draft_manifest(
            identifier,
            cast("BootstrapKind", kind),
            provider=None if provider == _DEFAULT else cast("SpecProviderId", provider),
            runtime=None if runtime == _DEFAULT else cast("RuntimeId", runtime),
            mode=None if mode == _DEFAULT else cast("RuntimeMode", mode),
            dispatch_budget=budget,
        ).model_dump(mode="json", exclude_none=True)
        if team == _STARTER and kind != "software":
            raise BootstrapError("Choose a team mode for the standalone project.")
        starter = software_starter() if team == _STARTER else None
        parallel_default = starter.max_parallel_agents if starter is not None else None
        total_default = starter.max_total_agents if starter is not None else None
        manifest["team"] = {
            "mode": starter.mode if starter is not None else team,
            "scaling": scaling,
            "max_parallel_agents": parallel_default if parallel == _DEFAULT else int(parallel),
            "max_total_agents": total_default if total == _DEFAULT else int(total),
        }
        if starter is not None:
            manifest["team"]["template"] = starter.identity.id
        if network != _DEFAULT:
            manifest["security"] = {"network": network}
        if learning != _DEFAULT:
            manifest["learning"] = {"enabled": learning == "enabled"}
        if repair != _DEFAULT or starter is not None:
            manifest["quality"] = {"max_repair_attempts": 0 if repair == _DEFAULT else int(repair)}
        try:
            return BootstrapManifest.model_validate(manifest)
        except ValidationError:
            raise BootstrapError(
                "The setup answers conflict. Go back and review the limits."
            ) from None

    def definition(self) -> AuthoringProposal:
        form = self._state.form
        if not self.complete or form == "project":
            raise BootstrapError("The definition journal is incomplete. Resume it interactively.")
        answers = cast("tuple[str, ...]", self._state.answers)
        namespace, identifier, version, mission, *options = answers
        fields: dict[str, JsonValue] = {"mission": mission}
        if form == "agent":
            (capabilities,) = options
            if capabilities != "none":
                requested: list[JsonValue] = list(capabilities.split(","))
                fields["capabilities"] = requested
        else:
            mode, workflow, review, parallel, total, members = options
            fields.update(
                mode=mode,
                default_workflow=workflow,
                review_policy=review,
                max_parallel_agents=int(parallel),
                max_total_agents=int(total),
                members=[slot.model_dump(mode="json") for slot in _parse_members(members)],
            )
        return AuthoringProposal.model_validate(
            {
                "schema_version": 1,
                "definitions": [
                    {
                        "kind": "role" if form == "agent" else "team",
                        "identity": {"namespace": namespace, "id": identifier, "version": version},
                        "fields": fields,
                    }
                ],
            }
        )
