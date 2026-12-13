// Open the public paired shift and place its two pallets using the actual map controls.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile, mkdir, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {gunzipSync} from "node:zlib";
import {withBrowser, until} from "./chromium.mjs";
import {environmentSource} from "./factory_environment_source.mjs";

const [python, chrome, url, dest] = process.argv.slice(2);
const original = "results/endurance-review/twin-mobile-pick/paired-entry";
const directory = python === "--check" ? chrome || original : dest || "build/paired-entry";
const sha = b => createHash("sha256").update(b).digest("hex");
const json = async name => JSON.parse(await readFile(name));
const native = "results/endurance-v2/square-dispatch/";
const routes = await json(native + "report.json");
const journal = JSON.parse(gunzipSync(await readFile(native + "wire.json.gz")));
const scenario = "submission/Run-Forklifts.html";
const publicScript = "submission/paired-dispatch.js";
const map = "submission/Fleet-Orders.html";
const driveMap = "Fleet-Orders.html?drive=curves";
const site = await json("sim/factory_square.json");
const sourceHashes = {};
for (const [publicPath, local] of [[scenario,"operator_ui/static/paired_dispatch.html"],
  ["submission/fleet-operator.css","operator_ui/static/fleet-operator.min.css"],
  [publicScript,"operator_ui/static/paired_dispatch.js"],
  ["submission/paired-optics.min.js","operator_ui/static/paired-optics.min.js"],
  ["submission/forklift-drive.min.js","operator_ui/static/forklift-drive.min.js"],
  ["submission/factory-environment.min.js","operator_ui/static/factory-environment.min.js"]]) {
  sourceHashes[publicPath] = sha((await readFile(local, "utf8")).replaceAll("\r\n","\n"));
}
const mapDigest = sha(await readFile(map));
const expected = [[1,"forklift","packing","shipping",99], [2,"forklift-2","storage","packing",65]];
const image = "paired-map.jpg";
const cameraImage = "paired-cameras.jpg";
const phoneImage = "paired-cameras-phone.jpg";

function onPath(xy, route, turns) {
  assert.ok(xy.length === 2 && xy.every(Number.isFinite));
  const path=route.xy_m;
  if(path.slice(1).some(([x,y],i) => {
    const [x0,y0] = path[i], dx = x-x0, dy = y-y0;
    const t = Math.min(1,Math.max(0,((xy[0]-x0)*dx+(xy[1]-y0)*dy)/(dx*dx+dy*dy)));
    return Math.hypot(xy[0]-x0-t*dx,xy[1]-y0-t*dy) < 1e-6;
  })) return true;
  // A truck rounds a junction inside the two admitted corridors. The independent
  // curved-travel test checks the exact spiral, swept volume and steering rate.
  const width=edge=>site.edges.find(e=>e.id===edge).width_m;
  const spec=site.vehicles.forklift;
  return turns.some(turn=>{
    const i=route.waypoints.indexOf(turn.waypoint);
    if(i<1 || i>=path.length-1)return false;
    const [x,y]=path[i],e=[x-path[i-1][0],y-path[i-1][1]],f=[path[i+1][0]-x,path[i+1][1]-y];
    const u=-((xy[0]-x)*e[0]+(xy[1]-y)*e[1])/Math.hypot(...e);
    const w=((xy[0]-x)*f[0]+(xy[1]-y)*f[1])/Math.hypot(...f);
    const corridor=Math.min(width(route.edge_ids[i-1]),width(route.edge_ids[i]))/2 - spec.width_m/2 - spec.margin_m;
    return Math.abs(e[0]*f[0]+e[1]*f[1])<1e-8 && Math.min(u,w)>=-1e-6 &&
      Math.max(u,w)<=turn.trim_m+1e-6 && Math.min(u,w)<=corridor+1e-6;
  });
}

