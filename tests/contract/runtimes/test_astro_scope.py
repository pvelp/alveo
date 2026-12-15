"""The reviewed Astro scope is one chat assignment with immutable Markdown inputs."""

import json

import pytest

from alveo.providers.runtimes import chat_worktree
from alveo.providers.runtimes import code_contract as contract
from alveo.providers.runtimes.chat_code import Scope, combine, repair_prompt, snapshot
from alveo.providers.runtimes.exchange import CodeScope

INDEX = "src/pages/index.astro"
LOADER = "src/content.config.ts"
POST = "src/content/blog/post.md"
DRAFT = "src/content/draft.md"
FILES = {INDEX: "<p>Original</p>", POST: "# Published", DRAFT: "# Hidden"}
CHANGES = {LOADER: "export const collections = {}", INDEX: "<p>Updated</p>"}
TASK = b"Show published articles and handle an empty collection."
PASSED = {"status": "passed", "tests": 2}


def answer(changes, profile="astro"):
    return json.dumps(
        {"files": [{"path": k, "content": v} for k, v in changes.items()], "test": profile}
    )


def test_astro_proposal_review_and_repair_preserve_the_exact_selected_snapshot(tmp_path):
    scope = Scope(profile="astro", editable=[INDEX], create=[LOADER], context=[POST, DRAFT])
    for path, content in {**FILES, "src/content/other.md": "private-unselected"}.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(content)
    assert snapshot(tmp_path, scope) == FILES
    assert scope.targets == (INDEX, LOADER)
    changes = contract.parse_change(answer(CHANGES), FILES, scope.targets, "astro")
    assert changes == CHANGES and combine([(scope, FILES, changes)]) == (FILES, CHANGES)
    review = contract.parse_review(
        '{"verdict":"approve","findings":[]}', FILES | changes, profile="astro"
    )
    assert review["verdict"] == "approve"
    for prompt in (
        contract.change_prompt(TASK, FILES, scope.targets, "astro"),
        contract.review_prompt(TASK, FILES, changes, PASSED, profile="astro"),
        repair_prompt(TASK, FILES, scope, changes, {"status": "failed", "tests": 0}, None),
    ):
        instruction, payload = prompt.split(b"\n", 1)
        assert b"Astro" in instruction and b"read-only" in instruction
        data = json.loads(payload)
        assert data["test"] == "astro" and data["files"] == FILES
        assert "private-unselected" not in str(data) and str(tmp_path) not in str(data)
        if "editable" in data:
            assert data["editable"] == [INDEX, LOADER]
    patch = contract.make_patch(FILES, changes, profile="astro")
    assert LOADER.encode() in patch and INDEX.encode() in patch and b".md" not in patch
    assert not (tmp_path / LOADER).exists()


def test_astro_profile_never_grants_portable_execution_or_changes_web_routing():
    scope = Scope(profile="astro", create=[LOADER, INDEX], context=[POST, DRAFT])
    with pytest.raises(ValueError):
        CodeScope.model_validate_json(scope.model_dump_json())
    with pytest.raises(ValueError):
        Scope.model_validate({**scope.model_dump(), "profile": "web"})
    with pytest.raises(ValueError):
        Scope.model_validate({**scope.model_dump(), "checks": {"route": "/"}})
    with pytest.raises(ValueError):
        contract.parse_change(answer(CHANGES, "web"), FILES, scope.targets, "astro")


def test_astro_examples_only_suggest_edits_to_permitted_paths():
    scope = Scope(profile="astro", create=[LOADER], context=list(FILES))
    for prompt in (
        contract.change_prompt(TASK, FILES, scope.targets, "astro"),
        repair_prompt(
            TASK, FILES, scope, {LOADER: CHANGES[LOADER]}, {"status": "failed", "tests": 0}, None
        ),
    ):
        instruction = prompt.split(b"\n", 1)[0]
        assert INDEX.encode() not in instruction
        assert LOADER.encode() in instruction


def test_astro_review_cannot_approve_an_empty_snapshot():
    with pytest.raises(ValueError):
        contract.parse_review('{"verdict":"approve","findings":[]}', {}, profile="astro")


