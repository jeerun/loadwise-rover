// Exercise the published map controls against the immutable packing run and film.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, address, output] = process.argv.slice(2);
const archive = "results/endurance-review/packing-map/map-camera";
const touchEntry = "results/endurance-review/packing-map/map-camera-touch-entry";
const archivedTiles = join(touchEntry, "fleet_camera_tiles.js");
const motion = "results/endurance-review/packing-map/map-camera-motion";
const directory = output || "build/packing-floor-browser";
const archivedSchema = "loadwise-packing-floor-pin-browser/1";
const touchSchema = "loadwise-packing-floor-pin-browser/2";
const motionSchema = "loadwise-packing-floor-pin-browser/3";
const currentSchema = "loadwise-packing-floor-pin-browser/4";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const readJSON = async path => JSON.parse(await readFile(path, "utf8"));
const studio = "results/endurance-review/packing-map/studio";
const movie = await readJSON(join(studio, "passage-camera.json"));
const audit = await readJSON(movie.source + "/report.json");
async function sourceText(path) {
  return (await readFile(path, "utf8")).replaceAll("\r\n", "\n");
}
async function assetsFor(schema) {
  assert.ok([archivedSchema, touchSchema, motionSchema, currentSchema].includes(schema), "Unknown Packing floor recording");
  const styles = ["packing_floor_pin.css", "packing_floor_camera.css"];
  if (schema !== archivedSchema) styles.push("fleet_touch_camera.css");
  const joined = async names => (await Promise.all(names.map(name => sourceText("operator_ui/static/" + name)))).join("\n");
  let script;
  if (schema === archivedSchema) {
    script = await joined(["packing_floor_pin.js", "packing_floor_camera.js"]);
  } else {
    const folder = new Map([[touchSchema,touchEntry], [motionSchema,motion], [currentSchema,"operator_ui/static"]]).get(schema);
    const build = await readJSON(join(folder,"map-cameras-build.json"));
    assert.equal(build.schema, "loadwise-map-cameras-build/1");
    assert.equal(build.output.public_path, "submission/packing-floor.js");
    assert.equal(build.output.path, "operator_ui/static/map-cameras.min.js");
    const sources = ["packing_floor_pin.js", "packing_floor_camera.js", "fleet_touch_camera.js", "fleet_camera_tiles.js"];
    if (schema !== touchSchema) sources.push("fleet_map_motion.js");
    for (const name of sources) {
      const path = "operator_ui/static/" + name;
      // Both archived camera builds used the tile source from 7de55bac.
      // Keep their input beside the first receipt, independent of the live dock.
      let editable = path;
      if (schema === motionSchema && name === "fleet_map_motion.js") editable = join(motion, name);
      if ((schema === touchSchema || schema === motionSchema) && name === "fleet_camera_tiles.js") {
        editable = archivedTiles;
      }
      assert.equal(build.sources[path], sha(await sourceText(editable)), "Registered camera source " + path);
    }
    script = await readFile(join(folder,"map-cameras.min.js"));
    assert.equal(script.length, build.output.bytes);
    assert.equal(sha(script), build.output.sha256);
  }
  const css = schema === currentSchema ? await readFile("operator_ui/static/packing-floor.min.css") : await joined(styles);
  return {"packing-floor.js":sha(script), "packing-floor.css":sha(css)};
}
const chapters = {cable: audit.wheel_first_surface_sample_s.fl["cable-protector"], ramp: audit.wheel_first_surface_sample_s.fl["receiving-deck"]};
const profiles = {desktop:[1440,900], phone:[390,844]};

function verifyChapter(name, state) {
  const frame = Math.floor(chapters[name] * movie.fps + 1e-7);
  const stamp = movie.frames[frame];
  assert.equal(state.frame, frame);
  assert.equal(state.tick, stamp.tick);
  assert.ok(Math.abs(state.presented_s - frame / movie.fps) < .001, "Decoded frame timestamp for " + name);
  assert.equal(state.time, stamp.time_s.toFixed(2) + " s");
  assert.equal(state.approved, stamp.approved_mps.toFixed(3) + " m/s");
  assert.equal(state.measured, stamp.measured_mps.toFixed(3) + " m/s");
  assert.ok(state.event.endsWith(chapters[name].toFixed(2) + " s"));
  assert.equal(state.full_hash, "#" + name);
  assert.equal(state.film_uncovered, true, "The decoded film is covered");
}

