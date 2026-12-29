"""Compose local draft assignments for an explicitly selected set of business teams."""

from typing import NamedTuple

from alveo.bootstrap.professions import Record, detect, digest, line, proposal
from alveo.bootstrap.role_library import playbook
from alveo.orchestration.office_plans import bind_task


class _Draft(NamedTuple):
    role: str
    deliverable: str
    criterion: str
    needs: tuple[str, ...] = ()
    claims: bool = False


# The first role leads the team. Only link inputs that a particular draft consumes.
_TEAMS = {
    "sales": (
        _Draft(
            "sales-manager",
            "enquiry checklist",
            "Flag missing dates, budget and consent before any contact.",
        ),
        _Draft(
            "analyst",
            "sales offer",
            "Separate assumptions from verified features, prices and terms.",
            ("architect",),
        ),
    ),
    "website": (
        _Draft(
            "frontend",
            "page layout brief",
            "Describe keyboard navigation and narrow-screen error states. No code.",
        ),
        _Draft(
            "technical-writer",
            "landing page copy",
            "Trace each claim to current terms and flag missing sources.",
            claims=True,
        ),
    ),
    "product": (
        _Draft(
            "architect",
            "product brief",
            "Define the user journey, exclusions and acceptance cases. No code.",
        ),
        _Draft(
            "backend",
            "interface brief",
            "Specify input validation and retry behavior on paper. No code.",
            ("architect",),
        ),
        _Draft(
            "qa",
            "verification plan",
            "Map each journey to a test and an expected result. No execution.",
            ("architect",),
        ),
    ),
    "marketing": (
        _Draft(
            "strategist",
            "campaign brief",
            "Name the target audience, channel rationale and stop rule.",
        ),
        _Draft(
            "marketing-analyst",
            "measurement plan",
            "Define the baseline, period and conversion denominator.",
            ("strategist",),
        ),
    ),
    "social": (
        _Draft(
            "copywriter",
            "launch post",
            "Use only evidenced claims, omit personal details and keep it unpublished.",
            ("strategist",),
            claims=True,
        ),
        _Draft(
            "designer",
            "visual layout",
            "Check legibility at channel size and list required asset rights.",
        ),
    ),
    "video": (
        _Draft(
            "producer",
            "production brief",
            "List format, duration and rights needed for planned shots.",
        ),
        _Draft(
            "video-editor",
            "launch storyboard",
            "Time each shot and cite the source of each claim. No upload.",
            ("producer", "strategist"),
            claims=True,
        ),
    ),
}
_TRAVEL_OFFER = _Draft(
    "travel-agent",
    "travel offer",
    "Check supplier, dates, currency, fees, availability and expiry.",
)


def _skill(role: str) -> Record:
    book = playbook(role)
    return dict(
        procedure=book["procedure"],
        criteria=" ".join(book["criteria"]),
        origin="alveo/role-library",
        version="1.0.0",
        sha256=digest(book),
        grants=[],
    )


def build_portfolio(uid: str, idea: str, teams: list[str]) -> Record:
    """Prepare a fresh company candidate. The caller owns confirmation and persistence."""
    if (
        not isinstance(teams, list)
        or not 1 <= len(teams) <= len(_TEAMS)
        or any(not isinstance(team, str) or team not in _TEAMS for team in teams)
        or len(set(teams)) != len(teams)
    ):
        raise ValueError("Select distinct teams from " + ", ".join(_TEAMS) + ".")
    idea = line(idea)
    domain = "travel" if detect(idea) == "travel" else "custom"
    state = proposal(uid, dict(idea=idea, domain=domain, roles=["coordinator"]))
    selected = {team: _TEAMS[team] for team in teams}
    if domain == "travel" and "sales" in selected:
        selected["sales"] = (_TEAMS["sales"][0], _TRAVEL_OFFER)

    departments = ["management", *teams]
    leads = {team: drafts[0].role for team, drafts in selected.items()}
    members = {"coordinator": "management"}
    members.update({d.role: team for team, drafts in selected.items() for d in drafts})
    state.update(
        departments=departments,
        leads={"management": "coordinator", **leads},
        projects=[
            dict(id=team, name=team, department=team, parent=None, status="open")
            for team in departments
        ],
        roles=list(members),
        employees=[
            dict(id="person-" + digest([uid, role])[:16], name=role, role=role, department=team)
            for role, team in members.items()
        ],
        skills={role: _skill(role) for role in members},
        unfilled=[],
        tasks=[],
        company_starters={},
        starter_rules={},
    )
    # Product claims use the brief. Standalone sales teams supply the offer.
    # Travel terms always need their own review.
    claim_sources = ("architect" if "product" in selected else "analyst", "travel-agent")
    for team, drafts in selected.items():
        for draft in drafts:
            if draft.claims and not any(role in members for role in claim_sources):
                draft = draft._replace(
                    deliverable="claim-free " + draft.deliverable + " template",
                    criterion="Request dated sources and owner review before adding claims.",
                )
            inputs = (*claim_sources, *draft.needs) if draft.claims else draft.needs
            task: Record = dict(
                id=f"draft-{draft.role}",
                title=line(f"Draft the {draft.deliverable} · {idea} · {draft.criterion}"),
                project=team,
                role=draft.role,
                status="open",
                deliverable=draft.deliverable,
                criterion=draft.criterion,
                needs=[f"draft-{role}" for role in inputs if role in members],
            )
            bind_task(state, task)
            state["tasks"].append(task)
            state["company_starters"][task["id"]] = digest([task, state["skills"][draft.role]])
    state["brief"].update(
        outcome="Local drafts for review include "
        + ", ".join(t["deliverable"] for t in state["tasks"])
        + ".",
        constraints="Use only approved inputs. No code changes, publication or customer contact.",
    )
    return state
