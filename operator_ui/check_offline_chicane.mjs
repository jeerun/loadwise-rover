// Exercise the prediction round, physical score, independently recorded ghost and native packet linkage offline.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,readdir,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
const [python,chrome,html="submission/Chicane-Challenge.html",out="results/chicane"]=process.argv.slice(2);
if(!chrome)throw Error("Pass Python, Chrome, optional HTML and output directory.");
const hash=b=>createHash("sha256").update(b).digest("hex"),dir=await mkdtemp(path.join(tmpdir(),"loadwise-chicane-"));
try{await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Network.enable");await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:dir});
  const resize=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile,deviceScaleFactor:1});
  await resize(1360,880,false);await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
  await until(()=>evaluate("Boolean(window.chicaneChallenge)"),"challenge API");await evaluate("chicaneChallenge.ready");
  const checks={};
  for(const step of ["qnx-2ms","2ms","1ms"])for(const k of step==="qnx-2ms"?["early","late"]:["early","late","hold","empty"]){
    const base="results/chicane/"+(step.startsWith("qnx")?"qnx-"+k+"-2ms":"data/"+k+"-"+step);
    const m=JSON.parse(await readFile(base+"/mission.json")),poses=JSON.parse(gunzipSync(await readFile(base+"/poses.json.gz")));
    const wire=step.startsWith("qnx")?gunzipSync(await readFile(base+"/native-session/interactions.jsonl.gz")).toString().trimEnd().split("\n").map(JSON.parse):[];
    const got=await evaluate("chicaneChallenge.select('"+k+"','"+step+"')");
    assert.equal(got.revealed,false);assert.equal(got.result,null);assert.equal(got.run_id,m.run_id);
    for(const t of [.12,2.50,3.40]){
      const s=await evaluate("chicaneChallenge.seek("+t+")"),f=poses.frames[s.index];
      assert.equal(s.time_s,f.time_s);assert.deepEqual(s.poses,f.poses);
      if(wire.length)assert.equal(s.steering_reply,wire[2*s.index+1].reply);
      if(s.ghost_run)assert.notEqual(s.ghost_run,m.run_id);
    }
    await evaluate("document.querySelector('[data-call=clean]').click();true");
    assert.equal((await evaluate("chicaneChallenge.state()")).prediction,"clean");
    assert.equal(await evaluate("chicaneChallenge.predict('contact')"),false);
    const s=await evaluate("chicaneChallenge.reveal()"),expected=m.contact_pairs.length?"contact":m.passed?"clean":"incomplete";
    assert.equal(s.result,expected);assert.equal(s.time_s,m.terminal.time_s);
    const needed=k==="empty"?[]:["gate_a","gate_b","return"];
    const score=needed.filter(n=>m.gate_hits.some(g=>g.name===n&&g.passed)).length+
      Number(m.checks.no_contact)+Number(m.checks.upright)+Number(m.checks.docked);
    assert.equal(s.checks.length,needed.length+3);assert.equal(s.checks.filter(i=>i[1]==="done").length,score);
    checks[k+"-"+step]={run_id:m.run_id,outcome:expected,earned:score,total:s.checks.length,native_replies:wire.length};
  }
  await evaluate("chicaneChallenge.select('early','qnx-2ms');chicaneChallenge.seek(3.35);document.getElementById('save').click();true");
  await until(async()=>(await readdir(dir)).includes("chicane-early-qnx-2ms.json"),"receipt download");
  const saved=JSON.parse(await readFile(path.join(dir,"chicane-early-qnx-2ms.json")));
  assert.equal(saved.native.exchanges_sha256,hash(await readFile("results/chicane/qnx-early-2ms/native-session/interactions.jsonl.gz")));
  const png=async()=>Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
  const desktop=await png();
  await evaluate("document.getElementById('ghost').click();true");assert.equal((await evaluate("chicaneChallenge.state()")).ghost_run,null);
  await evaluate("document.getElementById('scrub').focus();true");const old=(await evaluate("chicaneChallenge.state()")).index;
  for(const type of ["rawKeyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
  assert.equal((await evaluate("chicaneChallenge.state()")).index,old+1);
  await evaluate("chicaneChallenge.play();true");await until(async()=>(await evaluate("chicaneChallenge.state()")).index>old+3,"animated replay");
  await evaluate("chicaneChallenge.pause();chicaneChallenge.select('late','qnx-2ms');chicaneChallenge.reveal();true");
  await resize(390,844,true);assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  const mobile=await png(),requests=await evaluate("performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)).length");
  assert.equal(requests,0);assert.deepEqual(exceptions,[]);assert.equal(await evaluate("navigator.onLine"),false);
  await mkdir(out,{recursive:true});await writeFile(path.join(out,"browser-desktop.png"),desktop);await writeFile(path.join(out,"browser-mobile.png"),mobile);
  const result={schema:"loadwise-chicane-browser/1",browser:info.product,html_sha256:hash(await readFile(html)),http_requests:requests,
    desktop_sha256:hash(desktop),mobile_sha256:hash(mobile),verified_predictions:true,verified_gate_contact_dock_score:true,
    ghost_toggle:true,keyboard_and_playback:true,receipt_download:true,runs:checks};
  await writeFile(path.join(out,"browser.json"),JSON.stringify(result,null,2)+"\n");console.log(JSON.stringify(result));
});}finally{await rm(dir,{recursive:true,force:true});}
