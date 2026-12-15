// Exercise the same map entrance and confirmation controls an operator uses.
import assert from "node:assert/strict";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, stage, output, publicUrl] = process.argv.slice(2);
if (!output) throw Error("Usage: node operator_ui/check_dispatch_composer.mjs PYTHON CHROME STAGE OUTPUT [PUBLIC_URL]");
const corpus = JSON.parse(await readFile("results/endurance-v2/square-dispatch/report.json", "utf8"));
const service = JSON.parse(await readFile(new URL("./static/fleet_dispatch_service.json", import.meta.url), "utf8"));
const receipt = {route_run:corpus.run_id, views:[]};
await mkdir(output,{recursive:true});

await withBrowser(python, chrome, async ({origin, cdp, evaluate, info, exceptions, onEvent}) => {
  receipt.browser = info.product;
  const entry = publicUrl || origin + "/";
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["*/interpret*","https://api.openai.com/*"]});
  const attemptedPreviews = [];
  onEvent("Network.requestWillBeSent",({request})=>{
    const url = new URL(request.url);
    if (url.pathname === "/interpret" || url.hostname === "api.openai.com") attemptedPreviews.push(url.origin);
  });
  const history = () => evaluate(`squareFleetInspection().history.map(({order,vehicle,from,to,seq,decision,mode,run_id}) =>
    ({order,vehicle,from,to,seq,decision,mode,run_id}))`);
  const text = selector => evaluate(`document.querySelector(${JSON.stringify(selector)}).textContent.trim()`);
  const rows = () => evaluate(`Array.from(document.querySelectorAll("#dispatchLegs [data-draft-vehicle]"),
    e => ({vehicle:e.dataset.draftVehicle,destination:e.dataset.draftDestination}))`);
  const marks = () => evaluate(`Array.from(document.querySelectorAll("#fleetLayer [data-dispatch-draft]"),
    e => ({leg:e.dataset.dispatchDraft, vehicle:e.dataset.fleetActor, destination:e.dataset.fleetStation,
           visible:!!e.getClientRects().length}))`);
  const routes = () => evaluate(`Array.from(document.querySelectorAll("#fleetLayer [data-draft-route]"),
    e => ({vehicle:e.dataset.draftRoute, seq:Number(e.dataset.routeSeq), length:e.getTotalLength()}))`);
  async function ready() {
    await cdp("Page.navigate",{url:entry});
    await until(async () => {try {return await evaluate("document.getElementById('dispatchOpen') && !!window.squareFleetInspection")} catch {return false}}, "map dispatch assistant",45000);
  }
  async function enter(value) {
    await evaluate("document.getElementById('dispatchRequest').focus();document.getElementById('dispatchRequest').select()");
    await cdp("Input.insertText",{text:value});
  }
  for (const [layout,width,height,touch,request] of [
    ["desktop",1440,900,false,"Send a 33 kg pallet to Shipping F and another to Packing D"],
    ["phone",390,844,true,"Send forklifts one and two to Shipping F and Packing D respectively"]
  ]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
    async function press(id, scroll = true) {
      const point = await evaluate(`(() => {
        const e = document.querySelector(${JSON.stringify("#" + id)});
        if (${scroll}) e.scrollIntoView({block:"center",behavior:"instant"});
        const r = e.getBoundingClientRect(), x = r.left+r.width/2, y=r.top+r.height/2;
        if (!r.width || !r.height || !e.contains(document.elementFromPoint(x,y))) throw Error("Covered control: "+e.id);
        return {x,y};
      })()`);
      if (touch) {
        await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
        await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      } else {
        await cdp("Input.dispatchMouseEvent",{type:"mousePressed",...point,button:"left",clickCount:1});
        await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",...point,button:"left",clickCount:1});
      }
    }
    await ready();
    assert.deepEqual(await history(),[]);
    const visible = id => evaluate(`document.getElementById(${JSON.stringify(id)})?.checkVisibility() === true`);
    async function capture(name) {
      const frame = await cdp("Page.captureScreenshot",{format:"jpeg",quality:88});
      await writeFile(join(output,layout+"-"+name+".jpg"),Buffer.from(frame.data,"base64"));
    }
    assert.equal(await visible("dispatchComposer"),false,"Visiting the map never opens the order composer");
    assert.equal(await visible("dispatchKeyField"),false,"The entrance never shows a credential field");
    await evaluate("document.fonts.ready.then(()=>true)");
    await capture("entrance");
    const resources = () => evaluate("performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname).filter(p=>/\\/fleet-dispatch\\.(css|js)$/.test(p))");
    assert.deepEqual(await resources(),[],"The optional composer must wait for the first click");
    await press("dispatchOpen");
    await until(async () => await evaluate("!!document.querySelector('#dispatchComposer:not([hidden]) #dispatchRequest')"),"open dispatch controls",10000);
    assert.equal(new Set(await resources()).size,2,"Load the signed script and style once on demand");
    assert.ok(await evaluate("document.getElementById('dispatchModeLocal').checked"),"Local AI starts ready for every visitor");
    assert.ok(await visible("dispatchRequest"));
    assert.ok(await visible("dispatchSettingsToggle"));
    assert.equal(await visible("dispatchModeApi"),false,"Opening the composer shows the task before provider settings");
    assert.equal(await visible("dispatchKeyField"),false);
    await capture("compose");
    await press("dispatchSettingsToggle");
    assert.deepEqual(await evaluate(`Array.from(document.querySelectorAll('input[name=dispatchMode]'), input =>
      [input.id, input.type, input.labels[0].textContent.trim()])`),[
      ["dispatchModeLocal","radio","Local AI"],["dispatchUseKey","radio","My API key"],["dispatchModeApi","radio","Team API"]
    ],"A single choice identifies who funds this preview");
    assert.ok(await visible("dispatchModeApi") && await visible("dispatchUseKey"));
    const deployment = await evaluate(`(() => {
      const meta = document.querySelector('meta[name=loadwise-dispatch-api]');
      return meta ? {endpoint:meta.content,funding:meta.dataset.funding,expires:meta.dataset.teamExpiresAt} : null;
    })()`);
    if (service.endpoint) {
      assert.equal(deployment.endpoint,service.endpoint);
      if (service.funding) assert.equal(deployment.funding,service.funding);
      assert.equal(deployment.expires,service.team_expires_at);
      const expired = service.team_expires_at && Date.now() >= Date.parse(service.team_expires_at);
      const teamAvailable = service.funding !== "personal-only" && !expired;
      assert.equal(await evaluate("dispatchModeApi.disabled"),!teamAvailable);
      if (teamAvailable) {
        await press("dispatchModeApi");
        assert.equal(await visible("dispatchKeyField"),false,"Team API never asks for a visitor key");
        await enter(request);
        assert.ok(await evaluate("dispatchModeApi.checked && !dispatchPreview.disabled"));
        await capture("team-api");
      }
      await press("dispatchUseKey");
      assert.ok(await visible("dispatchKeyField"));
      assert.ok(await evaluate("dispatchUseKey.checked && !dispatchModeApi.checked && dispatchKeyField.type === 'password' && dispatchPreview.disabled"));
      assert.ok((await text("#dispatchKeyNote")).includes(new URL(service.endpoint).origin));
      await capture("key-option");
    } else {
      assert.equal(deployment,null);
      assert.ok(await evaluate("dispatchModeApi.disabled && dispatchUseKey.disabled && dispatchModeLocal.checked"));
    }
    await press("dispatchClose");
    await press("dispatchOpen");
    assert.equal(await visible("dispatchModeApi"),false,"Reopening returns to the clean composer");
    assert.ok(await evaluate("dispatchModeLocal.checked && !dispatchSettings.open && !dispatchUseKey.checked"));
    // Once downloaded, the interpreter can draft without any server (including the developer's).
    const offlinePreview = layout === "desktop";
    if (offlinePreview) {
      await cdp("Network.enable");
      await cdp("Network.emulateNetworkConditions",{offline:true, latency:0, downloadThroughput:0, uploadThroughput:0});
      assert.equal(await evaluate("navigator.onLine"),false);
    }
    await enter(request);
    await press("dispatchPreview");
    await until(async () => (await rows()).length===2,"two proposed legs",8000);
    if (offlinePreview) {
      await cdp("Network.emulateNetworkConditions",{offline:false, latency:0, downloadThroughput:-1, uploadThroughput:-1});
    }
    const draft = await rows();
    assert.equal(new Set(draft.map(d => d.vehicle)).size,2);
    assert.deepEqual(draft.map(d => d.destination).sort(),["packing","shipping"]);
    assert.deepEqual(await history(),[],"Preview must not issue an order");
    await until(async () => (await routes()).filter(p=>p.length>0).length===2,"both projected routes",8000);
    const plannedRoutes = await routes();
    for (const leg of draft) {
      const path = plannedRoutes.find(p => p.vehicle === leg.vehicle);
      assert.equal(corpus.cases.find(r => r.seq === path.seq)?.destination, leg.destination);
    }
    const pins = await marks();
    draft.forEach((leg,i) => {
      const visible = pins.filter(p => p.visible && p.leg.split(",").includes(String(i+1)));
      assert.ok(visible.some(p => p.destination===leg.destination), "Missing destination marker: "+leg.destination);
      assert.ok(visible.some(p => p.vehicle===leg.vehicle), "Missing vehicle marker: "+leg.vehicle);
    });
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth+2"),"Horizontal overflow");
    if (touch) {
      await press("dispatchShowMap");
      assert.equal(await text("#dispatchReview"),"Review 2 orders");
    } else {
      assert.equal(await evaluate("document.getElementById('dispatchReview').getClientRects().length"),0);
      await evaluate("document.getElementById('map').scrollIntoView({block:'center',behavior:'instant'})");
    }
    const screenshot = await cdp("Page.captureScreenshot",{format:"jpeg",quality:88});
    await writeFile(join(output, layout+"-preview.jpg"),Buffer.from(screenshot.data,"base64"));
    if (touch) {
      await press("dispatchReview",false);
      assert.equal(await evaluate("document.activeElement.id"),"dispatchConfirm");
      assert.equal(await evaluate("Array.from(document.querySelectorAll('#dispatchLegs li, #dispatchConfirm'),e=>e.getBoundingClientRect()).every(r=>r.height>0 && r.top>=0 && r.bottom<=innerHeight)"),true,"Numbered assignments and confirmation are in view");
      assert.deepEqual(await history(),[],"Returning to review must leave both orders unsent");
    }
    await press("dispatchCancel");
    assert.deepEqual(await history(),[]);
    assert.deepEqual(await marks(),[],"Cancel clears the map preview");
    assert.ok(await evaluate("document.getElementById('dispatchReview').hidden"));
    assert.deepEqual(await routes(),[],"Cancel removes tentative routes");
    if (!await evaluate("document.getElementById('dispatchRequest').getClientRects().length")) await press("dispatchOpen");
    await enter(request);
    await press("dispatchPreview");
    await until(async () => (await rows()).length===2,"second preview",8000);
    await enter(request+" XYZ-UNKNOWN");
    assert.ok(await evaluate("document.getElementById('dispatchReview').hidden"),"Editing removes the return to review control");
    assert.ok(await evaluate("!document.getElementById('dispatchConfirm').getClientRects().length || document.getElementById('dispatchConfirm').disabled"),"Editing invalidates the preview");
    await enter("Send a forklift to Atlantis");
    await press("dispatchPreview");
    assert.deepEqual(await history(),[]);
    assert.deepEqual(await marks(),[]);
    const clarification = await text("#dispatchStatus");
    assert.ok(clarification.length > 0);
    await enter(request);
    await press("dispatchPreview");
    const accepted = await rows();
    await press("dispatchConfirm");
    await until(async () => (await history()).length===2,"commit both confirmed orders",6000);
    // An extra activation from a repeat click cannot submit the same draft.
    await evaluate("document.getElementById('dispatchConfirm').click()");
    const orders = await history();
    assert.equal(orders.length,2);
    for (const order of orders) {
      const row = corpus.cases.find(r => r.seq===order.seq);
      assert.ok(row && row.vehicle==="forklift");
      assert.deepEqual([order.run_id,order.decision,order.from,order.to,order.mode],
        [corpus.run_id,"ADMIT",row.origin_station,row.destination,"RECORDED_QNX"]);
      assert.ok(accepted.some(item => item.vehicle===order.vehicle && item.destination===order.to));
    }
    assert.deepEqual(await marks(),[]);
    assert.deepEqual(await routes(),[]);
    assert.ok(await evaluate("document.getElementById('dispatchReview').hidden"),"Confirmation clears the draft return button");
    // Start with an empty map again. The one-click presets must follow the same
    // review and commit path and never invoke either hosted interpretation mode.
    await ready();
    await until(async () => !(await history()).length && await visible("dispatchShift"), "clean preset map");
    await press("dispatchPair");
    await until(async () => (await rows()).length === 2, "two-forklift preview");
    assert.equal(await visible("dispatchRequest"), false);
    assert.deepEqual((await routes()).map(r => r.seq), [99, 65]);
    await press("dispatchShift");
    await until(async () => (await rows()).length === 5, "whole fleet preview");
    assert.deepEqual(await history(), []);
    assert.equal(await visible("dispatchKeyField"), false);
    assert.equal(await visible("dispatchRequest"), false);
    assert.equal(await text("#dispatchConfirm"), "Send 5 orders");
    const fleetPlan = await routes();
    assert.deepEqual(fleetPlan.map(r => r.seq), [99, 65, 43, 11, 147]);
    const fleetPins = await marks();
    const labels = await rows();
    for (const [index, route] of fleetPlan.entries()) {
      const leg = String(index + 1);
      const source = corpus.cases.find(c => c.seq === route.seq);
      assert.ok(source && source.decision === "ADMIT" && source.destination === labels[index].destination);
      assert.equal(source.vehicle, route.vehicle.replace(/-2$/, ""));
      assert.equal(route.vehicle, labels[index].vehicle);
      assert.ok(route.length > 0 && (await text("#dispatchLegs li:nth-child(" + leg + ")")).includes("#" + source.seq + " ADMIT"));
      assert.ok(fleetPins.some(m => m.visible && m.leg === leg && m.vehicle === route.vehicle));
      assert.ok(fleetPins.some(m => m.visible && m.leg === leg && m.destination === source.destination));
    }
    await capture("shift-preview");
    await press("dispatchCancel");
    assert.deepEqual(await routes(), []);
    assert.deepEqual(await history(), []);
    assert.ok(await evaluate("document.activeElement.id === 'dispatchShift'"));
    await press("dispatchShift");
    await press("dispatchLegs li:nth-child(2) button",false);
    assert.equal(await text("#dispatchConfirm"), "Send all 5 orders");
    assert.equal(await evaluate("document.querySelector('path.draftTrace').dataset.routeSeq"),"65");
    assert.deepEqual(await history(),[]);
    await press("dispatchConfirm", false);
    await until(async () => (await history()).length === 5, "all five routes confirmed");
    assert.equal(await evaluate("document.querySelectorAll('.draftTrace,.draftMatch,.draftDim,[data-planned]').length"),0);
    const fleetOrders = await history();
    for (const [i, order] of fleetOrders.entries()) {
      const route = fleetPlan[i], source = corpus.cases.find(c => c.seq === route.seq);
      assert.deepEqual(order, {order:i+1,vehicle:route.vehicle,from:source.origin_station,to:source.destination,
        seq:route.seq,decision:"ADMIT",mode:"RECORDED_QNX",run_id:corpus.run_id});
    }
    assert.equal(await visible("dispatchComposer"), false);
    await until(() => evaluate("motionMonitor.open && motionSource.value === 'moving' && document.querySelectorAll('.motionFleetRow').length === 5"), "track all five including pickup");
    assert.deepEqual(await routes(), []);
    if (!touch) {
      await press("mapSizeToggle");
      await until(() => evaluate("document.querySelector('.mapExpanded .motionFleetRows')?.scrollHeight === document.querySelector('.motionFleetRows').clientHeight"), "five visible telemetry rows");
    }
    await capture("shift-confirmed");
    receipt.views.push({layout,width,height,request,offlinePreview,draft,pins,plannedRoutes,clarification,orders,fleetPlan,fleetOrders});
    console.log(layout, "PASS", orders.map(o => o.vehicle+" → "+o.to+" #"+o.seq).join(", "));
  }
  assert.deepEqual(attemptedPreviews,[],"Inspecting deployment options and using Local AI never requests hosted inference");
  assert.deepEqual(exceptions,[]);
}, ["--stage",resolve(stage)], "operator_ui/serve_camera_stage.py");
await writeFile(join(output,"dispatch-check.json"),JSON.stringify(receipt,null,2)+"\n");
