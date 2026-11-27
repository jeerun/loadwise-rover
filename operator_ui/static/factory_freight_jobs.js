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
window.mountFactoryFreightJobs = function(root,{rack,activateRack,legacyState,onMap,startLine,lineState}) {
  const {rail,feeder,carrier_kg,board_top_m}=equipment;
  const machine=createRailLoadingSequence(equipment);
  const route=equipment.transferRoute,layout=railLoadingLayout(equipment);
  if(!route?.segments?.length || Math.hypot(route.west_pose[0]-layout.inlet_x_m,route.west_pose[1]-layout.home_y_m)>1e-5 ||
    Math.abs(Math.sin(route.west_pose[2]-Math.PI/2))>1e-5 || Math.cos(route.west_pose[2]-Math.PI/2)<0)
    throw Error("The surveyed floor link must end at the West feeder approach.");
  const loadedTrip=freightRouteMotion(route,feeder.control),emptyTrip=freightRouteMotion(route,feeder.control,true);
  const road=freightTrafficReservation(route,loadedTrip,feeder,layout);
  window.loadWiseFreightRoad=road;
  const fork=feeder.vehicle.fork, forkLift=railLoadingStroke(fork.raised_top_m-fork.lowered_top_m,.10,.15);
  const bays=[...rail.car.pallets].reverse();
  const station=id=>rail.stations.find(s=>s.id===id);
  const west=station("west"),east=station("east");
  const kg=n=>Number(n.toFixed(1))+" kg";
  let phase="draft", at="west", x=west.x_m, speed=0, trip=null, tripTime=0;
  let manifest=[], selected=new Map(), history=[], delivered=[],serial=0,stand="",ticket="",pickup=0;
  let stationClock=0,t=0,repack=null,truckAt="shipping",secured=[],returnedBases=0,rackIndex=0,rackBlocked="";
  let selectedId="",holdId="",chosenHold="",planRows="",benchClaim=false;
  let occupied=false, notice="", lastStamp="", inventoryStamp="";
  root.innerHTML=`<div class="freight-intro"><div><p>Shipping F / West receiving</p><h3>Load the freight shuttle</h3></div><span>Browser shift</span></div>
    <div class="freight-body"><section class="freight-plan"><h4>Choose cartons</h4><button type="button" data-fill>Fill three positions</button><div data-bays></div>
    <p data-total></p><label>Restraint test <select data-hold aria-label="Carton to hold at pickup"></select></label>
    <button type="button" data-go>Collect and load</button><details><summary>Cartons that do not fit</summary><ul data-oversize></ul></details>
    <p role="status" data-notice></p></section>
    <section class="freight-watch"><div data-route class="freight-route"><b>Shipping F → West receiving</b>
    <canvas role="img" aria-label="PT1 on the surveyed factory route"></canvas><small data-route-label></small></div>
    <div data-view></div>
    <div class="freight-now"><div><b data-phase></b><p data-detail></p></div>
    <label>Factory clock <select data-rate><option value="1">1×</option><option value="4">4×</option><option value="12">12×</option></select></label>
    <button type="button" data-clock>Pause</button></div>
    <div data-interlock class="freight-interlock" hidden><strong>Pickup locked</strong><p data-hold-detail></p>
    <button type="button" data-confirm-restraint>Confirm restraint and resume</button>
    <button type="button" data-start-line>Run Production B conveyor</button><span data-line-status></span></div>
    <button type="button" data-floor>Follow on factory map</button></section></div>
    <section data-tracking class="freight-tracking" hidden><h4>Carton tracker</h4><div data-rows></div><p data-focus></p></section>
    <details><summary>Handling sequence and evidence</summary>
    <ol><li>F-RT retrieves the selected carton on its 4 kg rack pallet to F-STAND-1.</li>
    <li>The packing station lifts the carton off that pallet, transfers it to a 20 kg freight pallet at the floor pickup and checks its restraint. Packing and empty rack-pallet collection are declared station operations in the browser model.</li>
    <li>PT1 reserves the Shipping F loading area, east arcade and lower court for travel. It stops before reversing in the West approach. The next shelf pickup starts after West arrival; PT1 waits for the stand before returning empty. Production B runs in a separate cell.</li>
    <li>PT1 brings each pallet to the lift and withdraws. The table rises, the pusher transfers to the entrance, and powered rollers fill the furthest selected position first.</li></ol>
    <p data-native></p><p>The original QNX / Gazebo lift trial measured one 120 kg pallet at P1. These interactive shift times come from the browser models.</p>
    <a href="West-Transfer.html" target="_blank" rel="noopener">Inspect QNX transfer trial</a> ·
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
    empty:"RT1 · empty at East",returning:"RT1 · returning to West",held:"Shelf pickup interrupted",
    packing:"Shipping F · changing pallets",restraint_hold:"PT1 · held at floor pickup",fork_pickup:"PT1 · raising forks",
    to_west:"PT1 · travelling to West",empty_feeder:"PT1 · returning to Shipping F"};
  const actionText={draft:"Collect and load",retrieving:"Collecting cartons",loading:"Loading shuttle",
    ready:"Send to East shipping",outbound:"Shuttle moving",arrived:"Release to East receiving",empty:"Return empty to West",
    returning:"Returning to West",held:"Resume collection",packing:"Packing carton",restraint_hold:"Pickup locked",
    fork_pickup:"Lifting freight",to_west:"Delivering to West",empty_feeder:"Collecting next carton"};
  const packingNames={lift_carton:"Lifting carton off rack pallet",cross_to_pallet:"Transferring carton",seat_carton:"Lowering onto freight pallet"};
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
        net_mass_kg:item.net,source_size_m:[...item.size],height_m:board_top_m+item.size[2],cargo_size_m:[Math.max(item.size[0],item.size[1]),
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
    slot_id:item?.slot_id??null,mass_kg:item?.mass_kg??null,time_s:stationClock,scope:"browser shift"});};
  function shelfPick() {
    if(rackIndex>=manifest.length)return;
    const item=manifest[rackIndex];
    const result=rack.retrieveFreight(item.unit_id,stand,ticket);
    rackBlocked=result.ok?"":result.reason;
    if(result.ok)rackIndex++;
  }
  function start(){
    if(phase!=="draft"||at!=="west")return;
    const old=legacyState();
    if(old.loaded || old.active || old.at_berth!=="west")throw Error("Return the commissioning shuttle to West and empty it before starting this order.");
    const batch=inputs(stock());if(!batch.length)throw Error("Choose at least one carton.");
    createRailLoadingSequence(equipment).start(batch);
    const obstruction=road.blocker(window.loadWiseFleetTraffic());
    if(obstruction)throw Error(obstruction);
    const label="RT1-W"+(serial+1);
    const reserved=rack.reserveFreight(batch.map(r=>r.unit_id),label,"F-STAND-1");
    if(!reserved.ok)throw Error(reserved.reason);
    activateRack();road.occupy();serial++;ticket=label;manifest=batch;stand=reserved.stand;pickup=0;
    selectedId=batch.some(p=>p.unit_id===selectedId)?selectedId:batch[0].unit_id;
    holdId=chosenHold;returnedBases=0;secured=[];benchClaim=false;rackIndex=0;rackBlocked="";
    occupied=true;phase="retrieving";notice="";t=0;
    record("order accepted");shelfPick();
  }
  function startTravel(to) {
    const target=station(to),c=rail.control;
    trip=railLoadingStroke(target.x_m-x,c.max_speed_mps,Math.min(c.acceleration_mps2,c.service_brake_mps2));
    tripTime=0;phase=to==="east"?"outbound":"returning";record("depart "+at);
  }
  function action(){
    try{
      if(phase==="draft")start();
      else if(phase==="held"){phase="retrieving";notice="";rackBlocked="";shelfPick();}
      else if(phase==="ready" && secured.length===manifest.length)startTravel("east");
      else if(phase==="arrived" && at==="east" && speed===0){
        delivered.push(...manifest.map(m=>({...m,destination:"East receiving",order:ticket})));
        record("released at East receiving");manifest=[];secured=[];machine.reset();phase="empty";
      }else if(phase==="empty")startTravel("west");
    }catch(e){notice=e.message;}
    paint();
  }
  function beginPacking(item) {
    const state=rack.snapshot(),place=state.stands.find(p=>p.id===stand);
    if(truckAt==="west" && place?.cargo_id===item.unit_id){
      phase="empty_feeder";t=0;record("PT1 depart West empty for staged carton",item);return true;
    }
    if(place?.cargo_id===item.unit_id && place.cargo_center_xyz_m && rack.takeFreight(item.unit_id,stand,ticket)){
      const end=freightPalletCenter(route.origin_pose,fork.lowered_top_m,equipment,item);
      repack=freightRepackMotion(place.cargo_center_xyz_m,end,item.cargo_size_m);
      phase="packing";t=0;benchClaim=true;record("packing station accepted carton on rack pallet",item);
      return true;
    }
    if(!state.active){
      const cancelled=state.jobs.findLast(j=>j.cargo_id===item.unit_id && j.status==="cancelled");
      if(cancelled && rackIndex===pickup+1)rackIndex=pickup;
      if(rackBlocked || cancelled || rackIndex<=pickup){
        phase="held";notice=rackBlocked || "Shelf pickup interrupted. The carton and stand remain reserved.";
      }
    }
    return false;
  }
  function confirmRestraint() {
    if(phase!=="restraint_hold" || holdId!==manifest[pickup]?.unit_id)return;
    record("restraint confirmed · pickup released",manifest[pickup]);holdId="";
    phase="fork_pickup";t=0;paint();
  }
  function advance(dt){
    if(!(dt>0)||!Number.isFinite(dt))return;
    const targetClock=stationClock+dt;
    let left=dt;
    function tick(duration){
      const used=Math.min(left,Math.max(0,duration-t));t+=used;left-=used;stationClock+=used;
      return t>=duration;
    }
    while(left>1e-9){
      const item=manifest[pickup];
      if(phase==="retrieving"){
        // Rack movement has its own phase sample on the same fleet clock. Do
        // not credit time elapsed before the stand actually received this load.
        if(!beginPacking(item))break;
        const completion=rack.snapshot().jobs.findLast(j=>j.cargo_id===item.unit_id && j.status==="completed");
        if(completion){left=Math.min(left,Math.max(0,rack.snapshot().time_s-completion.completed_s));stationClock=targetClock-left;}
      }else if(phase==="packing"){
        if(!tick(repack.duration))break;
        returnedBases++;benchClaim=false;record("carton seated on freight pallet · empty rack pallet collected",item);
        phase=holdId===item.unit_id?"restraint_hold":"fork_pickup";t=0;
        if(phase==="restraint_hold")record("pickup denied · restraint open",item);
      }else if(phase==="fork_pickup"){
        if(!tick(forkLift.duration))break;
        phase="to_west";t=0;record("PT1 loaded · depart Shipping F",item);
      }else if(phase==="to_west"){
        if(!tick(loadedTrip.duration))break;
        truckAt="west";machine.reset();machine.start([item],{feeder_arrives_loaded:true,secured_pallets:secured});
        phase="loading";t=0;record("PT1 arrived at West with carton",item);
        if(rackIndex<manifest.length)shelfPick();
      }else if(phase==="loading"){
        const before=machine.snapshot(),used=Math.min(left,before.duration_s-before.elapsed_s);
        const now=machine.advance(used);left-=used;stationClock+=used;
        if(now.secured_count && !before.secured_count)record("secured on "+item.slot_id,item);
        if(now.status!=="complete")break;
        secured.push(now.pallets[0]);machine.reset();pickup++;t=0;
        phase=pickup<manifest.length?"retrieving":"ready";
        if(phase==="ready"){rack.releaseFreight(ticket);road.park();}
      }else if(phase==="empty_feeder"){
        if(!tick(emptyTrip.duration))break;
        truckAt="shipping";phase="retrieving";t=0;
      }else if(phase==="outbound"||phase==="returning"){
        const end=phase==="outbound"?east:west,used=Math.min(left,trip.duration-tripTime);
        tripTime+=used;left-=used;stationClock+=used;
        const k=trip.sample(tripTime);x=station(at).x_m+k.position;speed=k.speed;
        if(tripTime>=trip.duration){x=end.x_m;speed=0;at=end.id;record("arrived "+at);
          phase=at==="east"?"arrived":"draft";
          if(phase==="draft"){occupied=false;road.park();selected.clear();chosenHold="";inventoryStamp="";seed();}}
        else break;
      }else break;
    }
    stationClock=targetClock;
    if(occupied||root.getClientRects().length)paint();
  }
  function westState() {
    const s=machine.snapshot();
    s.pallets=[...secured.map(p=>({...p})),...s.pallets];
    s.secured_count=s.pallets.filter(p=>p.secured).length;
    s.secured_mass_kg=s.pallets.reduce((n,p)=>n+(p.secured?p.mass_kg:0),0);
    s.planned_mass_kg=manifest.reduce((n,p)=>n+p.mass_kg,0);
    s.remaining_capacity_kg=rail.car.design_payload_limit_kg-s.secured_mass_kg;
    return s;
  }
  function feederState(westStatus){
    const item=manifest[pickup],local=westStatus.pallets.find(p=>p.unit_id===item?.unit_id);
    let pose=truckAt==="west"?route.west_pose:route.origin_pose,top=fork.lowered_top_m;
    let cargo=null,eta=null,velocity=0,station=truckAt==="west"?route.length_m:0;
    if(phase==="to_west"||phase==="empty_feeder"){
      const motion=phase==="to_west"?loadedTrip:emptyTrip,k=motion.sample(t);
      pose=k.pose;station=k.station_m;velocity=k.speed_m_s;eta=motion.duration-t;
      if(phase==="to_west"){top=fork.raised_top_m;cargo=item.unit_id;}
    }else if(phase==="loading"){
      pose=[westStatus.feeder.x_m,westStatus.feeder.y_m,westStatus.feeder.yaw_rad];top=westStatus.feeder.fork_top_m;
      cargo=local?.support==="feeder"?item.unit_id:null;
      eta=westStatus.phase_duration_s-westStatus.phase_elapsed_s;
    }else if(phase==="fork_pickup"){
      top+=forkLift.sample(t).position;cargo=top>feeder.load.entry_top_m?item.unit_id:null;eta=forkLift.duration-t;
    }
    return {id:"PT1",x_m:pose[0],y_m:pose[1],yaw_rad:pose[2],fork_top_m:top,speed_m_s:velocity,
      carrying_id:cargo,phase,eta_s:eta,station_m:station,route_id:route.id};
  }
  function custody(item,rs,w,f){
    const row={order:ticket,unit_id:item.unit_id,slot_id:item.slot_id,owner:item.source,stage:"Reserved on shelf",
      eta_s:null,eta_label:"Awaiting pickup",position_xyz_m:null,mass_kg:item.mass_kg,size_m:item.cargo_size_m,
      yaw_rad:item.source_size_m[1]>item.source_size_m[0]?Math.PI/2:0,pallet_bottom_m:null};
    const set=(owner,stage,xyz,eta=null,label="")=>Object.assign(row,{owner,stage,position_xyz_m:xyz,eta_s:eta,eta_label:label});
    const p=w.pallets.find(r=>r.unit_id===item.unit_id);
    if(p){
      const offset=p.secured?x-west.x_m:0;
      row.yaw_rad=0;row.pallet_bottom_m=p.bottom_m;
      const xyz=[p.x_m+offset,p.y_m,p.bottom_m+board_top_m+item.cargo_size_m[2]/2];
      if(p.secured)return set("RT1 / "+p.slot_id,"Restrained",xyz,phase==="outbound"?trip.duration-tripTime:null,
        phase==="outbound"?"East berth":"Awaiting dispatch");
      return set(({feeder:"PT1",lift:"West lift",transfer:"West lift / RT1",rollers:"RT1 rollers",deck:"RT1 deck"})[p.support]||"West berth",
        handlingText[w.phase],xyz,w.duration_s-w.elapsed_s,"West cycle complete");
    }
    if(item===manifest[pickup] && ["packing","fork_pickup","restraint_hold","to_west"].includes(phase)){
      const xyz=freightPalletCenter([f.x_m,f.y_m,f.yaw_rad],f.fork_top_m,equipment,item);
      const finalYaw=f.yaw_rad-Math.PI/2;
      if(phase==="packing"){
        const startYaw=row.yaw_rad,delta=Math.atan2(Math.sin(finalYaw-startYaw),Math.cos(finalYaw-startYaw));
        row.yaw_rad=startYaw+delta*repack.sample(t).turn;
        return set("F packing station",packingNames[repack.sample(t).phase],repack.sample(t).xyz,repack.duration-t,"Freight pallet seated");
      }
      row.yaw_rad=finalYaw;row.pallet_bottom_m=Math.max(0,f.fork_top_m-feeder.load.entry_top_m);
      if(phase==="restraint_hold")return set("F freight pallet","Restraint open · PT1 held",xyz,null,"Awaiting restraint");
      if(phase==="fork_pickup")return set(f.carrying_id?"PT1":"F freight pallet","Raising PT1 forks",xyz,forkLift.duration-t,"Pickup complete");
      return set("PT1","Loaded to West",xyz,loadedTrip.duration-t,"West arrival");
    }
    if(rs.active?.cargo_id===item.unit_id){
      const j=rs.active;
      return set(j.picked_s===null?item.source:"F-RT","Rack "+j.phase,j.cargo_center_xyz_m,j.remaining_s,"Transfer stand");
    }
    const place=rs.stands.find(r=>r.cargo_id===item.unit_id)||rs.slots.find(r=>r.cargo_id===item.unit_id);
    return set(place?.id||item.source,place?.kind==="stand"?"Waiting at transfer stand":"Reserved on shelf",
      place?.cargo_center_xyz_m??null,null,place?.kind==="stand"?"Awaiting PT1":"Awaiting F-RT");
  }
  function mapState() {
    const s=westState(),f=feederState(s),rs=manifest.length?rack.snapshot():null;
    return {scope:"browser freight",x_m:x,y_m:west.y_m,speed_m_s:speed,at_berth:phase==="outbound"||phase==="returning"?null:at,
      feeder:f,lift:s.lift,pusher:s.pusher,custody:manifest.map(item=>custody(item,rs,s,f)),active_unit_id:selectedId,order:ticket,
      slots:rail.car.pallets.map(b=>{const p=s.pallets.find(r=>r.slot_id===b.id && r.secured);
        return {id:b.id,loaded:Boolean(p),secured:Boolean(p),unit_id:p?.unit_id??null,mass_kg:p?.mass_kg??0,size_m:p?.cargo_size_m??null};})};
  }
  function snapshot(){const deck=mapState();return {phase,at_berth:deck.at_berth,vehicle:"PT1",rack_vehicle:"F-RT",railcar:"RT1",
    order:ticket,plan:structuredClone(manifest),west:westState(),deck,history:structuredClone(history),
    selected_unit_id:selectedId,active_unit_id:manifest[pickup]?.unit_id??null,feeder:deck.feeder,custody:deck.custody,
    rack_pallets_collected:returnedBases,packing_station_occupied:benchClaim,clock_s:stationClock,road_reservation:road.mode,
    delivered:structuredClone(delivered),authority:"browser handling model"};}
  const routePoints=Array.from({length:161},(_,i)=>loadedTrip.pose(route.length_m*i/160));
  const routeCanvas=el("route").querySelector("canvas"),routeContext=routeCanvas.getContext("2d");
  let diagramStamp="",trackerStamp="";
  function drawRoute(f) {
    const width=Math.round(routeCanvas.clientWidth),height=Math.round(routeCanvas.clientHeight);
    if(!routeContext || !width || !height)return;
    const ratio=Math.min(window.devicePixelRatio||1,2),stamp=[width,height,ratio,f.station_m.toFixed(2),f.carrying_id,phase].join("/");
    if(stamp===diagramStamp)return;
    diagramStamp=stamp;routeCanvas.width=width*ratio;routeCanvas.height=height*ratio;
    const c=routeContext;c.setTransform(ratio,0,0,ratio,0,0);
    const xs=routePoints.map(p=>p[0]),ys=routePoints.map(p=>p[1]),minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys);
    const scale=Math.min((width-44)/Math.max(1,maxX-minX),(height-38)/Math.max(1,maxY-minY));
    const center=[(minX+maxX)/2,(minY+maxY)/2];
    const xy=([x,y])=>[(x-center[0])*scale+width/2,(center[1]-y)*scale+height/2];
    const line=(points,color,weight)=>{c.beginPath();points.forEach((p,i)=>{const v=xy(p);if(i)c.lineTo(...v);else c.moveTo(...v);});
      c.lineJoin="round";c.strokeStyle=color;c.lineWidth=weight;c.stroke();};
    line(routePoints,"#273933",8);line(routePoints,"#83a99b",2);
    for(const [pose,label] of [[route.origin_pose,"F"],[route.west_pose,"W"]]){
      const [px,py]=xy(pose);c.fillStyle="#d0e0d2";c.fillRect(px-3,py-3,6,6);
      c.font="bold 11px system-ui";c.fillText(label,px+6,py-6);
    }
    const [px,py]=xy([f.x_m,f.y_m]);
    c.save();c.translate(px,py);c.rotate(-f.yaw_rad);c.fillStyle="#f2ad6e";
    c.beginPath();c.moveTo(8,0);c.lineTo(-5,5);c.lineTo(-5,-5);c.closePath();c.fill();c.restore();
    el("route-label").textContent="PT1 · "+(f.carrying_id||"Empty forks")+"  /  "+f.station_m.toFixed(1)+" of "+route.length_m.toFixed(1)+" m from F";
  }
  function focusCargo(id) {
    if(phase==="draft"){
      const item=stock().find(p=>p.id===id);
      if(!item||!fits(item)){notice="This carton cannot be assigned to the freight deck.";paint();return false;}
      if(![...selected.values()].includes(id)){
        const open=bays.find(b=>!selected.get(b.id));
        if(!open){notice="All positions are assigned. Choose a position to replace.";paint();return false;}
        selected.set(open.id,id);
      }
    }else if(!manifest.some(p=>p.unit_id===id)){notice="This carton is outside the active manifest.";paint();return false;}
    selectedId=id;notice="";paint();return true;
  }
  function paintTracker(deck){
    el("tracking").hidden=!deck.custody.length;
    const key=deck.custody.map(r=>[r.unit_id,r.owner,r.stage,r.eta_label,Math.ceil(r.eta_s??0),r.unit_id===selectedId].join("/")).join("|");
    if(key===trackerStamp)return;
    trackerStamp=key;
    const host=el("rows");
    for(const r of deck.custody){
      let btn=[...host.children].find(n=>n.dataset.track===r.unit_id);
      if(!btn){
        btn=document.createElement("button");btn.type="button";btn.dataset.track=r.unit_id;
        btn.addEventListener("click",()=>focusCargo(r.unit_id));host.append(btn);
        for(const tag of ["b","span","small"])btn.append(document.createElement(tag));
      }
      const [name,stage,eta]=btn.children;btn.setAttribute("aria-pressed",String(r.unit_id===selectedId));
      name.textContent=r.slot_id+" · "+r.unit_id;stage.textContent=r.owner+" · "+r.stage;
      eta.textContent=r.eta_s==null?r.eta_label:r.eta_label+" in "+Math.ceil(r.eta_s)+" s";
    }
    for(const btn of [...host.children])if(!deck.custody.some(r=>r.unit_id===btn.dataset.track))btn.remove();
    const row=deck.custody.find(r=>r.unit_id===selectedId),item=manifest.find(r=>r.unit_id===selectedId);
    el("focus").textContent=row?item.contents+" · "+kg(item.net_mass_kg)+" contents · "+kg(item.mass_kg)+" on freight pallet":"";
  }
  function paint(){
    const deck=mapState();
    if(occupied)onMap(deck);
    if(!root.getClientRects().length)return;
    refreshStock();
    for(const [bay,field] of controls){field.value=selected.get(bay)||"";field.disabled=phase!=="draft";
      for(const o of field.options)o.disabled=Boolean(o.value && [...selected].some(([k,v])=>k!==bay && o.value===v));}
    let plan=manifest;
    if(phase==="draft"){try{plan=inputs(stock());}catch{plan=[];}}
    const stampPlan=plan.map(p=>p.unit_id).join(",");
    if(planRows!==stampPlan || !el("hold").options.length){
      planRows=stampPlan;el("hold").replaceChildren(new Option("All restraints confirmed",""),
        ...plan.map(p=>new Option(p.unit_id+" · "+p.slot_id,p.unit_id)));
      if(!plan.some(p=>p.unit_id===chosenHold))chosenHold="";
    }
    el("hold").value=chosenHold;el("hold").disabled=phase!=="draft";
    const sum=plan.reduce((v,m)=>v+m.mass_kg,0);
    el("total").textContent=plan.length+" / 3 positions · "+kg(sum)+" including "+kg(carrier_kg)+" per freight pallet";
    const s=westState(),current=deck.custody[pickup];
    el("phase").textContent=phase==="loading"?handlingText[s.phase]:phaseText[phase];
    el("detail").textContent=phase==="outbound"||phase==="returning"?Math.ceil(trip.duration-tripTime)+" s to berth · "+Math.abs(speed).toFixed(2)+" m/s":
      phase==="ready"?"All selected restraints engaged.":phase==="arrived"?"Stopped. Release the load to East receiving.":
      phase==="draft"?"Choose a carton for each required deck position.":
      phase==="empty_feeder"?"Empty return · "+Math.ceil(emptyTrip.duration-t)+" s to Shipping F":
      current?current.unit_id+" · "+current.stage+(current.eta_s==null?"":" · "+current.eta_label+" in "+Math.ceil(current.eta_s)+" s"):"";
    el("go").textContent=actionText[phase];el("go").disabled=!["draft","ready","arrived","empty","held"].includes(phase)||(phase==="draft"&&!plan.length);
    el("fill").hidden=phase!=="draft";el("fill").disabled=phase!=="draft"||stock().filter(fits).length<3;
    el("rate").value=document.getElementById("fleetRate").value;
    el("clock").textContent=document.getElementById("fleetPause").textContent;
    el("notice").textContent=notice;
    el("interlock").hidden=phase!=="restraint_hold";
    if(phase==="restraint_hold"){
      el("hold-detail").textContent=current.unit_id+" stays on the freight pallet in Shipping F. Confirm that its restraint has closed to grant PT1 pickup.";
      const b=lineState?.();el("start-line").disabled=!startLine || !!(b?.held||b?.active||b?.receiver||b?.queued?.length);
      el("line-status").textContent=b?"Production B · "+b.phase+(b.receiver?" · "+b.receiver:b.active?" · "+b.active+" · "+Math.ceil(b.remaining_s)+" s":""):"Production B · Ready";
    }
    const inWest=["loading","ready"].includes(phase);
    el("view").hidden=!inWest;el("route").hidden=inWest;
    if(inWest)view.update(s);else drawRoute(deck.feeder);
    paintTracker(deck);
    const stamp=history.length+"/"+phase;if(stamp!==lastStamp){
      lastStamp=stamp;el("history").replaceChildren(...history.map(row=>{const li=document.createElement("li");
        li.textContent=row.time_s.toFixed(1)+" s · "+row.order+" · "+(row.unit_id?row.unit_id+" · ":"")+row.event;return li;}));
    }
  }
  function reset(){if(ticket)rack.releaseFreight(ticket);machine.reset();phase="draft";at="west";x=west.x_m;speed=0;trip=null;
    road.clear();
    occupied=false;ticket="";serial=0;manifest=[];history=[];delivered=[];secured=[];selected.clear();
    selectedId="";chosenHold="";holdId="";stationClock=0;t=0;pickup=0;returnedBases=0;truckAt="shipping";benchClaim=false;rackBlocked="";rackIndex=0;
    inventoryStamp="";notice="";seed();paint();}
  el("confirm-restraint").onclick=confirmRestraint;
  el("start-line").onclick=()=>{if(phase==="restraint_hold" && startLine?.()){record("independent Production B case admitted");paint();}};
  el("hold").onchange=()=>{if(phase==="draft")chosenHold=el("hold").value;};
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
  const evidence=equipment.transferEvidence,heldRun=evidence?.cases?.restraint_hold;
  el("native").textContent=heldRun
    ?"Recorded QNX "+evidence.guest_identity.release+" trial · "+evidence.carton_id+" · "+kg(evidence.gross_kg)+
      ". QNX issued "+heldRun.held_replies+" zero-speed replies for PT1 before restraint confirmation at "+
      heldRun.events.load_accepted.time_s+" s. Production B received its case at "+heldRun.events.companion_received.time_s+" s."
    :"The surveyed floor link and packing operations shown here use the browser handling model.";
  seed();paint();return {advance,reset,paint,focusCargo,snapshot,ownsDeck:()=>occupied};
};
