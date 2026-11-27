// Exercise the local inventory against the recorded Shipping F survey and reach model.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import vm from "node:vm";

const project=new URL("../",import.meta.url);
const read=async name=>JSON.parse(await readFile(new URL(name,project),"utf8"));
const plan=await read("results/endurance-v2/shipping-pallet-matrix/plan.json");
const survey=await read(plan.stock_record);
const catalog=await read("sim/shipping_f_cartons.json");
const script=await readFile(new URL("operator_ui/static/rack_slot_orders.js",project),"utf8");
const create=vm.runInNewContext(script+"\ncreateRackSlotOrders;",{structuredClone});
const reach="F-RT",s1="F-STAND-1",s2="F-STAND-2";
const first="F-N1-L1-B1",upper="F-N2-L3-B2",pickOther="F-N2-L1-B1";
const desk=create(survey.slots,plan,catalog);
const find=(s,id)=>s.slots.concat(s.stands).find(p=>p.id===id);
function conserved(state){
  const current=state.slots.concat(state.stands);
  if(state.active?.picked_s!=null){
    assert.equal(state.held_load.cargo_id,state.active.cargo_id);
    current.push(state.held_load);
  }else assert.equal(state.held_load,null);
  let gross=0;
  for(const place of current){
    if(!place.cargo_id){
      for(const key of ["contents","net_mass_kg","pallet_mass_kg","gross_mass_kg"])assert.equal(place[key],null);
      continue;
    }
    const item=catalog.cartons.find(c=>c.cargo_id===place.cargo_id);
    assert.equal(place.contents,item.contents);assert.equal(place.net_mass_kg,item.net_mass_kg);
    assert.equal(place.pallet_mass_kg,catalog.pallet_mass_kg);
    assert.equal(place.gross_mass_kg,Math.round(10*(item.net_mass_kg+catalog.pallet_mass_kg))/10);
    gross+=Math.round(place.gross_mass_kg*10);
  }
  assert.equal(gross,catalog.cartons.reduce((sum,item)=>sum+Math.round((item.net_mass_kg+catalog.pallet_mass_kg)*10),0));
  assert.deepEqual(current.map(p=>p.cargo_id).filter(Boolean).sort().join("/"),[...plan.conditions].sort().join("/"));
}
function complete(unit,from,to){
  const r=desk.submit(unit,from,to);assert.ok(r.ok,r.reason);desk.update(r.duration_s+.25);
  const s=desk.snapshot();conserved(s);assert.equal(s.jobs.at(-1).status,"completed");
  return s;
}
const initial=desk.snapshot();
assert.equal(initial.slots.length,30);assert.equal(initial.stands.length,2);
assert.equal(initial.reference_load.gross_mass_kg,plan.carton_mass_kg+plan.pallet_mass_kg);
assert.equal(initial.catalog_id,catalog.catalog_id);assert.equal(new Set(initial.slots.map(p=>p.net_mass_kg)).size,30);
assert.equal(Math.min(...catalog.cartons.map(s=>s.net_mass_kg)),3);
assert.equal(find(initial,"F-N2-L3-B5").gross_mass_kg,16);
assert.ok(!Object.hasOwn(initial,"gross_mass_kg"));
assert.ok(initial.stands.every(p=>p.cargo_id===null));
for(const slot of initial.slots){
  const stock=survey.slots.find(i=>i.id===slot.id);
  assert.equal(slot.cargo_id,stock.id);assert.equal(slot.reserved_by,null);
  assert.equal(slot.support_top_m,plan.beam_centers_z_m[slot.level-1]+plan.board_offset_from_beam_m+plan.board_thickness_m/2);
  assert.ok(Math.abs(slot.cargo_center_xyz_m[2]-(slot.height_m+plan.runner_height_m+plan.deck_thickness_m+stock.size_m[2]/2))<1e-12);
  for(const stand of initial.stands){
    const preview=desk.preview(reach,slot.id,stand.id);
    assert.ok(preview.ok);assert.equal(preview.cargo_id,slot.cargo_id);
    assert.equal(preview.net_mass_kg,slot.net_mass_kg);assert.equal(preview.mass_kg,slot.gross_mass_kg);
    assert.equal(preview.loaded_raise_mps,Math.min(plan.mast_slew_mps,catalog.handling_policy.loaded_raise_power_w/
      ((preview.gross_mass_kg+plan.fork_mass_kg)*plan.gravity_mps2)));
  }
}
conserved(initial);
assert.equal(desk.preview("forklift",first,s1).code,"vehicle");
assert.equal(desk.preview(reach,"F-N2-L4-B1",s1).code,"address");
assert.equal(desk.preview(reach,first,upper).code,"occupied");
assert.equal(desk.preview(reach,first,first).code,"address");
assert.equal(desk.preview(reach,s1,s2).code,"handling");
assert.equal(desk.preview(reach,s1,first).code,"empty");
assert.equal(desk.preview(reach,s1,first).gross_mass_kg,null);

