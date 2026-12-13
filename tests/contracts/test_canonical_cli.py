import hashlib
import json
from pathlib import Path

from typer.testing import CliRunner

from alveo.bootstrap.project import apply_plan, compile_plan
from alveo.cli import app
from alveo.config import BootstrapManifest


def test_cli_exports_current_feature_refs_without_copying_authored_content(tmp_path: Path) -> None:
    feature = "delivery/approved work"
    sources = {
        ".specify/memory/constitution.md": b"# Rules\n",
        f"{feature}/spec.md": b"# PRIVATE-REQUIREMENT\n",
        f"{feature}/plan.md": b"# PRIVATE-PLAN\n",
        f"{feature}/tasks.md": b"- [ ] T001 PRIVATE-TASK\r\n",
    }
    for relative, content in sources.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    manifest = BootstrapManifest.model_validate(
        {"schema_version": 1, "project": {"id": "delivery", "kind": "software", "roots": ["."]}}
    )
    plan = compile_plan(manifest, tmp_path)
    apply_plan(plan, str(plan.to_dict()["digest"]))
    args = ["--root", str(tmp_path), "--feature", feature]
    reference = CliRunner().invoke(app, ["project", "references", *args])
    assert reference.exit_code == 0, reference.output
    context = CliRunner().invoke(app, ["project", "context", "--json", *args])
    assert context.exit_code == 0, context.output
    refs = json.loads(reference.stdout)["provider_context"]["artifacts"]
    assert refs == json.loads(context.stdout)["artifacts"]
    assert {item["path"]: item["sha256"] for item in refs} == {
        name: hashlib.sha256(content).hexdigest() for name, content in sources.items()
    }
    assert "PRIVATE-" not in reference.stdout + context.stdout
    assert all((tmp_path / name).read_bytes() == content for name, content in sources.items())
