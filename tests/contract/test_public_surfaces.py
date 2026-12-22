"""Detect drift from the reviewed local compatibility baseline without blessing changes."""

import hashlib
import json
from enum import Enum
from pathlib import Path
from typing import TypeAliasType

import yaml
from typer.main import get_command

from alveo.bootstrap.start import StartRequest
from alveo.cli import app
from alveo.config.schemas import _MODELS, manifest_schema
from alveo.orchestration.chat_cycle import Cycle
from alveo.orchestration.chat_protocol import COMMAND, EVENT

BASELINE = Path(__file__).with_name("public-surfaces.json")


def fingerprint(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def parameter_type(annotation):
    if isinstance(annotation, TypeAliasType):
        annotation = annotation.__value__
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return [v.value for v in annotation]
    return str(annotation).replace("pathlib._local.Path", "pathlib.Path")


def command_tree(command, path=()):
    if command.hidden:
        return
    parameters = []
    for p in command.params:
        if p.hidden:
            continue
        parameters.append(
            {
                "options": p.opts,
                "negative": p.secondary_opts,
                "type": parameter_type(p.type_descriptor.annotation),
                "default": str(p.default) if isinstance(p.default, Path) else p.default,
                "required": p.required,
                "arity": p.nargs,
                "multiple": p.multiple,
                "flag": getattr(p, "is_flag", False),
                "min": p.min,
                "max": p.max,
            }
        )
    yield " ".join(("alveo", *path)), fingerprint(parameters)
    for name, child in sorted(getattr(command, "commands", {}).items()):
        yield from command_tree(child, (*path, name))


def inventory():
    api = BASELINE.parents[2] / "schemas/openapi/sidecar-v1.yaml"
    return {
        "cli": dict(command_tree(get_command(app))),
        "manifests": {kind: fingerprint(manifest_schema(kind)) for kind in _MODELS},
        "chat": {
            name: fingerprint(adapter.json_schema())
            for name, adapter in (("command", COMMAND), ("event", EVENT))
        },
        "start": fingerprint(StartRequest.model_json_schema()),
        "cycle": fingerprint(Cycle.model_json_schema()),
        "http": fingerprint(yaml.safe_load(api.read_text())),
    }


def test_compatibility_inventory():
    expected = json.loads(BASELINE.read_text())
    actual = inventory()
    for name, reference in expected.items():
        assert actual[name] == reference, f"Review {name} compatibility before updating its pins"
    assert actual.keys() == expected.keys()


def test_option_changes_do_not_hide_behind_stable_command_names():
    command = get_command(app)
    before = dict(command_tree(command))
    start = command.commands["start"]
    option = next(p for p in start.params if "--compare-practice" in p.opts)
    option.default = True
    assert dict(command_tree(command))["alveo start"] != before["alveo start"]
