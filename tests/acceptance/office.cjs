"use strict";
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

async function checkDraft(page) {
  const task = page.getByLabel("Task ID", { exact: true });
  const prompt = page.locator("#prompt");
  await page.getByRole("button", { name: "Plan a task" }).press("Enter");
  await task.fill("T018");
  const expected = "Plan T018 for frontend in this ALVEO project. Show the plan before sending.";
  assert.equal(await prompt.inputValue(), expected);
  await page.getByRole("button", { name: "Select prompt" }).press("Enter");
  assert.equal(await prompt.evaluate(e => e.value.slice(e.selectionStart, e.selectionEnd)), expected);
  await task.fill("T018 run");
  assert.equal(await prompt.inputValue(), "");
  await task.fill("T018");
  await page.locator(".member").first().press("Enter");
  assert.equal(await page.locator("#planner").isVisible(), false, "Coordinator cannot receive a worker assignment");
  assert.equal(await task.inputValue(), "");
  assert.equal(await page.locator("#tray").isVisible(), false);
  assert.equal(await prompt.inputValue(), "");
  assert.equal(await page.locator(".ticket").count(), 5);
}

const firstTask = { task:"T001", role:"backend", pin:"a".repeat(64) };
const otherTask = { task:"T002", role:"", pin:"b".repeat(64) };

