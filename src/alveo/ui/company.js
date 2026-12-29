"use strict";

// Shared with the live Office confirmation dialog. Room details load on demand.
const companyActions = {
  "business-record":"Save report", "business-void":"Void report",
  "business-import":"Import activity", "business-correct":"Apply correction",
  "business-disable":"Stop imports", "business-exclude":"Withdraw figures",
  "company-plan":"Prepare local assignments", "company-staff":"Add local role",
  "fact-choice":"Resolve sources",
  "connect-starters":"Connect untouched starter tasks",
  meeting:"Prepare meeting", fact:"Record fact", "fact-work":"Create follow-up",
  mission:"Create mission", measure:"Save measurement", experiment:"Prepare experiment",
  teach:"Save private proposal", practice:"Record comparison"
};
const roomNames = {
  owner:["Decisions","issues"], library:["Library","facts"], training:["Training","proposals"],
  analytics:["Analytics","missions"], work:["Studio","tasks"], meeting:["Meetings","groups"]
};
let draggedRole = null;

// Small pixel interiors use the same palette as the main scene.
function paintRoom(canvas, name) {
  canvas.width=80; canvas.height=25;
  const c=canvas.getContext("2d");
  const rect=(x,y,w,h,t)=>{c.fillStyle=t;c.fillRect(x,y,w,h);};
  const gold="#ffbf7e", teal="#81e9ca", rose="#fa829d", violet="#aca4ff", pale="#e8e4ff";
  rect(0,0,80,25,"#252341");rect(0,19,80,6,"#393453");
  for(let i=0;i<80;i+=9)rect(i,20,1,5,"#302c48");
  rect(5,16,5,5,rose);rect(6,11,2,6,teal);rect(8,9,3,5,"#36aa94");
  rect(4,12,2,3,"#36aa94");
  rect(67,3,9,11,"#63548b");rect(68,4,7,9,"#ffa88b");
  rect(68,9,7,4,"#a36ac7");rect(71,3,1,11,"#63548b");
  if(name==="library"){
    rect(19,3,42,18,"#694755");
    for(let i=0;i<2;i++) for(let j=0;j<10;j++){
      const h=4+(j+i)%3;
      rect(21+j*4,11+i*8-h,3,h,[rose,teal,violet,gold][(i+j)%4]);
      rect(21+j*4,10+i*8,3,1,pale);
    }
    return;
  }
  rect(19,15,42,3,"#ab6260");rect(19,15,42,1,gold);
  rect(21,18,3,4,"#714658");rect(56,18,3,4,"#714658");
  if(name==="work"||name==="meeting"){
    for(const x of [23,45]){
      if(name==="work"){
        rect(x,5,13,9,violet); rect(x+1,6,11,7,"#355675");
        rect(x+3,8,7,1,teal);rect(x+3,10,5,1,pale);rect(x+5,14,3,1,pale);
      }else{
        rect(x,10,11,5,violet);rect(x+3,13,5,2,pale);
        rect(x,17,11,5,teal);rect(x+4,22,3,2,pale);
      }
    }
    return;
  }
  rect(26,2,28,12,violet);rect(27,3,26,10,"#364669");
  if(name==="analytics") [3,5,4,8].forEach((h,i)=>rect(30+i*5,12-h,4,h,[violet,gold,rose,teal][i]));
  else if(name==="training"){
    rect(32,5,7,6,gold);rect(40,5,7,6,pale);rect(38,6,3,6,pale);
  }else{
    rect(34,7,2,2,teal);rect(36,9,2,2,teal);
    for(let j=0;j<6;j++)rect(38+j,10-j,2,2,teal);
  }
}

function renderRooms(){
  for (const [name,[label,unit]] of Object.entries(roomNames)){
    const count=state.rooms[name];
    write("room-count-"+name,count);
    byId("room-"+name).setAttribute("aria-label",label+" · "+count+" "+unit);
  }
}

function clearCompany(){
  byId("company-content").replaceChildren();
  byId("company-form").replaceChildren();
  write("company-heading","");
}

