// Public control room walkthrough. Moving between steps never issues a vehicle command.
function installShiftTour(desk, tour, launcher, mark) {
  const byId = id => document.getElementById(id);
  const heading = byId("tourStep"), instruction = byId("tourInstruction");
  const show = byId("tourFocus"), end = byId("tourEnd");
  const previous = document.createElement("button"), next = document.createElement("button");
  previous.type = next.type = "button";
  previous.id = "tourPrevious";
  next.id = "tourNext";
  previous.textContent = "Back";
  show.before(previous);
  show.after(next);
  const steps = [
    ["Find a carton", "Find a box by rack, tier and bay. Close the picker to return.", ["#deliveryFindBox"]],
    ["Dispatch a vehicle", "Choose “Try all 5 robots” and check the numbered stops before you send. For your own request, use AI dispatch.", ["#dispatchConfirm", "#dispatchShift", "#deliverySend"]],
    ["Open a front camera", "Expand the map for all five cameras. Select a robot, then use the map thumbnail to return.", ["#fleetCameraBack", "[data-touch-vehicle-camera]", "#fleetCameraBrowse", "#mapSizeToggle"]],
    ["Track one truck or the fleet", "Choose In transit or one robot. The graph estimates arrival. Confirm each handoff to place a load.", ["#motionSource", "#motionMonitor > summary"]],
    ["Stop and resume", "Stop brakes the selected forklift. Resume after it stops. Watch the other robots on the map.", ["#fleetCameraTruckStop", "#fleetMapTruckStop"]],
    ["Inspect the QNX proof", "After dispatch, open Results and select a robot to see its reply. Explore other tests in “What QNX controls”.", ["#shiftResults", "#controlRoomProof"]]
  ];
  let index = 0, target = null, pending = 0;
  function visible(selectors) {
    for (const selector of selectors) {
      const element = document.querySelector(selector);
      if (element && !element.disabled && !element.closest("[inert]") && element.getClientRects().length &&
          getComputedStyle(element).visibility === "visible") return element;
    }
    return null;
  }
  function position() {
    if (tour.hidden || !target) return;
    const width = document.documentElement.clientWidth, height = innerHeight;
    const card = tour.getBoundingClientRect();
    const cameraBack = visible(["#fleetCameraBack"]);
    const protect = [target, cameraBack].filter(Boolean).map(el => el.getBoundingClientRect());
    // Keep both the highlighted button and the return-map thumbnail reachable.
    const corners = width > 640 ? ["bottom-right","top-right","bottom-left","top-left"] : ["bottom-left","top-left"];
    let best = corners[0], least = Infinity;
    for (const corner of corners) {
      const x = corner.endsWith("right") ? width - card.width - 10 : 10;
      const y = corner.startsWith("top") ? 10 : height - card.height - 10;
      const covered = protect.reduce((area, r, i) => area + (i ? 1 : 10) *
        Math.max(0, Math.min(x+card.width,r.right+5)-Math.max(x,r.left-5)) *
        Math.max(0, Math.min(y+card.height,r.bottom+5)-Math.max(y,r.top-5)), 0);
      if (covered < least) { best = corner; least = covered; }
      if (!covered) break;
    }
    if (tour.dataset.corner !== best) tour.dataset.corner = best;
  }
  function update() {
    if (tour.hidden) return;
    const [title, description, selectors] = steps[index];
    let text = description;
    target = visible(selectors);
    if (index === 1 && window.fleetTelemetrySnapshot?.().history.length && target?.id !== "dispatchConfirm") {
      target = visible(["#mapSizeToggle"]);
      text = "Orders sent. Expand the map to follow the fleet.";
    }
    if (!target && title === "Stop and resume") {
      target = visible(["#compareStops", "#deliverySend", "#deliveryAnother", "#deliveryTo", "#fleetCameraBack"]);
      text = target?.id === "compareStops" ? "Compare stops. Move the brake time for 01 and see when 02 must wait. No orders are sent." :
        "Send a pallet and select its moving forklift to use Stop and Resume.";
    }
    if (!target && document.querySelector(".workspace.mapExpanded")) {
      target = visible(["#fleetCameraBack", "#mapSizeToggle"]);
      text = "Return to the full control room to see this control. " + description;
    }
    const titleText = (index + 1) + " of " + steps.length + " · " + title;
    if (heading.textContent !== titleText) heading.textContent = titleText;
    if (instruction.textContent !== text) instruction.textContent = text;
    previous.disabled = index === 0;
    const action = index === steps.length - 1 ? "Finish" : "Next";
    if (next.textContent !== action) next.textContent = action;
    show.disabled = !target;
    tour.dataset.control = target?.id || target?.getAttribute("aria-label") || "";
    mark(target, index + 1);
    position();
  }
  function close() {
    if (tour.hidden) return;
    cancelAnimationFrame(pending);
    mark(null);
    tour.hidden = true;
    if (tour.parentElement !== desk) desk.prepend(tour);
    launcher.hidden = false;
    launcher.focus();
    window.removeEventListener("scroll", position, true);
    window.removeEventListener("resize", update);
    document.removeEventListener("loadwise:camera-vehicle", refresh);
    document.removeEventListener("loadwise:map-expanded", moveWithMap);
    document.removeEventListener("keydown", escape);
    document.removeEventListener("toggle", refresh, true);
    document.removeEventListener("focusin", refresh);
  }
  function refresh() {
    cancelAnimationFrame(pending);
    pending = requestAnimationFrame(update);
  }
  function moveWithMap(event) {
    // Expanded map makes the surrounding desk inert. Keep tour controls in its active subtree.
    (event.detail?.expanded ? byId("drawing") : document.body).append(tour);
    refresh();
  }
  function escape(event) {
    if (event.key === "Escape" && !event.defaultPrevented && !document.querySelector("dialog[open]")) close();
  }
  function move(delta) {
    index += delta;
    update();
    heading.focus({preventScroll:true});
  }
  previous.onclick = () => move(-1);
  next.onclick = () => index === steps.length - 1 ? close() : move(1);
  end.onclick = close;
  show.onclick = () => {
    if (!target) return;
    target.scrollIntoView({block:"center", inline:"nearest", behavior:"instant"});
    target.focus({preventScroll:true});
    position();
  };
  function open() {
    if (!tour.hidden) return;
    index = 0;
    // Expanded maps hide the normal desk. Keep the walkthrough usable in either view.
    document.body.append(tour);
    tour.hidden = false;
    launcher.hidden = true;
    window.addEventListener("scroll", position, {capture:true, passive:true});
    window.addEventListener("resize", update);
    document.addEventListener("loadwise:camera-vehicle", refresh);
    document.addEventListener("loadwise:map-expanded", moveWithMap);
    document.addEventListener("keydown", escape);
    document.addEventListener("toggle", refresh, true);
    // Lazy preview and confirmation focus the next control asynchronously.
    document.addEventListener("focusin", refresh);
    update();
    heading.focus({preventScroll:true});
  }
  launcher.onclick = open;
  return {open, update};
}
