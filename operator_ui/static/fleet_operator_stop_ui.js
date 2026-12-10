function installOperatorTruckControls(model, selected, redraw) {
  const views=[];
  const phases=new WeakMap();
  function status(a) {
    const s=a?.operatorStop;
    if(s?.manual)return s.phase==="braking"?"Braking to a stop":"Stopped by operator";
    if(s?.phase==="braking") {
      const peer=model.actors.get(s.blocker);
      return peer?"Braking for "+peer.name:"Braking for traffic";
    }
    if(a?.state!=="Waiting")return "";
    if(a.plan)return "Departure slot reserved";
    const peer=model.actors.get(a.waitFor);
    return peer?"Waiting for "+peer.name:"Waiting for route clearance";
  }
  function attach(parent,prefix,id) {
    const panel=document.createElement("div");
    panel.className="truckMotionControl";
    const button=document.createElement("button"),note=document.createElement("small");
    button.type="button";button.id=prefix+"TruckStop";note.id=prefix+"StopState";
    note.setAttribute("aria-live","polite");button.setAttribute("aria-describedby",note.id);
    button.onclick=()=>{
      if(button.getAttribute("aria-disabled")==="true")return;
      const a=model.actors.get(id());
      if(!a)return;
      if(a.operatorStop?.phase==="held")model.resume(a.id);
      else model.stop(a.id);
      refresh();redraw();
    };
    panel.append(button,note);parent.append(panel);views.push({panel,button,note,id,prefix});
  }
  function refresh() {
    let changed=false;
    for(const actor of model.actors.values()) {
      const phase=actor.operatorStop?.phase;
      if(phase!==phases.get(actor)) {
        phases.set(actor,phase);
        changed=true;
      }
    }
    if(changed)document.dispatchEvent(new Event("loadwise:brake-phase"));
    const map=document.getElementById("map");
    const camera=document.querySelector("#fleetCameraView .cameraViewHead");
    if(map&&!views.length)attach(map,"fleetMap",selected);
    if(camera&&views.length===1)attach(camera,"fleetCamera",()=>document.getElementById("fleetCameras").dataset.vehicle);
    for(const {panel,button,note,id,prefix} of views) {
      const a=model.actors.get(id()),supported=a?.kind==="forklift";
      const state=a?.operatorStop;
      const automatic=Boolean(state&&!state.manual) ||
        (a?.state==="Waiting"&&a.job?.route.decision==="ADMIT");
      const active=a?.state==="Moving"||Boolean(state);
      panel.hidden=prefix==="fleetMap"?!(automatic||supported&&active):!a;
      if(panel.hidden)continue;
      const action=state?.phase==="held"?"Resume":"Stop";
      const label=automatic?"Auto-resume":supported?action+" "+a.name:"Stop unavailable";
      if(button.textContent!==label)button.textContent=label;
      button.disabled=!automatic&&(!supported||!active);
      // A temporary brake must keep keyboard focus so Resume can be used in place.
      if(automatic || state?.phase==="braking")button.setAttribute("aria-disabled","true");
      else button.removeAttribute("aria-disabled");
      button.dataset.command=automatic?"auto":action.toLowerCase();
      const caption=automatic||supported?status(a)||"Browser operator control":"No operator brake for this vehicle";
      if(note.textContent!==caption)note.textContent=caption;
      panel.dataset.vehicle=a?.id||"";
    }
  }
  document.addEventListener("loadwise:camera-vehicle",refresh);
  return {refresh,status};
}
