// Exercise the first order, a second simultaneous order, and an address-specific rack replay.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));
const [python, chrome, target, destination] = process.argv.slice(2);
const filename = "submission/Fleet-Orders.html";
const baseline = "submission/Pallet-Fleet.html";
const source = name => path.join(root, name);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const readJson = async name => JSON.parse(await readFile(name));
const remote = python === "--check-public" || /^https?:\/\//.test(target || "");
const directory = destination || source("results/endurance-review/factory-square/usability" + (remote ? "/online" : ""));
const [deskHash, baselineHash] = await Promise.all([filename, baseline].map(async name => sha(await readFile(source(name)))));
const routes = await readJson(source("results/endurance-v2/square-dispatch/report.json"));
const cargoFiles = ["results/endurance-v2/mixed-floor/report.json", "results/endurance-v2/shelf/raised/trial.json"];
const [pallet, raisedShelf] = await Promise.all(cargoFiles.map(name => readJson(source(name))));
const cargoHashes = await Promise.all(cargoFiles.map(async name => sha(await readFile(source(name)))));
const sizes = [["desktop", 1440, 900, false], ["phone", 390, 844, true]];
const url = target || pathToFileURL(source(filename)).href;
const requestedDocument = new URL(url);
requestedDocument.hash = "";

function documentRoutes(href) {
  const canonical = new URL(href);
  assert.ok(canonical.pathname.endsWith('.html'));
  canonical.pathname = canonical.pathname.slice(0, -5);
  return [href, canonical.href];
}

async function captureIdentity(response, evaluate) {
  assert.ok(documentRoutes(url).includes(await evaluate("location.href")), "Compact loader lost the requested route");
  const mainResponse = await response(requestedDocument.href);
  const main = mainResponse.bytes;
  const wrapper = await publicSquareIdentity(main);
  if (wrapper.application_html_sha256 === deskHash) return {...wrapper, transport: "standalone"};
  const html = main.toString("utf8");
  const payload = html.match(/<script id="fleetOrderExtension" type="text\/plain">([A-Za-z0-9+/=]+)<\/script>/);
  assert.ok(payload && html.includes('data-base-sha256="' + baselineHash + '"') &&
    html.includes('data-offline-sha256="' + deskHash + '"'), "Unregistered public map loader");
  const manifest = await evaluate(`fetch(new URL('../manifest.json',location.href),{cache:'reload',credentials:'omit'}).then(r=>{if(!r.ok)throw Error('Missing public manifest');return r.json()})`);
  const expected = manifest.files[filename].sha256;
  assert.equal(wrapper.application_html_sha256, expected, "Served loader differs from published manifest");
  assert.equal(manifest.fleet_orders_application_sha256, deskHash);
  const fetched = await response(new URL("Pallet-Fleet.html", url).href);
  const base = await publicSquareIdentity(fetched.bytes);
  assert.equal(base.application_html_sha256, baselineHash, "Browser fetched a different base map");
  const signed = await readFile(source(baseline));
  const end = signed.indexOf("</body>");
  assert.ok(end >= 0 && end === signed.lastIndexOf("</body>"), "Expected one insertion point");
  const extension = Buffer.from(payload[1], "base64");
  assert.equal(extension.toString("base64"), payload[1], "Noncanonical public extension");
  const assembled = Buffer.concat([signed.subarray(0,end), extension, signed.subarray(end)]);
  assert.equal(sha(assembled), deskHash, "Fetched extension and verified base do not reconstruct the offline page");
  return {transport: "verified-extension", application_html_sha256: sha(assembled), loader: wrapper,
    requested_url: url, loader_url: mainResponse.url, baseline_url: fetched.url,
    manifest_wrapper_sha256: expected, baseline: base, extension_sha256: sha(extension)};
}