assert.ok(initial.vehicle_xy_m.every(Number.isFinite)&&Number.isFinite(initial.mast_m));
const notifications=[];
const unsubscribe=desk.subscribe(s=>notifications.push(s.revision));
const firstOrder=desk.submit(reach,first,s1);assert.ok(firstOrder.ok);
assert.equal(desk.preview(reach,first,s1).code,"reserved");
assert.equal(desk.preview(reach,pickOther,s2).code,"busy");
assert.equal(desk.submit(reach,first,s2).ok,false);
assert.equal(desk.snapshot().jobs.length,1);
const originalRevision=desk.revision;desk.update(0);assert.equal(desk.revision,originalRevision);
desk.update(.5);
const midway=desk.snapshot();
assert.notEqual(midway.vehicle_xy_m.join(","),initial.vehicle_xy_m.join(","));
assert.ok(desk.cancel(firstOrder.job_id).ok);
let s=desk.snapshot();assert.equal(s.jobs[0].cancelled_s,.5);assert.equal(s.jobs[0].completed_s,null);
assert.equal(midway.vehicle_xy_m.join(","),s.vehicle_xy_m.join(","));assert.equal(midway.mast_m,s.mast_m);
assert.equal(find(s,first).cargo_id,first);assert.equal(find(s,s1).reserved_by,null);conserved(s);
assert.equal(desk.cancel(firstOrder.job_id).ok,false);
assert.throws(()=>desk.update(-1));assert.throws(()=>desk.update(Infinity));

const transfer=desk.submit(reach,upper,s1);assert.ok(transfer.ok);
const asStarted=desk.snapshot();
assert.equal(midway.vehicle_xy_m.join(","),asStarted.vehicle_xy_m.join(","));assert.equal(midway.mast_m,asStarted.mast_m);
assert.equal(asStarted.active.completed_s,null);assert.equal(asStarted.active.picked_s,null);
assert.equal(asStarted.active.vehicle_id,reach);assert.equal(asStarted.active.operation,"pick");
assert.equal(find(asStarted,s1).cargo_id,null);assert.equal(find(asStarted,upper).reserved_by,transfer.job_id);
let previous,sideways=0,highCreep=0,loadedRises=0,lastTruck=asStarted.vehicle_xy_m,lastMast=asStarted.mast_m;
const creepLimit=plan.speed_cap_mps*catalog.handling_policy.elevated_speed_fraction;
for(let i=0;i<10000&&desk.busy;i++){
  desk.update(.05);s=desk.snapshot();
  const dx=s.vehicle_xy_m[0]-lastTruck[0],dy=s.vehicle_xy_m[1]-lastTruck[1],dz=s.mast_m-lastMast;
  assert.ok(Math.hypot(dx,dy)<=.05*plan.speed_cap_mps+1e-8);
  if(Math.min(s.mast_m,lastMast)>plan.travel_mast_m+.001){
    assert.ok(Math.abs(dx)<1e-9);assert.ok(Math.abs(dy)<=.05*creepLimit+1e-8);
    if(s.held_load && Math.abs(dy)>.002)highCreep++;
  }
  if(s.held_load&&dz>1e-8){
    assert.ok(dz<=.05*s.active.loaded_raise_mps+1e-8);
    if(Math.abs(dz-.05*s.active.loaded_raise_mps)<1e-8)loadedRises++;
  }
  assert.ok(Math.abs(s.mast_m-lastMast)<=.05*plan.mast_slew_mps+1e-8);
  assert.ok(s.mast_m>=0&&s.mast_m<=plan.maximum_mast_travel_m);
  lastTruck=s.vehicle_xy_m;lastMast=s.mast_m;
  if(i%30===0)conserved(s);
  if(!s.active)break;
  const job=s.active, pos=job.cargo_center_xyz_m;
  if(previous&&Math.abs(previous[0]-pos[0])>.001){
    assert.ok(pos[1]+find(s,upper).size_m[1]/2<plan.rack_front_y_m);
    // The cross-bay segment is outside the rack and below the upper shelf.
    assert.ok(pos[2]<1.1);sideways++;
  }
  previous=pos;
  if(job.picked_s!==null){
    assert.equal(find(s,upper).cargo_id,null);assert.equal(find(s,s1).cargo_id,null);
    assert.equal(desk.cancel(job.id).code,"aboard");
  }
}
assert.ok(!desk.busy&&sideways>50&&highCreep>20&&loadedRises>3);s=desk.snapshot();conserved(s);
assert.equal(find(s,s1).cargo_id,upper);assert.equal(find(s,upper).cargo_id,null);
assert.equal(s.jobs.at(-1).completed_s,s.jobs.at(-1).eta_s);
assert.equal(s.completed,1);
assert.equal(desk.preview(reach,s1,first).code,"occupied");
assert.equal(desk.preview(reach,s1,first).gross_mass_kg,find(s,s1).gross_mass_kg);
assert.equal(desk.preview(reach,upper,s2).code,"empty");
s=complete(reach,first,s2);
assert.equal(find(s,s2).cargo_id,first);
s=complete(reach,s1,first);
assert.equal(s.jobs.at(-1).operation,"putaway");assert.equal(find(s,s1).cargo_id,null);
assert.equal(find(s,first).cargo_id,upper);
const tall=survey.slots.find(p=>p.id===upper);
assert.equal(find(s,first).cargo_size_m[2],tall.size_m[2]);
assert.ok(Math.abs(find(s,first).cargo_center_xyz_m[2]-(find(s,first).height_m+plan.runner_height_m+plan.deck_thickness_m+tall.size_m[2]/2))<1e-12);
s=complete(reach,s2,upper);
assert.equal(find(s,upper).cargo_id,first);assert.equal(s.completed,4);
assert.ok(s.jobs.every(j=>j.scope==="browser workcell"));
// Free a high bay, then relocate from another rack. The lateral stroke is only
// permitted with the loaded mast down and clear of both rack fronts.
s=complete(reach,upper,s1);
const relocation=desk.submit(reach,first,upper);
assert.ok(relocation.ok,relocation.reason);assert.equal(relocation.operation,"relocate");
let previousPose=desk.snapshot(),lateralTravel=0;
while(desk.busy){
  desk.update(.1);const pose=desk.snapshot();
  const dx=Math.abs(pose.vehicle_xy_m[0]-previousPose.vehicle_xy_m[0]);
  if(pose.held_load && dx>0.00001){
    assert.ok(pose.mast_m<=plan.travel_mast_m+.1*plan.mast_slew_mps);
    assert.ok(pose.active.cargo_center_xyz_m[1]+find(initial,first).size_m[1]/2<plan.rack_front_y_m);
    lateralTravel+=dx;
  }
  previousPose=pose;
}
s=desk.snapshot();conserved(s);assert.ok(lateralTravel>1);
assert.equal(find(s,upper).cargo_id,upper);assert.equal(find(s,first).cargo_id,null);
for(const job of s.jobs){
  const row=catalog.cartons.find(c=>c.cargo_id===job.cargo_id);
  assert.equal(job.net_mass_kg,row.net_mass_kg);assert.equal(job.pallet_mass_kg,catalog.pallet_mass_kg);
  assert.equal(job.gross_mass_kg,job.mass_kg);assert.ok(Math.abs(job.gross_mass_kg-row.net_mass_kg-job.pallet_mass_kg)<1e-9);
}
assert.ok(notifications.length>2);unsubscribe();

