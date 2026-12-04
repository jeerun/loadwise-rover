// node operator_ui/check_focus_lens.mjs PYTHON CHROME STAGED_ROOT baseline|candidate [OUT]
// node operator_ui/check_focus_lens.mjs --check [OUT]
// Append --dock to either invocation for the matched dock-material A/B.
// For a published candidate use the exact public root and an untracked OUT under
// build/ containing the verified baseline.json and its two JPEGs for comparison.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {deflateSync, inflateSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";
import {testClock} from "./fleet_review_clock.mjs";

const dock=process.argv.includes("--dock");
const [python, chrome, url, edition, output] = process.argv.slice(2).filter(arg=>arg!=="--dock");
const dir = (python === "--check" ? chrome : output) || "results/endurance-review/twin-mobile-pick/focus-lens";
const publicRoot = "https://jeerun.github.io/loadwise-rover/";
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const native = JSON.parse(await readFile("results/endurance-v2/square-dispatch/report.json"));
const ids = ["forklift", "forklift-2"];
const sequences = [99, 65];
const matchedTime = 12;
const sampleWidth = 240, sampleHeight = 135;
const firstFocus = dock ? JSON.parse(await readFile("results/endurance-review/twin-mobile-pick/focus-lens/candidate.json")) : null;

async function verify(report) {
  assert.equal(report.schema, "loadwise-focus-lens/1");
  assert.deepEqual(report.viewport, [1920, 1080]);
  assert.equal(report.native_run, native.run_id);
  assert.ok(report.graphics.renderer && report.graphics.version);
  assert.equal(report.map_return, true);
  assert.deepEqual(report.map_light_before, report.map_light_after, "Map keeps its own directional light and shadow projection");
  assert.deepEqual(report.exceptions, []);
  if (report.edition === "candidate" || dock) {
    assert.match(report.drive_edition_sha256, /^[0-9a-f]{64}$/);
    const {floors, walls, loads} = report.workshop.finishes;
    assert.ok(floors > 0 && walls > 0, "Factory floor and wall materials are installed");
    assert.equal(loads, ids.length);
    for (const id of ids) {
      const label = report.workshop.lids[id];
      assert.equal(label.count, 1, "Exactly one visible lid label belongs to " + id);
      assert.equal(label.on_cargo, true);
      assert.equal(label.material, "Pallet gross-mass print");
      assert.deepEqual(label.texture_size, [384,256]);
      assert.equal(label.cargo_mass_kg, 33);
    }
  }
  if (dock) {
    assert.equal(report.comparison, "dock-surfaces/1");
    assert.deepEqual(report.shader_errors, []);
    if (report.edition === "baseline") {
      assert.equal(report.manifest_sha256, firstFocus.manifest_sha256);
      assert.equal(report.drive_edition_sha256, firstFocus.drive_edition_sha256);
      assert.equal(report.workshop.dock,null);
    } else {
      const detail=report.workshop.dock;
      for (const m of ["Court / curb","Court / steel","Court / galv","Dock enamel and powder coat"])
        assert.ok(detail.materials.includes(m),m);
      assert.ok(detail.footprints>0 && detail.anchors>0);
      assert.equal(detail.footprints,detail.shade_quads);
      assert.equal(detail.anchors,detail.drawn_caps);
    }
  }
  for (const [index, id] of ids.entries()) {
    const s = report.lenses[id], f = s.frame;
    const route = native.cases.find(c => c.seq === sequences[index]);
    assert.deepEqual([s.order.seq,s.order.mode,s.order.from,s.order.to,s.order.decision,s.order.run_id],
      [route.seq,"RECORDED_QNX",route.origin_station,route.destination,"ADMIT",native.run_id]);
    assert.equal(f.vehicle, id);
    assert.ok(Math.abs(f.elapsed_s - matchedTime) < 1e-6);
    assert.deepEqual(f.xy_m, s.actor_xy);
    assert.deepEqual(f.local_mount_m, [.28, 0, .916]);
    assert.ok(s.width > report.preview[id].width && s.height > report.preview[id].height);
    assert.equal(s.file_sha256, hash(await readFile(join(dir,s.file))));
    const pixels = inflateSync(Buffer.from(s.rgb_zlib,"base64"));
    assert.equal(pixels.length, sampleWidth*sampleHeight*3);
    assert.ok(pixels.some(value => value !== pixels[0]));
    if (report.edition === "candidate" || dock) {
      assert.equal(s.shadow_view, "vehicle");
      assert.equal(report.preview[id].shadow_view, "factory");
    }
    if(dock)assert.deepEqual([s.width,s.height],[1280,720]);
  }
  const c=report.cadence;
  assert.ok(c.frame_stamps_ms.length>1 && c.end_sim_s>c.start_sim_s && c.xy_distance_m>0);
  assert.ok(c.frame_stamps_ms.every((t,i,a)=>i===0 || t>a[i-1]));
  assert.ok(c.median_interval_ms>0 && c.p95_interval_ms>=c.median_interval_ms);
}

