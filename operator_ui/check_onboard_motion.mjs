// Capture a round trip through the real browser controls and verify both optical camera feeds in motion.
import assert from "node:assert/strict";
import {once} from "node:events";
import {spawn, spawnSync} from "node:child_process";
import {copyFile, mkdir, readFile, writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, target, out] = process.argv.slice(2);
assert.ok(python && chrome && target && out, "Pass Python, Chrome, the page or URL, and an output directory");
const register = process.argv.includes("--gallery-clip");
const canonicalPage="submission/Fleet-Orders.html";
if(register) assert.equal(resolve(target),resolve(canonicalPage),"Register only the canonical standalone driver");
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const pageHash = sha(await readFile(canonicalPage));
const opticsHash = sha(await readFile("results/endurance-review/factory-square/onboard-optics/optics.json"));
const href = /^https?:/.test(target) ? new URL(target) : pathToFileURL(resolve(target));
href.searchParams.set("camera", "onboard-front");
href.hash = "drive";
await mkdir(out, {recursive:true});
const receipt = {schema:"loadwise-onboard-round-trip/1", source: register ? canonicalPage : target, app_sha256:pageHash,
  optics_sha256:opticsHash, width: 1280, height: 720, cameras: {}};

await withBrowser(python, chrome, async ({cdp, evaluate, click, exceptions, info, onEvent}) => {
  receipt.browser = info.product;
  await cdp("Emulation.setDeviceMetricsOverride", {width:1280,height:720,deviceScaleFactor:1,mobile:false});
  await cdp("Emulation.setEmulatedMedia", {features:[{name:"prefers-reduced-motion",value:"reduce"}]});
  await cdp("Page.navigate", {url:href.href});
  const state = () => evaluate(`(() => {
    const el = document.getElementById('pilot');
    if (!el?.open) return null;
    const v = window.squareDriveView?.();
    return {x:Number(el.dataset.x), speed:Number(el.dataset.speed), camera:el.dataset.camera,
      heading:Number(el.dataset.heading), mode:el.dataset.mission, optics:v?.optics};
  })()`);
  const ready = async lens => {
    const sample=await state();
    const optics=sample?.optics;
    return sample?.camera === "onboard-"+lens && optics?.active && optics.ground &&
      optics.stations.split(",").some(id=>id.endsWith("-"+lens));
  };
  await until(()=>ready("front"), "front optical feed and surveyed floor");
  const frames = [];
  let recording = false;
  const remove = onEvent("Page.screencastFrame", frame => {
    void cdp("Page.screencastFrameAck", {sessionId:frame.sessionId}).catch(() => {});
    if (recording) frames.push({time:frame.metadata.timestamp, data:frame.data});
  });
  await cdp("Page.startScreencast", {format:"jpeg",quality:90,maxWidth:1280,maxHeight:720,everyNthFrame:2});
  recording = true;
  try {
    for (const lens of ["front","rear"]) {
      if (lens === "rear") {
        await evaluate(`for(const [id,v] of [['pilotCamera','onboard-rear'],['pilotDestination','dispatch']]) {
          const el = document.getElementById(id); el.value=v; el.dispatchEvent(new Event('change',{bubbles:true}));
        }`);
        await until(()=>ready("rear"), "rear optical feed and surveyed floor");
      }
      const start = await state();
      await click("pilotDispatch");
      await until(async () => (await state())?.mode === "auto", lens + " admitted route");
      const samples = [];
      await until(async () => {
        const s = await state();
        if (s.mode !== "auto" && s.mode !== "docked") throw Error("Route refused or interrupted");
        if (s.mode === "docked") return true;
        if (Math.abs(s.speed) > .25) samples.push(s);
        return false;
      }, lens + " autonomous arrival");
      const dock = await state();
      assert.ok(samples.length >= 5 && Math.abs(dock.x - start.x) > 5);
      const optical = samples.filter(s => s.optics?.active && s.optics.ground && !s.optics.errors.length);
      assert.ok(optical.length >= samples.length * .9, lens + " lost optical coverage while moving");
      const contributing = new Set(optical.flatMap(s => String(s.optics.stations).split(",").filter(Boolean)));
      assert.ok(contributing.size >= 2, lens+" did not change optical station");
      assert.ok(samples.every(s => s.camera === "onboard-"+lens && (lens === "front" ? s.speed > 0 : s.speed < 0)));
      receipt.cameras[lens] = {start_x_m:start.x, end_x_m:dock.x, moving_samples:samples.length,
        samples_with_optics:optical.length, stations:[...contributing], observed_states:samples};
    }
  } finally {
    recording=false;
    await cdp("Page.stopScreencast");
    remove();
  }
  assert.deepEqual(exceptions, []);
  // Screencast JPEGs can arrive out of order. Display them at their actual
  // compositor timestamps; two callbacks for one shutter have no duration between them.
  assert.ok(frames.every(f=>Number.isFinite(f.time)),"Missing Chrome compositor timestamp");
  receipt.callbacks=frames.length;
  receipt.out_of_order_callbacks=frames.filter((f,i)=>i>0&&f.time<frames[i-1].time).length;
  frames.sort((a,b)=>a.time-b.time);
  const shutters=frames.filter((f,i)=>i===frames.length-1||f.time!==frames[i+1].time);
  receipt.identical_timestamps=frames.length-shutters.length;
  assert.ok(shutters.length > 15, "Too few distinct composited browser shutters");
  const dir = join(out,"frames");
  await mkdir(dir,{recursive:true});
  const list = [];
  for (let i=0;i<shutters.length;i++) {
    const name="frame-"+String(i).padStart(5,"0")+".jpg";
    await writeFile(join(dir,name),Buffer.from(shutters[i].data,"base64"));
    list.push("file 'frames/"+name+"'");
    if(i+1<shutters.length)list.push("duration "+(shutters[i+1].time-shutters[i].time).toFixed(6));
  }
  await writeFile(join(out,"shutters.txt"),list.join("\n")+"\n");
  receipt.composited_frames = shutters.length;
  receipt.elapsed_s = shutters.at(-1).time - shutters[0].time;
});
const lookup = spawnSync(python,["-c","import json; from scripts.check_review_master import tools_for; print(json.dumps(list(map(str,tools_for(None)))))"],{encoding:"utf8"});
assert.equal(lookup.status,0,lookup.stderr);
const [ffmpeg,ffprobe] = JSON.parse(lookup.stdout);
const encoder = spawn(ffmpeg,["-loglevel","error","-y","-f","concat","-safe","0","-i","shutters.txt","-vf","fps=30","-c:v","libx264","-preset","medium","-crf","22","-pix_fmt","yuv420p","-movflags","+faststart","onboard-drive.mp4"],{cwd:resolve(out),windowsHide:true,stdio:"inherit"});
const [code] = await once(encoder,"exit");
assert.equal(code,0);
const clip=join(out,"onboard-drive.mp4");
const probe=spawnSync(ffprobe,["-v","error","-select_streams","v:0","-show_entries","stream=codec_name,width,height:format=duration","-of","json",clip],{encoding:"utf8"});
assert.equal(probe.status,0,probe.stderr);
const video=JSON.parse(probe.stdout), duration=Number(video.format.duration);
assert.deepEqual(video.streams[0],{codec_name:"h264",width:receipt.width,height:receipt.height});
assert.ok(Math.abs(receipt.elapsed_s-duration)<.35,"Encoded trip differs from observed Chrome duration");
receipt.movie={file:"onboard-drive.mp4",sha256:sha(await readFile(clip)),duration_s:duration,codec:"h264"};
assert.equal(pageHash,sha(await readFile(canonicalPage)),"Driver changed during capture");
await writeFile(join(out,"motion.json"),JSON.stringify(receipt,null,2)+"\n");
if(register){
  const gallery="results/endurance-review/factory-square/driver-gallery";
  await copyFile(clip,join(gallery,receipt.movie.file));
  await copyFile(join(out,"motion.json"),join(gallery,"drive.json"));
}
console.log("PASS",receipt.composited_frames,"real browser shutters",Object.keys(receipt.cameras),out);
