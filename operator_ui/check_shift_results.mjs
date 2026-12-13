// Exercise the registered five jobs from the film with a fresh operator timeline.
// node operator_ui/check_shift_results.mjs chromium|webkit|firefox URL OUTPUT [WIDTHxHEIGHT] [--negative]
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";
import {testClock} from "./fleet_review_clock.mjs";

const negative = process.argv.includes("--negative");
const [engine, root, out, size="1440x900"] = process.argv.slice(2).filter(a=>a!=="--negative");
if (negative) assert.ok(["127.0.0.1","localhost","[::1]"].includes(new URL(root).hostname),
  "Only exercise broken downloads against a loopback stage");
assert.ok(out && root.endsWith("/"), "Pass engine, site root with trailing slash, output directory and optional viewport");
const [width,height] = size.split("x").map(Number);
const touch = width < 1080 && engine !== "firefox";
const runner = createRequire(import.meta.url)("playwright")[engine];
const baseline = JSON.parse(await readFile(new URL("../results/web-sweep/one-map/domain-session.json", import.meta.url)));
const sha = data => createHash("sha256").update(data).digest("hex");
const report = {origin:root,engine,width,height,touch,clock:"fixed browser simulation",errors:[],writes:[],resources:[],views:{}};
await mkdir(out,{recursive:true});
const options = engine==="chromium" ? {executablePath:process.env.CHROME_PATH} : {};
if (engine==="firefox") options.env = {...process.env,MOZ_HEADLESS_WIDTH:String(width),MOZ_HEADLESS_HEIGHT:String(height)};
// In separate contexts, fail each integrity check once. A broken stylesheet
// must leave an actual click target over the map. Never bypass hit testing.
async function checkRetry(browser, ext) {
  const page = await browser.newPage({viewport:{width,height},isMobile:touch,hasTouch:touch,reducedMotion:"reduce"});
  page.setDefaultTimeout(35000);
  const click = selector => touch ? page.locator(selector).tap() : page.locator(selector).click();
  const history = () => page.evaluate(()=>window.squareFleetInspection().history);
  const marker = () => page.evaluate(()=>Boolean(window.resultProbe ||
    getComputedStyle(document.documentElement).getPropertyValue("--result-probe")));
  const css = ext==="css";
  let attempts = 0;
  await page.addInitScript(testClock);
  await page.route("**/fleet-results."+ext, route=>++attempts===1 ?
    route.fulfill({status:200, contentType:css?"text/css":"text/javascript",
      body:css?":root{--result-probe:1}":"window.resultProbe=1;"}) : route.continue());
  await page.goto(root,{waitUntil:"domcontentloaded"});
  await page.waitForFunction(()=>document.documentElement.dataset.factoryEquipment==="ready" &&
    !document.querySelector("[data-loadwise-intro]"));
  await click("#dispatchShift");
  await click("#dispatchConfirm");
  await page.getByRole("button",{name:"Retry results"}).waitFor();
  const first = await history();
  assert.equal(first.length,5);
  assert.equal(await marker(),false,"An unverified file took effect");
  assert.equal(attempts,1);
  await click("#shiftResults");
  await page.locator("#shiftReport").waitFor({state:"attached"});
  await click("#shiftResults");
  await page.locator("#shiftReport[open] .srRow").first().waitFor();
  assert.equal(await page.locator(".srRow").count(),5);
  assert.equal(attempts,2);
  assert.equal(await marker(),false);
  assert.deepEqual(await history(),first,"Retry changed the orders");
  await page.close();
  return {ext,attempts,orders:first.length};
}

