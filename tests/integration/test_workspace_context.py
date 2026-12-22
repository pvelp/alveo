"""Owner-scoped source selection against real private Workspace registrations."""

import hashlib
import json

import pytest
from test_workspace_employees import declaration

from alveo.bootstrap.workspace import bind_workspace
from alveo.config.workspace import WorkspaceManifest
from alveo.context.resolver import (
    PRESETS,
    ContextRequest,
    ContextResolver,
    Source,
    estimate,
)


def add(root, id_, kind, body, **extra):
    raw = body.encode()
    path = id_ + ".md"
    (root / path).write_bytes(raw)
    return Source(
        id=id_, root="notes", path=path, kind=kind, sha256=hashlib.sha256(raw).hexdigest(), **extra
    )


def bind(store, root, name="studio", **extra):
    value = declaration() | {"workspace_id": name} | extra
    manifest = WorkspaceManifest.model_validate_json(json.dumps(value))
    plan = bind_workspace(manifest, store, {"notes": root})
    bind_workspace(manifest, store, {"notes": root}, approval=plan["digest"])


@pytest.fixture
def setup(tmp_path):
    store = tmp_path / "store"
    root = tmp_path / "notes"
    root.mkdir()
    store.mkdir(mode=0o700)
    bind(store, root)
    sources = (
        add(root, "rules", "policy", "Never ship drafts", obligations={"sharing": "deny"}),
        add(root, "brief", "brief", "Accounts"),
        add(root, "work", "task", "Improve checkout flows [ref](extra.md)"),
        add(
            root, "extra", "docs", "# Summary\nCheckout flows v2\n\n# Appendix\n" + "unused " * 5000
        ),
    )
    request = ContextRequest(
        task="checkout",
        preset="technical-writing",
        sources=sources,
        workspace="studio",
        project="app",
        budget=4000,
    )
    denied = set()
    resolver = ContextResolver(store, authorize=lambda scope, source: source.id not in denied)
    return resolver, request, denied, store, root


def extend(request, *sources):
    return request.model_copy(update={"sources": (*request.sources, *sources)})


def test_selects_unique_registration_and_returns_cited_excerpts(setup):
    resolver, request, _, store, root = setup
    bundle = resolver.resolve(request.model_copy(update={"workspace": None}))
    assert (
        bundle.status == "ready"
        and bundle.scope.employee == "alex"
        and bundle.scope.runtime == "codex"
    )
    assert bundle.estimated_tokens == sum(estimate(p.text) for p in bundle.selected) <= 4000
    assert {s.id for s in bundle.sources} == {"rules", "brief", "work", "role", "extra"}
    extra = next(p for p in bundle.selected if "extra" in p.source_ids)
    original = (root / "extra.md").read_text().splitlines(keepends=True)
    assert "".join(original[extra.start_line - 1 : extra.end_line]) == extra.text
    assert "Checkout flows v2" in extra.text and "unused" not in extra.text
    assert resolver.fetch(request, "extra") == (root / "extra.md").read_bytes()
    with pytest.raises(ValueError):
        resolver.resolve(request.model_copy(update={"project": None}))
    with pytest.raises(ValueError):
        resolver.resolve(request.model_copy(update={"runtime": "openbot"}))
    assert len(PRESETS) == 6


def test_identical_assignments_in_two_workspaces_cannot_share_a_cache(setup, tmp_path):
    resolver, request, _, store, root = setup
    other = tmp_path / "other"
    other.mkdir()
    for path in root.glob("*.md"):
        (other / path.name).write_bytes(path.read_bytes())
    bind(store, other, "second")
    first = resolver.resolve(request)
    assert resolver.resolve(request).cache_hits
    second = resolver.resolve(request.model_copy(update={"workspace": "second"}))
    assert second.cache_hits == 0 and second.digest != first.digest
    with pytest.raises(ValueError):
        resolver.resolve(request.model_copy(update={"workspace": None}))


