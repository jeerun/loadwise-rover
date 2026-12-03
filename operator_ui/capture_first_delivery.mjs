// Film one ordinary delivery from the published operator page. Run from the repo root.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {createHash} from "node:crypto";
import {once} from "node:events";
import {mkdir, mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
import {setTimeout as sleep} from "node:timers/promises";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, ffmpeg, destination] = process.argv.slice(2);
assert.ok(python && chrome && ffmpeg && destination,
  "Usage: node operator_ui/capture_first_delivery.mjs PYTHON CHROME FFMPEG OUTPUT_DIR");
const directory = resolve(destination);
const page = "submission/Fleet-Orders.html";
const application = {file:page, revision:"80e1b4401ac567ef33ff25084e232195e12fc929",
  sha256:"9c05b1c744a25503022dee9ff244c2a3d975e270ab3fe7b74ee8bd1ee7a4ea55"};
const digest = data => createHash("sha256").update(data).digest("hex");
assert.equal(digest(await readFile(page)), application.sha256, "Select the registered operator edition");
const wirePath = "results/endurance-v2/square-dispatch/wire.json.gz";
const wireBytes = await readFile(wirePath);
const journal = JSON.parse(gunzipSync(wireBytes));
const width = 1440, height = 900, fps = 30;
const receipt = {schema:"loadwise-first-delivery-film/1", application, browser_viewport:[width,height],
  scope:"One uncut desktop browser delivery with a recorded QNX route admission. Simulation time and movie time are separate clocks.",
  clock_rate:1, events:[]};
await mkdir(directory, {recursive:true});

// Resample actual compositor timestamps at the encoder clock. A slow browser
// holds its last frame. The whole interval stays on the same wall-time scale.
async function encode(frames, filename) {
  const first = frames[0].time;
  const duration = frames.at(-1).time - first + 1 / fps;
  assert.ok(duration > 40 && duration < 85, "Unexpected full delivery duration: " + duration);
  const proc = spawn(ffmpeg, ["-y","-v","error","-f","image2pipe","-vcodec","mjpeg","-framerate",String(fps),"-i","pipe:0",
    "-an","-c:v","libx264","-preset","fast","-threads","4","-crf","19","-pix_fmt","yuv420p","-movflags","+faststart",filename],
    {stdio:["pipe","ignore","inherit"],windowsHide:true});
  const closed = once(proc,"close");
  const used = new Set(), count = Math.ceil(duration * fps);
  let index = 0;
  for (let i = 0; i < count; i++) {
    while (index + 1 < frames.length && frames[index+1].time - first <= i / fps) index++;
    used.add(index);
    if (!proc.stdin.write(frames[index].bytes)) await once(proc.stdin,"drain");
  }
  proc.stdin.end();
  assert.equal((await closed)[0], 0, "FFmpeg failed");
  const bytes = await readFile(filename);
  assert.ok(bytes.length < 25 * 1024 ** 2);
  return {file:"first-delivery.mp4", sha256:digest(bytes), bytes:bytes.length, codec:"H.264", fps, frames:count,
    duration_s:count/fps, observed_compositor_s:duration, captured_compositor_frames:frames.length,
    distinct_compositor_frames_used:used.size, width, height};
}

