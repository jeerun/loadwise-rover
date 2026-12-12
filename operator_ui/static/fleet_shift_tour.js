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
    ["Find a carton", "Find a box shows the shelf, tier and bay of each carton. Open it to inspect a box, then close it to return here.", ["#deliveryFindBox"]],
    ["Dispatch a vehicle", "Send one delivery with the form. For several destinations, open AI dispatch and describe the jobs in one sentence. Match the numbered routes to their receivers before confirming.", ["#deliverySend", "#deliveryAnother", "#deliveryTo"]],
    ["Open a front camera", "Open a vehicle camera to follow its route. The map thumbnail returns you to the same shift.", ["#fleetCameraBack", "[data-touch-vehicle-camera]", "#fleetCameraBrowse", "#mapSizeToggle"]],
    ["Track one truck or the fleet", "In ETA & QNX, choose In transit or a vehicle. The graph shows the browser’s arrival estimate. Each route decision identifies its recorded QNX reply.", ["#motionSource", "#motionMonitor > summary"]],
    ["Stop and resume", "Stop brakes the selected moving forklift. When it comes to rest, Resume continues its delivery. The map and camera follow the same truck.", ["#fleetCameraTruckStop", "#fleetMapTruckStop"]],
    ["Inspect the QNX proof", "QNX proof lists the recorded decisions. For a quick comparison, open Off-center pallet at the top. Switch to Both aligned to see which truck changes at the same instant.", ["#controlRoomProof"]]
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
    if (!target && title === "Stop and resume") {
      target = visible(["#deliverySend", "#deliveryAnother", "#deliveryTo", "#fleetCameraBack"]);
      text = "Send a pallet delivery and select its moving forklift. Stop and Resume appear on the map and in that truck’s front camera.";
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
    update();
    heading.focus({preventScroll:true});
  }
  launcher.onclick = open;
  return {open, update};
}
