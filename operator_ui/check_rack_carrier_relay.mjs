// Real surveyed cartons, rack pallet and published PT1 data. This is a
// kinematic regression gate. It makes no new native or contact claim.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import vm from "node:vm";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
const modules=JSON.parse(execFileSync(process.argv[2]||"python",["-B","-m","operator_ui.rack_carrier_edition","--models"],
  {cwd:fileURLToPath(new URL("..",import.meta.url)),encoding:"utf8"}));
const get=path=>readFile(new URL("../"+path,import.meta.url),"utf8");
const page=await get("submission/Fleet-Orders.html");
const plan=JSON.parse(page.match(/id="rackSlotPlan"[^>]*>(.*?)<\/script>/s)[1]);
const cartons=JSON.parse(await get("sim/shipping_f_cartons.json"));
const slots=JSON.parse(await get(plan.stock_record)).slots;
const equipment=JSON.parse((await get("submission/factory-freight.js")).match(/const equipment=(\{.*?\});\n/)[1]);
plan.tines=modules.tines;plan.direct_steer=modules.steering;
equipment.relay_turn_radius_m=modules.radius;
const source=[modules.inventory,await get("operator_ui/static/rail_loading_sequence.js"),
  modules.road,await get("operator_ui/static/rack_carrier_balance.js"),
  "const checkWithdrawal=screenWithdrawal.bind(null,"+JSON.stringify(modules.rig)+");",
  await get("operator_ui/static/rack_carrier_relay.js")];
const {make,dispatch,reservation,motion,layout,planDirectPick}=vm.runInNewContext(source.join("\n")+
  "\n({make:createRackSlotOrders,dispatch:createRackCarrierRelay,reservation:freightTrafficReservation,motion:freightRouteMotion,layout:railLoadingLayout,planDirectPick})",{structuredClone});
const rack=make(slots,plan,cartons), {transferRoute:route,feeder}=equipment;
const constants=layout(equipment);
const road=reservation(route,motion(route,feeder.control),feeder,constants);
let peer=[],atWest=false,other="",deck;
const engine=dispatch({rack,equipment,road,traffic:()=>peer,available:()=>other,
  activateRack(){},atWest:()=>atWest,onMap:s=>{deck=s;},onReceipt(){atWest=true;}});
