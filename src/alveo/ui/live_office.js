"use strict";

const byId = id => document.getElementById(id);
const show = (id, visible) => { byId(id).hidden = !visible; };
function write(id, text) {
  if (byId(id).textContent !== String(text)) byId(id).textContent = text;
}
function element(tag, text, className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

// The interface palette is independent of the pixel room's day/night scene.
const themeButton = byId("theme");
function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const label = theme === "dark" ? "Switch to light theme" : "Switch to dark theme";
  themeButton.title = label;
  themeButton.setAttribute("aria-label", label);
}
let initialTheme = "dark";
try {
  if (sessionStorage.getItem("office-theme") === "light") initialTheme = "light";
} catch { /* Storage is optional. */ }
setTheme(initialTheme);
themeButton.addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  setTheme(next);
  try { sessionStorage.setItem("office-theme", next); } catch { /* Keep in memory. */ }
});

let deadline = Infinity;
let expiryTimer;
function launchToken() {
  const token = location.hash.slice(1);
  if (token) history.replaceState(null, "", "/");
  try {
    if (token) {
      sessionStorage.removeItem("office-deadline");
      sessionStorage.setItem("office", token);
    } else {
      deadline = Number(sessionStorage.getItem("office-deadline")) || Infinity;
    }
    return token || sessionStorage.getItem("office");
  } catch {
    return token;
  }
}

let token = launchToken();
const clients = { openbot: "OpenBot Desktop", codex: "Codex CLI", chat: "Codex chat" };
const actions = {
  ...companyActions,
  stage:"Authorize stage", "stage-pause":"Pause stage", "stage-resume":"Approve revised stage",
  handoff:"Attach selected reply", component:"Attach accepted text",
  staff:"Add local roles", decision:"Record decision",
  "rule-create":"Create rule", "rule-event":"Create local tasks", "rule-pause":"Pause rule", "rule-resume":"Resume rule",
  goal:"Create plan", note:"Save note", accept:"Accept draft", return:"Prepare correction",
  "cycle-auto":"Schedule local drafts", "cycle-create":"Schedule task", "cycle-tick":"Add due tasks",
  "cycle-pause":"Pause routine", "cycle-resume":"Resume routine", create: "Create task", pause: "Pause task", start: "Start task", send: "Send once" };
const filter = byId("project-filter");
const create = byId("create");
const confirmDialog = byId("confirm");
let state, selectedTask, approval;
let busy = false;
let activityGeneration = 0, visibilityGeneration = 0;
let poll, stageCursor=0;
let expired = !token;

function endSession() {
  const message = token ? "Session ended. Open a new Office launch link." :
    "Open the launch link from your local Office session.";
  expired = true;
  clearTimeout(expiryTimer);
  try {
    if (sessionStorage.getItem("office") === token) {
      sessionStorage.removeItem("office");
      sessionStorage.removeItem("office-deadline");
    }
  } catch { /* Tab storage can be disabled. */ }
  leaveBusiness();
  token = state = approval = selectedTask = poll = attachment = null;
  write("notice","");
  create.close();
  clearActivity();
  clearOperations();
  clearCompany();
  byId("district").replaceChildren();
  for (const panel of document.querySelectorAll(".panel")) panel.close();
  for (const input of document.querySelectorAll(".panel input, #feedback")) input.value = "";
  for (const id of ["profile-name","performance","person","scope-project","board","history","notes","preset","cycles","repeat-role","criteria"]) byId(id).replaceChildren();
  dismissReview();
  people = [];
  byId("pins").replaceChildren();
  byId("roster").replaceChildren();
  floor.width = floor.width;
  show("workspace", false);
  clearReply();
  byId("title").value = "";
  for (const id of ["name", "summary", "domain", "tasks", "assignee", "task-project",
    "task-title", "stage-info", "source-task", "review", "exact", "receipt", "agent", "project", "role", "project-filter", "issues"]) {
    byId(id).replaceChildren();
  }
  write("connection", "Disconnected");
  byId("connection").classList.remove("live");
  byId("refresh").disabled = true;
  write("warning", message);
}

function checkSession() {
  if (!expired && Date.now() >= deadline) endSession();
  return !expired;
}

function scheduleExpiry(until) {
  if (expired || !Number.isFinite(until) || until > deadline) return;
  deadline = until;
  try {
    sessionStorage.setItem("office-deadline", String(deadline));
  } catch { /* Retain the in-memory timer. */ }
  clearTimeout(expiryTimer);
  expiryTimer = setTimeout(endSession, Math.max(0, deadline - Date.now()));
}

async function api(body) {
  if (!checkSession()) throw new Error("Session ended.");
  const response = await fetch("/api", {
    method: "POST", cache: "no-store", credentials: "omit", redirect: "error",
    headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
    body: JSON.stringify(body), signal: AbortSignal.timeout(20000)
  });
  if (response.status === 403 && !expired) endSession();
  const remaining = response.headers.get("X-Office-Remaining");
  if (remaining !== null) scheduleExpiry(Date.now() + Number(remaining) * 1000);
  const result = await response.json();
  if (!checkSession()) throw new Error("Session ended.");
  if (!response.ok || result.error) throw new Error(result.error || "Request failed.");
  return result;
}

const employee = role => state.employees.find(person => person.role === role);
const task = () => state?.tasks.find(item => item.id === selectedTask);
const projectName = id => state.projects.find(project => project.id === id)?.name || id;
const teammate = person => person.name === person.role ? person.role :
  person.name + " · " + person.role;
const identity = person => person.id === person.role ? teammate(person) : teammate(person) + " · " + person.id;

