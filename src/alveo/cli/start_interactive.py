"""Readable local review for the same guarded startup used by chat hosts."""

import sys
import termios
from pathlib import Path
from textwrap import indent
from typing import Any

import typer

from alveo.bootstrap.recommendations import Focus
from alveo.bootstrap.start import StartRequest, start


def _next(plan: dict[str, Any]) -> None:
    typer.echo("No chats are created and no tasks are sent by local setup.")
    typer.echo(f"Next  {plan['next_action']}")


def _preview(plan: dict[str, Any]) -> None:
    registration, team = plan["registration"], plan["team"]
    env, skill = plan["environment"], plan["skill"]
    if not registration["root"].isprintable() or not env["store"].isprintable():
        raise ValueError("Choose printable project and journal paths.")
    typer.echo(f"ALVEO  {plan['mode'].title()}  ·  {registration['root']}")
    work = plan.get("first_work", {})
    if work.get("deliverables"):
        first = work["deliverables"][0]
        typer.echo(f"First result  {first['outcome']}")
        typer.echo(f"Verify  {first['acceptance']}")
        if work["state"] == "canonical":
            typer.echo(f"First proposed group  {', '.join(work['waves'][0])}")
    elif work.get("state") == "select-feature":
        typer.echo("Select the active Spec Kit feature before assigning work.")
    elif work:
        typer.echo("Check the existing backlog before assigning work.")
    typer.echo(f"Provider  {registration['provider']}  ·  {plan['onboarding']['lifecycle']}")
    typer.echo(f"Team ({team['size']})  {team['focus']}  ·  proposed roles and practices")
    for role, binding in team["bindings"].items():
        typer.echo(f"  {role}  —  {', '.join(binding['skills'])}")
    stack = plan["stack"]
    typer.echo(f"Stack  {stack['state']}  {', '.join(stack['stacks'])}".rstrip())
    typer.echo(f"Suggested profile  {stack['profile'] or 'none'}")
    if stack["checks"]:
        typer.echo("Suggested checks (not run)")
        for check in stack["checks"]:
            typer.echo(f"  {check}")
    typer.echo(f"Private journal  {env['operation']} {env['store']}")
    if plan["environment_notice"]:
        typer.echo(plan["environment_notice"])
    if env["tools"]:
        tools = env["tools"]
        typer.echo(f"Prepare tools  {env['profile']}")
        for image, pull in (("image", "pull"), ("browser", "browser_pull")):
            if image in tools:
                action = "pull" if tools[pull] else "reuse"
                typer.echo(f"  {action} {tools[image]}")
        for package in tools.get("packages", []):
            action = "fetch" if package["url"] in tools["download"] else "reuse"
            typer.echo(f"  {action} {package['name']}@{package['version']}")
        for url in tools.get("download", []):
            typer.echo(f"  download {url}")
    else:
        typer.echo("No downloads or tool installation planned.")
    typer.echo("Project files")
    for change in registration["changes"]:
        typer.echo(f"  {change['operation']} {change['path']}")
    if not registration["changes"]:
        typer.echo("  reuse .alveo/project.json")
    typer.echo(f"  {skill['operation']} {skill['path']} (project Skill)")
    for file in plan["documents"]["files"]:
        typer.echo(f"  {file['operation']} {file['path']}")
        if file["content"]:
            typer.echo(indent(file["content"].rstrip(), "    "))
    _next(plan)


def _choice(editable: bool) -> str:
    # Do not let a multiline paste into a free-text field approve the result.
    if sys.stdin.isatty():
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    prompt = "Apply local setup? (yes, edit, no)" if editable else "Apply local setup? (yes, no)"
    return str(typer.prompt(prompt, default="no")).strip().casefold()


def local_setup(
    root: Path,
    store: Path | None,
    idea: str,
    focus: Focus | None,
    size: int | None,
    guided: bool,
    prepare: bool,
    interactive: bool,
) -> None:
    fields: dict[str, Any] = {
        "idea": idea,
        "mode": "guided" if guided else "balanced",
        "size": size,
    }
    if focus:
        fields["focus"] = focus
    if prepare:
        fields["profile"] = "auto"
    request = StartRequest.model_validate(fields)
    preview = start(root, store, request)
    if "workspace" in preview:
        work = preview["workspace"]
        typer.echo(f"ALVEO  {work['name']}  ·  {work['domain']}  ·  {work['lifecycle']}")
        typer.echo("Team  " + ", ".join(work["roles"]))
        for key, value in work["brief"].items():
            typer.echo(f"{key.title()}  {value}")
        if preview["state"] == "resume":
            typer.echo(
                "Resumed. Open work: "
                + ", ".join(t["title"] for t in work["tasks"] if t["status"] != "done")
            )
        elif interactive:
            typer.echo("Save in the private workspace journal only. No external actions.")
            if _choice(False) in {"yes", "y"}:
                start(root, store, request, preview["digest"])
                typer.echo("Workspace saved.")
            else:
                typer.echo("Cancelled. No changes made.")
        else:
            typer.echo("Preview only. Run in a terminal to approve local setup.")
        return
    _preview(preview)
    if not interactive:
        typer.echo("Preview only. Run in a terminal to approve local setup.")
        return
    editable = any(file["operation"] == "create" for file in preview["documents"]["files"])
    choice = _choice(editable)
    if editable and choice in {"e", "edit"}:
        typer.echo("Press Enter to skip a question.")
        fields["answers"] = {
            key: typer.prompt(question, default="", show_default=False).strip() or None
            for key, question in preview["onboarding"]["questions"].items()
        }
        request = StartRequest.model_validate(fields)
        preview = start(root, store, request)
        _preview(preview)
        choice = _choice(False)
    if choice not in {"y", "yes"}:
        typer.echo("Cancelled. No changes made.")
        return
    result = start(root, store, request, preview["digest"])
    typer.echo("Local setup ready." if result["changed"] else "Local setup ready. No changes.")
    _next(result)
