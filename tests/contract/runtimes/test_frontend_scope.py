"""Framework profiles require immutable, bounded browser checks."""

import json
from pathlib import Path

import pytest

from alveo.providers.runtimes import chat_worktree, scenarios
from alveo.providers.runtimes import code_contract as contract
from alveo.providers.runtimes.chat_code import Scope, combine, repair_prompt, snapshot
from alveo.providers.runtimes.exchange import CodeScope

CASE = "tests/home.pw.json"
CHECK = '[{"goto":"/"},{"visible":"h1"}]'
OBJECTIVE = b"Show a heading."
REPORT: dict[str, object] = {"status": "passed", "tests": 4}


@pytest.mark.parametrize("profile", ["react", "next"])
def test_framework_scope_requires_immutable_context_and_explicit_grant(profile: str) -> None:
    paths = ["ui.jsx", "ui.tsx", "ui.ts", "ui.js", "ui.cjs", "ui.mjs", "ui.module.css"]
    scope = Scope.model_validate({"profile": profile, "create": paths, "context": [CASE]})
    assert scope.targets == tuple(paths)
    with pytest.raises(ValueError):
        CodeScope.model_validate(scope.model_dump())
    with pytest.raises(ValueError):
        Scope.model_validate({"profile": profile, "create": paths})
    for field in ("editable", "create"):
        with pytest.raises(ValueError):
            Scope.model_validate({"profile": profile, field: [CASE], "context": ["other.pw.json"]})
    for old in ("unittest", "web"):
        for path in ("ui.tsx", "ui.jsx", CASE):
            with pytest.raises(ValueError):
                contract.code_path(path, profile=old)


@pytest.mark.parametrize(
    "path",
    [
        "index.html",
        "file.py",
        "x.mts",
        "package.json",
        "tsconfig.json",
        "test.json",
        "pw.json",
        "test.PW.json",
        "Node_Modules/lib.ts",
        "out/page.js",
        "public/code.js",
        "src/next.config.mjs",
        "BABEL.CONFIG.js",
        "postcss.config.cjs",
        "playwright.config.ts",
        "next-env.d.ts",
        "src/proxy.js",
        "middleware.ts",
        "instrumentation.ts",
        "instrumentation-client.ts",
        "app/manifest.js",
        "tests/.pw.json",
        "env.pw.json",
        "bad..pw.json",
        "app/token.module.css",
        "../main.tsx",
    ],
)
def test_framework_excludes_configs_ambiguous_names_and_secrets(path: str) -> None:
    with pytest.raises(ValueError):
        Scope(profile="next", create=["app/page.tsx"], context=[CASE, path])