let people = [], selected = -1, page = 0, routes = [];
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
let paused = reducedMotion.matches;
let attachment = null;
const purring = false, inspecting = false;
let elapsed = 0, lastFrame = 0, previousTask;
function personTask(role) {
  const rows = state.tasks.filter(t => t.role === role && (!filter.value || t.project === filter.value));
  return rows.find(t => t.status === "active") || rows.find(t => t.status === "open") || rows.at(-1);
}
function visit(role) {
  const item = personTask(role);
  if (!item && (state.readOnly || employee(role)?.assignable === false)) {
    renderTeam(role);
    write("team-help",teammate(employee(role))+" · "+employee(role).state);
    return;
  }
  if (!item) {
    byId("new-task").click();
    byId("role").value = role;
    return;
  }
  selectedTask = item.id;
  clearReply();
  renderTasks();
  byId("detail").focus();
  byId("detail").scrollIntoView({block:"nearest"});
}
function renderTeam(role) {
  people = state.employees.map(person => {
    const item = personTask(person.role);
    const status = item?.status === "active" ? "running" : item?.status || person.state || "ready";
    const location=state.locations.find(row=>row.role===person.role);
    return {...person, state:status, task:item?.id || person.task,
      assignmentRoom:location?.room, load:location?.workload,
      health:location?.attention?"attention":person.health};
  });
  selected = people.findIndex(p => p.role === role);
  if (selected >= 0 && previousTask !== selectedTask) page = Math.floor(selected / 6);
  previousTask = selectedTask;
  const count = Math.max(1, Math.ceil(people.length / 6));
  page = Math.min(count-1, Math.max(0,page));
  write("room-number", (page+1)+" / "+count);
  byId("previous").disabled = page === 0;
  byId("next").disabled = page+1 >= count;
  const focus = document.activeElement?.dataset.staff;
  const section = document.activeElement?.parentElement?.id;
  for (const id of ["pins","roster"]) {
    const list = byId(id);
    list.replaceChildren();
    people.slice(page*6,page*6+6).forEach((person,i) => {
      const btn = element("button","");
      btn.dataset.staff = person.id;
      btn.setAttribute("aria-pressed", person.role === role);
      const label = teammate(person).replaceAll("-"," ");
      const text = person.assignmentRoom==="meeting" ? "Meeting prep" :
        person.health==="attention" ? "Needs review" : person.state;
      btn.setAttribute("aria-label", label+" · "+text+" · "+person.load+" open tasks");
      if (id === "pins") btn.textContent = i+1;
      else {
        const number = element("span",i+1);
        number.style.backgroundColor = colors[i];
        btn.append(number,element("strong",label),element("small",text+" · "+person.load));
        if (state.company_actions && person.role!=="coordinator") {
          btn.draggable=true;
          btn.ondragstart=e=>{draggedRole=person.role; e.dataTransfer.setData("text/plain","Team member");};
          btn.ondragend=()=>{draggedRole=null;};
        }
      }
      btn.onclick = () => visit(person.role);
      list.append(btn);
      if (section === id && focus === person.id) btn.focus({preventScroll:true});
    });
  }
  write("team-help", state.hint || "Choose a teammate to see their task or assign work.");
  paintRoomBackground();
  drawLiveFrame();
}
onRoomRestored(() => {
  if (!state || !checkSession()) return;
  paintRoomBackground();
  drawLiveFrame();
});
function showAttachment(source, recipient, revision){
  const from=people.findIndex(p=>p.role===source);
  const to=people.findIndex(p=>p.role===recipient);
  if(from<0 || to<0 || from===to || document.hidden)return;
  const strip=element("canvas","");
  strip.width=120;strip.height=40;
  strip.setAttribute("aria-hidden","true");
  byId("notice").replaceChildren(strip, element("span",
    source+" → "+recipient+" · Reply attached to the local draft. Sending needs separate approval."));
  attachment={from,to,revision,start:performance.now()};
  drawLiveFrame();
}
function drawLiveFrame(){
  draw(elapsed);
  if(!attachment)return;
  const {from,to,revision,start}=attachment;
  const strip=byId("notice").querySelector("canvas");
  if(!strip || state.revision>revision){
    if(strip)write("notice","");
    attachment=null;
    return;
  }
  const progress=paused || reducedMotion.matches ? 1 : Math.min(1,(performance.now()-start)/1700);
  // The compact pair stays visible at the confirmation area, even across room pages.
  const mini=strip.getContext("2d");
  mini.clearRect(0,0,strip.width,strip.height);
  avatar(mini,14,35,from%6,1,false,false);
  avatar(mini,105,35,to%6,1,false,false);
  attachmentClip(mini,[31,24],[88,24],progress);
  if(progress===1){
    attachment=null;
    return;
  }
  // Both room layouts position the employee pins after each frame.
  if(Math.floor(from/6)===page && Math.floor(to/6)===page){
    const anchor=i=>{
      const {left,top}=byId("pins").children[i%6].style;
      return [parseFloat(left)*floor.width/100,parseFloat(top)*floor.height/100-42];
    };
    attachmentClip(ctx,anchor(from),anchor(to),progress);
  }
}
for (const [id,delta] of [["next",1],["previous",-1]]) {
  byId(id).onclick = () => { page+=delta; renderTeam(task()?.role); };
}
byId("layout").onclick = () => {
  isometric=!isometric;
  write("layout", isometric ? "Classic view" : "Isometric view");
  renderTeam(task()?.role);
};
byId("lighting").onclick = () => {
  night=!night;
  write("lighting", night ? "Daylight" : "Night");
  renderTeam(task()?.role);
};
function motionLabel() {write("motion", paused ? "Play animation" : "Pause animation");}
function setMotionPause(value){
  paused=value;
  motionLabel();
  if(attachment)drawLiveFrame();
}
byId("motion").onclick = () => setMotionPause(!paused);
reducedMotion.addEventListener("change",()=>setMotionPause(reducedMotion.matches));
motionLabel();
function animate(now) {
  if (expired) return;
  if (!paused && !document.hidden && state && now-lastFrame >= 50) {
    elapsed+=Math.min(.1,(now-lastFrame)/1000);
    lastFrame=now;
    drawLiveFrame();
  }
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);

let lastDay;
function localDay() {
  const now=new Date();
  return new Date(now-now.getTimezoneOffset()*60000).toISOString().slice(0,10);
}
function renderWorkspace() {
  lastDay=localDay();
  const { totals, projects, employees } = state;
  show("workspace", true);
  show("workspace-views", state.company_actions);
  show("new-task", !state.readOnly);
  show("new-goal", !state.readOnly);
  show("profiles", employees.length);
  show("routines", !state.readOnly || state.cycles.length);
  show("workflows", state.workflows.kind);
  write("decisions", "Decision center" + (state.inbox.length ? " · " + state.inbox.length : ""));
  renderCycles();
  renderRooms();
  write("domain", state.domain || "Workspace");
  write("name", state.name);
  write("revision", "Workspace revision " + state.revision);
  const count = (n, label) => n + " " + label + (n === 1 ? "" : "s");
  write("summary", [count(projects.length, "project"), count(employees.length, "employee"),
    count(totals.open, "open task")].join("  ·  "));
  const issues = [
    ...totals.decisions.map(item => "Decision · " + item),
    ...totals.risks.map(item => "Risk · " + item),
  ];
  const pending = state.tasks.filter(t => t.reviewable);
  const due = state.cycles.reduce((n, c) => n + c.due + c.missed, 0);
  const reviewCount = totals.pending + pending.length;
  const overdue = state.tasks.filter(t => t.due && t.due < lastDay && t.status !== "done");
  issues.push(...overdue.map(t => "Overdue · " + t.due + " · " + t.role + " · " + t.title));
  issues.push(...pending.map(t => "Review · " + t.role + " · " + t.title));
  if (due) issues.push(count(due, "scheduled task") + " ready in Daily routines");
  if (totals.pending) issues.push(count(totals.pending, "deliverable") + " awaiting review");
  if (totals.uncertain) issues.push(count(totals.uncertain, "uncertain outcome") + " — check before acting.");
  write("counts", [overdue.length && overdue.length+" overdue", due && due+" due", count(totals.decisions.length, "decision"), count(totals.risks.length, "risk"),
    count(reviewCount, "review"), totals.uncertain && totals.uncertain + " uncertain"].filter(Boolean).join("   ·   "));
  byId("issues").replaceChildren(...(issues.length ? issues : ["No outstanding items."]).map(item => element("li", item)));
  const current = filter.value;
  filter.replaceChildren(new Option("All projects", ""), ...projects.map(p => new Option(p.name, p.id)));
  if (projects.some(p => p.id === current)) filter.value = current;
  if (create.open) updateChoices();
  renderTasks();
}

