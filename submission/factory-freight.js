(() => {
'use strict';
const equipment={"rail":{"schema":"loadwise-square-overhead-rail/1","id":"court-freight","name":"Court freight shuttle","frame":"Existing square factory datum, metres, +X east, +Y north, +Z up. Both berths share the straight track. Positive speed is eastward.","track":{"x_m":[28.0,52.5],"center_y_m":12.34,"gauge_m":1.2,"beam_width_m":0.2,"beam_web_width_m":0.026,"beam_bottom_m":3.64,"running_surface_m":3.675,"beam_top_m":3.9,"upper_flange_thickness_m":0.024},"stations":[{"id":"west","name":"West receiving berth","x_m":30.45,"y_m":12.34,"s_m":0.0},{"id":"east","name":"East shipping berth","x_m":50.1,"y_m":12.34,"s_m":19.65}],"gantries":{"x_m":[29.55,34.35,39.05,45.3,52.05],"column_y_m":[9.7,15.2],"shoe_xy_m":[0.3,0.22],"column_xy_m":[0.2,0.16],"crossmember_width_m":0.18,"crossmember_bottom_m":3.98,"crossmember_top_m":4.21},"car":{"length_m":4.4,"width_m":1.65,"bottom_m":2.75,"deck_top_m":2.88,"top_m":3.88,"tare_design_kg":520,"design_payload_limit_kg":360,"bogie_center_offsets_x_m":[-1.5,1.5],"axle_offsets_x_m":[-0.18,0.18],"wheel_radius_m":0.065,"wheel_width_m":0.04,"wheel_offset_outboard_m":0.065,"pallets":[{"id":"P1","offset_xy_m":[-1.34,0],"size_xy_m":[1.2,0.8],"top_m":3.54,"design_loaded_kg":120},{"id":"P2","offset_xy_m":[0,0],"size_xy_m":[1.2,0.8],"top_m":3.54,"design_loaded_kg":120},{"id":"P3","offset_xy_m":[1.34,0],"size_xy_m":[1.2,0.8],"top_m":3.54,"design_loaded_kg":120}]},"control":{"step_s":0.02,"max_speed_mps":1.25,"acceleration_mps2":0.65,"service_brake_mps2":0.9,"emergency_brake_mps2":1.6,"berth_tolerance_m":0.025,"stopped_tolerance_mps":0.012,"max_observation_age_ms":100},"scope":"Proposed elevated section-to-section freight shuttle with three captive pallet loads. Masses are design allowances. Motion uses a finite straight-line kinematic model. Existing wheeled machines, ground routes and court equipment retain their registered positions. The survey assesses geometric clearances; structural strength, actual overhead hoisting and automated pallet transfer would require separate tests."},"feeder":{"schema":"loadwise-ground-freight/1","id":"ground-pallet-e-f","frame":"Metres. X east, Y north. The vehicle reference is the half-length envelope centre at floor z=0; yaw positive counterclockwise from +X.","stations":[{"id":"outbound","name":"Outbound E floor pocket","xy_m":[27.6,-1.2],"s_m":0},{"id":"shipping","name":"Shipping F floor pocket","xy_m":[50.9,-1.2],"s_m":25.139209214019793}],"segments":[{"kind":"arc","center_xy_m":[27.6,1.8],"radius_m":3,"start_bearing_rad":-1.5707963267948966,"sweep_rad":0.9884320889261531},{"kind":"arc","center_xy_m":[32.61098792654702,-1.5],"radius_m":3,"start_bearing_rad":2.5592284157210496,"sweep_rad":-0.9884320889261531},{"kind":"line","start_xy_m":[32.61098792654702,1.5],"end_xy_m":[45.88901207345298,1.5]},{"kind":"arc","center_xy_m":[45.88901207345298,-1.5],"radius_m":3,"start_bearing_rad":1.5707963267948966,"sweep_rad":-0.9884320889261531},{"kind":"arc","center_xy_m":[50.9,1.8],"radius_m":3,"start_bearing_rad":-2.5592284157210496,"sweep_rad":0.9884320889261531}],"vehicle":{"name":"Low-lift pallet AGV","length_m":1.85,"width_m":0.98,"top_m":0.93,"orientation":"+X is fork-forward.","fork":{"length_m":0.8,"width_m":0.15,"thickness_m":0.05,"center_y_m":[-0.23,0.23],"heel_x_m":-0.05,"lowered_top_m":0.075,"raised_top_m":0.225},"guide_radius_m":3},"load":{"mass_kg":120,"size_m":[0.8,1.2,0.66],"offset_xy_m":[0.35,0],"runner_center_y_m":[-0.46,0,0.46],"runner_width_m":0.105,"entry_top_m":0.105,"transport_bottom_m":0.12,"load_center_m":0.4,"form":"The same gross 120 kg geometry as the West berth, yawed to put the 0.800 m through-pockets along the tines. Loading and unloading are declared handling events in the finite route model."},"pockets":{"size_xy_m":[2.15,1.46],"fixed_installations":[],"surface":"Painted reservation on the existing level floor."},"shared":{"s_m":[0,25.139209214019793],"portal_id":"shipping_gate","portal_x_m":42.6,"portal_s_m":15.919604607009898,"stop_x_m":41.2,"stop_s_m":14.519604607009898,"control":"Reserve the original E/F shared aisle before entering; release after the entire loaded vehicle enters the destination pocket. The crossing sensor and gate proof are explicit inputs."},"control":{"step_s":0.02,"max_speed_mps":0.9,"acceleration_mps2":0.45,"service_brake_mps2":0.75,"emergency_brake_mps2":1.1,"berth_tolerance_m":0.025,"stopped_tolerance_mps":0.012,"max_observation_age_ms":100},"sweep":{"max_station_step_m":0.0125,"minimum_fixed_gap_m":0.1,"minimum_pocket_road_gap_m":0.2},"scope":"A surveyed, finite kinematic low-lift pallet AGV concept at floor level. No civil works, rails or elevated loading installation are added. Gate and traffic proofs are separate inputs; the earlier native gate and overhead station retain their own clocks. Stability, tyre slip, payload retention and autonomous pickup require dynamic commissioning."},"berth":{"initial_xyz_m":[27.6,12.34,0.0],"landing_xyz_m":[29.11,12.34,2.88],"run_id":"berth-9008f339f4c16384","gross_pallet_mass_kg":120.0},"carrier_kg":20.0,"board_top_m":0.14};
const style=document.createElement('style');style.textContent=".rail-cut {\n  --rc-ink: #dce6dc;\n  margin: 0;\n  min-width: 0;\n  overflow: hidden;\n  border: 1px solid #3d5556;\n  border-radius: 6px;\n  background: #182b2e;\n  color: var(--rc-ink);\n}\n.rail-cut-bar, .rail-cut figcaption {\n  display: flex;\n  align-items: center;\n  justify-content: space-between;\n  gap: 7px 12px;\n  padding: 8px 12px;\n}\n.rail-cut-bar { border-bottom: 1px solid #3d5556; }\n.rail-cut-bar b {\n  font: 600 .84rem/1.2 system-ui, sans-serif;\n  color: var(--rc-ink);\n}\n.rail-cut-bar [role=\"group\"] {\n  display: inline-flex;\n  align-items: center;\n  padding: 2px;\n  border: 1px solid #49605e;\n  border-radius: 4px;\n}\n.rail-cut .rail-cut-bar button {\n  min-height: 28px;\n  margin: 0;\n  padding: 3px 9px;\n  border: 0;\n  border-radius: 2px;\n  background: transparent;\n  color: #b9cac1;\n  font: 600 .73rem/1.1 system-ui, sans-serif;\n  cursor: pointer;\n}\n.rail-cut .rail-cut-bar button[aria-pressed=\"true\"],\n#factoryWorkcellDesk .rail-cut-bar button[aria-pressed=\"true\"] { background: #c9d9c9; color: #203537; }\n.rail-cut .rail-cut-bar button:focus-visible { outline: 2px solid #ffba71; outline-offset: 2px; }\n.rail-cut canvas { display: block; width: 100%; height: clamp(254px, 47vw, 440px); touch-action: pan-y; }\n.rail-cut figcaption {\n  flex-wrap: wrap;\n  border-top: 1px solid #3d5556;\n  font: 500 .75rem/1.4 system-ui, sans-serif;\n  color: #c1d2c9;\n}\n.rail-cut-feed { color: #a0dfcb; }\n.rail-cut-support { color: #ffbf7c; }\n@media (max-width: 530px) {\n  .rail-cut-bar, .rail-cut figcaption { padding: 6px 8px; }\n  .rail-cut .rail-cut-bar button { min-height: 34px; }\n}\n\n.freight-intro,.freight-now{display:flex;align-items:center;justify-content:space-between;gap:14px}\n.freight-intro p,.freight-now p,.freight-plan p{margin:4px 0 9px}\n.freight-intro>span{font:12px ui-monospace,monospace;color:#b8cfbd}\n.freight-body{display:grid;grid-template-columns:minmax(185px,.82fr) minmax(245px,1.5fr);gap:16px;margin:12px 0}\n.freight-plan h4{margin:0 0 8px}.freight-plan [data-bays]{display:grid;gap:8px}\n.freight-plan [data-fill]{margin-bottom:10px}\n.freight-plan label,.freight-now label{display:grid;gap:3px;color:#b7c9c0;font-size:12px}\n.freight-plan select{width:100%}.freight-plan [data-total]{font-variant-numeric:tabular-nums;margin:12px 0}\n#factoryWorkcellDesk .freight-plan [data-go]{background:#e8b27b;color:#18201d;width:100%}\n.freight-now{margin:10px 0}.freight-now p{font-size:13px}.freight-watch{min-width:0}\n@media(max-width:640px){.freight-body{grid-template-columns:1fr}.freight-now{align-items:flex-start}}\n";document.head.append(style);
/* Parked RT1, West receiving berth. Local, deterministic engineering study.
 * The feeder, station datum, and railcar use their respective source models.
 * The powered, flush roller zones and retractable restraints are a proposed
 * deck retrofit. Their motion here is kinematic, with no live command output. */
"use strict";

function railLoadingLayout({rail, feeder, berth}) {
  const car = rail.car, west = rail.stations.find(station => station.id === "west");
  const [inletX, inletY, floor] = berth.initial_xyz_m;
  const [entryX, entryY, deck] = berth.landing_xyz_m;
  const fork = feeder.vehicle.fork, load = feeder.load;
  const near = (a, b) => Math.abs(a - b) < 1e-7;
  const slots = car.pallets.map(slot => ({
    ...slot, x_m:west.x_m + slot.offset_xy_m[0], y_m:west.y_m + slot.offset_xy_m[1]
  })).sort((a, b) => a.x_m - b.x_m);
  if (!near(floor, 0) || slots.length !== 3 || !near(slots[0].x_m, entryX) ||
      !near(deck, car.deck_top_m) || !near(inletY, entryY) || inletX >= entryX ||
      !slots.every(slot => near(slot.y_m, entryY) &&
        near(slot.size_xy_m[0], load.size_m[1]) && near(slot.size_xy_m[1], load.size_m[0])) ||
      !near(load.mass_kg, berth.gross_pallet_mass_kg))
    throw Error("West inlet, handling unit and deck geometry do not match the registered models.");
  // Defaults are dimensions of the archived freight-berth SDF, checked by the CPU gate.
  const fixture = berth.fixture_geometry ?? {
    lift_size_xy_m:[1.28, 1.06], pusher_center_offset_x_m:-0.645, pusher_length_m:0.06
  };
  const [plateLength, plateWidth] = fixture.lift_size_xy_m;
  const palletLength = load.size_m[1], palletWidth = load.size_m[0];
  const pusherTakeup = -palletLength/2 - fixture.pusher_center_offset_x_m - fixture.pusher_length_m/2;
  const deckGap = west.x_m - car.length_m/2 - (inletX + plateLength/2);
  const rollerPitch = 0.045; // Proposed close-pitch zones support the 105 mm-wide runners.
  if (deckGap < 0 || deckGap + rollerPitch >= load.runner_width_m || pusherTakeup < 0 ||
      palletLength > plateLength || palletWidth > plateWidth ||
      slots.some((slot, i) => i > 0 && slot.x_m - slots[i-1].x_m < palletLength - 1e-7))
    throw Error("West lift and roller deck cannot support the specified pallet geometry.");
  const dockY = inletY - load.offset_xy_m[0];
  // Clear the entire truck envelope south of the lift before raising the table.
  const homeY = inletY - plateWidth/2 - feeder.vehicle.length_m/2 - 0.30;
  if (fork.lowered_top_m >= load.entry_top_m || !near(fork.raised_top_m - load.entry_top_m, load.transport_bottom_m) ||
      !near(fork.heel_x_m + fork.length_m/2, load.offset_xy_m[0]) ||
      fork.center_y_m.some(tine => load.runner_center_y_m.some(runner =>
        2*Math.abs(tine - runner) <= fork.width_m + load.runner_width_m)))
    throw Error("The feeder forks do not fit the West pallet or its floor pickup height.");
  return {
    car, slots, fork, load, feeder_vehicle:feeder.vehicle, feeder_control:feeder.control,
    feeder_id:"PT1", berth_id:"west", shuttle_id:"RT1", source_run_id:berth.run_id,
    west_x_m:west.x_m, inlet_x_m:inletX, inlet_y_m:inletY, entry_x_m:entryX, deck_top_m:deck,
    home_y_m:homeY, dock_y_m:dockY, lift_size_xy_m:[plateLength, plateWidth],
    pusher_takeup_m:pusherTakeup, pusher_offset_x_m:fixture.pusher_center_offset_x_m,
    pusher_length_m:fixture.pusher_length_m, deck_gap_m:deckGap, roller_pitch_m:rollerPitch,
    roller_max_speed_mps:0.30, roller_acceleration_mps2:0.25
  };
}

// Symmetric, bounded acceleration, cruise and braking. Every leg starts and ends at rest.
function railLoadingStroke(distance, maxSpeed, acceleration) {
  const length = Math.abs(distance), sign = Math.sign(distance);
  const speed = Math.min(maxSpeed, Math.sqrt(length * acceleration));
  if (!speed) throw Error("A handling stroke must have positive length, speed and acceleration.");
  const rampTime = speed/acceleration, duration = length/speed + rampTime;
  function sample(time) {
    const t = Math.min(duration, Math.max(0, time));
    if (t === duration) return {position:distance, speed:0};
    if (t <= rampTime) return {position:sign*acceleration*t*t/2, speed:sign*acceleration*t};
    if (t <= duration - rampTime) return {position:sign*speed*(t-rampTime/2), speed:sign*speed};
    const remaining = duration-t;
    return {position:sign*(length-acceleration*remaining*remaining/2), speed:sign*acceleration*remaining};
  }
  return {duration, sample};
}

function createRailLoadingSequence(inputs) {
  const g = railLoadingLayout(inputs), epsilon = 1e-7;
  const {fork, load} = g;
  const liftTop = g.deck_top_m, landingStroke = g.entry_x_m - g.inlet_x_m;
  const fullStroke = landingStroke + g.pusher_takeup_m;
  let manifest = [], legs = [], elapsed = 0, duration = 0, status = "idle";

  function plan(orders) {
    if (!Array.isArray(orders) || !orders.length || orders.length > g.slots.length)
      throw Error("Assign one to three distinct pallet units before starting.");
    const ids = new Set(), bays = new Set();
    const ordered = orders.map(item => {
      const bay = g.slots.find(slot => slot.id === item.slot_id);
      if (!bay || bays.has(bay.id) || typeof item.unit_id !== "string" ||
          !item.unit_id.trim() || ids.has(item.unit_id))
        throw Error("Each handling unit and registered bay must be assigned exactly once.");
      const mass = item.mass_kg;
      if (!Number.isFinite(mass) || mass <= 0 || mass > Math.min(load.mass_kg, bay.design_loaded_kg))
        throw Error("Gross mass exceeds a bay or feeder allowance, or is missing.");
      const size = item.size_xy_m ?? bay.size_xy_m;
      const height = item.height_m ?? load.size_m[2];
      if (!Array.isArray(size) || size.length !== 2 ||
          !size.every((n, i) => Number.isFinite(n) && Math.abs(n - bay.size_xy_m[i]) <= epsilon) ||
          !Number.isFinite(height) || height <= load.entry_top_m || height > bay.top_m-liftTop+epsilon ||
          (item.pallet_interface != null && item.pallet_interface !== "west-through-pockets"))
        throw Error("A compatible pallet footprint, pocket interface and load height are required.");
      const cargo = item.cargo_size_m;
      if (cargo != null && (!Array.isArray(cargo) || cargo.length!==3 ||
          !cargo.every(n=>Number.isFinite(n) && n>0) || cargo[0]>size[0]+epsilon || cargo[1]>size[1]+epsilon ||
          !Number.isFinite(inputs.board_top_m) || Math.abs(inputs.board_top_m+cargo[2]-height)>epsilon))
        throw Error("Carton dimensions must fit the pallet and measured board-to-load-height relationship.");
      ids.add(item.unit_id); bays.add(bay.id);
      return {slot_id:bay.id, unit_id:item.unit_id, mass_kg:mass, size_xy_m:[...size],
        cargo_size_m:cargo ? [...cargo] : null, height_m:height, destination_x_m:bay.x_m};
    }).sort((a, b) => b.destination_x_m - a.destination_x_m);
    if (ordered.reduce((sum, item) => sum+item.mass_kg, 0) > g.car.design_payload_limit_kg)
      throw Error("Gross payload exceeds the shuttle design allowance.");
    return ordered;
  }

  function start(orders, guards = {}) {
    if (status !== "idle") throw Error("Reset this handling sequence before replacing its manifest.");
    if ((guards.at_berth ?? "west") !== "west" || guards.parked === false ||
        guards.deck_locked === false || guards.empty_deck === false)
      throw Error("Loading requires an empty, stationary, locked shuttle at West.");
    const ordered = plan(orders), timeline = [];
    let end = 0;
    function leg(i, phase, stroke) {
      const startTime = end;
      end += stroke.duration;
      timeline.push({i, phase, start:startTime, end, stroke});
    }
    for (const [i, item] of ordered.entries()) {
      const stroke = (phase, distance, speed, acceleration) =>
        leg(i, phase, railLoadingStroke(distance, speed, acceleration));
      // The low feeder retrieves one externally staged unit at the local workcell boundary.
      stroke("pick_up", fork.raised_top_m-fork.lowered_top_m, 0.10, 0.15);
      const drive = Math.min(0.55, g.feeder_control.max_speed_mps);
      const accel = Math.min(0.40, g.feeder_control.acceleration_mps2, g.feeder_control.service_brake_mps2);
      stroke("approach", g.dock_y_m-g.home_y_m, drive, accel);
      stroke("set_down", fork.lowered_top_m-fork.raised_top_m, 0.10, 0.15);
      stroke("withdraw", g.home_y_m-g.dock_y_m, drive, accel);
      stroke("raise_lift", liftTop, 0.40, 0.30);
      stroke("feed", fullStroke, 0.35, 0.30);
      stroke("retract_pusher", -fullStroke, 0.35, 0.30);
      const indexTravel = item.destination_x_m-g.entry_x_m;
      if (indexTravel > epsilon) stroke("index_deck", indexTravel, g.roller_max_speed_mps, g.roller_acceleration_mps2);
      // Model restraint engagement as an explicit dwell after the roller has stopped.
      leg(i, "capture", {duration:0.75, sample:() => ({position:0, speed:0})});
      stroke("lower_lift", -liftTop, 0.40, 0.30);
    }
    manifest = ordered; legs = timeline; duration = end; elapsed = 0; status = "running";
    return snapshot();
  }

  function snapshot() {
    const leg = legs.find(step => elapsed < step.end);
    const phase = leg?.phase ?? (manifest.length ? "complete" : "idle");
    const i = leg?.i ?? manifest.length;
    const active = manifest[i];
    const motion = leg?.stroke.sample(elapsed - leg.start) ?? {position:0, speed:0};
    let truckY=g.home_y_m, forkTop=fork.lowered_top_m, top=0, push=0, rollerSpeed=0;
    let x=g.inlet_x_m, y=g.home_y_m+load.offset_xy_m[0], bottom=0, support="inbound";
    switch (phase) {
      case "pick_up":
        forkTop += motion.position;
        bottom = Math.max(0, forkTop-load.entry_top_m);
        support = bottom > 0 ? "feeder" : "inbound"; break;
      case "approach":
        truckY += motion.position; forkTop = fork.raised_top_m;
        y = truckY + load.offset_xy_m[0]; bottom = load.transport_bottom_m; support = "feeder"; break;
      case "set_down":
        truckY = g.dock_y_m; forkTop = fork.raised_top_m+motion.position;
        y = g.inlet_y_m; bottom = Math.max(0, forkTop-load.entry_top_m);
        support = bottom > 0 ? "feeder" : "lift"; break;
      case "withdraw":
        truckY = g.dock_y_m+motion.position; y=g.inlet_y_m; support="lift"; break;
      case "raise_lift":
        top=motion.position; y=g.inlet_y_m; bottom=top; support="lift"; break;
      case "feed":
        top=liftTop; push=motion.position; y=g.inlet_y_m; bottom=top;
        x += Math.max(0,push-g.pusher_takeup_m);
        if (x+active.size_xy_m[0]/2 <= g.west_x_m-g.car.length_m/2) support="lift";
        else if (x-active.size_xy_m[0]/2 < g.inlet_x_m+g.lift_size_xy_m[0]/2) support="transfer";
        else support="deck";
        break;
      case "retract_pusher":
        top=liftTop; push=fullStroke+motion.position; y=g.inlet_y_m; x=g.entry_x_m; bottom=liftTop; support="deck"; break;
      case "index_deck":
        top=liftTop; x=g.entry_x_m+motion.position; y=g.inlet_y_m;
        bottom=liftTop; support="rollers"; rollerSpeed=motion.speed; break;
      case "capture":
      case "lower_lift":
        top=phase === "capture" ? liftTop : liftTop+motion.position;
        x=active.destination_x_m; y=g.inlet_y_m; bottom=liftTop; support="deck"; break;
    }
    let securedMass = 0, securedCount = 0;
    const pallets = manifest.map((item, index) => {
      const secured = index < i || (index === i && phase === "lower_lift");
      if (secured) {securedCount++; securedMass += item.mass_kg;}
      const position = secured ? [item.destination_x_m,g.inlet_y_m,liftTop,"deck"] :
        index === i ? [x,y,bottom,support] : [null,null,null,"upstream"];
      return {...item, size_xy_m:[...item.size_xy_m], cargo_size_m:item.cargo_size_m?.slice() ?? null,
        secured, x_m:position[0], y_m:position[1],
        bottom_m:position[2], support:position[3]};
    });
    return {status, phase, elapsed_s:elapsed, duration_s:duration, phase_elapsed_s:leg ? elapsed-leg.start : 0,
      phase_duration_s:leg ? leg.end-leg.start : 0, active_unit_id:active?.unit_id ?? null,
      active_slot_id:active?.slot_id ?? null, secured_count:securedCount, secured_mass_kg:securedMass,
      planned_mass_kg:manifest.reduce((mass, item) => mass+item.mass_kg, 0),
      remaining_capacity_kg:g.car.design_payload_limit_kg-securedMass,
      feeder:{id:g.feeder_id,x_m:g.inlet_x_m,y_m:truckY,yaw_rad:Math.PI/2,fork_top_m:forkTop},
      lift:{x_m:g.inlet_x_m,y_m:g.inlet_y_m,top_m:top},pusher:{stroke_m:push},
      roller_speed_mps:rollerSpeed, shuttle:{id:g.shuttle_id,x_m:g.west_x_m,y_m:g.inlet_y_m,yaw_rad:0},
      pallets};
  }

  function advance(seconds) {
    if (!Number.isFinite(seconds) || seconds < 0) throw RangeError("Use a finite, nonnegative time step.");
    if (status === "running") {
      elapsed = Math.min(duration, elapsed+seconds);
      if (elapsed === duration) status = "complete";
    }
    return snapshot();
  }
  function reset() {
    manifest=[]; legs=[]; elapsed=0; duration=0; status="idle"; return snapshot();
  }
  function pause() {if (status === "running") status="paused"; return snapshot();}
  function resume() {if (status === "paused") status="running"; return snapshot();}
  return {start, advance, pause, resume, reset, snapshot};
}

/* West receiving berth. A metre-scale engineering cutaway drawn from the load-plan
   snapshot. The near rail and near hangers are sectioned away to reveal the freight. */
function mountRailLoadingVisual(container, spec) {
  const rail = spec.rail || spec;
  const car = rail.car;
  const station = rail.stations.find(item => item.id === "west");
  const vehicle = (spec.ground || spec.feeder)?.vehicle;
  const fork = vehicle?.fork;
  const fixture = spec.berth?.fixture_geometry;
  const [plateLength, plateWidth] = fixture?.lift_size_xy_m || [1.28, 1.06];
  const figure = document.createElement("figure");
  figure.className = "rail-cut";
  figure.innerHTML = `<div class="rail-cut-bar"><b>West loading berth</b>
    <span role="group" aria-label="Loading diagram view"><button type="button" aria-pressed="true">Cutaway</button><button type="button" aria-pressed="false">Plan</button></span></div>
    <canvas role="img" aria-label="Feeder, loading table and shuttle"></canvas>
    <figcaption><span class="rail-cut-feed"></span><span class="rail-cut-support"></span></figcaption>`;
  container.append(figure);
  const canvas = figure.querySelector("canvas");
  const ctx = canvas.getContext("2d");
  const buttons = [...figure.querySelectorAll("button")];
  const feedText = figure.querySelector(".rail-cut-feed"), supportText = figure.querySelector(".rail-cut-support");
  let state, plan = false, frame = 0, disposed = false;
  const shades = new Map();
  function tint(hex, gain) {
    const key = hex + gain;
    if (!shades.has(key)) {
      const color = parseInt(hex.slice(1), 16);
      const rgb = [16, 8, 0].map(s => Math.min(255, Math.round(((color >> s) & 255) * gain)));
      shades.set(key, "rgb(" + rgb.join(",") + ")");
    }
    return shades.get(key);
  }
  function render() {
    frame = 0;
    if (!state || !ctx || disposed) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(w*dpr) || canvas.height !== Math.round(h*dpr)) {
      canvas.width = Math.round(w*dpr); canvas.height = Math.round(h*dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const baseX = state.lift.x_m, baseY = state.lift.y_m;
    const vehicleX = state.feeder.x_m - baseX, vehicleY = state.feeder.y_m - baseY;
    const deckX = state.shuttle.x_m - baseX, deckY = state.shuttle.y_m - baseY;
    const top = car.deck_top_m, halfL = car.length_m / 2, halfW = car.width_m / 2;
    const westX = station.x_m - baseX;
    const railMin = rail.track.x_m[0] - baseX, railMax = westX + halfL + .33;
    const heading = state.feeder.yaw_rad, cs = Math.cos(heading), sn = Math.sin(heading);
    const scene = [], labels = [];
    const unscaled = ([x,y,z]) => plan ? [x,-y] : [.943*x-.332*y,-.16*x-.455*y-.876*z];
    const depth = ([x,y,z]) => plan ? z : -.291*x-.826*y+.484*z;
    // Fixed framing preserves the visual scale while the AGV moves and the lift rises.
    const yStart = -(plateWidth/2 + (vehicle?.length_m || 1.85)/2 + .30);
    const bounds = [[-1.1,1.2,3.5], [railMax,1.1,4.05], [railMax,-1.1,0], [-.8,yStart-1,0], [railMin,1.1,4.05]];
    const coords = bounds.map(unscaled);
    const left = Math.min(...coords.map(p=>p[0])), right = Math.max(...coords.map(p=>p[0]));
    const north = Math.min(...coords.map(p=>p[1])), south = Math.max(...coords.map(p=>p[1]));
    const mx = w < 400 ? 15 : 25, my = w < 400 ? 12 : 16;
    const scale = Math.min((w-mx*2)/(right-left),(h-my*2)/(south-north));
    const ox = (w-scale*(left+right))/2, oy = (h-scale*(north+south))/2;
    const project = p => { const a=unscaled(p); return [ox+scale*a[0],oy+scale*a[1]]; };
    function path(points) {
      ctx.beginPath();
      for (let i=0;i<points.length;i++) {
        const p=project(points[i]); if(i) ctx.lineTo(...p); else ctx.moveTo(...p);
      }
    }
    function line(points, color, width=1, dash=[]) {
      path(points); ctx.strokeStyle=color; ctx.lineWidth=width; ctx.setLineDash(dash);ctx.stroke();ctx.setLineDash([]);
    }
    function flat(points, color) {path(points);ctx.closePath();ctx.fillStyle=color;ctx.fill();}
    function face(points, color) {
      scene.push({points,color,d:points.reduce((sum,p)=>sum+depth(p),0)/points.length});
    }
    function box(x,y,z,dx,dy,dz,color,yaw=0) {
      const c=Math.cos(yaw), s=Math.sin(yaw);
      const points=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([a,b])=>[x+(a*dx*c-b*dy*s)/2,y+(a*dx*s+b*dy*c)/2,z]);
      const up=points.map(([a,b])=>[a,b,z+dz]);
      face(up,tint(color,1.08));
      if (plan) return;
      for(let i=0;i<4;i++) {
        const j=(i+1)%4, ex=points[j][0]-points[i][0], ey=points[j][1]-points[i][1];
        if(-ey*.332+ex*.943>1e-6) face([points[i],points[j],up[j],up[i]],tint(color,.81-.13*ey/Math.hypot(ex,ey)));
      }
    }
    function label(p,text,color,dy=0,dx=0) {labels.push({p,text,color,dy,dx});}
    const background=ctx.createLinearGradient(0,0,w,h);
    background.addColorStop(0,"#15272c"); background.addColorStop(.52,"#223a40");background.addColorStop(1,"#13262b");
    ctx.fillStyle=background;ctx.fillRect(0,0,w,h);
    const floor=(a,b,c,d,color)=>flat([[a,b,0],[c,b,0],[c,d,0],[a,d,0]],color);
    floor(-1.08,yStart-.95,1.04,.62,"#31474a");
    floor(.84,-.97,railMax,.97,"#293e42");
    for(let x=-4;x<12;x++) line([[x,-9,0],[x,7,0]],"rgba(148,183,183,.12)",.8);
    for(let y=-8;y<8;y++) line([[-4,y,0],[12,y,0]],"rgba(148,183,183,.12)",.8);
    for(const side of [-1,1]) line([[side*.76,yStart-.45,0],[side*.76,-.82,0]],"#81948b",1,[5,5]);
    const shadow=(x,y,dx,dy)=>floor(x-dx/2,y-dy/2,x+dx/2,y+dy/2,"rgba(6,16,19,.29)");
    shadow(deckX+.06,deckY+.09,car.length_m,car.width_m);
    shadow(vehicleX,vehicleY-.22,vehicle?.width_m || .98,1.5);
    floor(-.72,-.59,.72,.60,"#0f2529");
    for(const x of [-.46,.46]){
      box(x,.65,0,.20,.18,.035,"#6d8986");
      box(x,.65,.035,.115,.105,top+.22,"#558784");
      box(x,.59,.035,.045,.019,top+.17,"#b1c6ba");
    }
    box(0,.67,top+.16,1.06,.14,.14,"#528583");
    const platform = state.lift.top_m;
    box(0,0,platform-.10,plateLength,plateWidth,.10,"#91b2a4");
    box((fixture?.pusher_center_offset_x_m ?? -.645)+state.pusher.stroke_m,0,platform+.065,
      fixture?.pusher_length_m || .06,.71,.25,"#e39a51");
    // Slice away the near beam/hangers in the cutaway; both rails are shown in plan.
    for(const side of plan ? [-1,1] : [1]) {
      const gy=side*rail.track.gauge_m/2;
      for(let x=railMin;x<railMax;x+=.66){
        const len=Math.min(.66,railMax-x), mid=x+len/2;
        box(mid,gy,rail.track.beam_bottom_m,len,.20,.035,"#76928f");
        box(mid,gy,rail.track.running_surface_m,len,.03,.165,"#607f7e");
        box(mid,gy,rail.track.beam_top_m-.024,len,.20,.024,"#91aaa1");
      }
    }
    for(const offset of car.bogie_center_offsets_x_m) {
      for(const side of plan ? [-1,1] : [1]){
        const y=deckY+side*.76, x=deckX+offset;
        box(x,y,car.bottom_m,.10,.065,.95,"#62837f");
        box(x,y,rail.track.running_surface_m,.51,.16,.14,"#789593");
      }
    }
    for(const side of [-1,1]){
      box(deckX,deckY+side*(halfW-.035),car.bottom_m,car.length_m,.07,top-car.bottom_m,"#588780");
    }
    for(const bay of car.pallets){
      const x=deckX+bay.offset_xy_m[0], y=deckY+bay.offset_xy_m[1];
      const bayLength=car.length_m/3, centerWidth=1.05;
      // Outer ledges frame the rollers. Keeping the opening clear in the drawn
      // deck also avoids a single long top face hiding a pallet runner in projection.
      for(const side of [-1,1]) {
        const edge=(car.width_m-centerWidth)/2;
        box(x,y+side*(centerWidth+edge)/2,car.bottom_m,bayLength-.004,edge,top-car.bottom_m-.023,"#697e78");
      }
      for(let i=-14;i<=14;i++){
        box(x+i*.045,y,top-.035,.041,centerWidth,.035,i%2?"#b2c6bf":"#92aaa7");
      }
      for(const side of [-1,1]) box(x,y+side*.66,top-.021,1.16,.034,.021,"#b28e64");
      const anchor=plan ? [x,y+.82,top] : [x,y-halfW,car.bottom_m];
      const secured=state.pallets.some(unit=>unit.slot_id===bay.id && unit.secured);
      label(anchor,bay.id+(secured?" ✓":""),secured?"#9fe2ce":state.active_slot_id===bay.id?"#ffba71":"#c2d2cd",plan?-10:10);
    }
    function truckBox(lateralX, lateralY, z, dx,dy,dz,color) {
      box(vehicleX+cs*lateralX-sn*lateralY,vehicleY+sn*lateralX+cs*lateralY,z,dx,dy,dz,color,heading);
    }
    function truckPoint(u,v,z) { return [vehicleX+cs*u-sn*v,vehicleY+sn*u+cs*v,z]; }
    function truckShell(u,z,length,width,height,chamfer,color) {
      const a=length/2,b=width/2,r=chamfer;
      const outline=[[-a,-b+r],[-a+r,-b],[a-r,-b],[a,-b+r],[a,b-r],[a-r,b],[-a+r,b],[-a,b-r]];
      const low=outline.map(([x,y])=>truckPoint(u+x,y,z));
      const high=outline.map(([x,y])=>truckPoint(u+.96*x,.94*y,z+height));
      face(high,tint(color,1.08));
      if(plan) return;
      for(let i=0;i<low.length;i++){
        const j=(i+1)%low.length,ex=low[j][0]-low[i][0],ey=low[j][1]-low[i][1];
        if(-ey*.332+ex*.943>0) face([low[i],low[j],high[j],high[i]],tint(color,.82-.15*ey/Math.hypot(ex,ey)));
      }
    }
    function wheel(u,v,r,width) {
      const faces=[-1,1].map(side=>Array.from({length:12},(_,i)=>{
        const a=i*Math.PI/6;return truckPoint(u+r*Math.cos(a),v+side*width/2,r+r*Math.sin(a));
      }));
      face(faces[0],"#334044");face(faces[1],"#334044");
      for(let i=0;i<12;i++){
        const j=(i+1)%12;face([faces[0][i],faces[0][j],faces[1][j],faces[1][i]],i<6?"#485557":"#1c2b2e");
      }
    }
    const bodyWidth=vehicle?.width_m || .98, heel=fork?.heel_x_m ?? -.05, tineLength=fork?.length_m || .80;
    for (const side of [-1,1]) {
      wheel(-.59,side*(bodyWidth*.5-.07),.085,.115);
      wheel(.54,side*.38,.055,.096);
      truckBox(.28,side*.38,.112,.91,.092,.069,"#546969");
    }
    truckBox(-.51,0,.105,.76,.75,.12,"#273d40");
    truckShell(-.51,.217,.80,bodyWidth*.86,.26,.09,"#45827e");
    truckShell(-.52,.477,.77,bodyWidth*.88,.057,.08,"#233a3d");
    truckShell(-.53,.534,.74,bodyWidth*.85,.12,.09,"#c9d4bf");
    truckShell(-.57,.654,.58,.69,.042,.07,"#a7b2a4");
    for(const side of [-1,1]) truckBox(-.898,side*.25,.52,.023,.13,.035,"#ffdc99");
    truckBox(-.62,0,.696,.22,.20,.13,"#334749");
    truckBox(-.62,0,.826,.17,.15,.097,"#dec089");
    truckBox(-.118,0,.15,.104,.65,.25,"#70918a");
    for(const offset of fork?.center_y_m || [-.23,.23]){
      const dz=fork?.thickness_m || .05;
      truckBox(heel+tineLength/2,offset,state.feeder.fork_top_m-dz,tineLength,fork?.width_m || .15,dz,"#c2d0c4");
    }
    for(const unit of state.pallets){
      if(!Number.isFinite(unit.x_m)||!Number.isFinite(unit.bottom_m)) continue;
      const x=unit.x_m-baseX,y=unit.y_m-baseY,z=unit.bottom_m;
      const active=unit.unit_id===state.active_unit_id, height=unit.height_m ?? .66;
      const [length,width]=unit.size_xy_m || [1.20,.80];
      const boardTop=Math.min(.14,height), binHeight=height-boardTop;
      for(const d of [-.46,0,.46]) box(x+d,y,z,.105,width,.105,"#b48f67");
      box(x,y,z+.105,length,width,boardTop-.105,"#ceb48b");
      if(unit.cargo_size_m) {
        const [cx,cy,cz]=unit.cargo_size_m;
        box(x,y,z+boardTop,cx,cy,cz,"#c29d70");
        box(x,y,z+boardTop+cz-.003,cx,Math.min(.047,cy*.12),.003,"#ddbd8a");
        box(x+.10*cx,y-cy/2-.002,z+boardTop+.25*cz,Math.min(.24,cx*.46),.004,Math.min(.11,cz*.4),"#e4dec9");
      } else if(binHeight>.001){
        const lid=Math.min(.018,binHeight);
        box(x,y,z+boardTop,length-.07,width-.06,binHeight,"#d29a63");
        box(x,y,z+height-lid,length-.064,width-.053,lid,"#e6b780");
        for(const d of [-.35,.35]) {
          box(x+d,y,z+height-.004,.035,width-.056,.004,"#596361");
          box(x+d,y-width/2+.029,z+boardTop,.035,.007,binHeight,"#596361");
        }
        box(x+.04,y-width/2+.024,z+boardTop+binHeight*.30,.28,.008,binHeight*.27,"#e1dfc9");
      }
      if(active) label([x,y,z+height],String(unit.unit_id),"#ffbf7c",-12);
    }
    scene.sort((a,b)=>a.d-b.d);
    for(const item of scene) flat(item.points,item.color);
    const truckLabel=state.feeder.id;
    label([vehicleX-.50*cs,vehicleY-.50*sn,.52],truckLabel,"#9fe2ce",13,-40);
    if(!plan) {
      const dimX=westX+halfL+.20, dimY=-halfW;
      line([[dimX,dimY,.04],[dimX,dimY,top]],"rgba(181,211,201,.58)",1,[3,4]);
      for(const z of [0,top]) line([[dimX-.09,dimY,z],[dimX+.09,dimY,z]],"#a9c3b8");
      label([dimX,dimY,top*.50],top.toFixed(2)+" m","#bbd2c5",0,27);
    }
    for(const {p,text,color,dy,dx} of labels){
      const q=project(p), font=w<420?10:12;
      ctx.font="600 "+font+"px ui-monospace, Consolas, monospace";
      const tw=ctx.measureText(text).width+9, th=font+6;
      const lx=Math.max(tw/2+2,Math.min(w-tw/2-2,q[0]+dx)),ly=Math.max(th/2+2,Math.min(h-th/2-2,q[1]+dy));
      if(dx) {
        ctx.strokeStyle=color;ctx.lineWidth=.8;ctx.beginPath();ctx.moveTo(...q);ctx.lineTo(lx,ly);ctx.stroke();
      }
      ctx.fillStyle="#19292c";ctx.fillRect(lx-tw/2,ly-th/2,tw,th);
      ctx.textAlign="center";ctx.textBaseline="middle";ctx.fillStyle=color;ctx.fillText(text,lx,ly);
    }
  }
  function requestDraw() {
    if (frame || disposed) return;
    frame = window.requestAnimationFrame(render);
  }
  function choosePlan(next) {
    plan=next;
    buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===Number(plan))));
    requestDraw();
  }
  const chooseCut=()=>choosePlan(false), chooseTop=()=>choosePlan(true);
  buttons[0].addEventListener("click",chooseCut);buttons[1].addEventListener("click",chooseTop);
  const observer=typeof ResizeObserver!=="undefined" ? new ResizeObserver(requestDraw) : null;
  observer?.observe(canvas);
  window.addEventListener("resize",requestDraw);
  return {
    update(snapshot) {
      state=snapshot;
      const active=state.pallets.find(p=>p.unit_id===state.active_unit_id);
      const feeder=state.feeder.id+" · Low-lift pallet AGV";
      const support=active ? active.unit_id+" → "+active.slot_id+" · "+String(active.support).replaceAll("_"," ") : state.secured_count+" / "+car.pallets.length+" secured";
      if(feedText.textContent!==feeder) feedText.textContent=feeder;
      if(supportText.textContent!==support) {
        supportText.textContent=support;canvas.setAttribute("aria-label",feeder+". "+support);
      }
      requestDraw();
    },
    destroy() {
      disposed=true;observer?.disconnect();window.removeEventListener("resize",requestDraw);
      if(frame) window.cancelAnimationFrame(frame);
      buttons[0].removeEventListener("click",chooseCut);buttons[1].removeEventListener("click",chooseTop);
      figure.remove();
    }
  };
}

