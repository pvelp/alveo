"use strict";

// Shared employees and current file status can change without a new local revision.
let companyGeneration=0, companySnapshot=null, companyCheckedAt=0;
const moneyKinds=["receipt","expense","refund","revenue","cost"];
const reportKinds={receipt:"Cash received",expense:"Cash paid",refund:"Refund",revenue:"Revenue",
  cost:"Cost",post:"Published posts",views:"Views",clicks:"Clicks",lead:"New lead",
  qualified:"Qualified lead",sale:"Converted lead"};
const countText=v=>v==null?"—":new Intl.NumberFormat("en-US").format(v);
const rateText=v=>v==null?"—":new Intl.NumberFormat("en-US",{style:"percent",maximumFractionDigits:1}).format(v);
const pretty=s=>s==="qa"?"QA":s.replaceAll("-"," ").replace(/^./,ch=>ch.toUpperCase());
const businessToday=()=>new Date().toISOString().slice(0,10);

function leaveBusiness(){
  companyGeneration++;
  companySnapshot=null;
  if(byId("observation-panel").open)byId("observation-panel").close();
  if(byId("import-panel").open)byId("import-panel").close();
  byId("import-form").replaceChildren();
  byId("observation").replaceChildren();
  byId("business").replaceChildren();
  byId("view-office").setAttribute("aria-pressed","true");
  byId("view-company").setAttribute("aria-pressed","false");
  show("business",false);show("office-floor",true);
}

function setupBusiness(){
  handle("view-office",leaveBusiness);
  handle("view-company",async()=>{
    if(!state.company_actions)return;
    clearReply();
    byId("view-office").setAttribute("aria-pressed","false");
    byId("view-company").setAttribute("aria-pressed","true");
    show("office-floor",false);show("business",true);
    try {await loadBusiness(true);}catch(e){leaveBusiness();throw e;}
  });
  byId("observation-panel").addEventListener("close",()=>byId("observation").replaceChildren());
  byId("import-panel").addEventListener("close",()=>byId("import-form").replaceChildren());
  handle("import-form",async()=>{
    const button=byId("preview-import"), dataset=field("import-dataset");
    if(button.disabled || !dataset)return;
    write("import-result","");
    const result=await preview({action:button.value,project:field("import-team"),
      channel:field("import-channel"),path:field("import-path")});
    if(!result || !button.isConnected)return;
    write("import-result",result.title);
    if(result.reason==="correction"){
      button.value="business-correct";
      button.textContent="Review correction";
    }
    byId("import-result").scrollIntoView({block:"nearest"});
  },"submit");
  handle("observation",async e=>{
    const params=Object.fromEntries(new FormData(e.currentTarget));
    await preview({action:"business-record",value:"",currency:"",subject:"",...params});
  },"submit");
}

async function loadBusiness(force=false){
  const host=byId("business");
  if(host.hidden || document.hidden || !state?.company_actions)return;
  if(!force && companySnapshot?.revision===state.revision &&
      companySnapshot.reports.end===businessToday() && performance.now()-companyCheckedAt<6000)return;
  const stamp=++companyGeneration, prior=companySnapshot?.reports;
  const selected=k=>byId("business-"+k)?.value??prior?.[k]??(k==="period"?"30":"");
  const response=await api({op:"room",room:"business",period:selected("period"),
    project:selected("project"),channel:selected("channel")});
  if(stamp!==companyGeneration || document.hidden || host.hidden || !state)return;
  if(response.read_only || response.revision!==state.revision)throw new Error("Refresh the workspace before continuing.");
  companyCheckedAt=performance.now();
  // Keep the focus, reports and expanded sections intact across quiet polls.
  if(companySnapshot?.revision===response.revision &&
      ["period","project","channel","end"].every(k=>prior[k]===response.reports[k]) &&
      JSON.stringify(companySnapshot.director)===JSON.stringify(response.director))return;
  // Positions and page indices may now refer to different records.
  const focus=host.contains(document.activeElement)?document.activeElement.id:null;
  const restore=focus && /^(review-fact-|day-task-|void-)/.test(focus)?"daily-heading":focus;
  companySnapshot=response;
  renderBusiness(host,response);
  if(restore && byId(restore))byId(restore).focus({preventScroll:true});
}

