"""One accepted text component selected for a draft. No user paths or live agents."""

import pytest
from test_office_activity import register
from test_office_operations import commit, preview, read, save, start
from test_operations_bounds import bind

from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = start(tmp_path)
    register(root)
    page = LiveOffice(root)
    person = next(e for e in read(page)["employees"] if e["role"] == "travel-agent")
    bind(root, person["id"], person["role"], 2)
    tid = commit(page, "create", role="travel-agent", project="sales", title="Compare offer")
    fields = dict(task=tid, delivery="offer", version="1", component="quote")
    yield root, page, fields
    page.close()


def accept(root):
    save(root, action="review", id="offer", version=1, reviewer="editor", decision="accept")


def test_component_preview_and_stale_claim(setup):
    root, page, fields = setup
    assert "error" in preview(page, "component", **fields)
    accept(root)
    tid = fields["task"]
    listing = page(dict(op="components", task=tid))
    assert {r["component"] for r in listing["items"]} == {"quote", "post", "page"}
    assert "Private terms" not in str(listing) and ".md" not in str(listing)
    plan = preview(page, "component", **fields)
    assert "Private terms 350" in plan["title"] and "quote" in plan["title"]
    assert page(dict(op="confirm", digest=plan["digest"]))["ok"]
    assert "Private terms" not in str(read(page))
    commit(page, "start", task=tid)
    send = preview(page, "send", task=tid, provider="chat")
    assert send["title"] == plan["title"]
    assert page(dict(op="confirm", digest=send["digest"]))["ok"]
    assert "Private terms" not in str(
        page(dict(op="activity", revision=read(page)["revision"], project="sales", employee=""))
    )
    queue = dict(action="office-queue")
    assert workspace(root, queue)["result"]["queued"]
    (root / "quote.md").write_text("New terms 350")
    assert not workspace(root, queue)["result"]["queued"]
    with pytest.raises(ValueError):
        workspace(
            root,
            dict(
                action="office-claim-chat",
                task=tid,
                thread=dict(
                    id="00000000-0000-7000-8000-000000000002", cwd=str(root), title="Example"
                ),
            ),
        )


def test_same_project_current_review_and_text_only(setup):
    root, page, fields = setup
    accept(root)
    other = commit(page, "create", role="marketer", project="marketing", title="Publish offer?")
    for change in (
        dict(task=other),
        dict(component="photo"),
        dict(path="quote.md"),
        dict(version="2"),
        dict(component="../quote.md"),
    ):
        assert "error" in preview(page, "component", **(fields | change))
    plan = preview(page, "component", **fields)
    (root / "post.md").write_text("Changed related terms 350")
    assert "error" in page(dict(op="confirm", digest=plan["digest"]))
    assert "error" in preview(page, "component", **fields)


def test_empty_queue_does_not_inspect_documents(setup, monkeypatch):
    from alveo.domain import deliverables

    root, _, _ = setup
    accept(root)

    def forbidden(*args, **kwargs):
        pytest.fail("No delivery referenced by queued drafts")

    monkeypatch.setattr(deliverables, "_read", forbidden)
    assert workspace(root, dict(action="office-queue"))["result"]["queued"] == []


def test_stale_reference_blocks_offline_reply_export(setup):
    root, page, fields = setup
    accept(root)
    tid = fields["task"]
    commit(page, "component", **fields)
    commit(page, "start", task=tid)
    commit(page, "send", task=tid, provider="chat")
    thread = dict(id="00000000-0000-7000-8000-000000000002", cwd=str(root), title="Example")
    row = save(root, action="office-claim-chat", task=tid, thread=thread)["drafts"][tid]
    save(
        root,
        action="office-report-chat",
        task=tid,
        thread=thread,
        answer="Example reply",
        correlation=row["correlation"],
    )
    export = dict(action="office-view", drafts=[tid])
    assert "Example reply" in workspace(root, export)["result"]["html"]
    (root / "quote.md").write_text("New terms 350")
    with pytest.raises(ValueError):
        workspace(root, export)


@pytest.mark.parametrize("role", ["editor", "sales-manager"])
def test_withdrawn_procedure_cannot_supply_document(setup, role):
    root, page, fields = setup
    accept(root)
    state = workspace(root, dict(action="status"))["workspace"]
    save(root, action="withdraw", role=role, sha256=state["skills"][role]["sha256"])
    assert "error" in preview(page, "component", **fields)
