"""One private static-content assertion and the fixed, offline HTML parser."""

import base64
import json
import re
from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from alveo.bootstrap.workspace import _ancestor_ids
from alveo.config.loader import _json_mapping, _reject_json_constant
from alveo.config.models import ConfigModel
from alveo.storage import owner_storage_location

from . import web_tools
from .code_contract import _screen

PARSER = tuple(p for p in web_tools.PACKAGES if p.name in {"parse5", "entities"})
PINS = [{"name": p.name, "sha512": p.sha512} for p in PARSER]
CONFIG = "src/content.config.ts"


class CollectionCheck(ConfigModel):
    route: str
    published: str
    draft: str
    empty: str
    absent_routes: list[str] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        routes = [self.route, *self.absent_routes]
        if len(set(r.casefold() for r in routes)) != len(routes) or "/" in self.absent_routes:
            raise ValueError
        for route in routes:
            if len(route) > 256 or not re.fullmatch(r"/(?:[a-zA-Z0-9_-]+/){0,14}", route):
                raise ValueError
            _screen(route)
        markers = (self.published, self.draft, self.empty)
        for marker in markers:
            if (
                not 1 <= len(marker) <= 128
                or not marker.isprintable()
                or marker != " ".join(marker.split())
                or "<" in marker
                or ">" in marker
                or sum(marker.casefold() in item.casefold() for item in markers) != 1
            ):
                raise ValueError
            _screen(marker)
        return self


def read_check(raw: bytes) -> CollectionCheck:
    try:
        if len(raw) > 8192:
            raise ValueError
        value = json.loads(
            raw.decode(), object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant
        )
        return CollectionCheck.model_validate(value)
    except (ValueError, RecursionError, TypeError):
        raise ValueError(
            "Check the collection route, three distinct markers and absent routes."
        ) from None


def parser(store: Path, root: Path) -> tuple[list[int], dict[str, str]]:
    location = owner_storage_location(store)
    info = root.stat()
    if (info.st_dev, info.st_ino) in _ancestor_ids(location[0]) | {location[1]}:
        raise ValueError
    ready = web_tools._cached(location, PARSER)
    if set(ready) != {"parse5", "entities"}:
        raise ValueError
    return list(location[1]), {k: base64.b64encode(v).decode("ascii") for k, v in ready.items()}
