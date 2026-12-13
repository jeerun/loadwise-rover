// This view reads the current browser shift. It never issues, resumes or places an order.
(() => {
  "use strict";
  const finite = Number.isFinite;
  const number = n => Number(n.toFixed(3)).toString();
  const seconds = n => finite(n) ? n.toFixed(1) + " s" : "—";
  const kg = n => finite(n) ? number(n) + " kg" : "Mass unavailable";
  const put = (el, text) => { if (el.textContent !== text) el.textContent = text; };
  const steps = [
    ["Requested", "requested_at"], ["Loaded", "loaded_at"], ["Arrived", "arrived_at"],
    ["Placing", "placement_started_at"], ["Placed", "placed_at"], ["Cancelled", "cancelled_at"]
  ];
  const actions = {stop:"Stop requested", resume:"Resume requested", yield:"Yield requested"};
  const speech = {
    placed: "Placed", "visit-complete": "Visited", held: "Route held", cancelled: "Cancelled",
    arrived: "Unplaced", placing: "Placing", "awaiting-unload": "To unload", "en-route": "En route", "operator-stop": "Stopped",
    pickup: "Picking up", "traffic-wait": "Yielding", scheduled: "Reserved", waiting: "Waiting"
  };

  const visit = row => !row.manifest || row.manifest.cargo_id === "travel";

  function status(row, actor, state, progress) {
    // Past orders can refer to a vehicle that is now on a different job.
    if (finite(row.cancelled_at)) return ["cancelled", "Cancelled", row.cancelled_at];
    if (row.decision === "HOLD") return ["held", "Route held", row.requested_at];
    if (finite(row.placed_at)) return ["placed", "Placed", row.placed_at];
    if (finite(row.arrived_at)) {
      if (visit(row)) return ["visit-complete", "Visit complete", row.arrived_at];
      // A service stop or a carrier approach has no unload at this station.
      if (actor?.order_id !== row.order || (!actor.place_option && !actor.handling))
        return ["arrived", "Arrived · No placement", row.arrived_at];
    }
    if (actor?.order_id === row.order) return progress(state, actor, row);
    return ["unknown", "No completion recorded"];
  }

  function summarize(state, progress) {
    const items = state.history.map(row => {
      const actor = state.vehicles.find(v => v.id === row.vehicle);
      const [phase, label, end] = status(row, actor, state, progress);
      const pickup = actor?.order_id === row.order && actor.handling?.phase === "pickup";
      return {row, kind:actor?.kind, phase, label, end, visit:visit(row), pickup};
    });
    const placed = items.filter(i => i.phase === "placed");
    const mass = placed.reduce((total, {row}) => {
      const m = row.manifest?.mass_kg;
      return finite(m) && m >= 0 ? total + m : NaN;
    }, 0);
    const loads = items.filter(i => !i.visit).length;
    const visits = items.length - loads;
    const visited = items.filter(i => i.phase === "visit-complete").length;
    const start = items[0].row.requested_at;
    const finish = items.reduce((t, i) => Math.max(t, i.end ?? state.time_s), start);
    return {items, start, finish, mass, placed:placed.length, loads, visited, visits,
      settled:items.every(i => finite(i.end)), complete:placed.length + visited === items.length};
  }

  function make(tag, cls, parent, text) {
    const node = document.createElement(tag);
    node.className = cls;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }

  window.installShiftResults = (monitor, button, vehicle, station, exchange, replyLabel, progress) => {
    const recap = make("div", "shiftRecap", monitor.querySelector(".motionFleetRows"));
    recap.hidden = true;
    recap.innerHTML = '<div><strong></strong><span></span></div><p></p><div class="srBrief"></div>';
    const brief = recap.lastElementChild;
    const camera = document.getElementById("fleetCameras");
    button.setAttribute("aria-controls", "shiftReport");
    button.innerHTML = '<svg viewBox="0 0 18 16" width="15" height="14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1 3h10M4 8h13M2 13h6"/></svg>Results';
    const dialog = make("dialog", "", document.body);
    dialog.id = "shiftReport";
    dialog.setAttribute("aria-labelledby", "srTitle");
    dialog.innerHTML = `
      <header><div><small>LoadWise Rover &nbsp; / &nbsp; Factory map</small>
        <h2 id="srTitle">Shift results</h2></div>
        <button type="button" class="srBack" autofocus>Back to map</button></header>
      <div class="srScroll">
        <div class="srMetrics">
          <div><span>Loads placed</span><b></b></div><div><span>Mass placed</span><b></b></div>
          <div><span>Visits</span><b></b></div><div><span>Elapsed</span><b></b></div>
        </div>
        <div class="srClock"><strong></strong><span></span></div>
        <div class="srGrid">
          <div class="srPlot">
            <div class="srLegend"><span>Pickup</span><span>Route incl. waits</span><span>At bay</span><span>Placing</span>
              <span class="srStops" hidden>Stop request</span><span class="srResumes" hidden>Resume</span></div>
            <p class="srHint">Select a robot for its timeline and QNX reply.</p>
            <div class="srRows"></div>
          </div>
          <section id="shiftOrderDetail" class="srDetail" aria-label="Selected order">
            <div class="srOver"></div><h3></h3><p class="srCargo"></p>
            <ol class="srEvents"></ol>
            <div class="srQnx">
              <div><span></span><strong></strong></div>
              <p class="srReason"></p>
              <details><summary>Host request &amp; QNX reply</summary><div class="srWire"></div></details>
            </div>
          </section>
        </div>
      </div>
      <footer><span class="srScope">Browser motion · Recorded QNX routes</span>
        <button type="button" class="srSave">Save shift log</button></footer>`;
    const find = sel => dialog.querySelector(sel);
    const rows = find(".srRows"), detail = find(".srDetail");
    const small = matchMedia("(max-width: 760px)");
    const wire = find(".srWire");
    let current, selected, openedFor, wireToken, lastBrief;
    const tracks = new Map();
    function route(r) { return station(r.from) + " → " + station(r.to); }
    function outcome(i) { return speech[i.phase] || i.label; }

    function paintRecap(report) {
      // Do not rebuild a focused button on every telemetry sample.
      const tail = report.items.slice(-5);
      const key = JSON.stringify(tail.map(i => [i.row.order, i.phase, i.end, i.row.seq]));
      if (key === lastBrief) return;
      lastBrief = key;
      const count = [];
      if (report.loads) count.push(report.placed + "/" + report.loads + " placed");
      if (report.visits) count.push(report.visited + "/" + report.visits + (report.visits === 1 ? " visit" : " visits"));
      put(recap.querySelector("strong"), report.complete ? "All orders complete" :
        report.settled ? "Check outcomes" : "No vehicles in transit");
      put(recap.querySelector("span"), report.loads ? kg(report.mass) : "Travel only");
      put(recap.querySelector("p"), count.join("  ·  ") + (report.items.length > 5 ? "  ·  Latest 5 below" : ""));
      const focusOrder = brief.contains(document.activeElement) && document.activeElement.dataset.order;
      brief.replaceChildren();
      for (const i of tail) {
        const r = i.row;
        const b = make("button", "", brief);
        b.type = "button";
        b.dataset.order = r.order;
        b.dataset.phase = i.phase;
        b.setAttribute("aria-haspopup", "dialog");
        make("span", "", b, vehicle(r.vehicle));
        make("small", "", b, station(r.to));
        make("b", "", b, outcome(i) + (finite(i.end) ? " · " + seconds(i.end) : ""));
        b.onclick = () => open(r.order);
        if (b.dataset.order === focusOrder) b.focus({preventScroll:true});
      }
    }

    function updateEvents(i) {
      const events = steps.filter(([,field]) => finite(i.row[field])).map(([l,field]) => [l,i.row[field]]);
      for (const e of i.row.browser_motion_events || []) {
        if (finite(e.time_s)) events.push([actions[e.action] || "Browser event", e.time_s]);
      }
      events.sort((a,b) => a[1] - b[1]);
      const list = find(".srEvents");
      const key = JSON.stringify(events);
      if (list.dataset.stamps === key) return;
      list.dataset.stamps = key;
      list.replaceChildren();
      for (const [name, at] of events) {
        const li = make("li", "", list, name);
        make("b", "", li, seconds(at));
      }
    }

    async function showWire(i) {
      const token = wireToken = {};
      const row = i.row;
      wire.textContent = "Checking route exchange…";
      try {
        const pair = await exchange(row, i.kind);
        if (token !== wireToken) return;
        wire.replaceChildren();
        for (const [key, label] of [["request","Host → QNX"], ["reply","QNX → Host"]]) {
          make("small", "", wire, label);
          make("pre", "", wire, pair[key]).dataset.wire = key;
        }
      } catch {
        if (token === wireToken) wire.textContent = "Verified exchange unavailable for this order.";
      }
    }

    function inspect(i) {
      const r = i.row;
      if (openedFor !== r.order) {
        openedFor = r.order;
        detail.dataset.order = r.order;
        put(find("h3"), route(r));
        const cargo = r.manifest;
        put(find(".srCargo"), [i.visit ? "Travel only" : [kg(cargo?.mass_kg), cargo?.cargo_label].filter(Boolean).join(" · "),
          cargo?.target_label].filter(Boolean).join("  ·  "));
        put(find(".srQnx span"), r.mode === "LIVE_QNX" ? "Live QNX" : "Recorded QNX");
        put(find(".srQnx strong"), replyLabel(r) ? "#" + r.seq + "  " + r.decision : "No verified reply");
        const ev = r.route_evidence;
        const facts = [];
        if (ev?.reason) facts.push(ev.reason === "ADMITTED" ? "Route approved" : ev.reason.replaceAll("_"," "));
        if (r.decision === "ADMIT" && finite(ev?.distance_m)) facts.push(number(ev.distance_m) + " m route");
        if (finite(ev?.guest_decision_ns)) facts.push(number(ev.guest_decision_ns / 1000) + " µs guest decision");
        put(find(".srReason"), facts.join("  ·  "));
        showWire(i);
      }
      put(find(".srOver"), "Order " + r.order + "  /  " + vehicle(r.vehicle) + "  ·  " + i.label);
      updateEvents(i);
    }

    function placeDetail() {
      detail.hidden = selected == null;
      if (small.matches && !detail.hidden) tracks.get(selected)?.el.after(detail);
      else find(".srGrid").append(detail);
    }

    function createTrack(i) {
      const r = i.row, el = make("button", "srRow", rows);
      el.type = "button";
      el.dataset.order = r.order;
      el.setAttribute("aria-controls", "shiftOrderDetail");
      el.innerHTML = '<span class="srLine"><strong></strong><small></small><em></em><b></b></span>' +
        '<span class="srTrack" aria-hidden="true"><i></i><i></i><i></i><i></i></span>';
      put(el.querySelector("strong"), vehicle(r.vehicle));
      put(el.querySelector("small"), route(r));
      put(el.querySelector("em"), replyLabel(r) ? "QNX #" + r.seq + " " + r.decision : "Unverified");
      el.onclick = () => {
        if (selected === r.order && !small.matches) return;
        selected = selected === r.order ? null : r.order;
        draw();
        placeDetail();
        if (small.matches && selected != null) el.scrollIntoView({block:"start"});
      };
      const track = el.lastElementChild;
      return {el, track, status:el.querySelector("b"), segments:[...track.children], markers:[]};
    }

    function draw() {
      const {items, start, finish, placed, loads, visits, visited, mass, settled, complete} = current;
      const values = [placed + " / " + loads, kg(mass), visited + " / " + visits, seconds(finish-start)];
      find(".srMetrics").querySelectorAll("b").forEach((node,n) => put(node, values[n]));
      put(find(".srClock strong"), complete ? "All orders complete" : settled ? "Review outcomes" :
        monitor.dataset.paused === "true" ? "Shift paused" : "Shift in progress");
      put(find(".srClock span"), "Browser clock  " + seconds(start) + " – " + seconds(finish));
      const live = items.filter(i => i.row.mode === "LIVE_QNX").length;
      put(find(".srScope"), "Browser motion · " + (live ? live === items.length ? "Live" : "Live & recorded" : "Recorded") + " QNX routes");
      let stop = false, resume = false;
      const pct = t => (Math.max(0, Math.min(1, (t-start) / (finish-start || 1))) * 100).toFixed(3) + "%";
      for (const i of items) {
        const r = i.row;
        if (!tracks.has(r.order)) tracks.set(r.order, createTrack(i));
        const {el, track, status, segments, markers} = tracks.get(r.order);
        const on = r.order === selected;
        el.removeAttribute(small.matches ? "aria-pressed" : "aria-expanded");
        el.setAttribute(small.matches ? "aria-expanded" : "aria-pressed", String(on));
        el.dataset.phase = i.phase;
        const end = i.end ?? finish;
        const pickup = i.pickup ? end : r.requested_at;
        const times = [r.requested_at, r.loaded_at ?? pickup,
          r.arrived_at ?? end, r.placement_started_at ?? end, end];
        segments.forEach((seg, n) => {
          seg.style.left = pct(times[n]);
          seg.style.right = "calc(100% - " + pct(times[n+1]) + ")";
        });
        track.style.setProperty("--end", pct(end));
        // An operator request is a point in time. The robot can still be braking.
        for (const [n,event] of (r.browser_motion_events || []).entries()) {
          if (!finite(event.time_s) || !["stop","resume"].includes(event.action)) continue;
          const mark = markers[n] ??= make("u", event.action, track);
          mark.style.left = pct(event.time_s);
          mark.title = actions[event.action] + " · " + seconds(event.time_s);
          if (event.action === "stop") stop = true;
          else resume = true;
        }
        const text = outcome(i) + (finite(i.end) ? " · " + seconds(i.end) : "");
        put(status, text);
        const label = "Order " + r.order + ", " + vehicle(r.vehicle) + ", " + route(r) + ", " + text;
        if (el.getAttribute("aria-label") !== label) el.setAttribute("aria-label",label);
        if (on) inspect(i);
      }
      find(".srStops").hidden = !stop;
      find(".srResumes").hidden = !resume;
    }

    function open(order) {
      const state = window.fleetTelemetrySnapshot();
      if (!state.history.length || dialog.open) return;
      current = summarize(state, progress);
      const id = monitor.dataset.context === "camera" ? camera?.dataset.vehicle : monitor.dataset.vehicle;
      const focus = current.items.findLast(i => i.row.vehicle === id);
      selected = order ?? focus?.row.order ?? (small.matches ? null : current.items[0].row.order);
      put(find(".srBack"), monitor.dataset.context === "camera" ? "Back to camera" : "Back to map");
      find("details").open = !small.matches && innerHeight >= 880;
      draw();
      placeDetail();
      dialog.showModal();
      find(".srScroll").scrollTop = 0;
      if (selected && small.matches) tracks.get(selected).el.scrollIntoView({block:"start"});
    }
    button.onclick = () => open();
    find(".srBack").onclick = () => dialog.close();
    find(".srSave").onclick = () => document.getElementById("saveShiftLog").click();
    dialog.addEventListener("close", () => {
      wireToken = openedFor = selected = null;
      placeDetail();
      rows.replaceChildren();
      tracks.clear();
      if (!button.hidden && !monitor.contains(document.activeElement)) button.focus({preventScroll:true});
    });
    small.addEventListener("change", () => {
      if (!dialog.open) return;
      if (!small.matches && selected == null) selected = current.items[0].row.order;
      draw();
      placeDetail();
    });

    return state => {
      const recent = monitor.dataset.mode === "moving" && monitor.dataset.recent === "true";
      const idle = recent && !!state.history.length;
      recap.hidden = !idle;
      if (!state.history.length) {
        if (dialog.open) dialog.close();
        if (lastBrief) brief.replaceChildren();
        lastBrief = current = null;
        return;
      }
      if (!idle && !dialog.open) return;
      current = summarize(state, progress);
      if (idle) paintRecap(current);
      if (dialog.open) draw();
    };
  };
})();
