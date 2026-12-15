// Observe the fleet exclusively through its public operator controls and read-only inspection snapshot.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, entry = "submission/Fleet-Orders.html", output] = process.argv.slice(2);
const canonical = "submission/Fleet-Orders.html";
const evidenceDir = "results/endurance-review/factory-square/usability/cameras";
const corpusPath = "results/endurance-v2/square-dispatch/report.json";
const corpusBytes = await readFile(corpusPath);
const corpus = JSON.parse(corpusBytes);
const wireBytes = await readFile("results/endurance-v2/square-dispatch/wire.json.gz");
const exchanges = JSON.parse(gunzipSync(wireBytes));
const sha = data => createHash("sha256").update(data).digest("hex");
const mounts = {
  carrier: {position:[.5308, .016, .152], pitch:-4.5},
  forklift: {position:[.28, 0, .916], pitch:-12},
  scout: {position:[.05, 0, .498], pitch:-7}
};

function near(actual, expected, context, tolerance = 1e-5) {
  assert.ok(Number.isFinite(actual) && Math.abs(actual - expected) < tolerance,
    context + ": expected " + expected + ", got " + actual);
}

function verifyImage(frame) {
  const bytes = Buffer.from(frame.rgb, "base64");
  assert.equal(bytes.length, 32 * 18 * 3);
  let dark = 255, light = 0;
  const levels = new Set();
  for (let i = 0; i < bytes.length; i += 3) {
    const luma = Math.round(.2126 * bytes[i] + .7152 * bytes[i + 1] + .0722 * bytes[i + 2]);
    dark = Math.min(dark, luma);
    light = Math.max(light, luma);
    levels.add(luma);
  }
  assert.ok(light - dark > 25 && levels.size > 12, "The rendered view must contain visible scene detail");
  assert.ok(frame.width >= 128 && frame.height >= 72);
  assert.equal(frame.opaque, true, "Incomplete image in camera canvas");
  return bytes;
}

function imageDifference(a, b) {
  const pixels = verifyImage(a), other = verifyImage(b);
  let total = 0;
  for (let i = 0; i < pixels.length; i++) total += Math.abs(pixels[i] - other[i]);
  return total / pixels.length;
}

function verifyRig(frame) {
  const {sample:s, actor:a} = frame, mount = mounts[a.kind];
  assert.equal(s.vehicle, a.id);
  assert.equal(s.kind, a.kind);
  assert.ok(Number.isInteger(s.frame) && s.frame >= 0);
  assert.ok(mount, "No registered test mount for " + a.kind);
  s.local_mount_m.forEach((n, i) => near(n, mount.position[i], "mount axis " + i));
  near(s.pitch_rad, mount.pitch * Math.PI / 180, "mount pitch");
  s.xy_m.forEach((n,i) => near(n, a.xy[i], "sample XY axis " + i));
  near(Math.sin(s.heading_rad - a.heading_rad), 0, "actor yaw");
  near(Math.cos(s.heading_rad - a.heading_rad), 1, "actor yaw direction");
  near(s.elapsed_s, frame.time_s, "sampled browser shift clock");
  const c = Math.cos(a.heading_rad), t = Math.sin(a.heading_rad), [x,y,z] = mount.position;
  const eye = [a.xy[0] + c*x - t*y, a.xy[1] + t*x + c*y, z];
  const forward = [c*Math.cos(s.pitch_rad), t*Math.cos(s.pitch_rad), Math.sin(s.pitch_rad)];
  assert.equal(s.eye_m.length, 3);
  assert.equal(s.forward.length, 3);
  s.eye_m.forEach((n,i) => near(n, eye[i], "camera eye axis " + i));
  s.forward.forEach((n,i) => near(n, forward[i], "camera optical axis " + i));
  assert.ok(frame.displayed && frame.display[0] >= 45 && frame.display[1] >= 27);
  verifyImage(frame);
}

function verifyMap(record, source) {
  const {before, after, reference, tile, name, caption, sample} = record;
  assert.deepEqual(after,before,"Returning from a camera changed the map projection or dispatch selection");
  assert.equal(before.mode,source==="world" ? "orbit" : "plan");
  assert.equal(sample.source,source);
  assert.ok(Number.isInteger(sample.frame) && sample.frame > 0);
  assert.deepEqual([sample.width,sample.height],record.source_size);
  assert.deepEqual(sample.dest,reference.dest);
  assert.deepEqual([tile.width,tile.height],[192,108]);
  assert.match(name,/return to (the )?factory map/i);
  assert.match(caption,/^(?:←\s*)?Map$/);
  assert.ok(record.contrast >= 4.5,"Map caption needs sufficient contrast against its backplate");
  assert.ok(record.button_box[0] >= 80 && record.button_box[1] >= 44);
  assert.ok(tile.display[0] >= 45 && tile.display[1] >= 24 && tile.displayed);
  assert.ok(imageDifference(reference,tile) < 1,
    "The return-button miniature is not the map frame shown immediately before the camera opened");
}

