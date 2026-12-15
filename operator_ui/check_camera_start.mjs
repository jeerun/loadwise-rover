// Cold operator visit on loopback. Elapsed wall time and gaps between
// animation callbacks are browser observations, never physics or deadlines.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createRequire} from "node:module";
import {writeFile} from "node:fs/promises";

const [root, layout, output, inspection] = process.argv.slice(2);
assert.ok(/^http:\/\/127\.0\.0\.1:\d+\/$/.test(root) && ["desk", "touch"].includes(layout) && output);
const touch = layout === "touch";
const sizes = ["320x568", "320x640", "390x844", "400x732"];
if (inspection) assert.ok(touch && sizes.includes(inspection));
const [width,height] = (inspection || (touch ? "400x732" : "1536x768")).split("x").map(Number);
const viewport = {width,height};
const deviceScaleFactor = touch ? 2.4 : 1.25;
const sha = data => createHash("sha256").update(data).digest("hex");
const manifest = await fetch(root+"manifest.json", {redirect:"error"});
assert.equal(manifest.status, 200);
const bytes = Buffer.from(await manifest.arrayBuffer());
const presentation = "submission/forklift-presentation.bin";
const expected = JSON.parse(bytes).files[presentation].sha256;
const {chromium} = createRequire(import.meta.url)("playwright");
const browser = await chromium.launch({executablePath:process.env.CHROME_PATH});
const result = {manifest:sha(bytes), layout, viewport, deviceScaleFactor,
  browser:browser.version(), platform:process.platform, errors:[], writes:[]};
