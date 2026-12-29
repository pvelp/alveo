"""Private, offline Office snapshot. Only the coordinator can apply requests."""

import base64
import binascii
import json
from typing import Any

from alveo.orchestration.business import metrics


def _image(component: dict[str, Any]) -> dict[str, str]:
    preview = component.get("preview")
    if not isinstance(preview, str):
        return {}
    header, _, payload = preview.partition(",")
    signatures = {
        "data:image/png;base64": b"\x89PNG\r\n\x1a\n",
        "data:image/jpeg;base64": b"\xff\xd8\xff",
    }
    if header not in signatures:
        return {}
    try:
        data = base64.b64decode(payload, validate=True)
    except (ValueError, binascii.Error):
        return {}
    return {"preview": preview} if data.startswith(signatures[header]) else {}


def _fields(row: dict[str, Any], names: str) -> dict[str, str]:
    return {key: str(row[key]) for key in names.split() if key in row}


def _version(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **_fields(row, "version status author reviewer comment source revision"),
        "components": [
            {"name": name, **_image(component), **_fields(component, "sha256 author size")}
            for name, component in row.get("components", {}).items()
        ],
        "defects": [_fields(d, "component reason author") for d in row.get("defects", [])],
    }


def _snapshot(state: dict[str, Any]) -> dict[str, Any]:
    goal = metrics(state)
    # Never embed raw workspace records, customer files, grants or component paths.
    return {
        **_fields(state, "id name domain"),
        "revision": state.get("revision", 1),
        "indicator": goal["indicator"],
        "value": goal["value"],
        "missing": len(goal["missing"]),
        "departments": list(map(str, state["departments"])),
        "projects": [_fields(p, "id name department") for p in state["projects"]],
        "employees": [_fields(e, "id name role department") for e in state["employees"]],
        "tasks": [_fields(t, "id title status project role") for t in state["tasks"]],
        "drafts": [
            dict(
                provider=row.get("provider", "openbot"),
                **_fields(
                    row,
                    "task status answer"
                    if row["task"] in state.get("visible_drafts", [])
                    else "task status",
                ),
            )
            for row in state.get("drafts", {}).values()
            if state.get("revision") is not None
            and any(
                e["role"] == row["role"] and e["id"] == row["employee"] for e in state["employees"]
            )
        ],
        "decisions": sorted(
            {
                str(d["id"]) if isinstance(d, dict) else str(d)
                for d in state.get("decisions", [])
                if not isinstance(d, dict)
                or ("id" in d and d.get("status", "pending") == "pending")
            }
        ),
        "results": [
            {"name": key, "versions": [_version(v) for v in reversed(history)]}
            for key, history in state.get("deliverables", {}).items()
            if history
        ],
    }


def dashboard(state: dict[str, Any]) -> dict[str, Any]:
    view = _snapshot(state)
    active = [t for t in view["tasks"] if t["status"] != "done"]
    return {
        "open": len(active),
        "total": len(view["tasks"]),
        "pending": sum(r["versions"][0]["status"] == "pending" for r in view["results"]),
        "decisions": view["decisions"],
        "risks": [
            r["name"]
            for r in view["results"]
            if r["versions"][0]["status"] in ("stale", "returned")
        ],
        "workload": [
            {"role": e["role"], "count": sum(t["role"] == e["role"] for t in active)}
            for e in view["employees"]
        ],
        "blocked": [t for t in active if t["status"] not in ("open", "active", "pending")],
        "uncertain": sum(g["status"] == "uncertain" for g in state.get("grants", {}).values()),
        **{k: view[k] for k in ("indicator", "value", "missing")},
    }


def render(states: list[dict[str, Any]]) -> str:
    """Render only workspaces authorized for this owner."""
    if len({s["id"] for s in states}) != len(states):
        raise ValueError("Choose distinct workspaces")
    payload = json.dumps([dict(_snapshot(s), totals=dashboard(s)) for s in states]).replace(
        "<", r"\u003c"
    )
    return _PAGE.replace("__OFFICES__", payload)


_PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline';
 img-src data:; base-uri 'none'; form-action 'none'">