function verifyTelemetry(proof, orders, latestAtRest) {
  assert.equal(proof.wire_sha256,sha(wireBytes));
  const verifyTrace = (graph, order) => {
    assert.equal(graph.vehicle,order.vehicle);
    assert.equal(graph.order,order.order);
    assert.ok(graph.points.length >= 2 && graph.scale > 0, "Missing vehicle ETA history");
    near(graph.time - graph.start,12,"rolling trace window");
    near(graph.eta,order.arrived_at-graph.time,"vehicle countdown");
    assert.match(graph.label,new RegExp(graph.eta.toFixed(1).replace(".","\\.")+"\\s*s"));
    let last = -Infinity;
    for (const [x,y] of graph.points) {
      assert.ok(x > last && x >= .99 && x <= 119.01 && y >= .99 && y <= 31.01);
      const time = graph.start+(x-1)*12/118;
      near((31-y)*graph.scale/30,order.arrived_at-time,"drawn ETA at observed shift time",.04);
      last = x;
    }
    near(last,119,"latest observed point",.02);
  };
  const verifyPacket = item => {
    const order = orders.find(o=>o.order===item.order);
    assert.ok(order,"Fleet command refers to an unknown order");
    const decision = corpus.cases.find(c=>c.seq===order.seq);
    const packet = exchanges.find(w=>w.case===decision.case);
    assert.deepEqual([item.vehicle,item.seq,item.authority,item.run,item.reason,item.request,item.reply],
      [order.vehicle,decision.seq,"RECORDED_QNX",corpus.run_id,decision.reason,packet.request,packet.command]);
  };
  const [first,second] = orders;
  for (const [sample,expected,context,mode,camera] of [
    [proof.map,second,"map","follow",""],[proof.onboard,second,"camera","follow",second.vehicle],
    [proof.other,first,"camera","follow",first.vehicle],[proof.pinned,second,"camera","vehicle","scout"],
    [proof.chosen,first,"camera","vehicle",second.vehicle],[proof.returned,second,"map","follow",""]
  ]) {
    assert.deepEqual([sample.mode,sample.context,sample.camera,sample.selected,sample.count],
      [mode,context,camera,second.vehicle,1]);
    assert.equal(sample.insideCamera,context==="camera");
    assert.ok(sample.paused);
    verifyTrace(sample.graph,expected);
  }
  const all = proof.all;
  assert.deepEqual([all.mode,all.context,all.camera,all.selected,all.paused,all.insideCamera],
    ["moving","camera",second.vehicle,second.vehicle,true,true]);
  assert.deepEqual(all.rows.map(r=>r.vehicle).sort(),orders.map(o=>o.vehicle).sort());
  for (const row of all.rows) {
    const order = orders.find(o=>o.vehicle===row.vehicle);
    verifyTrace(row,order);
    assert.deepEqual([row.seq,row.run,row.decision],[order.seq,corpus.run_id,"ADMIT"]);
    assert.ok(row.qnx.includes("#"+order.seq) && /Recorded/i.test(row.qnx) && row.qnx.includes("ADMIT"));
  }
  assert.notDeepEqual(all.rows[0].points,all.rows[1].points,"Independent vehicle traces unexpectedly coincide");
  assert.deepEqual(all.rows,proof.afterPause,"The paused chart advanced");
  assert.deepEqual(proof.vehiclePackets.map(r=>r.seq),[second.seq,first.seq]);
  assert.deepEqual(proof.fleetPackets.map(r=>r.seq).sort((a,b)=>a-b),[first.seq,second.seq].sort((a,b)=>a-b));
  [...proof.vehiclePackets,...proof.fleetPackets].forEach(verifyPacket);
  for (const [sample,phase] of [[proof.idle,"idle"],[proof.reset,"idle"]]) {
    assert.deepEqual([sample.phase,sample.graph.order,sample.graph.eta,sample.graph.points,sample.packetOrders],
      [phase,null,null,[],[]]);
    assert.equal(sample.mode,"follow");
  }
  assert.equal(proof.idle.graph.vehicle,"scout");
  assert.deepEqual(proof.incoming.map(r=>r.vehicle),[first.vehicle]);
  if (latestAtRest) {
    // The driving edition switches from In transit to Latest orders when
    // the last vehicle arrives. The two replies must remain identifiable.
    assert.deepEqual(proof.empty,{rows:0,shown:false,packetOrders:[second.order,first.order]});
    assert.deepEqual(proof.recent.transition,{placeholder:false,recap:true,orders:[first.order,second.order]});
    assert.deepEqual(proof.recent.labels,["Latest orders","QNX · Latest orders","recent","true"]);
    assert.deepEqual(proof.recent.packets.map(p=>p.order),[second.order,first.order]);
    proof.recent.packets.forEach(verifyPacket);
  } else {
    assert.deepEqual(proof.empty,{rows:0,shown:true,packetOrders:[]});
  }
  assert.deepEqual([proof.arrived.phase,proof.arrived.graph.eta,proof.arrived.countdownShown,proof.arrived.graph.vehicle],
    ["awaiting-unload",0,false,second.vehicle]);
  near(proof.arrived.graph.time,second.arrived_at,"completed arrival point");
  for (const narrow of proof.narrow) {
    assert.ok(narrow.foreground && !narrow.insideCamera && narrow.overflow <= 1);
    assert.deepEqual([narrow.count,narrow.mode,narrow.vehicles,narrow.drilldown], [1,"moving",["forklift"],"forklift"]);
  }
  assert.deepEqual(proof.narrow.map(r=>r.width),[390,320]);
  for (const [tag,expected] of [["expanded",[second]],["fleet",orders],["pinned",[first]],["onboard",[second]],["reset",[]]]) {
    const state=proof.console[tag];
    assert.ok(state.open && state.visible);
    assert.deepEqual(state.lines.map(r=>r.order).sort((a,b)=>a-b),expected.map(o=>o.order).sort((a,b)=>a-b));
    for (const r of state.lines) {
      const order=expected.find(o=>o.order===r.order);
      const source=corpus.cases.find(c=>c.seq===order.seq);
      const packet=exchanges.find(w=>w.case===source.case);
      assert.deepEqual([r.vehicle,r.seq,r.mode,r.request,r.reply],[order.vehicle,order.seq,"RECORDED_QNX",packet.request,packet.command]);
      assert.ok(r.visible && r.lineWidth>60 && r.font>=10,"QNX message must be readable in the console");
      assert.deepEqual(r.directions,["Host → QNX","QNX → Host"]);
      if (tag==="fleet") assert.ok(r.onScreen,"Offscreen expanded order "+r.order+": "+JSON.stringify(r.viewport));
    }
  }
  const area=([w,h])=>w*h;
  for(const [small,large] of [["normal","expanded"],["onboard","expandedOnboard"]]) {
    assert.ok(area(proof.plotSize[large]) > area(proof.plotSize[small])*1.25,
      "Expansion should enlarge the "+small+" plot: "+JSON.stringify(proof.plotSize));
  }
  assert.deepEqual(proof.restore,{expanded:false,camera:"map",selected:second.vehicle});
}