function businessSelect(parent,id,label,options,selected){
  const wrap=element("label",label), control=element("select","");
  control.id=id;
  for(const [key,name] of options)control.append(new Option(name,key,false,key===selected));
  wrap.append(control);parent.append(wrap);return control;
}

const attentionText={
  limit:"The work map exceeds its limits. Check team scopes before continuing.",
  uncertain:"Check the original delivery before trying again.",
  question:"An owner decision is waiting.",
  risk:"Check the work map and the affected assignments.",
  review:"A result is waiting for review."
};

async function openSuggestion(snapshot,step,button){
  if(expired || !button.isConnected || snapshot!==companySnapshot)return;
  // A suggestion identifies a position in one projection only. Re-read before navigating.
  const {period,project,channel}=snapshot.reports;
  const fresh=await api({op:"room",room:"business",period,project,channel});
  if(expired || !button.isConnected || snapshot!==companySnapshot)return;
  const target=state.tasks[step.position-1];
  if(snapshot.revision!==state.revision || fresh.revision!==state.revision ||
      !fresh.director?.daily.starts.some(row=>row.position===step.position &&
        row.project===step.project && row.role===step.role) ||
      !target || target.project!==step.project || target.role!==step.role ||
      target.status!=="open" || target.blocked || target.draft){
    leaveBusiness();
    throw new Error("The plan changed. Reopen Company to check the latest assignments.");
  }
  leaveBusiness();
  clearReply();
  filter.value=target.project;
  selectedTask=target.id;
  renderTasks();
  requestAnimationFrame(()=>{if(!expired)byId("detail").focus();});
}

async function openCheck(snapshot,check,button){
  if(expired||!button.isConnected||snapshot!==companySnapshot)return;
  const {period,project,channel}=snapshot.reports;
  const fresh=await api({op:"room",room:"business",period,project,channel});
  if(expired||!button.isConnected||snapshot!==companySnapshot)return;
  if(fresh.revision!==snapshot.revision||state.revision!==snapshot.revision||
     !fresh.director?.daily.checks.some(row=>JSON.stringify(row)===JSON.stringify(check))){
    await loadBusiness(true);
    throw new Error("The check changed. Review the current source list.");
  }
  await openCompanyRoom("library",{snapshot,check});
}

function resourceChecks(parent,snapshot){
  const {checks}=snapshot.director.daily;
  if(!checks.length)return;
  const section=element("section","","resource-checks");
  section.id="resource-checks";
  const names={expired:"Expired",unverified:"History unavailable",stale:"Evidence changed",
    superseded:"Older version in use",missing:"Source missing"};
  const amount=checks.length+(checks.length===1?" source":" sources")+" to review";
  section.append(element("h4",amount));
  parent.append(section);
  const more=element("details","");
  if(checks.length>3)more.append(element("summary","Show "+(checks.length-3)+" more"));
  checks.forEach((item,index)=>{
    const due="Due in "+item.days+(item.days===1?" day":" days");
    const label=pretty(item.project)+" · "+(names[item.reason]||due);
    const count=item.affected+(item.affected===1?" linked assignment":" linked assignments");
    const row=element(item.position?"button":"div","","resource-row");
    row.append(element("strong",label),element("small",count));
    if(item.reason==="superseded" && item.days>0 && item.days<=7){
      row.append(element("small","Latest version · "+due+" · "+item.due+" affected"));
    }
    if(item.position){
      row.id="review-fact-"+(index+1);
      row.append(element("span","Review ↗","resource-link"));
    }else row.append(element("small",item.next));
    (index<3?section:more).append(row);
  });
  if(checks.length>3)section.append(more);
  checks.forEach((item,index)=>{
    const button=byId("review-fact-"+(index+1));
    if(button)handle(button.id,()=>openCheck(snapshot,item,button));
  });
}

