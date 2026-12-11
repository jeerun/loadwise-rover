// Keep the button tethered to its projected position when several stops share a small map.
function compactFleetPins(layer, pins) {
  const moved = new Map();
  const clamp = (value, lo, hi) => Math.max(lo, Math.min(value, hi));
  const intersects = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
  function reset(pin) {
    const previous = moved.get(pin);
    if (!previous) return;
    previous.line.remove();
    pin.style.removeProperty("translate");
    moved.delete(pin);
  }
  return function place(width) {
    if (width > 374 || layer.hidden) {
      for (const pin of moved.keys()) reset(pin);
      return;
    }
    const map = layer.parentElement;
    const bounds = layer.getBoundingClientRect();
    const occupied = Array.from(map.querySelectorAll(
      "#fleetCameraPreviews button,#fleetCameraBrowse,.truckMotionControl,#packingFloorPin,#rackFloorPin,#mapNavigation"
    ), el => el.getBoundingClientRect()).filter(r => r.width && r.height && intersects(r, bounds));
    // Read once before writing. Keep a station's enlarged touch area clear, too.
    const labels = Array.from(pins.values(), pin => ({pin, box:pin.getBoundingClientRect()}));
    labels.sort((a,b) => Number(b.pin.hasAttribute("data-fleet-station")) - Number(a.pin.hasAttribute("data-fleet-station")));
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
        // Prefer the previous side of the marker while moving along an aisle.
        const prior = old && rect(left+old.dx,top+old.dy);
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
      moved.set(pin,{dx,dy,line});
      const x = parseFloat(pin.style.left), y = parseFloat(pin.style.top);
      const vx = clamp(x+bounds.left,best.left+pad,best.right-pad)-bounds.left-x;
      const vy = clamp(y+bounds.top,best.top+pad,best.bottom-pad)-bounds.top-y;
      line.style.left=x+"px"; line.style.top=y+"px"; line.style.width=Math.hypot(vx,vy)+"px";
      line.style.transform="rotate("+Math.atan2(vy,vx)+"rad)";
    }
  };
}
