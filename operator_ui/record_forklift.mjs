// Record the offline QNX/Gazebo replay at declared simulation times.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, output] = process.argv.slice(2);
if (!output) throw Error("Pass Python, Chrome and a new frame directory.");
await mkdir(output, {recursive:false});
const replay = path.resolve("submission/Forklift-Replay.html");
const evidence = {html_sha256:createHash("sha256").update(await readFile(replay)).digest("hex")};
const scenes = [], clips = [];
await withBrowser(python, chrome, async ({cdp, evaluate, info, exceptions}) => {
  await cdp("Emulation.setDeviceMetricsOverride", {width:1280,height:720,deviceScaleFactor:1,mobile:false});
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs", {urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Page.navigate", {url:pathToFileURL(replay).href});
  await until(() => evaluate("Boolean(window.forkReplay)"), "measured fork motion", 15000);
  await evaluate("window.forkReplay.ready.then(()=>true)");
  // Keep the actual simulation canvas and its live readouts legible at video size.
  await evaluate(`{
    const style = document.createElement('style');
    style.textContent = \`
      .masthead { padding: 9px 26px; }
      main { padding: 12px 24px 0; }
      .intro { margin-bottom: 10px; }
      .intro h1 { font-size: 39px; margin: 3px 0; }
      .intro .eyebrow, .intro p:last-child, .camera-controls, #evidence, #error { display: none; }
      .workspace { grid-template-columns: minmax(0,3.15fr) minmax(239px,.85fr); gap: 12px; }
      .stage { height: 511px; }
      .transport { padding: 7px 12px 9px; }
      .markers { margin-top: 4px; }
      #play { display: none; }
      .instruments { padding: 16px; }
      .metrics div { padding-block: 12px; }
    \`;
    document.head.append(style);
  } true`);
  const mission = async height => JSON.parse(await readFile("results/forklift/qnx-"+height+"/mission.json","utf8"));
  async function clip(height, camera, start, end, seconds, caption) {
    const run = await mission(height);
    assert.ok(run.passed && run.producer === "qnx-lockstep");
    await evaluate("window.forkReplay.select("+JSON.stringify(height)+"); window.forkReplay.pause(); window.forkReplay.camera("+JSON.stringify(camera)+"); true");
    const images = [];
    for (let i=0; i<seconds*12; i++) {
      const t = start + (end-start)*i/(seconds*12-1);
      await evaluate("window.forkReplay.seek("+t+"); new Promise(r=>requestAnimationFrame(()=>r(true)))");
      const {data} = await cdp("Page.captureScreenshot", {format:"jpeg",quality:88});
      const name = "clip-"+clips.length+"-"+String(i).padStart(3,"0")+".jpg";
      await writeFile(path.join(output,name),Buffer.from(data,"base64"));
      images.push(name);
    }
    scenes.push({seconds,caption,frames:images});
    clips.push({kind:"recorded-link-poses",run_id:run.run_id,height,camera,sim_s:[start,end],
                pose_sha256:run.artifact_sha256["poses.json.gz"]});
  }
  const high=await mission("high"), low=await mission("low");
  const phase=(run,name)=>run.transitions.find(x=>x.phase===name).time_s;
  const turn = await evaluate('window.forkReplay.select("high").events.turn');
  await clip("high","follow",.02,phase(high,"lift"),5,"The pallet stays on the floor as the two forks slide underneath.");
  await clip("high","detail",phase(high,"lift"),phase(high,"carry"),5,"The forks lift the thirty-kilogram box through contact with the pallet.");
  await clip("high","route",phase(high,"carry"),turn,3,"QNX governs speed and steering.");
  await clip("high","follow",turn,high.terminal.time_s,4,"The loaded rover takes the turn and docks.");
  await clip("low","detail",phase(low,"lift"),phase(low,"carry")+.65,4,"On low lift, the pallet clears the floor by twelve centimetres.");
  assert.deepEqual(exceptions,[]);
  await writeFile(path.join(output,"capture.json"),JSON.stringify({browser:info.product,evidence,clip_index:clips,scenes},null,2)+"\n");
});
