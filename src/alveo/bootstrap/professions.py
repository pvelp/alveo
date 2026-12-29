"""Local work proposals. A profession carries instructions, never permissions."""

import hashlib
import json
import re
import shutil
from typing import Any

from alveo.security.secrets import validate_task_text

type Record = dict[str, Any]

_PATTERNS = {
    "travel": r"travel agency|tour operator|тур(?:агент|оператор|истическ|фирм)|продаж\w* туров",
    "marketplace": (
        r"marketplace (?:store|seller|listing)|sell.{0,30}marketplace|"
        r"(?:manage|run) (?:a |my )?store|"
        r"product listing|маркетплейс|карточк\w* товар|интернет-магазин"
    ),
    "video": (
        r"(?:produce|create|make|edit).{0,55}video\b|"
        r"video (?:editing|production|project)|edit (?:a |the )?video|"
        r"видеопроизвод|монтаж\w* (?:видео|ролик)|смонтир\w* (?:видео|ролик)|саунд-дизайн"
    ),
}
_TEAMS = {
    "marketplace": {"catalogue": "store-manager product-analyst copywriter designer editor"},
    "video": {
        "production": "producer video-editor designer animator reviewer",
        "audio": "sound-designer",
    },
    "travel": {
        "sales": "sales-manager travel-agent",
        "marketing": "marketer designer editor",
        "management": "coordinator",
    },
    "custom": {"operations": "coordinator specialist reviewer"},
}
_BRIEFS = {
    "marketplace": (
        "Buyers",
        "Listing, attributes and three images",
        "Product sheet, photos and brand guide",
        "Confirm capacity, SKU and marketplace rules",
    ),
    "video": (
        "Viewers",
        "Edited video, soundtrack, captions and titles",
        "Footage, music rights and brand assets",
        "Confirm duration, aspect ratio and cue timing",
    ),
    "travel": (
        "Travellers",
        "Quote and channel drafts",
        "Dated supplier offers and brand assets",
        "Confirm destination, channel, price and expiry",
    ),
    "custom": (
        "Who is this for?",
        "What should be delivered?",
        "Which sources can we use?",
        "What would make it acceptable?",
    ),
}
_METHODS = {
    "store-manager": "Choose the SKU and approve its product sheet. Coordinate copy and design.",
    "producer": "Agree the brief, lock the edit and commission sound and graphics in parallel.",
    "sales-manager": "Separate enquiries by customer. Check supplier validity before any quote.",
    "coordinator": "Assign work by department and collect independent review before acceptance.",
    "product-analyst": (
        "Compare SKU, dimensions and capacity against the "
        "approved sheet. Flag contradictions with sources."
    ),
    "designer": (
        "Use approved assets only. Check legibility at delivery "
        "size and reconcile claims with source data."
    ),
    "copywriter": (
        "Draft title and description from confirmed facts. List unsupported claims separately."
    ),
    "editor": (
        "Independently compare every published claim against the "
        "dated source. Return exact discrepancies."
    ),
    "video-editor": (
        "Lock the timeline before handoff. Export a preview and list changed timecodes."
    ),
    "sound-designer": (
        "Check track rights, align cues to the approved cut and "
        "audition voice clarity before export."
    ),
    "animator": (
        "Match titles to approved timecodes. Check safe areas and export with the cut revision."
    ),
    "travel-agent": (
        "Verify supplier, date, current availability, price and "
        "expiry. Escalate conflicts before quoting."
    ),
    "marketer": (
        "Prepare channel-specific copy from the approved offer. Exclude customer identifiers."
    ),
    "developer": (
        "Implement only the website change in its software "
        "project. Return tests and a reviewed patch."
    ),
    "qa": "Verify page price, dates and accessibility against the approved offer.",
    "reviewer": (
        "Compare the exact output version with each brief "
        "constraint. Identify defects by component."
    ),
    "specialist": (
        "Produce the requested result from approved inputs and document unresolved assumptions."
    ),
}
_TOOLS = {
    "video-editor": "ffmpeg",
    "sound-designer": "ffmpeg",
    "animator": "remotion",
    "designer": "magick",
    "sales-manager": "crm",
}


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def line(value: Any) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 600
        or not value.isprintable()
    ):
        raise ValueError("Provide a short single line.")
    validate_task_text(value)
    return value.strip()


