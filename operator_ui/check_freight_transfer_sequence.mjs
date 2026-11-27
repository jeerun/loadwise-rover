// The browser has separate kinematic and native evidence. This gate exercises
// only the browser's surveyed floor motion, repack geometry, and inlet handoff.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import vm from "node:vm";

const read = path => readFile(path, "utf8");
const json = async path => JSON.parse(await read(path));
const [route, feeder, rail, berth, rackPlan, camera, machinery, transfer] = await Promise.all([
  json("sim/shipping_west_route.json"), json("sim/ground_freight.json"), json("sim/square_rail.json"),
  json("results/endurance-v2/freight-berth/native/trial.json"), json("results/endurance-v2/shipping-pallet-matrix/plan.json"),
  json("results/endurance-review/factory-square/shipping-stock-optics/camera.json"),
  read("operator_ui/static/rail_loading_sequence.js"), read("operator_ui/static/freight_transfer_sequence.js")
]);
const {motion, repack, center, create, stroke,traffic,layout}=vm.runInNewContext(machinery+"\n"+transfer+
  "\n({motion:freightRouteMotion,repack:freightRepackMotion,center:freightPalletCenter,create:createRailLoadingSequence,stroke:railLoadingStroke,traffic:freightTrafficReservation,layout:railLoadingLayout})");
const near=(a,b,eps=1e-7)=>assert.ok(Math.abs(a-b)<eps,`Expected ${a} ≈ ${b}`);
const samePosition=(a,b)=>a.forEach((v,i)=>near(v,b[i]));
const angle=(a,b)=>near(Math.atan2(Math.sin(a-b),Math.cos(a-b)),0);
const journeys=[];
for(const reverse of [false,true]){
  const m=motion(route,feeder.control,reverse), legs=reverse?[...route.legs].reverse():route.legs;
  const stops=[0];let t=0;
  for(const leg of legs){
    const profile=stroke(leg.end_s_m-leg.start_s_m,Math.min(leg.max_speed_mps,feeder.control.max_speed_mps),
      Math.min(feeder.control.acceleration_mps2,feeder.control.service_brake_mps2));
    const startStation=reverse?leg.end_s_m:leg.start_s_m,sign=(reverse?-1:1)*leg.gear;
    near(m.sample(t).station_m,startStation);near(m.sample(t).speed_m_s,0);
    for(let dt=.01;dt<profile.duration;dt+=.01){
      const p=m.sample(t+dt);assert.ok(sign*p.speed_m_s>=0 && Math.abs(p.speed_m_s)<=leg.max_speed_mps+1e-9);
      near(p.station_m,startStation+(reverse?-1:1)*profile.sample(dt).position);
    }
    t+=profile.duration;stops.push(t);
  }
  const start=reverse?route.west_pose:route.origin_pose,end=reverse?route.origin_pose:route.west_pose;
  samePosition(m.sample(0).pose.slice(0,2),start.slice(0,2));angle(m.sample(0).pose[2],start[2]);
  samePosition(m.sample(t).pose.slice(0,2),end.slice(0,2));angle(m.sample(t).pose[2],end[2]);
  near(m.sample(t).speed_m_s,0);near(t,m.duration);
  for(const seg of route.segments){
    const endPose=m.pose(seg.s_m+seg.length_m-1e-9);
    samePosition(endPose.slice(0,2),seg.end_pose.slice(0,2));angle(endPose[2],seg.end_pose[2]);
  }
  journeys.push({duration:m.duration,stops:stops.length-2});
}
const sdf=await read("results/endurance-v2/freight-berth/native/world.sdf");
const board=sdf.match(/<collision name="top_board"><pose>([^<]*)<\/pose><geometry><box><size>([^<]*)/);
const input={feeder,rail,berth,board_top_m:+board[1].split(" ")[2]+board[2].split(" ")[2]/2};
const carton={unit_id:"F-N1-L1-B1",slot_id:"P3",cargo_size_m:[.79,.68,.49],height_m:.63,mass_kg:23};
const original=camera.slots.find(s=>s.id===carton.unit_id);
const start=[...route.repack.stand_surface_xyz_m];
start[2]+=rackPlan.runner_height_m+rackPlan.deck_thickness_m+original.size_m[2]/2;
const target=center(route.origin_pose,feeder.vehicle.fork.lowered_top_m,input,carton);
samePosition(target.slice(0,2),route.repack.floor_pallet_xyz_m.slice(0,2));
const bench=repack(start,target,carton.cargo_size_m);
samePosition(bench.sample(0).xyz,start);samePosition(bench.sample(bench.duration).xyz,target);
near(bench.sample(0).turn,0);near(bench.sample(bench.duration).turn,1);
const arrival=center(route.west_pose,feeder.vehicle.fork.raised_top_m,input,carton);
const machine=create(input),frame=machine.start([carton],{feeder_arrives_loaded:true});
const unit=frame.pallets[0];assert.equal(frame.phase,"approach");
samePosition(arrival,[unit.x_m,unit.y_m,unit.bottom_m+input.board_top_m+carton.cargo_size_m[2]/2]);
const next={...carton,unit_id:"next",slot_id:"P2"};
assert.doesNotThrow(()=>create(input).start([next],{feeder_arrives_loaded:true,secured_pallets:[carton]}));
assert.throws(()=>create(input).start([carton],{feeder_arrives_loaded:true,secured_pallets:[next]}));
const site=await json("sim/factory_square.json"),assets=await json("sim/square_equipment.json");
const nodes=new Map(site.nodes.map(row=>[row.id,row.xy_m]));
const road=traffic(route,motion(route,feeder.control),feeder,layout(input));
const actors=[["CV1","carrier_f","outbound"],["CV2","carrier_f","infeed"],["FL1","forklift_d","pack"],
  ["FL2","forklift_d","store"],["SC1","scout_c","scout_bay"]].map(([id,asset,n])=>{
    const size=assets.equipment.find(row=>row.id===asset).envelope_m;
    return {id,xy:nodes.get(n),yaw:0,size,radius:Math.hypot(size[0],size[1])/2+.06,path:[]};
  });
assert.equal(road.blocker(actors),"","The ordinary five parked vehicles fit the surveyed link");
const b=actors[1],north=["infeed","hi_b","hi_d","pack"].map(id=>nodes.get(id)),south=["lo_d","lo_a","lo_c"].map(id=>nodes.get(id));
assert.equal(road.blocker([{...b,path:north}]),"");
assert.match(road.blocker([{...b,path:south}]),/CV2 has a conflicting route/);
assert.match(road.blocker([{...b,xy:nodes.get("lo_a")}]),/CV2 occupies/);
assert.equal(road.issue(south,b.radius),"");road.occupy();
assert.equal(road.issue(north,b.radius),"");assert.match(road.issue(south,b.radius),/reserved/);
road.park();assert.match(road.issue(south,b.radius),/parked/);
assert.equal(road.issue(["lo_d","lo_b"].map(id=>nodes.get(id)),b.radius),"");
road.clear();assert.equal(road.issue(south,b.radius),"");
console.log(`PASS PT1 browser: ${route.length_m.toFixed(3)} m each way, ${journeys[0].stops} complete gear stops, ${journeys[0].duration.toFixed(2)} / ${journeys[1].duration.toFixed(2)} s, repack ${bench.duration.toFixed(2)} s, matching West poses.`);