function setupRooms(){
  for(const [name,[label]] of Object.entries(roomNames)){
    const btn=element("button","");
    btn.id="room-"+name;
    const canvas=element("canvas","");
    canvas.setAttribute("aria-hidden","true");
    paintRoom(canvas,name);
    const count=element("small","0");
    count.id="room-count-"+name;
    btn.append(canvas,element("strong",label),count);
    byId("district").append(btn);
    if(name==="owner")btn.onclick=()=>byId("decisions").click();
    else handle(btn.id,()=>openCompanyRoom(name));
    if(name==="meeting"){
      btn.ondragover=e=>{if(draggedRole){e.preventDefault();btn.classList.add("target");}};
      btn.ondragleave=()=>btn.classList.remove("target");
      btn.ondrop=e=>{
        e.preventDefault();btn.classList.remove("target");
        if(draggedRole)btn.click();
      };
    }
  }
  byId("company-panel").addEventListener("close",clearCompany);
  handle("company-form",async event=>{
    const form=event.currentTarget;
    const data=new FormData(form);
    const params=Object.fromEntries(data);
    if(form.dataset.command==="meeting")params.attendees=data.getAll("attendees").join(",");
    await preview({action:form.dataset.command,...params});
  },"submit");
}

const companyFields={
  "fact-choice":["project","id","field","source","excerpt","second","alternative","choice","expires","version"],
  "connect-starters":[],
  meeting:["id","title","attendees"],
  fact:["project","id","title","source","expires","version"],
  "fact-work":["project","id","version","role"],
  mission:["project","role","id","title","baseline","target","deadline","hypothesis"],
  measure:["id","sample","value","source","minutes"],
  experiment:["id"], teach:["role","id","example"], practice:["id","expected","baseline","candidate"]
};
const companyLabels={
  field:"Label to compare", excerpt:"First excerpt", second:"Second source",
  alternative:"Second excerpt", choice:"Which source should be used?",
  id:"Short ID",title:"Description",project:"Department",source:"Source",deadline:"Deadline (UTC)",
  role:"Employee",expires:"Expires on (UTC)",baseline:"Starting value",target:"Target",value:"Observed value",
  minutes:"Your minutes since the last entry (optional)",hypothesis:"Hypothesis to test",
  sample:"Unique observation ID",example:"Worked example",expected:"Expected output for a different case",
  candidate:"Observed output with the proposed procedure"
};

