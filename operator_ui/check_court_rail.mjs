// Compare visible freight operation and real WebGL camera registration with the two native journals.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import {resolve,join} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const sha=b=>createHash("sha256").update(b).digest("hex");
const json=async p=>JSON.parse(await readFile(p));
const near=(a,b,tol=1e-8)=>assert.ok(Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=tol,`${a} differs from ${b}`);
const args=process.argv.slice(2),check=args[0]==="--check"||args[0]==="--check-public";
const folder=resolve("results/endurance-review/factory-square"),page=resolve("submission/Factory-Square.html");
const location=args[2]||pathToFileURL(page).href;
const target=/^(https?:|file:)/.test(location)?new URL(location):pathToFileURL(resolve(location));
target.hash="fleet";
const publicRun=args[0]==="--check-public"||target.protocol==="https:";
const out=args[3]?resolve(args[3]):join(folder,publicRun?"online/rail":"rail");
const imageNames=["desktop.jpg","overview.jpg","plan.jpg","phone.jpg"];
const study={},bindings={};
for(const family of ["rail-transfer","rail-curve"]){
  const dir=resolve("results/endurance-v2",family),native=await json(join(dir,"native.json")),report=await json(join(dir,"report.json"));
  const raw=await readFile(join(dir,"wire.jsonl.gz")),rows=gunzipSync(raw).toString().trim().split(/\r?\n/).map(JSON.parse);
  const signature={run_id:report.run_id,report_sha256:sha(await readFile(join(dir,"report.json"))),site_sha256:report.site_sha256,wire_sha256:sha(raw)};
  const surveyPath=family==="rail-curve"?"sim/square_rail_curve.json":"sim/square_rail.json";
  assert.equal(signature.site_sha256,sha(await readFile(surveyPath)));assert.equal(native.status,"complete");
  assert.equal(native.run_id,signature.run_id);assert.equal(native.files["report.json"],signature.report_sha256);
  assert.equal(native.files["wire.jsonl.gz"],signature.wire_sha256);assert.equal(native.guest_identity.release,"8.0.0");
  study[family]={report,wire:new Map(rows.map(r=>[r.case+"/"+r.tick,r]))};bindings[family]=signature;
}
const scenarios={
  eastArrival:["rail-transfer","eastbound",r=>r.release_permit],westArrival:["rail-transfer","westbound",r=>r.release_permit],
  braking:["rail-transfer","obstruction",r=>r.reason==="OCCUPIED"&&r.v_m_s>.2],stopped:["rail-transfer","obstruction",r=>r.reason==="OCCUPIED"&&Math.abs(r.v_m_s)<1e-6],
  resume:["rail-transfer","obstruction",(r,i,rows)=>i>0&&r.reason==="TRAVEL"&&rows[i-1].reason==="OCCUPIED"],
  lost:["rail-transfer","bridge_loss",r=>r.reason==="HOST_DISCONNECTED"],northArrival:["rail-curve","corner_north",r=>r.release_permit],
  northReturn:["rail-curve","corner_west",r=>r.release_permit],returnBend:["rail-curve","corner_west",r=>r.v_m_s<-.55&&Math.abs(r.yaw_rad-Math.PI/4)<.004],
  blockedBend:["rail-curve","obstructed",r=>r.reason==="OCCUPIED"&&r.v_m_s>.5],
  bendStopped:["rail-curve","obstructed",r=>r.reason==="OCCUPIED"&&Math.abs(r.v_m_s)<1e-6],
  bendResume:["rail-curve","obstructed",(r,i,rows)=>i>0&&r.reason==="CURVE_LIMIT"&&rows[i-1].reason==="OCCUPIED"],
  overspeed:["rail-curve","overspeed",r=>r.reason==="OVERSPEED"]
};
const spec=await json("sim/square_rail.json");
const railCase=(key,family)=>study[family].report.cases[key];
function verifyFrame(q,family){
  const row=railCase(q.case,family).frames[q.frame_index],source=bindings[family],m=q.mesh;
  assert.ok(q.active&&q.visible&&m.visible&&row);assert.equal(q.run_id,source.run_id);assert.equal(q.site_sha256,source.site_sha256);
  assert.equal(q.source_sha256,source.report_sha256);assert.equal(row.seq,q.seq);assert.equal(row.time_s,q.time_s);
  assert.equal(row.reason,q.reason);assert.equal(row.command_m_s,q.command_m_s);assert.equal(row.v_m_s,q.speed_m_s);
  near(q.x_m,row.x_m);near(m.car_x_m,row.x_m);near(m.car_y_m,row.y_m??spec.track.center_y_m);
  near(m.car_yaw_rad,row.yaw_rad??0);assert.equal(m.pallet_count,3);assert.equal(m.wheel_centres_m.length,8);
  for(const a of m.wheel_centres_m)near(a[2]-m.wheel_radius_m,m.rail_surface_m,1e-6);
  for(const [i,c] of m.cargo_centres_xy_m.entries()){
    const [lx,ly]=spec.car.pallets[i].offset_xy_m,angle=q.yaw_rad;
    near(c[0],q.x_m+lx*Math.cos(angle)-ly*Math.sin(angle),1e-6);near(c[1],q.y_m+lx*Math.sin(angle)+ly*Math.cos(angle),1e-6);
  }
  if(row.bogies){
    assert.equal(m.route_id,"court-north-curve");near(q.s_m,row.s_m);
    row.bogies.forEach((b,i)=>[b.x_m,b.y_m,b.yaw_rad].forEach((v,k)=>near(v,m.bogie_poses[i][k])));
    const [rear,front]=m.bogie_poses;near(Math.hypot(front[0]-rear[0],front[1]-rear[1]),3,1e-8);
  }
  const wire=study[family].wire.get(q.case+"/"+row.tick);
  if(row.seq===null){assert.equal(row.reason,"HOST_DISCONNECTED");assert.ok(!wire?.reply);assert.equal(q.panel.command,"—");}
  else{
    const a=wire.reply.split(" ");
    assert.equal(a[2],q.run_id);assert.equal(Number(a[3]),q.seq);assert.equal(a[4],q.reason);near(Number(a[5])/1000,row.command_m_s);
    assert.equal(a[6]==="1",row.release_permit);assert.equal(q.panel.command,row.command_m_s.toFixed(2)+" m/s");
  }
  assert.equal(q.panel.measured,row.v_m_s.toFixed(2)+" m/s");
  assert.equal(q.panel.reason.toUpperCase().replaceAll(" ","_"),row.reason);
  assert.equal(q.panel.load.includes("Release permitted at berth"),row.release_permit);
}
function verifyView(v){
  assert.ok(v.entry.map_pin&&v.entry.tab&&v.entry.trusted&&v.entry.parked_curve);
  assert.ok(v.advanced&&v.direct_bend&&v.viewport_fits);
  assert.equal(v.berth_click,"east");
  assert.equal(v.plan_mode,"plan");assert.equal(v.whole_mode,"orbit");
  for(const [k,[family,caseKey,choose]] of Object.entries(scenarios)){
    const q=v.samples[k],rows=railCase(caseKey,family).frames;
    assert.equal(q.case,caseKey);assert.equal(q.frame_index,rows.findIndex(choose),k);verifyFrame(q,family);
  }
  const bend=v.samples.bend;verifyFrame(bend,"rail-curve");near(bend.yaw_rad,Math.PI/4,.003);
  assert.ok(Math.abs(bend.mesh.bogie_poses[0][2]-bend.mesh.bogie_poses[1][2])>.65&&Math.abs(bend.speed_m_s)<=.60);
  assert.ok(Math.max(...bend.mesh.wheel_angles_rad)-Math.min(...bend.mesh.wheel_angles_rad)>12);
  const lens=v.bend_lens;assert.equal(lens.front_targets.length,3);
  assert.ok(lens.front_targets.every(Boolean),"All three pallet centers must be within the bend camera frame");
  assert.ok(lens.visible_loads>=2,"Bend camera must see the live freight mesh: "+JSON.stringify(lens));
}
const pageSha=sha(await readFile(!check&&target.protocol==="file:"?fileURLToPath(target):page));
async function verify(report){
  assert.equal(report.schema,"loadwise-court-rail-browser/1");assert.equal(report.page_sha256,pageSha);assert.deepEqual(report.studies,bindings);
  if(publicRun){assert.ok(report.source.startsWith("https://"));assert.equal(report.application_html_sha256,pageSha);assert.match(report.served_page_sha256,/^[a-f0-9]{64}$/);}
  for(const [name,width] of [["desktop",1440],["phone",390]]){assert.equal(report.views[name].width,width);verifyView(report.views[name]);}
  for(const name of imageNames){const data=await readFile(join(out,name));assert.equal(data.readUInt16BE(),0xffd8);assert.equal(sha(data),report.images[name],name);}
}
if(check){await verify(await json(join(out,"browser.json")));console.log("PASS rail viewport, curve articulation, control-panel and native-wire checks.");process.exit(0);}
assert.ok(args[0]&&args[1],"PYTHON CHROME [file-or-URL] [out], --check, or --check-public");
const report={schema:"loadwise-court-rail-browser/1",page_sha256:pageSha,source:target.protocol==="file:"?"submission/Factory-Square.html#fleet":target.href,studies:bindings,views:{},images:{}};
await mkdir(out,{recursive:true});
await withBrowser(args[0],args[1],async({cdp,evaluate,exceptions,info})=>{
  report.browser=info.product;
  const snapshot=()=>evaluate(`(()=>{const s=squareRailInspection(),value=id=>document.getElementById(id).textContent;
    return {...s,panel:{command:value('railCommand'),measured:value('railMeasured'),load:value('railLoad'),reason:value('railReason')}};})()`);
  const select=async(id,value)=>evaluate(`(()=>{const e=document.getElementById(${JSON.stringify(id)});e.value=${JSON.stringify(value)}; if(e.value!==${JSON.stringify(value)})throw Error("Missing choice "+${JSON.stringify(value)});e.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  const seek=async seconds=>evaluate(`(()=>{const e=document.getElementById('railSeek');e.value=${seconds};e.dispatchEvent(new Event('input',{bubbles:true}));})()`);
  for(const [name,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
    const v={width,height,samples:{},entry:{}},tap=async selector=>{
      const xy=await evaluate(`(()=>{let e=document.querySelector(${JSON.stringify(selector)});if(!e||e.hidden||e.disabled)return null;
        e.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});const b=e.getBoundingClientRect(),front=[];
        for(const a of [.5,.2,.8,.08,.92])for(const t of [.5,.25,.75]){
          const x=b.left+b.width*a,y=b.top+b.height*t,p=document.elementFromPoint(x,y);
          if(e.contains(p))return {x,y};front.push(p?.id||p?.className||"?");
        }return {blocked:[...new Set(front)],bounds:b.toJSON()};})()`);
      assert.ok(xy&&!xy.blocked,"Unreachable "+name+" control "+selector+" "+JSON.stringify(xy));
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...xy});
    };
    const shot=async file=>{
      await evaluate("document.getElementById('map').scrollIntoView({block:'center',behavior:'instant'})");
      const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91,fromSurface:true})).data,"base64");
      await writeFile(join(out,file),b);report.images[file]=sha(b);
    };
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});
    await cdp("Page.navigate",{url:target.href});
    await until(()=>evaluate("document.body?.dataset.ready==='yes'&&window.squareFleetInspection?.().active"),"fleet ready");
    v.entry.parked_curve=await evaluate("squareRailInspection().mesh.route_id==='court-north-curve'&&squareRailInspection().mesh.v_mps===0");
    await evaluate("document.addEventListener('click',e=>{if(e.isTrusted&&['railMode','railPin'].includes(e.target.id))(window.railTestInput??=new Set()).add(e.target.id)},true)");
    await tap("#railPin");await until(()=>evaluate("squareRailInspection().active"),"rail entry from fleet pin");v.entry.map_pin=true;
    await tap("#fleetMode");await until(()=>evaluate("squareFleetInspection().active"),"fleet restored");
    await tap("#railMode");await until(()=>evaluate("squareRailInspection().active"),"rail entry from toolbar");v.entry.tab=true;
    v.entry.trusted=await evaluate("window.railTestInput?.size===2");
    await tap("#railPlay");await until(()=>evaluate("squareRailInspection().frame_index>=3"),"actual playback clock");await tap("#railPlay");
    v.advanced=await evaluate("!squareRailInspection().playing&&squareRailInspection().time_s>0");
    for(const [k,[family,key,choose]] of Object.entries(scenarios)){
      const trial=railCase(key,family),frame=trial.frames[trial.frames.findIndex(choose)];
      await select("railDestination",trial.destination);await select("railCondition",key);await seek(frame.time_s);
      const q=await snapshot();verifyFrame(q,family);v.samples[k]=q;
    }
    await cdp("Page.navigate",{url:"about:blank"});const permalink=new URL(target);permalink.hash="rail-bend";
    await cdp("Page.navigate",{url:permalink.href});await until(()=>evaluate("window.squareRailInspection?.().corner_camera"),"fresh bend permalink");
    v.direct_bend=await evaluate("location.hash==='#rail-bend'&&squareRailInspection().case==='corner_north'");
    v.samples.bend=await snapshot();if(!mobile)await shot("desktop.jpg");
    v.bend_lens=await evaluate(`(()=>{
      let shot;const prev=THREE.Scene.prototype.onBeforeRender;
      try{THREE.Scene.prototype.onBeforeRender=function(renderer,scene,camera){if(camera.isPerspectiveCamera)shot={scene,camera};return prev.apply(this,arguments)};
        const e=document.getElementById('railSeek');e.dispatchEvent(new Event('input'));}
      finally{THREE.Scene.prototype.onBeforeRender=prev}
      if(!shot)throw Error('Actual perspective renderer unavailable');
      const state=squareRailInspection().mesh,{scene,camera}=shot,t=new THREE.Vector3(),ray=new THREE.Raycaster(),front=[],seen=[];
      const desc=(n,p)=>{for(;n;n=n.parent)if(n===p)return true;return false};
      const car=scene.getObjectByName('Transfer car'),visible=[];scene.traverseVisible(n=>{if(n.isMesh)visible.push(n)});
      const c=Math.cos(state.car_yaw_rad),s=Math.sin(state.car_yaw_rad),blocked=new Set();
      for(const xy of state.cargo_centres_xy_m){let hit=false,inFrame=false;for(const lx of [0,.48,-.48])for(const ly of [0,.35,-.35])for(const z of [3.10,3.22,3.42]){
        t.set(xy[0]+lx*c-ly*s,xy[1]+lx*s+ly*c,z).project(camera);inFrame||=Math.abs(t.x)<1&&Math.abs(t.y)<1&&t.z>-1&&t.z<1;
        if(hit)continue;ray.setFromCamera(t,camera);const first=ray.intersectObjects(visible,false)[0];hit=!!first&&desc(first.object,car);
        if(first&&!hit)blocked.add(first.object.name);}
        front.push(inFrame);seen.push(hit);}
      return {front_targets:front,visible_loads:seen.filter(Boolean).length,ray_hits:seen,occluders:[...blocked],eye:camera.position.toArray()};
    })()`);
    if(mobile){
      await tap("#railInspect");const close=await snapshot();assert.equal(close.frame_index,v.samples.bend.frame_index);
      assert.ok(close.following&&!close.corner_camera);await shot("phone.jpg");
    }
    await tap("#whole");v.whole_mode=await evaluate("squareInspection().mode");if(!mobile)await shot("overview.jpg");
    await tap('[data-mode="plan"]');v.plan_mode=await evaluate("squareInspection().mode");if(!mobile)await shot("plan.jpg");
    await tap('[data-rail-station="east"]');v.berth_click=(await snapshot()).destination;
    v.viewport_fits=await evaluate("document.documentElement.scrollWidth<=innerWidth+1");
    if(publicRun&&!mobile)Object.assign(report,await evaluate("("+publicSquareIdentity.toString()+")()"));
    report.views[name]=v;verifyView(v);
  }
  assert.deepEqual(exceptions,[]);
});
await verify(report);await writeFile(join(out,"browser.json"),JSON.stringify(report,null,2)+"\n");
console.log("PASS fleet map entry, true freight wheel articulation, two native routes and recorded fault behavior",pageSha);