async function checkQueue(page, select) {
  const people = ["frontend", "backend", "coordinator"].map(role => ({role, task:"", state:"ready"}));
  const snapshot = {demo:false, people, history:[], work:[], queue:[firstTask, otherTask]};
  const ready = page.getByRole("combobox", {name:"Ready task"});
  const prompt = page.locator("#prompt");
  const plan = page.getByRole("button", {name:"Plan a task"});
  await select(snapshot);
  await page.getByRole("alert").waitFor({state:"hidden"});
  await page.locator(".member").first().filter({hasText:"Frontend"}).waitFor();
  assert.match(await page.locator("#summary").innerText(),/2 ready to assign/);
  assert.equal(await page.locator("#tasks").innerText(),"Assigned · 0");
  const chip = page.locator("#chips button").first();
  const backend = page.locator(".member").nth(1);
  const coordinator = page.locator(".pin").nth(2);
  const queueRequest = role => `ALVEO office {"task":"T001","role":"${role}","pin":"${firstTask.pin}"}`;
  assert.equal(await page.locator("#chips button[draggable=true]").count(), 2);
  const shortcut = page.getByRole("button", {name:"Preview T001 for Backend", exact:true});
  assert.equal(await page.locator("#chips").getByRole("button",{name:/^Preview /}).count(),1);
  if(page.viewportSize().width>600)await shortcut.press("Enter");
  else await shortcut.tap();
  assert.equal(await prompt.inputValue(),queueRequest("backend"));
  assert.ok(await page.locator("#select").evaluate(el=>el===document.activeElement));
  assert.match(await page.locator("#boundary").innerText(),/Nothing is sent or assigned/);
  await page.locator("#plan").press("Enter");
  await chip.press("Enter");
  await page.keyboard.press("Escape");
  assert.equal(await chip.getAttribute("aria-pressed"), "false");
  await chip.press("Enter");
  await backend.press("Enter");
  assert.equal(await prompt.inputValue(),queueRequest("backend"));
  await page.locator("#plan").press("Enter");
  await chip.click();
  await coordinator.click();
  assert.equal(await prompt.inputValue(),"");
  if (page.viewportSize().width>600) {
    await chip.dragTo(coordinator);
    assert.equal(await prompt.inputValue(),"");
    await chip.dragTo(backend);
    assert.equal(await prompt.inputValue(),queueRequest("backend"));
    await chip.dragTo(page.locator(".pin").first());
    assert.equal(await prompt.inputValue(),queueRequest("frontend"));
  } else {
    await chip.click();
    await page.locator(".pin").first().click();
    assert.equal(await prompt.inputValue(),queueRequest("frontend"));
  }
  await page.locator("#plan").press("Enter");
  await backend.evaluate(el => {
    const dataTransfer = new DataTransfer();
    dataTransfer.setData("text/plain","T909");
    el.dispatchEvent(new DragEvent("drop",{dataTransfer, bubbles:true, cancelable:true}));
  });
  assert.equal(await prompt.inputValue(),"");
  assert.equal(await page.locator(".ticket").count(),0);
  await plan.press("Enter");
  assert.equal(await page.locator("#task").isVisible(), false);
  assert.equal(await page.locator("#select").isDisabled(), true);
  assert.deepEqual(await ready.locator("option").evaluateAll(opts => opts.map(o => o.value)),
    ["", "T001", "T002"]);
  await page.keyboard.type("T001");
  assert.match(await page.locator("#draft").innerText(), /Recommended.*Backend/i);
  const expected = `ALVEO office {"task":"T001","role":"frontend","pin":"${firstTask.pin}"}`;
  assert.equal(await prompt.inputValue(), expected);
  await page.locator("#select").press("Enter");
  assert.equal(await prompt.evaluate(e => e.value.slice(e.selectionStart, e.selectionEnd)), expected);
  assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  await ready.selectOption("T002");
  assert.match(await page.locator("#draft").innerText(), /No recommendation/i);
  assert.equal(await prompt.inputValue(),
    `ALVEO office {"task":"T002","role":"frontend","pin":"${otherTask.pin}"}`);
  // Even an extra option must not turn a scoped snapshot into a free-form draft.
  await ready.evaluate(el => el.add(new Option("T909", "T909")));
  await ready.selectOption("T909");
  assert.equal(await prompt.inputValue(), "");
  assert.equal(await page.locator("#select").isDisabled(), true);
  await ready.selectOption("T001");
  await page.locator(".member").nth(1).press("Enter");
  assert.equal(await prompt.inputValue(), "");
  await plan.press("Enter");
  await ready.selectOption("T001");
  assert.equal(await prompt.inputValue(),
    `ALVEO office {"task":"T001","role":"backend","pin":"${firstTask.pin}"}`);
  await chip.press("Enter");
  await select({...snapshot, queue:[otherTask]});
  await chip.filter({hasText:"T002"}).waitFor();
  assert.equal(await shortcut.count(),0);
  assert.equal(await chip.getAttribute("aria-pressed"), "false");
  await backend.press("Enter");
  assert.equal(await prompt.inputValue(),"");
  await select({...snapshot, queue:[]});
  await page.getByText(/No ready tasks/).waitFor();
  assert.equal(await prompt.inputValue(), "");
  assert.ok(await plan.isDisabled());
  assert.equal(await page.locator("#task").isVisible(), false);
  const many = Array.from({length:33}, (_, i) => ({...otherTask, task:"T"+(100+i)}));
  for (const queue of [
    null, {}, [null], [firstTask, {...otherTask, task:"T001"}],
    many,
    [{...firstTask, task:["T001"]}], [{...firstTask, task:"T001 run"}],
    [{...firstTask, role:"coordinator"}], [{...firstTask, role:"unknown"}],
    [{...firstTask, role:undefined}], [{...firstTask, role:"<img>"}],
    [{...firstTask, pin:"a".repeat(63)}], [{...firstTask, pin:"A".repeat(64)}],
    [{...firstTask, ["__proto__"]:{}}], [{...firstTask, approved:true}]
  ]) {
    await select({...snapshot, queue});
    await page.getByRole("alert").waitFor();
    assert.ok(await plan.isDisabled());
    assert.equal(await page.locator("img").count(), 0);
  }
  await select({...snapshot, queue:many.slice(0,32)});
  await page.locator("#plan:enabled").waitFor();
  await plan.press("Enter");
  await ready.selectOption("T131");
  assert.equal(await prompt.inputValue(),
    `ALVEO office {"task":"T131","role":"frontend","pin":"${otherTask.pin}"}`);
  await select({...snapshot, demo:true});
  await page.getByText("SIMULATION", {exact:true}).waitFor();
  assert.ok(await plan.isDisabled());
  assert.equal(await prompt.inputValue(), "");
}

