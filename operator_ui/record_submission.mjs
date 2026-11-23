// Capture measured Gazebo link poses, QNX terminal output, and the operator's evidence views.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {copyFile, mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {withBrowser, until} from "./chromium.mjs";

const [python, chrome, priorCapture, output, liveCapture = "results/robot_motion/live-terminal-frames"] = process.argv.slice(2);
if (!output) throw Error("Pass Python, Chrome, a native console capture directory, and a new output directory. Optionally pass a live terminal capture directory.");
const root = fileURLToPath(new URL("../", import.meta.url));
const read = async file => JSON.parse(await readFile(file, "utf8"));
const hash = async file => createHash("sha256").update(await readFile(file)).digest("hex");
const prior = await read(path.join(priorCapture, "capture.json"));
await mkdir(output, {recursive:false});
const scenes = [];
const evidence = {console:prior.evidence, motion:{}, target:"results/robot_motion/target-screen.json"};
const clipIndex = [];
await withBrowser(python, chrome, async ({origin, cdp, evaluate, info, exceptions}) => {
  await cdp("Emulation.setDeviceMetricsOverride", {width:1280,height:720,deviceScaleFactor:1,mobile:false});
  const present = origin + "/robot?present=1&paused=1";
  async function navigate() {
    await cdp("Page.navigate", {url:present});
    await until(() => evaluate("Boolean(window.loadwiseReplay)"), "3D scene");
    await evaluate("window.loadwiseReplay.ready.then(()=>true)");
  }
  async function capture(name) {
    const shot = await cdp("Page.captureScreenshot", {format:"jpeg",quality:92});
    await writeFile(path.join(output,name),Buffer.from(shot.data,"base64"));
    return name;
  }
  async function motion(id, camera, seconds, caption, hold=0.8) {
    const folder = path.join(root,"results","robot_motion",id);
    const mission = await read(path.join(folder,"mission.json"));
    const duration = mission.terminal.time_s;
    evidence.motion[id] = {terminal_sim_s:duration, poses_sha256:await hash(path.join(folder,"poses.json.gz")),
      native_sha256:await hash(path.join(folder,"native.json")), world_sha256:await hash(path.join(folder,"world.sdf"))};
    await evaluate("window.loadwiseReplay.load("+JSON.stringify(id)+",{autoplay:false}).then(()=>true)");
    await evaluate("window.loadwiseReplay.pause();window.loadwiseReplay.setCamera("+JSON.stringify(camera)+");true");
    const frames = [];
    const count = Math.round(seconds*15);
    const prefix = "motion-"+String(scenes.length).padStart(2,"0");
    for (let i=0; i<count; i++) {
      const sim = Math.min(duration, duration*i/Math.max(1,(seconds-hold)*15-1));
      await evaluate("window.loadwiseReplay.seek("+sim+");new Promise(r=>requestAnimationFrame(()=>r(true)))");
      frames.push(await capture(prefix+"-"+String(i).padStart(4,"0")+".jpg"));
    }
    scenes.push({seconds,caption,frames});
    clipIndex.push({scene:scenes.length-1,kind:"recorded-link-poses",id,camera,sim_s:[0,duration],frames:count,
      final_hold_video_s:hold});
  }
  async function consoleScene(index) {
    const {seconds,caption,frames} = prior.scenes[index];
    for (const frame of frames) await copyFile(path.join(priorCapture,frame),path.join(output,frame));
    scenes.push({seconds,caption,frames});
    clipIndex.push({scene:scenes.length-1,kind:"native-console-capture",prior_scene:index});
  }
  await navigate();
  await motion("low_centered_adaptive","follow",9,
    "This rover carries a 30 kilogram box through a turn and docks. What happens if an engineer raises that same box and shifts it to the right?");
  await motion("raised_offset_nominal","follow",9,
    "Same mass, higher rack. At nominal speed the raised, offset rover rolls past sixty degrees. Watch the final measured pose in slow motion.",1.7);
  await motion("raised_offset_adaptive","route",10,
    "Keep that rack and route. With the adaptive QNX governor, the rover slows before turning and reaches the dock upright.");
  await consoleScene(1);
  const live = await read(path.join(liveCapture,"capture.json"));
  const receipt = await read(path.join(root,"results/robot_motion/live-terminal.json"));
  assert.deepEqual(live.frames,receipt.frames);
  assert.equal(await hash(path.join(liveCapture,"capture.json")),receipt.manifest_sha256);
  assert.equal(live.frames.length/live.fps,10);
  assert.ok(live.frames.length>1 && live.frames.every(f=>/^[a-zA-Z0-9_-]+\.jpg$/.test(f)));
  evidence.live_terminal_sha256=await hash(path.join(root,"results/robot_motion/live-terminal.json"));
  evidence.target_sha256=await hash(path.join(root,evidence.target));
  const terminalFrames=live.frames.map(name=>"target-"+name);
  for (const name of new Set(live.frames)) {
    assert.equal(await hash(path.join(liveCapture,name)),receipt.frame_sha256[name]);
    await copyFile(path.join(liveCapture,name),path.join(output,"target-"+name));
  }
  scenes.push({seconds:10,caption:"Watch the commands execute inside the QNX guest. It identifies its operating system and processor, runs Hello QNX, then evaluates an actual braking case.",frames:terminalFrames});
  clipIndex.push({scene:scenes.length-1,kind:"live-native-command-recording",source:"results/robot_motion/live-terminal.json"});
  for (const index of [2,5,6,7,8,9,11,13,14,15,16]) await consoleScene(index);
  await motion("low_centered_adaptive","route",8,
    "Choose a rack, run the delivery and inspect the tradeoff. The STEP assemblies, target output and measured poses travel with the source.");
  assert.deepEqual(exceptions,[]);
  const result = {browser:info.product, captured_utc:new Date().toISOString(),evidence,clip_index:clipIndex,scenes};
  await writeFile(path.join(output,"capture.json"),JSON.stringify(result,null,2)+"\n");
  console.log(scenes.length+" scenes; "+scenes.reduce((n,s)=>n+s.seconds,0)+" seconds; "+info.product);
});