function companyForm(command,item={},attendee=null){
  const form=byId("company-form");
  form.replaceChildren(element("h3",companyActions[command]));
  form.dataset.command=command;
  const roles=state.employees.filter(e=>(command==="teach" || e.role!=="coordinator") && e.assignable!==false);
  const projects=state.projects.filter(p=>p.status==="open");
  const idPrefix="company-";
  const updateRoles=()=>{
    if(!companyFields[command].includes("role"))return;
    const project=form.elements.namedItem("project")?.value;
    const allowed=roles.filter(r=>!project || projects.find(p=>p.id===project)?.department===r.department);
    choices("company-role",allowed.map(e=>[e.role,teammate(e)]),item.role);
  };
  if(command==="fact-choice")
    form.append(element("p","Paste two short excerpts with the same label, such as Price: 90 EUR. Choose the source to keep. Review both values before saving."));
  if(command==="teach" || command==="practice")
    form.append(element("p","Use labelled fields such as Price: 40 USD; Expiry: Friday. Only the structure and check results are kept. No skill is activated."));
  if(command==="meeting")
    form.append(element("p","Select two to eight available workers. Each receives a local draft for your review. Nothing is sent."));
  if(command==="measure")
    form.append(element("p","Report only your own active time. Leave it empty when unknown."));
  for (const key of companyFields[command]){
    if(key==="attendees"){
      const group=element("fieldset","");group.append(element("legend","Participants"));
      for(const row of roles){
        const label=element("label","","staff-choice");
        const box=element("input","");
        box.type="checkbox";box.name=key;box.value=row.role;box.checked=attendee===row.role;
        label.append(box,document.createTextNode(teammate(row)));group.append(label);
      }
      form.append(group);continue;
    }
    const fixed=key==="version" || (key==="id" && item.id) || (key==="project" && item.project);
    const excerpt=["excerpt","alternative"].includes(key);
    const kind=excerpt?"textarea":["project","role","choice"].includes(key)?"select":"input";
    const control=element(fixed?"input":kind,"");
    control.id=idPrefix+key;control.name=key;
    if(fixed){
      control.type="hidden";control.value=item[key]??"0";
      form.append(control);
      if(key!=="version")form.append(element("small",key+" · "+control.value));
      continue;
    }
    let text=companyLabels[key];
    if(command==="practice" && key==="baseline")text="Observed output with the current procedure";
    const label=element("label",text);label.htmlFor=control.id;
    control.required=key!=="minutes";form.append(label,control);
    if(excerpt){
      control.rows=3;control.maxLength=8192;control.placeholder="Price: 90 EUR";
    }else if(key==="choice"){
      choices(control.id,[["","Select a source"],["first","First source"],["second","Second source"]],"");
    }else if(key==="project"){
      choices(control.id,projects.map(p=>[p.id,p.name]),filter.value);
      control.onchange=updateRoles;
    }else if(key!=="role"){
      control.maxLength=600;
      if(["expires","deadline"].includes(key))control.type="date";
      if(key==="id"||key==="sample")control.placeholder="e.g. summer-1";
      if(command==="fact-choice" && key==="field")control.placeholder="Price";
      if(command==="fact" && ["title","source","expires"].includes(key))control.value=item[key]||"";
    }
  }
  updateRoles();
  const submit=element("button","Review","primary");submit.id="company-submit";form.append(submit);
}

