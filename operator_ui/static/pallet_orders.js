/* Task controls for the same running fleet. The original desk owns every order and receipt. */
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const survey = JSON.parse($("deliveryCatalog").textContent);
  const loads = new Map(survey.loads.map(load => [load.id, load]));
  const stations = new Map(survey.stations.map(station => [station.id, station]));
  const compact = id => {
    const s = stations.get(id);
    return s ? s.name + " · " + s.department : id;
  };
  const stationOptions = {
    "loaded-pallet": ["shipping", "dispatch", "storage", "packing"],
    "parts-case": ["storage-low", "storage-raised", "conveyor"],
    "scout-visit": ["packing", "service", "dispatch"]
  };
  const isVisit = id => id === "scout-visit";
  const manifestCargo = id => isVisit(id) ? "travel" : id;
  const departmentName = {shipping:"Shipping", dispatch:"Outbound", storage:"Storage",
    packing:"Packing", conveyor:"Conveyor", service:"Service"};
  function target(value) {
    const shelf = value.startsWith("storage-") ? value.slice(8) : null;
    const station = shelf ? "storage" : value;
    let label = departmentName[station] + " " + stations.get(station).department;
    if (shelf) {
      label = "Storage " + stations.get(station).department + " · " + (shelf === "low" ? "lower" : "upper") +
        " shelf (" + Math.round(survey.height_m[shelf] * 1000) + " mm)";
    }
    return {station, shelf, label};
  }
  function setField(id, value) {
    const field = $(id);
    field.value = value;
    if (field.value !== value) throw new Error("Unregistered selection for " + id);
    field.dispatchEvent(new Event(field.tagName === "INPUT" ? "input" : "change", {bubbles:true}));
  }
  function details(id, label) {
    const node = document.createElement("details");
    node.id = id;
    const title = document.createElement("summary");
    title.textContent = label;
    node.append(title);
    return node;
  }
  function install() {
    if (typeof window.squareFleetInspection !== "function" || !$("palletWorkcell")) return false;
    const snapshot = () => window.squareFleetInspection();
    document.body.classList.add("deliveryEdition");
    document.title = "Fleet orders · LoadWise Rover";
    const mast = document.querySelector(".fleetMast");
    mast.querySelector("h1 .dispatchOn").textContent = "Factory dispatch";
    mast.querySelector(".fleetDirections").textContent = "Choose a task and its destination. The fleet assigns an available vehicle.";
    const header = document.querySelector("body > header");
    header.querySelector(".sectionName").textContent = "Operations";
    const nav = header.querySelector("nav");
    const evidence = details("deliveryEvidence", "Evidence");
    const links = document.createElement("div");
    links.className = "deliveryEvidenceLinks";
    const showroom = location.protocol === "file:" ? "Factory-Photographs.html" : "../showroom.html";
    for (const [id, href, title] of [
      ["mapPickupReplay", "Twin-Mobile-Pick.html?case=offset", "Compare two forklift pickups"],
      ["mapPickupFilm", "Paired-Pickup.mp4", "Watch the pickup film · 20 s"],
      ["mapShowroom", showroom, "Factory showroom"],
      ["mapFactoryShift", "Factory-Control.html#incident", "Replay a registered QNX shift (LWFC)"],
      ["mapMixedFloor", "Mixed-Floor.html", "Mixed-floor workcell"]
    ]) {
      const link = document.createElement("a");
      link.id = id;
      link.href = href;
      link.textContent = title;
      link.target = "_blank";
      link.rel = "noopener";
      link.setAttribute("aria-label", title + " (opens in a new tab)");
      links.append(link);
    }
    links.append(...Array.from(nav.children));
    evidence.append(links);
    nav.append($("qnxCoverageLink"), evidence);
    const launch = $("fleetLaunch");
    const scenarios = details("deliveryScenarios", "Fleet scenarios");
    scenarios.append(launch.querySelector(".fleetPresets"));
    launch.append(scenarios);
    scenarios.addEventListener("click", e => { if (e.target.closest("button")) scenarios.open = false; });
    for (const menu of [evidence, scenarios]) {
      document.addEventListener("click", event => { if (!menu.contains(event.target)) menu.open = false; });
      menu.addEventListener("keydown", event => {
        if (event.key === "Escape") { menu.open = false; menu.querySelector("summary").focus(); }
      });
    }

    const desk = document.createElement("section");
    desk.id = "deliveryDesk";
    desk.className = "dispatchOn";
    desk.setAttribute("aria-label", "Assign a fleet task");
    desk.innerHTML = `<section id="deliveryTour" aria-labelledby="tourStep" hidden>
      <div aria-live="polite" aria-atomic="true"><h2 id="tourStep" tabindex="-1"></h2><p id="tourInstruction"></p></div>
      <button type="button" id="tourFocus">Show control</button><button type="button" id="tourEnd">End tour</button>
    </section><form id="deliveryForm">
      <div class="deliveryTitle"><h2 id="deliveryTitle">New delivery</h2></div>
      <label>Task<select id="deliveryLoad"></select></label>
      <label><span id="deliveryTargetLabel">Deliver to</span><select id="deliveryTo"></select></label>
      <button id="deliverySend" type="submit" aria-describedby="deliveryFeedback">Send delivery</button>
    </form><div id="deliveryMessage">
      <span id="deliveryFeedback" role="status" aria-live="polite" aria-atomic="true"></span>
      <div id="deliveryTrip" role="group" aria-label="Delivery route on the map" hidden>
        <button type="button" class="tripStop" id="tripPickup" aria-controls="map"><small id="tripFromLabel">Pickup</small><strong id="tripFrom"></strong></button>
        <span class="tripLine" aria-hidden="true"></span>
        <button type="button" class="tripStop" id="tripReceiver" aria-controls="map"><small id="tripToLabel">Receiver</small><strong id="tripTo"></strong></button>
        <div class="tripAssignment"><small id="tripTicket">Vehicle</small><strong id="tripVehicle"></strong><span id="tripPhase" hidden></span></div>
      </div>
      <button type="button" id="deliveryPlace" hidden></button>
      <button type="button" id="deliveryLocate" aria-controls="map" hidden>Find on map</button>
      <button type="button" id="deliveryAnother" hidden>New order</button>
    </div><span id="deliveryHandoffStatus" class="fleetSr" role="status" aria-live="polite" aria-atomic="true"></span>
    <section id="deliveryHandoffs" aria-labelledby="deliveryHandoffTitle" hidden>
      <h2 id="deliveryHandoffTitle">Load handoffs</h2><ul></ul>
    </section>
    <p id="deliveryLiftStudy" hidden>
      <a id="deliveryLiftLink" href="Twin-Mobile-Pick.html?case=offset" target="_blank" rel="noopener" aria-describedby="deliveryLiftSource">What if one pallet is misaligned?</a>
      <span id="deliveryLiftSource">Recorded QNX experiment · Opens in a new tab</span>
    </p>`;
    const command = document.createElement("div");
    command.className = "deliveryCommand";
    mast.before(command);
    command.append(mast, desk);
    for (const id of Object.keys(stationOptions)) {
      if (isVisit(id)) {
        $("deliveryLoad").add(new Option("Scout visit · route only", id));
        continue;
      }
      const load = loads.get(id);
      const name = id === "loaded-pallet" ? "Pallet" : load.name;
      $("deliveryLoad").add(new Option(name + " · " + Number(load.mass_kg) + " kg", id));
    }
    $("deliveryLoad").add(new Option("Rack transfer · Shipping F…", "rack-transfer"));
    const equipmentTasks = new Map([["shelves","Choose shelf, tier & bay…"],["conveyor","Place on conveyor…"],
      ["receiving","Load shelf cartons on the shuttle…"],["rail","Replay a recorded shuttle trip…"]]);
    const equipmentGroup = document.createElement("optgroup");
    equipmentGroup.label = "Placement workcells";
    for (const [key,label] of equipmentTasks) equipmentGroup.append(new Option(label,"plant-"+key));
    $("deliveryLoad").append(equipmentGroup);

    const panel = $("fleetPanel");
    const toolbar = document.querySelector(".fleetTools");
    toolbar.append(document.querySelector(".fleetSectionBar"));
    $("whole").textContent = "Fit map";
    $("whole").setAttribute("aria-label", "Fit the entire factory in view");
    const advanced = details("deliveryAdvanced", "Manual controls & order history");
    panel.append(advanced);
    for (const sel of [".fleetOrders", "#fleetStatus", "#fleetArrivals", ".fleetNote", "#fleetNativeLifts", "#fleetOrderBook"]) {
      advanced.append(panel.querySelector(sel));
    }
    installFleetShiftLog(advanced, snapshot);
    const heading = panel.querySelector(".fleetHeading h2");
    heading.textContent = "Fleet activity";
    panel.querySelector(".fleetOverview > strong").textContent = "Vehicles";
    const scope = document.createElement("p");
    scope.id = "deliveryScope";
    heading.parentElement.after(scope);
    const shift = document.createElement("dl");
    shift.id = "deliveryTotals";
    shift.setAttribute("aria-label", "Current shift");
    shift.innerHTML = '<div><dt>En route</dt><dd id="shiftMoving">0</dd></div><div><dt>Awaiting unload</dt><dd id="shiftUnload">0</dd></div><div><dt>Placed</dt><dd id="shiftPlaced">0</dd></div>';
    scope.after(shift);
    function updateScope() {
      let authority = "Recorded QNX routes";
      if (typeof window.squarePresenterRoute === "function") {
        // Once connected, dispatch retains live authority and holds requests across a disconnect.
        authority = window.squareLiveInspection?.().ready === false
          ? "Live QNX disconnected · New requests held" : "Live QNX route requests";
      }
      setCopy(scope, authority + " · Browser motion");
    }
    const presenterStatus = $("liveStatus");
    if (presenterStatus) new MutationObserver(updateScope).observe(presenterStatus, {childList:true});
    panel.addEventListener("click", e => {
      if (e.target.closest("[data-next-order]")) advanced.open = true;
    }, true);
    $("fleetEditMapOrder").addEventListener("click", () => {
      if (["edit","review","next"].includes($("fleetEditMapOrder").dataset.action)) advanced.open = true;
    }, true);

    let latest = null;
    let sentChoice = null;
    let submission = false;
    let feedback = null;
    const picker = $("deliveryTo"), loadField = $("deliveryLoad");
    const signature = () => loadField.value + "/" + picker.value;
    const vehicleName = id => Array.from($("fleetVehicle").options).find(o => o.value === id)?.text || id;
    const stationLabel = id => stations.has(id) ? target(id).label : id;
    installFleetMotionMonitor($("map"), snapshot, vehicleName, stationLabel, receiverHold);
    for (const pin of document.querySelectorAll("#fleetLayer .fleetCarPin")) {
      pin.dataset.vehicleName = vehicleName(pin.dataset.fleetActor);
    }
    const renderHandoffs = installHandoffs(snapshot, vehicleName);
    const tour = $("deliveryTour");
    const markTourControl = installTourSpotlight(desk);
    const tourStart = document.createElement("button");
    tourStart.id = "tourStart";
    tourStart.type = "button";
    tourStart.textContent = "Take a tour";
    tourStart.setAttribute("aria-controls", tour.id);
    launch.prepend(tourStart);
    function openTour() {
      tour.hidden = false;
      tourStart.hidden = true;
      render();
      $("tourStep").focus({preventScroll:true});
    }
    tourStart.onclick = openTour;
    $("tourEnd").onclick = () => {
      markTourControl(null);
      tour.hidden = true;
      tourStart.hidden = false;
      tourStart.focus();
    };
    $("tourFocus").onclick = () => {
      const control = $(tour.dataset.control);
      control.focus();
      control.scrollIntoView({block:"center", behavior:"instant"});
    };
    function selectDestinations() {
      picker.replaceChildren(...stationOptions[loadField.value].map(value => new Option(target(value).label, value)));
    }
    function candidate(state, dest) {
      const kinds = isVisit(loadField.value) ? ["scout"] : loads.get(loadField.value).vehicles;
      const open = $("fleetDoor").value === "open";
      const routes = survey.routes.filter(([kind, , to, gate]) =>
        kinds.includes(kind) && to === dest.station && gate === open);
      const options = [];
      for (const vehicle of state.vehicles) {
        if (!kinds.includes(vehicle.kind) || !["Ready", "Arrived", "Placed", "QNX hold", "Live hold"].includes(vehicle.state)
            || vehicle.handling || vehicle.cargo_aboard) continue;
        const route = routes.find(([kind, origin]) => kind === vehicle.kind && origin === vehicle.station);
        if (route) options.push({vehicle, distance:route[4]});
      }
      return options.sort((a,b) => a.distance - b.distance)[0]?.vehicle || null;
    }
    function setCopy(node, value) { if (node.textContent !== value) node.textContent = value; }
    const stationPins = Array.from(document.querySelectorAll("#fleetLayer [data-fleet-station]"));
    function mapStops(origin, destination, visit) {
      for (const pin of stationPins) {
        const role = pin.dataset.fleetStation === origin ? (visit ? "From" : "Pickup") :
          pin.dataset.fleetStation === destination ? (visit ? "Visit" : "Receiver") : "";
        if ((pin.dataset.tripStop || "") === role) continue;
        if (role) {
          pin.dataset.tripStop = role;
          pin.setAttribute("aria-description", role + " for the delivery shown above");
        } else {
          delete pin.dataset.tripStop;
          pin.removeAttribute("aria-description");
        }
      }
    }
    for (const field of [$("tripPickup"), $("tripReceiver")]) {
      field.onclick = () => {
        const station = stations.get(field.dataset.station);
        if (!station) return;
        setField("fleetSection", station.department);
        $("map").scrollIntoView({block:"center", behavior:"instant"});
        stationPins.find(pin => pin.dataset.fleetStation === station.id)?.focus({preventScroll:true});
      };
    }
    function render() {
      updateScope();
      const state = snapshot(), dest = target(picker.value), next = candidate(state, dest);
      const visit = isVisit(loadField.value);
      setCopy($("deliveryTitle"), visit ? "Station visit" : "New delivery");
      setCopy($("deliveryTargetLabel"), visit ? "Visit station" : "Deliver to");
      const committed = sentChoice === signature();
      const actor = latest && state.vehicles.find(v => v.id === latest.vehicle);
      const row = latest?.order == null ? null : state.history.find(h => h.order === latest.order && h.vehicle === latest.vehicle);
      const again = $("deliveryAnother"), send = $("deliverySend");
      const locate = $("deliveryLocate");
      locate.hidden = !(committed && row && actor);
      if (!locate.hidden) locate.setAttribute("aria-label", "Find " + vehicleName(actor.id) + " on the map");
      send.disabled = submission || committed || !next;
      setCopy(send, submission ? "Requesting route…" : committed ? "Order sent" : visit ? "Send Scout" : "Send delivery");
      again.hidden = !committed || submission;
      renderHandoffs(state, latest);
      setCopy($("shiftMoving"), String(state.vehicles.filter(v => v.eta_remaining_s != null).length));
      setCopy($("shiftUnload"), String(state.vehicles.filter(v => v.place_option && v.handling?.phase !== "place").length));
      setCopy($("shiftPlaced"), String(state.history.filter(order => order.placed_at != null).length));
      const palletJobs = state.history.filter(order =>
        order.decision === "ADMIT" && order.cancelled_at == null &&
        order.manifest?.vehicle_kind === "forklift" && order.manifest.cargo_id === "loaded-pallet"
      );
      const assignedForklifts = new Set(palletJobs.map(order => order.vehicle));
      $("deliveryLiftStudy").hidden = assignedForklifts.size < 2;
      if (!tour.hidden) {
        const step = Math.min(3, assignedForklifts.size + 1);
        const destination = palletJobs[0]?.to === "shipping" ? "packing" : "shipping";
        const zone = target(destination).label;
        setCopy($("tourStep"), ["1 of 3 · Send a pallet", "2 of 3 · Assign the second forklift", "3 of 3 · Inspect a QNX decision"][step-1]);
        setCopy($("tourInstruction"), step === 1 ? "Choose Pallet and Shipping F, then press Send delivery." :
          step === 2 ? "Keep Pallet selected. Choose " + zone + " and press Send delivery. Both trucks appear on the map." :
          "Open the misaligned-pallet experiment. Compare what happens to Bay A and Bay B while your shift continues here.");
        const control = step === 3 ? $("deliveryLiftLink") : loadField.value !== "loaded-pallet" ? loadField :
          picker.value !== (step === 1 ? "shipping" : destination) ? picker :
          send.disabled && !again.hidden ? again : send.disabled ? picker : send;
        tour.dataset.control = control.id;
        $("tourFocus").disabled = submission;
        markTourControl(submission ? null : control, step);
        setCopy($("tourFocus"), step === 3 ? "Find experiment" : "Show control");
        setCopy($("tourEnd"), step === 3 ? "Finish tour" : "End tour");
      }
      const vehicle = committed ? actor : next;
      const trip = $("deliveryTrip"), announcement = $("deliveryFeedback");
      trip.hidden = Boolean(feedback) || !vehicle;
      announcement.classList.toggle("fleetSr", !trip.hidden);
      if (trip.hidden) {
        mapStops(null, null, visit);
        setCopy(announcement, feedback || "No available vehicle has an approved route to this destination. Choose another destination or use manual controls.");
        return;
      }
      const origin = committed ? row?.from ?? latest.origin : vehicle.station;
      const receiver = committed ? row?.to ?? dest.station : dest.station;
      const from = compact(origin);
      const to = committed ? latest.label : dest.label;
      const name = vehicleName(vehicle.id);
      const phase = committed ? orderPhase(state, row, vehicle, visit) : "";
      setCopy($("tripFromLabel"), visit ? "From" : "Pickup");
      setCopy($("tripToLabel"), visit ? "Visit" : "Receiver");
      setCopy($("tripFrom"), from);
      setCopy($("tripTo"), to);
      mapStops(origin, receiver, visit);
      for (const [button, stationId, label] of [[$("tripPickup"), origin, from], [$("tripReceiver"), receiver, to]]) {
        if (button.dataset.station !== stationId || button.title !== label) {
          button.dataset.station = stationId;
          button.title = label;
          button.setAttribute("aria-label", "Show " + label + " on the map");
        }
      }
      setCopy($("tripTicket"), row && committed ? "Order " + row.order : "Vehicle");
      setCopy($("tripVehicle"), name);
      setCopy($("tripPhase"), phase);
      $("tripPhase").hidden = !phase;
      if (committed) {
        const ticket = row ? "Order " + row.order + ". " : "";
        const journey = visit && row?.arrived_at != null
          ? "Visit complete at " + to + ". Started at " + from
          : "From " + from + " to " + to + ". " + phase;
        setCopy(announcement, ticket + name + ". " + journey + ".");
      } else {
        const direction = visit ? " will travel empty from " + from + " to " : " will collect at " + from + " and deliver to ";
        setCopy(announcement, name + direction + to + ".");
      }
    }
    function orderPhase(state, row, vehicle, visit) {
      if (!row) return vehicle.state === "Live hold" ? "Live QNX unavailable · held" : "Requesting QNX route";
      if (row.placed_at != null) return "Placed";
      if (row.cancelled_at != null) return "Cancelled";
      if (row.decision === "HOLD") return "QNX held the route";
      if (row.arrived_at != null) {
        if (visit) return "Visit complete";
        if (vehicle.order_id !== row.order) return "Arrived";
        if (vehicle.handling?.phase === "place") return vehicle.state;
        return vehicle.place_option ? receiverHold(state, vehicle) || "Ready to unload" : "Arrived";
      }
      return vehicle.wait_for ? "Waiting for " + vehicleName(vehicle.wait_for) : vehicle.state;
    }
    function previewVehicle() {
      const state = snapshot(), next = candidate(state, target(picker.value));
      if (next && next.id !== state.selected) setField("fleetVehicle", next.id);
    }
    function beginChoice() { sentChoice = null; latest = null; feedback = null; previewVehicle(); render(); }
    let previousTask = loadField.value;
    loadField.onchange = () => {
      if (loadField.value.startsWith("plant-")) {
        const section = loadField.value.slice(6);
        loadField.value = previousTask;
        if(section === "shelves") shelves.open(); else plant.open(section);
        return;
      }
      if (loadField.value === "rack-transfer") {
        loadField.value = previousTask;
        openRackMap();
        return;
      }
      previousTask = loadField.value;
      selectDestinations(); beginChoice();
    };
    picker.onchange = beginChoice;
    $("deliveryLocate").onclick = () => {
      if (!latest) return;
      const pin = document.querySelector('#fleetLayer .fleetCarPin[data-fleet-actor="' + CSS.escape(latest.vehicle) + '"]');
      if (!pin) return;
      $("whole").click();
      if (snapshot().selected !== latest.vehicle) setField("fleetVehicle", latest.vehicle);
      pin.focus({preventScroll:true});
      $("map").scrollIntoView({block:"center", behavior:"instant"});
    };
    $("deliveryAnother").onclick = () => { beginChoice(); loadField.focus(); };
    $("deliveryForm").onsubmit = async event => {
      event.preventDefault();
      if (submission || sentChoice === signature()) return;
      const state = snapshot(), dest = target(picker.value), actor = candidate(state, dest);
      if (!actor) { render(); return; }
      submission = true;
      feedback = null;
      const choice = signature();
      loadField.disabled = picker.disabled = true;
      try {
        setField("fleetVehicle", actor.id);
        setField("fleetLoadReference", "");
        const cargo = manifestCargo(loadField.value);
        setField("fleetCargo", cargo);
        setField("fleetDestination", dest.station);
        if (dest.shelf) setField("fleetShelfTier", dest.shelf);
        if ($("fleetAssign").disabled) {
          feedback = $("fleetStatus").textContent;
          return;
        }
        const intent = {vehicle:actor.id, origin:actor.station, label:dest.label, order:null};
        latest = intent;
        sentChoice = choice;
        render();
        // The existing presenter or recorded dispatcher remains the sole route authority.
        await $("fleetAssign").onclick();
        if (latest !== intent) return;
        const after = snapshot();
        const order = after.history.slice(state.history.length).find(h => h.vehicle === actor.id &&
          h.to === dest.station && h.manifest?.cargo_id === cargo);
        if (order) latest.order = order.order;
        else if (after.vehicles.find(v => v.id === actor.id)?.state !== "Live hold") {
          sentChoice = null; latest = null; feedback = "No order was issued. Review the vehicle in manual controls.";
        }
      } finally {
        submission = false; loadField.disabled = picker.disabled = false; render();
      }
    };
    selectDestinations();
    const cartons = installCartons(snapshot, desk);
    const rackMap = window.shippingRackMap;
    const rackDesk = installRackSlotDesk({rack:rackMap.rack, onMap:cartons.show, onReplay:cartons.replay,
      onFind:() => shelves.openFinder(rackButton)});
    const rackButton = document.createElement("button");
    rackButton.type="button";
    rackButton.id="deliveryRackMap";
    rackButton.textContent="Choose a box";
    rackButton.setAttribute("aria-label","Choose a box · Shipping F rack map");
    rackButton.setAttribute("aria-controls","rackSlotDesk");
    rackButton.setAttribute("aria-haspopup","dialog");
    $("deliveryCartons").before(rackButton);
    const findBox = document.createElement("button");
    findBox.type="button";findBox.id="deliveryFindBox";findBox.textContent="Find a box";
    findBox.setAttribute("aria-controls","factoryShelfDesk");findBox.setAttribute("aria-haspopup","dialog");
    findBox.onclick=()=>shelves.openFinder(findBox);
    const phoneActions = matchMedia("(max-width:640px)");
    function positionFinder() {
      const focused = document.activeElement === findBox;
      if (phoneActions.matches) $("deliverySend").before(findBox);
      else $("tourStart").before(findBox);
      if (focused) findBox.focus({preventScroll:true});
    }
    positionFinder();
    phoneActions.addEventListener("change", positionFinder);
    function openRackMap(slotId) {
      rackMap.activate();
      rackDesk.open(slotId || snapshot().stock.selected);
    }
    rackButton.onclick=()=>openRackMap();
    function prepareOrder(task,destination) {
      if(submission)return;
      setField("deliveryLoad",task);
      setField("deliveryTo",destination);
      const send=$("deliverySend");
      (send.disabled?picker:send).focus();
    }
    const shelves=installFactoryShelfDesk({catalog:survey.shelves,rack:rackMap.rack,
      activateShipping:()=>rackMap.activate(),openShipping:openRackMap,
      locateShipping:cartons.show,
      showSection:zone=>setField("fleetSection",zone),
      sendPartsCase:tier=>prepareOrder("parts-case","storage-"+tier)});
    const plant=installFactoryControls({data:survey,launch,shelves,prepareOrder,openRackMap,
      shift:snapshot,showSection:zone=>setField("fleetSection",zone)});
    window.factoryWorkcells=plant;
    window.addEventListener("loadwise:rack-address",e=>openRackMap(e.detail));
    rackMap.onChange=()=>{if ($("rackSlotDesk").open) rackDesk.refresh();shelves.refresh();};
    $("fleetReset").addEventListener("click", beginChoice);
    $("fleetDoor").addEventListener("change", beginChoice);
    // Existing rows change on dispatch, arrival, cancellation, load placement and live refusal.
    new MutationObserver(render).observe($("fleetHistory"), {childList:true});
    previewVehicle();
    render();
    const entry = new URL(location.href);
    if (entry.searchParams.has("rack")) openRackMap(entry.searchParams.get("rack"));
    else if (entry.searchParams.has("shelf")) shelves.open(entry.searchParams.get("shelf"));
    else if (entry.searchParams.has("workcell")) plant.open(entry.searchParams.get("workcell"));
    if (entry.searchParams.get("tour") === "1") {
      entry.searchParams.delete("tour");
      try { history.replaceState(history.state, "", entry); } catch { /* Local-file history can be restricted. */ }
      openTour();
    }
    window.dispatchEvent(new Event("loadwise:desk-ready"));
    return true;
  }

  // Native selects cannot paint a pseudo-element consistently. The ring follows
  // the real control and lets every pointer and keyboard event reach it.
  function installTourSpotlight(desk) {
    const ring = document.createElement("div");
    ring.id = "tourSpotlight";
    ring.setAttribute("aria-hidden", "true");
    const number = document.createElement("span");
    ring.append(number);
    let target = null, frame = 0, events, observer, reveal = false;
    function place() {
      frame = 0;
      if (!target) return;
      const width = document.documentElement.clientWidth, height = window.innerHeight;
      let rect = target.getBoundingClientRect();
      if (reveal && (rect.top < 26 || rect.bottom > height - 14 || rect.left < 0 || rect.right > width)) {
        target.scrollIntoView({block:"center", inline:"nearest", behavior:"instant"});
        rect = target.getBoundingClientRect();
      }
      reveal = false;
      const left = Math.max(3, rect.left - 5), top = Math.max(3, rect.top - 5);
      const right = Math.min(width - 3, rect.right + 5), bottom = Math.min(height - 3, rect.bottom + 5);
      ring.hidden = !rect.width || !rect.height || right <= left || bottom <= top;
      if (ring.hidden) return;
      Object.assign(ring.style, {left:left+"px", top:top+"px", width:(right-left)+"px", height:(bottom-top)+"px"});
    }
    function schedule() { if (!frame) frame = requestAnimationFrame(place); }
    function release() {
      if (!target) return;
      target.removeAttribute("data-tour-target");
      const ids = (target.getAttribute("aria-describedby") || "").split(/\s+/).filter(id => id && id !== "tourInstruction");
      if (ids.length) target.setAttribute("aria-describedby", ids.join(" "));
      else target.removeAttribute("aria-describedby");
      observer.unobserve(target);
      target = null;
    }
    return (next, step) => {
      if (next === target && (!next || number.textContent === String(step))) return;
      release();
      if (!next) {
        events.abort();
        observer.disconnect();
        cancelAnimationFrame(frame);
        frame = 0;
        ring.remove();
        return;
      }
      if (!ring.isConnected) {
        events = new AbortController();
        const options = {capture:true, passive:true, signal:events.signal};
        window.addEventListener("scroll", schedule, options);
        window.addEventListener("resize", schedule, options);
        window.visualViewport?.addEventListener("resize", schedule, options);
        window.visualViewport?.addEventListener("scroll", schedule, options);
        observer = new ResizeObserver(schedule);
        observer.observe(desk);
        ring.hidden = true;
        document.body.append(ring);
      }
      target = next;
      target.dataset.tourTarget = "true";
      const description = target.getAttribute("aria-describedby");
      target.setAttribute("aria-describedby", [description,"tourInstruction"].filter(Boolean).join(" "));
      observer.observe(target);
      number.textContent = String(step);
      reveal = true;
      schedule();
    };
  }

  function receiverHold(state, actor) {
    if (actor.place_option.occupied) return "Receiver occupied";
    const key = actor.place_option.key;
    const reserved = state.vehicles.some(other => other.id !== actor.id && other.handling?.phase === "place" &&
      key === other.station + "/" + (other.manifest.shelf_level || other.manifest.target_kind));
    return reserved ? "Receiver in use" : "";
  }

  function installHandoffs(snapshot, vehicleName) {
    const section = $("deliveryHandoffs"), list = section.querySelector("ul");
    const emptyPlace = $("deliveryPlace");
    const status = $("deliveryHandoffStatus");
    const deskPosition = document.createComment("Load handoffs in the delivery desk");
    status.before(deskPosition);
    const drawing = $("drawing");
    const monitor = $("motionMonitor"), monitorTitle = monitor.querySelector(":scope > summary");
    const monitorLabel = monitorTitle.getAttribute("aria-label");
    const badge = document.createElement("span");
    badge.className = "motionHandoffCount";
    badge.setAttribute("aria-hidden", "true");
    badge.hidden = true;
    monitorTitle.append(badge);
    const queue = document.createElement("details");
    queue.id = "fleetMapHandoffs";
    queue.hidden = true;
    queue.innerHTML = '<summary><strong></strong><small></small></summary>';
    monitor.querySelector(".motionPanel").before(queue);
    const queueTitle = queue.querySelector("strong"), queueState = queue.querySelector("small");
    let immersive = false;
    function positionHandoffs() {
      const inWorkspace = monitor.dataset.context === "camera" || Boolean(monitor.closest(".mapExpanded"));
      if (inWorkspace !== immersive) {
        immersive = inWorkspace;
        queue.open = immersive;
      }
      // Move the actual confirmation controls. There is one guarded handler and one live
      // announcement even when an operator switches views halfway through a placement.
      const showInMonitor = queue.open && (immersive || monitor.open);
      const focused = section.contains(document.activeElement) ? document.activeElement : null;
      if (showInMonitor && section.parentElement !== queue) queue.append(section);
      if (!showInMonitor && section.parentElement === queue) deskPosition.after(section);
      // Both disclosures can close while a vehicle arrives. Keep its live region
      // outside the disclosures and outside the camera's inert map layers.
      if ((immersive || showInMonitor) && status.parentElement !== drawing) drawing.append(status);
      if (!immersive && !showInMonitor && status.parentElement === drawing) deskPosition.after(status);
      if (focused && document.activeElement !== focused && !focused.closest("[inert]")) focused.focus({preventScroll:true});
    }
    queue.addEventListener("toggle", positionHandoffs);
    monitor.addEventListener("toggle", positionHandoffs);
    document.addEventListener("loadwise:camera-vehicle", positionHandoffs);
    document.addEventListener("loadwise:map-expanded", positionHandoffs);
    const rows = new Map();
    let currentPlace = emptyPlace;
    function makeRow(actor) {
      const row = document.createElement("li");
      row.innerHTML = '<div><strong></strong><small></small></div><button type="button"></button>';
      const button = row.querySelector("button");
      button.dataset.handoffOrder = String(actor.order_id);
      button.dataset.handoffVehicle = actor.id;
      list.append(row);
      return {row, button, title:row.querySelector("strong"), detail:row.querySelector("small")};
    }
    function announceOrder(entry, outcome) {
      const {handoffOrder, handoffVehicle} = entry.button.dataset;
      const receiving = entry.title.textContent.replaceAll(" · ", ", ");
      return "Order " + handoffOrder + ", " + vehicleName(handoffVehicle) + " at " + receiving + ". " + outcome + ".";
    }
    list.addEventListener("click", event => {
      const button = event.target.closest("button[data-handoff-order]");
      if (!button) return;
      const state = snapshot();
      const actor = state.vehicles.find(v => v.id === button.dataset.handoffVehicle &&
        String(v.order_id) === button.dataset.handoffOrder);
      if (button.disabled || !actor?.place_option || actor.handling?.phase === "place" || receiverHold(state, actor)) return;
      const wasFocused = document.activeElement === button;
      setField("fleetVehicle", actor.id);
      const action = $("fleetEditMapOrder");
      if (action.dataset.action !== "place" || action.disabled) return;
      action.click();
      if (wasFocused) {
        const next = Array.from(list.querySelectorAll("button:not(:disabled)")).find(b => b !== button);
        (next || (section.parentElement === queue ? $("motionSource") : $("deliveryLoad"))).focus({preventScroll:true});
      }
    });
    return (state, latest) => {
      const active = new Set();
      const transitions = [];
      const counts = {ready:0, occupied:0, placing:0};
      let latestPlace = emptyPlace;
      for (const actor of state.vehicles) {
        const placing = actor.handling?.phase === "place";
        if (!actor.place_option && !placing) continue;
        const id = actor.order_id, ticket = actor.manifest;
        active.add(id);
        if (!rows.has(id)) rows.set(id, makeRow(actor));
        const {row, button, title, detail} = rows.get(id);
        const station = departmentName[actor.station] + " " + stations.get(actor.station).department;
        const receiving = ticket.target_kind === "approach" ? station : station + " · " + ticket.target_label;
        const blocked = placing ? "" : receiverHold(state, actor);
        const action = placing ? actor.state : blocked || actor.place_option.label;
        if (title.textContent !== receiving) title.textContent = receiving;
        const description = vehicleName(actor.id) + " · " + ticket.cargo_label + " · Order " + id;
        if (detail.textContent !== description) detail.textContent = description;
        if (button.textContent !== action) {
          button.textContent = action;
          if (!placing) transitions.push(announceOrder(rows.get(id), blocked || "Ready to place"));
        }
        button.disabled = placing || Boolean(blocked);
        button.setAttribute("aria-label", action + " · " + receiving + " · " + description);
        row.dataset.phase = placing ? "placing" : blocked ? "occupied" : "ready";
        counts[row.dataset.phase]++;
        if (actor.place_option && latest?.order === id && latest.vehicle === actor.id) latestPlace = button;
      }
      if (currentPlace !== latestPlace) {
        currentPlace.removeAttribute("id");
        latestPlace.id = "deliveryPlace";
        currentPlace = latestPlace;
      }
      for (const [id, entry] of rows) {
        if (active.has(id)) continue;
        // Removing a row on reset or on reassignment is not a completed placement.
        if (state.history.some(h => h.order === id && h.vehicle === entry.button.dataset.handoffVehicle && h.placed_at != null)) {
          transitions.push(announceOrder(entry, "Placement complete"));
        }
        entry.row.remove();
        rows.delete(id);
      }
      section.hidden = !active.size;
      const countText = active.size + (active.size === 1 ? " handoff" : " handoffs");
      const statuses = [];
      if (counts.ready) statuses.push(counts.ready + " ready");
      if (counts.occupied) statuses.push(counts.occupied + " blocked");
      if (counts.placing) statuses.push(counts.placing + " placing");
      if (!active.size && queue.contains(document.activeElement)) monitorTitle.focus({preventScroll:true});
      queue.hidden = badge.hidden = !active.size;
      if (!active.size && !immersive && queue.open) queue.open = false;
      if (active.size) {
        const badgeText = statuses.length === 1 ? statuses[0] : counts.ready + "/" + active.size + " ready";
        if (badge.textContent !== badgeText) badge.textContent = badgeText;
        if (queueTitle.textContent !== countText) queueTitle.textContent = countText;
        const stateText = statuses.join(" · ");
        if (queueState.textContent !== stateText) queueState.textContent = stateText;
      }
      const label = active.size ? [monitorLabel, countText, ...statuses].join(", ") : monitorLabel;
      if (monitorTitle.getAttribute("aria-label") !== label) monitorTitle.setAttribute("aria-label", label);
      if (transitions.length) status.textContent = transitions.join(" ");
      else if (!state.history.length && status.textContent) status.textContent = "";
    };
  }

  function installCartons(snapshot, desk) {
    const opener = document.createElement("button");
    opener.id = "deliveryCartons";
    opener.type = "button";
    opener.textContent = "Pickup records";
    opener.setAttribute("aria-haspopup", "dialog");
    opener.setAttribute("aria-controls", "deliveryCartonDialog");
    document.querySelector(".fleetSectionBar").append(opener);
    const dialog = document.createElement("dialog");
    dialog.id = "deliveryCartonDialog";
    dialog.setAttribute("aria-labelledby", "deliveryCartonTitle");
    dialog.innerHTML = `<h2 id="deliveryCartonTitle">Find a rack carton</h2>
      <p>Shipping F · 2 racks, 3 shelf levels</p>
      <label>Carton address<select id="deliveryCartonSlot"></select></label>
      <div class="deliveryCartonActions"><button id="deliveryInspect" type="button">Replay pallet pickup</button>
      <button id="deliveryOnMap" type="button">Show on map</button></div>
      <button id="deliveryCartonClose" type="button" aria-label="Close carton selection">Close</button>`;
    desk.after(dialog);
    const slots = $("deliveryCartonSlot"), items = snapshot().stock.items;
    const byAddress = new Map(items.map(item => [item.id, item]));
    const groups = new Map();
    for (const item of items) {
      const rack = "Rack " + (item.rack || item.rack_id);
      const title = rack + " · Shelf " + item.level;
      if (!groups.has(title)) {
        const group = document.createElement("optgroup"); group.label = title;
        groups.set(title, group); slots.append(group);
      }
      groups.get(title).append(new Option(rack + " / Shelf " + item.level + " / Bay " + item.bay, item.id));
    }
    let returnToPickupButton = true;
    opener.onclick = () => {
      returnToPickupButton = true;
      const selected = snapshot().stock.selected;
      if (byAddress.has(selected)) slots.value = selected;
      dialog.showModal();
      slots.focus({preventScroll:true});
    };
    function mapCarton(id = slots.value) {
      const item = byAddress.get(id);
      if (!item) return;
      setField("fleetSection", "F");
      setField("fleetStockRack", item.rack_id);
      setField("fleetStockTier", String(item.level));
      setField("fleetStockItem", item.id);
      return item;
    }
    $("deliveryInspect").onclick = () => {
      const item = mapCarton();
      if (item && $("palletWorkcell").dataset.slot === item.id) $("palletWorkcell").click();
    };
    $("palletWorkcellDialog").addEventListener("close", () => {
      if (dialog.open) $("deliveryInspect").focus({preventScroll:true});
      else if ($("rackSlotDesk")?.open) $("rackSlotReplay").focus({preventScroll:true});
    });
    function show(id, reopen) {
      const item = mapCarton(id);
      if (!item) return;
      const registry = window.shippingRackMap;
      registry.activate();
      registry.markLocation({id:item.id,zone:"F",xyz_m:item.center_xyz_m}, reopen || (bay => registry.open(bay)));
      const pin = $("factoryShelfPin");
      pin.textContent = "Open " + item.id;
      pin.setAttribute("aria-controls", reopen ? "factoryShelfDesk" : "rackSlotDesk");
      $("fleetStockDetail").click();
      $("map").scrollIntoView({block:"center",behavior:"instant"});
      requestAnimationFrame(() => (pin.hidden ? $("deliveryRackMap") : pin).focus({preventScroll:true}));
    }
    $("deliveryOnMap").onclick = () => { returnToPickupButton=false; dialog.close(); show(slots.value); };
    $("deliveryCartonClose").onclick = () => dialog.close();
    dialog.addEventListener("close", () => { if(returnToPickupButton) opener.focus({preventScroll:true}); });
    return {
      show,
      replay(id) {
        if (mapCarton(id) && $("palletWorkcell").dataset.slot === id) $("palletWorkcell").click();
      }
    };
  }

  if (!install()) {
    const observer = new MutationObserver(() => { if (install()) observer.disconnect(); });
    observer.observe(document.body, {childList:true, subtree:true});
  }
})();
