// Capture the judge's field test from measured films and the delivered offline comparison.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, ffmpeg, output] = process.argv.slice(2);
if (!output) throw Error("Pass Python, Chrome, FFmpeg and a new frame directory.");
await mkdir(output, {recursive:false});
const readJson = async name => JSON.parse(await readFile(name, "utf8"));
const digest = async name => createHash("sha256").update(await readFile(name)).digest("hex");
const page = "submission/Blind-Corner.html";
const capture = {scenes:[], clip_index:[], evidence:{assets:{[page]:await digest(page)}}};
const runs = {};
for (const policy of ["ordinary","zoned"]) {
  runs[policy] = await readJson("results/blind-corner/qnx-blind-"+policy+"/mission.json");
}
const impact = (await readJson("results/blind-corner/qnx-blind-ordinary/contacts.json")).contacts[0].sim_s;
const zone = runs.zoned.events;
const rate = 12;

function scene(seconds, caption, info) {
  const prefix = "scene-" + capture.scenes.length + "-";
  const frames = Array.from({length:seconds*rate}, (_, i) => prefix+String(i).padStart(3,"0")+".jpg");
  capture.scenes.push({seconds, caption, frames});
  capture.clip_index.push(info);
  return {frames,prefix};
}

async function film(name, start, seconds, caption) {
  const file = "submission/"+name+".mp4";
  const receipt = await readJson("submission/"+name+".json");
  assert.equal(receipt.sha256, await digest(file));
  assert.ok(start+seconds<=Number(receipt.probe.format.duration));
  capture.evidence.assets[file] = receipt.sha256;
  const {prefix} = scene(seconds,caption,{kind:"measured-film-excerpt",source:file,media_s:[start,start+seconds]});
  // The lower 100 px contain the source narration. The field test supplies its own full-width caption band.
  execFileSync(ffmpeg,["-v","error","-n","-ss",String(start),"-i",file,"-t",String(seconds),
    "-an","-vf","crop=1280:720:0:0,fps="+rate,"-q:v","2","-start_number","0",
    path.join(output,prefix+"%03d.jpg")],{windowsHide:true});
}

await film("Forklift-Pickup",0,10,"The forks pick up a thirty-kilogram box. Ahead is a blind crossing where a cart can pass across the load.");
await film("LoadWise-Rover",49,10,"The governor runs here on a QNX 8 guest. Gazebo on the host applies wheel forces and measures the pallet and the cart.");
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:720,deviceScaleFactor:1,mobile:false});
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(page)).href});
  await until(()=>evaluate("Boolean(window.blindCorner)"),"offline blind crossing",15000);
  await evaluate("window.blindCorner.ready.then(()=>true)");
  await evaluate(`{const s=document.createElement("style");
    s.textContent="details,#error{display:none} body{overflow:hidden}";
    document.head.append(s)} true`);

  async function clip(start,end,seconds,caption,revealed=true) {
    const {frames}=scene(seconds,caption,{kind:"matched-blind-corner-recordings",revealed,
      sim_s:revealed?[start,end]:null,
      runs:Object.fromEntries(Object.entries(runs).map(([k,m])=>[k,{run_id:m.run_id,poses_sha256:m.artifact_sha256["poses.json.gz"]}]))});
    const count=start===end?1:frames.length;
    let screen;
    for(let i=0;i<count;i++) {
      const t=count===1?start:start+(end-start)*i/(count-1);
      if(revealed) await evaluate("window.blindCorner.seek("+t+");true");
      await evaluate("new Promise(done=>requestAnimationFrame(()=>done(true)))");
      screen = Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91})).data,"base64");
      await writeFile(path.join(output,frames[i]),screen);
    }
    // The encoder uses the true still-frame duration when a shot is intentionally held.
    if(count===1) capture.scenes.at(-1).frames=[frames[0]];
  }
  await evaluate("window.blindCorner.choose('limited');true");
  await clip(0,0,6,"Both drivers can see only forty-five centimetres. Would you slow down before you can see the cart?",false);
  await evaluate("window.blindCorner.reveal();true");
  await clip(8.2,runs.ordinary.events.overrun,7,"On the left the approach is unrestricted. On the right a mapped zone reduces the requested speed before either driver sees traffic.");
  await clip(runs.ordinary.events.overrun,impact,6,"The unrestricted rover crosses its reserve. Gazebo then records contact between its right tine and the cart body.");
  await clip(impact,zone.closest,6,"The other rover stops with the pallet still raised. Its closest recorded clearance is twenty-two centimetres.");
  await clip(zone.closest,zone.resume+.4,6,"Five clear observations release the hold. The wheels begin moving again at fourteen point zero four simulated seconds.");
  await evaluate("document.querySelector('[data-camera=route]').click();true");
  await clip(zone.resume+.4,zone.dock,8,"The rover restores its transport speed and docks at twenty-six point four two seconds. The box stays on the pallet.");
  await clip(zone.dock,zone.dock,7,"With the cart parked, slowing early costs three point eight seconds. The route engineer can decide whether to accept that cost.");
  capture.browser=info.product;
  assert.deepEqual(exceptions,[]);
});
await film("LoadWise-Rover",8,10,"The same project tests a separate rack and turn. A forty-millisecond change in takeover timing separated docking from rollover in these runs.");
await film("LoadWise-Rover",156,8,"Every drive has an evidence export. The team can repeat the failure, change one decision and measure the result.");
await writeFile(path.join(output,"capture.json"),JSON.stringify(capture,null,2)+"\n");
