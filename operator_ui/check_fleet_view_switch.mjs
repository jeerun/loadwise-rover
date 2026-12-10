// Read draw state at the end of a real operator click, then on the following animation frame.
import assert from "node:assert/strict";
import {readFile,writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {resolve,join} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";

const [command,...args]=process.argv.slice(2);
const directions="capture PYTHON CHROME SITE_ROOT OUTPUT_JSON [HELPER_DIR] | compare BASELINE_JSON CANDIDATE_JSON SUMMARY_JSON | --check BASELINE_JSON CANDIDATE_JSON SUMMARY_JSON";

function readView(){
  const shift=window.squareFleetInspection(), map=window.squareInspection(), fleet=document.body.dataset.fleet==="true";
  const [origin,east,,north]=map.world_corners;
  const axis=(corner,j)=>corner.screen.map((point,i)=>(point-origin.screen[i])/(corner.xy[j]-origin.xy[j]));
  const [ex,ey]=axis(east,0),[nx,ny]=axis(north,1);
  const trucks=shift.vehicles.filter(v=>v.id.startsWith("forklift")).map(v=>{
    const group=document.querySelector('[data-motion-vehicle="'+v.id+'"]');
    const m=group?.lastElementChild.transform.baseVal.consolidate()?.matrix;
    const d=group?.firstElementChild.getAttribute("d")||"";
    const gear=v.turn_motion?.gear??1,dx=gear*Math.cos(v.heading_rad),dy=gear*Math.sin(v.heading_rad);
    const vx=ex*dx+nx*dy,vy=ey*dx+ny*dy,len=Math.hypot(vx,vy);
    const visible=!!group?.checkVisibility();
    return {id:v.id,state:v.state,xy:v.xy,heading:v.heading_rad,visible,
      trails:visible?(d.match(/M/g)||[]).length:0,alignment:visible&&m?(m.a*vx+m.b*vy)/len:null};
  });
  return {time:shift.time_s,projection:map.mode,lens:map.lens,active:fleet,scaleVisible:!scaleBar.hidden,
    decisions:shift.history.map(row=>[row.vehicle,row.seq,row.decision,row.run_id]),trucks};
}

async function acquire([python,chrome,root,output,helperDirectory=fileURLToPath(new URL(".",import.meta.url))]) {
  const {withBrowser,until}=await import(pathToFileURL(join(resolve(helperDirectory),"chromium.mjs")));
  const {testClock}=await import(pathToFileURL(join(resolve(helperDirectory),"fleet_review_clock.mjs")));
  const url=new URL(root);
  assert.ok(["localhost","127.0.0.1","[::1]"].includes(url.hostname));
  const manifest=await fetch(new URL("manifest.json",url));
  assert.ok(manifest.ok);
  const bytes=Buffer.from(await manifest.arrayBuffer());
  const report={schema:"loadwise-map-view-return/1",manifest:createHash("sha256").update(bytes).digest("hex"),
    application:JSON.parse(bytes).forklift_driving_application_sha256,views:{}};
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
    report.browser=info.product;
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
    const sample=()=>evaluate("("+readView.toString()+")()");
    const wait=(query,label)=>until(()=>evaluate(query).catch(()=>false),label,45000);
    const choose=(id,value)=>evaluate("(()=>{const e=document.getElementById("+JSON.stringify(id)+");e.value="+JSON.stringify(value)+";e.dispatchEvent(new Event('change',{bubbles:true}));})()");
    async function advance(t){
      await evaluate("opticsClock.target="+(1000+t*1000));
      await wait("Math.abs(squareFleetInspection().time_s-"+t+")<.0001","shift at "+t);
    }
    for(const [name,width,height,touch] of [["desktop",1440,900,false],["phone",390,844,true]]){
      await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
      await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch,maxTouchPoints:5});
      await cdp("Page.navigate",{url:new URL("submission/Fleet-Orders.html?drive=curves",url).href});
      await wait("!!window.opticsClock && !!window.squareFleetInspection && !!window.squareInspection && !deliverySend.disabled","dispatch ready");
      const snapshots={};report.views[name]={viewport:[width,height],touch,snapshots};
      async function click(selector,saveAs){
        const field=JSON.stringify(selector);
        await evaluate("document.querySelector("+field+").scrollIntoView({block:'center',behavior:'instant'})");
        const point=await wait("(()=>{const e=document.querySelector("+field+");if(!e||e.disabled||!e.checkVisibility())return false;const b=e.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;return e.contains(document.elementFromPoint(x,y))&&{x,y};})()","visible control "+selector);
        if(saveAs){
          await evaluate("(()=>{const read=("+readView.toString()+");window.viewSample=null;window.addEventListener('click',()=>{const committed=read();requestAnimationFrame(()=>{window.viewSample={committed,nextFrame:read()};});},{once:true});})()");
        }
        if(touch){
          await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
          await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
        }else{
          for (const type of ["mousePressed","mouseReleased"]) await cdp("Input.dispatchMouseEvent",{type,...point,button:"left",clickCount:1});
        }
        if(saveAs)snapshots[saveAs]=await wait("window.viewSample","two snapshots for "+selector);
      }
      const menu=async()=>{if(!await evaluate("viewTools.open"))await click("#viewTools > summary");};
      await choose("fleetRate","1");await choose("deliveryLoad","loaded-pallet");
      for(const [i,to] of ["shipping","packing"].entries()){
        await choose("deliveryTo",to);await click("#deliverySend");
        await wait("squareFleetInspection().history.length==="+(i+1),"dispatch "+to);
      }
      await advance(10.75);
      snapshots.turn=await sample();
      await menu();await click("#floorCamera","floor");
      await menu();await click("#fleetMode","returnToMap");
      await click("[data-mode=plan]","plan");
      await advance(12);
      await evaluate("document.querySelector('[data-fleet-actor=forklift]').click()");
      await click("#fleetMapTruckStop");
      await advance(14.5);
      snapshots.stopped=await sample();
      await menu();await click("#floorCamera","stoppedFloor");
      await menu();await click("#fleetMode","stoppedReturn");
      await advance(15.5);
      snapshots.peerMoves=await sample();
      console.log(name,"initial return",JSON.stringify(snapshots.returnToMap),"stopped return",JSON.stringify(snapshots.stoppedReturn.committed));
    }
    assert.deepEqual(exceptions,[]);
  });
  await writeFile(output,JSON.stringify(report,null,2)+"\n");
}

