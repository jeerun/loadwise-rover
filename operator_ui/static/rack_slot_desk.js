// Select locations in the front elevation of the registered Shipping F racks.
function installRackSlotDesk({rack, onMap, onReplay, onFind}) {
  const dialog = document.createElement("dialog");
  dialog.id = "rackSlotDesk";
  dialog.setAttribute("aria-labelledby", "rackSlotTitle");
  dialog.innerHTML = `<header class="rsHead"><div><p>Shipping F</p><h2 id="rackSlotTitle" tabindex="-1">Rack transfer</h2></div>
    <button type="button" id="rackSlotClose">Close</button></header>
    <div class="rsBody"><section class="rsMap" aria-label="Shipping F storage map">
      <div class="rsTop"><h3>Rack map</h3><div id="rackSlotBanks" role="group" aria-label="Rack"></div></div>
      <p id="rackSlotHint">Select a box by its net weight, or use the arrow keys to move between bays.</p>
      <div class="rsElevation" id="rackSlotFace" role="group" aria-label="Storage bays" aria-describedby="rackSlotHint"></div>
      <div class="rsSelectedBay"><div><small>Selected bay</small><strong id="rackLocationReadout"></strong></div>
        <button type="button" id="rackSlotMap">Show on map</button></div>
      <button type="button" id="rackFindCargo">Find cargo across the factory</button>
      <div class="rsStaging"><h3>Transfer stands</h3><div id="rackSlotStands" role="group" aria-label="Transfer stands"></div></div>
    </section><section class="rsOrder" aria-label="Reach truck order">
      <div class="rsOrderHead"><h3>Reach truck F-RT</h3><span id="rackSlotTruck"></span></div>
      <div class="rsModes" role="group" aria-label="Transfer direction">
        <button type="button" data-rack-operation="pick">Pick to stand</button>
        <button type="button" data-rack-operation="putaway">Store on shelf</button>
      </div>
      <dl class="rsRoute"><div><dt>From</dt><dd id="rackSlotFrom"></dd></div><div><dt>To</dt><dd id="rackSlotTo"></dd></div>
        <div><dt>Carton</dt><dd><span id="rackSlotCargo"></span><small id="rackSlotContents"></small></dd></div><div><dt>Shelf height</dt><dd id="rackSlotHeight"></dd></div></dl>
      <dl class="rsMasses"><div><dt>Carton net</dt><dd id="rackSlotNet"></dd></div><div><dt>Pallet</dt><dd id="rackSlotTare"></dd></div><div><dt>Total on forks</dt><dd id="rackSlotGross"></dd></div></dl>
      <button type="button" id="rackSlotSend" aria-describedby="rackSlotFeedback">Send reach truck</button>
      <p id="rackSlotFeedback" role="status" aria-live="polite" aria-atomic="true"></p>
      <div class="rsInspect"><button type="button" id="rackSlotReplay" aria-describedby="rackSlotScope">Replay recorded pickup</button></div>
      <p id="rackSlotScope"></p>
      <details class="rsStability" id="rackSlotStability"><summary>Can the truck tip?</summary>
        <p>A high load raises the centre of mass. The browser truck lifts while stationary, creeps straight to clear the shelf, then lowers the load before moving across bays.</p>
        <p>In a separate level-floor Gazebo turn with a 12 kg carton and a 4 kg pallet, QNX held the truck until mast travel fell from 2.832 m to 0.455 m. The truck finished the turn upright.</p>
        <a href="Shipping-Turn-Evidence.html" target="_blank" rel="noopener">Explore the stability traces ↗</a>
        <a data-static-plot href="../results/endurance-v2/shipping-loaded-turn/loaded-turn.png" target="_blank" rel="noopener">Open the printable figure ↗</a>
      </details>
    </section></div><section class="rsHistory" aria-labelledby="rackSlotJobsTitle">
      <h3 id="rackSlotJobsTitle">Transfer activity</h3><ol id="rackSlotJobs"></ol><p id="rackSlotNoJobs">No transfers this shift.</p>
    </section>`;
  document.body.append(dialog);
  const find = id => dialog.querySelector("#" + id);
  const face = find("rackSlotFace"), bankBar = find("rackSlotBanks"), stands = find("rackSlotStands");
  const setText = (el, text) => { if (el.textContent !== text) el.textContent = text; };
  const setAttr = (el, name, value) => { if (el.getAttribute(name) !== value) el.setAttribute(name, value); };
  const buttons = new Map(), standButtons = new Map(), jobRows = new Map();
  const locationName = loc => loc.kind === "slot" ? loc.id : "Stand " + loc.id.split("-").at(-1);
  const kg = n => n + " kg";
  const massSummary = load => kg(load.net_mass_kg) + " net · " + kg(load.gross_mass_kg) + " with pallet";
  const phaseName = {approach:"Approaching",lift:"Lifting",carry:"Carrying",lower:"Lowering",
    complete:"Placed",cancelled:"Cancelled"};
  let bank = "", slotId = "", standId = "", operation = "pick", faceBank = "", opener, notice = "", submittedId = null;

  function button(label, key, id) {
    const el = document.createElement("button");
    el.type = "button";
    el.dataset[key] = id;
    el.textContent = label;
    return el;
  }
  function drawFace(slots) {
    const visible = slots.filter(slot => slot.rack === bank);
    face.replaceChildren();
    buttons.clear();
    faceBank = bank;
    face.setAttribute("aria-label", "Shipping F rack " + bank + " front elevation");
    const levels = [...new Set(visible.map(s => s.level))].sort((a,b)=>b-a);
    for (const level of levels) {
      const row = document.createElement("div");
      row.className = "rsShelf";
      const label = document.createElement("strong");
      label.className = "rsLevel";
      label.textContent = "L" + level;
      label.setAttribute("aria-label", "Level " + level);
      row.append(label);
      const tier = visible.filter(s=>s.level===level).sort((a,b)=>a.bay-b.bay);
      const height = document.createElement("small");
      height.textContent = tier[0].support_top_m.toFixed(2) + " m";
      label.append(height);
      for (const slot of tier) {
        const cell = button("", "rackCell", slot.id);
        cell.className = "rsCell";
        cell.innerHTML = '<span class="rsCarton" aria-hidden="true"><span class="rsCellMass"></span></span><span class="rsAddress"></span>';
        cell.lastElementChild.textContent = "B" + slot.bay;
        buttons.set(slot.id, cell);
        row.append(cell);
      }
      face.append(row);
    }
  }
  function updateLocation(el, loc, selected) {
    const state = loc.reserved_by != null ? "Reserved" : loc.cargo_id ? "Occupied" : "Empty";
    const label = locationName(loc) + " · " + state + (loc.cargo_id ? " · Carton " + loc.cargo_id + " · " + massSummary(loc) : "");
    setAttr(el,"aria-label",label);
    setAttr(el,"title",label);
    setAttr(el,"aria-pressed",String(selected));
    setAttr(el,"data-state",state.toLowerCase());
    setAttr(el,"data-loaded",String(Boolean(loc.cargo_id)));
    if (loc.kind === "slot" && loc.cargo_size_m) {
      // The map uses the registered front elevation; its shelf heights are labeled in metres.
      const height = String(loc.cargo_size_m[2]);
      if (el.style.getPropertyValue("--rs-case-height") !== height) el.style.setProperty("--rs-case-height",height);
    }
    return state;
  }
  function renderJobs(state) {
    const latest = state.jobs.slice(-5).reverse();
    const ids = new Set(latest.map(job=>String(job.id)));
    for (const [id,row] of jobRows) {
      if (!ids.has(id)) { row.remove(); jobRows.delete(id); }
    }
    find("rackSlotNoJobs").hidden = Boolean(latest.length);
    for (const job of latest.slice().reverse()) {
      const id = String(job.id);
      let row = jobRows.get(id);
      if (!row) {
        row = document.createElement("li");
        row.dataset.rackJob = id;
        row.innerHTML = '<div><strong></strong><small></small><small class="rsJobMass"></small></div><span></span><button type="button">Cancel</button>';
        const cancel = row.lastElementChild;
        cancel.setAttribute("aria-label","Cancel transfer " + id);
        cancel.onclick = () => {
          const result = rack.cancel(job.id);
          notice = result.ok ? "Transfer cancelled." : result.reason;
          refresh();
        };
        find("rackSlotJobs").prepend(row);
        jobRows.set(id,row);
      }
      setAttr(row,"data-phase",job.phase);
      setAttr(row,"data-status",job.status);
      setText(row.querySelector("strong"),job.from + " → " + job.to);
      setText(row.querySelector("small"),"Carton " + job.cargo_id);
      setText(row.querySelector(".rsJobMass"),massSummary(job));
      const phase = phaseName[job.phase] || job.phase;
      setText(row.children[1],job.status === "active" ? phase + " · " + Math.ceil(job.remaining_s) + " s" : phase);
      row.lastElementChild.hidden = job.status !== "active" || job.picked_s != null;
    }
  }
  function refresh() {
    if (!dialog.open) return;
    const state = rack.snapshot();
    const slot = state.slots.find(s=>s.id===slotId), stand = state.stands.find(s=>s.id===standId);
    if (!slot || !stand) return;
    if (faceBank !== bank) drawFace(state.slots);
    for (const el of bankBar.children) setAttr(el,"aria-pressed",String(el.dataset.rackBank===bank));
    for (const loc of state.slots) {
      const cell = buttons.get(loc.id);
      if (!cell) continue;
      updateLocation(cell,loc,loc.id===slotId);
      setText(cell.querySelector(".rsCellMass"),loc.cargo_id ? kg(loc.net_mass_kg) : "Empty");
      cell.tabIndex = loc.id === slotId ? 0 : -1;
    }
    for (const loc of state.stands) {
      const el = standButtons.get(loc.id);
      const status = updateLocation(el,loc,loc.id===standId);
      setText(el.querySelector(".rsStandContents"),loc.cargo_id || status);
      const tag = el.querySelector(".rsStandMass");
      tag.hidden = !loc.cargo_id;
      setText(tag,loc.cargo_id ? massSummary(loc) : "");
    }
    const isPick = operation === "pick";
    for (const el of dialog.querySelectorAll("[data-rack-operation]"))
      setAttr(el,"aria-pressed",String(el.dataset.rackOperation===operation));
    const [from,to] = isPick ? [slot,stand] : [stand,slot];
    setText(find("rackLocationReadout"),locationName(slot)+" · "+(slot.contents || "Empty"));
    setText(find("rackSlotFrom"),locationName(from));
    setText(find("rackSlotTo"),locationName(to));
    const active = state.active;
    const carrying = active?.from === from.id && active?.to === to.id && active.picked_s != null;
    const load = from.cargo_id ? from : carrying ? state.held_load : null;
    setText(find("rackSlotCargo"),load?.cargo_id || "Empty");
    setText(find("rackSlotContents"),load?.contents || "");
    setText(find("rackSlotNet"),load ? kg(load.net_mass_kg) : "—");
    setText(find("rackSlotTare"),load ? kg(load.pallet_mass_kg) : "—");
    setText(find("rackSlotGross"),load ? kg(load.gross_mass_kg) : "—");
    setText(find("rackSlotHeight"),slot.support_top_m.toFixed(3) + " m");
    const result = rack.preview("F-RT",from.id,to.id);
    find("rackSlotSend").disabled = !result.ok;
    setText(find("rackSlotTruck"),state.active ? "Working" : "Available");
    const last = submittedId == null ? null : state.jobs.find(j=>j.id===submittedId);
    let message = notice || (result.ok ? "Ready to transfer · " + Math.ceil(result.duration_s) + " simulated seconds" : result.reason);
    if (last?.status === "active") message = "Order accepted. Both locations are reserved.";
    if (last?.status === "completed") message = "Carton " + last.cargo_id + " placed at " + last.to + ".";
    setText(find("rackSlotFeedback"),message);
    renderJobs(state);
  }
  function chooseBank(next, slots) {
    bank = next;
    const previous = slots.find(s=>s.id===slotId);
    const locations = slots.filter(s=>s.rack===bank);
    slotId = (locations.find(s=>s.level===previous?.level && s.bay===previous?.bay) || locations[0]).id;
  }
  function chooseOperation(next, state) {
    operation = next;
    const isPick = next === "pick";
    const suitable = loc => loc.reserved_by == null && Boolean(loc.cargo_id) !== isPick;
    if (!state.stands.some(s=>s.id===standId && suitable(s)))
      standId = (state.stands.find(suitable) || state.stands[0]).id;
    // Keep the selected rack bay. The reason below the button explains an occupied
    // destination or empty source so an operator can select a different cell.
  }
  const layout = rack.snapshot();
  for (const name of new Set(layout.slots.map(slot=>slot.rack))) {
    const el = button(name,"rackBank",name);
    bankBar.append(el);
  }
  for (const loc of layout.stands) {
    const el = button("","rackStand",loc.id);
    el.innerHTML = '<strong></strong><small class="rsStandContents"></small><small class="rsStandMass"></small>';
    el.firstElementChild.textContent = locationName(loc);
    stands.append(el);
    standButtons.set(loc.id,el);
  }
  const reference = layout.reference_load;
  setText(find("rackSlotScope"),"Browser orders use the selected carton's weight. Each recorded QNX pickup used a " +
    kg(reference.net_mass_kg) + " carton on a " + kg(reference.pallet_mass_kg) + " pallet (" + kg(reference.gross_mass_kg) + " total).");
  dialog.addEventListener("click",event=>{
    const el = event.target.closest("button");
    if (!el || el.disabled) return;
    const {rackCell,rackBank,rackStand,rackOperation} = el.dataset;
    if (rackCell) slotId = rackCell;
    else if (rackStand) standId = rackStand;
    else if (rackBank) chooseBank(rackBank,rack.snapshot().slots);
    else if (rackOperation) chooseOperation(rackOperation,rack.snapshot());
    else return;
    notice = "";
    submittedId = null;
    refresh();
  });
  face.addEventListener("keydown",event=>{
    const current = event.target.closest("[data-rack-cell]");
    if (!current || !["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","Home","End"].includes(event.key)) return;
    event.preventDefault();
    const locations = rack.snapshot().slots.filter(s=>s.rack===bank);
    const cell = locations.find(s=>s.id===current.dataset.rackCell);
    let {bay,level} = cell;
    if (event.key === "ArrowLeft") bay--;
    if (event.key === "ArrowRight") bay++;
    if (event.key === "ArrowUp") level++;
    if (event.key === "ArrowDown") level--;
    if (event.key === "Home") bay = Math.min(...locations.map(s=>s.bay));
    if (event.key === "End") bay = Math.max(...locations.map(s=>s.bay));
    const next = locations.find(s=>s.level===level && s.bay===bay);
    if (next) buttons.get(next.id).focus();
  });
  find("rackSlotSend").onclick = () => {
    const [from,to] = operation === "pick" ? [slotId,standId] : [standId,slotId];
    const result = rack.submit("F-RT",from,to);
    submittedId = result.ok ? result.job_id : null;
    notice = result.ok ? "" : result.reason;
    refresh();
  };
  find("rackSlotMap").onclick = () => { opener=null; close(); onMap(slotId); };
  find("rackFindCargo").hidden = !onFind;
  find("rackFindCargo").onclick = () => { close(); onFind(); };
  find("rackSlotReplay").onclick = () => onReplay(slotId);
  find("rackSlotClose").onclick = close;
  function close() { if (dialog.open) dialog.close(); }
  dialog.addEventListener("close",()=>{
    if (opener?.isConnected && !document.querySelector("dialog[open]")) opener.focus({preventScroll:true});
  });
  function open(requested) {
    const state = rack.snapshot();
    const selected = state.slots.find(s=>s.id===requested) || state.slots.find(s=>s.id===slotId) || state.slots[0];
    slotId = selected.id;
    bank = selected.rack;
    chooseOperation(selected.cargo_id || !state.stands.some(s=>s.cargo_id) ? "pick" : "putaway",state);
    notice = "";
    submittedId = null;
    if (!dialog.open) {
      opener = document.activeElement;
      dialog.showModal();
      dialog.scrollTop = 0;
      find("rackSlotTitle").focus({preventScroll:true});
    }
    refresh();
  }
  return {open,refresh,close};
}