function clearReply() {
  write("answer", "");
  byId("feedback").value = "";
  show("decision", false);
  show("reply", false);
  write("reveal", "Show reply");
}

function renderTasks() {
  const visible = state.tasks.filter(item => !filter.value || item.project === filter.value);
  const current = visible.find(item => item.id === selectedTask) || visible[0];
  const list = byId("tasks");
  if (selectedTask !== current?.id) clearReply();
  selectedTask = current?.id;
  renderTeam(current?.role);
  renderBoard(visible);
  show("detail", current);
  if (!current) {
    list.replaceChildren(element("p", state.readOnly ? "No recorded tasks." : "No tasks here yet. Create a new task to get started."));
    return;
  }
  // Reuse the same buttons so new receipts and revisions don't interrupt keyboard users.
  const buttons = new Map(Array.from(list.children, button => [button.dataset.task, button]));
  visible.forEach((item, index) => {
    let button = buttons.get(item.id);
    if (!button) {
      button = element("button", "");
      button.dataset.task = item.id;
      button.addEventListener("click", () => {
        if (selectedTask !== item.id) clearReply();
        selectedTask = item.id;
        write("notice", "");
        renderTasks();
        if (matchMedia("(max-width: 760px)").matches) byId("detail").focus();
      });
    }
    buttons.delete(item.id);
    button.setAttribute("aria-pressed", String(selectedTask === item.id));
    const label = element("span", "", "label");
    label.append(element("strong", item.title), element("small",
      [employee(item.role) ? teammate(employee(item.role)) : item.role, projectName(item.project)].join(" · ")));
    if (item.due) label.append(element("small", (item.wave==null?"":"Wave "+item.wave+" · ")+"Due "+item.due));
    if (item.scheduled_at) label.append(element("small",item.scheduled_at));
    if (item.draft) label.append(element("small", item.draft.answer ? "Reply available" :
      [clients[item.draft.provider], item.draft.status].filter(Boolean).join(" · "), "receipt"));
    const badge = element("span", item.status, "badge");
    badge.dataset.status = item.status;
    button.replaceChildren(label, badge);
    if (list.children[index] !== button) list.insertBefore(button, list.children[index] || null);
  });
  buttons.forEach(button => button.remove());

  const { title, role, status, draft, project, id } = current;
  write("task-title", title);
  write("task-project", projectName(project) + " · " + (current.native ? "Managed by the coordinator" : id));
  write("assignee", employee(role) ? identity(employee(role)) : role);
  write("status", status);
  byId("status").dataset.status = status;
  const waiting = current.needs?.map(i => state.tasks.find(t => t.id === i)).filter(t => t?.status !== "done");
  write("criteria", [current.scheduled_at && "Scheduled " + current.scheduled_at, current.wave && "Wave " + current.wave, current.due && "Due " + current.due,
    current.criterion, current.blocked && (waiting?.length ? "Waiting for " + waiting.map(t=>t.role).join(", ") :
      "Check employee binding"), current.retry && "One correction · original recipient only"].filter(Boolean).join(" · "));
  show("decision",current.reviewable && !byId("reply").hidden);
  show("correction",!current.retry);
  show("escalate",current.retry);
  show("documents",state.documents && !current.native && !current.blocked && !current.reference &&
    !current.retry && !current.draft && ["open","active"].includes(current.status));
  show("document-attached",current.reference==="document");
  const stage = renderStage(current);
  show("change", !stage && !current.native && (status === "active" || (!current.blocked && ["open", "paused"].includes(status))));
  write("change", status === "active" ? actions.pause : actions.start);
  show("request", !stage && !current.native && !current.blocked && status === "active" && !draft);
  show("draft", draft);
  if (!draft?.answer) clearReply();
  if (draft) {
    const statusText = draft.provider === "chat" && draft.status === "queued" ?
      "Waiting for the Codex coordinator" : draft.status === "uncertain" ?
      "Delivery unconfirmed. Check the original request. Do not resend." : draft.status;
    write("receipt", [clients[draft.provider], draft.name, statusText].filter(Boolean).join(" · "));
    show("reveal", draft.answer);
  }
  renderClient();
}

const stageFor = id => state.stages.find(row => row.members.includes(id));
function renderStage(current) {
  const offer = !current.blocked && current.needs?.length && !current.reference &&
    !current.retry && !current.draft && ["open","active"].includes(current.status);
  const attached = current.reference==="reply";
  show("goal-tools", current.wave || offer || attached);
  show("reference", offer);
  if (offer) choices("source-task",current.needs.map(id=>{
    const t = state.tasks.find(item=>item.id===id);
    return [id,t.role+" · "+t.title];
  }),field("source-task"));
  if (!current.wave) {
    for (const id of ["stage","stage-pause","stage-resume"]) show(id,false);
    write("stage-info",attached ? "Selected reply attached" : "");
    return;
  }
  const stage = stageFor(current.id);
  const scope = current.id.slice(0, current.id.lastIndexOf("-")+1);
  const group = state.tasks.filter(t => t.id.startsWith(scope));
  const fresh = group.every(t => t.status === "open" && !t.draft);
  const bound = group.every(t => employee(t.role)?.chat);
  show("stage", !stage && fresh && bound);
  show("stage-pause", stage && !["complete","paused"].includes(stage.status));
  show("stage-resume", stage && ["paused","changed","blocked"].includes(stage.status));
  const hint = {
    paused: "Review remaining requests before resuming.",
    uncertain: "Verify the original receipt. Do not send again.",
    blocked: "Check decisions, skills and employee availability.",
    changed: "Review the updated messages before resuming.",
    ready: "The next wave is ready for the coordinator.",
    waiting: "Pause before accepting if you want to pass a reply to the next wave."
  };
  write("stage-info", stage ?
    "Autopilot · " + stage.completed + "/" + stage.members.length + " accepted · " +
      stage.status + " " + (hint[stage.status] || "") :
    !fresh ? "Manual goal" : bound ? "Start manually or approve all waves." :
    "Manual goal · Autopilot needs a bound chat for each worker.");
  if (attached) byId("stage-info").append(" · Selected reply attached");
  return stage;
}
for (const action of ["stage","stage-pause","stage-resume"])
  handle(action,()=>preview({action,task:selectedTask}));
