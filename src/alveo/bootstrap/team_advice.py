"""Local team recommendations from a screened brief and one workspace snapshot."""

import re

from alveo.bootstrap.professions import _TEAMS, Record, digest, line
from alveo.bootstrap.role_library import _ALIASES, playbook, teams

# Specific contexts disambiguate shared words such as "review" and "design".
_CONTEXT = {
    "security": r"security|appsec|soc|access control\w*|безопасност\w*|защит\w*|доступ\w*",
    "marketplace": r"marketplace|store|listings?|sku|seo|маркетплейс\w*|магазин\w*|карточк\w*",
    "video": r"video|film|(?:sound|motion) designer|видео\w*|ролик\w*|фильм\w*",
    "marketing": r"marketing|campaigns?|ads?|маркетинг\w*|реклам\w*|кампани\w*",
    "software": r"software|app|api|website|code|сайт\w*|приложени\w*|сервис\w*|код\w*",
    "travel": r"travel|trips?|flights?|tour\w*|тур\w*|поездк\w*|путешеств\w*|рейс\w*",
    "business": r"business|бизнес\w*",
}

_BUILD_APP = r"(?:build|create|develop|разработ\w*|созда\w*) (?:an? )?(?:app|приложени\w*)"
_NEEDS = {
    "architect": r"architect\w*|архитект\w*",
    "backend": _BUILD_APP + r"|api|endpoints?|server|database|б[эе]кенд\w*|сервер\w*|баз\w* данных",
    "frontend": _BUILD_APP + r"|ui|interface|web page|website|landing(?: page)?|лендинг\w*"
    r"|сайт\w*|интерфейс\w*|фронтенд\w*",
    "qa": r"tests?|testing|regression|тест\w*|провер\w*",
    "devops": r"deploy\w*|release|rollout|релиз\w*|депло\w*|разв[её]ртыв\w*",
    "quality-reviewer": r"review|ревью|качеств\w*",
    "store-manager": r"stock|inventory|pricing|остатк\w*|склад\w*|цен\w*",
    "product-analyst": r"sku|attributes?|specifications?|характеристик\w*|атрибут\w*|артикул\w*",
    "designer": r"design|images?|photos?|visuals?|дизайн\w*|фото\w*|изображени\w*|инфографик\w*",
    "seo": r"keywords?|сео|ключев\w* слов\w*",
    "travel-agent": r"itinerar\w*|quotes?|offers?|маршрут\w*|подбор\w*|предложени\w*",
    "marketer": r"promot\w*|marketing|ads?|campaigns?|кампани\w*|продвиж\w*|маркетинг\w*|реклам\w*",
    "travel-analyst": r"fares?|тариф\w*",
    "sales-manager": r"sales|enquir\w*|продаж\w*|заявк\w*",
    "video-editor": (
        r"edit\w*|cut|монтаж\w*|смонтир\w*|"
        r"(?:make|create|produce|созда\w*|сдела\w*) (?:a )?(?:video|видео\w*|ролик\w*)"
    ),
    "director": r"storyboard\w*|direct\w*|сценари\w*|режисс\w*|раскадровк\w*",
    "sound-designer": r"sound\w*|audio|music|voiceover|звук\w*|аудио\w*|музык\w*|озвуч\w*",
    "motion-designer": r"animat\w*|motion|titles?|анимац\w*|титр\w*|моушн\w*",
    "strategist": r"strateg\w*|audience|стратег\w*|аудитори\w*",
    "copywriter": r"copy|headlines?|posts?|текст\w*|копирайт\w*|заголов\w*|пост\w*",
    "marketing-analyst": r"conversions?|metrics?|analytics|конверси\w*|метрик\w*|аналитик\w*",
    "security-architect": r"threat\w*|architect\w*|угроз\w*|архитект\w*",
    "appsec": r"code|permissions?|access|код\w*|доступ\w*|прав\w*",
    "soc": r"logs?|incidents?|alerts?|лог\w*|инцидент\w*|событи\w*",
    "operations": r"process\w*|workflow\w*|operations|процесс\w*|операци\w*",
    "analyst": r"costs?|budget\w*|analysis|расход\w*|бюджет\w*|затрат\w*|анализ\w*",
    "researcher": r"research|sources?|исследован\w*|источник\w*",
}


def _matches(pattern: str, text: str) -> bool:
    return bool(re.search(rf"\b(?:{pattern})\b", text))


