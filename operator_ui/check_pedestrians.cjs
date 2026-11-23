// Deterministic headless drive of the same practice vehicle and crossing predictor used by the browser.
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
global.window=global;
require("./static/drive3d_model.js");
require("./static/pedestrian_assist.js");
function drive(enabled) {
  const car=new LoadWisePractice.Run(), crossing=LoadWisePedestrians.create(), events=[], dt=1/120;
  let last="",closest=Infinity,contact=null,t=0,turnback=false,inspectorVy=0;
  for(let i=0;i<120*50&&!car.delivered;i++){
    const planned=crossing.pilot(car), scene=crossing.step(dt,car,planned.steering,LoadWisePractice.hit,planned.speedCap);
    const action=enabled?scene.action:"manual-path";
    const assisted=enabled&&action!=="clear"&&action!=="look";
    const selected={steering:assisted?scene.steering:planned.steering,
      speedCap:assisted?Math.min(planned.speedCap,scene.speedCap):planned.speedCap};
    car.step(dt,new Set(["forward"]),selected);t+=dt;
    for(const p of scene.people)closest=Math.min(closest,LoadWisePedestrians.clearance(car,p.x,p.y));
    if(!contact && crossing.touching(car))contact={id:crossing.touching(car),time_s:+t.toFixed(3)};
    if(last!==action){events.push([+t.toFixed(2),action,scene.conflictId]);last=action;}
    const tr=scene.tracks.find(p=>p.id==="inspector");
    if(tr){if(inspectorVy<-.15 && tr.vy>.15)turnback=true;if(Math.abs(tr.vy)>.15)inspectorVy=tr.vy;}
  }
  return {delivered:car.delivered,completed_without_contact:car.delivered && !car.contacts && !contact,static_contacts:car.contacts,person_contact:contact,elapsed_s:+t.toFixed(3),
    final_position_m:[car.x,car.y].map(v=>+v.toFixed(4)),minimum_body_clearance_m:+closest.toFixed(4),observed_reversal:turnback,events};
}
const report={environment:"browser-equivalent finite bicycle practice in Node",with_prediction:drive(true),same_route_without_prediction:drive(false)};
const on=report.with_prediction;
if(process.argv.includes("--inspect")) console.log(JSON.stringify(report,null,2));
else {
  assert.ok(on.delivered && !on.static_contacts && !on.person_contact && on.minimum_body_clearance_m>0);
  assert.ok(on.events.some(e=>["left","right"].includes(e[1])) && on.events.some(e=>e[1]==="brake"));
  assert.ok(on.completed_without_contact && !report.same_route_without_prediction.completed_without_contact);
  assert.ok(report.same_route_without_prediction.person_contact);
  const dst=path.join(__dirname,"..","results","driving-game","pedestrians.json");
  if(process.argv.includes("--write")){fs.mkdirSync(path.dirname(dst),{recursive:true});fs.writeFileSync(dst,JSON.stringify(report,null,2)+"\n");}
  else assert.deepEqual(report,JSON.parse(fs.readFileSync(dst,"utf8")));
  console.log("Verified pedestrian observations, path change, yielding, unassisted contact and assisted delivery.");
}