function verify(record, latestAtRest=false) {
  assert.equal(record.schema, "loadwise-fleet-cameras/2");
  assert.equal(record.native_routes_sha256, sha(corpusBytes));
  assert.equal(corpus.mode, "QNX");
  assert.deepEqual(record.desktop, [1440,900]);
  assert.deepEqual(record.initial, []);
  assert.deepEqual(record.first, ["forklift"]);
  assert.deepEqual(record.pair.map(f => f.actor.id), ["forklift","forklift-2"]);
  assert.deepEqual(record.completed, []);
  assert.ok(record.orders.length === 2 && record.orders.every(o => Number.isFinite(o.arrived_at)));
  assert.deepEqual(record.orders.map(o => [o.vehicle,o.from,o.to]), [
    ["forklift","packing","shipping"], ["forklift-2","storage","packing"]]);
  assert.deepEqual(record.orders.map(o => o.order), [1,2]);
  assert.ok(record.orders.every(o => o.arrived_at > record.pair[0].time_s));
  for (const [i, o] of record.orders.entries()) {
    const source = corpus.cases.find(c => c.seq === o.seq);
    assert.ok(source, "Missing original native route " + o.seq);
    assert.deepEqual([o.mode,o.run_id,o.decision,o.from,o.to,record.pair[i].actor.kind],
      ["RECORDED_QNX",corpus.run_id,source.decision,source.origin_station,source.destination,source.vehicle]);
    assert.equal(o.decision, "ADMIT");
    assert.equal(record.pair[i].actor.order_id, o.order);
    assert.equal(record.pair[i].actor.seq, o.seq);
    assert.equal(record.pair[i].actor.state, "Moving");
  }
  record.pair.forEach(verifyRig);
  assert.ok(imageDifference(...record.pair) > 4, "Both moving vehicles showed the same scene");
  const [a,b] = record.pair.map(f => f.sample.eye_m);
  assert.ok(Math.hypot(a[0]-b[0],a[1]-b[1]) > 1, "Moving cameras were colocated");
  assert.ok(Math.abs(Math.cos(record.pair[0].sample.heading_rad - record.pair[1].sample.heading_rad)) < .1,
    "The cross-aisle comparison should show the first and second vehicles travelling perpendicular to one another");
  assert.deepEqual(record.pair.map(f => f.time_s), [record.pair[0].time_s,record.pair[0].time_s]);
  verifyRig(record.expanded);
  verifyRig(record.idle);
  verifyRig(record.carrier);
  assert.equal(record.carrier.actor.kind, "carrier");
  assert.equal(record.carrier.actor.state, "Ready");
  assert.equal(record.idle.actor.kind, "scout");
  assert.equal(record.idle.actor.state, "Ready");
  assert.equal(record.expanded.actor.id, record.pair[1].actor.id);
  assert.ok(record.expanded.display[0] > 2*record.pair[1].display[0]);
  assert.ok(record.expanded.display[1] > 2*record.pair[1].display[1]);
  assert.ok(imageDifference(record.expanded, record.idle) > 4);
  const motion = record.motion;
  assert.equal(motion.vehicle, record.pair[0].actor.id);
  assert.ok(motion.time_s < record.pair[0].time_s);
  assert.ok(Math.hypot(...motion.xy_m.map((n,i)=>n-record.pair[0].sample.xy_m[i])) > .025);
  assert.ok(imageDifference(motion, record.pair[0]) > .1, "Scene did not change while vehicle moved");
  assert.equal(record.switches.length, 5);
  assert.deepEqual([...new Set(record.switches)].sort(), record.actor_ids.slice().sort());
  assert.deepEqual(record.focus, {escape:"forklift-2",back:"fleetCameraBrowse"});
  assert.equal(record.shift_before_sha256, record.shift_after_sha256);
  verifyMap(record.map.orbit,"world");
  verifyMap(record.map.plan,"diagram");
  assert.ok(imageDifference(record.map.orbit.tile,record.map.plan.tile) > 5,"The two map projections share one thumbnail");
  assert.ok(record.map.zoom_span_px.after > record.map.zoom_span_px.initial * 1.05);
  assert.ok(record.map.zoom_span_px.restored < record.map.zoom_span_px.after / 1.05);
  assert.match(record.shift_before_sha256, /^[0-9a-f]{64}$/);
  assert.deepEqual(record.phone, {viewport:[390,844],touch_emulated:true,visible:false,visible_previews:0});
  assert.equal(record.wide_touch_visible, false, "A touch-only tablet exposed desktop camera controls");
  verifyTelemetry(record.telemetry,record.orders,latestAtRest);
}

async function verifySaved(directory) {
  const record = JSON.parse(await readFile(join(directory, "browser.json")));
  verify(record);
  assert.equal(record.application_sha256, sha(await readFile(canonical)));
  assert.deepEqual(Object.keys(record.photos).sort(), ["expanded.jpg","moving.jpg","onboard.jpg","previews.jpg"]);
  for (const [name, digest] of Object.entries(record.photos)) {
    const bytes = await readFile(join(directory,name));
    assert.ok(bytes.length > 16000 && bytes[0] === 255 && bytes[1] === 216, "Invalid screen capture " + name);
    assert.equal(sha(bytes), digest);
  }
}

if (python === "--check") {
  await verifySaved(chrome || evidenceDir);
  console.log("PASS saved camera and fullscreen images, map pixels, observed vehicle traces and both registered native QNX exchanges");
  process.exit(0);
}
assert.ok(python && chrome, "PYTHON CHROME [FILE_OR_URL] [OFFLINE_DIR]");
const url = /^https?:\/\//.test(entry) ? new URL(entry) : pathToFileURL(resolve(entry));
assert.ok(url.protocol === "file:" || ["localhost","127.0.0.1","[::1]"].includes(url.hostname) ||
  (url.origin === "https://jeerun.github.io" && url.pathname.startsWith("/loadwise-rover/")));
