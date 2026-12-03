// Exercise the operator map on an actual dispatched order. Point the last argument
// at a loopback staged wrapper to check the same interaction after online assembly.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, entry = "submission/Fleet-Orders.html"] = process.argv.slice(2);
assert.ok(python && chrome, "PYTHON CHROME [MAP_FILE_OR_LOOPBACK_URL]");
const url = /^https?:\/\//.test(entry) ? new URL(entry) : pathToFileURL(resolve(entry));
assert.ok(url.protocol === "file:" || ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname));

// Executed inside the browser. History can advance during a visit; the identity
// and destination of the assigned order must stay the same.
function workspaceState() {
  const button = document.getElementById("mapSizeToggle");
  const map = document.getElementById("map").getBoundingClientRect();
  return {width:map.width, height:map.height, top:document.getElementById("drawing").getBoundingClientRect().top,
    expanded:button.getAttribute("aria-expanded"), label:button.innerText.trim(), focus:document.activeElement.id,
    overflow:document.documentElement.scrollWidth - innerWidth,
    assignments:squareFleetInspection().history.map(h => [h.order, h.vehicle, h.to, h.manifest.cargo_id])};
}

await withBrowser(python, chrome, async ({cdp, evaluate, exceptions}) => {
  const state = () => evaluate("(" + workspaceState + ")()");
  async function key(name, code) {
    const data = {key:name, code:name, windowsVirtualKeyCode:code};
    await cdp("Input.dispatchKeyEvent", name === "Enter" ? {...data, type:"keyDown", text:"\r"} : {...data, type:"rawKeyDown"});
    await cdp("Input.dispatchKeyEvent", {...data, type:"keyUp"});
  }
  async function focusWithTab(id) {
    for (let i = 0; i < 150; i++) {
      if (await evaluate("document.activeElement.id") === id) return;
      await key("Tab", 9);
    }
    assert.fail("Could not reach " + id + " with Tab");
  }
  function buttonPoint(id, scroll) {
    const el = document.getElementById(id);
    if (scroll) el.scrollIntoView({block:"center", behavior:"instant"});
    const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    return {x, y, usable:!el.disabled && r.width > 0 && r.height > 0 && x >= 0 && y >= 0 &&
      x < innerWidth && y < innerHeight && el.contains(document.elementFromPoint(x, y))};
  }
  for (const [width, height] of [[1440, 900], [390, 844], [320, 700]]) {
    const touch = width < 600;
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor:1, mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled:touch});
    await cdp("Page.navigate", {url:url.href});
    await until(() => evaluate("!!window.squareFleetInspection && !!document.getElementById('mapSizeToggle') && !deliverySend.disabled && !document.querySelector('[data-loadwise-intro]')").catch(() => false),
      "interactive dispatch map", 35000);
    const point = (id, scroll) => evaluate("(" + buttonPoint + ")(" + JSON.stringify(id) + "," + scroll + ")");
    async function activate(id, scroll = true) {
      if (!touch) await focusWithTab(id);
      const p = await point(id, touch && scroll);
      assert.ok(p.usable, width + "px: obstructed " + id);
      if (!touch) return key("Enter", 13);
      await cdp("Input.dispatchTouchEvent", {type:"touchStart", touchPoints:[{x:p.x, y:p.y}]});
      await cdp("Input.dispatchTouchEvent", {type:"touchEnd", touchPoints:[]});
    }
    await activate("deliverySend");
    await until(() => evaluate("squareFleetInspection().history.length === 1"), "one delivery assigned");
    if (touch) await point("mapSizeToggle", true);
    else await focusWithTab("mapSizeToggle");
    const before = await state();
    assert.equal(before.expanded, "false");
    assert.equal(before.label, "Expand map");
    assert.equal(before.assignments[0][2], "shipping");
    await activate("mapSizeToggle", false);
    const large = await state();
    assert.equal(large.expanded, "true");
    assert.equal(large.label, "Restore map");
    assert.equal(large.focus, "mapSizeToggle");
    assert.ok(large.width * large.height > before.width * before.height * 1.1, "Map did not gain usable space");
    if (touch) await activate("mapSizeToggle", false);
    else await key("Escape", 27);
    const restored = await state();
    assert.equal(restored.expanded, "false");
    assert.equal(restored.label, before.label);
    assert.equal(restored.focus, "mapSizeToggle");
    assert.equal(restored.width, before.width);
    assert.equal(restored.height, before.height);
    assert.ok(Math.abs(restored.top - before.top) <= 2, "Restore lost the original scroll position");
    assert.deepEqual(large.assignments, before.assignments);
    assert.deepEqual(restored.assignments, before.assignments);
    assert.ok([before, large, restored].every(s => s.overflow <= 1), "Map causes horizontal scrolling");
    await activate("tourStart");
    const target = await evaluate("document.getElementById('deliveryTour').dataset.control");
    assert.ok(target);
    await activate("tourFocus");
    assert.equal(await evaluate("document.activeElement.id"), target);
    assert.ok((await point(target, false)).usable, "Tour target is outside the viewport or obstructed");
    assert.equal(await evaluate("document.activeElement.dataset.tourTarget"), "true");
    await activate("tourEnd");
    assert.ok(await evaluate("document.getElementById('deliveryTour').hidden && document.activeElement.id === 'tourStart'"));
    assert.deepEqual((await state()).assignments, before.assignments);
    console.log("PASS", width + "x" + height, touch ? "touch emulation" : "keyboard", JSON.stringify({
      assignment:before.assignments[0], map:[before.width, before.height], expanded:[large.width, large.height],
      restore_scroll_delta:restored.top - before.top, tour_target:target}));
  }
  assert.deepEqual(exceptions, []);
});
