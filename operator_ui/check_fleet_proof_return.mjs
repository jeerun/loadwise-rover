// Dispatch once. Inspect the proof by keyboard, including a linked study, and return to the same shift.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {writeFile} from "node:fs/promises";
import {resolve} from "node:path";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, stage, receipt, published] = process.argv.slice(2);
assert.ok(python && chrome && stage, "Usage: <python> <chrome> <staged site> [receipt.json] [public site URL]");
await withBrowser(python, chrome, async ({origin, cdp, evaluate, info, exceptions}) => {
  const root = new URL(published || origin);
  const wait = (expression, label) => until(() => evaluate(expression).catch(() => false), label, 60000);
  const readShift = () => evaluate(`({
    edition: document.documentElement.dataset.driveEdition,
    url: location.href,
    stop: !!document.querySelector("#fleetMapTruckStop"),
    orders: squareFleetInspection().history.map(o => [o.order, o.vehicle, o.to, o.seq, o.decision])
  })`);
  async function key(name) {
    for (const type of ["keyDown", "keyUp"]) {
      await cdp("Input.dispatchKeyEvent", {type, key:name, code:name,
        windowsVirtualKeyCode:name === "Enter" ? 13 : 27,
        ...(name === "Enter" && type === "keyDown" ? {text:"\r"} : {})});
    }
  }
  async function enter(element) {
    await evaluate(element + ".focus()");
    await key("Enter");
  }
  async function activate(element, touch = false) {
    const point = await wait(`(() => { const el = ${element}; if (!el) return false;
      el.scrollIntoView({block:"center", behavior:"instant"});
      const box = el.getBoundingClientRect(), x = box.left + box.width/2, y = box.top + box.height/2;
      if (!el.contains(el.ownerDocument.elementFromPoint(x, y))) return false;
      const frame = el.ownerDocument.defaultView.frameElement?.getBoundingClientRect();
      return {x:x + (frame?.left || 0), y:y + (frame?.top || 0)}; })()`, "reachable " + element);
    if (touch) {
      await cdp("Input.dispatchTouchEvent", {type:"touchStart", touchPoints:[point]});
      await cdp("Input.dispatchTouchEvent", {type:"touchEnd", touchPoints:[]});
    } else for (const type of ["mousePressed", "mouseReleased"]) {
      await cdp("Input.dispatchMouseEvent", {type, button:"left", clickCount:1, ...point});
    }
  }
  async function openProof() {
    await enter("document.getElementById('controlRoomProof')");
    await wait("document.querySelector('#fleetProofDialog[open] iframe')?.contentDocument?.getElementById('fleet-link')",
      "proof header inside the live shift");
  }
  const returned = () => wait("!document.querySelector('#fleetProofDialog') && !history.state?.fleetProof", "returned to map");
  await cdp("Emulation.setDeviceMetricsOverride", {width:1440, height:900, deviceScaleFactor:1, mobile:false});
  await cdp("Page.navigate", {url:root.href});
  await wait("document.documentElement.dataset.driveEdition && window.squareFleetInspection && !deliverySend.disabled", "driving edition");
  await activate("document.getElementById('deliverySend')");
  await wait("squareFleetInspection().history.length === 1", "accepted dispatch");
  const initial = await readShift();
  assert.ok(initial.stop && initial.orders[0][4] === "ADMIT");
  const inner = "document.querySelector('#fleetProofDialog iframe').contentDocument";
  await openProof();
  await enter(inner + ".getElementById('fleet-link')");
  await returned();
  assert.deepEqual(await readShift(), initial);
  assert.equal(await evaluate("document.activeElement.id"), "controlRoomProof");
  await openProof();
  await enter(inner + ".getElementById('freshness-check')");
  await wait(inner + ".getElementById('routeCheck')?.dataset.decision === 'ADMIT'", "linked route evidence");
  await enter(inner + ".getElementById('agePastLimit')");
  await wait(inner + ".getElementById('routeCheck')?.dataset.decision === 'HOLD'", "stale route held");
  await key("Escape");
  await returned();
  assert.deepEqual(await readShift(), initial);
  await openProof();
  await cdp("Runtime.evaluate", {expression:"history.back()"});
  await returned();
  assert.deepEqual(await readShift(), initial);
  await cdp("Emulation.setDeviceMetricsOverride", {width:390, height:844, deviceScaleFactor:1, mobile:true});
  await cdp("Emulation.setTouchEmulationEnabled", {enabled:true, maxTouchPoints:5});
  await activate("document.getElementById('controlRoomProof')", true);
  await wait(inner + "?.getElementById('fleet-link')", "touch proof header");
  await activate(inner + ".getElementById('fleet-link')", true);
  await returned();
  assert.deepEqual(await readShift(), initial);
  await cdp("Page.navigate", {url:new URL("submission/QNX-Coverage.html", root).href});
  await wait("document.getElementById('fleet-link')?.search === '?drive=curves'", "standalone map destination");
  // Navigate from a fresh bookmark without a prior running map in this tab's history.
  await cdp("Page.navigate", {url:"about:blank"});
  await cdp("Page.navigate", {url:new URL("submission/QNX-Coverage.html", root).href});
  await wait("document.getElementById('fleet-link')", "bookmarked proof");
  await cdp("Page.resetNavigationHistory");
  await enter("document.getElementById('fleet-link')");
  await wait("document.documentElement.dataset.driveEdition && window.squareFleetInspection && !!document.getElementById('fleetMapTruckStop')",
    "bookmark returns to driving edition with Stop");
  const direct = await readShift();
  assert.equal(direct.edition, initial.edition);
  assert.ok(direct.stop && !direct.orders.length, JSON.stringify(direct));
  assert.deepEqual(exceptions, []);
  const bytes = await evaluate("fetch(new URL('../manifest.json', location.href)).then(r => r.text())");
  const manifest = createHash("sha256").update(bytes).digest("hex");
  if (receipt) await writeFile(receipt, JSON.stringify({schema:"loadwise-shift-proof-return/1",
    source:published || "local staged site", manifest_sha256:manifest, browser:info.product, initial, direct,
    restored:["proof link", "linked study Escape", "browser Back", "390×844 emulated touch"],
    stale_route:"HOLD"}, null, 2) + "\n");
  console.log("PASS QNX proof kept the running order, Stop, focus and driving edition; standalone entry passed.");
}, ["--stage", resolve(stage)], resolve("operator_ui/serve_camera_stage.py"));
