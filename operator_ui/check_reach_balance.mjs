// Run the very same equilibrium and archive reader as the hosted inspection.
// node operator_ui/check_reach_balance.mjs python [--check | path/to/balance.json]
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash,webcrypto} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import vm from "node:vm";
import {gzipSync,gunzipSync} from "node:zlib";

const python=process.argv[2]||"python", output=process.argv[3];
const cwd=fileURLToPath(new URL("..",import.meta.url));
const source=path=>readFile(new URL("../"+path,import.meta.url),"utf8");
const sha=b=>createHash("sha256").update(b).digest("hex");
const config=JSON.parse(execFileSync(python,["-B","-c",`
import json
from operator_ui.rack_carrier_edition import models, balance
from operator_ui.reach_balance import spec, recordings
from hashlib import sha256
m=spec()
print(json.dumps(dict(rig=m, historySet=recordings(m), bundle=sha256(balance()).hexdigest(),
                      inventory=models()["inventory"])))`],{cwd,encoding:"utf8"}));
const {rig,historySet}=config, {donor}=rig;
const page=await source("submission/Fleet-Orders.html");
const plan=JSON.parse(page.match(/id="rackSlotPlan"[^>]*>(.*?)<\/script>/s)[1]);
const stock=JSON.parse(await source(plan.stock_record)).slots;
const catalog=JSON.parse(await source("sim/shipping_f_cartons.json"));
const rack=vm.runInNewContext(config.inventory+"\ncreateRackSlotOrders",{structuredClone})(stock,plan,catalog);
const actual=rack.snapshot().slots;
const root="results/endurance-v2/shipping-pallet-matrix/";
const archived=JSON.parse(await source(root+"mechanics.json"));
const eq=await source("operator_ui/static/rack_carrier_balance.js");
const recording=await source("operator_ui/static/rack_carrier_recording.js");
const evaluate=vm.runInNewContext(eq+"\nreachEquilibrium");
const near=(a,b,d=1e-9)=>assert.ok(Math.abs(a-b)<d,a+" differs from "+b);
assert.equal(archived.cases.length,30);
assert.equal(actual.length,30);
assert.equal(donor.maskCount,369);assert.equal(donor.samples,369);
const select=id=>actual.find(c=>c.id===id);
const report={schema:"loadwise-reach-balance/1",model:rig.model,world:rig.world,bundle_sha256:config.bundle,
  scope:"Level, centered longitudinal estimates for the browser inventory. Recorded turns concern the single 12 kg donor only.",
  donor,truck_kg:rig.frame[0],ballast_kg:rig.ballast[0],brake_n:rig.brake,slots:[],recordings:{}};