handle("handoff",()=>preview({action:"handoff",task:selectedTask,source:field("source-task")}));

handle("documents", async () => {
  const task = selectedTask;
  const generation = visibilityGeneration;
  const {items} = await api({op:"components",task});
  if (generation !== visibilityGeneration || document.hidden || selectedTask !== task) return;
  if (!items.length) throw new Error("No eligible accepted text in this project.");
  choices("document-options",items.map(item=>[JSON.stringify(item),
    item.delivery+" · v"+item.version+" · "+item.component]));
  panel("document-panel");
});
handle("attach-text",()=>preview({action:"component",task:selectedTask,
  ...JSON.parse(field("document-options"))}));

function renderClient() {
  const provider = byId("provider").value;
  const desktop = provider === "openbot";
  const bound = employee(task()?.role)?.chat;
  const available = { openbot: !!byId("agent").value, codex: state.codex, chat: bound };
  show("agents", desktop && byId("agent").options.length);
  show("discover", desktop);
  show("review-send", available[provider]);
  write("guidance", {
    openbot: "Load agents from your local OpenBot Desktop to choose a recipient.",
    codex: state.codex ? "Uses the isolated Codex CLI profile." : "An approved Codex CLI profile is required for this session.",
    chat: bound ? "An active Codex coordinator must deliver this request to the verified chat." :
      "This employee needs a verified Codex chat binding."
  }[provider]);
}

async function refresh() {
  if (poll || busy || !checkSession()) return;
  const request = (async () => {
    if (!document.hidden && !document.querySelector("dialog[open]") &&
        state?.cycles.some(c=>c.automatic && c.due && !c.skipped && !c.missed)) {
      await api({op:"pulse"});
    }
    if (!document.hidden && !document.querySelector("dialog[open]")) {
      const candidates = state?.stages.filter(row=>row.status==="ready");
      const ready = candidates?.length && candidates[stageCursor++ % candidates.length];
      if (ready) {
        try { await api({op:"advance",task:ready.task}); }
        catch { write("notice","Check the stage and employee availability before continuing."); }
      }
    }
    return api({op:"state"});
  })();
  poll = request;
  try {
    const next = await request;
    if (poll !== request) return;
    const changed = localDay() !== lastDay || JSON.stringify(next) !== JSON.stringify(state);
    if (changed) {
      if (JSON.stringify(next.tasks.find(item => item.id === selectedTask)?.draft) !== JSON.stringify(state && task()?.draft)) {
        clearReply();
      }
      if (state && next.revision !== state.revision && byId("people-panel").open) {
        byId("people-panel").close();
        write("notice","Assignments changed. Reopen People to check the latest information.");
      }
      if (state && (next.revision !== state.revision ||
          (byId("inbox-panel").open && JSON.stringify(next.inbox) !== JSON.stringify(state.inbox)))) {
        if (document.querySelector(".operations[open]")) {
          clearOperations();
          write("notice","Workspace updated. Reopen the panel to review the latest information.");
        }
      }
      if (state && byId("activity-panel").open) {
        byId("activity-panel").close();
        write("notice","Workspace updated. Reopen Team activity to see the latest records.");
      }
      state = next;
      renderWorkspace();
    }
    if(!byId("business").hidden && !document.hidden)await loadBusiness(changed);
    if (poll !== request) return;
    write("connection", "Live");
    byId("connection").classList.add("live");
    write("warning", "");
    if (approval && confirmDialog.open && state.revision !== approval.revision) {
      confirmDialog.querySelector(".error").textContent = "The workspace changed. Cancel and review again.";
      byId("approve").disabled = true;
    }
  } catch {
    if (poll !== request) return;
    clearReply();
    byId("activity-panel").close();
    const clearCompanyView = byId("company-panel").open || Object.hasOwn(companyActions,approval?.action);
    if (confirmDialog.open) dismissReview();
    if (clearCompanyView) {
      clearOperations();
      clearCompany();
    }
    if (!byId("business").hidden) leaveBusiness();
    byId("connection").classList.remove("live");
    write("connection", "Reconnecting");
    write("warning", "Updates paused. Displayed information may be stale. Retrying…");
  } finally {
    if (poll === request) poll = null;
  }
}

function handle(id, callback, event = "click") {
  byId(id).addEventListener(event, async e => {
    e.preventDefault();
    if (busy) return;
    const dialog = e.target.closest("dialog");
    const output = dialog?.querySelector(".error") || byId("notice");
    const focused = document.activeElement;
    byId("notice").classList.remove("success");
    output.textContent = "";
    // Discard any projection requested before this action.
    poll = null;
    busy = true;
    byId("workspace").inert = true;
    if (dialog) dialog.inert = true;
    try {
      await callback(e);
    } catch (error) {
      output.textContent = id === "approve" ?
        error.message + " Check the current task before making another request." : error.message;
      output.scrollIntoView({ block: "nearest" });
    } finally {
      busy = false;
      byId("workspace").inert = false;
      if (dialog) dialog.inert = false;
      if (document.activeElement === document.body) focused.focus({ preventScroll: true });
      await refresh();
      if (id === "approve" && !confirmDialog.open && byId("business").hidden && task()) {
        byId("detail").focus({ preventScroll: true });
        byId("detail").scrollIntoView({ block: "nearest" });
      }
    }
  });
}