def key(value: Any) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", line(value)):
        raise ValueError("Use lowercase identifiers.")
    return line(value)


def detect(idea: str) -> str | None:
    text = idea.casefold()
    if not re.search(r"manage sales|promot|продаж|продвиж", text) and re.search(
        r"^(build|create|develop|implement|разработ\w*|созда\w*) (?:an? )?"
        r"(?:app|api|website|сайт|сервис|приложение)",
        text,
    ):
        return None
    return next((d for d, p in _PATTERNS.items() if re.search(p, text)), None)


def practice(role: str) -> Record:
    method = _METHODS.get(
        role,
        "Confirm scope, coordinate assignments, resolve blockers and request independent review.",
    )
    tool = _TOOLS.get(role)
    return {
        "procedure": method,
        "origin": "alveo/professions",
        "version": "1.0.0",
        "sha256": digest([role, method, tool]),
        "tool": tool,
        "availability": (
            "not-required" if not tool else "unverified" if shutil.which(tool) else "missing"
        ),
        "grants": [],
    }


def proposal(uid: str, r: Record) -> Record:
    idea = line(r["idea"])
    domain = r.get("domain") or detect(idea) or "custom"
    if r.get("mode", "balanced") not in ("balanced", "guided"):
        raise ValueError("Choose balanced or guided.")
    if domain not in _TEAMS:
        raise ValueError("Choose marketplace, video, travel or custom.")
    from alveo.domain.output_rules import criteria

    rules = criteria(r["outputs"]) if "outputs" in r else {}
    teams = dict(_TEAMS[domain])
    if domain == "travel" and re.search(r"сайт|website|web service", idea, re.I):
        teams["website"] = "developer qa"
    members = {role: dept for dept, items in teams.items() for role in items.split()}
    roles = r.get("roles", list(members))
    if (
        not roles
        or not isinstance(roles, list)
        or len(roles) > 32
        or len(set(roles)) != len(roles)
        or any(key(x) not in members for x in roles)
    ):
        raise ValueError("Choose distinct preset roles. Draft other roles separately.")
    if r.get("size") is not None:
        if type(r["size"]) is not int or not 1 <= r["size"] <= len(roles):
            raise ValueError("Choose a positive size within the selected team.")
        roles = roles[: r["size"]]
    life = r.get("lifecycle") or (
        "recurring"
        if re.search("weekly|daily|ежеднев|еженед", idea, re.I)
        else "ongoing"
        if domain in ("marketplace", "travel")
        else "finite"
    )
    if life not in ("ongoing", "finite", "recurring"):
        raise ValueError("Unknown lifecycle.")
    brief = dict(
        zip(("audience", "outcome", "sources", "constraints"), _BRIEFS[domain], strict=True)
    )
    for k, v in (r.get("answers") or {}).items():
        if k not in brief:
            raise ValueError("Unknown brief field.")
        if v:
            brief[k] = line(v)
    employees = [
        {
            "role": role,
            "id": "person-" + digest([uid, role])[:16],
            "name": role,
            "department": members[role],
        }
        for role in roles
    ]
    return {
        "schema": 1,
        "outputs": rules,
        "id": uid,
        "name": line(r.get("name", idea)),
        "domain": domain,
        "lifecycle": life,
        "brief": brief,
        "mode": r.get("mode", "balanced"),
        "intent": idea,
        "guidance": "Local coordination only. Verify tools before promising delivery.",
        "organization": line(r["organization"]) if r.get("organization") else None,
        "departments": list(teams),
        "projects": [
            {"id": d, "department": d, "name": d, "parent": None, "status": "open"} for d in teams
        ],
        "roles": roles,
        "employees": employees,
        "skills": {x: practice(x) for x in roles},
        "unfilled": [x for x in members if x not in roles],
        "tasks": [
            {
                "id": "first",
                "title": brief["outcome"],
                "status": "open",
                "project": members[roles[0]],
                "role": roles[0],
            }
        ],
        "sources": {},
        "deliverables": {},
        "decisions": [],
        "revision": 1,
    }
