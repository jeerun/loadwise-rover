// Follow real native route decisions through the at-grade plan and WebGL desk.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {gunzipSync} from "node:zlib";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import {resolve,join} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {withBrowser,until} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const args=process.argv.slice(2),check=args[0]==="--check"||args[0]==="--check-public";
const compare=args[0]==="--compare"||args[0]==="--check-comparison";
const page=resolve("submission/Ground-Freight.html"),archive=resolve("results/endurance-v2/ground-freight");
const url=args[2]&&!compare?(/^(https?:|file:)/.test(args[2])?new URL(args[2]):pathToFileURL(resolve(args[2]))):pathToFileURL(page);
const remote=args[0]==="--check-public"||(!check&&url.protocol==="https:"),out=args[3]?resolve(args[3]):resolve("results/endurance-review/factory-square",remote?"online/ground-freight":"ground-freight");
const sha=b=>createHash("sha256").update(b).digest("hex"),json=async p=>JSON.parse(await readFile(p)),get=async name=>json(join(archive,name));
const source=await get("report.json"),survey=await get("survey.json"),site=await get("site.json"),native=await get("native.json");
const raw=await readFile(join(archive,"wire.jsonl.gz")),wire=new Map(gunzipSync(raw).toString().trim().split(/\r?\n/).map(line=>{const r=JSON.parse(line);return [r.case+"/"+r.tick,r.reply.split(" ")];}));
const binding={run_id:source.run_id,site_sha256:sha(await readFile(join(archive,"site.json"))),report_sha256:sha(await readFile(join(archive,"report.json"))),
 wire_sha256:sha(raw),survey_sha256:sha(await readFile(join(archive,"survey.json")))},dx=site.vehicle.length_m/2;
