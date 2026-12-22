"""Turn one screened description into an editable, local startup proposal."""

import json
import re
from dataclasses import dataclass
from typing import Annotated

from pydantic import AfterValidator, Field

from alveo.bootstrap.recommendations import Focus
from alveo.bootstrap.start_documents import Draft
from alveo.config.models import ConfigModel
from alveo.context.brief import _plain, render
from alveo.security.secrets import validate_task_text


def _screen(text: str) -> str:
    if not text.isprintable():
        raise ValueError("Provide one printable line.")
    validate_task_text(text)
    return text.strip()


Line = Annotated[str, Field(min_length=1, max_length=600), AfterValidator(_screen)]


class Answers(ConfigModel):
    audience: Line | None = None
    outcome: Line | None = None
    constraints: Line | None = None


_TOPIC = re.compile(r"\b(?:about|про|о|об)\b")
_EXCLUDE = re.compile(
    r"\b(?:without|no|not(?!\s+only)|exclude|skip|avoid|без|не(?!\s+только)|исключить)\b"
)


def _scope(idea: str, constraints: str | None = None) -> tuple[str, str]:
    # Prefer a smaller suggestion to treating a topic or an explicit non-goal as scope.
    subject = _TOPIC.split(idea.casefold(), maxsplit=1)[0]
    included, *excluded = _EXCLUDE.split(subject, maxsplit=1)
    if constraints:
        excluded.extend(_EXCLUDE.split(constraints.casefold(), maxsplit=1)[1:])
    return included, " ".join(excluded)


def suggest_focus(idea: str) -> Focus:
    """Only choose a roster preference. Never infer tools or operations from text."""
    words, _ = _scope(idea)
    if re.search(r"\b(review|audit|ревью|аудит\w*|провер\w* код)\b", words):
        return "review"
    if re.search(r"\b(fix|debug|bugs?|bugfix|broken|исправ\w*|почин\w*|баг\w*|ошибк\w*)\b", words):
        return "bugfix"
    target = re.search(
        r"\b(?:(?P<web>website|web|site|blog|portfolio|landing|frontend|сайт\w*|блог\w*|"
        r"портфолио|лендинг\w*|фронтенд\w*)|api|backend|endpoint\w*|rest|graphql|бэкенд\w*|бекенд\w*|апи)\b",
        words,
    )
    if target:
        return "web" if target["web"] else "api"
    return "general"


@dataclass(frozen=True)
class _Outline:
    architecture: str
    first: str
    check: str
    follow_up: str
    verify: str


_EN: dict[Focus, _Outline] = {
    "web": _Outline(
        "Separate content from page templates. Reuse shared navigation and responsive styles.",
        "Build one mobile-first page with a working link to the main destination.",
        "Reach the destination by keyboard and on mobile. Check reduced motion.",
        "Test navigation, empty content and reduced motion in a browser.",
        "Each state has a reachable destination and no keyboard trap.",
    ),
    "api": _Outline(
        "Keep request validation at the boundary and domain logic independent of transport.",
        "Define one operation with valid and invalid examples. Implement its smallest useful path.",
        "A valid request yields the specified result. Invalid input changes no data.",
        "Exercise the operation and validation failures through an integration test.",
        "The test checks the response and unchanged state after a rejected request.",
    ),
    "bugfix": _Outline(
        "Trace the failing input to the affected component. Preserve unrelated interfaces.",
        "Reproduce the reported problem with a failing regression test before changing code.",
        "The regression fails for the reported reason. Existing checks stay green.",
        "Make the smallest correction and rerun the affected suite.",
        "The regression and existing tests pass together.",
    ),
    "review": _Outline(
        "Map affected components and trust boundaries. Keep review separate from implementation.",
        "Compare the proposed behavior with the supplied requirements without editing files.",
        "Each finding cites evidence and a reproducible check. Flag gaps in coverage.",
        "Prioritize confirmed findings and propose focused regression tests.",
        "Each high-priority issue has a test that would catch the reported behavior.",
    ),
    "general": _Outline(
        "Separate the interaction boundary from the core behavior. Reuse existing interfaces.",
        "Define one concrete example of the expected result and test the smallest working path.",
        "Compare the result with the example and check an invalid input.",
        "Cover the main failure path and document how to repeat the checks.",
        "A second person can reproduce the success and failure cases.",
    ),
}
_RU: dict[Focus, _Outline] = {
    "web": _Outline(
        "Отделить контент от шаблонов страниц. Использовать общую навигацию и адаптивные стили.",
        "Собрать первую страницу с переходом в основной раздел, начав с мобильного экрана.",
        "Проверить переход с клавиатуры и на телефоне, в том числе в режиме уменьшения движения.",
        "Проверить навигацию, пустое состояние и уменьшение движения в браузере.",
        "Из каждого состояния можно перейти дальше с клавиатуры.",
    ),
    "api": _Outline(
        "Проверять запросы на входе. Отделить прикладную логику от транспорта.",
        "Описать одну операцию с примерами корректного и некорректного ввода. Реализовать её.",
        "Корректный запрос даёт ожидаемый результат. Ошибочный ввод не меняет данные.",
        "Проверить операцию и ошибки валидации в интеграционном тесте.",
        "Тест проверяет ответ и неизменность данных после отказа.",
    ),
    "bugfix": _Outline(
        "Проследить путь сбоя до компонента, сохранив остальные интерфейсы.",
        "Воспроизвести проблему в падающем регрессионном тесте до изменения кода.",
        "Тест воспроизводит причину сбоя. Остальные проверки проходят.",
        "Исправить причину сбоя и повторить связанные проверки.",
        "Регрессионный тест и существующие проверки проходят вместе.",
    ),
    "review": _Outline(
        "Описать затронутые компоненты и границы доверия. Отделить ревью от реализации.",
        "Сопоставить поведение с требованиями без изменения файлов.",
        "Подтвердить каждое замечание воспроизводимой проверкой. Указать пробелы в покрытии.",
        "Расставить приоритеты замечаний и предложить регрессионные тесты.",
        "Для каждой критичной проблемы предложен тест, который её обнаружит.",
    ),
    "general": _Outline(
        "Отделить интерфейс от прикладной логики. Переиспользовать существующие компоненты.",
        "Описать один пример ожидаемого результата и проверить минимальный рабочий сценарий.",
        "Сравнить результат с примером и проверить ошибочный ввод.",
        "Проверить основной сценарий отказа и описать, как повторить тесты.",
        "Другой человек может воспроизвести успешный сценарий и отказ.",
    ),
}