@pytest.mark.parametrize(("profile", "path"), [("react", "src/main.jsx"), ("next", "app/page.tsx")])
def test_cases_are_preserved_across_revisions_review_and_git(
    tmp_path: Path, profile: str, path: str
) -> None:
    scope = Scope.model_validate({"profile": profile, "create": [path], "context": [CASE]})
    (tmp_path / "tests").mkdir()
    (tmp_path / CASE).write_text(CHECK)
    files = snapshot(tmp_path, scope)
    assert files == {CASE: CHECK}
    item = {"path": path, "content": "export default () => <h1>Title</h1>;"}
    answer = json.dumps({"files": [item], "test": profile})
    changes = contract.parse_change(answer, files, scope.targets, profile)
    assert changes == {path: item["content"]}
    with pytest.raises(ValueError):
        contract.parse_change(
            answer, files, scope.targets, "next" if profile == "react" else "react"
        )
    review = contract.parse_review(
        json.dumps(
            {
                "verdict": "request_changes",
                "findings": [{"path": path, "line": 1, "message": "Improve the title."}],
            }
        ),
        files | changes,
        profile=profile,
    )
    for prompt in (
        contract.change_prompt(OBJECTIVE, files, scope.targets, profile),
        contract.review_prompt(OBJECTIVE, files, changes, REPORT, profile=profile),
        repair_prompt(OBJECTIVE, files, scope, changes, REPORT, review),
        repair_prompt(OBJECTIVE, files, scope, changes, {"status": "failed", "tests": 0}, None),
    ):
        data = json.loads(prompt.split(b"\n", 1)[1])
        assert data["files"] == files and data["test"] == profile
        if "editable" in data:
            assert data["editable"] == [path]
    with pytest.raises(ValueError):
        contract.parse_change(
            json.dumps({"files": [{"path": CASE, "content": "[]"}], "test": profile}),
            files,
            scope.targets,
            profile,
        )
    with pytest.raises(ValueError):
        contract.make_patch(files, {CASE: "[]"}, profile=profile)
    store = tmp_path.resolve() / "store"
    store.mkdir(mode=0o700)
    with pytest.raises(ValueError):
        chat_worktree.materialize(store, "a" * 64, files, {CASE: "[]"}, profile=profile)
    assert not list(store.iterdir())
    tree = chat_worktree.materialize(store, "a" * 64, files, changes, profile=profile)
    assert (tree / CASE).read_text() == CHECK
    (tree / CASE).write_text("[]")
    with pytest.raises(ValueError):
        chat_worktree.verify(tree, files | changes, profile=profile)
    assert (tmp_path / CASE).read_text() == CHECK and not (tmp_path / path).exists()


def test_combination_merges_only_compatible_cases_and_profiles() -> None:
    main = Scope(profile="react", create=["main.tsx"], context=[CASE])
    css = Scope(profile="react", create=["ui.css"], context=[CASE, "more.pw.json"])
    first = (main, {CASE: CHECK}, {"main.tsx": "export {};"})
    cases = {CASE: CHECK, "more.pw.json": CHECK}
    assert combine([first, (css, cases, {"ui.css": "body {}"})]) == (
        cases,
        {"main.tsx": "export {};", "ui.css": "body {}"},
    )
    with pytest.raises(ValueError):
        combine([first, (css, cases | {CASE: CHECK + " "}, {"ui.css": "body {}"})])
    with pytest.raises(ValueError):
        combine(
            [
                first,
                (
                    Scope(profile="next", create=["ui.css"], context=[CASE]),
                    {CASE: CHECK},
                    {"ui.css": "body {}"},
                ),
            ]
        )


@pytest.mark.parametrize(
    "case",
    [
        "",
        "{}",
        "[]",
        "true",
        "[[]]",
        "[" * 1100,
        '[{"visible":"h1"}]',
        '[{"goto":"/"}]',
        '[{"goto":"/"},{"click":"a"}]',
        '[{"goto":"/"},{"visible":"h1","visible":"h2"}]',
        '[{"goto":"/"},{"text":"h1","value":"  "}]',
        '[{"goto":"/"},{"text":"h1","value":33}]',
        '[{"goto":"/"},{"text":"h1","value":"\\ud800"}]',
        '[{"goto":"/"},{"text":"h1","value":"\\u0070assword=private-material"}]',
        '[{"goto":"/"},{"text":"h1"}]',
        '[{"goto":"/"},{"visible":"h1","value":"x"}]',
        '[{"goto":"/"},{"visible":"h1","click":"button"}]',
        '[{"goto":"/"},{"url":"/"},{"evaluate":"script"}]',
        '[{"goto":"/"},{"url":"/"},{"press":"input","value":"Control+V"}]',
        '[{"goto":"/"},{"url":"/"},{"fill":"input"}]',
        json.dumps([{"goto": "/"}] + [{"visible": "h1"}] * 20),
        json.dumps([{"goto": "/"}, {"text": "h1", "value": "x" * 513}]),
    ],
)
def test_invalid_case_blocks_snapshot_and_prompt_without_disclosure(
    tmp_path: Path, case: str
) -> None:
    scope = Scope(profile="react", create=["main.tsx"], context=[CASE])
    (tmp_path / "tests").mkdir()
    (tmp_path / CASE).write_text(case)
    with pytest.raises(ValueError) as error:
        snapshot(tmp_path, scope)
    assert "private-material" not in str(error.value)
    with pytest.raises(ValueError):
        contract.change_prompt(OBJECTIVE, {CASE: case}, scope.targets, "react")


