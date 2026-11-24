// One page for both vehicles. Each demonstration is the unmodified standalone page, started on demand
// in its own frame. The QNX results are drawn from receipts that the exporter read from the repository.
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const read = id => JSON.parse($(id).textContent);
  const manifest = read("hub-manifest"), results = read("hub-results-data");
  const VIEWS = {
    warehouse: {tab: "cargo", route: "cargo/warehouse", title: "Warehouse floor", loading: ""},
    drive: {tab: "cargo", route: "cargo/drive", title: "Cargo Rover · Drive", loading: "Opening the 3D transfer yard"},
    rack: {tab: "cargo", route: "cargo/loads", title: "Cargo Rover · Compare loads", loading: "Reading the matched cargo trials"},
    replay: {tab: "cargo", route: "cargo/qnx", title: "Cargo Rover · QNX replay", loading: "Loading the recorded QNX and Gazebo runs"},
    scoutqnx: {tab: "scout", route: "scout/qnx", title: "Scout · QNX replay", loading: "Loading the Gazebo runs commanded by QNX"},
    scout: {tab: "scout", route: "scout/floor", title: "Scout · Floor courses", loading: "Loading the recorded Gazebo floor courses"},
    results: {tab: "results", route: "qnx-results", title: "QNX results", loading: ""}
  };
  // A bare vehicle name opens the view that was last open on that tab.
  const ROUTES = {cargo: null, "cargo/warehouse": "warehouse", warehouse: "warehouse", "cargo/drive": "drive", drive: "drive", "cargo/qnx": "replay", "cargo/replay": "replay",
    "cargo/loads": "rack", qnx: "replay", replay: "replay", scout: null, "scout/qnx": "scoutqnx", "scout/floor": "scout", "scout/factory": "scout", "scout/host": "scout",
    "qnx-results": "results", results: "results", evidence: "results"};
  const LAST = {cargo: "warehouse", scout: "scoutqnx"};
  const INSTRUMENTS = {"cargo/platform":"platform", "cargo/floor-monitor":"floor"};
  const NATIVE_SECTIONS = {
    "guest-terminal": "Guest terminal", "native-apis": "Message passing and timers",
    "scout-service": "Service under load", "controller-loss": "Controller loss"
  };
  const SIBLINGS = Object.fromEntries(manifest.pages.map(page => [page.file, page.view]));
  // Presentation only: the page chrome that this bar replaces. Recorded data and scripts are untouched.
  const TRIM = {
    drive: "header .brand{display:none}@media(max-width:600px){body{grid-template-rows:42px minmax(0,1fr) 30px}header{display:flex;padding:0 8px;gap:6px}.simulation-tools{gap:5px}.top-actions button{padding:6px 4px}}",
    replay: "body>header{display:none}main{padding-top:16px}#scout{display:none}",
    rack: ".mast .brand{display:none}.mast-inner{justify-content:space-between}",
    scout: "body>header{display:none}main{padding-top:12px}@media(max-width:650px){main{padding-top:8px}}"
  };
  TRIM.scoutqnx = TRIM.scout;
  const frames = Object.fromEntries(manifest.pages.map(page => [page.view, $("frame-" + page.view)]));
  const ready = Object.fromEntries(Object.keys(VIEWS).map(view => [view, false]));
  const tabs = [...document.querySelectorAll("[data-tab]")], modes = [...document.querySelectorAll(".hub-modes [data-view]")];
  const DRIVE_KEYS = new Set(["KeyW", "KeyA", "KeyS", "KeyD", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Space", "KeyC", "KeyR"]);
  let current = null, switches = 0, byPointer = false, liftDesk, floorMonitor;

  const number = (value, digits = 0) => Number(value).toLocaleString("en-US", {minimumFractionDigits: digits, maximumFractionDigits: digits});
  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs || {})) {
      if (value === false || value == null) continue;
      if (key === "class") node.className = value; else if (key === "text") node.textContent = value;
      else if (key.startsWith("on")) node.addEventListener(key.slice(2), value); else node.setAttribute(key, value === true ? "" : value);
    }
    for (const child of children.flat(Infinity)) if (child != null && child !== false) node.append(child);
    return node;
  }

  function note(view) {
    const replay = manifest.replay, target = $("hub-note");
    const parts = {
      drive: [["model", "Practice model"], "You drive a browser model of the loaded rover. It is not a Gazebo or QNX measurement. Switch to ",
        el("b", {text: "QNX replay"}), " for the measured runs."],
      replay: [["qnx", "Measured"], "Two recorded Gazebo Sim 8 runs. A native ", el("b", {text: replay.guest}), " executable returned all ",
        el("b", {text: number(replay.replies)}), " speed and steering replies. The side view adds pitch and wheel lift."],
      rack: [["qnx", "Recorded replay"], "Choose a rack to compare the fixed and adaptive policies on the same turn and stop. Inspect the QNX commands or export the selected run pair."],
      scoutqnx: [["qnx", "Measured · QNX commands"], "Recorded Gazebo Sim 8 runs of the scout with guided hands: falls both ways and whole transfers, under ",
        el("b", {text: "Course"}), ". A native ", el("b", {text: replay.guest}), " process issued every wheel torque and lever reference: ",
        el("b", {text: number(results.balanced.falls.find(row => row.qnx).qnx.native_replies)}), " replies in a fall, ",
        el("b", {text: number(results.balanced.transfers.find(row => row.qnx).qnx.native_replies)}),
        " in a transfer, each equal to the host law. A fall has ", el("b", {text: "Watch balance"}), " and ", el("b", {text: "Watch fall"}), "."],
      scout: [["host", "Measured · host control"], "Recorded Gazebo Sim 8 drives of the scout without its hands, under host control: the factory survey, the cable and ramp, and two trolley crossings. ",
        el("b", {text: "QNX replay"}), " shows the scout with its hands, with QNX issuing the commands."]
    }[view];
    target.replaceChildren();
    if (!parts) return;
    const [[kind, label], ...rest] = parts;
    target.append(el("span", {class: "tag " + kind, text: label}), ...rest);
  }

  function decorate(view, html) {
    const head = html.indexOf("</head>");
    if (head < 0) throw Error("Embedded page has no head: " + view);
    let page = html.slice(0, head) + '<style id="hub-trim">' + TRIM[view] + "\n" + manifest.frame_theme_css + "</style>" + html.slice(head);
    if (view === "replay") {
      const body = page.lastIndexOf("</body>");
      page = page.slice(0, body) + "<script>" + read("hub-side-view") + "<\/script>" + page.slice(body);
    }
    return page;
  }

  function wire(view) {
    const frame = frames[view], doc = frame.contentDocument;
    doc.documentElement.dataset.hub = view;
    if (view === "scoutqnx") window.loadwiseScoutHeader(frame.contentWindow, results.scout_studio, manifest.scout_studio_css);
    // Links between the standalone pages become switches on this page. Everything else opens beside it.
    doc.addEventListener("click", event => {
      const link = event.target.closest?.("a[href]");
      if (!link || link.hasAttribute("download")) return;
      const raw = link.getAttribute("href");
      if (!raw || raw.startsWith("#") || /^(blob|data|javascript):/i.test(raw)) return;
      event.preventDefault();
      const sibling = SIBLINGS[raw.split(/[?#]/)[0].split("/").pop()];
      if (sibling) show(sibling);
      else window.open(new URL(raw, location.href).href, "_blank", "noopener");
    }, true);
  }

  function suspend(view) {
    if (!ready[view] || !frames[view]) return;
    const win = frames[view].contentWindow, doc = frames[view].contentDocument;
    try {
      if (view === "drive") win.dispatchEvent(new win.Event("blur"));
      else if (view === "rack") win.rackReplay?.pause();
      else if (view === "replay" && win.simDesk?.state().playing) doc.getElementById("play").click();
      else if (VIEWS[view].tab === "scout" && doc.body.dataset.status === "running") win.scoutFloorRecording?.request("pause", "POST", {});
    } catch (error) { console.warn("Could not pause " + view, error); }
  }

  function open(view) {
    const frame = frames[view], loading = $("hub-loading");
    if (ready[view] || frame.dataset.loading) return;
    frame.dataset.loading = "1";
    loading.hidden = false;
    frame.addEventListener("load", () => {
      delete frame.dataset.loading;
      ready[view] = true;
      wire(view);
      if (current === view) { loading.hidden = true; focus(view); }
    }, {once: true});
    // Let the bar and the loading line paint before a large recording is parsed. A timer, not an
    // animation frame, so a page opened in a background tab still starts.
    setTimeout(() => { frame.srcdoc = decorate(view, read("hub-page-" + view)); }, 30);
  }

  function focus(view) {
    // A mouse switch hands the keyboard to the yard. A keyboard switch keeps focus on the bar.
    if (view === "drive" && byPointer) try { frames.drive.contentWindow.focus(); } catch { /* The first click inside does the same. */ }
  }

  function show(view, options = {}) {
    if (!VIEWS[view]) view = "drive";
    if (view === current) return;
    const previous = current, info = VIEWS[view];
    byPointer = Boolean(options.pointer);
    if (previous) suspend(previous);
    if (previous === "warehouse") {
      $("warehouse-panel").querySelector(".wh-movie")?.pause();
      liftDesk?.close();
      floorMonitor?.close();
    }
    if (previous === "results") $("turn-film")?.pause();
    current = view;
    if (Object.hasOwn(LAST, info.tab)) LAST[info.tab] = view;
    if (previous) switches++;
    document.body.dataset.view = view;
    document.body.dataset.vehicle = info.tab;
    for (const tab of tabs) {
      const selected = tab.dataset.tab === info.tab;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
    }
    $("hub-stage").setAttribute("aria-labelledby", "tab-" + info.tab);
    for (const button of modes) button.setAttribute("aria-pressed", String(button.dataset.view === view));
    for (const tab of Object.keys(LAST)) $("hub-modes-" + tab).hidden = tab !== info.tab;
    for (const [name, frame] of Object.entries(frames)) frame.hidden = name !== view;
    $("panel-results").hidden = view !== "results";
    $("warehouse-panel").hidden = view !== "warehouse";
    $("hub-loading-text").textContent = info.loading;
    $("hub-loading").hidden = view === "results" || view === "warehouse" || ready[view];
    note(view);
    document.title = info.title + " · LoadWise Rover";
    if (view === "results") renderResults();
    else if (view === "warehouse") {
      if (!ready.warehouse) {
        liftDesk = window.loadwiseLiftDesk(results.lift, show);
        floorMonitor = window.loadwiseFloorMonitor?.(results.lift.platform);
        window.loadwiseWarehouse($("warehouse-panel"), results.warehouse, results.warehouse.movie, show, results.platform.guest, openInstrument);
      }
      ready.warehouse = true;
    }
    else { open(view); if (ready[view]) focus(view); }
    // A file:// page may not rewrite its own address, so the first view keeps the address it was opened with.
    if (!options.fromHash && previous && location.hash.slice(1) !== info.route) location.hash = info.route;
  }

  function resolve() {
    const key = decodeURIComponent(location.hash.slice(1)).toLowerCase().replace(/\/+$/, "");
    if (!key) return "warehouse";
    if (Object.hasOwn(INSTRUMENTS,key)) return "warehouse";
    if (nativeSection()) return "results";
    return Object.hasOwn(ROUTES, key) ? ROUTES[key] || LAST[key] : null;
  }
  function openInstrument(which) {
    const route = which === "floor" ? "cargo/floor-monitor" : "cargo/platform";
    if(location.hash.slice(1) === route) openLocation(); else location.hash=route;
  }

  function nativeSection() {
    const key = location.hash.slice(1).toLowerCase().split("/");
    return key.length === 2 && key[0] === "qnx-results" && Object.hasOwn(NATIVE_SECTIONS, key[1]) ? key[1] : null;
  }

  function openLocation() {
    const view = resolve();
    if (!view) return;
    show(view, {fromHash: true});
    if(view === "warehouse") {
      const name = INSTRUMENTS[location.hash.slice(1).toLowerCase()];
      if(name !== "platform") liftDesk?.close();
      if(name !== "floor") floorMonitor?.close();
      if(name === "platform") liftDesk.open();
      if(name === "floor") floorMonitor?.open();
    }
    const heading = $(nativeSection());
    if (heading) {
      heading.focus({preventScroll: true});
      heading.scrollIntoView({block: "start"});
    }
  }

  // ---- QNX results ---------------------------------------------------------------------------
  const source = record => el("p", {class: "source"}, "Record · ", el("a", {href: "../" + record.path, target: "_blank", rel: "noopener", text: record.path}),
    " · SHA-256 " + record.sha256.slice(0, 16) + "…");
  const seconds = value => number(value, 2) + " s";
  function terminal(commands) {
    const pre = el("pre", {class: "term", tabindex: "0", "aria-label": "Captured QNX guest terminal output"});
    for (const item of commands) {
      pre.append(el("span", {class: "lbl", text: "# " + item.label + "\n"}), el("span", {class: "cmd", text: "$ " + item.command + "\n"}),
        document.createTextNode(item.output.replace(/\s+$/, "") + "\n"),
        el("span", {class: item.exit_code === 0 ? "ok" : "", text: "exit " + item.exit_code + "\n\n"}));
    }
    return pre;
  }
  // Commands and their output as quoted from a raw guest record. No exit status was recorded per command.
  function shell(items, label) {
    const pre = el("pre", {class: "term", tabindex: "0", "aria-label": label});
    for (const item of items) {
      pre.append(el("span", {class: "lbl", text: "# " + item.label + "\n"}), el("span", {class: "cmd", text: "$ " + item.command + "\n"}),
        document.createTextNode(item.output.replace(/\s+$/, "") + "\n\n"));
    }
    return pre;
  }
  function table(head, rows, numeric = []) {
    return el("div", {class: "scroll"}, el("table", {},
      el("thead", {}, el("tr", {}, head.map((name, i) => el("th", {scope: "col", class: numeric.includes(i) ? "num" : null, text: name})))),
      el("tbody", {}, rows.map(row => el("tr", {}, row.map((cell, i) => {
        const attrs = {class: numeric.includes(i) ? "num" : null};
        return cell instanceof Node ? el(i ? "td" : "th", {...attrs, scope: i ? null : "row"}, cell) : el(i ? "td" : "th", {...attrs, scope: i ? null : "row", text: cell});
      }))))));
  }
  function outcome(run) {
    if (!run) return "—";
    const text = run.outcome === "docked" ? "Docked " + seconds(run.terminal_sim_s) : run.outcome === "rollover"
      ? "Rollover " + seconds(run.terminal_sim_s) + " · " + number(run.roll_deg, 1) + "°" : run.outcome + " " + seconds(run.terminal_sim_s);
    return el("span", {class: run.outcome === "docked" ? "docked" : "rolled", text});
  }

  function lossInspector(run) {
    const o = run.outcome, cmd = run.example;
    const held = run.threads.receiver.receiver_stopped, active = run.threads.governor.receiver_stopped;
    const chart = el("div", {class: "loss-chart", tabindex: "0", role: "region", "aria-label": "Recorded physics and QNX thread timeline"},
      el("img", {src: run.timeline, alt: "The rover was slowing before SIGTERM and continued slowing after host expiry. The governor accumulated CPU time while its receiver was held before the drive."}));
    const zoom = el("button", {type: "button", class: "loss-zoom", "aria-pressed": "false", text: "Enlarge chart", onclick: () => {
      const enlarged = chart.classList.toggle("enlarged");
      zoom.setAttribute("aria-pressed", String(enlarged));
      zoom.textContent = enlarged ? "Fit chart" : "Enlarge chart";
      if (!enlarged) chart.scrollLeft = 0;
    }});
    const measure = (label, value) => el("div", {}, el("dt", {text: label}), el("dd", {text: value}));
    return el("section", {class: "card loss-inspector", "data-run": run.run_id},
      el("h2", {id: "controller-loss", tabindex: "-1", text: "Controller loss on the curved route"}),
      el("p", {class: "loss-run", text: "RECORDED QNX " + run.guest.release + " · " + run.guest.processor + " · " + run.run_id}),
      el("p", {class: "loss-lede", text: "The rover was already slowing for the turn when the host requested termination of the native governor. Its command lease expired, the host took over braking, and the rover stopped short of delivery."}),
      el("dl", {class: "loss-measures"},
        measure("Speed at SIGTERM request", number(o.kill_mps, 5) + " m/s"),
        measure("Host takeover after request", number(o.expiry_after_stop_request_host_ms, 1) + " ms"),
        measure("Last measured speed", number(o.terminal_mps, 6) + " m/s")),
      el("figure", {class: "loss-figure"}, chart, el("figcaption", {},
        el("span", {text: "Gazebo simulation time at left. QNX guest monotonic time at right. Host takeover timing uses the host clock."}), zoom)),
      el("details", {class: "loss-detail"}, el("summary", {text: "Inspect the native decision and thread samples"}),
        el("h3", {text: "Before motion · receiver held"}), el("p", {text: "A " + run.observer_policy +
          " guest observer sampled the receiver as STOPPED " + held.state_samples.STOPPED + " times. The receiver consumed " +
          number(held.tid_cpu_ms, 4) + " ms of thread CPU while the governor accumulated " + number(active.tid_cpu_ms, 4) +
          " ms over " + number(active.guest_wall_ms, 1) + " ms on the guest clock."}),
        el("h3", {text: "On the route · positive target before termination"}), el("p", {text: "At " + seconds(cmd.time_s) +
          " simulation time, state #" + cmd.source_seq + " requested " + number(cmd.originating_nominal_mps, 3) +
          " m/s. QNX command #" + cmd.command_seq + " approved " + number(cmd.target_mps, 3) + " m/s (" + cmd.reason +
          "). The host applied " + number(cmd.force_n, 2) + " N with " + number(cmd.lease_remaining_ms, 1) +
          " ms remaining on the lease. " + run.applied_positive_records + " positive-target trace samples match their state and command packets."}),
        run.records.map(source)));
  }

  function renderResults() {
    if (ready.results) return;
    ready.results = true;
    const r = results, p = r.platform, s = r.suite, m = r.missions, c = r.chicane, loss = r.producer_loss, freeze = r.freeze, b = r.build, sc = r.scout, arm = r.arm, bal = r.balanced;
    const sv = r.service, at = name => "line " + sv.sites[name].line;
    // Below one second in milliseconds, above it in seconds. pidin appends the scheduling policy to a priority: 8r is 8, round robin.
    const ms = (ns, digits = 2) => ns >= 1e9 ? number(ns / 1e9, 2) + " s" : number(ns / 1e6, digits) + " ms";
    const priorities = row => [...new Set(row.observer_priority.map(value => value.replace(/[a-z]$/, "")))].join(", ");
    const condition = name => sv.rows.find(row => row.name === name);
    const equalReplies = row => row.answered_all ? number(row.replies[0]) + " in each of " + row.runs + " runs"
      : row.replies.map(count => number(count)).join(", ") + ", then the fail-safe";
    const alsoMeasured = row => row.status_reads ? number(row.status_reads.total) + " status reads, " + row.status_reads.torn + " torn" +
        (row.status_reads.failed_opens ? ", " + number(row.status_reads.failed_opens) + " opens refused while the device was absent" : "") +
        " · server at priority " + priorities(row)
      : row.fail_safe ? "ETIMEDOUT after " + row.fail_safe.map(item => item.elapsed_ms).join(", ") + " ms · zero wheel torque"
      : row.spin ? "Releases waited up to " + number(Math.max(...row.spin.longest_wake_late_during_load_ms) / 1000, 2) + " s for the spin to end"
      : "Wake-up after the release, median " + ms(row.wake_p50_ns);
    const policy = row => (row.mode === "lever" ? "Levers" : "Wheels only") + ", " + row.step_ms + " ms";
    const recovery = row => row.upright_hold_s === null ? "Settled " + seconds(row.settled_s) + ", stayed down"
      : "Settled " + seconds(row.settled_s) + ", catch " + seconds(row.wheel_catch_s) + ", upright " + seconds(row.upright_hold_s);
    const specimen = row => row.specimen_first_floor_contact_s === null ? "Held at the end" : "Floor contact at " + number(row.specimen_first_floor_contact_s, 3) + " s";
    const lines = name => sc.call_sites[name].join(", ");
    // The scout with guided hands: one row per fall, response and solver step.
    const allOf = (count, runs, yes, no) => count === runs ? yes + " in all " + runs : count === 0 ? no + " in all " + runs : yes + " in " + count + " of " + runs;
    const armCase = row => (row.fall === "back" ? "Backward" : "Forward") + ", " + (row.response === "lever" ? "levers" : "wheels only");
    const armHost = row => allOf(row.host_righted, row.host_runs, "Upright", "Stayed down") + " · " + allOf(row.host_held, row.host_runs, "specimen held", "specimen lost");
    const armQnx = row => !row.qnx ? "Not run on QNX at this step" : (row.qnx.recovered ? "Upright " + seconds(row.qnx.upright_hold_s) : "Stayed down") + " · " +
      (row.qnx.held_at_end ? "specimen held" : row.qnx.specimen_first_floor_contact_s === null ? "specimen not held"
        : "specimen on the floor at " + number(row.qnx.specimen_first_floor_contact_s, 3) + " s");
    // The balanced scout: one row per specimen and solver step of the transfer.
    const both = (count, runs, yes, no) => runs === 2 && count === 2 ? yes + " in both runs" : runs === 2 && count === 0 ? no + " in both runs" : allOf(count, runs, yes, no);
    const placeHost = row => both(row.host_through_door, row.host_runs, "Through the doorway", "Not through the doorway") + " · " +
      (row.host_deposited === row.host_runs ? "placed on the receiver, " + span(row.host_past_centre_mm, 1) + " mm past its centre"
        : row.host_deposited === 0 ? "released " + span(row.host_past_centre_mm, 1) + " mm past the centre, on the " + row.host_rests_on.join(" or ")
        : "placed on the receiver in " + row.host_deposited + " of " + row.host_runs);
    const fallHost = row => (row.host_righted ? "Upright " + seconds(row.host_upright_s[0]) : "Stayed down") + " · " + (row.host_held ? "specimen held" : "specimen lost");
    const placeQnx = row => !row.qnx ? "Not run on QNX at this step" : row.qnx.deposited
      ? "Placed on the receiver, " + number(row.qnx.specimen_past_receiver_centre_m * 1000, 1) + " mm past its centre"
      : "Released " + number(row.qnx.specimen_past_receiver_centre_m * 1000, 1) + " mm past the centre, on the " + row.qnx.specimen_rests_on;
    const heavy = bal.transfers.filter(row => row.mass_g === 8 && row.qnx).map(row => row.qnx.specimen_past_receiver_centre_m * 1000);
    const span = (pair, digits) => number(pair[0], digits) === number(pair[1], digits) ? number(pair[0], digits) : number(pair[0], digits) + " to " + number(pair[1], digits);
    const panel = $("panel-results"), site = name => r.apis.flatMap(group => group.calls).find(call => call.name === name).where.split(":")[1];
    // The hackathon asks entrants to point at the files, functions and output that show the QNX connection.
    const verify = [
      ["QNX-specific source and APIs", [el("code", {text: r.api_sources[0].path}), " · MsgSend line " + site("MsgSend") + ", MsgReceive " + site("MsgReceive") +
        ", TimerTimeout " + site("TimerTimeout") + ", timer_create " + site("timer_create") + ", sched_setscheduler " + site("sched_setscheduler")]],
      ["Toolchain and build files", [el("code", {text: "runtime/build.py --qnx-target gcc_ntox86_64"}), " · recorded q++ / GCC " + p.compiler_version + " log in ", el("code", {text: b.records[2].path})]],
      ["System image", ["x86_64 guest generated with ", el("code", {text: "mkqnximage --type=vbox"}), " · ", el("code", {text: b.records[0].path})]],
      ["Running on QNX " + p.guest.release, ["Guest terminal capture, " + number(s.checks_total) + " native checks and " + number(c.replies) + " replayed replies on this page"]],
      ["Two-wheel scout", [el("code", {text: sc.source}), " · MsgSend line " + lines("MsgSend") + ", MsgReceive " + lines("MsgReceive") + ", TimerTimeout " +
        lines("TimerTimeout") + " · ", el("code", {text: sc.records[0].path})]],
      ["Scout with guided hands", [el("code", {text: arm.source}), " · ", el("code", {text: "runtime/scout_arm_qnx.py"}), " · ", el("code", {text: arm.records[0].path})]],
      ["Balanced scout, whole transfer", [el("code", {text: bal.source}), " · ", el("code", {text: "runtime/scout_balanced_qnx.py"}), " · ", el("code", {text: bal.records[0].path})]],
      ["Status device, log and timer", [el("code", {text: sv.sites.resmgr_attach.file}), " · resmgr_attach " + at("resmgr_attach") + ", io_devctl " + at("io_devctl") + " · ",
        el("code", {text: sv.sites.shm_open.file}), " · slog2_register " + at("slog2_register") + ", timer_settime " + at("timer_settime") + " · ", el("code", {text: sv.records[0].path})]]
    ];
    const tiles = [
      [p.guest.system + " " + p.guest.release, "Guest operating system, " + p.guest.processor, "uname on the running target"],
      [number(s.checks_total), "Native checks passed on the guest", s.checks_breakdown.join(" + ")],
      [m.governed_docked + " / " + m.governed_planned, "QNX-governed missions docked", "Three loads · three blocks · Gazebo"],
      [number(c.replies), "Exact QNX replies in the chicane replay", number(c.early.replies) + " early + " + number(c.late.replies) + " late"],
      [number(sc.total_replies + arm.total_replies + bal.total_replies), "Scout wheel and lever commands issued on QNX",
        (sc.rows.length + arm.runs.qnx_runs + bal.runs.qnx_runs) + " trials · equal to the host law bit for bit"],
      [number(sv.status_reads.total), "Status reads answered beside the control path", sv.runs + " registered runs · no decision changed"],
      [number(s.reply_timeout_ms) + " ms", "Reply-blocked client returned ETIMEDOUT", "Neutrino TimerTimeout"],
      [number(loss.expiry_after_stop_request_ms, 1) + " ms", "Host brake after the governor was killed", "Rover stopped upright at " + seconds(loss.stop_s)]
    ];
    panel.append(
      el("header", {class: "evidence-opening"},
        el("div", {class: "evidence-intro"},
          el("p", {class: "kicker", text: "Target recordings  /  QNX " + p.guest.release + "  /  " + p.guest.processor}),
          el("h1", {text: "What ran on QNX"}),
          el("p", {class: "lede", text: "The cargo rover’s motion governor and the scout’s balance governor ran on the guest. Follow a decision from the kernel to the wheels."}),
          el("nav", {class: "native-sections", "aria-label": "Native execution evidence"}, Object.entries(NATIVE_SECTIONS).map(([id,label]) =>
            el("a", {href: "#qnx-results/" + id, text: label}))),
          el("button", {type: "button", class: "evidence-link", text: "Inspect GPU steering and QNX approval →",
            onclick: () => $("gpu-turn").scrollIntoView({block: "start"})})),
        el("button", {type: "button", class: "evidence-film", "aria-label": "Watch the loaded turn and inspect its QNX command",
          onclick: () => $("isaac-trials").scrollIntoView({block: "start"})},
          el("span", {class: "film-pair"}, r.isaac.photos.map(photo => el("span", {class: "film-frame"},
            el("img", {src: photo.data, alt: photo.policy + " rover during the recorded turn"}),
            el("span", {text: photo.policy})))),
          el("span", {class: "film-caption"}, "Compare the recorded turn", el("span", {"aria-hidden": "true", text: "↗"})))),
      el("ul", {class: "tiles"}, tiles.map(([value, label, detail]) => el("li", {}, el("strong", {text: value}), el("span", {text: label}), el("small", {text: detail})))),
      el("section", {class: "card verify"}, el("h2", {text: "Where to verify it"}),
        el("dl", {class: "facts"}, verify.map(([name, where]) => [el("dt", {text: name}), el("dd", {}, where)]))),

      el("div", {class: "pair"},
        el("section", {class: "card"}, el("h2", {id: "guest-terminal", tabindex: "-1", text: "Guest terminal"}),
          el("p", {class: "why", text: r.terminal.capture + ". Captured " + r.terminal.started_utc.replace("T", " ").replace("+00:00", " UTC") + "."}),
          terminal(r.terminal.commands), source(r.terminal.record)),
        el("section", {class: "card"}, el("h2", {text: "Toolchain and target"}),
          el("p", {class: "why", text: "Measured by the preflight on the development host before the native proof."}),
          el("dl", {class: "facts"},
            el("dt", {text: "Target"}), el("dd", {text: p.guest.system + " " + p.guest.release + " · " + p.guest.machine + " · " + p.guest.processor}),
            el("dt", {text: "Compiler"}), el("dd", {text: "q++ / GCC " + p.compiler_version + " from the QNX SDP"}),
            el("dt", {text: "SDP targets"}), el("dd", {text: p.targets.join(", ")}),
            el("dt", {text: "Software Center"}), el("dd", {text: p.software_center_version}),
            el("dt", {text: "Virtual machine"}), el("dd", {text: "VirtualBox " + p.virtualbox_version + " · " + p.profile}),
            el("dt", {text: "Host"}), el("dd", {text: p.host_os + " " + p.host_arch}),
            el("dt", {text: "Build revision"}), el("dd", {}, el("code", {text: s.build_revision.slice(0, 12)}))),
          source(p.record),
          el("h2", {text: "Governor process on the guest", style: "margin-top:16px"}),
          el("p", {class: "why", text: "pidin on the running route governor: one thread blocked in RECEIVE and a monotonic " + number(loss.timer_period_us / 1000) + " ms pulse timer."}),
          el("pre", {class: "term raw", tabindex: "0", "aria-label": "pidin output for the governor and receiver processes", text: loss.pidin.trim()}), source(loss.native_record))),

      el("section", {class: "card"}, el("h2", {id: "native-apis", tabindex: "-1", text: "QNX-specific code a reviewer can open"}),
        el("p", {class: "why", text: "Two native processes exchange validated state by synchronous Neutrino message passing. A monotonic timer pulse wakes the governor and every blocking call is bounded. Counts are code lines in the sources that were built for the guest."}),
        table(["QNX service", "Calls and flags in the source", "First call site"], r.apis.map(group => [group.title,
          group.calls.map(call => call.name + " ×" + call.count).join(" · "), el("code", {text: group.calls[0].where})])),
        el("p", {class: "source", text: "Sources · " + r.api_sources.map(item => item.path + " " + item.sha256.slice(0, 12) + "…").join(" · ")})),

      el("section", {class: "card"}, el("h2", {text: "Build and run on QNX 8.0"}),
        el("p", {class: "why", text: "QNX version: QNX OS " + p.guest.release + ", built with the QNX SDP 8.0. Target: an " + p.guest.processor + " VirtualBox guest generated by mkqnximage. Toolchain: q++ / GCC " + p.compiler_version + " with the gcc_ntox86_64 target."}),
        el("pre", {class: "term raw", tabindex: "0", "aria-label": "Documented QNX image and build commands with the recorded compiler invocations"},
          el("span", {class: "lbl", text: "# Generate and boot the guest image · docs/QNX_VM_WINDOWS.md\n"}), el("span", {class: "cmd", text: b.image_command + "\n"}),
          el("span", {class: "lbl", text: "# Cross-build the native executables · docs/QNX_RUNTIME.md\n"}), el("span", {class: "cmd", text: b.compile_command + "\n"}),
          el("span", {class: "lbl", text: "# Recorded compiler invocations for the two governor daemons\n"}), document.createTextNode(b.invocations.join("\n") + "\n")),
        b.records.map(source)),

      el("section", {class: "card"}, el("h2", {text: "Native suite on the guest"}),
        el("p", {class: "why", text: "Run " + s.run_id + " · status " + s.status + " · " + s.steps + " recorded steps. Each executable was uploaded, read back and matched by SHA-256 before it ran."}),
        table(["Step", "Command on the guest", "Captured output"], s.items.map(item => [item.label, el("code", {text: item.command}), el("code", {text: item.stdout})])),
        el("h2", {text: "Closed loop with a finite plant", style: "margin-top:16px"}),
        el("p", {class: "why", text: "Docking: " + s.dock.passed + " of " + s.dock.total + " checks, final clearance " + number(s.dock.final_clearance_m, 3) + " m. Fault handling: " + s.faults.passed + " of " + s.faults.total + " checks."}),
        el("ul", {class: "checks"}, [...s.dock.names, ...s.faults.names].map(name => el("li", {text: name}))),
        source(s.record)),

      el("section", {class: "card"}, el("h2", {text: "QNX in the loop with Gazebo"}),
        el("p", {class: "why", text: "The same 30 kg box in three rack positions. QNX issued the final speed, curvature and acceleration. Gazebo Sim 8 / DART measured the motion with a " + number(m.step_s * 1000) + " ms physics step. Times are simulated seconds. Block 1 is shown."}),
        table(["30 kg cargo", "Fixed conservative", "Adaptive", "Nominal ablation"],
          m.table.map(row => [row.label, outcome(row.conservative), outcome(row.adaptive), outcome(row.nominal)])),
        el("p", {class: "why", style: "margin-top:10px", text: "Across three blocks both governed policies docked " + m.governed_docked + " of " + m.governed_planned + " missions. Median paired time saved by adaptation: " +
          m.paired.map(item => item.label.toLowerCase() + " " + number(-item.median_s, 2) + " s").join(", ") + ". The nominal ablation rolled both raised loads."}),
        el("button", {type: "button", class: "go", text: "Compare the recorded rack trials →", onclick: () => show("rack", {user: true})}),
        source(m.record)),

      window.loadwiseGpuTurn(r.gpu_turn),
      el("section", {class: "card", id: "isaac-trials"}, el("h2", {text: "The native governor in Isaac Sim"}),
        el("p", {class: "why", text: "These straight-line trials used the raised, offset rack. QNX approved motion while PhysX advanced on the Windows host CPU. Two trials terminated the QNX process in motion and continued stepping until the host brake stopped the rover."}),
        table(["Native run", "Physics step", "Native command samples", "Host fallback samples", "Sim / wall rate", "Outcome"],
          r.isaac.rows.map(row => [row.id, number(row.step_ms) + " ms", number(row.native_samples), number(row.host_samples), number(row.rtf, 2) + "×",
            row.fault ? "Host brake, stopped" : number(row.displacement, 3) + " m traveled"]), [1, 2, 3, 4]),
        r.isaac.rows.map(row => source(row.record)),
        el("h3", {text: "Recorded replay · same instant in a loaded turn"}),
        el("p", {class: "why", text: "These RTX images replay two earlier Gazebo trajectories from the same camera. The load and route match. The nominal rover crossed the rollover threshold; the adaptive rover went on to dock."}),
        el("div", {class: "pose-pair"}, r.isaac.photos.map(photo => el("figure", {},
          el("img", {src: photo.data, alt: photo.policy + " four-wheel rover during the turn", loading: "lazy"}),
          el("figcaption", {},
            el("strong", {text: photo.policy + " · QNX command #" + photo.decision.sequence + " · " + photo.decision.reason}),
            el("span", {text: "Requested " + number(photo.decision.requested_speed_mps, 2) + " m/s · approved " +
              number(photo.decision.approved_speed_mps, 2) + " m/s · measured " + number(photo.decision.observed_speed_mps, 2) + " m/s"}),
            el("small", {text: number(photo.sim_s, 2) + " simulation s · state #" + photo.decision.source_seq + " · " + photo.id}))))),
        el("video", {id: "turn-film", controls: true, playsinline: true, preload: "metadata", poster: r.isaac.photos[0].data,
          src: r.isaac.film, "aria-label": "12-second recorded QNX turn comparison with speed approvals and playback-rate labels"}),
        el("p", {class: "source", text: "Recorded in Gazebo · rendered in Isaac Sim · 1080p · silent"}),
        source(r.isaac.render)),

      el("section", {class: "card", id: "scout-balanced"}, el("h2", {text: "The whole transfer on QNX commands, with a balanced scout"}),
        el("p", {class: "why", text: bal.why + " Two steel weights inside the shell now balance the column. " + bal.runs.runs +
          " runs on that scout were registered before the first of them: the transfer with specimens of 2, 4 and 8 g, the loaded falls again, and " +
          bal.runs.qnx_runs + " runs with QNX issuing every wheel torque and lever reference."}),
        table(["Specimen", "Solver step", "Host control, two runs", "QNX commands", "QNX replies equal to the host law"],
          bal.transfers.map(row => [row.mass_g + " g", number(row.step_ms, row.step_ms < 1 ? 1 : 0) + " ms", placeHost(row), placeQnx(row),
            row.qnx ? number(row.qnx.native_replies) + " of " + number(row.qnx.native_replies) : "—"]), [4]),
        el("h2", {text: "The falls again, on the balanced scout", style: "margin-top:16px"}),
        table(["Fall and response", "Solver step", "Host control, one run", "QNX commands", "QNX replies equal to the host law"],
          bal.falls.map(row => [armCase(row), number(row.step_ms, row.step_ms < 1 ? 1 : 0) + " ms", fallHost(row), armQnx(row),
            row.qnx ? number(row.qnx.native_replies) + " of " + number(row.qnx.native_replies) : "—"]), [4]),
        el("h2", {text: "What was expected before the runs", style: "margin-top:16px"}),
        table(["Registered expectation", "Result"], bal.expectations.map(item => [item.statement, item.met ? "Met" : "Not met by " + item.not_met_by.join(", ")])),
        el("dl", {class: "facts", style: "margin-top:12px"},
          el("dt", {text: "Without the weights"}), el("dd", {text: "A pilot of the transfer, which is not a result. " + bal.pilot_without_weights.split(". ").slice(1).join(". ")}),
          el("dt", {text: "Balance weights"}), el("dd", {text: "Two steel bars of " + bal.balance.balance_weight_size_mm.map(v => number(v, 1)).join(" × ") + " mm and " +
            number(bal.balance.balance_weight_g, 2) + " g each, inside the shell: one high on the left, one low on the right. They leave the centre of mass where it is and bring the sums of x·y dm and y·z dm of the scout from " +
            number(bal.balance.product_moments_before_g_mm2.xy) + " and " + number(bal.balance.product_moments_before_g_mm2.yz) + " g·mm² to zero, so pitching no longer turns the scout. It weighs " +
            number(bal.balance.total_mass_g, 1) + " g against " + number(bal.balance.guided_total_mass_g, 1) + " g."}),
          el("dt", {text: "Heading"}), el("dd", {text: "The scout has no heading control: both wheels get the same torque. At solver steps of 1 and 0.5 ms it turned " +
            number(bal.largest_turn_at_fine_steps_deg, 3) + "° at most over a whole transfer. At 2 ms the grasp is rougher and it turned up to " + number(bal.largest_turn_at_2ms_deg, 1) + "°."}),
          el("dt", {text: "The 8 g specimen"}), el("dd", {text: "The balance law does not know the load. With 8 g the scout stands further forward and lets go " +
            span([Math.min(...heavy), Math.max(...heavy)], 1) + " mm past the centre of the receiving support, beyond its edge. The earlier hands did the same."}),
          el("dt", {text: "Lift predicate"}), el("dd", {text: "The registered lift predicate asks for 14 mm of rise from 5.70 s on. At 1 and 0.5 ms the pickup pedestal holds the hands until later, so it is not met. The specimen is lifted, carried and placed all the same."}),
          el("dt", {text: "All four predicates"}), el("dd", {text: "Of " + bal.predicates.runs + " transfers, " + bal.predicates.passage +
            " meet the registered passage predicate, " + bal.predicates.deposit + " the deposit, " + bal.predicates.rest + " the rest and " + bal.predicates.lift +
            " the lift predicate. " + (bal.predicates.all_four ? bal.predicates.all_four + " meet" : "None meets") + " all four at once."}),
          el("dt", {text: "QNX in a transfer"}), el("dd", {text: "The governor is configured with a disturbance time it never reaches. It issues the balance torque of all " +
            bal.transfer_replies.map(count => number(count)).join(" or ") + " control ticks and never leaves its handling phase."}),
          el("dt", {text: "Exchange cost"}), el("dd", {text: "SSH round trip, median " + span(bal.roundtrip_p50_ms, 2) + " ms on the host clock. MsgSend to reply, mean " +
            span(bal.message_mean_ns.map(v => v / 1000), 1) + " µs on the guest cycle counter."})),
        el("p", {class: "why", style: "margin-top:10px", text: "The plan was registered at " + bal.registered_utc.replace("T", " ").replace("Z", " UTC") +
          ". One flat floor and one disturbance. The hand and hinge servos, the schedule and the physics ran on the host. The transport is lockstep and makes no real-time claim."}),
        el("button", {type: "button", class: "go", text: "Watch the transfer and the falls on QNX commands →", onclick: () => show("scoutqnx", {user: true})}),
        bal.records.map(source), [...bal.transfers, ...bal.falls].filter(row => row.qnx).map(row => source(row.qnx.record))),

      el("section", {class: "card", id: "scout-arm"}, el("h2", {text: "Scout with guided hands, pushed over backward and forward"}),
        el("p", {class: "why", text: "The scout's hands used to hang from three slide joints with nothing between hand and body. Each slide now has a rigid guide that collides and is sensed. " +
          arm.model.guides.lift + " " + arm.model.guides.reach + " " + arm.model.guides.grip + " The scout picks up a 4 g specimen, carries it and is pushed over at 17.00 s. " +
          arm.runs.host_runs + " runs under host control and " + arm.runs.qnx_runs + " runs with QNX issuing every wheel torque and lever reference were registered before the first of them."}),
        table(["Fall and response", "Solver step", "Host control, three runs", "QNX commands", "QNX replies equal to the host law"],
          arm.rows.map(row => [armCase(row), number(row.step_ms, row.step_ms < 1 ? 1 : 0) + " ms", armHost(row), armQnx(row),
            row.qnx ? number(row.qnx.native_replies) + " of " + number(row.qnx.native_replies) : "—"]), [4]),
        el("h2", {text: "What was expected before the runs", style: "margin-top:16px"}),
        table(["Registered expectation", "Result"], arm.expectations.map(item => [item.statement, item.met ? "Met" : "Not met by " + item.not_met_by.join(", ")])),
        el("dl", {class: "facts", style: "margin-top:12px"},
          el("dt", {text: "Mass"}), el("dd", {text: "The column adds " + number(arm.model.added_mass_g.column, 2) + " g and the aft trim " + number(arm.model.added_mass_g.trim, 2) +
            " g to bring the centre of mass back: " + number(arm.model.total_mass_g, 1) + " g against " + number(arm.model.earlier_total_mass_g, 1) +
            " g. The pieces that ride on a hand take their share of the hand's registered mass, so the lift servo carries what it was registered for."}),
          el("dt", {text: "One column"}), el("dd", {text: arm.model.why_one_column}),
          el("dt", {text: "Grip slides"}), el("dd", {text: "Each grip slide has the friction of a dry guide, " + number(arm.model.grip_slide_friction_n * 1000, 1) +
            " mN. Without it nothing restrains the two pads and the specimen sideways. In a pilot they drifted as one and the specimen left the hand after the scout had stood up."}),
          el("dt", {text: "Backward fall"}), el("dd", {text: "The scout comes to rest on its back at " + span(arm.backward_rest_pitch_deg, 1) + "°." +
            (arm.rows.filter(row => row.fall === "back" && row.qnx).every(row => row.qnx.guide_touched_specimen) ? " At the impact the specimen meets the cross-arm behind it." : "")}),
          el("dt", {text: "Forward fall"}), el("dd", {text: "The pad ledges meet the floor at " + span(arm.forward.hands_on_floor_s, 2) + " s and the scout rests on hands and wheels at " +
            span(arm.forward.rest_pitch_deg, 1) + "°. The specimen comes within " + span(arm.forward.lowest_specimen_mm, 1) + " mm of the floor."}),
          el("dt", {text: "Hands stay square"}), el("dd", {text: arm.model.limits}),
          el("dt", {text: "Exchange cost"}), el("dd", {text: "SSH round trip, median " + span(arm.roundtrip_p50_ms, 2) + " ms on the host clock. MsgSend to reply, mean " +
            span(arm.message_mean_ns.map(v => v / 1000), 1) + " µs on the guest cycle counter."})),
        el("p", {class: "why", style: "margin-top:10px", text: "The plan was registered at " + arm.registered_utc.replace("T", " ").replace("Z", " UTC") +
          ". Pilots before it dropped three designs: guides that made the hand heavier, a narrower pad ledge and frictionless grip slides. The plan describes them and none is a result. " +
          "One flat floor, one specimen, one disturbance. The transport is lockstep and makes no real-time claim."}),
        el("p", {class: "why", style: "margin-top:10px", text: "These runs came before the balance weights. The replay shows the balanced scout of the card above."}),
        arm.records.map(source), arm.rows.filter(row => row.qnx).map(row => source(row.qnx.record))),

      el("section", {class: "card", id: "scout-on-qnx"}, el("h2", {text: "Two-wheel scout with QNX in the loop"}),
        el("p", {class: "why", text: "The first native trials of the scout, with the earlier hands that have no guide members. The loaded scout is tipped backwards at 17.00 s. In these four trials a native process issued every wheel torque and every lever reference: " +
          number(sc.rows[0].replies) + " replies per trial. An intake process hands each sample to a separate governor process with MsgSend, bounded by TimerTimeout. " +
          "The unmodified host law ran as a shadow, and every reply equals it bit for bit. Gazebo waited for each reply."}),
        table(["Policy and physics step", "QNX replies", "Fall and recovery", "Specimen", "Link poses against host control"],
          sc.rows.map(row => [policy(row), number(row.replies), recovery(row), specimen(row),
            row.identical_to ? "Identical to " + row.identical_to + " on all " + number(row.replies) + " control ticks"
              : "Identical to the archived host run for " + number(row.ticks_identical_to_archive) + " ticks, then a last-bit physics difference"]), [1]),
        el("dl", {class: "facts", style: "margin-top:12px"},
          el("dt", {text: "QNX decides"}), el("dd", {text: sc.ownership.qnx}),
          el("dt", {text: "Host supplies"}), el("dd", {text: sc.ownership.host}),
          el("dt", {text: "Guest fixtures"}), el("dd", {text: "Before each trial: " + sc.fixtures.law_replies + " law replies equal to the reference, " + sc.fixtures.rejected_streams +
            " malformed streams rejected, and a stalled governor answered by ETIMEDOUT after " + sc.fixtures.stalled_governor_ms.join(" to ") + " ms and a zero-torque line."}),
          el("dt", {text: "Exchange cost"}), el("dd", {text: "SSH round trip, median " + sc.roundtrip_p50_ms.map(v => number(v, 2)).join(" to ") + " ms on the host clock. MsgSend to reply, mean " +
            sc.message_mean_ns.map(v => number(v / 1000, 1)).join(" to ") + " µs on the guest cycle counter."}),
          el("dt", {text: "Source"}), el("dd", {}, el("code", {text: sc.source}), " · ChannelCreate line " + lines("ChannelCreate") + ", MsgSend " + lines("MsgSend") +
            ", MsgReceive " + lines("MsgReceive") + ", MsgReply " + lines("MsgReply") + ", TimerTimeout " + lines("TimerTimeout") + ", sched_setscheduler " + lines("sched_setscheduler"))),
        el("p", {class: "why", style: "margin-top:10px", text: "Host-controlled repeats also differ from each other at the last bit. At 2 ms the fall amplifies that difference and the specimen's first floor contact moved between runs. " +
          "The transport is lockstep and makes no real-time claim. Hand and hinge servos stay on the host."}),
        sc.records.map(source), sc.rows.map(row => source(row.record))),

      el("section", {class: "card", id: "scout-service", tabindex: "-1"}, el("h2", {text: "The scout governor as a QNX service"}),
        el("p", {class: "why", text: "On the target the scout governor is a service. A resource manager publishes its last decision at /dev/loadwise/scout, both of its processes write their events to slog2, and a timer pulse releases one control period every 10 ms. " +
          "A registered series of " + sv.runs + " runs replayed the " + number(sv.recorded_requests) + " recorded requests of one native trial on the guest's own clock while something else interfered. In every run each reply equals the recorded reply."}),
        shell(sv.terminal, "Commands and output quoted from the raw guest record of two runs"),
        table(["Interference", "Replies equal to the recording", "Command ready after its release, median", "99th percentile", "Longest", "Also measured"],
          sv.rows.map(row => [row.label, equalReplies(row), ms(row.ready_p50_ns), ms(row.ready_p99_ns), ms(row.ready_max_ns, 1), alsoMeasured(row)]), [2, 3, 4]),
        el("dl", {class: "facts", style: "margin-top:12px"},
          el("dt", {text: "Control never waits"}), el("dd", {text: "The governor writes its status after it has replied: two counter stores and one copy, with no kernel call. The server maps that block read-only and never sends a message to the governor. " +
            number(sv.status_reads.total) + " status reads were answered in the series. " + sv.status_reads.torn + " copies were torn. " + number(sv.status_reads.inside_a_write) + " reads met the writer inside a write and were told so."}),
          el("dt", {text: "Priority follows the client"}), el("dd", {text: "The server's thread serves each request at the priority of the client that sent it. With clients at priority 8 it ran at priority " +
            priorities(condition("clients-below")) + ", below the intake at 9 and the governor at 10."}),
          el("dt", {text: "Least privilege"}), el("dd", {text: "The server attaches its path and then continues as an unprivileged user. Killing it removed the path and changed no decision. A new server attached the path again. " +
            "Started from the image, the governor gave up root as well: both of its processes ran as user " + sv.boot.users.governor + " with their process-manager abilities locked, and all " + number(sv.boot.replies) + " replies still equal the recording."}),
          el("dt", {text: "Starts with the image"}), el("dd", {}, "A second guest, " + sv.boot.hostname + ", was built with mkqnximage from two snippet files in this repository. The line ",
            el("code", {text: sv.boot.launch_line}), " runs at the end of system startup. The device existed " + number(sv.boot.started_after_boot_s, 1) + " s after boot, " +
            number(sv.boot.first_session_after_boot_s - sv.boot.started_after_boot_s, 0) + " s before the first login."),
          el("dt", {text: "Without a security policy"}), el("dd", {text: "A process of another user could connect to the governor's channel. The governor refused its message with EINVAL and logged it. " +
            "An image with an enforced policy was attempted: the policy-generation image did not finish booting on this virtual machine, so no policy is enforced."}),
          el("dt", {text: "Timer"}), el("dd", {text: "Each release has its own absolute time on CLOCK_MONOTONIC. A tolerance below the tick asks the kernel for a high-resolution timer. Wake-up median in this series: " +
            ms(condition("quiet").wake_p50_ns) + " with it and " + ms(condition("tick-timer").wake_p50_ns) + " with the ordinary timer."}),
          el("dt", {text: "A silent governor"}), el("dd", {text: "When the governor did not answer tick 1000, the intake's TimerTimeout returned ETIMEDOUT after " +
            condition("governor-stall").fail_safe.map(item => item.elapsed_ms).join(", ") + " ms and its only output was zero wheel torque."}),
          el("dt", {text: "Source"}), el("dd", {}, el("code", {text: sv.sites.resmgr_attach.file}), " · resmgr_attach " + at("resmgr_attach") + ", io_read " + at("io_read") + ", io_devctl " + at("io_devctl") +
            ", setuid " + at("setuid") + " · ", el("code", {text: sv.sites.shm_open.file}), " · shm_open " + at("shm_open") + ", slog2_register " + at("slog2_register") +
            ", timer_settime " + at("timer_settime") + ", MsgReceivePulse " + at("MsgReceivePulse") + " · ", el("code", {text: sv.sites.publish.file}), " · publish " + at("publish") + ", snapshot " + at("snapshot"))),
        el("p", {class: "why", style: "margin-top:10px", text: "The plan was registered at " + sv.registered_utc.replace("T", " ").replace("Z", " UTC") + ", before the first run, and all " + sv.runs +
          " runs are kept. The target is a VirtualBox guest on the Windows Hypervisor Platform. A virtual processor that spins in user code received no interrupt there, so the last row measures the virtual machine and not the scheduler. " +
          "Wake-up times include the hypervisor's timer delivery. The replay does not close the loop with the physics, so no real-time bound is claimed."}),
        sv.records.map(source), sv.boot.records.map(source)),

      lossInspector(r.observed_loss),
      el("div", {class: "pair"},
        el("section", {class: "card"}, el("h2", {text: "Chicane replay"}),
          el("p", {class: "why", text: "Interface " + c.interface + ". The host waited for each QNX reply before it advanced Gazebo."}),
          table(["Run", "QNX replies", "Round trip p50 / p95 / max", "Measured result"], ["early", "late"].map(key => [key === "early" ? "Early turn" : "Late turn",
            number(c[key].replies), c[key].roundtrip_ms.map(v => number(v, 2)).join(" / ") + " ms", c[key].result]), [1]),
          el("button", {type: "button", class: "go", text: "Open the QNX replay →", onclick: () => show("replay", {user: true})}),
          source(c.early.record), source(c.late.record)),
        el("section", {class: "card"}, el("h2", {text: "Earlier controller-loss recordings"}),
          el("dl", {class: "facts"},
            el("dt", {text: "Governor killed"}), el("dd", {text: loss.run_id + " · Moving at " + number(loss.kill_speed_mps, 2) + " m/s on the curved route. The host brake engaged " + number(loss.expiry_after_stop_request_ms, 2) + " ms after the stop request and the rover stopped upright at " + seconds(loss.stop_s) + ". The delivery stayed incomplete."}),
            el("dt", {text: "Timer period"}), el("dd", {text: "Governor period p50 " + loss.period_ms.p50 + " ms, p95 " + loss.period_ms.p95 + " ms, max " + loss.period_ms.max + " ms over " + loss.commands + " commands."}),
            el("dt", {text: "Whole guest paused"}), el("dd", {text: freeze.run_id + " · VirtualBox held the guest for " + number(freeze.pause_s, 3) + " s. " + freeze.passed + " of " + freeze.total + " checks passed. The host stopped the rover, received no new decisions and required fresh authorization after resume."})),
          source(loss.record), source(freeze.record))),

      el("section", {class: "card"}, el("h2", {text: "Why a real-time operating system here"}),
        el("p", {class: "why", text: "A loaded rover that receives a late command is worse off than one that receives none. Each point below is a measured behavior of this build on one virtual machine."}),
        el("ul", {class: "checks"},
          el("li", {text: "A motion command is a lease of " + loss.command_ttl_ms + " ms. When the governor died, the host braked " + number(loss.expiry_after_stop_request_ms, 1) + " ms after the stop request without waiting for the guest."}),
          el("li", {text: "A client that sends to a stalled server gets control back. TimerTimeout returned ETIMEDOUT after " + s.reply_timeout_ms + " ms."}),
          el("li", {text: "The governor wakes on a " + number(loss.timer_period_us / 1000) + " ms monotonic pulse. Measured period: p50 " + loss.period_ms.p50 + " ms, p95 " + loss.period_ms.p95 + " ms, max " + loss.period_ms.max + " ms."}),
          el("li", {text: "Receiver and governor are separate processes. Losing the receiver stops its governor, and a restored input needs fresh authorization before the rover moves."}))),

      el("section", {class: "card scope"}, el("h2", {text: "Scope of these results"}),
        el("p", {class: "why", style: "margin:0", text: "The four-wheel results cover three declared rigid loads on the recorded routes. For the two-wheel scout, QNX issued the wheel torque and lever reference in " + (sc.rows.length + arm.runs.qnx_runs + bal.runs.qnx_runs) + " lockstep trials. Its hand and hinge servos ran on the host. The scout tab opens on recordings of the balanced scout with guided hands on QNX commands: eight falls and three transfers. Its second view replays four host-controlled drives without hands. Timings describe one virtual machine on one Windows host. Hardware performance is outside this validation."})),

      el("section", {class: "card"}, el("h2", {text: "More recorded experiments"}),
        el("p", {class: "why", text: "These offline pages sit next to this file in the submission folder. Each line says whether QNX or the host issued the commands."}),
        el("ul", {class: "more"}, r.more.map(item => el("li", {}, el("a", {href: item.file, target: "_blank", rel: "noopener", text: item.title}), " · " + item.note))),
        el("h2", {text: "Receipts read for this page", style: "margin-top:16px"}),
        el("div", {class: "scroll"}, el("table", {class: "receipts"}, el("tbody", {}, r.receipts.map(item => el("tr", {},
          el("th", {scope: "row"}, el("a", {href: "../" + item.path, target: "_blank", rel: "noopener", text: item.path})), el("td", {text: item.sha256})))))),
        el("p", {class: "source", text: "Embedded demonstrations · " + manifest.pages.map(page => page.file + " " + page.sha256.slice(0, 12) + "…").join(" · ")}))
    );
  }

  // ---- Wiring --------------------------------------------------------------------------------
  for (const tab of tabs) tab.addEventListener("click", event =>
    show(LAST[tab.dataset.tab] || tab.dataset.tab, {user: true, pointer: event.detail > 0}));
  for (const button of modes) button.addEventListener("click", event => show(button.dataset.view, {user: true, pointer: event.detail > 0}));
  // Before the first click inside the yard, the page itself has the keyboard. Pass the driving keys through.
  for (const type of ["keydown", "keyup"]) addEventListener(type, event => {
    if (current !== "drive" || !ready.drive || event.target !== document.body || event.ctrlKey || event.metaKey || event.altKey) return;
    if (!DRIVE_KEYS.has(event.code) && event.key !== "?") return;
    const win = frames.drive.contentWindow;
    const copy = new win.KeyboardEvent(type, {key: event.key, code: event.code, repeat: event.repeat, bubbles: true, cancelable: true});
    win.dispatchEvent(copy);
    if (copy.defaultPrevented) event.preventDefault();
  });
  document.querySelector(".hub-tabs").addEventListener("keydown", event => {
    const step = {ArrowRight: 1, ArrowLeft: -1}[event.key], index = tabs.indexOf(document.activeElement);
    if (!step || index < 0) return;
    event.preventDefault();
    const next = tabs[(index + step + tabs.length) % tabs.length];
    next.focus(); next.click();
  });
  addEventListener("hashchange", openLocation);
  document.addEventListener("close", () => {
    if(current === "warehouse" && Object.hasOwn(INSTRUMENTS,location.hash.slice(1)) && !document.querySelector("dialog[open]"))
      location.replace("#cargo/warehouse");
  }, true);
  Object.defineProperty(window, "loadwiseHub", {value: Object.freeze({
    show: view => show(view, {user: true}),
    state: () => ({view: current, vehicle: VIEWS[current].tab, route: VIEWS[current].route, ready: {...ready}, switches,
      visible: current === "warehouse" ? ["warehouse"] : Object.entries(frames).filter(([, frame]) => !frame.hidden).map(([name]) => name)})
  })});
  if (resolve()) openLocation(); else show("warehouse", {fromHash: true});
})();
