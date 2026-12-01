/* Factory control on QNX: replay of one recorded LWFC run. The browser decides nothing and moves nothing: every pose,
   decision, state and line shown here is read from the run's files, embedded by operator_ui/export_factory_control.py.
   Time is the plant's host monotonic clock (ns after the shift start). Guest CLOCK_MONOTONIC values are only shown. */
(() => {
  "use strict";
  const D = JSON.parse(document.getElementById("runData").textContent);
  const $ = id => document.getElementById(id);
  const SVG = "http://www.w3.org/2000/svg";
  const RELEASE = D.run.identity.system + " " + D.run.identity.release;
  const QNX_LABEL = "Decided on " + RELEASE + " (recorded)";
  const STEP_NS = D.plant.step_ms * 1e6;
  const N = D.plant.n;
  const END_NS = D.end_ns;
  const FLEET = D.fleet;
  const COLOR = Object.fromEntries(FLEET.map(v => [v.id, v.color]));
  const CELL_NAMES = Object.keys(D.cells);
  const CELL_TEXT = {door_f: "Shipping F door", lift_w: "Storage lift", conveyor_b: "Production B conveyor"};

  function make(ns, tag, attrs, kids) {
    const node = ns ? document.createElementNS(ns, tag) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "text") node.textContent = v;
      else node.setAttribute(k, v === true ? "" : String(v));
    }
    for (const kid of [].concat(kids || [])) if (kid !== null && kid !== undefined) node.append(kid);
    return node;
  }
  const h = (tag, attrs, kids) => make(null, tag, attrs, kids);
  const s = (tag, attrs, kids) => make(SVG, tag, attrs, kids);
  const host = ns => (ns < 0 ? "−" : "") + (Math.abs(ns) / 1e9).toFixed(3) + " s";
  const fixed = (v, d) => v === null || v === undefined ? "—" : Number(v).toFixed(d);
  function upper(arr, x) { let lo = 0, hi = arr.length; while (lo < hi) { const m = (lo + hi) >> 1; if (arr[m] <= x) lo = m + 1; else hi = m; } return lo; }
  function changeAt(list, i) {
    let lo = 0, hi = list.length - 1, found = null;
    while (lo <= hi) { const m = (lo + hi) >> 1; if (list[m][0] <= i) { found = list[m][1]; lo = m + 1; } else hi = m - 1; }
    return found;
  }
  const sampleIndex = ns => Math.max(0, Math.min(N - 1, Math.floor(ns / STEP_NS)));
  function vehicleAt(id, i) {
    const c = D.plant.veh[id], out = {i, t_ms: i * D.plant.step_ms, x: c.x[i], y: c.y[i], yaw: c.yaw[i], v: c.v[i], lease_ms: c.lease_ms[i]};
    for (const k of Object.keys(c.changes)) out[k] = changeAt(c.changes[k], i);
    return out;
  }
  function cellAt(id, i) {
    const c = D.plant.cell[id], out = {i, pos: c.pos[i], lease_ms: c.lease_ms[i]};
    for (const k of Object.keys(c.changes)) out[k] = changeAt(c.changes[k], i);
    return out;
  }
  const detail = text => Object.fromEntries(String(text || "").split(",").filter(p => p.includes("=")).map(p => [p.slice(0, p.indexOf("=")), p.slice(p.indexOf("=") + 1)]));

  // ---- the recorded rows ----------------------------------------------------------------------------------------
  const rows = D.feed.map((r, i) => {
    const t = r.text.split(" ");
    const row = {...r, i, tokens: t};
    if (r.k === "J") { row.cls = t[3]; row.type = t[4]; row.f = t.slice(5, -1); }
    if (r.k === "S") { row.event = t[3]; row.d = detail(t[6]); }
    row.cat = category(row);
    return row;
  });
  const positions = rows.map(r => r.pos);
  const alerts = [...new Set(rows.filter(r => r.alert).map(r => r.pos))].sort((a, b) => a - b);
  const superLines = D.super.map(([ns, line], n) => ({ns, line, n, t: line.split(" ")})).filter(r => r.t[0] === "LWFC1" && r.t.length === 7);
  superLines.sort((a, b) => a.ns - b.ns || a.n - b.n);
  const superNs = superLines.map(r => r.ns);

  function category(r) {
    if (r.k === "H" || r.k === "P") return "host";
    if (r.k === "S") return r.event === "STATE" ? "cells" : r.event === "OP" ? "operator" : "supervisor";
    if (r.cls === "W") {
      if (["CLOSE", "OPEN", "ESTOP", "RESUME"].includes(r.type)) return "operator";
      if (r.type === "LIFT_UP") return "cells";
      if (r.type === "BOOT") return "supervisor";
      return "orders";
    }
    if (r.type === "PERMIT") return "permits";
    if (["DEMAND", "CONVEYOR"].includes(r.type)) return "cells";
    return "corridors";
  }
  function reason(code) {
    const [base, arg] = String(code).split(":");
    const text = {ZONE_HELD_BY: "zone held by " + arg, RESERVED_BY: "corridor reserved by " + arg, YIELD: "yields to " + arg,
      CYCLE_STUCK: "wait-for cycle stuck on " + arg, CELL_BUSY: arg + " is serving another vehicle", DOOR_NOT_OPEN: "door_f not OPEN_LOCKED",
      LIFT_NOT_HOME: "lift_w not HOME_LOCKED", CONVEYOR_NOT_READY: "conveyor_b not stopped for it", CONVEYOR_LOADED: "conveyor_b holds a production case",
      HANDLING: "handling", IDLE: "idle", UNLOCATED: "no position report yet", RESYNC: "re-syncing (two fresh stationary reports)",
      STALE_OBS: "observation older than 250 ms", ESTOP: "emergency stop", GRANTED: "corridor granted", AISLE_CLOSED: "aisle closed",
      NO_CLEAR_ROUTE: "no clear route", LEASE_BREACH: "outside its lease (" + arg + ")", ZONE_INTRUDED: "zone intruded by " + arg,
      SETTLING: "settling", INSUFFICIENT_WIDTH: "aisle too narrow"}[base];
    return text || code;
  }
  function gloss(r) {
    if (r.k === "H") return r.text.startsWith("echo ") ? "Operator line written into /dev/lwfc/control by the host runner (exit " + r.exit + ")"
      : "Fault injected by the host runner into " + r.target + " (exit " + r.exit + ")";
    if (r.k === "P") return "Injected by the host plant";
    if (r.k === "S") {
      const d = r.d, name = r.tokens[4], pid = r.tokens[5];
      switch (r.event) {
        case "START": return "lwfc_super started at " + (d.sched || "?") + ", death notification " + (d.death_notify === "1" ? "on" : "off");
        case "LOCKDOWN": return "lwfc_super denied and locked " + d.denied_root_abilities + " root abilities";
        case "SPAWN": return "posix_spawn " + name + " as pid " + pid + " at SCHED_" + d.policy + " " + d.priority + " (attempt " + d.attempt + ")";
        case "READY": return name + " ready at " + (d.sched || "?") + (d.recovered_lines !== undefined ? ", " + d.recovered_lines + " journal lines recovered" : "") +
          (d.abilities ? ", abilities " + d.abilities.replace("_", " ") : "");
        case "ROSTER": return r.tokens[1] === "SUPER" ? "Roster of every role's pid sent to lwfc_traffic" : "lwfc_traffic accepted the roster";
        case "TRAFFIC_BACK": return name + " reached lwfc_traffic";
        case "STATE": return name.replace("lwfc_cell.", "") + ": " + d.from + " → " + d.to + " (" + d.reason + ")";
        case "OP": return "Operator line " + (d.result || "").toLowerCase() + " from /dev/lwfc/control: " + String(d.line || "").replaceAll("_", " ");
        case "DEATH": return name + " died (" + d.status + "); " + d.action + (d.backoff_ms ? " after " + d.backoff_ms + " ms" : "");
        case "OUT_OF_SERVICE": return name + " latched out of service";
        case "RESET": return "Out-of-service latch reset";
        case "CELL_LOST": return "lwfc_traffic lost a cell process";
        case "OWNER_LOST": return "lwfc_gw lost an owner process";
        case "OWNER_BACK": return "lwfc_gw reached its owner again";
        case "STOP": return r.tokens[1] === "SUPER" ? "lwfc_super stops " + name + " (" + (d.signal || "") + ")" : name + " stopping";
        case "EXIT": return name + " exited (" + d.status + ")";
        case "END": return "lwfc_super ended";
        default: return name + " " + r.event;
      }
    }
    const f = r.f;
    switch (r.type) {
      case "BOOT": return "lwfc_traffic incarnation " + f[0] + " started; " + f[1] + " journal lines applied";
      case "ORDER": return "Order " + f[0] + " accepted: " + (f[3] === "none" ? "visit" : f[3]) + " from " + f[1] + " to " + f[2];
      case "ASSIGN": return f[0] + " assigned to " + f[1];
      case "HELD": return f[0] + " held: " + reason(f[1]);
      case "PERMIT":
        if (r.cls === "W") return f[1] + " may " + f[2] + " for " + f[0];
        if (f[1] === "GO") return f[0] + ": GO to " + f[2];
        return f[0] + ": " + f[1] + " · " + reason(f[3]) + (f[5] !== "NONE" ? " · " + f[5] + " permitted" : "");
      case "PICKED": return f[1] + " picked up " + f[0] + "'s load at " + f[2];
      case "PLACED": return f[1] + " placed " + f[0] + "'s load at " + f[2];
      case "DONE": return f[0] + " done";
      case "CLOSE": return "Aisle " + f[0] + " closed to new routes";
      case "OPEN": return "Aisle " + f[0] + " reopened";
      case "ESTOP": return "Emergency stop: every vehicle permit is STOP";
      case "RESUME": return "Resume: vehicles re-sync before any new corridor";
      case "LIFT_UP": return "lift_w raised its load (" + f[0] + ")";
      case "GRANT": return "Corridor for " + f[0] + " to " + f[2] + ": " + f.slice(3).join(" → ");
      case "DEMAND": return f[0] + ": demand " + f[1];
      case "DETOUR": return f[0] + " sent to " + f[1] + " to clear the way for " + f[3] + " (" + f[2] + ")";
      case "DETOUR_DONE": return f[0] + " reached its detour at " + f[1];
      case "DETOUR_CANCEL": return f[0] + "'s detour to " + f[1] + " cancelled: " + f[2] + " holds it";
      case "RESYNC": return f[0] + " re-synced at " + f[1] + (f[2] !== "-" ? " on " + f[2] : "");
      case "TRUNCATE": return f[0] + "'s corridor cut back to " + f[1];
      case "CYCLE_STUCK": return "Wait-for cycle no member can leave: " + f.join(" ");
      case "BREACH": return f[0] + " is outside its lease: STOP (" + f.slice(1).join(" ") + ")";
      case "INTRUDED": return f[0] + " " + f[2] + ": " + f[1] + " is inside its lease";
      case "INTRUSION_CLEAR": return f[0] + ": intrusion cleared";
      case "CONVEYOR": return "conveyor_b: " + f.join(" ").toLowerCase();
      default: return r.type + " " + f.join(" ");
    }
  }
  function meta(r) {
    if (r.k === "J") return r.name + " " + r.pid + " · guest CLOCK_MONOTONIC " + r.g + " ms";
    if (r.k === "S") return r.name + " " + r.pid + " · guest CLOCK_MONOTONIC " + r.g + " ms";
    if (r.k === "H") return "host runner · sent at " + host(r.pos) + (r.done !== null && r.done !== undefined ? ", returned at " + host(r.done) : "");
    return "host plant · at " + host(r.pos);
  }
  function window_(r) {
    if (r.k !== "J") return "";
    const after = r.lo === null ? "before the first observation" : "after observation seq " + r.lo_seq + " was sent at " + host(r.lo);
    const by = r.hi === null ? "no later reply of this incarnation" : "known to the host by " + host(r.hi) + " (reply to seq " + r.hi_seq + ")";
    return "Host timeline: " + after + "; " + by + ".";
  }

  // ---- masthead, strip and footer ------------------------------------------------------------------------------
  const spawn = {};
  for (const r of superLines) {
    if (r.t[3] === "SPAWN") spawn[r.t[4]] = spawn[r.t[4]] || detail(r.t[6]);
    if (r.t[3] === "START") spawn[r.t[4]] = spawn[r.t[4]] || {policy: "RR", priority: (detail(r.t[6]).sched || "").replace(/^RR/, "")};
  }
  const prio = name => spawn[name] ? "SCHED_" + spawn[name].policy + " " + spawn[name].priority : "";
  const check = D.check, REG = D.run.registered_build, LOAD = D.run.host_load, INFO = D.pidin_info;
  const badge = (src, kids) => h("li", {"data-src": src}, kids);
  $("badges").append(
    badge("qnx", [h("b", {text: "Decisions:"}), " lwfc_traffic and lwfc_cell on " + RELEASE + " (recorded), a VirtualBox virtual machine, not hardware"]),
    badge("host", [h("b", {text: "Motion:"}), " host kinematic plant (real time, not physics)"]),
    badge("browser", [h("b", {text: "This page:"}), " replay of the run's files; decides nothing"]),
    badge("status", D.run.registered ? [h("b", {text: "Registered:"}), " plan.json registered " + D.run.plan_registered_utc + ", before this run started at " + D.run.started_utc]
      : [h("b", {text: "Run:"}), " " + (D.run.purpose || D.run.id) + (D.run.plan_registered_utc ? " · plan registered " + D.run.plan_registered_utc : " · plan.json not registered")]),
    check ? badge(check.verdict === "PASS" ? "pass" : "fail", [h("b", {text: "Checker:"}), " " + check.verdict + " (check.json)" +
      (REG ? " · registered batch " + REG.batch + ": " + REG.batch_passed + " of " + REG.batch_total + " PASS" : "")]) : null,
    LOAD ? badge("host", [h("b", {text: "Host CPU:"}), " p50 " + LOAD.p50 + " %, p95 " + LOAD.p95 + " %, max " + LOAD.max + " % (" + LOAD.samples + " samples)"]) : null);
  $("feedSource").textContent = QNX_LABEL + " · process, pid and guest CLOCK_MONOTONIC on every row";

  const link = (path, text) => h("a", {href: "../" + path}, [h("code", {text: text || path})]);
  const binary = name => D.run.binaries[name] ? h("span", {class: "sha", title: "SHA-256 of the deployed ELF, equal on the guest after the round trip: " + D.run.binaries[name],
    text: " · ELF " + D.run.binaries[name].slice(0, 12) + "…"}) : null;
  const program = (name, file, text, roles) => h("li", null, [link(file, name), " ", h("span", {class: "prio", text: roles.map(prio).filter(Boolean).join(", ")}), " · " + text, binary(name)]);
  const card = (src, title, small, items) => h("article", {class: "whereCard", "data-src": src}, [h("h3", null, [title, " ", h("small", {text: small})]), h("ul", null, items)]);
  // The guest's own report of itself (pidin info, taken by the runner before the shift).
  const info = INFO ? {processors: (INFO.text.match(/^Processor\d+:/gm) || []).length, counts: /Processes: (\d+), Threads: (\d+)/.exec(INFO.text)} : null;
  $("where").append(
    card("qnx", RELEASE + " guest", "· " + D.run.identity.machine + " · VirtualBox virtual machine · recorded", [
      program("lwfc_traffic", "runtime/lwfc/lwfc_traffic.cpp", "orders, corridors, GO/HOLD/STOP permits, interlocks; 50 ms pulse tick; write-ahead journal", ["lwfc_traffic"]),
      program("lwfc_cell", "runtime/lwfc/lwfc_cell.cpp", "door, lift and conveyor laws; 20 ms pulse tick; watchdog", ["lwfc_cell.door_f", "lwfc_cell.lift_w", "lwfc_cell.conveyor_b"]),
      program("lwfc_super", "runtime/lwfc/lwfc_super.cpp", "posix_spawn of the set, process-death pulses, respawn", ["lwfc_super"]),
      program("lwfc_gw", "runtime/lwfc/lwfc_gw.cpp", "the only networked process: LWFC1 over UDP, MsgSend under TimerTimeout", ["lwfc_gw"]),
      program("lwfc_statusd", "runtime/lwfc/lwfc_statusd.cpp", "resource manager: /dev/lwfc/fleet, cells, orders, control", ["lwfc_statusd"]),
      info ? h("li", {class: "guestInfo", text: "pidin info on the guest: " + info.processors + " processors" + (info.counts ? ", " + info.counts[1] + " processes, " + info.counts[2] + " threads" : "") +
        " before the shift (the pidin info tab shows it verbatim)"}) : null,
      // What the exporter compared for this run's sources (operator_ui/export_factory_control.py source_claims).
      h("li", {class: "srcLine", text: REG ? REG.claims.qnx_card
        : "Sources: the current tree (see Source below); each program's ELF SHA-256 is from run.json."})]),
    card("host", "Host", "· recorded", [
      h("li", null, [link("runtime/lwfc/plant.py", "plant.py"), " moves the vehicles, door, lift and conveyor only as far as the last QNX command allows; kinematic, real time, not physics"]),
      h("li", null, [link("runtime/lwfc/run_shift.py", "run_shift.py"), " starts lwfc_super over SSH, writes the operator lines into /dev/lwfc/control, takes the snapshots" +
        (D.run.host_clock ? "; its clock: " + D.run.host_clock.implementation + ", " + D.run.host_clock.resolution_s + " s" : "")]),
      h("li", null, [link("runtime/lwfc/check_lwfc.py", "check_lwfc.py"), " independent verdict from host records" + (check ? ": " + check.verdict : "")]),
      LOAD ? h("li", {text: "Host CPU load while the shift ran (" + LOAD.file + ", " + LOAD.quantiles + "): p50 " + LOAD.p50 + " %, p95 " + LOAD.p95 + " %, max " + LOAD.max +
        " % over " + LOAD.samples + " samples; " + LOAD.note}) : h("li", {text: "Host load was not recorded for this run."}),
      REG && REG.claims.host_card ? h("li", {class: "srcLine", text: REG.claims.host_card}) : null]),
    card("browser", "This browser", "· replay", [
      h("li", {text: "Reads the recorded files embedded by export_factory_control.py; decides nothing and moves nothing."}),
      h("li", {text: "Works offline from disk. Times are the plant's host clock; guest times are shown, never converted."})]));

  const clockNotes = $("clockNotes");
  clockNotes.append(
    h("p", {text: "Three clocks are kept apart and never subtracted. Plant time is the host's monotonic clock after the shift start: plant samples, frames, runner actions and the arrival of each lwfc_super line. Guest CLOCK_MONOTONIC (ms) stamps the journal and every process line; it is shown as recorded. slog2 lines carry the guest's own wall clock and are not placed on the timeline."}),
    h("p", {text: "A journal record is placed on the host timeline through the observations around it: lwfc_traffic wrote it after processing an observation the host had sent, and the host had it no later than the reply to the next observation that incarnation processed. The page shows it at that second, later bound and names both. Observations are matched to journal inputs by content, in order, per vehicle, as runtime/lwfc/check_lwfc.py does."}),
    h("p", {text: D.run.answered_observations + " answered observations matched " + D.run.answered_observations + " journal inputs; " + D.run.journal_lines + " journal lines in " + D.run.journal_incarnations.length + " incarnation(s) of lwfc_traffic (pid " + Object.values(D.run.traffic_pids).join(", ") + ")."}));
  const checkNotes = $("checkNotes");
  if (check) {
    checkNotes.append(
      h("p", {text: "runtime/lwfc/check_lwfc.py rebuilt this run from host records and the journal and recorded " + check.verdict + " in check.json at " + check.checked_utc + ". It never uses the controller's own verdicts."}),
      h("ul", {class: "checks"}, Object.entries(check.checks).map(([k, ok]) => h("li", {class: ok ? "ok" : "bad", text: k.replaceAll("_", " ") + (ok ? " ✓" : " ✗")}))),
      h("p", {text: "Orders done " + check.orders[0] + " of " + check.orders[1] + "; door_f crossings " + check.counts.door_f_crossings + ", conveyor_b pickups " + check.counts.conveyor_b_pickups +
        ", lift_w deliveries " + check.counts.lift_w_deliveries + "; minimum disc gap " + check.separation + " m; " + check.wire + " replies equal the journal; replay " + check.replay +
        " (" + check.replay_records + " records)" + (check.estop_rest_ms !== null && check.estop_rest_ms !== undefined ? "; fleet at rest " + check.estop_rest_ms + " ms after the ESTOP was sent" : "") + "."}));
  }
  checkNotes.append(h("p", {text: (D.run.purpose ? D.run.purpose + ". " : "") + "Run " + D.run.id + ", " + D.run.started_utc + " to " + D.run.finished_utc + " (host UTC), shift " + D.run.shift.id +
    " (" + D.run.shift.duration_s + " s, " + D.run.shift.orders + " orders)" + (D.run.fault ? ", fault case " + D.run.fault.id + ": " + D.run.fault.spec : ", no fault injected") + "."}));
  if (REG) {
    checkNotes.append(h("p", {text: "Registered: results/lwfc/plan.json was registered at " + D.run.plan_registered_utc + ", before this run started; it binds the shift and fault files and the five ELFs of " +
        REG.source + ". check.json confirms the shift digest, the start after registration and the registered ELFs. Every registered run, in " + REG.batches + " batches:"}),
      h("ul", {class: "batches"}, REG.batch_summary.map(text => h("li", {text}))));
  } else checkNotes.append(h("p", {text: "Not a registered run: a development pilot. Its results are not registered evidence."}));

  // ---- map ------------------------------------------------------------------------------------------------------
  const [X0, X1, Y0, Y1] = D.site.bounds_xy_m, PAD = 0.8, S = 20;
  const px = x => +((x - X0 + PAD) * S).toFixed(2), py = y => +((Y1 - y + PAD) * S).toFixed(2);
  const map = $("map"), W = (X1 - X0 + 2 * PAD) * S, H = (Y1 - Y0 + 2 * PAD) * S;
  map.setAttribute("viewBox", "0 0 " + W + " " + H);
  const nodes = Object.fromEntries(D.site.nodes.map(n => [n.id, n.xy_m]));
  const rect = (x0, x1, y0, y1, attrs) => s("rect", {x: px(x0), y: py(y1), width: +((x1 - x0) * S).toFixed(2), height: +((y1 - y0) * S).toFixed(2), ...attrs});
  const base = s("g", {"aria-hidden": "true"});
  base.append(s("rect", {x: 0, y: 0, width: W, height: H, fill: "#233c35"}), rect(X0, X1, Y0, Y1, {fill: "#465e4d", stroke: "#a8c1a4", "stroke-width": 1.2}));
  for (const b of D.site.banks) {
    base.append(rect(...b.bounds_xy_m, {fill: "#516559", stroke: "#aac1ab", "stroke-width": 1}));
    base.append(s("text", {class: "blabel", x: px(b.bounds_xy_m[0]) + 8, y: b.bounds_xy_m[3] > 20 ? py(b.bounds_xy_m[3]) + 20 : py(b.bounds_xy_m[2]) - 10, fill: "#dfe9dc", "font-size": 15, "font-weight": 600, text: b.name}));
  }
  base.append(rect(...D.site.court_bounds_xy_m, {fill: "#354f46"}));
  const grid = s("g", {stroke: "#6c806d", "stroke-width": .5, opacity: .55});
  for (let x = Math.ceil(X0 / 2) * 2; x <= X1; x += 2) grid.append(s("line", {x1: px(x), y1: py(Y0), x2: px(x), y2: py(Y1)}));
  for (let y = Math.ceil(Y0 / 2) * 2; y <= Y1; y += 2) grid.append(s("line", {x1: px(X0), y1: py(y), x2: px(X1), y2: py(y)}));
  base.append(grid);
  for (const f of D.site.fixtures) base.append(rect(f.center_xy_m[0] - f.size_m[0] / 2, f.center_xy_m[0] + f.size_m[0] / 2, f.center_xy_m[1] - f.size_m[1] / 2, f.center_xy_m[1] + f.size_m[1] / 2, {fill: "#8a9d8e", stroke: "#5f715e"}));
  for (const p of D.site.portals) {
    const [x, y] = p.xy_m, w = p.width_m / 2;
    base.append(p.axis === "x" ? s("line", {x1: px(x), y1: py(y - w), x2: px(x), y2: py(y + w), stroke: "#d7e3d3", "stroke-width": 2, opacity: .5})
      : s("line", {x1: px(x - w), y1: py(y), x2: px(x + w), y2: py(y), stroke: "#d7e3d3", "stroke-width": 2, opacity: .5}));
  }
  const edgeLine = {};
  for (const e of D.site.edges) {
    const a = nodes[e.a], b = nodes[e.b];
    const l = s("line", {x1: px(a[0]), y1: py(a[1]), x2: px(b[0]), y2: py(b[1]), stroke: "#9fb39b", "stroke-width": Math.max(1.4, e.width_m * 1.1), "stroke-dasharray": "5 4", opacity: .8});
    edgeLine[e.id] = [a, b];
    base.append(l);
  }
  for (const n of D.site.nodes) base.append(s("circle", {cx: px(n.xy_m[0]), cy: py(n.xy_m[1]), r: 2.6, fill: "#c9d8c4"}));
  for (const d of D.site.departments) {
    const g = s("g", null, [s("circle", {cx: px(d.anchor_xy_m[0]), cy: py(d.anchor_xy_m[1]), r: 11, fill: "#e9efe6", stroke: "#33463b", "stroke-width": 1.5}),
      s("text", {x: px(d.anchor_xy_m[0]), y: py(d.anchor_xy_m[1]) + 5, "text-anchor": "middle", "font-size": 14, "font-weight": 700, fill: "#203027", text: d.id})]);
    base.append(g);
  }
  const cellNodes = new Set([D.cells.lift_w.node, D.cells.conveyor_b.node]);
  for (const st of D.site.stations) {
    if (cellNodes.has(st.node)) continue;  // the cell label names these two stations
    const [x, y] = nodes[st.node];
    base.append(s("text", {class: "stlabel", x: px(x), y: py(y) + (y > 12 ? 30 : 24), "text-anchor": "middle", fill: "#e6efe3", "paint-order": "stroke", stroke: "#233c35", "stroke-width": 3, text: st.id}));
  }
  base.append(s("text", {class: "glabel", x: W - 14, y: H - 12, "text-anchor": "end", "font-size": 14, "font-weight": 600, fill: "#dae8d5", text: "N ↑  2 m grid"}));
  map.append(base);
  const closedLayer = s("g"), corridorLayer = s("g"), cellLayer = s("g"), vehLayer = s("g");
  map.append(closedLayer, corridorLayer, cellLayer, vehLayer);

  const STATE_COLOR = state => ["OPEN_LOCKED", "STOPPED_LOADED", "STOPPED_EMPTY", "RAISED"].includes(state) ? "#8fd694"
    : ["OPENING", "CLOSING", "MOVING", "STOPPING"].includes(state) ? "#ffd27a" : ["JAM_HOLD", "FAULT", "UNKNOWN"].includes(state) ? "#ff8a78" : "#a9bcb6";
  const door = D.site.portals.find(p => p.id === D.cells.door_f.portal);
  const doorParts = {frame: s("line", {stroke: "#e9efe6", "stroke-width": 1.6, "stroke-dasharray": "3 3", opacity: .8, x1: px(door.xy_m[0]), x2: px(door.xy_m[0]), y1: py(door.xy_m[1] - door.width_m / 2), y2: py(door.xy_m[1] + door.width_m / 2)}),
    leaf: s("line", {"stroke-width": 8, "stroke-linecap": "round"}), label: s("text", {class: "clabel", "font-weight": 700, "text-anchor": "middle", "paint-order": "stroke", stroke: "#233c35", "stroke-width": 3})};
  cellLayer.append(doorParts.frame, doorParts.leaf, doorParts.label);
  const box = (node, w, hgt) => {
    const [x, y] = nodes[node];
    const r = s("rect", {x: px(x - w / 2), y: py(y + hgt / 2), width: w * S, height: hgt * S, rx: 3, "stroke-width": 2.5, fill: "#1d2b25"});
    const name = s("tspan", {x: px(x), dy: 0}), state = s("tspan", {x: px(x), dy: "1.15em"});
    const t = s("text", {class: "clabel", x: px(x), y: py(y) + hgt * S / 2 + 16, "font-weight": 700, "text-anchor": "middle", "paint-order": "stroke", stroke: "#233c35", "stroke-width": 3}, [name, state]);
    cellLayer.append(r, t);
    return {r, t, name, state};
  };
  const liftParts = box(D.cells.lift_w.node, 1.5, 1.1), beltParts = box(D.cells.conveyor_b.node, 2.0, .8);

  const vehGlyph = {}, vehPath = {}, vehEnd = {};
  for (const v of FLEET) {
    const r = v.radius_m * S, c = Math.max(6, r * .75);
    const shape = s("g", {class: "glyph"}, [s("circle", {r, fill: v.color, "fill-opacity": .12, stroke: v.color, "stroke-opacity": .7, "stroke-width": 1.4}),
      s("polygon", {points: [c + 3, 0, -c, -c * .62, -c, c * .62].join(" "), fill: v.color, stroke: "#11221b", "stroke-width": 1.6})]);
    const label = s("text", {class: "vlabel", y: -r - 6, "text-anchor": "middle", "font-weight": 700, fill: "#f6f3ea", "paint-order": "stroke", stroke: "#11221b", "stroke-width": 3.5, text: v.id});
    const g = s("g", {"data-veh": v.id}, [shape, label]);
    vehGlyph[v.id] = {g, shape};
    vehPath[v.id] = s("polyline", {fill: "none", stroke: v.color, "stroke-width": 3.2, "stroke-dasharray": "7 5", "stroke-linecap": "round", opacity: .95});
    vehEnd[v.id] = s("circle", {r: 7, fill: "none", stroke: v.color, "stroke-width": 2.6});
    corridorLayer.append(vehPath[v.id], vehEnd[v.id]);
    vehLayer.append(g);
  }
  const legend = $("mapLegend");
  legend.append(h("li", null, [h("i", {style: "--c:#ffb65a"}), "Corridor granted by QNX (GO in force)"]),
    h("li", null, [h("i", {class: "disc", style: "--c:#c9d8c4"}), "Declared vehicle disc"]),
    h("li", null, [h("i", {class: "solid", style: "--c:#ff8a78"}), "Aisle closed by the operator"]),
    h("li", null, [h("i", {class: "solid", style: "--c:#8fd694"}), "Cell open / stopped for handling"]));

  const grants = {};
  for (const r of rows) if (r.type === "GRANT" && r.cls === "D") grants[r.f[1]] = r.f.slice(3);

  // ---- panels ---------------------------------------------------------------------------------------------------
  const fleetBox = $("fleet"), vehCard = {};
  for (const v of FLEET) {
    const f = {};
    const dd = key => (f[key] = h("dd", {"data-f": key}));
    const card = h("article", {class: "veh", "data-veh": v.id, style: "--c:" + v.color}, [
      h("header", null, [h("b", {class: "code", text: v.id}), h("span", {class: "name", text: v.name}), h("span", {class: "kind", text: v.kind}), (f.state = h("span", {class: "state", "data-f": "state"}))]),
      (f.permit = h("p", {class: "permit"})),
      h("dl", {class: "pose"}, [["x", "x m"], ["y", "y m"], ["yaw", "yaw rad"], ["v", "v m/s"], ["zone", "zone"], ["load", "load"]].map(([k, label]) => h("div", null, [h("dt", {text: label}), dd(k)])))]);
    fleetBox.append(card);
    vehCard[v.id] = {card, f};
  }
  const cellBox = $("cells"), cellCard = {};
  for (const c of CELL_NAMES) {
    const f = {};
    const where = c === "door_f" ? "edge " + D.cells.door_f.edge : c === "lift_w" ? "node " + D.cells.lift_w.node + ", edge " + D.cells.lift_w.edge : "node " + D.cells.conveyor_b.node;
    const card = h("article", {class: "cell", "data-cell": c}, [
      h("header", null, [h("span", {class: "cname", text: c}), h("span", {class: "cwhat", text: CELL_TEXT[c] + " · " + where}), (f.state = h("span", {class: "cstate", "data-f": "qnx"}))]),
      (f.qnx = h("p", {"data-f": "qnxline"})), (f.plant = h("p", {"data-f": "plant"}))]);
    cellBox.append(card);
    cellCard[c] = {card, f};
  }
  const orderBody = $("orders").tBodies[0], procBody = $("procs").tBodies[0];

  // Filters
  const CATS = [["all", "All"], ["permits", "Permits"], ["corridors", "Corridors"], ["orders", "Orders"], ["cells", "Cells"], ["operator", "Operator"], ["supervisor", "Supervisor"], ["host", "Host"]];
  let filter = "all";
  for (const [key, text] of CATS) {
    const b = h("button", {type: "button", "data-cat": key, "aria-pressed": String(key === "all"), text});
    b.addEventListener("click", () => {
      filter = key;
      for (const x of $("filters").children) x.setAttribute("aria-pressed", String(x === b));
      for (const r of rows) r.el.classList.toggle("hide", filter !== "all" && r.cat !== filter);
      scrollFeed(true);
    });
    $("filters").append(b);
  }
  const feed = $("feed");
  for (const r of rows) {
    r.el = h("li", {class: "row" + (r.alert ? " alert" : ""), "data-k": r.k, "data-i": r.i, "data-pos": r.pos, "data-cat": r.cat,
      "data-g": r.g === undefined ? null : r.g, "data-pid": r.pid === undefined ? null : r.pid, "data-name": r.name || null}, [
      h("button", {type: "button", class: "seek", "aria-label": "Go to " + host(r.pos), text: (r.pos / 1e9).toFixed(3)}),
      h("div", {class: "body"}, [h("p", {class: "gloss", text: gloss(r)}),
        h("p", {class: "meta"}, [h("span", {class: "tag", text: r.k === "J" || r.k === "S" ? "QNX" : "HOST"}), meta(r)]),
        h("code", {class: "raw", text: r.text})])]);
    if (r.k === "J" || r.k === "S") r.el.title = (r.k === "J" ? QNX_LABEL : "Printed on " + RELEASE + " (recorded)") + ". " + window_(r);
    r.el.querySelector(".seek").addEventListener("click", () => { pause(); seekNs(r.pos); writeHash(); });
    feed.append(r.el);
  }

  // Slider marks
  const marks = $("marks"), pct = ns => Math.max(0, Math.min(100, ns / END_NS * 100)).toFixed(3) + "%";
  for (const r of rows) if (r.k === "H") marks.append(h("span", {class: r.alert ? "alert" : "op", style: "left:" + pct(r.pos)}));
  for (const p of alerts) marks.append(h("span", {class: "alert", style: "left:" + pct(p)}));
  for (const sn of D.snapshots) if (sn.done_ns !== null) marks.append(h("span", {class: "snap", style: "left:" + pct(sn.done_ns)}));
  let estopAt = null, closeAt = {};
  for (const r of rows) {
    if (r.k !== "J") continue;
    if (r.type === "ESTOP") estopAt = r.pos;
    if (r.type === "RESUME" && estopAt !== null) { marks.append(h("span", {class: "band", style: "left:" + pct(estopAt) + ";width:calc(" + pct(r.pos) + " - " + pct(estopAt) + ")"})); estopAt = null; }
    if (r.type === "CLOSE") closeAt[r.f[0]] = r.pos;
    if (r.type === "OPEN" && closeAt[r.f[0]] !== undefined) { marks.append(h("span", {class: "band closed", style: "left:" + pct(closeAt[r.f[0]]) + ";width:calc(" + pct(r.pos) + " - " + pct(closeAt[r.f[0]]) + ")"})); delete closeAt[r.f[0]]; }
  }

  // ---- state at a time ----------------------------------------------------------------------------------------
  let now = 0, playing = false, rate = 10, last = 0, cur = -1, curJ = -2, drawnKey = "";
  const seek = $("seek");
  seek.max = String(Math.ceil(END_NS / STEP_NS) * D.plant.step_ms);

  function stateAt(ns) {
    const k = upper(positions, ns);
    const out = {estop: null, closed: new Set(), orders: new Map(), cell: {}, procs: new Map()};
    for (let i = 0; i < k; i++) {
      const r = rows[i];
      if (r.k === "J") {
        if (r.type === "ESTOP") out.estop = r; else if (r.type === "RESUME") out.estop = null;
        else if (r.type === "CLOSE") out.closed.add(r.f[0]); else if (r.type === "OPEN") out.closed.delete(r.f[0]);
        else if (r.cls === "W" && ["ORDER", "ASSIGN", "HELD", "PERMIT", "PICKED", "PLACED", "DONE"].includes(r.type)) {
          const f = r.f, o = out.orders.get(f[0]) || {};
          if (r.type === "ORDER") Object.assign(o, {id: f[0], from: f[1], to: f[2], load: f[3], state: "QUEUED", veh: "—"});
          else if (r.type === "ASSIGN") Object.assign(o, {state: "ASSIGNED", veh: f[1]});
          else if (r.type === "HELD") Object.assign(o, {state: "HELD"});
          else if (r.type === "PERMIT") Object.assign(o, {state: f[2] + " PERMITTED"});
          else if (r.type === "PICKED") Object.assign(o, {state: "PICKED"});
          else if (r.type === "PLACED") Object.assign(o, {state: "PLACED"});
          else Object.assign(o, {state: "DONE"});
          out.orders.set(f[0], o);
        }
      } else if (r.k === "S" && r.event === "STATE") {
        out.cell[r.tokens[4].replace("lwfc_cell.", "")] = r;
      }
    }
    const sk = upper(superNs, ns);
    for (let i = 0; i < sk; i++) {
      const r = superLines[i], name = r.t[4], ev = r.t[3], p = out.procs.get(name) || {name};
      if (["SPAWN", "START"].includes(ev)) Object.assign(p, {pid: +r.t[5], state: ev === "START" ? "RUNNING" : "SPAWNED", stats: null});
      else if (ev === "READY") Object.assign(p, {pid: +r.t[5], state: "READY"});
      else if (ev === "DEATH") Object.assign(p, {state: "DEAD"});
      else if (ev === "OUT_OF_SERVICE") Object.assign(p, {state: "OUT_OF_SERVICE"});
      else if (ev === "EXIT") Object.assign(p, {state: "EXITED"});
      else if (ev === "END") Object.assign(p, {state: "ENDED"});
      else if (ev === "STOP" && r.t[1] !== "SUPER") Object.assign(p, {state: "STOPPING", stats: r});
      else if (ev === "STATS") Object.assign(p, {stats: r});
      if (ev !== "STOP" || r.t[1] !== "SUPER") p.last = r;
      if (name.startsWith("lwfc_") && !(ev === "STOP" && r.t[1] === "SUPER")) out.procs.set(name, p);
    }
    out.row = k - 1;
    let j = k - 1;
    while (j >= 0 && rows[j].k !== "J") j--;
    out.rowJ = j;
    out.snapshot = D.snapshots.filter(sn => sn.done_ns === null || sn.done_ns <= ns).at(-1);
    return out;
  }

  function permitText(st) {
    if (!st.motion) return "—";
    return st.motion + (st.end ? " → " + st.end : "") + " · " + st.reason + (st.task && st.task !== "NONE" ? " · " + st.task : "");
  }
  function render() {
    const i = sampleIndex(now);
    $("clock").textContent = host(now);
    if (document.activeElement !== seek || !seek.matches(":active")) seek.value = String(Math.round(now / 1e6));
    const key = i + ":" + upper(positions, now) + ":" + upper(superNs, now) + ":" + D.snapshots.filter(sn => sn.done_ns === null || sn.done_ns <= now).length;
    if (key === drawnKey) return;
    drawnKey = key;
    const st = stateAt(now);
    // vehicles
    const poses = {};
    for (const v of FLEET) {
      const p = poses[v.id] = vehicleAt(v.id, i), g = vehGlyph[v.id];
      g.g.setAttribute("transform", "translate(" + px(p.x) + " " + py(p.y) + ")");
      g.shape.setAttribute("transform", "rotate(" + (-p.yaw * 180 / Math.PI).toFixed(2) + ")");
      for (const k of ["x", "y", "yaw", "v"]) g.g.dataset[k] = String(p[k]);
      const c = vehCard[v.id];
      for (const k of ["x", "y", "yaw", "v"]) c.card.dataset[k] = String(p[k]);
      c.card.dataset.sample = String(p.t_ms);
      c.card.dataset.motion = p.motion; c.card.dataset.reason = p.reason; c.card.dataset.end = p.end === null ? "" : p.end;
      c.f.x.textContent = fixed(p.x, 2); c.f.y.textContent = fixed(p.y, 2); c.f.yaw.textContent = fixed(p.yaw, 3); c.f.v.textContent = fixed(p.v, 2);
      c.f.zone.textContent = p.zone; c.f.load.textContent = p.load; c.f.state.textContent = p.state;
      c.f.permit.replaceChildren(h("span", {class: "motion " + p.motion, text: p.motion}), " " + (p.end ? "→ " + p.end + " · " : "") + reason(p.reason) +
        (p.task && p.task !== "NONE" ? " · " + p.task : "") + " · lease " + (p.lease_ms === null ? "none" : fixed(p.lease_ms, 0) + " ms"));
      // corridor in force
      const nodesOf = p.motion === "GO" ? grants[String(p.version)] : null;
      if (nodesOf) {
        const at = nodesOf.indexOf(p.node);
        const rest = at >= 0 ? nodesOf.slice(at + 1) : nodesOf;
        const pts = [[p.x, p.y], ...rest.map(n => nodes[n])];
        vehPath[v.id].setAttribute("points", pts.map(q => px(q[0]) + "," + py(q[1])).join(" "));
        const e = nodes[p.end] || nodes[nodesOf.at(-1)];
        vehEnd[v.id].setAttribute("cx", px(e[0])); vehEnd[v.id].setAttribute("cy", py(e[1]));
        vehPath[v.id].style.display = vehEnd[v.id].style.display = "";
      } else vehPath[v.id].style.display = vehEnd[v.id].style.display = "none";
    }
    // closures
    closedLayer.replaceChildren(...[...st.closed].filter(e => edgeLine[e]).map(e => s("line", {x1: px(edgeLine[e][0][0]), y1: py(edgeLine[e][0][1]), x2: px(edgeLine[e][1][0]), y2: py(edgeLine[e][1][1]),
      stroke: "#ff8a78", "stroke-width": 6, opacity: .85, "data-closed": e})));
    // cells
    const qnxState = c => st.cell[c] ? st.cell[c].d.to : "UNKNOWN";
    for (const c of CELL_NAMES) {
      const p = cellAt(c, i), q = st.cell[c], f = cellCard[c].f, card = cellCard[c].card;
      card.style.setProperty("--sc", STATE_COLOR(qnxState(c)));
      card.dataset.sensor = p.sensor; card.dataset.pos = String(p.pos); card.dataset.cmd = p.cmd; card.dataset.qnx = qnxState(c);
      card.dataset.sample = String(i * D.plant.step_ms);
      f.state.textContent = qnxState(c);
      f.qnx.replaceChildren(q ? h("span", null, ["QNX: ", h("b", {text: q.d.from + " → " + q.d.to}), " (" + q.d.reason + ", command " + q.d.command + ") · " + q.tokens[4] + " " + q.pid + " · guest " + q.g + " ms"])
        : "QNX: no state reported yet");
      f.plant.replaceChildren("Plant: sensor ", h("b", {text: p.sensor}), " · position " + fixed(p.pos, 2) + " · command in force " + p.cmd +
        (p.lease_ms === null ? "" : " (lease " + fixed(p.lease_ms, 0) + " ms)") + (p.obstruction ? " · obstruction" : "") + (p.fault ? " · fault input" : "") +
        (c === "lift_w" ? " · raised " + p.raised_total : "") + (c === "conveyor_b" ? " · cases arrived " + p.arrived + ", taken " + p.consumed : ""));
    }
    const dp = cellAt("door_f", i), dq = qnxState("door_f"), [dx, dy] = door.xy_m, half = door.width_m / 2;
    doorParts.leaf.setAttribute("stroke", STATE_COLOR(dq));
    doorParts.leaf.setAttribute("x1", px(dx)); doorParts.leaf.setAttribute("x2", px(dx));
    doorParts.leaf.setAttribute("y1", py(dy - half)); doorParts.leaf.setAttribute("y2", py(dy - half + (1 - dp.pos) * door.width_m));
    doorParts.leaf.style.display = dp.pos >= 1 ? "none" : "";
    doorParts.label.setAttribute("x", px(dx)); doorParts.label.setAttribute("y", py(dy - half) + 40); doorParts.label.setAttribute("fill", STATE_COLOR(dq));
    doorParts.label.textContent = "door_f " + dq;
    for (const [parts, c] of [[liftParts, "lift_w"], [beltParts, "conveyor_b"]]) {
      parts.r.setAttribute("stroke", STATE_COLOR(qnxState(c)));
      parts.t.setAttribute("fill", STATE_COLOR(qnxState(c)));
      parts.name.textContent = c;
      parts.state.textContent = qnxState(c);
    }
    // ESTOP
    const banner = $("estopBanner");
    banner.hidden = !st.estop;
    $("mapWrap").classList.toggle("estopOn", Boolean(st.estop));
    if (st.estop) banner.textContent = "ESTOP in force: every vehicle permit is STOP. " + QNX_LABEL + ": " + st.estop.name + " " + st.estop.pid + ", guest " + st.estop.g + " ms.";
    // orders
    orderBody.replaceChildren(...[...st.orders.values()].map(o => h("tr", {"data-order": o.id}, [h("td", {class: "mono", text: o.id}), h("td", {text: o.from + " → " + o.to}),
      h("td", {text: o.load}), h("td", {class: "mono", text: o.veh}), h("td", {class: "st-" + o.state.split(" ")[0], text: o.state})])));
    if (!st.orders.size) orderBody.append(h("tr", null, [h("td", {colspan: 5, text: "No order yet."})]));
    // processes
    procBody.replaceChildren(...[...st.procs.values()].map(p => {
      const d = p.stats ? detail(p.stats.t[6]) : {};
      const figures = d.period_ms ? "period " + d.period_ms + " ms: p95 " + (d.p95_us / 1000).toFixed(2) + " ms, max " + (d.max_us / 1000).toFixed(2) + " ms, overruns " + d.overruns + " of " + d.ticks
        : d.rx !== undefined ? "rx " + d.rx + ", tx " + d.tx + ", dropped " + d.dropped + (d.to_traffic_p95_us ? ", MsgSend to lwfc_traffic p95 " + d.to_traffic_p95_us + " µs" : "")
        : d.reads !== undefined ? "reads " + d.reads + ", writes " + d.writes + ", lines accepted " + d.lines_accepted : "";
      const lastLine = p.last ? p.last.t[3] + " at guest " + p.last.t[2] + " ms" : "";
      return h("tr", {"data-proc": p.name}, [h("td", {class: "mono", text: p.name}), h("td", {text: p.pid ?? "—"}), h("td", {text: prio(p.name).replace("SCHED_", "")}),
        h("td", {class: "st-" + (p.state || ""), text: p.state || ""}), h("td", {text: [figures, lastLine].filter(Boolean).join(" · ")})]);
    }));
    $("procNote").textContent = "STATS lines arrive every 10 s; the table shows the last line each process printed before this plant time (host receipt of the line).";
    // feed
    if (st.row !== cur) {
      for (const r of rows) r.el.classList.remove("current");
      const lo = Math.min(cur, st.row), hi = Math.max(cur, st.row);
      for (let k = Math.max(0, lo); k <= hi && k < rows.length; k++) rows[k].el.classList.toggle("future", k > st.row);
      if (cur < 0) for (let k = 0; k < rows.length; k++) rows[k].el.classList.toggle("future", k > st.row);
      cur = st.row;
      if (cur >= 0) rows[cur].el.classList.add("current");
      scrollFeed(false);
    }
    if (st.rowJ !== curJ) { curJ = st.rowJ; showNow(curJ >= 0 ? rows[curJ] : null); }
    // terminal
    showTerminal(st.snapshot);
  }
  function showNow(r) {
    const box = $("now");
    if (!r) { box.replaceChildren(h("p", {class: "nowLabel", text: "Latest QNX decision"}), h("p", {class: "nowGloss", text: "No journal record yet at this plant time."})); box.dataset.i = ""; return; }
    box.dataset.i = String(r.i);
    box.replaceChildren(h("p", {class: "nowLabel", text: "Latest QNX decision · " + QNX_LABEL}),
      h("p", {class: "nowGloss", text: gloss(r)}), h("p", {class: "nowMeta", text: meta(r) + " · journal line " + r.line + ", incarnation " + r.inc}),
      h("p", {class: "nowMeta", text: window_(r)}), h("code", {text: r.text}));
  }
  function scrollFeed(force) {
    if (cur < 0) return;
    let k = cur;
    while (k > 0 && rows[k].el.classList.contains("hide")) k--;
    const el = rows[k].el;
    if (el.classList.contains("hide")) return;
    const top = el.offsetTop - feed.offsetTop, view = feed.clientHeight;
    if (force || top < feed.scrollTop || top > feed.scrollTop + view - el.offsetHeight) feed.scrollTop = Math.max(0, top - view * .55);
  }

  // Terminal
  let tab = "dev", pidinAll = false, shownSnap = null, shownTab = null;
  function showTerminal(snap) {
    if (snap === shownSnap && tab === shownTab) return;
    shownSnap = snap; shownTab = tab;
    const term = $("term"), out = $("termOut"), all = $("pidinAll");
    term.dataset.tab = tab;
    all.hidden = tab !== "pidin";
    if (tab === "slog2") {
      $("termHead").textContent = D.slog2.file + " · fetched from the guest after the shift; lines carry the guest's wall clock and are not placed on the plant timeline";
      $("termPrompt").textContent = "# slog2info, kept for the lwfc buffer sets of this run's pids";
      out.textContent = D.slog2.text;
      term.dataset.file = D.slog2.file;
      $("termNote").textContent = "";
      return;
    }
    if (tab === "info") {
      $("termHead").textContent = INFO.file + " · taken by the runner on the guest after deployment, before the shift started";
      $("termPrompt").textContent = "$ " + INFO.command;
      out.textContent = INFO.text;
      term.dataset.file = INFO.file;
      $("termNote").textContent = "The guest's processors, memory and boot time as QNX reports them; the VirtualBox configuration is not visible from inside the guest.";
      return;
    }
    const text = snap.text, split = text.indexOf("# --- pidin\n");
    term.dataset.file = snap.file;
    $("termHead").textContent = snap.file + (snap.done_ns === null ? " · taken before the shift started" : " · requested at " + host(snap.sent_ns) + ", returned at " + host(snap.done_ns) + " (host clock)");
    if (tab === "dev") {
      $("termPrompt").textContent = "$ " + D.snapshot_command.slice(0, D.snapshot_command.indexOf("; echo '# --- pidin'"));
      out.textContent = text.slice(0, split);
      $("termNote").textContent = "Read through the lwfc_statusd resource manager.";
    } else {
      $("termPrompt").textContent = "$ " + D.snapshot_command.slice(D.snapshot_command.indexOf("pidin"));
      const section = text.slice(split + "# --- pidin\n".length), lines = section.split("\n");
      const shown = pidinAll ? section : lines.filter((l, n) => n === 0 || /\blwfc_/.test(l)).join("\n") + "\n";
      out.textContent = shown;
      out.dataset.mode = pidinAll ? "all" : "lwfc";
      all.textContent = pidinAll ? "Show the lwfc lines only" : "Show all " + (lines.length - 1) + " lines";
      $("termNote").textContent = pidinAll ? "" : "Header and the lwfc process lines of this snapshot.";
    }
  }
  // Tabs: one tab stop (roving tabindex); arrows, Home and End move between them; the panel names its tab.
  if (!INFO) $("tab-info").remove();
  const TABS = [["tab-dev", "dev"], ["tab-pidin", "pidin"], ["tab-info", "info"], ["tab-slog2", "slog2"]].filter(([id]) => $(id));
  function selectTab(id, focus) {
    for (const [other, name] of TABS) {
      const b = $(other), on = other === id;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
      if (on) tab = name;
    }
    $("term").setAttribute("aria-labelledby", id);
    if (focus) $(id).focus();
    showTerminal(stateAt(now).snapshot);
  }
  TABS.forEach(([id], k) => {
    $(id).addEventListener("click", () => selectTab(id, false));
    $(id).addEventListener("keydown", e => {
      const to = {ArrowRight: (k + 1) % TABS.length, ArrowLeft: (k - 1 + TABS.length) % TABS.length, Home: 0, End: TABS.length - 1}[e.key];
      if (to === undefined || e.altKey || e.ctrlKey || e.metaKey) return;
      e.preventDefault();
      selectTab(TABS[to][0], true);
    });
  });
  $("pidinAll").addEventListener("click", () => { pidinAll = !pidinAll; shownSnap = null; showTerminal(stateAt(now).snapshot); });

  // ---- transport --------------------------------------------------------------------------------------------------
  function seekNs(ns) { if (!Number.isFinite(ns)) return; now = Math.max(0, Math.min(END_NS, Math.round(ns))); render(); }
  function play() {
    if (playing) return;
    if (now >= END_NS) seekNs(0);
    playing = true; last = 0;    $("play").textContent = "Pause"; $("play").setAttribute("aria-label", "Pause");
    requestAnimationFrame(frame);
  }
  function pause() { playing = false; $("play").textContent = "Play"; $("play").setAttribute("aria-label", "Play"); }
  function frame(t) {
    if (!playing) return;
    if (last) { now = Math.min(END_NS, now + Math.min(250, t - last) * rate * 1e6); }
    last = t;
    render();
    if (now >= END_NS) { pause(); return; }
    requestAnimationFrame(frame);
  }
  function writeHash() { try { history.replaceState(null, "", "#t=" + (now / 1e6).toFixed(1)); } catch (e) { /* file:// may refuse */ } }
  // Incidents: after each host-side fault, ESTOP or RESUME (an alert row of the runner or the plant), the first QNX-side
  // row that is itself an alert, else the first QNX-side row, before the next such host action. One press lands on the
  // QNX reaction with its host row just above it in the feed. The marks keep every alert (alerts).
  const incidents = [];
  rows.forEach((r, i) => {
    if (!r.alert || (r.k !== "H" && r.k !== "P")) return;
    let first = null, hit = null;
    for (let j = i + 1; j < rows.length && !hit; j++) {
      const q = rows[j];
      if ((q.k === "H" || q.k === "P") && q.alert) break;
      if (q.k !== "J" && q.k !== "S") continue;
      first = first || q;
      if (q.alert) hit = q;
    }
    const to = hit || first;
    if (to && !incidents.includes(to.pos)) incidents.push(to.pos);
  });
  incidents.sort((a, b) => a - b);
  $("play").addEventListener("click", () => playing ? (pause(), writeHash()) : play());
  $("nextAlert").addEventListener("click", () => { const k = upper(incidents, now); if (k < incidents.length) { pause(); seekNs(incidents[k]); writeHash(); } });
  $("prevAlert").addEventListener("click", () => { let k = upper(incidents, now) - 1; while (k >= 0 && incidents[k] >= now) k--; if (k >= 0) { pause(); seekNs(incidents[k]); writeHash(); } });
  seek.addEventListener("input", () => { seekNs(Number(seek.value) * 1e6); });
  seek.addEventListener("change", writeHash);
  $("rate").addEventListener("change", () => { rate = Number($("rate").value); });
  // Shortcuts: N and P anywhere but a text field or select; Space and the arrows only from the page itself, the map or
  // the transport bar, so a summary, link, tab, scroll region or the slider keeps its own keys.
  document.addEventListener("keydown", e => {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
    const t = e.target instanceof Element ? e.target : document.body;
    if (t.closest("select, textarea, input:not([type=range]), [contenteditable]")) return;
    if (e.key === "n" || e.key === "N") return void $("nextAlert").click();
    if (e.key === "p" || e.key === "P") return void $("prevAlert").click();
    if (!(t === document.body || t === document.documentElement || t.closest("#mapWrap, #transport"))) return;
    if (e.key === " " && !t.closest("button")) { e.preventDefault(); playing ? pause() : play(); }
    else if ((e.key === "ArrowRight" || e.key === "ArrowLeft") && t !== seek) { e.preventDefault(); seekNs(now + (e.key === "ArrowRight" ? 1 : -1) * (e.shiftKey ? 10e9 : 1e9)); }
  });

  window.factoryControl = {
    seekNs: ns => { pause(); seekNs(ns); }, seekMs: ms => { pause(); seekNs(ms * 1e6); }, play, pause,
    get now() { return now; }, get playing() { return playing; }, get rate() { return rate; }, endNs: END_NS, alerts: alerts.slice(),
    incidents: incidents.slice(), sampleIndex: () => sampleIndex(now), currentRow: () => cur, latestDecision: () => curJ, run: D.run.id, folder: D.run.folder,
  };
  if (matchMedia("(max-width: 760px)").matches) { $("whereBox").open = false; $("aboutBox").open = false; }
  // #t=<seconds> opens paused at that plant time; #incident opens paused at the first incident of whichever run this is.
  const hash = /^#t=(-?[0-9.]+)$/.exec(location.hash);
  if (hash) seekNs(Number(hash[1]) * 1e6);
  else if (location.hash === "#incident") seekNs(incidents.length ? incidents[0] : alerts.length ? alerts[0] : 0);
  else { seekNs(0); if (!matchMedia("(prefers-reduced-motion: reduce)").matches) play(); }
})();