async function checkSwitch(page) {
  const select = async (data, name = "other.office.json") => {
    const pending = page.waitForEvent("filechooser");
    await page.getByRole("button", {name:"Switch project"}).press("Enter");
    const picker = await pending;
    assert.equal(picker.isMultiple(), false);
    await picker.setFiles({name, mimeType:"application/json", buffer:Buffer.from(JSON.stringify(data))});
  };
  const architect = {role:"architect", task:"T713", state:"running"};
  const reviewer = {role:"reviewer", task:"T713", state:"review"};
  const data = {
    demo:false, session:"foreign",
    people:[{...architect, health:"attention", skills:["system-design"]}, reviewer],
    history:[{...architect, task:"T710"}, {...architect, state:"proposed"}, reviewer],
    work:[architect, reviewer]
  };
  await page.locator("#plan").press("Enter");
  await page.locator("#task").fill("T805");
  await select({...data, session:"synthetic", chat:{reviewer:firstTask.pin}});
  await page.getByText("system-design", {exact:true}).waitFor();
  await page.locator(".member").nth(1).press("Enter");
  assert.ok(await page.locator("#chat").isDisabled(), "Even a matching import is display-only");
  assert.equal(await page.locator("#chatPrompt").inputValue(), "");
  await page.locator(".member").first().press("Enter");
  assert.equal(await page.locator("#prompt").inputValue(), "");
  assert.match(await page.locator("#focus").textContent(), /Context needs attention/);
  await page.locator("#focus summary").press("Enter");
  assert.match(await page.locator("#focus").innerText(), /T710/);
  assert.match(await page.locator("#focus").textContent(), /Meeting/);
  assert.equal(await page.locator("#follow").isVisible(), false);
  assert.match(await page.locator("#source").textContent(), /SNAPSHOT/);
  assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  await page.waitForTimeout(2500); // A pending Follow must never replace a different project.
  assert.equal(await page.locator(".member").count(), 2);
  // With the animation paused, each change must be visible in the artwork
  // independently of the HTML labels and text in the profile.
  const scene = () => page.locator("#floor").evaluate(e => e.toDataURL());
  const studio = await scene();
  await select({...data,history:[]});
  await page.getByText("No recorded replies yet.").waitFor();
  assert.ok(studio !== await scene(), "A recorded task transition adds a handoff illustration");
  const meeting = await scene();
  async function station(state, title) {
    await select({...data, history:[],people:[{...architect,role:"engineer",state,health:"attention"},reviewer]});
    await page.locator("#focus b").filter({hasText:title}).waitFor();
    return scene();
  }
  assert.ok(meeting !== await station("running","Engineer"), "Architect gets a meeting area");
  const testing = await station("test","Test needed");
  assert.ok(testing !== await station("review","Review needed"), "Test and review visuals should differ");
  for (const [invalid,name] of [
    [{...data,measurements:{matched:1}}],
    [{...data,timeline:{omitted:-1,rows:[]}}],
    [{...data,timeline:{omitted:0,rows:[{event:"grant",role:"",task:"",token:"hidden"}]}}],
    [{...data,timeline:{omitted:0,rows:[{event:"custom",role:"",task:""}]}}],
    [{...data,timeline:{omitted:0,rows:[{event:"proposed",role:"",task:"",elapsed_ms:-1}]}}],
    [{...data,timeline:{omitted:0,rows:[{event:"applied",role:"",task:"",elapsed_ms:"text"}]}}],
    [{...data,timeline:{omitted:0,rows:[{event:"grant",role:"",task:"",elapsed_ms:50}]}}],
    [data,"other.json"], [{...data,extra:"unexpected"}],
    [{...data,checks:{architect:"<img>"}}],
    [{...data,checks:{unknown:"current"}}],
    [{...data,decisions:[{role:"architect",task:"private.md",action:"patch"}]}],
    [{...data,decisions:[{role:"architect",task:"T713",action:"publish"}]}],
    [{...data,decisions:[{role:"architect",task:"T713",action:"inspect",text:"send"}]}],
    [{...data, chat:{architect:"private"}}],
    [{...data, chat:{unknown:firstTask.pin}}],
    [{...data, chat:{reviewer:firstTask.pin}, work:[{...reviewer,state:"stale"}]}],
    [{...data, chat:{architect:firstTask.pin}}],
    [{...data,people:[{...architect,skills:["<img>"]}]}],
    [{...data,people:[{...architect,skills:Array(9).fill("coding")}]}],
    [{...data,people:[architect,architect]}],
    [{...data,people:[{...architect,health:"invalid"}]}],
    [{...data,people:[{...architect,role:"a--b"}]}],
    [{...data,history:[{...reviewer,task:"T000 run"}]}],
  ]) {
    await select(invalid,name);
    await page.getByRole("alert").waitFor();
    assert.equal(await page.locator(".member").count(), 2);
    assert.equal(await page.locator("img").count(), 0);
  }
  await checkQueue(page, select);
  const elsewhere = {...data, decisions:[], work:[{...reviewer,state:"patch",task:"T710"}]};
  await select(elsewhere);
  await page.locator("#focus b").filter({hasText:"Architect"}).waitFor();
  await page.locator(".member").nth(1).press("Enter");
  assert.match(await page.locator("#summary").innerText(), /0 ready for handoff/);
  assert.match(await page.locator("#focus").innerText(), /Patch ready/);
  assert.doesNotMatch(await page.locator("#focus").innerText(), /Review the patch separately/);
  await select({...elsewhere,decisions:[{role:reviewer.role,task:"T710",action:"patch"}]});
  await page.locator("#decisions").filter({hasText:"T710"}).waitFor();
  await page.locator(".member").nth(1).press("Enter");
  assert.match(await page.locator("#summary").innerText(), /1 ready for handoff/);
  assert.match(await page.locator("#focus").innerText(), /Review the patch separately/);
  await select({...data, work:[
    {...architect,state:"running",task:"T710"},
    {...architect,state:"review",task:""},
    {...reviewer,state:"patch",task:"T710"},
  ]});
  await page.locator("#focus b").filter({hasText:"Architect"}).waitFor();
  await page.locator("#inspect").press("Enter");
  assert.match(await page.locator("#deskSource").textContent(), /Imported · unverified/);
  const rows = page.locator("#deskWork li");
  assert.equal(await rows.count(), 2);
  assert.match(await rows.nth(0).innerText(), /T710.*Working/s);
  assert.match(await rows.nth(1).innerText(), /Private task.*Review needed/s);
  assert.doesNotMatch(await page.locator("#deskWork").textContent(), /Patch ready/);
  await select({people:[],history:[],work:[],demo:false});
  await page.getByText(/No roster/).waitFor();
  assert.ok(await page.locator("#inspect").isDisabled());
  assert.ok(await page.locator("#deskView").isHidden());
  assert.equal(await rows.count(), 0);
  assert.equal(await page.getByRole("button",{name:"Plan a task"}).isVisible(), false);
  for (const role of ["lead","specialist"]) {
    await select({people:[{...architect,role}],history:[],work:[],demo:false});
    await page.locator("#focus b").filter({hasText:new RegExp(role,"i")}).waitFor();
    assert.equal(await page.locator("#planner").isVisible(), false);
  }
  await select({...data, demo:true, session:undefined});
  await page.getByText("SIMULATION",{exact:true}).waitFor();
  assert.match(await page.locator("#planner").textContent(), /Simulation/);
  assert.ok(await page.locator("#plan").isDisabled(), "A demo without a queue cannot draft tasks");
  assert.ok(await page.locator("#chat").isDisabled());
  await page.locator("#return").press("Enter");
  assert.equal(await page.locator("#follow").isVisible(), true);
  assert.equal(await page.locator("#source").textContent(), "JOURNAL SNAPSHOT");
  assert.equal(await page.locator(".member").count(), 6);
  assert.equal(await page.locator("#prompt").inputValue(), "");
  assert.match(await page.locator(".member").nth(3).textContent(), /Change proposed/);
}

