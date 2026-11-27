// Exercise the shared map's actual ordinary dispatcher and the freight drawer
// in both booking orders. The main freight checker owns pointer/touch layout.
import assert from "node:assert/strict";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,browser]=process.argv.slice(2);
const url=pathToFileURL(path.resolve("submission/Fleet-Orders.html"));
url.searchParams.set("workcell","receiving");
await withBrowser(python,browser,async({cdp,evaluate,exceptions,info})=>{
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"sessionStorage.setItem('loadwise.ident.seen','1')"});
  await cdp("Page.navigate",{url:url.href});
  await until(()=>evaluate("!!window.loadWiseFreightRoad && !!document.querySelector('[data-go]')"),"map traffic hook",60000);
  const click=selector=>evaluate(`document.querySelector(${JSON.stringify(selector)}).click()`);
  async function route(destination){
    await evaluate(`(()=>{const v=document.getElementById('fleetVehicle'),d=document.getElementById('fleetDestination');
      v.value='forklift';v.dispatchEvent(new Event('change',{bubbles:true}));d.value=${JSON.stringify(destination)};
      d.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  }
  const phase=()=>evaluate("factoryWorkcells.inspection().freight_orders.phase");
  const history=()=>evaluate("squareFleetInspection().history.length");
  const status=()=>evaluate("fleetStatus.textContent");
  assert.equal(await evaluate("loadWiseFleetTraffic().length"),5);
  await click("#workcellClose");await route("dispatch");
  assert.equal(await evaluate("fleetAssign.disabled"),false,await status());
  await click("#fleetAssign");assert.equal(await history(),1);
  await evaluate("factoryWorkcells.open('receiving')");await click("[data-go]");
  assert.equal(await phase(),"draft");
  assert.match(await evaluate("document.querySelector('[data-notice]').textContent"),/FL1/);
  assert.equal(await evaluate("shippingRackMap.rack.snapshot().slots.filter(p=>p.reserved_by).length"),0);

  await click("#workcellClose");await click("#fleetReset");
  await evaluate("factoryWorkcells.open('receiving')");await click("[data-go]");
  assert.equal(await phase(),"retrieving");assert.equal(await evaluate("loadWiseFreightRoad.mode"),"transfer");
  await click("#workcellClose");await route("dispatch");
  assert.equal(await evaluate("fleetAssign.disabled"),true);assert.match(await status(),/PT1 has reserved/);
  await click("#fleetAssign");assert.equal(await history(),0);
  await route("storage");
  assert.equal(await evaluate("fleetAssign.disabled"),false,await status());
  await click("#fleetAssign");assert.equal(await history(),1);
  await click("#fleetReset");await route("dispatch");
  assert.equal(await evaluate("loadWiseFreightRoad.mode"),"");
  assert.equal(await evaluate("fleetAssign.disabled"),false,await status());
  assert.deepEqual(exceptions,[]);
  console.log(info.product+" PASS: pending FL1 blocks PT1; PT1 blocks conflicting FL1; disjoint packing–storage accepted; reset releases reservation.");
});