async function openCompanyRoom(name,selection=null){
  const attendee=draggedRole, generation=visibilityGeneration;
  const data=await api(selection?
    {op:"room",room:name,revision:selection.snapshot.revision,check:selection.check}:
    {op:"room",room:name});
  if(selection){
    if(document.hidden||expired||generation!==visibilityGeneration||selection.snapshot!==companySnapshot)return;
    const {snapshot,check}=selection;
    const fact=data.facts?.[0];
    if(name!=="library"||!fact||data.read_only||fact.version!==check.version||
        data.facts.length!==1||data.suggestions?.length!==0||fact.project!==check.project||
        data.revision!==snapshot.revision||data.revision!==state.revision){
      clearCompany();
      throw new Error("The source changed. Check the latest list in Company.");
    }
  }
  if(document.hidden||generation!==visibilityGeneration||data.revision!==state.revision)return;
  clearCompany();
  write("company-heading",roomNames[name][0]);
  const content=byId("company-content");
  function entry(heading,...lines){
    const row=element("article","");row.append(element("strong",heading));
    for(const text of lines)row.append(element("p",text));
    content.append(row);return row;
  }
  function option(row,command,item,label){
    if(data.read_only)return;
    const btn=element("button",label);
    if(!byId("try-"+command))btn.id="try-"+command;
    btn.onclick=()=>{
      companyForm(command,item);
      byId("company-form").querySelector("input:not([type=hidden]),select,button")?.focus();
    };
    row.append(btn);
  }
  if(name==="analytics")renderIntelligence(content,data.intelligence);
  if(name==="work"){
    if(data.starters && !data.read_only){
      content.append(element("p","Review untouched local assignments for newly connected employees. Nothing will be sent."));
      companyForm("connect-starters");
    }
    for(const p of data.people)entry(p.role,p.workload+" open · "+roomNames[p.room][0],
        p.attention?"Needs attention":p.meeting?"Meeting preparation":"");
  }
  if(data.read_only){
    content.prepend(element("p","This registered team stays under its coordinator. Business changes are unavailable here."));
  }else if(name==="library"){
    if(selection)content.append(element("p",selection.check.next));
    else{
      content.append(element("p","Connect a task to a fact with [fact:your-id] in its title. Select a current source and check every change."));
      option(content,"fact-choice",{},"Compare two excerpts");
    }
    for(const f of data.facts){
      const row=entry(f.title,f.project+" · "+f.id+" v"+f.version+" · "+f.status,
        f.source+" · Expires "+f.expires, f.impacts.length+" linked tasks");
      for(const doc of f.documents||[])
        row.append(element("p","Snapshot · "+doc.document+" · "+doc.sha256.slice(0,12)));
      if(f.comparison){
        const c=f.comparison;
        row.append(element("p",(c.conflict?"Different values":"Matching values")+" · "+
          c.sources.join(" / ")+" · kept "+c.selected));
      }
      option(row,"fact",f,"Revise");
      option(row,"fact-choice",f,"Compare sources for this fact");
      if(f.status==="current")option(row,"fact-work",f,"Prepare follow-up");
    }
    for(const suggestion of data.suggestions){
      const row=entry("Accepted request",suggestion.title);
      option(row,"fact",suggestion,"Use as source");
    }
    if(!selection)companyForm("fact");
  }else if(name==="training"){
    for(const t of data.candidates){
      const row=entry(t.role+" · "+t.id+" · "+t.status,t.procedure,...t.checks);
      if(t.candidate_sha256)row.append(element("p","Current v"+t.baseline_version+" · "+t.baseline_sha256.slice(0,12)+" → proposal "+t.candidate_sha256.slice(0,12)));
      const scores=t.comparison;
      if(scores)row.append(element("strong","Reported checks · "+scores.baseline+" → "+scores.candidate+" of "+scores.total+" · Cases: "+scores.cases));
      if(t.status!=="stale")option(row,"practice",t,"Compare a new case");
    }
    companyForm("teach");
  }else if(name==="analytics"){
    for(const m of data.missions){
      const rate=m.accepted_per_hour;
      const row=entry(m.title,m.project+" · "+m.role+" · "+m.status,
        m.baseline+" → "+m.target+" by "+m.deadline,m.hypothesis,
        m.progress===null?(m.samples.length?"Progress withheld until review":"No measurements"):m.latest+" reported · "+Number(m.progress.toFixed(2))+"% of target change",
        rate===null?"Effort unavailable":Number(rate.toFixed(2))+" accepted drafts per reported hour",
        m.accepted+" accepted drafts",m.recommendation);
      for(const sample of m.samples)
        row.append(element("p",sample.sample+" · "+sample.date+" · "+sample.value+" · "+sample.source+
          (sample.minutes===null?" · effort unknown":" · "+sample.minutes+" min")+" · unverified"));
      if(m.missing_minutes.length)row.append(element("p","Missing effort for "+m.missing_minutes.join(", ")));
      if(m.progress!==null){
        const meter=element("progress","");meter.max=100;meter.value=Math.max(0,Math.min(m.progress,100));
        meter.setAttribute("aria-label",m.title);row.append(meter);
      }
      if(m.can_measure)option(row,"measure",m,"Record measurement");
      if(m.can_experiment)option(row,"experiment",m,"Review next experiment");
    }
    companyForm("mission");
  }else if(name==="meeting"){
    for(const a of data.assignments)entry(a.meeting,a.role+" · "+a.status);
    companyForm("meeting",{},attendee);
  }
  panel("company-panel");
  if(selection)byId("try-fact")?.focus();
}

