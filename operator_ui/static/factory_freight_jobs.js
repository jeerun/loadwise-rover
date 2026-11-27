// Preserve the original commissioning skin for its own signed replays. Draw
// the shift's freight pallet, tape and carton at registered dimensions.
window.paintFactoryFreightUnit=function(T,unit,slot,deckTop){
  let variant=unit.userData.freightVariant;
  if(!variant && !slot?.size_m)return;
  if(!variant){
    const geometry=new T.BoxGeometry(1,1,1), material=color=>new T.MeshStandardMaterial({color,roughness:.82});
    const group=new T.Group(),old=[...unit.children],wood=material(0xa78a62);
    group.position.z=deckTop;unit.add(group);
    function box(m,w,d,h,x,y,z){const b=new T.Mesh(geometry,m);b.scale.set(w,d,h);b.position.set(x,y,z);group.add(b);return b;}
    for(const y of equipment.feeder.load.runner_center_y_m)box(wood,equipment.feeder.load.runner_width_m,.80,.105,y,0,.0525);
    const board=equipment.board_top_m;
    box(wood,1.2,.8,board-.105,0,0,(board+.105)/2);
    const carton=box(material(0xc29869),1,1,1,0,0,0), tape=box(material(0xd5b68a),1,.045,.003,0,0,0);
    variant=unit.userData.freightVariant={group,old,carton,tape};
  }
  const active=Boolean(slot?.size_m);variant.group.visible=active;
  for(const child of variant.old)child.visible=!active;
  if(active){const [w,d,h]=slot.size_m;variant.carton.scale.set(w,d,h);variant.carton.position.z=equipment.board_top_m+h/2;
    variant.tape.scale.x=w;variant.tape.position.z=equipment.board_top_m+h;}
};

