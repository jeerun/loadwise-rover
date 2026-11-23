// Read the selected Gazebo journal in a local HTML file. The renderer receives its original poses.
window.makeScoutRecording = (catalog, initialKey) => {
  "use strict";
  let key = initialKey, mode = key.startsWith("recovery-")?"recovery":key.startsWith("handling-")?"handling":key;
  let mass = mode==="recovery"?4:parseInt(key.split("-")[1],10)||2, status = "paused", held = .01, began = 0, samples;
  const cache = new Map();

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
    const t = status === "running" ? held + (performance.now() - began) / 1000 : held;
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
    return {...sample.telemetry, status, mode, payload_g: ["handling","recovery"].includes(mode) ? mass : undefined,
      record_key:key,run_id: sample.session_id, seq: sample.seq,
      phase: sample.phase, time_s: sample.time_s, sim_step_s: sample.step_s, horizon_s: sample.horizon_s,
      poses: Object.fromEntries(sample.links.map((key, i) => [key, sample.poses[i]])),
      world_sha256: catalog[key].scene.world_sha256};
  }

  async function request(name, method, data) {
    if (!samples) samples = await load(key);
    if (method === "GET" && name === "scene") return {...catalog[key].scene, token: "local-recording",available_recordings:Object.keys(catalog),
      phase_markers:catalog[key].phase_markers??[],result:catalog[key].result??null};
    if (method === "GET" && name === "state") return observation();
    if (name === "run") {
      const requestedMass = data.mass_g ?? 2;
      const requested = data.mode === "handling" ? "handling-" + requestedMass + "g" :
        data.mode === "recovery" ? "recovery-"+data.policy+"-"+data.step_ms+"ms" : data.mode;
      if (!Object.hasOwn(catalog, requested)) throw Error("Unknown recorded course or mass");
      const next = await load(requested);
      samples = next; key = requested; mass = data.mode==="recovery"?4:requestedMass; mode = data.mode; held = next[0].time_s; began = performance.now(); status = "running";
    } else if(name==="seek"){
      if(!Number.isFinite(data.time_s))throw Error("Choose a valid simulation time.");
      held=Math.max(samples[0].time_s,Math.min(samples.at(-1).time_s,data.time_s));status="paused";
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
