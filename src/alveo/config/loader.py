"""Read bounded YAML or JSON inputs without loading any runtime or credentials."""

import json
import os
import re
import stat
from collections.abc import Hashable
from pathlib import Path
from typing import Never

import yaml
from pydantic import ValidationError
from yaml.events import AliasEvent, CollectionEndEvent, CollectionStartEvent
from yaml.nodes import MappingNode

from .models import BootstrapManifest

_MAX_BYTES = 1024 * 1024
_MAX_YAML_DEPTH = 32


class ManifestError(ValueError):
    """A safe-to-display read, format or validation error."""


class _ManifestYamlLoader(yaml.SafeLoader):
    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Hashable, object]:
        result: dict[Hashable, object] = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise ManifestError("YAML mapping keys must be strings.")
            if key in result:
                raise ManifestError("Manifest contains a duplicate mapping key.")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


# Replace the subclass's implicit resolvers without mutating PyYAML's defaults.
# YAML 1.1 aliases like "yes" and leading-zero numbers would otherwise bypass
# the model's strict type checks.
_ManifestYamlLoader.yaml_implicit_resolvers = {}
_ManifestYamlLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(true|false)$"), "tf"
)
_ManifestYamlLoader.add_implicit_resolver(
    "tag:yaml.org,2002:null", re.compile(r"^(null|)$"), ["n", ""]
)
_ManifestYamlLoader.add_implicit_resolver(
    "tag:yaml.org,2002:int", re.compile(r"^-?(0|[1-9][0-9]*)$"), "-0123456789"
)
_ManifestYamlLoader.add_implicit_resolver(
    "tag:yaml.org,2002:float",
    re.compile(r"^-?(0|[1-9][0-9]*)(\.[0-9]+([eE][+-]?[0-9]+)?|[eE][+-]?[0-9]+)$"),
    "-0123456789",
)


def _load_yaml(text: str) -> object:
    # Validate the stream before composing recursive YAML nodes.
    depth = 0
    for event in yaml.parse(text, Loader=_ManifestYamlLoader):
        if (
            isinstance(event, AliasEvent)
            or getattr(event, "anchor", None) is not None
            or getattr(event, "tag", None) is not None
        ):
            raise ManifestError("YAML anchors, aliases and explicit tags are unsupported.")
        if isinstance(event, CollectionStartEvent):
            depth += 1
            if depth > _MAX_YAML_DEPTH:
                raise ManifestError("YAML exceeds the maximum nesting depth.")
        elif isinstance(event, CollectionEndEvent):
            depth -= 1
    return yaml.load(text, Loader=_ManifestYamlLoader)


def _json_mapping(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ManifestError("Manifest contains a duplicate mapping key.")
        result[key] = value
    return result


def _reject_json_constant(_: str) -> Never:
    raise ManifestError("JSON must contain only finite numbers.")


def _read_manifest(path: Path) -> bytes:
    # Nonblocking open prevents a FIFO supplied as a manifest from blocking validation.
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ManifestError("Manifest must be a regular file.")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(_MAX_BYTES + 1)
    finally:
        os.close(descriptor)
    if len(raw) > _MAX_BYTES:
        raise ManifestError("Manifest exceeds the one MiB size limit.")
    return raw


def _validate_text(data: object) -> None:
    """Reject lone surrogate code points, even when escaped in an otherwise valid document."""
    if isinstance(data, str):
        data.encode("utf-8")
    elif isinstance(data, list):
        for value in data:
            _validate_text(value)
    elif isinstance(data, dict):
        for key, value in data.items():
            _validate_text(key)
            _validate_text(value)


def decode_document(raw: bytes, *, as_json: bool) -> object:
    """Decode one bounded UTF-8 input while retaining duplicate and alias checks."""
    if len(raw) > _MAX_BYTES:
        raise ManifestError("Manifest exceeds the one MiB size limit.")
    text = raw.decode("utf-8-sig")
    document: object = (
        json.loads(text, object_pairs_hook=_json_mapping, parse_constant=_reject_json_constant)
        if as_json
        else _load_yaml(text)
    )
    _validate_text(document)
    return document


def load_manifest(path: Path) -> BootstrapManifest:
    """Load a single UTF-8 manifest without echoing input in errors."""

    try:
        raw = _read_manifest(path)
    except OSError:
        error = "Cannot read manifest file."
    else:
        text_format = "JSON" if path.suffix.lower() == ".json" else "YAML"
        try:
            data = decode_document(raw, as_json=text_format == "JSON")
            return BootstrapManifest.model_validate(data)
        except ValidationError as invalid:
            issue = invalid.errors(include_url=False, include_context=False, include_input=False)[0]
            location = issue["loc"]
            section = location[0] if location else None
            if section == "schema_version":
                error = "Manifest requires schema_version 1."
            elif isinstance(section, str) and section in BootstrapManifest.model_fields:
                error = f"Invalid manifest field in {section}. {issue['msg']}"
            else:
                error = "Invalid manifest structure or unknown top-level field."
        except (ValueError, RecursionError, yaml.YAMLError) as invalid:
            if isinstance(invalid, ManifestError):
                raise
            error = f"Malformed, excessively nested or unsupported UTF-8 {text_format} manifest."
    raise ManifestError(error)
