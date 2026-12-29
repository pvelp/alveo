"""Opt-in Chromium journeys through temporary local clients and a disposable Office."""

import os
import subprocess
import sys
from pathlib import Path
from threading import Thread

import pytest
from runtime_clients import ROUTE
from runtime_clients import app as app
from runtime_clients import listener as listener
from runtime_clients import worker as worker

from alveo.bootstrap.universal import workspace
from alveo.ui.office_server import OfficeServer


@pytest.mark.skipif(
    os.getenv("ALVEO_TEST_OFFICE_BROWSER") != "1",
    reason="Requires local Node Playwright and Chromium",
)
@pytest.mark.parametrize(
    "domain,role",
    [
        ("marketplace", "designer"),
        ("video", "video-editor"),
        ("travel", "travel-agent"),
        ("software", "backend"),
    ],
)
def test_live_browser(domain, role, app, listener, worker, monkeypatch):
    from alveo.orchestration.live_office import LiveOffice

    cache = Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache")
    monkeypatch.setenv(
        "PLAYWRIGHT_BROWSERS_PATH",
        os.environ.get("PLAYWRIGHT_BROWSERS_PATH", str(cache / "ms-playwright")),
    )
    monkeypatch.setenv("HOME", str(app.home))
    if domain == "software":
        from alveo.bootstrap.start_environment import default_store

        monkeypatch.syspath_prepend(str(Path(__file__).parent / "integration"))
        from test_team_chat import FEATURE, approve, assign, bind, call, site

        root, _ = site(app.home, spec=True)
        store = default_store(root)
        store.mkdir(mode=0o700)
        paths = root, store
        bind(paths)
        request = assign(paths)
        del request["request"]
        request.update(feature=FEATURE, assigned={"T002": "qa"})
        approve(paths, request)
        snapshot = call(paths)
        files = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    else:
        root = app.home / domain
        root.mkdir()
        request = dict(idea="Trial", domain=domain, roles=[role])
        workspace(root, request, workspace(root, request)["digest"])
    (app.home / "response").write_text("Codex reply")
    receipts = iter(["running", "completed"])

    def receipt():
        status = next(receipts, "completed")
        answer = "OpenBot reply" if status == "completed" else None
        return dict(id="d-42", status=status, answer=answer)

    listener.replies[ROUTE + "/deliveries/d-42"] = (200, receipt)
    prompts = []
    send = type(worker).send

    def track(client, prompt, *args, **kwargs):
        prompts.append(prompt)
        return send(client, prompt, *args, **kwargs)

    monkeypatch.setattr(type(worker), "send", track)
    controller = LiveOffice(root, worker)
    server = OfficeServer(controller)
    thread = Thread(target=server.serve, daemon=True)
    thread.start()
    try:
        subprocess.run(
            ["node", "-e", JOURNEY, role],
            input=server.url,
            text=True,
            timeout=65,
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
    if domain == "software":
        assert snapshot == call(paths)
        assert files == {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    assert not thread.is_alive()
    assert [body["text"] for method, _, body in listener.calls if method == "POST"] == [
        "Review OpenBot"
    ]
    assert prompts == [b"Review Codex"]


JOURNEY = r"""
const assert = require("node:assert/strict");
const launch = require("node:fs").readFileSync(0, "utf8");
const {origin, hash} = new URL(launch);
const role = process.argv[1];
(async () => {
  const browser = await require("playwright").chromium.launch();
  try {
    const page = await browser.newPage({reducedMotion:"reduce", viewport:{width:360,height:800}});
    page.setDefaultTimeout(22000);
    const errors = [];
    const operations = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.origin !== origin || url.href.includes(hash.slice(1))) {
        errors.push("Unexpected request URL");
        return route.abort();
      }
      if (url.pathname === "/api") operations.push(route.request().postDataJSON().op);
      return route.continue();
    });
    const fits = async () => assert.ok(await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth &&
      [...document.querySelectorAll("dialog[open]")].every(d => d.scrollWidth <= d.clientWidth)
    ));
    const approve = async (label, title) => {
      await page.waitForSelector("#confirm[open]");
      assert.equal(await page.textContent("#exact"), title);
      await fits();
      await page.locator("#confirm").getByRole("button", {name:label, exact:true}).click();
      await page.waitForSelector("#confirm", {state:"hidden"});
    };
    await page.goto(launch);
    await page.waitForSelector("#workspace");
    assert.ok(page.url() === origin + "/");
    await fits();
    await page.waitForSelector("#pins button");
    assert.ok(await page.evaluate(() => document.querySelector("#floor")
      .getContext("2d").getImageData(120,120,1,1).data[3] === 255));
    assert.ok(await page.evaluate(() => {
      const picture = floor.toDataURL(), pin = document.querySelector("#pins button");
      pin.focus();
      for (const layer of [floor, bg]) {
        layer.width = layer.width;
        layer.dispatchEvent(new Event("contextrestored"));
        if (floor.toDataURL() !== picture || document.activeElement !== pin ||
            layer.getContext("2d").getImageData(120,120,1,1).data[3] !== 255) return false;
      }
      return true;
    }), "The live office must repaint paused layers without replacing the selected pin");
    const scheme = () => page.evaluate(() =>
      getComputedStyle(document.documentElement).colorScheme);
    assert.equal(await scheme(), "dark");
    const lighting = await page.textContent("#lighting");
    await page.getByRole("button", {name:"Switch to light theme"}).press("Enter");
    assert.equal(await scheme(), "light");
    assert.equal(await page.textContent("#lighting"), lighting);
    await page.reload();
    await page.waitForSelector("#workspace");
    assert.equal(await scheme(), "light");
    await page.getByRole("button", {name:"Switch to dark theme"}).click();
    await page.click("#layout");
    await page.click("#lighting");
    assert.equal(await scheme(), "dark");
    if (role !== "backend") {
      await page.click("#pins button");
      await page.waitForSelector("#detail");
    } else {
      await page.click("#board-toggle");
      const native=page.locator('[data-lane="other"] button').filter({hasText:"T002"});
      assert.equal(await native.getAttribute("draggable"), "false");
      await native.click();
      assert.ok(await page.isHidden("#change"));
      assert.ok(await page.isHidden("#request"));
      await page.click("#board-toggle");
      await page.locator("#roster button").filter({hasText:"backend"}).click();
      assert.equal(await page.inputValue("#role"),role);
      await page.keyboard.press("Escape");
    }
    await fits();
    for (const [provider, name, client] of [
      ["openbot", "OpenBot", "OpenBot Desktop"], ["codex", "Codex", "Codex CLI"]
    ]) {
      const title = "Review " + name;
      await page.click("#new-task");
      assert.equal(await page.locator("#create").evaluate(e => getComputedStyle(e).colorScheme),
        "dark");
      await page.getByLabel("Task title").fill(title);
      await page.getByLabel("Assign to").selectOption(role);
      await fits();
      await page.focus("#review-create");
      await page.keyboard.press("Enter");
      await approve("Create task", title);
      await page.getByRole("heading", {name:title, exact:true}).waitFor();
      await page.click("#change");
      await approve("Start task", title);
      await page.selectOption("#provider", provider);
      if (provider === "openbot") await page.click("#discover");
      await page.click("#review-send");
      await page.waitForSelector("#confirm[open]");
      const review = await page.innerText("#review");
      assert.ok(review.includes(client) && review.includes(role));
      if (provider === "openbot") assert.ok(review.includes("r_1"));
      const reveals = () => operations.filter(op => op === "answer").length;
      const before = reveals();
      await approve("Send once", title);
      await page.waitForSelector("#reveal");
      assert.equal(reveals(), before);
      assert.equal(await page.textContent("#answer"), "");
      await page.click("#reveal");
      await page.waitForSelector("#reply");
      assert.equal(await page.textContent("#answer"), name + " reply");
      assert.equal(reveals(), before + 1);
      await fits();
      await page.reload();
      await page.locator("#tasks button").filter({hasText:title}).click();
      await page.waitForSelector("#reveal");
      assert.equal(await page.textContent("#answer"), "");
      assert.ok(await page.isHidden("#review-send"));
      assert.equal(reveals(), before + 1);
      await page.click("#change");
      await approve("Pause task", title);
      await page.locator('#status[data-status="paused"]').waitFor();
    }
    assert.equal(operations.filter(op => op === "confirm").length, 8);
    await page.click("#change");
    await approve("Start task", "Review Codex");
    await page.locator('#status[data-status="active"]').waitFor();
    assert.ok(await page.isHidden("#decision"));
    await page.click("#reveal");
    await page.fill("#feedback","Cite the date");
    await page.click("#return");
    await page.waitForSelector("#confirm[open]");
    assert.match(await page.textContent("#exact"),/Cite the date/);
    await page.keyboard.press("Escape");
    await page.click("#accept");
    await approve("Accept draft","Review Codex");
    await page.locator('#status[data-status="done"]').waitFor();
    assert.ok(await page.isHidden("#change"));
    assert.ok(await page.evaluate(() => {
      if (!state || expired) return false;
      deadline = Date.now() - 1;
      floor.dispatchEvent(new Event("contextrestored"));
      if (!expired || state || !document.querySelector("#workspace").hidden) return false;
      bg.dispatchEvent(new Event("contextrestored"));
      return document.querySelector("#workspace").hidden &&
        floor.getContext("2d").getImageData(120,120,1,1).data[3] === 0;
    }), "Restoring graphics cannot bring back an expired session");
    assert.deepEqual(errors, []);
  } finally { await browser.close(); }
})().catch(error => {
  console.error(String(error).replaceAll(hash.slice(1), "[session]"));
  process.exitCode = 1;
});
"""