try {
  const page = await browser.newPage({viewport, deviceScaleFactor, isMobile:touch, hasTouch:touch});
  page.on("pageerror", e=>result.errors.push(e.message));
  page.on("request", r=>{ if (r.method() !== "GET") result.writes.push(r.method()); });
  const asset = page.waitForResponse(root + presentation);
  await page.goto(root, {waitUntil:"commit"});
  result.presentation = sha(await (await asset).body());
  assert.equal(result.presentation, expected);
  await page.waitForFunction(()=>document.documentElement.dataset.serviceBanks &&
    document.documentElement.dataset.factoryEquipment === "ready" &&
    window.squareInspection?.().draw && !document.querySelector("[data-loadwise-intro]"));
  const activate = selector => touch ? page.locator(selector).tap() : page.locator(selector).click();
  await activate("#dispatchShift");
  await page.locator("#dispatchLegs li:nth-child(5)").waitFor();
  assert.equal(await page.evaluate(()=>squareFleetInspection().history.length), 0);

  await page.evaluate(()=>{
    const trace = window.cameraProbe = {frames:[]};
    document.addEventListener("click", event=>{
      if (!event.isTrusted) return;
      if (event.target.closest("#dispatchConfirm")) trace.send = performance.now();
      if (event.target.closest('[data-camera-preview="forklift-2"], [data-touch-vehicle-camera]'))
        trace.open = performance.now();
    }, true);
    function sample() {
      const now = performance.now();
      trace.frames.push(now);
      if (trace.send && !trace.tile) {
        const tile = document.querySelector('[data-camera-preview="forklift-2"] canvas[data-camera-status="ready"]');
        if (tile && JSON.parse(tile.dataset.cameraSample).vehicle === "forklift-2") trace.tile = now;
      }
      if (trace.open) {
        const view = document.querySelector('#fleetCameraPicture[data-camera-status="ready"]');
        if (view && !view.hidden && JSON.parse(view.dataset.cameraSample).vehicle === "forklift-2") {
          trace.lens = now;
          return;
        }
      }
      requestAnimationFrame(sample);
    }
    sample();
  });
  await activate("#dispatchConfirm");
  await page.waitForFunction(()=>squareFleetInspection().history.length===5);
  result.replies = await page.evaluate(()=>squareFleetInspection().history.map(r=>r.seq));
  assert.deepEqual(result.replies,[99,65,43,11,147]);
  if (touch) {
    await activate('[data-fleet-actor="forklift-2"]');
    await page.waitForFunction(()=>squareFleetInspection().selected==="forklift-2");
  } else {
    await page.waitForFunction(()=>window.cameraProbe.tile);
    await activate("#mapSizeToggle");
  }
  await activate(touch ? "[data-touch-vehicle-camera]" : '[data-camera-preview="forklift-2"]');
  await page.waitForFunction(()=>window.cameraProbe.lens);
  const {frames,send,tile,open,lens} = await page.evaluate(()=>window.cameraProbe);
  const span = (start,end)=>{
    assert.ok(start > 0 && end >= start);
    const times = [start, ...frames.filter(t=>t>start && t<end), end];
    const gaps = times.slice(1).map((t,i)=>Math.round((t-times[i])*10)/10);
    return {elapsed_ms:Math.round(end-start), longest_gap_ms:Math.max(...gaps), gaps_ms:gaps};
  };
  if (!touch) result.confirm_to_tile = span(send,tile);
  result.open_to_front = span(open,lens);
  // Only run the regression on the candidate. Keep the cold-start procedure
  // identical on archived releases where the instrument used a smaller slot.
  if (inspection) {
    await page.waitForFunction(()=>squareFleetInspection().vehicles.find(v=>v.id==="forklift-2")?.state==="Moving");
    const panel = page.locator("#fleetCameraMonitor");
    const row = panel.locator('.motionFleetRow[data-vehicle="forklift-2"]');
    await row.evaluate(el=>el.scrollIntoView({block:"center"}));
    const from = await panel.evaluate(el=>el.scrollTop);
    assert.ok(from > 0, "start partway through the in-transit list");
    await row.tap();
    await panel.locator('.wireEntry[data-seq="65"] [data-wire="reply"]').filter({hasText:"ADMIT"}).waitFor();
    const detail = await panel.evaluate(el=>{
      const rect = sel=>el.querySelector(sel).getBoundingClientRect();
      const header = rect("#motionMonitor > summary").bottom;
      const bottom = el.getBoundingClientRect().bottom;
      const boxes = [".motionName",".motionReadout",".motionPlot",".wireIdentity"].map(sel=>{
        const r = rect(sel);
        return {sel,width:r.width,height:r.height,afterHeader:r.top-header,beforeEdge:bottom-r.bottom};
      });
      return {vehicle:el.querySelector("#motionMonitor").dataset.vehicle,
        identity:el.querySelector(".wireIdentity").innerText,eta:el.querySelector(".motionReadout").innerText,top:el.scrollTop,boxes};
    });
    assert.equal(detail.vehicle,"forklift-2");
    assert.match(detail.identity,/Forklift 02.*#65 ADMIT/);
    assert.match(detail.eta,/^\d+\.\d+ s$/);
    assert.equal(detail.top,0);
    for (const b of detail.boxes) assert.ok(b.width>0 && b.height>0 && b.afterHeader>=0 && b.beforeEdge>=0,JSON.stringify(b));
    await page.screenshot({path:output+".png",scale:"css"});
    const reading = await panel.evaluate(el=>{
      el.scrollTop = 36;
      return {scroll:el.scrollTop,clock:squareFleetInspection().time_s};
    });
    assert.ok(reading.scroll>0);
    await page.waitForFunction(t=>squareFleetInspection().time_s>=t+1,reading.clock);
    const retained = await panel.evaluate(el=>el.scrollTop);
    assert.equal(retained,reading.scroll,"refreshes left the wire reader in place");
    result.instrument = {from,detail,reading,retained};
  }
  await activate("#fleetCameraBack");
  await page.locator("#fleetCameraView").waitFor({state:"hidden"});
  assert.deepEqual(result.errors,[]);
  assert.deepEqual(result.writes,[]);
  await writeFile(output,JSON.stringify(result,null,2)+"\n",{flag:"wx"});
  console.log("PASS",layout,result.manifest.slice(0,12),"tile / lens (ms)",
    result.confirm_to_tile?.elapsed_ms ?? "n/a",result.open_to_front.elapsed_ms);
} finally {
  await browser.close();
}
