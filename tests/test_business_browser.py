"""A fictional company's private dashboard in local Chromium."""

import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Thread

import pytest

from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice
from alveo.ui.office_server import OfficeServer


def seed_business(root):
    root.mkdir()

    def save(req):
        workspace(root, req, workspace(root, req)["digest"])

    save(
        dict(
            action="company",
            idea="Wedding Hub",
            teams=["product", "marketing", "sales", "social", "video"],
        )
    )
    today = datetime.now(UTC).date()

    def record(index, kind, value="", subject="", team="sales"):
        save(
            dict(
                action="company-work",
                command="business-record",
                id=f"lead-{index:016x}"
                if kind == "lead"
                else f"entry-{len(kind):02x}{sum(kind.encode()):06x}{index:08x}",
                channel="social",
                project=team,
                kind=kind,
                value=str(value),
                subject=subject,
                currency="EUR"
                if kind in ("receipt", "expense", "refund", "revenue", "cost")
                else "",
                date=(today - timedelta(days=6 - index)).isoformat(),
            )
        )

    for index, amount in enumerate([580, 920, 740, 1350, 1120, 1680, 1890]):
        record(index, "receipt", amount)
        record(index, "expense", amount // 4)
        record(index, "views", amount * 7, team="social")
        record(index, "clicks", amount // 4 if index else 0, team="social")
        record(index, "post", index % 3 + 1, team="social")
        record(index, "lead")
        if index in (0, 1, 2, 4, 5):
            record(index, "qualified", subject=f"lead-{index:016x}")
        if index in (0, 2, 5):
            record(index, "sale", subject=f"lead-{index:016x}")
    record(6, "revenue", 7400)
    record(6, "cost", 2450)
    record(6, "refund", 120)
    record(6, "sale", subject="lead-0000000000000000")


@pytest.mark.skipif(os.getenv("ALVEO_TEST_OFFICE_BROWSER") != "1", reason="Needs local Chromium")
def test_company_browser(tmp_path, monkeypatch):
    cache = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache")
    monkeypatch.setenv(
        "PLAYWRIGHT_BROWSERS_PATH",
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(cache / "ms-playwright")),
    )
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "local"
    seed_business(root)
    from test_office_operations import save

    other = tmp_path / "second"
    other.mkdir()
    req = dict(action="company", idea="Product", teams=["product"])
    workspace(other, req, workspace(other, req)["digest"])
    company = workspace(root, dict(action="status"))["workspace"]
    architect = next(p["id"] for p in company["employees"] if p["role"] == "architect")
    save(other, action="reuse", role="architect", employee=architect, **{"from": company["id"]})
    save(other, action="assign", project="product", role="architect", id="private", title="Hidden")
    page = LiveOffice(root)
    occupied = False

    def change_capacity(request):
        nonlocal occupied
        answer = page(request)
        if (
            request.get("room") == "business"
            and request.get("project") == "product"
            and not occupied
        ):
            # The first snapshot is correct when read. Then another workspace starts real work.
            occupied = True
            save(other, action="task", task="private", command="start", role="architect")
        return answer

    server = OfficeServer(change_capacity)
    thread = Thread(target=server.serve, daemon=True)
    thread.start()
    try:
        subprocess.run(
            ["node", "-e", FLOW],
            input=server.url,
            text=True,
            timeout=60,
            check=True,
            env={
                k: os.environ[k]
                for k in ("PATH", "HOME", "TMPDIR", "NODE_PATH", "PLAYWRIGHT_BROWSERS_PATH")
                if k in os.environ
            },
        )
    finally:
        server.close()
        thread.join(2)
        page.close()


FLOW = r"""
const assert=require("node:assert/strict");
const launch=require("node:fs").readFileSync(0,"utf8");
(async()=>{
 const browser=await require("playwright").chromium.launch();
 try {
  const page=await browser.newPage({viewport:{width:1360,height:960},reducedMotion:"reduce"});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.setDefaultTimeout(5000);
  await page.route("**/*",route=>{
    if(new URL(route.request().url()).origin!==new URL(launch).origin){
      errors.push("external");return route.abort();
    }
    return route.continue();
  });
  await page.goto(launch);
  await page.waitForSelector("#workspace");
  await page.focus("#view-company"); await page.keyboard.press("Enter");
  await page.waitForSelector("#business-cards");
  const report=page.locator("#business");
  const starts=page.locator("#daily-starts button");
  assert.equal(await starts.count(),3);
  assert.match(await starts.first().innerText(),/Architect/);
  assert.match(await report.innerText(),/6 more tasks/);
  const old=await starts.first().elementHandle();
  const version=await page.evaluate(()=>state.revision);
  await starts.nth(1).focus();await page.keyboard.press("Enter");
  await page.waitForSelector("#detail:focus");
  assert.match(await page.textContent("#task-title"),/campaign brief/);
  assert.equal(await page.inputValue("#project-filter"),"marketing");
  assert.equal(await page.evaluate(()=>state.revision),version);
  assert.equal(await page.locator("#confirm[open]").count(),0);
  await page.click("#view-company");
  await page.waitForSelector("#business-cards");
  assert.match(await report.textContent(),/42.9%/);
  assert.match(await report.textContent(),/4,950/);
  const basis=page.locator("#report-basis");
  assert.match(await basis.innerText(),/53 of 54 reports/);
  await page.focus("#report-basis summary");await page.keyboard.press("Enter");
  assert.match(await basis.innerText(),/7 of 30 days/);
  assert.match(await basis.innerText(),/Latest included event/);
  assert.match(await basis.innerText(),/Coverage is unverified/);
  assert.match(await basis.innerText(),/3 of 7 leads/);
  assert.match(await basis.innerText(),/Repeated stage/);
  assert.doesNotMatch(await basis.textContent(),/lead-|entry-/);
  await page.click("#show-excluded");
  await page.waitForSelector("#business-history[open]");
  assert.equal(await page.locator(".business-history-row").count(),1);
  assert.match(await page.innerText("#business-history"),/Repeated stage/);
  await page.selectOption("#history-scope","all");
  await page.click("#business-history summary");
  assert.equal(await page.evaluate(()=>state.revision),version);
  assert.equal(await page.locator("#trend svg").count(),1);
  assert.equal(await page.locator(".business-team").count(),5);
  assert.equal(await page.locator(".room-controls").isVisible(),false);
  assert.match(await page.textContent("#business"),/71.4%/);
  await page.selectOption("#business-metric","clicks");
  assert.equal(await page.locator("#trend rect").count(),7);
  assert.match(await page.locator("#trend rect title").first().textContent(),/ · 0$/);
  await page.selectOption("#business-metric","qualified");
  assert.equal(await page.locator("#trend rect").count(),5);
  await page.selectOption("#business-metric","sales");
  assert.match(await page.textContent("#trend"),/3 reported days/);
  assert.equal(await page.locator("#trend rect").count(),3);
  await page.selectOption("#business-metric","refunds");
  assert.match(await page.textContent("#trend"),/120.00/);
  assert.equal(await page.locator("#trend rect").count(),1);
  await page.selectOption("#business-project","product");
  await page.waitForSelector(".business-team:only-child");
  assert.match(await starts.first().innerText(),/Architect/);
  await page.getByText("Check staff availability and prerequisites.").waitFor({timeout:15000});
  assert.equal(await starts.count(),0);
  assert.equal(await page.evaluate(()=>state.revision),version);
  assert.ok(!(await report.innerText()).includes("Hidden"));
  await page.selectOption("#business-project","social");
  await page.waitForSelector("#daily-starts button");
  assert.ok(!(await report.textContent()).includes("4,950"));
  assert.equal(await starts.count(),1);
  assert.match(await starts.first().innerText(),/Designer/);
  await old.evaluate(el=>el.click());
  assert.equal(await report.isVisible(),true);
  await page.selectOption("#business-channel","website");
  await page.getByText("No reports for these filters.").waitFor();
  await page.setViewportSize({width:360,height:800});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  const unsupported="#trend,.business-ledger,#business-cards,#report-basis";
  assert.equal(await page.locator(unsupported).count(),0);
  assert.equal(await page.locator(".business-team").count(),1);
  await starts.first().focus();
  await page.keyboard.press("Enter");
  await page.waitForSelector("#detail:focus");
  assert.match(await page.textContent("#task-title"),/visual layout/);
  assert.equal(await page.evaluate(()=>state.revision),version);
  await page.click("#view-company");
  await page.waitForSelector("#business-cards");
  await page.selectOption("#business-project","social");
  await page.waitForSelector(".business-team:only-child");
  await page.selectOption("#business-channel","website");
  await page.getByText("No reports for these filters.").waitFor();
  await page.click("#add-observation");
  await page.selectOption("#observation-kind","post");
  await page.fill("#observation-value","3");
  await page.click("#review-observation");
  await page.waitForSelector("#confirm[open]");
  assert.match(await page.textContent("#exact"),/post 3/);
  await page.click("#approve");
  await page.waitForSelector("#business-cards article");
  assert.equal(await page.locator("#business-cards article").count(),1);
  assert.match(await page.textContent("#business-cards"),/Published posts/);
  assert.equal(await page.locator(".business-ledger").count(),0);
  assert.equal(await page.locator("#business-metric option").count(),1);
  assert.equal(await page.inputValue("#business-metric"),"posts");
  await page.click("#business-history summary");
  await page.click("#void-0");
  await page.waitForSelector("#confirm[open]");
  assert.match(await page.textContent("#exact"),/Void post/);
  await page.click("#approve");
  await page.waitForSelector("#confirm",{state:"hidden"});
  await page.getByText("No reports contribute to these figures.").waitFor();
  assert.equal(await page.locator("#trend,#business-cards").count(),0);
  assert.match(await page.textContent("#business-history"),/Voided/);
  assert.match(await basis.innerText(),/0 of 1 report/);
  await page.click("#report-basis summary");
  assert.match(await basis.innerText(),/0 of 30 days/);
  assert.doesNotMatch(await basis.textContent(),/lead-|entry-/);
  await page.click("#show-excluded");
  assert.match(await page.innerText("#business-history"),/Voided/);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.selectOption("#business-channel","");
  await page.waitForSelector("#trend svg");
  assert.equal(await page.locator("#business-metric option").count(),3);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.click("#view-office");
  assert.equal(await report.textContent(),"");
  assert.equal(await page.locator(".room-controls").isVisible(),true);
  assert.deepEqual(errors,[]);
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
"""


@pytest.mark.skipif(os.getenv("ALVEO_TEST_OFFICE_BROWSER") != "1", reason="Needs local Chromium")
def test_library_navigation_rechecks_latest_revision(tmp_path, monkeypatch):
    def save(root, **req):
        workspace(root, req, workspace(root, req)["digest"])

    cache = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache")
    monkeypatch.setenv(
        "PLAYWRIGHT_BROWSERS_PATH",
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(cache / "ms-playwright")),
    )
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "local"
    root.mkdir()
    save(root, action="company", idea="Wedding Hub", teams=["product", "sales"])

    def record(project, fid, days, version="0"):
        save(
            root,
            action="company-work",
            command="fact",
            project=project,
            id=fid,
            version=version,
            title=f"Private {fid}",
            source="Private document",
            expires=(datetime.now(UTC).date() + timedelta(days=days)).isoformat(),
        )

    record("sales", "a-hidden", 4)
    record("product", "a-hidden", 22)
    record("product", "b-choice", 2)
    record("product", "c-hidden", 3)
    record("product", "d-hidden", 6)
    page = LiveOffice(root)
    reads = 0

    def change_selection(request):
        nonlocal reads
        if request.get("room") == "library":
            reads += 1
            if reads == 2:
                # The owner in another client changes the source after selecting a check.
                record("product", "b-choice", 21, "1")
        if request.get("room") == "analytics" and reads == 2:
            # Remove the focused check while the owner is reading the queue.
            record("product", "c-hidden", 16, "1")
        result = page(request)
        if request.get("room") == "library" and reads == 1:
            assert len(result["facts"]) == 1 and not result["suggestions"]
            assert "hidden" not in str(result)
        return result

    server = OfficeServer(change_selection)
    thread = Thread(target=server.serve, daemon=True)
    thread.start()
    try:
        subprocess.run(
            ["node", "-e", LIBRARY_FLOW],
            input=server.url,
            text=True,
            timeout=50,
            check=True,
            env={
                k: os.environ[k]
                for k in ("PATH", "HOME", "TMPDIR", "NODE_PATH", "PLAYWRIGHT_BROWSERS_PATH")
                if k in os.environ
            },
        )
        assert reads == 2
    finally:
        server.close()
        thread.join(2)
        page.close()


