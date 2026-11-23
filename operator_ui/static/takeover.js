import {RobotScene} from "/robot_scene.js";

const el = id => document.getElementById(id);
const sides = ["early", "late"];
const query = new URLSearchParams(location.search);
document.body.classList.toggle("presentation", query.get("present") === "1");
const outcomes = {docked:"Docked", rollover:"Rollover", line_crossing:"Crossed dock line", incomplete:"Incomplete"};
let pair, runs, seconds = 0, before = 0, end = 0, playing = false, revealed = false, prediction = null, animation;
let right = "late", middleLoad, selectionVersion = 0;

async function json(url) {
  if (globalThis.loadwiseTakeoverData) return globalThis.loadwiseTakeoverData(url);
  const response = await fetch(url);
  if (!response.ok) throw Error("Verified takeover recordings are unavailable in this checkout.");
  return response.json();
}
function lastAt(rows, seconds) {
  let left = 0, right = rows.length - 1;
  while (left < right) {
    const mid = Math.ceil((left + right) / 2);
    if (rows[mid].time_s <= seconds + 1e-9) left = mid;
    else right = mid - 1;
  }
  return rows[left];
}
function trialAt(run) {
  const {scene, frames, renderer} = run;
  const frame = lastAt(frames, seconds);
  const decision = lastAt(scene.trace, frame.time_s);
  return {id:scene.run_id, switch_s:scene.switch_s, end_s:scene.seconds, outcome:scene.outcome,
    time_s:frame.time_s, tick:decision.tick, policy:decision.policy, speed_mps:decision.speed_mps,
    roll_deg:decision.roll_deg, held:seconds > scene.seconds + 1e-9, base_pose:frame.poses[renderer.base]};
}
function state() {
  if (!runs) return {ready:false};
  return {ready:true, time_s:seconds, max_s:end, before_s:before, revealed, playing, prediction,
    source:pair.producer, pair_sha256:pair.pair_sha256, early:trialAt(runs.early), late:trialAt(runs.late),
    middle:runs.middle ? trialAt(runs.middle) : null, right:trialAt(runs[right]), comparing:right, tested:pair.tested};
}
function stop() {
  playing = false;
  cancelAnimationFrame(animation);
  el("take-play").textContent = "Play";
  el("take-play").setAttribute("aria-label","Play synchronized replay");
}
function draw() {
  if (!runs) return;
  for (const id of sides) {
    const run = runs[id === "late" ? right : id];
    const t = trialAt(run);
    run.renderer.draw(lastAt(run.frames,seconds));
    el(id+"-speed").textContent = t.speed_mps.toFixed(2) + " m/s";
    el(id+"-roll").textContent = t.roll_deg.toFixed(1) + "°";
    el(id+"-policy").textContent = t.policy.charAt(0).toUpperCase() + t.policy.slice(1);
    const ended = revealed && seconds + 1e-9 >= t.end_s;
    el(id+"-end").hidden = !ended;
    el(id+"-end").textContent = outcomes[t.outcome] + " · Final pose at " + t.end_s.toFixed(3) + " s";
  }
  el("take-time").textContent = seconds.toFixed(3) + " s";
  el("take-scrub").value = Math.round(seconds / pair.step_s);
  el("take-scrub").setAttribute("aria-valuetext",seconds.toFixed(3) + " seconds");
}
function place(target) {
  const clamped = Math.max(0, Math.min(revealed ? end : before, target));
  seconds = Math.floor(clamped / pair.step_s + 1e-7) * pair.step_s;
  draw();
}
function seek(target) {
  if (!runs || !Number.isFinite(target)) throw Error("Enter a finite simulation time.");
  stop(); place(target); return state();
}
function play() {
  if (!runs || playing) return;
  const maxTime = revealed ? end : before;
  if (seconds >= maxTime - 1e-9) place(0);
  const start = performance.now(), simStart = seconds;
  playing = true;
  el("take-play").textContent = "Pause";
  el("take-play").setAttribute("aria-label","Pause synchronized replay");
  function step(now) {
    if (!playing) return;
    const next = simStart + (now-start) / 1000;
    place(next);
    if (next >= maxTime) stop();
    else animation = requestAnimationFrame(step);
  }
  animation = requestAnimationFrame(step);
}
function correctPick() {
  const a = pair.early.outcome === "docked", b = pair[right].outcome === "docked";
  return a ? (b ? "both" : "earlier") : (b ? "later" : "neither");
}
function resultPhrase(scene) {
  const verbs = {docked:"docked", rollover:"reached rollover", line_crossing:"crossed the dock line", incomplete:"ended incomplete"};
  return verbs[scene.outcome] + " at " + scene.seconds.toFixed(3) + " s";
}
function reveal(show = true) {
  if (!runs) throw Error("Recordings are still loading.");
  stop(); revealed = Boolean(show);
  document.querySelector(".prediction").hidden = revealed;
  el("take-answer").hidden = !revealed;
  el("tested-sweep").hidden = !revealed;
  if (revealed) {
    const answer = correctPick();
    const titles = {earlier:"Only the earlier run docked.",later:"Only the " + (right === "middle" ? "middle" : "later") + " run docked.",
      both:"Both runs docked.",neither:"Neither run docked."};
    el("answer-label").textContent = prediction && right === "late" ? (answer === prediction ? "Prediction matched" : "Recorded result") : "Measured outcomes";
    el("answer-title").textContent = titles[answer];
    el("answer-detail").textContent = "Earlier " + resultPhrase(pair.early) + (right === "middle" ? ". Middle " : ". Later ") + resultPhrase(pair[right]) + ".";
  } else {
    ++selectionVersion;selectRight("late");
    prediction = null;
    for (const button of document.querySelectorAll("[data-pick]")) button.setAttribute("aria-pressed","false");
    place(before);
  }
  draw(); return state();
}
function verifiedFrames(scene, pack) {
  if (pack.schema !== "loadwise-gazebo-world-poses/1" || pack.frame !== "world" || pack.units !== "m" ||
      pack.pose_components.join() !== "x,y,z,qx,qy,qz,qw" || pack.run_id !== scene.run_id ||
      pack.profile !== scene.profile || pack.physics_step_s !== pair.step_s || pack.world_sha256 !== scene.world_sha256 ||
      pack.link_order.length !== 9 || new Set(pack.link_order).size !== 9 || !pack.link_order.includes("base") ||
      pack.frames.length < 2 || Math.abs(pack.frames.at(-1).time_s - scene.seconds) > 1e-8)
    throw Error("Recorded pose identity or final time does not match the trial.");
  if (pack.frames.some((f,i) => f.step !== i || Math.abs(f.time_s-i*pair.step_s) > 1e-8 ||
      f.poses.length !== pack.link_order.length || f.poses.some(p => p.length !== 7 || !p.every(Number.isFinite) ||
      Math.abs(Math.hypot(...p.slice(3))-1) > 1e-4))) throw Error("Incomplete measured link transforms.");
  return pack.frames;
}
function describeTrial(t) {
  if (t.outcome === "line_crossing" && Number.isFinite(t.clearance_m) && Number.isFinite(t.speed_mps))
    return "Crossed the virtual dock line by " + (-1000*t.clearance_m).toFixed(3) + " mm at " + t.speed_mps.toFixed(3) + " m/s.";
  return outcomes[t.outcome] + " at " + t.terminal_s.toFixed(3) + " s.";
}
function showSweep(trials) {
  const strip = el("tested-strip"), select = (index) => {
    const trial = trials[index];
    for (const [i,button] of [...strip.children].entries()) button.setAttribute("aria-pressed",String(i === index));
    el("sweep-selected").textContent = "Tick " + trial.tick + " · " + describeTrial(trial);
  };
  const sources = new Set(trials.map(t => t.producer));
  const source = sources.size === 2 ? "Native and host trials" : sources.has("native") ? "QNX lockstep trials" : "Host C++ search";
  el("sweep-source").textContent = source + " · This route and load";
  for (const [i,t] of trials.entries()) {
    const button = document.createElement("button");
    button.type = "button"; button.dataset.outcome = t.outcome;
    const label = t.outcome === "line_crossing" && t.max_tilt_deg < 10 ? "Upright past dock line" : outcomes[t.outcome];
    button.title = t.time_s.toFixed(3) + " s · " + label + " · " + (t.producer === "native" ? "Native QNX" : "Host search");
    button.setAttribute("aria-label",button.title);
    if (trials.length <= 5) {
      button.classList.add("short-sweep");
      const time = document.createElement("strong");time.textContent = t.time_s.toFixed(2) + " s";
      const result = document.createElement("span");result.textContent=label;
      button.append(time,result);
    }
    button.onclick = () => {
      select(i);
      const chosen = pair.middle && t.time_s === pair.middle.switch_s ? "middle" : "late";
      compare(chosen).then(() => {
        if (t.time_s === pair.early.switch_s) {seek(t.time_s);select(i);}
      }).catch(error => {el("take-notice").hidden=false;el("take-notice").textContent=error.message;});
    };
    strip.append(button);
  }
  for (const outcome of Object.keys(outcomes).filter(o => trials.length > 5 && trials.some(t => t.outcome === o))) {
    const item = document.createElement("span"); item.className="sweep-legend-item"; item.dataset.outcome=outcome;
    item.textContent=outcomes[outcome];el("sweep-legend").append(item);
  }
  select(trials.length-1);
}
async function loadRun(id) {
  const pack = await json("/api/takeover-poses?side="+id), scene = pair[id];
  const frames = verifiedFrames(scene,pack);
  const renderer = new RobotScene(el((id === "middle" ? "late" : id)+"-scene"));
  renderer.model(scene,pack);
  renderer.zoom=1.08;
  return {scene,frames,renderer};
}
function selectRight(id) {
  right = id;
  const s = pair[id].switch_s;
  const gap = Math.round((s-pair.early.switch_s)*1000);
  el("take-description").textContent = "Same raised, offset load. Adaptive control starts " + gap + " ms later in the second drive." +
    (pair.prefix_matched ? " The approach matched before the switch." : "");
  el("late-trigger").textContent = "Switch at " + s.toFixed(3) + " s";
  el("late-mark").style.left = (100*s/end) + "%";
  el("right-title").textContent = id === "late" ? "Later takeover" : "Middle takeover";
  el("late-scene").setAttribute("aria-label",el("right-title").textContent + ", measured three-dimensional robot motion");
  if (revealed) {
    const trials = pair.tested;
    const selected = trials.findIndex(t => Math.abs(t.time_s - s) < 1e-8);
    for (const [i,button] of [...el("tested-strip").children].entries()) button.setAttribute("aria-pressed",String(i === selected));
    if (selected >= 0) el("sweep-selected").textContent = "Tick " + trials[selected].tick + " · " + describeTrial(trials[selected]);
  }
}
async function compare(id) {
  if (!runs || !["middle","late"].includes(id) || !pair[id]) throw Error("No such measured comparison.");
  if (id === "middle" && !revealed) reveal(true);
  stop();
  const changed = ++selectionVersion;
  if (!runs[id]) {
    middleLoad ||= loadRun(id).catch(error => {middleLoad=null;throw error;});
    runs[id] = await middleLoad;
  }
  if (changed !== selectionVersion) return state();
  selectRight(id);if(revealed)reveal(true);draw();return state();
}
async function init() {
  pair = await json("/api/takeover");
  const loaded = await Promise.all(sides.map(async id => [id,await loadRun(id)]));
  runs = Object.fromEntries(loaded);
  end = Math.max(pair.early.seconds,pair.late.seconds);
  before = Math.max(0,pair.early.switch_s - pair.control_s);
  el("take-scrub").max = Math.round(end / pair.step_s);
  for (const id of sides) {
    const s = pair[id].switch_s;
    el(id+"-trigger").textContent = "Switch at " + s.toFixed(3) + " s";
    el(id+"-mark").style.left = (100*s/end) + "%";
  }
  el("take-source").textContent = pair.producer_label + " · Gazebo / DART";
  el("take-source").hidden = false;
  el("take-method").textContent = pair.prefix_text + " These tested start times describe this route and load. Steering switches immediately. Queued speed commands take " +
    Math.round(1000*pair.delay_s) + " ms. Each view holds its last measured pose when that run ends.";
  el("take-digest").textContent = "SHA-256 " + pair.pair_sha256.slice(0,16) + "…";
  el("take-digest").title = pair.pair_sha256;
  el("take-notice").hidden = true; el("workspace").hidden = false;
  showSweep(pair.tested);
  if (pair.sensitivity) {
    const rows = pair.sensitivity.trials;
    const changed = rows.filter(t => t.primary !== t.repeat);
    const endpointsStable = [rows[0],rows.at(-1)].every(t => t.primary === t.repeat);
    el("sensitivity-text").textContent = changed.map(t => "At " + t.time_s.toFixed(2) + " s, the host repeat " +
      (t.repeat === "rollover" ? "rolled (" + t.tilt_deg.toFixed(1) + "°)" : "ended " + outcomes[t.repeat].toLowerCase()) + ".").join(" ") +
      (endpointsStable ? " Both endpoint outcomes persisted." : "");
    el("sensitivity-file").title = "SHA-256 " + pair.sensitivity.sha256;
    el("sensitivity-note").hidden = false;
  }
  for (const button of document.querySelectorAll("[data-pick]")) {
    button.onclick = () => {
      prediction = button.dataset.pick;
      for (const other of document.querySelectorAll("[data-pick]")) other.setAttribute("aria-pressed",String(other === button));
    };
  }
  el("reveal").onclick = () => {reveal(true);play();};
  el("try-again").onclick = () => reveal(false);
  el("take-reset").onclick = () => seek(before);
  el("take-play").onclick = () => playing ? stop() : play();
  el("take-scrub").oninput = event => seek(Number(event.target.value) * pair.step_s);
  reveal(false);
  if (query.get("reveal") === "1") reveal(true);
  return state();
}
new ResizeObserver(draw).observe(el("twins"));
const ready = init();
ready.catch(error => {el("take-notice").hidden=false;el("take-notice").textContent=error.message;});
window.takeoverReplay = {ready,state,seek,reveal,play,pause:stop,compare};