const pageSha=sha(await readFile(!check&&url.protocol==="file:"?fileURLToPath(url):page));
assert.equal(source.authority,"QNX");assert.equal(native.run_id,binding.run_id);assert.equal(native.guest_identity.release,"8.0.0");
assert.equal(native.files["wire.jsonl.gz"],binding.wire_sha256);assert.equal(native.files["report.json"],binding.report_sha256);assert.equal(native.site_sha256,binding.site_sha256);
const near=(a,b,eps=1e-7)=>assert.ok(Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<eps,`${a} != ${b}`);
const coords=(a,b)=>{assert.equal(a.length,b.length);a.forEach((n,i)=>near(n,b[i]));};
const rules={
  pickup:["clear",r=>r.load_accepted],curve:["clear",r=>r.v_m_s>.4&&r.yaw_rad>.5],delivery:["clear",r=>r.release_permit],
  braking:["occupied",r=>r.reason==="CROSSING_OCCUPIED"&&r.v_m_s>.70],stopped:["occupied",r=>r.reason==="CROSSING_OCCUPIED"&&r.v_m_s===0],
  resumed:["occupied",(r,i,rows)=>i&&r.reason==="TRAVEL"&&rows[i-1].reason==="CROSSING_OCCUPIED"],
  denied:["off_berth_load",r=>r.reason==="OFF_BERTH"],door:["closed_door",r=>r.reason==="DOOR_CLOSED"],
  reserve:["unreserved",r=>r.reason==="ROUTE_BLOCKED"],stale:["stale",r=>r.reason==="STALE_INPUT"],unsecured:["unsecured",r=>r.reason==="LOAD_UNLOCKED"]
};
// Capture both actual stages at one lens. This inspection camera deliberately
// bypasses the different release cameras while retaining the release meshes,
// materials, lights, 50 Hz sample and ordinary page render configuration.
function comparisonFrame(){
  const T=window.THREE,f=groundFreightInspection().frame,eye=[1.28,-2.52,.88],at=[.03,-.04,.47];
  const c=Math.cos(f.yaw_rad),s=Math.sin(f.yaw_rad);
  const aim=new T.Vector3(f.x_m+c*at[0]-s*at[1],f.y_m+s*at[0]+c*at[1],at[2]);
  const lens=new T.PerspectiveCamera(38,16/9,.04,135);
  lens.up.set(0,0,1);lens.position.copy(aim).add(new T.Vector3(c*eye[0]-s*eye[1],s*eye[0]+c*eye[1],eye[2]));lens.lookAt(aim);
  const orig=T.Scene.prototype.onBeforeRender;let site,renderer;
  try{
    T.Scene.prototype.onBeforeRender=function(r,scene,cam){if(cam.isPerspectiveCamera){site=scene;renderer=r;}return orig.apply(this,arguments);};
    document.getElementById('scrub').dispatchEvent(new Event('input'));
  }finally{T.Scene.prototype.onBeforeRender=orig;}
  const body=site.getObjectByName('Low-lift pallet AGV'),load=site.getObjectByName('Single 120 kg gross pallet');
  const meshes=[body,load].map(node=>{
    let parts=0,triangles=0;const materials=new Set(),maps=new Set(),names=[],textures={};
    node.traverseVisible(o=>{
      if(!o.isMesh)return;
      const count=o.isInstancedMesh?o.count:1,g=o.geometry;parts+=count;
      triangles+=count*(g.index?.count||g.attributes.position.count)/3;
      if(o.name)names.push(o.name);
      const mat=o.material;materials.add(mat.uuid);if(mat.normalMap&&mat.roughnessMap)maps.add(mat.normalMap.uuid);
      if(mat.name)for(const key of ["normalMap","roughnessMap","map"]){const img=mat[key]?.image;if(img)textures[mat.name+"/"+key]=[img.width,img.height];}
    });
    return {parts,triangles,materials:materials.size,pbr_families:maps.size,textures,names:[...new Set(names)].sort(),world_xyz:node.position.toArray(),yaw:node.rotation.z};
  });
  renderer.setPixelRatio(1);renderer.setSize(960,540,false);renderer.render(site,lens);
  return {frame:f,camera:{eye:lens.position.toArray(),aim:aim.toArray(),fov:lens.fov,width:960,height:540},
    geometry:meshes,jpeg:renderer.domElement.toDataURL('image/jpeg',.94).split(',')[1]};
}
if(compare){
  const inspectOnly=args[0]==="--check-comparison";
  const dir=resolve((inspectOnly?args[1]:args[5])||"results/endurance-review/factory-square/ground-freight/comparison");
  const receipt=join(dir,"comparison.json"),oldSha="cf1bb098fe2911633458731d3636ba67cb57d3c7ef14e70d9cea99cc0abfa4e1";
  const checkedMesh=(await readFile("operator_ui/static/ground_freight_mesh.js","utf8")).replaceAll("\r\n","\n").trim();
  if(!inspectOnly){
    assert.ok(args[1]&&args[2]&&args[3]&&args[4],"--compare PYTHON CHROME OLD_HTML NEW_HTML [out]");
    await mkdir(dir,{recursive:true});
    const result={schema:"loadwise-ground-optical-comparison/1",source:binding,case:"clear",mesh_sha256_lf:sha(checkedMesh),views:{}};
    assert.ok((await readFile(args[4],"utf8")).replaceAll("\r\n","\n").includes(checkedMesh),"New page must contain the checked optical source");
    await withBrowser(args[1],args[2],async({cdp,evaluate,info})=>{
      result.chromium=info.product;
      for(const [variant,path] of [["before",args[3]],["after",args[4]]]){
        await cdp("Page.navigate",{url:pathToFileURL(resolve(path)).href});
        await until(()=>evaluate("!!window.groundFreightInspection?.().run_id"),"recorded floor");
        await evaluate("const choice=document.getElementById('trial');choice.value='clear';choice.dispatchEvent(new Event('change'));document.getElementById('studio').click();const bar=document.getElementById('scrub');bar.value=3.10;bar.dispatchEvent(new Event('input'));");
        await until(()=>evaluate("groundFreightInspection().frame.tick===155&&groundFreightInspection().view==='studio'"),"native join");
        // Wait for the assets used by these actual materials, not a fixed timeout.
        await until(()=>evaluate(`(()=>{let ready=false;const orig=THREE.Scene.prototype.onBeforeRender;try{THREE.Scene.prototype.onBeforeRender=function(r,stage,cam){if(cam.isPerspectiveCamera){ready=true;stage.traverseVisible(o=>{for(const k of ['map','normalMap','roughnessMap']){const tex=o.material?.[k];if(tex&&!tex.image?.width)ready=false;}});}return orig.apply(this,arguments);};document.getElementById('scrub').dispatchEvent(new Event('input'));}finally{THREE.Scene.prototype.onBeforeRender=orig;}return ready;})()`),"all scene textures");
        const {jpeg,...capture}=await evaluate("("+comparisonFrame.toString()+")()");
        assert.deepEqual(capture.frame,source.cases.clear.frames.find(row=>row.tick===155));
        const bytes=Buffer.from(jpeg,"base64");await writeFile(join(dir,variant+".jpg"),bytes);
        result.views[variant]={...capture,image_sha256:sha(bytes),page_sha256:sha(await readFile(path))};
      }
    });
    await writeFile(receipt,JSON.stringify(result,null,2)+"\n");
  }
  const result=await json(receipt),{before,after}=result.views,witness=source.cases.clear.frames.find(f=>f.tick===155);
  assert.equal(result.schema,"loadwise-ground-optical-comparison/1");assert.deepEqual(result.source,binding);
  assert.equal(result.mesh_sha256_lf,sha(checkedMesh));
  if(inspectOnly&&!args[1])assert.equal(after.page_sha256,pageSha);
  assert.equal(before.page_sha256,oldSha);assert.deepEqual(before.frame,witness);assert.deepEqual(after.frame,witness);
  assert.deepEqual(before.camera,after.camera);
  for(const [v,r] of Object.entries(result.views)){assert.equal(sha(await readFile(join(dir,v+".jpg"))),r.image_sha256);}
  assert.notEqual(before.image_sha256,after.image_sha256);
  for(let i=0;i<2;i++){const a=before.geometry[i],b=after.geometry[i];assert.deepEqual(a.world_xyz,b.world_xyz);near(a.yaw,b.yaw);
    assert.ok(b.parts>a.parts&&b.materials>a.materials&&b.pbr_families>=2);}
  const [truck,cargo]=after.geometry;
  assert.ok(truck.textures["GF / paint/normalMap"][0]>=128&&truck.textures["GF / steel/roughnessMap"][0]>=128);
  assert.deepEqual(cargo.textures["GF / timber/map"],[1024,1024]);
  assert.ok(after.geometry[0].names.includes("Wheel-arch service cheek")&&after.geometry[1].names.includes("Impact corner / stacking socket"));
  console.log("PASS old and updated physical actors, matched camera, source ticks, PBR families and both photographs",after.page_sha256);
  process.exit(0);
}
function verifyState(q){
  const af=source.cases[q.case_id].frames[q.frame_index];assert.equal(q.run_id,binding.run_id);assert.deepEqual(q.frame,af);
  const cmd=wire.get(q.case_id+"/"+af.tick);assert.equal(cmd[2],q.run_id+"-"+q.case_id);assert.equal(+cmd[3],af.seq);assert.equal(cmd[4],af.reason);
  near(+cmd[5]/1000,af.command_m_s);assert.equal(cmd[6]==="1",af.load_accepted);assert.equal(cmd[7]==="1",af.release_permit);
  assert.equal(q.panel.approved,af.command_m_s.toFixed(2)+" m/s");assert.equal(q.panel.speed,af.v_m_s.toFixed(2)+" m/s");
  assert.equal(q.panel.mass,af.payload_kg+" kg");assert.equal(q.panel.decision,"QNX · "+af.reason.replaceAll("_"," ").toLowerCase());
  if(q.view==="studio"){
    const m=q.mesh;near(m.x_m,af.x_m);near(m.y_m,af.y_m);near(m.yaw_rad,af.yaw_rad);near(m.fork_top_m,af.fork_top_m);
    coords(m.pallet_xyz_m,af.pallet_xyz_m);assert.equal(m.rendered_pallets,1);assert.equal(m.fixed_pocket_installations,0);
    assert.equal(m.wheel_centres_m.length,4);m.wheels_contact_z_m.forEach(v=>near(v,0));
    for(const [index,[lx,ly]] of [[-1,-1],[1,-1],[1,1],[-1,1]].entries()){
      const x=lx*dx,y=ly*site.vehicle.width_m/2,c=Math.cos(af.yaw_rad),s=Math.sin(af.yaw_rad);
      coords(m.footprint_xy_m[index],[af.x_m+c*x-s*y,af.y_m+s*x+c*y]);
    }
  }
}
function verifyView(v){
  assert.ok(v.trusted&&v.advanced&&v.fits);
  for(const [name,[key,choose]] of Object.entries(rules)){
    const q=v.samples[name];assert.equal(q.case_id,key);assert.equal(q.frame_index,source.cases[key].frames.findIndex(choose));
    verifyState(q);
  }
  assert.equal(v.samples.denied.frame.payload_kg,0);assert.equal(v.samples.delivery.frame.pallet_onboard,false);
  assert.ok(v.samples.stopped.frame.x_m+dx<site.shared.portal_x_m);assert.ok(v.false_delivery_disabled);
  assert.deepEqual(v.bay_road_gaps_m,[survey.pockets.outbound.paint_to_road_m,survey.pockets.shipping.paint_to_road_m]);
  for(const [i,k] of ["pickup","delivery"].entries()){
    const q=v.samples[k],bounds=site.pockets.size_xy_m,[x,y]=site.stations[i].xy_m;
    for(const p of [...q.mesh.footprint_xy_m,...q.mesh.loaded_footprint_xy_m]){assert.ok(Math.abs(p[0]-x)<=bounds[0]/2+.001);assert.ok(Math.abs(p[1]-y)<=bounds[1]/2+.001);}
  }
  assert.ok(v.actual_mesh.body_min_z>-.00001&&v.actual_mesh.body_min_z<.00001);
  assert.ok(v.actual_mesh.xmin>=-dx-1e-6&&v.actual_mesh.xmax<=dx+1e-6);
  assert.ok(v.actual_mesh.ymin>=-site.vehicle.width_m/2-1e-6&&v.actual_mesh.ymax<=site.vehicle.width_m/2+1e-6&&v.actual_mesh.body_max_z<=site.vehicle.top_m);
  assert.ok(v.actual_mesh.body_triangles>1000&&v.actual_mesh.source_texture_px>=1024);
  const load=v.actual_mesh.cargo_local_bounds_m,[l,w,h]=site.load.size_m;
  assert.ok(load&&load[0][0]>=-l/2-1e-6&&load[1][0]<=l/2+1e-6&&
    load[0][1]>=-w/2-1e-6&&load[1][1]<=w/2+1e-6&&load[0][2]>=-1e-6&&load[1][2]<=h+1e-6);
  assert.ok(v.actual_mesh.cargo_triangles>0);
  for(const [key,want] of Object.entries({"Inset duplex service cassette":1,"Split lift guide / bearing opening":2,"Wheel-arch service cheek":2,"Impact corner / stacking socket":4,"Brushed lid rim":1}))
    assert.equal(v.actual_mesh.optical_components[key],want);
}
async function verify(r,photos=null){
  assert.equal(r.schema,"loadwise-ground-freight-browser/1");assert.equal(r.page_sha256,pageSha);assert.deepEqual(r.native,binding);
  if(remote){assert.ok(r.source.startsWith("https://"));assert.equal(r.application_html_sha256,pageSha);assert.match(r.served_page_sha256,/^[a-f0-9]{64}$/);}
  for(const [name,w] of [["desktop",1440],["phone",390]]){assert.equal(r.views[name].width,w);verifyView(r.views[name]);}
  if(check||remote||url.href===pathToFileURL(page).href)assert.ok(r.first_click_fleet,"Missing real camera-to-fleet order");
  if(r.first_click_fleet){
    const j=r.first_click_fleet,decision=source.cases.occupied.frames.find(f=>f.tick===j.brake_tick);
    assert.equal(j.brake_tick,836);assert.equal(decision.command_m_s,0);assert.ok(decision.v_m_s>.8);
    assert.ok(["Fleet-Dispatch.html#fleet","Fleet-Dispatch#fleet"].includes(j.destination));
    assert.equal(j.order.vehicle,"carrier-2");assert.equal(j.order.to,"storage");
    assert.equal(j.order.manifest.shelf_level,"raised");
  }
  for(const f of ["plan.jpg","vehicle.jpg","phone.jpg"]){const b=photos?photos.get(f):await readFile(join(out,f));assert.equal(b.readUInt16BE(),0xffd8);assert.equal(r.images[f],sha(b));}
}
if(check){await verify(await json(join(out,"browser.json")));console.log("PASS guest packets, bay clearance, actual vehicle wheel/mesh bounds, 2D and 3D");process.exit(0);}
assert.ok(args[0]&&args[1],"PYTHON CHROME [page URL] [output], --check / --check-public");
await mkdir(out,{recursive:true});const report={schema:"loadwise-ground-freight-browser/1",page_sha256:pageSha,native:binding,
 source:url.protocol==="file:"?"submission/Ground-Freight.html":url.href,views:{},images:{}};
