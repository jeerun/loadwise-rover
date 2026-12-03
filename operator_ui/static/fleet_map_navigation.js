// Use the survey renderer's projection for gestures, vehicle pins and rack picking.
function installFleetMapNavigation({area, canvas, plan, enabled, project, getZoom, setView, rotate, orbitView, fit}) {
  const surface = "canvas,.fleetCarPin,.fleetStationPin,#pins .pin";
  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
  const point = event => [event.clientX, event.clientY];
  const midpoint = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  const distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const pointers = new Map();
  let ignoreClick = false;

  function center() {
    const box = area.getBoundingClientRect();
    return [box.left + area.clientWidth / 2, box.top + area.clientHeight / 2];
  }
  function navigate(from, to, factor = 1) {
    if (!enabled()) return;
    const origin = project(0, 0, .75), east = project(1, 0, .75), north = project(0, 1, .75);
    if (!origin || !east || !north) return;
    const ax = east[0] - origin[0], ay = east[1] - origin[1];
    const bx = north[0] - origin[0], by = north[1] - origin[1];
    const determinant = ax * by - ay * bx;
    if (Math.abs(determinant) < 1e-8) return;
    const zoom = getZoom(), scale = clamp(zoom * factor, .075, 1.7);
    if (scale === zoom && distance(from, to) === 0) return;
    const box = area.getBoundingClientRect(), middle = center();
    const dx = from[0] - box.left - origin[0] + (middle[0] - to[0]) * scale / zoom;
    const dy = from[1] - box.top - origin[1] + (middle[1] - to[1]) * scale / zoom;
    // Invert the existing projection at the camera's look-at height, including its
    // automatic framing offset. The ground point under the gesture stays anchored.
    setView((by * dx - bx * dy) / determinant, (ax * dy - ay * dx) / determinant, scale);
  }
  // Keep the original floor-camera and inspection gestures outside the fleet.
  for (const type of ["pointerdown", "pointermove", "pointerup", "pointercancel", "wheel", "keydown"]) {
    const old = canvas["on" + type];
    if (old) canvas["on" + type] = event => { if (!enabled()) old.call(canvas, event); };
  }
  area.addEventListener("wheel", event => {
    if (!enabled() || !event.target.closest(surface)) return;
    event.preventDefault();
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? area.clientHeight : 1;
    navigate(point(event), point(event), Math.exp(clamp(event.deltaY * unit * .002, -.9, .9)));
  }, {passive: false});
  area.addEventListener("pointerdown", event => {
    const hit = event.target.closest(surface);
    if (!enabled() || !hit || ![0, 2].includes(event.button) || pointers.size >= 2) return;
    if (!pointers.size) ignoreClick = false;
    const position = point(event);
    pointers.set(event.pointerId, {start: position, last: position, dragging: false,
      orbit: orbitView() && (event.button === 2 || event.shiftKey)});
    hit.setPointerCapture(event.pointerId);
    if (pointers.size === 2) {
      for (const pointer of pointers.values()) pointer.dragging = true;
      ignoreClick = true;
    }
  }, true);
  area.addEventListener("pointermove", event => {
    const pointer = pointers.get(event.pointerId);
    if (!pointer || !enabled()) return;
    const next = point(event);
    if (!pointer.dragging && distance(next, pointer.start) < 5) return;
    pointer.dragging = ignoreClick = true;
    const other = [...pointers.values()].find(p => p !== pointer);
    if (other) {
      const before = distance(pointer.last, other.last), after = distance(next, other.last);
      if (before > 3 && after > 3) {
        navigate(midpoint(pointer.last, other.last), midpoint(next, other.last), before / after);
      }
    } else if (pointer.orbit) {
      rotate(next[0] - pointer.last[0], next[1] - pointer.last[1]);
    } else {
      navigate(pointer.last, next);
    }
    pointer.last = next;
  }, true);
  area.addEventListener("pointerup", event => {
    if (!pointers.has(event.pointerId)) return;
    pointers.delete(event.pointerId);
    if (ignoreClick) event.stopImmediatePropagation();
  }, true);
  for (const type of ["pointercancel", "lostpointercapture"]) {
    area.addEventListener(type, event => pointers.delete(event.pointerId), true);
  }
  area.addEventListener("click", event => {
    if (enabled() && ignoreClick && event.detail && event.target.closest(surface)) {
      event.stopImmediatePropagation();
      event.preventDefault();
    }
  }, true);
  area.addEventListener("contextmenu", event => {
    if (enabled() && event.target.closest(surface)) event.preventDefault();
  });
  area.addEventListener("loadwise:map-zoom", event => navigate(center(), center(), event.detail));
  area.addEventListener("keydown", event => {
    if (!enabled() || ![canvas, plan].includes(event.target)) return;
    const delta = {ArrowLeft: [75, 0], ArrowRight: [-75, 0], ArrowUp: [0, 75], ArrowDown: [0, -75]}[event.key];
    if (delta) navigate(center(), center().map((v, i) => v + delta[i]));
    else if (["+", "=", "-"].includes(event.key)) navigate(center(), center(), event.key === "-" ? 1.3 : 1 / 1.3);
    else if (event.key === "Home" || (event.key === "Escape" && !area.closest(".mapExpanded"))) fit();
    else return;
    event.preventDefault();
  });
  plan.tabIndex = 0;
}
window.dispatchEvent(new Event("loadwise:map-navigation-ready"));
