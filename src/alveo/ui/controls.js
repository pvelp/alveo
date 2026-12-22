// Only injected into a one-use, interactive host session. Never send host metadata.
{
  const guide=node($("decisions"),"p");
  guide.id="sessionGuide";
  guide.setAttribute("role","status");
  const area=node($("planner"),"div","","tools");
  area.style.cssText="margin-top:12px;flex-wrap:wrap";
  const hint=node($("planner"),"p");
  hint.setAttribute("role","status");
  const actions=new Map();
  let busy=false, spent=false;
  function selection(action){
    if(!chatAvailable() || !data.session || data.session!==board.session)return null;
    const role=people[selected].role;
    if(action==="review" && !data.work.some(w=>w.role===role && w.state==="review"))return null;
    if(action==="assign"){
      const task=$("ready").value;
      const item=data.queue?.find(row=>row.task===task);
      if(!item||$("draft").hidden)return null;
      return {action,role,pin:item.pin,task};
    }
    return {action,role,pin:data.chat[role]};
  }
  function refreshControls(){
    const live=following && currentUpdate(lastUpdate);
    guide.hidden=imported||data.demo;
    area.hidden=hint.hidden=guide.hidden;
    guide.textContent=spent?"Request saved. Check the coordinator for the outcome.":
      !canFollow?"This browser cannot connect. Use the original coordinator.":
      !live?"For one live request, choose Follow and select live.office.json from this folder.":
      "Live requests · Preview a ready task or select a bound employee. Save to request.json, then confirm in the coordinator.";
    for(const [action,button] of actions){
      button.disabled=busy||spent||!selection(action);
    }
    if(!spent && !busy)hint.textContent=chatAvailable()?
      "Review requires a tested proposal. Pause requires a single matching runner.":
      live?"Select a worker with a current chat binding.":"Connect the original live file first.";
  }
  async function submit(action){
    if(busy||spent)return;
    const pick=selection(action), epoch=generation;
    if(!pick)return;
    busy=true;
    refreshControls();
    let writer;
    const current=()=>epoch===generation && JSON.stringify(selection(action))===JSON.stringify(pick);
    try{
      const [handle]=await window.showOpenFilePicker({multiple:false,types:[
        {description:"This office’s request.json",accept:{"application/json":[".json"]}}
      ]});
      const file=await handle.getFile();
      const marker=JSON.stringify({session:board.session,state:"empty"});
      if(!current()||file.name!=="request.json"||file.size!==marker.length||await file.text()!==marker)
        throw Error();
      if(!current())throw Error();
      writer=await handle.createWritable({mode:"exclusive"});
      const latest=await handle.getFile();
      if(latest.size!==marker.length||await latest.text()!==marker||!current())throw Error();
      await writer.write(JSON.stringify({session:board.session,selection:pick}));
      if(!current())throw Error();
      await writer.close();
      spent=true;
      refreshControls();
      hint.textContent="Selection saved. Check the original coordinator for a preview. Nothing approved.";
    }catch{
      if(writer)await writer.abort().catch(()=>{});
      hint.textContent="No confirmation. Check the live session and request file.";
    }finally{
      busy=false;
      for(const [key,button] of actions)button.disabled=spent||!selection(key);
    }
  }
  for(const [id,title] of [["assign","Assign"],["review","Request review"],["pause","Pause runner"],["open-chat","Go to chat"]]){
    const button=node(area,"button",title);
    button.id="control-"+id;
    button.disabled=true;
    button.onclick=()=>submit(id);
    actions.set(id,button);
  }
  const update=updateChat;
  updateChat=()=>{update();refreshControls()};
  $("ready").addEventListener("change",refreshControls);
  $("plan").addEventListener("click",refreshControls);
  new MutationObserver(refreshControls).observe($("draft"),{attributes:true,attributeFilter:["hidden"]});
}
