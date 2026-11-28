// Use the single-page site the way a reviewer does. Switch vehicles and views back and forth on a
// desktop and a phone viewport, and match what each view shows to its source records.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {setTimeout as sleep} from "node:timers/promises";
import {until, withBrowser} from "./chromium.mjs";
import {checkScoutStudio} from "./check_scout_studio.mjs";
import {checkLiftDesk} from "./check_lift_desk.mjs";

const [python, chrome, html = "submission/LoadWise-Rover.html", out = "results/rover-site"] = process.argv.slice(2);
if (!chrome) throw Error("Pass Python and Chromium executables.");
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const page = await readFile(html, "utf8");
const block = id => JSON.parse(page.match(new RegExp('<script type="application/json" id="' + id + '">([\\s\\S]*?)</script>'))[1]);
const manifest = block("hub-manifest"), results = block("hub-results-data");
// The site must carry the audited standalone pages unchanged.
for (const item of manifest.pages) {
  const original = await readFile(path.join("submission", item.file));
  assert.equal(sha(original), item.sha256, item.file);
  assert.equal(block("hub-page-" + item.view), original.toString("utf8"), "embedded " + item.file);
}
// The exporter reads the QNX build manual as it existed at c3d7676 from its preserved, byte-identical copy.
const recordedPath = file => file === "docs/QNX_RUNTIME.md" ? "docs/QNX_RUNTIME.c3d7676.md" : file;
for (const item of results.receipts) assert.equal(sha(await readFile(recordedPath(item.path))), item.sha256, item.path);
const runs = {};
for (const key of ["early", "late"]) {
  const folder = "results/chicane/qnx-" + key + "-2ms/";
  runs[key] = {mission: JSON.parse(await readFile(folder + "mission.json")),
    poses: JSON.parse(gunzipSync(await readFile(folder + "poses.json.gz"))).frames};
}
const proof = JSON.parse(await readFile("results/qnx_native/trial04/proof.json"));
const observedFolder = "results/qnx-route-observer/trials/producer-loss/";
const lossMission = JSON.parse(await readFile(observedFolder + "mission.json"));
const lossAudit = JSON.parse(await readFile("results/qnx-route-observer/audit.json"))["producer-loss"];
const plotBytes = await readFile("results/qnx-route-observer/timeline.png");
assert.equal(sha(Buffer.from(results.observed_loss.timeline.split(",")[1], "base64")), sha(plotBytes));
// The scout's QNX replay must show the native trials of the balanced-scout study: eight falls and three transfers.
// Its second view must show the archived floor drives.
const nativeFrames = {}, nativeReceipts = {}, armReceipts = [];
const native = async (key, folder, facts) => {
  nativeFrames[key] = gunzipSync(await readFile(folder + "/motion/frames.ndjson.gz")).toString().trim().split("\n").map(line => JSON.parse(line));
  nativeReceipts[key] = JSON.parse(await readFile(folder + "/native.json"));
  assert.equal(nativeFrames[key][0].session_id, nativeReceipts[key].session_id);
  assert.deepEqual([nativeReceipts[key].course, nativeReceipts[key].direction, nativeReceipts[key].mass_g], facts, key);
};
for (const fall of ["back", "front"]) for (const run of ["lever-1ms", "lever-2ms", "wheels-1ms", "wheels-2ms"]) {
  await native(fall + "-" + run, "results/scout-balanced/native/fall/" + fall + "/" + run, ["fall", fall, 4]);
  armReceipts.push(JSON.parse(await readFile("results/scout-arm/native/" + fall + "/" + run + "/native.json")));
}
for (const mass of [2, 4, 8]) await native("handling-" + mass + "g", "results/scout-balanced/native/place/" + mass + "g-1ms", ["place", null, mass]);
const floorIndex = JSON.parse(await readFile("results/scout-live/factory-recordings.json"));
const balancedAudit = JSON.parse(await readFile("results/scout-balanced/audit.json", "utf8")), transferAudit = balancedAudit.place;
const balancedPlan = JSON.parse(await readFile("results/scout-balanced/plan.json", "utf8"));
const target = JSON.parse(await readFile("results/robot_motion/target-screen.json"));
const profiles = [{name: "desktop", width: 1280, height: 900, mobile: false}, {name: "mobile", width: 390, height: 844, mobile: true}];
const file = pathToFileURL(path.resolve(html)).href;
const report = {schema: "loadwise-rover-site-browser/1", html_sha256: sha(await readFile(html)), html_bytes: (await readFile(html)).length,
  embedded_pages: Object.fromEntries(manifest.pages.map(p => [p.file, p.sha256])), viewports: {}, screenshots_sha256: {}};