async function preview(params) {
  const { revision } = state;
  const { action } = params;
  const assignment = params.task ? state.tasks.find(t=>t.id===params.task) : params;
  const generation = visibilityGeneration;
  const result = await api({ op: "preview", revision, ...params });
  if (document.hidden || generation !== visibilityGeneration) return;
  if (!result.digest && ["business-import","business-correct"].includes(action)) return result;
  approval = { digest: result.digest, revision, action };
  if(action==="handoff"){
    approval.source=state.tasks.find(t=>t.id===params.source)?.role;
    approval.recipient=assignment.role;
  }
  const send = action === "send";
  write("confirm-title", send ? "Review draft request" : actions[action]);
  write("review-version", "Workspace revision " + revision);
  if(["business-import","business-correct","business-disable","business-exclude"].includes(action)){
    showImportImpact(result);
  }
  write("exact", result.title);
  const fields = [
    ["Project", projectName(assignment.project)],
    ["Task ID", params.task],
    ["Role", assignment.role],
    ["Employee ID", employee(assignment.role)?.id],
    ["Recipient", result.recipient],
    ["Client", clients[params.provider]],
    ["Agent ID", params.agent],
    ["Version", result.version]
  ];
  byId("review").replaceChildren(...fields.filter(([, value]) => value).flatMap(([key, value]) =>
    [element("dt", key), element("dd", value)]));
  write("scope", send ? "Only the message above will be sent. One draft may use your model quota." :
    ["stage","stage-resume"].includes(action) ? "Authorize the coordinator to deliver the outstanding requests above using your Codex quota. Further waves wait for your acceptance." :
    action === "component" ? "This stores one selected text locally. Review delivery separately. No file is sent." :
    action === "handoff" ? "The accepted reply will be included in this request. Sending needs separate approval." :
    action === "pause" ? "This pauses local work. An already sent request cannot be recalled." :
    "This changes the local workspace only.");
  write("approve", actions[action]);
  byId("approve").disabled = false;
  confirmDialog.querySelector(".error").textContent = "";
  confirmDialog.showModal();
  if(byId("import-impact").childElementCount){
    byId("import-impact").focus({preventScroll:true});
    confirmDialog.scrollTop=0;
  }
}

handle("approve", async () => {
  byId("approve").disabled = true;
  const { digest, action, source, recipient, revision } = approval;
  const result = await api({ op: "confirm", digest });
  if (!result.ok) throw new Error("Could not verify the outcome. Check the task before trying again.");
  dismissReview();
  if (Object.hasOwn(companyActions,action) || ["goal","note","staff","decision","component","cycle-auto","cycle-create","cycle-tick","cycle-pause","cycle-resume"].includes(action) || action.startsWith("rule-")) {
    for (const panel of document.querySelectorAll(".panel[open]")) panel.close();
    if (["goal","fact-work","meeting","experiment"].includes(action)) {filter.value=""; selectedTask=result.task; clearReply();}
  }
  if (action === "return" || action === "accept") clearReply();
  if (action === "create") {
    create.close();
    filter.value = byId("project").value;
    selectedTask = result.task;
    clearReply();
  }
  byId("notice").classList.add("success");
  write("notice", ({
    send:"Request recorded. Check the draft status below.",
    return:"Correction prepared. Review the new request before sending.",
    stage:"Stage authorized. The bound coordinator can collect queued requests.",
    handoff:"Reply attached to the local draft. Sending needs separate approval.",
    goal:"Plan added. Start a task when ready.",
    note:"Private note saved.",
    decision:"Local decision recorded.",
    staff:"Roles added. Check procedures and chat connections before assigning work.",
    "rule-create":"Rule saved. Record an event in Event rules to preview matching tasks.",
    "rule-event":"Matching tasks created locally.",
    "rule-pause":"Rule paused.",
    "business-record":"Saved in the private company journal.",
    "business-void":"Report voided. History preserved.",
    "business-import":"Activity imported. Review the source and coverage in Company.",
    "business-correct":"Correction saved. Previous versions remain in the journal.",
    "business-disable":"Imports stopped. Existing figures are marked stale.",
    "business-exclude":"Source withdrawn. Its activity is excluded from reports.",
    "rule-resume":"Rule resumed.",
    "cycle-create":"Routine saved. Review due tasks in Daily routines.",
    "cycle-tick":"Due tasks added locally."
  })[action] || "Workspace updated.");
  if(action==="handoff")showAttachment(source,recipient,revision+1);
});

function updateChoices(initial = false) {
  const projects = state.projects.filter(p => p.status === "open");
  const project = byId("project");
  const role = byId("role");
  const id = initial ? filter.value : project.value;
  const previous = role.value;
  const employeeId = role.selectedOptions[0]?.dataset.employee;
  const changedRole = !initial && (!previous || employee(previous)?.id !== employeeId);
  const closedProject = !initial && !projects.some(p => p.id === id);
  project.replaceChildren(...projects.map(p => new Option(p.name, p.id, false, p.id === id)));
  role.replaceChildren(...state.employees.filter(e=>e.assignable!==false).map(person => {
    const option = new Option(identity(person), person.role, false, !initial && previous === person.role);
    option.dataset.employee = person.id;
    return option;
  }));
  if (changedRole) role.prepend(new Option("Choose an employee", "", false, true));
  if (closedProject) project.prepend(new Option("Choose an open project", "", false, true));
  const ready = projects.length && state.employees.length;
  if (!ready || changedRole || closedProject || initial) {
    create.querySelector(".error").textContent = !ready ? "An open project and an employee are required." :
      (changedRole || closedProject ? "Assignment changed. Choose the project and employee again." : "");
  }
  byId("review-create").disabled = !ready;
}

byId("new-task").addEventListener("click", () => {
  byId("title").value = "";
  updateChoices(true);
  create.showModal();
});
handle("create-form", () => preview({
  action: "create", title: byId("title").value, role: byId("role").value, project: byId("project").value
}), "submit");
handle("change", () => preview({ action: task().status === "active" ? "pause" : "start", task: selectedTask }));
handle("discover", async () => {
  byId("agent").replaceChildren();
  renderClient();
  const { agents } = await api({ op: "agents" });
  if (!agents.length) throw new Error("No OpenBot agents found.");
  byId("agent").replaceChildren(...agents.map(agent => new Option(agent.name + " · " + agent.id, agent.id)));
  renderClient();
});
handle("review-send", () => {
  const provider = byId("provider").value;
  return preview({ action: "send", task: selectedTask, provider,
    ...(provider === "openbot" ? { agent: byId("agent").value } : {}) });
});
handle("reveal", async () => {
  if (!byId("reply").hidden) return clearReply();
  const result = await api({ op: "answer", task: selectedTask });
  write("answer", result.answer);
  show("reply", true);
  show("decision", task()?.reviewable);
  write("reveal", "Hide reply");
});

