import json
import os
from pathlib import Path
from typing import Any

import pytest

from alveo.config import BootstrapManifest, ManifestError, load_manifest

MINIMAL = """\
schema_version: 1
project:
  id: payments-platform
  kind: software
  roots: ['.']
"""
FULL = (
    MINIMAL
    + """\
  description: Existing microservice system
runtime:
  default: codex
  overrides:
    codex:
      mode: interactive
      credential_ref:
        store: native
        id: project-codex
team:
  mode: elastic
  template: secure-software-engineering
  scaling: recommend
  max_parallel_agents: 4
  max_total_agents: 10
specification:
  provider: auto
  required: true
  canonical: provider
  backlog: project-manifest
  preserve_existing: true
workflow:
  default: spec-driven
  allow_direct: [read-only, trivial-operations]
quality:
  independent_review: required
  evidence_required: true
  max_repair_attempts: 3
learning:
  enabled: true
  promotion: reviewed
  registry: private
security:
  tool_policy: deny-by-default
  project_isolation: true
  network: allowlist
environments:
  review:
    runtime:
      default: claude-code
      overrides:
        claude-code:
          mode: external
"""
)


def write_manifest(root: Path, text: str, suffix: str = "yaml") -> Path:
    manifest = root / f"manifest.{suffix}"
    manifest.write_text(text, encoding="utf-8")
    return manifest


def test_yaml_and_json_round_trip_to_same_model(tmp_path: Path) -> None:
    manifest = load_manifest(write_manifest(tmp_path, FULL))
    encoded = manifest.model_dump(mode="json", exclude_none=True)
    assert manifest.project.id == "payments-platform"
    assert list(manifest.project.roots) == ["."]
    assert encoded["team"]["max_parallel_agents"] == 4
    assert encoded["runtime"]["overrides"]["codex"]["credential_ref"] == {
        "store": "native",
        "id": "project-codex",
    }
    assert load_manifest(write_manifest(tmp_path, json.dumps(encoded), "json")) == manifest


def test_minimal_manifest_defaults(tmp_path: Path) -> None:
    manifest = load_manifest(write_manifest(tmp_path, MINIMAL))
    assert manifest.specification.provider == "auto"
    assert manifest.specification.required is True
    assert manifest.workflow.default == "ai-dlc"
    standalone = load_manifest(write_manifest(tmp_path, MINIMAL.replace("software", "standalone")))
    assert standalone.specification.provider == "none"
    assert standalone.specification.required is False
    assert standalone.workflow.default == "direct"
    assert standalone.team.mode == "solo"


def test_lifecycle_can_use_existing_spec_kit_provider(tmp_path: Path) -> None:
    text = MINIMAL + "specification:\n  provider: spec-kit\n"
    manifest = load_manifest(write_manifest(tmp_path, text))
    assert manifest.specification.provider == "spec-kit"
    assert manifest.workflow.default == "ai-dlc"


def test_schema_describes_core_validation_constraints() -> None:
    schema: dict[str, Any] = BootstrapManifest.model_json_schema()
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert schema["properties"]["schema_version"]["const"] == 1
    assert {"schema_version", "project"} <= set(schema["required"])
    project = schema["$defs"]["ProjectConfig"]
    assert project["properties"]["roots"]["minItems"] == 1


@pytest.mark.parametrize(
    ("text", "suffix"),
    [
        (MINIMAL + "schema_version: 1\n", "yaml"),
        (MINIMAL.replace("kind: software", "kind: software\n  kind: standalone"), "yaml"),
        ('{"schema_version": 1, "project": {"id": "one", "id": "two"}}', "json"),
        (MINIMAL.replace("['.']", "[!!python/name:os.getcwd '']"), "yaml"),
        (MINIMAL.replace("['.']", "&roots [*roots]"), "yaml"),
        (MINIMAL + "---\n{}\n", "yaml"),
        (MINIMAL.replace("['.']", "[{a: {b: " + "[" * 100 + "0" + "]" * 100 + "}}]"), "yaml"),
        (MINIMAL, "json"),
        ("[" * 1500 + "0" + "]" * 1500, "json"),
        (MINIMAL + "# " + "x" * (1024 * 1024), "yaml"),
    ],
)
def test_rejects_ambiguous_or_unbounded_input(tmp_path: Path, text: str, suffix: str) -> None:
    with pytest.raises(ManifestError):
        load_manifest(write_manifest(tmp_path, text, suffix))


@pytest.mark.parametrize(
    "text",
    [
        MINIMAL.replace("version: 1", "version: 0"),
        MINIMAL.replace("version: 1", "version: 2"),
        MINIMAL.replace("version: 1", "version: '1'"),
        MINIMAL.replace("version: 1", "version: true"),
        MINIMAL.replace("version: 1", "version: 1.0"),
        MINIMAL.replace("['.']", "[]"),
        MINIMAL.replace("['.']", "['../sibling']"),
        MINIMAL.replace("['.']", "['.', '.']"),
        MINIMAL.replace("['.']", "['https://account:secret@example.com/root']"),
        MINIMAL.replace("payments-platform", "Payments Platform"),
        MINIMAL + "runtime:\n  default: unknown\n",
        MINIMAL + "specification:\n  provider: unknown\n",
        MINIMAL + "specification:\n  provider: none\n  required: true\n",
        MINIMAL + "team:\n  max_parallel_agents: 3\n  max_total_agents: 2\n",
        MINIMAL + "security:\n  project_isolation: false\n",
        MINIMAL + "security:\n  project_isolation: 1\n",
        MINIMAL + "learning:\n  enabled: yes\n",
    ],
)
def test_rejects_out_of_contract_values(tmp_path: Path, text: str) -> None:
    with pytest.raises(ManifestError):
        load_manifest(write_manifest(tmp_path, text))


@pytest.mark.parametrize(
    "text",
    [
        MINIMAL + "api_key: SENSITIVE-MARKER",
        MINIMAL + "SENSITIVE-MARKER: ignored",
        FULL.replace("id: project-codex", "value: SENSITIVE-MARKER"),
        FULL.replace("store: native", "store: env").replace("project-codex", "SENSITIVE-MARKER"),
        FULL.replace("id: project-codex", "id: ${SENSITIVE-MARKER}"),
        FULL + "\nSENSITIVE-MARKER: [\n",
    ],
)
def test_diagnostics_omit_input_and_unrecognized_keys(tmp_path: Path, text: str) -> None:
    with pytest.raises(ManifestError) as raised:
        load_manifest(write_manifest(tmp_path, text))
    assert "SENSITIVE-MARKER" not in str(raised.value)
    assert raised.value.__cause__ is None


def test_missing_manifest_is_a_validation_error(tmp_path: Path) -> None:
    with pytest.raises(ManifestError):
        load_manifest(tmp_path / "missing.yaml")


def test_manifest_requires_a_regular_file(tmp_path: Path) -> None:
    fifo = tmp_path / "manifest.yaml"
    os.mkfifo(fifo)
    with pytest.raises(ManifestError):
        load_manifest(fifo)