const frames = [], captions = [];
await withBrowser(python, chrome, async ({cdp, evaluate, onEvent, info, exceptions}) => {
  receipt.browser = info.product;
  const js = (fn, ...args) => evaluate("(" + fn.toString() + ")(" + args.map(arg => JSON.stringify(arg)).join(",") + ")");
  async function press(selector) {
    const point = await until(() => js(sel => {
      const node = document.querySelector(sel);
      if (!node || node.disabled || node.closest("[inert]") || !node.checkVisibility()) return false;
      node.scrollIntoView({block:"nearest",behavior:"instant"});
      const box = node.getBoundingClientRect(), x = box.x + box.width/2, y = box.y + box.height/2;
      return node.contains(document.elementFromPoint(x,y)) && {x,y};
    }, selector), "Reachable control " + selector, 5000);
    await cdp("Input.dispatchMouseEvent", {type:"mouseMoved", ...point});
    for (const type of ["mousePressed","mouseReleased"]) {
      await cdp("Input.dispatchMouseEvent", {type, ...point, button:"left",clickCount:1});
    }
  }
  async function mark(id, caption, selector) {
    const state = await js(() => {
      const fleet = squareFleetInspection(), row = fleet.history[0], truck = fleet.vehicles.find(v=>v.id==="forklift");
      const dock = document.getElementById("fleetCameras"), canvas = document.getElementById("fleetCameraPicture");
      const front = dock.dataset.view === "camera" ? JSON.parse(canvas.dataset.cameraSample) : null;
      return {clock: (performance.timeOrigin + performance.now()) / 1000, sim_s:fleet.time_s,
        rate:fleet.rate, paused:fleet.paused, state:truck.state, xy_m:truck.xy, order:row?.order ?? null,
        view:dock.dataset.view, ...(front ? {camera_sample:front} : {})};
    });
    assert.equal(state.rate,1); assert.equal(state.paused,false);
    const {clock,...sample} = state;
    const video_s = id === "ready" ? 0 : Math.round((clock - frames[0].time)*1000)/1000;
    receipt.events.push({id,video_s,...sample,...(selector ? {selector} : {})});
    captions.push({id,video_s,caption});
    console.log(id, video_s.toFixed(2), state.state);
  }
  await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:pathToFileURL(resolve(page)).href});
  await until(()=>evaluate("!!window.squareFleetInspection && !deliverySend.disabled && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),"Operator desk ready");
  await js(()=>{
    const selectors=["#deliverySend","#mapSizeToggle","#fleetCameraPreviews [data-camera-preview='forklift']",
      "#fleetCameraBack","#fleetMapHandoffs button[data-handoff-order='1']","#saveShiftLog"];
    window.firstDeliveryInputs=[];
    document.addEventListener("click",event=>{
      const control=selectors.find(s=>event.target.closest(s));
      if(control) window.firstDeliveryInputs.push({control,trusted:event.isTrusted,sim_s:squareFleetInspection().time_s});
    },true);
  });
  const downloaded = await mkdtemp(join(tmpdir(),"loadwise-first-delivery-"));
  try {
    await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:downloaded});
    const unsubscribe = onEvent("Page.screencastFrame", frame => {
      cdp("Page.screencastFrameAck",{sessionId:frame.sessionId}).catch(()=>{});
      frames.push({time:frame.metadata.timestamp,bytes:Buffer.from(frame.data,"base64")});
    });
    await cdp("Page.startScreencast",{format:"jpeg",quality:84,maxWidth:width,maxHeight:height,everyNthFrame:2});
    await until(()=>frames.length>0,"First recorded compositor frame");
    await mark("ready","Move one 33 kg pallet from Packing D to Shipping F.");
    await sleep(2200);
    await press("#deliverySend");
    await mark("dispatch","Send delivery assigns Forklift 01 to the pallet.","#deliverySend");
    await sleep(2100);
    await press("#mapSizeToggle");
    const displayed = await until(()=>js(()=>{
      const entry = document.querySelector("#fleetWireConsole [data-order='1'][data-seq='99']");
      const request = entry?.querySelector("[data-wire=request]"), reply = entry?.querySelector("[data-wire=reply]");
      return reply?.checkVisibility() && {request:request.textContent,reply:reply.textContent};
    }),"Native request and reply on screen");
    assert.equal(displayed.request,journal[98].request); assert.equal(displayed.reply,journal[98].command);
    receipt.wire={...displayed,source:wirePath,sha256:digest(wireBytes),sequence:99};
    await mark("admitted","Recorded QNX reply #99 admits the route. The browser executes the delivery.","#fleetWireConsole");
    await sleep(5200);
    const tile = "#fleetCameraPreviews [data-camera-preview='forklift']";
    await press(tile);
    await until(()=>evaluate("fleetCameraPicture.dataset.cameraStatus === 'ready' && JSON.parse(fleetCameraPicture.dataset.cameraSample).vehicle === 'forklift'"),"Forklift 01 lens");
    await mark("onboard","Forklift 01 carries the pallet. Its front camera and ETA follow the same vehicle.",tile);
    await sleep(11000);
    await press("#fleetCameraBack");
    await mark("map","Back on the map, FL1 is heading toward Shipping F. The order is still in progress.","#fleetCameraBack");
    await until(()=>evaluate("squareFleetInspection().history[0]?.arrived_at != null"),"Forklift reaches Shipping F",60000);
    const place = "#fleetMapHandoffs button[data-handoff-order='1'][data-handoff-vehicle='forklift']";
    if (!await js(sel=>document.querySelector(sel)?.checkVisibility(),place)) await press("#fleetMapHandoffs > summary");
    await until(()=>js(sel=>{const b=document.querySelector(sel);return b && !b.disabled && b.checkVisibility();}, place),"Receiver ready");
    await mark("arrived","The truck has arrived. The pallet stays aboard until the operator confirms placement.",place);
    await sleep(3000);
    await press(place);
    await mark("place","Place pallet sets the load down at Shipping F.",place);
    await until(()=>evaluate("squareFleetInspection().history[0]?.placed_at != null"),"Placement completed");
    await mark("placed","Placement complete. Shipping F now holds this pallet.");
    await sleep(1600);
    await press("#mapSizeToggle");
    const placed = await until(()=>js(()=>document.getElementById("shiftPlaced").textContent === "1" &&
      document.getElementById("tripPhase").textContent === "Placed"),"Completed task in dispatch desk");
    assert.ok(placed);
    await sleep(2300);
    await press("#deliveryAdvanced > summary");
    await press("#saveShiftLog");
    const logBytes = await until(()=>readFile(join(downloaded,"loadwise-shift-log.json")).catch(e=>{
      if (e.code === "ENOENT") return false; throw e;
    }),"Saved shift log");
    const log=JSON.parse(logBytes);
    assert.equal(log.orders.length,1);
    receipt.order=log.orders[0];
    receipt.station_inventory=log.station_inventory;
    receipt.shift_log_sha256=digest(logBytes);
    receipt.inputs=await js(()=>window.firstDeliveryInputs);
    assert.ok(receipt.inputs.length>=6 && receipt.inputs.every(input=>input.trusted));
    await writeFile(join(directory,"shift-log.json"),logBytes);
    assert.deepEqual([receipt.order.order,receipt.order.from,receipt.order.to,receipt.order.phase,
      receipt.order.qnx.mode,receipt.order.qnx.sequence,receipt.order.qnx.decision],
      [1,"packing","shipping","placed","RECORDED_QNX",99,"ADMIT"]);
    assert.equal(receipt.station_inventory.filter(item=>item.order===1 && item.station==="shipping").length,1);
    await mark("receipt","Save shift log records the route decision, placement time and receiver inventory.","#saveShiftLog");
    await sleep(2300);
    await cdp("Page.stopScreencast"); unsubscribe();
    receipt.movie=await encode(frames,join(directory,"first-delivery.mp4"));
    assert.deepEqual(exceptions,[]);
  } finally {
    await cdp("Browser.setDownloadBehavior",{behavior:"default"});
    await rm(downloaded,{recursive:true,force:true});
  }
});

