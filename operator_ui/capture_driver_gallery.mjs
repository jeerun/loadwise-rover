// Photograph the practice application's own 4K Chrome surface, with optional driving instruments.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {spawnSync} from "node:child_process";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {parseArgs} from "node:util";
import {until, withBrowser} from "./chromium.mjs";
import {observePracticeFrame} from "./practice_shutter.mjs";

const {values, positionals} = parseArgs({
  allowPositionals: true,
  options: {gate: {type: "boolean"}, sha256: {type: "string"}, help: {type: "boolean"}},
});
const usage = "node operator_ui/capture_driver_gallery.mjs <python> <chrome> <output-dir> [--gate] [--sha256 <app-sha>]";
if (values.help) {
  console.log(usage);
  process.exit(0);
}
assert.equal(positionals.length, 3, usage);
const [python, chrome, output] = positionals;
const directory = resolve(output);
const page = "submission/Fleet-Orders.html";
const platesFile = "results/endurance-review/factory-square/drive-plates/plates.json";
const routesFile = "results/endurance-v2/square-dispatch/report.json";
const [html, platesBytes, routeBytes] = await Promise.all([page, platesFile, routesFile].map(p => readFile(p)));
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const appSha = sha(html);
if (values.sha256) assert.equal(appSha, values.sha256, "Selected release digest differs from the local page");
const plates = JSON.parse(platesBytes);
const routes = JSON.parse(routeBytes);
const grant = routes.cases.find(row => row.case === "carrier-dispatch-shipping-open");
assert.ok(grant, "Dispatch to Shipping route missing in the recorded report");

const width = 3840, height = 2160;
const dimensions = [width, height];
const gitRevision = spawnSync("git", ["rev-parse", "HEAD"], {encoding: "utf8"});
const committedPage = spawnSync("git", ["show", "HEAD:" + page], {maxBuffer: 40 * 1024 * 1024});
const revision = gitRevision.status === 0 ? gitRevision.stdout.trim() : null;
const committed = committedPage.status === 0 && sha(committedPage.stdout) === appSha;
const gallery = {
  schema: "loadwise-driver-gallery/1",
  source: {
    revision: committed ? revision : null, checkout_base: revision,
    app: page, app_sha256: appSha, view: "Actual WebGL browser practice at a 3840 × 2160 framebuffer.",
    route_run: routes.run_id, route_case: grant.case, route_seq: grant.seq,
    route_authority: "Recorded QNX route; browser-local vehicle motion",
    route_report: routesFile, route_report_sha256: sha(routeBytes),
    plate_manifest: platesFile, plate_manifest_sha256: sha(platesBytes),
    floor_reference: "The photographic floor camera combines a registered 1920 × 1080 environment plate with a live 3840 × 2160 foreground.",
    acquisition: "Dispatch E, a stopped gate approach, and Shipping F on the same route. Camera only changes while stationary.",
  },
  shots: [],
};

