// Inspect the offline Three.js camera and 2D drawing, then hit their projected stations.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const check=process.argv[2]==="--check",argv=process.argv.slice(check?3:2);
const [python,chrome,html="submission/index.html",out="results/endurance-review/packing-map"]=check?[null,null,...argv]:argv;
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const raw=await readFile(html), specBytes=await readFile(new URL("./factory_annex.json",import.meta.url));
const probe=process.argv.includes("--probe-portal");
const data=JSON.parse(gunzipSync(Buffer.from(raw.toString().match(/id="recordData">([^<]+)/)[1],"base64")));
const {layout_sha256:layoutHash,floor_area_m2:areas,...embeddedSpec}=data.floor_plan.expansion;
// A diagnostic can probe a preserved, older page after the source layout has changed.
const layout=probe?embeddedSpec:JSON.parse(specBytes);
if(!probe){assert.deepEqual(embeddedSpec,layout);assert.equal(layoutHash,sha(specBytes.toString().replace(/\r\n/g,"\n")));}
const [ax,bx,ay,by]=layout.bounds_xy_m, [ox,px,oy,py]=layout.original_bounds_xy_m;
const world=[Math.min(ox,ax),Math.max(px,bx),Math.min(oy,ay),Math.max(py,by)];
const area=(bx-ax)*(by-ay),anchors={...data.floor_plan.anchors,packing:layout.anchor_xyz_m};
assert.equal(areas.annex,+area.toFixed(3));
const fields=Object.fromEntries(data.fields.map((name,i)=>[name,i]));
const receipt={schema:"loadwise-packing-browser/1",html_sha256:sha(raw),layout_sha256_lf:sha(specBytes.toString().replace(/\r\n/g,"\n")),
  offline:true,world_bounds_xy_m:world,annex_floor_area_m2:+area.toFixed(3),viewports:{},images:{}};
const equalNear=(observed,expected,tol)=>assert.ok(Number.isFinite(observed)&&Math.abs(observed-expected)<=tol,
  `Expected ${expected} ± ${tol}, received ${observed}`);
await mkdir(out,{recursive:true});
if(!probe){
  const base=new URL("../results/endurance-review/packing-map/before/",import.meta.url);
  const rays=await readFile(new URL("portal-probe.json",base)),photo=await readFile(new URL("whole.jpg",base));
  const prior=JSON.parse(rays),blocked=prior.rays.workcell.filter(r=>r.hits_m.length);
  assert.equal(blocked.length,9);assert.ok(blocked.every(r=>r.hits_m.some(x=>x>12.6&&x<12.65)));
  receipt.before_portal={page_sha256:prior.page_sha256,ray_receipt:"before/portal-probe.json",ray_sha256:sha(rays),
    image:"before/whole.jpg",image_sha256:sha(photo),annex_to_hall_workcell_rays:prior.rays.workcell.length,blocked:blocked.length};
}
const trafficSource=JSON.parse(gunzipSync(await readFile("results/endurance-v2/traffic/rolling-pass/poses.json.gz")));
const trafficBase=trafficSource.link_order.indexOf("base");
assert.ok(trafficBase>=0);
const trafficPositions=[trafficSource.frames[0],trafficSource.frames.at(-1)].map(frame=>
  ["poses_a","poses_b"].map(car=>frame[car][trafficBase][0]));
assert.ok(trafficPositions[0][0]<-5&&trafficPositions[0][1]>5&&trafficPositions[1][0]>4.5&&trafficPositions[1][1]<-4.5);
receipt.separate_aisle={run_id:trafficSource.run_id,base_x_start_m:trafficPositions[0],base_x_end_m:trafficPositions[1]};

