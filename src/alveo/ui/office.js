const labels={
  ready:"Ready",running:"Working",proposed:"Change proposed",approve:"Review approved",
  request_changes:"Changes requested",review:"Review needed",test:"Test needed",checking:"Checking",
  repair:"Repair needed",patch:"Patch ready",exhausted:"Retry limit",reserved:"Reserved",
  failed:"Failed",blocked:"Blocked",stale:"Out of date",cancelled:"Cancelled",
  "not-sent":"Not sent","combined-failure":"Integration failed",integrate:"Integration needed",
  waiting:"Waiting",unknown:"Unknown",applied:"Patch applied",reconcile:"Check application",wave:"Next wave"
};
function name(row){return row.role.split("-").filter(Boolean).map(word=>word==="qa"?"QA":word[0].toUpperCase()+word.slice(1)).join(" ")}
function tint(s){
  if(["running","checking","approve","patch"].includes(s))return "#75f0c3";
  if(["reconcile","blocked","failed","exhausted","request_changes","repair","combined-failure"].includes(s))return "#ff8c91";
  if(["ready","cancelled","stale","unknown","not-sent"].includes(s))return "#abaac0";
  return "#ffbf77";
}
function node(parent,tag,text="",cls=""){
  const el=document.createElement(tag);el.className=cls;el.textContent=text;parent.append(el);return el;
}
const media=matchMedia("(prefers-reduced-motion: reduce)");
let data,people,roles,routes;
let selected=0, page=0, paused=media.matches, time=0, last=0;
let maxPage=0;
const stages=[
  ["In progress",["running","checking","reserved","waiting"],"#91b7ff"],
  ["Review & tests",["review","proposed","approve","test","integrate"],"#ffd589"],
  ["Needs attention",[],"#ff8b9b"],
  ["Delivery",["patch","applied"],"#6ce5bd"]
];
function showTasks(on){
  if(on)inspectDesk(false);
  $("lanes").hidden=!on;
  $("studio").hidden=on;
  $("tasks").setAttribute("aria-pressed",on);
  $("map").setAttribute("aria-pressed",!on);
  $("heading").textContent=on?"Task board":"Studio floor";
  if(!on)draw(time);
}
function locateWorker(at){
  inspectDesk(false);
  focus(at);showTasks(false);
  $("pins").children[at%6].focus();
}
function tickets(){
  const target=$("lanes");
  target.replaceChildren();
  const columns=stages.map(([title,,color])=>{
    const col=node(target,"section","","lane");
    col.style.setProperty("--accent",color);
    node(col,"h2",title);
    return col;
  });
  for(const w of data.work){
    let group=stages.findIndex(([,values])=>values.includes(w.state));
    if(group<0)group=2;
    const at=roles.get(w.role)??-1;
    const card=node(columns[group],"button","","ticket");
    node(card,"code",w.task||"Private task");
    node(card,"b",labels[w.state]);
    node(card,"small",name(w));
    card.disabled=at<0;
    if(at>=0)card.onclick=()=>locateWorker(at);
  }
  for(const lane of columns)if(lane.childElementCount===1)node(lane,"p","No tasks");
  $("tasks").textContent=(data.queue?"Assigned":"Tasks")+" · "+data.work.length;
}
function layout(iso){
  isometric=iso;
  document.querySelector(".scene").classList.toggle("iso",iso);
  $("isometric").setAttribute("aria-pressed",iso);
  $("classic").setAttribute("aria-pressed",!iso);
  showRoom(page);
}
$("isometric").onclick=()=>layout(true);
$("classic").onclick=()=>layout(false);
$("map").onclick=()=>showTasks(false);
$("tasks").onclick=()=>showTasks(true);
$("lighting").onclick=()=>{
  night=!night;
  $("lighting").textContent=night?"☾  Night":"☀  Sunset";
  $("lighting").setAttribute("aria-pressed",night);
  paintRoomBackground();draw(time);
};
function patchDecisions(){
  return (data.decisions||[]).filter(row=>row.action==="patch");
}
function totals(){
  tickets();
  $("logtitle").textContent=data.demo?"Example events":"Recent replies";
  $("count").textContent=maxPage?"":people.length+" members";
  const active=people.filter(p=>["running","checking"].includes(p.state)).length;
  const ready=data.queue?" · "+data.queue.length+" ready to assign":"";
  const patches=patchDecisions().length;
  $("summary").textContent=people.length+" team members · "+active+" active"+ready+" · "+patches+" ready for handoff";
}
// A drag transports no project data. Only a task chosen on this page
// from the current queue can open a draft. The coordinator rechecks it.
let picked=null, dragging=false;
function pick(item=null,drag=false){
  picked=item;
  dragging=!!item&&drag;
  document.body.classList.toggle("placing",!!item);
  document.querySelectorAll(".over").forEach(el=>el.classList.remove("over"));
  for(const [index,el] of $("chips").querySelectorAll("[draggable=true]").entries()){
    el.setAttribute("aria-pressed",data.queue[index]===item);
  }
  $("instruction").textContent=item?
    "Choose a worker for "+item.task+". Press Escape to cancel.":
    "Drag a task to a worker or select a task and then a worker. Preview only.";
}
function queueTray(){
  $("chips").replaceChildren();
  $("tray").hidden=!data.queue?.length||data.demo||!people.some(worker);
  if(!$("tray").hidden)for(const item of data.queue){
    const group=node($("chips"),"div");
    const chip=node(group,"button");
    node(chip,"code",item.task);
    if(item.role)node(chip,"small",name(item));
    chip.draggable=true;
    chip.onclick=()=>{
      draft(false);
      pick(picked===item?null:item);
    };
    chip.ondragstart=event=>{
      if(!event.dataTransfer||!data.queue.includes(item))return false;
      draft(false);
      event.dataTransfer.effectAllowed="copy";
      event.dataTransfer.setData("application/x-alveo-office","preview");
      pick(item,true);
    };
    chip.ondragend=()=>{if(dragging)pick()};
    if(item.role){
      const shortcut=node(group,"button","Preview","shortcut");
      shortcut.setAttribute("aria-label","Preview "+item.task+" for "+name(item));
      shortcut.setAttribute("aria-controls","draft");
      shortcut.onclick=()=>{
        if(!data.queue?.includes(item))return;
        pick(item);
        chooseWorker(roles.get(item.role));
      };
    }
  }
  pick();
}
function chooseWorker(at){
  const item=picked;
  pick();
  focus(at);
  if(item && !data.demo && data.queue?.includes(item) && worker(people[at])){
    draft(true);
    $("ready").value=item.task;
    $("ready").dispatchEvent(new Event("change"));
    const assign=$("control-assign");
    (assign && !assign.disabled ? assign : $("select")).focus();
  }
}
function target(el,at){
  const eligible=worker(people[at]);
  el.classList.toggle("eligible",!!eligible);
  el.onclick=()=>chooseWorker(at);
  if(!eligible)return;
  el.ondragover=event=>{
    if(!dragging)return;
    event.preventDefault();
    event.dataTransfer.dropEffect="copy";
    el.classList.add("over");
  };
  el.ondragleave=()=>el.classList.remove("over");
  el.ondrop=event=>{
    event.preventDefault();
    if(dragging)chooseWorker(at);
  };
}
document.addEventListener("keydown",event=>{
  if(event.key==="Escape" && picked)pick();
  if(event.key==="Escape" && !$("chatDraft").hidden){closeChat();$("chat").focus()}
});
// Native file or URL drops must never navigate away or act as assignments.
document.addEventListener("dragover",event=>event.preventDefault());
document.addEventListener("drop",event=>{event.preventDefault();if(dragging)pick()});
function preview(){
  const active=!$("draft").hidden && !$("planner").hidden && !$("plan").disabled;
  const role=people[selected]?.role;
  let prompt="";
  $("recommendation").textContent="";
  if(data.queue){
    const item=data.queue.find(row=>row.task===$("ready").value);
    if(active && item){
      $("recommendation").textContent=item.role?"Recommended · "+name(item):"No recommendation";
      prompt="ALVEO office "+JSON.stringify({task:item.task,role,pin:item.pin});
    }
  }else{
    const task=$("task").value, valid=/^T[0-9]{3,8}$/.test(task);
    $("task").setAttribute("aria-invalid",!!task&&!valid);
    if(active && valid)prompt="Plan "+task+" for "+role+
      " in this ALVEO project. Show the plan before sending.";
  }
  $("prompt").value=prompt;
  $("select").disabled=!prompt;
}
function draft(open){
  closeChat();
  $("draft").hidden=!open;
  $("plan").setAttribute("aria-expanded",open);
  $("plan").textContent=open?"Close preview":"Plan a task";
  $("task").value="";
  $("ready").replaceChildren();
  $("manual").hidden=!!data.queue;
  $("queued").hidden=!data.queue;
  $("previewLabel").textContent=open && data.queue?"Preview for "+name(people[selected]):"Preview";
  $("prompt").rows=data.queue?6:4;
  if(open && data.queue){
    $("ready").add(new Option("Choose a task",""));
    for(const row of data.queue)$("ready").add(new Option(row.task,row.task));
  }
  preview();
  if(open)$(data.queue?"ready":"task").focus();
}
$("task").oninput=preview;
$("ready").onchange=preview;
$("select").onclick=()=>{$("prompt").focus();$("prompt").select()};
$("plan").onclick=()=>{pick();draft($("draft").hidden)};
// A matched local feed can prepare a request, never navigate or contact a host.
function closeChat(){
  $("chatDraft").hidden=true;
  $("chat").setAttribute("aria-expanded",false);
  $("chatPrompt").value="";
}
function chatAvailable(){
  const person=people[selected];
  return following && !imported && !data.demo && worker(person) &&
    currentUpdate(lastUpdate) && data.chat && Object.hasOwn(data.chat,person.role);
}
function updateChat(){
  $("chat").disabled=!chatAvailable();
  $("chatHint").textContent=$("chat").disabled?
    "Requires a bound worker and a current Follow session.":
    "Copy the selection to your original Codex coordinator and confirm which chat to open.";
}
$("chat").onclick=()=>{
  if(!chatAvailable() || !$("chatDraft").hidden){closeChat();updateChat();return}
  pick();draft(false);
  const role=people[selected].role;
  $("chat").setAttribute("aria-expanded",true);
  $("chatDraft").hidden=false;
  const prompt=$("chatPrompt");
  prompt.value="ALVEO office "+JSON.stringify({action:"open-chat",role,pin:data.chat[role]});
  prompt.focus();prompt.select();
};
const health={attention:"Context needs attention",unknown:"Context unknown",clear:"Context clear"};
// Snapshots carry fixed codes. Only the installed viewer supplies guidance.
const guidance=/*GUIDANCE*/,actions=/*ACTIONS*/;
// Rank by the risk of continuing. Preserve the snapshot order within each priority.
const reasons={
  application:[0,"Patch outcome unknown"],reconcile:[0,"Turn unconfirmed"],
  inspect:[1,"Work blocked"],context:[1,"Check context"],
  patch:[2,"Patch ready"],verify:[2,"Acceptance pending"],
  review:[3,"Review needed"],repair:[3,"Repair needed"],test:[3,"Tests pending"],
  integrate:[3,"Integration pending"],scope:[4,"Scope needed"],assign:[4,"Ready to assign"],
  roster:[4,"Team change proposed"],connect:[4,"Team setup needed"],select:[4,"Task choice needed"]
};
function checkpoints(){
  const list=$("decisionList");
  list.replaceChildren();
  $("backInbox").hidden=true;
  $("backInbox").onclick=null;
  const items=(data.decisions||[]).map(row=>({...row,detail:actions[row.action]}));
  // Short IDs can repeat between features. Avoid assigning an ambiguous state
  // or role-wide context warning to a particular task.
  const assignments=new Map(), blockers=new Map();
  for(const row of data.work){
    const key=row.role+"/"+row.task;
    assignments.set(key,assignments.has(key)?null:row);
  }
  for(const item of items)if(item.action==="inspect"){
    const row=assignments.get(item.role+"/"+item.task);
    if(row)item.title=labels[row.state];
    blockers.set(item.role,blockers.has(item.role)?null:item);
  }
  for(const person of people){
    const reason=data.checks?.[person.role];
    if(person.health!=="attention" && reason!=="activity")continue;
    const detail=guidance[reason]||"Verify the current scope in the original chat.";
    const blocker=blockers.get(person.role);
    if(blocker)blocker.detail=detail;
    else items.push({role:person.role,task:"",action:"context",detail});
  }
  items.sort((a,b)=>reasons[a.action][0]-reasons[b.action][0]);
  for(const {role,task,action,detail,title} of items){
    const index=roles.get(role);
    if(index===undefined)continue;
    const [rank,reason]=reasons[action];
    const button=node(list,"button");
    const who=node(button,"span",name(people[index]));
    if(task)node(who,"code"," · "+task);
    const message=node(button,"span");
    node(message,"strong",title||reason,rank<2?"urgent":"");
    node(message,"small",detail);
    const plan=action==="assign" && !imported && !$("tray").hidden;
    node(button,"span",plan?"Plan →":"View →");
    button.setAttribute("aria-controls",plan?"tray":"focus");
    button.onclick=()=>{
      pick();draft(false);focus(index);
      if(plan){
        const first=$("chips").firstElementChild;
        (first.querySelector(".shortcut")||first.firstElementChild).focus();
        return;
      }
      $("backInbox").hidden=false;
      $("backInbox").onclick=()=>button.focus();
      $("focus").focus();
    };
  }
  const count=list.childElementCount;
  $("decisionCount").textContent=String(count);
  const status=!people.length?"No team in this view":
    count?"":data.decisions?"No decisions recorded":"No decision data";
  const progress=status?[status]:[];
  for(const state of ["running","checking","waiting","applied"]){
    const total=data.work.filter(w=>w.state===state).length;
    if(total)progress.push(total+" "+(state==="running"?"working":state));
  }
  $("progress").textContent=progress.join(" · ");
  const mode=data.demo?"Simulation":imported?"Imported · unverified":
    following&&currentUpdate(lastUpdate)?"Live":"Snapshot · recheck before acting";
  $("deskSource").textContent=mode;
  $("decisionStatus").textContent=mode;
}
function worker(person){
  return person && !["coordinator","lead","specialist"].includes(person.role);
}
let inspecting=false, typing=false;
function inspectDesk(open){
  inspecting=open && !!people[selected];
  $("inspect").textContent=inspecting?"Back to floor":"Inspect desk";
  $("inspect").setAttribute("aria-expanded",inspecting);
  for(const id of ["pins","cat","layouts"])$(id).hidden=inspecting;
  for(const id of ["deskView","deskNav","monitor"])$(id).hidden=!inspecting;
  $("names").disabled=inspecting;
  if(inspecting){
    describeDesk(people[selected]);
    draw(time);
  }else{
    $("monitor").replaceChildren();
    $("deskWork").replaceChildren();
    $("deskTitle").textContent="";
    $("deskPosition").textContent="";
    if(data)draw(time);
  }
}
function describeDesk(person){
  // Only current assignments drive the desk. A historical reply can also set person.state.
  const rows=data.work.filter(w=>w.role===person.role);
  typing=rows.some(w=>w.state==="running"||w.state==="checking");
  $("deskPosition").textContent=(selected+1)+" / "+people.length;
  $("deskPrev").disabled=$("deskNext").disabled=people.length<2;
  $("deskTitle").textContent=name(person)+" · "+health[person.health||"unknown"];
  $("deskEmpty").hidden=!!rows.length;
  const list=$("deskWork");
  list.replaceChildren();
  for(const row of rows){
    const item=node(list,"li");
    node(item,"code",row.task||"Private task");
    node(item,"span",labels[row.state]).style.color=tint(row.state);
  }
  const screen=$("monitor");
  screen.replaceChildren();
  node(screen,"small",station(person).toUpperCase());
  if(rows.length===1){
    node(screen,"b",rows[0].task||"Private task");
    node(screen,"strong",labels[rows[0].state]).style.color=tint(rows[0].state);
  }else{
    node(screen,"b",rows.length?"Assignments":"No tasks");
    if(rows.length)node(screen,"strong",String(rows.length)).style.color=mint;
  }
}
function stepDesk(offset){
  if(inspecting&&people.length>1)focus((selected+offset+people.length)%people.length);
}
$("inspect").onclick=()=>inspectDesk(!inspecting);
$("deskPrev").onclick=()=>stepDesk(-1);
$("deskNext").onclick=()=>stepDesk(1);
document.querySelector(".studioTools").onkeydown=event=>{
  if(!inspecting||event.altKey||event.metaKey||event.ctrlKey||event.shiftKey)return;
  if(event.key==="Escape"){
    inspectDesk(false);
    $("pins").children[selected%6].focus();
  }else if(event.key==="ArrowLeft"||event.key==="ArrowRight"){
    stepDesk(event.key==="ArrowLeft"?-1:1);
  }else return;
  event.preventDefault();
  // Escape exits this view only. The page also uses Escape to dismiss drafts.
  event.stopPropagation();
};
function focus(index){
  $("backInbox").hidden=true;
  if(index!==selected)draft(false);
  selected=index;
  if(mine)events();
  if(Math.floor(index/6)!==page){showRoom(Math.floor(index/6));return}
  document.querySelectorAll("[data-index]").forEach(el=>el.setAttribute("aria-pressed",Number(el.dataset.index)===index));
  const person=people[index], panel=$("focus");
  panel.replaceChildren();
  $("inspect").disabled=!person;
  if(inspecting)describeDesk(person);
  $("planner").hidden=!worker(person);
  updateChat();
  const empty=data.queue?.length===0;
  $("plan").disabled=empty || data.demo;
  $("boundary").textContent=(data.demo?"Simulation":empty?"No ready tasks in this snapshot":"Local preview")+
    " · Nothing is sent or assigned.";
  if(!person){node(panel,"p","No roster yet. Ask the coordinator to preview your team.");draw(time);return}
  node(panel,"div",station(person)+" · Floor "+(page+1),"eyebrow");
  node(panel,"b",name(person)+" · "+labels[person.state]);
  const signal=person.health||"unknown";
  node(panel,"span",health[signal],"health "+signal);
  const reason=data.checks?.[person.role];
  if(reason)node(panel,"p",guidance[reason],"advice");
  for(const row of data.decisions||[]){
    if(row.role===person.role)node(panel,"p",(row.task?row.task+" · ":"")+actions[row.action],"decision");
  }
  const skills=node(panel,"div","","skills");
  node(skills,"small",person.skills?.length?"Suggested skills":"No suggested skills");
  for(const skill of person.skills||[])node(skills,"code",skill);
  const tasks=data.work.filter(w=>w.role===person.role);
  if(!tasks.length)node(panel,"p","No pending assignment.");
  for(const w of tasks)node(panel,"p",(w.task||"Private task")+" · "+labels[w.state]);
  if(patchDecisions().some(row=>row.role===person.role))node(panel,"p","Review the patch separately before applying it.");
  const history=data.history.filter(w=>w.role===person.role).reverse();
  if(history.length){
    const list=node(panel,"details","","history");
    node(list,"summary","Reply history · "+history.length);
    const entries=node(list,"div");
    for(const w of history)node(entries,"p",(w.task||"Private task")+" · "+labels[w.state]);
  }else node(panel,"p","No recorded replies.");
  draw(time);
}
function showRoom(n){
  page=n;
  routes=handoffs();
  paintRoomBackground();
  $("roomNumber").textContent=String(n+1).padStart(2,"0")+(n%2?" / LOFT":" / STUDIO");
  $("room").textContent="Floor "+(page+1)+" of "+(maxPage+1);
  document.querySelector(".pages").hidden=!maxPage;
  $("prev").disabled=!page;$("next").disabled=page===maxPage;
  $("pins").replaceChildren();$("staff").replaceChildren();
  people.slice(n*6,n*6+6).forEach((w,i)=>{
    const at=i+n*6, title=name(w), pin=node($("pins"),"button","","pin");
    pin.style.setProperty("--lamp",tint(w.state));
    pin.classList.toggle("attention",w.health==="attention");
    node(pin,"span",title==="Quality Reviewer"?"Reviewer":title.slice(0,15));
    const btn=node($("staff"),"button","","member");
    for(const b of [pin,btn]){
      b.dataset.index=at;target(b,at);
      b.setAttribute("aria-label",[title,w.task,labels[w.state],health[w.health||"unknown"]].join(" "));
    }
    const pic=node(btn,"canvas");pic.width=pic.height=32;
    const c=pic.getContext("2d");c.fillStyle=colors[i]+"35";c.fillRect(0,0,32,32);
    avatar(c,16,34,i,1,false,false);
    const span=node(btn,"span"), titleNode=node(span,"b",title);
    if(w.health==="attention")node(titleNode,"span","!","warning").title=health.attention;
    const small=node(span,"small");node(small,"i","","dot").style.background=tint(w.state);
    small.append(labels[w.state]);
    if(w.task)node(btn,"span",w.task,"task");
  });
  focus(selected);
}
let mine=false;
$("mine").onclick=()=>{
  mine=!mine;
  $("mine").setAttribute("aria-pressed",mine);
  events();
};
function events(){
$("events").replaceChildren();
data.history.slice().reverse().forEach((w,i)=>{
  if(mine && w.role!==people[selected]?.role)return;
  const at=roles.get(w.role)??-1;
  const el=node($("events"),at<0?"div":"button","","entry");
  if(at>=0)el.onclick=()=>locateWorker(at);
  node(el,"code",String(data.history.length-i).padStart(2,"0"));
  node(el,"strong",name(w));const label=node(el,"span");
  node(label,"i","","dot").style.background=tint(w.state);
  label.append(labels[w.state]);if(w.task)node(el,"span",w.task,"task");
});
if(!$("events").childElementCount)node($("events"),"p","No recorded replies yet.");
}
$("prev").onclick=()=>focus((page-1)*6);
$("next").onclick=()=>focus((page+1)*6);
$("names").onclick=()=>$("names").setAttribute("aria-pressed",!$("pins").classList.toggle("hide"));
function motion(){ $("pause").textContent=paused?"▶　Play":"Ⅱ　Pause" }
$("pause").onclick=()=>{paused=!paused;motion()};
media.onchange=()=>{paused=media.matches;motion()};
let purring=false;
$("cat").onclick=()=>{
  purring=!purring;
  $("cat").setAttribute("aria-pressed",purring);
  draw(time);
};
// A shared short ID is a cue for the illustration only. It cannot establish
// the identity of a task or prove that a transfer actually took place.
function handoffs(){
  const latest=new Map(), links=[];
  for(const entry of data.history){
    if(!entry.task)continue;
    const from=latest.get(entry.task), to=roles.get(entry.role);
    if(from!==undefined && to!==undefined && from!==to && Math.floor(from/6)===page && Math.floor(to/6)===page)
      links.push([from,to].map(at=>isometric?project(...isoSeats[at%6]):seats[at%6]));
    latest.set(entry.task,to);
  }
  return links.reverse();
}
// Walk through the open aisles. A second stop at the edge of a rug
// keeps staff away from the desks, the couches and one another.
// A close-up of the same skyline and employee. Only the HTML monitor and
// assignment list report work. The illustration never advances a task.
const panorama=document.createElement("canvas");
panorama.width=480;panorama.height=188;
let skylineNight;
onRoomRestored(()=>{
  if(!data)return;
  skylineNight=undefined;
  paintRoomBackground();
  draw(time);
},panorama);
function deskWindow(){
  if(skylineNight!==night){
    const saved=ctx, prior=seed;
    ctx=panorama.getContext("2d");seed=59;
    ctx.setTransform(2,0,0,2,-336,56);
    skyline();
    ctx=saved;seed=prior;skylineNight=night;
  }
  ctx.drawImage(panorama,0,0);
  r(0,188,480,60,"#553653");
  for(const x of [0,163,397,471]){
    r(x,0,9,188,ink);r(x,0,2,188,"#7766aa");r(x+9,0,2,188,"#ff92d677");
  }
  box(0,183,480,11,"#422e4e","#df7783");
  // Pendant and warm pools of light.
  r(72,0,3,44,ink);box(67,39,13,9,"#aa5253",wood);
  for(let i=0;i<6;i++)r(64-i*4,47+i*3,19+i*8,3,i===5?peach:"#f4795e");
  r(52,65,43,4,"#fff1c4");r(67,69,13,6,"#ffeab6");
  glow(73,72,78,"#ffc0778c");
}
function closeUp(t){
  deskWindow();
  const i=selected%6, accent=colors[i];
  const active=typing&&(data.demo||following&&currentUpdate(lastUpdate));
  // Chair, employee and plants at the window.
  ctx.save();ctx.scale(2,2);
  plant(225,111,3);plant(18,109,3);
  ctx.restore();
  box(78,141,100,92,"#403059","#7861a4");
  box(84,134,88,80,"#543d78","#9670b7");
  ctx.save();ctx.scale(5,5);
  avatar(ctx,25,50,i,t*.55,false,false);
  ctx.restore();
  // Wood desk with a recessed rail and under-desk lighting.
  box(-1,211,482,78,"#ab4f50","#ffaf75");
  for(let j=0;j<4;j++){
    const y=215+18*j;
    r(0,y,480,16,"#dc7759");r(0,y,480,2,"#f08a60");
    for(let k=0;k<8;k++)r((j*111+k*67)%480,y+6+k%6,12+k*3,2,"#bb5650");
  }
  r(0,290,480,30,"#57334c");r(0,288,480,5,"#ffae72");
  r(0,307,480,13,ink);r(0,307,480,2,accent);
  for(const x of [26,447])box(x,297,6,6,"#9f625c",peach);
  // Wide monitor. Its readable text is an accessible DOM overlay.
  r(208,219,218,10,"#6e3857");
  box(292,191,42,29,"#403554","#8e77b9");
  box(262,216,102,9,"#342b4c","#9884c5");
  box(192,96,238,108,"#433557","#9683bb");
  box(196,101,230,100,"#151831",ink);
  r(202,107,218,3,"#383354");
  for(let dot=0;dot<3;dot++)r(202+dot*7,107,4,3,[peach,mint,accent][dot]);
  r(400,196,10,2,accent);
  glow(267,164,92,accent+"16");
  // Keyboard, mouse and typing hands. Idle snapshots show resting hands.
  box(51,228,198,51,"#302345","#705183");
  box(67,234,121,37,"#655682","#bcb2e8");
  const step=Math.floor(t*5)%2;
  for(let y=0;y<3;y++)for(let x=0;x<12;x++)
    r(70+x*10,238+y*8,7,6,active&&y===1&&x===step*8+1?mint:"#dcd3ff");
  r(101,262,52,5,accent);box(210,240,17,23,"#8d7dae","#f7dfec");r(217,243,3,6,ink);
  for(const side of [0,1]){
    const x=82+side*72, y=active&&side===step?3:0;
    box(x,205,20,22+y,accent,accent);box(x,225+y,20,10,"#bc6856","#fda979");
  }
  // Notebook, pencil and a steaming cup.
  box(282,239,80,37,"#914464","#f3ac7f");
  box(278,237,80,33,"#ffddb1","#fff3cc");r(317,237,2,33,"#df9677");
  for(let y=243;y<268;y+=6)r(285,y,25,2,"#d69d93");
  r(344,247,34,4,"#ff9752");r(340,248,5,2,ink);
  r(397,263,51,6,"#aa5158");box(433,238,17,18,peach,"#ffe1a4");
  r(437,242,9,10,"#dc7759");box(403,229,34,35,"#eb895e","#ffe3ad");
  r(408,232,24,4,"#592e48");r(415,246,11,8,"#ffedbc");
  for(let j=0;j<6;j++)r(418+Math.round(4*Math.sin(j+t*2)),224-j*4,4,4,"#fff5cd9a");
}
motion();
function frame(now){
  if(!paused&&!dragging&&!$("studio").hidden&&!document.hidden&&now-last>=50){
    time+=Math.min(.1,(now-last)/1000);last=now;draw(time);
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);

// The same narrow projection is accepted from a one-time file and a live feed.
// Neither path uses a filename, session ID or imported role as a project identity.
function fields(value,allowed){
  return value && typeof value==="object" && !Array.isArray(value) &&
    Object.keys(value).every(key=>allowed.includes(key));
}
function identifier(value){
  return typeof value==="string" && value.length<=63 && /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/.test(value);
}
function rowValid(row,person=false){
  return fields(row,person?["role","task","state","health","skills"]:["role","task","state"]) &&
    identifier(row.role) && typeof row.task==="string" && /^(T[0-9]{3,8})?$/.test(row.task) &&
    typeof row.state==="string" && Object.hasOwn(labels,row.state) &&
    (row.health===undefined || typeof row.health==="string" && Object.hasOwn(health,row.health)) &&
    (row.skills===undefined || Array.isArray(row.skills) && row.skills.length<=8 && row.skills.every(identifier));
}
function validPin(pin){
  return typeof pin==="string" && /^[0-9a-f]{64}$/.test(pin);
}
function queueValid(queue,roster){
  if(!Array.isArray(queue) || queue.length>32)return false;
  const workers=new Set(roster.filter(worker).map(person=>person.role));
  return queue.every(row=>fields(row,["task","role","pin"]) &&
    typeof row.task==="string" && /^T[0-9]{3,8}$/.test(row.task) &&
    (row.role==="" || workers.has(row.role)) && validPin(row.pin)) &&
    new Set(queue.map(row=>row.task)).size===queue.length;
}
function chatValid(chat,roster,work){
  if(!chat || typeof chat!=="object" || Array.isArray(chat))return false;
  const eligible=new Set(roster.filter(p=>worker(p) && p.state!=="stale" && p.health!=="attention")
    .map(p=>p.role));
  for(const row of work)if(row.state==="stale")eligible.delete(row.role);
  return Object.entries(chat).every(([role,pin])=>eligible.has(role) && validPin(pin));
}
function checkpointsValid(next){
  const members=new Set(next.people.map(p=>p.role));
  const checks=next.checks;
  if(checks!==undefined && (!checks || typeof checks!=="object" || Array.isArray(checks) ||
      !Object.entries(checks).every(([role,key])=>members.has(role) &&
        typeof key==="string" && Object.hasOwn(guidance,key))))return false;
  const rows=next.decisions;
  return rows===undefined || Array.isArray(rows) && rows.every(row=>
    fields(row,["role","task","action"]) && members.has(row.role) &&
    typeof row.task==="string" && /^(T[0-9]{3,8})?$/.test(row.task) &&
    typeof row.action==="string" && Object.hasOwn(actions,row.action));
}
async function readSnapshot(file){
  if(!file.name.endsWith(".office.json") || file.size>2097152)throw Error();
  const next=JSON.parse(await file.text());
  if(!fields(next,["session","demo","people","work","history","queue","chat","checks","decisions","timeline"]) || typeof next.demo!=="boolean" ||
    (next.session!==undefined && (typeof next.session!=="string" || !/^[a-zA-Z0-9_-]{1,64}$/.test(next.session))) ||
    !Array.isArray(next.people) || !next.people.every(row=>rowValid(row,true)) ||
    new Set(next.people.map(p=>p.role)).size!==next.people.length ||
    !checkpointsValid(next) || !timelineValid(next.timeline) ||
    (next.queue!==undefined && !queueValid(next.queue,next.people)) ||
    ![next.work,next.history].every(rows=>Array.isArray(rows)&&rows.every(row=>rowValid(row))) ||
    (next.chat!==undefined && (next.demo || !chatValid(next.chat,next.people,next.work))))throw Error();
  return next;
}
function displaySnapshot(next,preserveSelection=false){
  const role=preserveSelection?people[selected]?.role:null;
  if(inspecting&&(!role||!next.people.some(p=>p.role===role)))inspectDesk(false);
  data=next;people=next.people;
  roles=new Map(people.map((p,i)=>[p.role,i]));
  maxPage=Math.max(0,Math.ceil(people.length/6)-1);
  selected=roles.get(role)??0;
  draft(false);
  queueTray();totals();events();checkpoints();showRoom(Math.floor(selected/6));
  dashboards();
}
const follow=$("follow");
const canFollow=board.session && !board.demo && location.protocol==="file:" &&
  typeof window.showOpenFilePicker==="function";
let generation=0, timer=null, expiry=null, following=false, imported=false, lastUpdate=0;
function currentUpdate(timestamp){
  return Math.abs(Date.now()-timestamp)<=15000;
}
function stopFollowing(){
  generation++;
  clearTimeout(timer);
  clearTimeout(expiry);
  pick();
  if(!following)return;
  draft(false);
  following=false;
  lastUpdate=0;
  dashboards();
  checkpoints();
  updateChat();
  follow.textContent="Follow";
  $("source").textContent="JOURNAL SNAPSHOT";
  $("fresh").textContent="Updates paused. Select the matching file to follow again.";
}
function openProject(next){
  stopFollowing();
  imported=next!==board;
  mine=false;
  $("category").value="";
  $("mine").setAttribute("aria-pressed",false);
  closeChat();
  displaySnapshot(next);
  follow.hidden=imported || !canFollow;
  $("return").hidden=!imported;
  $("source").textContent=data.demo?"SIMULATION":imported?"IMPORTED SNAPSHOT":"JOURNAL SNAPSHOT";
  $("fresh").textContent=imported?"Local file only. Project identity is unverified.":
    canFollow?"Choose Follow and select the matching .office.json file.":"Read-only snapshot.";
  $("error").hidden=true;
}
$("switch").onclick=()=>$("snapshot").click();
$("snapshot").onchange=async()=>{
  const input=$("snapshot"), file=input.files[0];
  if(!file)return;
  input.value="";
  stopFollowing();
  const request=generation;
  $("error").hidden=true;
  try{
    const next=await readSnapshot(file);
    if(request===generation)openProject(next);
  }catch{
    if(request!==generation)return;
    $("error").textContent="Could not open snapshot. Choose an ALVEO .office.json file up to 2 MiB.";
    $("error").hidden=false;
  }
};
$("return").onclick=()=>{openProject(board);$("switch").focus()};

// Invalidate outstanding pickers and reads together, even across a quick
// switch away and back. Only the embedded session can ever be followed.
async function poll(handle,request){
  try{
    const file=await handle.getFile();
    const next=await readSnapshot(file);
    if(request!==generation)return;
    if(file.lastModified<lastUpdate || !currentUpdate(file.lastModified) || next.session!==board.session ||
       next.demo!==false || (data.queue && !next.queue) || !continuesTimeline(next.timeline))throw Error();
    const initial=!lastUpdate;
    lastUpdate=file.lastModified;
    clearTimeout(expiry);
    expiry=setTimeout(()=>{if(request===generation)stopFollowing()},
      Math.min(15000,15000+lastUpdate-Date.now()));
    if(initial||["people","work","history","queue","chat","checks","decisions","timeline"].some(k=>JSON.stringify(next[k])!==JSON.stringify(data[k])))
      displaySnapshot(next,true);
    else updateChat();
    $("source").textContent="FOLLOWING";
    $("fresh").textContent="Last local update "+new Date(file.lastModified).toLocaleTimeString();
    timer=setTimeout(()=>poll(handle,request),2300);
  }catch{
    if(request===generation)stopFollowing();
  }
}
follow.onclick=async()=>{
  if(!canFollow || imported)return;
  if(following){stopFollowing();return}
  const request=++generation;
  try{
    const [handle]=await window.showOpenFilePicker({multiple:false,types:[{description:"Office",accept:{"application/json":[".json"]}}]});
    if(request!==generation)return;
    $("error").hidden=true;
    following=true;follow.textContent="Stop following";
    poll(handle,request);
  }catch{if(request===generation)stopFollowing()}
};
setupDashboards();
/*CONTROLS*/
openProject(board);