// Only the current room owns these controls. Closing it clears every projection.
function renderIntelligence(content, report){
  if(report.scope==="roster-status"){
    content.append(element("strong",report.roles.join(" · ")),
      element("p",Object.entries(report.counts).map(([k,v])=>v+" "+k).join(" · ") || "No coordinator activity"),
      element("p",report.local+" local assignments"));
    return;
  }
  const {plan,workforce,twin,replay}=report;
  const section=(id,title)=>{
    const box=element("details","","insight");
    const toggle=element("summary",title);toggle.id=id+"-toggle";
    box.append(toggle);content.append(box);return box;
  };
  function action(box,id,label,params){
    const button=element("button",label,"primary");button.id=id;box.append(button);
    handle(id,()=>preview(params));
  }
  function picker(box,id,label,options,draw){
    const control=element("select","");control.id=id;
    const caption=element("label",label);caption.htmlFor=id;
    for(const text of options)control.append(element("option",text));
    control.onchange=()=>draw(control.selectedIndex);
    box.append(caption,control);
    draw(0);
  }
  const brief=element("article","");brief.id="operating-brief";
  brief.append(element("small",plan.stop?"OWNER REVIEW":"OPERATING PLAN"),
    element("strong",plan.next),element("p",plan.selected.length+" ready for this group · "+plan.pending+" pending review"));
  content.append(brief);
  if(plan.selected.length){
    brief.append(element("p",plan.selected.join(" · ")));
    action(brief,"review-operating-plan","Review local plan",{action:"company-plan",missions:plan.selected.join(",")});
  }
  const signals=section("signals","Priorities · "+plan.opportunities.length);
  signals.id="signals";
  signals.open=plan.stop;
  if(!plan.opportunities.length)signals.append(element("p","No current signals. Add observations to check progress."));
  for(const row of plan.opportunities){
    signals.append(element("strong",[row.signal,row.mission,row.role].filter(Boolean).join(" · ")),
      element("p",row.reason+" "+row.next));
  }
  const team=section("team","Team fit · "+workforce.gaps.length+" gaps");
  let index=0;
  for(const [label,rows] of [["Check",workforce.gaps],["Reuse",workforce.reuse],["Consider",workforce.suggestions]]){
    for(const row of rows){
      team.append(element("strong",label+" · "+row.role),element("p",row.reason));
      if(row.procedure)team.append(element("p",row.procedure));
      if(row.tools.length)team.append(element("p","Suggested tools · "+row.tools.join(", ")));
      if(row.addable)action(team,"recommend-"+index++,"Review adding "+row.role,{action:"company-staff",role:row.role});
    }
  }
  const graph=section("map","Work map · "+twin.nodes.length+" records");
  graph.append(element("p",twin.coverage.label));
  for(const issue of twin.coverage.issues)graph.append(element("p",issue));
  const names=new Map(twin.nodes.map(n=>[n.id,n.kind+" · "+n.label+(n.kind==="fact"?" · "+n.detail:"")]));
  const links=element("div","");links.id="map-links";links.setAttribute("aria-live","polite");
  if(twin.nodes.length)picker(graph,"map-node","Explore connections",[...names.values()],i=>{
    const node=twin.nodes[i], impact=twin.impacts.find(r=>r.id===node.id);
    links.replaceChildren(element("p",node.detail));
    for(const edge of twin.edges){
      if(edge.source!==node.id && edge.target!==node.id)continue;
      links.append(element("p",names.get(edge.source)+" → "+edge.label+" → "+names.get(edge.target)));
    }
    if(impact)links.append(element("strong",impact.count+" downstream tasks"+(impact.cycle?" · cycle":"")),
      element("p",impact.downstream.map(id=>names.get(id)).join(" · ")));
  });
  graph.append(links);
  const history=section("history","History and what-if");
  if(replay.incomplete)history.append(element("p","Incomplete evidence. Some records or comparisons are unavailable."));
  const recorded=element("div","");recorded.id="recorded";
  if(replay.histories.length)picker(history,"timeline","Recorded history",replay.histories.map(row=>row.label),i=>{
    const row=replay.histories[i];
    recorded.replaceChildren(element("p",row.detail));
    for(const event of row.events)recorded.append(element("p",event.order+" · "+event.detail));
  });
  else recorded.append(element("p","No eligible history."));
  history.append(recorded);
  const simulation=element("p","");simulation.id="simulation";simulation.setAttribute("aria-live","polite");
  if(replay.scenarios.length)picker(history,"comparison","Hypothetical change · never saved",
    ["Select a comparison",...replay.scenarios.map(row=>row.label)],i=>{
      simulation.textContent=i?replay.scenarios[i-1].detail:"Choose an assumption to compare. This is not a forecast.";
    });
  else simulation.textContent="A measured gap is required for a comparison.";
  history.append(simulation);
  content.append(element("h3","Missions"));
}