assert.ok(!output || url.protocol === "file:", "Capture receipts from the standalone file");
// Select the protocol contract from the requested edition, never from what
// the page happened to show. Archived standalone receipts retain the old one.
const latestAtRest = url.protocol!=="file:" && url.searchParams.get("drive")==="curves";
const openingDigest = url.protocol==="file:" ? sha(await readFile(fileURLToPath(url))) : null;
const record = {schema:"loadwise-fleet-cameras/2", desktop:[1440,900], native_routes_sha256:sha(corpusBytes),
  scope:"Browser vehicle kinematics and simulated camera pixels. Dispatch admission uses archived QNX route records.",
  photos:{}};
const screenshots = new Map();

// Execute in the inspected document. Downsample the actual raster into a portable, inspectable receipt.
function pixels(canvas) {
  const small = document.createElement("canvas");
  small.width = 32;
  small.height = 18;
  const ctx = small.getContext("2d", {willReadFrequently:true});
  ctx.drawImage(canvas, 0, 0, small.width, small.height);
  const {data} = ctx.getImageData(0, 0, small.width, small.height);
  const rgb = [];
  let opaque = true;
  for (let i = 0; i < data.length; i += 4) {
    rgb.push(data[i],data[i+1],data[i+2]);
    if (data[i+3] !== 255) opaque = false;
  }
  const box = canvas.getBoundingClientRect();
  return {width:canvas.width, height:canvas.height, display:[box.width,box.height],
    displayed:canvas.checkVisibility({visibilityProperty:true}), opaque, rgb:btoa(String.fromCharCode(...rgb))};
}

function readFrame(selector, samplePixels) {
  const canvas = document.querySelector(selector);
  if (canvas?.dataset.cameraStatus !== "ready") return null;
  const sample = JSON.parse(canvas.dataset.cameraSample), fleet = squareFleetInspection();
  const actor = fleet.vehicles.find(v => v.id === canvas.dataset.cameraVehicle);
  return {sample, actor:{id:actor.id, kind:actor.kind, state:actor.state, xy:actor.xy,
    heading_rad:actor.heading_rad, order_id:actor.order_id, seq:actor.seq},
    time_s:fleet.time_s, ...samplePixels(canvas)};
}

function mapPose() {
  const scene = squareInspection(), fleet = squareFleetInspection();
  return {mode:scene.mode, department:scene.department, camera:scene.camera, quaternion:scene.cameraQuaternion,
    projection:scene.orthographic, corners:scene.world_corners.map(c=>c.screen), selected:fleet.selected,
    orders:fleet.history.map(h=>[h.order,h.vehicle,h.to,h.seq])};
}

function referenceMap(sourceId, samplePixels) {
  const source = document.getElementById(sourceId), tile = document.getElementById("fleetCameraMapPreview");
  const ref = document.createElement("canvas");
  ref.width = tile.width;
  ref.height = tile.height;
  const ctx = ref.getContext("2d",{alpha:false});
  ctx.fillStyle = "#31453d";
  ctx.fillRect(0,0,ref.width,ref.height);
  const scale = Math.min(ref.width/source.width,ref.height/source.height);
  const w = Math.round(source.width*scale), h = Math.round(source.height*scale);
  const dest = [Math.floor((ref.width-w)/2),Math.floor((ref.height-h)/2),w,h];
  ctx.drawImage(source,...dest);
  return {source_size:[source.width,source.height],reference:{...samplePixels(ref),dest}};
}

function readMapTile(samplePixels) {
  const button = document.getElementById("fleetCameraBack"), tile = button.querySelector("canvas");
  if (tile?.dataset.mapStatus !== "ready") return null;
  const caption = button.querySelector(".cameraMapCaption");
  const luminance = rgbValues => {
    const rgb = rgbValues.map(v=>v/255).map(v=>v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4);
    return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2];
  };
  const style = getComputedStyle(caption);
  const fg = style.color.match(/[\d.]+/g).map(Number);
  const bg = style.backgroundColor.match(/[\d.]+/g).map(Number);
  const alpha = bg[3] ?? 1;
  // This light caption sits above a moving image. Test its translucent backplate on pure white.
  const a = luminance(fg.slice(0,3)), b = luminance(bg.slice(0,3).map(v=>v*alpha+255*(1-alpha)));
  const {width,height} = button.getBoundingClientRect();
  return {tile:samplePixels(tile), sample:JSON.parse(tile.dataset.mapSample), name:button.getAttribute("aria-label"),
    caption:caption.innerText.trim(), contrast:(Math.max(a,b)+.05)/(Math.min(a,b)+.05),button_box:[width,height]};
}

// Read the SVG and text the operator sees. The oracle reconstructs times and
// values from these vertices and the separate order arrival and native packet.
function readTelemetry() {
  const m=document.getElementById("motionMonitor"), d=m.dataset, fleet=squareFleetInspection();
  const num = n => n == null || n === "" ? null : Number(n);
  const trace = (el, plot, label) => {
    const data=el.dataset, line=el.querySelector(plot+" polyline");
    return {vehicle:data.vehicle,order:num(data.order),time:num(data.time),eta:num(data.eta),
      scale:num(data.scaleS),start:num(data.windowStart),points:Array.from(line.points,p=>[Number(p.x.toFixed(2)),Number(p.y.toFixed(2))]),
      label:el.querySelector(label).textContent.trim()};
  };
  const rows=Array.from(d.mode==="moving" ? m.querySelectorAll("button.motionFleetRow") : [],r=>({
    ...trace(r,".motionFleetPlot",".motionFleetEta"),seq:num(r.dataset.seq),run:r.dataset.run,
    decision:r.dataset.decision,qnx:r.querySelector(".motionFleetReply").textContent.trim()}));
  return {mode:d.mode,context:d.context,camera:document.getElementById("fleetCameras").dataset.vehicle||"",
    selected:fleet.selected,count:document.querySelectorAll("#motionMonitor").length,
    insideCamera:!!m.closest("#fleetCameraMonitor"),paused:d.paused==="true",phase:d.phase,
    graph:d.mode==="moving" ? null : trace(m,".motionPlot",".motionReadout"),rows,
    empty:m.querySelector(".motionFleetEmpty").checkVisibility({visibilityProperty:true}),
    countdownShown:m.querySelector(".motionReadout").checkVisibility({visibilityProperty:true}),
    packetOrders:Array.from(m.querySelectorAll(".commandFeedEntry"),li=>Number(li.dataset.order))};
}