function dailyBrief(host,snapshot){
  const d=snapshot.director,{attention,starts,clears,knowledge,coaching}=d.daily;
  const summary=element("section","","business-summary");
  summary.setAttribute("aria-labelledby","daily-heading");
  const heading=element("h3",d.coordinator?"Director’s brief":"Work overview");
  heading.id="daily-heading";heading.tabIndex=-1;
  const top=element("div","","business-pair");
  top.append(heading,element("small","Today · "+(snapshot.reports.project?pretty(snapshot.reports.project):"All teams")));
  summary.append(top);
  host.append(summary);
  if(attention){
    summary.append(element("p",attention==="risk" && !state.inbox.length?d.next:attentionText[attention],"daily-caution"));
    if(state.inbox.length && attention!=="limit"){
      const inbox=element("button","Open decisions");
      inbox.onclick=()=>{leaveBusiness();byId("decisions").click();};
      summary.append(inbox);
    }
  }else if(!starts.length || d.next!=="Review the suggested assignments."){
    summary.append(element("p",d.next));
  }
  if(starts.length){
    const text=clears?
      "Accepting these drafts would clear dependencies for "+clears+" more "+(clears===1?"task.":"tasks."):
      "These assignments can begin independently.";
    summary.append(element("p",text));
    const list=element("ol","","daily-starts");
    list.id="daily-starts";summary.append(list);
    starts.forEach((step,i)=>{
      const li=element("li","");
      const open=element("button","");
      open.type="button";open.id="day-task-"+step.position;
      const impact=step.clears?"Could unblock "+step.clears+" "+(step.clears===1?"task":"tasks"):"Independent";
      open.append(element("span",String(i+1).padStart(2,"0"),"daily-order"),
        element("strong",pretty(step.role)),element("small",pretty(step.project)+" · "+impact),
        element("span","↗","daily-open"));
      open.setAttribute("aria-label","Open task "+step.position+" · "+pretty(step.role)+" · "+pretty(step.project)+" · "+impact);
      li.append(open);list.append(li);
      handle(open.id,()=>openSuggestion(snapshot,step,open));
    });
    summary.append(element("small","Counts include earlier steps. Opening an assignment never starts or sends it."));
  }
  const affected=n=>n+(n===1?" unfinished assignment":" unfinished assignments");
  if(knowledge.invalid)summary.append(element("p","Outdated information affects "+affected(knowledge.invalid)+
    ". Check the Library.","daily-caution"));
  if(knowledge.due)summary.append(element("p","Information for "+affected(knowledge.due)+
    " is due for review within seven days."));
  resourceChecks(summary,snapshot);
  for(const item of coaching)summary.append(element("p",pretty(item.role)+" · "+item.returns+
    " verified returns. Check the assignment criteria before the next draft."));
  summary.append(element("small","Current workspace · Period and channel filters apply only to reports."));
}

function renderBusiness(host,{director:d,reports:r}){
  const keepCurrency=byId("business-currency")?.value;
  const keepMetric=byId("business-metric")?.value;
  host.replaceChildren();
  const toolbar=element("div","","business-tools");
  host.append(toolbar);
  for(const [k,label,options] of [
    ["period","Period",[["7","Last 7 days"],["30","Last 30 days"],["90","Last 90 days"],["all","All time"]]],
    ["project","Team",[["","All teams"],...r.projects.map(x=>[x,pretty(x)])]],
    ["channel","Channel",[["","All channels"],...r.channels.map(x=>[x,pretty(x)])]]
  ]){
    const select=businessSelect(toolbar,"business-"+k,label,options,r[k]);
    handle(select.id,async()=>{try{await loadBusiness(true);}catch(e){leaveBusiness();throw e;}},"change");
  }
  if(r.money.length>1){
    const select=businessSelect(toolbar,"business-currency","Display currency",r.money.map(m=>[m.currency,m.currency]),keepCurrency);
    select.onchange=()=>renderBusiness(host,companySnapshot);
  }
  const add=element("button","+ Record activity","primary");add.id="add-observation";
  add.disabled=!r.open_projects.length;add.onclick=()=>observationForm(r);
  const load=element("button","Import JSON");load.id="import-data";
  load.disabled=!r.open_projects.length;load.onclick=()=>importForm(r);
  toolbar.append(add,load);
  dailyBrief(host,companySnapshot);
  const money=r.money.find(m=>m.currency===keepCurrency)||r.money[0];
  businessMetrics(host,r,money,keepMetric);
  sourceHistory(host,r);
  reportBasis(host,r);
  const teams=element("div","","business-teams");host.append(teams);
  for(const team of d.teams){
    const item=element("article","","business-card business-team");
    const role=team.lead?"Lead · "+pretty(team.lead):"No lead assigned";
    item.append(element("h3",pretty(team.project)+(team.open?"":" · Closed")),element("small",role),
      element("p",team.members.map(pretty).join(", ")));
    const meter=element("progress","");meter.max=team.total||1;meter.value=team.done;
    meter.setAttribute("aria-label",team.done+" of "+team.total+" completed");
    item.append(meter,element("b",team.done+" / "+team.total+" done · "+team.blocked+" blocked"),
      element("small",team.ready+" ready · "+team.active+" active · "+team.accepted+" accepted drafts"),
      element("small",team.replies+" replies · "+team.corrections+" returns"));
    const facts=team.resources;
    item.append(element("small",facts.current+facts.due+facts.expired+facts.stale?
      facts.current+" current facts · "+facts.due+" due in 7 days · "+(facts.expired+facts.stale)+" to check":"No tracked facts"));
    teams.append(item);
  }
  businessHistory(host,r);
}

