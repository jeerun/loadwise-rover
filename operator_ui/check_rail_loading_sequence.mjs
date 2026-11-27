// Independent, CPU-only geometry and state checks for the local West loading study.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import vm from "node:vm";

const read = name => readFile(name,"utf8");
const json = async name => JSON.parse(await read(name));
const [rail, feeder, berth, sdf, script] = await Promise.all([
  json("sim/square_rail.json"),json("sim/ground_freight.json"),
  json("results/endurance-v2/freight-berth/native/trial.json"),
  read("results/endurance-v2/freight-berth/native/world.sdf"),read("operator_ui/static/rail_loading_sequence.js")
]);
const {create,layout} = vm.runInNewContext(script+"\n({create:createRailLoadingSequence,layout:railLoadingLayout})");
const inputs={rail,feeder,berth}, g=layout(inputs), machine=create(inputs);
const near = (a,b,tol=1e-8) => assert.ok(Math.abs(a-b)<tol,`Expected ${a} ≈ ${b}`);
const plain=value=>JSON.parse(JSON.stringify(value));
const liftModel=sdf.match(/<model name="lift">([\s\S]*?)<\/model>/)[1];
const link=(name,property)=>liftModel.split('<link name="'+name+'">')[1].split("</link>")[0]
  .match(new RegExp("<"+property+">([^<]+)</"+property+">"))[1].split(/\s+/).map(Number);
assert.deepEqual(plain(g.lift_size_xy_m),link("deck","size").slice(0,2));
near(g.pusher_length_m,link("pusher","size")[0]);near(g.pusher_offset_x_m,link("pusher","pose")[0]);
near(g.deck_gap_m,.010);near(g.pusher_takeup_m,.015);near(g.slots[2].x_m-g.slots[0].x_m,2.68);
const west=rail.stations[0];
for(const bogie of rail.car.bogie_center_offsets_x_m)for(const axle of rail.car.axle_offsets_x_m){
  const x=west.x_m+bogie+axle;assert.ok(x>=rail.track.x_m[0] && x<=rail.track.x_m[1]);
}
assert.ok(west.x_m-2.68+Math.min(...rail.car.bogie_center_offsets_x_m)+Math.min(...rail.car.axle_offsets_x_m)<rail.track.x_m[0]);
const orders=[{slot_id:"P2",unit_id:"centre",mass_kg:60},{slot_id:"P3",unit_id:"far",mass_kg:120},
  {slot_id:"P1",unit_id:"near",mass_kg:25}];
const cartons=create({...inputs,board_top_m:.14});
const dimensions=[.45,.38,.32], carton={...orders[2],height_m:.46,cargo_size_m:dimensions};
for(const invalid of [[1.21,.38,.32],[.45,.81,.32],[.45,.38,.31],[.45,NaN,.32]])
  assert.throws(()=>cartons.start([{...carton,cargo_size_m:invalid}]));
cartons.start([carton]);dimensions[0]=9;
assert.deepEqual(plain(cartons.snapshot().pallets[0].cargo_size_m),[.45,.38,.32]);
for(const invalid of [[],[orders[0],orders[0]],[{...orders[0],slot_id:"P7"}],
  [{...orders[0],unit_id:""}],[{...orders[0],mass_kg:121}],[{...orders[0],mass_kg:0}],
  [{...orders[0],mass_kg:NaN}],[{...orders[0],pallet_interface:"flat-floor"}],
  [{...orders[0],size_xy_m:[.60,.80]}],[{...orders[0],height_m:1.1}]]) assert.throws(()=>machine.start(invalid));
for(const guards of [{parked:false},{deck_locked:false},{at_berth:"east"},{empty_deck:false}])
  assert.throws(()=>machine.start(orders,guards));
assert.equal(machine.snapshot().status,"idle");
machine.start(orders);
assert.throws(()=>machine.start(orders));assert.throws(()=>machine.advance(-1));assert.throws(()=>machine.advance(NaN));
machine.pause();assert.equal(machine.advance(10).elapsed_s,0);machine.resume();

