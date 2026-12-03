/* Inspect the native exchange belonging to one route grant. The public map already carries the compressed journal. */
const readFleetExchange = (() => {
  let journalUrl, journalPromise;
  let facts, stations;

  async function loadJournal(url) {
    if (url !== journalUrl || !journalPromise) {
      journalUrl = url;
      journalPromise = (async () => {
        const response = await fetch(url);
        if (!response.ok) throw new Error("Journal unavailable");
        const data = await response.arrayBuffer();
        const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
        const hex = Array.from(digest, byte => byte.toString(16).padStart(2, "0")).join("");
        if (hex !== facts.route_wire_sha256) throw new Error("Journal identity differs");
        const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream("gzip"));
        return new Response(stream).json();
      })().catch(error => { journalPromise = null; throw error; });
    }
    return journalPromise;
  }

  return async function readExchange(order, vehicleKind) {
    facts ??= JSON.parse(document.getElementById("controlRoomFacts").textContent);
    stations ??= new Map(JSON.parse(document.getElementById("deliveryCatalog").textContent).stations.map(s => [s.id, s.node]));
    let request, reply;
    if (order.mode === "RECORDED_QNX" && order.run_id === facts.route_run) {
      const url = document.getElementById("wireDownload")?.href;
      if (!url?.startsWith("blob:")) throw new Error("No local journal");
      const journal = await loadJournal(url);
      // This run's registered protocol uses contiguous one-based sequences.
      const entry = journal[order.seq - 1];
      request = entry?.request;
      reply = entry?.command;
    } else if (order.mode === "LIVE_QNX") {
      request = order.route_evidence?.request;
      reply = order.route_evidence?.reply;
    }
    if (!matchesFleetExchange(order, request, reply, vehicleKind, stations, facts.route_site_sha256)) {
      throw new Error("Exchange identity differs");
    }
    return {request, reply};
  };
})();

function fleetRouteExchange(parent, order, vehicleKind) {
  const details = document.createElement("details");
  details.className = "nativeExchange";
  const summary = document.createElement("summary");
  summary.textContent = "Native exchange";
  const body = document.createElement("div");
  details.append(summary, body);
  parent.append(details);
  details.addEventListener("toggle", async () => {
    if (!details.open || body.childElementCount) return;
    const status = document.createElement("p");
    status.setAttribute("role", "status");
    status.textContent = "Reading exchange…";
    body.append(status);
    try {
      const {request, reply} = await readFleetExchange(order, vehicleKind);
      body.replaceChildren();
      for (const [key, label, value] of [["request", "Host request", request], ["reply", "QNX reply", reply]]) {
        const heading = document.createElement("small");
        heading.textContent = label;
        const line = document.createElement("pre");
        line.dataset.wire = key;
        line.textContent = value;
        body.append(heading, line);
      }
    } catch {
      status.textContent = "Verified exchange unavailable for this order.";
    }
  });
}

function matchesFleetExchange(order, request, reply, kind, stations, siteHash) {
  if (typeof request !== "string" || typeof reply !== "string" || !kind || !stations.has(order.from) || !stations.has(order.to)) return false;
  const q = request.trim().split(/\s+/), c = reply.trim().split(/\s+/);
  const e = order.route_evidence;
  if (!e || q.length !== 10 || q[0] !== "LWSQ1" || q[1] !== order.run_id || q[2] !== siteHash ||
      q[3] !== String(order.seq) || q[4] !== kind || q[5] !== stations.get(order.from) || q[6] !== order.to ||
      c.length < 10 || c[0] !== "LWSQ1" || c[1] !== "C" || c[2] !== order.run_id ||
      c[3] !== q[3] || c[4] !== order.decision || c[5] !== e.reason || Number(c.at(-1)) !== e.guest_decision_ns ||
      Number(c[8]) !== c.length - 10) return false;
  if (order.decision === "HOLD") return c.length === 10 && Number(c[6]) === 0 && Number(c[7]) === 0;
  return order.decision === "ADMIT" && c.length >= 12 && c[9] === q[5] && c.at(-2) === stations.get(order.to) &&
    Number(c[6]) === e.distance_m && Number(c[7]) === e.min_clearance_m;
}