async function checkReceipt(r){
  for(const key of ["schema","html_sha256","layout_sha256_lf","offline","world_bounds_xy_m","annex_floor_area_m2","separate_aisle","before_portal"])
    assert.deepEqual(r[key],receipt[key],key);
  assert.deepEqual(Object.keys(r.viewports).sort(),["desktop","phone"]);
  const expectedImages=[];
  for(const [device,size] of [["desktop",[1560,950]],["phone",[390,844]]]){
    const v=r.viewports[device];assert.deepEqual(v.size,size);assert.equal(v.gl_error,0);assert.ok(v.gl_renderer);
    assert.ok(v.instances>0&&v.whole_hall_max_abs_ndc<1&&v.pin_projection_error_percent<.001);
    for(const feature of layout.floor_features){
      const observed=v.floor_surfaces[feature.id];assert.ok(observed.max_height_error_m<.000002);
      assert.equal(observed.rays,9);
      equalNear(observed.crest_m,Math.max(...feature.profile_xz_m.map(p=>p[1])),.000002);
      if(feature.power_lead_xy_m)assert.equal(observed.power_lead_segments,feature.power_lead_xy_m.length-1);
    }
    assert.deepEqual(Object.keys(v.fixture_instances).sort(),layout.fixtures.map(f=>f.id).sort());
    assert.ok(Object.values(v.fixture_instances).every(n=>Number.isInteger(n)&&n>=3));
    assert.equal(v.plan_hit_station,"D");assert.equal(v.planning_authority,"Planning layout");
    assert.equal(v.deep_link,"#packing");assert.deepEqual(v.clicked_orbit_pins,["cell-a","cell-b","service","packing"]);
    assert.deepEqual(v.physical_replay_links,["Packing-Fleet.html","Packing-Fleet.html"]);
    if(device==="phone")for(const pins of Object.values(v.compact_pins)){
      assert.deepEqual(pins.codes,["A","B","C","D"]);assert.equal(pins.overlap_px2,0);assert.equal(pins.clipped,false);
    }
    assert.equal(v.recorded_overlay_cleared,true);assert.equal(v.traffic_run,trafficSource.run_id);assert.equal(v.returned_to_floor,true);
    for(const view of ["workcell","aisle"]){
      const rays=v.portal_rays[view];assert.equal(rays.length,18);
      for(const [from,to] of [[13.15,11.95],[11.95,13.15]]){
        const direction=rays.filter(r=>r.from_x_m===from&&r.to_x_m===to);
        assert.deepEqual(direction.map(r=>[r.y_m,r.z_m]),[.75,1.50,2.25].flatMap(y=>[.30,1.10,1.80].map(z=>[y,z])));
        for(const ray of direction)assert.deepEqual(ray.hits_m,[]);
      }
    }
    assert.deepEqual(Object.keys(v.restored).sort(),["cell-a","cell-b","service"]);
    for(const [cell,sample] of Object.entries(v.restored)){
      if(cell==="service"){
        assert.equal(sample.run_id,data.scout.mission);assert.equal(sample.authority,"Host reference");
        assert.ok(data.scout.frames[sample.frame]);
      }else{
        const run=data.runs.find(row=>row.run_id===sample.run_id);assert.equal(run.station,cell);
        const row=run.samples[sample.frame];assert.equal(sample.authority,row[fields.authority]==="QNX"?"QNX motion governor":"Host actuator");
      }
    }
    for(const name of ["orbit","whole","plan","portal","traffic"]){
      const key=device+"-"+name,img=r.images[key];expectedImages.push(key);
      assert.equal(img.file,key+".jpg");const bytes=await readFile(path.join(out,img.file));
      assert.equal(sha(bytes),img.sha256);assert.equal(bytes.readUInt16BE(0),0xffd8);
    }
  }
  assert.deepEqual(Object.keys(r.images).sort(),expectedImages.sort());
}

if(check){
  await checkReceipt(JSON.parse(await readFile(path.join(out,"browser.json"))));
  console.log("PASS archived desktop/phone maps, two-way portal sightlines, physical source IDs, and image hashes.");
  process.exit(0);
}

function observePlan(){
  const p=CanvasRenderingContext2D.prototype;
  window.annexInk={};
  for(const method of ["clearRect","fillText","strokeRect","arc","stroke"]){
    const original=p[method];
    p[method]=function(...args){
      if(this.canvas.id==="roomPlan"){
        if(method==="clearRect")window.annexInk={labels:{},boxes:[],dots:[],route:false};
        const ink=window.annexInk;
        if(method==="fillText"&&/^[ABCD]$/.test(args[0]))ink.labels[args[0]]=args.slice(1,3);
        if(method==="strokeRect")ink.boxes.push(args);
        if(method==="arc")ink.dots.push(args.slice(0,3));
        if(method==="stroke"&&this.strokeStyle==="#65d5e8")ink.route=true;
      }
      return original.apply(this,args);
    };
  }
}

