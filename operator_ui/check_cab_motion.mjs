// node operator_ui/check_cab_motion.mjs chromium|webkit URL/ NEW_FOLDER [WIDTHxHEIGHT]
// Read the actual front canvas every 40 ms of browser simulation. A vehicle
// passing a column naturally changes individual pixels. Report single-frame
// brightness reversals across the image separately from the held-floor test.
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {mkdir,writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {join} from "node:path";
import {gzipSync} from "node:zlib";
import {testClock} from "./fleet_review_clock.mjs";

const [engine,base,out,size="1440x900"]=process.argv.slice(2);
const [width,height]=size.split("x").map(Number);
const touch=width<900;
assert.ok(out&&base.endsWith("/")&&["chromium","webkit"].includes(engine));
const browser=await createRequire(import.meta.url)("playwright")[engine].launch(
  engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
const report={engine,version:browser.version(),width,height,errors:[],motion:[],
  scope:"Browser front camera. Motion at fixed simulation times. No guest connection or new physics.",
  grid:[96,54],step_ms:40,start_ms:7000,end_ms:19000,threshold:20};
try {
  await mkdir(out,{recursive:true});
  const page=await browser.newPage({viewport:{width,height},hasTouch:touch,isMobile:touch,reducedMotion:"reduce"});
  page.on("pageerror",e=>report.errors.push(e.message));
  const hash=b=>createHash("sha256").update(b).digest("hex");
  const manifest=await page.request.get(new URL("manifest.json",base).href);
  assert.ok(manifest.ok());
  report.manifest_sha256=hash(await manifest.body());
  const click=selector=>page.locator(selector)[touch?"tap":"click"]();
  await page.addInitScript(testClock);
  await page.goto(new URL("submission/Fleet-Orders.html?drive=curves",base).href,{waitUntil:"commit"});
  await page.waitForFunction(()=>window.opticsClock?.matched>2 && window.fleetVehicleCameraScene?.() &&
    document.documentElement.dataset.factoryEquipment==="ready" && !document.querySelector("[data-loadwise-intro]"));
  await page.selectOption("#fleetRate","1");
  await page.selectOption("#deliveryLoad","loaded-pallet");
  for(const [i,to] of ["shipping","packing"].entries()){
    await page.selectOption("#deliveryTo",to);
    await click("#deliverySend");
    await page.waitForFunction(n=>squareFleetInspection().history.length===n,i+1);
  }
  report.orders=await page.evaluate(()=>squareFleetInspection().history.map(o=>[o.vehicle,o.to,o.seq,o.decision,o.mode]));
  assert.deepEqual(report.orders,[["forklift","shipping",99,"ADMIT","RECORDED_QNX"],
    ["forklift-2","packing",65,"ADMIT","RECORDED_QNX"]]);
  await click("#mapSizeToggle");
  await page.evaluate(t=>opticsClock.target=1000+t,report.start_ms);
  await page.waitForFunction(()=>opticsClock.stamp===opticsClock.target);
  await click('[data-camera-preview="forklift"]');
  const frame=page.locator("#fleetCameraPicture");
  await page.waitForFunction(()=>fleetCameraPicture.dataset.cameraStatus==="ready");
  await page.evaluate(([w,h])=>{
    const strip=document.createElement("canvas");
    strip.width=w;strip.height=h;
    const context=strip.getContext("2d",{willReadFrequently:true});
    window.readEye=ms=>new Promise((resolve,reject)=>{
      const start=performance.now();
      opticsClock.target=1000+ms;
      function read(){
        const c=document.getElementById("fleetCameraPicture"),s=JSON.parse(c.dataset.cameraSample||"null");
        if(performance.now()-start>15000)return reject(Error("No matching camera at "+ms));
        if(c.dataset.cameraStatus!=="ready" || !s || Math.abs(1000*s.elapsed_s-ms)>1e-4)
          return requestAnimationFrame(read);
        const actor=fleetVehicleCameraScene().actors.get(s.vehicle);
        context.drawImage(c,0,0,w,h);
        const pixels=context.getImageData(0,0,w,h).data;
        let row="";
        for(let i=0;i<pixels.length;i+=4)row+=String.fromCharCode((54*pixels[i]+183*pixels[i+1]+19*pixels[i+2]+128)>>8);
        resolve({sample:s,pose:[...actor.xy,actor.angle],luma:btoa(row)});
      }
      requestAnimationFrame(read);
    });
  },report.grid);
  const count=report.grid[0]*report.grid[1],frames=[];
  let furthest=0,turn=0,worst=0,worstMs=null;
  for(let ms=report.start_ms;ms<=report.end_ms;ms+=report.step_ms){
    const {sample:s,pose,luma}=await page.evaluate(t=>readEye(t),ms);
    assert.equal(s.vehicle,"forklift");
    assert.deepEqual([...s.xy_m,s.heading_rad],pose,"Front image and map diverged");
    assert.ok(s.eye_m.every(Number.isFinite)&&s.forward.every(Number.isFinite));
    const prior=report.motion.at(-1);
    if(prior){
      assert.ok(s.frame>prior.frame);
      furthest+=Math.hypot(s.xy_m[0]-prior.xy_m[0],s.xy_m[1]-prior.xy_m[1]);
      turn+=Math.acos(Math.min(1,Math.max(-1,s.forward.reduce((n,x,i)=>n+x*prior.forward[i],0))));
    }
    const a=frames.at(-2),b=frames.at(-1),c=Buffer.from(luma,"base64");
    assert.equal(c.length,count);
    let pulse=0;
    if(a&&b){
      let bright=0,dark=0;
      for(let i=0;i<count;i++){
        if(b[i]-Math.max(a[i],c[i])>=report.threshold)bright++;
        if(Math.min(a[i],c[i])-b[i]>=report.threshold)dark++;
      }
      pulse=Math.max(bright,dark);
      if(pulse>worst){worst=pulse;worstMs=ms-report.step_ms;}
    }
    report.motion.push({...s,pulse_at_previous:pulse});
    frames.push(c);
    if([8000,10400,11520,13000,15600,17920].includes(ms))
      await frame.screenshot({path:join(out,ms+".jpg"),quality:95,type:"jpeg"});
  }
  const stream=Buffer.concat(frames);
  const summary=report.measured={frames:frames.length,path_m:furthest,turn_rad:turn,
    largest_same_sign_reversal:worst,largest_share:worst/count,at_ms:worstMs};
  report.luma_sha256=hash(stream);
  await writeFile(join(out,"frames.gz"),gzipSync(stream),{flag:"wx"});
  await writeFile(join(out,"motion.json"),JSON.stringify(report,null,2)+"\n",{flag:"wx"});
  assert.deepEqual(report.errors,[]);
  assert.ok(furthest>4&&turn>.4,"The lens must see a moving turn");
  assert.ok(new Set(frames.map(hash)).size>frames.length*.90,"Stale image stream");
  // At least one quarter of the sampled area changed together then reversed
  // by 20/255 or more. A local edge passing is a separate observation.
  assert.ok(worst<count*.25,"Broad flash at "+worstMs+" ms");
  console.log("PASS",engine,size,JSON.stringify(summary));
}finally{await browser.close();}