function verifyLenses(view, narrow, turns) {
  assert.deepEqual(view.viewport, narrow ? [390,844] : [1440,900]);
  assert.equal(view.input,narrow ? "touch" : "mouse");
  assert.equal(view.close,narrow ? "button" : "Escape");
  assert.equal(view.restored,true);
  assert.deepEqual(view.ticks_closed[0],view.ticks_closed[1]);
  assert.ok(view.clock_closed[1] - view.clock_closed[0] > .4);
  const [first,last] = view.samples;
  for (const sample of [first,last]) {
    assert.equal(sample.overflow,0);
    assert.deepEqual(sample.lenses.map(c=>c.vehicle).sort(),["forklift","forklift-2"]);
    assert.equal(new Set(sample.lenses.map(c=>c.pixels)).size,2,"Distinct front-camera pixels");
  }
  for (const [,id,,,seq] of expected) {
    const path=routes.cases.find(c=>c.seq===seq);
    const a=first.lenses.find(c=>c.vehicle===id), b=last.lenses.find(c=>c.vehicle===id);
    for(const c of [a,b]) {
      assert.ok(c.visible && c.status==="ready" && c.frame>=1);
      assert.ok(c.colors>=8 && c.width>=(narrow?160:500) && c.height>=(narrow?90:220));
      assert.ok(c.xy.every(Number.isFinite) && onPath(c.xy,path,turns[id]));
      assert.ok(c.eye.length===3 && c.eye.every(Number.isFinite) && c.eye[2]>0);
      assert.ok(Math.abs(Math.hypot(...c.forward)-1)<1e-6);
    }
    assert.ok(b.frame>a.frame && b.time_s>a.time_s);
    assert.ok(Math.hypot(b.xy[0]-a.xy[0],b.xy[1]-a.xy[1])>.05,"Front-camera pose advanced");
  }
}

async function verify(r, jpg, splitJpg, phoneJpg, expectedSources=sourceHashes) {
  assert.equal(r.schema,"loadwise-paired-shift-entry/4");
  assert.deepEqual(r.served,expectedSources);
  assert.equal(r.map_application_sha256,mapDigest);
  assert.match(r.driving_application_sha256,/^[0-9a-f]{64}$/);
  assert.equal(r.environment_sha256,expectedSources["submission/factory-environment.min.js"]);
  assert.equal(r.native_run,routes.run_id);
  assert.equal(r.native_wire_sha256,sha(await readFile(native+"wire.json.gz")));
  assert.deepEqual(r.viewport,[1440,900]);
  assert.deepEqual(r.entry, {frame:driveMap,study:"Twin-Mobile-Pick.html?case=offset",new_shift:driveMap,
    expanded:true,scope:"browser kinematics",model:"forklift-corner/1",environment:"industrial-floor/1",
    environment_integrity:"sha256-"+Buffer.from(r.environment_sha256,"hex").toString("base64"),rate:1,source:"moving"});
  assert.deepEqual(r.final.orders.map(o=>[o.order,o.vehicle,o.from,o.to,o.seq]),expected);
  const moving = r.samples;
  assert.equal(moving.length,2);
  assert.ok(moving[1].time_s > moving[0].time_s + 1);
  for (const [i,[order,id,from,to,seq]] of expected.entries()) {
    const canonical = routes.cases.find(c=>c.seq===seq);
    const wire = journal.find(w=>w.case===canonical.case);
    assert.deepEqual([canonical.origin_station,canonical.destination,canonical.decision,canonical.vehicle],[from,to,"ADMIT","forklift"]);
    assert.deepEqual(r.wire[id],[wire.request,wire.command]);
    const job = r.final.orders[i];
    assert.deepEqual([job.mode,job.run_id,job.loaded_kg],[ "RECORDED_QNX",routes.run_id,33]);
    assert.ok(job.requested_at <= job.loaded_at && job.loaded_at <= moving[0].time_s &&
      moving[1].time_s < job.arrived_at && job.arrived_at <= job.placement_started_at && job.placement_started_at < job.placed_at);
    for (const s of moving) {
      const v = s.trucks.find(v=>v.id===id);
      assert.deepEqual([v.state,v.seq,v.cargo],["Moving",seq,33]);
      assert.ok(onPath(v.xy,canonical,r.turns[id]),id+" is on its admitted route");
      assert.ok(Number.isFinite(v.eta_s) && v.eta_s > 0);
    }
    const a = moving[0].trucks[i], b = moving[1].trucks[i];
    assert.ok(a.eta_s>b.eta_s && Math.hypot(b.xy[0]-a.xy[0],b.xy[1]-a.xy[1])>.4);
    const tile = r.monitor.find(t=>t.vehicle===id);
    assert.ok(tile.order===order && tile.seq===seq && tile.n_points>=2);
    const preview = r.cameras.find(v=>v.id===id);
    assert.equal(preview.status,"ready");
    assert.ok(preview.frame>0 && onPath(preview.xy,canonical,r.turns[id]));
  }
  assert.deepEqual(r.ready,[1,2]);
  assert.deepEqual(r.after_first, {inventory:[1],still_loaded:[2],ready:[2]});
  assert.deepEqual(r.trusted_places,[1,2]);
  assert.deepEqual(r.final.inventory,expected.map(([order,vehicle,,station])=>({order,vehicle,station,mass_kg:33})));
  assert.equal(r.final.orders[0].placed_at <= r.final.orders[1].placement_started_at,true);
  verifyLenses(r.split,false,r.turns);
  verifyLenses(r.narrow_split,true,r.turns);
  assert.equal(r.screenshot_sha256,sha(jpg));
  assert.equal(r.camera_screenshot_sha256,sha(splitJpg));
  assert.equal(r.phone_screenshot_sha256,sha(phoneJpg));
  assert.deepEqual(r.exceptions,[]);
}