const phases=new Set(), captures=[], dt=.025;
let previous=machine.snapshot(), minimumGap=Infinity, maxSpeed=0, maxAcceleration=0;
while(previous.status!=="complete"){
  const frame=machine.advance(dt);phases.add(frame.phase);
  near(frame.shuttle.x_m,west.x_m);near(frame.shuttle.y_m,west.y_m);
  assert.ok(frame.lift.top_m>=-1e-8&&frame.lift.top_m<=rail.car.deck_top_m+1e-8);
  assert.ok(frame.pusher.stroke_m>=-1e-8&&frame.pusher.stroke_m<=1.52500001);
  if(frame.lift.top_m>1e-7){
    assert.ok(frame.feeder.y_m+feeder.vehicle.length_m/2<berth.initial_xyz_m[1]-g.lift_size_xy_m[1]/2);
    near(frame.feeder.fork_top_m,feeder.vehicle.fork.lowered_top_m);
  }
  if(frame.pusher.stroke_m>1e-7)near(frame.lift.top_m,rail.car.deck_top_m);
  if(frame.roller_speed_mps>0)near(frame.pusher.stroke_m,0);
  maxSpeed=Math.max(maxSpeed,frame.roller_speed_mps);
  maxAcceleration=Math.max(maxAcceleration,Math.abs(frame.roller_speed_mps-previous.roller_speed_mps)/dt);
  if(frame.secured_count>previous.secured_count){
    near(frame.roller_speed_mps,0);
    const unit=frame.pallets.find(p=>p.secured&&!previous.pallets.find(q=>q.unit_id===p.unit_id).secured);
    captures.push(unit.slot_id);near(unit.x_m,west.x_m+rail.car.pallets.find(s=>s.id===unit.slot_id).offset_xy_m[0]);
  }
  for(const p of frame.pallets){
    const last=previous.pallets.find(a=>a.unit_id===p.unit_id);
    if(p.support==="upstream"){assert.equal(p.x_m,null);continue;}
    if(last.x_m!==null)
      assert.ok(Math.hypot(p.x_m-last.x_m,p.y_m-last.y_m,p.bottom_m-last.bottom_m)<=.56*dt);
    if(last.secured){near(p.x_m,last.x_m);near(p.y_m,last.y_m);near(p.bottom_m,last.bottom_m);}
    if(p.support==="feeder"){
      near(p.bottom_m+feeder.load.entry_top_m,frame.feeder.fork_top_m);
      near(p.y_m,frame.feeder.y_m+feeder.load.offset_xy_m[0]);
    }
    if(p.support==="lift")near(p.bottom_m,frame.lift.top_m);
    if(p.support==="deck"||p.support==="rollers"||p.support==="transfer")near(p.bottom_m,rail.car.deck_top_m);
  }
  const onDeck=frame.pallets.filter(p=>p.x_m!==null && p.bottom_m===rail.car.deck_top_m).sort((a,b)=>a.x_m-b.x_m);
  for(let j=1;j<onDeck.length;j++){
    const a=onDeck[j-1],b=onDeck[j];minimumGap=Math.min(minimumGap,b.x_m-a.x_m-(a.size_xy_m[0]+b.size_xy_m[0])/2);
  }
  previous=frame;
}
const last=previous;assert.deepEqual(captures,["P3","P2","P1"]);near(minimumGap,.14);
near(maxSpeed,.30);near(maxAcceleration,.25);assert.equal(last.secured_mass_kg,205);
assert.equal(last.remaining_capacity_kg,155);assert.equal(last.phase,"complete");
assert.deepEqual([...phases],["pick_up","approach","set_down","withdraw","raise_lift","feed","retract_pusher",
  "index_deck","capture","lower_lift","complete"]);
assert.equal(machine.advance(100).elapsed_s,last.duration_s);machine.reset();machine.start(orders);
assert.deepEqual(plain(machine.advance(1e6)),plain(last));
machine.reset();machine.reset();machine.start([{...orders[2],mass_kg:120}]);const one=machine.advance(1e6);
assert.ok(one.duration_s<last.duration_s/2);assert.equal(one.secured_count,1);
machine.reset();machine.start(orders.map(item=>({...item,mass_kg:120})));
assert.equal(machine.advance(1e6).remaining_capacity_kg,0);
console.log(`PASS West PT1 → RT1 browser study: ${captures.join(" → ")}, ${last.duration_s.toFixed(2)} s model time, ${minimumGap.toFixed(3)} m minimum gap, roller ${maxSpeed.toFixed(2)} m/s, ${maxAcceleration.toFixed(2)} m/s². Mixed 205 kg and full 360 kg checked.`);