const basisName=b=>({application:"App exports",combined:"App exports and owner reports"})[b.source]||"Owner reports";

function coverageText(metric){
  if(!metric?.sources.length)return "";
  if(metric.sources.length>1)
    return " · Combined coverage · "+pretty(metric.status)+" · Earliest last day "+metric.through+" UTC";
  return " · "+pretty(metric.status)+(metric.through?" through "+metric.through+" UTC":"");
}

function businessMetrics(host,r,money,keepMetric){
  const amount=v=>v==null?"—":new Intl.NumberFormat("en-US",{style:"currency",currency:money.currency,minimumFractionDigits:2}).format(v);
  const {funnel:f,totals:t}=r;
  const note=element("p",(r.start||"First report")+" — "+r.end+" UTC · "+basisName(r.basis)+" · "+(money?.currency||"No money reported"),"business-note");
  host.append(note);
  if(!r.trends.length && !money && r.metrics.funnel.status!=="complete"){
    host.append(element("p",r.basis.selected?"No reports contribute to these figures.":
      "No reports for these filters.","business-empty"));
    return;
  }
  const cards=element("div","","business-cards");cards.id="business-cards";host.append(cards);
  function card(label,value,detail){
    const item=element("article","","business-card");
    item.append(element("span",label),element("strong",value),element("small",detail));cards.append(item);
  }
  if(money?.net!=null)card("Net cash",amount(money.net),"Receipts less payments and refunds"+coverageText(r.metrics.cash[money.currency]));
  if(money?.profit!=null)card("Reported result",amount(money.profit),"Revenue less costs");
  if(f.leads || r.metrics.funnel.status==="complete")
    card("Lead conversion",rateText(f.conversion_rate),f.sales+" converted of "+f.leads+" leads"+coverageText(r.metrics.funnel));
  const social=[["Published posts",t.posts],["Views",t.views],["Clicks",t.clicks]].filter(([,n])=>n!=null);
  if(social.length){
    const [[label,value],...rest]=social;
    card(label,countText(value),rest.map(([name,n])=>countText(n)+" "+name.toLowerCase()).join(" · "));
  }
  if(!cards.childElementCount)cards.remove();
  if(!r.trends.length)return;
  const grid=element("div","","business-grid");host.append(grid);
  const plot=element("article","","business-card"), funnel=element("article","","business-card");
  grid.append(plot);
  if(f.leads)grid.append(funnel);
  const controls=element("div","","business-plot-head");
  controls.append(element("h3","Activity by day"));plot.append(controls);
  const metrics=[["net","Net cash"],["receipts","Receipts"],["expenses","Payments"],["profit","Reported result"],
    ["refunds","Refunds"],["revenue","Revenue"],["cost","Costs"],["views","Views"],["posts","Posts"],["clicks","Clicks"],["leads","New leads"],["qualified","Qualified leads"],["sales","Converted leads"]];
  const available=metrics.filter(([key])=>r.trends.some(row=>reportedValue(row,key,money)!=null));
  if(!available.length){
    grid.remove();
    return;
  }
  const selected=available.some(([key])=>key===keepMetric)?keepMetric:available[0]?.[0];
  const metric=businessSelect(controls,"business-metric","Metric",available,selected);
  const chart=element("div","");chart.id="trend";plot.append(chart);
  const draw=()=>drawBusinessTrend(chart,metric,r,money,amount);
  metric.onchange=draw;draw();
  funnel.append(element("h3","Lead outcomes"));
  for(const [label,n] of [["New leads",f.leads],["Qualified",f.qualified],["Converted",f.sales]]){
    const pair=element("div","","business-pair");
    const rate=label==="Qualified"?f.qualification_rate:label==="Converted"?f.conversion_rate:null;
    pair.append(element("span",label),element("b",rate==null?countText(n):countText(n)+" · "+rateText(rate)));
    const meter=element("progress","");meter.max=f.leads||1;meter.value=n;
    meter.setAttribute("aria-label",label+" · "+n);
    funnel.append(pair,meter);
  }
  funnel.append(element("small","Only leads acquired in this period. Qualification is optional. Each lead counts once per stage."));
  if(!money)return;
  const ledger=element("article","","business-card business-ledger");
  for(const [key,label] of [["receipts","Cash received"],["expenses","Cash paid"],["refunds","Refunds"],["revenue","Revenue"],["cost","Costs"]]){
    if(money[key]==null)continue;
    const cell=element("div","");cell.append(element("span",label),element("b",amount(money[key])));ledger.append(cell);
  }
  host.append(ledger,element("p","Cash totals use recorded entries only. Reported result excludes unreported costs. No exchange rates are applied.","business-note"));
}

