// Run from the repository root. All simulation is local to the browser or Node.
// node operator_ui/check_stop_comparison.mjs --model PYTHON OUTPUT
// node operator_ui/check_stop_comparison.mjs chromium|webkit|firefox URL/ OUTPUT [WIDTHxHEIGHT] [--negative]
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";
import {compileFunction} from "node:vm";
import {gunzipSync} from "node:zlib";

const negative=process.argv.includes("--negative");
const [engine,root,out,size="1440x900"]=process.argv.slice(2).filter(a=>a!=="--negative");
assert.ok(out,"Expected a Python path or URL and an output directory");
await mkdir(out,{recursive:true});
const sha=b=>createHash("sha256").update(b).digest("hex");
const json=async file=>JSON.parse(await readFile(file));
const bytes=await readFile("results/endurance-v2/square-dispatch/wire.json.gz");
const journal=JSON.parse(gunzipSync(bytes));
const packets=[99,65].map(seq=>journal[seq-1]);
const runID="square-dispatch-4f26b7cb870805aa";
const trucks=[["forklift","packing","shipping",99],["forklift-2","storage","packing",65]];
const report={study:"Packing D brake comparison",clock:"browser simulation · 25 Hz",run_id:runID,
  journal_sha256:sha(bytes),orders:trucks};
const save=async(name,data)=>writeFile(join(out,name),JSON.stringify(data,null,2)+"\n");
const near=(a,b,eps=1e-9)=>assert.ok(Math.abs(a-b)<eps,`${a} differs from ${b}`);
const validateOrders=orders=>{
  assert.deepEqual(orders.map(o=>[o.vehicle,o.from,o.to,o.seq]),trucks);
  for (const o of orders) {
    assert.equal(o.mode,"RECORDED_QNX");assert.equal(o.decision,"ADMIT");assert.equal(o.run_id,runID);
    assert.equal(o.manifest.mass_kg,33);
    assert.equal(o.manifest.cargo_id,"loaded-pallet");
    assert.equal(o.manifest.station_id,o.to);
    assert.ok(journal[o.seq-1].command.startsWith("LWSQ1 C "+runID+" "+o.seq+" ADMIT ADMITTED "));
  }
};