@dataclass(frozen=True)
class Proposal:
    draft: Draft
    language: str
    questions: dict[str, str]
    deliverables: list[dict[str, object]]

    def handoff(self, provider: str, lifecycle: str, files: object) -> dict[str, object]:
        if not isinstance(files, list):
            raise ValueError("Expected reviewed startup documents.")
        targets = {file["path"] for file in files}
        sources = {"architecture": provider, "backlog": provider}
        if provider == "spec-kit":
            step = "review-spec-kit-feature"
        elif provider != "none":
            step = "review-provider-backlog"
        else:
            sources = {
                "architecture": "architecture.md" if "architecture.md" in targets else "existing",
                "backlog": "request.md" if "request.md" in targets else "existing",
            }
            step = "review-request" if "request.md" in targets else "review-existing-backlog"
        return {
            "language": self.language,
            "questions": self.questions,
            "lifecycle": lifecycle,
            "provider": provider,
            "sources": sources,
            "next": step,
        }


def propose(idea: str, answers: Answers, focus: Focus) -> Proposal:
    ru = bool(re.search("[А-Яа-яЁё]", idea))
    outline = (_RU if ru else _EN)[focus]
    prompts = {
        "audience": "Для кого проект?" if ru else "Who will use this?",
        "outcome": "Что должно получиться у пользователя?" if ru else "What should users achieve?",
        "constraints": "Какие ограничения важны?" if ru else "What constraints matter?",
    }
    questions = {key: value for key, value in prompts.items() if not getattr(answers, key)}
    title = "Бриф проекта" if ru else "Project brief"
    checks = [outline.check]
    architecture = outline.architecture
    first = outline.first
    follow_up = [(outline.follow_up, outline.verify)]
    included, excluded = _scope(idea, answers.constraints)

    def requested(pattern: str) -> bool:
        return (
            focus == "web"
            and bool(re.search(pattern, included))
            and not re.search(pattern, excluded)
        )

    if requested(r"\b(blog|блог\w*)\b"):
        architecture += (
            " Хранить публикации отдельно от шаблонов списка и статьи."
            if ru
            else " Keep posts separate from the index and article templates."
        )
        first = (
            "Показать список статей и открыть одну опубликованную статью из списка."
            if ru
            else "Show an article index and open a published article from it."
        )
        checks.append(
            "Открыть статью из списка и вернуться к списку."
            if ru
            else "Open an article from the list and navigate back."
        )
    if requested(r"\b(portfolio|портфолио)\b"):
        follow_up.insert(
            0,
            (
                "Связать список проектов с описанием каждого проекта.",
                "Из списка открывается нужный проект, а из карточки можно вернуться.",
            )
            if ru
            else (
                "Link the project list to each project's detail page.",
                "Each link opens the matching project with a way back to the list.",
            ),
        )
    fields = {
        "title": title,
        "goal": answers.outcome or idea,
        "audience": answers.audience or ("Уточнить" if ru else "To be confirmed"),
        "scope": [idea],
        "experience": [],
        "constraints": [answers.constraints] if answers.constraints else [],
        "acceptance": checks,
        "suggestions": [architecture],
        "open_questions": list(questions.values()),
    }
    # Reuse the authoring path's validation, size limits and Markdown escaping.
    body = render(idea, [], json.dumps(fields, ensure_ascii=False), compact=True)
    goal, _, brief = body.partition("\n\n")
    context = [_plain(idea)]
    for label, value in zip(
        (
            ("Аудитория", "Результат", "Ограничения")
            if ru
            else ("Audience", "Outcome", "Constraints")
        ),
        (answers.audience, answers.outcome, answers.constraints),
        strict=True,
    ):
        if value:
            context.append(f"{label} — {_plain(value)}")
    # A plain Markdown request has no verified disjoint file scopes. Keep it sequential.
    deliverables: list[dict[str, object]] = []
    tasks = []
    for index, (outcome, acceptance) in enumerate([(first, " ".join(checks)), *follow_up], 1):
        deliverables.append(
            {
                "id": str(index),
                "outcome": outcome,
                "acceptance": acceptance,
                "after": [str(index - 1)] if index > 1 else [],
            }
        )
        if index > 1:
            prefix = f"После шага {index - 1}" if ru else f"After step {index - 1}"
            tasks.append(f"{prefix} — {outcome} {acceptance}")
    draft = Draft(
        goal=goal.removeprefix("# "),
        brief=brief,
        architecture=architecture,
        first="\n\n".join((first, *context, " ".join(checks))),
        tasks=tasks,
    )
    return Proposal(draft, "ru" if ru else "en", questions, deliverables)
