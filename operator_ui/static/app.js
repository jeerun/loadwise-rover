"use strict";

const el = (id) => document.getElementById(id);
const pretty = (value) => String(value).replaceAll("_", " ");
const num = (value, digits = 2) =>
  value === null || value === undefined || value === "" || !Number.isFinite(Number(value))
    ? "—" : Number(value).toFixed(digits);
const policyNames = {nominal: "Nominal ablation", conservative: "Conservative", adaptive: "Adaptive"};
const physicalEngine = engine => engine === "gazebo" || engine === "udp";
let library, record, samples = [], mode = "missions", view = "speed";
let pending = false, selection = 0, traceRequest = 0;

async function api(path, params = {}, options) {
  const url = new URL(path, location.origin);
  url.search = new URLSearchParams(params);
  const response = await fetch(url, options);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || response.statusText);
  return body;
}

function notice(message = "", error = false) {
  el("notice").hidden = !message;
  el("notice").textContent = message;
  el("notice").className = error ? "error" : "";
}

function guarded(fn) {
  return async (...args) => {
    try { await fn(...args); }
    catch (error) { notice(error.message, true); }
  };
}

function option(value, label) { return new Option(label, value); }

function describe(id, pairs) {
  const parent = el(id);
  parent.replaceChildren();
  for (const [label, value] of pairs) {
    const row = document.createElement("div");
    const name = document.createElement("dt");
    const text = document.createElement("dd");
    name.textContent = label;
    text.textContent = value;
    row.append(name, text);
    parent.append(row);
  }
}

function tableRow(parent, cells) {
  const row = parent.insertRow();
  for (const cell of cells) {
    const td = row.insertCell();
    if (cell instanceof Node) td.append(cell);
    else td.textContent = cell;
  }
}

function buttonState() {
  const engine = el("engine").value, gazebo = physicalEngine(engine);
  el("run-route").disabled = pending || !(engine === "udp" ? library.udp_ready : gazebo ? library.gazebo_ready : library.route_ready);
  el("step-control").hidden = !gazebo;
  el("step").options[1].disabled = engine === "udp";
  el("route-case").options[1].disabled = gazebo;
  el("route-case").options[2].disabled = engine !== "udp";
  el("run-route").firstChild.textContent = el("route-case").value === "producer-loss" ? "Run host producer-loss trial " :
    engine === "udp" ? "Run three host policies " : "Run three policies ";
  el("trial").disabled = pending || !library.supervisor_ready;
  el("native-owner").hidden = !library.native_ready || engine !== "udp" || el("route-case").value !== "ordinary";
  el("run-native").disabled = pending;
  el("native-policy").disabled = pending;
  el("search").disabled = pending || !library.campaign_ready;
  el("replay").disabled = pending || !library.campaign_ready || !record?.reduction;
  el("replay-all").disabled = pending || !library.campaign_ready;
  for (const id of ["missions", "faults", "supervisor", "reset", "profile", "route-case", "engine", "step", "seed", "cases", "record"]) {
    el(id).disabled = pending;
  }
}

