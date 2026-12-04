(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const model = window.LoadWiseMixedTraffic;
  const scene = window.createMixedTrafficScene($("trafficScene"), JSON.parse($("trafficLayout").textContent));
  const play = $("trafficPlay"), scrub = $("trafficScrub");
  const phaseNames = {approach:"Approaching", braking:"Braking", holding:"Holding", crossing:"Crossing", docking:"Docking", arrived:"Arrived"};
  const signalNames = {clear:"Clear", occupied:"Occupied", confirming:"Confirming", unknown:"Unknown"};
  const cases = [
    ["crossing", "Delivery van", "A delivery van approaches from the west. Watch the robot yield and continue to Packing D."],
    ["clear", "Clear crossing", "The same route is open. Watch when the robot enters the crossing."],
    ["blind", "Sensor unavailable", "The van is visible on the map. The robot holds until it can confirm the crossing is clear."]
  ];
  let mode = "crossing", view = "map", time = 0;
  let playing = false, frame = 0, lastTick = 0;
  const cameras = Array.from(document.querySelectorAll("[data-view]"));
  const set = (node, text) => { if (node.textContent !== text) node.textContent = text; };
  const elapsed = seconds => seconds.toFixed(2) + " s";
  scrub.step = ".01";
  scrub.max = String(model.durationS);

  function draw() {
    const state = model.sample(time, mode);
    scene.render(state, view);
    const plan = scene.mode === "plan";
    if (plan) view = "map";
    for (const button of cameras) {
      button.disabled = plan && button.dataset.view === "onboard";
      button.setAttribute("aria-pressed", String(button.dataset.view === view));
    }
    set($("sceneLabel"), plan ? "2D plan · Browser simulation" : "Browser simulation");
    const viewpoint = view === "onboard" ? "Robot camera facing Packing D." : "Map of the Packing D crossing.";
    $("trafficScene").setAttribute("aria-label", viewpoint + (state.truck ? " A delivery van shares the crossing." : " The road is clear."));
    set($("trafficState"), phaseNames[state.phase]);
    set($("trafficReason"), state.reason);
    set($("stageStatus"), phaseNames[state.phase] + " · Signal " + state.signal);
    $("trafficDecision").dataset.permit = String(state.mayEnter);
    set($("trafficSpeed"), state.robot.speedMps.toFixed(2) + " m/s");
    set($("trafficSignal"), signalNames[state.signal]);
    set($("trafficClock"), elapsed(state.timeS));
    scrub.value = String(time);
    scrub.setAttribute("aria-valuetext", elapsed(state.timeS));
  }
  function transportText() {
    set(play, playing ? "Ⅱ Pause" : time >= model.durationS ? "↻ Replay" : "▶ Play");
  }
  function pause() {
    playing = false;
    cancelAnimationFrame(frame);
    transportText();
  }
  function tick(now) {
    if (!playing) return;
    time = Math.min(model.durationS, time + (now - lastTick) / 1000);
    lastTick = now;
    draw();
    if (time >= model.durationS) pause();
    else frame = requestAnimationFrame(tick);
  }
  function seek(value) {
    time = Math.min(model.durationS, Math.max(0, value));
    pause();
    draw();
  }
  function chooseCase(id) {
    mode = id;
    set($("caseBrief"), cases.find(([key]) => key === id)[2]);
    const events = $("trafficEvents");
    events.replaceChildren();
    const row = model.summary(mode);
    for (const [key, label] of [["brakeAtS","Braking begins"],["stopAtS","Robot stops"],["tailClearAtS","Van tail clears"],["releaseAtS","Crossing released"],["arrivalS","Robot arrives"]]) {
      const at = row[key];
      if (!Number.isFinite(at)) continue;
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.event = key;
      button.setAttribute("aria-label", label + " at " + elapsed(at));
      button.textContent = label;
      const stamp = document.createElement("small");
      stamp.textContent = elapsed(at);
      button.append(stamp);
      button.addEventListener("click", () => seek(at));
      events.append(button);
    }
    events.parentElement.hidden = !events.children.length;
    seek(0);
  }
  for (const [key, label] of cases) {
    const option = document.createElement("input"), field = document.createElement("label");
    option.type = "radio";
    option.name = "trafficCase";
    option.value = key;
    option.checked = key === mode;
    field.className = "case";
    field.append(option, label);
    $("trafficCases").append(field);
    option.addEventListener("change", () => { if (option.checked) chooseCase(key); });
  }
  for (const button of cameras) {
    button.addEventListener("click", () => {
      view = button.dataset.view;
      draw();
    });
  }
  play.addEventListener("click", () => {
    if (playing) { pause(); return; }
    if (time >= model.durationS) time = 0;
    playing = true;
    lastTick = performance.now();
    transportText();
    draw();
    frame = requestAnimationFrame(tick);
  });
  $("trafficRestart").addEventListener("click", () => seek(0));
  scrub.addEventListener("input", () => seek(scrub.valueAsNumber));
  document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
  new ResizeObserver(draw).observe($("trafficScene").parentElement);
  window.mixedTrafficInspection = () => ({mode, view, renderMode:scene.mode, playing,
    snapshot:model.sample(time, mode), summary:model.summary(mode)});
  chooseCase(mode);
})();
