// Compare independent QNX-commanded missions and the stationary, host-driven Gazebo cycle.
window.loadwiseLiftDesk = function (data, navigate) {
  const trials = data.trials, clips = {...data.media, cycle:data.media["fork-cycle"] || data.media.cycle}, heights = ["low", "high"];
  const dialog = document.createElement("dialog");
  dialog.className = "lift-desk";
  dialog.setAttribute("aria-labelledby", "lift-heading");
  dialog.innerHTML = `
    <header class="lift-header">
      <div><p class="lift-kicker">LoadWise Rover / Recorded replay</p><h2 id="lift-heading">Lift &amp; compare</h2></div>
      <button type="button" class="lift-close" aria-label="Close lift comparison">Close <span aria-hidden="true">×</span></button>
    </header>
    <div class="lift-body">
      <nav class="lift-modes" aria-label="Lift experiment">
        <button type="button" data-mode="platform">Onboard platform</button>
        <button type="button" data-mode="missions">Forklift missions</button>
        <button type="button" data-mode="cycle">Forklift station</button>
      </nav>
      <div class="lift-intro"><p class="lift-scope"></p>
        <div class="lift-select" role="group" aria-label="Visible native recordings">
          <button type="button" data-height="both">Side by side</button>
          <button type="button" data-height="low">Low</button><button type="button" data-height="high">High</button>
        </div>
      </div>
      <div class="lift-platform">
        <div class="lift-platform-camera"><span class="lift-platform-camera-label"></span><button type="button" class="lift-linkage" hidden>Inspect linkage</button></div>
        <aside class="lift-platform-rail">
          <p class="lift-kicker">Onboard carriage travel</p><p class="lift-stroke"><strong></strong> <small>mm</small></p>
          <p class="lift-platform-phase"></p>
          <div class="lift-platform-runs" role="group" aria-label="Recorded platform mission">
            <button type="button" data-platform-run="low">Low run</button><button type="button" data-platform-run="high">High run</button>
          </div>
          <dl><div><dt>Deck height</dt><dd data-platform="deck"></dd></div>
          <div><dt>Cargo center height</dt><dd data-platform="cargo"></dd></div>
          <div><dt>Loaded COM at carry</dt><dd data-platform="com"></dd></div></dl>
        </aside>
      </div>
      <div class="lift-grid"></div>
      <div class="lift-cycle" hidden>
        <div class="lift-cycle-media"></div>
        <div class="lift-cycle-readings">
          <p class="lift-kicker">Gazebo / Host reference</p><h3 class="lift-cycle-phase"></h3>
          <dl><div><dt>Carriage travel</dt><dd data-reading="carriage"></dd></div>
          <div><dt>Pallet clearance</dt><dd data-reading="clearance"></dd></div>
          <div><dt>Carriage target</dt><dd data-reading="target"></dd></div></dl>
        </div>
      </div>
      <div class="lift-timeline">
        <button type="button" class="lift-play">Play</button><input type="range" aria-label="Recorded simulation time">
        <output class="lift-clock"></output>
      </div>
      <div class="lift-cues" role="group" aria-label="Recorded events"></div>
      <div class="lift-pair"></div>
      <p class="lift-note"></p>
      <details class="lift-details"><summary>Measurements &amp; evidence</summary>
        <div class="lift-evidence"></div>
        <div class="lift-links"><button type="button" class="lift-save">Export telemetry ↓</button>
        <button type="button" class="lift-rack">Compare fixed rack profiles →</button></div>
      </details>
      <p class="lift-error" role="alert" hidden></p>
    </div>`;
  document.getElementById("warehouse-panel").append(dialog);
  const get = selector => dialog.querySelector(selector);
  const all = selector => [...dialog.querySelectorAll(selector)];
  const grid = get(".lift-grid"), timeline = get("input"), error = get(".lift-error");
  const subset = () => height === "both" ? heights : [height];
  const button = (label, fn) => {
    const node = document.createElement("button"); node.type = "button"; node.textContent = label;
    node.addEventListener("click", fn); return node;
  };
  const mm = metres => Math.round(metres * 1000) + " mm";
  const cards = Object.fromEntries(heights.map(key => {
    const item = document.createElement("article"), record = trials[key];
    item.className = "lift-card"; item.dataset.trial = key; item.dataset.run = record.run;
    item.innerHTML = `<header><h3></h3><span class="lift-command"></span></header>
      <div class="lift-screen"><video muted playsinline preload="none"></video><span class="lift-phase"></span></div>
      <dl><div><dt>Carriage</dt><dd data-reading="carriage"></dd></div>
      <div><dt>Pallet clearance</dt><dd data-reading="clearance"></dd></div>
      <div><dt>Ground speed</dt><dd data-reading="speed"></dd></div></dl>`;
    item.querySelector("h3").textContent = key === "low" ? "Low carry" : "High carry";
    item.querySelector(".lift-command").textContent = mm(record.target_m) + " target";
    const video = item.querySelector("video"); video.muted = true;
    let section;
    if (!clips[key]) {
      video.hidden = true; section = document.createElement("canvas");
      section.setAttribute("role","img"); section.setAttribute("aria-label","Measured height section of the forklift and pallet");
      item.querySelector(".lift-screen").prepend(section);
    }
    video.setAttribute("aria-label", (key === "low" ? "Low" : "High") + " carry, recorded Gazebo poses");
    grid.append(item); return [key, {item, video, section}];
  }));
  const cycle = data.cycle, cycleHost = get(".lift-cycle-media"), platform = data.platform;
  const platformMedia = {}, platformHost = get(".lift-platform-camera");
  let platformHeight = "high", linkageOn = false;
  for (const key of heights) {
    const clip = platform.trials[key].media || (key === "high" ? platform.media : null);
    if (!clip) continue;
    const v = document.createElement("video");
    v.muted = true; v.playsInline = true; v.preload = "none"; v.hidden = true;
    v.setAttribute("aria-label", (key === "low" ? "Low" : "High") + " onboard platform, recorded Gazebo poses");
    platformHost.prepend(v); platformMedia[key] = {clip,video:v};
  }
  const platformDiagram = document.createElement("canvas"); platformDiagram.setAttribute("role","img");
  platformDiagram.setAttribute("aria-label","Onboard lift side elevation using recorded deck and cargo heights");
  platformHost.prepend(platformDiagram);
  const linkagePicture = document.createElement("img"); linkagePicture.hidden = true;
  linkagePicture.className="lift-platform-still"; linkagePicture.alt="Detail of the visual lift linkage at its recorded partial stroke";
  platformHost.insertBefore(linkagePicture,get(".lift-platform-camera-label"));
  let cycleVideo, diagram;
  if (clips.cycle) {
    cycleVideo = document.createElement("video"); cycleVideo.muted = true;
    cycleVideo.playsInline = true; cycleVideo.preload = "none";
    cycleVideo.setAttribute("aria-label", "Stationary lift and set-down, recorded Gazebo poses");
    cycleHost.append(cycleVideo);
  } else {
    diagram = document.createElement("canvas"); diagram.setAttribute("role", "img");
    diagram.setAttribute("aria-label", "Side elevation with measured fork travel and pallet clearance");
    const caption = document.createElement("span"); caption.textContent = "Measured side elevation";
    cycleHost.append(diagram, caption);
  }
  const mediaKeys = [...heights.filter(k => clips[k]), ...(cycleVideo ? ["cycle"] : []), ...Object.keys(platformMedia).map(k => "platform-" + k)];
  const videoFor = key => key.startsWith("platform-") ? platformMedia[key.slice(9)].video : key === "cycle" ? cycleVideo : cards[key].video;
  const clipFor = key => key.startsWith("platform-") ? platformMedia[key.slice(9)].clip : clips[key];
  const showing = () => {
    if (mode === "missions") return subset().filter(k => clips[k]);
    if (mode === "platform") return platformMedia[platformHeight] ? ["platform-" + platformHeight] : [];
    return cycleVideo ? ["cycle"] : [];
  };
  const platformRun = () => platform.trials[platformHeight];
  const platformExtent = Math.max(1,...heights.map(key => platform.trials[key].samples.reduce((maximum,s) => Math.max(maximum,s[3]+.16),0)));
  let mode = "platform", height = "both", time = platformRun().events.lift;
  let playing = false, generation = 0, animation = 0, wallOrigin = 0, origin = 0, nextCorrection = 0, lastDraw = -1;
  function interval() {
    if (mode !== "missions") {
      const rows = mode === "cycle" ? cycle.samples : platformRun().samples;
      return [rows[0][0], rows.at(-1)[0]];
    }
    const keys = subset();
    return [Math.max(...keys.map(k => clips[k]?.first_sim_time_s ?? trials[k].samples[0][0])), Math.max(...keys.map(k => trials[k].events.dock))];
  }
  function sample(rows, at) {
    let lo = 0, hi = rows.length;
    while (lo + 1 < hi) {
      const mid = (lo + hi) >> 1;
      if (rows[mid][0] <= at + 1e-6) lo = mid; else hi = mid;
    }
    return rows[lo];
  }
  const label = name => String(name).replaceAll("_", " ").replace(/^./, letter => letter.toUpperCase());
  // Each compressed frame has the source time first + index/fps. A shorter film holds its last pose.
  const clipTime = (key, at) => {
    const clip = clipFor(key);
    return clip.first_sim_time_s + Math.floor(Math.max(0, Math.min(at, clip.last_sim_time_s) - clip.first_sim_time_s) * clip.fps + 1e-6) / clip.fps;
  };
  function sync(key, at) {
    const video = videoFor(key), clip = clipFor(key);
    const wanted = Math.max(0, clipTime(key, at) - clip.first_sim_time_s);
    if (video.readyState >= 1 && Math.abs(video.currentTime - wanted) > (playing ? .09 : .001)) {
      video.parentElement.setAttribute("aria-busy","true");
      video.currentTime = wanted;
    } else if (!video.seeking && video.readyState >= 2) video.parentElement.setAttribute("aria-busy","false");
  }
  for (const key of mediaKeys) {
    const video = videoFor(key);
    video.addEventListener("loadedmetadata", () => { if (dialog.open && showing().includes(key)) sync(key, time); });
    const ready = () => { if(showing().includes(key) && !video.seeking && video.readyState >= 2) video.parentElement.setAttribute("aria-busy","false"); };
    video.addEventListener("seeked",ready); video.addEventListener("canplay",ready);
    video.addEventListener("error", () => {
      if (dialog.open && showing().includes(key)) {
        pause(); error.textContent = "This recording could not play in this browser. The measured telemetry is available below."; error.hidden = false;
      }
    });
  }
  function ensureMedia() {
    for (const key of showing()) {
      const video = videoFor(key), clip = clipFor(key);
      if (!video.hasAttribute("src")) {
        if (clip.poster) video.poster = clip.poster;
        video.parentElement.setAttribute("aria-busy","true"); video.preload = "auto"; video.src = clip.src;
      }
    }
  }
  function pause() {
    generation++; playing = false; cancelAnimationFrame(animation);
    for (const key of mediaKeys) videoFor(key).pause();
    get(".lift-play").textContent = "Play";
    dialog.dataset.playing = "false";
  }
  function draw() {
    const [start, end] = interval(); time = Math.max(start, Math.min(end, time));
    timeline.min = start; timeline.max = end; timeline.step = ".02"; timeline.value = time;
    timeline.setAttribute("aria-valuetext", time.toFixed(2) + " simulation seconds");
    get(".lift-clock").textContent = time.toFixed(2) + " / " + end.toFixed(2) + " s";
    if (mode === "missions") {
      for (const key of subset()) {
        const record = trials[key], {item} = cards[key];
        const shown = Math.min(record.events.dock, time), row = sample(record.samples, shown);
        item.dataset.sampleTime = row[0]; item.dataset.pictureTime = clips[key] ? clipTime(key, shown) : row[0];
        const phase = shown >= record.events.dock ? "Docked" : label(row[5]);
        item.querySelector(".lift-phase").textContent = cards[key].section ? phase + " · height section" : phase + " · frame " + clipTime(key,shown).toFixed(2) + " s";
        if (cards[key].section) drawLiftElevation(cards[key].section,row);
        item.querySelector('[data-reading="carriage"]').textContent = mm(row[1]);
        item.querySelector('[data-reading="clearance"]').textContent = mm(row[2]);
        item.querySelector('[data-reading="speed"]').textContent = row[3].toFixed(2) + " m/s";
      }
    } else if (mode === "platform") {
      const run = platformRun(), row = sample(run.samples, time);
      const panel = get(".lift-platform"); panel.dataset.sampleTime = row[0]; panel.dataset.run = run.run;
      get(".lift-stroke strong").textContent = Math.round(row[1]*1000);
      const phases={settle:"Settling",lift:run.target_m > 0 ? "Raise & hold" : "Low deck hold",carry:"On route",dock:"Docked",lower:run.target_m > 0 ? "Lower & hold" : "Dock hold"};
      get(".lift-platform-phase").textContent = phases[row[4]] || label(row[4]);
      get('[data-platform="deck"]').textContent = mm(row[2]);
      get('[data-platform="cargo"]').textContent = mm(row[3]);
      get('[data-platform="com"]').textContent = mm(run.com_z_m);
      get(".lift-platform-camera-label").textContent = platformDiagram.hidden
        ? (platformHeight === "low" ? "Low" : "High") + " platform · frame " + clipTime("platform-" + platformHeight,time).toFixed(2) + " s"
        : "Measured side elevation · " + (platformHeight === "low" ? "Low" : "High") + " platform";
      if (linkageOn) get(".lift-platform-camera-label").textContent = "Linkage detail · " + row[0].toFixed(2) + " s · Visual mechanism";
      if (!platformDiagram.hidden) drawLiftElevation(platformDiagram, row, true);
    } else {
      const row = sample(cycle.samples, time), readings = get(".lift-cycle-readings");
      readings.dataset.sampleTime = row[0];
      readings.querySelector(".lift-cycle-phase").textContent = label(row[4]);
      for (const [key, value] of [["carriage",row[1]], ["clearance",row[2]], ["target",row[3]]])
        readings.querySelector('[data-reading="' + key + '"]').textContent = mm(value);
      if (diagram) drawLiftElevation(diagram, row);
    }
    get(".lift-play").textContent = playing ? "Pause" : time >= end ? "Replay" : "Play";
    dialog.dataset.playing = String(playing);
  }
  function seek(at) {
    setLinkage(false);
    pause(); const [start,end] = interval();
    time = Math.max(start, Math.min(end, at)); ensureMedia();
    for (const key of showing()) sync(key, time);
    draw();
  }
  async function play() {
    if (playing) { seek(time); return; }
    setLinkage(false);
    const [start, end] = interval();
    if (time >= end - .01) seek(start);
    ensureMedia(); error.hidden = true;
    const epoch = ++generation;
    const current = showing(), active = current.filter(key => time < clipFor(key).last_sim_time_s);
    for (const key of active) sync(key, time);
    try { await Promise.all(active.map(key => videoFor(key).play())); }
    catch (err) {
      if (generation === epoch) {
        pause(); error.hidden = false;
        error.textContent = "Playback paused. Scrub to inspect the recording, or select Play to retry.";
      }
      return;
    }
    if (generation !== epoch || !dialog.open) return;
    playing = true; wallOrigin = performance.now(); origin = time; nextCorrection = wallOrigin; lastDraw = -1; draw();
    const master = active.reduce((best, key) => !best || clipFor(key).last_sim_time_s > clipFor(best).last_sim_time_s ? key : best, null);
    function advance(now) {
      if (!playing || generation !== epoch) return;
      if (master) {
        const video = videoFor(master), clip = clipFor(master);
        time = video.ended ? end : clip.first_sim_time_s + Math.min(video.currentTime, clip.last_sim_time_s - clip.first_sim_time_s);
      } else time = origin + (now-wallOrigin)/1000;
      if (now >= nextCorrection) {
        for (const key of active) if (key !== master && time < clipFor(key).last_sim_time_s) sync(key,time);
        nextCorrection = now + 300;
      }
      if (time >= end - .0001) { seek(end); return; }
      if (now-lastDraw >= 32) { draw(); lastDraw = now; }
      animation = requestAnimationFrame(advance);
    }
    animation = requestAnimationFrame(advance);
  }
  function evidence() {
    const target = get(".lift-evidence"); target.replaceChildren();
    const summary = document.createElement("p");
    if (mode === "platform") summary.textContent = "The adjustable rover weighs " + platformRun().gross_kg + " kg loaded. Its QNX process controls drive and steering. The host applies finite force to raise or lower the deck. The fixed-rack warehouse cameras show a separate 48 kg vehicle configuration.";
    else if (mode === "cycle") summary.textContent = "Gazebo applies a bounded force to the carriage. The pallet moves through physical contact with the tines. Source times are simulation seconds.";
    else summary.textContent = "The 30 kg carton sits on a 3 kg pallet. Both missions used QNX for drive and steering, and host-controlled finite mast force. Each ended at the dock with the load on the tines.";
    target.append(summary);
    const pair = get(".lift-pair"); pair.replaceChildren();
    if (mode === "missions" || mode === "platform") {
      const table = document.createElement("table");
      table.innerHTML = "<thead><tr><th scope='col'>Measurement</th><th scope='col'>Low</th><th scope='col'>High</th></tr></thead>";
      const body = table.createTBody();
      const isPlatform = mode === "platform", records = isPlatform ? platform.trials : trials;
      const measures = isPlatform ? [
        ["Carriage target", r => mm(r.target_m)], ["Loaded COM height", r => mm(r.com_z_m)],
        ["Drive controller", r => r.producer], ["Outcome", r => r.outcome], ["Native run", r => r.run]
      ] : [
        ["Loaded COM height", r => mm(r.com_z_m)], ["Ready to carry", r => r.events.carry.toFixed(2) + " s"],
        ["Reached dock", r => r.events.dock.toFixed(2) + " s"], ["Peak drive target", r => r.peak_target_mps.toFixed(2) + " m/s"],
        ["Native run", r => r.run]
      ];
      for (const [name, format] of measures) {
        const row = body.insertRow(), heading = document.createElement("th"); heading.scope = "row"; heading.textContent = name; row.append(heading);
        for (const key of heights) row.insertCell().textContent = format(records[key]);
      }
      target.append(table);
      if (isPlatform) {
        const heading = document.createElement("h3"); heading.textContent = "Same route, two heights";
        pair.append(heading);
        const scores = document.createElement("table");
        scores.innerHTML = "<thead><tr><th scope='col'>Mission</th><th scope='col'>QNX turn target</th><th scope='col'>Measured turn</th><th scope='col'>Dock time</th></tr></thead>";
        const sbody = scores.createTBody();
        for (const key of heights) {
          const r = records[key], tr = sbody.insertRow(), th = document.createElement("th");
          th.scope="row"; th.textContent=key === "low" ? "Low platform" : "High platform"; tr.append(th); tr.dataset.result=key;
          for (const value of [r.turn.approved_mps.toFixed(2)+" m/s",r.turn.measured_mps.toFixed(2)+" m/s",r.events.dock.toFixed(2)+" s"])
            tr.insertCell().textContent=value;
        }
        pair.append(scores);
      }
    }
  }
  function refresh() {
    const missions = mode === "missions", onboard = mode === "platform";
    get(".lift-cycle").hidden = mode !== "cycle"; grid.hidden = !missions;
    get(".lift-platform").hidden = !onboard;
    get(".lift-pair").hidden = !onboard;
    platformDiagram.hidden = Boolean(platformMedia[platformHeight]);
    for (const [key,{video}] of Object.entries(platformMedia)) video.hidden = key !== platformHeight;
    get(".lift-linkage").hidden = !platformMedia[platformHeight]?.clip.detail;
    get(".lift-select").hidden = !missions;
    grid.classList.toggle("lift-solo", height !== "both");
    for (const key of heights) cards[key].item.hidden = !subset().includes(key);
    all("[data-mode]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
    all("[data-height]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.height === height)));
    all("[data-platform-run]").forEach(b => b.setAttribute("aria-pressed",String(b.dataset.platformRun === platformHeight)));
    get(".lift-scope").textContent = onboard ? platformRun().cargo_kg + " kg cargo · " + platformRun().gross_kg + " kg loaded rover · " + platformRun().producer
      : missions ? trials.low.gross_kg + " kg loaded forklift · " + trials.low.cargo_kg + " kg carton · Same route"
      : "Stationary forklift · Physical lift and set-down";
    const note = get(".lift-note"), lo = trials.low, hi = trials.high;
    note.textContent = onboard ? "Both trips carry the same cargo at the same lateral offset. The platform changes height while the rover holds position."
      : missions
      ? "The high run docked " + (hi.events.dock-lo.events.dock).toFixed(2) + " s later. Both reached the same " + lo.peak_target_mps.toFixed(2) + " m/s peak QNX drive target."
      : "The host drives the lift at the station. The paired QNX missions follow the rover from pickup to dock.";
    const events = platformRun().events;
    const raised = platformRun().target_m > 0;
    const marks = onboard ? [[raised ? "Raise" : "Hold low",events.lift],["Depart",events.carry],["Turn",platformRun().turn.time_s],["Dock",events.dock],[raised ? "Lower" : "Dock hold",events.lower],["Deck at rest",events.end]] :
      missions ? [["Start", interval()[0]], ["Lift begins", hi.events.lift], ["Low ready", lo.events.carry], ["High ready", hi.events.carry], ["Dock", interval()[1]]]
      : cycle.samples.filter((row,i,rows) => i === 0 || row[4] !== rows[i-1][4]).map(row => [label(row[4]),row[0]]);
    const cues = get(".lift-cues"); cues.replaceChildren();
    for (const [name, at] of marks) { const b = button(name, () => seek(at)); b.dataset.time = at; cues.append(b); }
    error.hidden = true; evidence();
    seek(time);
  }
  function setLinkage(visible) {
    linkageOn = visible; linkagePicture.hidden = !visible;
    get(".lift-linkage").setAttribute("aria-pressed",String(visible));
    get(".lift-linkage").textContent = visible ? "Return to film" : "Inspect linkage";
  }
  get(".lift-linkage").addEventListener("click",() => {
    if (linkageOn) { setLinkage(false); draw(); return; }
    const details=platformMedia[platformHeight].clip.detail;
    seek(details.time_s);
    linkagePicture.src=details.src;
    setLinkage(true); draw();
  });
  for (const b of all("[data-mode]")) b.addEventListener("click", () => {
    if (b.dataset.mode === mode) return;
    pause(); mode = b.dataset.mode;
    time = mode === "platform" ? platformRun().events.lift : mode === "missions" ? trials.high.events.carry : cycle.samples[0][0]; refresh();
  });
  all("[data-platform-run]").forEach(b => b.addEventListener("click", () => {
    if (platformHeight === b.dataset.platformRun) return;
    const prior = platformRun(), cue = ["lift","carry","dock","lower","end"].find(k => Math.abs(time-prior.events[k]) < .011);
    const turn = Math.abs(time-prior.turn.time_s) < .011;
    pause(); platformHeight=b.dataset.platformRun;
    if (cue) time = platformRun().events[cue];
    else if (turn) time = platformRun().turn.time_s;
    refresh();
  }));
  all("[data-height]").forEach(b => b.addEventListener("click", () => { if (height !== b.dataset.height) { height = b.dataset.height; refresh(); } }));
  timeline.addEventListener("input", () => seek(Number(timeline.value)));
  get(".lift-play").addEventListener("click", play);
  get(".lift-close").addEventListener("click", () => dialog.close());
  get(".lift-rack").addEventListener("click", () => { dialog.close(); navigate("rack"); });
  get(".lift-save").addEventListener("click", () => {
    const telemetry = r => Object.fromEntries(Object.entries(r).filter(([key]) => key !== "media"));
    const content = mode === "platform" ? {columns:["time_s","stroke_m","deck_z_m","cargo_z_m","phase"],
        track_columns:["time_s","speed_mps","approved_mps","proposed_mps","s_m","x_m","y_m","yaw_rad"],
        trials:Object.fromEntries(heights.map(k => [k,telemetry(platform.trials[k])]))}
      : mode === "missions" ? {columns:["time_s","fork_q_m","pallet_bottom_m","speed_mps","target_mps","phase","s_m"],trials}
      : {columns:["time_s","fork_q_m","pallet_bottom_m","target_m","phase"],cycle};
    const blob = new Blob([JSON.stringify({schema:"loadwise-lift-telemetry/1", mode, ...content})], {type:"application/json"});
    const url = URL.createObjectURL(blob), a = document.createElement("a");
    a.href = url; a.download = "loadwise-lift-" + mode + ".json"; a.click(); setTimeout(() => URL.revokeObjectURL(url), 10000);
  });
  dialog.addEventListener("close", pause);
  dialog.addEventListener("click", event => { if (event.target === dialog) { const r=dialog.getBoundingClientRect(); if (event.clientX<r.left || event.clientX>r.right || event.clientY<r.top || event.clientY>r.bottom) dialog.close(); } });
  document.addEventListener("visibilitychange", () => { if (document.hidden && dialog.open) seek(time); });
  const resize = new ResizeObserver(() => { if (dialog.open && (mode === "cycle" || mode === "platform")) draw(); });
  resize.observe(platformHost); if (diagram) resize.observe(cycleHost);
  // Height projection of actual sample coordinates. The vehicle frame stays fixed in this view.
  function drawLiftElevation(canvas, row, onboard = false) {
    const width = canvas.clientWidth, height = canvas.clientHeight;
    if (!width || !height) return;
    const ratio = Math.min(2, devicePixelRatio || 1), newWidth = Math.round(width*ratio), newHeight = Math.round(height*ratio);
    if (canvas.width !== newWidth || canvas.height !== newHeight) { canvas.width = newWidth; canvas.height = newHeight; }
    const c=canvas.getContext("2d"); c.setTransform(ratio,0,0,ratio,0,0);
    c.fillStyle="#1c292c"; c.fillRect(0,0,width,height);
    const extent = onboard ? platformExtent : 1.03;
    const floor=height*.78, scale=(height*.65)/extent, y=z=>floor-z*scale;
    const x=v=>width*v;
    const rect=(left,top,right,bottom,color)=>{c.fillStyle=color;c.fillRect(x(left),top,x(right-left),Math.max(1,bottom-top));};
    const line=(x1,y1,x2,y2,color,lineWidth=1)=>{c.beginPath();c.strokeStyle=color;c.lineWidth=lineWidth;c.moveTo(x1,y1);c.lineTo(x2,y2);c.stroke();};
    const circle=(cx,cy,r,fill)=>{c.beginPath();c.arc(cx,cy,r,0,2*Math.PI);c.fillStyle=fill;c.fill();};
    const font=Math.max(9,Math.min(12,width*.025)); c.font=font+"px Consolas, monospace";
    c.textAlign="right";
    for(let z=0;z<extent;z+=.10) {
      const major=Math.round(z*10)%2===0;
      line(x(.13),y(z),x(.91),y(z),major?"#415153":"#334346");
      if(major){c.fillStyle="#b3c0bb";c.fillText(Math.round(z*1000),x(.11),y(z)+3);}
    }
    c.fillStyle="#b3c0bb";c.fillText("mm",x(.11),height*.085);
    line(x(.13),floor,x(.92),floor,"#c0c9bc",2);
    const initial = onboard ? platformRun().samples[0][2] : .23;
    const wheels=onboard?[.30,.67]:[.22,.47],wheelR=.1*scale;
    rect(onboard ? .20 : .14,y(initial*.97),onboard ? .78 : .54,y(.10),"#b5c2bf");
    for(const w of wheels) {circle(x(w),floor-wheelR,wheelR,"#101b1e");circle(x(w),floor-wheelR,wheelR*.62,"#405252");circle(x(w),floor-wheelR,wheelR*.24,"#c6cfc0");}
    if(onboard) {
      const deck=y(row[2]), cargo=y(row[3]);
      for (const position of [.33,.64]) {
        rect(position,y(initial-.015),position+.035,y(.13),"#526869");
        rect(position+.008,deck,position+.027,y(initial-.016),"#dde2d7");
      }
      rect(.20,deck-2,.78,deck+3,"#e0a76a");
      const half = .08*scale;
      rect(.38,cargo-half,.65,cargo+half,"#c49b66");
      circle(x(.515),cargo,3.5,"#172529");
      line(x(.47),cargo,x(.56),cargo,"#efede0");
      line(x(.515),cargo-half*.7,x(.515),cargo+half*.7,"#efede0");
      line(x(.66),cargo,x(.85),cargo,"#b8c9be");
      line(x(.78),deck,x(.86),deck,"#efb474");
    } else {
      rect(.43,y(.90),.47,y(.11),"#b4c2bc");
      const fork=row[1], pallet=Math.max(0,row[2]);
      rect(.46,y(fork+.19),.50,y(fork+.04),"#edab56");
      rect(.49,y(fork+.060),.81,y(fork+.035),"#dfb87d");
      rect(.57,y(pallet+.102),.78,y(pallet+.082),"#bb8c59");
      for (const p of [.57,.66,.75]) rect(p,y(pallet+.082),p+.028,y(pallet),"#ad8153");
      rect(.58,y(pallet+.262),.77,y(pallet+.102),"#d9ad75");
      line(x(.675),y(pallet+.262),x(.675),y(pallet+.102),"#7f6443",2);
    }
  }
  return {
    open() {
      dialog.showModal(); refresh(); get(".lift-close").focus({preventScroll:true});
    },
    close() { if (dialog.open) dialog.close(); }
  };
};