function rackElevation(profile, parameters) {
  const geometry = library.profile_geometry, canvas = el("rack-plane");
  const cargo = geometry?.profiles[profile];
  el("profile-figure").hidden = !cargo || !parameters;
  if (!cargo || !parameters) return;
  const c = canvas.getContext("2d"), width = 260, height = 128;
  const ratio = Math.max(1,window.devicePixelRatio || 1);
  canvas.width = Math.round(width*ratio);
  canvas.height = Math.round(height*ratio);
  c.scale(ratio,ratio);
  const px = y => 140-100*y, py = z => 117-100*z;
  const line = (x0,y0,x1,y1,color) => {
    c.strokeStyle = color;
    c.beginPath(); c.moveTo(x0,y0); c.lineTo(x1,y1); c.stroke();
  };
  const box = (center, dimensions, fill) => {
    const left = px(center[1]+dimensions[1]/2), top = py(center[2]+dimensions[2]/2);
    c.fillStyle = fill; c.fillRect(left,top,100*dimensions[1],100*dimensions[2]);
    c.strokeStyle = "#343e45"; c.strokeRect(left,top,100*dimensions[1],100*dimensions[2]);
  };
  line(38,py(0),222,py(0),"#a9ada7");
  c.setLineDash([2,3]); line(px(0),7,px(0),py(0),"#a9ada7"); c.setLineDash([]);
  const radius = geometry.wheel_radius_m;
  for (const y of [-geometry.contact_half_width_m, geometry.contact_half_width_m]) {
    c.fillStyle="#3d474c"; c.beginPath(); c.arc(px(y),py(radius),100*radius,0,2*Math.PI); c.fill();
  }
  box(geometry.base.center_m, geometry.base.dimensions_m, "#aebfbe");
  box(cargo, geometry.payload.dimensions_m, "#df996a");
  const [ ,y,z] = parameters.com_m, x = px(y), level = py(z);
  line(66,level,x-7,level,"#934214"); line(66,level,66,py(0),"#934214");
  line(62,level,70,level,"#934214"); line(62,py(0),70,py(0),"#934214");
  c.fillStyle="#803b1c"; c.font="11px Consolas, monospace"; c.textAlign="right";
  c.fillText(Math.round(1000*z)+" mm",60,Math.min(py(0)-3,level+4));
  c.strokeStyle="#793219"; c.fillStyle="#fff9ef"; c.beginPath(); c.arc(x,level,4,0,2*Math.PI); c.fill(); c.stroke();
  line(x-6,level,x+6,level,"#793219"); line(x,level-6,x,level+6,"#793219");
  canvas.setAttribute("aria-label",pretty(profile)+", rear elevation. Combined center of mass "+
    Math.round(1000*z)+" mm above the floor; lateral position "+Math.round(1000*y)+" mm, positive left.");
}

function profileInfo() {
  const id = el("profile").value;
  const parameters = library.profile_parameters?.[id];
  const params = [];
  if (parameters) {
    params.push(["Cargo mass", num(parameters.payload_mass_kg, 1) + " kg"],
                ["Total mass", num(parameters.mass_kg, 1) + " kg"],
                ["Body COM (x, y, z)", parameters.com_m.map(v => num(v, 3)).join(", ") + " m"],
                ["Contact span (L × W)", parameters.support_half_m.map(v => num(2*v)).join(" × ") + " m"],
                ["Brake force", num(parameters.brake_force_n, 0) + " N"]);
  }
  describe("params", params);
  rackElevation(id, parameters);
  el("profile-note").textContent = el("engine").value === "udp" && !library.udp_ready ?
    "Build the LW2 producer and install the Gazebo environment to launch a new network mission." :
    el("engine").value === "gazebo" && !library.gazebo_ready ?
    "Recorded Gazebo missions are available for inspection. Install the Gazebo environment to run new missions." :
    !library.route_ready ? "Build the route governor to execute this profile." :
    parameters ? "Body frame: x forward, y left and z up from the floor. Parameters come from the declared rigid geometry." :
    "The route runner saves combined mass and center of mass with each comparison.";
}

function configureLibrary(preferred) {
  const kind = {missions:"route", faults:"campaign", supervisor:"runtime"}[mode];
  const entries = library.records.filter(r => r.kind === kind &&
    (kind !== "route" || r.engine === el("engine").value)).sort((a, b) =>
    Number(a.archive) - Number(b.archive) || b.id.localeCompare(a.id));
  const select = el("record");
  select.replaceChildren(...entries.map(r => option(r.id, r.label || r.id)));
  if (entries.some(r => r.id === preferred)) select.value = preferred;
  return select.value;
}

async function workspace(next, preferred, forceEmpty = false) {
  mode = next;
  const mission = mode === "missions";
  const supervision = mode === "supervisor";
  el("missions").setAttribute("aria-pressed", mission);
  el("faults").setAttribute("aria-pressed", mode === "faults");
  el("supervisor").setAttribute("aria-pressed", supervision);
  el("mission-inputs").hidden = !mission;
  el("fault-inputs").hidden = mode !== "faults";
  el("supervisor-inputs").hidden = !supervision;
  el("heading").textContent = mission ? "Mission console" : supervision ? "Runtime supervisor" : "Fault laboratory";
  el("subtitle").textContent = mission ?
    "Set a payload, run the route and inspect the wheel commands." :
    supervision ? "Inspect real process faults, command expiry and explicit recovery on the UDP control loop." :
    "Search the finite braking model, inspect collisions and replay the same failure.";
  const key = configureLibrary(preferred);
  if (forceEmpty) el("record").selectedIndex = -1;
  await openRecord(forceEmpty ? "" : key);
}

