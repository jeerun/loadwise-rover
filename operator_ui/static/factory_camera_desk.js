/* Photographic layout views use normalized projections from the original USD camera. */
function factoryCameraDesk(record) {
  if (!record) return null;
  const floor=$("floor"), plate=$("factoryPlate"), image=$("factoryPhoto"), panel=$("factoryCameraPanel");
  const orbit=$("factoryOrbitPanel"), studioMode=$("factoryStudioMode"), orbitMode=$("factoryOrbitMode");
  const choices=[...$("factoryCameraViews").querySelectorAll("button")];
  const pins=[...$("factoryPhotoPins").querySelectorAll("button")];
  const reverse={"cell-a":"storage","cell-b":"outfeed",service:"inspection"};
  const descriptions={
    hall:"Cutaway overview of the factory receiving floor and machine bay",
    aisle:"Aisle-level view of the docked cargo rover at the production conveyor",
    line:"Roller conveyor and the enclosed machining cell beside the production outfeed",
    storage:"Parts storage and its receiving shelf at cell A",
    outfeed:"The receiving conveyor and production outfeed at cell B",
    inspection:"Close view of the two-wheel inspection Scout in the machine-service aisle"
  };
  let view="hall",mode,selected,loadToken=0;
  const driveById=new Map(data.runs.map(trial=>[trial.run_id,trial]));
  function syncSelection() {
    const department=mapJob==="scout"?"service":activeStation;
    if(selected===department)return;
    selected=department;
    pins.forEach(pin=>pin.setAttribute("aria-pressed",String(pin.dataset.floorAnchor===department)));
  }
  function openCamera(key) {
    const shot=record.views[key];
    if (!shot) return;
    view=key;
    const token=++loadToken;
    choices.forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.studioView===key)));
    const source=shot.pose_source;
    let poseLabel;
    if(key==="inspection"){
      stopScout();showJob("scout");scoutTime=source.simulation_s;poseLabel="Scout";
    } else {
      const trial=driveById.get(source.run_id);
      select(trial,true);time=source.simulation_s;
      poseLabel=labels[trial.profile]+" / "+policies[trial.policy];
    }
    update();
    plate.dataset.view=key;
    plate.dataset.ready="false";
    plate.style.aspectRatio=shot.width+" / "+shot.height;
    $("factoryCameraLabel").textContent="Static layout · "+poseLabel+" · "+source.simulation_s.toFixed(2)+" s";
    $("factoryCameraLabel").title=source.mode+" · "+source.run_id;
    image.alt=descriptions[key];
    image.width=shot.width;
    image.height=shot.height;
    const department=key==="inspection"?"service":activeStation;
    for(const pin of pins) {
      const id=pin.dataset.floorAnchor,anchor=shot.anchors[id];
      pin.hidden=!anchor.visible || (key!=="hall" && id!==department);
      if(!anchor.visible)continue;
      pin.style.left=(anchor.uv[0]*100)+"%";
      pin.style.top=(anchor.uv[1]*100)+"%";
    }
    image.onload=()=>{
      if(token!==loadToken)return;
      if(image.naturalWidth!==shot.width || image.naturalHeight!==shot.height){fallback();return;}
      plate.dataset.ready="true";
    };
    image.onerror=()=>{if(token===loadToken)fallback();};
    image.src="data:image/jpeg;base64,"+$("layoutPhoto-"+key).textContent.trim();
    syncSelection();
  }
  function switchMode(next) {
    if(next===mode)return;
    mode=next;
    floor.dataset.display=mode;
    const studio=next==="studio";
    panel.hidden=!studio;
    orbit.hidden=studio;
    studioMode.setAttribute("aria-pressed",String(studio));
    orbitMode.setAttribute("aria-pressed",String(!studio));
    if(studio) {
      stopScout();
      if(playing)stop();
      openCamera(view);
      syncSelection();
    }
  }
  function fallback() {
    switchMode("orbit");
    studioMode.disabled=true;
    studioMode.title="The factory camera could not be loaded.";
  }
  pins.forEach(pin=>pin.onclick=()=>openCamera(reverse[pin.dataset.floorAnchor]));
  for(const button of choices)button.onclick=()=>openCamera(button.dataset.studioView);
  $("factoryCameraViews").addEventListener("keydown",event=>{
    if(!["ArrowLeft","ArrowRight","Home","End"].includes(event.key))return;
    const i=choices.indexOf(document.activeElement);
    if(i<0)return;
    event.preventDefault();
    const n=choices.length;
    const next=event.key==="Home"?0:event.key==="End"?n-1:(i+(event.key==="ArrowRight"?1:n-1))%n;
    choices[next].focus();
    choices[next].click();
  });
  // Selecting a workcell in the destination row also opens its photographed view.
  for(const b of floor.querySelectorAll(".stations button")){
    b.addEventListener("click",()=>{
      const next=reverse[b.dataset.station||b.dataset.area];
      if(mode==="studio" && next)openCamera(next);
    });
  }
  for(const id of ["deck","mount","profile","policy"]){
    $(id).addEventListener("change",()=>{if(mode==="studio")switchMode("orbit");});
  }
  $("sendScout").addEventListener("click",()=>switchMode("orbit"),true);
  const portrait=$("scoutPortrait");
  portrait.hidden=false;
  portrait.onclick=()=>{
    view="inspection";
    if(mode==="studio")openCamera(view);else switchMode("studio");
    if(!floor.hasAttribute("data-expanded"))$("mapExpand").click();
  };
  studioMode.onclick=()=>switchMode("studio");
  orbitMode.onclick=()=>switchMode("orbit");
  $("factoryViewMode").hidden=false;
  switchMode("studio");
  return {syncSelection};
}
