// Use the single-page site the way a reviewer does. Switch vehicles and views back and forth on a
// desktop and a phone viewport, and match what each view shows to its source records.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {setTimeout as sleep} from "node:timers/promises";
import {until, withBrowser} from "./chromium.mjs";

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
for (const item of results.receipts) assert.equal(sha(await readFile(item.path)), item.sha256, item.path);
const runs = {};
for (const key of ["early", "late"]) {
  const folder = "results/chicane/qnx-" + key + "-2ms/";
  runs[key] = {mission: JSON.parse(await readFile(folder + "mission.json")),
    poses: JSON.parse(gunzipSync(await readFile(folder + "poses.json.gz"))).frames};
}
const proof = JSON.parse(await readFile("results/qnx_native/trial04/proof.json"));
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
        const active=[...document.querySelectorAll("#hub-stage>iframe:not([hidden]),#panel-results:not([hidden])")].map(e=>e.getBoundingClientRect());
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
    await wait(async () => (await hub())?.ready.drive, name + " drive ready");
    let state = await hub();
    assert.deepEqual([state.view, state.vehicle, state.route, state.visible], ["drive", "cargo", "cargo/drive", ["drive"]]);
    assert.deepEqual(state.ready, {drive: true, replay: false, scout: false, results: false});
    assert.deepEqual(await evaluate(`[...document.querySelectorAll("[role=tab]")].map(t=>[t.id,t.getAttribute("aria-selected")])`),
      [["tab-cargo", "true"], ["tab-scout", "false"], ["tab-results", "false"]]);
    assert.match(await evaluate(`document.getElementById("tab-cargo").textContent`), /4-wheel Cargo Rover/);
    assert.match(await evaluate(`document.getElementById("tab-scout").textContent`), /2-wheel Scout/);
    assert.deepEqual(await evaluate(`[...document.querySelectorAll("#hub-modes button")].map(b=>[b.querySelector("b").textContent,b.getAttribute("aria-pressed")])`),
      [["Drive", "true"], ["QNX replay", "false"]]);
    assert.match(await evaluate(`document.getElementById("hub-note").textContent`), /not a Gazebo or QNX measurement/);
    await wait(() => inside("drive", "w.drive3d.state().yardTriangles>1000&&w.drive3d.state().renderedFrames>3"), name + " yard rendered");
    seen.layout_drive = await layout(name + " drive");
    await tap(framed("drive", "start"), "Start delivery");
    const driving = await wait(async () => { const s = await inside("drive", "w.drive3d.state()"); return s.running && s.x > .2 ? s : null; }, name + " autonomous delivery moving");
    await shot(name + "-drive");

    // 2. QNX replay is a separate, measured view. Leaving Drive pauses it.
    await tap(top('#hub-modes [data-view="replay"]'), "QNX replay");
    await wait(async () => (await hub()).ready.replay && await inside("replay", "Boolean(w.simDesk&&w.simDeskSide&&w.simDeskSide.state())"), name + " replay ready");
    state = await hub();
    assert.deepEqual([state.view, state.vehicle, state.route, state.visible], ["replay", "cargo", "cargo/qnx", ["replay"]]);
    const parked = await inside("drive", "w.drive3d.state()");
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

    // 3. The scout is the other tab, with its watch controls and 2D inset.
    await tap(top("#tab-scout"), "2-wheel Scout");
    await wait(async () => (await hub()).ready.scout && await inside("scout", `Boolean(w.scoutFloor&&w.scoutFloor.state()&&w.scoutFloor.state().poses)`), name + " scout ready", 60000);
    state = await hub();
    assert.deepEqual([state.view, state.vehicle, state.route, state.visible], ["scout", "scout", "scout", ["scout"]]);
    assert.equal(await evaluate(`getComputedStyle(document.getElementById("hub-modes")).display`), "none");
    assert.match(await evaluate(`document.getElementById("hub-note").textContent`), /under host control.*Watch balance.*Watch fall.*QNX issuing all 11,600.*QNX results/);
    assert.equal(await inside("replay", "w.simDesk.state().playing"), false);
    const scout = () => inside("scout", "w.scoutFloor.state()");
    assert.equal((await scout()).record_key, "recovery-lever-1ms");
    const inset = () => inside("scout", `(()=>{const i=d.getElementById("balanceInset").getBoundingClientRect(),v=d.getElementById("floorView").getBoundingClientRect(),a=d.getElementById("watchActions");
      return {shown:getComputedStyle(d.getElementById("balanceInset")).display!=="none"&&getComputedStyle(a).display!=="none",w:i.width,h:i.height,
        inside:i.left>=v.left-1&&i.right<=v.right+1&&i.top>=v.top-1&&i.bottom<=v.bottom+1,vw:w.innerWidth,right:i.right,
        buttons:[...a.querySelectorAll("button")].map(b=>b.textContent.replace(/^\\W+/,""))};})()`);
    let corner = await inset();
    assert.ok(corner.shown && corner.inside && corner.w > 70 && corner.h > 30 && corner.right <= corner.vw + 1, "2D side view sits inside the 3D view");
    assert.deepEqual(corner.buttons, ["Watch balance", "Watch fall"]);
    await tap(framed("scout", "watchFall"), "Watch fall");
    const fall = await wait(async () => { const s = await scout(); return s.status === "running" && s.time_s >= 16.4 && s.time_s < 17.3 ? s : null; }, name + " fall replay");
    assert.ok(fall.balance_inset.px_per_m > 0 && Math.abs(fall.balance_inset.time_s - fall.time_s) < 1e-9, "inset shares the 3D clock");
    await wait(async () => { const s = await scout(); return Math.abs(s.balance_inset?.body_pitch_deg) > 60 ? s : null; }, name + " scout on the floor", 40000);
    await inside("scout", `(d.getElementById("stage").scrollIntoView({block:"start"}),true)`);
    await shot(name + "-scout");
    await tap(framed("scout", "watchBalance"), "Watch balance");
    const balance = await wait(async () => { const s = await scout(); return s.status === "running" && s.time_s < .8 ? s : null; }, name + " balance replay");
    assert.equal(balance.playback_rate, .5);
    seen.layout_scout = await layout(name + " scout");

    // 4. Back to the cargo rover: it returns to the view that was open, in the state it was left.
    await tap(top("#tab-cargo"), "4-wheel Cargo Rover");
    state = await hub();
    assert.deepEqual([state.view, state.vehicle, state.visible], ["replay", "cargo", ["replay"]]);
    // A hidden frame is not painted, so read the recording itself rather than its last drawn frame.
    const held = () => inside("scout", `w.scoutFloorRecording.request("state","GET").then(s=>({status:s.status,time_s:s.time_s,label:d.body.dataset.status}))`);
    const stopped = await wait(async () => { const s = await held(); return s.status === "paused" && s.label === "paused" ? s : null; }, name + " scout pauses when hidden");
    const kept = await inside("replay", `({t:w.simDesk.state().t,run:w.simDeskSide.state().run})`);
    assert.deepEqual([Math.abs(kept.t - windows.pass[1]) < 1e-9, kept.run], [true, "early"]);
    await tap(top('#hub-modes [data-view="drive"]'), "Drive");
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
      "Two-wheel scout with QNX in the loop", "11,600", "runtime/scout_balance.cpp", "recordings on the scout tab are host-controlled runs",
      "Identical to the same-session host repeat on all 2,900 control ticks", "Identical to the archived host run on all 2,900 control ticks",
      "Identical to the archived host run for 356 ticks", "upright 20.91 s", "upright 20.87 s", "Floor contact at 17.716 s", "Floor contact at 18.248 s"];
    // The scout table is the audit of the four native trials, row for row.
    const nativeAudit = JSON.parse(await readFile("results/scout-native/audit.json", "utf8"));
    assert.deepEqual(results.scout.rows.map(row => [row.name, row.replies, row.settled_s, row.wheel_catch_s, row.upright_hold_s, row.specimen_first_floor_contact_s]),
      Object.entries(nativeAudit.runs).map(([key, run]) => [key, run.native_replies, run.events.settled_s, run.events.wheel_catch_s, run.events.recovered_s,
        run.comparison.outcomes.qnx.specimen_first_floor_contact_s]));
    assert.ok(Object.values(nativeAudit.runs).every(run => run.native_replies === 2900 && run.replies_equal_to_host_law === 2900 && run.host_replay_replies === 2900));
    const scoutSource = (await readFile(results.scout.source, "utf8")).split(/\r?\n/);
    for (const [call, sites] of Object.entries(results.scout.call_sites))
      for (const line of sites) assert.ok(scoutSource[line - 1].split("//")[0].includes(call + "("), call + " at line " + line);
    for (const phrase of expected) assert.ok(text.includes(phrase), "results mention " + phrase);
    for (const command of target.commands) for (const part of [command.command, ...command.output.trim().split("\n")]) assert.ok(text.includes(part), "terminal line " + part);
    for (const key of ["starter_124_checks", "lw1_checks", "lw2_checks", "reply_after_receive"])
      assert.ok(text.includes(proof.steps.find(s => s.step === key).stdout.trim().split("\n").at(-1)), "suite output " + key);
    assert.equal(await evaluate(`document.querySelectorAll("#panel-results .tiles li").length`), 7);
    assert.equal(await evaluate(`document.querySelectorAll("#scout-on-qnx tbody tr").length`), 4);
    assert.equal(await evaluate(`document.querySelectorAll("#panel-results .receipts tr").length`), results.receipts.length);
    assert.equal(await evaluate(`document.querySelectorAll("#panel-results .docked").length`), 7);
    assert.equal(await evaluate(`document.querySelectorAll("#panel-results .rolled").length`), 2);
    assert.ok(await evaluate(`(()=>{const p=document.getElementById("panel-results");return p.scrollWidth<=p.clientWidth&&p.scrollHeight>p.clientHeight;})()`), "results scroll vertically only");
    seen.layout_results = await layout(name + " results");
    await shot(name + "-results");
    // The source references must be the real first call sites.
    for (const call of results.apis.flatMap(group => group.calls)) {
      const [source, line] = call.where.split(":");
      const code = (await readFile(source, "utf8")).split(/\r?\n/)[Number(line) - 1].split("//")[0];
      assert.ok(code.includes(call.name), call.name + " at " + call.where);
    }
    await evaluate(`(document.querySelector("#panel-results .verify").scrollIntoView({block:"start"}),true)`);
    await sleep(200);
    await shot(name + "-results-code");
    await evaluate(`(document.getElementById("scout-on-qnx").scrollIntoView({block:"start"}),true)`);
    await sleep(200);
    await shot(name + "-results-scout");
    await tap(top("#panel-results .go"), "Open the QNX replay");
    assert.equal((await hub()).view, "replay");

    // 6. Browser history walks the same switches backwards and forwards.
    for (const [move, view] of [["back", "results"], ["back", "drive"], ["back", "replay"], ["back", "scout"], ["forward", "replay"], ["forward", "drive"]]) {
      await evaluate(`(history.${move}(),true)`);
      await wait(async () => (await hub()).view === view, name + " history " + move + " to " + view, 5000);
    }
    // 7. Repeated fast switching settles on exactly one visible view.
    for (let i = 0; i < 6; i++) await evaluate(`(["scout","replay","results","drive","scout","drive","replay"].forEach(v=>loadwiseHub.show(v)),true)`);
    await tap(top("#tab-scout"), "Scout again");
    await tap(top("#tab-cargo"), "Cargo again");
    state = await hub();
    assert.deepEqual([state.view, state.visible], ["replay", ["replay"]]);
    assert.ok(state.switches > 40);
    assert.deepEqual(await evaluate(`[...document.querySelectorAll("#hub-stage>iframe")].map(f=>f.hidden)`), [true, false, true]);
    if (!mobile) {
      // 8. Keyboard: arrows move between tabs, and the driving keys reach the yard without a click inside it.
      await evaluate(`(document.getElementById("tab-cargo").focus(),true)`);
      for (const [key, view] of [["ArrowRight", "scout"], ["ArrowRight", "results"], ["ArrowLeft", "scout"], ["ArrowLeft", "replay"]]) {
        for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", {type, key, code: key});
        await wait(async () => (await hub()).view === view, name + " " + key + " to " + view, 5000);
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
    for (const [hash, view, tab] of [["#scout", "scout", "tab-scout"], ["#qnx-results", "results", "tab-results"], ["#cargo/qnx", "replay", "tab-cargo"]]) {
      await cdp("Page.navigate", {url: "about:blank"});
      await cdp("Page.navigate", {url: file + hash});
      await wait(async () => { const s = await hub(); return s && s.view === view && s.ready[view] ? s : null; }, name + " direct link " + hash, 60000);
      state = await hub();
      assert.deepEqual(Object.entries(state.ready).filter(([, ok]) => ok).map(([key]) => key), [view]);
      assert.equal(await evaluate(`document.querySelector('[role=tab][aria-selected="true"]').id`), tab);
    }
    assert.equal(await evaluate(`performance.getEntriesByType("resource").filter(r=>/^https?:/.test(r.name)).length+
      [...document.querySelectorAll("iframe")].reduce((n,f)=>n+(f.contentWindow.performance.getEntriesByType("resource").filter(r=>/^https?:/.test(r.name)).length),0)`), 0);
    report.viewports[name] = {width, height, mobile, ...seen};
  }
  assert.deepEqual(exceptions, []);
  assert.deepEqual(logs.filter(entry => entry.level === "error"), [], "no error reaches the browser console");
  report.browser = info.product;
  report.http_requests = 0;
  report.checks = ["cargo rover opens first; scout and QNX results are separate tabs", "Drive and QNX replay are separate cargo views",
    "leaving a view pauses it and returning restores its state", "side view equals archived Gazebo wheel and base poses",
    "watch controls replay measured intervals and restore the playback rate", "scout keeps Watch balance, Watch fall and the 2D inset",
    "QNX results match the native receipts", "history, direct links, keyboard and touch", "one visible view after repeated switching",
    "desktop and phone layouts without page scrolling", "no console errors", "offline"];
  await writeFile(path.join(out, "browser.json"), JSON.stringify(report, null, 2) + "\n");
  console.log(JSON.stringify({html_sha256: report.html_sha256, browser: report.browser, viewports: Object.keys(report.viewports), screenshots: Object.keys(report.screenshots_sha256).length}));
});
