// Read the selected Gazebo journal in a local HTML file. The renderer receives its original poses.
window.makeScoutRecording = (catalog, initialKey) => {
  "use strict";
  let key = initialKey, mode = key.startsWith("recovery-")?"recovery":key.startsWith("handling-")?"handling":key;
  let mass = mode==="recovery"?4:parseInt(key.split("-")[1],10)||2, status = "paused", held = .01, began = 0, slowUntil=0, samples;
  const cache = new Map();
  const windows=new Map();
  function balanceWindows(){
   if(mode!=="recovery")return [];
   if(windows.has(key))return windows.get(key);
   const start=samples[0].time_s,carry=samples.find(s=>s.phase==="transfer").time_s;
   const fall=samples.find(s=>s.phase==="fall").time_s;
   const preFall=samples.find(s=>s.time_s>=fall-.52-1e-9).time_s,end=samples.at(-1).time_s;
   const ranges=[["pickup",start,carry],["carry",carry,preFall],["fall",preFall,end+.01]];
   const sections=ranges.map(([id,t0,t1])=>{
    const frames=samples.filter(s=>s.time_s>=t0&&s.time_s<t1);
    const positions=frames.map(s=>s.telemetry.axle_x_m);
    return {id,start_s:t0,end_s:t1,origin_m:positions[0],min_x_m:Math.min(...positions),max_x_m:Math.max(...positions)};
   });
   windows.set(key,sections);return sections;
  }

  async function load(name) {
    if (!cache.has(name)) {
      const bytes = Uint8Array.from(atob(catalog[name].frames_gzip), c => c.charCodeAt(0));
      const inflated = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
      cache.set(name, new Response(inflated).text().then(text => text.trim().split("\n").map(line => JSON.parse(line))));
    }
    return cache.get(name);
  }

  function clock() {
    const end = samples.at(-1).time_s;
    const elapsed=status==="running"?(performance.now()-began)/1000:0;
    const slowRemaining=Math.max(0,slowUntil-held);
    const t=held+Math.min(elapsed*.5,slowRemaining)+Math.max(0,elapsed-2*slowRemaining);
    if (status === "running" && t >= end) { held = end; status = "complete"; }
    return Math.min(t, end);
  }

  function observation() {
    const t = clock();
    let left = 0, right = samples.length - 1;
    while (left < right) {
      const mid = Math.ceil((left + right) / 2);
      if (samples[mid].time_s > t) right = mid - 1;
      else left = mid;
    }
    const sample = samples[left];
    return {...sample.telemetry, status, mode, playback_rate:t<slowUntil?.5:1, payload_g: ["handling","recovery"].includes(mode) ? mass : undefined,
      record_key:key,run_id: sample.session_id, seq: sample.seq,
      phase: sample.phase, time_s: sample.time_s, sim_step_s: sample.step_s, horizon_s: sample.horizon_s,
      poses: Object.fromEntries(sample.links.map((key, i) => [key, sample.poses[i]])),
      world_sha256: catalog[key].scene.world_sha256};
  }

  async function request(name, method, data) {
    if (!samples) samples = await load(key);
    if (method === "GET" && name === "scene") return {...catalog[key].scene, token: "local-recording",available_recordings:Object.keys(catalog),
      phase_markers:catalog[key].phase_markers??[],balance_windows:balanceWindows(),result:catalog[key].result??null};
    if (method === "GET" && name === "state") return observation();
    if (name === "run") {
      const requestedMass = data.mass_g ?? 2;
      const requested = data.mode === "handling" ? "handling-" + requestedMass + "g" :
        data.mode === "recovery" ? "recovery-"+data.policy+"-"+data.step_ms+"ms" : data.mode;
      if (!Object.hasOwn(catalog, requested)) throw Error("Unknown recorded course or mass");
      const next = await load(requested);
      samples = next; key = requested; mass = data.mode==="recovery"?4:requestedMass; mode = data.mode; held = next[0].time_s; slowUntil=0; began = performance.now(); status = "running";
    } else if(name==="focus"&&mode==="recovery"){
      const region=balanceWindows().find(w=>w.id===data.focus);if(!region)throw Error("Unknown balance window");
      held=region.start_s;slowUntil=Math.min(held+(region.id==="pickup"?2.30:5.0),samples.at(-1).time_s);
      status=data.play?"running":"paused";began=performance.now();
    } else if(name==="seek"){
      if(!Number.isFinite(data.time_s))throw Error("Choose a valid simulation time.");
      held=Math.max(samples[0].time_s,Math.min(samples.at(-1).time_s,data.time_s));status="paused";slowUntil=0;
    } else if (name === "pause" || name === "stop") {
      held = clock(); status = name === "pause" ? "paused" : "stopped";
    } else if (name === "resume" && status === "paused") {
      began = performance.now(); status = "running";
    } else throw Error("This recording cannot accept that command.");
    return {accepted:true};
  }
  return Object.freeze({request});
};
{
 const embedded=document.getElementById("factory-recordings");
 if(embedded){const catalog=JSON.parse(embedded.textContent),params=new URLSearchParams(location.search);
  const mode=params.get("course"),requested=mode==="recovery"?"recovery-"+(params.get("policy")||"lever")+"-"+(params.get("step")||"1")+"ms":
   mode==="handling"?"handling-"+(params.get("mass")||"2")+"g":mode;
  const first=Object.hasOwn(catalog,requested)?requested:Object.hasOwn(catalog,"recovery-lever-1ms")?"recovery-lever-1ms":"handling-2g";
  window.scoutFloorRecording=window.makeScoutRecording(catalog,first);
 }
}