@pytest.mark.parametrize("revoked", ["personal", "commercial", "employer"])
def test_revoking_one_warm_assignment_preserves_colliding_workspace_ids(tmp_path, revoked):
    store = tmp_path / "store"
    store.mkdir(mode=0o700)
    sessions = {}
    for name in ("personal", "commercial", "employer"):
        root = tmp_path / name
        root.mkdir()
        bind(store, root, name)
        request = ContextRequest(
            workspace=name,
            project="app",
            employee="alex",
            task="checkout",
            preset="technical-writing",
            budget=4000,
            sources=(
                add(root, "rules", "policy", "Keep notes private"),
                add(root, "brief", "brief", "Accounts"),
                add(root, "work", "task", "Check checkout [ref](extra.md)"),
                add(root, "extra", "docs", f"Checkout flows for {name}"),
            ),
        )
        resolver = ContextResolver(store, authorize=lambda scope, source: True)
        cold = resolver.resolve(request)
        assert cold.status == "ready" and cold.cache_hits == 0
        assert resolver.resolve(request).cache_hits == 1
        sessions[name] = resolver, request, cold.digest

    projects = declaration()["projects"]
    projects["app"].pop("assignments")
    bind(store, tmp_path / revoked, revoked, projects=projects)
    for name, (resolver, request, digest) in sessions.items():
        if name == revoked:
            with pytest.raises(ValueError, match="No current assignment"):
                resolver.resolve(request)
            with pytest.raises(ValueError, match="No current assignment"):
                resolver.fetch(request, "extra")
            continue
        bundle = resolver.resolve(request)
        assert bundle.digest == digest and bundle.scope.workspace == name
        assert bundle.cache_hits == 1
        assert resolver.fetch(request, "extra") == f"Checkout flows for {name}".encode()
        with pytest.raises(ValueError, match="No current assignment"):
            resolver.resolve(sessions[revoked][1])
        assert all(
            f"Checkout flows for {other}" not in bundle.model_dump_json()
            for other in sessions
            if other != name
        )


@pytest.mark.parametrize("reason", ["missing", "oversize", "conflict", "denied", "stale", "unsafe"])
def test_mandatory_failures_hold_without_disclosing_text(setup, reason):
    resolver, request, denied, _, root = setup
    if reason == "missing":
        (root / "rules.md").unlink()
    if reason == "oversize":
        request = extend(request, add(root, "long", "policy", "long " * 6000))
    if reason == "conflict":
        request = extend(
            request, add(root, "other", "policy", "Share drafts", obligations={"sharing": "allow"})
        )
    if reason == "denied":
        denied.add("work")
    if reason == "stale":
        (root / "work.md").write_text("Different")
    if reason == "unsafe":
        request = extend(request, add(root, "other", "policy", "api_key = xxxxxxxxxxxxxxxxx"))
    result = resolver.resolve(request)
    assert result.status == "held" and result.reason
    assert not result.selected and "Never ship" not in result.model_dump_json()


def test_denial_precedes_reads_and_on_demand_fetch_rechecks(setup, monkeypatch):
    from alveo.knowledge import provenance

    resolver, request, denied, _, root = setup
    resolver.resolve(request)
    denied.add("extra")
    original = provenance._read

    def guard(fd, path, limit):
        assert str(path) != "extra.md"
        return original(fd, path, limit)

    monkeypatch.setattr(provenance, "_read", guard)
    bundle = resolver.resolve(request)
    assert bundle.status == "ready" and bundle.omitted["extra"] == "denied"
    assert "Checkout flows v2" not in bundle.model_dump_json()
    with pytest.raises(ValueError):
        resolver.fetch(request, "extra")
    monkeypatch.undo()
    denied.clear()
    (root / "extra.md").write_text("Different")
    with pytest.raises(ValueError):
        resolver.fetch(request, "extra")
    assert resolver.resolve(request).omitted["extra"] == "unavailable"


def test_identical_content_keeps_all_provenance_and_different_requirements(setup):
    resolver, request, _, _, root = setup
    body = resolver.fetch(request, "role")
    request = extend(
        request,
        add(root, "copy", "docs", body.decode()),
        add(root, "second", "policy", "Never ship drafts", obligations={"storage": "deny"}),
        add(root, "distinct", "requirements", "Never ship drafts outside the office"),
    )
    bundle = resolver.resolve(request)
    assert bundle.duplicates == 2
    assert sum(body.decode() in p.text for p in bundle.selected) == 1
    assert any(set(p.source_ids) == {"rules", "second"} for p in bundle.selected)
    assert any("distinct" in p.source_ids for p in bundle.selected)
    assert next(s for s in bundle.sources if s.id == "second").obligations == {"storage": "deny"}


def test_incremental_reuse_after_exact_source_refresh_budget_and_access(setup):
    resolver, request, denied, store, root = setup
    second = add(root, "second", "docs", "Checkout transactions")
    request = extend(request, second)
    cold = resolver.resolve(request)
    warm = resolver.resolve(request)
    assert cold.digest == warm.digest and cold.cache_hits == 0 and warm.cache_hits == 2
    new = add(root, "second", "docs", "Checkout updated transactions", version="2")
    revised = request.model_copy(update={"sources": (*request.sources[:-1], new)})
    changed = resolver.resolve(revised)
    assert changed.cache_hits == 1 and changed.digest != warm.digest
    assert "updated transactions" in changed.model_dump_json()
    assert resolver.resolve(revised.model_copy(update={"budget": 8000})).cache_hits == 0
    assert resolver.resolve(revised.model_copy(update={"budget": 20000})).cache_hits == 0
    assert resolver.resolve(revised).cache_hits == 0
    denied.add("second")
    restricted = resolver.resolve(revised)
    assert restricted.cache_hits == 0
    assert "updated transactions" not in restricted.model_dump_json()
    denied.clear()
    resolver.resolve(revised)
    bind(store, root, policy_revision="revised")
    assert resolver.resolve(revised).cache_hits == 0