// A native close event is queued. Clear the reviewed text before focus returns.
function dismissReview() {
  approval = null;
  byId("import-impact").replaceChildren();
  write("exact", "");
  write("review-version", "");
  byId("review").replaceChildren();
  confirmDialog.querySelector(".error").textContent = "";
  byId("approve").disabled = true;
  confirmDialog.close();
}
confirmDialog.querySelector(".cancel").addEventListener("click", dismissReview);
confirmDialog.addEventListener("cancel", e => {
  e.preventDefault();
  if (!busy) dismissReview();
});
for (const dialog of [create, ...document.querySelectorAll(".panel")]) {
  dialog.querySelector(".cancel").addEventListener("click", () => dialog.close());
  dialog.addEventListener("cancel", e => { if (busy) e.preventDefault(); });
}
filter.addEventListener("change", renderTasks);
byId("provider").addEventListener("change", renderClient);
byId("refresh").addEventListener("click", refresh);
if (expired) endSession();
else {
  scheduleExpiry(deadline);
  refresh();
}
setInterval(() => { if (!expired && !document.hidden) refresh(); }, 3000);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    attachment=null;
    if(byId("notice").querySelector("canvas"))write("notice","");
    clearReply();
    visibilityGeneration++;
    leaveBusiness();
    byId("document-panel").close();
    byId("company-panel").close();
    if (confirmDialog.open && (Object.hasOwn(companyActions,approval?.action) || ["handoff","component","stage","stage-resume","send"].includes(approval?.action))) {
      dismissReview();
    }
    byId("people-panel").close();
    byId("activity-panel").close();
    clearActivity();
  }
  else refresh();
});
window.addEventListener("pagehide", event => {
  if (event.persisted && !expired) endSession();
});
window.addEventListener("pageshow", event => {
  if (event.persisted && !expired) endSession();
});

// Board transitions use the same local preview and confirmation as keyboard controls.
let moving;
function renderBoard(rows) {
  const board = byId("board");
  show("tasks", board.hidden);
  if (board.hidden) return;
  const focused = board.contains(document.activeElement) && document.activeElement.dataset.card;
  const laneFor = t => t.native ? "other" : ["open","active","paused"].includes(t.status) ? t.status : "other";
  const lanes = [["open","Planned"],["active","Active"],["paused","Paused"],["other","Done & project work"]];
  board.replaceChildren(...lanes.map(([key, name]) => {
    const section = element("section", "");
    section.dataset.lane = key;
    section.setAttribute("aria-label", name);
    const members = rows.filter(t => laneFor(t) === key);
    section.append(element("h3", name + " · " + members.length));
    for (const item of members) {
      const button = element("button", item.title);
      button.dataset.card = item.id;
      button.append(element("small", [item.role, item.scheduled_at, item.native ? item.status : "",
        item.blocked ? "Waiting" : item.reviewable ? "Review" : item.due].filter(Boolean).join(" · ")));
      button.setAttribute("aria-pressed", String(item.id === selectedTask));
      button.onclick = () => {
        if (selectedTask !== item.id) clearReply();
        selectedTask = item.id;
        renderTasks();
        byId("detail").focus();
      };
      button.draggable = !stageFor(item.id) && (key === "active" || (!item.blocked && key !== "other"));
      button.ondragstart = e => {
        moving = item;
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", "Office task");
      };
      button.ondragend = () => { moving = null; board.querySelectorAll(".target").forEach(n => n.classList.remove("target")); };
      section.append(button);
    }
    const allowed = () => moving && !busy && rows.includes(moving) &&
      (key === "active" && ["paused","open"].includes(moving.status) || key === "paused" && moving.status === "active");
    section.ondragover = event => {
      if (allowed()) { event.preventDefault(); section.classList.add("target"); }
    };
    section.ondragleave = () => section.classList.remove("target");
    section.ondrop = event => {
      event.preventDefault();
      if (!allowed()) return;
      selectedTask = moving.id;
      moving = null;
      clearReply();
      renderTasks();
      byId("change").click();
    };
    return section;
  }));
  if (focused) Array.from(board.querySelectorAll("button")).find(b => b.dataset.card===focused)?.focus({preventScroll:true});
}
byId("board-toggle").onclick = () => {
  const board = byId("board");
  board.hidden = !board.hidden;
  byId("board-toggle").setAttribute("aria-pressed", String(!board.hidden));
  write("board-toggle", board.hidden ? "Board" : "List");
  renderTasks();
};

function panel(id) {
  const d = byId(id);
  d.querySelector(".error").textContent = "";
  d.showModal();
}
const field = id => byId(id).value;
setupBusiness();
byId("new-goal").onclick = () => panel("planner");
handle("goal-form", () => preview({action:"goal", title:field("goal-title"), due:field("due")}), "submit");
handle("accept", () => preview({action:"accept", task:selectedTask}));
handle("return", () => preview({action:"return", task:selectedTask, text:field("feedback")}));

function choices(id, items, selected) {
  byId(id).replaceChildren(...items.map(([value,name])=>new Option(name, value, false, value===selected)));
}
async function loadProfile() {
  for (const id of ["profile-name","history","performance","notes","practice","training"]) byId(id).replaceChildren();
  byId("memo").value = "";
  const result = await api({op:"profile", employee:field("person"), project:field("scope-project")});
  if (result.id !== field("person") || result.project !== field("scope-project")) return;
  const avatar = byId("portrait").getContext("2d");
  avatar.fillStyle="#262540";
  avatar.fillRect(0,0,7,7);
  const marker=parseInt(result.avatar,16);
  avatar.fillStyle=["#a699ff","#ffbd87","#fa93b1","#6dd7bb"][marker%4];
  for (let y=1;y<=5;y++) for (let x=1;x<=3;x++) {
    if (marker & (1 << (y*3+x))) {avatar.fillRect(x,y,1,1);avatar.fillRect(6-x,y,1,1);}
  }
  write("profile-name", result.name + " · #" + result.avatar);
  write("training",result.guidance.sha256 ? "Assigned procedure · " +
    [result.guidance.origin,result.guidance.version,result.guidance.sha256.slice(0,8)].filter(Boolean).join(" · ") :
    "No active procedure");
  if (result.playbook.role) {
    const details=element("details","");
    details.append(element("summary","Suggested practice"),element("p",result.playbook.procedure),
      element("p",result.playbook.criteria.join(" ")),element("p","Suggested tools · "+result.playbook.tools.join(", ")),
      element("p",result.playbook.qualification));
    byId("practice").append(details);
  }
  write("performance", result.completed + " of " + result.assigned + " Office drafts accepted");
  byId("history").replaceChildren(...result.history.map(t=>element("li",t.status+" · "+t.title)));
  byId("notes").replaceChildren(...result.notes.map(n=>element("li",n.kind+" · "+n.text)));
}
handle("profiles", async () => {
  choices("person",state.employees.map(p=>[p.id,teammate(p)]),employee(task()?.role)?.id);
  choices("scope-project",state.projects.map(p=>[p.id,p.name]),task()?.project || filter.value);
  await loadProfile();
  panel("people-panel");
});
for (const id of ["person","scope-project"]) handle(id, loadProfile, "change");
byId("people-panel").onclose = () => {
  for (const id of ["profile-name","history","performance","notes","practice","training"]) byId(id).replaceChildren();
  byId("memo").value="";
};
handle("save-memo",()=>preview({action:"note", employee:field("person"),project:field("scope-project"),
  kind:field("kind"),text:field("memo")}));

