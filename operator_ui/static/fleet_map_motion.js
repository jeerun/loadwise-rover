/* Survey-map overlay. Samples come from the running browser vehicles and use
   the same metre-to-screen projection as their selectable map pins. */
window.installFleetMapMotion = function installFleetMapMotion({layer, project}) {
  const ns = "http://www.w3.org/2000/svg";
  function element(tag, parent, attributes) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    parent.prepend(node);
    return node;
  }

  const overlay = element("svg", layer, {"aria-hidden":"true", focusable:"false", width:"100%", height:"100%"});
  overlay.style.cssText = "position:absolute;inset:0;pointer-events:none;overflow:hidden";

  const records = new Map();
  const horizon = 3.6; // seconds of actual motion retained on the map
  function createRecord(actor) {
    const group = element("g", overlay, {"data-motion-vehicle":actor.id, "stroke-linejoin":"round"});

    const arrow = element("path", group, {d:"M -8 -6 L 3 0 L -8 6 L -5.2 0 Z",
      fill:actor.color, stroke:"#182629", "stroke-width":2.3, "paint-order":"stroke"});
    const tail = element("path", group, {fill:"none", stroke:actor.color, "stroke-width":1.8,
      "stroke-linecap":"round"});
    const record = {group, tail, arrow, samples:[]};
    records.set(actor.id,record);
    return record;
  }

  function updateTrail(history, actor, time) {
    const last = history.at(-1);
    const [x,y] = actor.xy;
    // A reset, new dispatch, or jump in the sampled clock starts a new trace.
    const distance = last ? Math.hypot(x-last.x,y-last.y) : Infinity;
    if (last && (time < last.time || time-last.time > horizon || distance > 1)) {
      history.length = 0;
    }
    if (!history.length || distance >= .11) {
      history.push({x,y,angle:actor.angle,time});
    }
    while (history.length && time-history[0].time > horizon) history.shift();
  }

  // Sample the fleet clock even when a vehicle camera limits background map redraws.
  function sample(actors, time) {
    for (const actor of actors.values()) {
      const record = records.get(actor.id);
      if (actor.state === "Moving" && !(actor.turnState?.speed < .015)) {
        updateTrail((record || createRecord(actor)).samples, actor, time);
      } else if (record) {
        record.group.remove();
        records.delete(actor.id);
      }
    }
  }

  const pair = (x,y) => x.toFixed(1)+" "+y.toFixed(1);
  function draw(actors, time, width, height, perspective = false) {
    sample(actors, time);
    overlay.style.display = perspective ? "none" : "";
    if (perspective) return;
    // Plan and orbit have affine ground projections. Read the survey axes once
    // for every moving vehicle, even at high zoom or while orbiting the map.
    let origin, east, north;
    for (const [id,record] of records) {
      const actor = actors.get(id);
      if (!origin) {
        origin = project(0,0,.035); east = project(1,0,.035); north = project(0,1,.035);
        if (!origin || !east || !north) { overlay.style.visibility = "hidden"; return; }
        overlay.style.visibility = "visible";
      }
      const ex = east[0]-origin[0], ey = east[1]-origin[1], nx = north[0]-origin[0], ny = north[1]-origin[1];
      const [x,y] = actor.xy, px = origin[0]+ex*x+nx*y, py = origin[1]+ey*x+ny*y;
      const visible = px > -40 && px < width+40 && py > -40 && py < height+40;
      record.group.style.display = visible ? "" : "none";
      if (!visible) continue;
      const gear = actor.turnState?.gear ?? 1;
      const dx = gear*Math.cos(actor.angle), dy = gear*Math.sin(actor.angle);
      const vx = ex*dx+nx*dy, vy = ey*dx+ny*dy, scale = Math.hypot(vx,vy);
      if (scale < .001) { record.group.style.display = "none"; continue; }
      // Keep the chevron beyond the body in close view and readable on a phone.
      const lead = Math.max(12,actor.radius*scale+8);
      const tipX = px+vx/scale*lead, tipY = py+vy/scale*lead;
      record.arrow.setAttribute("transform",`translate(${pair(tipX,tipY)}) rotate(${Math.atan2(vy,vx)*180/Math.PI})`);

      // The pair of fine traces stops at the vehicle footprint. The swath
      // narrows towards its oldest point so recent movement reads at a glance.
      let left = "", right = "", started = false;
      for (const sample of record.samples) {
        if (Math.hypot(sample.x-x,sample.y-y) < actor.radius+.12) continue;
        const recency = Math.max(0,1-(time-sample.time)/horizon);
        const half = actor.radius*(.09+.30*recency);
        const sx = -Math.sin(sample.angle)*half, sy = Math.cos(sample.angle)*half;
        const lx = ex*sx+nx*sy, ly = ey*sx+ny*sy;
        const cx = origin[0]+ex*sample.x+nx*sample.y, cy = origin[1]+ey*sample.x+ny*sample.y;
        const verb = started ? "L" : "M";
        left += verb+pair(cx+lx,cy+ly);
        right += verb+pair(cx-lx,cy-ly);
        started = true;
      }
      const trail = left+right;
      if (record.tail.getAttribute("d") !== trail) record.tail.setAttribute("d",trail);
    }
  }
  return {sample, draw};
};

// A full dock can cover all the fixed offsets. Try the remaining corners
// of free space and keep the leader attached to the projected rail car.
window.freeRailSlot = function ([x,y], width, height, bounds, others) {
  const left = 2, right = bounds.width - width - 2;
  const top = 2, bottom = bounds.height - height - 2;
  const xs = [left, right], ys = [top, bottom];
  for (const b of others) {
    xs.push(b.left - bounds.left - width - 5, b.right - bounds.left + 5);
    ys.push(b.top - bounds.top - height - 5, b.bottom - bounds.top + 5);
  }
  let best, distance = Infinity;
  for (const u of xs) {
    if (u < left || u > right) continue;
    for (const v of ys) {
      if (v < top || v > bottom) continue;
      const dx = u + width / 2 - x, dy = v + 1.05 * height - y;
      const d = dx*dx + dy*dy;
      if (d >= distance) continue;
      const a = u + bounds.left, b = v + bounds.top;
      if (others.some(r => a + width + 4 >= r.left && a - 4 <= r.right &&
          b + height + 4 >= r.top && b - 4 <= r.bottom)) continue;
      best = [dx,dy];
      distance = d;
    }
  }
  return best;
};
