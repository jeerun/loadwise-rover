// Usage: node operator_ui/check_shift_board.mjs chromium|webkit SITE_ROOT/ OUTPUT [390x844]
// Only the browser integrator receives a controlled clock. Dispatch, handoffs
// and the recorded QNX replies go through the ordinary page and controls.
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {createHash} from "node:crypto";
import {mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {testClock} from "./fleet_review_clock.mjs";

const [engine,base,out,size="1440x900"] = process.argv.slice(2);
assert.ok(out && base.endsWith("/") && /^https?:/.test(base));
const [width,height] = size.split("x").map(Number), touch=width<=800;
const runner=createRequire(import.meta.url)("playwright")[engine];
const browser=await runner.launch(engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
const audit={engine,version:browser.version(),base,size,touch,errors:[],writes:[],samples:[],assets:[]};
const sha=b=>createHash("sha256").update(b).digest("hex");
await mkdir(out,{recursive:true});
try {
  const page=await browser.newPage({viewport:{width,height},hasTouch:touch,isMobile:touch,reducedMotion:"reduce"});
  page.setDefaultTimeout(45000);
  page.on("pageerror",e=>audit.errors.push(String(e)));
  page.on("console",m=>{if(/GL_INVALID|GLSL|THREE\.WebGLProgram|shader error/i.test(m.text())) audit.errors.push(m.text());});
  page.on("request",r=>{if (r.method()!=="GET") audit.writes.push(r.method());});
  page.on("response",r=>{
    const u=new URL(r.url());
    if (r.status()===404 && u.pathname==="/api/square/status" && ["localhost","127.0.0.1"].includes(u.hostname))return;
    if (r.status()>=400) audit.errors.push(r.status()+" "+u.pathname);
    if (u.pathname.match(/\/shift-board\.(css|js)$/))audit.assets.push(u.pathname.split("/").pop());
  });
  const manifest=await page.request.get(new URL("manifest.json",base).href);
  assert.equal(manifest.status(),200);
  audit.manifest=sha(await manifest.body());
  const state=()=>page.evaluate(()=>window.squareFleetInspection());
  const click=s=>touch?page.locator(s).tap():page.locator(s).click();
  const advance=async t=>{
    await page.evaluate(t=>window.opticsClock.target=1000+Math.round(1000*t),t);
    await page.waitForFunction(t=>Math.abs(window.squareFleetInspection().time_s-t)<1e-6,t,{timeout:120000});
  };
  const capture=async(label,pattern)=>{
    const section=page.locator("#shiftStrip");
    if(pattern) await page.waitForFunction(p=>new RegExp(p).test(document.querySelector("#shiftStrip strong").textContent),pattern,{timeout:10000}).catch(async e=>{
      const s=await state();
      console.error(pattern,await section.innerText(),s.vehicles.map(a=>[a.id,a.state,a.operator_stop?.phase]));
      throw e;
    });
    const data=await page.evaluate(()=>{
      const board=document.getElementById("shiftStrip");
      const bars=[...board.querySelectorAll("i:not([hidden])")].map(b=>[b.dataset.activity,Number(b.style.flexGrow)]);
      const totals=[...document.querySelectorAll("#deliveryTotals dd")].map(d=>[d.textContent,d.getBoundingClientRect().top]);
      const text=board.querySelector("strong").textContent;
      const {time_s,paused,history}=window.squareFleetInspection();
      return {bars,text,totals,time_s,paused,placements:history.filter(r=>r.placed_at!=null).length,
        bodyOverflow:document.documentElement.scrollWidth-innerWidth,
        parent:board.parentNode.id,boardOverflow:board.scrollWidth-board.clientWidth};
    });
    assert.equal(await section.count(),1);
    assert.equal(data.parent,touch?"drawing":"fleetPanel");
    if(pattern){
      assert.ok(await section.isVisible());
      assert.equal(data.bars.reduce((s,r)=>s+r[1],0),5);
      const vehicles=(await state()).vehicles;
      const active=vehicles.filter(a=>a.state==="Moving" && !a.operator_stop);
      assert.equal(Number(data.totals[0][0]),active.length);
      assert.equal(data.bars.find(([p])=>p==="move")?.[1] ?? 0,active.length);
      assert.ok(data.boardOverflow<2,"Strip overflow "+JSON.stringify(data));
    }
    assert.ok(data.bodyOverflow<2);
    assert.ok(data.totals.every(r=>Math.abs(r[1]-data.totals[0][1])<=.5));
    audit.samples.push({label,...data});
    const bytes=await page.screenshot({path:join(out,label+".jpg"),type:"jpeg",quality:94});
    audit.samples.at(-1).image=sha(bytes);
    return data;
  };
  await page.addInitScript(testClock);
  await page.goto(base,{waitUntil:"domcontentloaded",timeout:60000});
  await page.waitForFunction(()=>document.documentElement.dataset.serviceBanks &&
    document.documentElement.dataset.factoryEquipment==="ready" && !document.querySelector("[data-loadwise-intro]"));
  const optics=()=>page.evaluate(()=>{
    const world=window.fleetVehicleCameraScene().world;
    const banks=world.children.filter(o=>o.name==="Service banks · optical fittings");
    const m=banks[0];
    const alley=world.getObjectByName("Transfer alley"), west=world.getObjectByName("West backdrop");
    return {copies:banks.length,meshes:m.children.length,alley:alley.count,west:west.count,
      horizon:west.parent.name,
      fittings:m.children.filter(x=>x.isInstancedMesh).reduce((n,x)=>n+x.count,0),
      labels:m.children.find(o=>o.material.name==="Service identification").geometry.index.count/6,
      finite:[...m.children,alley,west].every(x=>!x.instanceMatrix||x.instanceMatrix.array.every(Number.isFinite))};
  });
  audit.banks=await optics();
  assert.deepEqual(audit.banks,{copies:1,meshes:3,alley:116,west:115,
    horizon:"Outside the works · perspective backdrop",fittings:962,labels:17,finite:true});
  assert.deepEqual(audit.assets.sort(),["shift-board.css","shift-board.js"]);
  assert.equal(await page.locator("#shiftStrip").isVisible(),false);
  await capture("floor");
  await click("#motionMonitor > summary");
  await page.waitForFunction(()=>!document.getElementById("motionMonitor").open);
  await click("#dispatchShift");
  await page.waitForFunction(()=>document.querySelectorAll("[data-draft-route]").length===5);
  assert.equal((await state()).history.length,0);
  await click("#dispatchConfirm");
  await page.waitForFunction(()=>window.squareFleetInspection().history.length===5);
  audit.orders=(await state()).history.map(h=>[h.vehicle,h.to,h.seq,h.decision,h.mode,h.run_id]);
  assert.deepEqual(audit.orders,[
    ["forklift","shipping",99],["forklift-2","packing",65],["carrier","conveyor",43],
    ["carrier-2","storage",11],["scout","dispatch",147]
  ].map(a=>[...a,"ADMIT","RECORDED_QNX","square-dispatch-4f26b7cb870805aa"]));
  const loading=await capture("pickup","4 picking up.*1 waiting");
  assert.deepEqual(loading.bars,[["load",4],["wait",1]]);
  assert.match(await page.locator("#deliveryFeedback").textContent(),/Both forklifts are busy/);
  assert.ok(await page.locator("#deliverySend").isDisabled());
  const timeline="#shiftStrip .shiftTimeline";
  if(touch)await click(timeline);
  else await page.locator(timeline).press("Enter");
  await page.locator("#shiftReport[open]").waitFor();
  assert.equal(await page.locator(".srRows .srRow").count(),5);
  await capture("timeline");
  await click("#shiftReport .srBack");
  await page.waitForFunction(()=>document.activeElement?.classList.contains("shiftTimeline"));
  await advance(8);
  const moving=await capture("route","moving");
  assert.ok(moving.bars.some(([status,n])=>status==="move"&&n>=2));
  await click("#fleetPause");
  await capture("paused","^Paused");
  assert.equal((await state()).paused,true);
  await click("#fleetPause");
  await advance(14.6);
  await click("#fleetMapTruckStop");
  assert.equal((await state()).vehicles.find(a=>a.id==="forklift").operator_stop.phase,"braking");
  await capture("braking","braking");
  await advance(16);
  await capture("stop","stopped");
  await advance(18.8);
  await click("#fleetMapTruckStop");
  await advance(32);
  const before=await capture("queue","2 to unload");
  assert.deepEqual(before.totals.map(r=>r[0]),["2","2","0"]);
  const reserved=(await state()).vehicles.find(a=>a.id==="scout");
  assert.equal(reserved.state,"Waiting");
  assert.ok(reserved.eta_remaining_s>0 && reserved.wait_until_s>32,"Wait with a scheduled ETA");
  for (const t of [32,49]) {
    if(t!==32)await advance(t);
    for(let j=0;j<2;++j) {
      const action="#shiftStrip .shiftReview";
      const ref=await page.locator(action).getAttribute("data-target");
      const journal=(await state()).history;
      await click(action);
      await page.waitForFunction(ref=>{
        const b=document.activeElement?.dataset;
        return b?.handoffVehicle+"/"+b?.handoffOrder===ref;
      },ref);
      assert.deepEqual((await state()).history,journal,"Review may locate a control, never release a load");
      const [vehicle,order]=ref.split("/");
      const button='#deliveryHandoffs [data-handoff-order="'+order+'"][data-handoff-vehicle="'+vehicle+'"]';
      assert.ok(await page.locator(button).isEnabled());
      await click(button);
      await page.waitForFunction(n=>window.squareFleetInspection().history.find(r=>r.order===n).placement_started_at!=null,Number(order));
    }
    await capture("placing-"+t,"2 placing");
  }
  await advance(71);
  const done=await capture("complete","5 ready");
  assert.equal(done.placements,4);
  assert.deepEqual(done.totals.map(r=>r[0]),["0","0","4"]);
  assert.ok(await page.locator("#shiftStrip .shiftReview").isHidden());
  assert.deepEqual(await optics(),audit.banks);
  await click("#fleetReset");
  await page.locator("#shiftStrip").waitFor({state:"hidden"});
  assert.deepEqual((await state()).history,[]);
  assert.deepEqual(await optics(),audit.banks);
  assert.deepEqual(audit.errors,[]);
  assert.deepEqual(audit.writes,[]);
  audit.pass=true;
  console.log("PASS",engine,size,audit.manifest,audit.banks,audit.samples.length,"views");
} finally {
  await writeFile(join(out,"review.json"),JSON.stringify(audit,null,2)+"\n");
  await browser.close();
}
