"""Use the published examples as inputs to a real, installed wheel outside the checkout."""

import json
import os
import shlex
import subprocess
import tarfile
from pathlib import Path

import pytest
from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[2]


def test_core_explains_the_company_export_and_rollback_before_selection():
    for readme in ("README.md", "README.ru.md"):
        guide = (ROOT / readme).read_text()
        assert "Import JSON" in guide
        assert "docs/universal-projects.md#try-an-application-export" in guide
    boundary = (ROOT / "docs/releases/core-1.md").read_text()
    assert "Import JSON" in boundary and "pre-import backup" in boundary
    guide = (ROOT / "docs/universal-projects.md").read_text()
    assert "pre-import backup" in guide and "does not contain this feature" not in guide
    html = (ROOT / "src/alveo/ui/live_office.html").read_text()
    dialog = html.split('id="import-panel"', 1)[1].split('id="import-form"', 1)[0]
    assert "synthetic" in dialog and "disposable company" in dialog


def examples(path, language):
    return [
        token.content.strip()
        for token in MarkdownIt().parse((ROOT / path).read_text())
        if token.type == "fence" and token.info == language
    ]


@pytest.mark.parametrize(
    ("readme", "provider"), [("README.md", "none"), ("README.ru.md", "spec-kit")]
)
def test_readme_one_pass_setup(tmp_path, wheel_cli, installed_command, readme, provider):
    constitution = tmp_path / ".specify/memory/constitution.md"
    if provider == "spec-kit":
        constitution.parent.mkdir(parents=True)
        constitution.write_text("# Existing rules\n")
    command = next(line for line in examples(readme, "sh") if line.startswith("alveo setup"))
    assert shlex.split(command) == ["alveo", "setup"]
    output = installed_command(wheel_cli, "setup", answers="software\nexample\nstarter\ny\n")
    assert '"team_preview"' in output
    registration = json.loads((tmp_path / ".alveo/project.json").read_text())
    assert registration["manifest"]["team"]["template"] == "software-engineering"
    assert registration["manifest"]["specification"]["provider"] == provider
    if provider == "spec-kit":
        assert constitution.read_text() == "# Existing rules\n"
    else:
        assert not constitution.exists()


def test_readme_cli_preview_matches_real_installed_output(wheel_cli, installed_command):
    usage = installed_command(wheel_cli, "--help")
    assert any("│ doctor " in block and block in usage for block in examples("README.md", "text"))
    command = next(line for line in examples("README.md", "sh") if line.startswith("alveo setup "))
    assert shlex.split(command) == ["alveo", "setup", "--dry-run", "--json"]
    plan = json.loads(
        installed_command(
            wheel_cli, *shlex.split(command)[1:], answers="software\nexample\nstarter\n"
        )
    )
    team = plan["team_preview"]
    assert team["template"]["id"] == "software-engineering"
    assert team["independent_review_required"] and not team["granted_permissions"]


def test_documented_project_example_and_agent_guide(tmp_path, wheel_cli, installed_command):
    path = tmp_path / "project.yaml"
    guide = "docs/cli-guide.md"
    path.write_text(next(item for item in examples(guide, "yaml") if "\nproject:\n" in item))
    commands = next(
        item for item in examples(guide, "sh") if item.startswith("alveo config validate")
    )
    approved = {
        "config validate project.yaml --json",
        "bootstrap guide --runtime codex --json",
        "setup --config project.yaml --dry-run --non-interactive --json",
    }
    results = {}
    for line in commands.splitlines():
        if line.startswith("alveo ") and line[6:] in approved:
            results[line[6:].split()[0]] = json.loads(
                installed_command(wheel_cli, *shlex.split(line)[1:])
            )
    assert results["config"]["valid"]
    assert results["bootstrap"]["runtime"] == "codex" and results["bootstrap"]["manual_examples"]
    assert results["setup"]["digest"] and not (tmp_path / ".alveo").exists()


def test_skill_authoring_example_loads_from_the_documented_layout(
    tmp_path, wheel_cli, installed_command
):
    skill = tmp_path / "example-skill"
    skill.mkdir()
    sample = next(
        block
        for block in examples("docs/cli-guide.md", "markdown")
        if "name: example-skill" in block
    )
    (skill / "SKILL.md").write_text(sample)
    report = json.loads(
        installed_command(wheel_cli, "registry", "skill", "./example-skill", "--json")
    )
    assert report["name"] == "example-skill" and report["license"] == "Apache-2.0"


def test_generated_workspace_example_validates_in_the_installed_cli(
    tmp_path, wheel_cli, installed_command
):
    ref = json.loads(installed_command(wheel_cli, "config", "schema", "--kind", "workspace"))
    (tmp_path / "product-workspace.json").write_text(json.dumps(ref["examples"][0]))
    result = json.loads(
        installed_command(
            wheel_cli, "validate", "product-workspace.json", "--kind", "workspace", "--json"
        )
    )
    assert result["valid"]


