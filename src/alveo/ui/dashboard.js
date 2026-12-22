// Display-only imports live for this page only. Never retain a handle or infer identity.
const projectViews=new Map();
let projectNumber=0, selectionBatch=0;
function setupDashboards(){
  const tabs=document.querySelectorAll(".reports button");
  for(const tab of tabs)tab.onclick=()=>{
    const show=tab.getAttribute("aria-expanded")!=="true";
    for(const button of tabs){
      const on=button===tab && show;
      button.setAttribute("aria-expanded",on);
      $(button.getAttribute("aria-controls")).hidden=!on;
    }
  };
  $("category").onchange=historyPanel;
  $("addProjects").onclick=()=>$("projectFiles").click();
  $("projectFiles").onchange=async()=>{
    const input=$("projectFiles"), files=Array.from(input.files);
    input.value="";
    const batch=++selectionBatch;
    $("error").hidden=true;
    try{
      if(files.length+projectViews.size>8)throw Error();
      const views=await Promise.all(files.map(readSnapshot));
      if(batch!==selectionBatch)return;
      for(const view of views){
        delete view.chat;
        delete view.session;
        projectViews.set(++projectNumber,view);
      }
      projects();
    }catch{
      if(batch!==selectionBatch)return;
      $("error").textContent="No snapshots added. Choose up to eight valid .office.json files, each up to 2 MiB.";
      $("error").hidden=false;
    }
  };
}

function projects(){
  const list=$("projectList");
  list.replaceChildren();
  function card(view,title,active,id){
    const item=node(list,"article");
    item.setAttribute("aria-current",active);
    const live=active&&!imported&&following&&currentUpdate(lastUpdate);
    const status=view.demo?"Simulation":live?"Live":id?"Snapshot · unverified":"Snapshot · recheck";
    node(item,"div",title+" · "+status,"eyebrow");
    const count=view.people.length;
    const team=view.people.slice(0,6).map(name).join(", ");
    node(item,"strong",count?team+(count>6?" +"+(count-6):""):"No team");
    const applied=view.work.filter(w=>w.state==="applied").length;
    const blocked=view.work.filter(w=>["blocked","failed","exhausted","combined-failure","reconcile"].includes(w.state)).length;
    const stale=view.work.filter(w=>w.state==="stale").length;
    node(item,"p",view.work.length?applied+" of "+view.work.length+" applied · "+blocked+" blocked · "+stale+" stale":"No recorded work");
    const tools=node(item,"div","","tools");
    const open=node(tools,"button",active?"Viewing":"View "+title);
    open.disabled=active;
    open.onclick=()=>{openProject(view);$("map").focus()};
    if(id){
      const forget=node(tools,"button","Forget");
      forget.setAttribute("aria-label","Forget "+title);
      forget.onclick=()=>{
        selectionBatch++;
        projectViews.delete(id);
        if(active)openProject(board);
        else projects();
        $("addProjects").focus();
      };
    }
  }
  card(imported?board:data,"Original",!imported);
  for(const [id,view] of projectViews)card(view,"Project "+id,data===view,id);
}

function dashboards(){
  projects();
  efficiency();
  historyPanel();
}

function efficiency(){
  const target=$("efficiency"), report=imported?null:board.measurements;
  target.replaceChildren();
  node(target,"h2","Delivery efficiency");
  if(!report){
    node(target,"p",imported?"No paired measurements in imported snapshots.":
      "No paired measurements. Use --measurements with anonymous paired input when exporting the office.");
    return;
  }
  node(target,"p","Separate benchmark · "+report.matched+" of "+report.direct.attempts+
    " pairs accepted on both sides. Totals include unsuccessful attempts. Results apply only to this campaign.");
  if(report.details){
    const {direct,balanced}=report;
    const caveats=[];
    if(direct.accepted!==balanced.accepted){
      caveats.push((direct.accepted<balanced.accepted?"Direct":"Balanced")+" had fewer acceptances.");
    }
    if(direct.defects!==balanced.defects){
      caveats.push((direct.defects>balanced.defects?"Direct":"Balanced")+" had more defects.");
    }
    if(caveats.length)node(target,"strong",caveats.join(" "));
    node(target,"p","Milestones show the median, 90th percentile and observed attempts. First-pass acceptance counts work accepted without revisions.");
  }
  const grid=node(target,"div","","reportGrid");
  for(const [key,title] of [["direct","Direct"],["balanced","Balanced"]]){
    const arm=report[key], item=node(grid,"article");
    node(item,"div",title,"eyebrow");
    node(item,"strong",arm.accepted+" of "+arm.attempts+" accepted");
    const detail=report.details?.[key];
    if(detail)deliveryDetails(item,detail);
    node(item,"p",arm.elapsed_ms/1000+" s elapsed · "+arm.human_ms/1000+" s active operator time");
    node(item,"p",arm.defects+" defect"+(arm.defects===1?"":"s")+" · "+
      arm.context_errors+" context error"+(arm.context_errors===1?"":"s"));
    node(item,"p","Context errors per attempt · last "+arm.trend.length+" in input order");
    node(item,"code",arm.trend.join(" → "));
  }
}

function duration(ms){
  if(ms===null)return "unknown";
  if(ms>0&&ms<0.01)return "<0.01 ms";
  if(ms<1000)return Number(ms.toFixed(2))+" ms";
  if(ms<60000)return Number((ms/1000).toFixed(2))+" s";
  return Number((ms/60000).toFixed(2))+" min";
}

