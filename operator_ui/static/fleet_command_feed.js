/* Fleet route replies come from the dispatch journal. A failed connection creates no QNX reply. */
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
  const title = element("span", "commandFeedTitle", "QNX routes");
  const latest = element("span", "commandFeedLatest", "No decisions yet");
  latest.setAttribute("role", "status");
  latest.setAttribute("aria-atomic", "true");
  const list = element("ol", "commandFeedList");
  list.setAttribute("aria-label", "Latest fleet route decisions, newest first");
  const empty = element("p", "commandFeedEmpty", "Send a delivery to inspect its route decision.");
  list.hidden = true;
  const connection = element("div", "commandFeedConnection");
  connection.setAttribute("role", "status");
  connection.hidden = true;
  toggle.append(title, latest);
  history.append(toggle, list, empty);
  feed.append(history, connection);
  container.append(feed);

  const names = new Map(Array.from(document.getElementById("fleetVehicle")?.options || [],
    option => [option.value, option.text]));
  const vehicleName = id => names.get(id) || id;
  const station = id => id.charAt(0).toUpperCase() + id.slice(1);
  const modes = {LIVE_QNX:"Live", RECORDED_QNX:"Recorded"};
  const holdReasons = {
    INCOMPATIBLE:"This destination does not accept the vehicle.",
    INSUFFICIENT_WIDTH:"The route has too little side clearance.",
    AISLE_CLOSED:"A required aisle is closed.",
    DOOR_CLOSED:"A required door is closed.",
    STALE_INPUT:"The route request used an expired observation.",
    NO_CLEAR_ROUTE:"No clear route reaches this destination."
  };
  const reply = row => modes[row.mode] + " #" + row.seq + " · " + row.decision;
  let previous = "";
  let previousClock = 0;
  let observedReasons = new Map();
  function item({row, reason}) {
    const li = element("li", "commandFeedEntry");
    li.dataset.authority = row.mode;
    li.dataset.decision = row.decision;
    const result = element("strong", "commandFeedResult", reply(row));
    const route = element("span", "commandFeedRoute",
      vehicleName(row.vehicle) + " · " + station(row.from) + " → " + station(row.to));
    const source = element("small", "commandFeedSource");
    source.append("Order " + row.order + " · Shift " + row.requested_at.toFixed(1) + " s · Run ",
      element("code", "commandFeedRun", row.run_id));
    li.append(result, route);
    if (reason) {
      const explanation = element("span", "commandFeedReason");
      explanation.append((Object.hasOwn(holdReasons, reason) ? holdReasons[reason] : "Hold reason") + " ",
        element("code", "commandFeedCode", reason));
      li.append(explanation);
    }
    li.append(source);
    return li;
  }
  return function update(fleet) {
    const rows = fleet.history.slice(-4).filter(row => Object.hasOwn(modes, row.mode) &&
      ["ADMIT", "HOLD"].includes(row.decision) && Number.isInteger(row.seq) &&
      row.run_id && Number.isFinite(row.requested_at)).reverse();
    if (fleet.time_s < previousClock) observedReasons.clear();
    previousClock = fleet.time_s;
    const retained = new Map();
    const entries = rows.map(row => {
      let reason = "";
      if (row.decision === "HOLD") {
        const id = JSON.stringify([row.order, row.mode, row.run_id, row.seq, row.vehicle, row.requested_at]);
        const actor = fleet.vehicles.find(v => v.id === row.vehicle && v.order_id === row.order &&
          v.authority === row.mode && v.run_id === row.run_id && v.seq === row.seq && v.decision === "HOLD");
        reason = actor?.reason || observedReasons.get(id) || "";
        if (reason) retained.set(id, reason);
      }
      return {row, reason};
    });
    observedReasons = retained;
    // Motion, unloading and arrival mutate existing orders but never change the route reply.
    const key = JSON.stringify(entries.map(({row:r, reason}) => [r.order, r.vehicle, r.from, r.to, r.mode,
      r.seq, r.decision, r.run_id, r.requested_at, reason]));
    if (key !== previous) {
      previous = key;
      const last = rows[0];
      const text = last ? reply(last) + " · " + vehicleName(last.vehicle) : "No decisions yet";
      if (latest.textContent !== text) latest.textContent = text;
      latest.dataset.authority = last?.mode || "";
      latest.dataset.decision = last?.decision || "";
      list.replaceChildren(...entries.map(item));
      empty.hidden = Boolean(last);
      list.hidden = !last;
      if (!last) history.open = false;
    }
    const pending = fleet.vehicles.filter(v => v.state === "Requesting" || v.state === "Live hold")
      .map(v => vehicleName(v.id) + (v.state === "Requesting" ? " · Awaiting QNX reply" : " · Held without a verified reply"));
    const notice = pending.join(". ");
    if (connection.textContent !== notice) {
      connection.hidden = !notice;
      connection.textContent = notice;
    }
  };
}