async function sweep(python) {
  // Evaluate the same local source attachments that build the site. Never
  // execute a downloaded page or use the display's answers as an oracle.
  const site=await json("sim/factory_square.json"), inventory=(await json("sim/square_equipment.json")).equipment;
  const native=await json("results/endurance-v2/square-dispatch/report.json");
  const [solids,edits,catalog]=JSON.parse(execFileSync(python,["-B","-c",`
import json
from operator_ui.forklift_turn_attachments import scheduler_edits
from operator_ui.forklift_stop_attachments import stop_edits
from operator_ui.export_factory_square import build_fleet_cargo
from sim.square_layout import surveyed_solids
with open('sim/factory_square.json') as f: site=json.load(f)
with open('sim/square_equipment.json') as f: inventory=json.load(f)
print(json.dumps([surveyed_solids(site,inventory),[*scheduler_edits().items(),*stop_edits().items()],build_fleet_cargo()]))
`],{maxBuffer:20*1024*1024}));
  const src=async path=>(await readFile(path,"utf8")).replaceAll("\r\n","\n");
  let page=await src("submission/Fleet-Orders.html");
  for(const [anchor,value] of edits) {
    assert.equal(page.split(anchor).length,2,"Unique scheduler attachment "+anchor.slice(0,60));
    page=page.replace(anchor,()=>value);
  }
  const schedule=page.slice(page.indexOf("function squareFleetSchedule("),page.indexOf("function installSquareFleet("));
  const motion=await src("operator_ui/static/fleet_corner_motion.js");
  const model=await src("operator_ui/static/fleet_stop_model.js");
  report.normalized_sources={scheduler:sha(schedule),motion:sha(motion),study:sha(model)};
  const {squareFleetSchedule,compareForkliftStops,corner}=compileFunction(
    [motion,schedule,model,"return {squareFleetSchedule,compareForkliftStops,corner:globalThis.fleetCornerMotion}"].join("\n"),
    ["globalThis"])({});
  const make=()=>squareFleetSchedule(site,native.cases,inventory,native.run_id,catalog,corner.create(site,inventory,solids));
  const study=compareForkliftStops(make);
  assert.deepEqual([study.first,study.last,study.bend,study.rest,study.finish,study.lead,study.hz],[166,366,253,30,103,16,25]);
  for(const x of [NaN,165,166.5,367]) assert.throws(()=>study.run(x));
  const copy=structuredClone(native.cases);
  const rejected=compareForkliftStops(()=>squareFleetSchedule(site,copy,inventory,native.run_id,catalog,corner.create(site,inventory,solids)));
  copy.length=0;
  assert.throws(()=>rejected.run(study.first));
  const tests=[],limits=corner.limits;
  let frames=0,waiting=0,brakes=0;
  for(let index=study.first;index<=study.last;index++) {
    const test=study.run(index), end=test.frames.at(-1);
    validateOrders(test.orders);
    assert.equal(test.frames.length,120);
    const start=test.frames[study.lead],stationary=test.frames[study.lead+study.rest];
    assert.equal(start.one.phase,"braking");assert.ok(start.one.speed>0);
    assert.equal(stationary.one.phase,"held");
    let distance=0,brake=0;
    for(const [j,f] of test.frames.entries()) {
      assert.equal(f.t,j-study.lead);
      near(f.clock,(index+f.t)/study.hz);
      const prev=test.frames[j-1];
      for(const id of ["one","two"]) {
        const a=f[id];
        assert.ok([a.angle,...a.pos,a.speed,...a.wheels.steer,...a.wheels.roll].every(Number.isFinite));
        assert.equal(a.wheels.steer.length,4);assert.equal(a.wheels.roll.length,4);
        assert.ok(a.wheels.steer.every(x=>Math.abs(x)<=limits.steer_limit_rad+1e-8));
        near(a.angle,a.wheels.yaw);near(a.speed,a.wheels.speed);
        assert.deepEqual(a.pos,a.wheels.xy);
        if(!prev) continue;
        const b=prev[id], delta=Math.hypot(a.pos[0]-b.pos[0],a.pos[1]-b.pos[1]);
        assert.ok(delta<=Math.max(a.speed,b.speed)/25+1e-6,"Unbounded jump in "+id);
        if(id==="one" && f.t>0)brake+=delta;
        if(id==="two" && f.t>30)distance+=delta;
      }
      if(f.t>=30) {
        assert.equal(f.one.phase,"held");assert.equal(f.one.speed,0);
        assert.deepEqual(f.one.pos,stationary.one.pos);
      }
      near(brake,f.brake);near(distance,f.distance);
      ++frames;
    }
    near(test.distance,distance);near(test.brake,brake);
    assert.ok(brake>0 && brake<=start.one.speed**2/(2*limits.brake_m_s2)+1e-7);
    assert.equal(test.waiting,index<=253);assert.equal(distance===0,test.waiting);
    if(test.waiting)waiting++;
    const braked=test.frames.some(f=>f.two.phase==="braking");
    assert.equal(braked,index<324);
    assert.equal(braked,start.two.phase==="braking");
    if(braked){
      brakes++;
      assert.equal(Math.min(...test.frames.map(f=>f.two.speed)),0);
    }
    tests.push({tick:index,stop_s:index/25,braking_01_m:brake,distance_02_m:distance,
      phase_02:end.two.phase,response_02:test.waiting?"wait":braked?"restart":"continue"});
  }
  near(tests.at(-1).distance_02_m,2.7156);
  near(tests[254-166].distance_02_m,1.9699965517);
  for(const t of [tests[0],tests.at(-1)])near(t.braking_01_m,.93**2/(2*.78));
  Object.assign(report,{trials:tests.length,frame_pairs:frames,waiting,moving:tests.length-waiting,
    restarted:brakes-waiting,continued:tests.length-brakes,stationary_window_after_request_s:[1.2,4.12],tests});
  await save("sweep.json",report);
  console.log("PASS",tests.length,"stop times",frames,"frame pairs",waiting,"wait",tests.length-waiting,"move");
}