async function openRecord(key) {
  const version = ++selection;
  ++traceRequest;
  record = null;
  samples = [];
  el("case").replaceChildren();
  el("analysis").hidden = true;
  el("empty").hidden = !!key;
  el("export").removeAttribute("href");
  el("export").setAttribute("aria-disabled", "true");
  if (!key) {
    el("record-note").textContent = "No experiment selected.";
    buttonState();
    return;
  }
  const next = await api("/api/record", {record: key});
  if (selection !== version) return;
  record = next;
  const route = record.kind === "route";
  const runtime = record.kind === "runtime";
  const gazebo = physicalEngine(record.engine);
  if (route) {
    el("profile").value = record.cases[0];
    el("route-case").value = record.scenario;
    el("engine").value = record.engine;
    if (gazebo) el("step").value = String(record.physics_step_s);
    profileInfo();
  }
  el("case").replaceChildren(...record.cases.map(c => option(c, pretty(c))));
  const native = record.target_proof;
  const producer = native ? "QNX " + native.release + " / " + native.architecture :
    record.runtime_mode === "external" ? "External / target identity unverified" : pretty(record.runtime_mode);
  el("record-type").textContent = record.engine === "udp" ? "LW2 / " + record.producer_label :
    gazebo ? record.engine_name + " / Wheel-torque route" : route ? "Finite planar plant / Host trace" : runtime ?
    "LW1 / " + producer : "Straight-line braking / Host trace";
  el("record-note").textContent = record.archive ? "Pack archive • Historical host evidence" :
    "Saved experiment • " + (gazebo ? num(record.physics_step_s*1000, 0) + " ms physics · " +
      Object.keys(record.members).length + " policies" : route ? "Finite planar dynamics" : runtime ? "Run " + record.run_id :
      "Seed " + record.seed + " · " + record.cases.length + " cases");
  el("export").href = "/api/export?" + new URLSearchParams({record: key});
  el("export").setAttribute("aria-disabled", "false");
  el("analysis").hidden = false;
  view = "speed";
  el("path-view").hidden = !route;
  el("reduction-panel").hidden = record.kind !== "campaign";
  el("supervision-panel").hidden = !runtime;
  el("target-panel").hidden = !native;
  el("comparison-panel").hidden = runtime;
  el("policy").disabled = runtime;
  if (runtime) {
    el("policy").value = record.metrics[record.cases[0]][0].policy;
    el("fault-schedule").hidden = !record.events.length;
    el("event").replaceChildren(option("", "Select event"), ...record.events.map(e => option(e.tick, "Tick " + e.tick + " · " + e.event)));
    describe("checks", Object.entries(record.checks).map(([key, ok]) => [pretty(key), ok ? "Passed" : "Failed"]));
  }
  if (native) {
    describe("target-facts", [["Governor", producer + " / " + native.adapter],
      ["Simulated plant", record.host_platform + " / finite 1-D"],
      ["Target processes", "Governor " + native.governor_pid + " / receiver " + native.receiver_pid],
      ["Session", native.run_id], ["Deployed SHA-256", native.binary_sha256],
      ["Build revision", native.revision], ["After-receive timeout", native.reply_probe]]);
    const ref = record.windows_reference;
    el("reference-block").hidden = !ref;
    if (ref) {
      el("reference-note").textContent = "Final clearance was " + num(record.clearance_m, 3) + " m on QNX and " +
        num(ref.clearance_m, 3) + " m on Windows. Both runs use matching sources, initial state, policy and plant step. " +
        "Rejected commands: " + Object.values(record.rejected).reduce((a,b) => a+b,0) + " on QNX, " + ref.rejected + " on Windows.";
      el("reference-link").href = "/?" + new URLSearchParams({record:ref.record});
    }
  }
  const available = new Set(record.metrics[record.cases[0]].map(r => r.policy || r.mode));
  for (const o of el("policy").options) o.disabled = !available.has(o.value);
  if (!available.has(el("policy").value)) el("policy").value = [...available][0];
  el("attempt-table").hidden = !record.reduction;
  el("replay").hidden = !record.reduction;
  el("matched-panel").hidden = !route;
  el("matched").replaceChildren();
  if (route) {
    const matched = await api("/api/matched", {record: key});
    if (version !== selection) return;
    el("matched-panel").hidden = !matched.length;
    for (const row of matched) {
      const times = ["conservative", "adaptive"].map(p => {
        const policy = row.policies.find(r => r.policy === p);
        return policy?.completed && !policy.collision ? num(policy.elapsed_s) + " s" : "—";
      });
      tableRow(el("matched"), [pretty(row.profile), num(row.com_m[2], 3) + " m", num(row.com_m[1], 3) + " m", ...times]);
    }
  }
  el("reduction-summary").textContent = "This campaign contains no reduced collision record.";
  el("attempts").replaceChildren();
  if (record.reduction) {
    const reduced = await api("/api/reduction", {record: key});
    if (version !== selection) return;
    const n = reduced.attempts.filter(a => a.preserved_collision).length;
    el("reduction-summary").textContent = pretty(reduced.original_scenario.id) + " · " +
      pretty(reduced.predicate) + " · " + pretty(reduced.mode) + ". " + n + " of " +
      reduced.attempts.length + " changes retained the collision. Replay uses the saved parameters and simulation step.";
    reduced.attempts.forEach((a, i) =>
      tableRow(el("attempts"), [i + 1, a.change, a.preserved_collision ? "Yes" : "No"]));
  }
  buttonState();
  await showCase();
}