const first="F-N2-L3-B5";
const actor=(x,y)=>[{id:"FL1",xy:[x,y],yaw:0,size:[1,.8],path:[],radius:.7}];
const near=(a,b,d=1e-7)=>assert.ok(Math.abs(a-b)<=d, a+" differs from "+b);
assert.throws(()=>engine.advance(-1));
assert.throws(()=>engine.advance(Infinity));
const fresh=rack.snapshot();
for(const change of [{counterweight_mass_kg:0},{model_id:"different"},{drive_force_limit_n:10},{brake_force_limit_n:10}]){
  const example=rack.relaySource(first,first);
  Object.assign(example.plan,change);
  assert.match(planDirectPick(example,equipment).reason,/verify straight withdrawal/);
}
const fast=rack.relaySource(first,first);
fast.elevated=1;fast.plan.speed_cap_mps=1.1;fast.plan.drive_force_limit_n=300;fast.plan.brake_force_limit_n=300;
assert.match(planDirectPick(fast,equipment).reason,/verify straight withdrawal/);
assert.equal(rack.busy,false);
assert.equal(engine.start(first,"F-N1-L1-B1").ok,false);
other="Already booked";
assert.equal(engine.start(first,first).reason,other);
other="";peer=actor(51,5);
assert.match(engine.start(first,first).reason,/FL1/);
peer=actor(...route.west_pose);
assert.match(engine.start(first,first).reason,/FL1/);
peer=actor(8,8);peer[0].path=[[47,0],[47,10]];
assert.match(engine.start(first,first).reason,/conflicting/);
peer=[];
assert.deepEqual(rack.snapshot(),fresh);
let seen=new Set(),phases=new Set(),loads=new Set(),levels=new Set();
let maxSteer=0,minTyreMargin=Infinity,wheelChecks=0;
let maxStep=0, maxTurn=0, minBottom=Infinity, forkChecks=0, maxGap=0;
const farEdge=plan.pallet_parts[0].size[1]/2;
const along=slots[0].center_xyz_m[1]-plan.pickup_base_y_m;
for (const tine of plan.tines) {
  const tip=tine.pose[0]+tine.size[0]/2;
  assert.ok(tip>along && tip<along+farEdge);
}
const deckHalfLength=feeder.load.size_m[0]/2;
assert.ok(deckHalfLength-farEdge>=.005-1e-9);
const close=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
function verify(s,last,dt){
  const c=s.cart, f=s.feeder;
  phases.add(s.phase);
  assert.ok(Number.isFinite(c.mast_m)&&c.mast_m<=plan.maximum_mast_travel_m&&c.mast_m>=0);
  if(Math.abs(c.vehicle_heading_rad-Math.PI/2)>1e-8) assert.ok(c.mast_m<=plan.travel_mast_m+1e-8);
  if(!s.released && !s.prep_s) near(f.station_m,0);
  for (const [i,w] of modules.steering.wheels.entries()) {
    const hub=plan.truck_link_poses["wheel_"+w.id];
    const [dx,dy]=hub;
    const wheel=pose=>{
      const a=pose.vehicle_heading_rad;
      return [pose.vehicle_xy_m[0]+dx*Math.cos(a)-dy*Math.sin(a),
        pose.vehicle_xy_m[1]+dx*Math.sin(a)+dy*Math.cos(a)];
    };
    const [x,y]=wheel(c), a=c.steer_rad[i];
    assert.ok(a<=w.max_rad+1e-8 && a>=w.min_rad-1e-8);
    maxSteer=Math.max(maxSteer,Math.abs(a));
    near(w.radius_m,plan.wheel_radius_m);
    // Conservative 2D clearance to the full transport base, including
    // runners and empty pockets. All F-RT tyre centres use the SDF radius.
    if(s.board_xyz_m) {
      const [u,v]=s.board_xyz_m,yaw=s.feeder.yaw_rad;
      const longitudinal=(x-u)*Math.cos(yaw)+(y-v)*Math.sin(yaw);
      const across=(y-v)*Math.cos(yaw)-(x-u)*Math.sin(yaw);
      const gap=Math.hypot(Math.max(0,Math.abs(longitudinal)-feeder.load.size_m[0]/2),
        Math.max(0,Math.abs(across)-feeder.load.size_m[1]/2))-w.radius_m;
      minTyreMargin=Math.min(gap,minTyreMargin);
      assert.ok(gap>0,s.phase+" rear or front tyre overlaps the transport pallet by "+(-gap));
    }
    if(!last) continue;
    const prev=last.cart, diff=Math.abs(prev.steer_rad[i]-a);
    assert.ok(diff<=modules.steering.slew_rad_s*dt+1e-7,"steering rate");
    const [u,v]=wheel(prev), da=c.vehicle_heading_rad-prev.vehicle_heading_rad;
    if (diff<1e-10) {
      // A circular contact track's chord is parallel to its midpoint
      // heading. Check signed distance against actual wheel rotation.
      const yaw=prev.vehicle_heading_rad+a+da/2;
      const d=(x-u)*Math.cos(yaw)+(y-v)*Math.sin(yaw);
      near((x-u)*Math.sin(yaw)-(y-v)*Math.cos(yaw),0);
      near(d,(c.roll_rad[i]-prev.roll_rad[i])*w.radius_m*(da===0?1:Math.sin(da/2)/(da/2)));
      if(Math.abs(d)>1e-7)wheelChecks++;
    }
  }
  if(c.on_forks){
    const carton=slots.find(i=>i.id===s.unit_id);
    const [x,y,z]=c.cargo_center_xyz_m, [bx,by]=c.vehicle_xy_m;
    const offset=slots.find(i=>i.id===s.from).center_xyz_m[1]-plan.pickup_base_y_m;
    near(x,bx+offset*Math.cos(c.vehicle_heading_rad));
    near(y,by+offset*Math.sin(c.vehicle_heading_rad));
    near(c.cargo_yaw_rad,c.vehicle_heading_rad-Math.PI/2);
    const underside=z-carton.size_m[2]/2-plan.deck_thickness_m;
    for (const tine of plan.tines) {
      const top=c.mast_m+tine.pose[2]+tine.size[2]/2;
      maxGap=Math.max(maxGap,Math.abs(top-underside));forkChecks++;
      near(top,underside);
    }
  }
  if(s.seated) {
    assert.equal(c.on_forks,false);
    const [x,y,z]=s.board_xyz_m;
    near(c.cargo_center_xyz_m[0],x);near(c.cargo_center_xyz_m[1],y);
    near(c.cargo_center_xyz_m[2],z+equipment.board_top_m+plan.runner_height_m+plan.deck_thickness_m+
      slots.find(i=>i.id===s.unit_id).size_m[2]/2);
    near(Math.sin(c.cargo_yaw_rad-s.board_yaw_rad),0);
    assert.ok(c.cargo_center_xyz_m[2]+slots.find(i=>i.id===s.unit_id).size_m[2]/2<=feeder.vehicle.top_m+1e-7);
  }
  if(s.phase==="transit"){
    assert.equal(f.carrying_id,s.unit_id);assert.equal(s.owner,"PT1"); assert.ok(s.clear&&s.released);
    minBottom=Math.min(minBottom,s.board_xyz_m[2]);
    const p=motionLine.pose(f.station_m);
    near(p[0],f.x_m);near(p[1],f.y_m);near(Math.sin(f.yaw_rad-p[2]),0);
  }
  assert.equal(deck.slots.some(p=>p.loaded),false);
  assert.equal(deck.custody.length,1);
  assert.equal(deck.custody[0].unit_id,s.unit_id);
  if(last) {
    const prev=last.cart;
    const delta=close(c.vehicle_xy_m,prev.vehicle_xy_m);
    assert.ok(delta<=plan.speed_cap_mps*dt+1e-8);
    // A sample straddling the boundary can include both lowering and the start of the next leg.
    if(Math.min(c.mast_m,prev.mast_m)>plan.travel_mast_m+1e-7){
      near(c.vehicle_xy_m[0],prev.vehicle_xy_m[0]);
      assert.ok(delta<=plan.speed_cap_mps*cartons.handling_policy.elevated_speed_fraction*dt+1e-8);
    }
    maxTurn=Math.max(maxTurn,Math.abs(c.vehicle_heading_rad-prev.vehicle_heading_rad)/dt);
    const speed=close(c.cargo_center_xyz_m,prev.cargo_center_xyz_m)/dt;
    maxStep=Math.max(speed,maxStep);
    assert.ok(speed<1.13,"Load jumped between owners at "+s.phase);
  }
}
const motionLine=motion(route,feeder.control);
// Any bay can also be the first job on a fresh map. The first approach
// differs from a return from West, particularly around the rear wheel.
let firstJobs=0;
for (const {id} of slots) {
  const order=engine.start(id,id);
  assert.equal(order.ok,true,order.reason);
  let s=engine.state();
  assert.equal(s.prep_s,0);
  const step=.05;
  verify(s,null,step);
  for(const goal of ["check","delivered"]) {
    for(let i=0;s.phase!==goal;i++) {
      assert.ok(i<10000);
      const last=s;
      engine.advance(step);
      s=engine.state();
      verify(s,last,step);
    }
    if(goal==="check") {
      assert.equal(s.owner,"PT1");
      assert.ok(s.seated&&s.clear&&!s.cart.on_forks);
      assert.ok(engine.release(order.ticket).ok);
    }
  }
  assert.equal(s.unit_id,id);
  assert.equal(s.owner,"West receiving");
  assert.ok(engine.receive(order.ticket).ok);
  firstJobs++;
  rack.reset();engine.reset();road.clear();atWest=false;
}
assert.equal(firstJobs,30);
assert.equal(engine.receipts().length,0);