await withBrowser(python, chrome, async ({cdp, evaluate, info, exceptions, onEvent}) => {
  const browserErrors=new Set();
  onEvent("Runtime.exceptionThrown", event=>{
    const details=event.exceptionDetails;
    browserErrors.add(details.exception?.description || details.text);
  });
  record.browser = info.product;
  const js = (fn, ...args) => evaluate("(" + fn + ")(" + args.map(arg=>JSON.stringify(arg)).join(",") + ")");
  const panel = "#fleetCameras", drawer = "#fleetCameraView", browse = "#fleetCameraBrowse";
  const tile = id => "[data-camera-preview='" + id + "']";
  const switcher = id => "[data-camera-switch='" + id + "']";
  const expanded = "#fleetCameraPicture";
  const previews = () => evaluate("Array.from(document.querySelectorAll('#fleetCameraPreviews [data-camera-preview]'), e=>e.dataset.cameraPreview).sort()");
  const focused = () => evaluate("document.activeElement.dataset.cameraPreview || document.activeElement.id");
  const shiftDigest = async () => sha(await evaluate("JSON.stringify(squareFleetInspection())"));
  const withPixels = (fn, ...args) => evaluate("(" + fn + ")(" + [...args.map(arg=>JSON.stringify(arg)), "(" + pixels + ")"].join(",") + ")");
  const read = selector => withPixels(readFrame,selector);
  const pose = () => js(mapPose);
  const telemetry = () => js(readTelemetry);
  const settle = () => evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))");
  const span = p => Math.hypot(...p.corners[0].map((x,i)=>x-p.corners[1][i]));
  async function setup(width, height, touch) {
    await cdp("Emulation.setDeviceMetricsOverride", {width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled:touch});
    await cdp("Page.navigate", {url:url.href});
    await until(() => evaluate("!!window.squareFleetInspection && !deliverySend.disabled && !document.querySelector('[data-loadwise-intro]') && document.querySelector('#fleetCameras')?.dataset.ready === 'true'").catch(()=>false),
      "fleet dispatch map and camera controls");
  }
  async function press(selector) {
    let last;
    const p = await until(async()=>{
      last=await js(sel => {
      const el = document.querySelector(sel);
      if (!el) return {usable:false,missing:true};
      el.scrollIntoView({block:"center",behavior:"instant"});
      const box = el.getBoundingClientRect(), x = box.left + box.width/2, y = box.top + box.height/2;
      const hit = document.elementFromPoint(x,y);
      return {x,y,usable:!el.disabled && el.contains(hit),hit:hit?.id || hit?.className,width:box.width,height:box.height,
        parent:el.parentElement.getBoundingClientRect().toJSON(),scroll:el.parentElement.scrollHeight,display:getComputedStyle(el).display};
      },selector);
      return last.usable && last;
    },"an unobscured pointer target "+selector,2800).catch(async error=>{
      if(output?.startsWith("build/")) {
        await mkdir(output,{recursive:true});
        await writeFile(join(output,"obstruction.jpg"),Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64"));
      }
      throw Error(error.message+" "+JSON.stringify(last));
    });
    if (await evaluate("navigator.maxTouchPoints>0")) {
      await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x:p.x,y:p.y}]});
      await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    } else {
      for (const type of ["mousePressed","mouseReleased"]) {
        await cdp("Input.dispatchMouseEvent", {type,x:p.x,y:p.y,button:"left",clickCount:1});
      }
    }
  }
  async function choose(id, value) {
    await js((id, value) => {
      const control = document.getElementById(id);
      if (!Array.from(control.options).some(o=>o.value===value && !o.disabled)) throw Error("Missing option " + value);
      control.value = value;
      control.dispatchEvent(new Event("change",{bubbles:true}));
    },id,value);
  }
  async function frame(selector, vehicle, frozen = false) {
    return until(async () => {
      const f = await read(selector);
      return f?.sample.vehicle === vehicle && f.displayed && (!frozen || Math.abs(f.sample.elapsed_s - f.time_s) < 1e-6) && f;
    }, (frozen ? "paused " : "moving ") + vehicle + " scene frame", 40000);
  }
  async function shot(name) {
    if (!output) return;
    const selectors = name === "previews.jpg" ? [tile("forklift"),tile("forklift-2")] :
      name === "expanded.jpg" ? ["#mapSizeToggle","#fleetWireConsole > summary"] : ["#fleetCameraBack",switcher("forklift-2")];
    for (const selector of selectors) {
      const visible = await js(sel => {
        const el = document.querySelector(sel), r = el.getBoundingClientRect();
        return r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth &&
          el.contains(document.elementFromPoint(r.left + r.width/2,r.top + r.height/2));
      },selector);
      assert.ok(visible, selector + " is obscured in " + name);
    }
    const data = await cdp("Page.captureScreenshot", {format:"jpeg",quality:92});
    const bytes = Buffer.from(data.data, "base64");
    screenshots.set(name,bytes);
    record.photos[name] = sha(bytes);
    // Build-directory previews help diagnose layout regressions before a receipt is registered.
    if (output.startsWith("build/")) {
      await mkdir(output,{recursive:true});
      await writeFile(join(output,name),bytes);
    }
  }
  const intoMap = () => evaluate("document.getElementById('map').scrollIntoView({block:'center',behavior:'instant'})");
  const t = record.telemetry = {wire_sha256:sha(wireBytes),vehiclePackets:[],fleetPackets:[],narrow:[],console:{},plotSize:{}};
  const observed = (id, mode, context) => until(async () => {
    const s=await telemetry();
    return s.mode===mode && s.context===context && (mode==="moving" || s.graph.vehicle===id) && s;
  },"monitor "+mode+" "+context+" "+id,12000);
  async function source(value) {
    await choose("motionSource",value);
    assert.equal(await evaluate("document.getElementById('motionSource').value"),value);
  }
  const history="#motionMonitor .commandFeedHistory";
  async function toggleHistory(open) {
    if ((await js(sel=>document.querySelector(sel).open,history))!==open) await press(history+" > summary");
  }
  async function packet(order) {
    const li=history+" .commandFeedEntry[data-order='"+order+"']";
    await toggleHistory(true);
    await until(()=>js(sel=>!!document.querySelector(sel),li),"job-specific QNX packet "+order);
    if (!(await js(sel=>document.querySelector(sel).open,li+" .nativeExchange"))) await press(li+" .nativeExchange > summary");
    const result=await until(()=>js(sel=>{
      const row=document.querySelector(sel), d=row.dataset;
      const request=row.querySelector("pre[data-wire=request]"), reply=row.querySelector("pre[data-wire=reply]");
      if(!request?.checkVisibility() || !reply?.checkVisibility()) return false;
      return {vehicle:d.vehicle,order:Number(d.order),seq:Number(d.seq),authority:d.authority,
        run:row.querySelector(".commandFeedRun").textContent,reason:row.querySelector(".commandFeedCode").textContent,
        request:request.textContent,reply:reply.textContent};
    },li),"visible request and reply for order "+order);
    await press(li+" .nativeExchange > summary");
    await toggleHistory(false);
    return result;
  }
  const plotSize=()=>js(()=>{const {width,height}=document.querySelector("#motionMonitor .motionPlot").getBoundingClientRect();return [width,height];});
  async function directOrders(ids) {
    let last;
    return until(async()=>{
      const data=await js(()=>{
        const panel=document.getElementById("fleetWireConsole");
        const visible=el=>!!el?.checkVisibility({visibilityProperty:true});
        const onScreen=el=>{
          if (!el) return [0,0];
          const bounds=el.getBoundingClientRect();
          let top=Math.max(0,bounds.top), bottom=Math.min(innerHeight,bounds.bottom);
          let left=Math.max(0,bounds.left), right=Math.min(innerWidth,bounds.right);
          for(let p=el.parentElement;p;p=p.parentElement){
            const r=p.getBoundingClientRect(),style=getComputedStyle(p);
            if (["auto","hidden","scroll","clip"].includes(style.overflowY)) {top=Math.max(top,r.top);bottom=Math.min(bottom,r.bottom);}
            if (["auto","hidden","scroll","clip"].includes(style.overflowX)) {left=Math.max(left,r.left);right=Math.min(right,r.right);}
          }
          return [Math.max(0,right-left),Math.max(0,bottom-top)];
        };
        const lines=Array.from(panel.querySelectorAll(".wireEntries > .wireEntry"),row=>{
          const request=row.querySelector(".wireLine code[data-wire=request]"),reply=row.querySelector(".wireLine code[data-wire=reply]");
          const viewport=[onScreen(request),onScreen(reply)];
          return {vehicle:row.dataset.vehicle,order:Number(row.dataset.order),seq:Number(row.dataset.seq),mode:row.dataset.mode,
            request:request?.textContent,reply:reply?.textContent,visible:visible(request)&&visible(reply),lineWidth:request?.getBoundingClientRect().width,
            font:request ? parseFloat(getComputedStyle(request).fontSize):0,viewport,onScreen:viewport.every(([w,h])=>w>=60&&h>=10),
            directions:Array.from(row.querySelectorAll(".wireDirection"),label=>label.textContent.trim())};
        });
        return {visible:visible(panel),open:panel.open,lines};
      });
      last=data;
      return data.visible && data.open && data.lines.length===ids.length && data.lines.every(line=>line.visible && ids.includes(line.order)) && data;
    },"visible wire console for orders "+ids.join(", "),15000).catch(async error=>{
      const state=await js(()=>({source:document.getElementById("motionSource").value,monitor:document.getElementById("motionMonitor").dataset.mode,
        statuses:Array.from(document.querySelectorAll(".wireEntry"),node=>node.innerText.slice(0,150)),
        moving:squareFleetInspection().vehicles.filter(v=>v.state==="Moving").map(v=>[v.id,v.order_id,v.seq])}));
      throw Error(error.message+" "+JSON.stringify({last,state,errors:[...browserErrors].slice(-2)}));
    });
  }
  async function escape() {
    for(const type of ["rawKeyDown","keyUp"]) await cdp("Input.dispatchKeyEvent",{type,key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
  }
  await setup(1440,900,false);
  await intoMap();
  assert.equal(await js(sel=>document.querySelector(sel).checkVisibility(),browse), true);
  record.initial = await previews();
  assert.deepEqual(record.initial,[]);
  await press("#deliverySend");
  await intoMap();
  const initial = await frame(tile("forklift") + " canvas","forklift");
  record.first = await previews();
  assert.deepEqual(record.first,["forklift"]);
  record.motion = {vehicle:initial.sample.vehicle, time_s:initial.sample.elapsed_s, xy_m:initial.sample.xy_m,
    rgb:initial.rgb, width:initial.width, height:initial.height, opaque:initial.opaque};
  await choose("deliveryTo","packing");
  await press("#deliverySend");
  await intoMap();
  await frame(tile("forklift-2") + " canvas","forklift-2");
  assert.deepEqual(await previews(),["forklift","forklift-2"]);
  // Let the storage forklift turn into the transfer aisle. Capture both lenses when
  // one sees along the aisle and the other across it, while both orders are still in motion.
  await until(()=>evaluate("(() => { const vehicles=squareFleetInspection().vehicles; const a=vehicles.find(v=>v.id==='forklift'), b=vehicles.find(v=>v.id==='forklift-2'); return a.state==='Moving' && b.state==='Moving' && Math.cos(b.heading_rad)>.99 && Math.abs(Math.cos(a.heading_rad-b.heading_rad))<.1 && b.xy[0]>39; })()"),
    "two independently travelling forklifts facing different aisle directions");
  await press("#fleetPause");
  await intoMap();
  await until(()=>evaluate("squareFleetInspection().paused"),"paused shift");
  record.pair = [];
  for (const id of ["forklift","forklift-2"]) {
    record.pair.push(await frame(tile(id) + " canvas",id,true));
  }
  await shot("previews.jpg");
  t.map = await observed("forklift-2","follow","map");
  t.plotSize.normal=await plotSize();
  await press("#mapSizeToggle");
  t.console.expanded=await directOrders([2]);
  t.plotSize.expanded=await plotSize();
  await source("moving");
  t.console.fleet=await directOrders([1,2]);
  await shot("expanded.jpg");
  await source("forklift");
  t.console.pinned=await directOrders([1]);
  await source("follow");
  await press(tile("forklift-2"));
  await frame(expanded,"forklift-2",true);
  await observed("forklift-2","follow","camera");
  t.plotSize.expandedOnboard=await plotSize();
  await press("#fleetCameraRestore");
  t.restore=await until(()=>evaluate("(() => { const expanded=mapSizeToggle.getAttribute('aria-expanded')==='true',camera=fleetCameras.dataset.view;return !expanded && camera==='map' && {expanded,camera,selected:squareFleetInspection().selected};})()"),"return from expanded front camera");
  await press("#mapSizeToggle");
  await directOrders([2]);
  await evaluate("document.getElementById('world').focus({preventScroll:true})");
  await escape();
  await until(()=>evaluate("mapSizeToggle.getAttribute('aria-expanded')==='false'"),"Escape restores expanded map");
  record.shift_before_sha256 = await shiftDigest();
  record.actor_ids = await evaluate("squareFleetInspection().vehicles.map(v=>v.id)");
  record.map = {orbit:{before:await pose(), ...await withPixels(referenceMap,"world")}};
  await press(tile("forklift-2"));
  record.expanded = await frame(expanded,"forklift-2",true);
  await intoMap();
  Object.assign(record.map.orbit,await until(()=>withPixels(readMapTile),"current 3D map miniature"));
  assert.equal(await js(sel=>document.querySelector(sel).dataset.view,panel),"camera");
  assert.ok(await js(sel=>document.querySelector(sel).checkVisibility(),drawer));
  assert.equal(await focused(),"fleetCameraBack");
  t.onboard = await observed("forklift-2","follow","camera");
  t.plotSize.onboard=await plotSize();
  t.console.onboard=await directOrders([2]);
  await shot("onboard.jpg");
  record.switches = await evaluate("Array.from(document.querySelectorAll('#fleetCameraVehicles [data-camera-switch]'), el=>el.dataset.cameraSwitch)");
  t.vehiclePackets.push(await packet(2));
  await press(switcher("forklift"));
  t.other = await observed("forklift","follow","camera");
  t.vehiclePackets.push(await packet(1));
  await source("forklift-2");
  await press(switcher("scout"));
  record.idle = await frame(expanded,"scout",true);
  t.pinned = await observed("forklift-2","vehicle","camera");
  await source("follow");
  t.idle = await observed("scout","follow","camera");
  assert.equal(await js(sel=>document.querySelector(sel).getAttribute("aria-pressed"),switcher("scout")),"true");
  assert.equal(await js(sel=>document.querySelector(sel).getAttribute("aria-pressed"),switcher("forklift-2")),"false");
  assert.equal(await js(sel=>document.querySelector(sel).dataset.vehicle,panel),"scout");
  await press(switcher("forklift-2"));
  await frame(expanded,"forklift-2",true);
  await source("moving");
  await observed(null,"moving","camera");
  t.all = await until(async()=>{const s=await telemetry();return s.rows.length===2 && s.rows.every(r=>r.points.length>=2) && s;},
    "both preexisting vehicle histories on paused overview",12000);
  await intoMap();
  await shot("moving.jpg");
  for (const order of [1,2]) t.fleetPackets.push(await packet(order));
  t.afterPause=(await telemetry()).rows;
  await press("button.motionFleetRow[data-vehicle='forklift']");
  t.chosen=await observed("forklift","vehicle","camera");
  await source("follow");
  await press(switcher("carrier"));
  record.carrier = await frame(expanded,"carrier",true);
  // Native keyboard dismissal must return control to the originating tile, even after switching vehicles.
  for (const type of ["rawKeyDown","keyUp"]) {
    await cdp("Input.dispatchKeyEvent",{type,key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
  }
  record.focus = {escape:await focused()};
  record.map.orbit.after = await pose();
  t.returned=await observed("forklift-2","follow","map");
  assert.equal(await js(sel=>document.querySelector(sel).dataset.view,panel),"map");
  await press(browse);
  const selected = await evaluate("squareFleetInspection().selected");
  await frame(expanded,selected,true);
  await press("#fleetCameraBack");
  record.focus.back = await focused();
  record.shift_after_sha256 = await shiftDigest();
  assert.equal(record.shift_before_sha256, record.shift_after_sha256, "Inspecting cameras changed the dispatch model");
  // A zoomed 2D map must also return as it was. A fixed beauty shot cannot match both source canvases.
  await press("button[data-mode='plan']");
  await settle();
  const initialSpan = span(await pose());
  await press("#mapZoomIn");
  await settle();
  const planPose = await pose();
  record.map.plan = {before:planPose,...await withPixels(referenceMap,"diagram")};
  await press(browse);
  await frame(expanded,selected,true);
  Object.assign(record.map.plan,await until(()=>withPixels(readMapTile),"current 2D map miniature"));
  await press("#fleetCameraBack");
  await settle();
  record.map.plan.after = await pose();
  await press("#mapZoomOut");
  await settle();
  record.map.zoom_span_px = {initial:initialSpan,after:span(planPose),restored:span(await pose())};
  await press("button[data-mode='orbit']");
  await source("moving");
  // Inspect the very first switch to Latest orders. Waiting for a later
  // poll could miss a blank panel that shifts the QNX buttons under a click.
  const transition = latestAtRest && js(() => new Promise(resolve => {
    const monitor = document.getElementById("motionMonitor");
    const observer = new MutationObserver(() => {
      if (monitor.dataset.recent !== "true") return;
      observer.disconnect();
      clearTimeout(timer);
      const visible = el=>el.checkVisibility({visibilityProperty:true});
      resolve({
        placeholder:visible(monitor.querySelector(".motionFleetEmpty")),
        recap:visible(monitor.querySelector(".shiftRecap")),
        orders:Array.from(monitor.querySelectorAll(".srBrief button")).filter(visible).map(r=>Number(r.dataset.order))
      });
    });
    const timer=setTimeout(()=>{observer.disconnect();resolve(null);},30000);
    observer.observe(monitor,{attributes:true,attributeFilter:["data-recent"]});
  }));
  await choose("fleetRate","4");
  await press("#fleetPause");
  await intoMap();
  t.incoming=await until(async()=>{
    const s=await telemetry();
    return s.rows.length===1 && s.rows[0].vehicle==="forklift" && s.rows;
  },"arrival retires only the completed vehicle from the overview");
  await until(()=>evaluate("squareFleetInspection().history.length === 2 && squareFleetInspection().history.every(o=>Number.isFinite(o.arrived_at))"),
    "both independently admitted actors to arrive");
  await until(async () => (await previews()).length === 0,"moving thumbnails to retire on arrival");
  record.completed = await previews();
  record.orders = await evaluate("squareFleetInspection().history.map(({order,vehicle,from,to,mode,run_id,decision,seq,arrived_at})=>({order,vehicle,from,to,mode,run_id,decision,seq,arrived_at}))");
  const arrival = await transition;
  if (latestAtRest) assert.deepEqual(arrival,{placeholder:false,recap:true,orders:[1,2]},
    "Render both results with the first Latest orders update");
  const empty=await until(async()=>{
    const s=await telemetry();
    return (latestAtRest ? !s.empty && s.packetOrders.length===2 : s.empty) && s.rows.length===0 && s;
  },"stationary fleet overview");
  t.empty={rows:empty.rows.length,shown:empty.empty,packetOrders:empty.packetOrders};
  if (latestAtRest) {
    const labels=await js(()=>{
      const monitor=document.getElementById("motionMonitor");
      return [monitor.querySelector("#motionSource").selectedOptions[0].text,
        monitor.querySelector(".commandFeedTitle").textContent,
        monitor.querySelector(".fleetCommandFeed").dataset.context,monitor.dataset.recent];
    });
    assert.deepEqual(empty.packetOrders,[2,1]);
    t.recent={labels,transition:arrival,packets:[await packet(2),await packet(1)]};
  }
  await source("forklift-2");
  t.arrived=await observed("forklift-2","vehicle","map");
  await press("#fleetReset");
  t.reset=await until(async()=>{const s=await telemetry();return s.mode==="follow" && s.phase==="idle" && !s.packetOrders.length && s;},"cleared shift and source");
  await press("#mapSizeToggle");
  t.console.reset=await directOrders([]);
  await setup(390,844,true);
  await press("#deliverySend");
  await until(()=>evaluate("squareFleetInspection().vehicles.some(v=>v.state==='Moving')"),"moving order on touch viewport");
  record.phone = await evaluate("({viewport:[innerWidth,innerHeight],touch_emulated:navigator.maxTouchPoints>0,visible:document.getElementById('fleetCameras').checkVisibility(),visible_previews:Array.from(document.querySelectorAll('[data-camera-preview]')).filter(e=>e.checkVisibility()).length})");
  await press("#fleetPause");
  for (const width of [390,320]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height:844,deviceScaleFactor:1,mobile:true});
    await source("moving");
    const s=await until(async()=>{const v=await telemetry();return v.mode==="moving" && v.rows.length===1 && v;},"touch overview at "+width);
    const layout=await evaluate("({width:innerWidth,foreground:document.getElementById('map').previousElementSibling===document.getElementById('motionMonitor'),overflow:document.documentElement.scrollWidth-innerWidth})");
    await press("button.motionFleetRow[data-vehicle='forklift']");
    const pinned=await observed("forklift","vehicle","map");
    t.narrow.push({...layout,insideCamera:s.insideCamera,count:s.count,mode:s.mode,vehicles:s.rows.map(r=>r.vehicle),drilldown:pinned.graph.vehicle});
  }
  await cdp("Emulation.setDeviceMetricsOverride", {width:1280,height:800,deviceScaleFactor:1,mobile:true});
  await until(()=>evaluate("innerWidth>=1080 && !matchMedia('(any-hover:hover)').matches"),"wide touch-only viewport");
  record.wide_touch_visible = await js(sel=>document.querySelector(sel).checkVisibility(),panel);
  assert.deepEqual(exceptions,[], "Uncaught browser errors");
}, [], "operator_ui/server.py");

verify(record,latestAtRest);
if (output) {
  const application = await readFile(fileURLToPath(url));
  assert.equal(sha(application),openingDigest,"The local application changed during the camera check");
  assert.equal(sha(application),sha(await readFile(canonical)),"Cannot register photos for a different build");
  record.application_sha256 = sha(application);
  await mkdir(output,{recursive:true});
  for (const [name,bytes] of screenshots) await writeFile(join(output,name),bytes);
  await writeFile(join(output,"browser.json"),JSON.stringify(record,null,2) + "\n");
  await verifySaved(output);
}
console.log("PASS camera dock 0 → 1 → 2 → 0, map thumbnail, independent ETA histories, exact QNX requests and replies, fullscreen controls, and 390/320 px touch layouts");