function outcome(row) {
  const tag = document.createElement("span");
  const failure = row.rollover ? "Rollover" : row.line_crossing ? "Crossed line" : row.collision ? "Collision" : null;
  tag.className = "outcome " + (failure ? "fail" : row.completed ? "ok" : "");
  tag.textContent = failure || (row.completed ? "Completed" : "Incomplete");
  return tag;
}

async function showCase() {
  if (!record) return;
  const scenario = el("case").value;
  const route = record.kind === "route";
  const gazebo = physicalEngine(record.engine);
  const rows = record.metrics[scenario];
  const title = pretty(scenario).replace(/^./, s => s.toUpperCase());
  el("case-name").textContent = route ? title + ({late_stop:" / Late stop","producer-loss":" / Producer loss", ordinary:" / Turn and stop"}[record.scenario] || "") :
    record.kind === "runtime" ? title + (record.scenario === "mission" ? " / Docking mission" : " / Fault sequence") : title;
  el("margin-head").textContent = gazebo ? "Max. |roll|" : route ? "Min. analytic margin" : "Min. clearance";
  el("risk-head").textContent = gazebo ? "Max. wheel gap" : route ? "Infeasible steps" : "Envelope breach";
  el("comparison").replaceChildren();
  for (const mode of ["adaptive", "conservative", "nominal"]) {
    const r = rows.find(r => (r.policy || r.mode) === mode);
    if (!r) continue;
    tableRow(el("comparison"), [policyNames[mode], outcome(r), num(r.elapsed_s ?? r.end_time_s) + " s",
      gazebo ? num(r.max_roll_deg, 3) + "°" : num(route ? r.min_margin_m : r.min_obstacle_clearance_m, 3) + " m",
      gazebo ? num(r.max_wheel_gap_m*1000, 3) + " mm" : route ? String(r.infeasible_steps ?? "—") : r.envelope_violated ? "Yes" : "No"]);
  }
  el("criteria").textContent = gazebo ?
    "Wheel torques drive the DART rigid-body model. Roll comes from body pose. The signed wheel gap is a geometric estimate of separation from the floor." : route ?
    "Times are simulated. The support margin is an analytic estimate. The route model leaves wheel contact and rollover unmeasured." :
    "Completion requires reaching the goal at ≤ 0.02 m/s without a collision. Envelope breaches and physical collisions are counted separately.";
  await updateTrace();
}