for(const r of archived.cases){
  const item=select(r.slot),ref={...item,net_mass_kg:donor.net,gross_mass_kg:donor.net+rig.pallet};
  assert.equal(item.cargo_id,item.id);
  const height=item.height_m+rig.lift, off=rig.ballast;
  near(height,r.max_carry_mast_m);
  const pickup=evaluate(rig,ref,height,true,true,0);
  near(pickup.x,r.loaded_com_m[0]);near(pickup.z,r.loaded_com_m[2]);near(pickup.mass,r.loaded_mass_kg);
  near(pickup.staticGap*rig.gravity/pickup.z,r.forward_rear_lateral_tip_acceleration_mps2[0]);
  near(rig.brake/pickup.mass,r.braking_acceleration_bound_mps2);
  const front=r.support_centers_m[0][0];
  // Independent reference: start from the archived 12 kg assembly. Exchange
  // just the carton, counterweight and the height-dependent first moment.
  for(const present of [true,false])for(const loaded of [true,false])
    for(const stroke of [height,rig.travel])for(const force of [0,rig.brake]){
      const m=loaded?item.net_mass_kg:0, removed=present?0:off[0];
      const adjust=m-donor.net-(loaded?0:rig.pallet);
      const finalMass=r.loaded_mass_kg+adjust-removed;
      const mx=r.loaded_mass_kg*r.loaded_com_m[0]+adjust*rig.reach-removed*off[1];
      const h=height-rig.pocket;
      const mz=r.loaded_mass_kg*r.loaded_com_m[2]+(m-donor.net)*(h+rig.stackBase+item.cargo_size_m[2]/2)
        -(loaded?0:rig.pallet*(h+rig.palletZ))-removed*off[3]+
        (rig.fork[0]+m+(loaded?rig.pallet:0))*(stroke-height);
      const moment=(front*finalMass-mx)*rig.gravity-mz*force/finalMass;
      const v=evaluate(rig,item,stroke,loaded,present,force);
      near(v.mass,finalMass);near(v.z,mz/finalMass);near(v.x,mx/finalMass);
      near(v.moment,moment);near(v.gap,moment/(finalMass*rig.gravity));
      assert.equal(v.supported,moment>0);
    }
  const model=(z,b,f)=>evaluate(rig,item,z,true,b,f);
  const raised=model(height,true,0),low=model(rig.travel,true,0);
  near(raised.staticGap,low.staticGap);
  assert.ok(raised.z+1e-12>=low.z&&model(height,true,rig.brake).gap>0);
  const mm=v=>Number((v*1000).toFixed(6));
  report.slots.push({id:r.slot,net_kg:item.net_mass_kg,loaded_kg:raised.mass,stroke_m:height,
    cg_pickup_mm:mm(raised.z),cg_travel_mm:mm(low.z),static_margin_mm:mm(raised.gap),
    without_ballast_mm:mm(model(height,false,0).gap),brake_pickup_mm:mm(model(height,true,rig.brake).gap),
    brake_travel_mm:mm(model(rig.travel,true,rig.brake).gap)});
}
const top=report.slots.find(s=>s.id===donor.id);
assert.equal(top.net_kg,donor.net);
near(top.cg_pickup_mm,1074.585);near(top.cg_travel_mm,553.185);
near(top.static_margin_mm,222.235);near(top.without_ballast_mm,-61.855769);
near(top.brake_pickup_mm,3.081,.001);near(top.brake_travel_mm,109.417,.001);
assert.equal(new Set(report.slots.map(s=>s.id)).size,30);
const badBox=select(donor.id);
for(const err of [{net_mass_kg:NaN},{net_mass_kg:0},{gross_mass_kg:null},{cargo_size_m:[1,2,-1]}])
  assert.throws(()=>evaluate(rig,{...badBox,...err},1,true,true,0),/declared carton/);
for(const [z,f] of [[-1,0],[rig.limit+.0001,0],[NaN,0],[0,-1],[0,201],[0,NaN]])
  assert.throws(()=>evaluate(rig,badBox,z,true,true,f),/bounded brake/);

