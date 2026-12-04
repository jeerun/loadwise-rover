// Exercise the same public junction from the operator map and the offline document.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const page = "submission/Mixed-Traffic.html";
const [python, chrome, url, output] = process.argv.slice(2);
const directory = (python === "--check" ? chrome : output) || "results/endurance-review/factory-square/mixed-traffic";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const pageHash = sha(await readFile(page));
const imageNames = ["road.jpg", "onboard.jpg", "phone.jpg"];

async function verify(r) {
  assert.equal(r.schema, "loadwise-driven-crossing-browser/1");
  assert.equal(r.page_sha256, pageHash);
  assert.equal(r.map_link, "Mixed-Traffic.html");
  assert.equal(r.stop.phase, "holding");
  assert.equal(r.stop.speed_mps, 0);
  assert.ok(Math.abs(r.stop.front_gap_m - .10) < 1e-8);
  assert.equal(r.tail.signal, "confirming");
  assert.equal(r.tail.speed_mps, 0);
  assert.equal(r.release.signal, "clear");
  assert.ok(r.release.time_s > r.tail.time_s);
  assert.equal(r.arrival.phase, "arrived");
  assert.equal(r.clear_arrival.phase, "arrived");
  assert.ok(r.clear_arrival.time_s < r.arrival.time_s);
  assert.equal(r.blind.signal, "unknown");
  assert.equal(r.blind.phase, "holding");
  assert.equal(r.blind.speed_mps, 0);
  assert.equal(r.blind.time_s, 16);
  assert.equal(r.blind.front_gap_m, r.stop.front_gap_m);
  assert.equal(r.camera_kept_pose, true);
  assert.equal(r.pause_kept_clock, true);
  assert.equal(r.offline, true);
  assert.equal(r.touch.width, 390);
  assert.equal(r.touch.overflow_px, 0);
  assert.equal(r.touch.view, "onboard");
  assert.deepEqual(r.no_webgl, {mode:"plan",onboard_disabled:true,phase:"holding",painted:true});
  assert.deepEqual(r.exceptions, []);
  assert.equal(r.renderer, "webgl");
  for (const name of imageNames) {
    const raw = await readFile(join(directory, name));
    assert.equal(sha(raw), r.images[name]);
    assert.equal(raw.readUInt16BE(0), 0xffd8);
  }
}

