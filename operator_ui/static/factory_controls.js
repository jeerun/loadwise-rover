/* Receiving surfaces and equipment share the operator's existing factory shift. */
function installFactoryControls({data, launch, shelves, prepareOrder, openRackMap, shift, showSection}) {
  const button = document.createElement("button");
  button.type = "button";
  button.id = "factoryControlButton";
  button.textContent = "Place cargo";
  button.setAttribute("aria-haspopup","dialog");
  button.setAttribute("aria-controls","factoryWorkcellDesk");
  launch.prepend(button);
  const dialog = document.createElement("dialog");
  dialog.id = "factoryWorkcellDesk";
  dialog.setAttribute("aria-labelledby","factoryWorkcellTitle");
  dialog.innerHTML = `<header class="workcellHeader"><div><p>Transfer court</p>
    <h2 id="factoryWorkcellTitle">Place cargo</h2></div><button type="button" id="workcellClose" aria-label="Close placement controls">Close</button></header>
    <nav class="workcellNav" aria-label="Receiving equipment">
      <button type="button" data-workcell="floor">Factory floor</button>
      <button type="button" data-workcell="conveyor">Conveyor B</button>
      <button type="button" data-workcell="rail">Freight shuttle</button>
    </nav><section data-workcell-panel="floor">
      <h3>Choose a receiving surface</h3><div class="workcellSurfaces">
      <button type="button" id="deliveryShelfDirectory"><strong>Storage shelf</strong><span>Choose rack, tier and bay</span></button>
      <button type="button" id="workcellTable"><strong>Receiving table</strong><span>Shipping F · pick a carton and stand</span></button>
      <button type="button" data-workcell="conveyor"><strong>Roller conveyor</strong><span>Production B · place and feed a case</span></button>
      <button type="button" data-workcell="rail"><strong>Shuttle deck</strong><span>Central court · load a pallet position</span></button>
      </div><h3>Departments</h3><div id="workcellZones"></div></section>
    <section data-workcell-panel="conveyor" hidden><div class="workcellTransfer">
      <button type="button" id="workcellCaseDelivery">Deliver a parts case to B</button>
      <span id="workcellFleetReceipt" role="status"></span></div><div id="workcellBerth"></div><div id="workcellConveyor"></div></section>
    <section data-workcell-panel="rail" hidden><div id="workcellRail"></div></section>`;
  document.body.append(dialog);
  const get = id => document.getElementById(id);
  const activity=document.createElement("div");
  activity.id="workcellActivity";
  activity.setAttribute("aria-label","Equipment in this shift");
  get("deliveryTotals").after(activity);
  function activityButton(label,panel) {
    const b=document.createElement("button");
    b.type="button";b.textContent=label;b.onclick=()=>open(panel);activity.append(b);return b;
  }
  const railActivity=activityButton("RT1 · West receiving","rail");
  const lineActivity=activityButton("Conveyor B · Ready","conveyor");
  const fields = {A:["parts-case","storage-low"],B:["parts-case","conveyor"],C:["scout-visit","service"],
    D:["loaded-pallet","packing"],E:["loaded-pallet","dispatch"],F:["loaded-pallet","shipping"]};
  const submitOrder = (type,destination) => {dialog.close();prepareOrder(type,destination);};
  for(const d of data.departments) {
    const row=document.createElement("div"), name=document.createElement("strong");
    const focus=document.createElement("button"), order=document.createElement("button");
    name.textContent=d.id+" · "+d.name;
    focus.type=order.type="button"; focus.textContent="Map";order.textContent=d.id==="C"?"Scout visit":"Prepare order";
    focus.setAttribute("aria-label","View "+d.name+" on map");order.setAttribute("aria-label",order.textContent+" · "+d.name);
    focus.onclick=()=>{dialog.close();showSection(d.id);get("map").scrollIntoView({block:"center"});};
    order.onclick=()=>submitOrder(...fields[d.id]);
    row.append(name,focus,order);get("workcellZones").append(row);
  }
  let rail, conveyor, lastRailState="", activePanel="floor", elapsed=0;
  let receipts = new Set();
  const railMap = window.factoryRailMap;
  const berthRelease=installFactoryBerthRelease({mount:get("workcellBerth"),shift});
  function syncRail(s) {
    if(!railMap||!s?.slots)return;
    const stamp=[s.case_id,s.time_s,s.at_berth,s.slots.map(p=>Number(p.loaded)).join("")].join("/");
    if(stamp===lastRailState)return;
    lastRailState=stamp;railMap.apply(s);
    const place=s.active ? "to "+s.destination+" · "+Math.ceil(s.eta_s)+" s" : s.at_berth;
    const label="RT1 · "+place+" · "+s.payload_kg+" kg";
    if(railActivity.textContent!==label)railActivity.textContent=label;
  }
  function makeRail() {
    if(!rail) rail=window.createFactoryRailControl({root:get("workcellRail"),record:railMap.record,onChange:syncRail});
    return rail;
  }
  function makeConveyor() {
    if(!conveyor) conveyor=window.LoadWiseConveyor.mount(get("workcellConveyor"),data.conveyor);
    return conveyor;
  }
  function show(panel) {
    if(!["floor","rail","conveyor"].includes(panel))panel="floor";
    activePanel=panel;
    if(panel==="rail")makeRail();
    if(panel==="conveyor"){makeConveyor();berthRelease.refresh();}
    for(const node of dialog.querySelectorAll("[data-workcell-panel]"))node.hidden=node.dataset.workcellPanel!==panel;
    for(const tab of dialog.querySelectorAll(".workcellNav button"))tab.setAttribute("aria-pressed",String(tab.dataset.workcell===panel));
  }
  function open(panel="floor") {
    show(panel);
    if(!dialog.open) dialog.showModal();
    dialog.querySelector('.workcellNav [aria-pressed="true"]').focus({preventScroll:true});
  }
  button.onclick=()=>open();
  get("workcellClose").onclick=()=>dialog.close();
  dialog.addEventListener("click",e=>{const destination=e.target.closest("[data-workcell]");if(destination)show(destination.dataset.workcell);});
  get("deliveryShelfDirectory").onclick=()=>{dialog.close();shelves.open();};
  get("workcellTable").onclick=()=>{dialog.close();openRackMap();};
  get("workcellCaseDelivery").onclick=()=>submitOrder("parts-case","conveyor");
  // In fleet mode the shuttle pin opens the operating deck. The independent commissioning replay keeps its own controls.
  get("railPin").addEventListener("click",e=>{
    if(document.body.dataset.fleet!=="true")return;
    e.stopImmediatePropagation();open("rail");
  },{capture:true});
  function receiveCase(cargo) {
    if(receipts.has(cargo.order))return false;
    const id="Fleet order "+cargo.order;
    if(!makeConveyor().enqueue({id,mass_kg:cargo.mass_kg}))return false;
    receipts.add(cargo.order);
    get("workcellFleetReceipt").textContent=id+" received from "+cargo.vehicle+".";
    return true;
  }
  makeRail();
  return {open,receiveCase,resyncRail(){lastRailState="";syncRail(rail.state());},advance(dt){
    elapsed+=dt;
    if(elapsed<.10)return;
    const seconds=elapsed;elapsed=0;
    if(activePanel==="conveyor"&&dialog.open)berthRelease.refresh();
    if(rail){rail.update(seconds);syncRail(rail.state());}
    if(conveyor) {
      if(conveyor.snapshot().active)conveyor.advance(seconds);
      const s=conveyor.snapshot(),label="Conveyor B · "+s.phase+(s.receiver?" · "+s.receiver:"");
      if(lineActivity.textContent!==label)lineActivity.textContent=label;
    }
  },reset(){
    elapsed=0;receipts.clear();lastRailState="";
    rail?.reset();
    if(conveyor){conveyor.destroy();conveyor=null;if(activePanel==="conveyor")makeConveyor();}
    lineActivity.textContent="Conveyor B · Ready";get("workcellFleetReceipt").textContent="";shelves.reset();
  },inspection(){return {rail:rail?.state()??null,conveyor:conveyor?.snapshot()??null,
    received_orders:[...receipts],shelf_requests:shelves.requests()};}};
}
