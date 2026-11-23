import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import path from "node:path";

const profiles = ["low_centered","raised_centered","raised_offset"];
const policies = ["nominal","conservative","adaptive"];
const hash = bytes => createHash("sha256").update(bytes).digest("hex");

// Start with the plotted experiment plan, not the latest target session in the library.
export async function nativeSelection(root, library) {
  const results = path.join(root,"results"), series = path.join(results,"qnx_curved_replicates");
  const [planBytes,comparisonBytes,figure] = await Promise.all(["plan.json","comparison.json","payload-tradeoff.png"]
    .map(file => readFile(path.join(series,file))));
  const plan=JSON.parse(planBytes), comparison=JSON.parse(comparisonBytes);
  assert.equal(comparison.schema,"loadwise-native-route-replicates/1");
  assert.equal(hash(planBytes),comparison.plan_sha256);
  assert.equal(comparison.paired_differences.length,9);
  const selected = {}, governed = [];
  let family, suite, loss;
  for (const outcome of comparison.outcomes) {
    assert.equal(outcome.verified,true);
    const member=path.resolve(series,outcome.directory);
    const relative=path.relative(results,member).split(path.sep).join("/");
    assert.ok(!relative.startsWith("../") && !path.isAbsolute(relative));
    const entry = library.find(r => r.engine==="udp" && r.members[outcome.policy]===relative);
    const proof = entry?.native_members?.[outcome.policy];
    assert.ok(proof,`Missing correlated native record for ${relative}`);
    assert.equal(proof.run_id,outcome.run_id);
    assert.equal(proof.receipt_sha256,plan.proof.sha256);
    assert.equal(proof.binary_sha256,plan.proof.producer_sha256);
    assert.equal(hash(await readFile(path.join(member,"native.json"))),outcome.receipt_sha256);
    assert.equal(proof.receipt,suite ?? proof.receipt); suite=proof.receipt;
    if (outcome.scenario==="producer-loss") { loss=entry; continue; }
    if (outcome.policy!=="nominal") {
      assert.equal(outcome.outcome,"docked");
      governed.push(outcome);
    }
    if (outcome.block===1) {
      assert.equal(entry.family,family ?? entry.family); family=entry.family;
      assert.equal(entry.id,selected[outcome.profile]?.id ?? entry.id);
      selected[outcome.profile]=entry;
    }
  }
  for (const profile of profiles)
    assert.deepEqual(Object.keys(selected[profile].native_members).sort(),[...policies].sort());
  assert.equal(governed.length,18);
  const dock=library.find(r => r.target_proof?.trial==="dock" && r.target_proof.receipt===suite);
  assert.ok(dock && loss?.native_members?.adaptive,"The plotted matrix needs its own native dock and producer-loss trial.");
  assert.equal(hash(await readFile(path.join(results,suite))),plan.proof.sha256);
  return {selected,governed,dock,loss,comparison,figure,
    provenance:{figure:"qnx_curved_replicates/payload-tradeoff.png",figure_sha256:hash(figure),
      comparison:"qnx_curved_replicates/comparison.json",comparison_sha256:hash(comparisonBytes),
      plan_sha256:hash(planBytes),suite_sha256:plan.proof.sha256,route_binary_sha256:plan.proof.producer_sha256}};
}