function financialMetric(key){
  return ["net","profit","receipts","expenses","refunds","revenue","cost"].includes(key);
}

function reportedValue(row,key,money){
  const value=financialMetric(key)?row.money.find(m=>m.currency===money?.currency)?.[key]:row[key];
  // Each stage and raw cash entry is strictly positive. A zero there is
  // a subtotal on a date with no such report. Other metrics allow real zeroes.
  if(["leads","qualified","sales","receipts","expenses","refunds"].includes(key)
      && (value===0||value==="0.00"))return null;
  return value;
}

function drawBusinessTrend(chart,metric,r,money,amount){
  chart.replaceChildren();
  const key=metric.value;
  const financial=financialMetric(key);
  const values=[];
  for(const row of r.trends){
    const value=reportedValue(row,key,money);
    if(value!=null)values.push({day:row.date,n:Number(value),text:financial?amount(value):countText(value)});
  }
  if(!values.length){
    chart.append(element("p","No daily values for this metric.","business-empty"));return;
  }
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 640 174");
  svg.setAttribute("role","img");
  svg.setAttribute("aria-label",metric.selectedOptions[0].text+" per recorded day. Values below.");
  function add(tag,attrs){
    const node=document.createElementNS(svg.namespaceURI,tag);
    for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
    svg.append(node);return node;
  }
  const max=values.reduce((a,b)=>Math.max(a,b.n),0);
  const min=values.reduce((a,b)=>Math.min(a,b.n),0);
  const y=n=>150-128*(n-min)/(max-min||1);
  const first=Date.parse(values[0].day), last=Date.parse(values.at(-1).day);
  const span=(last-first)/86400000+1;
  for(let i=0;i<5;i++)add("line",{x1:0,x2:640,y1:22+i*32,y2:22+i*32,stroke:"var(--line)"});
  const table=element("details","");
  table.append(element("summary",values.length+(values.length===1?" reported day":" reported days")+" · daily values"));
  for(const {day,n,text} of values){
    const x=(.5+(Date.parse(day)-first)/86400000)*640/span;
    const w=Math.min(48,Math.max(1,420/span));
    const bar=add("rect",{x:x-w/2,y:Math.min(y(n),y(0)),width:w,height:Math.max(1,Math.abs(y(n)-y(0))),rx:Math.min(5,w/3),
      fill:n<0?"var(--warning-ink)":day===values.at(-1).day?"var(--success-ink)":"var(--accent)"});
    if(span<=7 && text.length<=10){
      add("text",{x,y:y(n)+(n<0?16:-7),"text-anchor":"middle",fill:"var(--ink)","font-size":12}).textContent=text;
    }
    const title=document.createElementNS(svg.namespaceURI,"title");
    title.textContent=day+" · "+text;bar.append(title);
    const line=element("div","","business-pair");
    line.append(element("span",day),element("b",text));table.append(line);
  }
  const axis=element("div","","business-pair");
  axis.append(element("small",values[0].day),element("strong",values.at(-1).text+" · "+values.at(-1).day));
  chart.append(svg,axis,table);
}

