// Open the shipped elevation with networking disabled and verify the visible data against the raw runs.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,readdir,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
const [python,chrome,html="submission/Floor-Trials.html",out="results/terrain-study"]=process.argv.slice(2);
if(!chrome)throw Error("Pass Python, Chrome, optional HTML and output directory.");
const hash=data=>createHash("sha256").update(data).digest("hex");
const root="results/terrain-study",download=await mkdtemp(path.join(tmpdir(),"loadwise-floor-"));
try{
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:download});
  const resize=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile,deviceScaleFactor:1});
  await resize(1360,840,false);
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
  await until(()=>evaluate("Boolean(window.floorTrials)"),"terrain API");
  await evaluate("floorTrials.ready");
  assert.equal(await evaluate("navigator.onLine"),false);
  const plan=JSON.parse(await readFile(root+"/plan.json")),checks={};
  for(const key of plan.order){
    const mission=JSON.parse(await readFile(root+"/"+key+"/mission.json"));
    const poses=JSON.parse(gunzipSync(await readFile(root+"/"+key+"/poses.json.gz")));
    const initial=await evaluate("floorTrials.select("+JSON.stringify(key)+")");
    assert.equal(initial.run_id,mission.run_id);assert.equal(initial.terminal,mission.outcome);
    for(const mark of ["carry","peak","end"]){
      const s=await evaluate("floorTrials.jump("+JSON.stringify(mark)+")"),record=poses.frames[s.index];
      assert.equal(s.time_s,record.time_s);assert.deepEqual(s.poses,record.poses);
      assert.equal(await evaluate("document.getElementById('x').textContent"),record.poses[poses.link_order.indexOf("base")][0].toFixed(3)+" m");
      if(mark==="peak")assert.ok(Math.abs(Math.abs(s.pitch_deg)-mission.peak_abs_pitch_deg)<1e-7);
      if(mark==="end")assert.equal(s.time_s,mission.terminal.time_s);
    }
    checks[key]={run_id:mission.run_id,terminal_s:mission.terminal.time_s,outcome:mission.outcome,peak_abs_pitch_deg:mission.peak_abs_pitch_deg};
  }
  await evaluate("floorTrials.select('ramp-2ms');floorTrials.jump('peak');true");
  await evaluate("document.getElementById('export').click()");
  await until(async()=>(await readdir(download)).includes("ramp-2ms-receipt.json"),"receipt download");
  const receipt=JSON.parse(await readFile(path.join(download,"ramp-2ms-receipt.json")));
  assert.equal(receipt.run_id,checks["ramp-2ms"].run_id);
  assert.equal(receipt.digests["poses.json.gz"],hash(await readFile(root+"/ramp-2ms/poses.json.gz")));
  const desktop=Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
  await evaluate("document.getElementById('scrub').focus()");
  const old=(await evaluate("floorTrials.state()")).index;
  for(const type of ["rawKeyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
  assert.equal((await evaluate("floorTrials.state()")).index,old+1);
  await evaluate("floorTrials.play();true");await until(async()=>(await evaluate("floorTrials.state()")).index>old+3,"recorded playback");
  await evaluate("floorTrials.pause();true");
  await resize(390,844,true);
  await evaluate("document.querySelector('[data-surface=seam]').click();floorTrials.jump('peak');true");
  assert.equal((await evaluate("floorTrials.state()")).key,"seam-2ms");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  const mobile=Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
  const requests=await evaluate("performance.getEntriesByType('resource').filter(x=>/^https?:/.test(x.name)).length");
  assert.equal(requests,0);assert.deepEqual(exceptions,[]);
  await mkdir(out,{recursive:true});
  await writeFile(path.join(out,"playback-desktop.png"),desktop);await writeFile(path.join(out,"playback-mobile.png"),mobile);
  const evidence={schema:"loadwise-floor-browser/1",browser:info.product,html_sha256:hash(await readFile(html)),http_requests:requests,
    desktop_sha256:hash(desktop),mobile_sha256:hash(mobile),mobile_viewport_px:390,keyboard_and_playback:true,
    validated_receipt_export:true,raw_event_poses_matched:true,runs:checks};
  await writeFile(path.join(out,"playback.json"),JSON.stringify(evidence,null,2)+"\n");console.log(JSON.stringify(evidence));
});
}finally{await rm(download,{recursive:true,force:true});}

