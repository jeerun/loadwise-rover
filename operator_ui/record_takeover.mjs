// Prepend the measured intervention experiment to the existing native operator footage.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {copyFile, mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {withBrowser, until} from "./chromium.mjs";

const [python, chrome, earlierDir, output] = process.argv.slice(2);
if (!output) throw Error("Pass Python, Chromium, a native submission capture and a new output directory.");
const previous = JSON.parse(await readFile(path.join(earlierDir,"capture.json"),"utf8"));
assert.equal(previous.clip_index[0].id,"low_centered_adaptive");
assert.equal(previous.clip_index[4].kind,"live-native-command-recording");
await mkdir(output,{recursive:false});
const scenes=[], index=[];
const pairBytes=await readFile("results/takeover/pair.json");
const evidence={...previous.evidence,takeover_pair_sha256:createHash("sha256").update(pairBytes).digest("hex")};
await withBrowser(python,chrome,async({origin,cdp,evaluate,info,exceptions})=>{
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:720,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:origin+"/takeover?present=1&paused=1"});
  await until(()=>evaluate("Boolean(window.takeoverReplay)"),"paired playback");
  await evaluate("window.takeoverReplay.ready.then(()=>true)");
  const initial=await evaluate("window.takeoverReplay.state()");
  const {early,late}=initial;
  assert.equal(early.outcome,"docked");
  assert.equal(late.outcome,"rollover");
  const delta=Math.round(1000*(late.switch_s-early.switch_s));
  assert.ok(delta>0 && early.end_s>late.end_s && late.end_s>early.switch_s);
  async function record(seconds,caption,revealed,atTime,right="late") {
    const count=seconds*15;
    const frames=[], sceneIndex=scenes.length;
    await evaluate("window.takeoverReplay.reveal("+revealed+");window.takeoverReplay.pause();true");
    if (right==="middle") await evaluate("window.takeoverReplay.compare('middle').then(()=>true)");
    for(let frame=0;frame<count;frame++) {
      const time=atTime(frame/(count-1));
      await evaluate("window.takeoverReplay.seek("+time+");new Promise(r=>requestAnimationFrame(()=>r(true)))");
      const name="branch-"+sceneIndex+"-"+String(frame).padStart(3,"0")+".jpg";
      const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:91});
      await writeFile(path.join(output,name),Buffer.from(data,"base64"));
      frames.push(name);
    }
    scenes.push({seconds,caption,frames});
    index.push({scene:sceneIndex,kind:"paired-takeover-poses",revealed,right,sim_s:[atTime(0),atTime(1)],
      switch_s:[early.switch_s,late.switch_s],source:"results/takeover/pair.json"});
  }
  await record(8,
    "The same thirty kilogram load enters the same corner twice. Adaptive control on QNX starts "+delta+" milliseconds later on the right. Will both rovers dock?",
    false,t=>initial.before_s*Math.min(t/.80,1));
  await record(12,
    "Switch at "+early.switch_s.toFixed(2)+" simulated seconds and the rover docks. Switch at "+late.switch_s.toFixed(2)+" and it rolls. Both runs shared the same motion up to the first intervention.",
    true,t=>{
      const start=Math.max(0,early.switch_s-.15);
      if(t<.55) return start+(late.end_s-start)*t/.55;
      return late.end_s+(early.end_s-late.end_s)*Math.min((t-.55)/.35,1);
    });
  const middle=JSON.parse(await readFile("results/takeover-native/middle_1/mission.json","utf8"));
  assert.equal(middle.outcome,"line_crossing");
  await record(8,
    "The middle run crossed the dock line upright. When we halved the physics step and repeated it with the host controller, it rolled. That timing needs more testing.",
    true,t=>middle.terminal.time_s-1.6+1.6*Math.min(t/.72,1),"middle");
  // Preserve the deployment, comparisons, faults and replay from the native console recording.
  for (const i of [0,...previous.scenes.map((_,i)=>i).slice(3)]) {
    const old=previous.scenes[i];
    for (const name of new Set(old.frames)) await copyFile(path.join(earlierDir,name),path.join(output,name));
    const caption=i===0
      ? "For the regular delivery, a periodic QNX process governs this rover over the network. Here the same cargo rides low and the rover docks."
      : old.caption;
    scenes.push({...old,caption});
    index.push({...previous.clip_index[i],scene:scenes.length-1});
  }
  assert.deepEqual(exceptions,[]);
  const capture={browser:info.product,captured_utc:new Date().toISOString(),evidence,clip_index:index,scenes};
  await writeFile(path.join(output,"capture.json"),JSON.stringify(capture,null,2)+"\n");
  console.log(scenes.length+" scenes, "+scenes.reduce((n,s)=>n+s.seconds,0)+" video seconds");
});
