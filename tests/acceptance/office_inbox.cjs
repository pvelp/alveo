"use strict";
const {chromium} = require("playwright");
const assert = require("node:assert/strict");

async function check(browser,width){
  const page=await browser.newPage({offline:true,reducedMotion:"reduce",hasTouch:true,viewport:{width,height:820}});
  const errors=[];
  page.on("pageerror",error=>errors.push(String(error)));
  page.setDefaultTimeout(3000);
  await page.goto(process.argv[2]);
  const inbox=page.getByRole("region",{name:"Needs you"});
  assert.ok(await inbox.isVisible(),"Owner decisions are visible before opening a dashboard");
  const rows=inbox.locator("#decisionList button");
  assert.equal(await rows.count(),3,"Context and stale work for one blocker stay together");
  assert.match(await rows.nth(0).innerText(),/Architect.*T021.*receipt/is);
  assert.match(await rows.nth(1).innerText(),/Backend.*T020.*Recheck the current task/s);
  assert.match(await rows.nth(2).innerText(),/QA.*T016.*combined patch/s);
  assert.match(await inbox.innerText(),/2 working/i);
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  if(width<600) await rows.first().tap();
  else await rows.first().press("Enter");
  const profile=page.locator("#focus");
  assert.match(await profile.innerText(),/Architect.*T021.*receipt/is);
  assert.ok(await profile.evaluate(el=>document.activeElement===el));
  assert.ok(await page.locator("#chat").isDisabled());
  await page.getByRole("button",{name:"Back to inbox"}).press("Enter");
  assert.ok(await rows.first().evaluate(el=>document.activeElement===el));
  const select=async data=>page.locator("#snapshot").setInputFiles({
    name:"other.office.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(data))
  });
  const other={demo:false,people:[],history:[],work:[],decisions:[]};
  await select(other);
  await page.getByText("IMPORTED SNAPSHOT",{exact:true}).waitFor();
  assert.equal(await rows.count(),0);
  assert.match(await inbox.innerText(),/unverified/i);
  assert.match(await inbox.innerText(),/no team/i);
  assert.equal(await page.getByRole("button",{name:"Back to inbox"}).count(),0);
  const worker={role:"qa",state:"running",task:"T001"};
  await select({...other,people:[worker],work:[worker]});
  await page.locator("#focus b").waitFor();
  assert.match(await inbox.innerText(),/no decisions.*1 working/is);
  assert.equal(await rows.count(),0);
  await select({...other,people:[worker],work:[worker,{...worker,state:"checking",task:"T002"},
    {...worker,state:"waiting",task:"T003"},{...worker,state:"applied",task:"T004"}]});
  await page.locator("#focus").getByText(/T004/).waitFor();
  assert.match(await inbox.innerText(),/1 working.*1 checking.*1 waiting.*1 applied/i);
  const blocked=[{...worker,state:"failed"},{...worker,task:"T002",state:"stale"}];
  await select({...other,people:[{...worker,health:"attention"}],checks:{qa:"stale-input"},
    work:blocked,decisions:blocked.map(({task,role})=>({task,role,action:"inspect"}))});
  await rows.nth(1).waitFor();
  assert.equal(await rows.count(),3,"A role-wide signal cannot be attributed to one of two blockers");
  assert.match(await rows.nth(0).innerText(),/T001.*Failed/s);
  assert.match(await rows.nth(1).innerText(),/T002.*Out of date/s);
  assert.doesNotMatch(await rows.nth(2).innerText(),/T00[12]/);
  assert.deepEqual(errors,[]);
  await page.close();
}

(async()=>{
  const browser=await chromium.launch();
  try {for(const width of [1400,360])await check(browser,width)}
  finally {await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
