// node operator_ui/check_floor_opening.mjs chromium|webkit STAGE OUTPUT [1440x900] [URL]
// Without a URL, hold the actual scenery file on loopback until the map is used.
// With a URL, check an ordinary visit against the declared staged manifest.
// No browser clock overrides, guest, status fixture or simulated QNX service.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createServer} from "node:http";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {extname,join} from "node:path";
import {performance} from "node:perf_hooks";
import {gunzipSync} from "node:zlib";

const [engine,stage,out,size="1440x900",url]=process.argv.slice(2);
assert.ok(out && ["chromium","webkit"].includes(engine) && /^\d+x\d+$/.test(size));
if(url)assert.ok(["https://loadwiserover.com/","https://jeerun.github.io/loadwise-rover/"].includes(url) ||
  /^http:\/\/127\.0\.0\.1:\d+\/$/.test(url));
const [width,height]=size.split("x").map(Number), touch=width<=800;
const sha=b=>createHash("sha256").update(b).digest("hex");
const file=await readFile(join(stage,"manifest.json"));
const journal=JSON.parse(gunzipSync(await readFile("results/endurance-v2/square-dispatch/wire.json.gz")));
const {files}=JSON.parse(file);
const reducedMotion=width<=320?"reduce":"no-preference";
const report={engine,size,touch,reducedMotion,manifest:sha(file),visits:[],errors:[],writes:[],
  scope:url?"Ordinary visit. Browser scheduling is included.":
    "Loopback. The optional scenery file is held until the operator has used the floor. Times include browser scheduling."};
