"""Operations journey in a temporary local Office without external connections."""

import os
import subprocess
import sys
from pathlib import Path
from threading import Thread

import pytest

from alveo.bootstrap.universal import workspace
from alveo.orchestration.live_office import LiveOffice
from alveo.ui.office_server import OfficeServer


@pytest.mark.skipif(os.getenv("ALVEO_TEST_OFFICE_BROWSER") != "1", reason="Needs local Chromium")
@pytest.mark.parametrize(
    "journey",
    [
        "operations",
        "activity",
        "coordination",
        "stages",
        "handoff",
        "handoff-motion",
        "handoff-disconnected",
        "handoff-paused",
        "experiment",
        "component",
        "company",
        "intelligence",
    ],
)
def test_operations_browser(tmp_path, monkeypatch, journey):
    from datetime import datetime

    from alveo.orchestration import operation_cycle

    monkeypatch.setattr(
        operation_cycle, "_now", lambda: datetime.fromisoformat("2026-03-05T08:03:00Z")
    )
    cache = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache")
    monkeypatch.setenv(
        "PLAYWRIGHT_BROWSERS_PATH",
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(cache / "ms-playwright")),
    )
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "local"
    root.mkdir()
    req = dict(idea="Travel agency", domain="travel")
    workspace(root, req, workspace(root, req)["digest"])
    controller = LiveOffice(root)
    if journey == "intelligence":
        from test_office_operations import commit

        commit(
            controller,
            "mission",
            id="quotes",
            role="travel-agent",
            project="sales",
            title="Quote time",
            hypothesis="A template helps",
            deadline="2099-12-31",
            baseline="12",
            target="4",
        )
        commit(
            controller,
            "measure",
            id="quotes",
            sample="today",
            value="10",
            source="Tally",
            minutes="",
        )
    if journey == "coordination":
        from test_office_operations import save

        save(root, action="decision", id="scope", task="first", question="Include train fares?")
    if journey == "experiment":
        from test_office_operations import commit, save
        from test_operations_bounds import bind

        person = controller(dict(op="state"))["employees"][0]
        role = person["role"]
        bound = bind(root, person["id"], role, 1)
        observed = dict(id=bound["chat_bindings"][role]["thread"], cwd=str(root), title="Demo")
        commit(
            controller,
            "mission",
            id="tours",
            role=role,
            project="sales",
            title="Increase bookings",
            hypothesis="Bundled fees help",
            deadline="2099-12-31",
            baseline="10",
            target="20",
        )
        for sample, value in (("initial", "12"), ("again", "15")):
            commit(
                controller,
                "measure",
                id="tours",
                sample=sample,
                source="Tally",
                minutes="10",
                value=value,
            )
            task = commit(controller, "experiment", id="tours")
            if sample == "initial":
                commit(controller, "start", task=task)
                commit(controller, "send", task=task, provider="chat")
                row = save(root, action="office-claim-chat", task=task, thread=observed)["drafts"][
                    task
                ]
                save(
                    root,
                    action="office-report-chat",
                    task=task,
                    thread=observed,
                    correlation=row["correlation"],
                    answer="Private test result",
                )
                controller(dict(op="answer", task=task))
                commit(controller, "accept", task=task)
    if journey == "stages" or journey.startswith("handoff"):
        from test_office_operations import commit
        from test_operations_bounds import bind

        for index, person in enumerate(controller(dict(op="state"))["employees"], 1):
            bound = bind(root, person["id"], person["role"], index)
        commit(controller, "goal", title="Review tour options", due="2032-01-02")
        if journey.startswith("handoff"):
            from test_office_operations import save

            first_wave = [t for t in controller(dict(op="state"))["tasks"] if t.get("wave") == 1]
            commit(controller, "stage", task=first_wave[0]["id"])
            for index, task in enumerate(first_wave):
                tid = task["id"]
                observed = dict(
                    id=bound["chat_bindings"][task["role"]]["thread"],
                    cwd=str(root),
                    title="Example",
                )
                request = dict(task=tid, thread=observed)
                row = save(root, action="office-claim-chat", **request)["drafts"][tid]
                save(
                    root,
                    action="office-report-chat",
                    **request,
                    correlation=row["correlation"],
                    answer=f"Private reply {index}",
                )
                controller(dict(op="answer", task=tid))
                commit(controller, "accept", task=tid)
            commit(controller, "stage-pause", task=first_wave[0]["id"])
    if journey == "component":
        from test_office_activity import register
        from test_office_component import accept
        from test_office_operations import commit

        register(root)
        accept(root)
        commit(controller, "create", role="travel-agent", project="sales", title="Review terms")
    if journey == "activity":
        from test_office_activity import register
        from test_office_operations import commit
        from test_operations_bounds import answered_chat

        tid = answered_chat(root, controller, "Compare offers")
        controller(dict(op="answer", task=tid))
        commit(controller, "accept", task=tid)
        register(root)
    server = OfficeServer(controller)
    thread = Thread(target=server.serve, daemon=True)
    thread.start()
    try:
        subprocess.run(
            ["node", "-e", FLOW, journey],
            input=server.url,
            text=True,
            timeout=60,
            check=True,
            env={
                key: os.environ[key]
                for key in ("HOME", "PATH", "NODE_PATH", "PLAYWRIGHT_BROWSERS_PATH", "TMPDIR")
                if key in os.environ
            },
        )
    finally:
        server.close()
        thread.join(2)
        controller.close()