async function verify(result, folder) {
  assert.deepEqual(result.map_assets, await assetsFor(result.schema));
  assert.equal(result.run, movie.run_id);
  assert.equal(movie.run_id, audit.run_id);
  assert.equal(result.film_sha256, movie.sha256);
  assert.equal(sha(await readFile(movie.source + "/report.json")), movie.source_sha256["report.json"]);
  assert.deepEqual(result.exceptions, []);
  for (const [name, size] of Object.entries(profiles)) {
    const s = result.views[name];
    assert.deepEqual(s.viewport, size);
    assert.equal(s.pin_hit, true);
    assert.equal(s.focus_return, true);
    assert.equal(s.overflow_px, 0);
    assert.equal(s.replay_requests_before_open, 0);
    assert.ok(s.played_s > .04);
    assert.ok(s.anchor_error_px < 2, "Cable pin detached from the survey floor");
    for (const chapter of Object.keys(chapters)) verifyChapter(chapter, s[chapter]);
    for (const kind of (name === "desktop" ? ["map", "ramp", "on-deck", "packing-plan"] : ["map", "ramp"])) {
      const image = name + "-" + kind + ".jpg";
      const bytes = await readFile(join(folder, image));
      assert.equal(bytes.readUInt16BE(0), 0xffd8);
      assert.equal(sha(bytes), result.images[image]);
    }
  }
  assert.ok(result.views.desktop.zoom_displacement_px > 2, "Pin did not track zoom");
  assert.deepEqual(result.views.desktop.section_plan, {section:"D", mode:"plan", pin_hit:true});
  const deck = result.views.desktop.on_deck;
  assert.equal(movie.frames[deck.frame].tick, deck.tick);
  assert.equal(movie.frames[deck.frame].time_s.toFixed(2) + " s", deck.clock);
  assert.ok(Math.abs(deck.body_rise_mm - audit.base_height_gain_m * 1000) < 1);
}

// Independently project the surveyed marker's XY from the four plan corners.
function survey() {
  const p = document.querySelector("#packingFloorPin").parentElement;
  const [a,b,,d] = squareInspection().world_corners;
  const u = (+p.dataset.worldX - a.xy[0]) / (b.xy[0] - a.xy[0]);
  const v = (+p.dataset.worldY - a.xy[1]) / (d.xy[1] - a.xy[1]);
  const expected = [0,1].map(i => a.screen[i] + u*(b.screen[i]-a.screen[i]) + v*(d.screen[i]-a.screen[i]));
  const position = [parseFloat(p.style.left), parseFloat(p.style.top)];
  return {position, xy:[+p.dataset.worldX,+p.dataset.worldY], error:Math.hypot(...expected.map((n,i)=>n-position[i]))};
}