if (python === "--check") {
  await verify(JSON.parse(await readFile(join(directory, "browser.json"))));
} else {
  assert.ok(python && chrome && url, "Pass PYTHON CHROME STAGED_ROOT [OUTPUT], or --check [OUTPUT]");
  const root = new URL(url.endsWith("/") ? url : url + "/");
  const map = new URL("submission/Fleet-Orders.html?drive=curves", root);
  const response = await fetch(new URL(page, root));
  assert.equal(response.status, 200);
  assert.equal(sha(Buffer.from(await response.arrayBuffer())), pageHash, "Different crossing edition served");
  await mkdir(directory, {recursive:true});
  await withBrowser(python, chrome, async ({cdp, evaluate, info, exceptions}) => {
    const r = {schema:"loadwise-driven-crossing-browser/1", browser:info.product, page_sha256:pageHash, images:{}};
    const click = async (selector, touch=false) => {
      const p = await evaluate(`(() => {const e=document.querySelector(${JSON.stringify(selector)});e.scrollIntoView({block:"nearest"});const b=e.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2};})()`);
      if (touch) {
        await cdp("Input.dispatchTouchEvent", {type:"touchStart",touchPoints:[p]});
        await cdp("Input.dispatchTouchEvent", {type:"touchEnd",touchPoints:[]});
      } else {
        for (const type of ["mousePressed","mouseReleased"])
          await cdp("Input.dispatchMouseEvent", {type, ...p, button:"left", clickCount:1});
      }
    };
    const shot = async name => {
      await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
      const frame = await cdp("Page.captureScreenshot", {format:"jpeg",quality:89});
      const data = Buffer.from(frame.data,"base64");
      r.images[name] = sha(data);
      await writeFile(join(directory,name),data);
    };
    const state = () => evaluate("mixedTrafficInspection()");
    const sample = async () => {
      const s = (await state()).snapshot;
      const shown = await evaluate("({speed:document.querySelector('#trafficSpeed').textContent,signal:document.querySelector('#trafficSignal').textContent})");
      assert.equal(shown.speed, s.robot.speedMps.toFixed(2) + " m/s");
      assert.equal(shown.signal.toLowerCase(), s.signal);
      return {time_s:s.timeS,phase:s.phase,signal:s.signal,speed_mps:s.robot.speedMps,front_gap_m:s.gapToBarM};
    };
    const open = async address => {
      await cdp("Page.navigate",{url:address});
      await until(()=>evaluate("typeof window.mixedTrafficInspection==='function' && document.readyState==='complete'"),"crossing controls");
    };
    await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:map.href});
    await until(()=>evaluate("Boolean(document.querySelector('#mapRoadCrossing'))"),"road crossing in the map menu");
    const terrainHref="Packing-Fleet.html#cable";
    assert.equal(await evaluate("document.querySelector('#mapFloorReplay')?.getAttribute('href')"),terrainHref);
    assert.equal(await evaluate("document.querySelector('#fleetFloorReplay')?.hidden"),true,"terrain action belongs to Packing D");
    await evaluate("const section=document.querySelector('#fleetSection');section.value='D';section.dispatchEvent(new Event('change',{bubbles:true}))");
    r.map_link = await until(()=>evaluate("document.querySelector('#fleetSectionStudy')?.getAttribute('href')==='Mixed-Traffic.html' && document.querySelector('#fleetSectionStudy').getAttribute('href')"),"Packing D road action");
    assert.equal(await evaluate("document.querySelector('#fleetFloorReplay')?.getAttribute('href')"),terrainHref);
    assert.ok(await evaluate("document.querySelector('#fleetFloorReplay').getBoundingClientRect().height>=32"),"visible section terrain replay");
    await cdp("Page.navigate",{url:new URL(terrainHref,map).href});
    await until(()=>evaluate("document.body?.dataset.ready==='true' && document.body.dataset.mode==='plan'"),"physical carrier replay, not workcell directory");
    const terrain=await (await fetch(new URL("results/endurance-v2/portal-fleet/report.json",root))).json();
    assert.equal(await evaluate("document.getElementById('time').textContent"),terrain.wheel_first_surface_sample_s.fl["cable-protector"].toFixed(2)+" s");
    assert.ok((await evaluate("document.getElementById('source').textContent")).includes(terrain.run_id));
    await open(new URL(r.map_link,map).href);
    r.renderer = (await state()).renderMode;
    await click("#trafficPlay");
    await until(async ()=>(await state()).snapshot.timeS>.2,"clock advancing");
    await click("#trafficPlay");
    const paused = (await state()).snapshot.timeS;
    await evaluate("new Promise(r=>setTimeout(r,160))");
    r.pause_kept_clock = !(await state()).playing && (await state()).snapshot.timeS===paused;
    await click('[data-event="stopAtS"]');
    r.stop = await sample();
    await click('[data-event="tailClearAtS"]');
    r.tail = await sample();
    // At 4.4 s the driver's cab and the stationary robot are both inside the camera framing.
    await evaluate("const slider=document.querySelector('#trafficScrub');slider.value='4.4';slider.dispatchEvent(new Event('input'))");
    await shot("road.jpg");
    const road = (await state()).snapshot;
    await click('[data-view="onboard"]');
    assert.equal((await state()).view, "onboard");
    r.camera_kept_pose = JSON.stringify(road)===JSON.stringify((await state()).snapshot);
    await shot("onboard.jpg");
    await click('[data-event="releaseAtS"]');
    r.release = await sample();
    await click('[data-event="arrivalS"]');
    r.arrival = await sample();
    await click('label:has(input[value="clear"])');
    await click('[data-event="arrivalS"]');
    r.clear_arrival = await sample();
    await click('label:has(input[value="blind"])');
    await evaluate("document.querySelector('#trafficScrub').focus()");
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"End",code:"End",windowsVirtualKeyCode:35});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"End",code:"End",windowsVirtualKeyCode:35});
    r.blind = await sample();
    await click("#trafficRestart");
    assert.equal((await state()).snapshot.timeS, 0);
    // Block network during the file:// visit, which also exercises the touch camera switch.
    await cdp("Network.enable");
    await cdp("Network.setBlockedURLs",{urls:["http://*","https://*"]});
    await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:5});
    await open(pathToFileURL(resolve(page)).href);
    r.offline = (await state()).renderMode==="webgl" && await evaluate("location.protocol==='file:'");
    await click('[data-event="stopAtS"]',true);
    await until(async ()=>(await state()).snapshot.phase==="holding","touch selection");
    await click('[data-view="onboard"]',true);
    await until(async ()=>(await state()).view==="onboard","touch camera");
    r.touch = await evaluate("({width:innerWidth,overflow_px:document.documentElement.scrollWidth-innerWidth,view:mixedTrafficInspection().view})");
    await evaluate("window.scrollTo(0,0)");
    await shot("phone.jpg");
    // The plan must remain operable when WebGL cannot create a context.
    await cdp("Page.addScriptToEvaluateOnNewDocument", {source:`
      const original=HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext=function(kind,...args){
        return kind.includes("webgl") ? null : original.call(this,kind,...args);
      };`});
    await open(pathToFileURL(resolve(page)).href + "?fallback-check");
    await until(async ()=>(await state()).renderMode==="plan","fallback to the 2D plan");
    await click('[data-event="stopAtS"]',true);
    r.no_webgl = await evaluate(`(() => {
      const c=document.querySelector('#trafficScene'), ctx=c.getContext('2d');
      const pixels=ctx.getImageData(0,0,c.width,c.height).data;
      const colours=new Set();
      for(let i=0;i<pixels.length;i+=256) colours.add(pixels[i]*256+pixels[i+1]);
      const s=mixedTrafficInspection();
      return {mode:s.renderMode,onboard_disabled:document.querySelector('[data-view=onboard]').disabled,
        phase:s.snapshot.phase,painted:colours.size>6};
    })()`);
    r.exceptions = exceptions;
    await verify(r);
    await writeFile(join(directory,"browser.json"), JSON.stringify(r,null,2)+"\n");
  });
}
console.log("PASS Packing D crossing, finite stop, truck-tail release, blind hold and offline camera.");