<title>ALVEO · Office 3.0</title>
<style>
*{box-sizing:border-box}
body{margin:0;color:#163835;background:#f4f4ee;font:16px/1.5 system-ui;overflow-wrap:anywhere}
header{background:#123e39;color:white;padding:28px 5%}
nav,main,.mast{max-width:1180px;margin:auto}
.mast,.line{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.mast b,label{font:600 12px/1.6 monospace;letter-spacing:.1em;text-transform:uppercase}
.mast b{color:#bcf9cd}
nav,.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr));gap:16px}
nav{margin-top:22px}
select,button{font:500 15px system-ui;border:1px solid #a6bcb5;border-radius:8px;
background:white;color:#163835;padding:11px;cursor:pointer}
select{display:block;width:100%;margin-top:5px}
button{margin:6px 6px 0 0}
button:hover{background:#d6f9e3}
:focus-visible{outline:3px solid #e78d2e;outline-offset:3px}
main{width:90%;padding-bottom:60px}
h1,h2{font:normal 32px Georgia;margin:30px 0 14px}
h3,p{margin:6px 0}
article,aside{background:white;border:1px solid #dde2da;border-radius:14px;padding:18px}
aside{background:#dfeee4;margin-top:24px}
small,footer{color:#526561}
.line{border-top:1px solid #dde2da;margin-top:14px;padding-top:12px}
strong{font-size:19px}
#notice{min-height:1.6em}
img{width:100%;height:210px;object-fit:contain;background:#f4f4ee}
#history article{border-top:4px solid #9dbbb4}
#history article:first-child{border-color:#268063}
</style>
<header><div class="mast"><b>ALVEO / Office 3.0</b>Private snapshot</div>
<nav aria-label="Workspace selection">
<label>Office<select id="office"></select></label>
<label>Department<select id="department"></select></label>
<label>Project<select id="project"></select></label>
</nav></header>
<main>
<aside id="summary" aria-label="Office overview"></aside>
<h1 id="heading" aria-live="polite"></h1>
<div id="team" class="grid"></div>
<h2>Project tasks</h2>
<footer>Save a request and submit it to the local coordinator. No task changes here.</footer>
<div id="tasks"></div>
<div role="status" id="notice"></div>
<h2>Office review history</h2>
<label>Deliverable across this office<select id="result"></select></label>
<p>Compare recorded file fingerprints and review notes. Source files stay local.</p>
<div id="history" class="grid"></div>
</main>
<script>
"use strict";
const offices = __OFFICES__;
const byId = id => document.getElementById(id);
const selections = new Map();
function add(parent,tag,text="") {
  const child = document.createElement(tag);
  child.textContent = text;
  parent.append(child);
  return child;
}
function choose(id,options,current) {
  const input = byId(id);
  input.replaceChildren();
  for(const [key,name] of options) input.add(new Option(name,key));
  input.disabled = !options.length;
  if(options.some(([key])=>key===current)) input.value=current;
  return input.value;
}
function request(w,t,command) {
  const data = {action:"office",workspace:w.id,task:t.id,role:t.role,command,revision:w.revision,
    employee:w.employees.find(e=>e.role===t.role).id};
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(data)],{type:"application/json"}));
  link.download = "office-request.json";
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  byId("notice").textContent = "Request prepared · "+command+" / "+t.role+" / "+t.id;
}
function overview(w) {
  const box = byId("summary");
  box.replaceChildren();
  const open = w.tasks.filter(t=>t.status!=="done");
  if(w.totals.uncertain) add(box,"p",w.totals.uncertain+" transfers require reconciliation");
  const n = w.totals.decisions.length;
  add(box,"strong",w.name+" · Office overview");
  add(box,"p",w.totals.open+" open / "+w.totals.total+" tasks · "+w.totals.pending+
    " awaiting review · "+n+" decision"+(n===1?"":"s")+" pending");
  if(w.indicator) add(box,"p",w.indicator+" · "+(w.value ?? "No data")+
     " · "+w.missing+" incomplete");
  for(const d of w.decisions) add(box,"p","Owner decision · "+d);
  for(const t of open) {
    if(!["open","active","pending"].includes(t.status))
      add(box,"p",[t.status,t.role,t.project].join(" · "));
  }
  for(const r of w.results) {
    const v = r.versions[0];
    if(["stale","returned"].includes(v.status))
      add(box,"p",[v.status,r.name,v.author].filter(Boolean).join(" · "));
  }
}
function historyView(w,s) {
  s.result = choose("result",w.results.map(r=>[r.name,r.name]),s.result);
  const history = byId("history");
  history.replaceChildren();
  const result = w.results.find(r=>r.name===s.result);
  if(!result) return add(history,"p","No recorded versions.");
  for(const v of result.versions) {
    const card = add(history,"article");
    add(card,"strong","Version "+v.version+" · "+v.status);
    add(card,"p",[v.author,v.source,v.revision].filter(Boolean).join(" / "));
    for(const c of v.components) {
      add(card,"p",[c.name,c.author].filter(Boolean).join(" · ")).className="line";
      if(c.preview) {
        const image = add(card,"img");
        image.alt = c.name+" · version "+v.version;
        image.src = c.preview;
      }
      add(card,"code",c.sha256);
    }
    if(v.comment || v.reviewer)
      add(card,"p",[v.reviewer,v.comment].filter(Boolean).join(" · "));
    for(const d of v.defects) add(card,"p",[d.component,d.author,d.reason].join(" · "));
  }
}
function show() {
  const w = offices.find(o=>o.id===byId("office").value);
  if(!w) return byId("summary").textContent = "No offices available.";
  const s = selections.get(w.id) || {projects:new Map()};
  selections.set(w.id,s);
  s.desk = choose("department",w.departments.map(d=>[d,d]),s.desk);
  const projects = w.projects.filter(p=>!s.desk || p.department===s.desk);
  const project = choose("project",projects.map(p=>[p.id,p.name]),s.projects.get(s.desk));
  s.projects.set(s.desk,project);
  byId("department").onchange = e=>{s.desk=e.target.value;show()};
  byId("project").onchange = e=>{s.projects.set(s.desk,e.target.value);show()};
  byId("result").onchange = e=>{s.result=e.target.value;historyView(w,s)};
  byId("notice").textContent = "";
  overview(w);
  historyView(w,s);
  byId("heading").textContent = (byId("project").selectedOptions[0]?.text || "Department")+" team";
  const team = byId("team"), list = byId("tasks");
  team.replaceChildren();
  list.replaceChildren();
  const tasks = w.tasks.filter(t=>project && t.project===project);
  const members = w.employees.filter(e=>!s.desk || e.department===s.desk ||
    tasks.some(t=>t.role===e.role));
  for(const e of members) {
    const card = add(team,"article");
    add(card,"small",e.name+" / "+e.id);
    add(card,"h3",e.role);
    const load=w.totals.workload.find(x=>x.role===e.role);
    add(card,"small",load.count+" open across this office");
    const states = tasks.filter(t=>t.role===e.role).map(t=>t.status);
    add(card,"p",states.join(" · ") || "No recorded task here");
  }
  if(!members.length) add(team,"p","No employees assigned.");
  if(!tasks.length) add(list,"p","No tasks in this project.");
  for(const t of tasks) {
    const row = add(list,"div");
    row.className="line";
    const info = add(row,"div");
    add(info,"strong",t.title);
    add(info,"p",t.role+" · "+t.status);
    if(w.revision===null || w.employees.filter(e=>e.role===t.role).length!==1 ||
       w.tasks.filter(item=>item.id===t.id).length!==1) {
      add(row,"p","Confirm the assignment with the coordinator.");
      continue;
    }
    const draft=w.drafts.find(d=>d.task===t.id);
    if(draft) {
      const client=draft.provider==="openbot"?"OpenBot":
        draft.provider==="chat"?"Codex chat":"Codex CLI";
      add(info,"p",client+" draft · "+draft.status);
      if(draft.answer) add(info,"blockquote",draft.answer);
    }
    const actions = add(row,"div");
    if(!draft && t.status==="active") {
      const draftButton=add(actions,"button","Request OpenBot draft");
      draftButton.dataset.command="draft";
      draftButton.setAttribute("aria-label","Request OpenBot draft · "+t.role+" · "+t.title);
      draftButton.onclick=()=>request(w,t,"draft");
    }
    for(const [cmd,label] of [["pause","Pause"],["correct","Request correction"],["chat","Chat"]]){
      if(t.status==="done" && cmd!=="chat") continue;
      const button = add(actions,"button",label);
      button.dataset.command=cmd;
      button.setAttribute("aria-label",label+" · "+t.role+" · "+t.title);
      button.onclick=()=>request(w,t,cmd);
    }
  }
}
choose("office",offices.map(o=>[o.id,o.name]));
byId("office").onchange=show;
show();
</script></html>"""
