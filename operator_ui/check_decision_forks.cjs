// Independent event and time-index checks against the normal 120 Hz browser model.
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto"),assert=require("node:assert/strict");
global.window=global;
const models=["drive3d_model","pedestrian_assist","drive3d_fork"];
for(const name of models)require("./static/"+name+".js");
const dt=1/120, forward=new Set(["forward"]);
function fresh(){
  return {car:new LoadWisePractice.Run(),walker:LoadWiseTraffic.create(),touchId:null};
}
function copy(w){
  return {car:w.car.clone(),walker:w.walker.clone(),touchId:w.touchId};
}
function step(world,mode,actorTriggerX){
  const r=LoadWisePractice.advance(world.car,world.walker,{dt,mode,keys:forward,touchId:world.touchId,actorTriggerX});
  world.touchId=r.touchId;
  return r;
}
function snapshot(w){
  return JSON.stringify([w.car,w.walker,[...w.walker.memory.entries()],w.touchId]);
}
function reach(name){
  const w=fresh();
  for(let n=1;n<=3600;n++){
    const {snapshot:s}=step(w,"assist");
    if(name==="dock-approach"?n===2100:s.conflictId===name&&["brake","left","right"].includes(s.action))return w;
  }
  throw Error("Missing checkpoint "+name);
}
const round=n=>Number(n.toFixed(6))||0;
const xy=(x,y)=>[round(x),round(y)];
const carts=walker=>walker.carts.map(p=>[p.id,p.x,p.y]);
const sameNumber=(a,b)=>assert.ok(Math.abs(a-b)<1e-10,JSON.stringify({actual:a,expected:b}));
function inspectBranch(start,run,mode,horizon,knownReleases){
  const w=copy(start),release={};
  for(const p of w.walker.carts)if(p.age>0)release[p.id]=0;
  const observed=[],posesByTick=[],events=[];
  let minGap=Math.min(...w.walker.carts.map(p=>LoadWiseTraffic.clearance(w.car,p.x,p.y)));
  function record(){posesByTick.push([w.car.x,w.car.y,w.car.yaw,w.car.speed,carts(w.walker)]);}
  record();
  for(let tick=1;tick<=Math.round(horizon/dt)&&!w.car.delivered;tick++){
    const before=w.car.contacts;
    // Rebuild the alternate physical world from independent actor release ticks, without vehicle x samples.
    const eligible=knownReleases?w.walker.carts.filter(p=>knownReleases[p.id]<=tick):[];
    const trigger=knownReleases?Math.max(-Infinity,...eligible.map(p=>p.trigger)):undefined;
    const response=step(w,mode,trigger);
    for(const p of w.walker.carts){
      if(p.age>0&&release[p.id]===undefined)release[p.id]=tick;
      minGap=Math.min(minGap,LoadWiseTraffic.clearance(w.car,p.x,p.y));
    }
    if(response.contactPoint)minGap=Math.min(minGap,response.contactPoint.clearance_m);
    if(w.car.contacts>before){
      observed.push({at_tick:tick,kind:response.cartContact?"cart":"static",cart:response.cartContact});
    }
    if(response.cartContact){
      const p=response.contactPoint;
      sameNumber(LoadWiseTraffic.clearance({x:p.x,y:p.y,yaw:p.yaw},p.actor_x,p.actor_y),p.clearance_m);
      assert.ok(p.clearance_m<=0);
    }
    record();
  }
  for(const f of run.frames){
    const truth=posesByTick[Math.round(f.t_s/dt)];
    [f.x_m,f.y_m,f.yaw_rad,f.speed_mps].forEach((value,i)=>sameNumber(value,truth[i]));
    assert.deepEqual(f.carts.map(p=>[p.id,p.x_m,p.y_m]),truth[4]);
  }
  for(const e of run.contacts){
    const tick=Math.round(e.t_s/dt);
    assert.ok(run.frames.some(f=>Math.abs(f.t_s-e.t_s)<1e-10));
    events.push({at_tick:tick,kind:e.kind,cart:e.actor_id||null});
  }
  assert.deepEqual(events,observed);
  sameNumber(run.min_clearance_m,minGap);
  sameNumber(run.duration_s,(posesByTick.length-1)*dt);
  assert.equal(run.delivered,w.car.delivered);
  assert.equal(run.outcome,events.length?"contact":w.car.delivered?"docked":"horizon");
  return {release,posesByTick};
}
function compact(b){
  // Keep the timeline sparse and retain every actual contact frame, including inter-sample events.
  const witnessTimes=new Set([0,b.duration_s,...b.contacts.map(e=>e.t_s)]);
  return {outcome:b.outcome,delivered:b.delivered,end_after_s:round(b.duration_s),
    min_signed_cart_clearance_m:round(b.min_clearance_m),
    contacts:b.contacts.map(e=>({kind:e.kind,after_s:round(e.t_s),actor:e.actor_id||e.obstacle,
      vehicle_xy_m:xy(e.x_m,e.y_m),actor_xy_m:e.actor_id?xy(e.actor_x_m,e.actor_y_m):null,
      attempted_vehicle_xy_m:e.contact_point?xy(e.contact_point.x,e.contact_point.y):null})),
    path_time_x_y_m:b.frames.filter(f=>witnessTimes.has(f.t_s)||Math.abs(f.t_s-Math.round(f.t_s))<1e-8)
      .map(f=>[round(f.t_s),...xy(f.x_m,f.y_m)])};
}
function study(name,horizon=8){
  const original=reach(name),before=snapshot(original);
  const trial=LoadWiseForks.compare(original.car,original.walker,{touchId:original.touchId,horizon_s:horizon});
  if(name!=="dock-approach")assert.deepEqual(trial,LoadWiseForks.encounter(name,{horizon_s:horizon}));
  assert.equal(snapshot(original),before);
  assert.deepEqual(trial.assisted.initial,trial.route.initial);
  const assisted=inspectBranch(original,trial.assisted,"assist",horizon);
  const route=inspectBranch(original,trial.route,"route",horizon,assisted.release);
  for(let i=0;i<Math.min(assisted.posesByTick.length,route.posesByTick.length);i++)
    assert.deepEqual(assisted.posesByTick[i][4],route.posesByTick[i][4],"Actor schedules diverged at tick "+i);
  return {start_s:round(trial.start.time_s),start_xy_m:xy(trial.start.x_m,trial.start.y_m),horizon_s:horizon,
    assisted:compact(trial.assisted),route:compact(trial.route),common_actor_release_ticks:assisted.release};
}
function cloneTests(){
  const base=reach("shuttle"),before=snapshot(base),other=copy(base);
  assert.ok(other.walker.memory.size>0&&other.walker.tracks.length>0&&other.car.trail.length>0);
  other.walker.memory.values().next().value.x=700;
  other.walker.tracks[0].forecast[0][0]=999;
  other.walker.carts[0].age=50;
  other.car.trail[0][0]=-99;
  assert.equal(snapshot(base),before,"Snapshot retained mutable references");
  // Change the position of an unobservable cart. The next fresh sensor samples and controls must agree.
  const a=copy(base),b=copy(base);
  b.walker.carts.find(p=>p.id==="returner").x+=50;
  for(let i=0;i<15;i++){
    const k=step(a,"assist"),j=step(b,"assist");
    assert.ok(!k.snapshot.tracks.some(t=>t.id==="returner")&&!j.snapshot.tracks.some(t=>t.id==="returner"));
    assert.deepEqual(k.command,j.command);
  }
  const simple=LoadWiseForks.compare(base.car,base.walker,{horizon_s:dt});
  assert.equal(simple.assisted.frames.length,2);
  assert.throws(()=>LoadWiseForks.compare(base.car,base.walker,{horizon_s:NaN}),RangeError);
  const touching=fresh();
  for(let i=0;i<2400&&!touching.touchId;i++)step(touching,"route");
  assert.ok(touching.touchId);
  const ongoing=LoadWiseForks.compare(touching.car,touching.walker,{horizon_s:dt,touchId:touching.touchId});
  for(const b of [ongoing.assisted,ongoing.route]){
    assert.equal(b.outcome,"contact");
    assert.equal(b.contacts[0].t_s,0);
    assert.equal(b.contacts[0].ongoing_at_fork,true);
  }
}
cloneTests();
const cases=Object.fromEntries(["shuttle","returner","dock-approach"].map(key=>[key,study(key)]));
for(const key of ["shuttle","returner"]){
  assert.ok(cases[key].assisted.min_signed_cart_clearance_m>0);
  assert.equal(cases[key].assisted.outcome,"horizon");
}
assert.ok(cases.shuttle.route.contacts.some(e=>e.actor==="shuttle"));
assert.ok(cases.returner.route.delivered && !cases.returner.route.contacts.length);
assert.ok(cases.returner.route.min_signed_cart_clearance_m>0 &&
          cases.returner.route.min_signed_cart_clearance_m<.01,"The return shuttle passes within 1 cm on this fixed route");