if (python==="--check") {
  const receipt=await readFile(join(directory,"receipt.json"));
  const expectedSources={...sourceHashes};
  expectedSources["submission/factory-environment.min.js"]=await environmentSource(receipt);
  if(sha(receipt)==="0b58637401af1e3bea3a7cdd9bdcf2eebeb626e2db9c4376a679f1df4736c60d"){
    const archived="results/endurance-review/twin-mobile-pick/curved-travel/source-f41c5c19/forklift-drive.min.js";
    expectedSources["submission/forklift-drive.min.js"]=sha(await readFile(archived));
    expectedSources["submission/fleet-operator.css"]=sha(await readFile(join(original,"fleet-operator.css")));
  }
  await verify(JSON.parse(receipt), await readFile(join(directory,image)),
    await readFile(join(directory,cameraImage)),await readFile(join(directory,phoneImage)), expectedSources);
  console.log("PASS paired shift, two native route exchanges, simultaneous motion and independently confirmed placements.");
} else {
  assert.ok(python && chrome && /^https?:\/\//.test(url),"Usage: PYTHON CHROME STAGED_ROOT [OUT] or --check [OUT]");
  assert.notEqual(resolve(directory),resolve(original),"Choose a new output folder to preserve the original paired run");
  const rootUrl=new URL(url.endsWith("/") ? url : url+"/");
  const required=async file=>{
    const res=await fetch(new URL(file,rootUrl));
    assert.equal(res.status,200,"Required release file "+file);
    return Buffer.from(await res.arrayBuffer());
  };
  const served={};
  for(const file of Object.keys(sourceHashes)) served[file]=sha(await required(file));
  assert.deepEqual(served,sourceHashes,"The tested scenario must match the editable source");
  assert.ok((await required(map)).toString("utf8").includes('data-offline-sha256="'+mapDigest+'"'));
  await withBrowser(python,chrome,async ({cdp,evaluate,exceptions,info})=>{
    await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    async function openShift() {
      await cdp("Page.navigate",{url:new URL(scenario,rootUrl).href});
      await until(async()=>{const pair=await evaluate("({state:document.body?.dataset.pair,reason:document.getElementById('pairStatus')?.textContent})");
        assert.notEqual(pair.state,"held",pair.reason);return pair.state==="ready";},"paired launch");
    }
    await openShift();
    const inside = (fn,...args) => evaluate("document.getElementById('pairFloor').contentWindow.eval("+
      JSON.stringify("("+fn.toString()+")("+args.map(a=>JSON.stringify(a)).join(",")+")")+")");
    const $snapshot = ()=>inside(()=>{
      const s=squareFleetInspection();
      return {time_s:s.time_s,trucks:["forklift","forklift-2"].map(id=>{const v=s.vehicles.find(a=>a.id===id);
        return {id,xy:v.xy,seq:v.seq,cargo:v.cargo_aboard?.mass_kg,state:v.state,eta_s:v.eta_remaining_s};})};
    });
    const staged=JSON.parse(await required("manifest.json"));
    const r={schema:"loadwise-paired-shift-entry/4",browser:info.product,viewport:[1440,900],served,
      driving_application_sha256:staged.forklift_driving_application_sha256,
      environment_sha256:staged.factory_environment_sha256,
      map_application_sha256:mapDigest,native_run:routes.run_id,native_wire_sha256:sha(await readFile(native+"wire.json.gz"))};
    await until(()=>inside(()=>!!window.fleetEnvironmentInspection?.()?.version),"factory environment installed");
    r.entry=await inside(()=>({frame:window.frameElement.getAttribute("src"),study:document.getElementById("deliveryLiftLink").getAttribute("href"),
      new_shift:parent.document.querySelector("header a").getAttribute("href"),expanded:!!document.querySelector(".mapExpanded"),
      scope:squareFleetInspection().physical_motion_source,model:document.documentElement.dataset.driveEdition,
      environment:window.fleetEnvironmentInspection().version,
      environment_integrity:document.querySelector('script[src="factory-environment.min.js"]').integrity,
      rate:squareFleetInspection().rate,source:document.getElementById("motionSource").value}));
    await inside(()=>{window.placeInputs=[];document.addEventListener("click",e=>{
      const button=e.target.closest("[data-handoff-order]"); if(button&&e.isTrusted)placeInputs.push(Number(button.dataset.handoffOrder));
    },true);});
    const moving = async after => until(async()=>{const s=await $snapshot();
      return s.time_s > after && s.trucks.every(t=>t.state==="Moving") && s;
    },"both trucks travelling after "+after);
    const a=await moving(0), b=await moving(a.time_s+2);
    r.samples=[a,b];
    r.turns=await inside(()=>Object.fromEntries(squareFleetInspection().vehicles.filter(v=>v.kind==="forklift").map(v=>[v.id,v.turn_motion.turns])));
    r.wire=await until(()=>inside(()=>{
      const articles=[...document.querySelectorAll("#fleetWireConsole .wireEntry")];
      const pairs=articles.map(n=>[n.dataset.vehicle,[...n.querySelectorAll("code")].map(c=>c.textContent)]);
      return pairs.length===2 && pairs.every(([,v])=>v.length===2) && Object.fromEntries(pairs);
    }),"both original native exchanges");
    r.monitor=await inside(()=>[...document.querySelectorAll(".motionFleetRow")].map(b=>({vehicle:b.dataset.vehicle,
      order:+b.dataset.order,seq:+b.dataset.seq,n_points:b.querySelector("polyline").points.length})));
    r.cameras=await until(()=>inside(()=>{const v=[...document.querySelectorAll("#fleetCameraPreviews canvas")].map(c=>{
      const s=JSON.parse(c.dataset.cameraSample||"null");
      return {id:c.dataset.cameraVehicle,status:c.dataset.cameraStatus,frame:s?.frame,xy:s?.xy_m};
    });return v.length===2 && v.every(c=>c.status==="ready") && v;}),"two actual rendered onboard previews");
    const screenshot=async()=>Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:83})).data,"base64");
    const jpg=await screenshot();
    async function toggleSplit(touch) {
      const point=await evaluate(`(()=>{const el=document.querySelector("#pairCameras"),r=el.getBoundingClientRect();
        const x=r.left+r.width/2,y=r.top+r.height/2;
        if(el.disabled || document.elementFromPoint(x,y)!==el)throw Error("Blocked camera toggle");
        return {x,y};})()`);
      if(touch) {
        await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
        await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      } else {
        for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...point,button:"left",clickCount:1});
      }
    }
    function lensSample() {
      const panel=document.getElementById("pairLenses");
      if(panel.hidden)return false;
      const lenses=[];
      for(const c of panel.querySelectorAll("canvas")) {
        const sample=JSON.parse(c.dataset.cameraSample||"null");
        if(c.dataset.cameraStatus!=="ready" || !sample)return false;
        const rect=c.getBoundingClientRect();
        const tile=document.createElement("canvas");tile.width=16;tile.height=12;
        const ctx=tile.getContext("2d");ctx.drawImage(c,0,0,16,12);
        const rgba=ctx.getImageData(0,0,16,12).data, colors=new Set();
        let pixelHash=2166136261;
        for(let i=0;i<rgba.length;i+=4) {
          const color=rgba[i]*65536+rgba[i+1]*256+rgba[i+2];
          colors.add(color);pixelHash=Math.imul(pixelHash^color,16777619)>>>0;
        }
        lenses.push({vehicle:sample.vehicle,status:c.dataset.cameraStatus,frame:sample.frame,time_s:sample.elapsed_s,
          xy:sample.xy_m,eye:sample.eye_m,forward:sample.forward,width:c.width,height:c.height,
          colors:colors.size,pixels:pixelHash,visible:rect.left>=0 && rect.top>=0 && rect.right<=innerWidth && rect.bottom<=innerHeight});
      }
      return {overflow:document.documentElement.scrollWidth-innerWidth,lenses};
    }
    const sampleLenses=()=>evaluate("("+lensSample.toString()+")()");
    const splitPhotos={};
    async function exerciseSplit(narrow) {
      const split={input:narrow?"touch":"mouse",close:narrow?"button":"Escape",
        viewport:await evaluate("[innerWidth,innerHeight]")};
      await toggleSplit(narrow);
      const before=await until(sampleLenses,"both split views rendered");
      const next=await until(async()=>{const v=await sampleLenses();
        return v && v.lenses.every((c,i)=>c.frame>before.lenses[i].frame && c.time_s>before.lenses[i].time_s+.25 &&
          Math.hypot(c.xy[0]-before.lenses[i].xy[0],c.xy[1]-before.lenses[i].xy[1])>.05) && v;
      },"two independently advancing split-view poses");
      split.samples=[before,next];
      // The first forklift drives to a wall, then turns east into the cross aisle.
      // Use its actual registered yaw and position to photograph two useful sightlines.
      const crossing=await until(async()=>{
        const v=await sampleLenses(), forklift=v && v.lenses.find(c=>c.vehicle==="forklift");
        return forklift?.forward[0]>.8 && forklift.xy[0]>50 && forklift.xy[0]<56 && v;
      },"camera facing down the cross aisle after its turn");
      split.capture_xy=crossing.lenses.map(c=>c.xy);
      splitPhotos[narrow?"phone":"desktop"]=await screenshot();
      if(narrow)await toggleSplit(true);
      else for(const type of ["rawKeyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
      split.restored=await until(()=>evaluate("document.querySelector('#pairLenses').hidden && document.querySelector('#pairCameras').getAttribute('aria-expanded')==='false' && document.querySelector('#pairFloor').checkVisibility()"),"full map restored");
      const ticks=()=>evaluate("[...document.querySelectorAll('#pairLenses canvas')].map(c=>JSON.parse(c.dataset.cameraSample).frame)");
      const frames=await ticks(),clock=(await $snapshot()).time_s;
      const after=await until(async()=>{const s=await $snapshot();return s.time_s>clock+1 && s.time_s;},"map still active after closing cameras");
      split.ticks_closed=[frames,await ticks()];split.clock_closed=[clock,after];
      return split;
    }
    r.split=await exerciseSplit(false);
    const ready=()=>inside(()=>[...document.querySelectorAll("#deliveryHandoffs li[data-phase=ready] button:not(:disabled)")]
      .map(b=>Number(b.dataset.handoffOrder)).sort());
    r.ready=await until(async()=>{const v=await ready();return v.length===2 && v;},"both receiving buttons");
    for(const id of [1,2]){
      const point=await inside(order=>{
        const el=document.querySelector('[data-handoff-order="'+order+'"]');
        el.scrollIntoView({block:"nearest",behavior:"instant"});
        const r=el.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
        const f=window.frameElement,fr=f.getBoundingClientRect(),X=x+fr.left,Y=y+fr.top;
        if(!el.contains(document.elementFromPoint(x,y)) || parent.document.elementFromPoint(X,Y)!==f)
          throw Error("Placement control is covered for order "+order);
        return {x:X,y:Y};
      },id);
      for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...point,button:"left",clickCount:1});
      await until(()=>inside(order=>squareFleetInspection().history.find(h=>h.order===order)?.placed_at!=null,id),"placement "+id);
      if(id===1)r.after_first=await inside(()=>{const s=squareFleetInspection();
        return {inventory:s.station_inventory.map(c=>c.order),still_loaded:s.vehicles.filter(v=>v.cargo_aboard&&v.kind==="forklift").map(v=>v.order_id),
          ready:[...document.querySelectorAll("#deliveryHandoffs li[data-phase=ready] button:not(:disabled)")].map(b=>+b.dataset.handoffOrder)};
      });
    }
    r.final=await inside(()=>{const s=squareFleetInspection();
      return {orders:s.history.map(({order,vehicle,from,to,mode,seq,run_id,requested_at,loaded_at,arrived_at,placement_started_at,placed_at,manifest})=>
        ({order,vehicle,from,to,mode,seq,run_id,requested_at,loaded_at,arrived_at,placement_started_at,placed_at,loaded_kg:manifest.mass_kg})),
        inventory:s.station_inventory.map(({order,vehicle,station,mass_kg})=>({order,vehicle,station,mass_kg})).sort((a,b)=>a.order-b.order)};
    });
    r.trusted_places=await inside(()=>placeInputs);
    await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:2});
    await openShift();
    await moving(0);
    r.narrow_split=await exerciseSplit(true);
    r.exceptions=exceptions;
    r.screenshot_sha256=sha(jpg);
    r.camera_screenshot_sha256=sha(splitPhotos.desktop);
    r.phone_screenshot_sha256=sha(splitPhotos.phone);
    await verify(r,jpg,splitPhotos.desktop,splitPhotos.phone);
    await mkdir(directory,{recursive:true});
    await writeFile(join(directory,image),jpg);
    await writeFile(join(directory,cameraImage),splitPhotos.desktop);
    await writeFile(join(directory,phoneImage),splitPhotos.phone);
    await writeFile(join(directory,"receipt.json"),JSON.stringify(r,null,2)+"\n");
    console.log("PASS paired shift and two independent receiving operations",JSON.stringify(r.final));
  });
}
