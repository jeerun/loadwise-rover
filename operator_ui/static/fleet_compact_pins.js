// The rail tag is laid out last and must avoid the same fixed controls.
const fleetMapObstacles = "#fleetCameraPreviews button,#fleetCameraBrowse,.truckMotionControl,[data-touch-vehicle-camera],#factoryShelfPin,#rackFloorPin,#mapNavigation,#motionMonitor,#fleetSelectionRing,#mapCaption";

// Keep the button tethered to its projected position when several stops share a small map.
function compactFleetPins(layer, pins) {
  const moved = new Map();
  const clamp = (value, lo, hi) => Math.max(lo, Math.min(value, hi));
  const intersects = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
  // The camera dock can grow as more trucks leave. Place the fixed floor
  // callout first, then stations, then moving vehicles around those controls.
  const floor = layer.querySelector("#packingFloorPin");
  const ordered = [...pins.values()].sort((a,b) =>
    Number(b.hasAttribute("data-fleet-station")) - Number(a.hasAttribute("data-fleet-station")));
  if (floor) ordered.unshift(floor);
  function reset(pin) {
    const previous = moved.get(pin);
    if (!previous) return;
    previous.line.remove();
    pin.style.removeProperty("translate");
    if (pin === floor) pin.parentElement.style.removeProperty("--floor-leader");
    moved.delete(pin);
  }
  return function place(width) {
    // The rack, monitor and camera dock can cover stops at desktop widths too.
    if (layer.hidden) {
      for (const pin of moved.keys()) reset(pin);
      return;
    }
    const map = layer.parentElement;
    const bounds = layer.getBoundingClientRect();
    // A pair of touch labels can cover most of a short leg. Leave its path
    // visible, with each marker tethered to the original survey position.
    const occupied = Array.from(map.querySelectorAll(fleetMapObstacles+",.draftTrace.short"), el => el.getBoundingClientRect())
      .filter(r => r.width && r.height && intersects(r, bounds));
    // Read once before writing. Keep a station's enlarged touch area clear, too.
    const labels = ordered.map(pin => ({pin, box:pin.getBoundingClientRect()}));
    for (const {pin, box} of labels) {
      if (!box.width || !box.height) { reset(pin); continue; }
      const old = moved.get(pin);
      const pad = pin.hasAttribute("data-fleet-station") ? 7 : 2;
      const left = box.left - (old?.dx || 0) - pad, top = box.top - (old?.dy || 0) - pad;
      const w = box.width + 2 * pad, h = box.height + 2 * pad;
      const rect = (x,y) => ({left:x, top:y, right:x+w, bottom:y+h});
      const fits = r => r.left >= bounds.left && r.top >= bounds.top &&
        r.right <= bounds.right && r.bottom <= bounds.bottom && !occupied.some(other => intersects(r,other));
      let best = rect(left,top);
      if (!fits(best)) {
        // Retain a nearby offset while moving. After a resize, find the closest opening again.
        const prior = old?.width === width && Math.hypot(old.dx,old.dy) < 48 && rect(left+old.dx,top+old.dy);
        if (prior && fits(prior)) best = prior;
        else {
          let nearest = Infinity;
          const xs = [clamp(left,bounds.left,bounds.right-w), ...occupied.flatMap(r => [r.left-w,r.right])];
          const ys = [clamp(top,bounds.top,bounds.bottom-h), ...occupied.flatMap(r => [r.top-h,r.bottom])];
          for (const x of xs) for (const y of ys) {
            const distance = (x-left)**2 + (y-top)**2;
            if (distance >= nearest) continue;
            const candidate = rect(x,y);
            if (fits(candidate)) { nearest=distance; best=candidate; }
          }
        }
      }
      occupied.push(best);
      const dx = best.left-left, dy = best.top-top;
      if (Math.abs(dx)+Math.abs(dy)<0.1) { reset(pin); continue; }
      let line = old?.line;
      if (!line) {
        line = document.createElement("i");
        line.setAttribute("aria-hidden","true");
        line.style.cssText = "position:absolute;height:1px;background:#d7eadf;box-shadow:0 1px 1px #15222a;transform-origin:left center;pointer-events:none";
        layer.prepend(line);
      }
      pin.style.translate = dx+"px "+dy+"px";
      moved.set(pin,{dx,dy,line,width});
      const anchor = pin === floor ? pin.parentElement : pin;
      const x = parseFloat(anchor.style.left), y = parseFloat(anchor.style.top);
      const vx = clamp(x+bounds.left,best.left+pad,best.right-pad)-bounds.left-x;
      const vy = clamp(y+bounds.top,best.top+pad,best.bottom-pad)-bounds.top-y;
      line.style.left=x+"px"; line.style.top=y+"px"; line.style.width=Math.hypot(vx,vy)+"px";
      const angle = Math.atan2(vy,vx)+"rad";
      line.style.transform="rotate("+angle+")";
      if (pin === floor) anchor.style.setProperty("--floor-leader",angle);
    }
  };
}
