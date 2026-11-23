"use strict";
const el = id => document.getElementById(id);
let library, record, samples = [], busy = false, version = 0;

async function request(path, params = {}, options) {
  const response = await fetch("/api/" + path + "?" + new URLSearchParams(params), options);
  const data = await response.json();
  if (!response.ok) throw Error(data.error || response.statusText);
  return data;
}

function message(text = "", error = false) {
  el("notice").hidden = !text;
  el("notice").textContent = text;
  el("notice").className = error ? "error" : "";
}
function guarded(fn) {
  return async () => { try { await fn(); } catch (err) { message(err.message, true); } };
}

function controls() {
  el("search").disabled = busy || !library.ready;
  el("replay").disabled = busy || !library.ready || !record?.reduced_file;
  el("record").disabled = busy;
  el("trial").disabled = busy;
}
async function libraryView(preferred) {
  library = await request("rollovers");
  el("record").replaceChildren(...library.records.map(key => new Option(key, key)));
  if (library.records.includes(preferred)) el("record").value = preferred;
  if (el("record").value) await showRecord();
  else message("Run the physical search to generate recorded trials.");
  controls();
}
async function showRecord() {
  const key = el("record").value, current = ++version;
  const result = await request("rollover", {record:key});
  if (current !== version) return;
  record = result;
  el("content").hidden = false;
  el("trial").replaceChildren(...record.records.map(r => new Option(
    r.id + " · " + r.profile.replaceAll("_"," ") + " · " + r.speed_mps + " m/s", r.id)));
  const failed = record.records.filter(r => r.failed).at(-1);
  if (failed) el("trial").value = failed.id;
  el("rows").replaceChildren();
  for (const r of record.records) {
    const row = el("rows").insertRow();
    const cells = [r.phase, r.profile.replaceAll("_"," "), r.speed_mps + " m/s", r.peak_roll_deg.toFixed(2) + "°",
      r.failed ? r.first_failure_s.toFixed(2) + " s" : "Clear", r.contact_loss ? "Yes" : "No"];
    cells.forEach(value => row.insertCell().textContent = value);
  }
  el("steps").replaceChildren();
  el("reduction").hidden = !record.attempts.length;
  for (const step of record.attempts) {
    const row = document.createElement("div"), term = document.createElement("dt"), value = document.createElement("dd");
    term.textContent = step.trial + " · " + step.candidate_mps + " m/s";
    value.textContent = step.retained ? "Rollover retained" : "Rollover absent";
    row.append(term,value); el("steps").append(row);
  }
  el("export").href = "/api/export_rollover?" + new URLSearchParams({record:key});
  controls();
  await showTrial();
}
async function showTrial() {
  const key = el("record").value, trial = el("trial").value, current = ++version;
  const data = await request("rollover_trace",{record:key,trial});
  if (current !== version) return;
  samples = data;
  const info = record.records.find(r => r.id === trial);
  el("title").textContent = info.profile.replaceAll("_"," ") + " / " + info.speed_mps + " m/s";
  el("sample").max = samples.length-1;
  const onset = samples.findIndex(s => info.failed && Number(s.time_s) >= info.first_failure_s);
  el("sample").value = onset >= 0 ? onset : samples.length-1;
  draw();
}
function draw() {
  if (!samples.length) return;
  const canvas = el("plot"), {width:w,height:h} = canvas.getBoundingClientRect(), dpr = devicePixelRatio || 1;
  canvas.width = Math.round(w*dpr); canvas.height = Math.round(h*dpr);
  const ctx = canvas.getContext("2d"); ctx.scale(dpr,dpr);
  const max = Math.max(60,...samples.flatMap(s => [Math.abs(s.roll_deg),Math.abs(s.pitch_deg)]));
  const left=43, right=w-15, top=14, bottom=h-22;
  const px = t => left+Number(t)/Number(samples.at(-1).time_s)*(right-left);
  const py = a => bottom-(Number(a)+max)/(2*max)*(bottom-top);
  ctx.font = '11px "Segoe UI", sans-serif'; ctx.textAlign="right"; ctx.fillStyle="#506766";
  for (const angle of [-60,0,60]) {
    ctx.fillText(angle+"°",left-8,py(angle)+3);
    ctx.strokeStyle = angle ? "#c19e6d" : "#c9d5ce";
    ctx.setLineDash(angle ? [3,4] : []);
    ctx.beginPath(); ctx.moveTo(left,py(angle)); ctx.lineTo(right,py(angle)); ctx.stroke();
  }
  ctx.fillText(Number(samples.at(-1).time_s).toFixed(1) + " s", right, h-3);
  for (const [field,color] of [["pitch_deg","#b27520"],["roll_deg","#087066"]]) {
    ctx.strokeStyle=color; ctx.lineWidth=2.2; ctx.setLineDash(field==="pitch_deg"?[4,4]:[]);
    ctx.beginPath();
    samples.forEach((s,i) => i ? ctx.lineTo(px(s.time_s),py(s[field])) : ctx.moveTo(px(s.time_s),py(s[field])));
    ctx.stroke();
  }
  const s = samples[Number(el("sample").value)];
  ctx.fillStyle="#087066"; ctx.beginPath(); ctx.arc(px(s.time_s), py(s.roll_deg),4.5,0,Math.PI*2); ctx.fill();
  el("time").textContent = Number(s.time_s).toFixed(2) + " s";
  el("values").textContent = "Roll " + Number(s.roll_deg).toFixed(2) + "° · pitch " + Number(s.pitch_deg).toFixed(2) +
    "° · wheel gap " + (1000*Number(s.max_wheel_gap_m)).toFixed(2) + " mm";
}
async function run(action) {
  busy = true; controls(); message("Running the Gazebo turning fixture…");
  try {
    const result = await request("run",{}, {method:"POST",headers:{"Content-Type":"application/json","X-Console-Token":library.token},
      body:JSON.stringify({action,record:el("record").value})});
    await libraryView(result.record);
    message("Saved experiment under results/" + result.record + ".");
  } finally { busy=false; controls(); }
}
el("search").onclick=guarded(() => run("rollover_search"));
el("replay").onclick=guarded(() => run("rollover_replay"));
el("record").onchange=guarded(showRecord); el("trial").onchange=guarded(showTrial);
el("sample").oninput=draw; new ResizeObserver(draw).observe(el("plot"));
guarded(() => libraryView("rollover_search"))();