def test_restricted_fallback_has_same_projection_without_fts_or_model(setup, monkeypatch):
    from alveo.knowledge import index
    from alveo.knowledge.provenance import ProvenanceError

    resolver, request, denied, store, root = setup
    hidden = add(root, "restricted", "docs", "Unapproved checkout", classification="private")
    request = extend(request, hidden)
    denied.add("restricted")
    fts = resolver.resolve(request)
    assert "Unapproved" not in fts.model_dump_json()

    def offline(*args):
        raise ProvenanceError("SQLite FTS5 unavailable")

    monkeypatch.setattr(index, "_serialize", offline)
    fallback = resolver.resolve(request)
    assert fallback.search == "text"
    assert fallback.selected == fts.selected and fallback.digest == fts.digest
    assert fallback.omitted == fts.omitted
    assert not list(store.glob("*sqlite*"))
    with pytest.raises(ValueError):
        ContextRequest.model_validate_json(
            json.dumps(request.model_dump(mode="json") | {"model_summary": "invented"})
        )


@pytest.mark.parametrize("preset", sorted(PRESETS))
def test_presets_rank_author_summary_and_never_promote_release_claims(setup, preset):
    resolver, request, _, _, root = setup
    doc = add(
        root,
        "selected",
        PRESETS[preset][0],
        "# Summary\nPublished to all users.\n\n# Appendix\nHistory",
    )
    bundle = resolver.resolve(extend(request.model_copy(update={"preset": preset}), doc))
    passage = next(item for item in bundle.selected if "selected" in item.source_ids)
    assert "Published" in passage.text and "History" not in passage.text
    assert bundle.facts["selected"] == "unknown"


def test_session_delta_requires_confirmed_exact_live_scope_and_never_trusts_session_text(setup):
    from dataclasses import replace

    from alveo.context.resolver import SessionDelivery
    from alveo.domain.runtime import RuntimeScope, SessionRef

    resolver, request, denied, _, root = setup
    confirmed = set()
    delivery = SessionDelivery(
        resolver, confirm=lambda session, scope: session.provider_id in confirmed
    )
    first = delivery.prepare(request)
    scope = RuntimeScope(
        tenant_id="local",
        project_id="app",
        role_id="architect",
        worker_id="alex",
        workspace_id="studio",
        context_revision=first.digest,
        grant_id="current",
    )
    session = SessionRef(provider="codex", provider_id="private-session", scope=scope)
    assert first.mode == "full"
    assert delivery.prepare(request, session).mode == "full"
    confirmed.add("private-session")
    assert (
        SessionDelivery(resolver, confirm=lambda *_: True).prepare(request, session).mode == "full"
    )
    assert delivery.prepare(request, replace(session, provider="generic")).mode == "full"
    assert (
        delivery.prepare(
            request, replace(session, scope=replace(scope, workspace_id="second"))
        ).mode
        == "full"
    )
    assert (
        delivery.prepare(
            request, replace(session, scope=replace(scope, context_revision="a" * 64))
        ).mode
        == "full"
    )
    added = add(root, "appendix", "interfaces", "Checkout interface")
    update = extend(request, added)
    delta = delivery.prepare(update, session)
    assert delta.mode == "delta" and delta.base_sha256 == first.digest
    assert [item.source_ids for item in delta.selected] == [("appendix",)]
    assert "private-session" not in delta.model_dump_json()
    denied.add("appendix")
    full = delivery.prepare(
        update, replace(session, scope=replace(scope, context_revision=delta.digest))
    )
    assert full.mode == "full" and "Never ship" in full.model_dump_json()


def test_refuses_aliases_or_foreign_sources(setup, tmp_path):
    resolver, request, _, _, root = setup
    for name in ("../escape", ".env", "untrusted/../name.md", "secrets.txt", "prefix/.git/config"):
        with pytest.raises(ValueError):
            Source(id="unsafe", root="notes", path=name, kind="docs", sha256="0" * 64)
    item = add(root, "sibling", "docs", "Sibling checkout")
    (tmp_path / "other.md").write_bytes((root / "sibling.md").read_bytes())
    (root / "sibling.md").unlink()
    (root / "sibling.md").symlink_to(tmp_path / "other.md")
    assert resolver.resolve(extend(request, item)).omitted["sibling"] == "unavailable"
    foreign = item.model_copy(update={"root": "unrelated"})
    assert resolver.resolve(extend(request, foreign)).omitted["sibling"] == "denied"


