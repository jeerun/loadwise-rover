// The map's ETA is the browser scheduler's countdown to arrival at the bay.
// Native QNX route decisions are displayed separately in the same instrument.
function installFleetMotionMonitor(map, snapshot, vehicleName, stationLabel, receiverHold) {
  const monitor = document.createElement("details");
  monitor.id = "motionMonitor";
  monitor.open = true;
  const windowSeconds = 12;
  monitor.dataset.windowS = String(windowSeconds);
  monitor.innerHTML = `<summary aria-label="Arrival estimate and QNX route decisions">ETA &amp; QNX</summary>
    <div class="motionPanel">
      <div class="motionSourceBar"><label class="motionSourceLabel" for="motionSource">Track</label>
        <select id="motionSource" aria-label="Telemetry source"><option value="follow">Follow selection</option><option value="moving">All moving</option></select>
        <span class="motionPaused" hidden>Shift paused</span></div>
      <div class="motionHeading"><span class="motionName"></span><strong class="motionReadout">—</strong></div>
      <div class="motionJob" hidden>
        <span class="motionRoute"></span><strong class="motionPhase" role="status"></strong>
        <span class="motionEventTime" title="Seconds since the start of the browser shift" hidden></span>
      </div>
      <div class="motionChart">
        <svg class="motionPlot" viewBox="0 0 120 32" preserveAspectRatio="none" role="img" aria-labelledby="arrivalTraceTitle">
          <title id="arrivalTraceTitle">No scheduled arrival</title>
          <defs><linearGradient id="arrivalTraceFill" x2="0" y2="1" gradientUnits="objectBoundingBox">
            <stop offset="0" stop-color="#45d8c4" stop-opacity=".34"/><stop offset="1" stop-color="#45d8c4" stop-opacity=".04"/>
          </linearGradient></defs>
          <path class="motionGrid" d="M1 1H119 M1 16H119 M30.5 1V31 M60 1V31 M89.5 1V31"></path>
          <path class="motionAxis" d="M1 31H119"></path>
          <path class="motionArea" fill="url(#arrivalTraceFill)" d=""></path>
          <polyline points=""></polyline><circle class="motionMarker" r="2"></circle>
        </svg>
        <span class="motionScale" aria-hidden="true"><span class="motionScaleTop"></span><span>0 s</span></span>
        <span class="motionEmpty" aria-hidden="true">No ETA yet</span>
      </div>
      <span class="motionMetric">−12 sim s</span><span class="motionTime">Latest</span>
      <div class="motionFleetRows" hidden><p class="motionFleetEmpty">No vehicles moving</p></div>
      <div class="motionCommand"></div>
    </div>`;
  // Mobile map pins use the full projection. Keep the same instrument at its top edge.
  const narrow = matchMedia("(max-width: 640px)");
  const source = monitor.querySelector("#motionSource");
  for (const option of document.getElementById("fleetVehicle").options) source.add(new Option(option.text, option.value));
  let cameraVehicle = null;
  function positionMonitor() {
    const slot = cameraVehicle && document.getElementById("fleetCameraMonitor");
    const besideMap = !slot && (narrow.matches || Boolean(map.closest(".workspace.mapExpanded")));
    const parent = slot || (besideMap ? map.parentElement : map);
    monitor.dataset.context = slot ? "camera" : "map";
    source.options[0].text = slot ? "Follow camera" : "Follow selection";
    if (monitor.parentElement === parent && (!besideMap || map.previousElementSibling === monitor)) return;
    const focused = monitor.contains(document.activeElement) ? document.activeElement : null;
    if (besideMap) map.before(monitor);
    else parent.append(monitor);
    if (focused) focused.focus({preventScroll: true});
  }
  positionMonitor();
  narrow.addEventListener("change", positionMonitor);
  const name = monitor.querySelector(".motionName");
  const readout = monitor.querySelector(".motionReadout");
  const line = monitor.querySelector("polyline");
  const area = monitor.querySelector(".motionArea");
  const marker = monitor.querySelector(".motionMarker");
  const scaleTop = monitor.querySelector(".motionScaleTop");
  const plotTitle = monitor.querySelector("#arrivalTraceTitle");
  const work = monitor.querySelector(".motionJob");
  const route = work.querySelector(".motionRoute");
  const phase = work.querySelector(".motionPhase");
  const eventTime = work.querySelector(".motionEventTime");
  const timeLabel = monitor.querySelector(".motionTime");
  const updateCommands = installFleetCommandFeed(monitor.querySelector(".motionCommand"));
  const updateWire = installFleetWireConsole(monitor, vehicleName);
  const pausedNotice = monitor.querySelector(".motionPaused");
  const fleetRows = monitor.querySelector(".motionFleetRows");
  const fleetEmpty = monitor.querySelector(".motionFleetEmpty");
  const traces = new Map();
  const buttons = new Map();
  const latestRow = new Map();
  let previousClock, previousCount = 0, drawn;
  function setText(node, value) {
    if (node.textContent !== value) node.textContent = value;
  }
  function jobProgress(state, actor, row) {
    if (actor.state === "Requesting") return ["requesting", "Requesting route"];
    if (actor.state === "Live hold") return ["unavailable", "No verified QNX reply"];
    if (!row) return ["idle", ""];
    if (row.cancelled_at != null) return ["cancelled", "Cancelled"];
    if (row.decision === "HOLD") return ["held", "Route held"];
    if (row.placed_at != null) return ["placed", "Placed"];
    if (row.placement_started_at != null) return ["placing", "Placing load"];
    if (row.arrived_at != null) {
      if (row.manifest?.cargo_id === "travel") return ["visit-complete", "Visit complete"];
      if (actor.place_option) return ["awaiting-unload", "Arrived · " + (receiverHold(state, actor) || "Waiting to unload")];
      return ["arrived", actor.cargo_aboard ? "Arrived · Load aboard" : "Arrived"];
    }
    if (actor.handling?.phase === "pickup") return ["pickup", "Picking up"];
    if (actor.state === "Waiting") return ["waiting", actor.wait_for ? "Waiting for " + vehicleName(actor.wait_for) : "Waiting to move"];
    return actor.state === "Moving" ? ["en-route", "En route"] : ["assigned", "Assigned"];
  }
  // A trace belongs to one vehicle's order. Switching the instrument only changes
  // which traces are painted, so a newly inspected vehicle has its own history.
  function sample(actor, row, clock) {
    const order = row?.order ?? actor.order_id;
    let trace = traces.get(actor.id);
    if (!trace || trace.order !== order) {
      trace = {order, samples:[], scale:1};
      traces.set(actor.id, trace);
    }
    let eta = actor.eta_remaining_s;
    let time = clock;
    if (eta == null && Number.isFinite(row?.arrived_at)) {
      eta = 0;
      time = row.arrived_at;
    }
    const samples = trace.samples;
    if (!Number.isFinite(eta)) {
      samples.length = 0;
      trace.scale = 1;
      return trace;
    }
    const last = samples.at(-1);
    if (last?.time === time && last.eta === eta) return trace;
    // No synthetic points across time spent collapsed or in a background tab.
    if (last && (time - last.time > 3 || time < last.time)) samples.length = 0;
    else if (last?.time === time) samples.pop();
    while (samples.length && samples[0].time < time - windowSeconds) samples.shift();
    samples.push({time, eta});
    trace.scale = Math.max(trace.scale, Math.ceil(eta));
    return trace;
  }
  function points(trace) {
    const last = trace.samples.at(-1);
    return trace.samples.map(({time, eta}) => [
      (1 + 118 * (time - (last.time - windowSeconds)) / windowSeconds).toFixed(2),
      (31 - 30 * eta / trace.scale).toFixed(2)
    ]);
  }
  function stamp(node, trace) {
    const last = trace.samples.at(-1);
    node.dataset.eta = last?.eta ?? "";
    if (last) {
      node.dataset.time = last.time;
      node.dataset.windowStart = last.time - windowSeconds;
      node.dataset.scaleS = trace.scale;
    } else {
      delete node.dataset.time;
      delete node.dataset.windowStart;
      delete node.dataset.scaleS;
    }
  }
  function paintVehicle(state, actor, row, trace) {
    monitor.dataset.vehicle = actor.id;
    monitor.dataset.order = trace.order ?? "";
    setText(name, vehicleName(actor.id));
    const [phaseKey, phaseLabel] = jobProgress(state, actor, row);
    monitor.dataset.phase = phaseKey;
    work.hidden = phaseKey === "idle";
    setText(phase, phaseLabel);
    setText(route, row ? "Order " + row.order + " · " + stationLabel(row.from) + " → " + stationLabel(row.to) : "");
    const arrived = Number.isFinite(row?.arrived_at);
    const stamps = arrived ? "Arrived " + row.arrived_at.toFixed(1) + " s" +
      (Number.isFinite(row.placed_at) ? " · Placed " + row.placed_at.toFixed(1) + " s" : "") : "";
    eventTime.hidden = !arrived;
    setText(eventTime, stamps);
    readout.hidden = arrived;
    setText(timeLabel, arrived ? "Arrival" : "Latest");
    const last = trace.samples.at(-1);
    if (drawn && drawn.trace === trace && drawn.last === last) return;
    drawn = {trace, last};
    stamp(monitor, trace);
    if (!last) {
      readout.textContent = "—";
      readout.title = "No scheduled arrival";
      line.setAttribute("points", "");
      area.setAttribute("d", "");
      marker.removeAttribute("cx");
      marker.removeAttribute("cy");
      scaleTop.textContent = "";
      plotTitle.textContent = name.textContent + " has no scheduled arrival.";
      return;
    }
    const coords = points(trace);
    const path = coords.join(" ");
    const [x, y] = coords.at(-1);
    line.setAttribute("points", path);
    area.setAttribute("d", coords.length > 1 ? "M" + path + " V31 H" + coords[0][0] + " Z" : "");
    marker.setAttribute("cx", x);
    marker.setAttribute("cy", y);
    const scaleLabel = trace.scale + " s";
    setText(scaleTop, scaleLabel);
    const display = last.eta.toFixed(1) + " s";
    setText(readout, display);
    readout.title = "Simulation seconds until arrival at the bay";
    plotTitle.textContent = name.textContent + " arrival estimate, oldest to latest sample: " +
      trace.samples[0].eta.toFixed(1) + " to " + display + ". Window 12 simulation seconds. Scale 0 to " + scaleLabel + ".";
  }
  function paintMoving(records) {
    const wanted = new Set();
    for (const {actor, row, trace} of records) {
      wanted.add(actor.id);
      let entry = buttons.get(actor.id);
      if (!entry) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "motionFleetRow";
        button.dataset.vehicle = actor.id;
        button.innerHTML = '<span class="motionFleetName"></span><strong class="motionFleetEta"></strong>' +
          '<svg class="motionFleetPlot" viewBox="0 0 120 32" preserveAspectRatio="none" aria-hidden="true"><polyline points=""></polyline></svg>' +
          '<small class="motionFleetScale"></small>' +
          '<span class="motionFleetReply"></span>';
        const label = vehicleName(actor.id);
        button.querySelector(".motionFleetName").textContent = label;
        button.title = "Inspect " + label;
        button.addEventListener("click", () => {
          source.value = actor.id;
          source.focus({preventScroll:true});
          update();
        });
        entry = {button, line:button.querySelector("polyline"),
          eta:button.querySelector(".motionFleetEta"), scale:button.querySelector(".motionFleetScale"),
          reply:button.querySelector(".motionFleetReply")};
        fleetRows.append(button);
        buttons.set(actor.id, entry);
      }
      const verified = fleetRouteReplyLabel(row);
      const {button} = entry;
      button.dataset.order = trace.order ?? "";
      button.dataset.seq = verified ? row.seq : "";
      button.dataset.run = verified ? row.run_id : "";
      button.dataset.decision = verified ? row.decision : "";
      setText(entry.reply, verified || "No verified reply");
      const last = trace.samples.at(-1);
      if (entry.trace === trace && entry.last === last) continue;
      entry.trace = trace;
      entry.last = last;
      stamp(button, trace);
      setText(entry.eta, last ? last.eta.toFixed(1) + " s" : "No scheduled ETA");
      setText(entry.scale, last ? "12 sim s · ETA scale 0–" + trace.scale + " s" : "");
      entry.line.setAttribute("points", points(trace).join(" "));
    }
    for (const [id, entry] of buttons) {
      if (wanted.has(id)) continue;
      if (entry.button === document.activeElement) source.focus({preventScroll:true});
      entry.button.remove();
      buttons.delete(id);
    }
    fleetEmpty.hidden = records.length > 0;
  }
  function resetTracking() {
    traces.clear();
    latestRow.clear();
    previousCount = 0;
    drawn = null;
    source.value = "follow";
  }
  function update() {
    if (!monitor.open || document.hidden || !document.body.matches('[data-fleet="true"]')) return;
    const state = window.fleetTelemetrySnapshot?.() || snapshot();
    if (state.time_s < previousClock || state.history.length < previousCount) resetTracking();
    // Orders append to the journal. Read the current snapshot at the indexed
    // position so later arrival, placement and cancellation stamps stay fresh.
    for (let i = previousCount; i < state.history.length; ++i) latestRow.set(state.history[i].vehicle, i);
    previousClock = state.time_s;
    previousCount = state.history.length;
    monitor.dataset.paused = String(Boolean(state.paused));
    pausedNotice.hidden = !state.paused;
    const records = state.vehicles.map(actor => {
      const recent = state.history[latestRow.get(actor.id)];
      const cancelled = actor.order_id == null && actor.state === "Ready" && recent?.cancelled_at != null;
      const matched = actor.order_id != null && recent?.order === actor.order_id &&
        recent.seq === actor.seq && recent.run_id === actor.run_id && recent.mode === actor.authority &&
        recent.decision === actor.decision;
      const row = cancelled || matched ? recent : null;
      return {actor, row, trace:sample(actor, row, state.time_s)};
    });
    const mode = ["follow", "moving"].includes(source.value) ? source.value : "vehicle";
    monitor.dataset.mode = mode;
    fleetRows.hidden = mode !== "moving";
    if (mode === "moving") {
      const moving = records.filter(({actor}) => actor.state === "Moving");
      paintMoving(moving);
      const replies = moving.map(record => record.row).filter(fleetRouteReplyLabel);
      updateCommands(state, null, null, replies);
      updateWire(state, replies);
      monitor.dataset.vehicle = "";
      monitor.dataset.order = "";
      monitor.dataset.phase = moving.length ? "en-route" : "idle";
      if (drawn) {
        stamp(monitor, {samples:[]});
        drawn = null;
      }
      return;
    }
    const id = mode === "follow" ? cameraVehicle || state.selected : source.value;
    const record = records.find(({actor}) => actor.id === id);
    if (!record) return;
    updateCommands(state, record.actor, record.row);
    updateWire(state, fleetRouteReplyLabel(record.row) ? [record.row] : []);
    paintVehicle(state, record.actor, record.row, record.trace);
  }
  source.addEventListener("change", update);
  monitor.addEventListener("toggle", update);
  document.addEventListener("loadwise:camera-vehicle", event => {
    cameraVehicle = event.detail.vehicle;
    positionMonitor();
    update();
  });
  document.addEventListener("loadwise:map-expanded", () => { positionMonitor(); update(); });
  // An explicit restart may happen at the same clock value with no orders.
  document.getElementById("fleetReset")?.addEventListener("click", resetTracking);
  window.setInterval(update, 175);
  update();
}
