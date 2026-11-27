/* Operate RT1 in a browser shift using the recorded 360 kg commissioning trips. */
"use strict";
// Both the deck and its undeformed restraints use the car frame (+X along the deck).
// Centered tare and uniformly distributed rectangular units are static design assumptions.
function assessRailStowage(car, units, manifest) {
  const errors = [], occupied = [], seen = new Set(), assigned = new Set();
  const tolerance = 1e-9;
  let payload = 0, mx = 0, my = 0;
  for (const item of manifest.filter(item => item.loaded)) {
    const bay = car.pallets.find(p => p.id === item.id);
    const unit = units.find(c => c.id === item.unit_id);
    if (!bay || !unit) { errors.push("Unknown position or consignment."); continue; }
    if (seen.has(unit.id)) errors.push(unit.id + " appears in more than one position.");
    if (assigned.has(bay.id)) errors.push(bay.id + " is assigned twice.");
    seen.add(unit.id); assigned.add(bay.id);
    const [x, y] = item.offset_xy_m, [length, width] = unit.size_xy_m;
    if (![x, y, length, width, unit.height_m, unit.mass_kg].every(Number.isFinite) ||
        Math.min(length, width, unit.height_m, unit.mass_kg) <= 0) {
      errors.push(unit.id + " has invalid dimensions, mass or position."); continue;
    }
    if (2*Math.abs(x-bay.offset_xy_m[0]) + length > bay.size_xy_m[0]+tolerance ||
        2*Math.abs(y-bay.offset_xy_m[1]) + width > bay.size_xy_m[1]+tolerance)
      errors.push(unit.id + " exceeds the " + bay.id + " captive footprint.");
    if (unit.height_m > bay.top_m-car.deck_top_m+tolerance)
      errors.push(unit.id + " exceeds the " + bay.id + " unit-load height.");
    if (2*Math.abs(x)+length > car.length_m+tolerance || 2*Math.abs(y)+width > car.width_m+tolerance)
      errors.push(unit.id + " extends beyond the deck.");
    for (const previous of occupied)
      if (2*Math.abs(x-previous.x)<length+previous.length-tolerance &&
          2*Math.abs(y-previous.y)<width+previous.width-tolerance)
        errors.push(unit.id + " overlaps " + previous.id + ".");
    occupied.push({id:unit.id,x,y,length,width});
    if (Math.abs(unit.mass_kg-bay.design_loaded_kg)>tolerance)
      errors.push(bay.id + " requires its recorded " + bay.design_loaded_kg + " kg unit load.");
    payload += unit.mass_kg; mx += unit.mass_kg*x; my += unit.mass_kg*y;
  }
  if (payload > car.design_payload_limit_kg+tolerance) errors.push("Payload exceeds the deck design limit.");
  const gross = car.tare_design_kg+payload;
  const [westX, eastX] = car.bogie_center_offsets_x_m;
  const center = [mx/gross, my/gross];
  const east = gross*9.81*(center[0]-westX)/(eastX-westX), west = gross*9.81-east;
  if (west < -tolerance || east < -tolerance) errors.push("Combined load centre lies outside the supports.");
  const full = assigned.size===car.pallets.length;
  const secured = manifest.every(item=>!item.loaded || item.secured);
  return {
    errors, full, secured, ready:full && secured && !errors.length,
    payload_kg:payload, gross_kg:gross, center_xy_m:center, bogie_n:[west,east],
  };
}
window.createFactoryRailControl = function ({root, record, onChange}) {
  const berths = new Map();
  const trips = [];
  for (const source of [record, record.curve].filter(Boolean)) {
    for (const berth of source.spec.stations) berths.set(berth.id, berth);
    const col = Object.fromEntries(source.fields.map((field, index) => [field, index]));
    for (const key of ["eastbound", "westbound", "corner_north", "corner_west"]) {
      const trial = source.cases[key];
      if (!trial) continue;
      const final = trial.frames.at(-1);
      if (!trial.arrived || !final[col.release_permit] || final[col.v_m_s] !== 0) {
        throw new Error("Rail shift requires a stopped and released arrival for " + key);
      }
      trips.push({source, col, key, trial, end:final[col.time_s]});
    }
  }
  const car = record.spec.car;
  const mass = car.pallets.reduce((kg, pallet) => kg + pallet.design_loaded_kg, 0);
  const units = car.pallets.map((p, i) => ({
    id:"RT1-" + String(i+1).padStart(2,"0"), mass_kg:p.design_loaded_kg, size_xy_m:p.size_xy_m,
    height_m:p.top_m-car.deck_top_m
  }));
  let berth = "west", destination, phase, trip, elapsed, frame, completed, slots, selected, consignment;
  const nextDestinations = () => trips.filter(t => t.trial.origin === berth).map(t => t.trial.destination);
  const field = name => trip?.trial.frames[frame][trip.col[name]] ?? null;
  const moving = () => phase === "moving" || phase === "paused";
  function state() {
    const station = berths.get(berth);
    const xy = station.xy_m || [station.x_m, station.y_m];
    return {
      phase, active:moving(), paused:phase === "paused", loaded:slots.some(slot => slot.loaded),
      at_berth:moving() ? null : berth, origin:moving() || phase === "arrived" ? trip.trial.origin : berth,
      destination, completed, progress:trip ? elapsed / trip.end : 0,
      eta_s:trip ? Math.max(0, trip.end - elapsed) : null,
      x_m:field("x_m") ?? xy[0], y_m:field("y_m") ?? (trip ? record.spec.track.center_y_m : xy[1]),
      yaw_rad:field("yaw_rad") ?? 0, z_m:car.deck_top_m,
      release_permit:(moving() || phase === "arrived") && field("release_permit") === true, seq:field("seq"),
      time_s:field("time_s"), speed_m_s:field("v_m_s"), command_m_s:field("command_m_s"),
      reason:field("reason"), run_id:trip?.source.run_id ?? null, case_id:trip?.key ?? null, case:trip?.key ?? null,
      source_sha256:trip?.source.source_sha256 ?? null, selected, consignment,
      stowage:assessRailStowage(car,units,slots),
      payload_kg:slots.reduce((kg, slot) => kg + (slot.loaded ? slot.mass_kg : 0), 0),
      slots:slots.map(slot => ({...slot, berth:slot.loaded && moving() ? null : berth,
        offset_xy_m:slot.offset_xy_m.slice()}))
    };
  }

  const instruction = {empty:"Deck empty", loading:"Preparing freight", secured:"Ready to dispatch",
    moving:"In transit", paused:"Replay paused", arrived:"At destination · release granted"};
  root.innerHTML = '<div class="rt-heading"><strong>RT1 · Court shuttle</strong> <span id="rtPhase" role="status"></span></div>' +
    '<p id="rtAt"></p><h3>Deck load plan</h3><div id="rtDeck" role="group" aria-label="Choose a pallet position on the deck" style="position:relative;margin:.7rem 0;width:100%;max-width:27rem;min-height:94px;aspect-ratio:2.67;background:#26343a;border:2px solid #8f9c9d;border-radius:6px"></div>' +
    '<p id="rtPosition"></p><label>Consignment <select id="rtUnit"></select></label><p id="rtSlot"></p>' +
    '<p id="rtCheck" role="status"></p><details><summary>Fit and load distribution</summary><p id="rtFit"></p><p id="rtReactions"></p>' +
    '<p>Each position holds one secured unit load. Inner cartons and their contents are unscanned. Static reactions assume centered tare and uniform loads at rest. Structural certification and dynamic loads are outside this check.</p></details>' +
    '<label>Next berth <select id="rtDestination"></select></label> ' +
    '<button type="button" id="rtAction"></button>' +
    '<button type="button" id="rtRemove" hidden>Remove from plan</button>' +
    '<p><progress id="rtProgress" max="1" value="0" aria-label="Transfer playback"></progress> <output id="rtEta"></output></p>' +
    '<p id="rtReading"></p><details><summary>How freight reaches the deck</summary><div id="rtElevation"></div>' +
    '<p id="rtHandling"></p></details>' +
    '<details id="rtLoader"><summary>Inspect the recorded lift to West P1</summary><p>One free 120 kg pallet rises from the factory floor to the parked deck. Use Play or select a transfer event.</p>' +
    '<div id="rtLoaderView"></div><a href="Freight-Loading.html" target="_blank" rel="noopener">Open full-size lift view</a></details>' +
    '<details><summary>Control record</summary><p>Load and unload confirmations belong to this browser shift. ' +
    'RT1 follows a recorded QNX speed command and host-model position on each trip. Pausing freezes playback.</p>' +
    '<p id="rtSource" style="overflow-wrap:anywhere"></p></details>';
  const el = id => root.querySelector("#" + id);
  const y = m => 124 - 23 * m;
  const deckY = y(car.deck_top_m), railY = y(record.spec.track.running_surface_m), topY = y(record.spec.gantries.crossmember_top_m);
  el("rtElevation").innerHTML = '<svg viewBox="0 0 330 145" role="img" aria-label="Side elevation of the west floor lift, overhead support wheels and freight deck" style="display:block;width:100%;max-width:28rem">' +
    '<g fill="none" stroke="currentColor" stroke-width="2"><path d="M8 124H322"/>' +
    '<path d="M142 124V'+topY+'H288V124" opacity=".48"/><path d="M128 '+railY+'H300"/>' +
    '<rect x="167" y="'+deckY+'" width="100" height="5"/><path d="M178 '+(railY-4)+'V'+deckY+' M255 '+(railY-4)+'V'+deckY+'"/>' +
    '<circle cx="178" cy="'+(railY-4)+'" r="4"/><circle cx="255" cy="'+(railY-4)+'" r="4"/>' +
    '<rect x="47" y="118" width="53" height="6"/><path d="M47 118V'+deckY+'H162" stroke-dasharray="4 3"/>' +
    '<path d="M156 '+(deckY-4)+'l6 4-6 4"/></g><g fill="currentColor" font-family="system-ui,sans-serif" font-size="11">' +
    '<text x="135" y="'+(topY-6)+'">Overhead track</text><text x="180" y="'+(deckY+20)+'">Deck '+car.deck_top_m.toFixed(2)+' m</text>' +
    '<text x="10" y="103">Pallet lift</text><text x="10" y="139">Factory floor</text></g></svg>';
  el("rtHandling").textContent = "The overhead wheels support the deck. At West receiving, a floor lift raises one 120 kg pallet and a pusher slides it into P1. The measured lift trial uses a parked receiver.";
  el("rtLoader").addEventListener("toggle", () => {
    const view = el("rtLoaderView");
    if (!el("rtLoader").open) { view.replaceChildren(); return; }
    if (view.firstElementChild) return;
    const viewer = document.createElement("iframe");
    viewer.title = "West P1 · recorded QNX and Gazebo loading cell";
    viewer.src = "Freight-Loading.html#diagram";
    viewer.style.cssText = "width:100%;height:clamp(320px,60vh,580px);box-sizing:border-box;border:1px solid #627177";
    view.append(viewer);
  });
  for (const pallet of car.pallets) {
    const button = document.createElement("button");
    button.type = "button"; button.id = "rt" + pallet.id;
    button.style.cssText = "position:absolute;min-height:44px;transform:translate(-50%,-50%);padding:2px 0;line-height:1.2;";
    button.style.left = (50 + 100*pallet.offset_xy_m[0]/car.length_m) + "%";
    button.style.top = (50 - 100*pallet.offset_xy_m[1]/car.width_m) + "%";
    button.style.width = (100*pallet.size_xy_m[0]/car.length_m) + "%";
    button.style.height = (100*pallet.size_xy_m[1]/car.width_m) + "%";
    button.addEventListener("click", () => act("slot", pallet.id));
    el("rtDeck").append(button);
  }
  el("rtAction").addEventListener("click", () => act(el("rtAction").dataset.action));
  el("rtRemove").addEventListener("click", () => act("remove"));
  el("rtUnit").addEventListener("change", event => act("consignment", event.target.value));
  for (const unit of units) el("rtUnit").add(new Option(unit.id,unit.id));
  el("rtDestination").addEventListener("change", event => act("destination", event.target.value));

  function selectAvailableUnit() {
    const slot=slots.find(p=>p.id===selected);
    consignment=slot.unit_id ?? units.find(unit=>!slots.some(p=>p.loaded && p.unit_id===unit.id))?.id ?? "";
  }
  function choices() {
    const select = el("rtDestination");
    select.replaceChildren(...nextDestinations().map(id => new Option(berths.get(id).name, id)));
    destination = select.value;
  }
  function paint() {
    const s = state();
    const location = moving() ? berths.get(trip.trial.origin).name + " to " + berths.get(trip.trial.destination).name : berths.get(berth).name;
    el("rtAt").textContent = location + " · " + s.payload_kg + " / " + mass + " kg aboard";
    if (el("rtPhase").textContent !== instruction[phase]) el("rtPhase").textContent = instruction[phase];
    const slot = slots.find(p => p.id === selected);
    for (const p of slots) {
      const button = el("rt" + p.id), status = p.secured ? "Secured" : p.loaded ? "Loaded" : "Empty";
      button.setAttribute("aria-pressed", String(p.id === selected));
      button.style.outline = p.id === selected ? "2px solid #ffbd76" : "";
      button.textContent = p.id + " · " + (p.loaded ? p.unit_id + " · " : "") + status;
    }
    const design=car.pallets.find(p=>p.id===selected);
    const [x]=design.offset_xy_m;
    el("rtPosition").textContent=selected+" · "+(x<0?"West lift inlet aligns with this end position.":x>0?
      "This end position balances an equal load in P1.":"A centered load adds equal weight to both bogies.")+
      " Any of the three matching consignments fits here.";
    el("rtUnit").value=consignment;
    el("rtUnit").disabled=slot.loaded || moving() || phase==="arrived";
    for (const option of el("rtUnit").options) {
      const used=slots.find(p=>p.loaded && p.unit_id===option.value);
      option.disabled=Boolean(used && used.id!==selected);
      option.textContent=option.value+(used?" · "+used.id:" · available");
    }
    el("rtRemove").hidden=!slot.loaded || moving() || phase==="arrived";
    const plan=s.stowage;
    const remaining=slots.filter(p=>!p.loaded).length;
    const checks=plan.errors.length?plan.errors.join(" "):moving()?
      "Three consignments secured for this trip.":phase==="arrived"?
      "Release granted. Choose an occupied position to unload.":!plan.full?
      "Fill "+remaining+" remaining "+(remaining===1?"position.":"positions."):
      !plan.secured?"Secure each loaded position.":"Ready to dispatch · footprint, mass and restraints checked.";
    if(el("rtCheck").textContent!==checks)el("rtCheck").textContent=checks;
    el("rtCheck").dataset.ready=String(plan.ready);
    el("rtCheck").style.color=plan.ready?"#9de3b7":"";
    el("rtFit").textContent=[...design.size_xy_m,design.top_m-car.deck_top_m].map(m=>m.toFixed(2)).join(" × ")+" m unit-load envelope including the pallet · "+
      car.length_m.toFixed(2)+" × "+car.width_m.toFixed(2)+" m deck · "+plan.gross_kg+" kg gross including "+car.tare_design_kg+" kg tare.";
    el("rtReactions").textContent="Longitudinal centre of mass "+plan.center_xy_m[0].toFixed(3)+" m from deck centre · bogie reactions "+
      plan.bogie_n.map((force,i)=>(i?"positive-X ":"negative-X ")+(force/1000).toFixed(2)+" kN").join(" / ")+".";
    el("rtSlot").textContent = selected + " · " + slot.mass_kg + " kg pallet · " + (slot.loaded ?
      "on deck from " + berths.get(slot.origin).name : "at " + berths.get(berth).name) +
      ((selected !== "P1" || berth !== "west") && !moving() ? " · browser handling" : "");
    let command, caption;
    if (phase === "moving") [command, caption] = ["pause","Pause replay"];
    else if (phase === "paused") [command, caption] = ["resume","Resume replay"];
    else if (phase === "secured") [command, caption] = ["dispatch","Dispatch freight"];
    else if (phase === "arrived") [command, caption] = ["unload","Unload " + selected];
    else if (!slot.loaded) [command, caption] = ["load","Load " + selected];
    else [command, caption] = ["secure","Secure " + selected];
    el("rtAction").dataset.action = command;
    el("rtAction").textContent = caption;
    el("rtAction").disabled = command === "secure" && slot.secured || command === "unload" && !slot.loaded ||
      command==="dispatch" && !plan.ready;
    el("rtDestination").disabled = moving() || phase === "arrived";
    el("rtProgress").value = s.progress;
    el("rtEta").textContent = moving() ? s.eta_s.toFixed(1) + " s remaining" : completed + (completed === 1 ? " transfer complete" : " transfers complete");
    el("rtReading").textContent = phase==="secured" ? "Select a berth, then dispatch the "+mass+" kg load." :
      !moving() && phase !== "arrived" ? "Load and secure all three positions for the recorded " + mass + " kg trip." :
      "QNX " + s.command_m_s.toFixed(2) + " m/s · measured " + s.speed_m_s.toFixed(2) + " m/s · " + s.reason.toLowerCase().replaceAll("_"," ");
    el("rtSource").textContent = s.seq === null ? "Select a berth and dispatch to inspect its recorded run." :
      s.run_id + " · " + s.case_id + " · reply " + s.seq + " at " + s.time_s.toFixed(2) + " s · " + s.source_sha256;
    onChange?.(s);
  }
  function act(action, value) {
    const slot = slots.find(p => p.id === selected);
    const preparing = phase === "empty" || phase === "loading";
    if (action === "slot") {
      if (!slots.some(p => p.id === value)) return false;
      selected = value; selectAvailableUnit();
    } else if (action === "consignment") {
      if (!preparing || slot.loaded || !units.some(u=>u.id===value) ||
          slots.some(p=>p.loaded && p.unit_id===value)) return false;
      consignment=value;
    } else if (action === "destination") {
      if (moving() || phase === "arrived" || !nextDestinations().includes(value)) return false;
      destination = value;
      el("rtDestination").value = value;
    } else if (action === "load" && preparing && !slot.loaded) {
      const unit_id=value??consignment;
      const proposed=slots.map(p=>p.id===slot.id?{...p,loaded:true,unit_id}:p);
      if (assessRailStowage(car,units,proposed).errors.length) return false;
      slot.loaded = true; slot.unit_id=unit_id; slot.origin = berth; phase = "loading";
      selectAvailableUnit();
    } else if (action === "remove" && (preparing || phase==="secured") && slot.loaded) {
      slot.loaded=false;slot.secured=false;slot.origin=null;slot.unit_id=null;
      phase=slots.some(p=>p.loaded)?"loading":"empty";selectAvailableUnit();
    } else if (action === "secure" && preparing && slot.loaded && !slot.secured) {
      slot.secured = true;
      const next = slots.find(p => !p.secured);
      if (next) {selected=next.id;selectAvailableUnit();} else phase = "secured";
    } else if (action === "dispatch" && phase === "secured" && assessRailStowage(car,units,slots).ready) {
        const selected = trips.find(t => t.trial.origin === berth && t.trial.destination === destination);
        if (!selected || selected.trial.frames[0][selected.col.payload_kg] !== mass) return false;
        trip = selected; elapsed = 0; frame = 0; phase = "moving";
    } else if (action === "pause" && phase === "moving") phase = "paused";
    else if (action === "resume" && phase === "paused") phase = "moving";
    else if (action === "unload" && phase === "arrived" && slot.loaded) {
        if (!field("release_permit") || field("v_m_s") !== 0 || berth !== destination) return false;
        slot.loaded = false; slot.secured = false; slot.unit_id=null;slot.origin=null;
        const next = slots.find(p => p.loaded);
        if (next) selected = next.id;
        else { phase = "empty"; completed++; selected = slots[0].id; choices(); }
        selectAvailableUnit();
    } else return false;
    paint();
    return true;
  }
  function update(dtSeconds) {
    if (phase !== "moving" || !Number.isFinite(dtSeconds) || dtSeconds <= 0) return;
    elapsed = Math.min(trip.end, elapsed + dtSeconds);
    const frames = trip.trial.frames, time = trip.col.time_s;
    let i = frame, j = frames.length - 1;
    while (i < j) {
      const mid = Math.ceil((i+j)/2);
      if (frames[mid][time] <= elapsed) i = mid; else j = mid-1;
    }
    if (i === frame) return;
    frame = i;
    if (elapsed >= trip.end) { berth = trip.trial.destination; phase = "arrived"; }
    paint();
  }
  function reset() {
    berth = "west"; phase = "empty"; trip = null; elapsed = 0; frame = 0; completed = 0;
    slots = car.pallets.map(p => ({id:p.id, offset_xy_m:p.offset_xy_m, mass_kg:p.design_loaded_kg,
      loaded:false, secured:false, origin:null,unit_id:null}));
    selected = slots[0].id;
    selectAvailableUnit();choices();paint();
  }
  reset();
  return {state, update, reset, act};
};
