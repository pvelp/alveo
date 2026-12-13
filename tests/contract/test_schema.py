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


def test_workspace_schema_has_an_editable_employee_example_validated_offline(tmp_path):
    from typer.testing import CliRunner

    from alveo.cli import app
    from alveo.config.workspace import load_workspace_manifest

    runner = CliRunner()
    result = runner.invoke(app, ["config", "schema", "--kind", "workspace"])
    assert result.exit_code == 0, result.output
    schema = json.loads(result.stdout)
    assert schema["title"] == "WorkspaceManifest"
    assert schema["properties"]["employees"]["additionalProperties"] is False
    assert (
        schema["$defs"]["WorkspaceProject"]["properties"]["assignments"]["additionalProperties"]
        is False
    )
    assert schema["$defs"]["WorkspaceEmployee"]["properties"]["runtimes"]["uniqueItems"]
    document = schema["examples"][0]
    path = write_manifest(tmp_path, json.dumps(document), "json")
    manifest = load_workspace_manifest(path)
    assert manifest.projects["product"].assignments["design"].employee == "alex"
    checked = runner.invoke(app, ["config", "validate", str(path), "--kind", "workspace", "--json"])
    assert checked.exit_code == 0, checked.output
    assert json.loads(checked.stdout) == {"valid": True, "workspace_id": manifest.workspace_id}
    assert sorted(tmp_path.iterdir()) == [path]
    assert runner.invoke(app, ["validate", str(path)]).exit_code == 2


@pytest.mark.parametrize("change", ["duplicate", "tag", "secret", "unknown", "runtime", "version"])
def test_offline_workspace_validation_uses_binding_rules_without_exposing_values(tmp_path, change):
    from typer.testing import CliRunner

    from alveo.cli import app

    text = """schema_version: 1
workspace_id: studio
policy_revision: local-v1
roots: {notes: knowledge}
employees:
  alex:
    revision: 1.0.0
    role: {namespace: alveo, id: architect, version: 1.0.0}
    runtimes: [codex]
projects:
  product:
    kind: software
    sources: [notes]
    assignments: {design: {employee: alex, runtime: codex}}
"""
    mutations = {
        "duplicate": ("workspace_id: studio", "workspace_id: studio\nworkspace_id: PRIVATE"),
        "tag": ("studio", "!!str PRIVATE"),
        "secret": ("kind: software", "kind: software\n    api_key: PRIVATE"),
        "unknown": ("employee: alex", "employee: private-id"),
        "runtime": ("runtime: codex", "runtime: openbot"),
        "version": ("revision: 1.0.0", "revision: PRIVATE"),
    }
    path = write_manifest(tmp_path, text.replace(*mutations[change]))
    checked = CliRunner().invoke(app, ["validate", str(path), "--kind", "workspace", "--json"])
    assert checked.exit_code == 2
    assert "PRIVATE" not in checked.output
    assert "option" not in checked.output.lower()
    assert "private-id" not in checked.output
    if change == "unknown":
        assert "employee declared in this workspace" in checked.output
    if change == "runtime":
        assert "compatible runtime" in checked.output


def test_namespaced_source_provenance_round_trips_without_rewriting_legacy_v1(tmp_path):
    source = {
        "source": "owner",
        "revision": "review-7",
        "sha256": "a" * 64,
        "created_at": "2026-12-11T09:30:00Z",
    }
    legacy = load_manifest(write_manifest(tmp_path, FULL))
    document = legacy.model_dump(mode="json")
    assert "extensions" not in document
    document["extensions"] = {"org.example": source}
    current = load_manifest(write_manifest(tmp_path, json.dumps(document), "json"))
    assert current.model_dump(mode="json") == document
    assert current.environments["review"].runtime.default == "claude-code"
    for change in (
        {"created_at": "2026-12-11T09:30:00+02:00"},
        {"created_at": "2026-02-31T02:00:00Z"},
        {"sha256": "short"},
        {"revision": ""},
        {"token": "PRIVATE"},
    ):
        document["extensions"] = {"org.example": {**source, **change}}
        with pytest.raises(ManifestError):
            load_manifest(write_manifest(tmp_path, json.dumps(document), "json"))
    document["extensions"] = {"unqualified": source}
    with pytest.raises(ManifestError):
        load_manifest(write_manifest(tmp_path, json.dumps(document), "json"))


@pytest.mark.parametrize("secret", ["token=synthetic", "Bearer synthetic", "sk-abcdefghij"])
def test_direct_bootstrap_rejects_embedded_credential_values(tmp_path, secret):
    with pytest.raises(ManifestError) as error:
        load_manifest(
            write_manifest(tmp_path, FULL.replace("Existing microservice system", secret))
        )
    assert secret not in str(error.value)