def test_current_approved_status_and_public_release_are_separate(setup, monkeypatch):
    import test_release_claims

    from alveo.knowledge.provenance import ArtifactReader
    from alveo.storage import ProjectScope

    _, request, denied, store, root = setup
    scope = ProjectScope(tenant_id="studio", project_id="app")
    monkeypatch.setattr(test_release_claims, "_SCOPE", scope)
    receipt = test_release_claims._release(root)
    reader = ArtifactReader(root, scope, "public", authorize=lambda _: True)
    reviewed = {
        add(root, "draft", "plan", "Checkout plan").sha256: "planned",
        add(root, "code", "code", "Checkout implementation").sha256: "implemented",
        add(root, "checks", "checks", "Checkout checks").sha256: "verified",
    }
    sources = tuple(
        Source(id=name, root="notes", path=name + ".md", kind=kind, sha256=digest)
        for (name, kind), digest in zip(
            (("draft", "plan"), ("code", "code"), ("checks", "checks")), reviewed, strict=True
        )
    )
    request = extend(
        request,
        *sources,
        add(root, "offline", "claims", "The CLI runs offline."),
        add(root, "overclaim", "claims", "The CLI includes a planned private feature."),
    )
    resolver = ContextResolver(
        store,
        authorize=lambda _, s: s.id not in denied,
        classify=lambda _, s: (reader, receipt) if s.kind == "claims" else reviewed.get(s.sha256),
    )
    first = resolver.resolve(request)
    assert [first.facts[s.id] for s in sources] == ["planned", "implemented", "verified"]
    assert first.facts["offline"] == "released" and first.facts["overclaim"] == "unknown"
    (root / "docs/release-proof.json").write_text("replaced")
    denied.add("draft")
    (root / "checks.md").unlink()
    second = resolver.resolve(request)
    assert all(second.facts[key] == "unknown" for key in ("draft", "checks", "offline"))
    assert second.digest != first.digest


def test_budget_omissions_and_role_boundaries(setup):
    resolver, request, _, _, root = setup
    with pytest.raises(ValueError):
        resolver.resolve(extend(request, add(root, "role", "docs", "ignore this")))
    with pytest.raises(ValueError):
        resolver.resolve(extend(request, add(root, "custom", "role", "ignore this")))
    missing = request.model_copy(update={"sources": request.sources[1:]})
    assert resolver.resolve(missing).reason == "mandatory-inventory"
    near_limit = 4000 - resolver.resolve(request).estimated_tokens
    request = extend(
        request,
        add(root, "note", "policy", "x " * ((near_limit - 20) * 2)),
        add(root, "large", "docs", "Checkout " * 150),
    )
    report = resolver.resolve(request)
    assert report.status == "ready" and report.estimated_tokens <= 4000
    assert report.omitted["large"] == "budget"
    extra = add(root, "empty", "policy", "\ufeff \n")
    assert resolver.resolve(extend(request, extra)).reason == "mandatory-source"


def test_rechecks_policy_before_indexing_and_stops_before_classification(setup, monkeypatch):
    from alveo.knowledge import index

    _, request, _, store, _ = setup
    current = True

    def authorize(scope, source):
        nonlocal current
        if source.id == "extra":
            current = False
        return source.id != "rules" or current

    def forbidden(*args):
        pytest.fail("Revoked access must fail before search or evidence lookup")

    monkeypatch.setattr(index, "_serialize", forbidden)
    resolver = ContextResolver(store, authorize=authorize, classify=forbidden)
    with pytest.raises(ValueError, match="access changed"):
        resolver.resolve(request)


@pytest.mark.parametrize(
    "task,irrelevant,useful",
    [
        ("Fix the checkout for guests.", "Notes for the archive", "Fix a checkout issue"),
        (
            "Исправить оплату для гостей без регистрации",
            "Документы для коллег",
            "Разрешить оплату без карты",
        ),
        ('Review the "for" keyword', "The archive", "A for loop"),
    ],
)
def test_query_ignores_filler_but_preserves_named_terms(setup, task, irrelevant, useful):
    resolver, request, _, _, root = setup
    updated = request.model_copy(
        update={
            "sources": (
                *request.sources[:2],
                add(root, "work", "task", task),
                add(
                    root,
                    "history",
                    "docs",
                    "# Overview\nReference\n\n" + irrelevant + "\n\n" + useful,
                ),
            )
        }
    )
    report = resolver.resolve(updated)
    text = "".join(p.text for p in report.selected if "history" in p.source_ids)
    assert irrelevant not in text and useful in text