function timestamp(seconds) {
  return new Date(Math.round(seconds*1000)).toISOString().slice(11,23);
}
const vtt = "WEBVTT\n\n" + captions.map(({id,video_s,caption}, i) => {
  const end = captions[i+1]?.video_s ?? receipt.movie.duration_s;
  return id+"\n"+timestamp(video_s)+" --> "+timestamp(end)+"\n"+caption+"\n";
}).join("\n");
await writeFile(join(directory,"first-delivery.en.vtt"),vtt);
receipt.captions={file:"first-delivery.en.vtt",sha256:digest(vtt)};
const poster = "first-delivery-poster.jpg";
const posterTime = captions.find(cue=>cue.id==="admitted").video_s + 2;
const still = spawn(ffmpeg,["-y","-v","error","-ss",String(posterTime),"-i",join(directory,receipt.movie.file),
  "-frames:v","1","-vf","scale=1024:-2","-q:v","4",join(directory,poster)],{stdio:"inherit",windowsHide:true});
assert.equal((await once(still,"close"))[0],0,"Poster extraction failed");
const posterBytes=await readFile(join(directory,poster));
receipt.poster={file:poster,video_s:posterTime,sha256:digest(posterBytes),bytes:posterBytes.length};
await writeFile(join(directory,"receipt.json"),JSON.stringify(receipt,null,2)+"\n");
console.log(receipt.movie);