function compare(base, candidate) {
  assert.equal(base.browser, candidate.browser);
  assert.deepEqual(base.graphics, candidate.graphics);
  assert.deepEqual(base.viewport, candidate.viewport);
  const differences={};
  for (const id of ids) {
    const a=base.lenses[id], b=candidate.lenses[id];
    for (const key of ["vehicle","xy_m","heading_rad","eye_m","forward","local_mount_m","pitch_rad","elapsed_s"]) {
      assert.deepEqual(a.frame[key],b.frame[key],id+" "+key);
    }
    assert.deepEqual(a.order,b.order);
    const left=inflateSync(Buffer.from(a.rgb_zlib,"base64")), right=inflateSync(Buffer.from(b.rgb_zlib,"base64"));
    let error=0, changed=0;
    for(let i=0;i<left.length;i+=3){
      const d=Math.abs(left[i]-right[i])+Math.abs(left[i+1]-right[i+1])+Math.abs(left[i+2]-right[i+2]);
      error+=d;
      if(d>0)changed++;
    }
    differences[id]={mean_abs_rgb:error/left.length,changed_pixels:changed,compared_pixels:left.length/3};
    assert.ok(changed>0,id+" candidate must change pixels at this pose");
  }
  return differences;
}

async function acquire() {
  assert.ok(["baseline","candidate"].includes(edition), "Choose baseline or candidate");
  const root=new URL(url);
  const published = root.href === publicRoot;
  if (published) {
    assert.ok(edition === "candidate" && /^build[\\/]/.test(output || "") &&
      !output.split(/[\\/]/).includes(".."), "Use a scratch directory under build/ for a published candidate");
  } else {
    assert.ok(root.protocol === "http:" && root.pathname.endsWith("/") &&
      ["127.0.0.1","localhost","[::1]"].includes(root.hostname), "Use a loopback stage or the exact public root");
  }
  const manifestResponse=await fetch(new URL("manifest.json",root));
  assert.ok(manifestResponse.ok);
  const bytes=Buffer.from(await manifestResponse.arrayBuffer());
  const manifest=JSON.parse(bytes), page="submission/Fleet-Orders.html";
  const report={schema:"loadwise-focus-lens/1",edition,viewport:[1920,1080],native_run:native.run_id,
    manifest_sha256:hash(bytes),served_page_sha256:manifest.files[page].sha256,
    scope:"Local Chrome desktop. The normal delivery form admits two recorded QNX routes. Only the fleet animation clock is stepped for matched photos, then released for a wall-clock sample. The interval is measured between observed new canvas frames, including rendering and browser scheduling.",preview:{},lenses:{}};
  if (published) report.public_url = root.href;
  assert.equal(hash(Buffer.from(await (await fetch(new URL(page,root))).arrayBuffer())),report.served_page_sha256);
  if(dock) {
    report.comparison="dock-surfaces/1";
    report.scope+=" For the dock comparison, both mounted cameras use the same 1280 × 720 pixel surface so toolbar dimensions cannot change the framing.";
  }
  if (edition==="candidate" || dock) {
    const path="submission/forklift-drive-edition.json";
    report.drive_edition_sha256=hash(Buffer.from(await (await fetch(new URL(path,root))).arrayBuffer()));
    assert.equal(report.drive_edition_sha256,manifest.files[path].sha256);
  }
  await mkdir(dir,{recursive:true});
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions,logs,onEvent})=>{
    report.browser=info.product;
    const compileErrors=[];
    if(dock) {
      await cdp("Log.enable");
      onEvent("Runtime.consoleAPICalled",msg=>{
        const text=msg.args?.map(a=>a.value||a.description||"").join(" ")||"";
        if(msg.type==="error" && /shader|webgl|glsl/i.test(text))compileErrors.push(text);
      });
    }
    await cdp("Emulation.setDeviceMetricsOverride",{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
    await cdp("Page.navigate",{url:new URL(page+"?drive=curves",root).href});
    await until(()=>evaluate("!!window.squareFleetInspection && !deliverySend.disabled && fleetCameras.dataset.ready==='true' && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),"dispatch ready");
    if(dock) {
      await until(()=>evaluate("!!window.fleetEnvironmentInspection?.()?.atlas?.enabled"),"finished dock architecture");
      if(edition==="candidate")await until(()=>evaluate("fleetVehicleCameraScene().world.userData.dockSurfaces?.materials.includes('Dock enamel and powder coat')"),"verified dock surface script");
      await evaluate("(()=>{const s=document.createElement('style');s.textContent='#fleetCameraPicture{width:1280px!important;height:720px!important;max-width:none!important;max-height:none!important;flex:none!important}';document.head.append(s)})()");
    }
    assert.ok(await evaluate("opticsClock.matched>0 && squareFleetInspection().time_s===0"));
    async function press(selector) {
      const pos=await until(()=>evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e||e.disabled)return false;
        e.scrollIntoView({block:'center',behavior:'instant'});const r=e.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
        return e.contains(document.elementFromPoint(x,y)) && {x,y};})()`),"visible "+selector,12000);
      for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...pos,button:"left",clickCount:1});
    }
    const choose=(control,value)=>evaluate(`(()=>{const e=document.getElementById(${JSON.stringify(control)});
      if(![...e.options].some(o=>!o.disabled && o.value===${JSON.stringify(value)}))throw Error("Missing option");
      e.value=${JSON.stringify(value)};e.dispatchEvent(new Event('change',{bubbles:true}));return true;})()`);
    await choose("fleetRate","4");
    await choose("deliveryLoad","loaded-pallet");
    for(const [i,to] of ["shipping","packing"].entries()){
      await choose("deliveryTo",to);
      await press("#deliverySend");
      await until(()=>evaluate("squareFleetInspection().history.length==="+(i+1)),"recorded delivery");
    }
    await press("#mapSizeToggle");
    await evaluate("opticsClock.target="+(1000+matchedTime*250));
    report.graphics=await evaluate(`(()=>{const gl=document.getElementById("world").getContext("webgl2"), ext=gl.getExtension("WEBGL_debug_renderer_info");
      return {renderer:gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL||gl.RENDERER),version:gl.getParameter(gl.VERSION)};})()`);
    const inspectMapLight=()=>evaluate(`(()=>{const l=fleetVehicleCameraScene().world.children.find(x=>x.isDirectionalLight&&x.castShadow);
      const c=l.shadow.camera;return {visible:l.visible,position:l.position.toArray(),target:l.target.position.toArray(),map:l.shadow.mapSize.toArray(),
        projection:[c.left,c.right,c.top,c.bottom,c.near,c.far]};})()`);
    const tile=id=>"[data-camera-preview='"+id+"']";
    async function ready(selector,id) {
      return until(()=>evaluate(`(()=>{const c=document.querySelector(${JSON.stringify(selector)}), s=JSON.parse(c?.dataset.cameraSample||"null");
        return c?.checkVisibility() && c.dataset.cameraStatus==="ready" && s?.vehicle===${JSON.stringify(id)} && Math.abs(s.elapsed_s-${matchedTime})<1e-6;})()`),"matched frame on "+selector,60000);
    }
    for(const id of ids){
      const selector=tile(id)+" canvas";
      await ready(selector,id);
      report.preview[id]=await evaluate(`(()=>{const c=document.querySelector(${JSON.stringify(selector)});return {width:c.width,height:c.height,shadow_view:c.dataset.shadowView||null};})()`);
    }
    report.map_light_before=await inspectMapLight();
    if (edition==="candidate" || dock) {
      report.workshop=await evaluate(`(()=>{
        const {world,rigs}=fleetVehicleCameraScene(), state=squareFleetInspection(), lids={};
        for(const id of ${JSON.stringify(ids)}) {
          const visible=[];
          rigs.get(id).traverseVisible(node=>{
            if(node.isMesh && node.name==="Gross mass / cargo lid")visible.push(node);
          });
          const sticker=visible[0], image=sticker?.material.map?.image;
          lids[id]={count:visible.length,on_cargo:sticker?.parent.name==="pallet/load",
            material:sticker?.material.name,texture_size:image?[image.width,image.height]:[],
            cargo_mass_kg:state.vehicles.find(v=>v.id===id).cargo_aboard?.mass_kg};
        }
        const report={finishes:world.userData.pairedFinishes||{},lids};
        if(${dock}) {
          const dock=world.userData.dockSurfaces;
          report.dock=dock?{...dock,shade_quads:world.getObjectByName('Dock foot contact')?.geometry.index.count/6,
            drawn_caps:world.getObjectByName('Bolted receiver feet')?.count}:null;
        }
        return report;
      })()`);
    }
    for(const [index,id] of ids.entries()){
      await press(index===0?tile(id):"[data-camera-switch='"+id+"']");
      await ready("#fleetCameraPicture",id);
      const capture=await evaluate(`(()=>{const c=fleetCameraPicture, f=JSON.parse(c.dataset.cameraSample), state=squareFleetInspection();
        const thumb=document.createElement("canvas");thumb.width=${sampleWidth};thumb.height=${sampleHeight};
        const ctx=thumb.getContext("2d");ctx.drawImage(c,0,0,thumb.width,thumb.height);
        const rgba=ctx.getImageData(0,0,thumb.width,thumb.height).data, rgb=[];
        for(let i=0;i<rgba.length;i+=4)rgb.push(rgba[i],rgba[i+1],rgba[i+2]);
        const order=state.history.find(o=>o.vehicle===f.vehicle);
        return {frame:f,actor_xy:state.vehicles.find(v=>v.id===f.vehicle).xy,width:c.width,height:c.height,
          order:{seq:order.seq,mode:order.mode,from:order.from,to:order.to,decision:order.decision,run_id:order.run_id},
          shadow_view:c.dataset.shadowView||null,rgb,jpeg:c.toDataURL("image/jpeg",.92).split(",")[1]};})()`);
      const {rgb,jpeg,...s}=capture;
      s.file=edition+"-"+id+".jpg";
      const photo=Buffer.from(jpeg,"base64");
      await writeFile(join(dir,s.file),photo);
      s.file_sha256=hash(photo);
      s.rgb_zlib=deflateSync(Buffer.from(rgb)).toString("base64");
      report.lenses[id]=s;
    }
    await choose("fleetRate","1");
    await evaluate("opticsClock.real=true");
    report.cadence=await evaluate(`(async()=>{
      const c=fleetCameraPicture;
      await new Promise(r=>setTimeout(r,500));
      const started=performance.now(),rows=[];let previous=-1;
      await new Promise(resolve=>{function observe(now){
        const f=JSON.parse(c.dataset.cameraSample);
        if(previous!==f.frame){rows.push({ms:now-started,t:f.elapsed_s,xy:f.xy_m});previous=f.frame;}
        if(now-started>=5000)resolve();else requestAnimationFrame(observe);
      }requestAnimationFrame(observe);});
      const gaps=rows.slice(1).map((r,i)=>r.ms-rows[i].ms).sort((a,b)=>a-b),q=p=>gaps[Math.floor((gaps.length-1)*p)];
      return {vehicle:"forklift-2",frame_stamps_ms:rows.map(r=>r.ms),median_interval_ms:q(.5),p95_interval_ms:q(.95),
        start_sim_s:rows[0].t,end_sim_s:rows.at(-1).t,xy_distance_m:Math.hypot(...rows[0].xy.map((v,i)=>v-rows.at(-1).xy[i]))};
    })()`);
    await press("#fleetCameraBack");
    report.map_return=await until(()=>evaluate("fleetCameras.dataset.view==='map' && fleetCameraView.hidden && squareFleetInspection().history.length===2"),"two orders survive returning to map");
    report.map_light_after=await inspectMapLight();
    report.exceptions=[...exceptions];
    if(dock)report.shader_errors=[...compileErrors,...logs.filter(x=>x.level==="error"&&/shader|webgl|glsl/i.test(x.text)).map(x=>x.text)];
  });
  await verify(report);
  if(edition==="candidate")report.matched=compare(await readReport("baseline"),report);
  await writeFile(join(dir,edition+".json"),JSON.stringify(report,null,2)+"\n");
  console.log("PASS",edition,"focused cameras",report.cadence.median_interval_ms,report.cadence.p95_interval_ms,"ms");
}
const readReport=async name=>JSON.parse(await readFile(join(dir,name+".json")));
if(python==="--check"){
  const base=await readReport("baseline"), after=await readReport("candidate");
  await verify(base);await verify(after);
  assert.deepEqual(compare(base,after),after.matched);
  console.log("PASS matched focus lens photos, camera scope, map return and moving frames");
}else await acquire();
