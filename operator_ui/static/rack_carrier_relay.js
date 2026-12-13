// Direct rack-to-carrier transfer in factory metres. Browser kinematics only.
// The two pallets stay together. This load terminates on the West receiving
// surface, not in a 660 mm rail slot. No QNX command is generated here.
function planDirectPick(source, equipment) {
  const {plan,rest,source:slot,forkOffset,northLane,palletHeight,riseSpeed,elevated,crossoverX}=source;
  const {feeder,transferRoute:route,board_top_m:board,carrier_kg}=equipment;
  const {vehicle,load}=feeder, stack=slot.cargo_size_m[2]+palletHeight+board;
  const mass=Number((slot.gross_mass_kg+carrier_kg).toFixed(1));
  const [x,y,yaw]=route.origin_pose, [forward,side]=load.offset_xy_m;
  const [u,v]=route.repack.floor_pallet_xyz_m;
  // Browser policy: keep the transported stack below PT1's highest housing.
  // Tall cartons ride 30 mm lower, still within the same fork stroke.
  const bottom=Math.min(load.transport_bottom_m,vehicle.top_m-stack);
  const target=board+bottom;
  const [sx,sy]=slot.surface_xyz_m, floor=slot.height_m;
  const [palletW,palletD]=plan.pallet_parts[0].size;
  const [a,b]=slot.cargo_size_m;
  // link z ≠ the load surface. Only bind the carton when the tines
  // actually reach the underside of the rack pallet deck.
  const faces=plan.tines.map(t=>t.pose[2]+t.size[2]/2);
  const pickup=plan.runner_height_m-faces[0];
  const reject=reason=>({ok:false,reason});
  if (![a,b,palletW,palletD,mass,stack,riseSpeed,forkOffset,elevated,target].every(n=>Number.isFinite(n)&&n>0))
    return reject("This load is missing a measured dimension or declared mass.");
  if (Math.abs(yaw)>1e-8 || Math.hypot(u-x-forward,v-y-side)>1e-6 ||
      Math.abs(vehicle.fork.raised_top_m-load.entry_top_m-load.transport_bottom_m)>1e-7)
    return reject("PT1 and the shipping pallet do not line up.");
  if (mass>load.mass_kg || Math.max(a,palletW)>load.size_m[1] || Math.max(b,palletD)>load.size_m[0])
    return reject("The combined unit is too large for this carrier.");
  if (!Number.isFinite(bottom) || bottom<plan.minimum_aisle_gap_m)
    return reject("Too tall on two pallets. Choose a shorter carton or use the packing station.");
  if (faces.length!==2 || !Number.isFinite(pickup) || Math.abs(faces[0]-faces[1])>1e-8 ||
      pickup<=plan.pocket_entry_relative_to_board_m || pickup>=plan.lifting_relative_to_board_m ||
      plan.tines.some(t=>t.pose[0]+t.size[0]/2<=forkOffset || t.pose[2]-t.size[2]/2+plan.pocket_entry_relative_to_board_m<0 ||
        plan.pallet_parts.slice(1).some(r=>Math.abs(r.pose[0]-t.pose[1])<=(r.size[0]+t.size[1])/2)))
    return reject("No clear pair of pallet pockets.");
  if (target+pickup>=plan.travel_mast_m || target+plan.pocket_entry_relative_to_board_m<=0 ||
      floor+plan.lifting_relative_to_board_m>plan.maximum_mast_travel_m)
    return reject("No clear vertical stroke for this box.");
  // The cart pulls straight out at reduced speed. Translation between bays and
  // the reverse arc are kinematic. Rotate the entire load around the truck's
  // changing reference point, not around the centre of the carton.
  const travel=plan.travel_mast_m, cap=plan.speed_cap_mps;
  const radius=equipment.relay_turn_radius_m, dockX=u+forkOffset;
  const arcX=dockX+radius, arcY=v+radius;
  if (!Number.isFinite(radius) || radius<=forkOffset+palletD/2 || arcY>northLane)
    return reject("No room on the turning pad.");
  const north=Math.PI/2, west=Math.PI;
  let pose=[...rest.xy,rest.mast,north], time=0;
  const legs=[], ends={};
  // The steer joints do not reach 90 degrees. Cross a lane by backing
  // diagonally, then driving forward on the opposite diagonal. All changes
  // of steering direction happen at rest with a finite angular stroke.
  const {wheels,slew_rad_s,acceleration_rad_s2,reserve_rad}=plan.direct_steer;
  const crab=Math.min(...wheels.map(w=>Math.min(-w.min_rad,w.max_rad)))-reserve_rad;
  if (!(crab>0&&crab<north&&slew_rad_s>0&&acceleration_rad_s2>0))
    return reject("Missing steering travel or slew limits.");
  let angles=wheels.map(()=>0), rolls=rest.roll_rad||wheels.map(()=>0), withdrawal;
  function cut(phase,next,distance,speed,arc=false,steer=angles,roll=rolls,adjust=false) {
    if(distance<1e-9){ends[phase]=time;pose=next;return;}
    const acceleration=adjust?acceleration_rad_s2:2*speed;
    const motion=railLoadingStroke(distance,speed,acceleration);
    if(phase==="extract"&&!adjust)withdrawal=checkWithdrawal(source,speed,acceleration);
    legs.push({phase,arc,begin:time,motion,from:pose,to:next,distance,angles,steer,rolls,roll,adjust});
    time+=motion.duration;ends[phase]=time;pose=next;
    angles=steer;rolls=roll;
  }
  function steer(phase,next){
    if(next.some((angle,i)=>!(angle>=wheels[i].min_rad&&angle<=wheels[i].max_rad)))
      throw Error("Steering would exceed a rack joint limit.");
    cut(phase,pose,Math.max(...next.map((a,i)=>Math.abs(a-angles[i]))),slew_rad_s,false,next,rolls,true);
  }
  function move(phase,x,y) {
    const high=pose[2]>travel+1e-8;
    const dx=x-pose[0],dy=y-pose[1],distance=Math.hypot(dx,dy);
    if(distance<1e-9){ends[phase]=time;return;}
    if(high && Math.abs(dx)>1e-8)throw Error("Lower F-RT before crossing the aisle.");
    if(Math.abs(dx)>1e-8&&Math.abs(dy)<1e-8&&pose[3]===north) {
      move(phase,pose[0]+dx/2,y-Math.abs(dx)/(2*Math.tan(crab)));
      move(phase,x,y);
      return;
    }
    const yaw=pose[3], forward=dx*Math.cos(yaw)+dy*Math.sin(yaw);
    const sign=forward>=0?1:-1;
    const angle=Math.atan2((dy*Math.cos(yaw)-dx*Math.sin(yaw))*sign,Math.abs(forward));
    steer(phase,wheels.map(()=>angle));
    cut(phase,[x,y,pose[2],yaw],distance,cap*(high?elevated:1),false,angles,
      rolls.map((value,i)=>value+sign*distance/wheels[i].radius_m));
  }
  function mast(phase,z,loaded=false) {
    steer(phase,wheels.map(()=>0));
    cut(phase,[pose[0],pose[1],z,pose[3]],Math.abs(z-pose[2]),loaded&&z>pose[2]?riseSpeed:plan.mast_slew_mps);
  }
  function turn(phase,angle) {
    if(pose[2]>travel+1e-8)throw Error("F-RT cannot turn with a raised load.");
    // For positive heading change the chassis reverses around its right
    // side. Every wheel follows a circle about that same stationary centre.
    const hubs=wheels.map(w=>plan.truck_link_poses["wheel_"+w.id]);
    steer(phase,hubs.map(([x,y])=>Math.atan2(-x,radius+y)));
    const delta=angle-pose[3];
    cut(phase,[arcX-radius*Math.sin(angle),arcY+radius*Math.cos(angle),pose[2],angle],
      Math.abs(delta)*radius,cap,true,angles,hubs.map(([x,y],i)=>
        rolls[i]-delta*Math.hypot(x,radius+y)/wheels[i].radius_m));
  }
  // Withdraw from the previous shelf first. Both removable stands must be empty.
  move("align",pose[0],northLane);
  mast("align",travel);
  move("align",sx,northLane);
  mast("reach",floor+plan.pocket_entry_relative_to_board_m);
  move("insert",sx,sy-forkOffset);
  mast("insert",floor+pickup);
  mast("lift",floor+plan.lifting_relative_to_board_m,true);
  move("extract",sx,northLane);
  if(!withdrawal)return reject("Cannot verify straight withdrawal against this truck and load.");
  mast("lower",travel);
  move("cross",dockX,northLane);
  move("cross",dockX,arcY);
  turn("turn",west);
  move("approach",dockX,v);
  mast("seat",target+pickup);
  mast("release",target+plan.pocket_entry_relative_to_board_m);
  move("withdraw",arcX,v);
  turn("retire",north);
  move("retire",crossoverX,arcY);
  steer("retire",wheels.map(()=>0));
  const dz=palletHeight+slot.cargo_size_m[2]/2;
  function sample(t) {
    const leg=legs.find(l=>t<l.begin+l.motion.duration)||legs.at(-1);
    const f=leg.motion.sample(t-leg.begin).position/leg.distance;
    let [bx,by,z,angle]=leg.from.map((n,i)=>n+(leg.to[i]-n)*f);
    if (leg.arc) {bx=arcX-radius*Math.sin(angle);by=arcY+radius*Math.cos(angle);}
    const picked=t>=ends.insert, aboard=t>=ends.seat;
    const held=[bx+forkOffset*Math.cos(angle),by+forkOffset*Math.sin(angle),z-pickup+dz];
    const blend=(a,b)=>a.map((from,i)=>from+(b[i]-from)*f);
    return {phase:leg.phase,aligning_wheels:leg.adjust&&t<time,steer_rad:blend(leg.angles,leg.steer),
      roll_rad:blend(leg.rolls,leg.roll),vehicle_xy_m:[bx,by],mast_m:z,vehicle_heading_rad:angle,
      cargo_center_xyz_m:aboard?[u,v,target+dz]:picked?held:[...slot.cargo_center_xyz_m],
      cargo_yaw_rad:aboard?north:picked?angle-north:0,picked,on_forks:picked&&!aboard};
  }
  // The initial crossover parking pose cuts across the corner of a
  // transport pallet at its final position. Stage PT1 short of the
  // handoff until the rear wheels have left that corner.
  const lead=2*plan.wheel_radius_m;
  return {ok:true,duration:time,ends,sample,slot,stack,bottom,mass,dz,deck:[u,v,target],lead,withdrawal,
    pad:[Math.min(Math.min(sx,crossoverX,arcX)-.72,x-vehicle.length_m/2-lead-.10), v-load.size_m[1]/2-.10,
      Math.max(sx,crossoverX,arcX)+.72, plan.rack_front_y_m]};
}

