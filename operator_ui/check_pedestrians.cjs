// Deterministic headless drive of the same practice vehicle and crossing predictor used by the browser.
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
global.window=global;
require("./static/drive3d_model.js");
require("./static/pedestrian_assist.js");
function drive(enabled) {
  const car=new LoadWisePractice.Run(), crossing=LoadWiseTraffic.create(), events=[], dt=1/120;
  let last="",closest=Infinity,contact=null,t=0,turnback=false,returnerVy=0;
  for(let i=0;i<120*50&&!car.delivered;i++){
    const planned=crossing.pilot(car), scene=crossing.step(dt,car,planned.steering,LoadWisePractice.hit,planned.speedCap);
    const action=enabled?scene.action:"manual-path";
    const assisted=enabled&&action!=="clear"&&action!=="look";
    const selected={steering:assisted?scene.steering:planned.steering,
      speedCap:assisted?Math.min(planned.speedCap,scene.speedCap):planned.speedCap};
    car.step(dt,new Set(["forward"]),selected);t+=dt;
    for(const p of scene.carts)closest=Math.min(closest,LoadWiseTraffic.clearance(car,p.x,p.y));
    if(!contact && crossing.touching(car))contact={id:crossing.touching(car),time_s:+t.toFixed(3)};
    if(last!==action){events.push([+t.toFixed(2),action,scene.conflictId]);last=action;}
    const tr=scene.tracks.find(p=>p.id==="returner");
    if(tr){if(returnerVy<-.15 && tr.vy>.15)turnback=true;if(Math.abs(tr.vy)>.15)returnerVy=tr.vy;}
  }
  return {delivered:car.delivered,completed_without_contact:car.delivered && !car.contacts && !contact,static_contacts:car.contacts,cart_contact:contact,elapsed_s:+t.toFixed(3),
    final_position_m:[car.x,car.y].map(v=>+v.toFixed(4)),minimum_body_clearance_m:+closest.toFixed(4),observed_reversal:turnback,events};
}
function verifyHardware(){
  const dt=1/120,traffic=LoadWiseTraffic.create(),car=new LoadWisePractice.Run(),{bumperRadius,wheelRadius,acceleration}=LoadWiseTraffic.cartSpec;
  assert.equal(bumperRadius,.210);assert.equal(wheelRadius,.043);
  assert.ok(Math.abs(LoadWiseTraffic.clearance(car,.65+bumperRadius,0))<1e-12);
  assert.ok(Math.abs(LoadWiseTraffic.clearance(car,0,.255+bumperRadius))<1e-12);
  let reversed=false,stoppedBeforeReversing=false,hasNegative=false;
  for(let i=0;i<1200;i++){
    const previous=traffic.carts.map(c=>({...c}));traffic.step(dt,car,0,null,0,i<25?0:9);
    traffic.carts.forEach((c,index)=>{
      const old=previous[index];assert.equal(c.yaw,old.yaw);
      assert.ok(Math.abs(c.speedY-old.speedY)<=acceleration*dt+1e-10);
      assert.ok(Math.abs((c.wheelAngle-old.wheelAngle)*wheelRadius*Math.sin(c.yaw)-(c.y-old.y))<1e-12);
      if(i<25)assert.equal(c.age,0);
      if(index===1){
        if(c.speedY<-.1)hasNegative=true;
        if(hasNegative&&c.speedY===0)stoppedBeforeReversing=true;
        if(stoppedBeforeReversing&&c.speedY>.1)reversed=true;
      }
    });
  }
  assert.ok(reversed);return {bumper_diameter_m:2*bumperRadius,wheel_radius_m:wheelRadius,
    acceleration_bound_mps2:acceleration,held_until_release:true,stopped_before_reverse:true,fixed_heading_reverse:true};
}
const report={schema:"loadwise-yard-traffic/1",environment:"browser-equivalent finite bicycle practice in Node",
  transfer_carts:verifyHardware(),with_prediction:drive(true),same_route_without_prediction:drive(false)};
const on=report.with_prediction;
if(process.argv.includes("--inspect")) console.log(JSON.stringify(report,null,2));
else {
  assert.ok(on.delivered && !on.static_contacts && !on.cart_contact && on.minimum_body_clearance_m>0);
  assert.ok(on.events.some(e=>["left","right"].includes(e[1])) && on.events.some(e=>e[1]==="brake"));
  assert.ok(on.completed_without_contact && !report.same_route_without_prediction.completed_without_contact);
  assert.ok(report.same_route_without_prediction.cart_contact);
  const dst=path.join(__dirname,"..","results","driving-game","traffic.json");
  if(process.argv.includes("--write")){fs.mkdirSync(path.dirname(dst),{recursive:true});fs.writeFileSync(dst,JSON.stringify(report,null,2)+"\n");}
  else assert.deepEqual(report,JSON.parse(fs.readFileSync(dst,"utf8")));
  console.log("Verified both transfer cart release stations, bounded wheel motion, reversal, clearance, contact and assisted delivery.");
}