if (python === "--check") {
  for (const [folder, schema] of chrome ? [[chrome, null]] : [[archive, archivedSchema], [touchEntry, touchSchema], [motion, motionSchema]]) {
    const result = await readJSON(join(folder, "browser.json"));
    if (schema) assert.equal(result.schema, schema, "Registered edition in " + folder);
    await verify(result, folder);
  }
} else {
  assert.ok(python && chrome && address, "Use PYTHON CHROME STAGED_ROOT [OUTPUT] or --check [OUTPUT]");
  assert.notEqual(resolve(directory), resolve(archive), "Preserve the recorded Packing floor map");
  assert.notEqual(resolve(directory), resolve(touchEntry), "Preserve the compact camera entrance recording");
  assert.notEqual(resolve(directory), resolve(motion), "Preserve the recorded camera motion edition");
  const root = new URL(address.endsWith("/") ? address : address + "/");
  const url = new URL("submission/Fleet-Orders.html?drive=curves", root);
  const observed = {};
  for (const [asset, hash] of Object.entries(await assetsFor(currentSchema))) {
    const response = await fetch(new URL(asset, url));
    assert.equal(response.status, 200);
    observed[asset] = sha(Buffer.from(await response.arrayBuffer()));
    assert.equal(observed[asset], hash, "Staged " + asset);
  }
  await mkdir(directory, {recursive:true});
  await withBrowser(python, chrome, async ({cdp,evaluate,onEvent,info,exceptions}) => {
    const r = {schema:currentSchema, browser:info.product, map_assets:observed, run:movie.run_id, views:{}, images:{}};
    let replayRequests = 0;
    await cdp("Network.enable");
    onEvent("Network.requestWillBeSent", e => { if (new URL(e.request.url).pathname.endsWith("/Packing-Fleet.html")) replayRequests++; });
    const settle = () => evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))");
    for (const [name,[width,height]] of Object.entries(profiles)) {
      const touch = name === "phone";
      replayRequests = 0;
      await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
      await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
      await cdp("Page.navigate",{url:url.href});
      await until(()=>evaluate("!!document.querySelector('#packingFloorPin') && !!window.squareFleetInspection && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),"first visible factory",45000);
      const s = r.views[name] = {viewport:[width,height]};
      const point = id => evaluate(`(() => { const el=document.getElementById(${JSON.stringify(id)}), b=el.getBoundingClientRect();
        const x=b.left+b.width/2,y=b.top+b.height/2;return {x,y,hit:el.contains(document.elementFromPoint(x,y))}; })()`);
      async function press(id) {
        const {x,y,hit} = await point(id);
        assert.ok(hit, name + " obscured " + id + " at " + x + "," + y);
        if (touch) {
          await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x,y}]});
          await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
        } else for (const type of ["mousePressed","mouseReleased"]) {
          await cdp("Input.dispatchMouseEvent",{type,x,y,button:"left",clickCount:1});
        }
        await settle();
      }
      async function shot(kind) {
        const image = name + "-" + kind + ".jpg";
        const frame = await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});
        const bytes = Buffer.from(frame.data,"base64");
        await writeFile(join(directory,image),bytes);
        r.images[image] = sha(bytes);
      }
      const getSurvey = () => evaluate("(" + survey + ")()");
      // The live map can sit below the header on a small viewport.
      s.visible_before_scroll = (await point("packingFloorPin")).hit;
      if (!s.visible_before_scroll) await evaluate("document.getElementById('map').scrollIntoView({block:'center',behavior:'instant'})");
      await settle();
      s.pin_hit = (await until(async()=>{const p=await point("packingFloorPin");return p.hit&&p;}, name+" unobstructed Cable & ramp pin",5000)).hit;
      assert.equal(await evaluate("packingFloorPin.textContent.trim()"), "Cable & ramp");
      assert.match(await evaluate("packingFloorPin.getAttribute('aria-label') || packingFloorPin.textContent"), /cable.*ramp/i);
      const start = await getSurvey();
      assert.ok(Math.hypot(start.xy[0]-44.6, start.xy[1]-22.6) < 1e-8);
      s.anchor_error_px = start.error;
      await shot("map");
      if (!touch) {
        await press("mapZoomIn");
        const zoom = await until(async()=>{const z=await getSurvey();return Math.hypot(...z.position.map((n,i)=>n-start.position[i]))>2&&z;},"zoomed survey anchor",4000);
        s.zoom_displacement_px = Math.hypot(...zoom.position.map((n,i)=>n-start.position[i]));
        s.anchor_error_px = Math.max(s.anchor_error_px,zoom.error);
        await press("mapZoomOut");
      }
      s.replay_requests_before_open = replayRequests;
      // Observe presented video frames from the decoder, independently of the page's clock.
      await evaluate(`window.testPresented=[];const observer=new MutationObserver(()=>{
        const v=document.querySelector('#floorCameraFilm');if(!v)return;observer.disconnect();
        function presented(_,f){window.testPresented.push(f.mediaTime);v.requestVideoFrameCallback(presented)}
        v.requestVideoFrameCallback(presented);
      });observer.observe(document.body,{childList:true,subtree:true});true`);
      await press("packingFloorPin");
      const checkFrame = async chapter => {
        const index = Math.floor(chapters[chapter]*movie.fps + 1e-7);
        const state = await until(()=>evaluate(`(() => {const d=document.querySelector('#packingFloorCamera'),v=document.querySelector('#floorCameraFilm');
          const shown=window.testPresented.at(-1);
          if (!d?.open || v.readyState<2 || v.seeking || !v.paused || Number(d.dataset.frame)!==${index} || Math.round(shown*${movie.fps})!==${index})return null;
          const box=v.getBoundingClientRect();
          return {frame:Number(d.dataset.frame),tick:Number(d.dataset.tick),presented_s:shown,time:floorCameraTime.textContent,
            film_uncovered:document.elementFromPoint(box.left+box.width/2,box.top+box.height/2)===v,
            approved:floorCameraApproved.textContent,measured:floorCameraMeasured.textContent,event:floorCameraEvent.textContent,
            full_hash:floorCameraFull.hash};})()`),chapter+" decoded and paused",30000);
        verifyChapter(chapter,state);
        return state;
      };
      s.cable = await checkFrame("cable");
      assert.equal(await evaluate("packingFloorCamera.dataset.runId"),r.run);
      const hash = await evaluate(`(async()=>{const bytes=await (await fetch(floorCameraFilm.currentSrc)).arrayBuffer();
        return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),n=>n.toString(16).padStart(2,'0')).join('')})()`);
      assert.equal(hash,movie.sha256);
      r.film_sha256 = hash;
      await press("floorChapterRamp");
      s.ramp = await checkFrame("ramp");
      await shot("ramp");
      await press("floorCameraPlay");
      s.played_s = await until(async()=>{const t=await evaluate("floorCameraFilm.currentTime");const delta=t-s.ramp.presented_s;return delta>.08&&delta;},"camera playback");
      if (!touch) {
        await until(()=>evaluate("floorCameraFilm.currentTime >= 7.1"),"loaded carrier on receiving deck",15000);
        if (!await evaluate("floorCameraFilm.paused")) await press("floorCameraPlay");
        s.on_deck = await evaluate(`({frame:Number(packingFloorCamera.dataset.frame),tick:Number(packingFloorCamera.dataset.tick),
          clock:floorCameraTime.textContent,body_rise_mm:parseFloat(floorCameraRise.textContent)})`);
        await shot("on-deck");
      }
      await press("floorChapterCable");
      await checkFrame("cable");
      if (touch) await press("floorCameraClose");
      else for (const type of ["rawKeyDown","keyUp"]) await cdp("Input.dispatchKeyEvent",{type,key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
      s.focus_return = await until(()=>evaluate("!packingFloorCamera.open && floorCameraFilm.paused && document.activeElement===packingFloorPin"),"focus restored to map pin",4000);
      s.overflow_px = await evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth");
      if (!touch) {
        // Isolate the packing survey in the app's existing section and 2D controls.
        await evaluate(`document.querySelector('[data-mode="plan"]').click();
          fleetSection.value='D';fleetSection.dispatchEvent(new Event('change',{bubbles:true}));
          document.getElementById('map').scrollIntoView({block:'center',behavior:'instant'})`);
        await until(()=>evaluate("squareFleetInspection().section==='D' && squareInspection().mode==='plan' && !packingFloorPin.parentElement.hidden"),"2D Packing D survey");
        const plan = await getSurvey();
        s.anchor_error_px = Math.max(s.anchor_error_px,plan.error);
        s.section_plan = {section:"D", mode:"plan", pin_hit:(await point("packingFloorPin")).hit};
        await shot("packing-plan");
        await press("packingFloorPin");
        await checkFrame("cable");
        await press("floorCameraClose");
      }
    }
    r.exceptions = exceptions;
    await verify(r, directory);
    await writeFile(join(directory,"browser.json"),JSON.stringify(r,null,2)+"\n");
  });
}
console.log("PASS surveyed Cable & ramp map pin, decoded film chapters, telemetry and focus on desktop and emulated touch.");
