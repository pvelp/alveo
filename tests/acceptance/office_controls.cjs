"use strict";
// Chromium cannot automate the native picker. Bind the picker fixture only
// to this disposable CLI's files. The browser never supplies a filesystem path.
const {chromium} = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");

(async () => {
  const folder=process.argv[2], slot=path.join(folder,"request.json");
  const browser=await chromium.launch();
  try {
    const page=await browser.newPage({offline:true,reducedMotion:"reduce"});
    const errors=[];
    page.on("pageerror",error=>errors.push(String(error)));
    page.setDefaultTimeout(6000);
    await page.goto(pathToFileURL(path.join(folder,"office.html")).href);
    assert.deepEqual(errors,[]);
    const assign=page.locator("#control-assign");
    const open=page.locator("#control-open-chat");
    await page.locator(".member").filter({hasText:"Backend"}).click();
    assert.ok(await open.isDisabled());
    const marker=fs.readFileSync(slot,"utf8");
    await page.exposeFunction("readFeed",()=>fs.readFileSync(path.join(folder,"live.office.json"),"utf8"));
    await page.exposeFunction("readSlot",()=>fs.readFileSync(slot,"utf8"));
    await page.exposeFunction("saveSlot",value=>{
      assert.equal(fs.readFileSync(slot,"utf8"),marker);
      assert.equal(JSON.parse(value).selection.role,"backend");
      fs.writeFileSync(slot,value);
    });
    await page.evaluate(()=>{
      window.showOpenFilePicker=async()=>{
        if([0,2].includes(window.pickerCount++))return [{getFile:async()=>new File([await window.readFeed()],"live.office.json")}];
        const paired=window.pickerCount>3;
        return [{
          getFile:async()=>new File([paired?await window.readSlot():"unrelated file"],"request.json"),
          createWritable:async()=>{
            if(!paired)throw Error("Unrelated file");
            let staged;
            return {write:async data=>{staged=data},close:()=>window.saveSlot(staged),abort:async()=>{}};
          }
        }];
      };
      window.pickerCount=0;
    });
    const guide=page.locator("#sessionGuide");
    assert.match(await guide.innerText(),/live\.office\.json/);
    await page.locator("#follow").click();
    await page.getByText("FOLLOWING",{exact:true}).waitFor();
    await open.click();
    await page.getByText(/No confirmation/).waitFor();
    assert.equal(fs.readFileSync(slot,"utf8"),marker);
    assert.ok(await page.locator("#control-review").isDisabled(),"No proposal to review");
    const decision=page.locator("#decisionList button").filter({hasText:"Ready to assign"});
    await decision.press("Enter");
    const preview=page.getByRole("button",{name:"Preview T001 for Backend"});
    assert.ok(await preview.evaluate(el=>document.activeElement===el));
    await preview.press("Enter");
    assert.equal(await page.locator("#ready").inputValue(),"T001");
    assert.ok(await assign.evaluate(el=>document.activeElement===el));
    assert.equal(fs.readFileSync(slot,"utf8"),marker);
    await page.locator("#follow").click();
    assert.ok(await assign.isDisabled() && await open.isDisabled());
    assert.equal(await page.locator("#prompt").inputValue(),"");
    await page.locator("#follow").click();
    await page.getByText("FOLLOWING",{exact:true}).waitFor();
    await preview.press("Enter");
    await assign.click();
    await page.getByText(/Selection saved/).waitFor();
    assert.ok(await assign.isDisabled() && await open.isDisabled());
    assert.deepEqual(errors,[]);
  } finally {await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