LIBRARY_FLOW = r"""
const assert=require("node:assert/strict");
const launch=require("node:fs").readFileSync(0,"utf8");
(async()=>{
 const browser=await require("playwright").chromium.launch();
 try {
  const page=await browser.newPage({viewport:{width:360,height:800},reducedMotion:"reduce"});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.setDefaultTimeout(5000);
  await page.route("**/*",route=>{
    if(new URL(route.request().url()).origin!==new URL(launch).origin){
      errors.push("external");return route.abort();
    }
    return route.continue();
  });
  await page.goto(launch);
  await page.waitForSelector("#workspace");
  await page.click("#view-company");
  const checks=page.locator("#resource-checks");
  await checks.waitFor();
  assert.match(await checks.innerText(),/4 sources/);
  assert.doesNotMatch(await page.innerText("#business"),/Private|b-choice|hidden/);
  const old=await page.locator("#review-fact-1").elementHandle();
  await page.selectOption("#business-project","product");
  await page.waitForSelector(".business-team:only-child");
  assert.match(await checks.innerText(),/3 sources/);
  assert.doesNotMatch(await checks.innerText(),/Sales/);
  await old.evaluate(el=>el.click());
  assert.equal(await page.locator("#company-panel[open]").count(),0);
  const version=await page.evaluate(()=>state.revision);
  const first=page.locator("#review-fact-1");
  assert.match(await first.innerText(),/2 days/);
  await first.focus();await page.keyboard.press("Enter");
  await page.waitForSelector("#company-panel[open]");
  assert.match(await page.textContent("#company-content"),/Private b-choice/);
  assert.doesNotMatch(await page.textContent("#company-content"),/hidden/);
  assert.equal(await page.locator("#try-fact:focus").count(),1);
  assert.equal(await page.evaluate(()=>state.revision),version);
  assert.equal(await page.locator("#confirm[open]").count(),0);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.keyboard.press("Escape");
  await page.waitForSelector("#company-panel",{state:"hidden"});
  await first.click();
  await page.waitForFunction(v=>state.revision!==v,version);
  assert.equal(await page.locator("#company-panel[open]").count(),0);
  assert.doesNotMatch(await page.textContent("#company-content"),/Private/);
  await page.waitForFunction(()=>
    document.querySelector("#resource-checks")?.innerText.includes("2 sources"));
  assert.match(await first.innerText(),/3 days/);
  await first.focus();
  await page.evaluate(async()=>{await api({op:"room",room:"analytics"});await refresh();});
  await page.waitForFunction(()=>
    document.querySelector("#resource-checks")?.innerText.includes("1 source"));
  assert.equal(await page.evaluate(()=>document.activeElement.id),"daily-heading");
  await page.keyboard.press("Enter");
  assert.equal(await page.locator("#company-panel[open]").count(),0);
  assert.deepEqual(errors,[]);
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
"""
