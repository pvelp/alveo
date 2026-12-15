"""Private, local test inputs for one explicitly approved Astro proposal."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.config.models import ConfigModel
from alveo.orchestration.chat_settings import read_private
from alveo.orchestration.runs import _digest
from alveo.providers.runtimes import astro
from alveo.providers.runtimes.astro_collections import CollectionCheck
from alveo.storage import StorageError, StorageLocation, owner_storage_location


class Settings(ConfigModel):
    npm_cache: str
    checks: CollectionCheck


@dataclass(frozen=True)
class Review:
    cache: Path
    checks: CollectionCheck
    plan: dict[str, Any]
    pin: str


def review(root: Path, store: Path, expected: StorageLocation, pin: str | None = None) -> Review:
    """Only hashes enter the journal. Keep the approved inventory in the private preview."""
    try:
        if store != expected[0]:
            raise ValueError
        raw = read_private(expected, "astro.json")
        settings = Settings.model_validate(
            json.loads(
                raw.decode(), object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
            )
        )
        cache = Path(settings.npm_cache)
        if not cache.is_absolute() or ".." in cache.parts or cache.is_relative_to(root):
            raise ValueError
        plan = astro.reviewed_inputs(root, cache, store, settings.checks)
        digest = _digest([hashlib.sha256(raw).hexdigest(), plan["digest"]])
        if (pin is not None and digest != pin) or owner_storage_location(store) != expected:
            raise ValueError
        if read_private(expected, "astro.json") != raw:
            raise ValueError
        return Review(cache, settings.checks, plan, digest)
    except (OSError, StorageError, TypeError, RecursionError, ValueError):
        raise ValueError(
            "Check private astro.json, the approved collection checks, local npm cache, "
            "parser archives and project lock. Preview again if any input changed."
        ) from None


def identity() -> str:
    command = hashlib.sha256("\0".join(astro._entry(True)).encode()).hexdigest()
    return f"astro collections command-sha256:{command}"