def test_astro_worktree_can_start_with_only_immutable_fixtures(tmp_path):
    store = tmp_path.resolve() / "store"
    store.mkdir(mode=0o700)
    scope = Scope(profile="astro", create=[LOADER, INDEX], context=[POST, DRAFT])
    fixtures = {POST: FILES[POST], DRAFT: FILES[DRAFT]}
    files, changes = combine([(scope, fixtures, CHANGES)])
    tree = chat_worktree.materialize(store, "b" * 64, files, changes, profile="astro")
    chat_worktree.verify(tree, fixtures | CHANGES, profile="astro")
    base = tree.parent / "base"
    assert not (base / INDEX).exists() and not (base / LOADER).exists()
    assert all((base / name).read_text() == content for name, content in fixtures.items())


@pytest.mark.parametrize(
    "path",
    [
        "index.astro",
        "src/pages/content.config.ts",
        "src/astro.config.mjs",
        "src/content/config.ts",
        "src/content.config.js",
        "src/content/blog/.hidden.md",
        "src/content/blog/api_key.md",
        "src/content/blog/private.mdx",
        "src/content-other/post.md",
        "src/content/../outside.md",
        "src/node_modules/other.ts",
        "src/content/Node_Modules/other.md",
        "src/lib/NODE_MODULES/index.js",
        "src/script.cjs",
        "src/package.json",
        "src/pages/post.md",
        "src/pages/../index.astro",
        "src/content/blog/POST.md",
    ],
)
def test_only_selected_astro_sources_and_the_one_loader_are_eligible(path):
    with pytest.raises(ValueError):
        Scope(profile="astro", create=[INDEX, LOADER], context=[POST, DRAFT, path])


@pytest.mark.parametrize("missing", [INDEX, LOADER, POST])
def test_missing_collection_inputs_block_assignment_and_patch(missing):
    files = {**FILES, **CHANGES}
    del files[missing]
    with pytest.raises(ValueError):
        Scope(profile="astro", create=["src/list.ts"], context=list(files))
    with pytest.raises(ValueError):
        contract.make_patch(files, {"src/list.ts": "export {}"}, profile="astro")


def test_markdown_is_never_an_editable_path_even_with_two_other_fixtures():
    path = "src/content/third.md"
    for field in ("editable", "create"):
        with pytest.raises(ValueError):
            Scope.model_validate(
                {"profile": "astro", field: [path], "context": [INDEX, LOADER, POST, DRAFT]}
            )
    with pytest.raises(ValueError):
        contract.parse_change(answer({POST: "changed"}), FILES | CHANGES, (POST,), "astro")
    with pytest.raises(ValueError):
        contract.make_patch(FILES | CHANGES, {path: "extra"}, profile="astro")


def test_all_new_files_are_required_but_unchanged_editable_paths_can_be_omitted():
    scope = Scope(profile="astro", editable=[INDEX], create=[LOADER], context=[POST, DRAFT])
    loader = {LOADER: CHANGES[LOADER]}
    assert contract.parse_change(answer(loader), FILES, scope.targets, "astro") == loader
    assert combine([(scope, FILES, loader)]) == (FILES, loader)
    omitted = {INDEX: CHANGES[INDEX]}
    with pytest.raises(ValueError):
        contract.parse_change(answer(omitted), FILES, scope.targets, "astro")
    with pytest.raises(ValueError):
        combine([(scope, FILES, omitted)])
    extras = Scope(profile="astro", create=[LOADER, "src/list.ts"], context=list(FILES))
    with pytest.raises(ValueError):
        contract.parse_change(answer(loader), FILES, extras.targets, "astro")
    with pytest.raises(ValueError):
        combine([(extras, FILES, loader)])


def test_even_disjoint_astro_changes_need_individual_checked_groups():
    files = FILES | CHANGES
    items = []
    for path in ("src/list.ts", "src/styles.css"):
        scope = Scope(profile="astro", create=[path], context=list(files))
        items.append((scope, files, {path: "/* update */"}))
    with pytest.raises(ValueError):
        combine(items)