FLOW = r"""
const assert = require("node:assert/strict");
const launch = require("node:fs").readFileSync(0, "utf8");
const {origin,hash}=new URL(launch);
(async()=>{
 const browser=await require("playwright").chromium.launch();
 try {
  const journey=process.argv[1];
  const motion=journey.startsWith("handoff-")?"no-preference":"reduce";
  const page=await browser.newPage({reducedMotion:motion,viewport:{width:1280,height:940}});
  const errors=[];
  page.on("pageerror", e=>errors.push(e.message));
  page.setDefaultTimeout(5000);
  await page.route("**/*",route=>{
    if(new URL(route.request().url()).origin!==origin) {
      errors.push("unexpected host");return route.abort();
    }
    return route.continue();
  });
  const click=s=>page.click("#"+s);
  const approve=async text=>{
    await page.waitForSelector("#confirm[open]").catch(async e=>{
        console.error("step",text,errors,await page.locator(".error,#notice").allTextContents());
        throw e;
    });
    assert.ok((await page.textContent("#exact")).includes(text));
    // The browser queues the close event. Inspect the first hidden DOM snapshot.
    await page.evaluate(()=>{
      const dialog=document.querySelector("#confirm");
      window.reviewCleared=false;
      const observer=new MutationObserver(()=>{
        if(dialog.open)return;
        observer.disconnect();
        window.reviewCleared=!dialog.querySelector("#exact").textContent &&
          !dialog.querySelector("#review").childElementCount;
      });
      observer.observe(dialog,{attributes:true,attributeFilter:["open"]});
    });
    await click("approve");
    await page.waitForSelector("#confirm",{state:"hidden"});
    assert.equal(await page.evaluate(()=>window.reviewCleared),true,"Review retained details");
  };
  await page.goto(launch);
  await page.waitForSelector("#workspace");
  if(journey==="intelligence"){
    await page.setViewportSize({width:360,height:800});
    await page.focus("#room-analytics"); await page.keyboard.press("Enter");
    await page.waitForSelector("#operating-brief");
    assert.equal(await page.locator("#company-content b").count(),0);
    assert.ok((await page.textContent("#signals")).includes("target 4"));
    await click("map-toggle");
    await page.selectOption("#map-node",{index:1});
    assert.ok((await page.textContent("#map-links")).length>0);
    await click("history-toggle");
    assert.ok((await page.textContent("#recorded")).includes("unverified"));
    await page.selectOption("#comparison",{index:1});
    const first=await page.textContent("#simulation");
    await page.selectOption("#comparison",{index:2});
    assert.notEqual(await page.textContent("#simulation"),first);
    assert.ok(!(await page.textContent("#recorded")).includes("Conditional"));
    assert.ok(await page.evaluate(()=>document.getElementById("company-panel").scrollWidth<=
      document.getElementById("company-panel").clientWidth));
    await click("team-toggle");await click("recommend-0");await approve("travel-analyst");
    await click("room-analytics");
    await click("review-operating-plan");await approve("quotes");
    await click("room-analytics");
    await page.waitForSelector("#operating-brief");
    assert.equal(await page.locator("#review-operating-plan").count(),0);
    assert.ok((await page.textContent("#recorded")).includes("Experiment 1"));
    await page.keyboard.press("Escape");
    assert.deepEqual(errors,[]);
    return;
  }
  if(process.argv[1]==="company"){
    const input=async (name,v)=>page.fill("#company-"+name,v);
    const select=async (name,v)=>page.selectOption("#company-"+name,v);
    const review=async text=>{
      await click("company-submit"); await approve(text);
      await page.waitForSelector("#company-panel",{state:"hidden"});
    };
    await page.setViewportSize({width:360,height:800});
    await page.focus("#room-library"); await page.keyboard.press("Enter");
    await input("id","terms");await input("title","Supplier changed terms");
    await input("source","Operator memo");await input("expires","2099-12-31");
    await review("terms v1");
    await click("room-library");
    await page.locator("#company-content").filter({hasText:"Supplier changed terms"}).waitFor();
    await click("try-fact-choice");
    await input("id","price");await input("field","Price");
    await input("source","Old sheet");await input("second","New sheet");
    await input("excerpt","Price: 890 EUR\nDetails: hidden");
    await input("alternative","Price: 950 EUR");
    await input("expires","2099-12-31");
    assert.equal(await page.inputValue("#company-choice"),"");
    await select("choice","second");
    await review("Conflicting values");
    await click("room-library");
    await page.locator("#company-content").filter({hasText:"950 EUR"}).waitFor();
    assert.ok(!(await page.textContent("#company-content")).includes("890 EUR"));
    await page.keyboard.press("Escape");
    await click("room-training");
    await input("id","quotes");await input("example","Price: 40 USD; Expiry: Friday");
    await review("quotes");
    await click("room-training");await click("try-practice");
    await input("expected","Price: 60 USD; Expiry: Monday");
    await input("baseline","Price: 60 USD");
    await input("candidate","Price: 60 USD; Expiry: Monday");
    await review("3/3");
    await click("room-training");
    await page.locator("#company-content").filter({hasText:"Cases: 1"}).waitFor();
    await page.keyboard.press("Escape");
    await click("room-analytics");
    await input("id","trips");await input("title","Increase enquiries");
    await select("project","sales");await select("role","travel-agent");
    await input("baseline","10");await input("target","20");await input("deadline","2099-12-31");
    await input("hypothesis","A new brochure helps");
    await review("Increase enquiries");
    await click("room-analytics");await click("try-measure");
    await input("sample","sample-1");await input("value","15");
    await input("source","Office tally");await input("minutes","30");
    await review("15");
    await click("room-analytics");
    await page.locator("#company-content").filter({hasText:"50%"}).waitFor();
    assert.ok((await page.textContent("#company-content")).includes("Office tally"));
    await click("try-experiment");
    await review("brochure");
    assert.ok(!(await page.textContent("#tasks")).includes("undefined"));
    await click("room-meeting");await input("id","launch");await input("title","Plan launch");
    for (const role of ["travel-agent","marketer"])
      await page.check('#company-form input[value="'+role+'"]');
    await review("Plan launch");
    await click("room-work");
    await page.locator("#company-content").filter({hasText:"travel-agent"}).waitFor();
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth &&
       document.getElementById("company-panel").scrollWidth<=document.getElementById("company-panel").clientWidth));
    await page.keyboard.press("Escape");
    assert.ok(!(await page.content()).includes("Price: 60 USD"));
    await page.setViewportSize({width:1280,height:940});
    await page.dragAndDrop("#roster button[draggable=true]","#room-meeting");
    await page.waitForSelector("#company-form input:checked");
    await page.keyboard.press("Escape");
    await click("room-library");
    await input("id","private");await input("title","A private detail");
    await input("source","Operator memo");await input("expires","2099-12-31");
    await click("company-submit");await page.waitForSelector("#confirm[open]");
    await page.route("**/*",route=>route.abort());
    await page.waitForSelector("#company-panel",{state:"hidden"});
    assert.ok(!(await page.content()).includes("A private detail"));
    assert.ok(!(await page.locator("#confirm").isVisible()));
    assert.deepEqual(errors,[]);
    return;
  }
  if(process.argv[1]==="component"){
    await page.locator("#tasks button").filter({hasText:"Review terms"}).click();
    await click("documents");
    await page.waitForSelector("#document-options option",{state:"attached"});
    assert.ok(!(await page.content()).includes("Private terms"));
    await click("attach-text");
    await approve("Private terms 350");
    await page.waitForSelector("#document-attached");
    assert.ok(!(await page.content()).includes("Private terms"));
    assert.deepEqual(errors,[]);
    return;
  }
  if(journey==="experiment"){
    const trials=page.locator("#tasks button").filter({hasText:"Increase bookings"});
    await trials.first().click();
    assert.ok(!await page.locator("#reference").isVisible());
    await trials.last().click();
    assert.ok(await page.locator("#reference").isVisible(),"Missing experiment handoff");
    for (const id of ["stage","stage-pause","stage-resume"]){
      assert.ok(!await page.locator("#"+id).isVisible());
    }
    await click("handoff");
    await approve("Private test result");
    await page.locator("#stage-info").filter({hasText:"Selected reply attached"}).waitFor();
    assert.equal(await page.locator("#notice canvas").count(),0);
    assert.ok(!(await page.content()).includes("Private test result"));
    assert.deepEqual(errors,[]);
    return;
  }
  if(journey.startsWith("handoff")){
    const moving=journey==="handoff-motion";
    if(journey==="handoff-paused")await click("motion");
    const index=moving?1:0;
    await page.locator("#tasks button").filter({hasText:"Wave 2"}).nth(index).click();
    await page.selectOption("#source-task",{index});
    assert.ok(!(await page.content()).includes("Private reply"));
    await click("handoff");
    await page.waitForSelector("#confirm[open]");
    assert.ok(!(await page.textContent("#exact")).includes("Private reply "+(1-index)));
    if (journey==="handoff-disconnected"){
      assert.ok((await page.textContent("#exact")).includes("Private reply"));
      await page.route("**/*",route=>route.abort());
      await page.waitForSelector("#confirm",{state:"hidden"});
      await page.waitForFunction(()=>!document.getElementById("exact").textContent);
      assert.ok(!(await page.content()).includes("Private reply"));
      assert.deepEqual(errors,[]);
      return;
    }
    const cue=page.locator("#notice[role=status] canvas");
    assert.equal(await cue.count(),0);
    await page.keyboard.press("Escape");
    await page.waitForSelector("#confirm",{state:"hidden"});
    assert.equal(await cue.count(),0);
    await click("handoff");
    await approve("Private reply "+index);
    await page.locator("#stage-info").filter({hasText:"Selected reply attached"}).waitFor();
    const status=await page.textContent("#notice");
    assert.ok(status.includes(moving?"sales-manager":"travel-agent"),status);
    assert.ok(status.includes(moving?"designer":"marketer"),status);
    assert.match(status,/local/i);
    const image=()=>cue.evaluate(c=>c.toDataURL());
    const start=await image();
    if(moving){
      await page.waitForFunction(a=>document.querySelector("#notice canvas").toDataURL()!==a,start);
      await click("layout");
      await page.emulateMedia({reducedMotion:"reduce"});
      await page.locator("#motion").filter({hasText:"Play animation"}).waitFor();
    }
    const still=await image();
    await page.waitForTimeout(200);
    assert.equal(still,await image());
    if(!moving)assert.equal(start,still);
    assert.ok(!(await page.content()).includes("Private reply"));
    await click("stage-resume");
    await approve("Private reply "+index);
    assert.equal(await cue.count(),0);
    assert.deepEqual(errors,[]);
    return;
  }
  if(process.argv[1]==="stages"){
    await page.locator("#tasks button").filter({hasText:"Review tour options"}).first().click();
    await click("stage");
    await approve("Wave 2");
    await click("stage-pause");
    await approve("Pause all waves");
    await click("stage-resume");
    await approve("Review tour options");
    await page.locator("#stage-info").filter({hasText:"waiting"}).waitFor();
    assert.deepEqual(errors,[]);
    return;
  }
  if(process.argv[1]==="coordination"){
    await page.setViewportSize({width:360,height:800});
    await click("decisions");
    await page.click('#inbox [data-action="open"]');
    await page.waitForSelector("#detail");
    await click("decisions");
    await page.click('#inbox [data-action="approve"]');
    await approve("Include train fares?");
    await click("workflows");
    await page.fill("#rule-title","Compare weekend offers");
    await page.fill("#rule-condition","weekend");
    await click("rule-create");
    await approve("Compare weekend offers");
    for (const action of ["rule-pause","rule-resume"]){
      await click("workflows");
      await page.click('#rules [data-action="'+action+'"]');
      await approve("Compare weekend offers");
    }
    await click("workflows");
    await page.fill("#event-id","offer-42");
    await page.fill("#event-text","Weekend train fares");
    await click("rule-event");
    await approve("Compare weekend offers");
    await page.locator("#tasks button").filter({hasText:"Compare weekend offers"}).waitFor();
    await click("team-builder");
    await page.fill("#brief","Edit video and add sound design");
    await click("advice");
    await page.waitForSelector("#recommendations li");
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await click("staff");
    await approve("video");
    assert.deepEqual(errors,[]);
    return;
  }
  if(process.argv[1]==="activity"){
    await page.setViewportSize({width:360,height:800});
    assert.equal(await page.inputValue("#project-filter"),"");
    await click("activity");
    await page.waitForSelector("#activity-panel[open]");
    await page.keyboard.press("Escape");
    assert.equal(await page.inputValue("#project-filter"),"");
    await click("activity");
    await page.locator("#messages").filter({hasText:"Compare offers"}).waitFor();
    assert.ok(!(await page.content()).includes("Previous chat reply"));
    assert.ok(!(await page.content()).includes("private-photo"));
    await page.locator("#messages button").first().click();
    await page.locator("#evidence").filter({hasText:"Previous chat reply"}).waitFor();
    await page.locator("#files button").first().click();
    await page.waitForFunction(()=>document.querySelector("#evidence img")?.naturalWidth===1);
    assert.ok(!(await page.content()).includes("Previous chat reply"));
    await page.selectOption("#activity-employee",{index:2});
    await page.locator("#files").filter({hasText:"No current files here."}).waitFor();
    await page.locator("#messages").filter({hasText:"No Office requests here."}).waitFor();
    assert.ok(!await page.locator("#evidence img").count());
    assert.equal(await page.inputValue("#project-filter"),"");
    assert.ok(!(await page.textContent("#messages")).includes("Compare offers"));
    await page.selectOption("#activity-employee","");
    await page.waitForSelector("#files button");
    await page.selectOption("#activity-project","marketing");
    await page.locator("#files").filter({hasText:"No current files here."}).waitFor();
    await page.locator("#messages").filter({hasText:"No Office requests here."}).waitFor();
    assert.ok(!(await page.textContent("#messages")).includes("Compare offers"));
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await page.keyboard.press("Escape");
    assert.equal(await page.inputValue("#project-filter"),"marketing");
    await page.waitForFunction(()=>document.querySelector("#messages").textContent==="");
    await click("activity");
    await page.selectOption("#activity-project","");
    await page.locator("#files").filter({hasText:"No current files"}).waitFor();
    assert.equal(await page.inputValue("#project-filter"),"marketing");
    await page.selectOption("#activity-project","sales");
    await page.waitForSelector("#files button");
    await page.selectOption("#activity-employee",{index:2});
    await click("activity-create");
    assert.equal(await page.inputValue("#project"),"sales");
    assert.equal(await page.inputValue("#role"),"travel-agent");
    await page.keyboard.press("Escape");
    await click("activity");
    await page.waitForSelector("#activity-panel[open]");
    let started, release;
    const pending = new Promise(r=>started=r);
    const hold = new Promise(r=>release=r);
    await page.route("**/api", async route=>{
      const body=route.request().postDataJSON();
      if(body.op==="activity" && body.project==="") {
        started();
        await hold;
      }
      return route.fallback();
    });
    await page.selectOption("#activity-project","");
    await pending;
    await page.evaluate(()=>{
      Object.defineProperty(document,"hidden",{value:true,configurable:true});
      document.dispatchEvent(new Event("visibilitychange"));
      delete document.hidden;
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await page.waitForSelector("#activity-panel",{state:"hidden"});
    await page.waitForFunction(()=>document.querySelector("#activity-project").options.length===0);
    await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
    release();
    await page.waitForFunction(()=>!document.querySelector("#workspace").inert);
    assert.equal(await page.textContent("#files"),"");
    assert.deepEqual(errors,[]);
    return;
  }
  await click("new-goal");
  await page.fill("#goal-title","Launch Bali trips");
  await page.fill("#due","2020-03-05");
  await click("goal-preview");
  await approve("Bali");
  await page.locator("#counts").filter({hasText:"5 overdue"}).waitFor();
  await click("board-toggle");
  await page.waitForSelector("#board button[draggable=true]");
  await page.locator("#board button").filter({hasText:"Bali"}).first().waitFor();
  await page.locator("#board").scrollIntoViewIfNeeded();
  const card=await page.locator("#board button[draggable=true]").filter({hasText:"Bali"})
    .first().boundingBox();
  const lane=await page.locator('[data-lane="active"]').boundingBox();
  await page.mouse.move(card.x+12,card.y+14);
  await page.mouse.down();
  await page.mouse.move(lane.x+33,lane.y+40,{steps:10});
  await page.mouse.up();
  await approve("Bali");
  await page.waitForSelector('[data-lane="active"] button');
  await page.locator('[data-lane="active"] button').first().press("Enter");
  await page.locator("#change").press("Enter");
  await approve("Bali");
  await page.waitForSelector('[data-lane="paused"] button');
  await click("profiles");
  await page.waitForSelector("#profile-name:not(:empty)");
  await page.fill("#memo","Use UTC");
  await click("save-memo");
  await approve("Use UTC");
  await click("profiles");
  await page.waitForSelector("#notes li");
  await page.keyboard.press("Escape");
  await click("library");
  await page.selectOption("#sector","security");
  await page.locator("#guides li").filter({hasText:"Sensitive flows"}).waitFor();
  await page.keyboard.press("Escape");
  await click("routines");
  await page.selectOption("#preset",{index:5});
  assert.equal(await page.inputValue("#repeat-role"),"coordinator");
  await page.selectOption("#preset",{index:1});
  await page.fill("#start-date","2026-03-05");
  await page.fill("#zone","UTC");
  await page.selectOption("#automation","auto");
  await click("schedule");
  await approve("offers");
  await click("routines");
  await page.waitForSelector("#cycles li");
  await page.keyboard.press("Escape");
  await click("refresh");
  await page.locator("#board button").filter({hasText:"Verify supplier offers"}).waitFor();
  await page.setViewportSize({width:360,height:800});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.deepEqual(errors,[]);
 } finally {await browser.close();}
})().catch(err=>{console.error(String(err).replaceAll(hash.slice(1),"[session]"));process.exitCode=1;});
"""
