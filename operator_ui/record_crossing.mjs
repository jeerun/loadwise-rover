// Capture the delivered offline crossing replay at known simulation times.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, output] = process.argv.slice(2);
if (!output) throw Error("Pass Python, Chrome and a new frame directory.");
await mkdir(output,{recursive:false});
const file = path.resolve("submission/Aisle-Crossing.html");
const evidence = {html_sha256:createHash("sha256").update(await readFile(file)).digest("hex")};
const capture = {evidence, scenes:[], clip_index:[]};
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:720,deviceScaleFactor:1,mobile:false});
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Page.navigate",{url:pathToFileURL(file).href+"?present=1"});
  await until(()=>evaluate("Boolean(window.crossingReplay)"),"crossing replay",15000);
  await evaluate("window.crossingReplay.ready.then(()=>true)");
  await evaluate(`{
    const style = document.createElement("style");
    style.textContent = ".comparison,#evidence,#error{display:none} body{overflow:hidden} .stage{height:294px}";
    document.head.append(style);
  } true`);

  async function clip(scenario, start, end, seconds, caption, camera="crossing", marker=null) {
    const state = await evaluate("window.crossingReplay.select("+JSON.stringify(scenario)+")");
    assert.equal(state.case,scenario);
    assert.ok(start>=0 && end>=start && end<=state.end_s+1e-8);
    await evaluate("window.crossingReplay.pause();window.crossingReplay.camera("+JSON.stringify(camera)+");true");
    const data=JSON.parse(await readFile("results/crossing/qnx-"+scenario+"/mission.json","utf8"));
    const frames=[];
    for(let i=0; i<12*seconds; i++) {
      const t=start+(end-start)*i/(12*seconds-1);
      const action=marker?"window.crossingReplay.jump("+JSON.stringify(marker)+")":"window.crossingReplay.seek("+t+")";
      await evaluate(action+";new Promise(r=>requestAnimationFrame(()=>r(true)))");
      const {data:screen}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});
      const name="scene-"+capture.scenes.length+"-"+String(i).padStart(3,"0")+".jpg";
      await writeFile(path.join(output,name),Buffer.from(screen,"base64"));
      frames.push(name);
    }
    capture.scenes.push({caption,seconds,frames});
    capture.clip_index.push({kind:"recorded-link-poses",scenario,run_id:data.run_id,
      sim_s:[start,end],camera,marker,pose_sha256:data.artifact_sha256["poses.json.gz"]});
  }
  const timely=(await evaluate("window.crossingReplay.select('yield')")).events;
  const late=(await evaluate("window.crossingReplay.select('late')")).events;
  assert.ok(timely.stop<timely.resume && late.overrun<late.contact);
  await clip("yield",timely.detect-1.2,timely.stop,5,"A loaded forklift meets a crossing cart. With early visibility, QNX limits the approach.");
  await clip("yield",timely.stop,timely.resume+1,5,"The rover waits with the pallet raised. It moves again once the crossing clears.");
  await clip("late",late.detect-.8,late.contact,5,"At fifteen centimetres, QNX calls for braking. The wheels receive that command eighty milliseconds later.");
  await clip("late",late.contact,late.contact,3,"Gazebo reports contact between the right tine and the cart.","overhead","contact");
  capture.browser=info.product;
  assert.deepEqual(exceptions,[]);
  await writeFile(path.join(output,"capture.json"),JSON.stringify(capture,null,2)+"\n");
});
