// Read the selected Gazebo journal in a local HTML file. The renderer receives its original poses.
window.scoutFloorRecording = (() => {
  "use strict";
  const catalog = JSON.parse(document.getElementById("factory-recordings").textContent);
  let mode = "handling", mass = 2, key = "handling-2g", status = "paused", held = .01, began = 0, samples;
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
    if (t >= end) { held = end; status = "complete"; }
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
    return {...sample.telemetry, status, mode, payload_g: mode === "handling" ? mass : undefined, run_id: sample.session_id, seq: sample.seq,
      phase: sample.phase, time_s: sample.time_s, sim_step_s: sample.step_s, horizon_s: sample.horizon_s,
      poses: Object.fromEntries(sample.links.map((key, i) => [key, sample.poses[i]])),
      world_sha256: catalog[key].scene.world_sha256};
  }

  async function request(name, method, data) {
    if (!samples) samples = await load(key);
    if (method === "GET" && name === "scene") return {...catalog[key].scene, token: "local-recording"};
    if (method === "GET" && name === "state") return observation();
    if (name === "run") {
      const requestedMass = data.mass_g ?? 2;
      const requested = data.mode === "handling" ? "handling-" + requestedMass + "g" : data.mode;
      if (!Object.hasOwn(catalog, requested)) throw Error("Unknown recorded course or mass");
      const next = await load(requested);
      samples = next; key = requested; mass = requestedMass; mode = data.mode; held = next[0].time_s; began = performance.now(); status = "running";
    } else if (name === "pause" || name === "stop") {
      held = clock(); status = name === "pause" ? "paused" : "stopped";
    } else if (name === "resume" && status === "paused") {
      began = performance.now(); status = "running";
    } else throw Error("This recording cannot accept that command.");
    return {accepted:true};
  }
  return Object.freeze({request});
})();