function checkRecord(report) {
  assert.equal(report.schema,"loadwise-map-view-return/1");
  assert.deepEqual(Object.keys(report.views),["desktop","phone"]);
  assert.match(report.manifest,/^[a-f0-9]{64}$/);
  assert.match(report.application,/^[a-f0-9]{64}$/);
  const defects=[];
  for(const [name,v] of Object.entries(report.views)) {
    const s=v.snapshots;
    assert.deepEqual(s.turn.decisions.map(r=>r[1]),[99,65]);
    assert.ok(s.turn.active && s.turn.lens==="survey" && s.turn.trucks.every(t=>t.visible && t.alignment>.999 && t.trails===2));
    for(const windowName of ["floor","stoppedFloor"]){
      const view=s[windowName].committed;
      assert.ok(!view.active && view.lens==="floor" && !view.scaleVisible,"unexpected floor view");
      assert.ok(view.trucks.every(t=>!t.visible),"floor view displays survey tracks");
    }
    for(const windowName of ["returnToMap","stoppedReturn","plan"]){
      const {committed,nextFrame}=s[windowName];
      for(const view of [committed,nextFrame]){
        assert.ok(view.active && view.lens==="survey" && view.scaleVisible);
        assert.deepEqual(view.decisions,s.turn.decisions);
        const expected=windowName==="stoppedReturn"?["forklift-2"]:["forklift","forklift-2"];
        assert.deepEqual(view.trucks.filter(t=>t.state==="Moving").map(t=>t.id),expected);
        const visible=view.trucks.filter(t=>t.visible);
        if(visible.length!==expected.length){
          defects.push([name,windowName,view===committed?"afterClick":"nextFrame",visible.map(t=>t.id)]);
        }else{
          assert.deepEqual(visible.map(t=>t.id),expected);
          for(const truck of visible){
            const prior=(windowName==="stoppedReturn"?s.stopped:s.turn).trucks.find(t=>t.id===truck.id);
            assert.ok(truck.alignment>.999,windowName+" heading");
            assert.equal(truck.trails,prior.trails,windowName+" must retain the displayed trail at the same model instant");
          }
        }
      }
    }
    assert.equal(s.plan.committed.projection,"plan");
    assert.equal(s.stopped.trucks[0].state,"Stopped");
    assert.deepEqual(s.stopped.trucks[0].xy,s.peerMoves.trucks[0].xy);
    const p=s.stopped.trucks[1].xy,q=s.peerMoves.trucks[1].xy;
    assert.ok(Math.hypot(p[0]-q[0],p[1]-q[1])>.1);
  }
  return defects;
}
if(command==="inspect"){
  assert.equal(args.length,1);console.log(JSON.stringify(checkRecord(JSON.parse(await readFile(args[0],"utf8")))));
}else if(command==="capture"){
  assert.ok(args.length===4||args.length===5,directions);await acquire(args);
}else if(command==="compare" || command==="--check"){
  assert.equal(args.length,3,directions);
  const [before,after]=await Promise.all(args.slice(0,2).map(file=>readFile(file,"utf8").then(JSON.parse)));
  const report={schema:"loadwise-map-view-return-comparison/1",baseline:before.manifest,candidate:after.manifest,
    baselineMismatches:checkRecord(before),candidateMismatches:checkRecord(after)};
  assert.equal(before.browser,after.browser);
  assert.notEqual(before.manifest,after.manifest);
  assert.deepEqual(report.candidateMismatches,[]);
  for(const id of ["desktop","phone"])for(const key of ["turn","stopped","peerMoves"]){
    const state=({time,projection,lens,active,decisions,trucks})=>({time,projection,lens,active,decisions,
      trucks:trucks.map(({id,state,xy,heading,visible})=>({id,state,xy,heading,visible}))});
    assert.deepEqual(state(after.views[id].snapshots[key]),state(before.views[id].snapshots[key]));
  }
  if(command==="--check")assert.deepEqual(report,JSON.parse(await readFile(args[2],"utf8")));
  else await writeFile(args[2],JSON.stringify(report,null,2)+"\n");
  console.log(JSON.stringify(report));
}else throw Error(directions);
