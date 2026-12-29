"use strict";
const assert = require("node:assert/strict");
const {spawnSync} = require("node:child_process");
const {endpoints,cli} = JSON.parse(require("node:fs").readFileSync(0,"utf8"));
let checkpoint = "launch";

function chat(work, digest, stale = false) {
  const cmd = ["start","--chat"];
  if (digest) cmd.push("--approve-plan", digest);
  const out = spawnSync(cli, cmd, {
    input: JSON.stringify({work}), encoding:"utf8", timeout:30000,
    env:{HOME:process.env.HOME, TMPDIR:process.env.TMPDIR, PATH:process.env.PATH,
      LANG:"en_US.UTF-8", NO_COLOR:"1", UV_OFFLINE:"1"}
  });
  assert.equal(out.status, stale ? 2 : 0);
  if (stale) {
    assert.equal(out.stderr.trim(), "Workspace preview changed. Review it again.");
    assert.equal(out.stdout, "");
    return;
  }
  return JSON.parse(out.stdout);
}

async function propose(page, title, drag) {
  if (drag) {
    await page.dragAndDrop("#roster button[draggable=true]", "#room-meeting");
    await page.locator("#company-form input:checked").waitFor();
    assert.equal(await page.locator("#company-form input:checked").count(), 1);
  } else {
    await page.focus("#room-meeting");
    await page.keyboard.press("Enter");
  }
  await page.fill("#company-id", "retro");
  await page.fill("#company-title", title);
  const selected = ["sales-manager","marketer"];
  for (const box of await page.locator("#company-form input[type=checkbox]").all())
    await box.setChecked(selected.includes(await box.inputValue()));
  await page.click("#company-submit");
  await page.waitForSelector("#confirm[open]");
  const text = await page.textContent("#exact");
  for (const expected of [title, ...selected]) assert.ok(text.includes(expected));
}

async function room(page, expected) {
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await page.click("#room-meeting");
  const rows = page.locator("#company-content article");
  await page.locator("#company-content article").nth(expected.length-1).waitFor();
  assert.equal(await rows.count(), expected.length);
  const actual = await rows.evaluateAll(items => items.map(row => [
      row.querySelector("strong").textContent, row.querySelector("p").textContent]));
  const wanted = expected.map(row => [row.meeting, row.role+" · "+row.status]);
  assert.deepEqual(actual.sort(), wanted.sort());
  await page.keyboard.press("Escape");
}

async function verify() {
  const browser = await require("playwright").chromium.launch();
  try {
    let bad = 0;
    const pages = [];
    for (const target of endpoints) {
      const page = await browser.newPage({reducedMotion:"reduce",viewport:{width:1366,height:900}});
      page.setDefaultTimeout(15500);
      page.on("pageerror", () => {bad++;});
      await page.route("**/*", route => {
        if (new URL(route.request().url()).origin === new URL(target).origin)
          return route.continue();
        bad++;
        return route.abort();
      });
      await page.goto(target);
      await page.waitForSelector("#workspace");
      pages.push(page);
    }
    if (pages.length === 1) {
      checkpoint = "new Office process after restart";
      const restored = chat({action:"company-view",room:"meeting"});
      assert.equal(restored.count, 2);
      assert.equal(restored.assignments.length, 4);
      await room(pages[0],restored.assignments);
      assert.equal(bad,0);
      console.log("New Office process passed");
      return;
    }
    assert.equal(pages.length, 2);
    const [a,b] = pages;
    checkpoint = "competing previews";
    const view = {action:"company-view",room:"meeting"};
    const other = {action:"company-work",command:"meeting",id:"follow",title:"Review the follow-up",
      attendees:"travel-agent,editor"};
    const old = chat(other);
    assert.equal(old.state, "preview");
    await Promise.all([propose(a,"Review quote timing",true),propose(b,"Discarded title",false)]);
    assert.equal(chat(view).count, 0);
    checkpoint = "first confirmation";
    await a.click("#approve");
    await a.waitForSelector("#confirm",{state:"hidden"});
    checkpoint = "automatic invalidation";
    await b.waitForFunction(() => {
      const dialog = document.querySelector("#confirm");
      if (dialog.open)
        return document.querySelector("#approve").disabled &&
          dialog.querySelector(".error").textContent ===
            "The workspace changed. Cancel and review again.";
      return !document.querySelector("#company-panel").open &&
        !document.querySelector("#exact").textContent &&
        document.querySelector("#notice").textContent ===
          "Workspace updated. Reopen the panel to review the latest information.";
    });
    checkpoint = "chat rejects stale approval";
    chat(other,old.digest,true);
    const first = chat(view);
    assert.equal(first.count, 1);
    assert.equal(first.assignments.length, 2);
    checkpoint = "two rooms after first confirmation";
    for (const page of pages) await room(page,first.assignments);
    const fresh = chat(other);
    assert.notEqual(fresh.digest, old.digest);
    checkpoint = "chat confirmation";
    assert.equal(chat(other,fresh.digest).state, "saved");
    const final = chat(view);
    assert.equal(final.assignments.length, 4);
    checkpoint = "browser update after chat confirmation";
    for (const page of pages) {
      await page.waitForFunction(() =>
        [...document.querySelectorAll("#roster button small")].filter(
          row => row.textContent.includes("Meeting prep")).length === 4);
      await room(page,final.assignments);
      assert.ok(!(await page.content()).includes("Discarded title"));
    }
    assert.equal(bad,0);
    console.log("Chromium",browser.version(),"passed");
  } finally { await browser.close(); }
}

verify().catch(error => {
  // Never emit the private launch address, browser content or CLI output.
  console.error("Meeting check failed at",checkpoint,error.name,
    error.stack.split("\n").filter(l=>l.includes("multi_client.cjs:")).map(l=>l.match(/:\d+:\d+/)?.[0]));
  process.exitCode = 1;
});