const old=desk.submit(reach,upper,s2);desk.update(4);desk.reset();
assert.equal(desk.snapshot().jobs.length,0);assert.equal(desk.snapshot().time_s,0);
assert.equal(find(desk.snapshot(),first).cargo_id,first);assert.ok(!desk.busy);
const resetOrder=desk.submit(reach,upper,s1);assert.notEqual(resetOrder.job_id,old.job_id);
assert.equal(desk.cancel(old.job_id).ok,false);
desk.update(resetOrder.duration_s+250);s=desk.snapshot();conserved(s);
assert.equal(s.jobs[0].completed_s,resetOrder.duration_s);assert.ok(s.jobs[0].completed_s<s.time_s);
assert.ok(s.jobs[0].picked_s>0&&s.jobs[0].picked_s<s.jobs[0].completed_s);
const bounded=create(survey.slots,{...plan,maximum_mast_travel_m:1},catalog);
assert.equal(bounded.preview(reach,upper,s1).code,"clearance");
assert.ok(bounded.preview(reach,first,s1).ok);
// Change only the declared mass at a fixed cell, keeping path and geometry identical.
const top="F-N2-L3-B5", heavyDesk=create(survey.slots,plan,catalog), lightManifest=structuredClone(catalog);
lightManifest.cartons.find(c=>c.cargo_id===top).net_mass_kg=3;
const lightDesk=create(survey.slots,plan,lightManifest);
const heavy=heavyDesk.preview(reach,top,s1),light=lightDesk.preview(reach,top,s1);
assert.ok(heavy.loaded_raise_mps<light.loaded_raise_mps && heavy.duration_s>light.duration_s);
const invalid=edit=>{const c=structuredClone(catalog);edit(c);assert.throws(()=>create(survey.slots,plan,c));};
invalid(c=>c.cartons.pop());invalid(c=>c.cartons[1].cargo_id=c.cartons[0].cargo_id);
invalid(c=>c.cartons[0].net_mass_kg=12.1);invalid(c=>c.cartons[0].net_mass_kg=3.01);
invalid(c=>c.cartons[0].net_mass_kg=NaN);invalid(c=>c.pallet_mass_kg=5);
invalid(c=>c.handling_policy.elevated_speed_fraction=2);
console.log("PASS 30 surveyed cartons with unique declared masses, 60 eligible pickups, identified loads conserved during swaps, reservations, cancellation, held-load raise rate and straight elevated crawl");
console.log("Upper-bay comparison at the same address and geometry",JSON.stringify({light,heavy,creepLimit}));
