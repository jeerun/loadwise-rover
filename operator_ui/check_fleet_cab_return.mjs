// At the public 12x setting, measure the first overhead draw after the cab closes.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import {resolve,join} from "node:path";
import {pathToFileURL,fileURLToPath} from "node:url";

function clock(){
  if(!location.pathname.endsWith("/Fleet-Orders.html"))return;
  const raw=window.requestAnimationFrame.bind(window);
  const state=window.routeTestClock={stamp:1000,target:1000,followWall:false};
  let prior;
  window.requestAnimationFrame=function(fn){
    if(fn.name!=="animate"||!String(fn).includes("model.update(dt)"))return raw(fn);
    return raw(now=>{
      const budget=state.followWall&&prior!==undefined?Math.max(0,Math.min(99,now-prior)):100;
      state.stamp=Math.min(state.stamp+budget,state.target);
      prior=now;fn(state.stamp);
    });
  };
}
function measure(){
  const info=squareFleetInspection(),corners=squareInspection().world_corners,[o,e,,n]=corners;
  const gx=e.screen.map((x,i)=>(x-o.screen[i])/(e.xy[0]-o.xy[0]));
  const gy=n.screen.map((y,i)=>(y-o.screen[i])/(n.xy[1]-o.xy[1]));
  const area=document.getElementById("map");
  return {time:info.time_s,mode:info.mode,viewport:[area.clientWidth,area.clientHeight],groundCorners:corners.map(c=>c.screen),orders:info.history.map(r=>[r.vehicle,r.seq,r.run_id]),
    trucks:info.vehicles.filter(t=>t.id.startsWith("forklift")).map(t=>{
      const group=document.querySelector('[data-motion-vehicle="'+t.id+'"]'),m=group?.lastElementChild.transform.baseVal.consolidate()?.matrix;
      const commands=group?.firstElementChild.getAttribute("d")||"";
      const byX=(t.turn_motion?.gear??1)*Math.cos(t.heading_rad),byY=(t.turn_motion?.gear??1)*Math.sin(t.heading_rad);
      const vx=gx[0]*byX+gy[0]*byY,vy=gx[1]*byX+gy[1]*byY,scale=Math.hypot(vx,vy);
      const lead=Math.max(12,t.radius_m*scale+8);
      const [x,y]=t.xy.map((value,i)=>value-o.xy[i]);
      const expected=[o.screen[0]+gx[0]*x+gy[0]*y+lead*vx/scale,o.screen[1]+gx[1]*x+gy[1]*y+lead*vy/scale];
      return {id:t.id,position:t.xy,heading:t.heading_rad,phase:t.state,visible:!!group?.checkVisibility(),
        rails:(commands.match(/M/g)||[]).length,segments:(commands.match(/L/g)||[]).length,
        alignment:m?(vx*m.a+vy*m.b)/scale:null,anchorError:m?Math.hypot(m.e-expected[0],m.f-expected[1]):null};
    })};
}
async function capture([python,chrome,base,output,helpers=fileURLToPath(new URL(".",import.meta.url))],diagnose=false){
  const {withBrowser,until}=await import(pathToFileURL(join(resolve(helpers),"chromium.mjs")));
  assert.ok(["127.0.0.1","[::1]","localhost"].includes(new URL(base).hostname));
  const m=await fetch(new URL("manifest.json",base));assert.ok(m.ok);
  const manifest=Buffer.from(await m.arrayBuffer());
  const receipt={schema:"loadwise-forklift-cab-return/1",manifest:createHash("sha256").update(manifest).digest("hex"),
    application:JSON.parse(manifest).forklift_driving_application_sha256,views:{}};
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
    receipt.chrome=info.product;
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+clock.toString()+")()"});
    const wait=(query,label)=>until(()=>evaluate(query).catch(()=>false),label,40000);
    const shot=()=>evaluate("("+measure.toString()+")()");
    for(const [label,width,height,touch] of [["desktop",1440,900,false],["phone",390,844,true]]){
      if(diagnose&&label!=="desktop")continue;
      const row=receipt.views[label]={viewport:[width,height],cases:{}};
      await cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile:touch,deviceScaleFactor:1});
      await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch,maxTouchPoints:5});
      for(const lens of ["map","cab"]){
        if(diagnose&&lens!=="cab")continue;
        await cdp("Page.navigate",{url:new URL("submission/Fleet-Orders.html?drive=curves",base).href});
        await wait("window.routeTestClock && window.squareInspection && window.squareFleetInspection && !deliverySend.disabled","dispatch open");
        const choose=(id,value)=>evaluate("(()=>{const e=document.getElementById("+JSON.stringify(id)+");e.value="+JSON.stringify(value)+";e.dispatchEvent(new Event('change',{bubbles:true}));})()");
        const button=async(sel)=>{
          const q=JSON.stringify(sel);
          const point=await wait("(()=>{const e=document.querySelector("+q+");if(!e||e.disabled||!e.checkVisibility())return false;e.scrollIntoView({block:'nearest',behavior:'instant'});const r=e.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;return e.contains(document.elementFromPoint(x,y))&&{x,y};})()","visible "+sel);
          if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
          else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...point,button:"left",clickCount:1});
        };
        await choose("fleetRate","1");await choose("deliveryLoad","loaded-pallet");
        for(const [i,to] of ["shipping","packing"].entries()){
          await choose("deliveryTo",to);await button("#deliverySend");await wait("squareFleetInspection().history.length==="+(i+1),"orders");
        }
        await button("#mapSizeToggle");
        await evaluate("routeTestClock.target=9500");await wait("Math.abs(squareFleetInspection().time_s-8.5)<.0001","pre-roll");
        const before=await shot();
        if(lens==="cab"){
          await button('[data-camera-preview="forklift"]');
          await wait("!fleetCameraView.hidden && fleetCameraPicture.dataset.cameraStatus==='ready'","front camera");
        }
        await choose("fleetRate","12");
        await evaluate("(()=>{const real=window.observeFleetMapCanvas;window.windowDraws=[];window.observeFleetMapCanvas=(...a)=>{window.windowDraws.push(squareFleetInspection().time_s);return real(...a)};routeTestClock.followWall=true;routeTestClock.target=routeTestClock.stamp+700;})()");
        await wait("routeTestClock.stamp===routeTestClock.target","end of 12x window");
        const draws=await evaluate("window.windowDraws");
        let immediate,firstFrame,returnDraws;
        if(lens==="cab"){
          // The sample callback observes the DOM after the normal draw callback returns.
          await evaluate("(()=>{window.returnFrames=[];const prev=window.observeFleetMapCanvas;let count=0;window.observeFleetMapCanvas=(...args)=>{const result=prev(...args);if(fleetCameraView.hidden&&count<3){count++;const sourceSize=[args[0].clientWidth,args[0].clientHeight];const during=[map.clientWidth,map.clientHeight];queueMicrotask(()=>{window.returnFrames.push({state:("+measure.toString()+")(),sourceSize,during});});}return result;};window.addEventListener('click',()=>{window.atReturnClick=("+measure.toString()+")();},{once:true});})()");
          await button("#fleetCameraBack");
          returnDraws=await wait("window.returnFrames.length===3&&window.returnFrames","first three uncovered draws");
          firstFrame=returnDraws[0].state;
          immediate=await evaluate("window.atReturnClick");
        }else{firstFrame=await shot();immediate=firstFrame;}
        if(lens==="cab"){
          const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:92});
          await writeFile(output.replace(/\.json$/,"")+"-"+label+".jpg",Buffer.from(data,"base64"));
        }
        await choose("fleetRate","1");
        await evaluate("routeTestClock.followWall=false;document.querySelector('[data-fleet-actor=forklift]').click()");
        await button("#fleetMapTruckStop");
        await evaluate("routeTestClock.target=routeTestClock.stamp+1800");
        await wait("routeTestClock.stamp===routeTestClock.target && squareFleetInspection().vehicles.find(t=>t.id==='forklift').state==='Stopped'","brake to rest");
        const stopped=await shot();
        await evaluate("routeTestClock.target=routeTestClock.stamp+500");
        await wait("routeTestClock.stamp===routeTestClock.target","peer advances");
        const held=await shot();
        row.cases[lens]={before,draws,immediate,firstFrame,returnDraws,stopped,held};
        console.log(label,lens,"draws in window",draws.length,"t",firstFrame.time,JSON.stringify(firstFrame.trucks));
      }
    }
    assert.deepEqual(exceptions,[]);
  });
  await writeFile(output,JSON.stringify(receipt,null,2)+"\n");
}
function summarize(capture){
  assert.match(capture.manifest,/^[0-9a-f]{64}$/);assert.match(capture.application,/^[0-9a-f]{64}$/);
  assert.deepEqual(Object.keys(capture.views),["desktop","phone"]);
  const summary={};
  for(const [viewport,visit] of Object.entries(capture.views)){
    const reports={};
    for(const [lens,run] of Object.entries(visit.cases)){
      assert.deepEqual(run.before.orders.map(o=>o[1]),[99,65]);
      assert.ok(Math.abs(run.before.time-8.5)<.0001&&Math.abs(run.firstFrame.time-16.9)<.001);
      assert.deepEqual(run.before.orders,run.firstFrame.orders);
      const progressing=run.draws.filter((t,i)=>i===0||t>run.draws[i-1]+1e-8);
      assert.ok(progressing.length>=2);
      const forks=run.firstFrame.trucks;
      for(const truck of forks)assert.ok(truck.phase==="Moving" && truck.visible && truck.alignment>.999 && truck.anchorError<1.8,JSON.stringify(truck));
      const [braked,peer]=run.stopped.trucks,[held,later]=run.held.trucks;
      assert.equal(braked.phase,"Stopped");assert.equal(held.phase,"Stopped");assert.deepEqual(held.position,braked.position);
      assert.ok(!braked.visible&&!held.visible&&peer.visible&&later.visible&&later.phase==="Moving");
      const peerTravelM=Math.hypot(...later.position.map((value,i)=>value-peer.position[i]));
      assert.ok(peerTravelM>.1);
      reports[lens]={mapDrawsAtDistinctTimes:progressing.length,trailSegments:forks.map(t=>t.segments),peerTravelM,missingTracks:forks.filter(t=>t.rails!==2||t.segments<2).map(t=>t.id)};
    }
    assert.ok(reports.map.mapDrawsAtDistinctTimes>reports.cab.mapDrawsAtDistinctTimes);
    assert.deepEqual(reports.map.missingTracks,[]);
    summary[viewport]=reports;
  }
  return summary;
}
const [mode,...args]=process.argv.slice(2);
if(mode==="inspect"){assert.equal(args.length,1);console.log(JSON.stringify(summarize(JSON.parse(await readFile(args[0],"utf8")))));}
else if(mode==="capture"||mode==="diagnose"){assert.ok(args.length===4||args.length===5);await capture(args,mode==="diagnose");}
else if(mode==="compare"||mode==="--check"){
  const [before,after]=await Promise.all(args.slice(0,2).map(f=>readFile(f,"utf8").then(JSON.parse)));
  assert.equal(before.chrome,after.chrome);assert.notEqual(before.manifest,after.manifest);
  const summary={schema:"loadwise-forklift-cab-return-comparison/1",baseline:before.manifest,candidate:after.manifest,
    browser:after.chrome,rate:12,fromSimS:8.5,toSimS:16.9,
    routeAdmissions:after.views.desktop.cases.cab.firstFrame.orders,before:summarize(before),after:summarize(after)};
  for(const viewport of ["desktop","phone"]){
    assert.deepEqual(summary.after[viewport].cab.missingTracks,[]);
    const draws=after.views[viewport].cases.cab.returnDraws;
    assert.equal(draws.length,3,"Missing return draw measurements");
    for(const draw of draws){
      assert.deepEqual(draw.during,draw.state.viewport,"Map resized after drawing the return frame");
      assert.deepEqual(draw.sourceSize,draw.state.viewport,"Map canvas has a different CSS size");
      for(const truck of draw.state.trucks)assert.ok(truck.anchorError<1.8 && truck.alignment>.999 && truck.rails===2);
    }
    for(const stage of [before,after]){
      const reference=before.views[viewport].cases.map.firstFrame;
      for(const run of Object.values(stage.views[viewport].cases)){
        const frame=run.firstFrame;
        assert.deepEqual(frame.orders,reference.orders);
        for(const [i,t] of frame.trucks.entries()){
            const original=reference.trucks[i];assert.equal(t.id,original.id);
            assert.ok(Math.hypot(...t.position.map((x,j)=>x-original.position[j]))<1e-6 && Math.abs(t.heading-original.heading)<1e-6);
        }
      }
    }
  }
  const perturbed=structuredClone(after);
  perturbed.views.desktop.cases.cab.firstFrame.trucks[0].rails=0;
  assert.deepEqual(summarize(perturbed).desktop.cab.missingTracks,["forklift"]);
  if(mode==="--check")assert.deepEqual(summary,JSON.parse(await readFile(args[2],"utf8")));else await writeFile(args[2],JSON.stringify(summary,null,2)+"\n");
  console.log(JSON.stringify(summary));
}else throw Error("capture PYTHON CHROME ROOT OUTPUT [HELPER_DIR] | compare BASELINE CANDIDATE SUMMARY | --check BASELINE CANDIDATE SUMMARY");