function jpegSize(bytes) {
  assert.equal(bytes.readUInt16BE(0), 0xffd8);
  for (let start = 2; start < bytes.length - 8;) {
    assert.equal(bytes[start], 0xff);
    const marker = bytes[start + 1], length = bytes.readUInt16BE(start + 2);
    if ([0xc0, 0xc1, 0xc2].includes(marker))
      return [bytes.readUInt16BE(start + 7), bytes.readUInt16BE(start + 5)];
    assert.ok(length >= 2);
    start += 2 + length;
  }
  throw Error("Missing JPEG dimensions");
}

async function verify(record) {
  assert.equal(record.schema, "loadwise-fleet-first-order/1");
  assert.equal(record.page_sha256, deskHash);
  assert.equal(record.baseline_sha256, baselineHash);
  assert.deepEqual(record.exceptions, []);
  const intro = record.intro;
  assert.equal(intro.wordmark, "LoadWise Rover");
  assert.equal(intro.stripes, 3);
  assert.equal(intro.aria_hidden, "true");
  assert.equal(intro.pointer_events, "none");
  assert.equal(intro.intercepts_pointer, false);
  assert.equal(intro.initial_key, null);
  assert.equal(intro.return_key, "1");
  assert.equal(intro.mounts_on_return, 0);
  assert.equal(intro.reduced_motion, true);
  assert.equal(intro.mounts_with_reduced_motion, 0);
  assert.equal(intro.escape_pressed, true);
  assert.ok(intro.escape_ms < intro.natural_ms && intro.natural_ms <= 3000);
  const opening = await readFile(path.join(directory, "desktop-intro.jpg"));
  assert.equal(sha(opening), record.images["desktop-intro.jpg"]);
  assert.deepEqual(jpegSize(opening), [1440,900]);
  if (remote) {
    assert.equal(record.served?.application_html_sha256, deskHash);
    assert.deepEqual(record.intro.gallery_replay, {label:"Replay logo animation", explicit:true, reduced_motion:true,
      consumed:true, session_key:"1"});
    if (record.served.transport === "verified-extension") {
      const transport = record.served;
      assert.ok(documentRoutes(transport.requested_url).includes(transport.loader_url));
      assert.ok(documentRoutes(new URL('Pallet-Fleet.html',transport.requested_url).href).includes(transport.baseline_url));
      assert.equal(transport.baseline.application_html_sha256, baselineHash);
      assert.equal(transport.loader.application_html_sha256, transport.manifest_wrapper_sha256);
      const [signed, application] = await Promise.all([baseline, filename].map(name => readFile(source(name))));
      const end = signed.indexOf("</body>"), size = application.length - signed.length;
      assert.ok(end >= 0 && size > 0);
      const extension = application.subarray(end,end+size);
      assert.equal(transport.extension_sha256, sha(extension));
      const template = (await readFile(source("operator_ui/static/fleet_orders_online.html"), "utf8")).replaceAll("\r\n","\n");
      const loader = template.replace("@BASE_SHA@", baselineHash).replace("@APP_SHA@", deskHash)
        .replace("@EXTENSION@", extension.toString("base64"));
      assert.equal(transport.loader.application_html_sha256, sha(loader), "Loader must match its versioned template");
    } else assert.equal(record.served.transport, "standalone");
  }
  assert.equal(record.placement.order.decision, "ADMIT");
  assert.equal(record.placement.order.to, "shipping");
  assert.equal(record.placement.order.manifest.cargo_id, "loaded-pallet");
  assert.ok(record.placement.order.placed_at > record.placement.order.arrived_at);
  assert.equal(record.placement.fork_state, "Placed");
  assert.equal(record.placement.freight_aboard, null);
  assert.match(record.placement.after_feedback, /placed/i);
  const scout = record.scout_visit, grant = routes.cases.find(r => r.seq === scout.order.seq);
  assert.deepEqual([scout.task_label, scout.target_label, scout.send_label], ["Scout visit · route only", "Visit station", "Send Scout"]);
  assert.match(scout.preview, /will travel empty from/i);
  assert.match(scout.completion, /visit complete at/i);
  assert.deepEqual([scout.order.vehicle, scout.order.to, scout.order.manifest.cargo_id, scout.freight_aboard, scout.placing_available],
    ["scout", "packing", "travel", null, false]);
  assert.deepEqual([grant.vehicle, grant.origin_station, grant.destination, grant.decision, routes.run_id],
    ["scout", scout.order.from, "packing", scout.order.decision, scout.order.run_id]);
  assert.equal(scout.order.decision, "ADMIT");
  for (const [name, width, height, mobile] of sizes) {
    const view = record.views[name];
    assert.deepEqual([view.width, view.height, view.touch_emulation], [width, height, mobile]);
    assert.ok(view.entry.submit_y >= 0 && view.entry.submit_bottom <= height, name + " first order visible");
    assert.ok(view.entry.horizontal_overflow <= 1 && view.entry.map_height >= 220, name + " usable map");
    assert.ok(view.baseline.actions.includes("Select a forklift") && view.baseline.actions.at(-1) === "Send order");
    assert.equal(view.current_actions.join(", "), "Send order");
    assert.equal(view.baseline.order.manifest.cargo_id, "loaded-pallet");
    assert.equal(view.baseline.order.manifest.station_id, "shipping");
    if (mobile) assert.ok(view.baseline.entry.submit_y > height);
    assert.equal(view.orders.length, 2);
    assert.deepEqual(view.orders.map(o => o.manifest.cargo_id), ["loaded-pallet", "parts-case"]);
    assert.deepEqual(view.orders.map(o => o.manifest.vehicle_kind), ["forklift", "carrier"]);
    assert.deepEqual(view.orders.map(o => o.to), ["shipping", "storage"]);
    assert.equal(view.orders[1].manifest.shelf_level, "raised");
    assert.equal(view.orders[1].manifest.height_m, raisedShelf.shelf_top_m);
    assert.deepEqual(view.orders.map(o => o.manifest.mass_kg), [pallet.mass_kg.pallet, raisedShelf.instantiated.free_case_kg]);
    assert.deepEqual(view.orders.map(o => o.manifest.source_sha256), cargoHashes);
    assert.deepEqual(view.orders.map(o => o.manifest.source_run_id), [pallet.run_id, raisedShelf.run_id]);
    assert.notEqual(view.orders[0].vehicle, view.orders[1].vehicle);
    for (const o of [view.baseline.order, ...view.orders]) {
      const admitted = routes.cases.find(r => r.seq === o.seq);
      assert.ok(admitted);
      assert.deepEqual([o.from, o.to, o.manifest.vehicle_kind, o.decision, o.run_id, o.mode],
        [admitted.origin_station, admitted.destination, admitted.vehicle, "ADMIT", routes.run_id, "RECORDED_QNX"]);
      assert.equal(admitted.decision, o.decision);
      assert.equal(o.manifest.completion_event, "station_arrival");
    }
    assert.ok(view.input_log.some(e => e.id === "deliverySend" && e.type === "click" && e.trusted));
    assert.ok(view.input_log.some(e => e.id === "deliverySend" && e.type === (mobile ? "touchstart" : "keydown") && e.trusted));
    assert.deepEqual(view.upper_shelf_actions, ["Select Parts case", "Select upper shelf at Storage A", "Send order"]);
    assert.ok(view.action_labels.send && view.action_labels.cartons && view.action_labels.advanced);
    if (!mobile) assert.ok(Number.isInteger(view.tab_stops_to_send) && view.tab_stops_to_send > 0);
    assert.equal(view.carton.address_count, 30);
    assert.match(view.carton.slot, /^F-N[12]-L3-B[1-5]$/);
    const trial = await readJson(source("results/endurance-v2/shipping-pallet-matrix/" + view.carton.slot + "/trial.json"));
    assert.deepEqual([view.carton.run, view.carton.world], [trial.run_id, trial.world_sha256]);
    assert.equal(view.orders_preserved, true);
    assert.equal(view.returned_to_document, true);
    assert.deepEqual(view.returned_focus, ["deliveryInspect", "deliveryCartons"]);
    assert.deepEqual(view.advanced, {initial: false, opened: true, closed: false});
    assert.ok(view.feedback.trim());
    for (const stage of ["ready", "assigned"]) {
      const image = name + "-" + stage + ".jpg";
      const bytes = await readFile(path.join(directory, image));
      assert.equal(sha(bytes), record.images[image]);
      assert.deepEqual(jpegSize(bytes), [width, height]);
    }
  }
}

