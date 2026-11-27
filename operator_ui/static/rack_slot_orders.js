/* Shipping F's local reach truck and shift inventory. This clock drives browser handling. */
function createRackSlotOrders(items, plan, catalog) {
  const vehicle = "F-RT";
  const scope = "browser workcell";
  const copy = value => structuredClone(value);
  const finite = Number.isFinite;
  function requireValue(ok, message) { if (!ok) throw Error(message); }
  requireValue(plan?.schema === "loadwise-shipping-pallet-matrix/1" && Array.isArray(items) &&
    items.length === plan.conditions.length && new Set(plan.conditions).size === 30, "Missing Shipping F survey");
  for (const key of ["runner_height_m","deck_thickness_m","support_top_m","carton_mass_kg","pallet_mass_kg",
    "maximum_mast_travel_m","lifting_relative_to_board_m","travel_mast_m","mast_slew_mps","speed_cap_mps",
    "fork_mass_kg","gravity_mps2"]) {
    requireValue(finite(plan[key]) && plan[key] > 0, "Invalid reach-truck parameter " + key);
  }
  const boardTop = level => plan.beam_centers_z_m[level-1] + plan.board_offset_from_beam_m + plan.board_thickness_m/2;
  const palletHeight = plan.runner_height_m + plan.deck_thickness_m;
  requireValue(catalog?.schema === "loadwise-shipping-f-cartons/1" && typeof catalog.catalog_id === "string" &&
    catalog.catalog_id.trim() && catalog.pallet_mass_kg === plan.pallet_mass_kg && catalog.cartons?.length === items.length,
    "Missing or incompatible Shipping F cargo manifest");
  const policy = copy(catalog.handling_policy);
  requireValue(finite(policy?.loaded_raise_power_w) && policy.loaded_raise_power_w>0 &&
    finite(policy.elevated_speed_fraction) && policy.elevated_speed_fraction>0 && policy.elevated_speed_fraction<=1,
    "Invalid Shipping F handling policy");
  const declared = new Map();
  for (const row of catalog.cartons) {
    requireValue(row && plan.conditions.includes(row.cargo_id) && !declared.has(row.cargo_id) &&
      typeof row.contents === "string" && row.contents.trim() && finite(row.net_mass_kg) &&
      row.net_mass_kg>0 && row.net_mass_kg<=plan.carton_mass_kg && Number.isInteger(row.net_mass_kg*10),
      "Invalid or duplicate Shipping F carton in manifest");
    declared.set(row.cargo_id, {cargo_id:row.cargo_id, contents:row.contents, net_mass_kg:row.net_mass_kg,
      pallet_mass_kg:catalog.pallet_mass_kg, gross_mass_kg:(row.net_mass_kg*10+catalog.pallet_mass_kg*10)/10});
  }
  const emptyLoad={cargo_id:null,contents:null,net_mass_kg:null,pallet_mass_kg:null,gross_mass_kg:null};
  const referenceLoad={net_mass_kg:plan.carton_mass_kg,pallet_mass_kg:plan.pallet_mass_kg,
    gross_mass_kg:plan.carton_mass_kg+plan.pallet_mass_kg};
  const locations = new Map(), parcels = new Map(), tierHeadroom = new Map(), listeners = new Set();
  const phases = ["approach","lift","carry","lower"];
  const freightClaims = new Map(), handedOff = new Set();
  let freightPickupTicket=null;
  let clock=0, serial=0, revision=0, active=null, jobs=[];

  for (const item of items) {
    const address = /^F-(N[12])-L([123])-B([1-5])$/.exec(item.id);
    requireValue(address && !locations.has(item.id) && plan.conditions.includes(item.id) &&
      item.rack_id === "f_rack_"+address[1].toLowerCase() && item.center_xyz_m?.length === 3 &&
      item.center_xyz_m.every(finite) && item.size_m?.length === 3 && item.size_m.every(v=>finite(v)&&v>0),
      "Invalid surveyed Shipping F slot");
    const rack=address[1], level=Number(address[2]), bay=Number(address[3]);
    const top=boardTop(level), [x,y]=item.center_xyz_m;
    requireValue(finite(top) && top>0, "Missing rack support elevation");
    const key=rack+"/"+level;
    tierHeadroom.set(key,Math.max(tierHeadroom.get(key)||0,item.size_m[2]));
    parcels.set(item.id,{size_m:[...item.size_m],load:declared.get(item.id)});
    locations.set(item.id,{id:item.id,kind:"slot",rack,rack_id:item.rack_id,level,bay,
      surface_xyz_m:[x,y,top],size_m:[...item.size_m],survey_center_xyz_m:[...item.center_xyz_m],
      height_m:top,support_top_m:top,initial_cargo_id:item.id,cargo_id:item.id,reserved_by:null});
  }
  const edges=plan.receiver_edges;
  requireValue(edges && [edges.half_width_m,edges.width_m,edges.length_m].every(v=>finite(v)&&v>0) &&
    finite(plan.receiver_y_m) && finite(plan.rack_front_y_m) && plan.receiver_y_m<plan.rack_front_y_m,
    "Invalid transfer stand registration");
  for (const [number,rack] of [[1,"N1"],[2,"N2"]]) {
    const center=locations.get("F-"+rack+"-L1-B3"), id="F-STAND-"+number;
    const width=2*edges.half_width_m+edges.width_m;
    locations.set(id,{id,kind:"stand",rack:null,rack_id:null,level:null,bay:null,
      surface_xyz_m:[center.surface_xyz_m[0],plan.receiver_y_m,plan.support_top_m],
      size_m:[width,edges.length_m,center.size_m[2]],survey_center_xyz_m:null,
      height_m:plan.support_top_m,support_top_m:plan.support_top_m,initial_cargo_id:null,cargo_id:null,reserved_by:null});
  }
  // Use the lane between the front edge of the racks and the back of the stands.
  // The cart first clears the rack in Y, then lowers before changing bay in X.
  const laneY=(plan.rack_front_y_m+plan.receiver_y_m+edges.length_m/2)/2;
  const near=locations.get("F-N1-L1-B3").surface_xyz_m,far=locations.get("F-N2-L1-B3").surface_xyz_m;
  const forkOffset=near[1]-plan.pickup_base_y_m, northLane=laneY-forkOffset, southLane=plan.retire_base_y_m;
  const crossoverX=(near[0]+far[0])/2;
  requireValue([forkOffset,northLane,southLane,plan.start_base_y_m,plan.release_mast_m].every(finite) &&
    forkOffset>0 && southLane<northLane, "Invalid Shipping F stand approaches");
  const home={xy:[crossoverX,plan.start_base_y_m],mast:plan.release_mast_m};
  let rest=copy(home);
  function cartonCenter(place, parcel) {
    const [x,y,top]=place.surface_xyz_m;
    return [x,y,top+palletHeight+parcel.size_m[2]/2];
  }
  function describePlace(place) {
    const actual=parcels.get(place.cargo_id);
    return {...copy(place),...(actual?.load||emptyLoad),reserved_by:place.reserved_by || freightClaims.get(place.id) || null,bottom_m:place.height_m+palletHeight,
      center_xyz_m:cartonCenter(place,{size_m:place.size_m}),
      cargo_center_xyz_m:actual?cartonCenter(place,actual):null,
      cargo_size_m:actual?[...actual.size_m]:null};
  }
  function fits(place,parcel) {
    const [w,d,h]=parcel.size_m;
    return w<=place.size_m[0]+1e-8 && d<=place.size_m[1]+1e-8 &&
      (place.kind==="stand" || h<=tierHeadroom.get(place.rack+"/"+place.level)+1e-8) &&
      d/2 <= plan.rack_front_y_m-laneY &&
      place.height_m+plan.lifting_relative_to_board_m<=plan.maximum_mast_travel_m;
  }
  function deny(code,reason) {return {ok:false,code,reason};}
  function validate(unit,fromId,toId) {
    if(unit!==vehicle) return deny("vehicle","Choose the Shipping F reach truck.");
    if(freightClaims.size && !freightPickupTicket)
      return deny("freight","F-RT is assigned to the freight transfer. Wait for the last RT1 position to be secured.");
    const from=locations.get(fromId),to=locations.get(toId);
    if(!from||!to) return deny("address","Choose a surveyed shelf bay and a transfer stand.");
    if(from===to) return deny("address","Choose two different locations.");
    if(from.kind==="stand"&&to.kind==="stand") return deny("handling","Choose a shelf bay for at least one end of the transfer.");
    if(from.reserved_by||to.reserved_by||freightClaims.has(fromId)||freightClaims.has(toId)) return deny("reserved","A transfer already has this location reserved.");
    if(active) return deny("busy","The reach truck is handling another load.");
    if(!from.cargo_id) return deny("empty","The pickup location is empty.");
    if(to.cargo_id) return deny("occupied","The destination is occupied. Choose an empty location.");
    const parcel=parcels.get(from.cargo_id);
    if(!fits(from,parcel)||!fits(to,parcel)) return deny("clearance","This load does not fit the registered transfer geometry.");
    return {ok:true,reason:""};
  }
  function motion(from,to,parcel) {
    const a=cartonCenter(from,parcel),b=cartonCenter(to,parcel);
    const rise=plan.lifting_relative_to_board_m,travel=plan.travel_mast_m;
    const path=[], times={};
    let elapsed=0,pose={xy:rest.xy,mast:rest.mast,cargo:a};
    function leg(phase,end,seconds) {
      if(seconds<=1e-9)return;
      path.push({phase,start:pose,end,begin:elapsed,finish:elapsed+seconds});
      elapsed+=seconds;pose=end;times[phase]=elapsed;
    }
    function drive(x,y,phase,loaded=false) {
      const [px,py,pz]=pose.cargo;
      const cargo=loaded?[px+x-pose.xy[0],py+y-pose.xy[1],pz]:pose.cargo;
      const elevated=pose.mast>travel+1e-8;
      requireValue(!elevated || Math.abs(x-pose.xy[0])<1e-8, "Lower the mast before moving across bays");
      const speed=plan.speed_cap_mps*(elevated?policy.elevated_speed_fraction:1);
      leg(phase,{xy:[x,y],mast:pose.mast,cargo},Math.hypot(x-pose.xy[0],y-pose.xy[1])/speed);
    }
    function mast(height,phase,loaded=false) {
      const delta=height-pose.mast;
      const [x,y,z]=pose.cargo;
      const slew=loaded&&delta>0?loadedRaiseSpeed(parcel.load):plan.mast_slew_mps;
      leg(phase,{xy:pose.xy,mast:height,cargo:loaded?[x,y,z+delta]:pose.cargo},Math.abs(delta)/slew);
    }
    // The diagram uses a reach truck facing +Y and ideal lateral translation.
    // Back the forks out of the previous receiver before transiting the aisle.
    const targetLane=from.kind==="slot"?northLane:southLane;
    const startLane=pose.xy[1]>=northLane-1e-8?northLane:southLane;
    if(Math.abs(pose.xy[0]-crossoverX)<1e-8){
      drive(crossoverX,targetLane,"approach");
      mast(travel,"approach");
    }else{
      drive(pose.xy[0],startLane,"approach");
      mast(travel,"approach");
      if(startLane!==targetLane){
        drive(crossoverX,startLane,"approach");
        drive(crossoverX,targetLane,"approach");
      }
    }
    drive(a[0],targetLane,"approach");
    mast(from.height_m+plan.pocket_entry_relative_to_board_m,"approach");
    drive(a[0],a[1]-forkOffset,"approach");
    leg("approach",pose,.30);
    mast(from.height_m,"lift");
    leg("lift",pose,.40);
    mast(from.height_m+rise,"carry",true);
    if(from.kind==="slot"){
      drive(a[0],northLane,"carry",true);
      mast(travel,"carry",true);
      drive(b[0],northLane,"carry",true);
    }else{
      // Back away from the occupied stand first, cross the stand line
      // through its open middle, then align with the destination shelf.
      drive(a[0],southLane,"carry",true);
      mast(travel,"carry",true);
      drive(crossoverX,southLane,"carry",true);
      drive(crossoverX,northLane,"carry",true);
      drive(b[0],northLane,"carry",true);
    }
    mast(to.height_m+rise,"carry",true);
    drive(b[0],b[1]-forkOffset,"carry",true);
    mast(to.height_m,"lower",true);
    mast(to.height_m+plan.pocket_entry_relative_to_board_m,"lower");
    return {duration:elapsed,path,times};
  }
  function loadedRaiseSpeed(load) {
    const force=(plan.fork_mass_kg+load.gross_mass_kg)*plan.gravity_mps2;
    return Math.min(plan.mast_slew_mps,policy.loaded_raise_power_w/force);
  }
  function preview(unit,fromId,toId) {
    const result=validate(unit,fromId,toId);
    const a=locations.get(fromId),b=locations.get(toId),parcel=parcels.get(a?.cargo_id);
    const load=parcel?.load||emptyLoad;
    const details={...result,...load,mass_kg:load.gross_mass_kg,
      loaded_raise_mps:parcel?loadedRaiseSpeed(load):null};
    if(!result.ok)return details;
    const operation=b.kind==="stand"?"pick":a.kind==="stand"?"putaway":"relocate";
    return {...details,operation,duration_s:motion(a,b,parcel).duration};
  }
  function sampleAt(job,time) {
    const {trajectory}=job;
    const elapsed=Math.min(trajectory.duration,Math.max(0,time-job.started_s));
    const leg=trajectory.path.find(s=>elapsed<s.finish)||trajectory.path.at(-1);
    const p=Math.min(1,Math.max(0,(elapsed-leg.begin)/(leg.finish-leg.begin)));
    const mix=(x,y)=>x+(y-x)*p;
    return {elapsed,leg,xy:leg.end.xy.map((v,i)=>mix(leg.start.xy[i],v)),mast:mix(leg.start.mast,leg.end.mast),
      cargo:leg.end.cargo.map((v,i)=>mix(leg.start.cargo[i],v))};
  }
  function describeJob(job) {
    const {trajectory,...fields}=job;
    const sample=sampleAt(job,job.completed_s??job.cancelled_s??clock);
    const {elapsed,leg}=sample;
    const phase=job.status==="completed"?"complete":job.status==="cancelled"?"cancelled":leg.phase;
    const phaseIndex=phases.indexOf(leg.phase);
    const phaseBegin=phaseIndex===0?0:trajectory.times[phases[phaseIndex-1]];
    return {...fields,phase,progress:elapsed/trajectory.duration,
      phase_progress:(elapsed-phaseBegin)/(trajectory.times[leg.phase]-phaseBegin),
      remaining_s:job.status==="active"?Math.max(0,job.eta_s-clock):0,
      cargo_center_xyz_m:sample.cargo,vehicle_xy_m:sample.xy,mast_m:sample.mast};
  }
  function snapshot() {
    const places=Array.from(locations.values(),describePlace),history=jobs.map(describeJob);
    const executing=active?history.at(-1):null;
    return {scope,time_s:clock,revision,vehicle_id:vehicle,catalog_id:catalog.catalog_id,
      reference_load:{...referenceLoad},handling_policy:{...policy},
      held_load:executing?.picked_s!=null?{...parcels.get(executing.cargo_id).load}:null,
      vehicle_xy_m:executing?executing.vehicle_xy_m:[...rest.xy],mast_m:executing?executing.mast_m:rest.mast,
      vehicle_heading_rad:Math.PI/2,
      slots:places.filter(p=>p.kind==="slot"),stands:places.filter(p=>p.kind==="stand"),
      freight_handoffs:[...handedOff],jobs:history,active:executing,completed:history.filter(j=>j.status==="completed").length};
  }
  function notify() {
    if(listeners.size){const state=snapshot();for(const listener of listeners)listener(state);}
  }
  function submit(unit,fromId,toId) {
    const decision=preview(unit,fromId,toId);
    if(!decision.ok)return decision;
    const from=locations.get(fromId),to=locations.get(toId),parcel=parcels.get(from.cargo_id);
    const trajectory=motion(from,to,parcel),id="F-RT-"+(++serial);
    from.reserved_by=id;to.reserved_by=id;
    active={id,job_id:id,vehicle_id:unit,scope,catalog_id:catalog.catalog_id,operation:decision.operation,
      ...parcel.load,mass_kg:parcel.load.gross_mass_kg,loaded_raise_mps:decision.loaded_raise_mps,
      from:fromId,to:toId,status:"active",requested_s:clock,started_s:clock,picked_s:null,
      completed_s:null,cancelled_s:null,duration_s:trajectory.duration,eta_s:clock+trajectory.duration,trajectory};
    jobs.push(active);revision++;notify();
    return {...decision,job_id:id};
  }
  function cancel(id) {
    if(!active||active.id!==id) return deny("inactive","This transfer is no longer active.");
    if(active.picked_s!==null)return deny("aboard","The load is aboard. Finish the transfer at its reserved destination.");
    locations.get(active.from).reserved_by=null;
    locations.get(active.to).reserved_by=null;
    if(active.freight_ticket)freightClaims.set(active.from,active.freight_ticket);
    const pose=sampleAt(active,clock);rest={xy:pose.xy,mast:pose.mast};
    active.status="cancelled";active.cancelled_s=clock;active=null;revision++;notify();
    return {ok:true,reason:""};
  }
  function update(dt) {
    requireValue(finite(dt)&&dt>=0&&finite(clock+dt),"Invalid Shipping F simulation step");
    if(dt===0)return;
    const previousClock=clock;
    clock+=dt;
    if(!active)return;
    const from=locations.get(active.from),to=locations.get(active.to);
    const pickTime=active.started_s+active.trajectory.times.lift;
    const times=active.trajectory.times;
    if(phases.some(p=>previousClock<active.started_s+times[p]&&clock>=active.started_s+times[p]))revision++;
    if(active.picked_s===null&&clock>=pickTime){active.picked_s=pickTime;from.cargo_id=null;}
    if(clock>=active.eta_s){
      to.cargo_id=active.cargo_id;active.completed_s=active.eta_s;active.status="completed";
      const end=active.trajectory.path.at(-1).end;rest={xy:[...end.xy],mast:end.mast};
      from.reserved_by=null;to.reserved_by=null;active=null;
    }
    notify();
  }
  function reset() {
    freightClaims.clear();handedOff.clear();
    clock=0;active=null;jobs=[];rest=copy(home);revision++;
    for(const place of locations.values()){place.cargo_id=place.initial_cargo_id;place.reserved_by=null;}
    notify();
  }
  function subscribe(callback) {
    requireValue(typeof callback==="function","Expected a rack state listener");
    listeners.add(callback);
    return ()=>listeners.delete(callback);
  }
  // Reserve an actual stand and all selected source addresses as one order. The
  // reach truck still executes its ordinary shelf-to-stand trajectory for each pick.
  function reserveFreight(ids, ticket, standId) {
    const rows=ids.map(id=>[...locations.values()].find(p=>p.cargo_id===id));
    if(!ticket || active || freightClaims.size || !ids.length || new Set(ids).size!==ids.length ||
      rows.some(p=>!p || p.reserved_by || p.kind!=="slot")) return deny("busy","Select available rack cartons and wait for the reach truck.");
    const stand=[...locations.values()].find(p=>p.kind==="stand" && (!standId || p.id===standId) && !p.cargo_id && !p.reserved_by &&
      rows.every(row=>fits(p,parcels.get(row.cargo_id)) && fits(row,parcels.get(row.cargo_id))));
    if(!stand)return deny("stand",standId ? standId+" must be clear for the freight transfer." : "No compatible transfer stand is free.");
    for(const p of [...rows,stand])freightClaims.set(p.id,ticket);
    revision++;notify();return {ok:true,stand:stand.id};
  }
  function retrieveFreight(id, stand, ticket) {
    const from=[...locations.values()].find(p=>p.kind==="slot" && p.cargo_id===id);
    if(!from || !ticket || freightClaims.get(from.id)!==ticket || freightClaims.get(stand)!==ticket)
      return deny("reservation","Freight reservation changed.");
    freightClaims.delete(from.id);freightClaims.delete(stand);
    let result;
    try {freightPickupTicket=ticket;result=submit(vehicle,from.id,stand);if(result.ok)active.freight_ticket=ticket;}
    finally {freightPickupTicket=null;freightClaims.set(stand,ticket);if(!result?.ok)freightClaims.set(from.id,ticket);}
    return result;
  }
  function takeFreight(id, stand, ticket) {
    const place=locations.get(stand);
    if(!ticket || freightClaims.get(stand)!==ticket || place?.cargo_id!==id || place.reserved_by)return false;
    place.cargo_id=null;handedOff.add(id);revision++;notify();return true;
  }
  function releaseFreight(ticket) {
    for(const [id,owner] of freightClaims)if(owner===ticket)freightClaims.delete(id);
    revision++;notify();
  }
  return {preview,submit,cancel,update,reset,snapshot,subscribe,reserveFreight,retrieveFreight,takeFreight,releaseFreight,
    get revision(){return revision;}, get busy(){return active!==null;}};
}
