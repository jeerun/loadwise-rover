// Exercise the self-contained dispatch map, assignments and recorded link transforms.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {gunzipSync} from "node:zlib";
import {mkdir,mkdtemp,readdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {tmpdir} from "node:os";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const check=process.argv[2]==="--check";
const [python,chrome]=process.argv.slice(2), file="submission/Mixed-Floor-3D.html",out="results/endurance-review/mixed-floor/orbit";
const sha=b=>createHash("sha256").update(b).digest("hex");
const raw=await readFile(file), physical=JSON.parse(gunzipSync(await readFile("results/endurance-v2/mixed-floor/poses.json.gz")));
const geo=JSON.parse(gunzipSync(await readFile(out+"/scene.json.gz")));
const spec=JSON.parse(await readFile("operator_ui/mixed_dispatch.json","utf8"));
const receipt={schema:"loadwise-mixed-orbit-browser/1",html_sha256:sha(raw),mesh_sha256:sha(await readFile(out+"/scene.json.gz")),
  run_id:physical.run_id,dispatch_sha256:sha((await readFile("operator_ui/mixed_dispatch.json","utf8")).replaceAll("\r\n","\n")),views:{},images:{}};
if(check){
  const saved=JSON.parse(await readFile(out+"/browser.json","utf8"));
  for(const k of ["schema","html_sha256","mesh_sha256","run_id","dispatch_sha256"])assert.deepEqual(saved[k],receipt[k]);
  for(const v of ["desktop","phone"]){assert.ok(saved.views[v].max_pose_error<1e-6);assert.equal(saved.views[v].assignments,3);
    assert.equal(Object.keys(saved.views[v].cells).length,6);}
  for(const [name,hash] of Object.entries(saved.images))assert.equal(sha(await readFile(out+"/"+name)),hash);
  console.log("PASS offline floor map, dispatch controls and registered browser screenshots");process.exit(0);
}
await mkdir(out,{recursive:true});
const downloads=await mkdtemp(path.join(tmpdir(),"loadwise-dispatch-export-"));
if(process.argv.includes("--lift-sheet")){
  await withBrowser(python,chrome,async({cdp,evaluate,click})=>{
    await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:downloads});
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(file)).href});
    await until(()=>evaluate('document.body?.dataset.ready==="yes"'),"offline dispatch planner");
    await evaluate('document.querySelector("[data-machine=endurance]").click()');
    await evaluate('const dest=document.getElementById("station");dest.value="lift-station";dest.dispatchEvent(new Event("change"));');
    await click("assign");
    await cdp("Runtime.evaluate",{expression:"document.getElementById('download').click()",userGesture:true});
    const saved=await until(async()=>(await readdir(downloads)).find(n=>n.endsWith(".json")),"browser lift export");
    const raw=await readFile(path.join(downloads,saved)),sheet=JSON.parse(raw);
    assert.deepEqual(sheet,await evaluate("window.floorInspection().assignments"));
    assert.equal(sheet.assignments.length,1);assert.equal(sheet.assignments[0].height_m,.95);
    assert.equal(sheet.assignments[0].shelf_level,"lift");
    await mkdir("build",{recursive:true});await writeFile("build/dispatch-lift-browser.json",raw);
  });
  console.log("PASS downloaded the 950 mm vehicle-lift assignment");process.exit(0);
}
await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
  await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:downloads});
  const url=pathToFileURL(path.resolve(file)).href;
  await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  const shot=async(name)=>{
    await new Promise(r=>setTimeout(r,450));
    const jpg=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:93,fromSurface:true})).data,"base64");
    await writeFile(out+"/"+name,jpg);receipt.images[name]=sha(jpg);
  };
  const state=()=>evaluate("window.floorInspection()");
  const select=(id,v)=>evaluate(`{const el=document.getElementById(${JSON.stringify(id)});el.value=${JSON.stringify(v)};el.dispatchEvent(new Event("change"));}`);
  for(const [v,w,h] of [["desktop",1536,900],["phone",390,844]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width:w,height:h,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:v==="phone"?url+"#scout":url});
    await until(()=>evaluate('document.body?.dataset.ready==="yes"'),"offline factory geometry");
    const status=await state();assert.equal(status.mode,"orbit");assert.equal(status.graphics,true);
    assert.ok(status.triangles>1_000_000);assert.equal(await evaluate("document.documentElement.scrollWidth<=innerWidth"),true);
    for(const a of ["forklift","endurance","scout"]){
      await evaluate(`[...document.querySelectorAll("#sheet button")].find(el=>el.getAttribute("aria-label")==="Clear assignment for "+document.querySelector("#vehicle option[value='${a}']").textContent)?.click()`);
    }
    const track=async(tick)=>{
      const i=physical.frames.findIndex(f=>f.tick===tick);
      await evaluate(`{const s=document.getElementById("clock");s.value=${i};s.dispatchEvent(new Event("input"));}`);
      const observed=await state();assert.equal(observed.tick,tick);
      let error=0;
      for(const [model,link] of Object.entries(physical.frames[i].poses)){
        assert.equal(link.length,observed.binds[model].length);
        link.forEach((p,j)=>p.forEach((x,k)=>error=Math.max(error,Math.abs(x-observed.binds[model][j][k]))));
      }
      assert.ok(error<1e-6);return error;
    };
    const error=await track(geo.tick);await track(0);await track(geo.tick);
    await click("whole");await shot(v+"-site.jpg");
    await evaluate('document.querySelector(\'button[aria-label="E · Outbound"]\').click()');
    assert.equal((await state()).scope,"outbound");
    await click("whole");await select("vehicle","endurance");await select("station","maintenance");
    assert.equal(await evaluate('document.getElementById("assign").disabled'),true);
    await select("station","belt-arrival");await click("assign");
    await select("vehicle","forklift");await select("station","belt-arrival");
    assert.match(await evaluate("document.getElementById('decision').textContent"),/Reserved/);
    await select("station","shipping");await select("routing","south");await click("assign");
    assert.equal((await state()).assignments.assignments.find(r=>r.machine==="forklift").routing,"south");
    await select("station","pickup");await click("assign");
    await select("vehicle","scout");await select("station","maintenance");await click("assign");
    const sheet=(await state()).assignments;assert.equal(sheet.assignments.length,3);
    for(const row of sheet.assignments){
      assert.equal(row.gates.at(-1),spec.stations[row.destination].from);
      for(let n=1;n<row.gates.length;n++){
        assert.ok(spec.edges.some(pair=>pair.includes(row.gates[n-1])&&pair.includes(row.gates[n])));
      }
    }
    if(v==="desktop"){
      await cdp("Runtime.evaluate",{expression:"document.getElementById('download').click()",userGesture:true});
      const name=await until(async()=>(await readdir(downloads)).find(n=>n.endsWith(".json")),"downloaded dispatch sheet");
      const selected=await readFile(path.join(downloads,name));
      assert.deepEqual(JSON.parse(selected),sheet);
      await writeFile("build/dispatch-sheet-browser.json",selected);
    }
    await click("plan");assert.equal((await state()).mode,"plan");await shot(v+"-plan.jpg");
    await click("orbit");await click("workcell");await shot(v+"-workcell.jpg");
    await click("play");await until(async()=>{if(exceptions.length)throw Error("Playback: "+JSON.stringify(exceptions));return (await state()).tick!==geo.tick;},"recorded playback advances",12000);
    if(await evaluate('document.getElementById("play").textContent==="Pause"'))await click("play");
    await select("vehicle","forklift");await click("inspect");await track(geo.tick);
    if(v==="desktop")await shot("desktop-forklift.jpg");
    await select("vehicle","endurance");
    const attempts={};
    for(const [job,rec] of [["belt-arrival","outfeed"],["dock-arrival","shipping"]]){
      await select("station",job);await click("arrival");const mission=JSON.parse(gunzipSync(await readFile("results/endurance-v2/outbound-dispatch/"+rec+"/poses.json.gz")));
      assert.equal((await state()).record,mission.run_id);
      await evaluate('document.getElementById("clock").value=document.getElementById("clock").max;document.getElementById("clock").dispatchEvent(new Event("input"))');
      const end=await state();assert.equal(end.tick,mission.frames.at(-1).tick);
      const expected=mission.frames.at(-1).poses;
      assert.deepEqual(Object.keys(end.binds).sort(),Object.keys(expected).sort());
      for(const [model,links] of Object.entries(expected)){
        assert.equal(end.binds[model].length,links.length);
        links.forEach((pose,i)=>pose.forEach((value,k)=>assert.ok(value===end.binds[model][i][k],
          model+"/"+i+" pose component "+k+" differs from the source")));
      }
      if(v==="desktop"&&rec==="shipping")await shot("desktop-shipping.jpg");
      attempts[job]=end.record;
    }
    await select("attempt","0");const stopped=await state();
    assert.equal(stopped.record,JSON.parse(await readFile("results/endurance-v2/outbound-dispatch/attempts/shipping-01/trial.json")).run_id);
    assert.match(await evaluate("document.getElementById('recordTitle').textContent"),/stopped short/);
    await click("backLift");assert.equal((await state()).record,physical.run_id);
    await select("vehicle","scout");await select("station","maintenance");await click("arrival");
    const service=JSON.parse(gunzipSync(await readFile("results/endurance-v2/outbound-service/poses.json.gz")));
    await evaluate('document.getElementById("clock").value=document.getElementById("clock").max;document.getElementById("clock").dispatchEvent(new Event("input"))');
    const endService=await state();assert.equal(endService.record,service.run_id);assert.deepEqual(Object.keys(endService.binds),["balance_scout"]);
    service.frames.at(-1).poses.balance_scout.forEach((pose,i)=>pose.forEach((c,k)=>assert.ok(c===endService.binds.balance_scout[i][k])));
    await until(()=>evaluate("document.getElementById('motionSource').textContent.includes('wheel torque')"),"visible native Scout torque");
    if(v==="desktop")await shot("desktop-service.jpg");
    attempts.maintenance=service.run_id;
    await click("backLift");
    await select("vehicle","endurance");await select("station","receiving");
    await select("shelfLevel","raised");await click("arrival");
    assert.match(await evaluate("document.querySelector('#shelfRun').textContent"),/30 kg/);
    await click("closeShelf");
    await select("shelfLevel","custom");
    const height=mm=>evaluate(`{const el=document.getElementById("customHeight");el.value=${mm};el.dispatchEvent(new Event("input"));}`);
    await height(950);await click("useLift");assert.equal((await state()).job,"lift-station");
    await click("assign");assert.equal((await state()).assignments.assignments.find(r=>r.machine==="endurance").height_m,.95);
    await select("shelfLevel","custom");await height(1200);assert.equal(await evaluate("document.querySelector('#assign').disabled"),true);
    const cells={};
    for(const [kind,folder,names] of [["arm","outbound-arm",["native","native-clamp-open"]],["lift","floor-lift",["nominal","too-high"]],["battery","battery-exchange",["native","native-wrong-id"]]]){
      await click("cell-"+kind);
      for(const [index,name] of names.entries()){
        if(index)await select("attempt",String(index));
        const source=JSON.parse(gunzipSync(await readFile("results/endurance-v2/"+folder+"/"+name+"/poses.json.gz")));
        const idx=kind==="arm"?Math.floor(source.frames.length*.32):source.frames.length-1;
        await evaluate(`{const el=document.getElementById("clock");el.value=${idx};el.dispatchEvent(new Event("input"));}`);
        const c=await state();assert.equal(c.record,source.run_id);assert.equal(c.cellKind,kind);
        assert.deepEqual(Object.keys(c.binds).sort(),Object.keys(source.frames[idx].poses).sort());
        for(const [machine,links] of Object.entries(source.frames[idx].poses))assert.deepEqual(c.binds[machine],links);
        await until(()=>evaluate("document.querySelector('#motionSource').textContent.startsWith('QNX')"),"station permit");
        assert.match(await evaluate("document.getElementById('cellEvidence').textContent"),/QNX 8.0.0/);
        cells[kind+"/"+name]=c.record;
        if(!index&&v==="desktop")await shot("desktop-"+kind+".jpg");
      }
    }
    await click("plan");await click("backLift");await click("orbit");
    receipt.views[v]={width:w,height:h,attempts,cells,assignments:sheet.assignments.length,max_pose_error:error,receipt_tick:geo.tick};
  }
  assert.deepEqual(exceptions,[]);receipt.browser=info.product;
});await writeFile(out+"/browser.json",JSON.stringify(receipt,null,2)+"\n");
console.log("PASS Chrome offline, two viewports, planned assignments, source poses and projection");
