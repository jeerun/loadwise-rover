// Reproduce two operator stops and one traffic yield using ordinary map controls.
// node operator_ui/check_saved_requests.mjs chromium|webkit URL/ OUT [WIDTHxHEIGHT]
// node operator_ui/check_saved_requests.mjs --check
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";
import {gunzipSync} from "node:zlib";
import {testClock} from "./fleet_review_clock.mjs";

const [engine,root,out,size="1440x900"] = process.argv.slice(2);
const [width,height] = size.split("x").map(Number), touch = width<900;
const asset = name => readFile(new URL("../"+name,import.meta.url));
const readJSON = async name => JSON.parse(await asset(name));
const hash = data => createHash("sha256").update(data).digest("hex");
const origin = "results/endurance-v2/square-dispatch/";
const native = await readJSON(origin+"native.json");
const report = await readJSON(origin+"report.json");
const journal = await asset(origin+"wire.json.gz");
assert.equal(hash(journal),native.files["wire.json.gz"]);
assert.equal(hash(await asset(origin+"site.json")),native.site_sha256);
const wire = JSON.parse(gunzipSync(journal));

// Both forklift IDs use the forklift route class. Match the recorded request
// and reply to this order, including its endpoints and both clock domains.
function packetFor(order) {
  const {qnx}=order;
  const packets=wire.filter(p=>p.command.split(" ")[3]===String(qnx.sequence));
  assert.equal(packets.length,1);
  const packet=packets[0], row=report.cases.find(r=>r.seq===qnx.sequence);
  assert.equal(row.case,packet.case);
  assert.deepEqual([row.origin_station,row.destination,row.vehicle],
    [order.from,order.to,order.vehicle.replace(/-2$/,"")]);
  assert.deepEqual(packet.request.split(" ").slice(0,9),
    ["LWSQ1",native.run_id,native.site_sha256,String(row.seq),row.vehicle,row.origin,row.destination,"1","0"]);
  assert.deepEqual([qnx.mode,qnx.run_id,qnx.decision],["RECORDED_QNX",native.run_id,"ADMIT"]);
  const fields=packet.command.split(" ");
  assert.deepEqual(fields.slice(0,6),["LWSQ1","C",qnx.run_id,String(qnx.sequence),"ADMIT","ADMITTED"]);
  assert.deepEqual(qnx.evidence,{
    reason:fields[5],required_margin_m:row.required_margin_m,guest_decision_ns:Number(fields.at(-1)),
    host_roundtrip_ns:packet.host_recv_ns-packet.host_send_ns,
    distance_m:Number(fields[6]),min_clearance_m:Number(fields[7]),
  });
  return packet;
}

if (engine==="--check") await checkPublic();
else await record();