async function dashboards(page) {
  const efficiency=page.getByRole("button",{name:"Efficiency",exact:true});
  const timeline=page.getByRole("button",{name:"Timeline",exact:true});
  const results=page.locator("#efficiency");
  const history=page.locator("#timeline");
  await efficiency.press("Enter");
  assert.match(await results.innerText(),/0 of 2 pairs/i);
  assert.match(await results.innerText(),/Balanced.*1 of 2 accepted.*15 s.*4 s.*1 defect.*4 context errors.*3 → 1/is);
  assert.doesNotMatch(await results.innerText(),/savings|faster|Infinity/i);
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  await timeline.press("Enter");
  assert.match(await history.innerText(),/4 earlier.*5.*authorized.*6.*QA.*T016.*change/is);
  assert.match(await history.innerText(),/Change proposed.*1\.25 s/i);
  assert.match(await history.innerText(),/Test · failed.*unknown/i);
  assert.match(await history.innerText(),/Backend.*T020.*failed.*unknown/i);
  assert.match(await history.innerText(),/Regression.*passed.*0 ms/i);
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  await history.getByRole("combobox").selectOption("Authority");
  assert.doesNotMatch(await history.innerText(), /T016/);
  assert.match(await history.innerText(), /authorized/);
  const panel=page.locator("#projects");
  await page.getByRole("button",{name:"Projects",exact:true}).press("Enter");
  const row={role:"researcher",task:"T713",state:"blocked"};
  const snapshot={demo:false,people:[row],history:[],work:[row,{...row,task:"T714",state:"applied"}]};
  const pick=async rows=>{
    const choose=page.waitForEvent("filechooser");
    await panel.getByRole("button",{name:"Add snapshots"}).press("Enter");
    await (await choose).setFiles(rows.map((obj,i)=>({
      name:"private-"+i+".office.json", mimeType:"application/json", buffer:Buffer.from(JSON.stringify(obj))
    })));
  };
  await pick([snapshot,{...snapshot,history:[{...row,text:"unexpected"}]}]);
  await page.getByRole("alert").waitFor();
  assert.equal(await panel.locator("article").count(),1,"No partial imports");
  await pick([snapshot,{...snapshot,people:[],work:[]}]);
  const cards=panel.locator("article");
  await cards.nth(2).waitFor();
  assert.match(await cards.nth(1).innerText(),/unverified.*Researcher.*1 of 2 applied.*1 blocked/is);
  assert.doesNotMatch(await panel.innerText(), /private-0/);
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  await cards.nth(1).getByRole("button",{name:/View/}).press("Enter");
  assert.match(await page.locator("#focus").innerText(), /Researcher/);
  await efficiency.press("Enter");
  assert.match(await results.innerText(), /No paired measurements/);
  assert.doesNotMatch(await results.textContent(), /15 s/);
  await timeline.press("Enter");
  assert.match(await history.innerText(), /No timeline/);
  assert.doesNotMatch(await history.textContent(), /T016/);
  await page.getByRole("button",{name:"Projects",exact:true}).press("Enter");
  assert.ok(await page.locator("#follow").isHidden());
  await page.locator("#plan").press("Enter");
  await page.locator("#task").fill("T713");
  await cards.nth(1).getByRole("button",{name:/Forget/}).press("Enter");
  assert.equal(await page.locator("#prompt").inputValue(),"");
  assert.doesNotMatch(await panel.innerText(),/Researcher/);
  assert.equal(await page.locator(".member").count(),6);
  assert.ok(await page.locator("#follow").isVisible());
  await page.getByRole("button",{name:"Projects",exact:true}).press("Enter");
}

