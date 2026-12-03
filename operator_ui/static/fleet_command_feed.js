/* The public map replays native route replies; the presenter may supply a live one. */
function fleetRouteReplyLabel(row) {
  if (!row || !["LIVE_QNX", "RECORDED_QNX"].includes(row.mode) ||
      !["ADMIT", "HOLD"].includes(row.decision) || !Number.isInteger(row.seq) ||
      !row.run_id || !Number.isFinite(row.requested_at)) return "";
  return (row.mode === "LIVE_QNX" ? "Live" : "Recorded") + " #" + row.seq + " · " + row.decision;
}

function installFleetCommandFeed(container) {
  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    return node;
  };
  const feed = element("div", "fleetCommandFeed");
  const history = element("details", "commandFeedHistory");
  const toggle = element("summary", "commandFeedToggle");
  const title = element("span", "commandFeedTitle", "QNX · This vehicle");
  const latest = element("span", "commandFeedLatest", "No decisions yet");
  latest.setAttribute("role", "status");
  latest.setAttribute("aria-atomic", "true");
  const scopes = element("div", "commandFeedScopes");
  scopes.setAttribute("role", "group");
  scopes.setAttribute("aria-label", "QNX route decisions to show");
  const list = element("ol", "commandFeedList");
  const empty = element("p", "commandFeedEmpty");
  list.hidden = true;
  const connection = element("div", "commandFeedConnection");
  connection.setAttribute("role", "status");
  connection.hidden = true;
  toggle.append(title, latest);
  history.append(toggle, scopes, list, empty);
  feed.append(history, connection);
  container.append(feed);

  const names = new Map(Array.from(document.getElementById("fleetVehicle")?.options || [],
    option => [option.value, option.text]));
  const vehicleName = id => names.get(id) || id;
  const station = id => id.charAt(0).toUpperCase() + id.slice(1);
  const reasons = {
    ADMITTED:"Route approved",
    INCOMPATIBLE:"This destination does not accept the vehicle.",
    INSUFFICIENT_WIDTH:"The route has too little side clearance.",
    AISLE_CLOSED:"A required aisle is closed.",
    DOOR_CLOSED:"A required door is closed.",
    STALE_INPUT:"The route request used an expired observation.",
    NO_CLEAR_ROUTE:"No clear route reaches this destination."
  };
  let scope = "selected", current, previousClock = 0, visible = new Map();
  const buttons = [["selected", "This vehicle"], ["fleet", "Whole fleet"]].map(([value, label]) => {
    const button = element("button", "commandFeedScope", label);
    button.type = "button";
    button.dataset.commandScope = value;
    button.setAttribute("aria-pressed", String(value === scope));
    button.addEventListener("click", () => {
      scope = value;
      if (current) render(...current);
    });
    scopes.append(button);
    return button;
  });

  function facts(evidence) {
    const dl = element("dl", "commandFeedFacts");
    const scales = [
      ["distance_m", "Route length", 1, 2, "m"],
      ["min_clearance_m", "Min. side clearance", 1, 2, "m"],
      ["required_margin_m", "Required per side", 1, 2, "m"],
      ["guest_decision_ns", "QNX decision", 1000, 3, "µs"],
      ["host_roundtrip_ns", "Host round trip", 1000000, 3, "ms"]
    ];
    for (const [field, label, divisor, digits, unit] of scales) {
      const value = evidence[field];
      if (!Number.isFinite(value)) continue;
      const pair = document.createElement("div");
      const dd = element("dd", "commandFeedValue", (value / divisor).toFixed(digits) + " " + unit);
      dd.dataset.routeField = field;
      dd.dataset.value = String(value);
      pair.append(element("dt", "commandFeedField", label), dd);
      dl.append(pair);
    }
    return dl;
  }
  function item(row, kind) {
    const li = element("li", "commandFeedEntry");
    Object.assign(li.dataset, {authority:row.mode, decision:row.decision, order:row.order,
      vehicle:row.vehicle, seq:row.seq, run:row.run_id});
    const result = element("strong", "commandFeedResult", fleetRouteReplyLabel(row));
    const route = element("span", "commandFeedRoute",
      vehicleName(row.vehicle) + " · " + station(row.from) + " → " + station(row.to));
    const source = element("small", "commandFeedSource");
    source.append("Order " + row.order + " · Requested at " + row.requested_at.toFixed(1) + " sim s · Run ",
      element("code", "commandFeedRun", row.run_id));
    li.append(result, route);
    const evidence = row.route_evidence;
    if (evidence) {
      if (evidence.reason) {
        const explanation = element("span", "commandFeedReason");
        const description = Object.hasOwn(reasons, evidence.reason) ? reasons[evidence.reason] : "Reason";
        explanation.append(description + " ", element("code", "commandFeedCode", evidence.reason));
        li.append(explanation);
      }
      const metrics = facts(evidence);
      if (metrics.childElementCount) li.append(metrics);
    }
    li.append(source);
    fleetRouteExchange(li, row, kind);
    return li;
  }

  function render(fleet, actor, order, movingOrders) {
    const selected = scope === "selected";
    const context = movingOrders ? "moving" : "vehicle";
    if (feed.dataset.scope !== scope || feed.dataset.context !== context) {
      feed.dataset.scope = scope;
      feed.dataset.context = context;
      const selectedLabel = movingOrders ? "Moving vehicles" : "This vehicle";
      buttons[0].textContent = selectedLabel;
      title.textContent = selected ? "QNX · " + selectedLabel : "QNX · Whole fleet";
      for (const button of buttons) button.setAttribute("aria-pressed", String(button.dataset.commandScope === scope));
      list.setAttribute("aria-label", selected ? (movingOrders ? "Route decisions for moving vehicles" : "Route decision for the selected job") : "Latest fleet decisions, newest first");
      empty.textContent = selected ? (movingOrders ? "No route replies for moving vehicles." : "No route reply for this vehicle’s current job.") : "No fleet route replies yet.";
    }
    const selectedRows = movingOrders || (order?.vehicle === actor?.id ? [order] : []);
    const rows = (selected ? selectedRows : fleet.history.slice(-4).reverse()).filter(fleetRouteReplyLabel);
    const newest = rows[0];
    let summary = newest ? fleetRouteReplyLabel(newest) + " · " + vehicleName(newest.vehicle) : "No decisions yet";
    if (selected && movingOrders && rows.length > 1) summary = rows.length + " vehicle replies";
    if (latest.textContent !== summary) latest.textContent = summary;
    latest.dataset.authority = newest?.mode || "";
    latest.dataset.decision = newest?.decision || "";
    empty.hidden = Boolean(newest);
    list.hidden = !newest;

    // Keep an open exchange and keyboard focus when another vehicle receives a reply.
    const retained = new Map();
    rows.forEach((row, index) => {
      const key = JSON.stringify([row.vehicle, row.order, row.mode, row.run_id, row.seq, row.requested_at]);
      const kind = fleet.vehicles.find(vehicle => vehicle.id === row.vehicle)?.kind;
      const node = visible.get(key) || item(row, kind);
      retained.set(key, node);
      if (list.children[index] !== node) list.insertBefore(node, list.children[index] || null);
    });
    for (const [key, node] of visible) if (!retained.has(key)) node.remove();
    visible = retained;

    const pending = (selected && !movingOrders ? [actor] : selected ? [] : fleet.vehicles)
      .filter(v => v.state === "Requesting" || v.state === "Live hold")
      .map(v => vehicleName(v.id) + (v.state === "Requesting" ? " · Awaiting QNX reply" : " · Held without a verified reply"));
    const notice = pending.join(". ");
    if (connection.textContent !== notice) {
      connection.hidden = !notice;
      connection.textContent = notice;
    }
  }
  return function update(fleet, actor, order, movingOrders = null) {
    if (fleet.time_s < previousClock || (current?.[0].history.length && !fleet.history.length)) {
      scope = "selected";
      list.replaceChildren();
      visible.clear();
    }
    previousClock = fleet.time_s;
    current = [fleet, actor, order, movingOrders];
    render(...current);
  };
}
