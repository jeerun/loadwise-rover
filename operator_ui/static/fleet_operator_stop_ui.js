function installOperatorTruckControls(model, selected, redraw) {
  const views=[];
  function status(a) {
    const s=a?.operatorStop;
    if(!s)return "";
    if(s.phase==="braking")return s.manual?"Braking to a stop":"Braking for traffic";
    if(s.phase==="held")return "Stopped by operator";
    return "Waiting for route clearance";
  }
  function attach(parent,prefix,id) {
    const panel=document.createElement("div");
    panel.className="truckMotionControl";
    const button=document.createElement("button"),note=document.createElement("small");
    button.type="button";button.id=prefix+"TruckStop";note.id=prefix+"StopState";
    note.setAttribute("aria-live","polite");button.setAttribute("aria-describedby",note.id);
    button.onclick=()=>{
      const a=model.actors.get(id());
      if(!a)return;
      if(a.operatorStop?.phase==="held")model.resume(a.id);
      else model.stop(a.id);
      refresh();redraw();
    };
    panel.append(button,note);parent.append(panel);views.push({panel,button,note,id,prefix});
  }
  function refresh() {
    const map=document.getElementById("map");
    const camera=document.querySelector("#fleetCameraView .cameraViewHead");
    if(map&&!views.length)attach(map,"fleetMap",selected);
    if(camera&&views.length===1)attach(camera,"fleetCamera",()=>document.getElementById("fleetCameras").dataset.vehicle);
    for(const {panel,button,note,id,prefix} of views) {
      const a=model.actors.get(id()),supported=a?.kind==="forklift";
      const state=a?.operatorStop,active=a?.state==="Moving"||Boolean(state);
      panel.hidden=prefix==="fleetMap"?!(supported&&active):!a;
      if(panel.hidden)continue;
      const action=state?.phase==="held"?"Resume":"Stop";
      const label=supported?action+" "+a.name:"Stop unavailable";
      if(button.textContent!==label)button.textContent=label;
      button.disabled=!supported||!(state?state.phase==="held":a.state==="Moving");
      button.dataset.command=action.toLowerCase();
      const caption=!supported?"No operator brake for this vehicle":status(a)||"Browser operator control";
      if(note.textContent!==caption)note.textContent=caption;
      panel.dataset.vehicle=a?.id||"";
    }
  }
  document.addEventListener("loadwise:camera-vehicle",refresh);
  return {refresh,status};
}
