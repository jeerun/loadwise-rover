/* Two independent shifts reuse the delivery scheduler. The browser decides
 * braking and occupancy. Neither run can see or send the operator's orders. */
function compareForkliftStops(create) {
  "use strict";
  const hz = 25, first = 166, last = 366, rest = 30, finish = 103, lead = 16;
  const ids = ["forklift", "forklift-2"];
  const stations = ["shipping", "packing"];
  const cached = new Map();
  // Adjacent scheduler samples at the bend, chosen by the host sweep.
  // The result still has to be calculated for each input.
  const bend = 253;
  function requireState(valid) {
    if (!valid) throw Error("This stop example needs two moving, loaded forklifts on the recorded Packing routes.");
  }
  function sample(a) {
    return {
      pos: a.xy.slice(), angle: a.angle, wheels: a.turnState,
      speed: a.turnState.speed, phase: a.operatorStop?.phase || "moving"
    };
  }
  function run(index) {
    requireState(Number.isInteger(index) && index>=first && index<=last);
    if (cached.has(index)) return cached.get(index);
    const m = create();
    const trucks = ids.map((id, i) => {
      const station_id = stations[i];
      requireState(m.dispatch(id, station_id, true, null, {
        station_id, cargo_id:"loaded-pallet", mass_kg:33, target_kind:"approach"
      }));
      return m.actors.get(id);
    });
    const orders = m.snapshot().history;
    requireState(orders.length===2 && orders.every((o,i) => o.vehicle===ids[i] &&
      o.mode==="RECORDED_QNX" && o.decision==="ADMIT" && o.from===(i?"storage":"packing") &&
      o.to===stations[i] && Number.isInteger(o.seq) && o.run_id && o.run_id===orders[0].run_id));
    const routes = trucks.map(a => a.job.route.xy_m);
    const frames = [];
    let previous, distance = 0, brake = 0;
    for (let tick = 0; tick<=index+finish; ++tick) {
      if (tick) m.update(1/hz);
      const t = tick-index;
      if (t < -lead) continue;
      requireState(trucks.every(a => a.load?.mass_kg === 33 && a.turnState));
      if (t===0) requireState(m.stop(ids[0]));
      const [one,two] = trucks.map(sample);
      if (t>0) brake+=Math.hypot(one.pos[0]-previous.one.pos[0],one.pos[1]-previous.one.pos[1]);
      if (t>=rest) requireState(one.phase==="held" && one.speed===0);
      if (t>rest) distance+=Math.hypot(two.pos[0]-previous.two.pos[0],two.pos[1]-previous.two.pos[1]);
      previous={one,two,clock:tick/hz,t,distance,brake};
      frames.push(previous);
    }
    const result={index,frames,orders,routes,distance,brake,waiting:previous.two.phase==="traffic-wait"};
    // Touch drags can visit all 201 times. Retain only the two possible
    // baselines and the current alternative.
    for (const key of cached.keys()) if (key!==first && key!==bend) cached.delete(key);
    cached.set(index,result);
    return result;
  }
  return {run,first,last,rest,finish,lead,hz,bend};
}
