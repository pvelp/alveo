"use strict";
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

async function check(browser, width) {
  const page = await browser.newPage({
    viewport: { width, height: 900 }, reducedMotion: "reduce", offline: true
  });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", req => {
    if (req.url() !== process.argv[2]) errors.push(req.url());
  });
  await page.goto(process.argv[2]);
  assert.deepEqual(errors, []);
  assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  page.setDefaultTimeout(4000);
  const frame = () => page.locator("#floor").evaluate(e => e.toDataURL());
  const before = await frame();
  await page.waitForTimeout(200);
  assert.equal(before, await frame());
  await page.locator("#cat").press("Enter");
  assert.notEqual(before, await frame());
  await page.locator("#cat").press("Enter");
  assert.equal(before, await frame());
  const lighting = page.locator("#lighting");
  await lighting.press("Enter");
  assert.notEqual(before, await frame());
  await lighting.press("Enter");
  assert.equal(before, await frame());
  await page.locator("#tasks").press("Enter");
  assert.equal(await page.locator("#lanes").isVisible(), true);
  assert.equal(await page.locator(".ticket").count(), 5);
  assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  await page.locator(".ticket").filter({hasText:"T018"}).press("Enter");
  assert.match(await page.locator("#focus").textContent(), /Frontend/);
  assert.equal(await page.locator("#floor").isVisible(), true);
  await page.locator(".member").first().press("Enter");
  await page.locator("#pause").click();
  await page.waitForTimeout(600);
  assert.notEqual(before, await frame());
  await page.locator("#pause").click();
  await page.locator(".pin").nth(1).press("Enter");
  assert.match(await page.locator("#focus").textContent(), /Frontend/);
  await page.locator("#names").click();
  assert.equal(await page.locator(".pin span").first().isVisible(), false);
  await page.locator("#next").click();
  assert.match(await page.locator("#focus").textContent(), /Architect/);
  await page.locator(".entry").first().click();
  assert.match(await page.locator("#focus").textContent(), /Designer/);

  // The platform dialog is outside the browser DOM. Supply only the selected
  // File via a controlled picker. Exercise the real read, parser and refresh.
  await page.evaluate(() => {
    if (typeof window.showOpenFilePicker !== "function") throw Error("No picker");
    const input = document.createElement("input");
    input.type = "file";
    document.body.append(input);
    window.showOpenFilePicker = async () => [{ getFile: async () => input.files[0] }];
  });
  const copy = await page.evaluate(() => JSON.parse(JSON.stringify(board)));
  copy.people[3].state = "applied";
  async function put(session) {
    await page.locator("input").setInputFiles({
      name: "test.office.json", mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify({ ...copy, session }))
    });
  }
  await put("synthetic");
  await page.locator("#follow").click();
  await page.getByText("FOLLOWING", { exact: true }).waitFor({ timeout: 5000 });
  assert.match(await page.locator("#focus").textContent(), /Patch applied/);
  await put("unrelated");
  await page.getByText("JOURNAL SNAPSHOT", { exact: true }).waitFor({ timeout: 6000 });
  assert.deepEqual(errors, []);
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [1400, 390]) await check(browser, width);
  } finally {
    await browser.close();
  }
})();
