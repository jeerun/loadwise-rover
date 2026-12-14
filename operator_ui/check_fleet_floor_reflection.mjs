// Observe the same fixed floor in a held forklift's actual mounted browser camera.
// node operator_ui/check_fleet_floor_reflection.mjs PYTHON CHROME BEFORE_ROOT AFTER_ROOT [OUT]
// node operator_ui/check_fleet_floor_reflection.mjs --check [OUT]
// node operator_ui/check_fleet_floor_reflection.mjs PYTHON CHROME ROOT --repeat NEW_OUT
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {dirname} from "node:path";
import {gzipSync, gunzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";
import {testClock} from "./fleet_review_clock.mjs";

const [python,chrome,before,after,output]=process.argv.slice(2);
const file=(python==="--check"?chrome:output)||"results/endurance-review/factory-square/front-lens-motion/optical-check.json";
const hash=bytes=>createHash("sha256").update(bytes).digest("hex");
const columns=64,rows=12,points=columns*rows;
const baselineManifest="6cf09d25cc9547534006863974c04cbfe8805e2781d2461090804b0c270272c0";

// Sample the road in front of the closed E doors. A 3 x 3 local mean suppresses single-pixel edges.
function floorGrid(rgba,width,height){
  const out=[];
  for(let y=0;y<12;y++)for(let x=0;x<64;x++){
    const cx=Math.round(width*(.05+.90*x/63)),cy=Math.round(height*(.445+.105*y/11));
    let sum=0;
    for(let j=-1;j<=1;j++)for(let i=-1;i<=1;i++){
      const at=4*((cy+j)*width+cx+i);
      sum+=(54*rgba[at]+183*rgba[at+1]+19*rgba[at+2]+128)>>8;
    }
    out.push(Math.round(sum/9));
  }
  return out;
}

function measurements(run){
  const raster=gunzipSync(Buffer.from(run.luma_gzip_base64,"base64"));
  assert.equal(hash(raster),run.luma_sha256);
  assert.equal(raster.length,run.sim_seconds.length*points);
  const direction=new Int8Array(points),last=new Float64Array(points).fill(-1);
  let largest=0,events=0;
  for(let n=1;n<run.sim_seconds.length;n++){
    assert.ok(run.sim_seconds[n]>=run.sim_seconds[n-1]);
    let reversed=0;
    for(let p=0;p<points;p++){
      const at=n*points+p,step=raster[at]-raster[at-points];
      if(Math.abs(step)<12)continue;
      if(Math.sign(step)===-direction[p] && run.sim_seconds[n]-last[p]<=.6)reversed++;
      direction[p]=Math.sign(step);last[p]=run.sim_seconds[n];
    }
    largest=Math.max(largest,reversed);
    if(reversed>=points*.01)events++;
  }
  return {frames:run.sim_seconds.length,largest_reversal_points:largest,frames_reversing_one_percent:events};
}

function verify(receipt){
  assert.equal(receipt.schema,"loadwise-held-front-camera-reflection/1");
  const a=receipt.before,b=receipt.after;
  assert.equal(a.manifest_sha256,baselineManifest);
  assert.notEqual(a.manifest_sha256,b.manifest_sha256);
  assert.notEqual(a.drive_sha256,b.drive_sha256);
  assert.equal(a.browser,b.browser);assert.deepEqual(a.viewport,[1440,900]);assert.deepEqual(b.viewport,a.viewport);
  assert.deepEqual(b.held_eye_m,a.held_eye_m);assert.deepEqual(b.held_xy_m,a.held_xy_m);
  for(const r of [a,b])verifySample(r);
  assert.deepEqual(a.orders,b.orders);
  assert.ok(a.measured.frames_reversing_one_percent>=2,"The baseline must reproduce multiple broad floor flashes");
  assert.equal(b.measured.frames_reversing_one_percent,0,"Repeated flashes returned in the held front camera");
}

function verifySample(r) {
    for(const field of ["manifest_sha256","edition_sha256","drive_sha256"])assert.match(r[field],/^[0-9a-f]{64}$/);
    assert.deepEqual(r.orders.map(o=>o.slice(0,4)),[["forklift","shipping",99,"ADMIT"],["forklift-2","packing",65,"ADMIT"]]);
    assert.ok(r.orders.every(row=>row[4]==="RECORDED_QNX" && row[5]===r.orders[0][5]));
    assert.ok(r.held_eye_m.length===3 && r.held_xy_m.length===2 && r.held_heading.every(Number.isFinite));
    assert.equal(r.grid_points,points);assert.equal(r.pose_mismatches,0);assert.deepEqual(r.exceptions,[]);
    assert.ok(r.peer_displacement_m>3 && r.sim_seconds[0]>=14.99 && r.sim_seconds[0]<15.2 && r.sim_seconds.at(-1)>=19);
    assert.ok(r.sim_seconds.length>=50);assert.deepEqual(r.measured,measurements(r));
}

async function acquire(root){
  const base=new URL(root),manifestResponse=await fetch(new URL("manifest.json",base));assert.ok(manifestResponse.ok);
  const bytes=Buffer.from(await manifestResponse.arrayBuffer()),m=JSON.parse(bytes),drive=m.files["submission/forklift-drive.min.js"].sha256;
  const run={manifest_sha256:hash(bytes),edition_sha256:m.forklift_driving_application_sha256,drive_sha256:drive,viewport:[1440,900]};
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
    run.browser=info.product;
    await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
    await cdp("Page.navigate",{url:new URL("submission/Fleet-Orders.html?drive=curves",base).href});
    const wait=(expr,name)=>until(()=>evaluate(expr).catch(()=>false),name,45000);
    await wait("window.opticsClock?.matched && window.squareFleetInspection && !deliverySend.disabled && fleetCameras.dataset.ready==='true' && document.documentElement.dataset.factoryEquipment==='ready' && fleetVehicleCameraScene().world.userData.dockSurfaces","registered factory");
    const select=(id,value)=>evaluate(`(()=>{const e=document.getElementById(${JSON.stringify(id)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event("change",{bubbles:true}));return e.value})()`);
    const press=async selector=>{
      const pos=await wait(`(()=>{const b=document.querySelector(${JSON.stringify(selector)});if(!b||b.disabled)return false;b.scrollIntoView({block:"nearest",behavior:"instant"});const r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;return b.contains(document.elementFromPoint(x,y))&&{x,y}})()`,"visible "+selector);
      for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...pos,button:"left",clickCount:1});
    };
    await select("fleetRate","1");await select("deliveryLoad","loaded-pallet");
    for(const [i,to] of ["shipping","packing"].entries()){await select("deliveryTo",to);await press("#deliverySend");await wait("squareFleetInspection().history.length==="+(i+1),"QNX route admitted");}
    await press("#mapSizeToggle");
    const advance=async t=>{await evaluate("opticsClock.target="+(1000+t*1000));await wait("Math.abs(squareFleetInspection().time_s-"+t+")<.00001","fleet shift at "+t);};
    await advance(13);await select("fleetVehicle","forklift");await press("#fleetMapTruckStop");await advance(15);
    await press("[data-camera-preview='forklift']");
    await wait("JSON.parse(fleetCameraPicture.dataset.cameraSample||'null')?.vehicle==='forklift' && fleetCameraPicture.dataset.cameraStatus==='ready'","held front camera");
    const sample=await evaluate(`(async()=>{
      const grid=${floorGrid.toString()},c=fleetCameraPicture,thumb=document.createElement('canvas');
      thumb.width=256;thumb.height=Math.round(thumb.width*c.height/c.width);const ctx=thumb.getContext('2d',{willReadFrequently:true});
      const data=[],times=[],pose=JSON.parse(c.dataset.cameraSample),fingerprint=f=>JSON.stringify([f.eye_m,f.forward,f.xy_m]);
      const signature=fingerprint(pose),state=()=>squareFleetInspection(),peer=()=>state().vehicles.find(v=>v.id==='forklift-2').xy;
      const start=performance.now(),peerStart=peer();let previous=-1,mismatches=0;opticsClock.real=true;
      await new Promise((done,reject)=>{function tick(){
        if(performance.now()-start>12000)return reject(Error("No four-second held-camera observation"));
        const f=JSON.parse(c.dataset.cameraSample);
        if(f.frame!==previous){
          previous=f.frame;const v=state().vehicles.find(v=>v.id==='forklift');
          if(f.vehicle!=='forklift'||fingerprint(f)!==signature||v.operator_stop?.phase!=='held'||v.turn_motion.speed_m_s!==0)mismatches++;
          ctx.drawImage(c,0,0,thumb.width,thumb.height);data.push(...grid(ctx.getImageData(0,0,thumb.width,thumb.height).data,thumb.width,thumb.height));
          times.push(Number(f.elapsed_s.toFixed(4)));
        }
        if(f.elapsed_s>=19)return done();requestAnimationFrame(tick);
      }requestAnimationFrame(tick)});
      opticsClock.real=false;opticsClock.target=opticsClock.stamp;
      let binary="";for(let i=0;i<data.length;i+=8192)binary+=String.fromCharCode(...data.slice(i,i+8192));
      return {grid:btoa(binary),sim_seconds:times,held_eye_m:pose.eye_m,held_xy_m:pose.xy_m,held_heading:pose.forward,pose_mismatches:mismatches,
        peer_displacement_m:Math.hypot(...peer().map((x,i)=>x-peerStart[i])),orders:state().history.map(h=>[h.vehicle,h.to,h.seq,h.decision,h.mode,h.run_id])}
    })()`);
    const {grid,...facts}=sample,raw=Buffer.from(grid,"base64");
    Object.assign(run,facts,{grid_points:points,luma_sha256:hash(raw),luma_gzip_base64:gzipSync(raw).toString("base64"),exceptions:[...exceptions]});
    run.measured=measurements(run);
  });
  return run;
}
if(python==="--check"){
  verify(JSON.parse(await readFile(file)));
}else if(after==="--repeat"){
  assert.ok(python&&chrome&&before&&output,"The repeat needs a new output file");
  const run=await acquire(before);
  assert.deepEqual(run.viewport,[1440,900]);
  verifySample(run);
  assert.equal(run.measured.frames_reversing_one_percent,0,"Repeated flashes returned in the held front camera");
  await mkdir(dirname(output),{recursive:true});
  await writeFile(output,JSON.stringify({schema:"loadwise-held-front-repeat/1",run},null,2)+"\n",{flag:"wx"});
  console.log(run.measured);
}else{
  assert.ok(python&&chrome&&before&&after,"Provide Python, Chrome and both staged roots");
  const receipt={schema:"loadwise-held-front-camera-reflection/1",before:await acquire(before),after:await acquire(after)};
  verify(receipt);
  await mkdir(dirname(file),{recursive:true});await writeFile(file,JSON.stringify(receipt,null,2)+"\n");
}
console.log("PASS measured fixed-floor regions in a stopped front camera while another forklift drives");