assert.deepEqual(cases["dock-approach"].assisted,cases["dock-approach"].route);
assert.ok(cases["dock-approach"].route.delivered);
const sources=Object.fromEntries(models.map(name=>{
  const filename="operator_ui/static/"+name+".js";
  const bytes=fs.readFileSync(path.join(__dirname,"..",filename),"utf8").replace(/\r\n/g,"\n");
  return [filename,crypto.createHash("sha256").update(bytes).digest("hex")];
}));
const report={schema:"loadwise-decision-forks/2",model:"Interactive browser practice, SI units",step_hz:120,
  default_horizon_s:8,actor_clock:"Replay the assisted reference's release ticks in both branches.",
  contact_metric:"Signed circle-to-oriented-vehicle-footprint gap. Includes attempted overlap before contact response.",
  source_sha256_lf:sources,cases};
const filename=path.join(__dirname,"..","results","driving-game","forks.json");
if(process.argv.includes("--write"))fs.writeFileSync(filename,JSON.stringify(report,null,2)+"\n");
else assert.deepEqual(report,JSON.parse(fs.readFileSync(filename,"utf8")));
for(const [name,v] of Object.entries(cases))console.log(name,v.start_s,v.assisted.outcome,v.route.outcome,
  v.route.contacts.map(e=>[e.actor,e.after_s]));