async function updateTrace() {
  const version = ++traceRequest;
  const scenario = el("case").value, policy = el("policy").value;
  if (!record) return;
  const data = await api("/api/trace", {record: record.id, case: scenario, policy});
  if (version !== traceRequest) return;
  samples = data;
  el("sample").max = Math.max(0, samples.length - 1);
  el("sample").value = Math.floor((samples.length - 1) * .65);
  el("sample").disabled = !samples.length;
  const row = record.metrics[scenario].find(r => (r.mode || r.policy) === policy);
  const decisions = [];
  if (row.reason_counts) {
    for (const [reason, n] of Object.entries(row.reason_counts)) decisions.push([pretty(reason), n + " samples"]);
  } else {
    const counts = new Map();
    for (const sample of samples) if (sample.reason) counts.set(sample.reason, (counts.get(sample.reason) || 0) + 1);
    for (const [reason, n] of counts) decisions.push([pretty(reason), n + " recorded samples"]);
  }
  if (row.collision_context) decisions.push(["Collision context", pretty(row.collision_context)]);
  if (row.initial_physically_infeasible) decisions.push(["Initial state", "Physically infeasible"]);
  const params = record.parameters;
  if (physicalEngine(record.engine)) {
    const member = record.native_members?.[policy];
    if (member) decisions.push(["Governor target", record.producer_label], ["Target processes",
      "Governor " + member.governor_pid + " / receiver " + member.receiver_pid],
      ["Packet audit", member.joined + " positive target samples matched to state and command"],
      ["Deployed SHA-256", member.binary_sha256], ["Build revision", member.revision]);
    if (row.max_pitch_deg != null) decisions.push(["Maximum |pitch|", num(row.max_pitch_deg,3)+"°"]);
    if (row.max_contact_slip_mps != null) decisions.push(["Maximum estimated contact slip", num(row.max_contact_slip_mps,3)+" m/s"]);
    if (row.min_margin_m != null) decisions.push(["Minimum analytic margin", num(row.min_margin_m,3)+" m"]);
    if (row.run_id) decisions.push(["Network run ID",row.run_id]);
    if (row.expiry_after_kill_ms != null) decisions.push(["Host expiry after producer termination",num(row.expiry_after_kill_ms,1)+" ms"]);
    if (row.expiry_after_stop_request_ms != null) decisions.push(["Host expiry after guest stop request",num(row.expiry_after_stop_request_ms,1)+" ms"]);
    decisions.push(["Maximum cross-track error", num(row.max_cross_track_m, 3) + " m"],
      ["Crossed stop line", row.line_crossing ? "Yes" : "No"], ["Rollover", row.rollover ? "Yes" : "No"]);
  }
  if (record.kind === "runtime") {
    if (record.clearance_m != null) decisions.push(["Final clearance", num(record.clearance_m, 3) + " m"]);
    for (const [reason, n] of Object.entries(record.rejected)) decisions.push(["Rejected: " + pretty(reason), n + " commands"]);
  }
  if (params?.com_m) decisions.push(["Recorded COM (x, y, z)", params.com_m.map(v => num(v, 3)).join(", ") + " m"]);
  if (row.stopping_clearance_m !== undefined) decisions.push(["Final clearance to stop line", num(row.stopping_clearance_m, 3) + " m"]);
  describe("decisions", decisions);
  draw();
}