function sceneReadback({zone,bounds}){
  const T=window.THREE,{scene,camera,renderer}=window.annexDraw;
  const project=(x,y,z)=>new T.Vector3(x,y,z).project(camera).toArray();
  const [px,py]=project(...zone.anchor_xyz_m),pin=document.querySelector("#packingPin");
  const group=scene.children.find(o=>o.userData.fixtureIds?.includes("pack-infeed"));
  const centers=[],matrix=new T.Matrix4(),v=new T.Vector3();
  group.traverse(o=>{
    if(!o.isInstancedMesh||!o.visible)return;
    for(let i=0;i<o.count;i++){o.getMatrixAt(i,matrix);v.setFromMatrixPosition(matrix).applyMatrix4(o.matrixWorld);centers.push(v.toArray());}
  });
  const fixtureCounts=Object.fromEntries(zone.fixtures.map(f=>[f.id,centers.filter(([x,y,z])=>
    Math.abs(x-f.center_xy_m[0])<=f.size_xy_m[0]/2+.002&&Math.abs(y-f.center_xy_m[1])<=f.size_xy_m[1]/2+.002&&z>.06).length]));
  const limits=[];
  for(const x of bounds.slice(0,2))for(const y of bounds.slice(2))for(const z of [0,3.4])limits.push(...project(x,y,z).slice(0,2).map(Math.abs));
  const gl=renderer.getContext(),ext=gl.getExtension("WEBGL_debug_renderer_info");
  const floorSurfaces={};
  for(const f of zone.floor_features||[]){
    const root=group.getObjectByName("Floor feature · "+f.id),parts=root.children.filter(m=>m.isMesh&&m.visible);
    let rays=0,maxError=0,crest=0;
    for(let n=1;n<f.profile_xz_m.length;n++){
      const [a,za]=f.profile_xz_m[n-1],[b,zb]=f.profile_xz_m[n],x=(a+b)/2;
      for(const fraction of [-.39,.07,.37]){
        const caster=new T.Raycaster(new T.Vector3(x,f.center_y_m+fraction*f.width_y_m,.25),new T.Vector3(0,0,-1),0,.26);
        const z=caster.intersectObjects(parts,false)[0].point.z;
        rays++;maxError=Math.max(maxError,Math.abs(z-(za+zb)/2));crest=Math.max(crest,z);
      }
    }
    floorSurfaces[f.id]={rays,crest_m:crest,max_height_error_m:maxError};
    if(f.power_lead_xy_m){
      const lead=root.getObjectByName("Power lead · "+f.id);
      floorSurfaces[f.id].power_lead_segments=lead.children.filter(o=>o.isMesh&&o.visible).length;
    }
  }
  return {world:JSON.parse(renderer.domElement.dataset.worldBounds),instances:centers.length,fixtureCounts,cornerMax:Math.max(...limits),
    pin_error_percent:Math.max(Math.abs(parseFloat(pin.style.left)-(1+px)*50),Math.abs(parseFloat(pin.style.top)-(1-py)*50)),
    pin_visible:getComputedStyle(pin).visibility==="visible",floorSurfaces,renderer:ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),gl_error:gl.getError()};
}

function portalRays(){
  const T=window.THREE,{scene}=window.annexDraw,meshes=[];
  scene.updateMatrixWorld(true);
  scene.traverseVisible(o=>{if(o.isMesh&&o.material&&o.material.visible!==false)meshes.push(o);});
  const rays=[];
  for(const [from,to] of [[13.15,11.95],[11.95,13.15]])for(const y of [.75,1.5,2.25])for(const z of [.30,1.10,1.80]){
    const cast=new T.Raycaster(new T.Vector3(from,y,z),new T.Vector3(Math.sign(to-from),0,0),0,Math.abs(to-from));
    const hits=cast.intersectObjects(meshes,false).map(h=>+h.point.x.toFixed(4));
    rays.push({from_x_m:from,to_x_m:to,y_m:y,z_m:z,hits_m:[...new Set(hits)]});
  }
  return rays;
}

