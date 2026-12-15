/* Read the order portion of a downloaded dispatch snapshot. Workcell payloads and
   imported links never enter the review model. No file contents leave the browser. */
const SHIFT_REVIEW_MAX_BYTES = 8 * 1024 * 1024;

function validateShiftLog(raw) {
  const fail = message => { throw new Error(message); };
  function object(value, name) {
    if (!value || typeof value !== "object" || Array.isArray(value)) fail("Expected " + name + ".");
    return value;
  }
  function text(value, name, required = false) {
    if (value == null && !required) return null;
    if (typeof value !== "string" || value.length > 512 || (required && !value.trim())) {
      fail("Invalid " + name + ".");
    }
    return value;
  }
  function number(value, name, required = false) {
    if (value == null && !required) return null;
    if (!Number.isFinite(value) || value < 0) fail("Invalid " + name + ".");
    return value;
  }
  function orderNumber(value) {
    if (!Number.isSafeInteger(value) || value < 1) fail("Invalid order number.");
    return value;
  }
  function collection(value, name) {
    if (!Array.isArray(value)) fail("Missing " + name + ".");
    return value;
  }
  // Older exports have no motion events. A request is a point on the browser
  // clock, not a measured interval at zero speed or an additional QNX grant.
  function requests(row, timeline, admitted) {
    if (!Object.hasOwn(row, "browser_motion_events")) return [];
    const end = timeline.arrived_s ?? timeline.cancelled_s ?? captured;
    let previous = timeline.requested_s, pending = false;
    return collection(row.browser_motion_events, "browser motion events").map(value => {
      const {time_s, action, source, xy_m} = object(value, "a browser motion event");
      const operator = action === "stop" || action === "resume";
      if (!admitted || (!operator && action !== "yield") ||
          source !== (operator ? "browser operator" : "browser traffic")) {
        fail("Unrecognized motion request or source in order " + row.order + ".");
      }
      number(time_s, "motion request time", true);
      if (time_s < previous || time_s > end || time_s > captured) {
        fail("Motion requests must stay in order and within the trip.");
      }
      if ((action === "resume") !== pending) fail("Check stop and resume order in the shift log.");
      if (!Array.isArray(xy_m) || xy_m.length !== 2 || !xy_m.every(Number.isFinite)) {
        fail("Invalid position for a motion request.");
      }
      previous = time_s;
      pending = action === "stop";
      return {time_s, action, source, xy_m: xy_m.slice()};
    });
  }
  function cargo(source) {
    return {
      cargo_id: text(source.cargo_id, "cargo identifier"), cargo_label: text(source.cargo_label, "cargo label"),
      mass_kg: number(source.mass_kg, "cargo mass"), reference: text(source.reference, "cargo reference")
    };
  }
  function route(source) {
    object(source, "an order's QNX route record");
    if (!["RECORDED_QNX", "LIVE_QNX"].includes(source.mode) || !["ADMIT", "HOLD"].includes(source.decision)) {
      fail("Unrecognized QNX route record.");
    }
    if (!Number.isSafeInteger(source.sequence) || source.sequence < 0) fail("Invalid QNX sequence.");
    const reply = {
      mode: source.mode, sequence: source.sequence, run_id: text(source.run_id, "QNX run"), decision: source.decision
    };
    if (source.evidence != null) {
      const evidence = object(source.evidence, "route details");
      reply.evidence = {reason: text(evidence.reason, "route reason")};
      for (const field of ["required_margin_m", "guest_decision_ns", "host_roundtrip_ns", "distance_m", "min_clearance_m"]) {
        reply.evidence[field] = number(evidence[field], field);
      }
    }
    return reply;
  }
  object(raw, "a saved shift");
  if (raw.schema !== "loadwise-shift-log/1" || raw.clock !== "browser_simulation_seconds") {
    fail("Choose a JSON file created by Save shift log on the factory map.");
  }
  if (typeof raw.source_map_sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(raw.source_map_sha256)) {
    fail("Missing source map identity.");
  }
  const captured = number(raw.captured_sim_s, "capture time", true);
  const orderIds = new Set();
  const orders = collection(raw.orders, "orders").map(input => {
    const row = object(input, "an order");
    const id = orderNumber(row.order);
    if (orderIds.has(id)) fail("Duplicate order number.");
    orderIds.add(id);
    const times = object(row.timeline, "an order timeline");
    const timeline = {};
    let previous = 0;
    for (const field of ["requested_s", "loaded_s", "arrived_s", "placement_started_s", "placed_s", "cancelled_s"]) {
      const value = number(times[field], field, field === "requested_s");
      if (value != null) {
        if (value < previous || value > captured + 1e-6) fail("An order time is outside its shift timeline.");
        previous = value;
      }
      timeline[field] = value;
    }
    const qnx = route(row.qnx);
    let phase = "in_progress";
    if (timeline.cancelled_s != null) phase = "cancelled";
    else if (qnx.decision === "HOLD") phase = "held";
    else if (timeline.placed_s != null) phase = "placed";
    else if (timeline.placement_started_s != null) phase = "placing";
    else if (timeline.arrived_s != null) phase = "arrived";
    if (phase !== row.phase) fail("An order's state disagrees with its saved events.");
    let manifest = null;
    if (row.manifest != null) {
      const source = object(row.manifest, "a cargo manifest");
      manifest = {...cargo(source), height_m: number(source.height_m, "requested height")};
      for (const field of ["target_label", "target_kind", "shelf_level", "completion_event", "vehicle_kind"]) {
        manifest[field] = text(source[field], field);
      }
    }
    return {order: id, vehicle: text(row.vehicle, "vehicle", true), from: text(row.from, "pickup station", true),
      to: text(row.to, "destination station", true), phase, qnx, timeline, manifest,
      browser_motion_events: requests(row, timeline, qnx.decision === "ADMIT"),
      placed_height_m: number(row.placed_height_m, "placement height")};
  });
  const station_inventory = collection(raw.station_inventory, "receiving inventory").map(input => {
    const item = object(input, "an inventory item");
    return {...cargo(item), order: orderNumber(item.order), station: text(item.station, "inventory station", true),
      vehicle: text(item.vehicle, "inventory vehicle", true), height_m: number(item.height_m, "inventory height")};
  });
  return {schema: raw.schema, clock: raw.clock, source_map_sha256: raw.source_map_sha256,
    captured_sim_s: captured, orders, station_inventory};
}
