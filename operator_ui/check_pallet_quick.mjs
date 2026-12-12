// Exercise the first order, a second simultaneous order, and an address-specific rack replay.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, mkdtemp, readFile, rmdir, unlink, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {gunzipSync} from "node:zlib";
import {fileURLToPath, pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";
import {publishedReleases} from "./published_release.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));
const [python, chrome, target, destination] = process.argv.slice(2);
const filename = "submission/Fleet-Orders.html";
const baseline = "submission/Pallet-Fleet.html";
const source = name => path.join(root, name);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const readJson = async name => JSON.parse(await readFile(name));
const remote = python === "--check-public" || /^https?:\/\//.test(target || "");
// --check-public [OUT] checks the receipt in OUT, or every registered online receipt of this check.
let directory = (python === "--check-public" ? chrome : destination)
  || source("results/endurance-review/factory-square/usability" + (remote ? "/online" : ""));
const [desk, filmedMap] = await Promise.all([filename, baseline].map(name => readFile(source(name))));
const deskHash = sha(desk), baselineHash = sha(filmedMap);
// A stored online receipt describes the published release it observed: check it against that release's
// record. The pages in this checkout are covered by the offline and loopback-staged receipts.
const published = python === "--check-public" ? await publishedReleases() : null;
let release = null, appHash = deskHash, mapHash = baselineHash;
function observe(observed) {
  release = observed;
  appHash = release.application(filename);
  mapHash = release.application(baseline);
}
// Online maps share the current driver; the original offline pallet map remains the film source.
const pilotSource = name => readFile(source("operator_ui/static/" + name));
const recordedPilot = gunzipSync(await pilotSource("square_pilot.34fd60e.js.gz")).toString("utf8");
const [follow, opticsSource, pilot] = await Promise.all(["square_drive_follow.js", "square_onboard_optics.js",
  "square_pilot.js"].map(async name => (await pilotSource(name)).toString("utf8").replaceAll("\r\n","\n")));
const filmedText = filmedMap.toString("utf8");
assert.equal(sha(recordedPilot), "da3e02aa58d8ff0eeea63c1477adeff0397421b34f71b98806f1bec2fa4f9d0a");
assert.ok(filmedText.includes(recordedPilot) && filmedText.indexOf(recordedPilot) === filmedText.lastIndexOf(recordedPilot));
const model = await readJson(source("sim/endurance-v2.json"));
const mountParts = Object.fromEntries(model.fixed_parts
  .filter(([name]) => ["crash_nose","front_scanner","rear_crush"].includes(name))
  .map(([name,,dimensions_m,center_m]) => [name,{center_m,dimensions_m}]));
const opticsReceipt = await readFile(source("results/endurance-review/factory-square/onboard-optics/optics.json"));
const opticsRegistration = JSON.parse(opticsReceipt);
const fields = ["id","eye_m","aim_m","up","hfov_deg","width","height","color","depth","depth_width","depth_height"];
const stations = opticsRegistration.views.map(view => Object.fromEntries(fields.map(key => [key,view[key]])));
assert.ok(stations.length > 0);
const ground = Object.fromEntries(["color","width","height","bounds_xy_m"].map(key => [key,opticsRegistration.floor[key]]));
const segments = opticsSource.split(/\/\*@ONBOARD_OPTICS@\*\/ \[\]|\/\*@ONBOARD_GROUND@\*\/ null/);
assert.equal(segments.length, 3);
const deskText = desk.toString("utf8");
const start = deskText.indexOf(segments[0]);
const middle = deskText.indexOf(segments[1], start + segments[0].length);
const end = deskText.indexOf(segments[2], middle + segments[1].length);
assert.ok(start >= 0 && start === deskText.lastIndexOf(segments[0])
  && middle > start + segments[0].length && end > middle + segments[1].length,
  "Standalone optical renderer must match its source around both camera and floor registries");
// Python and JavaScript serialize integer-valued floats differently. Keep the original
// literal only after every field in every station matches the independent optical receipt.
const stationLiteral = deskText.slice(start + segments[0].length, middle);
const groundLiteral = deskText.slice(middle + segments[1].length, end);
assert.deepEqual(JSON.parse(stationLiteral), stations);
assert.deepEqual(JSON.parse(groundLiteral), ground);
const registeredOptics = segments[0] + stationLiteral + segments[1] + groundLiteral + segments[2];
const driver = [follow,registeredOptics,pilot].join("\n")
  .replace("/*@ONBOARD_PARTS@*/ null", () => JSON.stringify(mountParts));
const install = 'installSquarePilot({T,world,gl,canvas,site,shipping,dispatch:data.dispatch,reg,renderMap:render,home:()=>$("whole").click()});';
const legacyStartup = 'if(gl)' + install + '\n  else $("takeControl").disabled=true;';
assert.equal(filmedText.split(legacyStartup).length, 2);
const publishedBase = Buffer.from(filmedText.replace(recordedPilot, () => driver).replace(legacyStartup, () => install));
const publishedBaseHash = sha(publishedBase);
const routes = await readJson(source("results/endurance-v2/square-dispatch/report.json"));
const archivedWire = JSON.parse(gunzipSync(await readFile(source("results/endurance-v2/square-dispatch/wire.json.gz"))));
const mobilePick = await readJson(source("results/endurance-v2/twin-mobile-pick/report.json"));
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

function mapEditsText(transport) {
  if (Object.hasOwn(transport, "map_edits_json")) {
    assert.ok(!Object.hasOwn(transport, "map_edits_base64"), "Conflicting map edit encodings");
    assert.equal(typeof transport.map_edits_json, "string");
    assert.ok(!transport.map_edits_json.includes("<"), "Unescaped map edit data");
    const packed = JSON.parse(transport.map_edits_json);
    if (typeof packed === "string") {
      assert.ok(packed.startsWith("gz."), "Unrecognized map edit encoding");
      const member = Buffer.from(packed.slice(3), "base64");
      assert.equal(member.toString("base64"), packed.slice(3), "Noncanonical map edit member");
      return new TextDecoder("utf-8", {fatal:true}).decode(gunzipSync(member));
    }
    return transport.map_edits_json;
  }
  const encoded = transport.map_edits_base64;
  assert.equal(typeof encoded, "string", "Missing public rack-map edits");
  const bytes = Buffer.from(encoded, "base64");
  assert.equal(bytes.toString("base64"),encoded,"Noncanonical map edits");
  return new TextDecoder("utf-8",{fatal:true}).decode(bytes);
}

function applyPublishedMapEdits(transport) {
  const edits = JSON.parse(mapEditsText(transport));
  assert.ok(Array.isArray(edits) && edits.length > 0);
  let html = publishedBase.toString("utf8");
  for (const pair of edits) {
    assert.ok(Array.isArray(pair) && pair.length === 2 && pair.every(v=>typeof v==="string"));
    const [before,after] = pair, index = html.indexOf(before);
    assert.ok(before.length && index >= 0 && index === html.lastIndexOf(before), "Missing or ambiguous map hook");
    html = html.slice(0,index) + after + html.slice(index+before.length);
  }
  return Buffer.from(html);
}

// The loader as scripts/judge_fleet_orders.py builds it from its versioned template, its start script inline.
async function loaderFromTemplate(transport, extension) {
  // The November archive served an earlier loader. Rebuild its recorded bytes using that template.
  let templateFile = "operator_ui/static/fleet_orders_online.html";
  const archivedLoader = release?.id === "archive-20261127";
  const inlineEdits = transport.map_edits_json?.startsWith("[");
  if (archivedLoader) templateFile = "operator_ui/static/fleet_orders_online-20261127.html";
  else if (inlineEdits) templateFile = "operator_ui/static/fleet_orders_online-inline.html";
  else if (["pages-2026-12-07", "pages-2026-12-11"].includes(release?.id))
    templateFile = "operator_ui/static/fleet_orders_online-20261211.html";
  const template = (await readFile(source(templateFile), "utf8")).replaceAll("\r\n","\n");
  if (transport.gzip_base64) assert.deepEqual(gunzipSync(Buffer.from(transport.gzip_base64,"base64")),extension);
  let encoded = transport.gzip_base64 ? "gz." + transport.gzip_base64 : extension.toString("base64");
  let editsData = transport.map_edits_json ?? transport.map_edits_base64;
  const refs = transport.external_order_members;
  if (refs) {
    assert.ok(!archivedLoader && !inlineEdits);
    const editsValue = JSON.parse(editsData);
    assert.ok(encoded.startsWith("gz.") && editsValue.startsWith("gz."));
    for (const [key, value] of [["extension",encoded],["edits",editsValue]]) {
      const member = Buffer.from(value.slice(3),"base64");
      assert.equal("gz." + member.toString("base64"), value);
      assert.equal(sha(member),refs[key]);
      if (release) assert.equal(refs[key],release.manifestFile("submission/" + orderMemberFile(key)));
    }
    encoded = "ref." + refs.extension;
    editsData = JSON.stringify("ref." + refs.edits);
  }
  // The Fleet-Orders loader's link text (scripts/judge_fleet_orders.py ORDERS_MAP_LINK); the November 27 template has none.
  const loader = template.replace("@BASE_SHA@", publishedBaseHash).replace("@APP_SHA@", appHash)
    .replace("@EXTENSION@", encoded).replace("@BASE_BYTES@", String(publishedBase.length))
    .replace("@MAP_LINK@", "Earlier edition of the factory map")
    .replace("@MAP_EDITS@", () => editsData);
  // Current Pages packaging removes leading ASCII spaces after substituting the payload.
  // The November archive and the earlier inline-array format predate that change.
  const legacySpacing = archivedLoader || (release && inlineEdits);
  const compact = legacySpacing ? loader : loader.replace(/(^|\n) +/g, "$1");
  if (!refs) return compact;
  const startMark = 'const packed = JSON.parse(document.getElementById("fleetMapEdits").textContent);';
  const endMark = 'if (await digest(encoder.encode(expand(application))) !== hashes.offlineSha256)';
  const start = compact.indexOf(startMark), end = compact.indexOf(endMark);
  assert.ok(start > 0 && end > start);
  const members = (await readFile(source("operator_ui/static/fleet_orders_members.js"),"utf8")).replaceAll("\r\n","\n").trim();
  return compact.slice(0,start) + members + "\n" + compact.slice(end);
}

// Since December 4 the stage ships the loader's start script as a file of its own, open-fleet.js, which the
// loader pins with an integrity value (operator_ui/forklift_drive_edition.py). The stage adds text to the
// script at two places: before document.open() (the optional driving edition) and after document.close()
// (the optional factory scenery, scripts/judge_factory_environment.py).
const startScriptFile = "submission/open-fleet.js";
const orderMemberFile = key => "fleet-orders-" + key + ".bin";
const startScriptTag = /<script src="open-fleet\.js" integrity="sha256-([A-Za-z0-9+/]{43}=)" crossorigin="anonymous">/;
function startScript(loader) {
  const opening = "<script>\n(async function openFleetOrders()";
  const start = loader.indexOf(opening), body = start + "<script>\n".length, end = loader.indexOf("\n</script>", body);
  assert.ok(start >= 0 && start === loader.lastIndexOf(opening) && end > body, "Expected one start script in the loader template");
  const script = loader.slice(body, end), open = "document.open();", close = "document.close();";
  const opened = script.indexOf(open), closed = script.indexOf(close);
  assert.ok(opened >= 0 && opened === script.lastIndexOf(open) && closed > opened && closed === script.lastIndexOf(close),
    "Expected one verified document write in the start script");
  return {start, end, head: script.slice(0, opened), write: script.slice(opened, closed + close.length),
    tail: script.slice(closed + close.length)};
}
// What the served start script holds beyond the template's script, at those two places.
function startScriptAdditions(loader, served) {
  const {head, write, tail} = startScript(loader), at = served.indexOf(write, head.length);
  assert.ok(served.startsWith(head) && served.endsWith(tail) && at >= head.length && at === served.lastIndexOf(write)
    && at + write.length <= served.length - tail.length, "The served start script is not the template's script with additions");
  return {before_open: served.slice(head.length, at), after_close: served.slice(at + write.length, served.length - tail.length)};
}
// The served start script and the loader that pins it, rebuilt from the template and the recorded additions.
function pinnedLoader(loader, additions) {
  const {start, end, head, write, tail} = startScript(loader);
  for (const text of [additions.before_open, additions.after_close])
    assert.ok(typeof text === "string" && !text.includes("document.open();") && !text.includes("document.close();"),
      "A start script addition must not write the document");
  const script = Buffer.from(head + additions.before_open + write + additions.after_close + tail);
  const pin = createHash("sha256").update(script).digest("base64");
  return {script, loader: loader.slice(0, start) + '<script src="open-fleet.js" integrity="sha256-' + pin
    + '" crossorigin="anonymous">' + loader.slice(end)};
}

async function captureIdentity(response, evaluate) {
  assert.ok(documentRoutes(url).includes(await evaluate("location.href")), "Compact loader lost the requested route");
  const mainResponse = await response(requestedDocument.href);
  const main = mainResponse.bytes;
  const wrapper = await publicSquareIdentity(main);
  if (wrapper.application_html_sha256 === deskHash) return {...wrapper, transport: "standalone"};
  const html = main.toString("utf8");
  const payload = html.match(/<script id="fleetOrderExtension" type="text\/plain">(gz\.|ref\.)?([A-Za-z0-9+/=]+)<\/script>/);
  const mapEdits = [...html.matchAll(/<script id="fleetMapEdits" type="(application\/json|text\/plain)">([^<]*)<\/script>/g)];
  assert.equal(mapEdits.length,1,"Expected one registered set of rack hooks");
  const [,editType,editPayload] = mapEdits[0];
  const edits = editType === "application/json" ? {map_edits_json:editPayload} : {map_edits_base64:editPayload};
  assert.ok(payload && html.includes('data-base-sha256="' + publishedBaseHash + '"') &&
    html.includes('data-offline-sha256="' + deskHash + '"'), "Unregistered public map loader");
  const manifest = await evaluate(`fetch(new URL('../manifest.json',location.href),{cache:'reload',credentials:'omit'}).then(r=>{if(!r.ok)throw Error('Missing public manifest');return r.json()})`);
  const expected = manifest.files[filename].sha256;
  assert.equal(wrapper.application_html_sha256, expected, "Served loader differs from published manifest");
  assert.equal(manifest.fleet_orders_application_sha256, deskHash);
  assert.equal(manifest.onboard_optics_sha256, sha(opticsReceipt));
  let extensionEncoding = payload[2], external = {};
  if (payload[1] === "ref.") {
    assert.equal(editType,"application/json");
    const changes = JSON.parse(editPayload);
    assert.match(changes,/^ref\.[0-9a-f]{64}$/);
    const refs = {extension:payload[2], edits:changes.slice(4)};
    const [extension, editsMember] = await Promise.all(Object.entries(refs).map(async ([key, pin]) => {
      const file = orderMemberFile(key), href = new URL(file,url).href;
      const fetched = await response(href);
      assert.equal(fetched.url,href);
      assert.equal(sha(fetched.bytes),pin);
      assert.equal(pin,manifest.files["submission/" + file].sha256);
      return fetched.bytes.toString("base64");
    }));
    extensionEncoding = extension;
    edits.map_edits_json = JSON.stringify("gz." + editsMember);
    external = {external_order_members:refs};
  }
  const fetched = await response(new URL("Pallet-Fleet.html", url).href);
  const base = await publicSquareIdentity(fetched.bytes);
  assert.equal(base.application_html_sha256, publishedBaseHash, "Browser fetched a different base map");
  assert.equal(base.application_html_sha256, manifest.files[baseline].sha256);
  const signed = applyPublishedMapEdits(edits);
  const end = signed.indexOf("</body>");
  assert.ok(end >= 0 && end === signed.lastIndexOf("</body>"), "Expected one insertion point");
  const wire = Buffer.from(extensionEncoding, "base64");
  assert.equal(wire.toString("base64"), extensionEncoding, "Noncanonical public extension");
  const extension = payload[1] ? gunzipSync(wire) : wire;
  const assembled = Buffer.concat([signed.subarray(0,end), extension, signed.subarray(end)]);
  assert.equal(sha(assembled), deskHash, "Fetched extension and verified base do not reconstruct the offline page");
  const packed = payload[1] ? {gzip_base64:extensionEncoding, ...external} : {};
  // A loader that pins open-fleet.js: record the script Chrome received and what it adds to the template's script.
  const pinned = html.match(startScriptTag);
  let launcher = null;
  if (pinned) {
    const script = await response(new URL("open-fleet.js", url).href);
    assert.equal(createHash("sha256").update(script.bytes).digest("base64"), pinned[1], "The loader pins another start script");
    assert.equal(manifest.files[startScriptFile].sha256, sha(script.bytes), "Served start script differs from published manifest");
    const template = await loaderFromTemplate({...edits, ...packed}, extension);
    launcher = {url: script.url, sha256: sha(script.bytes), manifest_sha256: manifest.files[startScriptFile].sha256,
      ...startScriptAdditions(template, new TextDecoder("utf-8", {fatal:true}).decode(script.bytes))};
  }
  return {transport: "verified-extension", application_html_sha256: sha(assembled), loader: wrapper,
    requested_url: url, loader_url: mainResponse.url, baseline_url: fetched.url,
    manifest_wrapper_sha256: expected, onboard_optics_sha256: manifest.onboard_optics_sha256,
    baseline: base, ...edits, extension_sha256: sha(extension), ...packed, ...(launcher ? {launcher} : {})};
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

// Execute in the inspected document so the receipt records the actual drawn CSS boxes.
async function observeTourMarker() {
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const ring = document.getElementById("tourSpotlight");
  const targets = [...document.querySelectorAll('[data-tour-target="true"]')];
  if (targets.length !== 1 || !ring?.getClientRects().length) return null;
  const target = targets[0], badge = ring.querySelector("span");
  const box = el => {
    const r = el.getBoundingClientRect();
    return [r.left,r.top,r.right,r.bottom];
  };
  const [left,top,right,bottom] = box(target);
  const ink = getComputedStyle(ring), pointer = getComputedStyle(badge, "::after");
  const badgeBox = badge.getBoundingClientRect();
  const otherControls = new Set();
  for (const fx of [.25,.5,.75]) for (const fy of [.25,.5,.75]) {
    const under = document.elementFromPoint(badgeBox.left+fx*badgeBox.width,badgeBox.top+fy*badgeBox.height);
    const control = under?.closest("button,select,input,a[href],summary");
    if (control && control !== target) otherControls.add(control.id || control.tagName);
  }
  return {
    target:target.id, step:badge.textContent, target_box:[left,top,right,bottom], ring_box:box(ring),
    badge_box:box(badge), badge_over_other_controls:[...otherControls],
    viewport:[document.documentElement.clientWidth,innerHeight],
    focus:document.activeElement.id, scroll_y:scrollY, disabled:target.matches(":disabled"),
    clickable:target.contains(document.elementFromPoint((left+right)/2,(top+bottom)/2)),
    descriptions:(target.getAttribute("aria-describedby")||"").split(/\s+/),
    border_px:parseFloat(ink.borderTopWidth), border:ink.borderTopColor, shadow:ink.boxShadow,
    pointer_visible:pointer.content !== "none" && parseFloat(pointer.borderTopWidth) >= 3,
    pointer_events:ink.pointerEvents, hidden_from_at:ring.getAttribute("aria-hidden"),
    reduced:matchMedia("(prefers-reduced-motion: reduce)").matches,
    animations:ring.getAnimations({subtree:true}).length
  };
}

function checkTourMarker(sample, target, step, reduced) {
  assert.ok(sample, "Missing visible tour marker for " + target);
  assert.deepEqual([sample.target,sample.step,sample.reduced], [target,String(step),reduced]);
  assert.deepEqual([sample.clickable,sample.disabled,sample.pointer_visible,sample.pointer_events,
    sample.hidden_from_at,sample.animations], [true,false,true,"none","true",0]);
  assert.ok(sample.descriptions.includes("tourInstruction"));
  assert.deepEqual(sample.badge_over_other_controls,[], "Step number covers a different control at " + target);
  if (target === "deliveryLiftLink") assert.ok(sample.descriptions.includes("deliveryLiftSource"));
  assert.ok(sample.border_px >= 3 && sample.border === "rgb(255, 208, 110)" &&
    sample.shadow.includes("rgb(22, 28, 32)"), "Missing bright ring or dark separator");
  const [width,height] = sample.viewport;
  const [l,t,r,b] = sample.target_box;
  const expected = [Math.max(3,l-5),Math.max(3,t-5),Math.min(width-3,r+5),Math.min(height-3,b+5)];
  assert.ok(expected.every((v,i)=>Math.abs(v-sample.ring_box[i])<1), "Marker drift at " + target);
  const [x1,y1,x2,y2] = sample.badge_box;
  assert.ok(0 <= x1 && x1 < x2 && x2 <= width && 0 <= y1 && y1 < y2 && y2 <= height,
    "Numbered cue outside viewport at " + target);
  assert.ok(l <= (x1+x2)/2 && (x1+x2)/2 <= r && t <= (y1+y2)/2 && (y1+y2)/2 <= b,
    "Step number is outside its active control at " + target);
}

function checkHandoffs(trial, mobile) {
  const issued = trial.orders;
  assert.deepEqual(issued.map(o => [o.order,o.vehicle,o.to]), [[1,'forklift','shipping'],[2,'forklift-2','packing']]);
  for (const o of issued) {
    const grant = routes.cases.find(r => r.seq === o.seq);
    assert.deepEqual([grant?.vehicle,grant?.origin_station,grant?.destination,grant?.decision,routes.run_id],
      [o.manifest.vehicle_kind,o.from,o.to,o.decision,o.run_id]);
    assert.deepEqual([o.mode,o.decision,o.manifest.cargo_id,o.manifest.mass_kg,o.manifest.source_sha256],
      ['RECORDED_QNX','ADMIT','loaded-pallet',pallet.mass_kg.pallet,cargoHashes[0]]);
  }
  assert.ok(issued[1].requested_at < issued[0].arrived_at && issued[1].arrived_at < issued[0].arrived_at);
  assert.deepEqual(trial.ready.map(btn=>[btn.order,btn.vehicle,btn.text]).sort((a,b)=>a[0]-b[0]),
    [[1,'forklift','Place pallet'],[2,'forklift-2','Place pallet']]);
  for (const btn of trial.ready) {
    const destination = btn.order===1?'Shipping F':'Packing D';
    assert.equal(btn.destination,destination);
    assert.ok(btn.accessible_name.includes(destination) && btn.accessible_name.includes('Order '+btn.order));
  }
  assert.deepEqual(trial.confirmed, mobile ? [2,1] : [1,2]);
  assert.deepEqual(trial.manual_open, false);
  assert.deepEqual(trial.draft, ['scout-visit','packing']);
  assert.deepEqual(trial.ready_after, []);
  assert.deepEqual(trial.shift, {
    initial:[0,0,0], arrived:[0,2,0], placed:[[0,1,1],[0,0,2]], reset:[0,0,0]
  });
  const assistive=trial.announcements;
  assert.deepEqual([assistive.role,assistive.live,assistive.atomic,assistive.same_node],['status','polite','true',true]);
  assert.ok(assistive.messages.length>0 && assistive.messages.every(m=>m.draft==='scout-visit' && m.destination==='packing'));
  const notice=(order,phase)=>`order ${order}, forklift ${order===1?'01 at shipping f':'02 at packing d'}. ${phase}.`;
  const sentences=assistive.messages.flatMap(m=>m.text.trim().toLowerCase().split(/(?<=\.) (?=order \d+,)/));
  assert.deepEqual(sentences,[notice(2,'ready to place'),notice(1,'ready to place'),...trial.confirmed.map(o=>notice(o,'placement complete'))]);
  assert.deepEqual(trial.inputs.filter(e => e.type==='click').map(e=>e.order),trial.confirmed);
  for (const order of trial.confirmed) {
    assert.ok(trial.inputs.some(e=>e.order===order && e.type==='click' && e.trusted));
    assert.ok(trial.inputs.some(e=>e.order===order && e.type===(mobile?'touchstart':'keydown') && e.trusted));
  }
  assert.deepEqual(trial.placed[0].active, [trial.confirmed[1]]);
  assert.deepEqual(trial.placed[0].started, [trial.confirmed[0]]);
  assert.deepEqual(trial.placed.map(e=>e.order.order),trial.confirmed);
  for (const p of trial.placed) {
    assert.deepEqual([p.state,p.cargo], ['Placed',null]);
    assert.equal(p.disabled_during_placement,true);
    assert.ok(p.order.arrived_at <= p.order.placement_started_at && p.order.placement_started_at < p.order.placed_at);
  }
  assert.deepEqual(trial.inventory.map(s=>[s.order,s.vehicle,s.station,s.cargo_id,s.mass_kg,s.height_m]).sort((a,b)=>a[0]-b[0]),
    issued.map(o=>[o.order,o.vehicle,o.to,o.manifest.cargo_id,o.manifest.mass_kg,0]));
}

function checkLog(log, history, inventory) {
  assert.equal(log.schema,'loadwise-shift-log/1');
  assert.equal(log.source_map_sha256,mapHash);
  assert.equal(log.clock,'browser_simulation_seconds');
  assert.deepEqual(log.station_inventory,inventory);
  assert.equal(log.orders.length,history.length);
  for (let i=0;i<history.length;i++) {
    const o=history[i], row=log.orders[i];
    assert.deepEqual([row.order,row.vehicle,row.from,row.to,row.manifest,row.placed_height_m],
      [o.order,o.vehicle,o.from,o.to,o.manifest,o.placed_height_m??null]);
    const {evidence, ...identity} = row.qnx;
    assert.deepEqual(identity,{mode:o.mode,sequence:o.seq,decision:o.decision,run_id:o.run_id});
    if (!release?.archive || evidence) {
      assert.deepEqual(evidence, o.route_evidence);
      assert.ok(evidence, "Current deliveries must retain their verified route evidence");
      if (identity.mode === "RECORDED_QNX") {
        const registered = routes.cases.find(route => route.seq === o.seq);
        const wire = archivedWire.find(exchange => exchange.case === registered.case);
        const fields = wire.command.split(" ");
        assert.deepEqual([fields[2], fields[3], fields[4], fields[5]], [o.run_id, String(o.seq), o.decision, evidence.reason]);
        assert.equal(evidence.guest_decision_ns, Number(fields.at(-1)));
        assert.equal(evidence.host_roundtrip_ns, wire.host_recv_ns - wire.host_send_ns);
        assert.equal(evidence.required_margin_m, registered.required_margin_m);
        if (o.decision === "ADMIT") {
          assert.equal(evidence.distance_m, Number(fields[6]));
          assert.equal(evidence.min_clearance_m, Number(fields[7]));
        }
      }
    }
    for (const event of ['requested','loaded','arrived','placement_started','placed','cancelled']) {
      const value=o[event+'_at']??null;
      assert.equal(row.timeline[event+'_s'],value);
      if(value!==null) assert.ok(value<=log.captured_sim_s);
    }
    assert.equal(row.phase==='placed',o.placed_at!=null);
  }
}

async function verify(record) {
  assert.equal(record.schema, "loadwise-fleet-first-order/1");
  assert.equal(record.page_sha256, appHash);
  assert.equal(record.baseline_sha256, mapHash);
  assert.deepEqual(record.exceptions, []);
  const intro = record.intro;
  assert.equal(intro.wordmark, "LoadWise Rover");
  assert.equal(intro.stripes, 3);
  assert.equal(intro.elevation_wheels, 2);
  assert.equal(intro.exit_animation, "lw-ident-open");
  assert.equal(intro.aria_hidden, "true");
  assert.equal(intro.pointer_events, "none");
  assert.equal(intro.intercepts_pointer, false);
  assert.equal(intro.initial_key, null);
  assert.equal(intro.return_key, "1");
  assert.equal(intro.mounts_on_return, 0);
  assert.equal(intro.reduced_motion, true);
  assert.equal(intro.mounts_with_reduced_motion, 0);
  assert.equal(intro.escape_pressed, true);
  assert.equal(intro.duration_ms, 3900);
  assert.ok(intro.natural_ms >= 3750 && intro.natural_ms < 4300,
    "The observed opening should finish with the 3900 ms animation before its watchdog");
  assert.ok(intro.escape_ms < intro.natural_ms);
  const opening = await readFile(path.join(directory, "desktop-intro.jpg"));
  assert.equal(sha(opening), record.images["desktop-intro.jpg"]);
  assert.deepEqual(jpegSize(opening), [1440,900]);
  if (remote) {
    assert.equal(record.served?.application_html_sha256, appHash);
    if (release)
      assert.equal(record.served.requested_url, release.base + filename, "Online receipt of another address than the map of release " + release.id);
    assert.equal(record.web_entry.control, "deliverySend");
    assert.ok(record.web_entry.requests > 0);
    assert.deepEqual(record.web_entry.optional_downloads, []);
    assert.deepEqual(record.intro.gallery_replay, {label:"Replay logo animation", explicit:true, reduced_motion:true,
      active_animations:0, consumed:true, session_key:"1"});
    if (release) {
      // The release's manifest says how the map was served: a loader in place of the application, and a start
      // script that this loader pins. A receipt of the release records exactly that, so none of the rules below
      // can be skipped by recording another transport.
      const loader = release.manifestFile(filename) !== appHash;
      assert.equal(record.served.transport, loader ? "verified-extension" : "standalone",
        `Release ${release.id} served the map ${loader ? "through a loader" : "whole"}; its receipt records another transport`);
      assert.equal(record.served.launcher !== undefined, Object.hasOwn(release.manifest_observed.files, startScriptFile),
        `The receipt records a start script exactly when the manifest of release ${release.id} lists ${startScriptFile}`);
      for (const key of ["extension","edits"]) {
        assert.equal(Boolean(record.served.external_order_members),Object.hasOwn(release.manifest_observed.files,
          "submission/" + orderMemberFile(key)), "The receipt must identify each external delivery attachment");
      }
    }
    if (record.served.transport === "verified-extension") {
      const transport = record.served;
      assert.equal(transport.onboard_optics_sha256, sha(opticsReceipt));
      assert.ok(documentRoutes(transport.requested_url).includes(transport.loader_url));
      assert.ok(documentRoutes(new URL('Pallet-Fleet.html',transport.requested_url).href).includes(transport.baseline_url));
      assert.equal(transport.baseline.application_html_sha256, publishedBaseHash);
      assert.equal(transport.loader.application_html_sha256, transport.manifest_wrapper_sha256);
      if (release) assert.equal(transport.manifest_wrapper_sha256, release.manifestFile(filename));
      const signed = applyPublishedMapEdits(transport), end = signed.indexOf("</body>");
      assert.ok(end >= 0);
      // A published release is rebuilt from the extension its receipt stored; the checkout's page may be newer.
      let extension;
      if (release) {
        assert.ok(transport.gzip_base64, "A release-bound receipt must store the served extension");
        extension = gunzipSync(Buffer.from(transport.gzip_base64,"base64"));
      } else {
        const application = await readFile(source(filename)), size = application.length - signed.length;
        assert.ok(size > 0);
        extension = application.subarray(end,end+size);
      }
      assert.equal(transport.extension_sha256, sha(extension));
      assert.equal(sha(Buffer.concat([signed.subarray(0,end),extension,signed.subarray(end)])),appHash,
        release ? "The recorded base, hooks and controls must reproduce the published map"
          : "The recorded base, hooks and controls must reproduce the entire current map");
      let servedTemplate = await loaderFromTemplate(transport, extension);
      if (transport.launcher) {
        // The loader pins open-fleet.js. Rebuild both from the template and the additions the receipt recorded:
        // the script must be the one Chrome received and the manifest lists, and the loader must pin exactly it.
        const launcher = transport.launcher, rebuilt = pinnedLoader(servedTemplate, launcher);
        assert.deepEqual(Object.keys(launcher).sort(), ["after_close","before_open","manifest_sha256","sha256","url"]);
        assert.equal(launcher.url, new URL("open-fleet.js", transport.requested_url).href);
        assert.equal(sha(rebuilt.script), launcher.sha256, "Start script must match its template and recorded additions");
        assert.equal(launcher.sha256, launcher.manifest_sha256);
        if (release) assert.equal(launcher.manifest_sha256, release.manifestFile(startScriptFile));
        servedTemplate = rebuilt.loader;
      }
      assert.equal(transport.loader.application_html_sha256, sha(servedTemplate), "Loader must match its versioned template");
    } else assert.equal(record.served.transport, "standalone");
  }
  assert.equal(record.placement.order.decision, "ADMIT");
  assert.equal(record.placement.order.to, "shipping");
  assert.equal(record.placement.order.manifest.cargo_id, "loaded-pallet");
  assert.ok(record.placement.order.placed_at > record.placement.order.arrived_at);
  assert.equal(record.placement.fork_state, "Placed");
  assert.equal(record.placement.freight_aboard, null);
  assert.match(record.placement.after_feedback, /placed/i);
  if (!release?.archive || record.placement.itinerary) {
    const [atReceiver, placed] = record.placement.itinerary;
    assert.equal(atReceiver.phase, "Ready to unload");
    assert.equal(placed.phase, "Placed");
    for (const sample of [atReceiver, placed]) {
      assert.deepEqual([sample.shown, sample.from, sample.to, sample.ticket, sample.vehicle],
        [true, "Packing handoff · D", "Shipping F", "Order 1", "Forklift 01"]);
    }
  }
  const pendingLog=record.placement.pending_export;
  checkLog(pendingLog.log, pendingLog.orders, []);
  assert.ok(pendingLog.log.orders[0].timeline.arrived_s!=null && pendingLog.log.orders[0].timeline.placed_s===null);
  const finalBytes=await readFile(path.join(directory,'shift-log.json'));
  assert.equal(record.shift_export.filename,'loadwise-shift-log.json');
  assert.equal(sha(finalBytes),record.shift_export.sha256);
  const desktopHandoffs=record.views.desktop.handoffs;
  checkLog(JSON.parse(finalBytes),desktopHandoffs.placed.map(p=>p.order),desktopHandoffs.inventory);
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
    checkHandoffs(view.handoffs, mobile);
    const tour = view.handoffs.tour;
    const shiftTour = tour.public_shift_tour;
    const tourSheet = "submission/fleet-tour.css";
    if (release) assert.equal(Boolean(shiftTour), Object.hasOwn(release.manifest_observed.files, tourSheet),
      "The public entrance tour must match the edition that release " + release.id + " served");
    if (shiftTour) {
      assert.equal(shiftTour.map_query, "?drive=curves");
      assert.match(shiftTour.sheet_sha256, /^[0-9a-f]{64}$/);
      if (release) assert.equal(shiftTour.sheet_sha256, release.manifestFile(tourSheet));
      assert.deepEqual(shiftTour.steps, ["1 of 6 · Find a carton", "2 of 6 · Dispatch a vehicle",
        "3 of 6 · Open a front camera", "4 of 6 · Track one truck or the fleet",
        "5 of 6 · Stop and resume", "6 of 6 · Inspect the QNX proof"]);
      assert.deepEqual(shiftTour.finish, {closed:true, focus:"tourStart", orders:0});
    }
    // The November archive's receipt describes a published map that predates named pins (release.archive).
    if (!release?.archive || tour.assigned_pins) {
      assert.deepEqual(tour.assigned_pins, [
        {vehicle:"forklift", painted_name:'"Forklift 01"', visible:true},
        {vehicle:"forklift-2", painted_name:'"Forklift 02"', visible:true}
      ], name + " selected map pins after each delivery");
    }
    assert.deepEqual(tour.available, {label:"Take a tour", visible:true, closed:true, orders:0});
    assert.deepEqual(tour.skip, {closed:true, focus:"tourStart", orders:0, tagged:0, marker_visible:false});
    assert.deepEqual(tour.guidance.map(s => [s.heading, s.focus, s.orders]), [
      ["1 of 3 · Send a pallet","deliverySend",0],
      ["2 of 3 · Assign the second forklift","deliveryTo",1],
      ["3 of 3 · Inspect a QNX decision","deliveryLiftLink",2]
    ]);
    assert.deepEqual(tour.entry_focus, ["tourStep","tourStep"]);
    assert.deepEqual(tour.study_visible, [false,false,true]);
    const stages = [["deliverySend",1],["deliveryTo",2],["deliverySend",2],["deliveryLiftLink",3]];
    assert.equal(tour.highlights.length,stages.length);
    stages.forEach(([target,step],i)=>checkTourMarker(tour.highlights[i],target,step,mobile));
    assert.equal(tour.highlights[0].focus,"tourStep","Deep-link launch should leave context focused");
    assert.equal(tour.highlights[2].focus,"deliveryTo","Choosing a destination should retain keyboard focus");
    assert.ok(tour.resize_observers.opened >= 1);
    assert.equal(tour.resize_observers.disconnected,tour.resize_observers.opened,"Closed tour retained its observation");
    assert.deepEqual(tour.study_description_after,["deliveryLiftSource"]);
    if(mobile){
      checkTourMarker(tour.after_scroll,"deliverySend",1,true);
      assert.ok(Math.abs(tour.after_scroll.scroll_y-tour.highlights[0].scroll_y)>25);
    }
    assert.equal(tour.source.href, "Twin-Mobile-Pick.html?case=offset");
    assert.equal(tour.source.target, "_blank");
    assert.match(tour.source.description, /Recorded QNX experiment/);
    assert.equal(tour.source.title, "Two-truck pallet transfer · LoadWise Rover");
    assert.deepEqual(tour.source.opened, {key:"offset", run:mobilePick.cases["native-offset"].run_id});
    assert.deepEqual(tour.finish, {closed:true, focus:"tourStart", orders:2, tagged:0, marker_visible:false});
    for (const id of ["tourEnd","tourStart","tourFocus","deliverySend","deliveryLiftLink"]) {
      const type = mobile ? "touchstart" : "keydown";
      assert.ok(tour.inputs.some(e => e.id === id && e.type === type && e.trusted), name + " genuine tour interaction on " + id);
    }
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
    if (!release?.archive || view.itinerary) {
      const upper = "Storage A · upper shelf (" + Math.round(view.orders[1].manifest.height_m * 1000) + " mm)";
      for (const [draft, assigned, order, from, to, name] of [
        [view.itinerary.pallet, view.itinerary.first, view.orders[0], "Packing handoff · D", "Shipping F", "Forklift 01"],
        [view.itinerary.case, view.itinerary.second, view.orders[1], "Production conveyor · B", upper, "Endurance 02"]
      ]) {
        for (const sample of [draft, assigned]) {
          assert.deepEqual([sample.shown, sample.from, sample.to, sample.vehicle], [true, from, to, name]);
        }
        assert.deepEqual([draft.ticket, draft.phase, assigned.ticket], ["Vehicle", "", "Order " + order.order]);
        assert.ok(assigned.phase, "The accepted order shows a handling or movement state");
      }
      const blocked = view.handoffs.no_vehicle;
      assert.equal(blocked.shown, false, "Do not show an old route when both forklifts are committed");
      assert.equal(blocked.send_disabled, true);
      assert.equal(blocked.notice_visible, true);
      assert.match(blocked.notice, /No available vehicle/);
      assert.deepEqual(view.itinerary.workspace,
        {dialog:"deliveryCartonDialog", focus_inside:true, dispatch_preview_inside:false},
        "The rack workspace must focus its own controls and exclude the dispatch itinerary");
    }
    if (!release?.archive || view.locate) {
      assert.equal(view.locate.length, 2);
      view.locate.forEach((sample, i) => {
        assert.equal(sample.focused_on_map_after_send, false, "Dispatch unexpectedly moved focus to the map");
        assert.equal(sample.before, i === 0 ? "A" : "F");
        assert.deepEqual([sample.after, sample.selected, sample.focused_vehicle],
          [null, view.orders[i].vehicle, view.orders[i].vehicle], "Find on map must reveal and focus the assigned vehicle");
      });
    }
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
    for (const stage of ["ready", "assigned", "handoffs", "tour"]) {
      const image = name + "-" + stage + ".jpg";
      const bytes = await readFile(path.join(directory, image));
      assert.equal(sha(bytes), record.images[image]);
      assert.deepEqual(jpegSize(bytes), [width, height]);
    }
  }
}

if (python?.startsWith("--check")) {
  // Every registered online receipt of this check, each against its own release, or only the one given.
  const receipts = !published ? [{receipt: path.join(directory, "browser.json")}]
    : chrome ? [{receipt: path.join(directory, "browser.json"), release: published.releaseOf(path.join(directory, "browser.json"))}]
    : published.observations("check_pallet_quick.mjs");
  for (const observation of receipts) {
    directory = path.dirname(observation.receipt);
    if (observation.release) {
      observe(observation.release);
      for (const page of [filename, baseline]) await release.drift(page);
    }
    await verify(await readJson(observation.receipt));
    console.log("PASS first-order desktop/phone visits, two recorded QNX routes and one clicked rack address per visit"
      + (release ? ` (release ${release.id})` : ""));
  }
  process.exit(0);
}
assert.ok(python && chrome, "PYTHON CHROME [URL] [OUT] | --check | --check-public [OUT]");
if (remote) (await publishedReleases()).guardOutput(path.join(directory, "browser.json"));
await mkdir(directory, {recursive: true});
const record = {schema: "loadwise-fleet-first-order/1", page_sha256: deskHash, baseline_sha256: baselineHash, views: {}, images: {}};
await withBrowser(python, chrome, async ({cdp, evaluate, info, exceptions, onEvent}) => {
  record.browser = info.product;
  const responses = new Map();
  let entryRequests = null;
  if (remote) {
    onEvent("Network.requestWillBeSent", ({request}) => {
      if (entryRequests && /^https?:\/\//.test(request.url)) entryRequests.add(new URL(request.url).pathname);
    });
    await cdp("Network.enable");
    // Copy each original response before Blink evicts the large base from its inspector cache.
    // Continue with the original status, headers and bytes; the application performs its own verification.
    const watched = [...[requestedDocument.href, new URL("Pallet-Fleet.html", url).href].flatMap(documentRoutes),
      ...["open-fleet.js",orderMemberFile("extension"),orderMemberFile("edits")].map(file=>new URL(file,url).href)];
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
    const routes = new URL(href).pathname.endsWith(".html") ? documentRoutes(href) : [href];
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
  async function tabToSelector(selector) {
    for (let i = 0; i < 105; i++) {
      if (await evaluate(`document.activeElement.matches(${JSON.stringify(selector)})`)) return i;
      await key("Tab", "Tab", 9);
    }
    throw Error("Keyboard focus never reached " + selector);
  }
  const tabTo = id => tabToSelector('#' + id);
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
    const auditEntry = remote && readyControl === "deliverySend" && !record.web_entry;
    if (auditEntry) entryRequests = new Set();
    await cdp("Page.navigate", {url: page});
    await waitForDesk(readyControl, readyControl);
    if (auditEntry) {
      record.web_entry = {control: readyControl, requests: entryRequests.size,
        optional_downloads: [...entryRequests].filter(p => p.includes("/shipping-loaded-turn/") || /\.(zip|xz|exe|msi)$/i.test(p))};
      assert.deepEqual(record.web_entry.optional_downloads, []);
      entryRequests = null;
    }
    assert.equal((await history()).length, 0);
  }
  function entry(button) {
    return evaluate(`(()=>{const b=document.getElementById(${JSON.stringify(button)}).getBoundingClientRect();
      const visible=[...document.querySelectorAll('button,select,a[href],summary')].filter(e=>{
        const r=e.getBoundingClientRect(), l=Math.max(r.left,0), t=Math.max(r.top,0), right=Math.min(r.right,innerWidth), bottom=Math.min(r.bottom,innerHeight);
        return right>l && bottom>t && e.contains(document.elementFromPoint((l+right)/2,(t+bottom)/2));});
      return {submit_y:b.top,submit_bottom:b.bottom,viewport_controls:visible.length,horizontal_overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth),map_height:document.getElementById("map").getBoundingClientRect().height}})()`);
  }
  function itinerary() {
    return evaluate(`(()=>{const $=id=>document.getElementById(id);
      if(!$("deliveryTrip").checkVisibility()) return {shown:false,send_disabled:$("deliverySend").disabled,
        notice_visible:$("deliveryFeedback").getBoundingClientRect().width>1,notice:$("deliveryFeedback").innerText};
      return {shown:true,from:$("tripFrom").innerText,to:$("tripTo").innerText,vehicle:$("tripVehicle").innerText,
        ticket:$("tripTicket").textContent,phase:$("tripPhase").textContent};
    })()`);
  }
  async function waitOrder(count) {
    return untilMoment(async () => {const jobs = await history(); return jobs.length === count ? jobs : false;}, count + " dispatched orders");
  }
  async function locateFromSection(section, mobile) {
    const focusedOnMap = await evaluate("document.getElementById('map').contains(document.activeElement)");
    await choose("fleetSection", section);
    const before = await evaluate("squareFleetInspection().section");
    if (mobile) await press("deliveryLocate", true);
    else { await tabTo("deliveryLocate"); await key("Enter", "Enter", 13); }
    const result = await evaluate(`(() => {
      const s = squareFleetInspection();
      return {after:s.section, selected:s.selected, focused_vehicle:document.activeElement.dataset.fleetActor || null};
    })()`);
    return {before, focused_on_map_after_send:focusedOnMap, ...result};
  }
  async function downloadShiftLog() {
    const folder=await mkdtemp(path.join(tmpdir(),'loadwise-shift-download-'));
    const filename='loadwise-shift-log.json', file=path.join(folder,filename);
    try {
      await cdp('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:folder});
      await press('deliveryAdvanced',false,true,'summary');
      const snapshot=await evaluate('squareFleetInspection()');
      await press('saveShiftLog',false);
      const bytes=await untilMoment(async()=>{
        try { return await readFile(file); }
        catch(e) { if(e.code==='ENOENT')return false; throw e; }
      },'browser download of '+filename);
      const log=JSON.parse(bytes);
      checkLog(log,snapshot.history,snapshot.station_inventory);
      await press('deliveryAdvanced',false,true,'summary');
      return {bytes,filename,log,orders:snapshot.history};
    } finally {
      await cdp('Browser.setDownloadBehavior',{behavior:'default'});
      await unlink(file).catch(e=>{if(e.code!=='ENOENT')throw e;});
      await rmdir(folder);
    }
  }
  async function testConcurrentHandoffs(name, mobile) {
    await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:mobile?"reduce":"no-preference"}]});
    await open(url,'deliverySend');
    const totals = () => evaluate(`["shiftMoving","shiftUnload","shiftPlaced"].map(id=>
      Number(document.getElementById(id).textContent))`);
    const shift = {initial:await totals(), placed:[]};
    const available = await evaluate(`(()=>{const b=document.getElementById('tourStart'),r=b.getBoundingClientRect();
      const x=r.left+r.width/2,y=r.top+r.height/2;
      return {label:b.textContent,visible:y>=0&&y<innerHeight&&b.contains(document.elementFromPoint(x,y)),
        closed:document.getElementById('deliveryTour').hidden,orders:squareFleetInspection().history.length};})()`);
    let publicTour;
    // Visit the public entrance. The driving edition's six-step tour and the base
    // map's delivery exercise have separate controls and must each be run on its own page.
    if (remote) {
      await open(new URL("../",url).href,"deliverySend");
      await activate("tourStart");
      const sheet = await evaluate("document.querySelector('link[href=\"fleet-tour.css\"]')?.integrity");
      if (sheet) {
        assert.match(sheet, /^sha256-[A-Za-z0-9+/]{43}=$/);
        publicTour = {map_query:await evaluate("location.search"), sheet_sha256:Buffer.from(sheet.slice(7), "base64").toString("hex"), steps:[]};
        for (let step = 1; step <= 6; step++) {
          const heading = await untilMoment(async () => {
            const text = await evaluate("document.getElementById('tourStep').textContent.trim()");
            return text.startsWith(step + " of 6") && text;
          }, "public tour step " + step);
          publicTour.steps.push(heading);
          await activate("tourNext");
        }
        publicTour.finish = await evaluate("({closed:deliveryTour.hidden,focus:document.activeElement.id,orders:squareFleetInspection().history.length})");
        await open(url, "deliverySend");
        await activate("tourStart");
      }
    } else {
      const guided = new URL(url);
      guided.searchParams.set("tour","1");
      await open(guided.href,"deliverySend");
    }
    const tour = {available, entry_focus:[await focused()], guidance:[], study_visible:[], highlights:[]};
    if (publicTour) tour.public_shift_tour = publicTour;
    const sampleMarker = async id => {
      const shot = await untilMoment(async()=>{
        const sample = await evaluate("(" + observeTourMarker.toString() + ")()");
        return sample?.target === id ? sample : null;
      }, "visible guide at " + id);
      return shot;
    };
    tour.highlights.push(await sampleMarker("deliverySend"));
    await screenshot(name+"-tour.jpg");
    if(mobile){
      // Scroll while the target stays visible. The marker must track it without moving focus.
      await evaluate(`scrollBy({top:scrollY>60?-48:48,behavior:"instant"})`);
      tour.after_scroll=await sampleMarker("deliverySend");
    }
    await evaluate(`window.tourInputs=[];for(const type of ['touchstart','keydown'])document.addEventListener(type,e=>{
      if (type==='keydown'&&e.key!=='Enter')return;
      if (['tourStart','tourFocus','tourEnd','deliverySend','deliveryLiftLink'].includes(e.target.id))
        window.tourInputs.push({type,id:e.target.id,trusted:e.isTrusted});
    },{capture:true,passive:true});`);
    async function activate(id) {
      if (mobile) await press(id,true);
      else {await tabTo(id);await key("Enter","Enter",13);}
    }
    const closed = () => evaluate(`({closed:document.getElementById('deliveryTour').hidden,
      focus:document.activeElement.id,orders:squareFleetInspection().history.length,
      tagged:document.querySelectorAll('[data-tour-target="true"]').length,
      marker_visible:!!document.getElementById('tourSpotlight')?.getClientRects().length})`);
    async function showControl() {
      await activate("tourFocus");
      tour.guidance.push(await evaluate(`({heading:document.getElementById('tourStep').textContent,
        focus:document.activeElement.id,orders:squareFleetInspection().history.length})`));
      tour.study_visible.push(await evaluate("document.getElementById('deliveryLiftLink').getClientRects().length > 0"));
    }
    await activate("tourEnd");
    tour.skip = await closed();
    await evaluate(`(() => {
      const {observe,disconnect}=ResizeObserver.prototype, owners=new WeakSet();
      window.tourObservers={opened:0,disconnected:0};
      ResizeObserver.prototype.observe=function(el,...args){
        if(el.id==='deliveryDesk'&&!owners.has(this)) {
          owners.add(this);
          window.tourObservers.opened++;
        }
        return observe.call(this,el,...args);
      };
      ResizeObserver.prototype.disconnect=function(){
        if(owners.delete(this)) window.tourObservers.disconnected++;
        return disconnect.call(this);
      };
      window.removeTourProbe=()=>Object.assign(ResizeObserver.prototype,{observe,disconnect});
    })()`);
    await activate("tourStart");
    tour.entry_focus.push(await focused());
    await evaluate(`window.handoffInputs=[]; window.openedManual=false;
      const notice=document.getElementById('deliveryHandoffStatus');
      window.handoffNotice=notice; window.handoffMessages=[];
      new MutationObserver(()=>window.handoffMessages.push({text:notice.textContent,
        draft:document.getElementById('deliveryLoad').value,destination:document.getElementById('deliveryTo').value}))
        .observe(notice,{childList:true,subtree:true,characterData:true});
      document.getElementById('deliveryAdvanced').addEventListener('toggle',e=>{if(e.newState==='open')window.openedManual=true});
      for(const type of ['click','touchstart','keydown'])document.addEventListener(type,e=>{
        const b=e.target.closest('#deliveryHandoffs button[data-handoff-order]');
        if(b)window.handoffInputs.push({order:Number(b.dataset.handoffOrder),type:e.type,trusted:e.isTrusted});
      },{capture:true,passive:true});`);
    await showControl();
    async function selectedPinAfterOrder(count) {
      await waitOrder(count);
      return evaluate(`(() => {
        const pin = document.querySelector('#fleetLayer .fleetCarPin[aria-pressed="true"]');
        if (!pin) return null;
        const label = getComputedStyle(pin, '::before');
        return {vehicle:pin.dataset.fleetActor, painted_name:label.content,
          visible:pin.checkVisibility() && label.display !== 'none' && label.visibility === 'visible'};
      })()`);
    }
    await activate('deliverySend');
    tour.assigned_pins = [await selectedPinAfterOrder(1)];
    tour.highlights.push(await sampleMarker("deliveryTo"));
    await showControl();
    await choose('deliveryTo','packing');
    tour.highlights.push(await sampleMarker("deliverySend"));
    await activate('deliverySend');
    tour.assigned_pins.push(await selectedPinAfterOrder(2));
    tour.highlights.push(await sampleMarker("deliveryLiftLink"));
    await showControl();
    tour.source = await evaluate(`(()=>{const a=document.getElementById('deliveryLiftLink');return {
      href:a.getAttribute('href'),target:a.target,description:a.getAttribute('aria-describedby').split(/\\s+/)
        .map(id=>document.getElementById(id).textContent).join(' ')}
    })()`);
    const expectedSource = new URL(tour.source.href,url);
    await activate("deliveryLiftLink");
    const sourceTab = await untilMoment(async()=>(await cdp("Target.getTargets")).targetInfos.find(t=>
      t.type==="page" && documentRoutes(expectedSource.href).includes(t.url) && t.title.includes("LoadWise Rover")),
      "misaligned-pallet study in a separate tab");
    tour.source.title = sourceTab.title;
    const {sessionId} = await cdp("Target.attachToTarget",{targetId:sourceTab.targetId,flatten:false});
    let observed;
    const unlisten = onEvent("Target.receivedMessageFromTarget", e => {
      if (e.sessionId === sessionId) {
        const reply = JSON.parse(e.message);
        if (reply.id === 1) observed = reply;
      }
    });
    try {
      await cdp("Target.sendMessageToTarget",{sessionId,message:JSON.stringify({
        id:1,method:"Runtime.evaluate",params:{
          expression:`new Promise((resolve,reject)=>{
            const deadline=performance.now()+10000;
            function ready(){
              if(window.twinMobileInspection){const {key,run}=window.twinMobileInspection();resolve({key,run});}
              else if(performance.now()>=deadline)reject(Error('Study data never loaded'));
              else setTimeout(ready,50);
            }
            ready();
          })`,returnByValue:true,awaitPromise:true
        }
      })});
      const reply = await untilMoment(()=>observed,"opened study's selected native run");
      assert.ok(!reply.error && !reply.result.exceptionDetails,"Study did not expose its registered replay");
      tour.source.opened = reply.result.result.value;
    } finally {
      unlisten();
      await cdp("Target.closeTarget",{targetId:sourceTab.targetId});
    }
    await activate("tourEnd");
    tour.finish = await closed();
    tour.resize_observers=await evaluate("window.removeTourProbe();window.tourObservers");
    tour.study_description_after=await evaluate("document.getElementById('deliveryLiftLink').getAttribute('aria-describedby').split(/\\s+/)");
    tour.inputs = await evaluate("window.tourInputs");
    // Both forklifts still own their cargo. A new draft must clear the last order's itinerary.
    await choose('deliveryTo','dispatch');
    const noVehicle = await itinerary();
    // Editing another task breaks any implicit link to the most recently submitted load.
    await choose('deliveryLoad','scout-visit');
    await choose('deliveryTo','packing');
    const buttons = () => evaluate(`[...document.querySelectorAll('#deliveryHandoffs button[data-handoff-order]')]
      .filter(b=>!b.hidden&&!b.disabled&&b.getClientRects().length).map(b=>({order:Number(b.dataset.handoffOrder),
        vehicle:b.dataset.handoffVehicle,text:b.textContent.trim(),accessible_name:b.getAttribute('aria-label'),
        destination:b.closest('li').querySelector('strong').textContent.trim()}))`);
    const ready=await until(async()=>{const opts=await buttons();return opts.length===2?opts:false;},'both loaded forklifts ready for individual handoff');
    shift.arrived = await totals();
    const confirmed=mobile?[2,1]:[1,2];
    const trial={orders:await history(),ready,confirmed,placed:[],tour,shift,no_vehicle:noVehicle};
    await evaluate(`document.getElementById('deliveryHandoffs').scrollIntoView({block:'center',behavior:'instant'})`);
    await screenshot(name+'-handoffs.jpg');
    for(const id of confirmed){
      const selector='button[data-handoff-order="'+id+'"]';
      if(mobile) await press('deliveryHandoffs',true,true,selector);
      else {await tabToSelector('#deliveryHandoffs '+selector);await key('Enter','Enter',13);}
      const disabled=await untilMoment(()=>evaluate(`document.querySelector('#deliveryHandoffs ${selector}')?.disabled===true`),'repeated placement disabled');
      const placed=await untilMoment(()=>evaluate(`(()=>{const s=squareFleetInspection(),order=s.history.find(o=>o.order===${id}),v=s.vehicles.find(v=>v.id===order.vehicle);
        return order.placed_at==null?false:{order,state:v.state,cargo:v.cargo_aboard,started:s.history.filter(o=>o.placement_started_at!=null).map(o=>o.order)};})()`),'handoff completed for order '+id);
      placed.active=(await buttons()).map(b=>b.order);
      placed.disabled_during_placement=disabled;
      trial.placed.push(placed);
      shift.placed.push(await totals());
    }
    trial.inventory=await evaluate('squareFleetInspection().station_inventory');
    trial.ready_after=await buttons();
    trial.manual_open=await evaluate("window.openedManual || document.getElementById('deliveryAdvanced').open");
    trial.draft=[await readValue('deliveryLoad'),await readValue('deliveryTo')];
    trial.inputs=await evaluate('window.handoffInputs');
    trial.announcements=await evaluate(`({role:handoffNotice.getAttribute('role'),live:handoffNotice.getAttribute('aria-live'),
      atomic:handoffNotice.getAttribute('aria-atomic'),same_node:handoffNotice===document.getElementById('deliveryHandoffStatus'),messages:window.handoffMessages})`);
    if(!mobile){
      const {bytes,filename}=await downloadShiftLog();
      await writeFile(path.join(directory,'shift-log.json'),bytes);
      record.shift_export={filename,sha256:sha(bytes)};
    }
    await press("deliveryAdvanced",mobile,true,"summary");
    await activate("fleetReset");
    await untilMoment(async()=>(await history()).length===0,"reset both completed jobs");
    shift.reset = await totals();
    checkHandoffs(trial,mobile);
    return trial;
  }
  async function checkOpening() {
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
          elevation_wheels:el.querySelectorAll('.lw-ident-machine use[href="#lwIdentWheel"]').length,exit_animation:style.animationName,
          duration_ms:parseFloat(style.animationDuration)*1000,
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
    await go(url);
    record.intro = await logo(true);
    record.intro.entry = remote ? "direct public fleet map" : "offline fleet map";
    await screenshot("desktop-intro.jpg");
    const natural = await gone();
    assert.equal(natural.mounts, 1);
    record.intro.natural_ms = natural.ms;
    await go(url);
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
      // Resolve the site's own entrance from the map page, so a project path (/loadwise-rover/) also works.
      await go(new URL("../showroom.html",url).href);
      const label = await untilMoment(() => evaluate(`(()=>{const link=document.querySelector('footer a[href="?intro=replay"]');
        if(!link)return null;link.focus();return link.innerText})()`), "gallery replay link");
      await key("Enter", "Enter", 13);
      await logo(false);
      record.intro.gallery_replay = await evaluate(`({explicit:document.querySelector('[data-loadwise-intro]').hasAttribute('data-requested'),
        active_animations:document.querySelector('[data-loadwise-intro]').getAnimations({subtree:true}).length,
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
    current.itinerary = {pallet:await itinerary()};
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
    current.itinerary.first = await itinerary();
    current.locate = [await locateFromSection("A", mobile)];
    current.upper_shelf_actions = [];
    assert.notEqual(await readValue("deliveryLoad"), "parts-case");
    await choose("deliveryLoad", "parts-case");
    current.upper_shelf_actions.push("Select Parts case");
    assert.notEqual(await readValue("deliveryTo"), "storage-raised");
    await choose("deliveryTo", "storage-raised");
    current.itinerary.case = await itinerary();
    current.upper_shelf_actions.push("Select upper shelf at Storage A");
    await press("deliverySend", mobile);
    current.upper_shelf_actions.push("Send order");
    current.orders = await waitOrder(2);
    current.itinerary.second = await itinerary();
    current.locate.push(await locateFromSection("F", mobile));
    current.feedback = await evaluate("document.getElementById('deliveryFeedback').innerText");
    await evaluate("scrollTo({top:0,behavior:'instant'})");
    await screenshot(name + "-assigned.jpg");
    current.input_log = await evaluate("window.quickVisitInputs");
    await press("deliveryCartons", mobile);
    current.itinerary.workspace = await evaluate(`(() => {const modal=document.querySelector('dialog:modal');
      return {dialog:modal?.id,focus_inside:modal?.contains(document.activeElement),
        dispatch_preview_inside:modal?.contains(document.getElementById('deliveryTrip'))};})()`);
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
      const pending = await downloadShiftLog();
      const atReceiver = await itinerary();
      await press("deliveryPlace", false);
      const delivered = await until(() => evaluate(`(()=>{const s=squareFleetInspection();const o=s.history[0],v=s.vehicles.find(a=>a.id===o?.vehicle);
        return o?.placed_at!=null && v.state==='Placed'?{order:o,fork_state:v.state,freight_aboard:v.cargo_aboard,
          after_feedback:document.getElementById('deliveryFeedback').innerText}:null})()`), "browser pallet placed on receiver");
      record.placement = delivered;
      record.placement.itinerary = [atReceiver, await itinerary()];
      record.placement.pending_export = {log:pending.log,orders:pending.orders};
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
    current.handoffs=await testConcurrentHandoffs(name,mobile);
  }
  record.exceptions = exceptions;
});
assert.equal(sha(await readFile(source(filename))), deskHash, "Page changed during the visit; repeat on the final build");
await verify(record);
await writeFile(path.join(directory, "browser.json"), JSON.stringify(record, null, 2) + "\n");
console.log("PASS first-order journey with trusted inputs, retained jobs and matching rack replay");