const save = () => writeFile(join(directory, "gallery.json"), JSON.stringify(gallery, null, 2) + "\n");
function pngSize(bytes) {
  assert.equal(bytes.subarray(0, 8).toString("hex"), "89504e470d0a1a0a");
  return [bytes.readUInt32BE(16), bytes.readUInt32BE(20)];
}
async function hideInstruments() {
  // Headless Chrome composites transparent WebGL pixels against the same sky as the operator sees.
  const style = document.createElement("style");
  style.id = "practicePhotoInstruments";
  style.textContent = "#pilot > :not(.pilot-view), #pilot .pilot-view > :not(#world) {visibility:hidden !important}";
  document.head.append(style);
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const pilot = document.getElementById("pilot"), canvas = pilot.querySelector("#world");
  for (const x of [.04, .5, .96]) for (const y of [.04, .5, .96]) {
    if (document.elementFromPoint(innerWidth * x, innerHeight * y) !== canvas) throw Error("Driving panel covers the photograph");
  }
  return getComputedStyle(pilot).backgroundColor;
}
function stopAtGate() {
  // Use the same dispatch/pause control as a judge. The rover applies its normal finite brake.
  return new Promise((resolve, reject) => {
    const start = performance.now();
    const pilot = document.getElementById("pilot");
    function next() {
      const {x, speed} = pilot.dataset;
      if (performance.now() - start > 90000) return reject(Error("Timed out approaching the gate"));
      if (Number(x) >= 42.59 - Number(speed) ** 2 / (2 * 2.8)) {
        document.getElementById("pilotDispatch").click();
        return resolve(true);
      }
      requestAnimationFrame(next);
    }
    next();
  });
}
const browserCall = fn => "(" + fn.toString() + ")()";
await mkdir(directory, {recursive: true});
await withBrowser(python, chrome, async ({cdp, evaluate, click, info, exceptions}) => {
  gallery.browser = info.product;
  await cdp("Page.addScriptToEvaluateOnNewDocument", {source: browserCall(observePracticeFrame)});
  await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile: false});
  await cdp("Page.navigate", {url: pathToFileURL(resolve(page)).href + "#drive"});
  await until(() => evaluate("document.getElementById('pilot')?.open && document.getElementById('pilotCamera').value === 'follow'"), "playable scene");
  const state = () => evaluate("({...document.getElementById('pilot').dataset})");
  async function chooseCamera(mode) {
    await evaluate(`(() => {
      const select = document.getElementById('pilotCamera');
      select.value = ${JSON.stringify(mode)};
      if (select.value !== ${JSON.stringify(mode)}) throw Error('Camera unavailable');
      select.dispatchEvent(new Event('change', {bubbles: true}));
    })()`);
    await until(async () => {
      const p = await state();
      if (mode.startsWith("onboard-")) return p.camera === mode && p.onboardOptics === "true" &&
        await evaluate("window.squareDriveView().optics.ground");
      if (mode !== "floor") return p.camera === mode;
      return ["start", "gate", "dock"].includes(p.camera) &&
        p.sceneDepth === "true" && p.shopLighting === "true" && p.subjectSurface === "true";
    }, mode + " ready");
    await evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(r))))");
  }
  async function capture(station, suffix, mode, withControls) {
    await chooseCamera(mode);
    const sample = await evaluate("practiceShutter()");
    const p = sample.pose;
    assert.equal(Number(p.speed), 0, "The camera must be settled at a real operating pose");
    if (station === "dispatch") {
      assert.equal(p.mission, "ready");
      assert.equal(p.routeRun, "");
      assert.equal(+p.routeSeq, 0);
    } else {
      assert.equal(p.routeRun, routes.run_id);
      assert.equal(+p.routeSeq, grant.seq);
    }
    assert.deepEqual([sample.width, sample.height], dimensions);
    assert.equal(sample.visible_links, 9);
    assert.ok(sample.unstable_pixels < 32 && sample.outside_mesh_pixels < 32, "Unstable proof frame");
    if (mode.startsWith("onboard-")) {
      assert.ok(sample.central_body_pixels < width * height * .01 && sample.scene_color_bins > 18, "Obstructed camera");
      assert.ok(sample.optical_pixel_delta_fraction > .35, "The photographed factory is missing from this frame");
    } else {
      assert.ok(sample.body_pixels > width * height * .008, "Vehicle too small for an exterior photograph");
    }
    let bytes, sky;
    try {
      sky = await evaluate(browserCall(hideInstruments));
      bytes = Buffer.from((await cdp("Page.captureScreenshot", {format: "png", fromSurface: true})).data, "base64");
    } finally {
      await evaluate("document.getElementById('practicePhotoInstruments')?.remove()");
    }
    assert.deepEqual(pngSize(bytes), dimensions);
    const id = station + "-" + suffix, file = id + ".png";
    await writeFile(join(directory, file), bytes);
    const shot = {
      id, file, sha256: sha(bytes), bytes: bytes.length, dimensions, lens: mode, surface: p.camera,
      pose: p, overlay: "Chrome composited surface with only the driving instruments hidden.",
      page_background: sky,
      gpu: sample.gpu, actual_camera: sample.camera, camera_state: sample.follow,
      quality: {
        optical_pixel_delta_fraction: sample.optical_pixel_delta_fraction,
        body_pixels: sample.body_pixels, central_body_pixels: sample.central_body_pixels,
        stable_redraw_difference_pixels: sample.unstable_pixels, changed_outside_body_pixels: sample.outside_mesh_pixels,
      },
    };
    if (mode === "floor") {
      const plate = plates.views[p.camera];
      Object.assign(shot, {color_plate: plate.file, color_plate_sha256: plate.sha256, depth_plate: plate.depth_file});
    }
    if (withControls) {
      const full = Buffer.from((await cdp("Page.captureScreenshot", {format: "png", fromSurface: true})).data, "base64");
      const filename = id + "-controls.png";
      assert.deepEqual(pngSize(full), dimensions);
      await writeFile(join(directory, filename), full);
      shot.interface = {file: filename, sha256: sha(full), dimensions};
    }
    gallery.shots.push(shot);
    await save();
    console.log(file, p.mission, p.x + " m", bytes.length + " bytes");
  }
  async function captureStation(station) {
    await capture(station, "carrier", "floor", station === "gate");
    await capture(station, "follow", "follow", station === "shipping");
    await capture(station, "onboard", "onboard-front", station === "dispatch" || values.gate);
    await capture(station, "onboard-rear", "onboard-rear", station === "dispatch" || values.gate);
  }
  await click("pilotDispatch");
  await evaluate(browserCall(stopAtGate));
  await until(async () => {const p = await state(); return p.mission === "paused" && +p.speed === 0;}, "gate stop");
  assert.ok(Math.abs(+(await state()).x - 42.59) < .1, "Gate acquired at a different position");
  await captureStation("gate");
  if (!values.gate) {
    await click("pilotDispatch");
    await until(async () => {const p = await state(); return p.mission === "docked" && +p.x > 46.2;}, "Shipping F dock");
    await captureStation("shipping");
    await click("resetPilot");
    await until(async () => {const p = await state(); return p.mission === "ready" && +p.x === 39.6;}, "Dispatch E");
    await captureStation("dispatch");
  }
  assert.deepEqual(exceptions, []);
  gallery.exceptions = exceptions;
  await save();
});
assert.equal(sha(await readFile(page)), appSha, "The application changed during capture");
console.log("Verified", gallery.shots.length, "4K browser photographs");
