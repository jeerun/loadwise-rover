// Capture the browser job one rendered operator frame at a time. Never change a vehicle pose.
const {chromium}=require("playwright");
const fs=require("node:fs");
const path=require("node:path");
const {pathToFileURL}=require("node:url");
const {createHash}=require("node:crypto");
const assert=require("node:assert/strict");
const [root,out,manifest]=process.argv.slice(2);
const fps=30, hash=b=>createHash("sha256").update(b).digest("hex");
const scene="#rackRelay ";
const seq=[], cues=[];
const marker=t=>{cues.push({frame:seq.length,t});console.log(seq.length,t)};
(async()=>{
 const {testClock}=await import(pathToFileURL(path.resolve("operator_ui/fleet_review_clock.mjs")).href);
 fs.mkdirSync(out);
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,headless:true});
 const summary={fps,root,manifest,browser:browser.version(),render:"Hosted map with the operator auto-speed setting, desktop capture with fixed RAF timestamps. Browser kinematics.",frames:seq,cues};
 const page=await browser.newPage({viewport:{width:1440,height:810},deviceScaleFactor:4/3,reducedMotion:"reduce"});
 try{
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));page.on("response",r=>{if(r.status()>=400&&!r.url().includes("api/square/status"))errors.push(r.status()+" "+r.url())});
  page.setDefaultTimeout(60000);
  await page.addInitScript(testClock);
  const actual=hash(await (await page.request.get(root+"manifest.json")).body());
  assert.equal(manifest,actual);
  await page.goto(root);
  await page.waitForFunction(()=>window.opticsClock?.matched>3&&document.documentElement.dataset.factoryEquipment==="ready"&&!document.querySelector("[data-loadwise-intro]"));
  const click=sel=>page.locator(sel).click();
  async function fix(n=0){
    const end=await page.evaluate(dt=>window.opticsClock.target+=dt,n);
    await page.waitForFunction(end=>Math.abs(window.opticsClock.stamp-end)<1e-4,end);
    await page.evaluate(()=>new Promise(ok=>requestAnimationFrame(()=>ok())));
    const datum=await page.evaluate(()=>{
      const s=window.factoryWorkcells.inspection().direct_delivery;
      return {integrator_ms:window.opticsClock.stamp,phase:s?.phase||"preview",time_s:s?.elapsed_s,owner:s?.owner,unit:s?.unit_id,
        cargo:s?.cart.cargo_center_xyz_m,mast_m:s?.cart.mast_m,station:s?.feeder.station_m,rate:document.querySelector("#fleetRate").value,
        shot:document.querySelector("#rackRelay[open] [data-lens]")?.textContent==="Follow box"?"Plan":s?"Track":"Choose"};
    });
    const b=await page.screenshot({type:'jpeg',quality:97});
    const name=path.join(out,String(seq.length).padStart(5,'0')+".jpg");
    fs.writeFileSync(name,b);
    datum.sha256=hash(b);
    if (datum.phase!==seq.at(-1)?.phase)marker(datum.phase);
    seq.push(datum);
    assert.deepEqual(errors,[]);
    return datum;
  }
  function hold(sec){
   const last=seq.at(-1),file=path.join(out,String(seq.length-1).padStart(5,'0')+".jpg");
   for(let i=1;i<Math.round(sec*fps);i++){
    fs.linkSync(file,path.join(out,String(seq.length).padStart(5,'0')+".jpg"));
    seq.push({...last,hold:true});
   }
  }
  await page.waitForTimeout(1050);
  marker("Rack to carrier");
  await page.locator("#deliveryRelay").hover();await fix();hold(1.45);
  await click("#deliveryRelay");await page.waitForSelector("#rackRelay[open]");
  await page.waitForFunction(()=>window.fleetVehicleCameraScene().world.getObjectByName("F-RT/fork")?.children.length>0);
  await click(scene+'[data-rack="N2"]');await click(scene+'[data-slot="F-N2-L3-B5"]');
  await page.mouse.move(6,700);await page.waitForTimeout(350);
  await fix();hold(1.35);
  await click(scene+"[data-lens]");await page.waitForFunction(()=>document.querySelector("#rackRelay .relayRoadPath").hasAttribute("d"));
  marker("Route");await fix();hold(1.75);
  await click(scene+"[data-lens]");await click(scene+"[data-start]");await page.mouse.move(5,700);
  let overview=false;
  for(let i=0;i<68*fps;i++){
    const info=await fix(1000/fps);
    assert.equal(info.unit,"F-N2-L3-B5");
    if(info.phase==="check"){
       assert.equal(info.owner,'PT1');
       hold(1.3);await click(scene+"[data-start]");await page.mouse.move(5,700);
       marker("Operator release");
    }
    if(info.time_s>=191&&!overview) {
       overview=true;await click(scene+"[data-lens]");marker("Whole map");
    }
    if(info.time_s>=226&&overview===true) {
       overview="done";await click(scene+"[data-lens]");marker("Follow box");
    }
    if(info.phase==="delivered"){
       assert.equal(info.owner,"West receiving");hold(2.2);break;
    }
  }
  assert.equal(seq.at(-1).phase,"delivered");assert.equal(overview,"done");
  console.log(seq.length,"frames,",seq.length/fps,"seconds");summary.valid=true;
 }finally{
  fs.writeFileSync(path.join(out,"poses.json"),JSON.stringify(summary));
  await browser.close();
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
