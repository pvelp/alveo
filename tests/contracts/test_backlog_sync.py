"""A disposable conditional issue gateway. No vendor or credential access."""

import json

import pytest

from alveo.domain.canonical import BacklogOwnership, CanonicalScope, TrackerBacklogOwner
from alveo.domain.roles import ProjectScope
from alveo.storage import LocalEventStore, supports_fixed_wal

pytestmark = pytest.mark.skipif(not supports_fixed_wal(), reason="Requires fixed SQLite WAL")
JIRA = TrackerBacklogOwner(kind="jira", project_key="AF")
GITLAB = TrackerBacklogOwner(kind="gitlab", project_key="org/work")


class Gateway:
    def __init__(self):
        self.labels = {"jira": ["unrelated"], "gitlab": ["alveo-priority-p2"]}
        self.revision = {"jira": 1, "gitlab": 1}
        self.writes = []
        self.conditional = True
        self.lost = False
        self.permitted = True

    def authorize(self, scope, link, field, action, digest):
        return self.permitted and scope.project.project == "demo" and field == "priority"

    def supports_if_match(self, target):
        return self.conditional

    def request(self, target, method, path, *, body=None, if_match=None):
        kind = target.kind
        labels = self.labels[kind]
        jira = kind == "jira"
        url = "/rest/api/3/issue/AF-7" if jira else "/api/v4/projects/org%2Fwork/issues/8"
        assert path == url + ("?fields=labels" if jira and method == "GET" else "")
        if method == "GET":
            raw = (
                {"key": "AF-7", "fields": {"labels": labels}}
                if jira
                else {"iid": 8, "references": {"full": "org/work#8"}, "labels": labels}
            )
            return 200, f'"v{self.revision[kind]}"', json.dumps(raw).encode()
        assert method == "PUT" and if_match == f'"v{self.revision[kind]}"'
        self.writes.append(body)
        if jira:
            for change in body["update"]["labels"]:
                if "remove" in change:
                    labels.remove(change["remove"])
                else:
                    labels.append(change["add"])
        else:
            if "remove_labels" in body:
                labels.remove(body["remove_labels"])
            labels.append(body["add_labels"])
        self.revision[kind] += 1
        if self.lost:
            raise TimeoutError
        return (204 if jira else 200), "", b""


@pytest.fixture
def sync(tmp_path):
    from alveo.providers.backlog import BacklogPort, Link

    (tmp_path / "work.md").write_text("| feature-1 | p1 | planned | doc-9 | feature-2 |\n")
    scope = CanonicalScope(project=ProjectScope(project="demo", tenant="local"), root=str(tmp_path))
    journal = tmp_path / "journal"
    journal.mkdir(mode=0o700)
    gateway = Gateway()
    owners = BacklogOwnership.markdown(scope, "work.md")

    def build(target=JIRA, *, owner=owners):
        link = Link(feature="feature-1", jira=7, gitlab=8, target=target)
        return BacklogPort(owner, gateway, LocalEventStore(journal)), link

    return build, gateway


@pytest.mark.parametrize("target", [JIRA, GITLAB])
def test_bounded_wire_edit_and_duplicate_after_restart(sync, target):
    build, gateway = sync
    port, link = build(target)
    plan = port.preview(link, "priority")
    assert port.apply(plan, plan.digest) == "applied"
    assert build(target)[0].apply(plan, plan.digest) == "applied"
    assert len(gateway.writes) == 1
    assert gateway.labels[target.kind] == (
        ["unrelated", "alveo-priority-p1"] if target == JIRA else ["alveo-priority-p1"]
    )