async function guide() {
  const book=await api({op:"playbook",role:field("profession")});
  if (field("profession")!==book.role) return;
  const items = element("ul","");
  items.append(...book.criteria.map(c=>element("li",c)));
  byId("guides").replaceChildren(element("p",book.procedure),element("h3","Acceptance checks"),items,
    element("h3","Suggested tools"),element("p",book.tools.join(" · ")),
    element("h3","Practice case"),element("p",book.qualification));
}
function selectProfession() {
  choices("profession",state.teams[field("sector")].map(r=>[r,r]),task()?.role);
  return guide();
}
handle("library",async()=>{
  choices("sector",Object.keys(state.teams).map(k=>[k,k]),state.domain);
  await selectProfession();
  panel("playbooks");
});
handle("sector",selectProfession,"change");
handle("profession",guide,"change");

function clearAdvice() {
  write("team-fit", "");
  byId("recommendations").replaceChildren();
  show("staff", false);
}
function clearOperations() {
  if (approval && (Object.hasOwn(companyActions,approval.action) || approval.action === "component" || approval.action === "decision" || approval.action === "staff" ||
      approval.action.startsWith("rule-"))) {
    dismissReview();
  }
  for (const dialog of document.querySelectorAll(".operations")) {
    if (dialog.open) dialog.close();
    for (const input of dialog.querySelectorAll("input")) input.value = "";
    for (const list of dialog.querySelectorAll("ul, select, .error")) list.replaceChildren();
  }
  write("event-kind", "");
  clearAdvice();
}
for (const dialog of document.querySelectorAll(".operations")) {
  dialog.addEventListener("close", () => {
    if (!document.querySelector(".operations[open]")) clearOperations();
  });
}
byId("team-builder").onclick = () => panel("builder-panel");
byId("brief").oninput = clearAdvice;
handle("advice-form", async () => {
  clearAdvice();
  const brief = field("brief");
  const result = await api({op:"advice", brief});
  if (!byId("builder-panel").open || field("brief") !== brief) return;
  write("team-fit", "Suggested team · " + result.domain);
  byId("recommendations").replaceChildren(...result.roles.map(role => {
    const item = element("li", "");
    item.append(element("strong", role.role + " · " + role.match), element("p", role.reason),
      element("small", role.readiness));
    if (role.tools.length) item.append(element("small", "Suggested tools · " + role.tools.join(", ")));
    return item;
  }));
  show("staff", result.roles.some(role => role.addable));
}, "submit");
handle("staff", () => preview({action:"staff", brief:field("brief")}));

function rowButton(id, action, label) {
  const button = element("button", label);
  button.dataset.item = id;
  button.dataset.action = action;
  return button;
}
byId("decisions").onclick = () => {
  const rows = state.inbox.map(issue => {
    const item = element("li", "");
    const badge = element("span", (issue.priority === "high" ? "Urgent · " : "") + issue.kind, "badge");
    if (issue.priority === "high") badge.dataset.status = "pending";
    item.append(badge, element("strong", issue.title), element("p", issue.reason),
      element("div", issue.recommendation));
    const buttons = element("div", "", "row-actions");
    if (issue.task) buttons.append(rowButton(issue.id, "open", "Open task"));
    for (const option of issue.options) {
      buttons.append(rowButton(issue.id, option, option === "approve" ? "Approve" : "Decline"));
    }
    if (buttons.childElementCount) item.append(buttons);
    return item;
  });
  byId("inbox").replaceChildren(...(rows.length ? rows : [element("li", "No outstanding decisions.")]));
  panel("inbox-panel");
};
handle("inbox", e => {
  const {item, action} = e.target.dataset;
  const issue = state.inbox.find(row => row.id === item);
  if (!issue) return;
  if (issue.options.includes(action)) return preview({action:"decision", id:item, outcome:action});
  const target = state.tasks.find(t => t.id === issue.task);
  if (action !== "open" || !target) return;
  byId("inbox-panel").close();
  clearReply();
  filter.value = target.project;
  selectedTask = target.id;
  renderTasks();
  requestAnimationFrame(() => { if (!expired) byId("detail").focus(); });
});

byId("workflows").onclick = () => {
  const {kind, rules, roles} = state.workflows;
  if (!kind) return;
  write("event-kind", "Event · " + kind + ". Matches ignore case. No messages are sent.");
  choices("rule-role", roles.map(role => [role, teammate(employee(role))]), task()?.role);
  show("rule-form", roles.length);
  show("event-form", rules.some(row => !row.paused && !row.blocked));
  const rows = rules.map(rule => {
    const item = element("li", "");
    const status = (rule.paused ? "Paused" : "Active") + (rule.blocked ? " · Check assignment" : "");
    item.append(element("strong", rule.title),
      element("p", rule.role + " · Contains “" + rule.condition + "” · " + status));
    const button = rule.paused ? rowButton(rule.id, "rule-resume", "Resume") :
      rowButton(rule.id, "rule-pause", "Pause");
    button.disabled = rule.paused && rule.blocked;
    item.append(button);
    return item;
  });
  const empty = roles.length ? "Create a rule to match incoming events." : "No employees are eligible for a rule.";
  byId("rules").replaceChildren(...(rows.length ? rows : [element("li", empty)]));
  panel("workflow-panel");
};
handle("rules", e => {
  const {item, action} = e.target.dataset;
  if (item && ["rule-pause","rule-resume"].includes(action)) return preview({action, id:item});
});
handle("rule-form", () => preview({action:"rule-create", title:field("rule-title"),
  role:field("rule-role"), condition:field("rule-condition")}), "submit");