const browser = await runner.launch(options);
try {
  const page = await browser.newPage({viewport:{width,height},isMobile:touch,hasTouch:touch,reducedMotion:"reduce"});
  report.version = browser.version();
  page.setDefaultTimeout(45000);
  page.on("pageerror", e=>report.errors.push(e.message));
  page.on("request", req=>{
    if (req.method()!=="GET") report.writes.push(req.method());
    if (req.url().includes("/fleet-results.")) report.resources.push(new URL(req.url()).pathname.split("/").pop());
  });
  page.on("response", res=>{
    // The local static test server has no optional live presenter endpoint.
    const u = new URL(res.url());
    if (res.status()===404 && ["localhost","127.0.0.1","[::1]"].includes(u.hostname) && u.pathname==="/api/square/status") return;
    if (res.status()>=400) report.errors.push(res.status()+" "+u.pathname);
  });
  const click = s => touch ? page.locator(s).tap() : page.locator(s).click();
  const state = () => page.evaluate(()=>window.squareFleetInspection());
  const metrics = () => page.locator("#shiftReport .srMetrics b").allTextContents();
  const capture = async name=>{
    const bytes = await page.screenshot({type:"jpeg",quality:92,path:join(out,name+".jpg")});
    report.views[name] = sha(bytes);
    const overflow = await page.evaluate(()=>[document.documentElement,...document.querySelectorAll("#shiftReport[open],#shiftReport[open] .srScroll,#shiftReport[open] .srGrid")]
      .filter(el=>el.scrollWidth>el.clientWidth+1).map(el=>[el.id||el.className,el.scrollWidth,el.clientWidth]));
    assert.deepEqual(overflow,[],name+" overflow "+JSON.stringify(overflow));
  };
  const advance = async t=>{
    await page.evaluate(t=>{window.opticsClock.target=1000+Math.round(1000*t)},t);
    await page.waitForFunction(t=>Math.abs(window.squareFleetInspection().time_s-t)<1e-6,t,{timeout:95000});
  };
  const getManifest = async()=>{
    const r = await page.request.get(new URL("manifest.json",root).href);
    assert.ok(r.ok());
    return sha(await r.body());
  };
  report.manifest = await getManifest();
  await page.addInitScript(testClock);
  await page.goto(root,{waitUntil:"domcontentloaded"});
  await page.waitForFunction(()=>document.documentElement.dataset.factoryEquipment==="ready"&&!document.querySelector("[data-loadwise-intro]"));
  await page.selectOption("#fleetRate","1");
  await click("#dispatchShift");
  await page.waitForFunction(()=>document.querySelectorAll("[data-draft-route]").length===5);
  assert.deepEqual(report.resources,[]);
  assert.equal((await state()).history.length,0);
  assert.equal(await page.locator("#shiftResults").count(),0);
  await click("#dispatchConfirm");
  await page.waitForFunction(()=>document.querySelectorAll(".motionFleetRow").length===5 && !!document.getElementById("shiftReport"));
  report.orders = (await state()).history.map(r=>[r.vehicle,r.to,r.seq,r.decision,r.mode,r.run_id]);
  assert.deepEqual(report.orders,baseline.orders);
  assert.deepEqual(report.resources.sort(),["fleet-results.css","fleet-results.js"]);
  await click("#mapSizeToggle");
  await advance(8);
  await capture("dispatch");
  await click('[data-camera-preview="forklift"]');
  await advance(14.6);
  await click("#fleetCameraTruckStop");
  assert.equal((await state()).vehicles.find(v=>v.id==="forklift").operator_stop.phase,"braking");
  await advance(16);
  await click("#shiftResults");
  await page.locator('.srRow[data-order="1"][data-phase="operator-stop"]').waitFor();
  assert.equal(await page.locator(".srBack").textContent(),"Back to camera");
  assert.deepEqual(await metrics(),["0 / 4","0 kg","0 / 1","16.0 s"]);
  assert.match(await page.locator(".srEvents").textContent(),/Stop requested14\.6 s/);
  await capture("stop");
  await click(".srBack");
  assert.equal(await page.locator("#fleetCameras").getAttribute("data-vehicle"),"forklift");
  await click("#fleetCameraBack");
  await advance(18.8);
  await click("#fleetMapTruckStop");

  await advance(32);
  const unload = id=>click('#fleetMapHandoffs [data-handoff-order="'+id+'"]');
  for (const id of [2,4]) await unload(id);
  await advance(49);
  await click("#shiftResults");
  await page.locator('.srRow[data-order="3"][data-phase="awaiting-unload"]').waitFor();
  assert.deepEqual(await metrics(),["2 / 4","63 kg","0 / 1","49.0 s"]);
  await capture("partial");
  await click(".srBack");
  for (const id of [1,3]) await unload(id);
  await advance(71);
  await page.waitForFunction(()=>document.querySelectorAll(".srBrief [data-phase=placed]").length===4 &&
    !!document.querySelector(".srBrief [data-phase=visit-complete]") && document.querySelectorAll(".wireEntry [data-wire=reply]").length===5);
  assert.match(await page.locator(".shiftRecap").innerText(),/126 kg/);
  assert.match(await page.locator(".commandFeedLatest").textContent(),/5 route replies/);
  const done = await state();
  const placed = done.history.filter(r=>Number.isFinite(r.placed_at));
  assert.equal(placed.length,4);
  assert.equal(placed.reduce((acc,r)=>acc+r.manifest.mass_kg,0),126);
  const scout = done.history.find(r=>r.vehicle==="scout");
  assert.equal(scout.manifest.cargo_id,"travel");
  assert.ok(!Number.isFinite(scout.placed_at) && Number.isFinite(scout.arrived_at));
  const last = Math.max(...placed.map(r=>r.placed_at),scout.arrived_at);
  await capture("complete-map");

  await click("#shiftResults");
  const first = Math.min(...done.history.map(r=>r.requested_at));
  assert.equal(first,0);
  const totals = ["4 / 4","126 kg","1 / 1",(last-first).toFixed(1)+" s"];
  assert.deepEqual(await metrics(),totals);
  assert.equal(await page.locator(".srTrack .stop").count(),1);
  assert.equal(await page.locator(".srTrack .resume").count(),1);
  await capture("results");
  const raw = await page.evaluate(()=>Object.fromEntries([...document.querySelectorAll(".wireEntry")].map(entry=>
    [entry.dataset.order, ["request","reply"].map(field=>entry.querySelector('[data-wire="'+field+'"]').textContent)])));
  report.commands = [];
  for (const row of done.history) {
    const selector = '.srRow[data-order="'+row.order+'"]';
    if (!await page.locator(selector+'[aria-expanded=true],'+selector+'[aria-pressed=true]').count()) await click(selector);
    await page.waitForFunction(({order,reply})=>document.querySelector(".srDetail").dataset.order===String(order) &&
      document.querySelector('.srDetail [data-wire=reply]')?.textContent===reply, {order:row.order,reply:raw[row.order][1]});
    if (!await page.locator(".srQnx details[open]").count()) await click(".srQnx summary");
    const pair = await page.locator(".srWire pre").allTextContents();
    assert.deepEqual(pair,raw[row.order]);
    const tokens = pair[1].trim().split(/\s+/);
    assert.deepEqual(tokens.slice(0,5),["LWSQ1","C",row.run_id,String(row.seq),row.decision]);
    assert.equal(Number(tokens.at(-1)),row.route_evidence.guest_decision_ns);
    assert.match(await page.locator(".srEvents").textContent(),row.vehicle==="scout"?/Arrived/:/Placed/);
    report.commands.push({order:row.order,seq:row.seq,request:sha(pair[0]),reply:sha(pair[1])});
    if (row.vehicle==="scout") await capture("visit");
  }
  await advance(77);
  assert.deepEqual(await metrics(),totals,"Elapsed time continued after the last task");
  const [download] = await Promise.all([page.waitForEvent("download"),click(".srSave")]);
  assert.equal(download.suggestedFilename(),"loadwise-shift-log.json");
  const path = join(out,"shift.json");
  await download.saveAs(path);
  const bytes = await readFile(path);
  report.log = sha(bytes);
  const log = JSON.parse(bytes);
  assert.equal(log.orders.length,5);
  for (const row of done.history) {
    const saved = log.orders.find(r=>r.order===row.order);
    assert.equal(saved.qnx.sequence,row.seq);
    assert.equal(saved.qnx.run_id,row.run_id);
    assert.equal(saved.timeline.requested_s,row.requested_at);
    assert.equal(saved.timeline.placed_s,row.placed_at??null);
    assert.equal(saved.timeline.arrived_s,row.arrived_at);
    assert.deepEqual(saved.browser_motion_events,row.browser_motion_events);
  }
  assert.deepEqual((await state()).history,done.history,"Reviewing the shift affected the original orders");
  if (!touch) await page.keyboard.press("Escape");
  else await click(".srBack");
  await page.locator("#shiftReport").waitFor({state:"hidden"});
  assert.ok(await page.locator(".mapExpanded").count(),"Closing the report closed the map");
  await click('.srBrief button[data-order="4"]');
  assert.equal(await page.locator(".srDetail").getAttribute("data-order"),"4");
  await click(".srBack");
  await click("#mapSizeToggle");
  await click("#fleetReset");
  await page.locator("#shiftResults").waitFor({state:"hidden"});
  assert.equal((await state()).history.length,0);
  assert.equal(await page.locator(".srBrief button").count(),0);

  // The browser may have been open for some time before dispatch.
  // An operator's elapsed time starts at the first order, even after reset.
  const step = async seconds=>{
    const end = (await state()).time_s + seconds;
    await page.evaluate(dt=>{window.opticsClock.target+=dt*1000},seconds);
    await page.waitForFunction(t=>Math.abs(window.squareFleetInspection().time_s-t)<1e-6,end);
  };
  await step(3);
  await click("#dispatchShift");
  await click("#dispatchConfirm");
  await page.waitForFunction(()=>window.squareFleetInspection().history.length===5);
  const start = (await state()).history[0].requested_at;
  assert.ok(start>=3-1e-6);
  await step(2);
  await click("#shiftResults");
  const end = (await state()).time_s;
  assert.ok(Math.abs(end-start-2)<1e-6);
  assert.deepEqual(await metrics(),["0 / 4","0 kg","0 / 1","2.0 s"]);
  const clock = await page.locator(".srClock span").textContent();
  assert.equal(clock,"Browser clock  "+start.toFixed(1)+" s – "+end.toFixed(1)+" s");
  report.delayed = {start,end,clock,elapsed:(await metrics())[3]};
  await click(".srBack");
  await click("#fleetReset");
  assert.equal((await state()).history.length,0);
  assert.equal(await getManifest(),report.manifest);
  assert.deepEqual(report.errors,[]);
  assert.deepEqual(report.writes,[]);
  if (negative) {
    report.retries = [];
    for (const ext of ["css","js"]) report.retries.push(await checkRetry(browser,ext));
    console.log("PASS retry", report.retries);
  }
  report.totals = totals;
  console.log("PASS",engine,size,report.orders.map(row=>row[2]),totals,report.manifest);
} catch (error) {
  const page = browser.contexts()[0]?.pages()[0];
  await page?.screenshot({path:join(out,"failure.png")}).catch(()=>{});
  throw error;
} finally {
  await writeFile(join(out,"review.json"),JSON.stringify(report,null,2)+"\n");
  await browser.close();
}
