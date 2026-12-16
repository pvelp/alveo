"""Private configuration for one explicitly approved offline test command."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Annotated, Any

from pydantic import Field

from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.config.models import ConfigModel
from alveo.orchestration.chat_settings import read_private
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes import project_checks
from alveo.providers.runtimes.chat_code import Scope
from alveo.storage import StorageError, StorageLocation, owner_storage_location

type Extension = Annotated[str, Field(pattern=r"^(?:\.[a-zA-Z0-9]{1,16}|<none>)$")]


class Settings(ConfigModel):
    image: str
    argv: list[str] = Field(min_length=1, max_length=32)
    extensions: list[Extension] = Field(min_length=1, max_length=32)
    tests: list[str] = Field(min_length=1, max_length=32)


@dataclass(frozen=True)
class Review:
    settings: Settings
    plan: dict[str, Any]
    pin: str


def review(scope: Scope, location: StorageLocation, pin: str | None = None) -> Review:
    """Check the complete input scope before opening any selected source file."""
    try:
        raw = read_private(location, "project-check.json")
        settings = Settings.model_validate(
            json.loads(
                raw.decode(), object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
            )
        )
        scope.check_paths()
        if (
            scope.profile != "project"
            or len(set(settings.tests)) != len(settings.tests)
            or len(set(settings.extensions)) != len(settings.extensions)
            or not set(settings.tests).issubset(scope.context)
            or any(
                (PurePosixPath(p).suffix or "<none>") not in settings.extensions
                for p in (*scope.targets, *scope.context)
            )
        ):
            raise ValueError
        project_checks.validate(settings.image, tuple(settings.argv))
        plan = settings.model_dump(mode="json")
        plan.update(runner=project_checks.identity(), report="junit", network=False, mounts=False)
        digest = _digest([hashlib.sha256(raw).hexdigest(), plan])
        if (pin is not None and digest != pin) or owner_storage_location(location[0]) != location:
            raise ValueError
        return Review(settings, {**plan, "digest": digest}, digest)
    except (OSError, StorageError, TypeError, RecursionError, ValueError):
        raise ValueError(
            "Check private project-check.json, the pinned image and command, "
            "permitted file extensions and immutable test inputs. Preview again after changes."
        ) from None
