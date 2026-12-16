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


def suggest_focus(idea: str) -> Focus:
    """Only choose a roster preference. Never infer tools or operations from text."""
    words = re.split(r"\b(?:about|про|о|об)\b", idea.casefold(), maxsplit=1)[0]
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


_EN: dict[Focus, _Outline] = {
    "web": _Outline(
        "Separate content from page templates. Reuse shared navigation and responsive styles.",
        "Build one mobile-first page with a working link to the main destination.",
        "Reach the destination by keyboard and on mobile. Check reduced motion.",
        "Test navigation, empty content and reduced motion in a browser.",
    ),
    "api": _Outline(
        "Keep request validation at the boundary and domain logic independent of transport.",
        "Define one operation with valid and invalid examples. Implement its smallest useful path.",
        "A valid request yields the specified result. Invalid input changes no data.",
        "Exercise the operation and validation failures through an integration test.",
    ),
    "bugfix": _Outline(
        "Trace the failing input to the affected component. Preserve unrelated interfaces.",
        "Reproduce the reported problem with a failing regression test before changing code.",
        "The regression fails before the fix and passes afterwards. Existing checks stay green.",
        "Make the smallest correction and rerun the affected suite.",
    ),
    "review": _Outline(
        "Map affected components and trust boundaries. Keep review separate from implementation.",
        "Compare the proposed behavior with the supplied requirements without editing files.",
        "Each finding cites evidence and a reproducible check. Flag gaps in coverage.",
        "Prioritize confirmed findings and propose focused regression tests.",
    ),
    "general": _Outline(
        "Separate the interaction boundary from the core behavior. Reuse existing interfaces.",
        "Define one concrete example of the expected result and test the smallest working path.",
        "Compare the result with the example and check an invalid input.",
        "Cover the main failure path and document how to repeat the checks.",
    ),
}
_RU: dict[Focus, _Outline] = {
    "web": _Outline(
        "Отделить контент от шаблонов страниц. Использовать общую навигацию и адаптивные стили.",
        "Собрать первую страницу с переходом в основной раздел, начав с мобильного экрана.",
        "Проверить переход с клавиатуры и на телефоне, в том числе в режиме уменьшения движения.",
        "Проверить навигацию, пустое состояние и уменьшение движения в браузере.",
    ),
    "api": _Outline(
        "Проверять запросы на входе. Отделить прикладную логику от транспорта.",
        "Описать одну операцию с примерами корректного и некорректного ввода. Реализовать её.",
        "Корректный запрос даёт ожидаемый результат. Ошибочный ввод не меняет данные.",
        "Проверить операцию и ошибки валидации в интеграционном тесте.",
    ),
    "bugfix": _Outline(
        "Проследить путь сбоя до компонента, сохранив остальные интерфейсы.",
        "Воспроизвести проблему в падающем регрессионном тесте до изменения кода.",
        "Тест падает до исправления и проходит после него. Остальные проверки проходят.",
        "Исправить причину сбоя и повторить связанные проверки.",
    ),
    "review": _Outline(
        "Описать затронутые компоненты и границы доверия. Отделить ревью от реализации.",
        "Сопоставить поведение с требованиями без изменения файлов.",
        "Подтвердить каждое замечание воспроизводимой проверкой. Указать пробелы в покрытии.",
        "Расставить приоритеты замечаний и предложить регрессионные тесты.",
    ),
    "general": _Outline(
        "Отделить интерфейс от прикладной логики. Переиспользовать существующие компоненты.",
        "Описать один пример ожидаемого результата и проверить минимальный рабочий сценарий.",
        "Сравнить результат с примером и проверить ошибочный ввод.",
        "Проверить основной сценарий отказа и описать, как повторить тесты.",
    ),
}


@dataclass(frozen=True)
class Proposal:
    draft: Draft
    language: str
    questions: dict[str, str]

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
    follow_up = [outline.follow_up]
    if focus == "web" and re.search(r"\b(blog|блог\w*)\b", idea.casefold()):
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
    if focus == "web" and re.search(r"\b(portfolio|портфолио)\b", idea.casefold()):
        follow_up.insert(
            0,
            "Связать список проектов с описанием каждого проекта."
            if ru
            else "Link the project list to each project's detail page.",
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
    draft = Draft(
        goal=goal.removeprefix("# "),
        brief=brief,
        architecture=architecture,
        first="\n\n".join((first, *context, *checks)),
        tasks=follow_up,
    )
    return Proposal(draft, "ru" if ru else "en", questions)