const capturedPhotos=new Map();
await withBrowser(args[0],args[1],async({evaluate,cdp,info,exceptions,logs})=>{
 report.browser=info.product;await cdp("Log.enable");
 for(const [name,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
  const v={width,height,samples:{},bay_road_gaps_m:[survey.pockets.outbound.paint_to_road_m,survey.pockets.shipping.paint_to_road_m]};
  await cdp("Page.navigate",{url:"about:blank"});await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
  await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});await cdp("Page.navigate",{url:url.href});
  await until(()=>evaluate("!!window.groundFreightInspection?.().run_id"),"ground operator desk");
  await evaluate("window.groundInputs=new Set();document.addEventListener('click',e=>{if(e.isTrusted&&e.target.id)groundInputs.add(e.target.id)},true)");
  const tapSelector=async selector=>{
   const b=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e)return null;e.scrollIntoView({block:'center',behavior:'instant'});const p=e.getBoundingClientRect(),x=p.left+p.width/2,y=p.top+p.height/2;return !e.hidden&&!e.disabled&&e.contains(document.elementFromPoint(x,y))?{x,y}:null})()`);assert.ok(b,"Unreachable control "+selector);
   if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[b]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
   else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...b});
  };
  const tap=id=>tapSelector("#"+id);
  const snap=()=>evaluate("({...groundFreightInspection(),panel:Object.fromEntries(['approved','speed','mass','decision'].map(id=>[id,document.getElementById(id).textContent]))})");
  const select=key=>evaluate(`(()=>{const t=document.getElementById('trial');t.value=${JSON.stringify(key)};t.dispatchEvent(new Event('change',{bubbles:true}))})()`);
  const seek=t=>evaluate(`(()=>{const e=document.getElementById('scrub');e.value=${t};e.dispatchEvent(new Event('input',{bubbles:true}))})()`);
  const shot=async f=>{await evaluate("document.querySelector('.maparea').scrollIntoView({block:'center',behavior:'instant'})");
   const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91,fromSurface:true})).data,"base64");capturedPhotos.set(f,b);report.images[f]=sha(b);};
  await select("clear");await tap("plan");
  await tap("play");await until(()=>evaluate("groundFreightInspection().frame_index>3"),"recorded movement clock");await tap("play");v.advanced=(await snap()).frame_index>3;
  await tap("pickup");await tap("studio");await until(()=>evaluate("!!groundFreightInspection().mesh"),"floor hardware");await tap("lens");
  // Verify the real transformed geometry in body-local coordinates; authored
  // tread triangles and screws must also fit the registered body envelope.
  v.actual_mesh=await evaluate(`(()=>{
    let captured;const orig=THREE.Scene.prototype.onBeforeRender;try{
      THREE.Scene.prototype.onBeforeRender=function(r,s,c){if(c.isPerspectiveCamera)captured=s;return orig.apply(this,arguments)};
      document.getElementById('scrub').dispatchEvent(new Event('input'));
    }finally{THREE.Scene.prototype.onBeforeRender=orig}
    const floor=captured.getObjectByName('Level floor');
    function localBounds(name){
     const root=captured.getObjectByName(name),inv=root.matrixWorld.clone().invert();
     const p=new THREE.Vector3(),m=new THREE.Matrix4(),local=new THREE.Matrix4(),bounds=new THREE.Box3();let triangles=0;
     root.traverseVisible(o=>{if(!o.isMesh)return;const pos=o.geometry.getAttribute('position'),n=o.isInstancedMesh?o.count:1;triangles+=n*(o.geometry.index?.count||pos.count)/3;
      for(let i=0;i<n;i++){if(o.isInstancedMesh){o.getMatrixAt(i,local);m.multiplyMatrices(o.matrixWorld,local)}else m.copy(o.matrixWorld);
       m.premultiply(inv);for(let j=0;j<pos.count;j++)bounds.expandByPoint(p.fromBufferAttribute(pos,j).applyMatrix4(m));}});
     return {bounds,triangles:Math.round(triangles)};
    }
    const {bounds,triangles}=localBounds('Low-lift pallet AGV'),cargo=localBounds('Single 120 kg gross pallet'),parts={};
    for(const title of ['Inset duplex service cassette','Split lift guide / bearing opening','Wheel-arch service cheek','Impact corner / stacking socket','Brushed lid rim']){
     let found=0;captured.traverseVisible(node=>{if(node.name===title)found++;});parts[title]=found;
    }
    return {xmin:bounds.min.x,xmax:bounds.max.x,ymin:bounds.min.y,ymax:bounds.max.y,body_min_z:bounds.min.z,body_max_z:bounds.max.z,
      source_texture_px:floor.material.map.image.naturalWidth||floor.material.map.image.width,body_triangles:triangles,cargo_triangles:cargo.triangles,
      cargo_local_bounds_m:[cargo.bounds.min.toArray(),cargo.bounds.max.toArray()],optical_components:parts};
  })()`);
  for(const [k,[key,choose]] of Object.entries(rules)){
    await select(key);const f=source.cases[key].frames.find(choose);assert.ok(f,k);
    if(k==="pickup"||k==="delivery")await tap(k);else await seek(f.time_s);
    let q=await snap();if(k==="pickup"&&q.frame.tick!==f.tick){await seek(f.time_s);q=await snap();}
    verifyState(q);v.samples[k]=q;
    if(k==="curve")await shot(mobile?"phone.jpg":"vehicle.jpg");
    if(k==="denied")v.false_delivery_disabled=await evaluate("document.getElementById('delivery').disabled");
  }
  await select("occupied");await tap("crossing");await tap("plan");const plan=await snap();verifyState(plan);assert.equal(plan.frame.v_m_s,0);assert.equal(plan.view,"plan");
  if(!mobile)await shot("plan.jpg");
  v.fits=await evaluate("document.documentElement.scrollWidth<=innerWidth+1");
  v.trusted=await evaluate("['plan','studio','lens','play','pickup','delivery','crossing'].every(x=>groundInputs.has(x))");
  if(remote&&!mobile)Object.assign(report,await evaluate("("+publicSquareIdentity.toString()+")()"));
  verifyView(v);report.views[name]=v;
  if(mobile&&(remote||url.href===pathToFileURL(page).href)){
    await cdp("Page.navigate",{url:"about:blank"});await cdp("Page.navigate",{url:url.href});
    await until(()=>evaluate("window.groundFreightInspection?.().view==='capture'"),"camera opening state");
    await tap("guide");await until(()=>evaluate("groundFreightInspection().frame.tick===836"),"first native braking command");
    const brakeTick=await evaluate("groundFreightInspection().frame.tick");
    await tapSelector('header a[href*="Fleet-Dispatch"]');
    await until(()=>evaluate("!!window.squareFleetInspection?.().active"),"fleet desktop from the camera");
    await tapSelector('[data-fleet-actor="carrier-2"]');await tapSelector('[data-fleet-station="storage"]');
    await evaluate("document.getElementById('fleetShelfTier').focus()");
    for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"End",code:"End",windowsVirtualKeyCode:35});
    await tap("fleetAssign");await until(()=>evaluate("squareFleetInspection().history.length===1"),"regular fleet assignment");
    report.first_click_fleet={brake_tick:brakeTick,destination:await evaluate("location.pathname.split('/').at(-1)+location.hash"),order:await evaluate("squareFleetInspection().history[0]")};
  }
 }
 assert.deepEqual(exceptions,[]);assert.ok(!logs.some(l=>l.level==="error"&&/shader|webgl/i.test(l.text)));
});
await verify(report,capturedPhotos);for(const [file,bytes] of capturedPhotos)await writeFile(join(out,file),bytes);
await writeFile(join(out,"browser.json"),JSON.stringify(report,null,2)+"\n");console.log("PASS seven real native ground-freight cases and measured actor, wheel and pocket bounds",pageSha);