async function record() {
  const url = new URL(root);
  const local = ["127.0.0.1","localhost"].includes(url.hostname);
  assert.ok(!url.username && !url.password && !url.search && !url.hash);
  assert.ok(local ? ["http:","https:"].includes(url.protocol) : url.protocol==="https:" && !url.port);
  assert.ok(["127.0.0.1","localhost","loadwiserover.com","jeerun.github.io"].includes(url.hostname));
  assert.ok(["chromium","webkit"].includes(engine) && out && root.endsWith("/"));
  await mkdir(out);
  const runner = createRequire(import.meta.url)("playwright")[engine];
  const browser = await runner.launch(engine==="chromium" ? {executablePath:process.env.CHROME_PATH} : {});
  const observed = {root,engine,version:browser.version(),width,height,touch,clock:"browser simulation seconds",
    requests:[],errors:[],views:{},orders:[]};
  try {
    const p = await browser.newPage({viewport:{width,height},isMobile:touch,hasTouch:touch,reducedMotion:"reduce"});
    p.setDefaultTimeout(30000);
    p.on("pageerror",e=>observed.errors.push(e.message));
    p.on("response",r=>{
      const path = new URL(r.url()).pathname;
      if(r.status()>=400 && !(url.protocol==="http:" && path==="/api/square/status" && r.status()===404))
        observed.errors.push(r.status()+" "+path);
    });
    let reviewing = false;
    await p.route("**/*", route=>{
      const req=route.request(), u=new URL(req.url());
      if (u.origin!==url.origin || req.method()!=="GET" || (reviewing && req.resourceType()!=="document")) {
        observed.requests.push([req.method(),u.pathname]);
        return route.abort();
      }
      return route.continue();
    });
    const click = s => touch?p.locator(s).tap():p.locator(s).click();
    const state = () => p.evaluate(()=>window.squareFleetInspection());
    const advance = async time=>{
      await p.evaluate(t=>{window.opticsClock.target=1000+Math.round(1000*t)},time);
      await p.waitForFunction(t=>Math.abs(window.squareFleetInspection().time_s-t)<1e-6,time,{timeout:95000});
    };
    const save = async name=>{
      const bytes=await p.screenshot({type:"jpeg",quality:91,path:join(out,name+".jpg")});
      observed.views[name]=hash(bytes);
    };
    const manifest=await p.request.get(new URL("manifest.json",url).href);
    assert.ok(manifest.ok());
    const bytes=await manifest.body(), files=JSON.parse(bytes).files;
    observed.manifest=hash(bytes);
    await p.addInitScript(testClock);
    await p.goto(root,{waitUntil:"domcontentloaded"});
    await p.waitForFunction(()=>document.documentElement.dataset.factoryEquipment==="ready"&&!document.querySelector("[data-loadwise-intro]"));
    await p.selectOption("#fleetRate","1");
    await click("#dispatchPair");
    await p.waitForFunction(()=>document.querySelectorAll("[data-draft-route]").length===2);
    assert.equal((await state()).history.length,0);
    await click("#dispatchConfirm");
    await p.waitForFunction(()=>window.squareFleetInspection().history.length===2 && !!document.getElementById("shiftReport"));
    assert.deepEqual((await state()).history.map(x=>x.seq),[99,65]);
    const lead=s=>s.vehicles.find(v=>v.id==="forklift");
    const second=s=>s.vehicles.find(v=>v.id==="forklift-2");
    const event = async (t,action)=>{
      await advance(t);
      await click("#fleetMapTruckStop");
      const point=(await state()).history[0].browser_motion_events.at(-1);
      assert.equal(point.action,action);
      assert.equal(point.source,"browser operator");
      assert.ok(Math.abs(point.time_s-t)<1e-6);
      observed.orders.push(point);
    };
    // Sample each settled interval in the same two-truck shift. Distances below
    // are changes in position between two endpoints on the simulation clock.
    async function endpoints(from,to) {
      async function sample(t) {
        await advance(t);
        const s = await state();
        const value = v=>({id:v.id,xy_m:v.xy,state:v.state,phase:v.operator_stop?.phase??null});
        return {time_s:s.time_s,lead:value(lead(s)),second:value(second(s))};
      }
      const start=await sample(from),end=await sample(to);
      const change=k=>Math.hypot(...end[k].xy_m.map((x,i)=>x-start[k].xy_m[i]));
      assert.equal(start.lead.phase,"held");
      assert.equal(end.lead.phase,"held");
      assert.equal(change("lead"),0);
      return {start,end,lead_delta_m:change("lead"),second_delta_m:change("second")};
    }
    // Both stop requests are followed by resume 4.2 s later. Each position
    // check spans 2.8 s, starting 1.36 s after the operator request.
    const wait=1.36, span=2.8, resume=4.2, atMouth=6.64, afterTurn=20;
    await advance(atMouth);
    await click("[data-fleet-actor=forklift]");
    await event(atMouth,"stop");
    await advance(atMouth+wait);
    const stopped=await state();
    assert.equal(lead(stopped).operator_stop.phase,"held");
    assert.equal(second(stopped).operator_stop.phase,"traffic-wait");
    await save("yield");
    observed.blocked=await endpoints(atMouth+wait,atMouth+wait+span);
    assert.equal(observed.blocked.second_delta_m,0);
    assert.equal(observed.blocked.end.second.phase,"traffic-wait");
    await event(atMouth+resume,"resume");
    await event(afterTurn,"stop");
    observed.clear=await endpoints(afterTurn+wait,afterTurn+wait+span);
    assert.equal(observed.clear.start.second.phase,null);
    assert.equal(observed.clear.end.second.phase,null);
    assert.equal(observed.clear.start.second.state,"Moving");
    assert.equal(observed.clear.end.second.state,"Moving");
    // Regression baseline for the straight 0.93 m/s section of this route.
    assert.ok(Math.abs(observed.clear.second_delta_m - 0.93 * span)<1e-6);
    await save("clear");
    await event(afterTurn+resume,"resume");
    await advance(26);
    await click("#shiftResults");
    await p.locator(".srSave").waitFor();
    const [download]=await Promise.all([p.waitForEvent("download"),click(".srSave")]);
    assert.equal(download.suggestedFilename(),"loadwise-shift-log.json");
    const file=join(out,"shift.json");
    await download.saveAs(file);
    const raw=await readFile(file), log=JSON.parse(raw);
    observed.log=hash(raw);
    assert.equal(log.orders.length,2);
    assert.deepEqual(log.orders[0].browser_motion_events,observed.orders);
    const [a,b]=log.orders;
    assert.deepEqual(log.orders.map(o=>[o.qnx.sequence,o.manifest.mass_kg,o.phase]),[[99,33,"in_progress"],[65,33,"in_progress"]]);
    assert.deepEqual(b.browser_motion_events.map(e=>e.action),["yield"]);
    assert.equal(b.browser_motion_events[0].source,"browser traffic");
    assert.equal(b.browser_motion_events[0].time_s,a.browser_motion_events[0].time_s);
    const shift="submission/Shift-Review.html";
    reviewing=true;
    const loaded=await p.goto(new URL(shift,url).href,{waitUntil:"load"});
    assert.equal(hash(await loaded.body()),files[shift].sha256);
    await p.setInputFiles("#shiftFile",file);
    await p.waitForFunction(d=>document.querySelector("#sourceHash").textContent===d ||
      !!document.querySelector("#shiftError").textContent,observed.log);
    assert.equal(await p.locator("#shiftError").textContent(),"");
    assert.equal(await p.locator("#sourceHash").textContent(),observed.log);
    const orderViews=[];
    for (const order of log.orders) {
      const {qnx}=order;
      const packet=packetFor(order);
      await click('#shiftOrders [data-order="'+order.order+'"]');
      await p.waitForFunction(id=>document.querySelector("#shiftOrders [aria-pressed=true]").dataset.order===id,String(order.order));
      const detail=await p.evaluate(()=>{
        const rows=Array.from(document.querySelectorAll("#timeline li[data-motion]"));
        document.getElementById("timeline").scrollIntoView({block:"center",behavior:"instant"});
        return {sequence:document.getElementById("qnxSequence").textContent,
          decision:document.getElementById("qnxDecision").textContent,
          times:rows.map(r=>Number(r.dataset.seconds)),actions:rows.map(r=>r.dataset.motion),
          labels:rows.map(r=>r.innerText),markers:document.querySelectorAll("#requestMarks i").length,
          overflow:document.documentElement.scrollWidth-innerWidth};
      });
      assert.equal(detail.overflow,0);
      assert.equal(detail.sequence,"#"+order.qnx.sequence);
      assert.equal(detail.decision,"ADMIT");
      const events=order.browser_motion_events;
      assert.deepEqual(detail.times,events.map(e=>e.time_s));
      assert.deepEqual(detail.actions,events.map(e=>e.action));
      assert.equal(detail.markers,events.length);
      for(const [i,e] of events.entries()){
        assert.ok(detail.labels[i].includes(e.action==="yield"?"Browser traffic":"Operator"));
        assert.ok(detail.labels[i].includes(e.time_s.toFixed(3)+" s"));
        if(e.action==="resume")assert.ok(detail.labels[i].includes((e.time_s-events[i-1].time_s).toFixed(3)+" s after stop request"));
      }
      detail.route_sha256=hash(packet.command);
      orderViews.push(detail);
      await save("order-"+order.order);
    }
    observed.reopened=orderViews;
    assert.deepEqual(observed.errors,[]);
    assert.deepEqual(observed.requests,[]);
    await writeFile(join(out,"review.json"),JSON.stringify(observed,null,2)+"\n");
    console.log("PASS",engine,size,observed.manifest,observed.log,orderViews.map(r=>[r.sequence,...r.actions]));
  } finally {
    await browser.close();
  }
}