function draw() {
  if (!record || el("analysis").hidden) return;
  el("speed-view").setAttribute("aria-pressed", view === "speed");
  el("path-view").setAttribute("aria-pressed", view === "path");
  el("command-label").hidden = view === "path";
  const canvas = el("plot"), box = canvas.getBoundingClientRect();
  if (!box.width) return;
  const scale = window.devicePixelRatio || 1;
  const width = box.width, height = box.height;
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  const route = record.kind === "route", path = view === "path";
  const label = path ? "Body position in world coordinates (m)" : "Speed (m/s) across simulation time (s)";
  canvas.setAttribute("aria-label", label);
  el("plot-note").textContent = samples.length ? "" : "This campaign retained summary metrics for the selected case. Its scenario and metrics are in the evidence ZIP.";
  if (!samples.length) {
    el("sample-time").textContent = "—";
    el("sample-values").textContent = "";
    return;
  }
  const x = samples.map(s => Number(path ? s.x_m : s.time_s));
  const y = samples.map(s => Number(path ? s.y_m : route ? s.speed_mps : s.velocity_mps));
  const target = path ? [] : samples.map(s => Number(route ? s.target_mps : s.requested_speed_mps));
  const left = 42, right = width - 13, top = 25, bottom = height - 26;
  let x0 = Math.min(0, ...x), x1 = Math.max(.01, ...x);
  let y0 = Math.min(0, ...y), y1 = Math.max(.1, ...y, ...target) * 1.06;
  if (path) {
    const unit = Math.min((right-left)/(x1-x0), (bottom-top)/(y1-y0)) * .94;
    const cx = (x0+x1)/2, cy = (y0+y1)/2;
    x0 = cx - (right-left)/unit/2; x1 = cx + (right-left)/unit/2;
    y0 = cy - (bottom-top)/unit/2; y1 = cy + (bottom-top)/unit/2;
  }
  const px = n => left + (n-x0)/(x1-x0)*(right-left);
  const py = n => bottom - (n-y0)/(y1-y0)*(bottom-top);
  ctx.font = '11px "Segoe UI", sans-serif';
  ctx.fillStyle = "#506766";
  ctx.fillText(path ? "y · m" : "m/s", 3, 12);
  ctx.textAlign = "right";
  for (let i=0; i<=4; i++) {
    const yv = y0 + (y1-y0)*i/4, ypx = py(yv);
    ctx.fillText(num(yv, 1), left-8, ypx+4);
    ctx.beginPath(); ctx.moveTo(left, ypx); ctx.lineTo(right, ypx);
    ctx.strokeStyle = "#dce4dc"; ctx.lineWidth = 1; ctx.stroke();
  }
  for (let i=0; i<=4; i++) {
    const value = x0 + (x1-x0)*i/4;
    ctx.textAlign = i===4 ? "right" : i===0 ? "left" : "center";
    ctx.fillText(num(value, 1) + (i===4 ? (path ? " m (x)" : " s") : ""), px(value), bottom+19);
  }
  function curve(values, color, dashed) {
    ctx.beginPath(); ctx.strokeStyle = color; ctx.lineWidth = dashed ? 1.7 : 2.6;
    ctx.setLineDash(dashed ? [5,4] : []);
    values.forEach((value, i) => i ? ctx.lineTo(px(x[i]), py(value)) : ctx.moveTo(px(x[i]), py(value)));
    ctx.stroke(); ctx.setLineDash([]);
  }
  if (target.length) curve(target, "#b27520", true);
  curve(y, "#087066", false);
  const i = Number(el("sample").value), sample = samples[i];
  if (!path) {
    ctx.beginPath(); ctx.moveTo(px(x[i]), top); ctx.lineTo(px(x[i]), bottom);
    ctx.lineWidth = 1; ctx.strokeStyle = "#92aaa0"; ctx.setLineDash([3,3]); ctx.stroke(); ctx.setLineDash([]);
  }
  ctx.beginPath(); ctx.arc(px(x[i]), py(y[i]), 4.5, 0, 2*Math.PI); ctx.fillStyle = "#07665c"; ctx.fill();
  el("sample-time").textContent = num(sample.time_s) + " s";
  el("sample-values").textContent = num(route ? sample.speed_mps : sample.velocity_mps) + " m/s  ·  " +
    pretty(sample.reason || "no intervention code") +
    (record.kind === "runtime" || record.engine === "udp" ? " · state " + (sample.source_seq ?? sample.state_seq) +
      " / command " + sample.command_seq : "");
}

