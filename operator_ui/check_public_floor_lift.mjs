// Exercise the staged or served station using the two immutable Gazebo/QNX trials.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const [python, chrome, entry, output] = process.argv.slice(2);
assert.ok(python && chrome && entry && output, "PYTHON CHROME PAGE_OR_HTTPS_URL OUTPUT_DIR");
const page = /^https?:|^file:/.test(entry) ? new URL(entry) : pathToFileURL(resolve(entry));
page.hash = "lift";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const report = JSON.parse(await readFile("results/endurance-v2/floor-lift/report.json"));
const receipt = {
  schema: "loadwise-public-floor-lift-browser/1",
  source: page.protocol === "file:" ? "submission/Mixed-Floor-3D.html#lift" : page.href,
  page_sha256: sha(await readFile("submission/Mixed-Floor-3D.html")),
  views: {},
};
await mkdir(output, {recursive:true});
await withBrowser(python, chrome, async ({cdp, evaluate, exceptions, info}) => {
  receipt.browser = info.product;
  async function press(id, key, code) {
    await evaluate(`document.getElementById(${JSON.stringify(id)}).focus()`);
    for (const type of ["keyDown", "keyUp"]) {
      await cdp("Input.dispatchKeyEvent", {type, key, code:key, windowsVirtualKeyCode:code});
    }
  }
  const state = () => evaluate("window.floorInspection()");
  for (const [view, width, height, mobile] of [["desktop",1440,900,false], ["phone",390,844,true]]) {
    await cdp("Page.navigate", {url:"about:blank"});
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor:1, mobile});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled:mobile, maxTouchPoints:2});
    await cdp("Page.navigate", {url:page.href});
    await until(() => evaluate("window.floorInspection?.().cellKind === 'lift'"), "vehicle lift deep link");
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth && !attempt.hidden"));
    if (view === "desktop" && page.protocol !== "file:") {
      const {frameTree:{frame}} = await cdp("Page.getResourceTree");
      const {content,base64Encoded} = await cdp("Page.getResourceContent", {frameId:frame.id, url:frame.url});
      Object.assign(receipt, await publicSquareIdentity(Buffer.from(content, base64Encoded ? "base64" : "utf8")));
      assert.equal(receipt.application_html_sha256, receipt.page_sha256);
    }
    const trials = {};
    receipt.views[view] = {width,height,trials};
    for (const name of ["nominal", "too-high"]) {
      if (name === "too-high") await press("attempt", "ArrowDown", 40);
      const run = report.runs[name], dir = "results/endurance-v2/floor-lift/"+name;
      await until(async () => (await state()).record === run.run_id, name+" run selection");
      await press("clock", "End", 35);
      const frames = JSON.parse(gunzipSync(await readFile(join(dir,"poses.json.gz")))).frames;
      const last = frames.at(-1);
      const phase = name === "nominal" ? "HEIGHT_HOLD" : "UNREACHABLE";
      assert.ok(Object.hasOwn(run.events_s,phase));
      const value = "Requested shelf "+run.requested_height_m.toFixed(3)+" / Cargo deck "+run.terminal_tray_top_m.toFixed(3)+" m";
      const reason = "QNX · "+phase+" · 4/4 wheel contacts · platform "+run.terminal_platform_top_m.toFixed(3)+" m";
      await until(() => evaluate(`document.getElementById("motionValue").textContent === ${JSON.stringify(value)} &&
        document.getElementById("motionSource").textContent === ${JSON.stringify(reason)}`), name+" measured endpoint and QNX reason");
      const shown = await state();
      assert.equal(shown.tick, last.tick);
      assert.deepEqual(shown.binds, last.poses);
      trials[name] = {run_id:shown.record, tick:shown.tick, value, reason};
      if ((view === "desktop" && name === "nominal") || (view === "phone" && name === "too-high")) {
        await evaluate("document.querySelector('.motionStrip').scrollIntoView({block:'end',behavior:'instant'})");
        const capture = await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});
        const bytes = Buffer.from(capture.data,"base64"), file = view+".jpg";
        await writeFile(join(output,file),bytes);
        Object.assign(receipt.views[view], {image:file,image_sha256:sha(bytes),pictured:name});
      }
    }
  }
  const guide = new URL("index.html#shelftransfer",page);
  await cdp("Page.navigate",{url:guide.href});
  await until(()=>evaluate('document.querySelector("#receivingReplay:not([hidden]) a")?.hash === "#endurance"'),"Receiving A guide");
  await evaluate('document.querySelector("#receivingReplay a").click()');
  await until(()=>evaluate('window.floorInspection?.().actor === "endurance"'),"recorded handoff desk");
  async function select(id, value) {
    await evaluate(`{const el=document.getElementById(${JSON.stringify(id)});
      el.value=${JSON.stringify(value)}; el.dispatchEvent(new Event("change"));}`);
  }
  await select("station","receiving");
  receipt.receiving = {};
  for (const level of ["low","raised"]) {
    if (level === "raised") await select("shelfLevel","raised");
    const trial = JSON.parse(await readFile("results/endurance-v2/shelf/"+level+"/trial.json"));
    assert.ok(await evaluate('!document.getElementById("arrival").hidden'));
    await evaluate('document.getElementById("arrival").click()');
    assert.ok(await evaluate('document.getElementById("shelfInspect").open'));
    const run = await evaluate('document.getElementById("shelfRun").textContent');
    assert.ok(run.startsWith(trial.run_id+" · "));
    await press("shelfClock","End",35);
    const readout = await evaluate('document.getElementById("shelfReadout").textContent');
    assert.match(readout,/Case retained on shelf$/);
    receipt.receiving[level] = {run_id:trial.run_id,readout};
    await evaluate('document.getElementById("closeShelf").click()');
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(join(output,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
console.log("PASS two viewport sizes, both QNX lift decisions, final Gazebo poses and measured heights. Receiving A opens both independently recorded shelf handoffs.");