const inclusionLabels={
  "included":"Included", "voided":"Voided", "prior-lead":"Lead acquired before this period",
  "voided-lead":"Lead voided", "repeat-stage":"Repeated stage for the same lead"
};

function reportBasis(host,{basis:b,funnel:f,money}){
  if(!b.selected)return;
  const box=element("details","","business-card");box.id="report-basis";
  box.append(element("summary","How we counted · "+b.included+" of "+b.selected+
    (b.selected===1?" report":" reports")));
  const days=b.window?b.days+" of "+b.window+" days":b.days+(b.days===1?" day":" days");
  box.append(element("p",basisName(b)+" across all currencies · "+days+" with included events."),
    element("small","Latest included event "+(b.latest_event||"—")+" · Last change "+b.latest_change+
      (b.coverage==="by-measure"?" UTC. Check each source for coverage.":" UTC. Coverage is unverified. Unreported days are unknown.")));
  if(f.leads)box.append(element("p",f.sales+" of "+f.leads+" leads converted ("+
    rateText(f.conversion_rate)+"). Only the first active sale per lead acquired in this period counts."));
  if(money.some(m=>m.net!=null))box.append(element("p",
    "Net cash uses reported receipts less payments and refunds, separately for each currency."));
  if(money.some(m=>m.profit!=null))box.append(element("p",
    "Reported result is the difference between revenue and costs where both were recorded."));
  for(const [reason,n] of Object.entries(b.excluded)){
    const line=element("div","","business-pair");
    line.append(element("span",inclusionLabels[reason]),element("b",countText(n)));
    box.append(line);
  }
  if(b.selected>b.included){
    const showOnly=element("button","Review excluded reports");showOnly.id="show-excluded";
    showOnly.onclick=()=>{
      const filter=byId("history-scope");
      byId("business-history").open=true;
      filter.value="excluded";
      filter.dispatchEvent(new Event("change"));
      filter.focus();
    };
    box.append(showOnly);
  }
  host.append(box);
}

function businessHistory(host,r){
  const box=element("details","","business-card");box.id="business-history";
  box.append(element("summary","Report history · "+r.events.length));
  host.append(box);
  let page=0,rows=r.events;
  if(r.basis.selected>r.basis.included){
    const scope=businessSelect(box,"history-scope","Show",
      [["all","All reports"],["excluded","Excluded only"]],"all");
    scope.onchange=()=>{
      rows=scope.value==="all"?r.events:r.events.filter(row=>row.basis!=="included");
      page=0;list.replaceChildren();append();
    };
  }
  const list=element("div",""),more=element("button","Show more");
  box.append(list,more);
  function append(){
    const end=Math.min(page+20,rows.length);
    for(;page<end;page++){
      const row=rows[page];
      const line=element("div","","business-history-row");
      const heading=element("div","");
      heading.append(element("b",[reportKinds[row.kind],row.value,row.currency].filter(Boolean).join(" ")),
        element("small",[row.date,pretty(row.project),pretty(row.channel),row.origin,row.id,row.subject].filter(Boolean).join(" · ")));
      if(!row.voided)heading.append(element("small",inclusionLabels[row.basis]));
      line.append(heading);list.append(line);
      if(row.voided)line.append(element("small","Voided "+row.voided_on));
      else if(!row.origin){
        const btn=element("button","Void");btn.id="void-"+page;line.append(btn);
        handle(btn.id,()=>preview({action:"business-void",id:row.id}));
      }
    }
    more.hidden=page===rows.length;
  }
  more.onclick=append;append();
}