for(const id of [first,...slots.map(s=>s.id).filter(s=>s!==first)]){
  const entry=engine.preview(id,id);
  assert.equal(entry.ok,true,entry.reason);levels.add(entry.level);loads.add(entry.net_kg);
  const q=entry.withdrawal;
  assert.equal(q.model,plan.model_id);
  const fraction=entry.level>1?cartons.handling_policy.elevated_speed_fraction:1;
  near(q.speed_cap_mps,plan.speed_cap_mps*fraction);
  near(q.acceleration_mps2,2*q.speed_cap_mps);
  near(q.loaded_kg,entry.rack_kg+plan.truck_mass_kg);
  near(q.drive_estimate_n,q.acceleration_mps2*q.loaded_kg);
  assert.ok(q.front_margin_at_start_m>0&&q.rear_margin_at_stop_m>0);
  if(id===first) {
    near(q.drive_estimate_n,11);
    near(q.front_margin_at_start_m,.210181510786);
  }
  const result=engine.start(id,id);
  assert.equal(result.ok,true,result.reason);
  const {ticket}=result;
  assert.equal(road.mode,"transfer");
  assert.equal(engine.start(id,id).ok,false);
  assert.equal(engine.release(ticket).ok,false);
  assert.equal(engine.receive(ticket).ok,false);
  assert.equal(rack.reserveFreight([id],"OTHER").ok,false);
  assert.equal(rack.submit("F-RT",id,"F-STAND-1").ok,false);
  assert.ok(road.issue([[48,1],[48,8]],.4));
  assert.equal(road.issue([[2,2],[2,3]],.4),"");
  const step=id===first?.02:.193;
  let s=engine.state();verify(s,null,step);
  for (const end of ["check","delivered"]) {
    for(let i=0;s.phase!==end;i++){
      assert.ok(i<20000);
      const last=s;engine.advance(step);s=engine.state();verify(s,last,step);
    }
    engine.advance(700);assert.deepEqual(engine.state(),s);
    if (end==="check"){
      assert.ok(s.clear&&s.seated&&!s.released);
      assert.equal(s.owner,"PT1");
      near(s.elapsed_s,s.ready_s);
      const inventory=rack.snapshot();
      assert.equal(inventory.slots.find(r=>r.id===id).cargo_id,null);
      assert.equal(inventory.relay.cargo_id,id);
      assert.equal(inventory.held_load,null);
      assert.equal(engine.release("stale-ticket").ok,false);
      peer=actor(48,3);assert.equal(engine.release(ticket).ok,false);
      peer=[];assert.equal(engine.release(ticket).ok,true);
      assert.equal(engine.release(ticket).ok,false);
    }
  }
  near(s.elapsed_s,s.delivery_s);
  assert.equal(s.owner,"West receiving");near(s.feeder.y_m,constants.home_y_m);
  near(s.board_xyz_m[1],constants.inlet_y_m);near(s.board_xyz_m[2],0);
  assert.equal(s.events.length,10);
  assert.equal(engine.receive("stale").ok,false);
  assert.equal(engine.receive(ticket).ok,true);
  assert.equal(engine.receive(ticket).ok,false);
  assert.equal(road.mode,"parked");
  seen.add(id);
  assert.deepEqual([...rack.snapshot().freight_handoffs],[...seen]);
  assert.equal(engine.receipts().length,seen.size);
  assert.equal(rack.snapshot().slots.filter(r=>r.cargo_id).length,30-seen.size);
  assert.equal(engine.preview(id,id).ok,false);
  if(id===first)console.log(JSON.stringify({first,events:s.events,net_kg:s.net_kg,transport_kg:s.transport_kg,top_m:s.top_m}));
}
assert.ok(wheelChecks>5000 && maxSteer>1 && minTyreMargin>.01);
assert.ok(forkChecks>1000);
assert.equal(seen.size,30);assert.equal(levels.size,3);assert.ok(loads.size>1);
assert.ok(maxTurn>0&&maxTurn<=plan.speed_cap_mps/equipment.relay_turn_radius_m+1e-8);
assert.ok(minBottom>plan.minimum_aisle_gap_m);
rack.reset();engine.reset();road.clear();atWest=false;
const order=rack.submit("F-RT",first,"F-STAND-1");assert.ok(order.ok);
assert.equal(engine.start(first,first).ok,false);
rack.update(order.duration_s+1);assert.equal(engine.start("F-N1-L1-B1","F-N1-L1-B1").ok,false);
rack.reset();
assert.ok(engine.start(first,first).ok);
engine.advance(1e5);assert.equal(engine.state().phase,"check");
assert.ok(engine.release(engine.state().ticket).ok);engine.advance(1e5);
assert.equal(engine.state().phase,"delivered");
engine.reset();rack.reset();road.clear();
assert.equal(rack.snapshot().slots.filter(s=>s.cargo_id).length,30);
console.log(JSON.stringify({pass:true,firstJobs,orders:seen.size,phases:[...phases],minBottom,peakCartonSpeedMps:maxStep,maxTurn,minTyreMargin,maxSteer,wheelChecks,forkChecks,maxGap,distinctMasses:loads.size}));
