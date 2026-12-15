// Exercise the driving edition's walkthrough with actual keyboard, mouse and touch input.
import assert from "node:assert/strict";
import {mkdir, writeFile} from "node:fs/promises";
import path from "node:path";
import {withBrowser, until} from "./chromium.mjs";

const [python, chrome, stage = "build/judge-online/dist", out = "build/tour-check", publicRoot] = process.argv.slice(2);
assert.ok(python && chrome, "Provide the project Python and Chromium executables");
await mkdir(out, {recursive:true});
for (const [width, height, touch] of [[1440, 900, false], [320, 690, true]]) {
  await withBrowser(python, chrome, async ({cdp, evaluate, origin, info, exceptions}) => {
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, mobile:touch, deviceScaleFactor:1});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled:touch});
    const root = new URL(publicRoot || origin + "/");
    await cdp("Page.navigate", {url:new URL("submission/Fleet-Orders.html?drive=curves", root).href});
    await until(() => evaluate("!!window.squareFleetInspection && document.querySelector('#tourStart') && !document.querySelector('#deliverySend').disabled").catch(() => false), "dispatch ready");
    const press = async selector => {
      const point = await until(() => evaluate(`(() => {
        const el = document.querySelector(${JSON.stringify(selector)});
        if (!el || el.disabled || el.closest("[inert]")) return false;
        el.scrollIntoView({block:"nearest", inline:"nearest", behavior:"instant"});
        const r = el.getBoundingClientRect(), x = r.left+r.width/2, y = r.top+r.height/2;
        return r.width && el.contains(document.elementFromPoint(x,y)) && {x,y};
      })()`), "reachable " + selector, 12000).catch(async error => {
        const state = await evaluate(`(() => {
          const el = document.querySelector(${JSON.stringify(selector)}), r = el?.getBoundingClientRect();
          return {step:tourStep.textContent, corner:deliveryTour.dataset.corner, inert:!!el?.closest("[inert]"),
            rect:r?.toJSON(), hit:r && document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.outerHTML.slice(0,160)};
        })()`);
        throw new Error(error.message+" "+JSON.stringify(state), {cause:error});
      });
      if (touch) {
        await cdp("Input.dispatchTouchEvent", {type:"touchStart", touchPoints:[point]});
        await cdp("Input.dispatchTouchEvent", {type:"touchEnd", touchPoints:[]});
      } else {
        for (const type of ["mousePressed","mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type,...point,button:"left",clickCount:1});
      }
    };
    const rows = [];
    const recordStep = async (number, selector) => {
      await until(() => evaluate(`(() => {
        const control = document.querySelector('[data-tour-target]');
        const ring = document.querySelector('#tourSpotlight');
        // The tour changes targets before its next animation frame scrolls
        // the control into view and places the spotlight over it.
        if (!ring || ring.hidden || !control?.matches(${JSON.stringify(selector)})) return false;
        const b = control.getBoundingClientRect(), r = ring.getBoundingClientRect();
        const x = b.left + b.width / 2, y = b.top + b.height / 2;
        return document.querySelector('#tourStep')?.textContent.startsWith("${number} of 6")
          && ring.querySelector('span')?.textContent === "${number}"
          && b.width > 0 && b.height > 0 && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom
          && !document.querySelector('#tourNext').closest('[inert]');
      })()`), "tour step " + number, 15000);
      rows.push(await evaluate("({step:tourStep.textContent,control:deliveryTour.dataset.control})"));
    };
    await press("#tourStart");
    await recordStep(1, "#deliveryFindBox");
    const cover = await cdp("Page.captureScreenshot", {format:"jpeg", quality:80});
    await writeFile(path.join(out, width + ".jpg"), Buffer.from(cover.data, "base64"));
    await press("#tourFocus");
    assert.equal(await evaluate("document.activeElement.id"), "deliveryFindBox");
    await press("#deliveryFindBox");
    await until(() => evaluate("factoryShelfDesk.open"), "carton finder opens");
    await press("#shelfClose");
    await recordStep(1, "#deliveryFindBox");
    await press("#tourNext");
    await recordStep(2, "#dispatchShift");
    assert.equal(await evaluate("squareFleetInspection().history.length"), 0);
    await press("#dispatchShift");
    await recordStep(2, "#dispatchConfirm");
    assert.equal(await evaluate("document.querySelectorAll('[data-draft-route]').length"), 5);
    assert.equal(await evaluate("squareFleetInspection().history.length"), 0);
    await press("#dispatchConfirm");
    await until(() => evaluate("squareFleetInspection().history.length === 5"), "one explicit group");
    await recordStep(2, "#mapSizeToggle");
    await press("#tourNext");
    await recordStep(3, "#fleetCameraBrowse,[data-touch-vehicle-camera]");
    await press("[data-tour-target]");
    await recordStep(3, "#fleetCameraBack");
    await press("#tourNext");
    await recordStep(4, "#motionSource,#motionMonitor > summary");
    await press("#tourNext");
    await recordStep(5, "#fleetCameraTruckStop,#fleetMapTruckStop");
    await press("#tourPrevious");
    await recordStep(4, "#motionSource,#motionMonitor > summary");
    await press("#fleetCameraBack");
    await press("#tourNext");
    await recordStep(5, "#fleetMapTruckStop,#deliverySend,#deliveryAnother,#deliveryTo");
    await press("#tourNext");
    await recordStep(6, "#shiftResults");
    await press("#shiftResults");
    await until(() => evaluate("document.querySelectorAll('#shiftReport[open] .srRow').length === 5"), "five results");
    await press(".srBack");
    await recordStep(6, "#shiftResults");
    await press("#tourNext");
    assert.equal(await evaluate("deliveryTour.hidden && document.activeElement === tourStart && !document.querySelector('[data-tour-target]')"), true);
    assert.equal(await evaluate("squareFleetInspection().history.length"), 5);
    await press("#fleetReset");
    await until(() => evaluate("squareFleetInspection().history.length === 0 && shiftResults.hidden"), "cleared results");
    await press("#tourStart");
    for (let step = 1; step < 5; step++) await press("#tourNext");
    await recordStep(5, "#compareStops");
    await press("#tourFocus");
    await press("#compareStops");
    await until(()=>evaluate("!!document.querySelector('#stopComparison[open]')"), "open brake comparison");
    await press("#sc-close");
    await recordStep(5, "#compareStops");
    await press("#tourNext");
    await recordStep(6, "#controlRoomProof");
    assert.equal(await evaluate("squareFleetInspection().history.length"), 0);
    if (touch) await press("#tourEnd");
    else {
      await cdp("Input.dispatchKeyEvent", {type:"rawKeyDown", key:"Escape", code:"Escape", windowsVirtualKeyCode:27});
      await cdp("Input.dispatchKeyEvent", {type:"keyUp", key:"Escape", code:"Escape", windowsVirtualKeyCode:27});
    }
    assert.equal(await evaluate("deliveryTour.hidden && !document.querySelector('#tourSpotlight')"), true);
    await press("#deliverySend");
    await until(() => evaluate("squareFleetInspection().history.length === 1"), "one explicit delivery");
    assert.deepEqual(exceptions, []);
    const manifest = await evaluate(`(async () => {
      const response = await fetch(${JSON.stringify(new URL("manifest.json",root).href)});
      if (!response.ok) throw Error("Stage manifest unavailable");
      return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", await response.arrayBuffer())),
        n => n.toString(16).padStart(2,"0")).join("");
    })()`);
    await writeFile(path.join(out, width + ".json"), JSON.stringify({browser:info.product,width,height,touch,
      source:publicRoot || "loopback stage",manifest_sha256:manifest,steps:rows,groupOrders:5,unconfirmedOrders:0,orders:1}, null, 2)+"\n");
    console.log("PASS", width, "six tour steps, group preview and dispatch, cab return, results, no auto-dispatch, one manual order");
  }, ["--stage",stage], "operator_ui/serve_camera_stage.py");
}