function observationForm(r){
  const form=byId("observation");form.replaceChildren();
  const select=(k,label,options,initial)=>{
    const x=businessSelect(form,"observation-"+k,label,options,initial);
    x.name=k;x.required=true;return x;
  };
  const labels=values=>values.map(v=>[v,pretty(v)]);
  const kind=select("kind","Activity",Object.entries(reportKinds),"receipt");
  const project=select("project","Team",labels(r.open_projects),r.project||r.open_projects.find(x=>x!=="management"));
  const channel=select("channel","Channel",labels(r.channels),r.channel||"direct");
  const input=(key,title)=>{
    const label=element("label",title), x=element("input","");
    x.name=key;x.id="observation-"+key;x.required=true;label.append(x);form.append(label);return x;
  };
  const date=input("date","Date (UTC)");date.type="date";date.max=r.end;date.value=r.end;
  const value=input("value","Amount or count");value.inputMode="decimal";
  const currency=select("currency","Currency",labels(r.currencies),byId("business-currency")?.value||r.money[0]?.currency);
  const subject=select("subject","Original lead",[],"");
  const hint=element("p","");
  const id=element("input","");id.type="hidden";id.name="id";
  const suffix=[...crypto.getRandomValues(new Uint8Array(8))].map(x=>x.toString(16).padStart(2,"0")).join("");
  const button=element("button","Review report","primary");button.id="review-observation";
  form.append(hint,id,button);
  function update(){
    const linked=["qualified","sale"].includes(kind.value);
    const monetary=moneyKinds.includes(kind.value);
    const eligible=r.leads.filter(x=>x.project===project.value&&x.channel===channel.value&&x.date<=date.value);
    subject.replaceChildren(new Option("Select a lead",""),...eligible.map(x=>new Option(x.date+" · "+x.id,x.id)));
    for(const [control,visible] of [[subject,linked],[currency,monetary],[value,!linked&&kind.value!=="lead"]]){
      control.disabled=!visible;control.parentElement.hidden=!visible;
    }
    value.pattern=monetary?"(0|[1-9][0-9]{0,11})([.][0-9]{1,2})?":"(0|[1-9][0-9]{0,8})";
    id.value=(kind.value==="lead"?"lead-":"entry-")+suffix;
    button.disabled=linked&&!eligible.length;
    const appLeads=r.sources.some(s=>s.funnel && s.status!=="withdrawn" &&
      s.project===project.value && s.channel===channel.value);
    hint.textContent=button.disabled && appLeads?"Update imported leads through their app source.":
      button.disabled?"No lead for this team, channel and date. Record the lead first.":
      linked?"Each lead counts once per stage.":kind.value==="lead"?"A private lead ID will be created.":
      monetary?"Use a positive amount. Receipts and payments affect cash flow. Revenue and costs affect the reported result.":
      "Report the additional count for this day, not the running total.";
  }
  for(const x of [kind,project,channel,date])x.onchange=update;
  update();panel("observation-panel");
}

// Only the selected relative name travels to the local workspace. The backend
// reads the file again under lock before accepting the reviewed version.
function importForm(r){
  const form=byId("import-form"), dialog=byId("import-panel");
  form.replaceChildren();
  const scope=element("div","","import-scope");form.append(scope);
  const options=values=>[["","Select…"],...values.map(v=>[v,pretty(v)])];
  const project=businessSelect(scope,"import-team","Team",options(r.open_projects),r.project);
  const channel=businessSelect(scope,"import-channel","Channel",options(r.channels),r.channel);
  project.required=channel.required=true;
  const input=(key,title)=>{
    const label=element("label",title), x=element("input","");
    x.id="import-"+key;x.spellcheck=false;label.append(x);form.append(label);return x;
  };
  const dataset=input("dataset","Dataset ID for your export");
  dataset.readOnly=true;
  dataset.placeholder="Choose a team and channel";
  dataset.onclick=()=>dataset.select();
  const path=input("path","JSON file inside this project");
  path.required=true;path.placeholder="bookings.json";
  const hint=element("small","Use the dataset ID above in your app’s activity export. Include all previously submitted events. Maximum 1 MB and 1,000 events.");
  const output=element("p","");output.id="import-result";output.setAttribute("role","status");
  const button=element("button","","primary");button.id="preview-import";
  form.append(hint,output,button);
  const reset=()=>{
    output.textContent="";dialog.querySelector(".error").textContent="";
    button.textContent="Review import";button.value="business-import";
  };
  let lookup=0;
  async function bind(){
    reset();button.disabled=true;dataset.value="";
    const request=++lookup;
    if(!project.value || !channel.value)return;
    try{
      const data=await api({op:"dataset",revision:state.revision,project:project.value,channel:channel.value});
      if(request!==lookup || !form.contains(button) || !dialog.open || document.hidden)return;
      if(!data.dataset){
        throw new Error("The workspace changed. Reopen the import.");
      }
      dataset.value=data.dataset;
      button.disabled=false;
    } catch(e){
      if(request===lookup && form.contains(button))dialog.querySelector(".error").textContent=e.message;
    }
  }
  path.oninput=reset;
  project.onchange=channel.onchange=bind;
  panel("import-panel");bind();
}