export async function nativeScenes(selection, tools, ids, records) {
  const {cdp,evaluate,open,scrollTo,choose,click,scene,get,origin,until} = tools;
  const {comparison,figure,governed,dock,loss,provenance} = selection;
  const native=dock.target_proof;
  Object.assign(ids,{native_suite:native.receipt,native_dock:dock.id,native_gazebo:ids.raised_centered,
    native_loss:loss.id,scientific_figure:provenance});

  // Show unaltered sections of the checked-in scientific PNG at presentation scale.
  const width=figure.readUInt32BE(16), height=figure.readUInt32BE(20);
  assert.equal(width,1360); assert.equal(height,1750);
  async function showFigure(top,bottom) {
    const scale=Math.min(1280/width,720/(bottom-top));
    const w=Math.round(width*scale), h=Math.round((bottom-top)*scale);
    const html=`<body style="margin:0;height:100vh;display:grid;place-items:center;background:#fafaf7">
      <div style="width:${w}px;height:${h}px;overflow:hidden"><img alt="Measured payload tradeoff"
      style="display:block;width:${w}px;transform:translateY(-${Math.round(top*scale)}px)"
      src="data:image/png;base64,${figure.toString("base64")}"></div></body>`;
    await cdp("Page.navigate",{url:"data:text/html;base64,"+Buffer.from(html).toString("base64")});
    await until(() => evaluate("document.images[0]?.complete && document.images[0].naturalHeight===1750"),"source figure");
  }
  async function targetCheck(check) {
    await cdp("Page.navigate",{url:origin+"/target?"+new URLSearchParams({receipt:native.receipt,check})});
    await until(() => evaluate(`document.getElementById('program')?.value===${JSON.stringify(check)} && !!document.getElementById('stdout').textContent.trim()`),"native "+check);
  }

  const low=records.low_centered.parameters, high=records.raised_centered.parameters, offset=records.raised_offset.parameters;
  await open(ids.low_centered);
  await scene(8,`An engineer changed this cargo rack. Can the same rover carry the same ${low.payload_mass_kg} kilogram load through a turn and still dock?`);
  await showFigure(235,905);
  await scene(12,`Raising the load moves the combined center of mass from ${low.com_m[2].toFixed(3)} to ${high.com_m[2].toFixed(3)} meters. The offset rack shifts it ${Math.abs(offset.com_m[1]).toFixed(3)} meters to the right.`);
  await targetCheck("hello");
  await scene(8,`Gazebo runs the four-wheel plant on Windows. QNX ${native.release} runs the motion governor on this separate x86-64 guest.`);
  await open(ids.low_centered); await click("path-view"); await scrollTo("plot");
  await scene(9,"The QNX process governs speed, turning curvature and acceleration. On the host, bounded wheel torques move the rover along the measured path.",[0,1]);
  await open(ids.raised_centered); await choose("policy","nominal"); await scrollTo("comparison-panel");
  const rows=records.raised_centered.metrics.raised_centered;
  const nominal=rows.find(r=>r.policy==="nominal"), adaptive=rows.find(r=>r.policy==="adaptive"), fixed=rows.find(r=>r.policy==="conservative");
  assert.ok(nominal.rollover && adaptive.completed && fixed.completed);
  await scene(9,`The nominal ablation rolls the raised, centered load at ${nominal.elapsed_s.toFixed(2)} simulated seconds. Its peak roll reaches ${nominal.max_roll_deg.toFixed(1)} degrees.`);
  await choose("policy","adaptive"); await scrollTo("plot");
  await scene(10,`QNX slows the rover before the turn. In this run the adaptive policy docks in ${adaptive.elapsed_s.toFixed(2)} seconds. The fixed conservative policy takes ${fixed.elapsed_s.toFixed(2)}.`,[0,1]);
  const diff=p=>comparison.by_profile[p].paired_adaptive_minus_fixed_s;
  await showFigure(911,1749);
  await scene(12,`All eighteen governed missions docked. Across three paired blocks, adaptive saved a median of ${(-diff("low_centered").median).toFixed(2)} seconds on the low load and ${(-diff("raised_centered").median).toFixed(2)} on the raised, centered load.`);
  const offsets=comparison.paired_differences.filter(r=>r.profile==="raised_offset").map(r=>r.adaptive_minus_fixed_s);
  assert.ok(offsets.length===3 && offsets.filter(v=>v<0).length===2 && offsets.filter(v=>v>0).length===1);
  await showFigure(1308,1749);
  await scene(10,`The offset rack gave no consistent gain. Adaptive was ${(-Math.min(...offsets)).toFixed(2)} seconds faster in two blocks and ${Math.max(...offsets).toFixed(2)} seconds slower in the third.`);
  await open(ids.raised_offset); await choose("policy","adaptive"); await scrollTo("decisions");
  const flags=governed.map(r=>r.infeasible_samples);
  await scene(10,`Each completed mission still recorded ${Math.min(...flags)} to ${Math.max(...flags)} infeasible command samples. The report retains those alongside independent roll, clearance and docking measurements.`);
  await targetCheck("reply_after_receive");
  const elapsed=/elapsed_ms=(\d+)/.exec(native.reply_probe)[1];
  await scene(8,`A QNX server stalled after receiving a request. Its reply-blocked client timed out after ${elapsed} guest milliseconds.`);
  await open(dock.id); await scrollTo("plot");
  const dockData=await get("record",{record:dock.id});
  assert.ok(dockData.windows_reference?.completed);
  await scene(9,`In a separate straight-line test, QNX stopped ${dockData.clearance_m.toFixed(3)} meters from the obstacle. A matching Windows governor stopped at ${dockData.windows_reference.clearance_m.toFixed(3)} meters.`,[.1,1]);
  const trial=await get("record",{record:loss.id});
  const stopped=trial.metrics[trial.profile].find(r=>r.policy==="adaptive");
  assert.ok(stopped.checks.stopped_after_expiry && Number.isFinite(stopped.expiry_after_stop_request_ms));
  await open(loss.id); await choose("policy","adaptive"); await scrollTo("plot");
  await scene(10,`We terminated the moving QNX producer. The host expired its command ${stopped.expiry_after_stop_request_ms.toFixed(0)} milliseconds after the stop request and braked the rover to rest.`,[.3,1]);
}