function deliveryDetails(item,arm){
  const count=(n,label)=>n+" "+label+(n===1?"":"s");
  const first=arm.first_pass;
  const missing=arm.attempts-first.observed;
  node(item,"p","First-pass acceptance · "+(first.observed?
    first.accepted+" of "+first.observed+(missing?" · "+missing+" unknown":""):"unknown"));
  node(item,"p",arm.failed+" failed · "+count(arm.timeouts,"timeout")+" · "+arm.abandoned+" abandoned");
  node(item,"p",arm.passed+" of "+arm.checks+" checks passed");
  for(const [label,interval] of [
    ["First useful reply",arm.reply_ms],
    ["First confirmed action",arm.action_ms],
    ["First verified change",arm.verified_ms]
  ]){
    const timing=interval.observed?duration(interval.median)+" / "+duration(interval.p90):"unknown";
    node(item,"p",label+" · "+timing+" · "+interval.observed+" of "+arm.attempts);
  }
  if(arm.attention){
    const a=arm.attention;
    node(item,"p","Operator activity · "+a.observed+" of "+arm.attempts+" attempts tracked");
    node(item,"p","Setup · "+duration(a.setup_active_ms)+" active of "+duration(a.setup_ms)+" · "+count(a.setup_interventions,"intervention"));
    node(item,"p","Delivery · "+duration(a.delivery_active_ms)+" active · "+count(a.interventions,"intervention"));
    node(item,"p","Recorded waiting · "+duration(a.wait_ms));
  }
  node(item,"p","Human time per acceptance · "+duration(arm.human_ms_per_accepted));
  node(item,"p","Elapsed per acceptance · "+duration(arm.ms_per_accepted));
  node(item,"p",count(arm.commands,"command")+" · "+count(arm.questions,"question")+" · "+
    count(arm.approvals,"approval")+" · "+count(arm.corrections,"correction"));
}

const transitions={
  applying:["Authority","Patch application authorized"],applied:["Changes","Patch applied"],
  grant:["Authority","Balanced work authorized"],revoked:["Authority","Authorization revoked"],
  roster:["Activity","Roster recorded"],activity:["Activity","Turn observed"],
  reserved:["Activity","Reserved"],running:["Activity","Working"],ready:["Activity","Ready"],
  reminder:["Activity","Reminder reserved"],"not-sent":["Activity","Not sent"],
  cancelled:["Activity","Cancelled"],failed:["Activity","Failed"],stale:["Activity","Out of date"],
  change:["Changes","Code change reserved"],repair:["Changes","Repair reserved"],
  proposed:["Changes","Change proposed"],review:["Changes","Review needed"],
  "review-request":["Changes","Independent review reserved"],
  approve:["Changes","Review approved"],request_changes:["Changes","Changes requested"]
};
const timedEvents=new Set(["ready","review","stale","failed","cancelled","not-sent",
  "proposed","approve","request_changes","applied"]);
for(const [stage,title] of [["test","Test"],["integrate","Integration"],["regression","Regression"]]){
  for(const state of ["checking","passed","failed","blocked"]){
    transitions[stage+"-"+state]=["Checks",title+" · "+state];
    if(state!=="checking")timedEvents.add(stage+"-"+state);
  }
}
function timelineValid(log){
  return log===undefined || fields(log,["omitted","rows"]) && Number.isSafeInteger(log.omitted) &&
    log.omitted>=0 && Array.isArray(log.rows) && log.rows.length<=100 &&
    Number.isSafeInteger(log.omitted+log.rows.length) && log.rows.every(row=>
      fields(row,["event","role","task","elapsed_ms"]) && typeof row.event==="string" &&
      (row.elapsed_ms===undefined || timedEvents.has(row.event) &&
        (row.elapsed_ms===null || Number.isFinite(row.elapsed_ms) &&
          row.elapsed_ms>=0 && row.elapsed_ms<=Number.MAX_SAFE_INTEGER)) &&
      Object.hasOwn(transitions,row.event) && (row.role==="" || identifier(row.role)) &&
      typeof row.task==="string" && /^(T[0-9]{3,8})?$/.test(row.task));
}
// Preserve the high water mark for the original session across pauses and project switches.
let latestTimeline=board.timeline;
function continuesTimeline(next){
  const prior=latestTimeline;
  if(prior){
    if(!next || next.omitted<prior.omitted ||
       next.omitted+next.rows.length<prior.omitted+prior.rows.length)return false;
    for(let i=next.omitted-prior.omitted;i<prior.rows.length;i++){
      const a=prior.rows[i], b=next.rows[i+prior.omitted-next.omitted];
      if(a.event!==b.event || a.role!==b.role || a.task!==b.task || a.elapsed_ms!==b.elapsed_ms)return false;
    }
  }
  latestTimeline=next;
  return true;
}
function historyPanel(){
  const log=data.timeline, list=$("timelineRows"), category=$("category").value;
  const source=imported?"Imported · unverified":following&&currentUpdate(lastUpdate)?"Live":"Snapshot · recheck";
  list.replaceChildren();
  $("coverage").textContent=source+" · "+(log?
    (log.omitted?log.omitted+" earlier transitions omitted. ":"")+
    "Oldest first. Elapsed time includes any wait from reservation to result. Check current work for application status.":
    "No timeline in this view.");
  $("category").disabled=!log;
  if(!log)return;
  log.rows.forEach((row,index)=>{
    const [group,label]=transitions[row.event];
    if(category && group!==category)return;
    const entry=node(list,"li");
    node(entry,"code",String(log.omitted+index+1).padStart(2,"0"));
    entry.append([row.role&&name(row),row.task,label].filter(Boolean).join(" · "));
    if(timedEvents.has(row.event))entry.append(" · Elapsed "+duration(row.elapsed_ms??null));
  });
  if(!list.childElementCount)node(list,"li","No recorded transitions in this selection.");
}