async function check(browser, width) {
  const page = await browser.newPage({
    viewport: { width, height: 900 }, hasTouch: width<=600, reducedMotion: "reduce", offline: true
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
  await dashboards(page);
  const frame = () => page.locator("#floor").evaluate(e => e.toDataURL());
  // A paused floor must recover lost pixels without a layout change or an animation tick.
  await page.waitForFunction(()=>floor.getContext("2d").getImageData(120,120,1,1).data[3]===255);
  const before = await frame();
  for (const layer of ["floor", "background"]) {
    const restored = await page.evaluate(layer => {
      const target = layer === "floor" ? floor : bg;
      const active = document.activeElement;
      target.width = target.width;
      target.dispatchEvent(new Event("contextrestored"));
      return active === document.activeElement &&
        target.getContext("2d").getImageData(120,120,1,1).data[3] === 255;
    }, layer);
    assert.ok(restored, "A restored "+layer+" must repaint and preserve focus");
    assert.equal(before, await frame());
  }
  await page.waitForTimeout(200);
  assert.equal(before, await frame());
  const iso = page.locator("#isometric");
  assert.equal(await iso.getAttribute("aria-pressed"), "true");
  await page.locator("#classic").press("Enter");
  assert.ok(before !== await frame(), "Classic mode changes the floor");
  await iso.press("Enter");
  assert.equal(before, await frame());
  assert.equal(await page.locator(".pin.attention").count(),1);
  const pictures = await page.locator(".member canvas").evaluateAll(items=>items.map(c=>c.toDataURL()));
  assert.equal(new Set(pictures).size,6);
  assert.equal(await page.evaluate(()=>{
    const cat=document.getElementById("cat").getBoundingClientRect();
    return [...document.querySelectorAll(".pin")].every(el=>{
      const a=el.getBoundingClientRect();
      return a.right<=cat.left||a.left>=cat.right||a.bottom<=cat.top||a.top>=cat.bottom;
    });
  }),true,"Cat interaction cannot conceal a worker");

  const inspect=page.locator("#inspect");
  if(width<=600)await inspect.tap();
  else await inspect.press("Enter");
  const detail=page.locator("#deskView");
  assert.ok(await detail.isVisible());
  assert.match(await detail.innerText(), /Coordinator/);
  assert.equal(await detail.locator("li").count(),0);
  assert.ok(await page.locator(".pin").first().isHidden());
  await inspect.press("ArrowLeft");
  assert.match(await detail.innerText(), /Architect/, "Cross-floor navigation");
  await inspect.press("ArrowRight");
  if(width<=600)await page.locator("#deskNext").tap();
  else await inspect.press("ArrowRight");
  assert.match(await detail.innerText(), /Frontend/);
  assert.match(await detail.innerText(), /T018.*Working/s);
  assert.ok(await page.evaluate(()=>document.body.scrollWidth <= innerWidth));
  const closeUp=await frame();
  assert.ok(before !== closeUp);
  assert.ok(await page.evaluate(()=>{
    const skyline=panorama.toDataURL();
    panorama.width=panorama.width;
    if(panorama.toDataURL()===skyline)return false;
    panorama.dispatchEvent(new Event("contextrestored"));
    return panorama.toDataURL()===skyline;
  }),"Restoring the desk panorama alone must rebuild it");
  await page.evaluate(()=>{
    floor.width=floor.width;
    floor.dispatchEvent(new Event("contextrestored"));
  });
  await page.waitForTimeout(200);
  assert.equal(await frame(),closeUp,"Reduced motion keeps desk art still");
  await inspect.press("Escape");
  assert.ok(await detail.isHidden());
  assert.ok(await page.locator(".pin").nth(1).evaluate(el=>el===document.activeElement));
  await page.locator(".pin").first().press("Enter");
  assert.ok(await iso.isVisible());
  assert.equal(await frame(),before);

  await page.locator("#mine").press("Enter");
  assert.equal(await page.locator(".entry").count(),0);
  await page.locator(".pin").nth(1).press("Enter");
  assert.equal(await page.locator(".entry").count(),1);
  assert.match(await page.locator(".entry").innerText(),/T017/);
  await page.locator(".entry").press("Enter");
  assert.ok(await page.locator(".pin").nth(1).evaluate(el => el === document.activeElement),
    "Opening a filtered reply moves keyboard focus to its worker");
  await page.locator("#mine").press("Enter");
  await page.locator(".pin").first().press("Enter");
  assert.equal(await page.locator(".entry").count(),5);

  await page.locator("#cat").press("Enter");
  assert.ok(before !== await frame(), "Cat interaction changes the floor");
  await page.locator("#cat").press("Enter");
  assert.equal(before, await frame());
  const lighting = page.locator("#lighting");
  await lighting.press("Enter");
  assert.ok(before !== await frame(), "Changing lighting updates the floor");
  await lighting.press("Enter");
  assert.equal(before, await frame());
  await inspect.press("Enter");
  await inspect.press("ArrowRight");
  const recorded=await detail.innerText();
  await page.locator("#pause").press("Enter");
  await page.waitForFunction(image=>document.querySelector("#floor").toDataURL()!==image,closeUp);
  assert.equal(await detail.innerText(),recorded,"Animation cannot change assignments");
  await page.locator("#pause").press("Enter");
  await page.locator("#tasks").press("Enter");
  assert.ok(await detail.isHidden());
  assert.equal(await page.locator("#lanes").isVisible(), true);
  assert.equal(await page.locator(".ticket").count(), 5);
  assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  await page.locator(".ticket").filter({hasText:"T018"}).press("Enter");
  assert.match(await page.locator("#focus").textContent(), /Frontend/);
  assert.equal(await page.locator("#floor").isVisible(), true);
  await checkDraft(page);
  await page.locator(".member").first().press("Enter");
  const paused = await frame();
  await page.locator("#pause").click();
  await page.waitForFunction(image => document.querySelector("#floor").toDataURL() !== image, paused);
  await page.locator("#pause").click();
  await page.locator(".pin").nth(1).press("Enter");
  assert.match(await page.locator("#focus").textContent(), /Frontend/);
  await page.locator("#names").click();
  assert.equal(await page.locator(".pin span").first().isVisible(), false);
  await page.locator("#next").click();
  assert.match(await page.locator("#focus").textContent(), /Architect/);
  assert.match(await page.locator("#room").textContent(), /Floor 2/);
  await page.locator(".entry").first().click();
  assert.match(await page.locator("#focus").textContent(), /Designer/);

  // The platform dialog is outside the browser DOM. Supply only the selected
  // File via a controlled picker. Exercise the real read, parser and refresh.
  await page.evaluate(() => {
    if (typeof window.showOpenFilePicker !== "function") throw Error("No picker");
    const input = document.createElement("input");
    input.type = "file";
    input.id = "test-feed";
    document.body.append(input);
    window.showOpenFilePicker = async () => [{ getFile: async () => {
      const file = input.files[0];
      if(input.dataset.rollback){
        const previous=JSON.parse(await file.text());
        previous.people[3].state="running";
        previous.chat.designer=input.dataset.rollback;
        const stamp=file.lastModified-1000;
        input.dataset.fresh=String(Math.abs(Date.now()-stamp)<=15000);
        return new File([JSON.stringify(previous)],file.name,{lastModified:stamp});
      }
      return input.dataset.stale ? new File([file], file.name, {lastModified:1}) : file;
    }}];
  });
  const copy = await page.evaluate(() => JSON.parse(JSON.stringify(board)));
  delete copy.measurements;
  copy.people[3].state = "applied";
  copy.chat = {designer:firstTask.pin};
  copy.checks = {qa:"current",backend:"omitted-create"};
  copy.decisions = [{role:"qa",task:"T016",action:"patch"}];
  async function put(session) {
    await page.locator("#test-feed").setInputFiles({
      name: "test.office.json", mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify({ ...copy, session }))
    });
  }
  const chat = page.getByRole("button", {name:"Open chat", exact:true});
  const chatPrompt = page.getByLabel("Chat request", {exact:true});
  assert.equal(await chat.count(), 1, "The selected employee offers a chat request");
  assert.ok(await chat.isDisabled(), "A worker needs a fresh matching feed");
  await put("synthetic");
  await page.locator("#follow").click();
  await page.getByText("FOLLOWING", { exact: true }).waitFor({ timeout: 5000 });
  assert.match(await page.locator("#focus").textContent(), /Patch applied/);
  const inbox=page.locator("#decisions");
  assert.match(await inbox.textContent(), /Live/);
  await inbox.getByRole("button",{name:/QA.*T016/}).press("Enter");
  assert.match(await page.locator("#focus").textContent(), /Review the combined patch/);
  await inbox.getByRole("button",{name:/Backend/}).press("Enter");
  assert.match(await page.locator("#focus").textContent(), /missing new files/);
  assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  await inspect.press("Enter");
  assert.match(await detail.innerText(),/T020.*Checking/s);
  copy.checks.backend="stale-input";
  copy.work.find(row=>row.role==="backend").state="blocked";
  await put("synthetic");
  await page.locator("#focus").getByText(/Recheck the current task/).waitFor({timeout:6000});
  assert.match(await detail.innerText(),/Backend.*T020.*Blocked/s);
  assert.match(await page.locator("#monitor").innerText(),/T020.*Blocked/s);
  await inspect.press("Escape");
  await page.locator(".member").nth(3).press("Enter");
  await chat.press("Enter");
  const request = pin => "ALVEO office "+JSON.stringify({action:"open-chat",role:"designer",pin});
  assert.equal(await chatPrompt.inputValue(), request(firstTask.pin));
  assert.equal(await chatPrompt.evaluate(e=>e.value.slice(e.selectionStart,e.selectionEnd)), request(firstTask.pin));
  assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  await page.locator(".member").nth(1).press("Enter");
  assert.equal(await chatPrompt.inputValue(), "");
  assert.ok(await chat.isDisabled(), "An unbound worker has no chat request");
  await page.locator(".member").nth(3).press("Enter");
  await chat.click();
  copy.chat.designer = otherTask.pin;
  await put("synthetic");
  await chatPrompt.waitFor({state:"hidden",timeout:6000});
  await chat.press("Enter");
  assert.equal(await chatPrompt.inputValue(), request(otherTask.pin));
  // The old pin and task are from this session and still in the freshness window.
  await page.locator("#test-feed").evaluate((el,pin)=>el.dataset.rollback=pin,firstTask.pin);
  await page.getByText("JOURNAL SNAPSHOT", { exact: true }).waitFor({ timeout: 6000 });
  assert.equal(await page.locator("#test-feed").getAttribute("data-fresh"),"true");
  assert.match(await page.locator("#focus").textContent(), /Patch applied/);
  assert.ok(await chat.isDisabled());
  assert.equal(await chatPrompt.inputValue(), "");
  await page.locator("#test-feed").evaluate(el=>delete el.dataset.rollback);
  await put("synthetic");
  await page.locator("#follow").click();
  await page.getByText("FOLLOWING", { exact: true }).waitFor();
  await chat.press("Enter");
  assert.equal(await chatPrompt.inputValue(), request(otherTask.pin));
  await inspect.press("Enter");
  assert.equal(await page.locator("#deskSource").textContent(),"Live");
  await inspect.press("Escape");
  assert.equal(await chatPrompt.inputValue(),request(otherTask.pin),"Leaving the desk keeps a reviewed draft");
  await inspect.press("Enter");
  await page.locator("#test-feed").evaluate(el=>el.dataset.stale="1");
  await page.getByText("JOURNAL SNAPSHOT", { exact: true }).waitFor({ timeout: 6000 });
  assert.match(await inbox.textContent(), /Snapshot/);
  assert.match(await page.locator("#timeline").textContent(), /Snapshot/);
  assert.match(await page.locator("#projects").textContent(), /recheck/);
  assert.match(await page.locator("#deskSource").textContent(), /Snapshot · recheck/);
  await inspect.press("Enter");
  assert.ok(await chat.isDisabled());
  assert.equal(await chatPrompt.inputValue(), "");
  await page.locator("#test-feed").evaluate(el=>delete el.dataset.stale);
  const previous=copy.timeline.rows.pop();
  await put("synthetic");
  await page.locator("#follow").click();
  await page.getByRole("button",{name:"Follow",exact:true}).waitFor();
  assert.ok(await chat.isDisabled());
  assert.match(await page.locator("#timeline").textContent(),/T016/);
  copy.timeline.rows.push(previous);
  const proposal=copy.timeline.rows.find(row=>row.event==="proposed");
  proposal.elapsed_ms=42;
  await put("synthetic");
  await page.locator("#follow").click();
  await page.getByRole("button",{name:"Follow",exact:true}).waitFor();
  assert.match(await page.locator("#timeline").textContent(),/1\.25 s/);
  proposal.elapsed_ms=1250;
  copy.timeline.rows.push({event:"revoked",role:"",task:""});
  await put("synthetic");
  await page.locator("#follow").click();
  await page.getByText("FOLLOWING", { exact: true }).waitFor();
  await chat.press("Enter");
  assert.match(await page.locator("#timeline").textContent(),/Live.*revoked/is);
  await put("unrelated");
  await page.getByText("JOURNAL SNAPSHOT", { exact: true }).waitFor({ timeout: 6000 });
  assert.ok(await chat.isDisabled());
  assert.equal(await chatPrompt.inputValue(), "");
  await put("synthetic");
  await page.locator("#follow").click();
  await page.getByText("FOLLOWING", { exact: true }).waitFor();
  await checkSwitch(page);
  await page.locator(".member").nth(1).press("Enter");
  copy.queue = [firstTask];
  await put("synthetic");
  await page.locator("#follow").click();
  await page.getByText("FOLLOWING", { exact: true }).waitFor();
  await page.getByRole("button",{name:"Preview T001 for Backend",exact:true}).press("Enter");
  const picker = page.getByRole("combobox", {name:"Ready task"});
  assert.ok((await page.locator("#prompt").inputValue()).includes(firstTask.pin));
  copy.queue = [{...firstTask, pin:otherTask.pin}];
  await put("synthetic");
  await page.locator("#draft").waitFor({state:"hidden", timeout:6000});
  assert.equal(await page.locator("#prompt").inputValue(), "");
  await page.locator("#plan").press("Enter");
  await picker.selectOption("T001");
  assert.ok((await page.locator("#prompt").inputValue()).includes(otherTask.pin));
  delete copy.queue;
  await put("synthetic");
  await page.getByText("JOURNAL SNAPSHOT", {exact:true}).waitFor({timeout:6000});
  assert.equal(await page.locator("#prompt").inputValue(), "");
  await page.locator("#plan").press("Enter");
  assert.ok(await picker.isVisible(), "A live update cannot remove the queue restriction");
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
