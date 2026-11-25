/* Routes are the actual QNX journal. All timings and occupancy below belong to the browser. */
function squareFleetSchedule(site,cases,inventory,runId,catalog=null){
  const stations=new Map(site.stations.map(s=>[s.id,s])),nodes=new Map(site.nodes.map(n=>[n.id,n.xy_m]));
  const specs=[
    {id:"carrier",kind:"carrier",code:"CV1",name:"Endurance 01",origin:"dispatch",asset:"carrier_f",speed:1.15,color:"#f3ab5c"},
    {id:"forklift",kind:"forklift",code:"FL1",name:"Forklift 01",origin:"packing",asset:"forklift_d",speed:.93,color:"#6dd1bf"},
    {id:"scout",kind:"scout",code:"SC1",name:"Service Scout",origin:"service",asset:"scout_c",speed:1.05,color:"#97b7fa"},
    {id:"forklift-2",kind:"forklift",code:"FL2",name:"Forklift 02",origin:"storage",asset:"forklift_d",speed:.93,color:"#d8a5ef"},
    {id:"carrier-2",kind:"carrier",code:"CV2",name:"Endurance 02",origin:"conveyor",asset:"carrier_f",speed:1.15,color:"#efcf77"}
  ];
  const actors=new Map(),receivers=new Map();let clock=0,serial=0,history=[];
  // Durations are scenario settings in simulation seconds. The forklift
  // travel height is bounded by the 0.428 m mixed-floor pallet recording.
  const cargoWork={
    forklift:{kind:"loaded-pallet",mass:33,travelHeight:.428,pick:4,place:3.6},
    carrier:{kind:"parts-case",mass:30,travelHeight:.680,pick:3.2,place:4.4}
  };
  function reset(){
    clock=0;serial=0;history=[];actors.clear();receivers.clear();
    for(const s of specs){
      const part=inventory.find(x=>x.id===s.asset),box=part.envelope_m;
      actors.set(s.id,{...s,station:s.origin,xy:nodes.get(stations.get(s.origin).node).slice(),angle:0,
        radius:Math.hypot(box[0],box[1])*.5+.06,state:"Ready",job:null,plan:null,waitFor:null,load:null,handling:null});
    }
  }
  function record(id,destination,opened){
    const a=actors.get(id);
    return cases.find(c=>c.vehicle===a.kind&&c.origin_station===a.station&&c.destination===destination&&
      c.door_open===opened&&!c.closed_edges.length&&c.input_age_ms===0);
  }
  function position(s,t){
    const fraction=Math.max(0,Math.min(1,(t-s.t0)/(s.t1-s.t0)));
    return [s.a[0]+fraction*(s.b[0]-s.a[0]),s.a[1]+fraction*(s.b[1]-s.a[1])];
  }
  function itinerary(a,start){
    let t=start;const seg=[];
    for(let i=1;i<a.job.route.xy_m.length;i++){
      const p=a.job.route.xy_m[i-1],q=a.job.route.xy_m[i],length=Math.hypot(q[0]-p[0],q[1]-p[1]);
      seg.push({a:p,b:q,t0:t,t1:t+length/a.speed,edge:a.job.route.edge_ids[i-1],from:a.job.route.waypoints[i-1],to:a.job.route.waypoints[i]});
      t+=length/a.speed;
    }
    return seg;
  }
  function timeline(a,plan,end){
    if(!plan?.length)return [{a:a.xy,b:a.xy,t0:clock,t1:end}];
    const first=plan[0],last=plan.at(-1),out=plan.filter(s=>s.t1>clock);
    if(first.t0>clock)out.unshift({a:first.a,b:first.a,t0:clock,t1:first.t0});
    if(end>last.t1)out.push({a:last.b,b:last.b,t0:Math.max(last.t1,clock),t1:end});
    return out;
  }
  // The minimum relative distance of two linear centre trajectories is analytic
  // over their common interval. Discs circumscribe the complete surveyed footprints
  // at all yaw angles, including a turn in place at an aisle corner.
  function intersects(a,b,gap){
    const start=Math.max(clock,a.t0,b.t0),end=Math.min(a.t1,b.t1);
    if(start>end)return false;
    const p=position(a,start),q=position(b,start),p1=position(a,end),q1=position(b,end);
    const dx=p[0]-q[0],dy=p[1]-q[1],vx=p1[0]-q1[0]-dx,vy=p1[1]-q1[1]-dy;
    const len=vx*vx+vy*vy,frac=len?Math.max(0,Math.min(1,-(dx*vx+dy*vy)/len)):0;
    return Math.hypot(dx+frac*vx,dy+frac*vy)<gap;
  }
  function reserve(a){
    const others=[...actors.values()].filter(b=>b!==a);
    const destination=a.job.route.xy_m.at(-1);
    for(const b of others){
      const stop=b.plan?.at(-1).b||b.xy;
      if(Math.hypot(destination[0]-stop[0],destination[1]-stop[1])<a.radius+b.radius){
        a.waitFor=b.id;a.state="Waiting";return;
      }
    }
    const latest=Math.max(clock,...others.map(b=>b.plan?.at(-1).t1||clock));
    for(let start=clock;start<=latest+1;start+=.5){
      const plan=itinerary(a,start),end=Math.max(latest,plan.at(-1).t1)+1,own=timeline(a,plan,end);
      const blocker=others.find(b=>{
        const other=timeline(b,b.plan,end);
        return own.some(x=>other.some(y=>intersects(x,y,a.radius+b.radius)));
      });
      if(!blocker){a.plan=plan;a.state=start>clock?"Waiting":"Moving";if(start===clock)a.waitFor=null;return;}
      a.waitFor=blocker.id;
    }
    a.state="Waiting";
  }
  function cargoIssue(a,ticket){
    if(a.handling)return "Finish the current handling operation first.";
    if(!ticket)return null;
    if(a.load&&(ticket.cargo_id!==a.load.cargo_id||(ticket.reference||"")!==a.load.reference))
      return "The current load is aboard. Keep its load and reference, or place it before assigning another.";
    if(ticket.reference&&[...actors.values()].some(b=>b!==a&&
      (b.load?.reference===ticket.reference||b.handling?.cargo.reference===ticket.reference)))return "That load is assigned to another vehicle.";
    const spec=cargoWork[a.kind];
    if(ticket.cargo_id==="travel"||ticket.cargo_id==="service-part"&&a.kind==="scout")return null;
    if(!spec||ticket.cargo_id!==spec.kind||ticket.mass_kg!==spec.mass)return "Unsupported handling load for this vehicle.";
    if(ticket.target_kind==="shelf"||ticket.target_kind==="conveyor"){
      const shelf=ticket.target_kind==="shelf",surface=catalog?.surfaces[shelf?ticket.shelf_level:"conveyor"];
      if(a.kind!=="carrier"||ticket.station_id!==(shelf?"storage":"conveyor")||!surface||
         !Number.isFinite(ticket.height_m)||Math.abs(ticket.height_m-surface.height_m)>.00001)
        return "Choose a registered receiving surface for the 30 kg parts case.";
    }
    return null;
  }
  function ensurePickup(a,ticket){
    const spec=cargoWork[a.kind];
    if(!spec||ticket?.cargo_id!==spec.kind||a.load)return false;
    const stock=[...receivers].find(([,c])=>c.station===a.station&&c.cargo_id===ticket.cargo_id&&
      (!ticket.reference||ticket.reference===c.reference));
    const cargo={cargo_id:ticket.cargo_id,cargo_label:ticket.cargo_label,mass_kg:spec.mass,reference:ticket.reference||stock?.[1].reference||""};
    if(stock)receivers.delete(stock[0]);
    a.state= a.kind==="forklift"?"Lifting":"Loading";
    a.handling={phase:"pickup",station:a.station,cargo,t0:clock,t1:clock+spec.pick,
      h0:stock?stock[1].height_m:(a.kind==="forklift"?0:spec.travelHeight),h1:spec.travelHeight};
    return true;
  }
  function placeOption(a){
    if(a.state!=="Arrived"||!a.load)return null;
    const m=a.job.manifest;
    if(a.kind==="carrier"&&m.target_kind!=="shelf"&&m.target_kind!=="conveyor")return null;
    const key=a.station+"/"+(m.shelf_level||m.target_kind);
    return {key,occupied:receivers.has(key),height_m:a.kind==="forklift"?0:m.height_m,
      label:a.kind==="forklift"?"Place pallet":m.target_kind==="conveyor"?"Hand off to belt":"Place on shelf"};
  }
  function place(id){
    const a=actors.get(id),target=a&&placeOption(a);
    if(!target||target.occupied)return false;
    const spec=cargoWork[a.kind];a.state=a.kind==="forklift"?"Placing":"Handing off";
    a.handling={phase:"place",station:a.station,cargo:a.load,t0:clock,t1:clock+spec.place,
      h0:spec.travelHeight,h1:target.height_m,receiver:target.key};
    history.find(h=>h.order===a.job.ordinal).placement_started_at=clock;
    return true;
  }
  function handlingState(a){
    const h=a.handling;if(!h)return null;
    const p=Math.max(0,Math.min(1,(clock-h.t0)/(h.t1-h.t0))),ease=p*p*(3-2*p);
    const transfer=a.kind==="carrier";
    const vertical=transfer?(h.phase==="place"?Math.max(0,2*ease-1):Math.min(1,2*ease)):ease;
    const side=transfer?.70*(h.phase==="place"?Math.min(1,2*ease):Math.min(1,2*(1-ease))):0;
    return {phase:h.phase,station:h.station,start_s:h.t0,end_s:h.t1,progress:p,remaining_s:Math.max(0,h.t1-clock),side_offset_m:side,
      height_m:h.h0+(h.h1-h.h0)*vertical,target_height_m:h.h1,mass_kg:h.cargo.mass_kg,cargo_id:h.cargo.cargo_id,source:"browser handling simulation"};
  }
  function dispatch(id,destination,opened=true,live=null,ticket=null){
    const a=actors.get(id);
    if(!a||!stations.has(destination)||a.plan||a.job&&a.state==="Waiting"||a.station===destination||cargoIssue(a,ticket)||
       ticket?.station_id&&ticket.station_id!==destination)return false;
    const archived=record(id,destination,opened);if(!live&&!archived)return false;
    const c=live||{...archived,run_id:runId,mode:"RECORDED_QNX"};
    if(live){
      if(c.mode!=="LIVE_QNX"||!Number.isInteger(c.seq)||!c.run_id||c.vehicle!==a.kind||c.origin_station!==a.station||
        c.destination!==destination||!["ADMIT","HOLD"].includes(c.decision))throw Error("Unmatched live route");
      if(c.decision==="ADMIT"&&(c.waypoints[0]!==stations.get(a.station).node||c.waypoints.at(-1)!==stations.get(destination).node||
        !c.waypoints.every((n,i)=>nodes.has(n)&&c.xy_m[i]?.every((v,j)=>v===nodes.get(n)[j]))||
        c.edge_ids.length!==c.waypoints.length-1||!c.edge_ids.every((edge,i)=>site.edges.some(e=>e.id===edge&&
          [e.a,e.b].includes(c.waypoints[i])&&[e.a,e.b].includes(c.waypoints[i+1])&&c.waypoints[i]!==c.waypoints[i+1]))))throw Error("Unregistered live waypoints");
    }
    a.job={ordinal:++serial,route:c,manifest:ticket};a.waitFor=null;
    history.push({order:serial,vehicle:id,from:a.station,to:destination,seq:c.seq,decision:c.decision,mode:live?"LIVE_QNX":"RECORDED_QNX",run_id:c.run_id||null,manifest:ticket,requested_at:clock});
    if(c.decision==="HOLD"){a.state="QNX hold";return true;}
    if(c.decision!=="ADMIT"||c.xy_m.length<2||c.xy_m.length!==c.waypoints.length)throw Error("Invalid recorded route");
    if(!ensurePickup(a,ticket)){a.state="Waiting";reserve(a);}return true;
  }
  function update(dt){
    if(!Number.isFinite(dt)||dt<0)throw Error("Invalid fleet clock");
    clock+=dt;
    for(const a of actors.values()){
      const h=a.handling;
      if(h&&clock>=h.t1){
        const row=history.find(v=>v.order===a.job.ordinal);a.handling=null;
        if(h.phase==="pickup"){
          a.load=h.cargo;row.loaded_at=h.t1;a.state="Waiting";
        }else{
          receivers.set(h.receiver,{...h.cargo,station:a.station,height_m:h.h1,order:a.job.ordinal,vehicle:a.id,xy:a.xy.slice(),heading_rad:a.angle});
          a.load=null;a.state="Placed";row.placed_at=h.t1;row.placed_height_m=h.h1;
        }
      }
      const plan=a.plan;if(!plan)continue;
      if(clock<plan[0].t0)continue;
      a.waitFor=null;
      const s=plan.find(segment=>clock<segment.t1);
      if(s){a.state="Moving";a.xy=position(s,clock);a.angle=Math.atan2(s.b[1]-s.a[1],s.b[0]-s.a[0]);}
      else{
        a.xy=plan.at(-1).b.slice();a.station=a.job.route.destination;a.plan=null;a.state="Arrived";
        history.find(h=>h.order===a.job.ordinal).arrived_at=plan.at(-1).t1;
      }
    }
    for(const a of [...actors.values()].filter(b=>b.state==="Waiting"&&!b.plan).sort((a,b)=>a.job.ordinal-b.job.ordinal))reserve(a);
  }
  function cancel(id){
    const a=actors.get(id);
    if(!a||a.state!=="Waiting"||a.plan)return false;
    history.find(h=>h.order===a.job.ordinal).cancelled_at=clock;
    a.job=null;a.waitFor=null;a.state="Ready";return true;
  }
  function eta(a){
    if(!a.plan)return null;
    return Math.max(0,a.plan.at(-1).t1-clock);
  }
  function arrivals(){
    return history.filter(h=>h.arrived_at!==undefined)
      .sort((a,b)=>a.arrived_at-b.arrived_at||a.order-b.order)
      .map(({order,vehicle,from,to,seq,run_id,arrived_at})=>({order,vehicle,from,to,seq,run_id,arrived_at}));
  }
  function snapshot(){
    return {time_s:clock,vehicles:[...actors.values()].map(a=>({id:a.id,kind:a.kind,station:a.station,xy:a.xy.slice(),heading_rad:a.angle,
      state:a.state,target:a.job?.route.destination||null,seq:a.job?.route.seq||null,decision:a.job?.route.decision||null,
      reason:a.job?.route.reason||null,manifest:a.job?.manifest||null,authority:a.job?(a.job.route.mode||"RECORDED_QNX"):null,run_id:a.job?.route.run_id||null,wait_for:a.waitFor,radius_m:a.radius,
      start_s:a.plan?.[0].t0??null,end_s:a.plan?.at(-1).t1??null,order_id:a.job?.ordinal??null,
      handling:handlingState(a),cargo_aboard:a.load?{...a.load}:null,place_option:placeOption(a),
      eta_remaining_s:eta(a),wait_until_s:a.state==="Waiting"&&a.plan?a.plan[0].t0:null,waypoints:a.job?.route.waypoints||[]})),
      history:history.map(h=>({...h})),arrivals:arrivals(),station_inventory:[...receivers.values()].map(c=>({...c}))};
  }
  reset();return {actors,dispatch,place,placeOption,handlingState,cargoIssue,update,record,reset,cancel,snapshot,eta,arrivals,
    get stock(){return [...receivers.values()];},get time(){return clock;}};
}