// Preserve the original commissioning skin for its own signed replays. Draw
// the shift's freight pallet, tape and carton at registered dimensions.
window.paintFactoryFreightUnit=function(T,unit,slot,deckTop){
  let variant=unit.userData.freightVariant;
  if(!variant && !slot?.size_m)return;
  if(!variant){
    const geometry=new T.BoxGeometry(1,1,1), material=color=>new T.MeshStandardMaterial({color,roughness:.82});
    const group=new T.Group(),old=[...unit.children],wood=material(0xa78a62);
    group.position.z=deckTop;unit.add(group);
    function box(m,w,d,h,x,y,z){const b=new T.Mesh(geometry,m);b.scale.set(w,d,h);b.position.set(x,y,z);group.add(b);return b;}
    for(const y of equipment.feeder.load.runner_center_y_m)box(wood,equipment.feeder.load.runner_width_m,.80,.105,y,0,.0525);
    const board=equipment.board_top_m;
    box(wood,1.2,.8,board-.105,0,0,(board+.105)/2);
    const carton=box(material(0xc29869),1,1,1,0,0,0), tape=box(material(0xd5b68a),1,.045,.003,0,0,0);
    variant=unit.userData.freightVariant={group,old,carton,tape};
  }
  const active=Boolean(slot?.size_m);variant.group.visible=active;
  for(const child of variant.old)child.visible=!active;
  if(active){const [w,d,h]=slot.size_m;variant.carton.scale.set(w,d,h);variant.carton.position.z=equipment.board_top_m+h/2;
    variant.tape.scale.x=w;variant.tape.position.z=equipment.board_top_m+h;}
};