// Offline verification of the two saved public visits. No browser or network.
async function checkPublic() {
  const folder="results/web-sweep/shift-motion/";
  const saved=await asset(folder+"shift.json"), shift=JSON.parse(saved);
  const prior=await asset("results/web-sweep/route-focus/shift.json"), five=JSON.parse(prior);
  const site=await readJSON(folder+"domain.json");
  const pages=await readJSON("results/endurance-review/factory-square/online/releases/pages-2026-12-15-shift-motion/pages-verification.json");
  assert.equal(site.url,"https://loadwiserover.com/");
  assert.equal(pages.url,"https://jeerun.github.io/loadwise-rover/");
  for (const receipt of [pages,site]) {
    assert.equal(receipt.status,"PASS");
    assert.equal(receipt.files,410);
    assert.deepEqual(receipt.mismatches,[]);
    assert.equal(receipt.served_manifest_sha256,pages.staged_manifest_sha256);
    assert.equal(receipt.staged_manifest_sha256,pages.staged_manifest_sha256);
  }
  const close=(a,b)=>assert.ok(Number.isFinite(a) && Math.abs(a-b)<1e-7,`${a} != ${b}`);
  assert.equal(shift.clock,"browser_simulation_seconds");
  assert.equal(shift.source_map_sha256,five.source_map_sha256);
  close(shift.captured_sim_s,26);
  assert.deepEqual(shift.orders.map(o=>[o.vehicle,o.qnx.sequence,o.manifest.mass_kg,o.phase]),
    [["forklift",99,33,"in_progress"],["forklift-2",65,33,"in_progress"]]);
  const [first,second]=shift.orders.map(o=>o.browser_motion_events);
  assert.deepEqual(first.map(e=>e.action),["stop","resume","stop","resume"]);
  assert.deepEqual(second.map(e=>e.action),["yield"]);
  first.forEach((e,i)=>{
    assert.equal(e.source,"browser operator");
    close(e.time_s,[6.64,10.84,20,24.20][i]);
  });
  assert.equal(second[0].source,"browser traffic");
  assert.equal(second[0].time_s,first[0].time_s);
  const commands=five.orders.map(order=>{
    const packet=packetFor(order);
    return {order:order.order,seq:order.qnx.sequence,request:hash(packet.request),reply:hash(packet.command)};
  });
  for (const [name,w,h,touch] of [["chromium",1440,900,false],["webkit",390,844,true]]) {
    const profile=folder+name+"/";
    const view=await readJSON(profile+"review.json"), all=await readJSON(profile+"five-orders.json");
    for(const check of [view,all]){
      assert.deepEqual([check.engine,check.width,check.height,check.touch],[name,w,h,touch]);
      assert.equal(check.manifest,pages.staged_manifest_sha256);
      assert.deepEqual(check.errors,[]);
    }
    assert.deepEqual([all.origin,all.log,all.writes],[site.url,hash(prior),[]]);
    assert.deepEqual(all.commands,commands);
    assert.deepEqual(all.totals,["4 / 4","126 kg","1 / 1","61.7 s"]);
    assert.equal(hash(await asset(profile+"results.jpg")),all.views.results);
    assert.deepEqual([view.root,view.log,view.requests],[site.url,hash(saved),[]]);
    assert.deepEqual(view.orders,first);
    for(const shot of ["clear","yield","order-1","order-2"])
      assert.equal(hash(await asset(profile+shot+".jpg")),view.views[shot]);
    for(const [obs,t,delta,phase] of [[view.blocked,8,0,"traffic-wait"],[view.clear,21.36,2.604,null]]){
      close(obs.start.time_s,t);
      close(obs.end.time_s,t+2.8);
      for(const endpoint of [obs.start,obs.end]){
        assert.deepEqual([endpoint.lead.id,endpoint.lead.phase],["forklift","held"]);
        assert.deepEqual([endpoint.second.id,endpoint.second.phase],["forklift-2",phase]);
      }
      for(const id of ["lead","second"]){
        const diff=Math.hypot(...obs.start[id].xy_m.map((v,i)=>v-obs.end[id].xy_m[i]));
        close(diff,obs[id+"_delta_m"]);
        close(diff,id==="lead"?0:delta);
      }
    }
    assert.equal(view.reopened.length,2);
    for(const [i,o] of shift.orders.entries()){
      const read=view.reopened[i], events=o.browser_motion_events;
      assert.equal(read.route_sha256,hash(packetFor(o).command));
      assert.deepEqual([read.decision,read.sequence,read.overflow],["ADMIT","#"+o.qnx.sequence,0]);
      assert.deepEqual(read.actions,events.map(e=>e.action));
      assert.deepEqual(read.times,events.map(e=>e.time_s));
      assert.equal(read.markers,events.length);
      for(const [j,e] of events.entries()){
        assert.ok(read.labels[j].includes(e.time_s.toFixed(3)+" s"));
        assert.ok(read.labels[j].includes(i?"Browser traffic":"Operator"));
      }
    }
  }
  console.log("PASS both hosted manifests, two browser profiles, ten images, two shifts and five recorded QNX routes");
}
