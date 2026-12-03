// Show the request and reply for the displayed jobs when the operator has room to read them.
function installFleetWireConsole(monitor, vehicleName) {
  const workspace = document.getElementById("drawing").closest(".workspace");
  const consoleView = document.createElement("details");
  consoleView.id = "fleetWireConsole";
  consoleView.innerHTML = '<summary>QNX wire log</summary><p class="wireEmpty">No route exchange in this view.</p><div class="wireEntries"></div>';
  monitor.querySelector(".motionPanel").append(consoleView);
  const empty = consoleView.querySelector(".wireEmpty");
  const entries = consoleView.querySelector(".wireEntries");
  const visible = new Map();
  let latestState, latestOrders = [], expanded = false, openBeforeExpansion = true;

  function syncWorkspace() {
    const next = workspace.classList.contains("mapExpanded");
    const camera = monitor.dataset.context === "camera";
    const shouldShow = next || camera;
    const entering = shouldShow && consoleView.hidden;
    consoleView.hidden = !shouldShow;
    if (next && !expanded) {
      openBeforeExpansion = monitor.open;
      monitor.open = true;
      consoleView.open = true;
    } else if (expanded && !next && !openBeforeExpansion && !camera) {
      monitor.open = false;
    }
    expanded = next;
    if (entering) consoleView.open = true;
    if (shouldShow) render();
  }

  function entry(order, kind) {
    const block = document.createElement("article");
    block.className = "wireEntry";
    Object.assign(block.dataset, {vehicle:order.vehicle, order:order.order, seq:order.seq, mode:order.mode, decision:order.decision});
    const header = document.createElement("div");
    header.className = "wireIdentity";
    const identity = document.createElement("strong");
    identity.textContent = vehicleName(order.vehicle) + " · #" + order.seq + " " + order.decision;
    const source = document.createElement("small");
    source.textContent = (order.mode === "LIVE_QNX" ? "Live" : "Recorded") + " · Order " + order.order;
    header.append(identity, source);
    const status = document.createElement("p");
    status.textContent = "Reading exchange…";
    block.append(header, status);
    readFleetExchange(order, kind).then(packet => {
      status.remove();
      for (const [key, direction] of [["request", "Host → QNX"], ["reply", "QNX → Host"]]) {
        const line = document.createElement("div");
        line.className = "wireLine";
        const label = document.createElement("small");
        label.className = "wireDirection";
        label.textContent = direction;
        const code = document.createElement("code");
        code.dataset.wire = key;
        // Keep every protocol token and original separator intact when copied.
        let index = 0;
        for (const word of packet[key].match(/\S+|\s+/g)) {
          if (/^\s/.test(word)) { code.append(word); continue; }
          const type = index === 0 ? "wireTokenProtocol" :
            key === "reply" && index === 4 ? "wireTokenDecision" :
            key === "request" && index >= 4 && index <= 6 ? "wireTokenAddress" : "";
          index += 1;
          if (!type) { code.append(word); continue; }
          const token = document.createElement("span");
          token.className = type;
          token.textContent = word;
          code.append(token);
        }
        line.append(label, code);
        block.append(line);
      }
    }).catch(() => { status.textContent = "Verified exchange unavailable for this order."; });
    return block;
  }

  function render() {
    if (!latestState || consoleView.hidden || !consoleView.open || !monitor.open) return;
    const retained = new Set();
    for (const [index, order] of latestOrders.entries()) {
      const key = JSON.stringify([order.vehicle, order.order, order.mode, order.run_id, order.seq, order.requested_at]);
      retained.add(key);
      let node = visible.get(key);
      if (!node) {
        const kind = latestState.vehicles.find(actor => actor.id === order.vehicle)?.kind;
        node = entry(order, kind);
        visible.set(key, node);
      }
      if (entries.children[index] !== node) entries.insertBefore(node, entries.children[index] || null);
    }
    for (const [key, node] of visible) {
      if (!retained.has(key)) { node.remove(); visible.delete(key); }
    }
    empty.hidden = latestOrders.length > 0;
    if (!latestOrders.length) {
      const message = latestState.history.length ? "No route exchange in this view." :
        "Send a delivery to see its host request and QNX reply.";
      if (empty.textContent !== message) empty.textContent = message;
    }
  }

  consoleView.hidden = true;
  syncWorkspace();
  // The map restores its scroll position in the same event. Remove the full-size
  // wire content before that measurement, including when native fullscreen ends.
  document.addEventListener("loadwise:map-expanded", syncWorkspace);
  new MutationObserver(syncWorkspace).observe(monitor, {attributes:true, attributeFilter:["data-context"]});
  consoleView.addEventListener("toggle", render);
  return (state, orders) => {
    latestState = state;
    latestOrders = orders;
    render();
  };
}
