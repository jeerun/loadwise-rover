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
    const alreadySecured = guards.secured_pallets ?? [];
    if (alreadySecured.length) {
      const combined = plan([...alreadySecured, ...orders]);
      if (!alreadySecured.every((row, i) => combined[i].unit_id === row.unit_id))
        throw Error("Load the furthest empty position first; the path to this position is occupied.");
    }
    if (guards.feeder_arrives_loaded && ordered.length !== 1)
      throw Error("PT1 can arrive with exactly one pallet.");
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
      if (!guards.feeder_arrives_loaded) stroke("pick_up", fork.raised_top_m-fork.lowered_top_m, 0.10, 0.15);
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
