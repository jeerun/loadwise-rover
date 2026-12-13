"use strict";
const rackBytes = text => Uint8Array.from(atob(text), ch => ch.charCodeAt(0));
(() => {
  const $ = id => document.getElementById(id);
  const text = (id, value) => { if ($(id).textContent !== value) $(id).textContent = value; };
  const book = JSON.parse($("data").textContent);
  const phases = {
    LIFT: ["Lift", "Lift from the shelf"],
    RETRACT: ["Pull out", "Clear the rack"],
    TRAVEL_HEIGHT: ["Lower", "Set travel height"],
    CARRY: ["Carry", "Approach the stand"],
    LOWER: ["Set down", "Seat the pallet"],
    WITHDRAW: ["Exit", "Withdraw the forks"],
  };
  const chart = $("plot"), context = chart.getContext("2d");
  let orbit, run, meta, index = 0, animation = 0;
  let closeUp = false, windowSpan = [], currentMark, currentScale, chartCache;
  let failed = false, preview = true;
  const startTime = () => meta.first / 50;
  const endTime = () => meta.last / 50;
  const loadText = v => Number.isFinite(v) ? (Math.abs(v)<.005?0:v).toFixed(2) + " N" : "—";
  const timeText = v => v.toFixed(2) + " s";
  const seconds = ns => ns / 1e9;
  const rear = r => !r || r.slice(1).includes(null) ? null : r[3] + r[4];
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(v, lo));

  function stop() {
    cancelAnimationFrame(animation);
    animation = 0;
    text("play", playLabel());
  }

  function playLabel() {
    return preview ? "Play pick" : index === run?.frames.length - 1 ? "Replay" : "Play";
  }

  function fail(error) {
    stop();
    failed = true;
    $("app").inert = true;
    $("choose").disabled = $("read").disabled = true;
    $("problem").hidden = false;
    text("problem", "Could not verify the selected recording. " + error.message);
  }

  async function unpack(code, expected) {
    const bytes = rackBytes(code);
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    const sha = Array.from(digest, i => i.toString(16).padStart(2, "0")).join("");
    if (sha !== expected) throw Error("Digest mismatch.");
    // Use memory directly. A file-backed Blob can hit the browser's network
    // process when a local WebKit window has gone offline.
    const stream = new Response(bytes).body.pipeThrough(new DecompressionStream("gzip"));
    return new Response(stream).json();
  }

  function graphInterval(t) {
    if (!closeUp) return [startTime(), endTime()];
    // Near a recorded minimum, leave the cursor room to move without sliding the graph.
    let start = seconds(currentMark.ns) - .15;
    if (t < start || t > start + .6) start = t - .3;
    start = clamp(start, startTime(), endTime() - .6);
    return [start, start + .6];
  }

  function drawHistory(row, observation) {
    const width = chart.clientWidth, height = chart.clientHeight;
    if (!width || !height) return;
    const dpr = Math.min(3, window.devicePixelRatio || 1);
    const [lo, hi] = graphInterval(row[1]);
    const left = 32, right = width - 7, bottom = height - 22, top = 11;
    const X = s => left + (s - lo) / (hi - lo) * (right - left);
    const Y = n => bottom - n / 500 * (bottom - top);
    windowSpan = [lo, hi, left, right];
    const spec = [meta.run, lo, hi, width, height, dpr, currentMark.ns].join("/");
    if (spec !== currentScale) {
      chart.width = Math.round(width * dpr);
      chart.height = Math.round(height * dpr);
      currentScale = spec;
      chartCache ??= document.createElement("canvas");
      chartCache.width = chart.width;
      chartCache.height = chart.height;
      const g = chartCache.getContext("2d");
      g.scale(dpr, dpr);
      g.font = "11px ui-monospace, Consolas, monospace";
      g.fillStyle = "#a6bac3";
      g.textBaseline = "middle";
      for (const n of [500, 250, 0]) {
        g.fillText(String(n), 0, Y(n));
        g.strokeStyle = "#3a4d59";
        g.beginPath(); g.moveTo(left, Y(n)); g.lineTo(right, Y(n)); g.stroke();
      }
      for (const [t, align] of [[lo, "left"], [(lo + hi) / 2, "center"], [hi, "right"]]) {
        g.textAlign = align;
        g.fillText(timeText(t), X(t), bottom + 15);
      }
      g.save();
      g.beginPath(); g.rect(left-1, top-2, right-left+2, bottom-top+4); g.clip();
      g.strokeStyle = "#57717b";
      g.setLineDash([2, 5]);
      for (const seq of Object.values(meta.events)) {
        const x = X(seq/50);
        g.beginPath(); g.moveTo(x, top); g.lineTo(x, bottom); g.stroke();
      }
      g.setLineDash([]);
      let prev = null;
      g.strokeStyle = "#83e5d0";
      g.lineWidth = 1.7;
      g.lineJoin = "round";
      g.beginPath();
      for (const observation of run.forces) {
        const t = seconds(observation[0]), value = rear(observation);
        if (t < lo - .01 || t > hi + .01) continue;
        if (value === null) { prev = null; continue; }
        if (prev === null || t > prev + .010001) g.moveTo(X(t), Y(value));
        else g.lineTo(X(t), Y(value));
        prev = t;
      }
      g.stroke();
      g.restore();
      const chosen = seconds(currentMark.ns);
      if (chosen >= lo && chosen <= hi) {
        g.beginPath(); g.arc(X(chosen), Y(currentMark.n), 5, 0, Math.PI*2);
        g.fillStyle = "#ffb46b"; g.fill();
      }
    }
    // The cached graph is transparent. Erase the old cursor even when the
    // bounds have not changed, including when a sample is revisited.
    context.clearRect(0, 0, chart.width, chart.height);
    context.drawImage(chartCache, 0, 0);
    context.save();
    context.scale(dpr, dpr);
    context.strokeStyle = "#dcecee";
    context.beginPath(); context.moveTo(X(row[1]), top); context.lineTo(X(row[1]), bottom); context.stroke();
    const value = rear(observation);
    if (value !== null) {
      context.beginPath(); context.arc(X(row[1]), Y(value), 3.5, 0, Math.PI*2);
      context.fillStyle = "#f2fffa"; context.fill();
    }
    context.restore();
  }

  function chooseMarker(phase) {
    const name = phase === "CARRY" || phase === "LOWER" || phase === "WITHDRAW" ? "CARRY" :
      phase === "TRAVEL_HEIGHT" ? "TRAVEL_HEIGHT" : "RETRACT";
    currentMark = meta.marks[name];
    text("minimum", loadText(currentMark.n));
    const label = {RETRACT:"Pull-out", TRAVEL_HEIGHT:"Height change", CARRY:"Carry"}[name];
    $("low").firstElementChild.textContent = label + " minimum";
    const t = timeText(seconds(currentMark.ns));
    const note = currentMark.ns % 20_000_000 === 0 ?
      "This reading matches a pose." : "Between poses. Jump shows the preceding pose and reply.";
    const missing = run.forces.find(r => rear(r) === null && seconds(r[0]) >= meta.events[phase]/50);
    const gap = missing && missing[0] < meta.events.RETRACT*20_000_000 ?
      " Incomplete readings at " + seconds(missing[0]).toFixed(3) + " s leave a gap." : "";
    text("explain", "Minimum at " + t + ". " + note + gap);
    $("low").setAttribute("aria-label", "Inspect " + label + " minimum at " + t);
  }

  function show(i) {
    if (!run || failed) return;
    index = clamp(i, 0, run.frames.length - 1);
    const row = run.frames[index];
    const [seq, t, phase, speed, stroke, drive, lift, torque, match, cmd] = row;
    const force = match === null ? null : run.forces[match];
    if ((force && force[0] !== seq * 20_000_000) || !cmd.startsWith("LWPM1 C " + meta.run + " " + seq + " " + phase + " ")) {
      fail(Error("Inconsistent controller and motion clocks."));
      return;
    }
    orbit?.setFrame(index);
    $("seek").value = index;
    $("seek").setAttribute("aria-valuetext", timeText(t) + " · " + phases[phase][1]);
    $("back").disabled = !index;
    $("next").disabled = index === run.frames.length - 1;
    text("height", stroke.toFixed(3)+" m");
    text("speed", (Math.abs(speed) < .0005 ? 0 : speed).toFixed(3)+" m/s");
    text("clock", timeText(t));
    if ($("phase").textContent !== phase || !currentMark) {
      text("title", phases[phase][1]);
      text("phase", phase);
      for (const button of $("steps").children) button.setAttribute("aria-current", String(button.dataset.id === phase));
      chooseMarker(phase);
    }
    text("rear", loadText(rear(force)));
    text("front", loadText(force && !force.slice(1, 3).includes(null) ? force[1]+force[2] : null));
    ["fl","fr","rl","rr"].forEach((id, k) => {
      const value = force?.[k+1];
      text(id, loadText(value));
      const bar = $(id).nextElementSibling;
      bar.style.visibility = Number.isFinite(value) ? "visible" : "hidden";
      if (Number.isFinite(value)) bar.firstElementChild.style.width = value/5+"%";
    });
    text("phaseClock", timeText(t));
    text("number", "#"+seq);
    text("drive", loadText(drive));
    text("lift", loadText(lift));
    text("torque", (Math.abs(torque) < .005 ? 0 : torque).toFixed(2)+" N·m");
    text("raw", cmd);
    drawHistory(row, force);
    if (!animation) text("play", playLabel());
  }

  function seek(i) { preview=false; stop(); show(i); }
  function play() {
    if (animation) return stop();
    if (preview || index === run.frames.length-1) seek(0);
    const initial = index, rate = +$("rate").value, start = performance.now();
    function tick(now) {
      const next = initial + Math.floor(Math.max(0, now-start) * rate / 20);
      if (next !== index) show(next);
      if (index === run.frames.length-1 || failed) return stop();
      animation = requestAnimationFrame(tick);
    }
    animation = requestAnimationFrame(tick);
    text("play", "Pause");
  }

  function sources() {
    $("details").replaceChildren();
    const items = {"Bay": meta.slot, "Native run": meta.run, "Vehicle": book.model,
      "Task image": meta.guest.system+" "+meta.guest.release+" · "+meta.guest.processor,
      "Guest ELF SHA-256": meta.elf, "Matched pose instants": meta.matched+" of "+run.frames.length,
      "Complete tire sets": run.forces.filter(r=>rear(r)!==null).length+" of "+run.forces.length,
      "Display scale": "0–500 N per bar. The chart shows the sum for the rear axle.",
      "Source directory": "results/endurance-v2/shipping-pallet-matrix/"+meta.slot,
      "Plan SHA-256": book.plan, "Pickup audit SHA-256": book.reactions,
      "Encoded recording SHA-256": meta.sha, ...meta.source};
    for (const [key, value] of Object.entries(items)) {
      const dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = key; dd.textContent = value;
      $("details").append(dt, dd);
    }
  }

  function assetButtons(ready) {
    for (const id of ["out","in","side","home","source","wheels"]) $(id).disabled = !ready;
    $("fallback").hidden = !!ready;
    $("gesture").hidden = !ready;
  }

  function resetView() {
    if (!orbit || !run) return;
    orbit.stage(run);
    $("wheels").setAttribute("aria-pressed","false");
    orbit.setFrame(index);
    $("source").setAttribute("aria-pressed","false");
    text("source","Show source shapes");
  }

  async function select(slot) {
    stop();
    $("app").setAttribute("aria-busy", "true");
    $("app").inert = true;
    $("choose").disabled = $("read").disabled = true;
    const info = book.slots[slot];
    const data = await unpack($("case-"+slot).textContent, info.sha);
    if (data.run !== info.run || data.slot !== slot || data.order.length !== 13 ||
        data.frames.length !== info.last + 1 - info.first || data.forces.length !== info.observations)
      throw Error("Unexpected pickup identity.");
    data.poseValues = new Float64Array(rackBytes(data.poses).buffer);
    delete data.poses;
    if (data.poseValues.length !== 91*data.frames.length) throw Error("Incomplete recorded links.");
    run = data; meta = info; currentMark = null; preview = true;
    index = meta.events.TRAVEL_HEIGHT - 1 - meta.first;
    text("address", slot);
    text("sub", "Tier " + meta.tier + " · " + meta.board.toFixed(3) + " m shelf · 16 kg load");
    text("run", meta.run);
    for (const button of $("stock").querySelectorAll("button")) button.setAttribute("aria-current", String(button.dataset.slot === slot));
    $("seek").max = run.frames.length - 1;
    closeUp = false;
    $("scale").setAttribute("aria-pressed", "false");
    text("scale", "Zoom to 0.6 s");
    resetView();
    sources();
    show(index);
    if (failed) return;
    for (const id of ["play","choose","read","seek"]) $(id).disabled = false;
    $("app").inert = false;
    $("app").setAttribute("aria-busy", "false");
  }

  for (const [phase, [label]] of Object.entries(phases)) {
    const button = document.createElement("button");
    button.textContent = label;
    button.dataset.id = phase;
    button.onclick = () => seek(meta.events[phase] - meta.first);
    $("steps").append(button);
  }

  for (const rack of ["N1","N2"]) {
    const title = document.createElement("h3"), group = document.createElement("div");
    title.textContent = "Rack "+rack;
    group.className = "rack";
    group.append(document.createElement("span"));
    for (let bay=1;bay<=5;bay++) {
      const header = document.createElement("span");
      header.textContent = "Bay "+bay;
      group.append(header);
    }
    for (let tier=3;tier>=1;tier--) {
      const header = document.createElement("span");
      header.textContent = "Tier "+tier;
      group.append(header);
      for (let bay=1;bay<=5;bay++) {
        const id = "F-"+rack+"-L"+tier+"-B"+bay;
        const button = document.createElement("button");
        button.dataset.slot = id;
        const load = book.slots[id].marks.RETRACT.n.toFixed(1);
        button.textContent = load;
        button.setAttribute("aria-label", id+" · pull-out minimum "+load+" N");
        button.onclick = () => {
          $("picker").close();
          select(id).then(()=>$("choose").focus({preventScroll:true})).catch(fail);
        };
        group.append(button);
      }
    }
    $("stock").append(title,group);
  }
  $("play").onclick = play;
  $("back").onclick = () => seek(index-1);
  $("next").onclick = () => seek(index+1);
  $("rate").onchange = () => { if (animation) { stop(); play(); } };
  $("seek").oninput = () => seek(+$("seek").value);
  $("choose").onclick = () => { stop(); $("picker").showModal(); };
  $("read").onclick = () => { stop(); $("refs").showModal(); };
  $("home").onclick = resetView;
  $("wheels").onclick = () => {
    const active = $("wheels").getAttribute("aria-pressed") !== "true";
    $("wheels").setAttribute("aria-pressed",String(active));
    orbit.wheels(active);
  };
  $("in").onclick = () => orbit.zoom(.82);
  $("out").onclick = () => orbit.zoom(1/.82);
  $("side").onclick = () => orbit.rotate(Math.PI / 6);
  $("source").onclick = () => {
    const raw = $("source").getAttribute("aria-pressed") !== "true";
    orbit.source(raw);
    $("source").setAttribute("aria-pressed",String(raw));
    text("source",raw ? "Show detailed vehicle" : "Show source shapes");
    $("refs").close();
  };

  function zoom(value) {
    closeUp = value;
    $("scale").setAttribute("aria-pressed",String(value));
    text("scale", value ? "Full pickup" : "Zoom to 0.6 s");
  }
  $("low").onclick = () => {
    zoom(true);
    seek(Math.floor(currentMark.ns / 20_000_000) - meta.first);
  };
  $("scale").onclick = () => { zoom(!closeUp); stop(); show(index); };
  chart.onclick = e => {
    const [lo, hi, left, right] = windowSpan;
    const s = lo + (hi-lo)*clamp((e.clientX-chart.getBoundingClientRect().left-left)/(right-left), 0, 1);
    seek(Math.round(s*50) - meta.first);
  };
  document.addEventListener("visibilitychange", () => { if (document.hidden) stop(); });
  window.addEventListener("keydown", e => {
    if (failed || !run || document.querySelector("dialog[open]") || e.altKey || e.ctrlKey || e.metaKey ||
        e.target.matches("button,input,select,summary")) return;
    if (e.code === "Space") { e.preventDefault(); play(); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault(); seek(index + (e.key === "ArrowLeft" ? -1 : 1));
    }
  });
  new ResizeObserver(() => { if (run) show(index); }).observe(chart);
  $("world").addEventListener("webglcontextlost", () => {
    stop(); orbit = null; assetButtons(false);
  });

  // Read-only audit snapshot of the actual applied pose, not the archive array.
  window.reachForceInspection = () => {
    if (!run || failed || $("app").inert) return null;
    const row = run.frames[index];
    return {run: run.run, slot: run.slot, seq: row[0], current: orbit?.inspect(),
      force: row[8] === null ? null : run.forces[row[8]], playing: !!animation,
      marker: currentMark, interval: windowSpan.slice(0, 2)};
  };
  window.LoadWiseRackTruck = async code => {
    try {
      if (!window.crypto?.subtle || !window.DecompressionStream) throw Error("Open in a recent desktop browser.");
      const skin = await unpack(code,book.truck);
      try { orbit = makeRackOrbit($("world"),skin); } catch { orbit = null; }
      assetButtons(!!orbit);
      const slot = location.hash.slice(1);
      await select(Object.hasOwn(book.slots,slot) ? slot : book.case);
    } catch (error) { fail(error); }
  };
})();