def test_openapi_is_generated_by_the_installed_sidecar(distribution, clean_install, tmp_path):
    wheel = next(distribution.glob("*.whl"))
    command = clean_install(f"{wheel}[sidecar]")
    python = command.resolve().with_name("python")
    result = subprocess.run(
        [python, "-I", ROOT / "scripts/export_sidecar_schema.py", "--check"],
        cwd=tmp_path,
        env={"PATH": os.defpath, "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_installed_chat_skill_and_registration(wheel_cli, installed_command, tmp_path):
    def run(*options):
        return json.loads(installed_command(wheel_cli, "connect", "--json", *options))

    skill = run("--skill-only")
    assert not list(tmp_path.iterdir())
    added = run("--skill-only", "--approve-plan", skill["digest"])
    assert added["changed"]
    assert (tmp_path / skill["path"]).read_text() == skill["content"]
    assert "name: alveo\n" in skill["content"]
    args = ("--focus", "web", "--runtime", "openbot")
    plan = run(*args)
    assert "frontend" in plan["recommendations"]["roles"]
    assert plan["diagnostics"]["task_sent"] is False
    assert run(*args, "--approve-plan", plan["digest"])["changed"]
    assert not run()["preview"]["changes"]


def test_installed_chat_group_preview_and_receipt(
    wheel_cli, installed_command, tmp_path, tmp_path_factory
):
    def run(*options, data=""):
        return json.loads(installed_command(wheel_cli, *options, answers=data))

    preview = run("connect", "--json")
    run("connect", "--json", "--approve-plan", preview["digest"])
    (tmp_path / "change.md").write_text("Plan accessibility checks for a fictional website.")
    journal = tmp_path_factory.mktemp("chat-journal")
    journal.chmod(0o700)
    cli = ["run", "delegate", "--store", str(journal)]
    command = [*cli, "--role", "frontend", "--request", "change.md"]
    group = next(
        block for block in examples("docs/cli-guide.md", "json") if '"scope":"menu.md"' in block
    )
    plan = run(*command, data=group)
    receipt = run(*command, "--approve-plan", plan["digest"], data=group)
    assert not receipt["launched"] and receipt["state"] == "reserved"
    assert run(*cli, "--status")["ids"] == ["menu", "motion"]
    result = run(*cli, "--finish", plan["digest"], data='{"menu":"returned","motion":"returned"}')
    assert result["state"] == "review" and result["accepted"] is False


def test_installed_project_chat_protocol(wheel_cli, installed_command, tmp_path, tmp_path_factory):
    from uuid import UUID

    def run(*options, body=None):
        data = json.dumps(body) if body else ""
        return json.loads(installed_command(wheel_cli, *options, answers=data))

    guide = run("connect", "--skill-only", "--json")["content"]
    for term in (
        "alveo team chat",
        "create_thread",
        "send_message_to_thread",
        "wait_threads",
        "read_thread",
        "turnStatus",
        "unmatched",
        "running_turn",
    ):
        assert term in guide
    preview = run("connect", "--json")
    run("connect", "--json", "--approve-plan", preview["digest"])
    (tmp_path / "request.md").write_text("Review the API proposal.")
    journal = tmp_path_factory.mktemp("project-chats")
    journal.chmod(0o700)
    cli = ["team", "chat", "--store", str(journal)]
    assert "--session" in guide and '"cycle"' in guide
    status = run(*cli, "--status")
    frames = '{"command":{"action":"status"}}\n' * 2
    lines = installed_command(wheel_cli, *cli, "--session", answers=frames).splitlines()
    assert [json.loads(row) for row in lines] == [{"result": status}] * 2
    project, coord, employee, turn, next_turn = (str(UUID(int=n)) for n in range(1, 6))

    def reserve(body):
        plan = run(*cli, body=body)
        assert plan["state"] == "preview"
        reserved = run(*cli, "--approve-plan", plan["digest"], body=body)
        assert reserved["state"] == "reserved"
        return reserved["calls"][0]

    create = reserve(
        {"action": "roster", "projectId": project, "coordinator": coord, "roles": ["backend"]}
    )
    assert create["tool"] == "create_thread"
    thread = {
        "id": employee,
        "projectId": project,
        "hostId": "local",
        "cwd": str(tmp_path.resolve()),
        "turn": turn,
        "status": "idle",
    }

    def observe(op):
        return run(
            *cli,
            body={
                "action": "observe",
                "thread": thread,
                "coordinator": coord,
                "turnStatus": "completed",
                "token": op["token"],
                "reply": op["token"] + "\nAcknowledged.",
            },
        )

    assert observe(create)["state"] == "ready"
    send = reserve(
        {"action": "assign", "coordinator": coord, "threads": [thread], "request": "request.md"}
    )
    assert send["tool"] == "send_message_to_thread" and send["args"]["threadId"] == employee
    thread.update(turn=next_turn, status="active")
    run(
        *cli,
        body={
            "action": "observe",
            "thread": thread,
            "coordinator": coord,
            "turnStatus": "inProgress",
            "token": send["token"],
        },
    )
    thread["status"] = "idle"
    before = run(*cli, "--status")
    for marker in (send["token"], None, create["token"]):
        for task in (None, "request.md", "other.md"):
            check = {
                "coordinator": coord,
                "thread": thread,
                "turnStatus": "completed",
                "marker": marker,
                "task": task,
            }
            report = run(
                "team", "resume", "--store", str(journal), "--check-turn", "--json", body=check
            )
            expected = set()
            if marker != send["token"]:
                expected.add("missing-marker" if marker is None else "wrong-marker")
            if task == "other.md":
                expected.add("wrong-task")
            assert {issue["signal"] for issue in report["context"]} == expected
            assert not report["accepted"] and send["token"] not in json.dumps(report)
    assert run(*cli, "--status") == before
    assert observe(send)["state"] == "review"
    status = run(*cli, "--status")
    assert status["members"] == {"backend": employee} and not status["pending"]
    assert status["accepted"] is False


def test_source_archive_contains_readme_visuals(distribution):
    parser = MarkdownIt().enable("table")
    with tarfile.open(next(distribution.glob("*.tar.gz"))) as source:
        paths = {m.name.split("/", 1)[1]: m for m in source if m.isfile() and "/" in m.name}
        for readme in ("README.md", "README.ru.md"):
            visuals = {
                url
                for block in parser.parse((ROOT / readme).read_text())
                for item in block.children or []
                if (url := item.attrGet("src") or item.attrGet("href"))
                and url.startswith("docs/assets/")
            }
            assert visuals and not visuals - paths.keys(), sorted(visuals - paths.keys())
            for name in visuals:
                asset = source.extractfile(paths[name])
                assert asset and asset.read() == (ROOT / name).read_bytes()


@pytest.mark.parametrize("readme", ["README.md", "README.ru.md"])
def test_quick_start_installs_the_published_core_beta(readme):
    # The release branch can contain an unpublished candidate. Pin the public download.
    releases = "https://github.com/pvelp/alveo/releases"
    tag = "v0.1.0-beta.1"
    package = "0.1.0b1"
    wheel = f"alveo_cli-{package}-py3-none-any.whl"
    guide = (ROOT / readme).read_text()
    assert f"({releases}/tag/{tag})" in guide
    assert examples(readme, "sh")[0].splitlines() == [
        f"uv tool install --compile-bytecode {releases}/download/{tag}/{wheel}",
        "alveo --version",
    ]
    assert f"`alveo {package}`" in guide


@pytest.mark.parametrize(("readme", "suffix"), [("README.md", ""), ("README.ru.md", "-ru")])
def test_readme_illustrates_the_current_office_and_chat_workflow(readme, suffix):
    import xml.etree.ElementTree as ET

    images = [
        child.attrGet("src")
        for token in MarkdownIt().parse((ROOT / readme).read_text())
        for child in token.children or []
        if child.type == "image"
    ]
    assert images[:2] == [
        "docs/assets/readme/alveo-cover.svg",
        f"docs/assets/readme/balanced-review{suffix}.svg",
    ]
    assert images[2] == "docs/assets/readme/company-office-1.png"
    for view in ("office", "tasks", "company-office-1"):
        name = f"docs/assets/readme/{view}.png"
        assert name in images
        assert (ROOT / name).read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    for diagram in ("balanced-review", "context-recovery"):
        name = f"docs/assets/readme/{diagram}{suffix}.svg"
        assert name in images
        svg = ET.parse(ROOT / name).getroot()
        assert svg.get("{http://www.w3.org/XML/1998/namespace}lang") == ("ru" if suffix else "en")
        assert svg.findtext("{http://www.w3.org/2000/svg}title")
        assert not svg.findall(".//{http://www.w3.org/2000/svg}script")


def test_chat_recovery_example_matches_installed_decision(tmp_path, wheel_cli, installed_command):
    readme = (ROOT / "README.md").read_text()
    assert "docs/coordinator.md#when-work-stops" in readme
    assert "docs/local-update.md" in readme
    guide = (ROOT / "docs/coordinator.md").read_text().split("## When work stops", 1)[1]
    command = shlex.split(guide.split("```sh\n", 1)[1].split("\n", 1)[0])
    assert command == ["alveo", "team", "resume", "--decisions", "--json"]

    def invoke(*args, request=None):
        return json.loads(installed_command(wheel_cli, *args, answers=json.dumps(request)))

    goal = {"idea": "Build an API for a technical blog", "profile": None}
    preview = invoke("start", "--chat", request=goal)
    invoke("start", "--chat", "--approve-plan", preview["digest"], request=goal)
    registration = tmp_path / ".alveo/project.json"
    before = registration.read_bytes()
    response = invoke("start", "--chat", request={"idea": "Where did we stop?"})
    decision = invoke(*command[1:])
    assert decision == response["status"]["decision"]
    assert decision["owner_required"] and decision["summary"]["code_tasks"] == 0
    assert registration.read_bytes() == before and not response["changed"]
