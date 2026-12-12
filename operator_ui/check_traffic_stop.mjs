// Exercise the actual site and every exposed shutter, including the same-tab order return.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile, writeFile} from "node:fs/promises";
import {resolve} from "node:path";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, stage, receipt, published] = process.argv.slice(2);
assert.ok(python && chrome && stage && receipt,
  "Usage: node operator_ui/check_traffic_stop.mjs PYTHON CHROME STAGE RECEIPT.json [PUBLIC_ROOT]");
const sha = data => createHash("sha256").update(data).digest("hex");
const entry = "submission/Traffic-Stop.html";
const page = await readFile(resolve(stage, entry));
const manifest = await readFile(resolve(stage, "manifest.json"));
assert.equal(JSON.parse(manifest).files[entry].sha256, sha(page));
const expected = JSON.parse(page.toString().match(/<script type="application\/json" id="trace">(.*?)<\/script>/)[1]);
const sources = Object.fromEntries(Object.values(expected.camera.web).map(row => [row.file, row.sha256]));
const audit = {schema:"loadwise-traffic-browser/1", run:expected.run, source:published || "local HTTP",
  manifest_sha256:sha(manifest), page_sha256:sha(page), checks:[]};

await withBrowser(python, chrome, async ({origin, cdp, evaluate, info, exceptions, onEvent}) => {
  const root = new URL(published || origin);
  if (published) assert.equal(root.protocol, "https:");
  audit.browser = info.product;
  const wait = (expression, label) => until(() => evaluate(expression).catch(() => false), label, 35000);
  const frame = "document.querySelector('#fleetProofDialog iframe')?.contentDocument";
  const visible = where => `${where}?.getElementById('fault')?.dataset.t === '25400'`;
  const click = async (selector, doc = "document", mobile = false) => {
    const point = await wait(`(() => {
      const node = ${doc}?.querySelector(${JSON.stringify(selector)});
      if (!node || node.disabled) return;
      node.scrollIntoView({block:"center", behavior:"instant"});
      const r = node.getBoundingClientRect(), x = r.left+r.width/2, y = r.top+r.height/2;
      if (!node.contains(node.ownerDocument.elementFromPoint(x,y))) return;
      const parent = node.ownerDocument.defaultView.frameElement?.getBoundingClientRect();
      return {x:x+(parent?.left||0), y:y+(parent?.top||0)};
    })()`, "clickable "+selector);
    if (mobile) {
      await cdp("Input.dispatchTouchEvent", {type:"touchStart",touchPoints:[point]});
      await cdp("Input.dispatchTouchEvent", {type:"touchEnd",touchPoints:[]});
    } else {
      for (const type of ["mousePressed","mouseReleased"]) {
        await cdp("Input.dispatchMouseEvent", {type,button:"left",clickCount:1,...point});
      }
    }
  };
  async function key(key, code) {
    for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent",
      {type, key, code:key, windowsVirtualKeyCode:code});
  }
  async function size(width, height) {
    const mobile = width < 600;
    await cdp("Emulation.setDeviceMetricsOverride", {width,height,mobile,deviceScaleFactor:1});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled:mobile});
  }
  const orders = () => evaluate("squareFleetInspection().history.map(o=>[o.order,o.vehicle,o.to,o.seq,o.decision])");
  const returned = () => wait("!document.getElementById('fleetProofDialog')&&!history.state?.fleetProof", "same tab map");
  await cdp("Emulation.setEmulatedMedia", {features:[{name:"prefers-reduced-motion",value:"reduce"}]});
  await cdp("Network.enable");
  let stops = 0;
  onEvent("Network.requestWillBeSent", e => {if (new URL(e.request.url).pathname.endsWith(entry)) ++stops;});
  for (const [width, height] of [[1440,900], [390,844]]) {
    const mobile = width < 600;
    stops = 0;
    await size(width,height);
    await cdp("Page.navigate",{url:root.href});
    await wait("window.squareFleetInspection && document.documentElement.dataset.driveEdition && !deliverySend.disabled", "main map");
    await click("#deliverySend", "document", mobile);
    await wait("squareFleetInspection().history.length===1", "accepted order");
    const initial = await orders();
    assert.equal(stops, 0, "Do not load study images with the map");
    await click("#controlRoomShift", "document", mobile);
    await wait(visible(frame), "registered fault from map");
    await click("#fleet", frame, mobile);
    await wait(`${frame}?.getElementById("floor").getBoundingClientRect().width>0`, "five-vehicle plan");
    assert.equal(await evaluate(frame+".querySelectorAll('#pins circle').length"),5);
    await click("#moments button:nth-child(4)",frame,mobile);
    await wait(`${frame}?.getElementById("speed").textContent==='0.00'`, "zero speed");
    await click("#fleet-link",frame,mobile);
    await returned();
    assert.deepEqual(await orders(), initial);
    assert.equal(await evaluate("document.activeElement.id"),"controlRoomShift");
    await click("#controlRoomShift","document",mobile);
    await wait(visible(frame), "fault reopened");
    if (mobile) await cdp("Runtime.evaluate", {expression:"history.back()"});
    else {
      await click("#evidence summary",frame);
      await click("#other",frame);
      await wait(`${frame}?.defaultView.factoryControl?.run==='shift-a-20261201t124203z'`, "separate Shift A");
      await click("#fcHome",frame);
    }
    await returned();
    assert.deepEqual(await orders(),initial);
    audit.checks.push({width,height,emulated_touch:mobile,order:initial[0],returned:true});
  }
  await size(1440,900);
  await cdp("Page.navigate",{url:new URL(entry,root).href});
  await wait(visible("document"),"standalone viewer");
  const network = await evaluate(`(async()=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",
    await (await fetch(location.href,{cache:"no-store"})).arrayBuffer())),v=>v.toString(16).padStart(2,"0")).join(""))()`);
  assert.equal(network,sha(page),"served replay differs from stage");
  const result = await evaluate(`(async()=>{
    const byId=id=>document.getElementById(id);
    const slider=byId("seek");
    const states=[];
    for(let i=0; i<=Number(slider.max); ++i){
      slider.value=i;
      slider.dispatchEvent(new Event("input"));
      const started=performance.now();
      while(byId("fault").dataset.t !== String(24800+100*i)){
        if (performance.now()-started>3000) throw Error("Slider failed at "+i);
        await new Promise(requestAnimationFrame);
      }
      const img=byId("camera").firstElementChild;
      const bytes=Uint8Array.from(atob(img.src.split(",")[1]),c=>c.charCodeAt(0));
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),
          v=>v.toString(16).padStart(2,"0")).join("");
      states.push({t:byId("hostTime").textContent,cmd:byId("command").textContent,hash:digest,
        v:byId("speed").textContent,permit:byId("valid").textContent,
        x:Number(byId("cursor").getAttribute("cx")),y:Number(byId("cursor").getAttribute("cy")),
        size:[img.naturalWidth,img.naturalHeight]});
    }
    return states;
  })()`);
  assert.equal(result.length,21);
  for (const [i,row] of result.entries()) {
    const s=expected.samples[i];
    assert.equal(row.t,(s.t/1000).toFixed(2)+" s");
    assert.equal(row.cmd,expected.commands[s.seq].raw);
    assert.equal(row.v,s.plant.v.toFixed(2));
    assert.equal(row.permit==="expired",s.expired);
    assert.equal(row.hash,sources[s.image]);
    assert.deepEqual(row.size,[1280,720]);
    assert.ok(Math.abs(row.x-(28+324*i/20))<1e-6 && Math.abs(row.y-(90-65*s.plant.v))<1e-6);
  }
  audit.samples=result.length;
  audit.photos=new Set(result.map(r=>r.hash)).size;
  assert.equal(audit.photos,19);
  await evaluate("document.getElementById('seek').focus()");
  await key("Home",36);
  await wait("fault.dataset.t==='24800'","Home key");
  await key("ArrowRight",39);
  await wait("fault.dataset.t==='24900'","stepping");
  await click("#play");
  await wait("Number(fault.dataset.t)>=25100", "playing");
  await click("#play");
  const paused = await evaluate("fault.dataset.t");
  await evaluate("new Promise(resolve=>setTimeout(resolve,350))");
  assert.equal(await evaluate("fault.dataset.t"),paused);
  await click("#play");
  await wait("fault.dataset.t==='26800' && !play.classList.contains('running')","play to end");
  await click("#play");
  await wait("fault.dataset.t==='25000'","replay on straight");
  await click("#play");
  for(const width of [1024,768,390,320]){
    await size(width,844);
    await evaluate("document.getElementById('evidence').open=true");
    // Both measurements exclude the browser's vertical scrollbar.
    assert.equal(await evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth"),0,
      "overflow at "+width);
  }
  assert.deepEqual(exceptions, []);
  console.log("PASS map, Shift F, Shift A, retained orders, stopped fleet, 21 timestamps, 19 images, playback and keyboard");
}, ["--stage",resolve(stage)], resolve("operator_ui/serve_camera_stage.py"));
await writeFile(receipt,JSON.stringify(audit,null,2)+"\n");