function installSquareFleet({T,world,reg,site,shipping,cases,runId,render,project,fit,photo,camera,focusRack,floorLiftReferenceM}){
  const $=id=>document.getElementById(id),btn=$("fleetMode"),panel=$("fleetPanel"),map=$("map");
  const inventory=shipping.squareFleet.inventory.equipment,model=squareFleetSchedule(site,cases,inventory,runId,shipping.fleetCargo);
  const stations=new Map(site.stations.map(s=>[s.id,s])),nodes=new Map(site.nodes.map(n=>[n.id,n.xy_m]));
  const stage=new T.Group(),rigs=new Map(),buttons=new Map(),pins=new Map(),trails=new Map(),hiddenOriginals=new Map();
  stage.name="Dispatch session · browser trajectories";stage.visible=false;
  let active=false,selected="carrier",destination="shipping",paused=false,rate=1,last=0,raf=0,rendered="",generation=0;
  const requesting=new Set();
  let rackStock=null;
  const sectionField=$("fleetSection"),sectionStudy=$("fleetSectionStudy"),sectionButtons=$("departmentSelector");
  let initialSectionApplied=false;
  const departments=new Map(site.departments.map(d=>[d.id,d]));
  function viewedSection(){
    const button=sectionButtons.querySelector("[data-department][aria-pressed=true]");
    return button?departments.get(button.dataset.department):null;
  }
  if(sectionField){
    for(const d of site.departments)sectionField.add(new Option(d.id+" · "+d.name,d.id));
    const studyLinks={
      A:["Shelf transfer ↗",departments.get("A").href,"Open the recorded shelf transfer"],
      E:["Vehicle lift ↗","Mixed-Floor-3D.html#lift","Open the recorded vehicle lift"],
      F:["4K rack camera ↗","Shipping-Rack-Camera.html","Select a carton in the recorded 4K rack camera"]
    };
    function syncSection(){
      const d=viewedSection(),study=studyLinks[d?.id];
      sectionField.value=d?.id||"";
      sectionStudy.hidden=!study;
      if(study){
        sectionStudy.href=study[1];sectionStudy.textContent=study[0];
        sectionStudy.setAttribute("aria-label",study[2]);
      }else{sectionStudy.removeAttribute("href");sectionStudy.textContent="";}
      rackStock?.sync();
    }
    sectionField.onchange=()=>{
      // These existing controls call the map's own world-coordinate camera fit
      // in both projections. Station pins remain dedicated to order selection.
      const target=Array.from(sectionButtons.children).find(b=>b.dataset.department===sectionField.value);
      (target||$("whole")).click();syncSection();
    };
    new MutationObserver(syncSection).observe(sectionButtons,{subtree:true,attributes:true,attributeFilter:["aria-pressed"]});
    syncSection();
  }
  const info=()=>({...model.snapshot(),active,paused,rate,selected,destination,physical_motion_source:"browser kinematics",
    section:viewedSection()?.id??null,section_anchor_xy_m:viewedSection()?.anchor_xy_m.slice()??null,
    stock:rackStock?.inspection()??null,
    route_source:runId,mode:$("diagram").hidden?"orbit":"plan",rendered_bodies:Object.fromEntries([...rigs].map(([id,body])=>{
      const r=loadRigs.get(id);
      return [id,{visible:stage.visible&&body.visible,xy:body.position.toArray().slice(0,2),mesh_parts:body.userData.meshCount,
        load_visible:r?.cargo.visible??null,load_link_xyz_m:r?.cargo.position.toArray()??null,fork_link_z_m:r?.fork?.position.z??null}];
    })),placed_mesh_orders:[...placedRigs.keys()]});
  function side(text){const el=document.createElement("option");el.textContent=text;return el;}
  panel.innerHTML=`
    <div class="fleetHeading"><h2>Fleet dispatch</h2></div>
    <div class="fleetPresets"><button type="button" id="fleetShift">Dispatch five jobs</button><button type="button" id="fleetTwinLift">Lift two pallets</button></div>
    <section id="fleetArrivals" aria-label="Station arrivals" hidden><h3>Station arrivals</h3><ul></ul></section>
    <span id="fleetAnnouncement" class="fleetSr" role="status"></span>
    <div class="fleetOverview"><strong>Vehicles</strong><span>ETA in simulation seconds</span></div>
    <div id="fleetRoster" role="group" aria-label="Select vehicle"></div>
    <div class="fleetOrders"><label>Vehicle<select id="fleetVehicle"></select></label><label>Destination<select id="fleetDestination"></select></label>
      <label>Surveyed shipping gate<select id="fleetDoor"><option value="open">Open</option><option value="closed">Closed</option></select></label>
      <button id="fleetAssign">Dispatch vehicle</button><button id="fleetCancel" hidden>Cancel waiting order</button></div>
    <output id="fleetStatus" aria-live="polite"></output>
    <div class="fleetTransport"><button id="fleetPause">Pause</button><label>Clock <select id="fleetRate"><option value="1">1×</option><option value="4">4×</option><option value="12">12×</option></select></label><button id="fleetReset">Reset</button></div>
    <p class="fleetNote">QNX approves routes. Travel, pickup and placement use the browser simulation clock. The handling links open separately recorded physical trials.</p>
    <div id="fleetNativeLifts"></div>
    <details><summary>Order history</summary><ol id="fleetHistory"></ol></details>`;
  const launch=$("fleetLaunch");
  if(launch){launch.append(panel.querySelector(".fleetPresets"));panel.querySelector(".fleetHeading h2").textContent="Vehicles & orders";}
  const style=document.createElement("style");style.textContent=`
    #fleetPanel{color:#e4e9df;background:#192520;border-top:3px solid #efb069;padding:14px 16px;min-width:0}
    #fleetPanel h2{font-size:25px;color:#f3f0e7}#fleetPanel .eyebrow{color:#a9b5af}#fleetPanel[hidden],#fleetLayer[hidden]{display:none}
    .fleetHeading,.fleetOverview{display:flex;align-items:center;justify-content:space-between;gap:8px}
    .fleetHeading h2{margin:0}.fleetPresets{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:8px}
    .fleetPresets button{min-height:44px;font-weight:650;border-radius:4px;padding:5px}.fleetPresets #fleetShift{background:#edb76f;color:#17251c;border:0}
    .fleetPresets button:disabled{background:#3f5147;color:#c8d1c8}.fleetOverview{margin:14px 0 5px;color:#cbd6cc;font:12px system-ui}
    .fleetOverview span{font-size:10px;color:#b2c2b4}.fleetSr{position:absolute;clip-path:inset(50%);height:1px;width:1px;overflow:hidden;white-space:nowrap}
    #fleetArrivals{padding:8px 0 0;border:0}#fleetArrivals[hidden]{display:none}#fleetArrivals h3{margin:0 0 4px;color:#ccdfce;font:650 12px system-ui}
    #fleetArrivals ul{list-style:none;margin:0;padding:0;max-height:145px;overflow:auto}
    #fleetArrivals li{display:flex;align-items:center;justify-content:space-between;gap:6px;padding:4px 5px;border-top:1px solid #425c4b;color:#e4efe4}
    #fleetArrivals strong,#fleetArrivals small{display:block;font:650 12px/1.4 system-ui}#fleetArrivals small{color:#bdc8bf;font-size:10px;font-weight:450}
    #fleetArrivals button{white-space:nowrap;min-height:34px;padding:4px 7px;font-weight:650}#fleetArrivals button:focus-visible{outline:2px solid #ffca84}
    #fleetRoster{display:grid;gap:5px;margin:9px 0 14px}#fleetRoster button{display:grid;grid-template-columns:29px 1fr auto;gap:7px;align-items:center;text-align:left;background:#22302a;color:#e1e7de;border:1px solid #506154;padding:8px}
    #fleetRoster button[aria-pressed=true]{border-color:#ffca84;background:#344438}#fleetRoster b,.fleetCarPin b{color:var(--fleetColor)}
    #fleetRoster small{font:10px ui-monospace,monospace;color:#e9cda1}#fleetPanel label{display:grid;gap:4px;font:11px system-ui;color:#c9d3c7}
    #fleetRoster [data-fleet-eta]{grid-column:2/-1;color:#c6d5cb;font:11px/1.2 system-ui;text-align:left}
    #fleetRoster [data-fleet-eta]:empty{display:none}
    #fleetRoster progress{grid-column:1/-1;display:block;border:0;width:100%;height:5px;accent-color:#eeb875;background:#425448}
    #fleetRoster progress[hidden]{display:none}#fleetRoster progress::-webkit-progress-bar{background:#425448}#fleetRoster progress::-webkit-progress-value{background:#eeb875}
    #fleetArrivals li{flex-wrap:wrap}#fleetArrivals li>div{flex:1 1 110px}#fleetArrivals [data-place-order]{color:#17251c;background:#e8b775}
    #fleetPanel select{width:100%;padding:5px;background:#1e2d25;color:#f1f0e7;border:1px solid #627366;border-radius:2px}
    .fleetOrders{display:grid;grid-template-columns:1fr 1fr;gap:8px}.fleetOrders #fleetAssign{align-self:end;color:#171d17;background:#f4ba75;font-weight:650}
    #fleetPanel .fleetOrders #fleetAssign:disabled,#fleetPanel .fleetOrders #fleetAssign:disabled:hover{
      background:#2d3732;color:#aeb9b2;border:1px dashed #637068;box-shadow:none;cursor:not-allowed}
    #fleetStatus{display:block;min-height:32px;padding:10px 0;font:12px/1.45 system-ui;color:#ecd2a9}
    .fleetTransport{display:flex;gap:4px;align-items:center;flex-wrap:wrap}.fleetTransport label{display:flex!important;align-items:center}
    .fleetNote,#fleetHistory{font:11px/1.5 system-ui;color:#bcc9bf}#fleetHistory{padding-left:20px}#fleetPanel details{background:transparent;border:0;padding:0}
    #fleetLayer{position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:3}
    #fleetLayer button{position:absolute;pointer-events:auto;font:700 10px/1 ui-monospace,monospace;box-shadow:0 1px 3px #0009;white-space:nowrap}
    .fleetCarPin{transform:translate(-50%,calc(-100% - 7px));background:#1b2924;color:#fff;border-color:var(--fleetColor);padding:4px}
    .fleetStationPin{transform:translate(5px,3px);border:1px solid #73847b;background:#e0e5d6;color:#21332a;border-radius:50%;min-width:19px;height:19px;padding:0}
    .fleetStationPin[aria-pressed=true]{background:#ffbe6b;color:#151d17}
    body[data-fleet=true] .routeDesk,body[data-fleet=true] .cellDesk,body[data-fleet=true] #departmentSelector,body[data-fleet=true] #pins{display:none}
    @media(max-width:700px){body[data-fleet=true] #map{height:48dvh;min-height:250px}#fleetPanel .fleetOrders{grid-template-columns:1fr 1fr}
      #fleetLayer .fleetStationPin::after{content:"";position:absolute;inset:-7px}#fleetLayer .fleetCarPin{min-height:26px;min-width:34px;transform:translate(-65%,calc(-100% - 10px))}
      #fleetRoster{grid-template-columns:repeat(2,minmax(0,1fr))}#fleetRoster button{grid-template-columns:26px 1fr;gap:3px 6px;padding:5px}#fleetRoster small{grid-column:2}}
    @media(max-width:700px){#fleetRoster [data-fleet-eta]{grid-column:1/-1}#fleetArrivals button,.fleetHeading #fleetShift{min-height:44px}}
    #fleetLayer .fleetCarPin[aria-pressed=true]{background:#201c15;border:2px solid #ffd18c;color:#fff2db;z-index:1;box-shadow:0 0 0 1px #24231b,0 2px 5px #0009}
    #fleetLayer .fleetCarPin[aria-pressed=true] b{color:#ffe0a2}
    #fleetSelectionRing{position:absolute;width:30px;height:15px;box-sizing:border-box;border:2px solid #ffcb77;border-radius:50%;
      transform:translate(-50%,-50%);box-shadow:0 0 0 1px #29302a, inset 0 0 0 1px #363b31;pointer-events:none}
    #fleetMapFocus{display:none}
    body[data-fleet=true] #fleetMapFocus{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;
      gap:12px;box-sizing:border-box;background:#1c272b;color:#f1f3ef;border-left:3px solid #efb568;padding:8px 12px;min-width:0}
    .fleetFocusCode{display:grid;place-items:center;font:750 14px/1 ui-monospace,monospace;min-width:38px;height:32px;
      border:1px solid #9f865f;color:#ffd598;border-radius:3px}
    .fleetMapReadout{display:flex;align-items:baseline;flex-wrap:wrap;gap:3px 10px;min-width:0;font:500 12px/1.3 system-ui}
    #fleetMapUnit{font-size:14px;font-weight:700;color:#f2f3ec}
    #fleetMapRoute{color:#d0d8d8}#fleetMapStatus{color:#ffd399;font-variant-numeric:tabular-nums}
    body[data-fleet=true] #fleetMapFocus #fleetEditMapOrder{display:inline-flex;position:static;align-items:center;justify-content:center;
      min-height:44px;min-width:80px;box-sizing:border-box;margin:0;padding:6px 11px;border:1px solid #72817f;border-radius:4px;
      color:#f5f5ee;background:#303d40;font:650 12px/1.2 system-ui;cursor:pointer}
    body[data-fleet=true] #fleetMapFocus #fleetEditMapOrder:is([data-action=next],[data-action=place]){background:#f4bd75;border-color:#efb46b;color:#202527}
    body[data-fleet=true] #fleetMapFocus #fleetEditMapOrder:disabled{background:#2d3537;border:1px dashed #727c7c;color:#afb9b8;cursor:not-allowed}
    #fleetMapFocus button:focus-visible{outline:2px solid #ffe9b8;outline-offset:2px}
    @media(max-width:700px){body[data-fleet=true] #fleetMapFocus{gap:7px;padding:7px 8px}
      .fleetMapReadout{display:grid;gap:1px;font-size:11px}.fleetFocusCode{min-width:32px;font-size:12px}
      #fleetMapUnit{font-size:13px}#fleetSelectionRing{width:22px;height:12px}
      body[data-fleet=true] #fleetMapFocus #fleetEditMapOrder{min-width:70px;max-width:100px;padding:6px 8px}}
  `;document.head.append(style);
  const layer=document.createElement("div");layer.id="fleetLayer";layer.hidden=true;map.append(layer);
  const ring=document.createElement("span");ring.id="fleetSelectionRing";ring.setAttribute("aria-hidden","true");layer.append(ring);
  const loadRigs=new Map(),placedRigs=new Map();
  function detachCarrierCase(base){
    // The hall archive batches geometry by material. Split just the case
    // triangles at their registered bounding box, retaining UVs and normals.
    const skin=base.children.find(o=>o.material?.name==="GuardianFinish_EnduranceCase");
    if(!skin)return null;
    skin.geometry.computeBoundingBox();const bounds=skin.geometry.boundingBox.clone();
    bounds.min.x-=.015;bounds.max.x+=.015;bounds.min.y-=.015;bounds.max.y+=.015;bounds.min.z-=.0003;bounds.max.z+=.012;
    const holder=new T.Group(),point=new T.Vector3();holder.name="Dispatch parts case";
    for(const mesh of [...base.children]){
      if(!mesh.isMesh||mesh.isInstancedMesh||!mesh.material?.name.startsWith("GuardianFinish_"))continue;
      const g=mesh.geometry,p=g.attributes.position,indices=g.index?.array;
      const take=[],keep=[];
      for(let i=0;i<(indices?.length??p.count);i+=3){
        const j=indices?[indices[i],indices[i+1],indices[i+2]]:[i,i+1,i+2];
        const bin=j.every(k=>bounds.containsPoint(point.fromBufferAttribute(p,k)))?take:keep;bin.push(...j);
      }
      if(!take.length)continue;
      const subset=ids=>{const geometry=new T.BufferGeometry();for(const [k,value] of Object.entries(g.attributes))geometry.setAttribute(k,value);
        geometry.setIndex(ids);geometry.computeBoundingSphere();return geometry;};
      if(keep.length){const part=mesh.clone();part.geometry=subset(take);mesh.geometry=subset(keep);holder.add(part);}
      else holder.add(mesh);
    }
    base.add(holder);return holder;
  }
  function makeRig(a){
    const root=new T.Group();root.name="Mobile "+a.name;const origin=reg.equipment[a.asset];
    if(a.kind==="carrier"){
      const base=reg.binds.rover[shipping.runs[0].poses.link_order.rover.indexOf("base")],inv=base.matrixWorld.clone().invert();
      for(const src of reg.binds.rover){const c=src.clone(true);inv.clone().multiply(src.matrixWorld).decompose(c.position,c.quaternion,c.scale);root.add(c);}
    }else{const c=origin.clone(true);c.position.set(0,0,0);c.rotation.set(0,0,0);root.add(c);}
    const cargo=a.kind==="forklift"?root.getObjectByName("pallet/load"):a.kind==="carrier"?detachCarrierCase(root.getObjectByName("rover/base")):null;
    if(cargo){
      const fork=a.kind==="forklift"?root.getObjectByName("rover/fork"):null;
      loadRigs.set(a.id,{cargo,fork,rest:cargo.position.clone(),forkRest:fork?.position.z??null});
    }
    root.userData.fleetVehicle=a.id;root.userData.meshCount=0;root.traverse(o=>{if(o.isMesh)root.userData.meshCount++;});
    stage.add(root);rigs.set(a.id,root);
    const path=new T.Line(new T.BufferGeometry(),new T.LineBasicMaterial({color:a.color,transparent:true,opacity:.8,depthTest:false}));
    path.renderOrder=5;stage.add(path);trails.set(a.id,path);
  }
  for(const a of model.actors.values()){
    const b=document.createElement("button");b.type="button";b.dataset.fleetVehicle=a.id;b.style.setProperty("--fleetColor",a.color);
    b.innerHTML="<b></b><span></span><small></small><span data-fleet-eta></span><progress data-fleet-handling max='1' aria-label='Simulated load handling' hidden></progress>";b.firstChild.textContent=a.code;b.children[1].textContent=a.name;
    b.onclick=()=>choose(a.id);$("fleetRoster").append(b);buttons.set(a.id,b);
    const o=side(a.name);o.value=a.id;$("fleetVehicle").append(o);
    const pin=document.createElement("button");pin.type="button";pin.dataset.fleetActor=a.id;pin.className="fleetCarPin";pin.style.setProperty("--fleetColor",a.color);
    pin.innerHTML="<b></b>";pin.firstChild.textContent=a.code;pin.setAttribute("aria-label","Select "+a.name);pin.onclick=()=>choose(a.id);layer.append(pin);pins.set(a.id,pin);
  }
  for(const s of site.stations){
    const pin=document.createElement("button");pin.type="button";pin.className="fleetStationPin";pin.dataset.fleetStation=s.id;
    pin.textContent=s.department;pin.setAttribute("aria-label","Set destination "+s.name);pin.onclick=()=>{if(s.id!==model.actors.get(selected).station){destination=s.id;paint(true);}};
    layer.append(pin);pins.set(s.id,pin);
  }
  function choose(id){selected=id;const a=model.actors.get(id);if(a.station===destination)destination=site.stations.find(s=>s.id!==a.station).id;paint(true);}
  const orders=typeof installSquareFleetOrders==="function"?installSquareFleetOrders({panel,site,units:[...model.actors.values()],shipping,changed:()=>paint(true)}):null;
  const focus=document.createElement("section");focus.id="fleetMapFocus";focus.setAttribute("aria-label","Selected vehicle");
  focus.innerHTML='<b class="fleetFocusCode"></b><div class="fleetMapReadout"><strong id="fleetMapUnit"></strong><span id="fleetMapRoute"></span><span id="fleetMapStatus"></span></div>';
  map.after(focus);
  if(sectionField&&typeof installFleetRackStock==="function"){
    rackStock=installFleetRackStock({T,world,reg,shipping,camera,focusRack,project,render,floorLiftReferenceM,
      isActive:()=>active,section:()=>viewedSection()?.id,actor:()=>model.actors.get(selected),
      openShipping:()=>{sectionField.value="F";sectionField.onchange();},
      admitApproach:()=>model.record(selected,"shipping",$("fleetDoor").value==="open")?.decision==="ADMIT",
      prepareApproach:id=>{
        destination="shipping";paint(true);
        const cargo=$("fleetCargo");cargo.value="travel";cargo.onchange();
        const field=$("fleetLoadReference");field.value=id;field.oninput();
        $("fleetAssign").scrollIntoView({block:"center",behavior:"instant"});$("fleetAssign").focus({preventScroll:true});
      }});
  }
  const code=focus.firstChild,unitName=$("fleetMapUnit"),stationName=$("fleetMapRoute"),activity=$("fleetMapStatus");
  const mapAction=$("fleetEditMapOrder");
  if(mapAction){
    const edit=mapAction.onclick;focus.append(mapAction);
    mapAction.onclick=()=>{
      const a=model.actors.get(selected);
      if(mapAction.dataset.action==="place"){
        if(model.place(a.id)){paint(true);render();}
      }else if(mapAction.dataset.action==="next"){
        const event=model.arrivals().find(e=>e.order===a.job?.ordinal);
        if(event)nextOrder(event);
      }else edit();
    };
  }
  function changeText(node,text){if(node.textContent!==text)node.textContent=text;}
  function updateMapFocus(a){
    const h=model.handlingState(a),eta=model.eta(a),place=model.placeOption(a);
    const going=!!a.job&&["Lifting","Loading","Waiting","Moving","QNX hold"].includes(a.state);
    const station=stations.get(going?a.job.route.destination:a.station);
    let state=a.state,action="edit",label="Edit order",disabled=false;
    if(h){
      state=a.state+" "+h.mass_kg+" kg · "+Math.ceil(h.remaining_s)+" s remaining";action="review";label="View order";
    }else if(eta!==null){
      const wait=Math.ceil(a.plan[0].t0-model.time);
      state=(wait>0?"Starts in "+wait+" s · ":"")+"ETA "+Math.ceil(eta)+" s";action="review";label="View order";
    }else if(a.state==="Waiting"){
      state="Waiting for "+(model.actors.get(a.waitFor)?.name||"aisle clearance");action="review";label="View order";
    }else if(a.state==="Arrived"||a.state==="Placed"){
      state=a.state==="Placed"?"Placed · vehicle empty":"Arrived"+(a.load?" · "+a.load.mass_kg+" kg aboard":"");
      if(place&&!place.occupied){action="place";label=place.label;}
      else{if(place?.occupied)state+=" · Receiver occupied";action="next";label="Next order";}
    }else if(a.state==="QNX hold"){state="QNX hold · "+a.job.route.reason.replaceAll("_"," ").toLowerCase();}
    else if(a.state==="Live hold"){state="Live QNX unavailable";}
    else if(requesting.has(a.id)){state="Awaiting QNX";label="Request sent";disabled=true;}
    changeText(code,a.code);changeText(unitName,a.name);changeText(activity,state);
    changeText(stationName,(going?"To ":"At ")+station.department+" · "+station.name);
    if(focus.dataset.vehicle!==a.id)focus.dataset.vehicle=a.id;
    if(focus.dataset.state!==a.state)focus.dataset.state=a.state;
    if(mapAction){
      changeText(mapAction,label);if(mapAction.dataset.action!==action)mapAction.dataset.action=action;
      const title=label+" for "+a.name;if(mapAction.getAttribute("aria-label")!==title)mapAction.setAttribute("aria-label",title);
      if(mapAction.disabled!==disabled)mapAction.disabled=disabled;
    }
  }
  const announced=new Set();
  function nextOrder(event){
    const a=model.actors.get(event.vehicle);
    if(!["Arrived","Placed"].includes(a.state)||a.job?.ordinal!==event.order)return;
    selected=a.id;
    const previous=event.from,door=$("fleetDoor").value==="open";
    destination=model.record(a.id,previous,door)?.decision==="ADMIT"?previous:
      site.stations.find(s=>s.id!==a.station&&model.record(a.id,s.id,door)?.decision==="ADMIT")?.id||
      site.stations.find(s=>s.id!==a.station).id;
    paint(true);
    const field=$("fleetDestination");
    field.scrollIntoView({block:"center",behavior:"instant"});field.focus({preventScroll:true});
  }
  function renderArrivals(){
    const events=model.arrivals(),newEvents=events.filter(e=>!announced.has(e.order));
    if(newEvents.length){
      $("fleetAnnouncement").textContent=newEvents.map(e=>model.actors.get(e.vehicle).name+" arrived at "+stations.get(e.to).name+".").join(" ");
      newEvents.forEach(e=>announced.add(e.order));
    }
    // Keep one actionable arrival for every available vehicle. Older trips
    // remain in the order manifest with their original sequence and timestamp.
    const available=events.filter(e=>{const a=model.actors.get(e.vehicle);return ["Arrived","Placed","Placing","Handing off"].includes(a.state)&&a.job?.ordinal===e.order;}).reverse();
    const block=$("fleetArrivals"),list=block.querySelector("ul");
    const ids=available.map(e=>e.order+model.actors.get(e.vehicle).state).join(",");
    if(list.dataset.events===ids)return;
    list.dataset.events=ids;block.hidden=!available.length;
    const rows=available.map(e=>{
      const a=model.actors.get(e.vehicle),station=stations.get(e.to),row=document.createElement("li"),copy=document.createElement("div");
      row.dataset.arrivalOrder=e.order;
      const title=document.createElement("strong");title.textContent=a.code+" · "+station.name;
      const stamp=document.createElement("small");stamp.textContent=(a.state==="Placed"?"Placement complete · ":"Arrived "+e.arrived_at.toFixed(1)+" s · ")+"order #"+e.order;
      const action=document.createElement("button");action.type="button";action.dataset.nextOrder=e.order;action.textContent="Next order";
      action.setAttribute("aria-label","Choose next destination for "+a.name);action.onclick=()=>nextOrder(e);
      copy.append(title,stamp);row.append(copy);
      const opt=model.placeOption(a);
      if(opt){const place=document.createElement("button");place.type="button";place.dataset.placeOrder=e.order;
        place.textContent=opt.occupied?"Receiver occupied":opt.label;place.disabled=opt.occupied;
        place.onclick=()=>{if(model.place(a.id)){selected=a.id;paint(true);render();}};row.append(place);}
      if(!a.handling)row.append(action);return row;
    });
    list.replaceChildren(...rows);
  }
  function updateEstimates(){
    for(const a of model.actors.values()){
      const button=buttons.get(a.id),el=button.querySelector("[data-fleet-eta]"),remaining=model.eta(a);
      const h=model.handlingState(a),gauge=button.querySelector("progress");gauge.hidden=!h;
      let text="";
      if(h){
        gauge.value=h.progress;
        text=h.mass_kg+" kg · "+Math.round(h.progress*100)+"% · "+Math.ceil(h.remaining_s)+" s "+(h.phase==="pickup"?"to load":"to place");
      }else if(remaining!==null){
        const wait=a.plan[0].t0-model.time;
        text="ETA "+Math.ceil(remaining)+" s"+(wait>0?" · starts in "+Math.ceil(wait)+" s":"");
      }else if(a.state==="Waiting"){
        text="Waiting for "+(a.waitFor?model.actors.get(a.waitFor).name:"aisle clearance");
      }else if(a.state==="QNX hold"||a.state==="Live hold")text="Awaiting route clearance";
      else if(a.state==="Requesting")text="Awaiting QNX";
      else if(a.load)text=a.load.mass_kg+" kg aboard";
      else if(a.state==="Placed")text="Empty · load at station";
      if(el.textContent!==text){el.textContent=text;el.dataset.seconds=remaining===null?"":Math.ceil(remaining);}
    }
  }
  function paint(force=false){
    const a=model.actors.get(selected),opened=$("fleetDoor").value==="open";
    if(a.station===destination)destination=site.stations.find(s=>s.id!==a.station).id;
    const c=model.record(selected,destination,opened);
    updateEstimates();
    const sig=JSON.stringify([...model.actors.values()].map(v=>[v.state,v.station,v.waitFor,v.job?.ordinal,v.plan?.[0].t0]))+selected+destination+opened+paused;
    if(!force&&sig===rendered){updateMapFocus(a);return;}rendered=sig;
    for(const v of model.actors.values()){
      const b=buttons.get(v.id);b.setAttribute("aria-pressed",String(v.id===selected));
      pins.get(v.id).setAttribute("aria-pressed",String(v.id===selected));
      if(v.id===selected)pins.get(v.id).setAttribute("aria-describedby","fleetMapStatus");else pins.get(v.id).removeAttribute("aria-describedby");
      b.children[2].textContent=v.state+(v.job&&["Waiting","Moving"].includes(v.state)?" → "+stations.get(v.job.route.destination).department:"");
      const ticket=v.job?.manifest;
      const abbrev=ticket?stations.get(v.job.route.destination).department+(ticket.shelf_level==="raised"?"↑":ticket.shelf_level==="low"?"↓":""):"";
      pins.get(v.id).firstChild.textContent=v.code+(abbrev?" · "+abbrev:"");
      const desc=v.name+" · "+v.state+(ticket?" · "+ticket.cargo_label+" · "+ticket.target_label:"");
      b.setAttribute("aria-label",desc);const etaNode=b.querySelector("[data-fleet-eta]");etaNode.id="fleetEta-"+v.id;
      b.setAttribute("aria-describedby",etaNode.id);pins.get(v.id).setAttribute("aria-label","Select "+desc);pins.get(v.id).title=desc;
      const path=trails.get(v.id);
      if(path){const line=v.job?.route.xy_m||[];path.visible=line.length>1&&!!v.plan;
        if(path.userData.order!==v.job?.ordinal&&line.length){path.geometry.dispose();path.geometry=new T.BufferGeometry().setFromPoints(line.map(([x,y])=>new T.Vector3(x,y,.055)));path.userData.order=v.job?.ordinal;}}
    }
    $("fleetVehicle").value=selected;$("fleetDestination").replaceChildren(...site.stations.filter(s=>s.id!==a.station).map(s=>{const o=side(s.department+" · "+s.name);o.value=s.id;return o;}));
    if(a.station===destination)destination=$("fleetDestination").value;$("fleetDestination").value=destination;
    const blocked=!!a.plan||!!a.handling||a.state==="Waiting";
    orders?.sync(a,stations.get(destination),blocked||requesting.has(a.id));
    updateMapFocus(a);
    const proposed=orders?.manifest(a,stations.get(destination));
    if(proposed?.ok&&proposed.source_href){
      const note=$("fleetLoadEvidence"),link=note.querySelector("a");
      const recording=proposed.target_kind==="conveyor"?"conveyor handoff":proposed.cargo_id==="parts-case"?"shelf transfer":
        proposed.cargo_id==="loaded-pallet"?"forklift pickup":"Scout handling";
      if(proposed.target_kind==="approach")note.querySelector("span").textContent="Order target · "+stations.get(destination).name+".";
      link.textContent="Separate recording · "+recording+" ↗";
    }
    const cargoIssue=model.cargoIssue(a,proposed);
    $("fleetAssign").disabled=blocked||!c||requesting.has(a.id)||proposed?.ok===false||!!cargoIssue;$("fleetCancel").hidden=!(a.state==="Waiting"&&!a.plan);
    $("fleetAssign").textContent=requesting.has(a.id)?"Requesting route…":a.state==="Moving"?"Vehicle en route":
      a.handling?"Handling in progress":a.state==="Waiting"?"Order waiting":"Send order";
    $("fleetTwinLift").disabled=!["forklift","forklift-2"].every(id=>{const v=model.actors.get(id);return v.state==="Ready"&&v.station===v.origin;});
    const intent=a.job?.route;
    $("fleetStatus").textContent=(a.handling?"Browser "+(a.handling.phase==="pickup"?"pickup":"placement")+" at "+stations.get(a.station).name+". ":
      a.state==="Placed"?"Load at "+stations.get(a.station).name+". Vehicle empty. ":cargoIssue?cargoIssue+" ":
      a.state==="Live hold"?"Live QNX unavailable. Vehicle held. ":a.state==="Requesting"?"Awaiting live QNX. ":
      a.state==="QNX hold"?"QNX held this order · "+intent.reason.replaceAll("_"," ").toLowerCase()+". ":
      a.state==="Waiting"?"Waiting for "+(a.waitFor?model.actors.get(a.waitFor).name:"the reserved aisle")+". ":
      a.state==="Moving"?"En route to "+stations.get(intent.destination).name+". ":
      a.state==="Arrived"?"Arrived at "+stations.get(a.station).name+". ":"At "+stations.get(a.station).name+". ")+
      (a.state==="Live hold"||a.state==="Requesting"?"":blocked||a.state==="QNX hold"?(intent.mode==="LIVE_QNX"?"Live QNX #":"Recorded QNX #")+intent.seq+" · "+intent.decision:
       c?"Selected route · QNX #"+c.seq+" "+c.decision:"Choose another destination.");
    for(const s of site.stations)pins.get(s.id).setAttribute("aria-pressed",String(s.id===destination));
    $("fleetPause").textContent=paused?"Resume":"Pause";
    const h=model.snapshot().history;$("fleetHistory").replaceChildren(...h.slice(-12).reverse().map(v=>{const item=document.createElement("li");item.textContent=model.actors.get(v.vehicle).code+" · "+stations.get(v.from).department+" → "+stations.get(v.to).department+" · QNX #"+v.seq+" "+v.decision+(v.arrived_at!==undefined?" · arrived":v.cancelled_at!==undefined?" · cancelled":"");return item;}));
    rackStock?.sync(h);
    orders?.renderOrders(h,[...model.actors.values()]);
    for(const entry of h)if(entry.placed_at!==undefined){
      const row=$("fleetHistory").querySelector('[data-order="'+entry.order+'"]');
      if(row){row.dataset.state="Placed";row.querySelector("span").textContent="Placed at "+entry.placed_at.toFixed(1)+" s";}
    }
    renderArrivals();
  }
  function sync(){
    for(const a of model.actors.values()){
      const g=rigs.get(a.id);if(g){g.position.set(...a.xy,0);g.rotation.z=a.angle;}
      const rig=loadRigs.get(a.id);if(!rig)continue;
      const h=model.handlingState(a);
      rig.cargo.visible=!!a.load||!!h;
      const travel=a.kind==="forklift"?.428:.680,height=h?.height_m??(a.load?travel:0);
      rig.cargo.position.copy(rig.rest);
      if(rig.fork){
        rig.fork.position.z=rig.forkRest-travel+height;
        rig.cargo.position.z+=height-travel;
      }else if(h){
        // Workcell-side translation clears the locked deck before lowering
        // to a low receiving surface. These are browser handling coordinates.
        rig.cargo.position.y+=h.side_offset_m;
        rig.cargo.position.z+=h.height_m-travel;
      }
    }
    const stock=model.stock;
    for(const order of [...placedRigs.keys()])if(!stock.some(c=>c.order===order)){stage.remove(placedRigs.get(order));placedRigs.delete(order);}
    for(const item of stock){
      if(placedRigs.has(item.order))continue;
      const source=loadRigs.get(item.vehicle);if(!source)continue;
      const piece=source.cargo.clone(true),holder=new T.Group();piece.visible=true;piece.position.copy(source.rest);
      if(source.fork)piece.position.z-=.428;
      else{piece.position.y+=.70;piece.position.z+=item.height_m-.680;}
      holder.name="Simulated placement "+item.order;holder.position.set(...item.xy,0);holder.rotation.z=item.heading_rad;holder.add(piece);stage.add(holder);placedRigs.set(item.order,holder);
    }
  }
  function positionPins(){
    if(!active)return;
    rackStock?.positionTag();
    const floor=project(...model.actors.get(selected).xy,.025);
    ring.hidden=!floor||floor[0]<0||floor[1]<0||floor[0]>map.clientWidth||floor[1]>map.clientHeight;
    if(!ring.hidden){ring.style.left=floor[0]+"px";ring.style.top=floor[1]+"px";}
    for(const [id,pin] of pins){
      const a=model.actors.get(id),p=a?a.xy:nodes.get(stations.get(id).node),xy=project(...p,a ? .7 : 0);
      pin.hidden=!xy||xy[0]<3||xy[1]<3||xy[0]>map.clientWidth-4||xy[1]>map.clientHeight-4;
      if(xy){pin.style.left=xy[0]+"px";pin.style.top=xy[1]+"px";}
    }
  }
  function drawPlan(ctx,projection,scale){
    if(!active)return;
    rackStock?.drawPlan(ctx,projection,scale);
    for(const a of model.actors.values()){
      if(a.plan){ctx.beginPath();a.job.route.xy_m.forEach((v,i)=>ctx[i?"lineTo":"moveTo"](...projection(...v)));
        ctx.strokeStyle=a.color;ctx.lineWidth=2;ctx.setLineDash([4,3]);ctx.stroke();ctx.setLineDash([]);}
      const [x,y]=projection(...a.xy),r=Math.max(4,a.radius*scale*.75);ctx.save();ctx.translate(x,y);ctx.rotate(-a.angle);
      ctx.fillStyle=a.color;ctx.strokeStyle="#11221b";ctx.lineWidth=1.3;ctx.beginPath();ctx.moveTo(r+2,0);ctx.lineTo(-r,-r*.61);ctx.lineTo(-r,r*.61);ctx.closePath();ctx.fill();ctx.stroke();ctx.restore();
    }
  }
  function animate(now){
    if(!active)return;
    const dt=last?Math.min((now-last)/1000,.10)*rate:0;last=now;
    if(!paused&&!document.hidden&&!$("pilot")?.open)model.update(dt);
    sync();paint();render();raf=requestAnimationFrame(animate);
  }
  function open(){
    if(active||photo)return;
    if(reg&&!rigs.size){reg.root.updateWorldMatrix(true,true);for(const a of model.actors.values())makeRig(a);world.add(stage);}
    if(reg)for(const o of [...reg.binds.rover,reg.equipment.forklift_d,reg.equipment.scout_c]){hiddenOriginals.set(o,o.visible);o.visible=false;}
    active=true;stage.visible=true;panel.hidden=false;layer.hidden=false;document.body.dataset.fleet="true";btn.setAttribute("aria-pressed","true");
    fit();sync();paint(true);
    if(sectionField&&!initialSectionApplied){
      initialSectionApplied=true;const params=new URLSearchParams(location.search),id=params.get("section");
      if(departments.has(id)){
        sectionField.value=id;sectionField.onchange();
        if(id==="F")rackStock?.openItem(params.get("carton"));
      }
    }
    last=0;raf=requestAnimationFrame(animate);
  }
  function close(){
    if(!active)return;active=false;cancelAnimationFrame(raf);stage.visible=false;panel.hidden=true;layer.hidden=true;
    rackStock?.sync();
    for(const [o,visible] of hiddenOriginals)o.visible=visible;hiddenOriginals.clear();delete document.body.dataset.fleet;btn.setAttribute("aria-pressed","false");render();
  }
  async function order(id,to,door,preset=false){
    const a=model.actors.get(id),row=model.record(id,to,door);
    if(!row||a.plan||a.handling||a.state==="Waiting"||requesting.has(id))return;
    const ticket=orders?.manifest(a,stations.get(to),{preset})||null;
    if(ticket?.ok===false||model.cargoIssue(a,ticket))return;
    if(ticket&&!preset)rackStock?.attach(ticket);
    if(typeof window.squarePresenterRoute==="function"){
      const token=generation;requesting.add(id);a.state="Requesting";a.job=null;paint(true);
      try{
        const reply=await window.squarePresenterRoute(row);
        if(token!==generation)return;
        if(!reply||reply.mode!=="LIVE_QNX")throw Error("Live permit missing");
        model.dispatch(id,to,door,reply,ticket);
      }catch(e){if(token===generation){a.state="Live hold";a.job=null;}}
      finally{if(token===generation)requesting.delete(id);}
    }else model.dispatch(id,to,door,null,ticket);
    paint(true);render();
  }
  function assign(){return order(selected,destination,$("fleetDoor").value==="open");}
  btn.onclick=()=>{if(active){history.replaceState(null,"",location.pathname+location.search);close();}else{history.replaceState(null,"","#fleet");open();}};
  $("takeControl").addEventListener("click",close,{capture:true});$("floorCamera").addEventListener("click",close,{capture:true});
  $("fleetVehicle").onchange=e=>choose(e.target.value);$("fleetDestination").onchange=e=>{destination=e.target.value;paint(true);};$("fleetDoor").onchange=()=>paint(true);
  $("fleetAssign").onclick=assign;$("fleetCancel").onclick=()=>{model.cancel(selected);paint(true);};
  $("fleetShift").textContent="Dispatch five jobs";
  $("fleetTwinLift").onclick=async()=>{const epoch=generation;selected="forklift";destination="storage";
    await order("forklift","storage",true,true);
    if(epoch===generation)await order("forklift-2","shipping",true,true);
  };
  $("fleetShift").onclick=async()=>{const epoch=generation;for(const [id,to] of [["carrier","shipping"],["forklift-2","dispatch"],["forklift","storage"],["scout","packing"],["carrier-2","shipping"]]){
    if(epoch!==generation)return;await order(id,to,$("fleetDoor").value==="open",true);
  }};
  $("fleetPause").onclick=()=>{paused=!paused;last=0;paint(true);};$("fleetRate").onchange=e=>{rate=Number(e.target.value);};
  $("fleetReset").onclick=()=>{generation++;requesting.clear();rackStock?.reset();model.reset();announced.clear();$("fleetAnnouncement").textContent="";selected="carrier";destination="shipping";paused=false;rate=1;$("fleetRate").value="1";last=0;
    $("fleetDoor").value="open";for(const t of trails.values())delete t.userData.order;sync();paint(true);render();};
  window.squareFleetInspection=info;
  return {get active(){return active;},open,close,drawPlan,positionPins};
}
