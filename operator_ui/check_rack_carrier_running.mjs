// Observe a normal browser clock. This test sends UI input only and never sets a simulation pose.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";

const [root,out,rate="1"]=process.argv.slice(2);
assert.ok(root?.endsWith("/") && out && ["1","4","12"].includes(rate),
  "Use URL/ OUTPUT_DIRECTORY [1|4|12]");
const unit="F-N2-L3-B5", url=new URL("?relay="+unit,root).href;
await mkdir(out,{recursive:true});
const chrome=createRequire(import.meta.url)("playwright").chromium;
const browser=await chrome.launch({executablePath:process.env.CHROME_PATH});
const page=await browser.newPage({viewport:{width:1440,height:900}});
const report={schema:"loadwise-relay-running/1",url,engine:"chromium",version:browser.version(),
  scope:"Browser kinematics on the normal animation clock. No guest or physical validation.",
  rate:Number(rate),started_utc:new Date().toISOString(),errors:[]};
const digest=data=>createHash("sha256").update(data).digest("hex");
async function manifest(){
  const result=await page.request.get(new URL("manifest.json",root).href);
  assert.ok(result.ok());
  return digest(await result.body());
}
const state=()=>page.evaluate(()=>window.factoryWorkcells.inspection().direct_delivery);
const control=name=>page.locator("#rackRelay [data-"+name+"]");
const phase=name=>page.waitForFunction(p=>window.factoryWorkcells.inspection().direct_delivery?.phase===p,
  name,{timeout:360000});
page.on("pageerror",e=>report.errors.push(e.message));
page.on("request",r=>{
  if(!["GET","HEAD"].includes(r.method()))report.errors.push(r.method()+" "+new URL(r.url()).pathname);
});
async function verifyStop(name){
  const start=await state();
  // Keep polling the normal frame loop even during the hold.
  const ms=await page.evaluate(()=>new Promise(resolve=>{
    const begin=performance.now();
    const see=now=>now>=begin+1200?resolve(now-begin):requestAnimationFrame(see);
    requestAnimationFrame(see);
  }));
  const end=await state();
  assert.deepEqual(end,start);
  report[name]={elapsed_ms:ms,phase:start.phase,owner:start.owner,sim_time_s:start.elapsed_s,
    pt1_station_m:start.feeder.station_m,center_xyz_m:start.cart.cargo_center_xyz_m};
}
try {
  report.manifest=await manifest();
  await page.goto(url);
  await page.waitForSelector("#rackRelay[open]");
  assert.match(await control("bay").innerText(),new RegExp(unit));
  await control("start").click();
  await control("rate").selectOption(rate);
  assert.equal(await page.locator("#fleetRate").inputValue(),rate);
  await page.evaluate(()=>{
    const log={samples:0,changes:[],peak_gap_s:0,max_loaded_turn_m:0,max_pre_release_station_m:0};
    let last;
    function see(){
      const s=window.factoryWorkcells.inspection().direct_delivery;
      if(!s)return;
      const {phase,owner,elapsed_s,unit_id,cart,feeder}=s;
      if(!last||last.phase!==phase||last.owner!==owner)log.changes.push({
        phase,owner,elapsed_s,unit_id,mast_m:cart.mast_m,pt1_m:feeder.station_m,
        on_forks:cart.on_forks,seated:s.seated,clear:s.clear,released:s.released,
        center_xyz_m:cart.cargo_center_xyz_m
      });
      if(last){
        if(elapsed_s<last.elapsed_s || last.unit_id!==unit_id)log.discontinuity=true;
        log.peak_gap_s=Math.max(log.peak_gap_s,elapsed_s-last.elapsed_s);
      }
      if(!s.released)log.max_pre_release_station_m=Math.max(Math.abs(feeder.station_m),log.max_pre_release_station_m);
      if(phase==="turn"&&cart.on_forks)log.max_loaded_turn_m=Math.max(log.max_loaded_turn_m,cart.mast_m);
      log.samples++;
      last={phase,owner,elapsed_s,unit_id};
      if(phase!=="delivered")requestAnimationFrame(see);
    }
    window.relayRunningObserver=log;
    requestAnimationFrame(see);
  });
  await phase("check");
  const held=await state();
  assert.ok(held.seated && held.clear && !held.released && !held.cart.on_forks &&
    held.feeder.carrying_id===unit && held.feeder.speed_m_s===0);
  await verifyStop("awaiting_release");
  await control("start").click();
  await page.waitForFunction(()=>window.factoryWorkcells.inspection().direct_delivery?.feeder.station_m>=10,
    null,{timeout:90000});
  await control("lens").click();
  await control("pause").click();
  assert.equal(await control("pause").innerText(),"Resume");
  await verifyStop("operator_pause");
  await control("lens").click();
  await control("pause").click();
  await phase("delivered");
  await page.waitForFunction(()=>window.relayRunningObserver.changes.at(-1).phase==="delivered");
  const done=await state();
  report.motion=await page.evaluate(()=>window.relayRunningObserver);
  const m=report.motion;
  const owners=[...new Set(m.changes.map(s=>s.owner))];
  assert.deepEqual(owners,[unit,"F-RT","PT1","West receiving"]);
  assert.ok(!m.discontinuity && m.max_loaded_turn_m>0 && m.max_loaded_turn_m<=held.travel_mast_m+1e-8);
  assert.ok(m.changes.every(s=>s.unit_id===unit));
  assert.equal(m.max_pre_release_station_m,0);
  assert.ok(m.changes.some(s=>s.owner==="PT1"&&s.seated&&!s.clear&&!s.released));
  assert.equal(done.board_xyz_m[2],0);
  assert.equal(done.feeder.carrying_id,null);
  assert.equal(done.unit_id,unit);
  const pending=page.waitForEvent("download");
  await control("log").click();
  const file=await pending;
  const bytes=await readFile(await file.path());
  // Compare the exact bytes. A JSON export represents a stopped wheel's -0 as 0.
  const record={schema:"loadwise-browser-relay/1",...done,
    scope:"Browser kinematics. Active seconds exclude the operator hold. No QNX or contact validation."};
  assert.equal(bytes.toString("utf8"),JSON.stringify(record,null,2)+"\n");
  report.receipt_sha256=digest(bytes);
  await file.saveAs(join(out,"receipt.json"));
  await control("start").click();
  assert.equal(await state(),null);
  assert.deepEqual(await page.evaluate(()=>window.factoryWorkcells.inspection().west_receipts.map(s=>s.unit_id)),[unit]);
  assert.equal(await manifest(),report.manifest);
  assert.deepEqual(report.errors,[]);
  report.completed_utc=new Date().toISOString();
  report.pass=true;
  await writeFile(join(out,"running.json"),JSON.stringify(report,null,2)+"\n");
  console.log("PASS",m.samples,"frames observed",owners.join(" -> "),report.manifest);
} catch(error) {
  console.error(report.errors);
  await page.screenshot({path:join(out,"failure.jpg")}).catch(()=>{});
  throw error;
} finally {
  await browser.close();
}