handle("event-form", () => preview({action:"rule-event", event:field("event-id"),
  text:field("event-text")}), "submit");

function renderCycles() {
  write("routines","Daily routines" + (state.cycles.length ? " · "+state.cycles.length : ""));
  byId("cycles").replaceChildren(...state.cycles.map(c=>{
    const row=element("li",c.time+" "+c.timezone+(c.automatic ? " · Auto" : "")+" · "+c.role+" · "+c.title+
      (c.blocked ? " · Check binding" : c.paused ? " · Paused" : " · "+(c.due)+" due · "+c.missed+" missed · "+c.skipped+" skipped"));
    const button=element("button",c.paused?"Resume":"Pause");
    button.dataset.cycle=c.id;
    button.disabled=c.blocked && c.paused;
    row.append(button);
    return row;
  }));
  byId("tick").disabled=!state.cycles.some(c=>c.due+c.missed+c.skipped>0);
}
handle("cycles", e => {
  const id=e.target.dataset.cycle;
  if (!id) return;
  return preview({action:state.cycles.find(c=>c.id===id).paused?"cycle-resume":"cycle-pause",id});
});
byId("routines").onclick=()=>{
  byId("start-date").value=localDay();
  byId("clock").value="09:00";
  byId("automation").value="manual";
  byId("zone").value=Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  choices("repeat-role",state.employees.filter(e=>e.assignable!==false).map(e=>[e.role,teammate(e)]),task()?.role);
  choices("preset",[["","Custom"],...state.sequence.map((s,i)=>[String(i),s.time+" · "+s.title])],"");
  show("suggestions",state.sequence.length);
  byId("repeat-title").value="";
  panel("routine");
};
byId("preset").onchange=()=>{
  const row=state.sequence[field("preset")];
  byId("repeat-title").value=row?.title || "";
  if (row) { byId("repeat-role").value=row.role; byId("clock").value=row.time; }
};
handle("cycle-form",()=>preview({action:field("automation")==="auto"?"cycle-auto":"cycle-create",title:field("repeat-title"),role:field("repeat-role"),
  timezone:field("zone"),time:field("clock"),start:field("start-date")}),"submit");
handle("tick",()=>preview({action:"cycle-tick"}));

// History is projected from Office assignments. Never read a client transcript.
function clearEvidence() {
  byId("evidence").replaceChildren();
  show("evidence", false);
  show("hide-evidence", false);
}
function clearActivity() {
  activityGeneration++;
  clearEvidence();
  for (const id of ["activity-project","activity-employee","messages","files"]) {
    byId(id).replaceChildren();
  }
}
function activityScope() {
  return {project:field("activity-project"), employee:field("activity-employee"), revision:state.revision};
}
function activityEntry(label, description, request, buttonLabel) {
  const item=element("li","");
  const details=element("div","");
  details.append(element("strong",label),element("small",description));
  item.append(details);
  if (request) {
    const button=element("button",buttonLabel);
    button.setAttribute("aria-label",buttonLabel+" · "+label);
    button.onclick=async () => {
      if (busy) return;
      clearEvidence();
      const scope=activityScope();
      const dialog=byId("activity-panel");
      const error=dialog.querySelector(".error");
      error.textContent="";
      const current=()=>!expired && !document.hidden && dialog.open &&
        button.isConnected && JSON.stringify(scope)===JSON.stringify(activityScope());
      // Selection changes invalidate this response even if the request finishes later.
      const evidence=byId("evidence");
      const marker=element("span","Loading…");
      evidence.append(marker);
      show("evidence",true);
      try {
        const result=await api({...scope,...request});
        if (!current() || !marker.isConnected) return;
        if (result.preview) {
          const image=element("img","");
          image.alt=label;
          image.src=result.preview;
          evidence.replaceChildren(image);
        } else {
          evidence.replaceChildren(element("strong","Untrusted draft · "+label),
            element("p",result.answer));
        }
        show("hide-evidence",true);
        evidence.scrollIntoView({block:"nearest"});
      } catch {
        if (current() && marker.isConnected) {
          clearEvidence();
          error.textContent="Preview unavailable. Check the latest assignment and file version.";
        }
      }
    };
    item.append(button);
  }
  return item;
}

async function loadActivity(event) {
  const generation=++activityGeneration;
  clearEvidence();
  byId("messages").replaceChildren();
  byId("files").replaceChildren();
  show("activity-create",false);
  const scope=activityScope();
  const data=await api({op:"activity",...scope});
  if (generation!==activityGeneration || document.hidden ||
      JSON.stringify(scope)!==JSON.stringify(activityScope())) return false;
  const messages=data.messages.map(m=>activityEntry(m.text,m.role+" · "+m.status,
    m.reply && {op:"activity-reply",task:m.task,attempt:m.attempt},"Show reply"));
  const files=data.files.map(f=>activityEntry(f.delivery+" / "+f.component,
    "v"+f.version+" · "+f.role+" · "+f.status+" · "+f.size+" bytes",
    f.image && {op:"activity-image",delivery:f.delivery,version:f.version,component:f.component},
    "View image"));
  byId("messages").replaceChildren(...(messages.length ? messages : [element("li","No Office requests here.")]));
  byId("files").replaceChildren(...(files.length ? files : [element("li","No current files here.")]));
  if (event?.target.id==="activity-project" && scope.project) {
    filter.value=scope.project;
    clearReply();
    renderTasks();
  }
  const available=state.employees.some(p=>(!scope.employee || p.id===scope.employee) && p.assignable!==false);
  show("activity-create",available && state.projects.some(p=>p.id===scope.project && p.status==="open"));
  return true;
}
handle("activity",async()=>{
  clearReply();
  choices("activity-project",[...state.projects.map(p=>[p.id,p.name]),["","Unlinked workspace files"]],
    filter.value || task()?.project || state.projects[0]?.id);
  choices("activity-employee",[["","Whole team"],...state.employees.map(p=>[p.id,teammate(p)])],"");
  if (await loadActivity()) panel("activity-panel");
});
for (const id of ["activity-project","activity-employee"]) handle(id,loadActivity,"change");
byId("hide-evidence").onclick=clearEvidence;
byId("activity-panel").addEventListener("close",clearActivity);
byId("activity-create").onclick=()=>{
  const project=field("activity-project");
  const selected=state.employees.find(p=>p.id===field("activity-employee"));
  byId("activity-panel").close();
  byId("new-task").click();
  byId("project").value=project;
  if (selected) byId("role").value=selected.role;
};

if (!expired) setupRooms();