async function run(action) {
  let data = {action};
  if (action === "native") {
    data.profile = el("profile").value;
    data.policy = el("native-policy").value;
  } else if (action === "route" || physicalEngine(action)) {
    data.profile = el("profile").value;
    data.scenario = el("route-case").value;
    data.step = Number(el("step").value);
  }
  else if (action === "search") {
    if (!el("seed").reportValidity() || !el("cases").reportValidity()) return;
    data.seed = el("seed").valueAsNumber; data.cases = el("cases").valueAsNumber;
  } else if (action !== "supervise") data.record = record.id;
  pending = true;
  buttonState();
  notice(action === "native" ? "Running the selected QNX policy with the host Gazebo plant…" :
    physicalEngine(action) ? "Executing the Gazebo experiment…" : action === "route" ? "Executing the three host policies…" : action === "supervise" ?
    "Running the local fault trial with independent actuator expiry…" : "Executing GuardianLab on the host…");
  try {
    const result = await api("/api/run", {}, {method:"POST", headers:{"Content-Type":"application/json",
      "X-Console-Token":library.token}, body:JSON.stringify(data)});
    library = await api("/api/catalog");
    await workspace(mode, result.record);
    notice("Saved experiment under results/" + (physicalEngine(record.engine) ?
      Object.values(record.members)[0].split("/").slice(0,-1).join("/") : result.record) + ".");
  } finally {
    pending = false;
    buttonState();
  }
}

async function selectProfile() {
  const requested = el("profile").value;
  const engine = el("engine").value;
  if (engine === "udp") el("step").value = "0.002";
  if ((engine !== "udp" && el("route-case").value === "producer-loss") ||
      (physicalEngine(engine) && el("route-case").value === "late_stop")) el("route-case").value = "ordinary";
  profileInfo();
  const entry = library.records.findLast(r =>
    r.kind === "route" && r.profile === requested && r.scenario === el("route-case").value &&
    r.engine === engine && (!physicalEngine(engine) || r.physics_step_s === Number(el("step").value)));
  await workspace("missions", entry?.id, !entry);
}

async function init() {
  library = await api("/api/catalog");
  profileInfo();
  el("missions").onclick = guarded(() => { notice(); return workspace("missions"); });
  el("faults").onclick = guarded(() => { notice(); return workspace("faults"); });
  el("supervisor").onclick = guarded(() => { notice(); return workspace("supervisor"); });
  el("trial").onclick = guarded(() => run("supervise"));
  el("event").onchange = () => {
    const i = samples.findIndex(s => String(s.tick) === el("event").value);
    if (i >= 0) { el("sample").value = i; draw(); }
  };
  el("profile").onchange = guarded(selectProfile);
  el("route-case").onchange = guarded(selectProfile);
  el("engine").onchange = guarded(selectProfile);
  el("step").onchange = guarded(selectProfile);
  el("record").onchange = guarded(() => openRecord(el("record").value));
  el("case").onchange = guarded(showCase);
  el("policy").onchange = guarded(updateTrace);
  el("sample").oninput = draw;
  el("path-view").onclick = () => { view="path"; draw(); };
  el("speed-view").onclick = () => { view="speed"; draw(); };
  el("run-route").onclick = guarded(() => run(physicalEngine(el("engine").value) ? el("engine").value : "route"));
  el("run-native").onclick = guarded(() => run("native"));
  el("search").onclick = guarded(() => run("search"));
  el("replay").onclick = guarded(() => run("replay"));
  el("replay-all").onclick = guarded(() => run("replay_all"));
  el("reset").onclick = guarded(async () => {
    el("seed").value=7; el("cases").value=2; el("policy").value="adaptive";
    el("engine").value="planar"; el("profile").value="low_centered"; el("route-case").value="ordinary";
    mode="missions"; library=await api("/api/catalog"); await selectProfile(); notice("Reset the workspace selections. Saved experiments are available in the library.");
  });
  new ResizeObserver(draw).observe(el("plot"));
  const preferred = new URLSearchParams(location.search).get("record");
  const startFaults = new URLSearchParams(location.search).get("tab") === "faults";
  const starting = library.records.find(r => r.id === preferred);
  if (starting?.engine) el("engine").value = starting.engine;
  const hasRoute = library.records.some(r => r.kind === "route");
  const tabs = {route:"missions", campaign:"faults", runtime:"supervisor"};
  await workspace(starting ? tabs[starting.kind] : startFaults || !hasRoute ? "faults" : "missions",
                  preferred ?? (hasRoute ? null : "starter_run"));
}
guarded(init)();