await mkdir(out, {recursive: true});
await withBrowser(python, chrome, async ({cdp, evaluate, info, exceptions, logs}) => {
  await cdp("Log.enable");
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs", {urls: ["http://*", "https://*", "ws://*", "wss://*"]});
  await cdp("Network.emulateNetworkConditions", {offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0});
  const hub = () => evaluate("window.loadwiseHub ? loadwiseHub.state() : null");
  const inside = (view, expression) => evaluate(`(()=>{const w=document.getElementById("frame-${view}").contentWindow,d=w.document;return (${expression});})()`);
  const wait = (test, label, timeout = 30000) => until(async () => { try { return await test(); } catch { return null; } }, label, timeout);
  const shot = async name => {
    const bytes = Buffer.from((await cdp("Page.captureScreenshot", {format: "jpeg", quality: 84})).data, "base64");
    await writeFile(path.join(out, name + ".jpg"), bytes);
    report.screenshots_sha256[name] = sha(bytes);
  };

  for (const profile of profiles) {
    const {name, width, height, mobile} = profile, seen = {};
    await cdp("Page.navigate", {url: "about:blank"});
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: mobile, maxTouchPoints: mobile ? 5 : 1});
    // A real pointer press at the element's centre, through the frame it lives in.
    const tap = async (element, label = element) => {
      const box = await evaluate(`(()=>{const e=${element};if(!e)return null;e.scrollIntoView({block:"nearest",inline:"nearest"});
        const r=e.getBoundingClientRect();let x=r.left+r.width/2,y=r.top+r.height/2;const f=e.ownerDocument.defaultView.frameElement;
        if(f){const o=f.getBoundingClientRect();x+=o.left;y+=o.top;}return {x,y,w:r.width,h:r.height,vw:innerWidth,vh:innerHeight};})()`);
      assert.ok(box && box.w > 0 && box.h > 0 && box.x > 0 && box.x < box.vw && box.y > 0 && box.y < box.vh, "reachable control: " + label);
      if (mobile) {
        await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [{x: box.x, y: box.y}]});
        await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []});
      } else {
        for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type, x: box.x, y: box.y, button: "left", clickCount: 1});
      }
      return box;
    };
    const top = selector => `document.querySelector(${JSON.stringify(selector)})`;
    const framed = (view, id) => `document.getElementById("frame-${view}").contentDocument.getElementById(${JSON.stringify(id)})`;
    const layout = async label => {
      const m = await evaluate(`(()=>{const stage=document.getElementById("hub-stage").getBoundingClientRect(),bar=document.querySelector(".hub-bar").getBoundingClientRect();
        const active=[...document.querySelectorAll("#hub-stage>iframe:not([hidden]),#panel-results:not([hidden]),#warehouse-panel:not([hidden])")].map(e=>e.getBoundingClientRect());
        return {doc:document.documentElement.scrollWidth,vw:innerWidth,vh:innerHeight,body:document.body.scrollHeight,bar:bar.height,stage:{w:stage.width,h:stage.height,bottom:stage.bottom},
          active:active.map(r=>({w:r.width,h:r.height})),tabs:[...document.querySelectorAll("[role=tab]")].map(t=>{const r=t.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth+.5&&r.height>=36;})};})()`);
      assert.ok(m.doc <= m.vw && m.body <= m.vh + 1, label + ": the page itself never scrolls");
      assert.equal(m.active.length, 1, label + ": exactly one view is shown");
      assert.ok(Math.abs(m.active[0].w - m.vw) < 1 && Math.abs(m.active[0].h - m.stage.h) < 1 && Math.abs(m.stage.bottom - m.vh) < 1, label + ": the view fills the stage");
      assert.ok(m.stage.h >= (mobile ? 600 : 700), label + ": stage height " + m.stage.h);
      assert.deepEqual(m.tabs, [true, true, true], label + ": all three tabs are on screen");
      return m;
    };

    // 1. The cargo rover is the first page.
    await cdp("Page.navigate", {url: file});
    await wait(async () => (await hub())?.ready.warehouse, name + " warehouse opens by default");
    assert.deepEqual((await hub()).visible, ["warehouse"]);
    const landing = await evaluate(`({camera:document.querySelector("#warehouse-panel").dataset.camera,
      heading:document.querySelector(".wh-heading h1").textContent,mode:document.querySelector(".wh-heading .wh-eyebrow").textContent})`);
    assert.equal(landing.camera, "overview"); assert.equal(landing.heading, "QNX motion governor");
    assert.match(landing.mode, /RECORDED REPLAY.*QNX 8\.0\.0.*x86_64/);
    await evaluate(`document.fonts.load('600 32px "Barlow Condensed"').then(f=>f.length)`).then(n=>assert.equal(n,1));
    seen.layout_warehouse = await layout(name + " warehouse");
    seen.lift_desk = await checkLiftDesk({cdp,evaluate,wait,tap,top,shot,name,records:results.lift});
    await tap(top(".wh-floor"), "Open operations floor");
    await wait(() => evaluate('location.hash==="#cargo/floor-monitor" && document.querySelector(".floor-monitor").open'),name+" floor monitor route");
    await tap(top(".floor-monitor [data-close]"), "Return to warehouse");
    await wait(() => evaluate('location.hash==="#cargo/warehouse" && !document.querySelector(".floor-monitor").open'),name+" close floor monitor");
    const cassette = JSON.parse(await readFile("results/rack-cassette/receipt.json"));
    seen.rack_cassette = {run_id:cassette.run_id, sequence:cassette.command.sequence, images:{}};
    for (const key of ["overview", "overhead", "aisle", "detail"]) {
      await tap(top('#warehouse-panel button[data-camera="'+key+'"]'), "Warehouse " + key);
      await wait(() => evaluate(`document.querySelector(".wh-photo").complete && document.querySelector(".wh-photo").naturalWidth >= 1920 && document.querySelector("#warehouse-panel").dataset.camera === ${JSON.stringify(key)}`), name + " warehouse photo");
      const wh = results.warehouse.shots[key === "overhead" ? "overview" : key];
      assert.equal(await evaluate(`document.querySelector(".wh-studio").getAttribute("href")`),
        "Simulation-Library.html?view=inspection#robot_motion/" + wh.profile + "_adaptive");
      const shown = await evaluate(`document.querySelector(".wh-photo").currentSrc`);
      const rackView = key === "overview" ? "turn" : key === "overhead" ? "overview" : null;
      const source = rackView ? "results/rack-cassette/" + rackView + ".jpg" : "results/replay-cameras/industrial/" + key + ".jpg";
      const digest = sha(Buffer.from(shown.split(",")[1], "base64"));
      assert.equal(digest, sha(await readFile(source)), source);
      assert.equal(await evaluate(`document.querySelector(".wh-compare-trigger").hidden`), !rackView);
      if (rackView) {
        assert.equal(wh.run, cassette.run_id); assert.equal(wh.sequence, cassette.command.sequence);
        assert.equal(wh.source, cassette.command.source_seq); assert.equal(wh.time, cassette.time_sim_s);
        assert.equal(digest, cassette.shots.find(s=>s.key===rackView).sha256);
        seen.rack_cassette.images[rackView] = digest;
      }
      const inspector = await evaluate(`document.querySelector(".wh-side").textContent`);
      assert.ok(inspector.includes(wh.run) && inspector.includes(wh.reason), "Warehouse pose and authority");
      const speed = await evaluate(`[...document.querySelectorAll(".wh-decision strong")].map(e=>e.textContent)`);
      const folder = path.join("results/robot_motion", wh.profile + "_adaptive");
      const packets = gunzipSync(await readFile(path.join(folder, "packets.csv.gz"))).toString().split(/\r?\n/);
      const packet = (direction, kind, id) => packets.find(line => line.includes("," + direction + ",LW2 " + kind + " " + wh.run + " " + id + " ")).split(",")[2].split(" ");
      const command = packet("rx", "C", wh.sequence), observation = packet("tx", "S", +command[4]);
      const [head,...rows] = (await readFile(path.join(folder, "trace.csv"),"utf8")).trim().split(/\r?\n/).map(row=>row.split(","));
      const trace = rows.find(row => +row[head.indexOf("time_s")] === wh.time);
      assert.equal(+trace[head.indexOf("command_seq")], wh.sequence);
      const targetColumn = head.indexOf("target_mps"), measuredColumn = head.indexOf("speed_mps"), simColumn = head.indexOf("time_s");
      assert.equal(results.warehouse.speeds[wh.profile].length,rows.length);
      const speedSeries = results.warehouse.speeds[wh.profile].find(r=>r[0]===wh.time);
      assert.deepEqual(speedSeries,[simColumn,targetColumn,measuredColumn].map(i=>+trace[i]));
      assert.equal(await evaluate('document.querySelector(".wh-trend-chart").dataset.run'),wh.run);
      assert.deepEqual(speed, [+observation[16], +command[8], +trace[head.indexOf("speed_mps")]].map(n=>n.toFixed(3)));
      const field = label => evaluate(`[...document.querySelectorAll(".wh-data dt")].find(e=>e.textContent===${JSON.stringify(label)}).nextElementSibling.textContent`);
      assert.equal(await field("Requested curvature"), (+observation[20]).toFixed(3)+" m⁻¹");
      assert.equal(await field("Applied curvature"), (+command[11]).toFixed(3)+" m⁻¹");
      await evaluate(`(document.querySelector(".wh-side").scrollTop = 0, document.getElementById("warehouse-panel").scrollTop = 0, true)`);
      await shot(name + "-warehouse-" + (key === "overview" ? "turn" : key === "overhead" ? "overview" : key));
      if (rackView) {
        await tap(top(".wh-technical summary"), "Command and payload details");
        await tap(top(".wh-compare-trigger"), "Compare the recorded and revised rack");
        await wait(() => evaluate(`document.querySelector(".wh-compare").open && [...document.querySelectorAll(".wh-compare-board img")].every(img=>img.complete && img.naturalWidth===1920)`), name + " rack comparison");
        const pictures = await evaluate(`[...document.querySelectorAll(".wh-compare-board img")].map(i=>i.currentSrc)`);
        const prior = rackView === "turn" ? "results/editorial-cameras/turn.jpg" : "results/replay-cameras/industrial/overview.jpg";
        assert.deepEqual(pictures.map(uri=>sha(Buffer.from(uri.split(",")[1],"base64"))), [digest,sha(await readFile(prior))]);
        await cdp("Input.dispatchKeyEvent", {type:"rawKeyDown",key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
        await cdp("Input.dispatchKeyEvent", {type:"keyUp",key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
        assert.equal(await evaluate(`document.querySelector(".wh-compare-board").style.getPropertyValue("--wh-split")`),
          rackView === "turn" ? "46%" : "51%");
        if (rackView === "turn") await shot(name + "-warehouse-rack");
        await tap(top(".wh-compare button"), "Close rack comparison");
        assert.equal(await evaluate(`document.querySelector(".wh-compare").open`), false);
        await tap(top(".wh-technical summary"), "Collapse command details");
      }
    }
    await evaluate(`([...document.querySelectorAll(".wh-tools button")].find(b=>b.textContent==="View at 100%").click(),true)`);
    await wait(() => evaluate(`document.querySelector(".wh-zoom").open && document.querySelector(".wh-scroll img").clientWidth===1920`), name + " original pixels");
    await evaluate(`(document.querySelector(".wh-zoom button").click(),true)`);
    // The low-rack aisle run plays from its evidence folder: the decoded file must be the recorded movie.
    await tap(top(".wh-play"), "Play low-rack run");
    await wait(() => evaluate(`(()=>{const v=document.querySelector(".wh-movie");return !v.hidden && v.readyState>=2 && v.videoWidth===1920;})()`), name + " aisle movie decoded");
    const aisleSource = fileURLToPath(await evaluate(`document.querySelector(".wh-movie").currentSrc`));
    assert.equal(path.resolve(aisleSource), path.resolve("results/replay-cameras/industrial/Aisle-Run.mp4"));
    assert.equal(sha(await readFile(aisleSource)), JSON.parse(await readFile("results/replay-cameras/industrial/gallery.json")).movie.sha256);
    seen.linked_films = {aisle: path.relative(process.cwd(), aisleSource).replaceAll("\\", "/")};
    await evaluate(`(document.querySelector(".wh-movie").pause(),true)`);
    await tap(top(".wh-play"), "Return to camera");
    await wait(() => evaluate(`document.querySelector(".wh-movie").hidden && !document.querySelector(".wh-photo").hidden`), name + " camera after the aisle movie");
    await tap(top('#hub-modes-cargo [data-view="drive"]'), "Manual drive");
    await wait(async () => (await hub())?.ready.drive, name + " drive ready");
    let state = await hub();
    assert.deepEqual([state.view, state.vehicle, state.route, state.visible], ["drive", "cargo", "cargo/drive", ["drive"]]);
    assert.deepEqual(state.ready, {warehouse: true, drive: true, rack: false, replay: false, scoutqnx: false, scout: false, results: false});
    assert.deepEqual(await evaluate(`[...document.querySelectorAll("[role=tab]")].map(t=>[t.id,t.getAttribute("aria-selected")])`),
      [["tab-cargo", "true"], ["tab-scout", "false"], ["tab-results", "false"]]);
    assert.match(await evaluate(`document.getElementById("tab-cargo").textContent`), /4-wheel Cargo Rover/);
    assert.match(await evaluate(`document.getElementById("tab-scout").textContent`), /2-wheel Scout/);
    assert.deepEqual(await evaluate(`[document.getElementById("hub-modes-scout").hidden,...[...document.querySelectorAll("#hub-modes-cargo button")].map(b=>[b.querySelector("b").textContent,b.getAttribute("aria-pressed")])]`),
      [true, ["Warehouse", "false"], ["Drive", "true"], ["Compare loads", "false"], ["QNX replay", "false"]]);
    assert.match(await evaluate(`document.getElementById("hub-note").textContent`), /not a Gazebo or QNX measurement/);
    await wait(() => inside("drive", "w.drive3d.state().yardTriangles>1000&&w.drive3d.state().renderedFrames>3"), name + " yard rendered");
    seen.layout_drive = await layout(name + " drive");
    await tap(framed("drive", "start"), "Start delivery");
    const driving = await wait(async () => { const s = await inside("drive", "w.drive3d.state()"); return s.running && s.x > .2 ? s : null; }, name + " autonomous delivery moving");
    await shot(name + "-drive");

    await tap(top('#hub-modes-cargo [data-view="rack"]'), "Compare loads");
    await wait(async () => (await hub()).ready.rack && await inside("rack", "w.rackReplay?.state().ready"), name + " measured trials");
    assert.equal((await hub()).route, "cargo/loads");
    seen.layout_rack = await layout(name + " rack comparison");
    await inside("rack", `d.querySelector('[data-profile="raised_offset"]').click()`);
    const decision = await inside("rack", "w.rackReplay.evidence()");
    assert.equal(decision.profile, "raised_offset");
    assert.equal(decision.direction, "mixed");
    const archive = JSON.parse(await readFile("results/qnx_curved_replicates/comparison.json"));
    for (const policy of ["adaptive", "conservative"]) {
      const selected = decision.selection[policy];
      assert.ok(archive.outcomes.some(run => run.run_id === selected.run_id && run.policy === policy));
    }
    await inside("rack", 'd.getElementById("rack-turn").click()');
    assert.ok(await inside("rack", "w.rackReplay.state().time_s > 0"));
    await shot(name + "-rack");
    await inside("rack", 'd.getElementById("rack-play").click()');
    // Leaving either cargo view pauses its playback.
    await tap(top('#hub-modes-cargo [data-view="replay"]'), "QNX replay");
    await wait(async () => (await hub()).ready.replay && await inside("replay", "Boolean(w.simDesk&&w.simDeskSide&&w.simDeskSide.state())"), name + " replay ready");
    state = await hub();
    assert.deepEqual([state.view, state.vehicle, state.route, state.visible], ["replay", "cargo", "cargo/qnx", ["replay"]]);
    const parked = await inside("drive", "w.drive3d.state()");
    assert.equal(await inside("rack", "w.rackReplay.state().playing"), false, "hidden comparison pauses");
    assert.equal(parked.running, false, "drive pauses when hidden");
    assert.ok(parked.x >= driving.x);
    assert.match(await evaluate(`document.getElementById("hub-note").textContent`), new RegExp("QNX 8\\.0\\.0 x86_64.*1,760"));
    assert.equal(await inside("replay", "w.simDesk.state().t"), runs.early.mission.events.release_s);
    assert.equal(await inside("replay", `d.getElementById("sourceLabel").textContent`), "QNX OS 8.0");
    assert.equal(await inside("replay", `getComputedStyle(d.querySelector("body>header")).display`), "none");
    const windows = await inside("replay", "w.simDeskSide.windows()");
    const contact = runs.late.mission.events.contact_s;
    assert.ok(windows.strike[0] < contact && contact < windows.strike[1]);
    // The two watch controls replay a measured interval slowly and hand the transport back.
    await tap(framed("replay", "watchStrike"), "Watch tire strike");
    const slow = await wait(async () => { const s = await inside("replay", `({side:w.simDeskSide.state(),desk:w.simDesk.state(),rate:d.getElementById("rate").value})`);
      return s.side.watching && s.desk.playing ? s : null; }, name + " strike replay running");
    assert.deepEqual([slow.rate, slow.side.run, slow.side.auto, slow.side.watching.until], [".25", "late", false, windows.strike[1]]);
    await wait(async () => { const s = await inside("replay", `({side:w.simDeskSide.state(),desk:w.simDesk.state(),rate:d.getElementById("rate").value})`);
      return !s.side.watching && !s.desk.playing && Math.abs(s.desk.t - windows.strike[1]) < 1e-9 && s.rate === "1" ? s : null; }, name + " strike replay finished", 40000);
    // At the peak, the drawing must equal the archived Gazebo poses.
    const lifted = [];
    for (const t of [contact - .044, 3.16, 3.6]) {
      await inside("replay", `(w.simDesk.seek(${t}),true)`);
      const side = await wait(async () => { const s = await inside("replay", "w.simDeskSide.state()"); return Math.abs(s.t - t) < 1e-9 && s.run === "late" ? s : null; }, name + " side view at " + t);
      const frame = runs.late.poses[Math.min(runs.late.poses.length - 1, Math.floor((t + 1e-9) / .02) - 1)];
      const [, , z, qx, qy, qz, qw] = frame.poses[0];
      assert.equal(side.sample_s, frame.time_s); assert.equal(side.run_id, runs.late.mission.run_id);
      assert.ok(Math.abs(side.pitch_deg - Math.asin(2 * (qw * qy - qz * qx)) * 180 / Math.PI) < 1e-9, "measured pitch");
      const rear = ((frame.poses[3][2] + frame.poses[4][2]) / 2 - .08) * 1000, front = ((frame.poses[1][2] + frame.poses[2][2]) / 2 - .08) * 1000;
      assert.ok(Math.abs(side.rear_lift_mm - rear) < 1e-9 && Math.abs(side.front_lift_mm - front) < 1e-9, "measured wheel heights");
      frame.poses.slice(1).forEach((pose, i) => {
        assert.ok(Math.abs(side.wheels[i].x_m - pose[0]) < 1e-12 && Math.abs(side.wheels[i].z_m - pose[2]) < 1e-12, "wheel centre " + i);
        assert.ok(Math.abs(side.wheels[i].px[1] - (side.ground_px - pose[2] * side.px_per_m)) < 1e-6, "ruler projection " + i);
      });
      assert.ok(Math.abs(side.base_px[1] - (side.ground_px - z * side.px_per_m)) < 1e-6);
      lifted.push({t: frame.time_s, pitch_deg: side.pitch_deg, rear_lift_mm: side.rear_lift_mm, front_lift_mm: side.front_lift_mm});
      if (t === 3.16) {
        assert.ok(side.rear_lift_mm > 60 && Math.abs(side.front_lift_mm) < 1 && side.pitch_deg > 5, "rear wheels are off the floor after the strike");
        assert.deepEqual(side.barriers.map(b => [b.name, b.in_path]), [["Barrier A", true], ["Barrier B", true]]);
        assert.match(await inside("replay", `d.getElementById("sideLift").textContent`), /^0 \/ 66 mm$/);
        const strip = await inside("replay", `(()=>{const s=d.getElementById("sideStrip").getBoundingClientRect(),c=d.getElementById("sideCanvas").getBoundingClientRect();return {w:s.width,cw:c.width,ch:c.height,vw:w.innerWidth,over:d.documentElement.scrollWidth<=w.innerWidth};})()`);
        assert.ok(strip.cw > 200 && strip.ch > 100 && strip.w <= strip.vw && strip.over, "side view fits the page");
        await inside("replay", `(d.getElementById("sideStrip").scrollIntoView({block:"center"}),true)`);
        await sleep(250);
        await shot(name + "-replay");
      }
    }
    assert.ok(Math.abs(lifted[0].rear_lift_mm) < .01 && Math.abs(lifted[0].pitch_deg) < .001, "flat before contact");
    await tap(framed("replay", "watchPass"), "Watch clean pass");
    const pass = await wait(async () => { const s = await inside("replay", `({side:w.simDeskSide.state(),desk:w.simDesk.state(),rate:d.getElementById("rate").value})`);
      return !s.side.watching && !s.desk.playing && Math.abs(s.desk.t - windows.pass[1]) < 1e-9 ? s : null; }, name + " clean pass finished", 40000);
    assert.deepEqual([pass.side.run, pass.rate], ["early", "1"]);
    assert.ok(Math.abs(pass.side.pitch_deg) < .001 && Math.abs(pass.side.rear_lift_mm) < .01 && Math.abs(pass.side.front_lift_mm) < .01, "early rover stays flat");
    assert.equal(pass.side.barriers[0].in_path, false, "the early rover passes beside barrier A");
    seen.layout_replay = await layout(name + " replay");
    seen.side_view = lifted;

    // 3. The scout is the other tab. It opens on the runs that QNX commanded, with the watch controls and 2D inset.
    const scoutState = view => () => inside(view, "w.scoutFloor.state()");
    const inset = view => inside(view, `(()=>{const i=d.getElementById("balanceInset").getBoundingClientRect(),v=d.getElementById("floorView").getBoundingClientRect(),a=d.getElementById("watchActions");
      return {shown:getComputedStyle(d.getElementById("balanceInset")).display!=="none"&&getComputedStyle(a).display!=="none",w:i.width,h:i.height,
        inside:i.left>=v.left-1&&i.right<=v.right+1&&i.top>=v.top-1&&i.bottom<=v.bottom+1,vw:w.innerWidth,right:i.right,
        buttons:[...a.querySelectorAll("button")].map(b=>b.textContent.replace(/^\\W+/,"")),
        course:getComputedStyle(d.getElementById("floorCourse").closest("label")).display};})()`);
    const watched = async (view, label) => {
      const read = scoutState(view);
      const corner = await inset(view);
      assert.ok(corner.shown && corner.inside && corner.w > 70 && corner.h > 30 && corner.right <= corner.vw + 1, label + ": 2D side view sits inside the 3D view");
      assert.deepEqual(corner.buttons, ["Watch balance", "Watch fall"]);
      await tap(framed(view, "watchFall"), label + " Watch fall");
      const fall = await wait(async () => { const s = await read(); return s.status === "running" && s.time_s >= 16.4 && s.time_s < 17.3 ? s : null; }, name + " " + label + " fall replay");
      assert.ok(fall.balance_inset.px_per_m > 0 && Math.abs(fall.balance_inset.time_s - fall.time_s) < 1e-9, label + ": inset shares the 3D clock");
      await wait(async () => { const s = await read(); return Math.abs(s.balance_inset?.body_pitch_deg) > 60 ? s : null; }, name + " " + label + " scout on the floor", 40000);
      await inside(view, `(d.getElementById("stage").scrollIntoView({block:"start"}),true)`);
      await shot(name + "-" + view);
      await tap(framed(view, "watchBalance"), label + " Watch balance");
      const balance = await wait(async () => { const s = await read(); return s.status === "running" && s.time_s < .8 ? s : null; }, name + " " + label + " balance replay");
      assert.equal(balance.playback_rate, .5);
      return corner;
    };
    await tap(top("#tab-scout"), "2-wheel Scout");
    const qnxScout = scoutState("scoutqnx");
    await wait(async () => (await hub()).ready.scoutqnx && (await qnxScout())?.poses, name + " scout QNX replay ready", 60000);
    state = await hub();
    assert.deepEqual([state.view, state.vehicle, state.route, state.visible], ["scoutqnx", "scout", "scout/qnx", ["scoutqnx"]]);
    assert.deepEqual(await evaluate(`[document.getElementById("hub-modes-cargo").hidden,...[...document.querySelectorAll("#hub-modes-scout button")].map(b=>[b.querySelector("b").textContent,b.getAttribute("aria-pressed")])]`),
      [true, ["QNX replay", "true"], ["Floor courses", "false"]]);
    assert.match(await evaluate(`document.getElementById("hub-note").textContent`),
      /falls both ways and whole transfers, under Course\. A native QNX 8\.0\.0 x86_64 process issued every wheel torque and lever reference: 2,900 replies in a fall, 3,850 in a transfer, each equal to the host law.*Watch balance.*Watch fall/);
    assert.equal(await inside("replay", "w.simDesk.state().playing"), false);
    assert.match(await inside("scoutqnx", `d.getElementById("qnxNote").textContent`), /^QNX 8\.0\.0 issued every wheel torque and lever reference in this recording · 2,900 or 3,850 replies, each equal to the host law$/);
    // The recording on screen is the native trial itself: its session and its link poses.
    const seekTo = async (view, row, key) => {
      await inside(view, `(()=>{const e=d.getElementById("recordSeek");e.value=${JSON.stringify(String(row.time_s + .01))};e.dispatchEvent(new Event("change",{bubbles:true}));return true;})()`);
      const shown = await wait(async () => { const s = await scoutState(view)(); return s.record_key === key && s.time_s === row.time_s ? s : null; }, name + " " + view + " seek to " + row.time_s);
      assert.equal(shown.run_id, row.session_id);
      assert.deepEqual(shown.poses, Object.fromEntries(row.links.map((id, i) => [id, row.poses[i]])));
      return shown;
    };
    const nativeLever = nativeFrames["back-lever-1ms"], near = (rows, t) => rows.reduce((a, b) => Math.abs(a.time_s - t) <= Math.abs(b.time_s - t) ? a : b);
    assert.equal((await qnxScout()).run_id, nativeReceipts["back-lever-1ms"].session_id);
    for (const t of [.01, 16.96, 17.48, 18.82, 20.92, 29]) await seekTo("scoutqnx", near(nativeLever, t), "recovery-back-lever-1ms");
    // The guides are drawn from the recorded world: the lift column on the right mount, a guide on every hand link and the two balance weights.
    const drawn = `w.scoutFloorRecording.request("scene","GET").then(scene=>Object.fromEntries(scene.links.map(l=>[l.name,l.visuals.map(v=>v.name)])))`;
    const guides = (links, label) => assert.ok(links.right_mount.includes("column") && links.carriage_l.includes("arm") && links.carriage_r.includes("arm")
      && links.forearm_l.includes("tail") && links.pad_r.includes("cross") && links.balance_high.includes("weight") && links.balance_low.includes("weight"), label);
    guides(await inside("scoutqnx", drawn), "the fall replay draws the guide members and the balance weights");
    assert.deepEqual(await inside("scoutqnx", `[...d.getElementById("recoveryPolicy").options].map(o=>o.value)`), ["back-lever", "front-lever", "back-wheels", "front-wheels"]);
    const qnxCorner = await watched("scoutqnx", "QNX replay");
    assert.notEqual(qnxCorner.course, "none");
    assert.deepEqual(await inside("scoutqnx", `[...d.getElementById("floorCourse").options].filter(o=>!o.disabled).map(o=>o.value)`), ["recovery", "handling"],
      "the QNX replay offers the fall and the transfer");
    // Every native recording is selectable, and each is the trial its receipt names.
    for (const [policy, step] of [["front-lever", "1"], ["front-wheels", "2"], ["back-wheels", "1"], ["front-lever", "2"], ["back-lever", "2"], ["front-wheels", "1"], ["back-wheels", "2"]]) {
      await inside("scoutqnx", `(()=>{for(const [id,v] of [["recoveryPolicy",${JSON.stringify(policy)}],["recoveryStep",${JSON.stringify(step)}]]){const e=d.getElementById(id);e.value=v;e.dispatchEvent(new Event("change",{bubbles:true}));}d.getElementById("again").click();return true;})()`);
      const key = "recovery-" + policy + "-" + step + "ms", run = policy + "-" + step + "ms";
      const playing = await wait(async () => { const s = await qnxScout(); return s.record_key === key && s.status === "running" ? s : null; }, name + " native " + key);
      assert.equal(playing.run_id, nativeReceipts[run].session_id);
      await seekTo("scoutqnx", nativeFrames[run].at(-1), key);
    }
    // The whole transfer is this page's other course: three native trials with the same vehicle, each the one its receipt names.
    for (const mass of [4, 8, 2]) {
      const key = "handling-" + mass + "g";
      await inside("scoutqnx", `(()=>{for(const [id,v] of [["floorCourse","handling"],["sampleMass",${JSON.stringify(String(mass))}]]){const e=d.getElementById(id);e.value=v;e.dispatchEvent(new Event("change",{bubbles:true}));}d.getElementById("again").click();return true;})()`);
      const playing = await wait(async () => { const s = await qnxScout(); return s.record_key === key && s.status === "running" ? s : null; }, name + " native " + key);
      assert.deepEqual([playing.run_id, playing.payload_g], [nativeReceipts[key].session_id, mass]);
      guides(await inside("scoutqnx", drawn), key + " draws the guide members and the balance weights");
      const marks = await inside("scoutqnx", `w.scoutFloorRecording.request("scene","GET").then(scene=>scene.phase_markers)`);
      const audited = transferAudit["place-" + mass + "g-1ms"].qnx;
      assert.deepEqual(marks.filter(mark => mark.event_s !== undefined).map(mark => [mark.label, mark.event_s]),
        [["On the receiver", audited.first_receiver_contact_s], ["Specimen hits floor", audited.first_specimen_floor_contact_s]].filter(([, t]) => t !== null).sort((a, b) => a[1] - b[1]));
      const carry = marks.find(mark => mark.label === "Carry").time_s, lower = marks.find(mark => mark.label === "Lower").time_s;
      // With the hands at a fixture the camera must stay outside the scout: at the grasp and while the hands withdraw.
      for (const t of [3.4, 33.88, 34.88]) {
        const close = await seekTo("scoutqnx", near(nativeFrames[key], t), key);
        assert.ok(close.camera.mode === "hands" && Math.hypot(...close.camera.eye.map((v, i) => v - close.camera.guard.pivot[i])) > .2, key + ": camera boom at " + t + " s");
      }
      for (const t of [(carry + lower) / 2, 38.5, lower]) await seekTo("scoutqnx", near(nativeFrames[key], t), key);
      assert.match(await inside("scoutqnx", `d.getElementById("handlingOutcome").textContent`), audited.deposited
        ? /^End result · The specimen rests on the receiving support, [0-9.]+ mm past its centre\. QNX issued all 3,850 wheel and lever commands of this run\.$/
        : /^End result · The specimen was released [0-9.]+ mm past the centre of the receiving support and rests on the floor\. QNX issued all 3,850 wheel and lever commands of this run\.$/);
    }
    // In a transfer the fall controls and the 2D side view give way to the hand readings.
    const carrying = await inset("scoutqnx");
    assert.ok(!carrying.shown && await inside("scoutqnx", `!d.getElementById("handlingReadings").hidden&&d.getElementById("sceneTitle").textContent==="Pick, carry & place"`));
    await inside("scoutqnx", `(d.getElementById("stage").scrollIntoView({block:"start"}),true)`);
    await sleep(300);
    await shot(name + "-scoutqnx-transfer");
    seen.layout_scoutqnx = await layout(name + " scout QNX replay");
    seen.scout_studio = await checkScoutStudio({name, inside, tap, wait, shot, cards:results.scout_studio, nativeFrames});

    // 3b. The second scout view replays the four floor drives of the scout without its hands, under host control.
    await tap(top('#hub-modes-scout [data-view="scout"]'), "Floor courses");
    const scout = scoutState("scout");
    await wait(async () => (await hub()).ready.scout && (await scout())?.poses, name + " scout floor courses ready", 60000);
    state = await hub();
    assert.deepEqual([state.view, state.vehicle, state.route, state.visible], ["scout", "scout", "scout/floor", ["scout"]]);
    assert.match(await evaluate(`document.getElementById("hub-note").textContent`), /drives of the scout without its hands, under host control.*QNX replay shows the scout with its hands, with QNX issuing the commands/);
    const archived = await scout();
    assert.deepEqual([archived.record_key, archived.run_id], ["dispatch", floorIndex.dispatch.run_id]);
    const floorCorner = await inset("scout");
    assert.ok(!floorCorner.shown && floorCorner.course !== "none", "the floor courses have a course selector and no fall controls");
    assert.deepEqual(await inside("scout", `[...d.getElementById("floorCourse").options].filter(o=>!o.disabled).map(o=>o.value)`), ["dispatch", "terrain", "crossing", "straight"]);
    assert.equal(await inside("scout", `getComputedStyle(d.getElementById("handlingShortcut")).display`), "none");
    for (const course of ["crossing", "straight", "terrain", "dispatch"]) {
      await inside("scout", `(()=>{const e=d.getElementById("floorCourse");e.value=${JSON.stringify(course)};e.dispatchEvent(new Event("change",{bubbles:true}));d.getElementById("again").click();return true;})()`);
      const playing = await wait(async () => { const s = await scout(); return s.record_key === course && s.status === "running" ? s : null; }, name + " floor course " + course);
      assert.equal(playing.run_id, floorIndex[course].run_id);
      assert.ok(!Object.keys(playing.poses).some(link => /^(pad|forearm|carriage)_/.test(link)), course + " shows the scout without hands");
    }
    await inside("scout", `w.scoutFloorRecording.request("seek","POST",{time_s:10}).then(()=>true)`);
    await wait(async () => { const s = await scout(); return s.record_key === "dispatch" && s.status === "paused" && Math.abs(s.time_s - 10) < .05 ? s : null; }, name + " factory survey at 10 s");
    await inside("scout", `(d.getElementById("stage").scrollIntoView({block:"start"}),true)`);
    await sleep(300);
    await shot(name + "-scout");
    seen.layout_scout = await layout(name + " scout");

    // 4. Back to the cargo rover: it returns to the view that was open, in the state it was left.
    await tap(top("#tab-cargo"), "4-wheel Cargo Rover");
    state = await hub();
    assert.deepEqual([state.view, state.vehicle, state.visible], ["replay", "cargo", ["replay"]]);
    // A hidden frame is not painted, so read the recording itself rather than its last drawn frame.
    const heldIn = view => inside(view, `w.scoutFloorRecording.request("state","GET").then(s=>({status:s.status,time_s:s.time_s,label:d.body.dataset.status}))`);
    const held = async () => ({factory: await heldIn("scout"), qnx: await heldIn("scoutqnx")});
    const stopped = await wait(async () => { const s = await held(); return Object.values(s).every(v => v.status === "paused" && v.label === "paused") ? s : null; }, name + " both scout views pause when hidden");
    const kept = await inside("replay", `({t:w.simDesk.state().t,run:w.simDeskSide.state().run})`);
    assert.deepEqual([Math.abs(kept.t - windows.pass[1]) < 1e-9, kept.run], [true, "early"]);
    await tap(top('#hub-modes-cargo [data-view="drive"]'), "Drive");
    state = await hub();
    assert.deepEqual([state.view, state.route, state.visible], ["drive", "cargo/drive", ["drive"]]);
    const resumed = await inside("drive", "w.drive3d.state()");
    assert.ok(resumed.running === false && Math.abs(resumed.x - parked.x) < 1e-9 && resumed.elapsed === parked.elapsed, "drive kept its paused state");
    await wait(async () => (await inside("drive", "w.drive3d.state().renderedFrames")) > resumed.renderedFrames + 2, name + " yard renders again");
    await tap(framed("drive", "start"), "Resume");
    await wait(async () => { const s = await inside("drive", "w.drive3d.state()"); return s.running && s.x > resumed.x + .05; }, name + " delivery resumes");
    assert.deepEqual(await held(), stopped, "the hidden scout recording stays where it was paused");

    // 5. QNX results: every figure on the page comes from a receipt.
    await tap(top("#tab-results"), "QNX results");
    state = await hub();
    assert.deepEqual([state.view, state.vehicle, state.route, state.visible], ["results", "results", "qnx-results", []]);
    assert.equal(await inside("drive", "w.drive3d.state().running"), false);
    const text = await evaluate(`document.getElementById("panel-results").innerText`);
    const expected = ["What ran on QNX", "QNX 8.0.0", "x86_64", "195", "18 / 18", "1,760", "101 ms", "77.2 ms", "1.203 s", "7 of 7", "4 of 4", "15 of 15",
      proof.run_id, "GCC " + results.platform.compiler_version, "VirtualBox " + results.platform.virtualbox_version, "MsgSend", "TimerTimeout", "SIGEV_PULSE_INIT",
      "ETIMEDOUT", "Where to verify it", "runtime/governord.cpp:" + 147,
      results.build.image_command, results.build.compile_command, ...results.build.invocations,
      "Two-wheel scout with QNX in the loop", (results.scout.total_replies + results.arm.total_replies + results.balanced.total_replies).toLocaleString("en-US"), "runtime/scout_balance.cpp",
      "The scout tab opens on recordings of the balanced scout with guided hands on QNX commands: eight falls and three transfers",
      "Scout with guided hands, pushed over backward and forward", "What was expected before the runs",
      "The whole transfer on QNX commands, with a balanced scout", "The falls again, on the balanced scout", "gazebo_bridge/scout_balanced_model.py",
      "Two steel bars of", "never leaves its handling phase", "3,850 of 3,850", "These runs came before the balance weights",
      "Forward, levers", "Backward, wheels only", "Not run on QNX at this step", "registered before the first of them", "gazebo_bridge/scout_arm_model.py",
      "Identical to the same-session host repeat on all 2,900 control ticks", "Identical to the archived host run on all 2,900 control ticks",
      "Identical to the archived host run for 356 ticks", "upright 20.91 s", "upright 20.87 s", "Floor contact at 17.716 s", "Floor contact at 18.248 s"];
    // The scout table is the audit of the four native trials, row for row.
    const nativeAudit = JSON.parse(await readFile("results/scout-native/audit.json", "utf8"));
    assert.deepEqual(results.scout.rows.map(row => [row.name, row.replies, row.settled_s, row.wheel_catch_s, row.upright_hold_s, row.specimen_first_floor_contact_s]),
      Object.entries(nativeAudit.runs).map(([key, run]) => [key, run.native_replies, run.events.settled_s, run.events.wheel_catch_s, run.events.recovered_s,
        run.comparison.outcomes.qnx.specimen_first_floor_contact_s]));
    assert.ok(Object.values(nativeAudit.runs).every(run => run.native_replies === 2900 && run.replies_equal_to_host_law === 2900 && run.host_replay_replies === 2900));
    // The arm table is the audit of the registered arm study, cell for cell, and its expectations are those of the plan.
    const armAudit = JSON.parse(await readFile("results/scout-arm/audit.json", "utf8")), armPlan = JSON.parse(await readFile("results/scout-arm/plan.json", "utf8"));
    assert.deepEqual(results.arm.rows.map(row => [row.name, row.host_righted, row.host_held, row.qnx?.native_replies ?? null, row.qnx?.upright_hold_s ?? null, row.qnx?.held_at_end ?? null]),
      Object.entries(armAudit.cells).map(([key, cell]) => [key, cell.host.filter(run => run.recovered).length, cell.host.filter(run => run.held_at_end).length,
        cell.qnx?.native_replies ?? null, cell.qnx?.upright_hold_s ?? null, cell.qnx?.held_at_end ?? null]));
    assert.deepEqual(results.arm.expectations.map(item => [item.id, item.statement, item.met]),
      Object.entries(armPlan.expectations).map(([key, statement]) => [key, statement, armAudit.expectations[key].met]));
    assert.ok(Object.values(armAudit.cells).filter(cell => cell.qnx).every(cell => cell.qnx.native_replies === 2900 && cell.qnx.replies_equal_to_host_law === 2900 && cell.qnx.host_replay_replies === 2900));
    assert.ok(results.arm.registered_utc === armPlan.registered_utc && armReceipts.length === 8
      && armReceipts.every(receipt => receipt.started_utc.slice(0, 19) > armPlan.registered_utc.slice(0, 19)), "every native arm trial started after the registration");
    assert.deepEqual(await evaluate(`[...document.querySelectorAll("#scout-arm table")].map(t=>t.querySelectorAll("tbody tr").length)`), [12, Object.keys(armPlan.expectations).length]);
    // The balanced-scout tables are the audit of that registered study, cell for cell, with the expectations of its plan.
    const bal = results.balanced, opt = (run, key) => run?.[key] ?? null;
    assert.deepEqual(bal.transfers.map(row => [row.name, row.host_runs, row.host_through_door, row.host_deposited, opt(row.qnx, "native_replies"), opt(row.qnx, "deposited"),
        opt(row.qnx, "specimen_rests_on"), opt(row.qnx, "specimen_past_receiver_centre_m")]),
      Object.entries(balancedAudit.place).map(([key, cell]) => [key, cell.host.length, cell.host.filter(run => run.through_door_while_holding).length,
        cell.host.filter(run => run.deposited).length, opt(cell.qnx, "native_replies"), opt(cell.qnx, "deposited"), opt(cell.qnx, "specimen_rests_on"),
        opt(cell.qnx, "specimen_past_receiver_centre_m")]));
    assert.deepEqual(bal.falls.map(row => [row.name, row.host_runs, row.host_righted, row.host_held, opt(row.qnx, "native_replies"), opt(row.qnx, "upright_hold_s"), opt(row.qnx, "held_at_end")]),
      Object.entries(balancedAudit.fall).map(([key, cell]) => [key, cell.host.length, cell.host.filter(run => run.recovered).length, cell.host.filter(run => run.held_at_end).length,
        opt(cell.qnx, "native_replies"), opt(cell.qnx, "upright_hold_s"), opt(cell.qnx, "held_at_end")]));
    assert.deepEqual(bal.expectations.map(item => [item.id, item.statement, item.met]),
      Object.entries(balancedPlan.expectations).map(([key, statement]) => [key, statement, balancedAudit.expectations[key].met]));
    for (const [cells, ticks] of [[balancedAudit.place, 3850], [balancedAudit.fall, 2900]])
      assert.ok(Object.values(cells).filter(cell => cell.qnx).every(cell => cell.qnx.native_replies === ticks && cell.qnx.replies_equal_to_host_law === ticks && cell.qnx.host_replay_replies === ticks));
    assert.equal(bal.total_replies, 6 * 3850 + 8 * 2900);
    const everyTransfer = Object.values(balancedAudit.place).flatMap(cell => [...cell.host, ...(cell.qnx ? [cell.qnx] : [])]), met = key => everyTransfer.filter(run => run[key]).length;
    assert.deepEqual(bal.predicates, {runs: everyTransfer.length, lift: met("lifted_as_registered"), passage: met("through_door_while_holding"), deposit: met("deposited"),
      rest: met("hands_withdrawn_and_at_rest"), all_four: met("fully_qualified")});
    assert.ok(text.includes("Of " + everyTransfer.length + " transfers, ") && text.includes(met("fully_qualified") ? " all four at once." : "None meets all four at once."));
    assert.ok(bal.registered_utc === balancedPlan.registered_utc && Object.values(nativeReceipts).every(receipt => receipt.started_utc.slice(0, 19) > balancedPlan.registered_utc.slice(0, 19)),
      "every native trial of the balanced scout started after the registration");
    assert.deepEqual(await evaluate(`[...document.querySelectorAll("#scout-balanced table")].map(t=>t.querySelectorAll("tbody tr").length)`),
      [9, 12, Object.keys(balancedPlan.expectations).length]);
    const scoutSource = (await readFile(results.scout.source, "utf8")).split(/\r?\n/);
    for (const [call, sites] of Object.entries(results.scout.call_sites))
      for (const line of sites) assert.ok(scoutSource[line - 1].split("//")[0].includes(call + "("), call + " at line " + line);
    // The service card is the audit of the registered interference series, row for row, and quotes the raw guest record.
    const serviceAudit = JSON.parse(await readFile("results/scout-interference/audit.json", "utf8"));
    const servicePlan = JSON.parse(await readFile("results/scout-interference/plan.json", "utf8"));
    const service = results.service;
    assert.deepEqual(service.rows.map(row => [row.name, row.replies, row.ready_p50_ns, row.ready_p99_ns, row.ready_max_ns, row.overruns]),
      Object.entries(serviceAudit.conditions).map(([key, row]) => [key, row.replies, row.command_ready_ns.median_of_p50, row.command_ready_ns.median_of_p99,
        row.command_ready_ns.largest, row.commands_after_next_release]));
    assert.ok(Object.values(serviceAudit.conditions).every(row => row.every_reply_equal_to_recorded) && serviceAudit.runs === 21);
    assert.ok(servicePlan.registered_utc < serviceAudit.first_run_utc && service.registered_utc === servicePlan.registered_utc);
    const reads = Object.values(serviceAudit.conditions).filter(row => row.status_reads).map(row => row.status_reads);
    assert.deepEqual([service.status_reads.total, service.status_reads.torn], [reads.reduce((sum, item) => sum + item.total, 0), 0]);
    const sampleRecord = gunzipSync(await readFile("results/scout-interference/runs/block1-clients-below/guest.txt.gz")).toString();
    for (const item of service.terminal.slice(0, 5)) for (const line of item.output.split("\n"))
      assert.ok(sampleRecord.replace(/[ \t]{2,}/g, "  ").includes(line.replace(/[ \t]{2,}/g, "  ").trim()), "quoted guest line " + line);
    for (const [name, site] of Object.entries(service.sites))
      assert.ok((await readFile(site.file, "utf8")).split(/\r?\n/)[site.line - 1].split("//")[0].includes(name + "("), name + " at " + site.file + ":" + site.line);
    // The boot facts come from the audit of the second guest image.
    const bootAudit = JSON.parse(await readFile("results/scout-boot/audit.json", "utf8"));
    assert.deepEqual([service.boot.hostname, service.boot.launch_line, service.boot.started_after_boot_s, service.boot.first_session_after_boot_s, service.boot.replies],
      [bootAudit.image.hostname, bootAudit.image.launch_line, bootAudit.image.status_server_started_after_boot_s, bootAudit.image.first_session_after_boot_s, 2900]);
    assert.ok(bootAudit.image.replies_equal_to_recorded && bootAudit.image.security_policy === "no" && /did not finish booting/.test(bootAudit.policy_generation.outcome));
    expected.push("Starts with the image", bootAudit.image.hostname, bootAudit.image.launch_line, "did not finish booting", "abilities locked",
      "The scout governor as a QNX service", "/dev/loadwise/scout", "loadwise scout governor", "resmgr_attach", "slog2_register",
      service.status_reads.total.toLocaleString("en-US"), "ETIMEDOUT after " + serviceAudit.conditions["governor-stall"].fail_safe.map(item => item.elapsed_ms).join(", ") + " ms",
      "Windows Hypervisor Platform", "LWSFAIL1 1000 ETIMEDOUT", "2,900 in each of 3 runs");
    for (const phrase of expected) assert.ok(text.includes(phrase), "results mention " + phrase);
    assert.equal(await evaluate(`document.querySelectorAll("#scout-service tbody tr").length`), 7);
    for (const command of target.commands) for (const part of [command.command, ...command.output.trim().split("\n")]) assert.ok(text.includes(part), "terminal line " + part);
    for (const key of ["starter_124_checks", "lw1_checks", "lw2_checks", "reply_after_receive"])
      assert.ok(text.includes(proof.steps.find(s => s.step === key).stdout.trim().split("\n").at(-1)), "suite output " + key);
    assert.equal(await evaluate(`document.querySelectorAll("#panel-results .tiles li").length`), 8);
    assert.equal(await evaluate(`document.querySelectorAll("#scout-on-qnx tbody tr").length`), 4);
    assert.equal(await evaluate(`document.querySelectorAll("#panel-results .receipts tr").length`), results.receipts.length);
    await wait(() => evaluate(`[...document.querySelectorAll(".evidence-film img")].filter(i=>i.complete && i.naturalWidth===1920).length===2`), name + " matched turn pair");
    await shot(name + "-results");
    await tap(top(".evidence-film"), "Compare the recorded turn");
    await wait(() => evaluate(`Math.abs(document.getElementById("isaac-trials").getBoundingClientRect().top-document.getElementById("panel-results").getBoundingClientRect().top)<65`), name + " jump to turn comparison");
    await wait(() => evaluate(`[...document.querySelectorAll("#isaac-trials img")].filter(img=>img.complete&&img.naturalWidth===1920).length === 2`), name + " offline RTX pair");
    for (const row of results.isaac.rows) {
      assert.ok((await evaluate(`document.getElementById("isaac-trials").textContent`)).includes(row.id));
    }
    for (const photo of results.isaac.photos) {
      const caption = await evaluate(`[...document.querySelectorAll("#isaac-trials figcaption")].find(x=>x.textContent.includes(${JSON.stringify(photo.id)})).textContent`);
      assert.ok(caption.includes("QNX command #" + photo.decision.sequence) && caption.includes(photo.decision.reason));
    }
    await wait(() => evaluate(`document.getElementById("turn-film").videoWidth === 1920 && Math.abs(document.getElementById("turn-film").duration - 11.96) < .05`), name + " offline film metadata");
    await evaluate(`(document.getElementById("turn-film").currentTime = 3, true)`);
    await wait(() => evaluate(`document.getElementById("turn-film").readyState >= 2 && !document.getElementById("turn-film").seeking`), name + " decoded offline film");
    // The film plays from its evidence folder: the decoded file must be the one its capture receipt names.
    const turnSource = fileURLToPath(await evaluate(`document.getElementById("turn-film").currentSrc`));
    assert.equal(path.resolve(turnSource), path.resolve("results/replay-cameras/motion/QNX-Turn.mp4"));
    assert.equal(sha(await readFile(turnSource)), JSON.parse(await readFile("results/replay-cameras/motion/receipt.json")).movie_sha256);
    seen.linked_films.turn = path.relative(process.cwd(), turnSource).replaceAll("\\", "/");
    await shot(name + "-isaac");
    await evaluate(`(document.getElementById("gpu-turn").scrollIntoView({block:"start"}),true)`);
    const focus = results.gpu_turn.frames[results.gpu_turn.focus_index];
    assert.ok((await evaluate(`document.querySelector("#gpu-turn [data-command]").textContent`)).includes("QNX command #" + focus.command_seq));
    await shot(name + "-gpu-turn");
    await evaluate(`(()=>{const el=document.getElementById("gpu-turn-timeline");el.value="0";el.dispatchEvent(new Event("input"));return true})()`);
    assert.equal(await evaluate(`document.getElementById("gpu-turn").dataset.authority`),"HOST");
    assert.equal(await evaluate(`document.querySelectorAll("#panel-results .docked").length`), 7);
    assert.equal(await evaluate(`document.querySelectorAll("#panel-results .rolled").length`), 2);
    assert.ok(await evaluate(`(()=>{const p=document.getElementById("panel-results");return p.scrollWidth<=p.clientWidth&&p.scrollHeight>p.clientHeight;})()`), "results scroll vertically only");
    seen.layout_results = await layout(name + " results");
    // The source references must be the real first call sites.
    for (const call of results.apis.flatMap(group => group.calls)) {
      const [source, line] = call.where.split(":");
      const code = (await readFile(source, "utf8")).split(/\r?\n/)[Number(line) - 1].split("//")[0];
      assert.ok(code.includes(call.name), call.name + " at " + call.where);
    }
    await evaluate(`(document.querySelector("#panel-results .verify").scrollIntoView({block:"start"}),true)`);
    await sleep(200);
    await shot(name + "-results-code");
    await evaluate(`(document.getElementById("scout-balanced").scrollIntoView({block:"start"}),true)`);
    await sleep(200);
    await shot(name + "-results-balanced");
    await evaluate(`(document.getElementById("scout-arm").scrollIntoView({block:"start"}),true)`);
    await sleep(200);
    await shot(name + "-results-arm");
    await evaluate(`(document.getElementById("scout-on-qnx").scrollIntoView({block:"start"}),true)`);
    await sleep(200);
    await shot(name + "-results-scout");
    await evaluate(`(document.getElementById("scout-service").scrollIntoView({block:"start"}),true)`);
    await sleep(200);
    await shot(name + "-results-service");
    await evaluate(`(document.querySelector("#scout-service .scroll").scrollIntoView({block:"start"}),true)`);
    await sleep(200);
    await shot(name + "-results-service-table");
    assert.equal(await evaluate(`document.querySelectorAll("#scout-arm .go").length`), 0);
    await evaluate(`(document.querySelector("#scout-balanced .go").scrollIntoView({block:"center"}),true)`);
    await sleep(200);
    await tap(top("#scout-balanced .go"), "Watch the transfer and the falls on QNX commands");
    assert.equal((await hub()).view, "scoutqnx");
    await tap(top("#tab-results"), "QNX results again");
    await tap(top("#panel-results .pair .go"), "Open the QNX replay");
    assert.equal((await hub()).view, "replay");

    // 6. Browser history walks the same switches backwards and forwards.
    for (const [move, view] of [["back", "results"], ["back", "scoutqnx"], ["back", "results"], ["back", "drive"], ["back", "replay"], ["back", "scout"],
                                ["back", "scoutqnx"], ["forward", "scout"], ["forward", "replay"], ["forward", "drive"]]) {
      await evaluate(`(history.${move}(),true)`);
      await wait(async () => (await hub()).view === view, name + " history " + move + " to " + view, 5000);
    }
    // 7. Repeated fast switching settles on exactly one visible view.
    for (let i = 0; i < 6; i++) await evaluate(`(["scout","replay","scoutqnx","results","drive","scout","drive","scoutqnx","replay"].forEach(v=>loadwiseHub.show(v)),true)`);
    await tap(top("#tab-scout"), "Scout again");
    assert.deepEqual([(await hub()).view, (await hub()).visible], ["scoutqnx", ["scoutqnx"]], "the scout tab returns to its last view");
    await tap(top("#tab-cargo"), "Cargo again");
    state = await hub();
    assert.deepEqual([state.view, state.visible], ["replay", ["replay"]]);
    assert.ok(state.switches > 50);
    assert.deepEqual(await evaluate(`[...document.querySelectorAll("#hub-stage>iframe")].map(f=>[f.id,f.hidden])`),
      [["frame-drive", true], ["frame-rack", true], ["frame-replay", false], ["frame-scoutqnx", true], ["frame-scout", true]]);
    if (!mobile) {
      // 8. Keyboard: arrows move between tabs, and the driving keys reach the yard without a click inside it.
      await evaluate(`(document.getElementById("tab-cargo").focus(),true)`);
      for (const [key, vehicle] of [["ArrowRight", "scout"], ["ArrowRight", "results"], ["ArrowLeft", "scout"], ["ArrowLeft", "cargo"]]) {
        for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", {type, key, code: key});
        await wait(async () => (await hub()).vehicle === vehicle, name + " " + key + " to " + vehicle, 5000);
      }
      await evaluate(`(loadwiseHub.show("drive"),document.activeElement.blur(),true)`);
      await tap(framed("drive", "reset"), "Reset");
      await evaluate(`(document.getElementById("frame-drive").contentWindow.blur(),window.focus(),document.activeElement.blur(),true)`);
      assert.equal(await evaluate(`document.activeElement===document.body`), true);
      await cdp("Input.dispatchKeyEvent", {type: "keyDown", key: "w", code: "KeyW", windowsVirtualKeyCode: 87});
      const manual = await wait(async () => { const s = await inside("drive", "w.drive3d.state()"); return !s.auto && s.running && s.x > .03 ? s : null; }, name + " W drives the rover");
      await cdp("Input.dispatchKeyEvent", {type: "keyUp", key: "w", code: "KeyW", windowsVirtualKeyCode: 87});
      seen.keyboard = {manual_x_m: manual.x};
    } else {
      // The phone keeps the touch pedals and all three tabs within the screen.
      await evaluate(`(loadwiseHub.show("drive"),true)`);
      const touch = await inside("drive", `(()=>{const r=d.getElementById("touch").getBoundingClientRect();return {shown:getComputedStyle(d.getElementById("touch")).display!=="none",bottom:r.bottom,vh:w.innerHeight,right:r.right,vw:w.innerWidth};})()`);
      assert.ok(touch.shown && touch.bottom <= touch.vh && touch.right <= touch.vw, "touch pedals are on screen");
      await tap(`document.getElementById("frame-drive").contentDocument.querySelector('[data-key="forward"]')`, "GO pedal");
      seen.touch = touch;
    }
    // 9. Direct links open one view without starting the others.
    for (const [hash, view, tab] of [["#scout", "scoutqnx", "tab-scout"], ["#scout/floor", "scout", "tab-scout"], ["#qnx-results", "results", "tab-results"],
                                     ["#cargo/qnx", "replay", "tab-cargo"]]) {
      await cdp("Page.navigate", {url: "about:blank"});
      await cdp("Page.navigate", {url: file + hash});
      await wait(async () => { const s = await hub(); return s && s.view === view && s.ready[view] ? s : null; }, name + " direct link " + hash, 60000);
      state = await hub();
      assert.deepEqual(Object.entries(state.ready).filter(([, ok]) => ok).map(([key]) => key), [view]);
      assert.equal(await evaluate(`document.querySelector('[role=tab][aria-selected="true"]').id`), tab);
    }
    await cdp("Page.navigate", {url: file + "#cargo/warehouse"});
    for (const id of ["guest-terminal", "controller-loss"]) {
      await wait(async () => (await hub())?.ready.warehouse && (await hub()).view === "warehouse", name + " QNX landing actions");
      await tap(top('.wh-evidence a[href="#qnx-results/'+id+'"]'), name + " " + id);
      await wait(() => evaluate(`!document.getElementById("panel-results").hidden && document.activeElement.id === ${JSON.stringify(id)}`), name + " focused source " + id);
      const heading = await evaluate(`document.activeElement.getBoundingClientRect().top`);
      assert.ok(heading>=0 && heading<height, name + " source heading in view");
      if (id === "controller-loss") {
        const metricText = await evaluate(`[...document.querySelectorAll(".loss-measures dd")].map(e=>e.textContent)`);
        assert.deepEqual(metricText, [lossMission.termination[0].speed_mps.toFixed(5) + " m/s",
          lossMission.expiry_after_stop_request_ms.toFixed(1) + " ms", lossMission.terminal.speed_mps.toFixed(6) + " m/s"]);
        assert.equal(await evaluate('document.querySelector(".loss-inspector").dataset.run'), lossMission.run_id);
        await wait(() => evaluate('document.querySelector(".loss-chart img").naturalWidth > 1000'), "offline thread timeline");
        await evaluate('document.getElementById("controller-loss").scrollIntoView({behavior:"instant",block:"start"});true');
        await shot(name + "-controller-loss");
        await tap(top(".loss-zoom"), "Enlarge native timeline");
        assert.ok(await evaluate('document.querySelector(".loss-chart").scrollWidth > document.querySelector(".loss-chart").clientWidth'));
        await tap(top(".loss-zoom"), "Fit native timeline");
        await tap(top(".loss-detail summary"), "Inspect native samples");
        assert.ok(await evaluate('document.querySelector(".loss-detail").open'));
        const detail = await evaluate('document.querySelector(".loss-detail").innerText');
        assert.ok(detail.includes("STOPPED " + lossAudit.threads.receiver.receiver_stopped.state_samples.STOPPED + " times"));
        assert.ok(detail.includes("QNX command #" + lossAudit.example.command_seq));
        assert.ok(detail.includes("state #" + lossAudit.example.source_seq));
        assert.equal(await evaluate('document.querySelectorAll(".loss-detail .source a").length'), 4);
        seen.controller_loss = {run_id:lossMission.run_id, metrics:metricText, sample:lossAudit.example.source_seq,
          command:lossAudit.example.command_seq, receiver_stopped_samples:lossAudit.threads.receiver.receiver_stopped.samples};
      }
      await evaluate("history.back();true");
    }
    seen.qnx_landing = {camera:landing.camera, mode:landing.mode, checked_source_links:["guest-terminal","controller-loss"]};
    assert.equal(await evaluate(`performance.getEntriesByType("resource").filter(r=>/^https?:/.test(r.name)).length+
      [...document.querySelectorAll("iframe")].reduce((n,f)=>n+(f.contentWindow.performance.getEntriesByType("resource").filter(r=>/^https?:/.test(r.name)).length),0)`), 0);
    report.viewports[name] = {width, height, mobile, ...seen};
  }
  report.breakpoints = {};
  for (const [width, height] of [[320,640],[768,1024],[1024,768]]) {
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile: width < 800});
    await cdp("Page.navigate", {url: file + "#cargo/warehouse"});
    await wait(() => evaluate(`document.querySelector(".wh-photo")?.naturalWidth===1920`), "turn camera at " + width);
    const frame = await evaluate(`(()=>{const img=document.querySelector(".wh-photo"),s=getComputedStyle(img),r=img.getBoundingClientRect();return {w:r.width,h:r.height,position:s.objectPosition,fit:s.objectFit};})()`);
    const scale = frame.fit === "contain" ? Math.min(frame.w/1920,frame.h/1080) : Math.max(frame.w/1920,frame.h/1080);
    const [px,py] = frame.position.split(" ").map(v=>parseFloat(v)/100);
    // Bounds of the measured wheel and case envelope from the independent camera projection.
    const left = (frame.w-1920*scale)*px, top = (frame.h-1080*scale)*py;
    assert.ok(left+.320*1920*scale >= -1 && left+.662*1920*scale <= frame.w+1 &&
      top+.153*1080*scale >= -1 && top+.957*1080*scale <= frame.h+1, "complete raised load and wheels at " + width);
    await evaluate(`document.getElementById("tab-scout").click();true`);
    await wait(async () => (await hub())?.ready.scoutqnx, "Scout at " + width);
    const geometry = await evaluate(`(()=>{const sub=document.getElementById("hub-sub"),stage=document.getElementById("hub-stage");return {nav_w:sub.scrollWidth,nav_h:sub.clientHeight,stage_h:stage.clientHeight};})()`);
    assert.ok(geometry.nav_w<=width && geometry.stage_h>=height*.58, "Scout navigation leaves room for the robot at " + width);
    report.breakpoints[width] = {height, camera_frame:frame, scout:geometry};
  }
  assert.deepEqual(exceptions, []);
  assert.deepEqual(logs.filter(entry => entry.level === "error"), [], "no error reaches the browser console");
  report.browser = info.product;
  report.http_requests = 0;
  report.checks = ["cargo rover opens first; scout and QNX results are separate tabs", "Drive and QNX replay are separate cargo views",
    "leaving a view pauses it and returning restores its state", "side view equals archived Gazebo wheel and base poses",
    "watch controls replay measured intervals and restore the playback rate", "scout keeps Watch balance, Watch fall and the 2D inset",
    "scout falls, transfers and floor drives are the recordings their receipts name",
    "QNX results match the native receipts", "history, direct links, keyboard and touch", "one visible view after repeated switching",
    "physical onboard lift and set-down, native low/high turn and dock results",
    "paired forklift and stationary lift recordings, independent source hashes, and browser telemetry download",
    "recorded films play from their evidence folders and equal the files their receipts name",
    "desktop and phone layouts without page scrolling", "no console errors", "offline"];
  await writeFile(path.join(out, "browser.json"), JSON.stringify(report, null, 2) + "\n");
  console.log(JSON.stringify({html_sha256: report.html_sha256, browser: report.browser, viewports: Object.keys(report.viewports), screenshots: Object.keys(report.screenshots_sha256).length}));
});