def _needs(state: Record, brief: str) -> tuple[str, list[str]]:
    text = line(brief).casefold().replace("-", " ")
    library = teams()
    hits = {
        role for role, cue in _NEEDS.items() if _matches(role.replace("-", " ") + "|" + cue, text)
    }
    domain = next((d for d, cue in _CONTEXT.items() if _matches(cue, text)), None)
    home = state["domain"]
    # A launch can combine an existing department with a second discipline.
    # Prefer the workspace sector when multiple of its own roles are requested.
    if home in library and len(hits.intersection(library[home])) >= 2:
        domain = home
    if domain is None:
        domain = max(library, key=lambda d: (len(hits.intersection(library[d])), d == home))
        if not hits and home not in library:
            domain = "business"
    # A comparison alone does not distinguish travel from business analysis.
    if _matches(r"compare|сравн\w*", text):
        hits.add("travel-analyst" if domain == "travel" else "analyst")
    members = library[domain]
    # The universal catalogue already has a copywriter alongside its starter roles.
    if domain == "marketplace":
        members.append("copywriter")
    selected = [role for role in members if role in hits]
    if domain == home and selected:
        # Keep distinct requested deliverables even across catalogue boundaries.
        extras = {"frontend", "video-editor", "sound-designer", "motion-designer", "designer"}
        selected.extend(sorted((hits & extras) - set(selected)))
    return domain, selected or members[:1]


def _canonical(role: str) -> str:
    return _ALIASES.get(role, role)


def _department(state: Record, role: str) -> str | None:
    """Keep the original department for unfilled professions, including aliases."""
    preset = _TEAMS.get(state["domain"], {})
    preferred = next(
        (d for d, group in preset.items() if role in map(_canonical, group.split())),
        None,
    )
    if not preferred and role == "frontend" and "marketing" in state["departments"]:
        preferred = "marketing"
    for dept in state["departments"]:
        if preferred and preferred != dept:
            continue
        roots = [p for p in state["projects"] if p["id"] == dept]
        if len(roots) == 1 and roots[0]["department"] == dept and roots[0]["status"] == "open":
            return str(dept)
    return None


def _recommend(state: Record, role: str, person: Record | None) -> Record:
    book = playbook(role)
    match = "Missing"
    addable = False
    status = []
    skill = {}
    bound = False
    if person:
        actual = person["role"]
        match = person["name"]
        if actual != role and match != actual:
            match += f" ({actual})"
        skill = state["skills"].get(actual, {})
        chat = state.get("chat_bindings", {}).get(actual, {})
        bound = chat.get("employee") == person["id"] and bool(chat.get("thread"))
    elif "roles" not in state or "unfilled" not in state or state["domain"] not in _TEAMS:
        status.append("registered team is read-only")
    elif any(
        _canonical(r) == role
        for r in (*state["roles"], *state["skills"], *state.get("chat_bindings", {}))
    ):
        status.append("check existing assignment")
    elif dept := _department(state, role):
        addable = True
        status.append(f"can add to {dept}")
    else:
        status.append("department unavailable")

    assigned = skill.get("procedure") or skill.get("duties")
    status.append("procedure assigned" if assigned else "procedure missing")
    status.append("chat bound" if bound else "chat unbound")
    tool = skill.get("tool")
    if tool in book["tools"] and skill.get("availability") == "missing":
        status.append(f"{tool} missing")
    else:
        status.append("tools unverified")
    return dict(
        role=role,
        reason=book["procedure"],
        match=match,
        readiness=" · ".join(status),
        tools=book["tools"],
        addable=addable,
    )


def advice(state: Record, brief: str) -> Record:
    """Describe the fit using local assignments only. Never probe tools or open a chat."""
    domain, roles = _needs(state, brief)
    people = state["employees"]
    assigned = {_canonical(p["role"]): p for p in people}
    if len(assigned) != len(people) or len({p["id"] for p in people}) != len(people):
        raise ValueError("Check ambiguous employee assignments.")
    return {
        "domain": domain,
        "roles": [_recommend(state, role, assigned.get(role)) for role in roles],
    }


def staff(state: Record, brief: str) -> Record:
    """Stage local playbooks on the transaction snapshot. The caller confirms the digest."""
    additions = [r["role"] for r in advice(state, brief)["roles"] if r["addable"]]
    if not additions:
        raise ValueError("No supported roles to add.")
    summary = []
    for role in additions:
        dept = _department(state, role)
        actual = next((r for r in state["unfilled"] if _canonical(r) == role), role)
        person = "person-" + digest([state["id"], actual])[:16]
        if not dept or any(p["id"] == person for p in state["employees"]):
            raise ValueError("Check existing assignments and departments.")
        book = playbook(actual)
        state["roles"].append(actual)
        if actual in state["unfilled"]:
            state["unfilled"].remove(actual)
        state["employees"].append(dict(id=person, role=actual, name=actual, department=dept))
        state["skills"][actual] = dict(
            procedure=book["procedure"],
            criteria=" ".join(book["criteria"]),
            origin="alveo/role-library",
            version="1.0.0",
            sha256=digest(book),
            grants=[],
        )
        label = role if actual == role else f"{actual} ({role})"
        summary.append(f"Add {label} to {dept}\n{book['procedure']}")
    summary.append("Local guidance only. No chat connection or tool permissions.")
    return dict(title="\n\n".join(summary), recipient="Local team")