function compactPins(){
  const floor=document.getElementById("floorMap").getBoundingClientRect(),buttons=[...document.querySelectorAll("#mapLabels button")];
  const rects=buttons.map(b=>b.getBoundingClientRect());let overlap=0;
  for(let i=0;i<rects.length;i++)for(let j=i+1;j<rects.length;j++){
    const a=rects[i],b=rects[j];overlap=Math.max(overlap,
      Math.max(0,Math.min(a.right,b.right)-Math.max(a.left,b.left))*Math.max(0,Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)));
  }
  return {codes:buttons.map(b=>b.dataset.code),overlap_px2:overlap,
    clipped:rects.some(r=>r.left<floor.left-1||r.right>floor.right+1||r.top<floor.top-1||r.bottom>floor.bottom+1)};
}

await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
  receipt.browser=info.product;
  await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Emulation.setScrollbarsHidden",{hidden:true});
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`(${observePlan})()`});
  const q=s=>JSON.stringify(s);
  const el=s=>"document.querySelector("+q(s)+")";
  const val=s=>evaluate(el(s)+".textContent.trim()");
  async function frame(){await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");}
  async function activateAt(selector,local){
    await evaluate(el(selector)+".scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})");await frame();
    const point=await evaluate(`(()=>{const e=${el(selector)},r=e.getBoundingClientRect(),p=${JSON.stringify(local||null)};
      const x=r.left+(p?p[0]:r.width/2),y=r.top+(p?p[1]:r.height/2),top=document.elementFromPoint(x,y);
      return {x,y,hit:e.contains(top),above:top?.outerHTML.slice(0,100)};})()`);
    assert.ok(point.hit,`${selector} occluded at ${JSON.stringify(point)}`);
    for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,x:point.x,y:point.y,button:"left",clickCount:1});
    await frame();
  }
  async function shot(name,focus){
    if(focus){await evaluate(el(focus)+".scrollIntoView({block:'center',behavior:'instant'})");}
    await frame();
    const {data:encoded}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:88,fromSurface:true});
    const bytes=Buffer.from(encoded,"base64");await writeFile(path.join(out,name+".jpg"),bytes);
    receipt.images[name]={file:name+".jpg",sha256:sha(bytes)};
  }
  const dataset=s=>evaluate("({..."+el(s)+".dataset})");
  for(const [device,width,height] of [["desktop",1560,950],["phone",390,844]]){
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href+(probe?"#floor":"#packing")});
    await until(()=>evaluate("document.body?.dataset.ready==='true'"),"load offline dispatch");
    await click("factoryOrbitMode");
    await until(()=>evaluate("window.THREE&&!!document.getElementById('floorMap').dataset.projection"),"real Three.js floor");
    if(!probe){
      const landing=await dataset("#floorMap");
      assert.equal(landing.area,"packing");assert.equal(landing.mode,"layout-only");assert.ok(!("run" in landing));
      assert.equal(await evaluate("location.hash"),"#packing");
    }
    await evaluate(`(()=>{const T=window.THREE,p=T.Scene.prototype,f=p.onBeforeRender;
      p.onBeforeRender=function(renderer,scene,camera,...rest){if(renderer.domElement.id==='floorMap')window.annexDraw={renderer,scene,camera};return f.call(this,renderer,scene,camera,...rest)};})()`);
    await click("mapHome");await until(()=>evaluate("!!window.annexDraw"),"observe actual renderer");
    const scene=await evaluate(`(${sceneReadback})(${JSON.stringify({zone:layout,bounds:world})})`);
    const compact={};if(device==="phone"&&!probe)compact.dispatch=await evaluate(`(${compactPins})()`);
    assert.deepEqual(scene.world,world);assert.equal(scene.gl_error,0);assert.ok(scene.pin_visible);
    equalNear(scene.pin_error_percent,0,.001);assert.ok(scene.cornerMax<1,`Whole hall clipped: ${scene.cornerMax}`);
    for(const id of layout.fixtures.map(f=>f.id))assert.ok(scene.fixtureCounts[id]>=3,id+" requires distinct rendered parts inside this footprint");
    if(!probe)for(const [cell,selector] of [["cell-a",'[data-pin="cell-a"]'],["cell-b",'[data-pin="cell-b"]'],["service","#scoutPin"]]){
      await click("mapHome");await frame();await activateAt(selector);
      assert.equal((await dataset("#floorMap")).area,cell);
    }
    await click("mapHome");await frame();
    await activateAt("#packingPin");
    let floor=await dataset("#floorMap");assert.equal(floor.area,"packing");assert.equal(floor.cameraMode,"workcell");assert.equal(floor.mode,"layout-only");
    assert.ok(!("run" in floor)&&!("frame" in floor));assert.ok(await evaluate("!packingForm.hidden&&mapReplay.hidden&&floorTrace.hidden"));
    assert.match(await val("#packingForm"),/layout preview/i);
    const portals={workcell:await evaluate(`(${portalRays})()`)};
    await click("mapAisle");await frame();portals.aisle=await evaluate(`(${portalRays})()`);
    if(probe){
      await writeFile(path.join(out,"portal-probe.json"),JSON.stringify({page_sha256:sha(raw),rays:portals},null,2)+"\n");
      console.log(JSON.stringify(portals));return;
    }
    for(const [camera,rays] of Object.entries(portals))assert.ok(rays.every(r=>r.hits_m.length===0),camera+" blocked transfer aisle "+JSON.stringify(rays));
    assert.match(await val("#mapAisle"),/connecting doorway/i);
    await frame();await shot(device+"-portal","#floorMap");
    await click("mapFocus");await frame();await shot(device+"-orbit","#factoryOrbitPanel");
    await activateAt("#roomEntry");await until(()=>evaluate("document.querySelector('#control-room').open"),"open control room");
    await click("mapHome");await frame();
    if(device==="phone")compact.room=await evaluate(`(${compactPins})()`);
    await shot(device+"-whole",device==="phone"?"#roomViewport":null);
    await activateAt("#room2d");
    const choose=cell=>activateAt('[data-room-cell="'+cell+'"]');
    await choose("cell-a");
    const planMetrics=await evaluate("({w:roomPlan.clientWidth,h:roomPlan.clientHeight,ink:window.annexInk})");
    const w=planMetrics.w,h=planMetrics.h,s=Math.min((w-28)/(world[1]-world[0]),(h-30)/(world[3]-world[2]));
    const project=([x,y])=>[w/2+(x-(world[0]+world[1])/2)*s,h/2-(y-(world[2]+world[3])/2)*s];
    for(const [key,name] of [["cell-a","A"],["cell-b","B"],["service","C"],["packing","D"]]){
      const p=project(anchors[key]),label=planMetrics.ink.labels[name];equalNear(label[0],p[0],.05);equalNear(label[1]-4,p[1],.05);
    }
    await activateAt("#roomPlan",project(anchors.packing));const plan=await dataset("#roomPlan");
    const physicalLinks=await evaluate(`['#packingForm','#roomPackingNote'].map(s=>{
      const a=document.querySelector(s+' a[href="Packing-Fleet.html"]');
      if(!a||a.href!==new URL('Packing-Fleet.html',location.href).href)throw Error('Portal fleet review URL');
      return a.getAttribute('href');})`);
    assert.equal(plan.mode,"layout-only");assert.equal(plan.area,"packing");assert.deepEqual(JSON.parse(plan.worldBounds),world);
    for(const key of ["x","y","frame"])assert.ok(!(key in plan));
    const cleared=await evaluate(`({authority:roomAuthority.textContent,record:[roomRun,roomPacket,roomTarget,roomStamp].map(e=>e.textContent),
      hidden:[roomPlay,roomPolicy,roomChart,roomLoss,roomResult].every(e=>e.getClientRects().length===0),
      w:roomPlan.clientWidth,h:roomPlan.clientHeight,legendHidden:document.querySelector('#roomPlanPanel p').hidden,ink:annexInk,
      overflow:document.querySelector('#control-room').scrollWidth-document.querySelector('#control-room').clientWidth})`);
    assert.equal(cleared.authority,"Planning layout");assert.deepEqual(cleared.record,["","","",""]);
    assert.ok(cleared.hidden&&cleared.legendHidden&&cleared.overflow<=1);
    assert.equal(cleared.ink.route,false);assert.deepEqual(cleared.ink.dots,[]);
    // Hiding the recorded chart releases extra room for the planning map.
    const scale=Math.min((cleared.w-28)/(world[1]-world[0]),(cleared.h-30)/(world[3]-world[2]));
    for(const f of layout.fixtures){const [a,b]=f.center_xy_m,[dx,dy]=f.size_xy_m;
      const expected=[cleared.w/2+(a-dx/2-(world[0]+world[1])/2)*scale,cleared.h/2-(b+dy/2-(world[2]+world[3])/2)*scale,dx*scale,dy*scale];
      assert.ok(cleared.ink.boxes.some(box=>box.every((v,j)=>Math.abs(v-expected[j])<=.05)),f.id+" 2D footprint");}
    for(const f of layout.floor_features){
      const from=f.profile_xz_m[0][0],to=f.profile_xz_m.at(-1)[0],north=f.center_y_m+f.width_y_m/2;
      const expected=[cleared.w/2+(from-(world[0]+world[1])/2)*scale,cleared.h/2-(north-(world[2]+world[3])/2)*scale,
        (to-from)*scale,f.width_y_m*scale];
      assert.ok(cleared.ink.boxes.some(box=>box.every((v,j)=>Math.abs(v-expected[j])<=.05)),f.id+" 2D floor feature");
    }
    await shot(device+"-plan",device==="phone"?"#roomPlanPanel":null);
    const restored={};
    for(const cell of ["cell-b","service","cell-a"]){
      await choose(cell);const p=await dataset("#roomPlan"),id=await val("#roomRun"),authority=await val("#roomAuthority");
      assert.equal(p.mode,"recorded");assert.equal(p.area,cell);const index=Number(p.frame);assert.ok(Number.isInteger(index));
      if(cell==="service"){
        assert.equal(id,data.scout.mission);assert.equal(authority,"Host reference");
        const o=data.floor_plan.scout_origin_xy_m,pos=data.scout.frames[index][1][0];
        equalNear(+p.x,o[0]+pos[0],1e-7);equalNear(+p.y,o[1]+pos[1],1e-7);
      }else{
        const run=data.runs.find(r=>r.run_id===id);assert.equal(run.station,cell);
        const row=run.samples[index];equalNear(+p.x,row[fields.x],1e-7);equalNear(+p.y,row[fields.y],1e-7);
        assert.equal(authority,row[fields.authority]==="QNX"?"QNX motion governor":"Host actuator");
        assert.ok((await val("#roomPacket")).includes("Command  "+(row[fields.command]??"—")));
      }
      assert.ok(await evaluate("annexInk.route&&annexInk.dots.length>0"));restored[cell]={run_id:id,frame:index,authority};
      await activateAt("#room3d");
      await until(()=>evaluate(`floorMap.dataset.run===${q(id)}&&floorMap.dataset.area===${q(cell)}`),"restore measured world");
      await activateAt("#room2d");
    }
    await choose("packing");
    assert.match(await val("#roomTrafficLink"),/two carriers/i);
    await activateAt("#roomTrafficLink");
    await until(()=>evaluate("location.hash==='#traffic'&&!document.querySelector('#control-room').open"),"open separate shared aisle");
    assert.equal((await dataset("#fleetReadout")).run,trafficSource.run_id);
    assert.ok(await evaluate("fleetA.dataset.capMps!==undefined&&fleetB.dataset.capMps!==undefined"));
    await shot(device+"-traffic",device==="phone"?"#fleetReadout":"#workingViews");
    await evaluate("history.back()");
    await until(()=>evaluate("location.hash==='#control-room'&&document.querySelector('#control-room').open"),"browser back to operations");
    assert.equal(await val("#roomAuthority"),"Planning layout");
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
    await until(()=>evaluate("location.hash==='#floor'&&!document.querySelector('#control-room').open&&factoryOrbitPanel.closest('#floor')"),"return to dispatch");
    receipt.viewports[device]={size:[width,height],instances:scene.instances,fixture_instances:scene.fixtureCounts,
      whole_hall_max_abs_ndc:+scene.cornerMax.toFixed(5),pin_projection_error_percent:+scene.pin_error_percent.toFixed(6),
      gl_renderer:scene.renderer,gl_error:scene.gl_error,plan_hit_station:"D",planning_authority:cleared.authority,
      floor_surfaces:scene.floorSurfaces,
      recorded_overlay_cleared:true,portal_rays:portals,restored,traffic_run:trafficSource.run_id,returned_to_floor:true,
      deep_link:"#packing",clicked_orbit_pins:["cell-a","cell-b","service","packing"],compact_pins:compact,
      physical_replay_links:physicalLinks};
  }
  assert.deepEqual(exceptions,[]);
});
if(probe)process.exit(0);
await checkReceipt(receipt);
await writeFile(path.join(out,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
console.log(`PASS ${Object.keys(receipt.images).length} screenshots. Offline 3D and 2D station D and recorded A/B/C. HTML ${receipt.html_sha256}.`);
