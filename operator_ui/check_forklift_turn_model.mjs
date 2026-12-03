// Exercise the operator scheduler without Chrome. Uses the same source edits and
// three-dimensional survey as the exported current map, and the original QNX routes.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const read=path=>JSON.parse(readFileSync(path));
const site=read("sim/factory_square.json"),inventory=read("sim/square_equipment.json").equipment;
const report=read("results/endurance-v2/square-dispatch/report.json");
const python=process.argv[2]||"python";
const [solids,hooks]=JSON.parse(execFileSync(python,["-c",`
import json
from sim.square_layout import surveyed_solids
from operator_ui.forklift_turn_attachments import scheduler_edits
with open('sim/factory_square.json') as f: site=json.load(f)
with open('sim/square_equipment.json') as f: inventory=json.load(f)
print(json.dumps([surveyed_solids(site,inventory),scheduler_edits()]))
`]));
let source=readFileSync("operator_ui/static/square_fleet_dispatch.js","utf8").replaceAll("\r\n","\n");
for(const [before,after] of Object.entries(hooks)){
  assert.equal(source.split(before).length,2,"One source attachment: "+before);
  source=source.replace(before,after);
}
const context=vm.createContext({});
vm.runInContext(readFileSync("operator_ui/static/fleet_corner_motion.js","utf8")+source,context);
const module=context.fleetCornerMotion,limits=module.limits,plant=read("sim/profiles.json");
assert.equal(limits.half_length_m,plant.contact_half_length_m);
assert.equal(limits.half_track_m,plant.contact_half_width_m);
assert.equal(limits.wheel_radius_m,plant.wheel_radius_m);
const sd=readFileSync("sim/gazebo_world.py","utf8");
assert.ok(sd.includes('"0 0 1", -'+limits.steer_limit_rad+', '+limits.steer_limit_rad+')'));
function setup(map=site,obstacles=solids){
  const motion=module.create(map,inventory,obstacles);
  return {motion,model:context.squareFleetSchedule(map,report.cases,inventory,report.run_id,null,motion)};
}
const {motion,model}=setup(), ids=["forklift","forklift-2"],destinations=["shipping","packing"];
for(const [i,id] of ids.entries()){
  assert.ok(model.dispatch(id,destinations[i],true,null,{cargo_id:"loaded-pallet",mass_kg:33,
    station_id:destinations[i],target_kind:"floor"}));
}
const dt=.01, wrap=x=>Math.atan2(Math.sin(x),Math.cos(x)), previous=new Map();
const max={longitudinal:0,lateral:0,steering_rate:0},seen=new Map();let minGap=Infinity;
for(let step=0;step<8000;step++){
  model.update(dt);
  const state=model.snapshot();
  for(const id of ids){
    const actor=state.vehicles.find(v=>v.id===id),m=actor.turn_motion,last=previous.get(id);
    assert.equal(m.hold,null);
    if(last){
      const prev=last.turn_motion, angular=Math.abs(wrap(actor.heading_rad-last.heading_rad))/dt;
      assert.ok(angular<=1.3,"Continuous heading including departure and arrival");
      max.longitudinal=Math.max(max.longitudinal,Math.abs(m.speed_m_s-prev.speed_m_s)/dt);
      max.lateral=Math.max(max.lateral,m.speed_m_s**2*Math.abs(m.curvature_1pm));
      max.steering_rate=Math.max(max.steering_rate,...m.steer_rad.map((v,i)=>
        Math.abs(v-prev.steer_rad[i])/dt));
    }
    for(const other of state.vehicles.filter(v=>v.id!==id)){
      const d=Math.hypot(actor.xy[0]-other.xy[0],actor.xy[1]-other.xy[1]);
      minGap=Math.min(minGap,d-actor.radius_m-other.radius_m);
    }
    if(m.waypoint){
      const key=id+"/"+m.waypoint;
      if(!seen.has(key))seen.set(key,new Set());
      seen.get(key).add(m.phase);
      assert.ok(m.speed_m_s>0,"Truck carries through the turn");
      assert.ok(Math.max(...m.steer_rad.map(Math.abs))<=limits.steer_limit_rad);
    }
    if(actor.state==="Arrived")assert.ok(model.place(id));
    previous.set(id,actor);
  }
  if(state.history.every(row=>row.placed_at))break;
}
assert.equal(seen.size,5);
for(const phases of seen.values()) assert.deepEqual([...phases],["entry","core","exit"]);
assert.ok(max.longitudinal<=limits.brake_m_s2+1e-6&&max.lateral<=limits.lateral_m_s2+1e-6);
assert.ok(max.steering_rate<=limits.steer_rate_rad_s+1e-5&&minGap>0);
assert.equal(model.snapshot().station_inventory.length,2);

// A return job can depart the same physical dock in reverse with no yaw jump.
const returned=model.actors.get("forklift");
const route=report.cases.find(c=>c.vehicle==="forklift"&&c.origin_station==="shipping"&&
  c.destination==="packing"&&c.decision==="ADMIT"&&c.door_open);
const back=motion.prepare({...returned,job:{route}});
assert.ok(!back.error,back.error);assert.equal(back.pieces[0].gear,-1);
const first=motion.pose(back.pieces[0],0);
assert.ok(Math.abs(wrap(first.yaw-returned.angle))<1e-7 && first.speed===0);
const reverse=motion.pose(back.pieces[0],.25);
assert.ok(reverse.roll.every((v,i)=>v<first.roll[i]));
const schedule=motion.schedule(back,7),chords=motion.reservations(schedule);
for(const chord of chords){
  const p=schedule.find(segment=>(chord.t0+chord.t1)/2<segment.t1);
  for(let i=0;i<=12;i++){
    const t=i/12,actual=motion.pose(p,chord.t0+t*(chord.t1-chord.t0),false).xy;
    const delta=actual.map((v,j)=>v-(chord.a[j]+t*(chord.b[j]-chord.a[j])));
    assert.ok(Math.hypot(...delta)<=chord.pad+1e-7,"Reserved chord bounds the curved/accelerating centre");
  }
}

// An unassigned vehicle occupying the curved path holds the admitted job. The
// scheduler can start the same job once the path becomes available.
const busy=setup().model,obstacle=busy.actors.get("scout"),parking=obstacle.xy;
obstacle.xy=[49.7,11.04];
assert.ok(busy.dispatch("forklift","shipping"));
assert.equal(busy.actors.get("forklift").state,"Waiting");
assert.equal(busy.actors.get("forklift").waitFor,"scout");
obstacle.xy=parking;busy.update(.1);
assert.ok(busy.actors.get("forklift").plan);

// A local turn hold must not edit the archived ADMIT or place a blocked load.
for(const [desk,reason] of [[setup(site,[...solids,["blocked-test",[49.5,12,.5],[1,1,1]]]),"blocked-test"],
                           [setup({...site,edges:site.edges.map(e=>e.id==="court_d"?{...e,width_m:1.35}:e)}),"survey"]]){
  const scheduler=desk.model, initial=scheduler.actors.get("forklift").xy.slice();
  assert.ok(scheduler.dispatch("forklift","shipping"));
  scheduler.update(12);
  const vehicle=scheduler.snapshot().vehicles.find(v=>v.id==="forklift");
  assert.ok(vehicle.turn_motion.hold.includes(reason));
  assert.deepEqual(vehicle.xy,initial);assert.equal(vehicle.decision,"ADMIT");
  assert.ok(scheduler.cancel("forklift"));
}
console.log("PASS five loaded corners, independent placements, reverse departure and survey holds",
  JSON.stringify({max,min_swept_disc_gap_m:minGap}));