if (python?.startsWith("--check")) {
  await verify(await readJson(path.join(directory, "browser.json")));
  console.log("PASS first-order desktop/phone visits, two recorded QNX routes and one clicked rack address per visit");
  process.exit(0);
}
assert.ok(python && chrome, "PYTHON CHROME [URL] [OUT] | --check | --check-public");
await mkdir(directory, {recursive: true});
const record = {schema: "loadwise-fleet-first-order/1", page_sha256: deskHash, baseline_sha256: baselineHash, views: {}, images: {}};
await withBrowser(python, chrome, async ({cdp, evaluate, info, exceptions, onEvent}) => {
  record.browser = info.product;
  const responses = new Map();
  if (remote) {
    // Copy each original response before Blink evicts the large base from its inspector cache.
    // Continue with the original status, headers and bytes; the application performs its own verification.
    const watched = [requestedDocument.href, new URL("Pallet-Fleet.html", url).href].flatMap(documentRoutes);
    onEvent("Fetch.requestPaused", ({requestId, request, responseStatusCode}) => {
      if (responseStatusCode !== 200) {
        void cdp('Fetch.continueRequest', {requestId});
        return;
      }
      const body = cdp("Fetch.getResponseBody", {requestId}).then(resource =>
        ({url: request.url, bytes: Buffer.from(resource.body, resource.base64Encoded ? "base64" : "utf8")}),
        error => ({error: error.message})).finally(() => cdp("Fetch.continueRequest", {requestId}));
      responses.set(request.url, body);
    });
    await cdp("Fetch.enable", {patterns: watched.map(urlPattern => ({urlPattern, requestStage: "Response"}))});
  }
  async function received(href) {
    const routes = documentRoutes(href);
    const result = await until(() => routes.map(route => responses.get(route)).find(Boolean), "original network response for " + href, 15000);
    assert.ok(result.bytes, href + ": " + result.error);
    return result;
  }
  const readValue = id => evaluate(`document.getElementById(${JSON.stringify(id)}).value`);
  const history = () => evaluate("window.squareFleetInspection().history");
  const focused = () => evaluate("document.activeElement.id");
  const untilMoment = (fn, label) => until(fn, label, 15000);
  async function key(key, code, number) {
    const common = {key, code, windowsVirtualKeyCode: number};
    if (key === "Enter") await cdp("Input.dispatchKeyEvent", {type: "keyDown", text: "\r", ...common});
    else await cdp("Input.dispatchKeyEvent", {type: "rawKeyDown", ...common});
    await cdp("Input.dispatchKeyEvent", {type: "keyUp", ...common});
  }
  async function tabTo(id) {
    for (let i = 0; i < 105; i++) {
      if (await focused() === id) return i;
      await key("Tab", "Tab", 9);
    }
    throw Error("Keyboard focus never reached " + id);
  }
  async function choose(id, value) {
    await tabTo(id);
    const values = await evaluate(`[...document.getElementById(${JSON.stringify(id)}).options].filter(o=>!o.disabled).map(o=>o.value)`);
    assert.ok(values.includes(value), "Missing enabled option " + value);
    if (await readValue(id) === value) return;
    await key("Home", "Home", 36);
    for (let i = 0; i < values.indexOf(value); i++) await key("ArrowDown", "ArrowDown", 40);
    assert.equal(await readValue(id), value, id + " keyboard selection");
  }
  async function press(id, mobile, scroll = true, child = "") {
    const p = await evaluate(`(async()=>{const parent=document.getElementById(${JSON.stringify(id)});
      const child=${JSON.stringify(child)},el=child?parent.querySelector(child):parent;
      if(${scroll}) el.scrollIntoView({block:'center',behavior:'instant'}); await new Promise(r=>requestAnimationFrame(r));
      const b=el.getBoundingClientRect(), x=(b.left+b.right)/2, y=(b.top+b.bottom)/2;
      return !el.disabled && el.contains(document.elementFromPoint(x,y)) ? {x,y}:null})()`);
    assert.ok(p, "Covered or disabled button " + id);
    if (mobile) {
      await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [p]});
      await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []});
    } else {
      for (const type of ["mousePressed", "mouseReleased"])
        await cdp("Input.dispatchMouseEvent", {type, ...p, button: "left", clickCount: 1});
    }
  }
  async function screenshot(name) {
    const response = await cdp("Page.captureScreenshot", {format: "jpeg", quality: 90, fromSurface: true});
    const bytes = Buffer.from(response.data, "base64");
    await writeFile(path.join(directory, name), bytes);
    record.images[name] = sha(bytes);
  }
  async function waitForDesk(button, label) {
    await until(async () => {
      const state = await evaluate(`({ready:!!(window.squareFleetInspection?.().active && document.getElementById(${JSON.stringify(button)})), status:document.getElementById('loading')?.textContent})`);
      if (state.status?.includes('could not be loaded')) throw Error(label + ': ' + state.status);
      return state.ready;
    }, label);
  }
  async function open(page, readyControl) {
    await cdp("Page.navigate", {url: "about:blank"});
    await untilMoment(() => evaluate("!window.squareFleetInspection"), "fresh document");
    await cdp("Page.navigate", {url: page});
    await waitForDesk(readyControl, readyControl);
    assert.equal((await history()).length, 0);
  }
  function entry(button) {
    return evaluate(`(()=>{const b=document.getElementById(${JSON.stringify(button)}).getBoundingClientRect();
      const visible=[...document.querySelectorAll('button,select,a[href],summary')].filter(e=>{
        const r=e.getBoundingClientRect(), l=Math.max(r.left,0), t=Math.max(r.top,0), right=Math.min(r.right,innerWidth), bottom=Math.min(r.bottom,innerHeight);
        return right>l && bottom>t && e.contains(document.elementFromPoint((l+right)/2,(t+bottom)/2));});
      return {submit_y:b.top,submit_bottom:b.bottom,viewport_controls:visible.length,horizontal_overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth),map_height:document.getElementById("map").getBoundingClientRect().height}})()`);
  }
  async function waitOrder(count) {
    return untilMoment(async () => {const jobs = await history(); return jobs.length === count ? jobs : false;}, count + " dispatched orders");
  }
  async function checkOpening() {
    const entryUrl = remote ? new URL("/", url).href : url;
    const watch = await cdp("Page.addScriptToEvaluateOnNewDocument", {source: `(()=>{
      if(location.protocol==='about:')return;
      let key=null;try{key=sessionStorage.getItem('loadwise.ident.seen')}catch{}
      const state=window.__fleetIntroVisit={initialKey:key,mounts:0,start:null,finish:null,escape:false};
      let mounted=null;
      function sample(){
        const node=document.querySelector('[data-loadwise-intro]');
        if(node && node!==mounted){state.mounts++;state.start=performance.now();mounted=node}
        else if(!node&&mounted&&state.finish===null){state.finish=performance.now();}
      }
      new MutationObserver(sample).observe(document,{childList:true,subtree:true});
    })()`});
    await cdp("Emulation.setDeviceMetricsOverride", {width:1440,height:900,deviceScaleFactor:1,mobile:false});
    const media = value => cdp("Emulation.setEmulatedMedia", {features:[{name:"prefers-reduced-motion",value}]});
    async function go(href) {
      await cdp("Page.navigate", {url:"about:blank"});
      await untilMoment(() => evaluate("location.href==='about:blank'"), "blank browsing context");
      await cdp("Page.navigate", {url:href});
    }
    async function logo(legible) {
      return untilMoment(() => evaluate(`(()=>{
        const el=document.querySelector('[data-loadwise-intro]'),s=window.__fleetIntroVisit;
        if(!el||!s||!s.mounts)return null;
        const word=el.querySelector('.lw-ident-word'),style=getComputedStyle(el);
        if(!word || (${legible} && (performance.now()-s.start<470 || Number(style.opacity)<.75)))return null;
        const hit=document.elementFromPoint(innerWidth/2,innerHeight/2);
        return {wordmark:word.textContent.trim(),stripes:el.querySelectorAll('.lw-ident-mark i').length,
          aria_hidden:el.getAttribute('aria-hidden'),pointer_events:style.pointerEvents,
          intercepts_pointer:el.contains(hit),initial_key:s.initialKey};
      })()`), "visible LoadWise opening").catch(async error => {
        const observed = await evaluate("({url:location.href,visibility:document.visibilityState,probe:window.__fleetIntroVisit,reduced:matchMedia('(prefers-reduced-motion:reduce)').matches,template:!!document.getElementById('loadwiseIdent')})");
        throw Error(error.message + " " + JSON.stringify(observed));
      });
    }
    async function gone() {
      return untilMoment(() => evaluate(`(()=>{
        const s=window.__fleetIntroVisit;return s?.finish!=null && !document.querySelector('[data-loadwise-intro]') ?
          {ms:s.finish-s.start,mounts:s.mounts,escape:s.escape} : null})()`), "opening animation removed");
    }
    const clearFreshVisit = () => evaluate("sessionStorage.removeItem('loadwise.ident.seen')");
    await media("no-preference");
    await go(entryUrl);
    record.intro = await logo(true);
    record.intro.entry = remote ? "judge homepage" : "offline fleet map";
    await screenshot("desktop-intro.jpg");
    const natural = await gone();
    assert.equal(natural.mounts, 1);
    record.intro.natural_ms = natural.ms;
    if (remote) await press("dispatchFleet", false);
    else await go(url);
    await waitForDesk('deliverySend', 'return to fleet');
    record.intro.return_key = await evaluate("sessionStorage.getItem('loadwise.ident.seen')");
    record.intro.mounts_on_return = await evaluate("window.__fleetIntroVisit.mounts");
    await clearFreshVisit();
    await media("reduce");
    await go(url);
    await waitForDesk('deliverySend', 'reduced-motion fleet');
    record.intro.reduced_motion = await evaluate("matchMedia('(prefers-reduced-motion:reduce)').matches");
    record.intro.mounts_with_reduced_motion = await evaluate("window.__fleetIntroVisit.mounts");
    if (remote) {
      await go(entryUrl);
      const label = await untilMoment(() => evaluate(`(()=>{const link=document.querySelector('footer a[href="?intro=replay"]');
        if(!link)return null;link.focus();return link.innerText})()`), "gallery replay link");
      await key("Enter", "Enter", 13);
      await logo(false);
      record.intro.gallery_replay = await evaluate(`({explicit:document.querySelector('[data-loadwise-intro]').hasAttribute('data-requested'),
        reduced_motion:matchMedia('(prefers-reduced-motion:reduce)').matches, consumed:!new URL(location.href).searchParams.has('intro'),
        session_key:sessionStorage.getItem('loadwise.ident.seen')})`);
      record.intro.gallery_replay.label = label;
      await key("Escape", "Escape", 27);
      await gone();
    }
    await clearFreshVisit();
    await media("no-preference");
    await go(url);
    await logo(false);
    await evaluate("window.addEventListener('keydown',e=>{if(e.key==='Escape' && e.isTrusted) window.__fleetIntroVisit.escape=true},{capture:true,once:true})");
    await key("Escape", "Escape", 27);
    const early = await gone();
    record.intro.escape_pressed = early.escape;
    record.intro.escape_ms = early.ms;
    await cdp("Page.removeScriptToEvaluateOnNewDocument", {identifier:watch.identifier});
  }
  await checkOpening();
  for (const [name, width, height, mobile] of sizes) {
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: mobile, maxTouchPoints: 2});
    // Always compare against the identical signed local baseline, even on a public visit.
    await open(pathToFileURL(source(baseline)).href, "palletWorkcell");
    const old = {entry: await entry("fleetAssign"), actions: []};
    assert.notEqual(await readValue("fleetVehicle"), "forklift");
    await choose("fleetVehicle", "forklift");
    old.actions.push("Select a forklift");
    if (await readValue("fleetDestination") !== "shipping") {
      await choose("fleetDestination", "shipping");
      old.actions.push("Select Shipping F");
    }
    await press("fleetAssign", mobile);
    old.actions.push("Send order");
    old.order = (await waitOrder(1))[0];
    if (remote) responses.clear();
    await open(url, "deliverySend");
    if (remote && !record.served) record.served = await captureIdentity(received, evaluate);
    const current = {width, height, touch_emulation: mobile, baseline: old, entry: await entry("deliverySend")};
    current.action_labels = await evaluate("Object.fromEntries(Object.entries({send:'#deliverySend',cartons:'#deliveryCartons',advanced:'#deliveryAdvanced > summary'}).map(([k,selector])=>[k,document.querySelector(selector).textContent.trim()]))");
    const origin = await evaluate("performance.timeOrigin");
    await evaluate(`window.quickVisitInputs=[];for(const type of ['click','touchstart','keydown']) document.addEventListener(type,e=>{
      if(e.target.id==='deliverySend')window.quickVisitInputs.push({id:e.target.id,type:e.type,trusted:e.isTrusted})},{capture:true,passive:true})`);
    await screenshot(name + "-ready.jpg");
    // Mobile sends the first order before any scroll. Desktop uses its keyboard only.
    if (mobile) await press("deliverySend", true, false);
    else { current.tab_stops_to_send = await tabTo("deliverySend"); await key("Enter", "Enter", 13); }
    current.current_actions = ["Send order"];
    await waitOrder(1);
    current.upper_shelf_actions = [];
    assert.notEqual(await readValue("deliveryLoad"), "parts-case");
    await choose("deliveryLoad", "parts-case");
    current.upper_shelf_actions.push("Select Parts case");
    assert.notEqual(await readValue("deliveryTo"), "storage-raised");
    await choose("deliveryTo", "storage-raised");
    current.upper_shelf_actions.push("Select upper shelf at Storage A");
    await press("deliverySend", mobile);
    current.upper_shelf_actions.push("Send order");
    current.orders = await waitOrder(2);
    current.feedback = await evaluate("document.getElementById('deliveryFeedback').innerText");
    await evaluate("scrollTo({top:0,behavior:'instant'})");
    await screenshot(name + "-assigned.jpg");
    current.input_log = await evaluate("window.quickVisitInputs");
    await press("deliveryCartons", mobile);
    const slots = await evaluate("[...document.getElementById('deliveryCartonSlot').options].map(o=>o.value)");
    assert.equal(new Set(slots).size, 30);
    const slot = "F-N2-L3-B5";
    await choose("deliveryCartonSlot", slot);
    await press("deliveryInspect", mobile);
    const lens = await until(() => evaluate(`(()=>{const d=document.getElementById("palletWorkcellDialog");
      return d.open&&d.dataset.ready==="true"?{...d.dataset}:null})()`), "independent rack playback");
    current.carton = {address_count: slots.length, slot: lens.slot, run: lens.run, world: lens.world};
    assert.equal(lens.slot, slot);
    if (mobile) await press("palletClose", true);
    else await key("Escape", "Escape", 27);
    await untilMoment(() => evaluate("!document.getElementById('palletWorkcellDialog').open && document.activeElement.id==='deliveryInspect'"), "return to chosen carton");
    current.returned_focus = [await focused()];
    if (mobile) await press("deliveryCartonClose", true);
    else await key("Escape", "Escape", 27);
    await untilMoment(() => evaluate("!document.getElementById('deliveryCartonDialog').open && document.activeElement.id==='deliveryCartons'"), "return to map");
    current.returned_focus.push(await focused());
    const manual = () => evaluate(`document.getElementById('deliveryAdvanced').contains(document.getElementById('fleetVehicle'))
      && document.getElementById('deliveryAdvanced').open`);
    current.advanced = {initial: await manual()};
    await press("deliveryAdvanced", mobile, true, "summary");
    current.advanced.opened = await manual();
    await press("deliveryAdvanced", mobile, true, "summary");
    current.advanced.closed = await manual();
    const identities = jobs => jobs.map(j => [j.order, j.vehicle, j.from, j.to, j.seq, j.run_id]);
    current.orders_preserved = JSON.stringify(identities(await history())) === JSON.stringify(identities(current.orders));
    current.returned_to_document = await evaluate("performance.timeOrigin") === origin;
    record.views[name] = current;
    console.log(name, current.entry, current.orders.map(o => [o.vehicle, o.to, o.seq]), slot);
    if (!mobile) {
      await open(url, "deliverySend");
      await press("deliverySend", false);
      await waitOrder(1);
      // Use the desk's own time multiplier and verify its separate arrival and placement events.
      await press("deliveryAdvanced", false, true, "summary");
      await tabTo("fleetRate");
      await key("End", "End", 35);
      await press("deliveryAdvanced", false, true, "summary");
      await until(() => evaluate("!document.getElementById('deliveryPlace').hidden && !document.getElementById('deliveryPlace').disabled"), "loaded forklift arrived");
      await press("deliveryPlace", false);
      const delivered = await until(() => evaluate(`(()=>{const s=squareFleetInspection();const o=s.history[0],v=s.vehicles.find(a=>a.id===o?.vehicle);
        return o?.placed_at!=null && v.state==='Placed'?{order:o,fork_state:v.state,freight_aboard:v.cargo_aboard,
          after_feedback:document.getElementById('deliveryFeedback').innerText}:null})()`), "browser pallet placed on receiver");
      record.placement = delivered;
      await choose("deliveryLoad", "scout-visit");
      await choose("deliveryTo", "packing");
      record.scout_visit = await evaluate(`({task_label:document.getElementById('deliveryLoad').selectedOptions[0].text,
        target_label:document.getElementById('deliveryTargetLabel').textContent,send_label:document.getElementById('deliverySend').textContent,
        preview:document.getElementById('deliveryFeedback').innerText})`);
      await press("deliverySend", false);
      await waitOrder(2);
      const visit = await until(() => evaluate(`(()=>{const s=squareFleetInspection(),o=s.history[1],v=s.vehicles.find(a=>a.id===o.vehicle);
        return o.arrived_at!=null?{order:o,freight_aboard:v.cargo_aboard,completion:document.getElementById('deliveryFeedback').innerText,
          placing_available:!document.getElementById('deliveryPlace').hidden}:null})()`), "empty Scout visited the station");
      Object.assign(record.scout_visit, visit);
    }
  }
  record.exceptions = exceptions;
});
assert.equal(sha(await readFile(source(filename))), deskHash, "Page changed during the visit; repeat on the final build");
await verify(record);
await writeFile(path.join(directory, "browser.json"), JSON.stringify(record, null, 2) + "\n");
console.log("PASS first-order journey with trusted inputs, retained jobs and matching rack replay");