@pytest.mark.parametrize(
    "target",
    [
        "",
        "http://host/",
        "//host",
        "/\\host",
        "../",
        "/../file",
        "/./",
        "/%2Fhost",
        "/\thost",
        "javascript:alert(1)",
        "/" + "a" * 256,
    ],
)
def test_only_site_paths_are_valid_for_navigation_and_url_assertions(target: str) -> None:
    for action in ("goto", "url"):
        case = json.dumps([{"goto": "/"}, {action: target}, {"visible": "a"}])
        with pytest.raises(ValueError):
            contract.change_prompt(OBJECTIVE, {CASE: case}, ("main.tsx",), "react")


@pytest.mark.parametrize(
    "selector",
    [
        "",
        "   ",
        "a" * 201,
        "css=h1",
        "text=Hello",
        "xpath=//a",
        "a >> button",
        ":has-text('x')",
        ".bad[",
        "div, button",
        "h1\\n",
        "a + :nth-match(*)",
        "button:visible",
    ],
)
def test_only_bounded_css_selectors_are_permitted(selector: str) -> None:
    case = json.dumps([{"goto": "/"}, {"visible": selector}])
    with pytest.raises(ValueError):
        contract.change_prompt(OBJECTIVE, {CASE: case}, ("main.tsx",), "react")


def test_combined_scenario_count_is_bounded_even_across_valid_assignments() -> None:
    cases = {f"{i}.pw.json": CHECK for i in range(5)}
    with pytest.raises(ValueError):
        Scope(profile="react", create=["main.tsx"], context=list(cases))
    main = Scope(profile="react", create=["main.tsx"], context=[*cases][:4])
    css = Scope(profile="react", create=["ui.css"], context=["4.pw.json"])
    with pytest.raises(ValueError):
        combine(
            [
                (main, {name: CHECK for name in main.context}, {"main.tsx": "export {};"}),
                (css, {"4.pw.json": CHECK}, {"ui.css": "body {}"}),
            ]
        )


def test_scenario_parser_preserves_paths_steps_and_literal_values_at_limits() -> None:
    steps = [
        {"goto": "/items/?sort=price#filters"},
        {"visible": "main > form.search input[type=search]"},
        {"fill": "input[name='query']", "value": "R&D"},
        {"press": "input", "value": "Enter"},
        {"scroll": "#results"},
        {"click": 'button[data-testid="buy"]'},
        {"url": "/checkout/"},
        {"text": "main .cart[role]", "value": "Итого"},
    ] + [{"visible": "h1"}] * 12
    files = {f"{i}.pw.json": json.dumps(steps) for i in range(4)}
    assert scenarios.parse(files | {"app/page.tsx": "export {};"}) == {
        f"{i}.pw.json": steps for i in range(4)
    }
    with pytest.raises(ValueError):
        scenarios.parse({"main.tsx": ""})
    with pytest.raises(ValueError):
        scenarios.parse(files | {"5.pw.json": CHECK})
    with pytest.raises(ValueError):
        scenarios.parse(files | {"1.pw.json": '[{"goto":"/"},{"click":"a"}]'})


def test_mutating_a_granted_scope_cannot_move_a_case_to_editable(tmp_path: Path) -> None:
    scope = Scope(profile="next", create=["pages/index.js"], context=[CASE, "other.pw.json"])
    (tmp_path / "tests").mkdir()
    (tmp_path / CASE).write_text(CHECK)
    (tmp_path / "other.pw.json").write_text(CHECK)
    scope.editable.append(scope.context.pop())
    with pytest.raises(ValueError):
        snapshot(tmp_path, scope)