@pytest.mark.parametrize(
    "kind",
    [
        "bootstrap",
        "workspace",
        "role",
        "team",
        "agent-instance",
        "team-instance",
        "skill",
        "power",
        "canonical",
    ],
)
def test_model_family_examples_round_trip_and_refuse_invalid_data(tmp_path, kind):
    import yaml
    from typer.testing import CliRunner

    from alveo.cli import app
    from alveo.config.schemas import load_typed_manifest

    runner = CliRunner()
    response = runner.invoke(app, ["config", "schema", "--kind", kind])
    assert response.exit_code == 0, response.output
    schema = json.loads(response.stdout)
    assert schema["$schema"].endswith("2020-12/schema")
    assert schema["examples"]
    for document in schema["examples"]:
        path = write_manifest(tmp_path, json.dumps(document), "json")
        result = runner.invoke(app, ["config", "validate", str(path), "--kind", kind, "--json"])
        assert result.exit_code == 0, result.output
        assert json.loads(result.stdout)["valid"]
        model = load_typed_manifest(path, kind)
        encoded = model.model_dump(mode="json", by_alias=True)
        assert load_typed_manifest(write_manifest(tmp_path, yaml.safe_dump(encoded)), kind) == model
        assert (
            load_typed_manifest(write_manifest(tmp_path, json.dumps(encoded), "json"), kind)
            == model
        )
        for bad in (
            json.dumps({**document, "schema_version": 2}),
            json.dumps({**document, "password": "PRIVATE"}),
            '{"name":"one","name":"two"}',
        ):
            with pytest.raises(ManifestError) as invalid:
                load_typed_manifest(write_manifest(tmp_path, bad, "json"), kind)
            assert "PRIVATE" not in str(invalid.value)
        with pytest.raises(ManifestError):
            load_typed_manifest(write_manifest(tmp_path, "!!python/name:os.getcwd ''"), kind)


@pytest.mark.parametrize(
    "kind,field",
    [("role", "mission"), ("team", "mission"), ("skill", "description"), ("power", "summary")],
)
def test_typed_text_diagnostics_never_include_credential_values(tmp_path, kind, field):
    from alveo.config.schemas import load_typed_manifest, manifest_schema

    document = manifest_schema(kind)["examples"][0]
    document[field] = "token=PRIVATE"
    with pytest.raises(ManifestError) as invalid:
        load_typed_manifest(write_manifest(tmp_path, json.dumps(document), "json"), kind)
    assert "PRIVATE" not in str(invalid.value)


def test_legacy_minimal_documents_remain_readable_as_current_models(tmp_path):
    from alveo.config.schemas import load_typed_manifest

    ref = {"namespace": "demo", "id": "lead", "version": "1.0.0"}
    scope = {"tenant": "local", "project": "product"}
    fixtures = {
        "bootstrap": {"project": {"kind": "software", "id": "product", "roots": ["."]}},
        "workspace": {
            "workspace_id": "demo",
            "policy_revision": "v1",
            "roots": {"notes": "knowledge"},
            "projects": {"product": {"kind": "business", "sources": ["notes"]}},
        },
        "role": {"identity": ref, "mission": "Review a change."},
        "team": {
            "identity": ref,
            "mission": "Review a change.",
            "mode": "solo",
            "review_policy": "human",
            "members": [{"id": "worker", "role": ref, "duty": "worker"}],
            "default_workflow": "direct",
            "max_parallel_agents": 1,
            "max_total_agents": 1,
        },
        "agent-instance": {"id": "alex", "scope": scope, "role": ref, "runtime": "codex"},
        "team-instance": {"id": "solo", "scope": scope, "template": ref, "assignments": []},
        "skill": {"name": "review", "description": "Review work.", "allowed-tools": "Read"},
        "power": {"identity": ref, "summary": "Review work.", "plugin_api": 1},
        "canonical": {
            "scope": {"project": scope, "root": "/example/product"},
            "provider": {"provider": "none", "sdd": False, "execution": "unsupported"},
        },
    }
    for kind, document in fixtures.items():
        if kind != "skill":
            document["schema_version"] = 1
        original = load_typed_manifest(write_manifest(tmp_path, json.dumps(document), "json"), kind)
        encoded = original.model_dump_json(by_alias=True)
        assert load_typed_manifest(write_manifest(tmp_path, encoded, "json"), kind) == original
        if kind == "skill":
            assert json.loads(encoded)["allowed-tools"] == "Read"


@pytest.mark.parametrize("field", ["access_token", "Authorization", "api-token", "private_key"])
def test_skill_metadata_rejects_embedded_credentials(tmp_path, field):
    from alveo.config.schemas import load_typed_manifest

    data = {"name": "demo", "description": "Inspect work.", "metadata": {field: "PRIVATE"}}
    with pytest.raises(ManifestError):
        load_typed_manifest(write_manifest(tmp_path, json.dumps(data), "json"), "skill")
