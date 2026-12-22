"use strict";
const assert = require("node:assert/strict");
const {chromium} = require("playwright");

(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({viewport: {width: 360, height: 740}, offline: true});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.goto(process.argv[2]);
    await page.getByRole("button", {name: "Efficiency", exact: true}).press("Enter");
    const panel = page.locator("#efficiency");
    const [direct, balanced] = await panel.locator("article").allInnerTexts();
    assert.match(direct, /0 of 3 accepted/);
    assert.match(direct, /First confirmed action.*unknown/i);
    assert.match(direct, /First-pass acceptance.*unknown/i);
    assert.match(direct, /Human time per acceptance.*unknown/i);
    assert.match(balanced, /First useful reply.*12.5 ms.*2 of 3/);
    assert.match(balanced, /First confirmed action.*40 ms.*2 of 3/);
    assert.match(balanced, /First-pass acceptance.*1 of 2.*1 unknown/);
    assert.match(balanced, /Human time per acceptance.*42.5 ms/);
    assert.match(balanced, /13 of 18 checks passed/);
    assert.match(balanced, /1 timeout/);
    assert.match(balanced, /2 corrections/);
    assert.match(balanced, /Operator activity.*1 of 3 attempts tracked/);
    assert.match(balanced, /Setup.*5 ms active of 10 ms.*1 intervention/);
    assert.match(balanced, /Delivery.*20 ms active.*1 intervention/);
    assert.match(balanced, /Recorded waiting.*33 ms/);
    assert.doesNotMatch(direct, /Operator activity/);
    assert.match(await panel.innerText(), /Direct had fewer acceptances/);
    assert.match(await panel.innerText(), /Balanced had more defects/);
    assert.doesNotMatch(await panel.innerText(), /Infinity|NaN|undefined|savings|faster/i);
    assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