// Both vehicles sample this one clock. The source bay, the carrier and the
// West landing are booked together. Ordinary rack jobs and RT1 share those locks.
function createRackCarrierRelay({rack,equipment,road,traffic,available,activateRack,atWest,onMap,onReceipt}) {
  const {feeder,transferRoute:route}=equipment, layout=railLoadingLayout(equipment);
  const {fork,load}=layout, north=Math.PI/2;
  const travel=freightRouteMotion(route,feeder.control), back=freightRouteMotion(route,feeder.control,true);
  const approach=railLoadingStroke(layout.dock_y_m-layout.home_y_m,.32,feeder.control.acceleration_mps2);
  let serial=0, active=null, history=[];
  const deny=reason=>({ok:false,reason});
  function assemble(id,expected) {
    if (active) return deny("Finish this delivery before choosing another box.");
    const other=available();
    if (other) return deny(other);
    const source=rack.relaySource(id,expected);
    if (!source.ok) return source;
    const pick=planDirectPick(source,equipment);
    if (!pick.ok) return pick;
    const block=road.blocker(traffic(),pick.pad);
    if (block) return deny(block);
    const prep=atWest()?back.duration:0;
    const raise=railLoadingStroke(load.entry_top_m+pick.bottom-fork.lowered_top_m,.10,.15);
    const creep=prep?null:railLoadingStroke(pick.lead,source.plan.speed_cap_mps,feeder.control.acceleration_mps2);
    const gate=prep+Math.max(raise.duration+(creep?.duration??0),pick.duration);
    const arrival=gate+travel.duration, dock=arrival+approach.duration;
    const landed=dock+raise.duration, end=landed+approach.duration;
    const {slot}=pick, ends=pick.ends;
    const steps=[
      [0,prep?"PT1 returns empty":"Reserve both vehicles"],
      [prep+ends.insert,"F-RT picks up the carton"],
      [prep+ends.lower,"Mast at travel height"],
      [prep+ends.seat,"Pallet seated on PT1"],
      [prep+ends.withdraw,"F-RT forks clear"],
      [gate,"Ready for release"],
      [arrival,"PT1 arrives at West"],
      [landed,"Pallet on the receiving pad"],
      [end,"PT1 withdrawn"]
    ];
    const facts={ok:true,from:id,unit_id:expected,contents:slot.contents,net_kg:slot.net_mass_kg,withdrawal:pick.withdrawal,
      rack_kg:slot.gross_mass_kg,transport_kg:pick.mass,level:slot.level,height_m:slot.height_m,
      top_m:pick.stack+pick.bottom,carry_bottom_m:pick.bottom,travel_mast_m:source.plan.travel_mast_m,
      prep_s:prep,ready_s:gate,delivery_s:end,route_m:route.length_m,route_id:route.id,
      base_kg:equipment.carrier_kg,deck_edge_margin_m:(load.size_m[0]-source.plan.pallet_parts[0].size[1])/2};
    return {ok:true,prep,pick,gate,arrival,dock,landed,end,raise,creep,facts,steps};
  }
  function preview(id,expected) {
    const p=assemble(id,expected);
    return p.ok?p.facts:p;
  }
  function start(id,expected) {
    const plan=assemble(id,expected);
    if (!plan.ok) return plan;
    const ticket="WEST-"+String(++serial).padStart(2,"0");
    activateRack();
    if (!rack.reserveRelay(id,expected,ticket)) return deny("The shelf reservation changed.");
    road.occupy(plan.pick.pad);
    active={...plan,ticket,elapsed:0,released:false};
    present();
    return {ok:true,ticket};
  }
  function state() {
    if (!active) return null;
    const {prep,pick,gate,arrival,dock,landed,end,raise,elapsed:t,released,ticket,facts,steps}=active;
    const cart=pick.sample(Math.max(0,t-prep));
    const seated=t>=prep+pick.ends.seat, clear=t>=prep+pick.ends.withdraw;
    let pose=route.origin_pose, station=0, speed=0, phase=cart.phase;
    let lift=fork.lowered_top_m+raise.sample(t-prep).position;
    if (t<prep) {
      ({pose,station_m:station,speed_m_s:speed}=back.sample(t));
      phase="return";
    } else if (active.creep && t<raise.duration+active.creep.duration) {
      const k=active.creep.sample(t-raise.duration);
      pose=[pose[0]-pick.lead+k.position,pose[1],pose[2]];
      speed=k.speed;
    } else if (t>=gate && !released) phase="check";
    else if (t>=gate && t<arrival) {
      ({pose,station_m:station,speed_m_s:speed}=travel.sample(t-gate));
      phase="transit";
    } else if (t>=arrival) {
      station=route.length_m;
      const retiring=t>=landed;
      const k=approach.sample(retiring?end-t:t-arrival);
      pose=[layout.inlet_x_m,layout.home_y_m+k.position,north];
      speed=retiring?-k.speed:k.speed;
      if (t>=dock) lift=fork.lowered_top_m+raise.sample(landed-t).position;
      phase=t>=end?"delivered":retiring?"backout":t>=dock?"setdown":"dock";
    }
    const [x,y,a]=pose, bottom=Math.max(0,lift-load.entry_top_m);
    const [ahead,side]=load.offset_xy_m;
    const board=t>=landed?[layout.inlet_x_m,layout.inlet_y_m,0]:
      [x+ahead*Math.cos(a)-side*Math.sin(a),y+ahead*Math.sin(a)+side*Math.cos(a),bottom];
    if (seated) {
      cart.cargo_center_xyz_m=[board[0],board[1],board[2]+equipment.board_top_m+pick.dz];
      cart.cargo_yaw_rad=a+north;
    }
    const owner=t>=landed?"West receiving":seated?"PT1":cart.on_forks?"F-RT":facts.from;
    const eventTimes=steps.filter(([when])=>when<=t).map(([time_s,event])=>({time_s,event}));
    if (released) eventTimes.splice(6,0,{time_s:gate,event:"Operator confirmed load and released PT1"});
    const feederState={x_m:x,y_m:y,yaw_rad:a,fork_top_m:lift,speed_m_s:speed,station_m:station,
      carrying_id:seated&&t<landed?facts.unit_id:null};
    return {...facts,ticket,authority:"browser kinematics",phase,elapsed_s:t,eta_s:Math.max(0,end-t),
      owner,cart,feeder:feederState,board_xyz_m:t<prep?null:board,board_yaw_rad:a-north,
      seated,clear,released,events:eventTimes};
  }
  function deck(s=state()) {
    const item={unit_id:s.unit_id,slot_id:"West",owner:s.owner,stage:s.phase,
      eta_s:s.eta_s,eta_label:s.phase==="check"?"Awaiting release":s.phase==="delivered"?"Delivered":"West",
      position_xyz_m:s.cart.cargo_center_xyz_m,board_xyz_m:s.board_xyz_m,yaw_rad:s.board_yaw_rad,direct:true};
    return {scope:"browser freight",direct:true,x_m:layout.west_x_m,y_m:equipment.rail.stations.find(r=>r.id==="west").y_m,
      speed_m_s:0,at_berth:"west",feeder:s.feeder,lift:{top_m:0},custody:[item],active_unit_id:s.unit_id,order:s.ticket,
      slots:layout.slots.map(b=>({id:b.id,loaded:false,secured:false,unit_id:null,mass_kg:0,size_m:null}))};
  }
  // A profile and a route use the exact samplers that move both meshes.
  // Only the active portion is highlighted. The operator hold has no duration.
  function outline(id,expected) {
    const plan=active||assemble(id,expected);
    if (!plan.ok) return null;
    const {pick}=plan;
    const [ahead,side]=load.offset_xy_m;
    const carried=s=>{
      const [x,y,a]=travel.pose(s);
      return [x+ahead*Math.cos(a)-side*Math.sin(a),y+ahead*Math.sin(a)+side*Math.cos(a),pick.deck[2]+pick.dz];
    };
    const sample=(length,fn)=>Array.from({length:241},(_,i)=>fn(length*i/240));
    return {
      boxRoute:sample(pick.ends.seat,t=>pick.sample(t).cargo_center_xyz_m),
      truckRoute:[...sample(route.length_m,carried),[layout.inlet_x_m,layout.inlet_y_m,equipment.board_top_m+pick.dz]],
      west:[layout.inlet_x_m,layout.inlet_y_m,equipment.board_top_m+pick.dz],
      mast:sample(pick.duration,t=>[t,pick.sample(t).mast_m]),
      road:sample(route.length_m,s=>travel.pose(s).slice(0,2))
    };
  }
  function present() {
    const s=state();
    if (!rack.trackRelay(s.ticket,s.cart)) throw Error("Lost the rack relay reservation.");
    onMap(deck(s));
  }
  function advance(dt) {
    if (!Number.isFinite(dt)||dt<0) throw Error("Invalid relay time step.");
    if (!active || !dt) return;
    const limit=active.released?active.end:active.gate;
    if (active.elapsed>=limit) return;
    active.elapsed=Math.min(limit,active.elapsed+dt);
    present();
  }
  function release(ticket) {
    const s=state();
    if (!s || s.ticket!==ticket || s.phase!=="check" || !s.clear || !s.seated ||
        s.cart.on_forks || s.feeder.speed_m_s!==0 || s.feeder.carrying_id!==s.unit_id ||
        road.mode!=="transfer") return deny("Wait for both vehicles to stop and the forks to clear.");
    const issue=road.blocker(traffic(),active.pick.pad);
    if (issue) return deny(issue);
    active.released=true;present();return {ok:true};
  }
  function receive(ticket) {
    const s=state();
    if (!s || s.ticket!==ticket || s.phase!=="delivered" || !s.released ||
        s.feeder.carrying_id || !rack.receiveRelay(ticket)) return deny("Wait for PT1 to clear the receiving pad.");
    history.push(s);active=null;road.park();onReceipt();
    return {ok:true};
  }
  return {preview,start,advance,release,receive,state,deck,outline,reset(){active=null;history=[];},
    receipts:()=>structuredClone(history),busy:()=>Boolean(active)};
}
