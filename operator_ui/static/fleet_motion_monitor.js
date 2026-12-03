// The map's ETA is the browser scheduler's countdown to arrival at the bay.
// Native QNX route decisions are displayed separately in the same instrument.
function installFleetMotionMonitor(map, snapshot, vehicleName) {
  const monitor = document.createElement("details");
  monitor.id = "motionMonitor";
  monitor.open = true;
  const windowSeconds = 12;
  monitor.dataset.windowS = String(windowSeconds);
  monitor.innerHTML = `<summary aria-label="Arrival estimate and QNX route decisions">ETA &amp; QNX</summary>
    <div class="motionPanel">
      <div class="motionHeading"><span class="motionName"></span><strong class="motionReadout">—</strong></div>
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
      <div class="motionCommand"></div>
    </div>`;
  // Mobile map pins use the full projection. Keep the same instrument at its top edge.
  const narrow = matchMedia("(max-width: 640px)");
  function positionMonitor() {
    if (narrow.matches ? map.previousElementSibling === monitor : monitor.parentElement === map) return;
    const focused = monitor.contains(document.activeElement) ? document.activeElement : null;
    if (narrow.matches) map.before(monitor);
    else map.append(monitor);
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
  const updateCommands = installFleetCommandFeed(monitor.querySelector(".motionCommand"));
  const samples = [];
  let vehicleId, orderId, previousClock, scale = 1;
  function update() {
    if (!monitor.open || document.hidden || !document.body.matches('[data-fleet="true"]')) return;
    const state = snapshot();
    const actor = state.vehicles.find(vehicle => vehicle.id === state.selected);
    if (!actor) return;
    updateCommands(state);
    const clock = state.time_s;
    const changed = vehicleId !== actor.id || orderId !== actor.order_id || clock < previousClock;
    if (changed) {
      samples.length = 0;
      scale = 1;
      vehicleId = actor.id;
      orderId = actor.order_id;
      monitor.dataset.vehicle = vehicleId;
      monitor.dataset.order = orderId ?? "";
      name.textContent = vehicleName(vehicleId);
    }
    previousClock = clock;
    let eta = actor.eta_remaining_s;
    let time = clock;
    if (eta == null && orderId != null) {
      const arrival = state.history.find(row => row.vehicle === vehicleId && row.order === orderId)?.arrived_at;
      if (Number.isFinite(arrival)) {
        eta = 0;
        time = arrival;
      }
    }
    if (!Number.isFinite(eta)) {
      // An unscheduled wait has no ETA. Do not draw a line to zero.
      if (changed || monitor.dataset.eta !== "") {
        samples.length = 0;
        readout.textContent = "—";
        readout.title = "No scheduled arrival";
        line.setAttribute("points", "");
        area.setAttribute("d", "");
        marker.removeAttribute("cx");
        marker.removeAttribute("cy");
        scaleTop.textContent = "";
        plotTitle.textContent = name.textContent + " has no scheduled arrival.";
        monitor.dataset.eta = "";
        delete monitor.dataset.time;
        delete monitor.dataset.windowStart;
        delete monitor.dataset.scaleS;
      }
      return;
    }
    const previous = samples.at(-1);
    if (previous && time === previous.time && previous.eta === eta) return;
    // Leave an actual gap after a collapsed or backgrounded tab.
    if (previous && time - previous.time > 3) samples.length = 0;
    const left = time - windowSeconds;
    while (samples.length && samples[0].time < left) samples.shift();
    samples.push({time, eta});
    scale = Math.max(scale, Math.ceil(eta));
    const points = samples.map(sample => {
      const x = 1 + 118 * (sample.time - left) / windowSeconds;
      const y = 31 - 30 * sample.eta / scale;
      return [x.toFixed(2), y.toFixed(2)];
    });
    const trace = points.join(" ");
    const [lastX, lastY] = points.at(-1);
    line.setAttribute("points", trace);
    area.setAttribute("d", points.length > 1 ? "M" + trace + " V31 H" + points[0][0] + " Z" : "");
    marker.setAttribute("cx", lastX);
    marker.setAttribute("cy", lastY);
    const scaleLabel = scale + " s";
    if (scaleTop.textContent !== scaleLabel) scaleTop.textContent = scaleLabel;
    const display = eta.toFixed(1) + " s";
    if (display !== readout.textContent) readout.textContent = display;
    readout.title = "Simulation seconds until arrival at the bay";
    plotTitle.textContent = name.textContent + " arrival estimate, oldest to latest sample: " +
      samples[0].eta.toFixed(1) + " to " + display + ". Window 12 simulation seconds. Scale 0 to " + scaleLabel + ".";
    monitor.dataset.time = time;
    monitor.dataset.eta = eta;
    monitor.dataset.windowStart = left;
    monitor.dataset.scaleS = scale;
  }
  monitor.addEventListener("toggle", update);
  // The dispatcher's own clock accounts for pause, playback rate and practice.
  // Avoid triggering another render or attaching this instrument to its physics loop.
  window.setInterval(update, 175);
  update();
}
