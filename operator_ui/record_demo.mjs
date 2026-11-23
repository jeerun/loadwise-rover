// Record real browser frames from compatible saved Gazebo, supervision and campaign evidence.
import assert from "node:assert/strict";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {withBrowser, until} from "./chromium.mjs";
import {nativeSelection, nativeScenes} from "./native_demo.mjs";

const [python, chrome, captureDir, mode] = process.argv.slice(2);
if (!python || !chrome || !captureDir) throw Error("Pass Python, Chrome and a new capture directory.");
if (mode && mode !== "--native") throw Error("The optional fourth argument is --native.");
const root = fileURLToPath(new URL("../", import.meta.url));
const output = path.resolve(captureDir);
await mkdir(output, {recursive:false});
const acceptance = JSON.parse(await readFile(path.join(root,"results/console_acceptance/browser.json"),"utf8"));

await withBrowser(python, chrome, async ({origin,cdp,evaluate,click,value,info,exceptions}) => {
  const get = async (endpoint, params = {}) => {
    const response = await fetch(origin + "/api/" + endpoint + "?" + new URLSearchParams(params));
    if (!response.ok) throw Error(await response.text());
    return response.json();
  };
  const library = (await get("catalog")).records;
  const native = mode ? await nativeSelection(root,library) : null;
  const profiles = ["low_centered","raised_centered","raised_offset"];
  let ids;
  if (native) {
    ids = Object.fromEntries(profiles.map(p => [p,native.selected[p].id]));
  } else {
    const groups = library.filter(r => r.engine === "gazebo" && r.physics_step_s === .002 && Object.keys(r.members).length === 3);
    const family = groups.find(a => profiles.every(p => groups.some(b => b.family === a.family && b.profile === p)));
    if (!family) throw Error("Run all three matched 2 ms Gazebo profiles before recording.");
    ids = Object.fromEntries(profiles.map(p => [p,groups.find(r => r.profile === p && r.family === family.family).id]));
  }
  const records = Object.fromEntries(await Promise.all(Object.entries(ids).map(async ([p,k]) => [p,await get("record",{record:k})])));
  const plans = [];
  let serial = 0;
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:720,deviceScaleFactor:1,mobile:false});
  const sampleReady = () => evaluate("Number(document.getElementById('sample')?.max || 0) > 0");
  async function open(key) {
    await cdp("Page.navigate",{url:origin + "/?" + new URLSearchParams({record:key})});
    await until(async () => (await evaluate("document.getElementById('record')?.value")) === key &&
      (await sampleReady()), "record " + key);
  }
  async function scrollTo(id, align = "center") {
    await evaluate("document.getElementById(" + JSON.stringify(id) + ").scrollIntoView({block:" + JSON.stringify(align) + "})");
  }
  async function choose(id, choice) {
    await evaluate("(()=>{const s=document.getElementById(" + JSON.stringify(id) + ");s.value=" +
      JSON.stringify(choice) + ";return s.onchange?.();})()");
    await until(sampleReady,"recorded trace");
  }
  async function move(fraction) {
    await evaluate("(()=>{const s=document.getElementById('sample');s.value=Math.round(s.max*" +
      Number(fraction) + ");s.dispatchEvent(new Event('input'));})()");
  }
  async function scene(seconds, caption, slide = null) {
    const frames = [];
    const count = slide ? Math.ceil(seconds*4) : 1;
    for (let i=0; i<count; i++) {
      if (slide) await move(slide[0] + (slide[1]-slide[0])*(i/Math.max(1,count-1)));
      const name = "frame-" + String(++serial).padStart(4,"0") + ".jpg";
      const shot = await cdp("Page.captureScreenshot",{format:"jpeg",quality:95});
      await writeFile(path.join(output,name),Buffer.from(shot.data,"base64"));
      frames.push(name);
    }
    plans.push({seconds,caption,frames});
  }
  if (native) {
    await nativeScenes(native,{cdp,evaluate,open,scrollTo,choose,click,scene,get,origin,until},ids,records);
  } else {
    const metric = (profile,policy) => records[profile].metrics[profile].find(r => r.policy === policy);
    const time = (profile,policy) => metric(profile,policy).elapsed_s.toFixed(2);
    const low = records.low_centered.parameters, high = records.raised_centered.parameters, offset = records.raised_offset.parameters;
    const amount = low.payload_mass_kg;
    await open(ids.low_centered);
    await scene(9, `An engineer has changed the rack on a cargo rover. Can the robot deliver the same ${amount} kilogram load on the same route?`);
    await open(ids.raised_centered);
    await scrollTo("params");
    await scene(9, `Raising the load moves the combined center of mass from ${low.com_m[2].toFixed(3)} to ${high.com_m[2].toFixed(3)} meters. The cargo mass stays fixed.`);
    await open(ids.raised_offset);
    await scrollTo("params");
    await scene(9, `The offset profile adds ${Math.abs(offset.com_m[1]).toFixed(3)} meters of lateral displacement. These are declared engineering parameters, set before the mission.`);
    await open(ids.low_centered);
    await click("path-view");
    await scrollTo("plot");
    await scene(10,"Four steerable wheels follow a flat turn and approach a stop line. This cursor follows the body position reported by Gazebo.",[0,1]);
    await open(ids.raised_centered);
    await choose("policy","nominal");
    await scrollTo("comparison-panel");
    const nominal = metric("raised_centered","nominal");
    const outcome = nominal.rollover ? "rolled over" : nominal.line_crossing ? "crossed the stop line" : nominal.completed ? "completed its mission" : "stopped short of completion";
    await scene(9,`On the raised, centered load, the nominal ablation ${outcome}. Its peak absolute roll was ${nominal.max_roll_deg.toFixed(1)} degrees.`);
    await choose("policy","adaptive");
    await scrollTo("plot");
    await scene(10,"The adaptive controller limits speed before the turn. The dashed line is its command, and the solid line is the simulated body speed.",[0,1]);
    await scrollTo("matched-panel");
    const fixed = metric("raised_centered","conservative"), adaptive = metric("raised_centered","adaptive");
    const comparison = fixed.completed && adaptive.completed ?
      `Both governed policies finished with the raised, centered load. Adaptive took ${time("raised_centered","adaptive")} seconds and fixed conservative took ${time("raised_centered","conservative")}.` :
      "The matched table reports time only for completed missions. A stopped rover that falls short does not earn a completion time.";
    await scene(10,comparison);
    await open(acceptance.records.supervision);
    await scrollTo("plot");
    await scene(10,"The separate one dimensional supervision trial uses a real UDP governor process on this Windows host. Each response echoes the source state sequence.",[.02,.16]);
    await scene(10,"The fixture terminates its own planner. The governor requests a stop on stale planner input, and motion resumes after the explicit rearm.",[.30,.50]);
    await scene(10,"When the command producer disappears, the independent host actuator expires its last command. Finite braking takes time and distance.",[.86,1]);
  }
  await open(acceptance.records.search);
  await scene(native ? 8 : 10,"GuardianLab tests the straight line braking model. Seven fixed cases and two seeded samples use identical initial conditions and faults across policies.");
  const campaign = await get("record",{record:acceptance.records.search});
  await choose("case",campaign.reduction.scenario_id);
  await scrollTo("comparison-panel");
  await scene(10,"A delayed command can outlive the reaction budget while the plant continues accelerating. The campaign keeps the collision and its trace.");
  await scrollTo("reduction-panel");
  await scene(10,"The reducer removes events or halves their magnitudes. It accepts a change only when physical collision persists. Every attempted change remains visible.");
  await click("replay");
  await until(() => evaluate("document.getElementById('notice').textContent.startsWith('Saved experiment')"),"actual reduced replay");
  ids.replay = await value("record");
  await scrollTo("comparison-panel");
  await scene(native ? 9 : 10,"Replay executes all three policies from the reduced scenario and original time step. The adaptive collision persists in this fresh run.");
  const replay = await get("record",{record:ids.replay});
  assert.equal(replay.metrics[replay.cases[0]].find(r => r.mode === "adaptive").collision, true);
  await open(mode ? ids.native_gazebo || ids.native_dock : ids.raised_centered);
  await scrollTo("export");
  const response = await fetch(origin + await evaluate("new URL(document.getElementById('export').href).pathname + new URL(document.getElementById('export').href).search"));
  assert.equal(response.status,200);
  await response.arrayBuffer();
  await scene(native ? 9 : 12,mode ? "Download the evidence to inspect the target receipt, deployed governor digest, exact session and physical trace. Each run preserves its measured outcome." :
    "Export includes the world, commands, traces and outcomes. This recording covers the host workflow. Native sessions have a separate evidence view.");
  assert.deepEqual(exceptions,[]);
  await writeFile(path.join(output,"capture.json"),JSON.stringify({browser:info.product, captured_utc:new Date().toISOString(),
    evidence:{...ids, ...(native ? {} : {supervision:acceptance.records.supervision}), search:acceptance.records.search}, scenes:plans},null,2));
  console.log("Captured " + serial + " real browser frames across " + plans.length + " scenes.");
});