// Use the browser's gzip and SHA path. Further negative cases deliberately
// recalculate only the test digest to exercise identity and clock guards.
const bytes=new Map();
for(const [key,run] of Object.entries(historySet.runs)){
  for(const name of Object.keys(run.files)){
    const path="../results/endurance-v2/shipping-loaded-turn/"+key+"/"+name;
    bytes.set(path,await readFile(new URL(path,import.meta.url)));
  }
}
function reader(manifest=historySet,files=bytes){
  return vm.runInNewContext(recording+"\nreadBalanceTurn",{rig,historySet:manifest,crypto:webcrypto,
    fetch:async file=>files.has(file)?new Response(files.get(file)):new Response("",{status:404}),
    Blob,Response,TextDecoder,DecompressionStream});
}
const load=reader();
const runs={};
for(const [key,meta] of Object.entries(historySet.runs)){
  const run=runs[key]=await load(key);
  const {values,index}=run;
  assert.equal(values.length,1650);
  const mid=values[index(meta.peakTime)];
  near(mid.gap,meta.peak,1e-6);
  for(const sample of values){
    assert.equal(sample.clearance.length,4);
    for(const [j,tire] of ["fl","fr","rl","rr"].entries()){
      const axle=run.order.indexOf("wheel_"+tire);
      near(sample.clearance[j],1000*(sample.poses.rover[axle][2]-meta.floor-rig.radius));
    }
    // Project onto the truck's own lift axis. The base can pitch and roll.
    const base=sample.poses.rover[run.order.indexOf("base")],fork=sample.poses.rover[run.order.indexOf("fork")];
    const [x,y,z,w]=base.slice(3);
    const axis=[2*(x*z+w*y),2*(y*z-w*x),1-2*(x*x+y*y)];
    near(sample.stroke,axis.reduce((total,n,i)=>total+n*(fork[i]-base[i]),0),.000002);
  }
  report.recordings[key]={run:meta.id,world:meta.world,files:meta.files,samples:values.length,
    peak_mm:meta.peak,peak_s:mid.t,peak_seq:mid.seq,above_reference_samples:meta.count};
}
const high=runs["direct-high"], low=runs["direct-low"], qnx=runs["native-high"];
const match=vm.runInNewContext(recording+"\nmatchedStops");
assert.equal(match(high,low),low);
// A rigid assembly moving through the world must have zero apparent slip.
const local=vm.runInNewContext(recording+"\nrelativeLoad");
for(const [x,y,z,theta] of [[12,-5,.41,.7],[-.15,9,2.25,-2.8]]){
  const coords=local([x,y,z,0,0,Math.sin(theta/2),Math.cos(theta/2)],
    [x+.4*Math.cos(theta)-.02*Math.sin(theta),y+.4*Math.sin(theta)+.02*Math.cos(theta),z+.6]);
  near(coords[0],.4,1e-10);near(coords[1],.02,1e-10);
}
const channels={};
for(const [key,seq] of [["pallet",278],["box",317],["roll",291]]){
  const samples=[high,low].map(run=>run.values.slice(run.index(1.5),run.index(7)+1).map(row=>row[key]));
  const maximum=Math.max(...samples.flat());
  const format=n=>n.toFixed(3)+(key==="roll"?"°":" mm");
  assert.equal(75+samples[0].findIndex((v,j)=>Math.max(v,samples[1][j])===maximum),seq);
  if(key!=="roll") for(const values of samples)assert.equal(values[0],0);
  channels[key]={peak:seq,maximum:format(maximum),points_per_run:samples[0].length,
    at_peak:samples.map(v=>format(v[seq-75])),at_change:samples.map(v=>format(v[289-75]))};
}
assert.equal(channels.pallet.maximum,"4.540 mm");
assert.equal(channels.box.maximum,"0.115 mm");
assert.equal(channels.roll.maximum,"0.218°");
for(const invalid of [qnx,high,runs["direct-high-fine"],{...low,meta:{...low.meta,id:high.meta.id}},
  {...low,meta:{...low.meta,stop:low.meta.stop+.02}},{...low,values:low.values.slice(1)}]){
  assert.throws(()=>match(high,invalid),/request schedule/);
}
for(const change of [{t:5.8},{seq:290},{reason:"ADMIT"},{curvature:.78},{request:.65}]){
  const values=[...low.values];
  values[288]={...values[288],...change};
  assert.throws(()=>match(high,{...low,values}),/request schedule/);
}
const spike=high.values[high.index(5.78)];
assert.equal(spike.seq,289);
near(spike.gap,2.306002,.000001);
assert.equal(spike.reason,"HOST_STOP");
assert.equal(low.values[low.index(spike.t)].t,spike.t);
assert.ok(low.meta.peak<.032&&qnx.meta.peak<.032);
near(runs["direct-high-fine"].meta.peak,2.102933,1e-5);
assert.equal(high.meta.count,2);
const wait=qnx.values[qnx.index(1.50)],allow=qnx.values[qnx.index(13.72)];
assert.equal(wait.seq,75);assert.equal(wait.reason,"SET_TRAVEL_HEIGHT");
near(wait.request,.65);near(wait.approved,0);
assert.equal(allow.seq,686);assert.equal(allow.reason,"ADMIT");
near(allow.approved,.65);assert.ok(allow.stroke<=rig.travel);
assert.ok(qnx.values.slice(wait.seq-1,allow.seq-1).every(s=>s.approved===0));
assert.ok(qnx.values[qnx.index(15.08)].speed>.63);
report.hold={time_s:wait.t,reply:wait.wire.command};
report.admit={time_s:allow.t,reply:allow.wire.command};
await assert.rejects(load("constructor"),/Unknown comparison/);
const key="native-high", path="../results/endurance-v2/shipping-loaded-turn/"+key+"/";
for(const [file,change,reason] of [
  ["wire.json.gz",null,/Missing turn/],
  ["trace.csv",()=>Buffer.from("foreign"),/digest differs/],
  ["poses.json.gz",obj=>{obj.run_id=low.meta.id;},/record differs/],
  ["poses.json.gz",obj=>{obj.frames[74].time_s+=.02;},/record differs/],
  ["poses.json.gz",obj=>{obj.frames[74].poses.rover[0].splice(3,4,0,0,0,0);},/record differs/],
  ["wire.json.gz",arr=>{arr[74].command=arr[685].command;},/record differs/],
  ["wire.json.gz",arr=>{arr[685].request=arr[685].request.replace(qnx.meta.world,low.meta.world);},/record differs/],
  ["wire.json.gz",arr=>{arr[685].command=arr[685].command.replace("ADMIT","SET_TRAVEL_HEIGHT");},/record differs/]
]){
  const files=new Map(bytes), manifest=structuredClone(historySet);
  const name=path+file;
  if(!change)files.delete(name);
  else if(file.endsWith("csv"))files.set(name,change());
  else{
    const data=JSON.parse(gunzipSync(files.get(name)));
    change(data);
    files.set(name,gzipSync(JSON.stringify(data)));
    manifest.runs[key].files[file]=sha(files.get(name));
  }
  await assert.rejects(reader(manifest,files)(key),reason);
}
if(output==="--check"){
  const evidence="../results/web-sweep/reach-balance/";
  const read=async file=>JSON.parse(await readFile(new URL(evidence+file,import.meta.url)));
  // The UI changed between releases. Match every recording, estimate and
  // command against every edition and require each original display digest.
  assert.deepEqual(report,await read("entry/analysis.json"));
  const archived={
    "":"c9018401dfccf22ee897230dd8d4705853d5cf082caaff00ebb7ce34ddc984f5",
    "paired/":"9203fca84478d67f6c2e51acaffc9ffe3b6316af7639dca5c9d7b86403c01cdc",
    "channels/":"877f96bdd3ff313efdecc77d28677b10a073f4b153754f2b2ef6c4106f54a456",
    "axles/":"cc7f93d8493da039071e0aa8f85c82ea09e4f0002a0e18c0e473dfa2c9f31c98"
  };
  for(const [folder,digest] of Object.entries(archived)){
    assert.deepEqual({...report,bundle_sha256:digest},await read(folder+"analysis.json"),
      folder+"control records, analytic results or presentation changed");
  }
  const test=await read("host-controller.json"),host=await read("host-replay.json");
  assert.equal(test.authority.mode,"HOST");
  assert.equal(test.authority.world_sha256,qnx.meta.world);
  assert.equal(host.length,2);
  for (const height of ["low","high"]){
    const dir=path.replace("native-high","native-"+height);
    const record=JSON.parse(await readFile(new URL(dir+"trial.json",import.meta.url)));
    const session=await readFile(new URL(dir+"native.json",import.meta.url));
    assert.equal(sha(session),record.files["native.json"]);
    const native=host.find(r=>r.run===record.run_id);
    assert.equal(native.guest_elf_sha256,JSON.parse(session).guest_elf_sha256);
    assert.equal(native.world_sha256,record.world_sha256);
    assert.equal(native.samples,record.samples);
    assert.equal(native.largest_height_difference_m,0);
  }
  await visit("paired",archived["paired/"]);
  await visit("channels",archived["channels/"]);
  async function visit(folder,bundle){
    const current=folder==="channels";
    const from=path=>read(folder+"/"+path);
    const check=await from("manifest-check.json"),delivery=await from("delivery.json");
    assert.equal(check.status,"PASS");
    assert.equal(check.served_manifest_sha256,check.staged_manifest_sha256);
    assert.equal(delivery.unit_id,donor.id);
    assert.equal(delivery.owner,"West receiving");
    assert.equal(delivery.withdrawal.model,report.model);
    assert.equal(delivery.withdrawal.loaded_kg,top.loaded_kg);
    near(delivery.withdrawal.front_margin_at_start_m,.210181511);
    const images={"1440x900":{paired:"two-stops",tires:"rear-tires"},"390x844":{paired:"portrait"},"320x568":{tires:"narrow"}};
    if(current){
      Object.assign(images["1440x900"],{pallet:"pallet",box:"carton",roll:"roll"});
      images["390x844"].pallet="pallet-phone";
      images["320x568"].pallet="narrow-pallet";
      images["844x390"]={roll:"rotated-roll"};
    }
    for(const [engine,dim] of [["chromium","1440x900"],["chromium","1366x768"],["webkit","390x844"],
                              ["webkit","320x568"],["webkit","844x390"]]){
      const r=await from(dim+".json");
      assert.ok(r.pass && !r.errors.length && r.corrupt_archive_rejected);
      assert.equal(r.engine,engine);assert.equal(r.width+"x"+r.height,dim);
      assert.equal(r.bundle_sha256,bundle);assert.equal(r.manifest,check.served_manifest_sha256);
      if(current)assert.deepEqual(r.channels,channels);
      if(current&&["1440x900","390x844"].includes(dim))
        assert.deepEqual(r.held_channels,{phase:"extract",owner:"F-RT",stamp:r.events[0].seconds});
      assert.deepEqual(r.withdrawal,delivery.withdrawal);
      assert.deepEqual(r.events.map(v=>v.owner),["F-RT","PT1","PT1"]);
      assert.deepEqual(r.events.map(v=>v.loaded),[true,false,false]);
      assert.ok(r.poses.length>=10);
      assert.ok(r.corrupt_pair_rejected && r.stale_pair_cancelled && r.play_to_peak);
      assert.deepEqual(r.pairs.map(x=>x.seq),[289,289,275,277,289,289,289,289]);
      for(const [n,{seq,time,states,insets,zoom,points}] of r.pairs.entries()){
        assert.equal(points,276);
        assert.equal(zoom,n>=1&&n<=4);
        assert.equal(insets,zoom||engine==="chromium"?2:0);
        assert.equal(states.length,2);
        for(const [j,trial] of [high,low].entries()){
          const seen=states[j],row=trial.values[seq-1];
          assert.equal(time,row.t);
          assert.equal(seen.id,trial.meta.id);assert.equal(seen.links,13);
          near(seen.gap_mm,row.gap,.000501);
          near(seen.speed_mps,row.speed,.00501);
          near(seen.stroke_m,row.stroke,.000501);
        }
      }
      for(const [view,name] of Object.entries(images[dim]||{})){
        const jpeg=await readFile(new URL(evidence+folder+"/"+name+".jpg",import.meta.url));
        assert.equal(sha(jpeg),r.images[view].sha256);
        assert.ok(r.images[view].colours>16);
      }
      for(const snap of r.poses){
        const run=runs[snap.key], original=run.values[snap.seq-1];
        assert.equal(snap.run,run.meta.id);assert.equal(snap.time,original.t);
        assert.equal(snap.links,run.order.length+2);
        original.clearance.forEach((v,i)=>near(snap.gaps[i],v,.000501));
        assert.equal(snap.packet,original.wire?.command||"#"+snap.seq+" "+original.reason);
      }
    }
    const track=await readFile(new URL(evidence+"delivery/delivery.json.gz",import.meta.url));
    const frames=JSON.parse(gunzipSync(track)).frames;
    const commands=frames.filter((f,i)=>!i||f.phase!==frames[i-1].phase).map(({clock,phase,owner})=>({clock,phase,owner}));
    for(const [name,engine,size] of [["desktop","chromium","1440x900"],["touch","webkit","390x844"]]){
      const result=await from("relay-"+name+".json");
      assert.equal(result.source,sha(track));assert.equal(result.manifest,check.served_manifest_sha256);
      assert.deepEqual(result.commands,commands);assert.deepEqual(result.errors,[]);
      assert.equal(result.engine,engine);assert.equal(result.width+"x"+result.height,size);
      assert.equal(result.shutters,2107);assert.equal(result.held_sim_s,10);
      assert.equal(result.rigid_links,frames.length*12);assert.equal(result.affine_links,frames.length*7);
      assert.ok(result.peak_world_error<1e-8&&result.peak_instance_error<1e-5);
    }
  }
}else if(output)await writeFile(output,JSON.stringify(report,null,2)+"\n",{flag:"wx"});
console.log(JSON.stringify({pass:true,cases:actual.length,configurations:actual.length*16,
  top,reads:Object.keys(runs).length,total_samples:Object.values(runs).reduce((s,r)=>s+r.values.length,0),
  hold:report.hold,admit:report.admit,bundle_sha256:config.bundle}));