// Mounted in the running factory map. The rack owns carton identity until the
// reach truck has placed the carton on the reserved transfer stand.
window.mountFactoryFreightJobs = function(root,{rack,activateRack,legacyState,onMap}) {
  const {rail,feeder,carrier_kg,board_top_m}=equipment;
  const machine=createRailLoadingSequence(equipment);
  const bays=[...rail.car.pallets].reverse();
  const station=id=>rail.stations.find(s=>s.id===id);
  const west=station("west"),east=station("east");
  const kg=n=>Number(n.toFixed(1))+" kg";
  let phase="draft", at="west", x=west.x_m, speed=0, trip=null, tripTime=0;
  let manifest=[], selected=new Map(), history=[], delivered=[], serial=0, stand="", ticket="", pickup=0;
  let occupied=false, notice="", lastStamp="", inventoryStamp="";
  root.innerHTML=`<div class="freight-intro"><div><p>Shipping F / West receiving</p><h3>Load the freight shuttle</h3></div><span>Browser shift</span></div>
    <div class="freight-body"><section class="freight-plan"><h4>Choose cartons</h4><button type="button" data-fill>Fill three positions</button><div data-bays></div>
    <p data-total></p><button type="button" data-go>Collect and load</button><details><summary>Cartons that do not fit</summary><ul data-oversize></ul></details>
    <p role="status" data-notice></p></section>
    <section class="freight-watch"><div data-view></div>
    <div class="freight-now"><div><b data-phase></b><p data-detail></p></div>
    <label>Factory clock <select data-rate><option value="1">1×</option><option value="4">4×</option><option value="12">12×</option></select></label>
    <button type="button" data-clock>Pause</button></div><button type="button" data-floor>Follow on factory map</button></section></div>
    <details><summary>Handling sequence and evidence</summary>
    <ol><li>F-RT retrieves each selected carton to a transfer stand.</li><li>The shift books repacking onto a freight pallet and staging at West. The floor movement between these cells is a declared handoff.</li>
    <li>PT1 brings each pallet to the lift and withdraws. The table rises, the pusher transfers to the entrance, and powered rollers fill the furthest selected position first.</li></ol>
    <p>The original QNX / Gazebo lift trial measured one 120 kg pallet at P1. Variable loads, roller indexing and their shuttle trips use the browser handling model.</p>
    <a href="Freight-Loading.html" target="_blank" rel="noopener">Inspect the recorded P1 lift</a> ·
    <a href="Roller-Commands.html" target="_blank" rel="noopener">See native QNX roller permits and fault holds</a></details>
    <details><summary>Freight receipts</summary><ol data-history></ol></details>`;
  const el=key=>root.querySelector("[data-"+key+"]");
  const controls=new Map();
  for(const b of bays){
    const label=document.createElement("label"),text=document.createElement("span"),field=document.createElement("select");
    text.textContent=b.id+" · "+({P3:"Far end",P2:"Middle",P1:"Lift entrance"})[b.id];
    field.setAttribute("aria-label","Carton for "+b.id);field.dataset.bay=b.id;
    field.onchange=()=>{selected.set(b.id,field.value);notice="";paint();};
    label.append(text,field);el("bays").append(label);controls.set(b.id,field);
  }
  const view=mountRailLoadingVisual(el("view"),{rail,ground:feeder});
  const phaseText={draft:"Choose one to three cartons",retrieving:"F-RT · picking from the rack",
    ready:"RT1 · freight secured",outbound:"RT1 · travelling east",arrived:"RT1 · East shipping berth",
    empty:"RT1 · empty at East",returning:"RT1 · returning to West",held:"Order on hold"};
  const actionText={draft:"Collect and load",retrieving:"Collecting cartons",loading:"Loading shuttle",
    ready:"Send to East shipping",outbound:"Shuttle moving",arrived:"Release to East receiving",empty:"Return empty to West",
    returning:"Returning to West",held:"Resume collection"};
  const handlingText={pick_up:"PT1 picks up the pallet",approach:"PT1 approaches the floor lift",
    set_down:"PT1 sets the pallet down",withdraw:"PT1 withdraws its forks",raise_lift:"The table lifts to deck height",
    feed:"The pusher transfers to P1",retract_pusher:"The pusher clears the deck",index_deck:"Rollers advance to the selected bay",
    capture:"The bay restraint closes",lower_lift:"The empty table returns to the floor"};
  let stockRevision=-1,stockRows=[];
  function stock() {
    if(stockRevision===rack.revision)return stockRows;
    stockRevision=rack.revision;
    stockRows=rack.snapshot().slots.filter(p=>p.cargo_id && !p.reserved_by).map(p=>({
      slot:p.id,id:p.cargo_id,name:p.contents,net:p.net_mass_kg,gross:+(p.net_mass_kg+carrier_kg).toFixed(1),
      size:p.cargo_size_m
    }));
    return stockRows;
  }
  function fits(item) {
    const [w,d,h]=item.size, [length,width]=bays[0].size_xy_m;
    return Math.max(w,d)<=length && Math.min(w,d)<=width && h+board_top_m<=bays[0].top_m-rail.car.deck_top_m+1e-8 &&
      item.gross<=Math.min(feeder.load.mass_kg,bays[0].design_loaded_kg);
  }
  function inputs(list) {
    return bays.filter(b=>selected.get(b.id)).map(b=>{
      const item=list.find(r=>r.id===selected.get(b.id));
      if(!item || !fits(item))throw Error("That carton is unavailable or exceeds the freight envelope.");
      return {slot_id:b.id,unit_id:item.id,source:item.slot,contents:item.name,mass_kg:item.gross,
        net_mass_kg:item.net,height_m:board_top_m+item.size[2],cargo_size_m:[Math.max(item.size[0],item.size[1]),
          Math.min(item.size[0],item.size[1]),item.size[2]],pallet_interface:"west-through-pockets"};
    });
  }
  function refreshStock() {
    if(phase!=="draft")return;
    const list=stock(),key=list.map(p=>p.slot+"/"+p.id).join(",");if(key===inventoryStamp)return;
    inventoryStamp=key;
    el("oversize").replaceChildren(...list.filter(p=>!fits(p)).map(p=>{const li=document.createElement("li");
      li.textContent=p.name+" · "+p.slot+" · "+p.size.map((m,i)=>(m+(i===2?board_top_m:0)).toFixed(2)).join(" × ")+" m including board. Deck envelope 1.20 × 0.80 × 0.66 m.";return li;}));
    for(const [bay,field] of controls){
      field.replaceChildren(new Option("Leave empty",""),...list.filter(fits).map(p=>new Option(p.name+" · "+kg(p.net)+" · "+p.slot,p.id)));
      if(!list.some(p=>p.id===selected.get(bay)))selected.delete(bay);
    }
  }
  function seed() {
    const row=stock().find(fits);
    if(row)selected.set(bays[0].id,row.id);
  }
  const record=(event,item=null)=>{history.push({order:ticket,event,unit_id:item?.unit_id??null,
    slot_id:item?.slot_id??null,mass_kg:item?.mass_kg??null,scope:"browser shift"});};
  function start(){
    if(phase!=="draft"||at!=="west")return;
    const old=legacyState();
    if(old.loaded || old.active || old.at_berth!=="west")throw Error("Return the commissioning shuttle to West and empty it before starting this order.");
    const batch=inputs(stock());if(!batch.length)throw Error("Choose at least one carton.");
    createRailLoadingSequence(equipment).start(batch);
    const label="RT1-W"+(serial+1);
    const reserved=rack.reserveFreight(batch.map(r=>r.unit_id),label);
    if(!reserved.ok)throw Error(reserved.reason);
    activateRack();serial++;ticket=label;manifest=batch;stand=reserved.stand;pickup=0;
    occupied=true;phase="retrieving";notice="";record("order accepted");nextPickup();
  }
  function nextPickup(){
    const result=rack.retrieveFreight(manifest[pickup].unit_id,stand,ticket);
    if(!result.ok){phase="held";notice=result.reason;}
  }
  function startTravel(to) {
    const target=station(to),c=rail.control;
    trip=railLoadingStroke(target.x_m-x,c.max_speed_mps,Math.min(c.acceleration_mps2,c.service_brake_mps2));
    tripTime=0;phase=to==="east"?"outbound":"returning";record("depart "+at);
  }
  function action(){
    try{
      if(phase==="draft")start();
      else if(phase==="held"){phase="retrieving";notice="";nextPickup();}
      else if(phase==="ready" && machine.snapshot().secured_count===manifest.length)startTravel("east");
      else if(phase==="arrived" && at==="east" && speed===0){
        delivered.push(...manifest.map(m=>({...m,destination:"East receiving",order:ticket})));
        record("released at East receiving");manifest=[];machine.reset();phase="empty";
      }else if(phase==="empty")startTravel("west");
    }catch(e){notice=e.message;}
    paint();
  }
  function advance(dt){
    if(!(dt>0)||!Number.isFinite(dt))return;
    if(phase==="retrieving"){
      const id=manifest[pickup].unit_id;
      if(rack.takeFreight(id,stand,ticket)){
        record("at West staging · declared repack and inter-cell handoff",manifest[pickup]);pickup++;
        if(pickup===manifest.length){rack.releaseFreight(ticket);machine.start(manifest);phase="loading";}
        else nextPickup();
      }else if(!rack.busy){
        phase="held";notice="The reach-truck pickup was interrupted. The source and stand are reserved for this order.";
      }
    }else if(phase==="loading"){
      const previous=machine.snapshot(),s=machine.advance(dt);
      for(const p of s.pallets)if(p.secured && !previous.pallets.find(row=>row.unit_id===p.unit_id)?.secured)record("secured on "+p.slot_id,p);
      if(s.status==="complete")phase="ready";
    }else if(phase==="outbound"||phase==="returning"){
      const end=phase==="outbound"?east:west;
      tripTime=Math.min(trip.duration,tripTime+dt);const k=trip.sample(tripTime);
      x=station(at).x_m+k.position;speed=k.speed;
      if(tripTime>=trip.duration){x=end.x_m;speed=0;at=end.id;record("arrived "+at);
        phase=at==="east"?"arrived":"draft";if(phase==="draft"){occupied=false;selected.clear();inventoryStamp="";seed();}}
    }
    if(occupied||root.getClientRects().length)paint();
  }
  function mapState() {
    const s=machine.snapshot();
    return {scope:"browser freight",x_m:x,y_m:west.y_m,speed_m_s:speed,at_berth:phase==="outbound"||phase==="returning"?null:at,
      slots:rail.car.pallets.map(b=>{const p=s.pallets.find(r=>r.slot_id===b.id && r.secured);
        return {id:b.id,loaded:Boolean(p),secured:Boolean(p),unit_id:p?.unit_id??null,mass_kg:p?.mass_kg??0,size_m:p?.cargo_size_m??null};})};
  }
  function snapshot(){return {phase,at_berth:mapState().at_berth,vehicle:"PT1",rack_vehicle:"F-RT",railcar:"RT1",
    order:ticket,plan:structuredClone(manifest),west:machine.snapshot(),deck:mapState(),history:structuredClone(history),
    delivered:structuredClone(delivered),authority:"browser handling model"};}
  function paint(){
    if(occupied)onMap(mapState());
    if(!root.getClientRects().length)return;
    refreshStock();
    for(const [bay,field] of controls){field.value=selected.get(bay)||"";field.disabled=phase!=="draft";
      for(const o of field.options)o.disabled=Boolean(o.value && [...selected].some(([k,v])=>k!==bay && o.value===v));}
    let plan=manifest;
    if(phase==="draft"){try{plan=inputs(stock());}catch{plan=[];}}
    const sum=plan.reduce((v,m)=>v+m.mass_kg,0);
    el("total").textContent=plan.length+" / 3 positions · "+kg(sum)+" including "+kg(carrier_kg)+" per freight pallet";
    const s=machine.snapshot();
    const label=phase==="loading"?handlingText[s.phase]:phaseText[phase];
    el("phase").textContent=label;
    el("detail").textContent=phase==="retrieving"?manifest[pickup].contents+" · "+manifest[pickup].source+" → "+stand:
      phase==="loading"?s.active_unit_id+" → "+s.active_slot_id+" · "+Math.ceil(s.duration_s-s.elapsed_s)+" s remaining":
      phase==="outbound"||phase==="returning"?Math.ceil(trip.duration-tripTime)+" s remaining · "+Math.abs(speed).toFixed(2)+" m/s":
      phase==="ready"?"All selected restraints engaged.":phase==="arrived"?"Stopped. Goods may now be released.":
      phase==="draft"?"F-RT picks from the shelf. PT1 feeds the floor lift.":"";
    el("go").textContent=actionText[phase];el("go").disabled=!["draft","ready","arrived","empty","held"].includes(phase)||(phase==="draft"&&!plan.length);
    el("fill").hidden=phase!=="draft";el("fill").disabled=phase!=="draft"||stock().filter(fits).length<3;
    el("rate").value=document.getElementById("fleetRate").value;
    el("clock").textContent=document.getElementById("fleetPause").textContent;
    el("notice").textContent=notice;
    const inWest=phase==="loading"||phase==="ready"||phase==="draft"||phase==="retrieving";
    el("view").hidden=!inWest;if(inWest)view.update(s);
    const stamp=history.length+"/"+phase;if(stamp!==lastStamp){
      lastStamp=stamp;el("history").replaceChildren(...history.map(row=>{const li=document.createElement("li");
        li.textContent=row.order+" · "+(row.unit_id?row.unit_id+" · ":"")+row.event;return li;}));
    }
  }
  function reset(){if(ticket)rack.releaseFreight(ticket);machine.reset();phase="draft";at="west";x=west.x_m;speed=0;trip=null;
    occupied=false;ticket="";serial=0;manifest=[];history=[];delivered=[];selected.clear();inventoryStamp="";notice="";seed();paint();}
  el("go").onclick=action;el("rate").onchange=()=>{
    const rate=document.getElementById("fleetRate");rate.value=el("rate").value;rate.dispatchEvent(new Event("change",{bubbles:true}));};
  el("clock").onclick=()=>{document.getElementById("fleetPause").click();paint();};
  el("floor").onclick=()=>{
    const section=document.getElementById("fleetSection");
    if(section.value){section.value="";section.dispatchEvent(new Event("change",{bubbles:true}));}
    root.closest("dialog").close();
    document.getElementById("map").scrollIntoView({block:"center",behavior:"instant"});
    document.querySelector("#workcellActivity button")?.focus({preventScroll:true});
  };
  el("fill").onclick=()=>{
    if(phase!=="draft")return;
    const rows=stock().filter(fits);
    // Prefer the actual three registered cartons in the mixed-mass controller case.
    const ids=["F-N1-L1-B5","F-N1-L1-B3","F-N1-L1-B1"];
    const available=[...ids.map(id=>rows.find(p=>p.id===id)).filter(Boolean),...rows.filter(p=>!ids.includes(p.id))];
    if(available.length<3)return;
    bays.forEach((b,i)=>selected.set(b.id,available[i].id));notice="";paint();
  };
  seed();paint();return {advance,reset,paint,snapshot,ownsDeck:()=>occupied};
};