await mkdir(out,{recursive:true});
const type={".html":"text/html",".css":"text/css",".js":"text/javascript",".json":"application/json"};
const scenery="submission/factory-environment.min.js";
assert.ok(files[scenery]);
let gate;
const server=createServer(async(req,res)=>{
  try{
    const name=new URL(req.url,"http://127.0.0.1").pathname.slice(1)||"index.html";
    if(req.method!=="GET" || !Object.hasOwn(files,name) || /\\|\.\./.test(name)){
      res.writeHead(404).end();return;
    }
    if(name===scenery){
      gate.requested=true;
      await gate.wait;
    }
    const b=await readFile(join(stage,name));
    assert.equal(sha(b),files[name].sha256,name);
    res.writeHead(200,{"content-type":type[extname(name)]||"application/octet-stream","cache-control":"no-store"}).end(b);
  }catch(e){report.errors.push(e.message);res.writeHead(500).end();}
});
const runner=createRequire(import.meta.url)("playwright")[engine];
const browser=await runner.launch(engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
report.version=browser.version();
if(!url)await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
const root=url||"http://127.0.0.1:"+server.address().port+"/";
function observe(p){
  p.on("pageerror",e=>report.errors.push(e.message));
  p.on("request",r=>{if(r.method()!=="GET")report.writes.push(r.method())});
  p.on("response",r=>{
    const path=new URL(r.url()).pathname;
    if(r.status()>=400 && !(r.status()===404 && path==="/api/square/status"))
      report.errors.push(r.status()+" "+path);
  });
}
async function checkKeyboardPlan(){
  // A fresh browser with no WebGL. Use normal Tab traversal from the top
  // of the page, including the very first, lazily loaded draft.
  const cpu=await runner.launch({executablePath:process.env.CHROME_PATH,args:["--disable-webgl"]});
  try{
    const p=await cpu.newPage({viewport:{width,height},reducedMotion:"reduce"});
    observe(p);
    await p.goto(root,{waitUntil:"domcontentloaded"});
    await p.locator("#dispatchShift").waitFor();
    await p.locator("#diagram").waitFor();
    assert.equal(await p.evaluate(()=>!!document.createElement("canvas").getContext("webgl2")),false);
    assert.equal(await p.locator("#world").isVisible(),false);
    const tabTo=async (id,limit)=>{
      for(let n=1;n<=limit;n++){
        await p.keyboard.press("Tab");
        if(await p.evaluate(()=>document.activeElement.id)===id)return n;
      }
      assert.fail("Cannot reach "+id+" using Tab");
    };
    const presetTabs=await tabTo("dispatchShift",24);
    await p.keyboard.press("Enter");
    const first=p.locator("#dispatchLegs li:first-child button:focus");
    await first.waitFor();
    await p.keyboard.press("Tab");
    await p.keyboard.press("Space");
    const trace=await p.locator("path.draftTrace").getAttribute("data-route-seq");
    assert.equal(trace,"65");
    const image=await p.screenshot({type:"jpeg",quality:90});
    await writeFile(join(out,"plan-keyboard.jpg"),image);
    await p.keyboard.press("Escape");
    assert.equal(await p.evaluate(()=>document.activeElement.id),"dispatchShift");
    await p.keyboard.press("Enter");
    await first.waitFor();
    const sendTabs=await tabTo("dispatchConfirm",8);
    assert.equal(await p.evaluate(()=>squareFleetInspection().history.length),0);
    await p.keyboard.press("Enter");
    await p.waitForFunction(()=>squareFleetInspection().history.length===5);
    const orders=await p.evaluate(()=>squareFleetInspection().history.map(o=>o.seq));
    assert.deepEqual(orders,[99,65,43,11,147]);
    assert.equal(await p.evaluate(()=>squareInspection().mode),"plan");
    report.keyboardPlan={webgl:false,presetTabs,trace,sendTabs,orders,image:sha(image)};
  }finally{await cpu.close()}
}
try{
  if(url){
    const reply=await fetch(url+"manifest.json",{redirect:"error"});
    assert.equal(reply.status,200);
    assert.equal(sha(Buffer.from(await reply.arrayBuffer())),report.manifest);
    report.origin=url;
  }
  for(const action of ["five-order draft","2D plan"]){
    let release;
    gate={requested:false,wait:new Promise(resolve=>{release=resolve})};
    const visit={action};
    report.visits.push(visit);
    const p=await browser.newPage({viewport:{width,height},hasTouch:touch,isMobile:touch,reducedMotion});
    observe(p);
    const press=selector=>touch?p.locator(selector).first().tap():p.locator(selector).first().click();
    const start=performance.now();
    const ms=()=>Math.round(performance.now()-start);
    const shot=async name=>{
      const image=await p.screenshot({type:"jpeg",quality:90});
      await writeFile(join(out,name+".jpg"),image);
      visit[name]=sha(image);
    };
    try{
      await p.goto(root,{waitUntil:"commit"});
      if(!url)await p.locator("#floorPreview").waitFor();
      await p.locator("#dispatchShift").waitFor();
      visit.ready_ms=ms();
      if(!url){
        assert.equal(await p.locator("#floorPreview").getAttribute("aria-hidden"),"true");
        assert.ok(await p.locator("#floorPreview").evaluate(canvas=>{
          const ctx=canvas.getContext("2d");
          const colors=new Set(new Uint32Array(ctx.getImageData(0,0,canvas.width,canvas.height).data.buffer));
          return colors.size>100 && getComputedStyle(canvas).pointerEvents==="none" && !squareInspection().draw;
        }),"A painted survey precedes WebGL without intercepting map input");
      }
      const draft=action==="five-order draft";
      if(draft){
        await press("#dispatchShift");
        await p.locator("[data-draft-route]").nth(4).waitFor();
        visit.action_ms=ms();
        assert.equal(await p.locator("#dispatchConfirm").innerText(),"Send 5 orders");
        visit.routes=await p.locator("#dispatchLegs small").allTextContents();
        assert.deepEqual(visit.routes.map(x=>Number(x.match(/#(\d+) ADMIT/)[1])),[99,65,43,11,147]);
        await shot("draft");
      }else{
        // The instrument's draw flag records whether a 3D frame has *ever*
        // rendered. Exercise the switch on each side of that first frame.
        if(url)await p.waitForFunction(()=>squareInspection().draw && squareInspection().mode==="orbit");
        visit.drawnBeforePlan=await p.evaluate(()=>squareInspection().draw);
        assert.equal(visit.drawnBeforePlan,Boolean(url));
        await press('[data-mode="plan"]');
        await p.locator("#diagram").waitFor();
        visit.action_ms=ms();
      }
      await p.locator("#floorPreview").waitFor({state:"detached",timeout:15000});
      visit.base_ms=ms();
      if(!url){
        assert.ok(gate.requested);
        assert.equal(await p.locator("html[data-service-banks]").count(),0);
      }
      assert.equal(await p.evaluate(()=>squareFleetInspection().history.length),0);
      assert.equal(await p.evaluate(()=>squareInspection().draw),draft || visit.drawnBeforePlan);
      assert.equal(await p.locator("#world").isVisible(),draft);
      assert.equal(await p.locator("#diagram").isVisible(),!draft);
      assert.equal(await p.locator("#world").evaluate(c=>getComputedStyle(c).opacity),"1");
      release();
      await p.locator("html[data-service-banks]").waitFor({timeout:30000});
      visit.fitted_ms=ms();
      if(draft){
        assert.deepEqual(await p.locator("#dispatchLegs small").allTextContents(),visit.routes);
        for(const selector of [".fleetCarPin",".fleetStationPin"]){
          const rows=await p.locator(selector+" .dispatchNumber").allTextContents();
          assert.deepEqual(rows.sort(),["1","2","3","4","5"]);
        }
        await shot("fitted");
        visit.traces=[];
        const monitor=p.locator("#motionMonitor .motionPanel");
        const watched=()=>p.locator("#fleetRoster [aria-pressed=true]").getAttribute("data-fleet-vehicle");
        const original=await watched();
        assert.ok(original);
        for(const [index,seq] of [99,65,43,11,147].entries()){
          const row="#dispatchLegs li:nth-child("+(index+1)+") button";
          if(touch)await press(row);
          else await p.locator(row).press(index%2?"Space":"Enter");
          const text=await p.locator("#dispatchStatus").innerText();
          const packet=journal[seq-1].command.split(" ");
          assert.deepEqual(packet.slice(0,6),["LWSQ1","C","square-dispatch-4f26b7cb870805aa",String(seq),"ADMIT","ADMITTED"]);
          const distance=Number(packet[6]).toFixed(2);
          const title=(await p.locator(row+" strong").innerText()).split(" → ")[0];
          const planned="Draft · "+title+"\n#"+seq+" ADMIT · "+distance+" m";
          assert.equal(await monitor.getAttribute("data-planned"),planned);
          const vehicle=await p.locator("#dispatchLegs li").nth(index).getAttribute("data-draft-vehicle");
          assert.equal(await p.locator("#fleetRoster .draftMatch").getAttribute("data-fleet-vehicle"),vehicle);
          assert.equal(await watched(),original);
          assert.ok(!await p.locator("#fleetSelectionRing").isVisible());
          if(!touch){
            const hint=await monitor.evaluate(e=>getComputedStyle(e,"::before").content);
            assert.ok(hint.includes(title)&&hint.includes(distance),hint);
            assert.equal(await p.locator("#fleetRoster .draftMatch").evaluate(e=>getComputedStyle(e).backgroundColor),"rgb(33, 70, 71)");
          }
          assert.ok(text.includes("QNX #"+seq+" · "+distance+" m planned"),text);
          assert.equal(await p.locator("#dispatchConfirm").innerText(),"Send all 5 orders");
          assert.equal(await p.locator("#dispatchLegs [aria-pressed=true]").count(),1);
          assert.equal(await p.locator(row).getAttribute("aria-pressed"),"true");
          assert.equal(await p.locator("path.draftTrace").getAttribute("data-route-seq"),String(seq));
          assert.equal(await p.locator("path.draftTrace").evaluate(e=>getComputedStyle(e).animationName),
            reducedMotion==="reduce"?"none":"traceRoute");
          const pin=await p.locator("[data-dispatch-draft]:not(.draftDim)").evaluateAll(a=>a.map(x=>x.dataset.dispatchDraft));
          assert.deepEqual(pin,[String(index+1),String(index+1)]);
          assert.equal(await p.locator("g.draftDim [data-draft-route]").count(),4);
          assert.equal(await p.evaluate(()=>squareFleetInspection().history.length),0);
          const bounds=await p.locator(row).boundingBox();
          assert.ok(bounds.height>=(touch?44:32) && bounds.x>=0 && bounds.x+bounds.width<=width,"row fits");
          if(touch){
            for(const control of ["#dispatchCancel","#dispatchConfirm","#dispatchStatus button"]){
              const rect=await p.locator(control).boundingBox();
              assert.ok(rect.height>=44&&rect.y>=0&&rect.y+rect.height<=height,control+" touch target");
            }
            if(height>=640&&width<=412){
              const map=await p.locator("#map").boundingBox();
              assert.ok(map.y>0 && map.y+map.height<=height+1,"full map during a trace "+JSON.stringify(map));
            }
          }
          // Let the pin placer run after focus. On short paths neither of the
          // two highlighted labels should cover the middle of the route.
          await p.waitForFunction(()=>{
            const line=document.querySelector("path.draftTrace");
            if(line.getTotalLength()>=100)return true;
            const mid=line.getPointAtLength(line.getTotalLength()/2).matrixTransform(line.getScreenCTM());
            return [...document.querySelectorAll("[data-dispatch-draft]:not(.draftDim)")].every(el=>{
              const r=el.getBoundingClientRect();
              return mid.x<r.left||mid.x>r.right||mid.y<r.top||mid.y>r.bottom;
            });
          },null,{timeout:3000});
          assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
          visit.traces.push([seq,distance]);
          if(index===1||index===3)await shot("route"+seq);
        }
        await press("#dispatchStatus button");
        assert.equal(await p.locator("#dispatchLegs [aria-pressed=true],.draftDim,.draftTrace,.draftMatch,[data-planned]").count(),0);
        assert.equal(await p.locator("#dispatchConfirm").innerText(),"Send 5 orders");
        const first="#dispatchLegs li:first-child button";
        await press(first);
        assert.equal(await p.locator(".draftTrace").getAttribute("data-route-seq"),"99");
        await press(first);
        assert.equal(await p.locator(".draftDim,.draftTrace,.draftMatch,[data-planned]").count(),0);
        await press(first);
        await press("#dispatchCancel");
        assert.equal(await p.locator("[data-draft-route],.draftDim,.draftTrace,.draftMatch,[data-planned]").count(),0);
        assert.equal(await watched(),original);
        assert.equal(await p.locator(".dispatchPinMarks").count(),0);
      }else{
        assert.ok(await p.locator("#diagram").isVisible());
        assert.equal(await p.evaluate(()=>squareInspection().mode),"plan");
        await press('[data-mode="orbit"]');
      }
      await p.waitForFunction(()=>squareInspection().draw && squareInspection().mode==="orbit");
      assert.equal(await p.locator("#floorPreview").count(),0);
      assert.equal(await p.evaluate(()=>squareFleetInspection().history.length),0);
      assert.ok(await p.locator("#world").isVisible());
      await shot(draft?"cancelled":"restored");
      if(draft){
        // Chrome can repeat Enter against the control that just received focus.
        // A held preset key must not approve its own orders or toggle a route.
        if(!touch){
          visit.keyboard=[];
          for(const [id,count] of [["dispatchShift",5],["dispatchPair",2]]){
            const opener=p.locator("#"+id);
            await opener.focus();
            await p.keyboard.down("Enter");
            try {
              await p.locator("#dispatchLegs li").nth(count-1).waitFor();
              await p.keyboard.down("Enter");
            } finally { await p.keyboard.up("Enter"); }
            const pending=await p.evaluate(()=>squareFleetInspection().history.length);
            assert.equal(pending,0,"Holding Enter on "+id+" must only open a draft");
            assert.equal(await p.locator("#dispatchLegs button").count(),count);
            assert.ok(await p.locator("#dispatchLegs li:first-child button:focus").count());
            assert.equal(await p.locator(".draftTrace").count(),0);
            await p.keyboard.press("Tab");
            await p.keyboard.press("Space");
            assert.equal(await p.locator("path.draftTrace").getAttribute("data-route-seq"),"65");
            await p.keyboard.press("Escape");
            assert.equal(await p.evaluate(()=>document.activeElement.id),id);
            assert.equal(await p.locator("[data-draft-route],.draftMatch,[data-planned]").count(),0);
            assert.equal(await p.evaluate(()=>squareFleetInspection().history.length),0);
            visit.keyboard.push({preset:id,count,ordersWhileHeld:pending,trace:65,returned:true});
          }
        }
        await press("#dispatchShift");
        await press("#dispatchLegs li:nth-child(2) button");
        assert.equal(await p.locator("#dispatchConfirm").innerText(),"Send all 5 orders");
        assert.equal(await p.evaluate(()=>squareFleetInspection().history.length),0);
        await press("#dispatchConfirm");
        await p.waitForFunction(()=>squareFleetInspection().history.length===5);
        visit.afterSend=await p.evaluate(()=>squareFleetInspection().history.map(({vehicle,to,seq,mode,decision,run_id})=>
          ({vehicle,to,seq,mode,decision,run_id})));
        assert.deepEqual(visit.afterSend.map(o=>o.seq),[99,65,43,11,147]);
        for(const order of visit.afterSend){
          const request=journal[order.seq-1].request.split(" ");
          assert.equal(order.run_id,request[1]);
          assert.equal(order.vehicle.replace(/-2$/,""),request[4]);
          assert.equal(order.decision,"ADMIT");
          assert.equal(order.mode,"RECORDED_QNX");
          assert.equal(order.to,request[6]);
        }
        assert.equal(await p.locator(".draftMatch,.draftTrace,[data-planned]").count(),0);
      }
    }finally{
      release();await p.close();
    }
  }
  if(engine==="chromium" && !touch)await checkKeyboardPlan();
  assert.deepEqual(report.errors,[]);assert.deepEqual(report.writes,[]);
  await writeFile(join(out,"browser.json"),JSON.stringify(report,null,2)+"\n");
  console.log("PASS",engine,size,report.manifest,url||"delayed scenery","5 routes vs journal, cancel, send all, 2D retained, 3D restored");
}finally{
  await browser.close();if(!url)server.close();
}
