// Windows: node operator_ui/make_thumbnail.mjs .\.venv\Scripts\python.exe "C:\Program Files\Google\Chrome\Application\chrome.exe" build/thumbnail-repeat.png
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {writeFile} from "node:fs/promises";
import {withBrowser, until} from "./chromium.mjs";

const [python, chrome, output] = process.argv.slice(2);
if (!output) throw Error("Pass a Python executable, a Chromium executable and a new PNG path.");

await withBrowser(python, chrome, async ({origin, cdp, evaluate}) => {
  await cdp("Emulation.setDeviceMetricsOverride", {width: 740, height: 620, deviceScaleFactor: 2, mobile: false});
  await cdp("Page.navigate", {url: origin + "/robot?present=1&paused=1&run=raised_offset_nominal"});
  await until(() => evaluate("window.loadwiseReplay?.state().ready"), "archive playback");
  await evaluate(`(async () => {
    const replay = window.loadwiseReplay;
    const surface = document.getElementById("robot-scene");
    surface.style.height = "505px";
    window.posters = [];
    for (const id of ["raised_offset_nominal", "raised_offset_adaptive"]) {
      const scene = await (await fetch("/api/robot-scene?record=" + id)).json();
      await replay.load(id);
      replay.setCamera("follow");
      replay.setOrbit({azimuth: -53, elevation: 29, zoom: 1.05});
      const state = replay.seek(scene.seconds);
      const bitmap = await createImageBitmap(surface);
      window.posters.push({state, bitmap, world: scene.world_sha256, route: scene.route});
    }
  })()`);
  const [nominal, adaptive] = await evaluate("posters.map(({state, world, route}) => ({state, world, route}))");
  assert.equal(nominal.world, adaptive.world);
  assert.deepEqual(nominal.route, adaptive.route);
  assert.equal(nominal.state.profile, "raised_offset");
  assert.equal(adaptive.state.profile, "raised_offset");
  assert.equal(nominal.state.outcome, "Rollover");
  assert.equal(adaptive.state.outcome, "Docked");

  const uri = await evaluate(`(() => {
    const c = document.createElement("canvas");
    c.width = 1280;
    c.height = 720;
    const ctx = c.getContext("2d");
    const [nominal, adaptive] = window.posters;
    const dark = "#112927", cream = "#f5f4e8", mint = "#adf0c7", amber = "#ffc074";
    ctx.imageSmoothingQuality = "high";
    function text(content, x, baseline, height, color, weight = 700) {
      ctx.fillStyle = color;
      ctx.font = weight + " " + height + "px 'Segoe UI', Arial, sans-serif";
      ctx.fillText(content, x, baseline);
    }
    function polygon(points, color) {
      ctx.beginPath();
      points.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y));
      ctx.closePath();
      ctx.fillStyle = color;
      ctx.fill();
    }
    const header = 169, footer = 572;
    // Both panels show genuine terminal frames in an identical camera orientation.
    // Crop the lower ruler outside the photographic panels and retain the whole vehicle.
    function panel(image, x, boundary) {
      ctx.save();
      polygon(boundary, cream);
      ctx.clip();
      ctx.drawImage(image, x, header - 56, 738, 503);
      ctx.restore();
    }
    panel(nominal.bitmap, -45, [[0,header],[704,header],[608,footer],[0,footer]]);
    panel(adaptive.bitmap, 590, [[702,header],[1280,header],[1280,footer],[606,footer]]);
    polygon([[697,header],[706,header],[610,footer],[601,footer]], dark);
    ctx.fillStyle = dark;
    ctx.fillRect(0,0,1280,header);
    text("LOADWISE ROVER", 42, 47, 30, mint);
    const divider = 316;
    ctx.fillStyle = "#75948a";
    ctx.fillRect(divider,24,2,24);
    text("QNX MOTION CONTROL", divider + 22, 47, 27, cream, 600);
    text("Same load. Same route.", 38, 138, 83, cream);
    ctx.fillStyle = "#332a21";
    ctx.fillRect(0, footer, 1280, 720-footer);
    polygon([[608,footer],[1280,footer],[1280,720],[575,720]], "#103a34");
    polygon([[0,footer],[604,footer],[603,footer+4],[0,footer+4]], amber);
    polygon([[610,footer],[1280,footer],[1280,footer+4],[609,footer+4]], mint);
    text("NOMINAL", 42, 621, 28, amber);
    text("ADAPTIVE", 641, 621, 28, mint);
    text(nominal.state.roll_deg.toFixed(1) + "° roll", 39, 691, 69, cream);
    text("Docked in " + adaptive.state.time_s.toFixed(2) + " s", 638, 689, 61, cream);
    return c.toDataURL("image/png");
  })()`);
  const png = Buffer.from(uri.split(",")[1], "base64");
  assert.equal(png.readUInt32BE(16), 1280);
  assert.equal(png.readUInt32BE(20), 720);
  assert.ok(png.length < 2_000_000);
  await writeFile(output, png, {flag: "wx"});
  console.log(JSON.stringify({output, bytes: png.length, sha256: createHash("sha256").update(png).digest("hex"),
    common_world_sha256: nominal.world, nominal_run: nominal.state.run_id, adaptive_run: adaptive.state.run_id}));
});