function showImportImpact({target,current,projected,reason}){
  const box=byId("import-impact");
  box.replaceChildren(element("div",pretty(target.project)+" · "+pretty(target.channel)+" · All dates"));
  const add=(name,before,after,status)=>{
    const row=element("section","");
    const values=before===after?after:before+" → "+after;
    row.append(element("span",name+" · "+pretty(status)),element("strong",values));
    box.append(row);
  };
  if(target.funnel){
    add("Lead conversion",rateText(current.funnel.conversion_rate),
      rateText(projected.funnel.conversion_rate),projected.metrics.funnel.status);
  }
  for(const code of target.currencies){
    const value=data=>{
      const net=data.money.find(x=>x.currency===code)?.net;
      return net==null?"—":code+" "+net;
    };
    add("Net cash",value(current),value(projected),projected.metrics.cash[code]?.status||"unknown");
  }
  const message={
    disable:"Stop new imports. Existing figures will stay visible as stale.",
    exclude:"Remove these figures from reports and keep the source history.",
    correct:"Update previous observations. Keep the earlier versions in history."
  }[reason];
  if(message)box.append(element("small",message));
}

function sourceHistory(host,r){
  if(!r.sources.length)return;
  const box=element("details","","business-card");box.id="source-history";
  box.append(element("summary","App sources · "+r.sources.length));
  host.append(box);
  const verbs={import:"Imported",correct:"Corrected",disable:"Stopped",exclude:"Withdrawn"};
  for(const [index,feed] of r.sources.entries()){
    const item=element("section","","import-source"),head=element("div","","business-pair");
    const withdrawn=feed.status==="withdrawn", active=feed.status==="active";
    const status=withdrawn?"Withdrawn":!active?"Stopped · stale":feed.fresh?"Current":"Stale";
    head.append(element("b",pretty(feed.project)+" · "+pretty(feed.channel)),
      element("span",status,feed.fresh?"feed-current":"feed-muted"));
    item.append(head,element("small",feed.source+" · "+feed.dataset),
      element("p",feed.start+" until "+feed.end+" (exclusive, UTC)"),
      element("small","Exported "+feed.as_of+" · Accepted "+feed.accepted));
    box.append(item);
    if(!withdrawn){
      const metric=(label,info)=>{
        const participates=info?.sources.includes(feed.source);
        const coverage=info?.sources.length===1?coverageText(info):" · Included in combined coverage";
        item.append(element("p",label+(participates?coverage:" · Outside the period")));
        if(participates)item.append(element("small",info.formula));
      };
      if(feed.funnel)metric("Lead conversion",r.metrics.funnel);
      for(const code of feed.currencies)metric(code+" net cash",r.metrics.cash[code]);
    }
    const log=element("details","");
    log.append(element("summary","History · "+feed.history.length));
    for(const row of [...feed.history].reverse()){
      const change=["correct","import"].includes(row.action)?
        " · "+row.added+" new · "+row.corrected+" corrected · "+row.backfilled+" late additions":"";
      log.append(element("p",row.accepted+" · "+verbs[row.action]+change),
        element("small","Exported "+row.as_of+" · Cutoff "+row.end+" UTC"));
      if(row.affected.length)log.append(element("small","Affected dates · "+row.affected.join(", ")));
    }
    item.append(log);
    if(withdrawn)continue;
    const button=element("button",active?"Stop imports":"Withdraw figures");
    button.id=(active?"stop":"withdraw")+"-source-"+index;
    button.setAttribute("aria-label",button.textContent+" · "+feed.source);
    item.append(button);
    handle(button.id,()=>preview({action:active?"business-disable":"business-exclude",source:feed.source}));
  }
}