// Only local stages accept fault injection. A public verification is GET-only.
async function browserCheck() {
  const loopback=["127.0.0.1","localhost","[::1]"].includes(new URL(root).hostname);
  assert.ok(root.endsWith("/") && (!negative||loopback));
  const [width,height]=size.split("x").map(Number);
  const touch=width<=820 && engine!=="firefox";
  const runner=createRequire(import.meta.url)("playwright")[engine];
  const options=engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{};
  const browser=await runner.launch(options);
  Object.assign(report,{engine,version:browser.version(),origin:root,width,height,touch,requests:[],
    errors:[],writes:[],views:{},samples:{}});
  const create=async(reducedMotion="reduce")=>{
    const p=await browser.newPage({viewport:{width,height},reducedMotion,hasTouch:touch,isMobile:touch});
    p.setDefaultTimeout(60000);
    p.on("pageerror",e=>report.errors.push(e.message));
    p.on("console",m=>{if(/GL_INVALID|GLSL|THREE\.WebGLProgram|shader error/i.test(m.text()))report.errors.push(m.text())});
    await p.route("**/*",route=>{
      const req=route.request(), url=new URL(req.url());
      if(req.method()!=="GET"){report.writes.push(req.method());return route.abort()}
      if(loopback && url.pathname==="/api/square/status")return route.fulfill({status:404});
      return route.continue();
    });
    return p;
  };
  const start=async (p,query="")=>{
    await p.goto(root+query,{waitUntil:"domcontentloaded"});
    await p.waitForFunction(()=>document.documentElement.dataset.factoryEquipment==="ready"
      && !document.querySelector("[data-loadwise-intro]") && window.squareFleetInspection);
  };
  const tap=(p,s)=>touch?p.locator(s).tap():p.locator(s).click();
  const ready=p=>p.waitForSelector("#stopComparison[open][data-lens]");
  const history=p=>p.evaluate(()=>squareFleetInspection().history);
  try {
    const p=await create();
    const click=s=>tap(p,s);
    const capture=async name=>{
      const bytes=await p.screenshot({type:"jpeg",quality:92,path:join(out,name+".jpg")});
      report.views[name]=sha(bytes);
      const overflow=await p.evaluate(()=>[document.documentElement,...document.querySelectorAll(
        "#stopComparison[open],#stopComparison[open] :is(section,.sc-control,.sc-bar,.sc-gain,.sc-graph,.sc-graph b,.sc-camera,code)"
      )].filter(el=>el.clientWidth&&el.scrollWidth>el.clientWidth+1).map(el=>[el.className,el.scrollWidth,el.clientWidth]));
      assert.deepEqual(overflow,[],"Horizontal overflow at "+name+": "+JSON.stringify(overflow));
    };
    p.on("response",res=>{
      const url=new URL(res.url());
      if(loopback && url.pathname==="/api/square/status")return;
      if(res.status()>=400)report.errors.push([url.pathname,res.status()]);
      if(/\/(compare-stops\.(css|js)|stop-entry\.js)$/.test(url.pathname))report.requests.push(url.pathname.split("/").at(-1));
    });
    const manifest=await p.request.get(new URL("manifest.json",root).href);
    assert.equal(manifest.status(),200);report.manifest=sha(await manifest.body());
    await start(p);
    await p.locator("#compareStops").waitFor();
    assert.deepEqual(report.requests,["stop-entry.js"],"The comparison must be lazy");
    assert.deepEqual(await history(p),[]);
    const target=await p.locator("#compareStops").boundingBox();
    assert.ok(target.width>=44 && target.height>=44,"Small stop comparison target");
    await click("#compareStops");await ready(p);
    assert.equal(await p.locator("#stopComparison").getAttribute("data-lens"),"tracking");
    assert.deepEqual(report.requests.sort(),["compare-stops.css","compare-stops.js","stop-entry.js"]);
    const clock=()=>p.locator("#stopComparison section").evaluateAll(nodes=>nodes.map(n=>Number(n.dataset.clock)));
    const waitResult=async(a,b)=>p.waitForFunction(([a,b])=>{
      const nodes=document.querySelectorAll("#stopComparison section");
      return [a,b].every((s,i)=>Number(nodes[i].dataset.clock)===(s+103)/25);
    },[a,b]);
    const sample=async(label,a,b,distance,phase,truck="two")=>{
      await waitResult(a,b);
      const states=await p.locator("#stopComparison section").evaluateAll(items=>items.map(item=>{
        const q=s=>item.querySelector(s),c=q(".sc-camera canvas");
        // Reject blank cameras or a missing curve, even when the captions pass.
        const colors=c=>{
          const ctx=c.getContext("2d"),pixels=ctx.getImageData(0,0,c.width,c.height).data;
          const seen=new Set();
          for(let i=0;i<pixels.length;i+=68)seen.add(pixels[i]+256*pixels[i+1]+65536*pixels[i+2]);
          return seen.size;
        };
        const amount=q(".sc-gain strong");
        return {clock:Number(item.dataset.clock),cameraTime:Number(c.dataset.time),truck:c.dataset.truck,
          phase:q(".sc-gain b").textContent,reading:q(".sc-graph b").textContent,
          distance:amount.textContent,oneLine:amount.offsetHeight<1.5*parseFloat(getComputedStyle(amount).fontSize),
          speed:q(".sc-camera output").textContent,brake:q(".sc-time").textContent,
          cameraColours:colors(c),graphColours:colors(q(".sc-graph canvas"))};
      }));
      assert.deepEqual(states.map(s=>s.distance),["0.00 m",distance]);
      assert.deepEqual(states.map(s=>s.phase),["02 waits",phase]);
      assert.deepEqual(states.map(s=>s.reading),["0.00 m/s",phase==="02 waits"?"0.00 m/s":"0.93 m/s"]);
      assert.deepEqual(states.map(s=>s.brake),[a,b].map(v=>"Brake at "+(v/25).toFixed(2)+" s"));
      states.forEach(s=>{
        assert.equal(s.cameraTime,s.clock);assert.equal(s.truck,truck);assert.ok(s.oneLine);
        assert.equal(s.speed,truck==="one"?"0.00 m/s":s.reading);
        assert.ok(s.cameraColours>150 && s.graphColours>3,"Unpainted camera or graph");
      });
      report.samples[label]=states;
    };
    await sample("wide",166,366,"2.72 m","02 moves");await capture("compare");
    await click("#sc-one");
    await sample("follow",166,366,"2.72 m","02 moves","one");
    await click("#sc-two");await click("#sc-edge");
    await sample("bend",253,254,"1.97 m","02 resumes");await capture("bend");
    await p.locator("#sc-delay").focus();await p.keyboard.press("ArrowLeft");
    await sample("equal",253,253,"0.00 m","02 waits");
    await p.keyboard.press("Home");await sample("early",253,166,"0.00 m","02 waits");
    await click("#sc-reset");await sample("reset",166,366,"2.72 m","02 moves");
    await click("#sc-end");
    assert.deepEqual(await clock(),[6,14]);
    await click("#sc-play");
    await p.waitForFunction(()=>Number(document.querySelector("#stopComparison section").dataset.clock)>6.28);
    await click("#sc-play");
    const paused=await clock();
    assert.ok(paused[0]>6 && paused[0]<10.76);
    near(paused[1]-paused[0],8);await p.waitForTimeout(220);
    assert.deepEqual(await clock(),paused,"Clock moved while paused");
    await click("#sc-end");await sample("finish",166,366,"2.72 m","02 moves");
    await click("#stopComparison summary");
    await p.locator("#sc-wire code").nth(3).waitFor({state:"attached"});
    assert.deepEqual(await p.locator("#sc-wire code").allTextContents(),packets.flatMap(o=>[o.request,o.command]));
    await p.locator("#stopComparison").evaluate(el=>el.scrollTop=el.scrollHeight);
    await capture("routes");
    if(touch)await click("#sc-close");else await p.keyboard.press("Escape");
    await p.locator("#stopComparison").waitFor({state:"hidden"});
    await p.waitForFunction(()=>document.activeElement.id==="compareStops");
    assert.deepEqual(await history(p),[]);
    await click("#dispatchPair");
    await p.waitForFunction(()=>document.querySelectorAll("[data-draft-route]").length===2);
    const draft=()=>p.locator("#dispatchLegs").innerText();
    const before=await draft();assert.ok(before.includes("Packing") && before.includes("Shipping"));
    await click("#compareStops");await ready(p);await click("#sc-close");
    assert.equal(await draft(),before);assert.deepEqual(await history(p),[]);
    await click("#dispatchConfirm");
    await p.waitForFunction(()=>squareFleetInspection().history.length===2 && document.querySelector("#compareStops").hidden);
    validateOrders(await history(p));
    assert.equal(report.requests.length,3,"The dynamic bundles were fetched twice");
    report.ordersAfterExplicitSend=(await history(p)).length;
    await p.close();
    // Cold deep link, normal motion, actual frame clock and a close during replay.
    const q=await create("no-preference");
    // A slow first paint used to skip most of the braking event. Observe
    // completed DOM updates from navigation, before the first animation tick.
    await q.addInitScript(()=>{
      window.stopSamples=[];
      new MutationObserver(()=>{
        const sections=document.querySelectorAll("#stopComparison[open] section");
        if(sections.length!==2)return;
        const row=Array.from(sections,s=>[
          Number(s.dataset.clock),Number(s.querySelector(".sc-camera canvas").dataset.time)
        ]).flat();
        if(row[0]!==stopSamples.at(-1)?.[0])stopSamples.push(row);
      }).observe(document,{subtree:true,attributes:true,attributeFilter:["data-clock"]});
    });
    await start(q,"?compare=stops");await ready(q);
    await q.waitForFunction(()=>document.querySelector("#sc-play").textContent==="Replay both");
    const rows=await q.evaluate(()=>window.stopSamples);
    assert.equal(rows.length,120,"Skipped a simulation sample on first playback");
    for(const [i,row] of rows.entries()) {
      const a=(150+i)/25,b=(350+i)/25;
      assert.deepEqual(row,[a,a,b,b],"First playback camera clocks at sample "+i);
    }
    report.openingSamples=rows.length;
    await tap(q,"#sc-play");
    await q.waitForFunction(()=>document.querySelector("#sc-play").textContent==="Pause");
    await tap(q,"#sc-close");
    assert.deepEqual(await history(q),[]);
    await q.close();report.deepLink=true;
    if(negative) {
      report.retries={};
      for(const ext of ["js","css"]) {
        const f=await create();
        let attempts=0;
        await f.route("**/compare-stops."+ext,route=>++attempts===1?
          route.fulfill({status:200,contentType:ext==="js"?"text/javascript":"text/css",
            body:ext==="js"?"window.stopProbe=1":":root{--stop-probe:1}"}):route.continue());
        await start(f);await tap(f,"#compareStops");
        await f.waitForFunction(()=>document.querySelector("#compareStops").textContent==="Retry stop test");
        assert.equal(await f.evaluate(()=>!!(window.stopProbe||getComputedStyle(document.documentElement).getPropertyValue("--stop-probe"))),false);
        assert.deepEqual(await history(f),[]);await tap(f,"#compareStops");await ready(f);
        assert.equal(attempts,2);assert.deepEqual(await history(f),[]);
        report.retries[ext]=attempts;await f.close();
      }
      const plan=await create();
      await start(plan);
      // Lose only the secondary renderer. The primary map and the optional
      // environment pass both own the factory scene and must retain it.
      await plan.evaluate(()=>{
        window.studyBuffers=new Set();
        const original=HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext=function(id,...args) {
          const ctx=original.call(this,id,...args);
          if(id==="webgl2" && ctx) window.studyBuffers.add(ctx);
          return ctx;
        };
      });
      await tap(plan,"#compareStops");await ready(plan);
      assert.equal(await plan.locator("#stopComparison").getAttribute("data-lens"),"tracking");
      await plan.evaluate(()=>{
        const test=Array.from(window.studyBuffers).filter(gl=>gl.canvas.width===960&&gl.canvas.height===400&&!gl.canvas.isConnected);
        if(test.length!==1)throw Error("No unique secondary context");
        test[0].getExtension("WEBGL_lose_context").loseContext();
      });
      await tap(plan,"#sc-one");
      assert.equal(await plan.locator("#stopComparison").getAttribute("data-lens"),"plan");
      assert.equal(await plan.locator("#sc-one").isVisible(),false);
      assert.deepEqual(await plan.locator(".sc-gain strong").allTextContents(),["0.00 m","2.72 m"]);
      await tap(plan,"#sc-close");
      assert.deepEqual(await history(plan),[]);
      await tap(plan,"#compareStops");await ready(plan);
      assert.equal(await plan.locator("#stopComparison").getAttribute("data-lens"),"tracking");
      await plan.close();report.planFallback=true;
    }
    assert.deepEqual(report.errors,[]);assert.deepEqual(report.writes,[]);
    await save("browser.json",report);
    console.log("PASS",engine,size,report.manifest,"button, motion, stop cases, journal, draft preservation, deep link",negative?"and faults":"");
  } catch (e) {
    const page=browser.contexts().at(-1)?.pages().at(-1);
    if(page)await page.screenshot({type:"jpeg",path:join(out,"failure.jpg")}).catch(()=>{});
    await save("incomplete.json",report);
    throw e;
  } finally {await browser.close()}
}

if(engine==="--model")await sweep(root);
else await browserCheck();