// Mounted in the running factory map. The rack owns carton identity until the
// reach truck has placed the carton on the reserved transfer stand.
window.mountFactoryFreightJobs = function(root,{rack,activateRack,legacyState,onMap}) {
  const {rail,feeder,carrier_kg,board_top_m}=equipment;
  const machine=createRailLoadingSequence(equipment);
  const bays=[...rail.car.pallets].reverse();
  const station=id=>rail.stations.find(s=>s.id===id);
  const west=station("west"),east=station("east");
  const kg=n=>Number(n.toFixed(1))+" kg";
  let phase="draft", at="west", x=west.x_m, speed=0, trip=null, tripTime=0;
  let manifest=[], selected=new Map(), history=[], delivered=[], serial=0, stand="", ticket="", pickup=0;
  let occupied=false, notice="", lastStamp="", inventoryStamp="";
  root.innerHTML=`<div class="freight-intro"><div><p>Shipping F / West receiving</p><h3>Load the freight shuttle</h3></div><span>Browser shift</span></div>
    <div class="freight-body"><section class="freight-plan"><h4>Choose cartons</h4><button type="button" data-fill>Fill three positions</button><div data-bays></div>
    <p data-total></p><button type="button" data-go>Collect and load</button><details><summary>Cartons that do not fit</summary><ul data-oversize></ul></details>
    <p role="status" data-notice></p></section>
    <section class="freight-watch"><div data-view></div>
    <div class="freight-now"><div><b data-phase></b><p data-detail></p></div>
    <label>Factory clock <select data-rate><option value="1">1×</option><option value="4">4×</option><option value="12">12×</option></select></label>
    <button type="button" data-clock>Pause</button></div><button type="button" data-floor>Follow on factory map</button></section></div>
    <details><summary>Handling sequence and evidence</summary>
    <ol><li>F-RT retrieves each selected carton to a transfer stand.</li><li>The shift books repacking onto a freight pallet and staging at West. The floor movement between these cells is a declared handoff.</li>
    <li>PT1 brings each pallet to the lift and withdraws. The table rises, the pusher transfers to the entrance, and powered rollers fill the furthest selected position first.</li></ol>
    <p>The original QNX / Gazebo lift trial measured one 120 kg pallet at P1. Variable loads, roller indexing and their shuttle trips use the browser handling model.</p>
    <a href="Freight-Loading.html" target="_blank" rel="noopener">Inspect the recorded P1 lift</a> ·
    <a href="Roller-Commands.html" target="_blank" rel="noopener">See native QNX roller permits and fault holds</a></details>
    <details><summary>Freight receipts</summary><ol data-history></ol></details>`;
  const el=key=>root.querySelector("[data-"+key+"]");
  const controls=new Map();
  for(const b of bays){
    const label=document.createElement("label"),text=document.createElement("span"),field=document.createElement("select");
    text.textContent=b.id+" · "+({P3:"Far end",P2:"Middle",P1:"Lift entrance"})[b.id];
    field.setAttribute("aria-label","Carton for "+b.id);field.dataset.bay=b.id;
    field.onchange=()=>{selected.set(b.id,field.value);notice="";paint();};
    label.append(text,field);el("bays").append(label);controls.set(b.id,field);
  }
  const view=mountRailLoadingVisual(el("view"),{rail,ground:feeder});
  const phaseText={draft:"Choose one to three cartons",retrieving:"F-RT · picking from the rack",
    ready:"RT1 · freight secured",outbound:"RT1 · travelling east",arrived:"RT1 · East shipping berth",
    empty:"RT1 · empty at East",returning:"RT1 · returning to West",held:"Order on hold"};
  const actionText={draft:"Collect and load",retrieving:"Collecting cartons",loading:"Loading shuttle",
    ready:"Send to East shipping",outbound:"Shuttle moving",arrived:"Release to East receiving",empty:"Return empty to West",
    returning:"Returning to West",held:"Resume collection"};
  const handlingText={pick_up:"PT1 picks up the pallet",approach:"PT1 approaches the floor lift",
    set_down:"PT1 sets the pallet down",withdraw:"PT1 withdraws its forks",raise_lift:"The table lifts to deck height",
    feed:"The pusher transfers to P1",retract_pusher:"The pusher clears the deck",index_deck:"Rollers advance to the selected bay",
    capture:"The bay restraint closes",lower_lift:"The empty table returns to the floor"};
  let stockRevision=-1,stockRows=[];
  function stock() {
    if(stockRevision===rack.revision)return stockRows;
    stockRevision=rack.revision;
    stockRows=rack.snapshot().slots.filter(p=>p.cargo_id && !p.reserved_by).map(p=>({
      slot:p.id,id:p.cargo_id,name:p.contents,net:p.net_mass_kg,gross:+(p.net_mass_kg+carrier_kg).toFixed(1),
      size:p.cargo_size_m
    }));
    return stockRows;
  }
  function fits(item) {
    const [w,d,h]=item.size, [length,width]=bays[0].size_xy_m;
    return Math.max(w,d)<=length && Math.min(w,d)<=width && h+board_top_m<=bays[0].top_m-rail.car.deck_top_m+1e-8 &&
      item.gross<=Math.min(feeder.load.mass_kg,bays[0].design_loaded_kg);
  }
  function inputs(list) {
    return bays.filter(b=>selected.get(b.id)).map(b=>{
      const item=list.find(r=>r.id===selected.get(b.id));
      if(!item || !fits(item))throw Error("That carton is unavailable or exceeds the freight envelope.");
      return {slot_id:b.id,unit_id:item.id,source:item.slot,contents:item.name,mass_kg:item.gross,
        net_mass_kg:item.net,height_m:board_top_m+item.size[2],cargo_size_m:[Math.max(item.size[0],item.size[1]),
          Math.min(item.size[0],item.size[1]),item.size[2]],pallet_interface:"west-through-pockets"};
    });
  }
  function refreshStock() {
    if(phase!=="draft")return;
    const list=stock(),key=list.map(p=>p.slot+"/"+p.id).join(",");if(key===inventoryStamp)return;
    inventoryStamp=key;
    el("oversize").replaceChildren(...list.filter(p=>!fits(p)).map(p=>{const li=document.createElement("li");
      li.textContent=p.name+" · "+p.slot+" · "+p.size.map((m,i)=>(m+(i===2?board_top_m:0)).toFixed(2)).join(" × ")+" m including board. Deck envelope 1.20 × 0.80 × 0.66 m.";return li;}));
    for(const [bay,field] of controls){
      field.replaceChildren(new Option("Leave empty",""),...list.filter(fits).map(p=>new Option(p.name+" · "+kg(p.net)+" · "+p.slot,p.id)));
      if(!list.some(p=>p.id===selected.get(bay)))selected.delete(bay);
    }
  }
  function seed() {
    const row=stock().find(fits);
    if(row)selected.set(bays[0].id,row.id);
  }
  const record=(event,item=null)=>{history.push({order:ticket,event,unit_id:item?.unit_id??null,
    slot_id:item?.slot_id??null,mass_kg:item?.mass_kg??null,scope:"browser shift"});};
  function start(){
    if(phase!=="draft"||at!=="west")return;
    const old=legacyState();
    if(old.loaded || old.active || old.at_berth!=="west")throw Error("Return the commissioning shuttle to West and empty it before starting this order.");
    const batch=inputs(stock());if(!batch.length)throw Error("Choose at least one carton.");
    createRailLoadingSequence(equipment).start(batch);
    const label="RT1-W"+(serial+1);
    const reserved=rack.reserveFreight(batch.map(r=>r.unit_id),label);
    if(!reserved.ok)throw Error(reserved.reason);
    activateRack();serial++;ticket=label;manifest=batch;stand=reserved.stand;pickup=0;
    occupied=true;phase="retrieving";notice="";record("order accepted");nextPickup();
  }
  function nextPickup(){
    const result=rack.retrieveFreight(manifest[pickup].unit_id,stand,ticket);
    if(!result.ok){phase="held";notice=result.reason;}
  }
  function startTravel(to) {
    const target=station(to),c=rail.control;
    trip=railLoadingStroke(target.x_m-x,c.max_speed_mps,Math.min(c.acceleration_mps2,c.service_brake_mps2));
    tripTime=0;phase=to==="east"?"outbound":"returning";record("depart "+at);
  }
  function action(){
    try{
      if(phase==="draft")start();
      else if(phase==="held"){phase="retrieving";notice="";nextPickup();}
      else if(phase==="ready" && machine.snapshot().secured_count===manifest.length)startTravel("east");
      else if(phase==="arrived" && at==="east" && speed===0){
        delivered.push(...manifest.map(m=>({...m,destination:"East receiving",order:ticket})));
        record("released at East receiving");manifest=[];machine.reset();phase="empty";
      }else if(phase==="empty")startTravel("west");
    }catch(e){notice=e.message;}
    paint();
  }
  function advance(dt){
    if(!(dt>0)||!Number.isFinite(dt))return;
    if(phase==="retrieving"){
      const id=manifest[pickup].unit_id;
      if(rack.takeFreight(id,stand,ticket)){
        record("at West staging · declared repack and inter-cell handoff",manifest[pickup]);pickup++;
        if(pickup===manifest.length){rack.releaseFreight(ticket);machine.start(manifest);phase="loading";}
        else nextPickup();
      }else if(!rack.busy){
        phase="held";notice="The reach-truck pickup was interrupted. The source and stand are reserved for this order.";
      }
    }else if(phase==="loading"){
      const previous=machine.snapshot(),s=machine.advance(dt);
      for(const p of s.pallets)if(p.secured && !previous.pallets.find(row=>row.unit_id===p.unit_id)?.secured)record("secured on "+p.slot_id,p);
      if(s.status==="complete")phase="ready";
    }else if(phase==="outbound"||phase==="returning"){
      const end=phase==="outbound"?east:west;
      tripTime=Math.min(trip.duration,tripTime+dt);const k=trip.sample(tripTime);
      x=station(at).x_m+k.position;speed=k.speed;
      if(tripTime>=trip.duration){x=end.x_m;speed=0;at=end.id;record("arrived "+at);
        phase=at==="east"?"arrived":"draft";if(phase==="draft"){occupied=false;selected.clear();inventoryStamp="";seed();}}
    }
    if(occupied||root.getClientRects().length)paint();
  }
  function mapState() {
    const s=machine.snapshot();
    return {scope:"browser freight",x_m:x,y_m:west.y_m,speed_m_s:speed,at_berth:phase==="outbound"||phase==="returning"?null:at,
      slots:rail.car.pallets.map(b=>{const p=s.pallets.find(r=>r.slot_id===b.id && r.secured);
        return {id:b.id,loaded:Boolean(p),secured:Boolean(p),unit_id:p?.unit_id??null,mass_kg:p?.mass_kg??0,size_m:p?.cargo_size_m??null};})};
  }
  function snapshot(){return {phase,at_berth:mapState().at_berth,vehicle:"PT1",rack_vehicle:"F-RT",railcar:"RT1",
    order:ticket,plan:structuredClone(manifest),west:machine.snapshot(),deck:mapState(),history:structuredClone(history),
    delivered:structuredClone(delivered),authority:"browser handling model"};}
  function paint(){
    if(occupied)onMap(mapState());
    if(!root.getClientRects().length)return;
    refreshStock();
    for(const [bay,field] of controls){field.value=selected.get(bay)||"";field.disabled=phase!=="draft";
      for(const o of field.options)o.disabled=Boolean(o.value && [...selected].some(([k,v])=>k!==bay && o.value===v));}
    let plan=manifest;
    if(phase==="draft"){try{plan=inputs(stock());}catch{plan=[];}}
    const sum=plan.reduce((v,m)=>v+m.mass_kg,0);
    el("total").textContent=plan.length+" / 3 positions · "+kg(sum)+" including "+kg(carrier_kg)+" per freight pallet";
    const s=machine.snapshot();
    const label=phase==="loading"?handlingText[s.phase]:phaseText[phase];
    el("phase").textContent=label;
    el("detail").textContent=phase==="retrieving"?manifest[pickup].contents+" · "+manifest[pickup].source+" → "+stand:
      phase==="loading"?s.active_unit_id+" → "+s.active_slot_id+" · "+Math.ceil(s.duration_s-s.elapsed_s)+" s remaining":
      phase==="outbound"||phase==="returning"?Math.ceil(trip.duration-tripTime)+" s remaining · "+Math.abs(speed).toFixed(2)+" m/s":
      phase==="ready"?"All selected restraints engaged.":phase==="arrived"?"Stopped. Goods may now be released.":
      phase==="draft"?"F-RT picks from the shelf. PT1 feeds the floor lift.":"";
    el("go").textContent=actionText[phase];el("go").disabled=!["draft","ready","arrived","empty","held"].includes(phase)||(phase==="draft"&&!plan.length);
    el("fill").hidden=phase!=="draft";el("fill").disabled=phase!=="draft"||stock().filter(fits).length<3;
    el("rate").value=document.getElementById("fleetRate").value;
    el("clock").textContent=document.getElementById("fleetPause").textContent;
    el("notice").textContent=notice;
    const inWest=phase==="loading"||phase==="ready"||phase==="draft"||phase==="retrieving";
    el("view").hidden=!inWest;if(inWest)view.update(s);
    const stamp=history.length+"/"+phase;if(stamp!==lastStamp){
      lastStamp=stamp;el("history").replaceChildren(...history.map(row=>{const li=document.createElement("li");
        li.textContent=row.order+" · "+(row.unit_id?row.unit_id+" · ":"")+row.event;return li;}));
    }
  }
  function reset(){if(ticket)rack.releaseFreight(ticket);machine.reset();phase="draft";at="west";x=west.x_m;speed=0;trip=null;
    occupied=false;ticket="";serial=0;manifest=[];history=[];delivered=[];selected.clear();inventoryStamp="";notice="";seed();paint();}
  el("go").onclick=action;el("rate").onchange=()=>{
    const rate=document.getElementById("fleetRate");rate.value=el("rate").value;rate.dispatchEvent(new Event("change",{bubbles:true}));};
  el("clock").onclick=()=>{document.getElementById("fleetPause").click();paint();};
  el("floor").onclick=()=>{
    const section=document.getElementById("fleetSection");
    if(section.value){section.value="";section.dispatchEvent(new Event("change",{bubbles:true}));}
    root.closest("dialog").close();
    document.getElementById("map").scrollIntoView({block:"center",behavior:"instant"});
    document.querySelector("#workcellActivity button")?.focus({preventScroll:true});
  };
  el("fill").onclick=()=>{
    if(phase!=="draft")return;
    const rows=stock().filter(fits);
    // Prefer the actual three registered cartons in the mixed-mass controller case.
    const ids=["F-N1-L1-B5","F-N1-L1-B3","F-N1-L1-B1"];
    const available=[...ids.map(id=>rows.find(p=>p.id===id)).filter(Boolean),...rows.filter(p=>!ids.includes(p.id))];
    if(available.length<3)return;
    bays.forEach((b,i)=>selected.set(b.id,available[i].id));notice="";paint();
  };
  seed();paint();return {advance,reset,paint,snapshot,ownsDeck:()=>occupied};
};

})();
