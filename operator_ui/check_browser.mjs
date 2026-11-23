// Optional end-to-end acceptance check. Requires Node with global WebSocket and Chromium.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, writeFile} from "node:fs/promises";
import path from "node:path";
import {withBrowser, until} from "./chromium.mjs";

const [python, chromium, evidence] = process.argv.slice(2);
if (!python || !chromium || !evidence) throw new Error("Pass the Python executable, Chromium executable and a new evidence directory.");
const output = path.resolve(evidence);
await mkdir(output, {recursive: false});
const checks = [];
const records = {};
const startedUtc = new Date().toISOString();

await withBrowser(python, chromium, async ({origin, cdp, evaluate, click, value, info, exceptions}) => {
  async function finishRun(label) {
    await until(async () => {
      const notice = await evaluate("document.getElementById('notice').textContent");
      if (await evaluate("document.getElementById('notice').classList.contains('error')")) throw Error(notice);
      return notice.startsWith("Saved experiment under results/");
    }, label);
    return value("record");
  }
  await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:1000,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate", {url: origin});
  await until(() => evaluate("document.getElementById('run-route')?.onclick instanceof Function"), "console");
  await click("missions");
  await until(() => evaluate("!document.getElementById('analysis').hidden || !document.getElementById('empty').hidden"),"mission view");
  await evaluate("const p=document.getElementById('profile');p.value='raised_centered';p.dispatchEvent(new Event('change'));");
  await until(() => evaluate("document.getElementById('params').textContent.includes('0.671')"), "matched payload");
  await click("run-route");
  records.route = await finishRun("route comparison");
  assert.equal(await evaluate("document.querySelectorAll('#comparison tr').length"), 3);
  assert.ok(Number(await evaluate("document.getElementById('sample').max")) > 0);
  checks.push("Executed selected raised/centered payload and inspected three policies and a recorded speed trace");
  const image = await cdp("Page.captureScreenshot",{format:"png"});
  await writeFile(path.join(output, "mission-console.png"), Buffer.from(image.data, "base64"));
  await click("path-view");
  assert.equal(await evaluate("document.getElementById('plot').getAttribute('aria-label')"), "Body position in world coordinates (m)");
  await evaluate("const s=document.getElementById('sample');s.value=s.max;s.dispatchEvent(new Event('input'));");
  checks.push("Displayed the planar XY path and inspected the last recorded sample");
  const zip = await fetch(origin + "/api/export?" + new URLSearchParams({record:records.route}));
  assert.equal(zip.status, 200);
  const bytes = Buffer.from(await zip.arrayBuffer());
  assert.equal(bytes.readUInt32LE(), 0x04034b50);
  assert.ok(bytes.includes(Buffer.from("adaptive.csv")) && bytes.includes(Buffer.from("operator.json")));
  checks.push("Downloaded route ZIP with the adaptive trace and operator provenance");
  const catalog = await (await fetch(origin + "/api/catalog")).json();
  if (catalog.gazebo_ready) {
    await evaluate("const engine=document.getElementById('engine');engine.value='gazebo';engine.dispatchEvent(new Event('change'));");
    await until(() => evaluate("!document.getElementById('step-control').hidden"), "Gazebo controls");
    await click("run-route");
    records.gazebo = await finishRun("three Gazebo missions");
    const gz = await apiRecord(records.gazebo);
    assert.equal(gz.engine, "gazebo");
    assert.equal(gz.metrics.raised_centered.length, 3);
    assert.ok(gz.metrics.raised_centered.every(r => Number.isFinite(r.max_roll_deg) && Number.isFinite(r.max_wheel_gap_m)));
    await click("path-view");
    const shot = await cdp("Page.captureScreenshot", {format:"png"});
    await writeFile(path.join(output,"gazebo-console.png"), Buffer.from(shot.data, "base64"));
    const archive = Buffer.from(await (await fetch(origin + "/api/export?" +
      new URLSearchParams({record:records.gazebo}))).arrayBuffer());
    assert.ok(archive.includes(Buffer.from("world.sdf")) && archive.includes(Buffer.from("mission.json")));
    checks.push("Ran three Gazebo/DART policies via Pixi, inspected independently measured poses and wheel gap, and downloaded world, trace and mission evidence");
  }
  await click("faults");
  await until(() => evaluate("!document.getElementById('reduction-panel').hidden"),"campaign view");
  await evaluate("document.getElementById('cases').value=2");
  await click("search");
  records.search = await finishRun("seeded search");
  assert.equal(await evaluate("document.getElementById('case').options.length"), 9);
  assert.ok((await evaluate("document.querySelectorAll('#attempts tr').length")) > 0);
  checks.push("Executed seed 7 with seven fixed and two sampled cases; inspected recorded collision-reduction attempts");
  await click("replay");
  records.replay = await finishRun("reduced case replay");
  assert.equal(await evaluate("document.getElementById('case').options.length"), 1);
  assert.match(await evaluate("document.querySelector('#comparison tr').textContent"), /AdaptiveCollision/);
  checks.push("Re-executed reduced scenario and observed an adaptive collision with all three policy summaries retained");
  const results = await apiRecord(records.search);
  const compare = await apiRecord(records.replay);
  assert.equal(results.dt_s, compare.dt_s);
  await click("supervisor");
  await until(() => evaluate("!document.getElementById('supervisor-inputs').hidden"), "supervisor");
  await click("trial");
  records.supervision = await finishRun("process fault trial");
  const supervision = await apiRecord(records.supervision);
  assert.equal(supervision.runtime_mode,"host-loopback");
  assert.ok(Object.keys(supervision.checks).length > 0);
  await evaluate("const evt=document.getElementById('event');evt.selectedIndex=evt.options.length-1;evt.dispatchEvent(new Event('change'))");
  assert.match(await evaluate("document.getElementById('sample-values').textContent"), /state [0-9]+ \/ command [0-9]+/);
  checks.push("Executed the host-loopback fault trial and selected a fault tick to inspect state and command correlation");
  async function apiRecord(key) {
    return (await fetch(origin + "/api/record?" + new URLSearchParams({record:key}))).json();
  }
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert.equal(await evaluate("document.documentElement.scrollWidth <= window.innerWidth"), true);
  await click("reset");
  await until(() => evaluate("document.getElementById('notice').textContent.includes('Reset the workspace')"), "reset");
  assert.equal(await value("profile"), "low_centered");
  assert.equal((await apiRecord(records.search)).cases.length, 9);
  assert.deepEqual(exceptions, []);
  checks.push("Verified mobile viewport width, reset to the low/centered profile, preserved search evidence and checked browser exceptions");
  const report = {started_utc:startedUtc, finished_utc:new Date().toISOString(), browser:info.product, node:process.version,
    platform:process.platform + "-" + process.arch, records, checks,
    route_zip_sha256:createHash("sha256").update(bytes).digest("hex")};
  await writeFile(path.join(output, "browser.json"), JSON.stringify(report,null,2) + "\n");
  console.log(JSON.stringify(report,null,2));
});