def test_tracker_owner_to_distinct_mirror(sync):
    build, gateway = sync
    port, link = build()
    raw = port.ownership.model_dump(mode="json")
    raw["fields"][0]["owner"] = GITLAB.model_dump()
    owner = BacklogOwnership.model_validate_json(json.dumps(raw))
    port, link = build(owner=owner)
    plan = port.preview(link, "priority")
    assert port.apply(plan, plan.digest) == "applied"
    assert gateway.labels["jira"] == ["unrelated", "alveo-priority-p2"]
    port, link = build(GITLAB, owner=owner)
    with pytest.raises(ValueError, match="authority"):
        port.preview(link, "priority")


def test_unknown_response_blocks_retry_until_reconciled(sync):
    build, gateway = sync
    port, link = build()
    plan = port.preview(link, "priority")
    gateway.lost = True
    with pytest.raises(TimeoutError):
        port.apply(plan, plan.digest)
    reopened, _ = build()
    with pytest.raises(ValueError, match="reconciliation"):
        reopened.apply(plan, plan.digest)
    assert reopened.reconcile(plan) == "applied"
    assert reopened.apply(plan, plan.digest) == "applied"
    assert len(gateway.writes) == 1


@pytest.mark.parametrize("case", ["changed", "duplicate", "scope", "grant", "approval", "unsafe"])
def test_conflicts_and_revocations_never_send_a_write(sync, tmp_path, case):
    build, gateway = sync
    port, link = build()
    plan = port.preview(link, "priority")
    approval = plan.digest
    if case == "changed":
        gateway.revision["jira"] += 1
    if case == "duplicate":
        with (tmp_path / "work.md").open("a") as doc:
            doc.write("| feature-1 | p2 | done | doc-2 | other |\n")
    if case == "scope":
        approval = "x" * 64
        with pytest.raises(ValueError):
            port.preview(link, "status")
    if case == "grant":
        gateway.permitted = False
    if case == "approval":
        approval = "0" * 64
    if case == "unsafe":
        gateway.conditional = False
    with pytest.raises(ValueError):
        port.apply(plan, approval)
    assert not gateway.writes


@pytest.mark.parametrize("during", ["read", "capability", "before-dispatch"])
def test_revocation_between_connector_operations_stops_next_call(sync, during, monkeypatch):
    build, gateway = sync
    port, link = build()
    if during == "read":
        raw = port.ownership.model_dump(mode="json")
        raw["fields"][0]["owner"] = GITLAB.model_dump()
        port, link = build(owner=BacklogOwnership.model_validate_json(json.dumps(raw)))
    plan = port.preview(link, "priority")
    requests = []
    request = gateway.request
    append = port.store.append

    def send(*args, **kwargs):
        requests.append(args[1])
        result = request(*args, **kwargs)
        if during == "read":
            gateway.permitted = False
        return result

    def conditional(target):
        if during == "capability":
            gateway.permitted = False
        return True

    def claim(*args, **kwargs):
        result = append(*args, **kwargs)
        if during == "before-dispatch":
            gateway.permitted = False
        return result

    monkeypatch.setattr(gateway, "request", send)
    monkeypatch.setattr(gateway, "supports_if_match", conditional)
    monkeypatch.setattr(port.store, "append", claim)
    with pytest.raises(ValueError):
        port.apply(plan, plan.digest)
    assert requests == ["GET"]
    assert not gateway.writes


def test_conditional_rejection_preserves_the_edit_and_permits_fresh_approval(sync, monkeypatch):
    build, gateway = sync
    port, link = build()
    plan = port.preview(link, "priority")
    request = gateway.request

    def conflict(target, method, path, **kwargs):
        if method == "PUT":
            gateway.revision["jira"] += 1
            gateway.labels["jira"].append("user-edit")
            return 412, "", b""
        return request(target, method, path, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(gateway, "request", conflict)
        with pytest.raises(ValueError, match="preimage"):
            port.apply(plan, plan.digest)
    assert not gateway.writes
    fresh = port.preview(link, "priority")
    assert fresh.digest != plan.digest
    assert port.apply(fresh, fresh.digest) == "applied"
    assert gateway.labels["jira"] == ["unrelated", "user-edit", "alveo-priority-p1"]
