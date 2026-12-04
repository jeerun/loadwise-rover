// Exercise the operator stop against the registered curved scheduler, complete
// archived route replies and surveyed clearance solids. No guest is connected.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const json=p=>JSON.parse(readFileSync(p));
const site=json("sim/factory_square.json"), inventory=json("sim/square_equipment.json").equipment;
const native=json("results/endurance-v2/square-dispatch/report.json");
const [solids,edits]=JSON.parse(execFileSync(process.argv[2]||"python",["-c",`
import json
from operator_ui.forklift_turn_attachments import scheduler_edits
from operator_ui.forklift_stop_attachments import stop_edits
from sim.square_layout import surveyed_solids
with open('sim/factory_square.json') as f: site=json.load(f)
with open('sim/square_equipment.json') as f: inventory=json.load(f)
print(json.dumps([surveyed_solids(site,inventory),[*scheduler_edits().items(),*stop_edits().items()]]))
`],{maxBuffer:8*1024*1024}));
let page=readFileSync("submission/Fleet-Orders.html","utf8").replaceAll("\r\n","\n");
for(const [anchor,value] of edits){
  assert.equal(page.split(anchor).length,2,"Unique signed attachment "+anchor.slice(0,90));
  page=page.replace(anchor,()=>value);
}
const ctx=vm.createContext({});
vm.runInContext(readFileSync("operator_ui/static/fleet_corner_motion.js","utf8")+
  page.slice(page.indexOf("function squareFleetSchedule("),page.indexOf("function installSquareFleet(")),ctx);
const limits=ctx.fleetCornerMotion.limits, dt=.02;
function shift(){
  const motion=ctx.fleetCornerMotion.create(site,inventory,solids);
  const m=ctx.squareFleetSchedule(site,native.cases,inventory,native.run_id,null,motion);
  assert.ok(!m.stop("carrier") && !m.stop("forklift"));
  for(const [id,to] of [["forklift","shipping"],["forklift-2","packing"]])
    assert.ok(m.dispatch(id,to,true,null,{cargo_id:"loaded-pallet",mass_kg:33,station_id:to,target_kind:"floor"}));
  return m;
}
function until(model,ready,label,timeout=85) {
  const end=model.time+timeout;
  while(!ready()&&model.time<end){
    model.update(dt);
    for(const a of model.actors.values())for(const b of model.actors.values()) {
      if(a.id>=b.id)continue;
      const d=Math.hypot(a.xy[0]-b.xy[0],a.xy[1]-b.xy[1]);
      assert.ok(d+1e-6>=a.radius+b.radius,"Occupied footprints overlap: "+a.id+" "+b.id+" at "+model.time);
    }
  }
  assert.ok(ready(),label+" not reached at "+model.time);
}
function brake(m,a){
  const before=a.turnState, t=m.time;
  assert.ok(before.speed>0 && m.stop(a.id));
  assert.deepEqual(a.xy,before.xy);assert.ok(!m.stop(a.id) && !m.resume(a.id));
  let v=before.speed, yaw=before.yaw;
  until(m,()=>{
    const s=a.turnState;
    assert.ok(s.speed<=v+1e-6 && v-s.speed<=limits.brake_m_s2*dt+.00001);
    assert.ok(Math.abs(Math.atan2(Math.sin(s.yaw-yaw),Math.cos(s.yaw-yaw)))<.05);
    v=s.speed;yaw=s.yaw;return a.operatorStop?.phase==="held";
  },"finite stop");
  assert.ok(Math.abs(m.time-t-before.speed/limits.brake_m_s2)<=dt+.00001);
  assert.ok(a.turnState.speed<1e-6);
  const stop=[...a.xy],wheel=[...a.turnState.roll];
  for(let i=0;i<80;i++)m.update(dt);
  assert.deepEqual([...a.xy],stop);assert.deepEqual([...a.turnState.roll],wheel);
  assert.ok(!m.dispatch(a.id,"storage") && !m.place(a.id) && !m.cancel(a.id));
}
function finish(m) {
  until(m,()=>[...m.actors.values()].filter(a=>a.kind==="forklift").every(a=>a.state==="Arrived"),"both deliveries");
  const history=m.snapshot().history;
  assert.deepEqual([...history.map(row=>row.seq)],[99,65]);
  assert.ok(history.every(r=>r.mode==="RECORDED_QNX"&&r.loaded_at<r.arrived_at));
  for(const id of ["forklift","forklift-2"])assert.equal(m.actors.get(id).load.mass_kg,33);
}
const curved=shift(), focus=curved.actors.get("forklift"), other=curved.actors.get("forklift-2");
until(curved,()=>focus.turnState?.phase==="core"&&focus.turnState.speed>0,"turn in progress");
const otherStart=[...other.xy];
brake(curved,focus);
assert.ok(Math.hypot(other.xy[0]-otherStart[0],other.xy[1]-otherStart[1])>.05,"Independent forklift continued");
assert.equal(other.operatorStop,null);
assert.ok(curved.resume(focus.id));assert.ok(!curved.resume(focus.id));
const stoppedPose=[...focus.xy], stoppedRoll=[...focus.turnState.roll];
assert.equal(focus.turnState.speed,0);
until(curved,()=>focus.state==="Moving" && focus.turnState.speed>0,"start from rest",10);
assert.ok(focus.turnState.speed<=limits.accel_m_s2*dt+.00001);
assert.ok(Math.hypot(...focus.xy.map((v,i)=>v-stoppedPose[i]))<.001);
assert.ok(focus.turnState.roll.every((v,i)=>Math.abs(v-stoppedRoll[i])<.01));
finish(curved);
assert.deepEqual([...curved.snapshot().history[0].browser_motion_events.map(e=>e.action)],["stop","resume"]);

const crossing=shift(), lead=crossing.actors.get("forklift"), follower=crossing.actors.get("forklift-2");
until(crossing,()=>lead.state==="Moving"&&lead.turnState?.speed>.16&&follower.plan,"both routes admitted before the pickup mouth");
brake(crossing,lead);
until(crossing,()=>follower.operatorStop?.phase==="traffic-wait","follower yields to the occupied receiver",6);
const parked=[...follower.xy];
for(let i=0;i<180;i++)crossing.update(dt);
assert.deepEqual([...follower.xy],parked);
assert.ok(crossing.resume(lead.id));
finish(crossing);
assert.ok(crossing.snapshot().history[1].browser_motion_events.some(e=>e.action==="yield"&&e.source==="browser traffic"));
console.log("PASS per-forklift finite braking, mid-curve wheel continuity, occupied receiver, independent motion and two completed deliveries");
