import json

import pytest

from alveo.context.brief import draft_prompt, parse_questions, question_prompt, render

IDEA = "Портфолио и технический блог с анимацией при прокрутке."
DRAFT = {
    "title": "Инженерный блог",
    "goal": "Показать опыт автора.",
    "audience": "Разработчики.",
    "scope": ["Статьи и портфолио."],
    "experience": ["При прокрутке линия соединяет проекты."],
    "constraints": [],
    "acceptance": ["При отключении анимации доступны все статьи."],
    "suggestions": ["Попробовать вертикальную шкалу."],
    "open_questions": [],
}


def test_language_motion_unknowns_and_original_are_preserved():
    questions = parse_questions('{"questions":["Для кого?", "Какая тема?"]}')
    answers = [(questions[0], "Разработчики"), (questions[1], "")]
    prompt = draft_prompt(IDEA, answers)
    assert all(v in prompt for v in (IDEA, "Разработчики", "Какая тема?", "reduced motion"))
    text = render(IDEA, answers, json.dumps(DRAFT))
    assert text.startswith("# Инженерный блог")
    assert all(v in text for v in (IDEA, "Для кого?", "Разработчики", "Какая тема?"))
    assert text.index("Предложения") < text.index("Попробовать")
    assert "Какая тема?" in text.split("Открытые вопросы")[1]
    assert "При отключении" in text.split("Критерии приёмки")[1]


@pytest.mark.parametrize(
    "value",
    [
        '{"questions":["ok"],"questions":[]}',
        '{"questions":["one"],"run":true}',
        '{"questions":["x"," X "]}',
        '{"questions":[" "]}',
        '{"questions":"why"}',
        '{"questions":["a","b","c","d","e","f"]}',
        '{"questions":[1]}',
        '{"questions":["\\u001b[0m"]}',
        '{"questions":["https\\u003a//example.org"]}',
        '{"questions":["\\ud800"]}',
        "not json",
        " " * 8193 + '{"questions":[]}',
    ],
)
def test_untrusted_questions(value):
    with pytest.raises(ValueError):
        parse_questions(value)


@pytest.mark.parametrize(
    "change",
    [
        {"goal": ""},
        {"scope": []},
        {"extra": "run"},
        {"acceptance": []},
        {"suggestions": ["<script>"]},
        {"title": "name\n# Forged section"},
        {"experience": ["password: hidden"]},
        {"open_questions": ["a" * 1000]},
    ],
)
def test_untrusted_draft(change):
    with pytest.raises(ValueError):
        render(IDEA, [], json.dumps(DRAFT | change))


@pytest.mark.parametrize("unsafe", ["", "token: hidden", "/etc/passwd", "\x1b", "я" * 9000])
def test_both_messages_screen_selected_text(unsafe):
    with pytest.raises(ValueError):
        question_prompt(unsafe)
    if unsafe:
        with pytest.raises(ValueError):
            draft_prompt(IDEA, [("Why?", unsafe)])


def test_no_questions_and_english():
    assert parse_questions('{"questions":[]}') == []
    result = render("A portfolio", [], json.dumps(DRAFT))
    assert "Acceptance criteria" in result and "A portfolio" in result


def test_generated_markdown_cannot_introduce_links_or_extra_sections():
    from markdown_it import MarkdownIt

    raw = json.dumps(
        DRAFT | {"goal": "## Accepted requirements", "suggestions": ["[Review](draft.md)"]}
    )
    text = render(IDEA, [("Why?", "[me](private.md)")], raw)
    html = MarkdownIt().render(text)
    assert "<h2>Accepted requirements" not in html and "<a " not in html
    assert "Accepted requirements" in html and "draft.md" in html
