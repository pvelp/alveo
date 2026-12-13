"""Owner review of an existing local workflow advisor proposal."""

import sqlite3
from pathlib import Path
from typing import Annotated, Literal

import typer

from alveo.cli._output import JsonOutput, emit, fail


def parse_bindings(entries: list[str] | None) -> dict[str, str]:
    bindings = {}
    for entry in entries or ():
        step, _, package = entry.partition("=")
        if not step or not package or "=" in package or step in bindings:
            raise ValueError("Use one --bind STEP=PACKAGE for each selected step.")
        bindings[step] = package
    return bindings


def decision(
    workflow: Path,
    inputs: Annotated[Path, typer.Option("--inputs", help="Reviewed advisor observation JSON.")],
    store: Annotated[
        Path, typer.Option("--store", help="Owner-private project journal directory.")
    ],
    action: Annotated[
        Literal["approve-all", "partial", "reject", "defer"] | None,
        typer.Option(help="Preview a choice. Omit for current status."),
    ] = None,
    step: Annotated[
        list[str] | None, typer.Option("--step", help="Repeat for partial selection.")
    ] = None,
    approve: Annotated[
        str | None, typer.Option(help="Record the exact reviewed decision digest.")
    ] = None,
    bind: Annotated[
        list[str] | None,
        typer.Option("--bind", help="Bind STEP=PACKAGE to journal progress. Repeat per step."),
    ] = None,
    refresh: Annotated[
        bool,
        typer.Option(
            "--refresh", help="Include scheduler capacity without binding individual steps."
        ),
    ] = False,
    request_review: Annotated[
        bool,
        typer.Option(
            "--request-review", help="Record a private review request for a pending proposal."
        ),
    ] = False,
    json_output: JsonOutput = False,
) -> None:
    """Preview or record a team decision without dispatching workers."""
    from alveo.orchestration.advisor import load_advisor_inputs
    from alveo.orchestration.teams import team_decision
    from alveo.orchestration.workflow import load_workflow

    try:
        if request_review and (action is not None or step or approve is not None):
            raise ValueError("Request a review separately from a team decision.")
        result = team_decision(
            load_workflow(workflow),
            load_advisor_inputs(inputs),
            store,
            action=action,
            selected=tuple(step or ()),
            approval=approve,
            bindings=parse_bindings(bind) if bind or refresh else None,
        )
        if request_review:
            _request_review(store, result)
    except sqlite3.Error:
        fail(ValueError("Cannot verify or record this project journal decision."))
    except (OSError, ValueError) as exc:
        fail(exc)
    if not json_output and result["status"] == "preview":
        typer.echo(f"Repeat with --approve {result['digest']} to record this decision.")
    emit(result)


def _request_review(store: Path, result: dict[str, object]) -> None:
    """The owner explicitly requests local review. This does not decide the proposal."""
    import json

    from alveo.bootstrap.project import _lock_project
    from alveo.cli.hooks import _local_roles
    from alveo.orchestration.advisor import TeamProposal
    from alveo.orchestration.events import _require_role
    from alveo.orchestration.hook_lifecycle import receipt
    from alveo.orchestration.runs import _project
    from alveo.orchestration.teams import _history, _proposal_stream
    from alveo.security.authority import AuthorityRole
    from alveo.storage import LocalEventStore, owner_storage_location

    if result["status"] != "pending":
        raise ValueError("Only a pending team proposal can request review.")
    proposal = TeamProposal.model_validate_json(json.dumps(result["proposal"]))
    binding = proposal.scope
    if binding is None:
        raise ValueError("A registered project is required.")
    location = owner_storage_location(store)
    with _lock_project(Path(binding.root)):
        project = _project(Path(binding.root), provider=None)
        owner, _, roster = _local_roles(project.scope)
        _require_role(project.scope, owner, roster, AuthorityRole.HUMAN_APPROVER)
        subject = _proposal_stream(proposal, location)
        if (
            project.registration_instance != binding.registration_instance
            or project.registration_digest != binding.registration_sha256
            or _history(
                location, project.scope, subject, tuple(item.step for item in proposal.workers)
            )
        ):
            raise ValueError("Review the current team proposal before requesting approval.")
        journal = LocalEventStore(store, expected_location=location)
        request = receipt(project.scope, project.registration_instance, "team.proposal", subject)
        saved = journal.append(project.scope, request)
        result["review_request"] = saved.event_id
