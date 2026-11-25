// Exercise the public driver's controls through Chromium's keyboard and touch inputs.
import assert from "node:assert/strict";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {resolve, join} from "node:path";
import {pathToFileURL} from "node:url";
import {withBrowser, until} from "./chromium.mjs";

const [python,chrome,target,outDir]=process.argv.slice(2);
const preview=target && !/^https?:\/\//.test(target);
const publicURL=target && !preview;
const file=resolve(preview?target:"submission/Factory-Square.html");
const hash=b=>createHash("sha256").update(b).digest("hex");
const local=resolve("results/endurance-review/factory-square/driving");
async function verifyFloorCameras(folder,record){
  for(const [key,id] of [["dispatch_camera","start"],["gate_camera","gate"],["dock_camera","dock"]]){
    assert.equal(record[key].camera,id);assert.equal(record[key].sceneDepth,"true");
    assert.equal(record[key].shopLighting,"true");assert.equal(record[key].subjectSurface,"true");assert.ok(+record[key].cinemaFrames>0);
  }
  assert.ok(Math.abs(+record.gate_camera.x-42.60)<.23);
  for(const [name,key] of [["gate.jpg","gate_sha256"],["gate-view.jpg","gate_canvas_sha256"]]){
    assert.equal(record[key],hash(await readFile(join(folder,name))));
  }
}
if(python==="--check"){
  const receipt=JSON.parse(await readFile(join(local,"practice.json")));
  assert.equal(receipt.page_sha256,hash(await readFile(file)));
  const views=["desktop","phone"];
  if((await readFile(file,"utf8")).includes("function applySquareCarrierFinish("))views.push("front");
  for(const n of views)assert.equal(receipt[n+"_sha256"],hash(await readFile(join(local,n+".jpg"))));
  assert.ok(receipt.arrival.complete==="true" && receipt.returnTrip.x<46.0 && receipt.touch.x>39.9);
  assert.equal(receipt.boundary.blocked,"true");assert.equal(receipt.reset.speed,"0.000");assert.equal(receipt.errors.length,0);
  if((await readFile(file,"utf8")).includes("function applySquareCarrierFinish(")){
    const online=resolve("results/endurance-review/factory-square/online");
    const visit=JSON.parse(await readFile(join(online,"practice.json")));
    const release=JSON.parse(await readFile(join(online,"publication.json")));
    assert.equal(release.url,visit.url);assert.equal(release.verified_access,"anonymous");assert.equal(visit.public_authority,"RECORDED_QNX");
    assert.equal(visit.application_html_sha256,receipt.page_sha256);assert.equal(visit.arrival.complete,"true");
    assert.ok(visit.touch.x>39.9&&visit.reel_s>18.7&&visit.errors.length===0);
    for(const name of ["carrier","court","shift","scout","square"])assert.deepEqual(visit.lenses[name],[3840,2160]);
    for(const n of ["entrance","desktop","front","phone"])assert.equal(visit[n+"_sha256"],hash(await readFile(join(online,n+".jpg"))));
    if((await readFile(file,"utf8")).includes("function createSquareDriveCamera(")){
      await verifyFloorCameras(local,receipt);await verifyFloorCameras(online,visit);
      assert.ok(["gate-drive.mp4","gate-drive.webm"].includes(receipt.gameplay.file));
      assert.equal(receipt.gameplay.sha256,hash(await readFile(join(local,receipt.gameplay.file))));
      assert.ok(receipt.gameplay.elapsed_s>2 && receipt.gameplay.elapsed_s<90);
      assert.equal(visit.gameplay_sha256,receipt.gameplay.sha256);
      assert.deepEqual(visit.gameplay_pixels,[1600,900]);
      assert.ok(Math.abs(visit.gameplay_seconds-receipt.gameplay.elapsed_s)<.5);
    }
    if((await readFile(file,"utf8")).includes("function createSquareDriveStick("))for(const run of [receipt,visit]){
      assert.ok(+run.touch_stick.y>.3);
      for(const [k,id,end] of [["autoOutbound","carrier-dispatch-shipping-open",46.3],["autoReturn","carrier-shipping-dispatch-open",39.6]]){
        assert.equal(run[k].mission,"docked");assert.equal(run[k].route,id);assert.ok(+run[k].routeSeq>0&&Math.abs(+run[k].x-end)<.09);
      }
      assert.equal(run.autoPaused.mission,"paused");assert.equal(run.takenOver.mission,"manual");
    }
  }
  console.log("PASS browser practice receipt, real input and source binding.");process.exit(0);
}
if(!python||!chrome)throw Error("Provide Python, Chromium, optional public front-page URL or local map HTML, and output directory.");
const dir=outDir?resolve(outDir):local;
const saved={schema:"loadwise-square-driving/1",mode:"Browser kinematic driving practice",url:target||"file:Factory-Square.html#drive",page_sha256:hash(await readFile(file))};
await mkdir(dir,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
  saved.browser=info.product;
  const key=(code,down)=>cdp("Input.dispatchKeyEvent",{type:down?"keyDown":"keyUp",code,key:code==="Space"?" ":code.slice(-1).toLowerCase(),windowsVirtualKeyCode:code==="Space"?32:code.charCodeAt(3)});
  const state=()=>evaluate("({...document.querySelector('#pilot').dataset})");
  const waitState=async(fn,msg)=>{
    try{return await until(async()=>{const p=await state();return fn(p)?p:false;},msg,40000);}
    catch(error){throw Error(msg+" | last driver state "+JSON.stringify(await state()),{cause:error});}
  };
  const capture=async n=>{const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});const b=Buffer.from(data,"base64");
    saved[n+"_sha256"]=hash(b);await writeFile(join(dir,n+".jpg"),b);};
  const size=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
  await size(1600,900,false);
  await cdp("Page.navigate",{url:publicURL?target:pathToFileURL(file).href+"#drive"});
  if(publicURL){
    await until(()=>evaluate("!!document.querySelector('a[href*=\"Factory-Square.html#drive\"]')"),"anonymous judge front door");
    saved.lenses={};
    const choices=await evaluate("Array.from(document.querySelectorAll('button[data-lens]'),b=>b.dataset.lens)");
    for(const name of ["court","scout","square"])assert.ok(choices.includes(name));
    await until(()=>evaluate("document.querySelector('#plate')?.complete && document.querySelector('#plate').naturalWidth>0"),"public hero image");
    await capture("entrance");
    for(const lens of choices){
      await evaluate("document.querySelector('[data-lens="+lens+"]').click()");
      await until(()=>evaluate("document.querySelector('#original')?.href.endsWith('/"+lens+".jpg') && document.querySelector('[data-lens="+lens+"]').getAttribute('aria-pressed')==='true'"),"select "+lens);
      saved.lenses[lens]=await evaluate("(async()=>{const im=new Image();im.src=document.querySelector('#original').href;await im.decode();return [im.naturalWidth,im.naturalHeight]})()");
      assert.deepEqual(saved.lenses[lens],[3840,2160]);
    }
    if(await evaluate("!!document.querySelector('#viewer')")){
      await click("zoom");await until(()=>evaluate("document.querySelector('#viewer').open"),"original photograph");
      await click("pixels");await until(()=>evaluate("document.querySelector('#pan').scrollWidth>document.querySelector('#pan').clientWidth"),"full-size image pan");
      await click("close");
    }
    await evaluate("document.querySelector('video').load()");
    saved.reel_s=await until(()=>evaluate("document.querySelector('video').duration||false"),"public shipping film");
    assert.ok(Math.abs(saved.reel_s-18.76)<.06);
    if(await evaluate("!!document.querySelector('a[href$=\"gate-drive.mp4\"]')")){
      const published=await evaluate(`(async()=>{
        const url=document.querySelector('a[href$="gate-drive.mp4"]').href,response=await fetch(url,{credentials:'omit'});
        if(!response.ok)throw Error('Published driving capture unavailable');
        const bytes=await response.arrayBuffer(),digest=await crypto.subtle.digest('SHA-256',bytes);
        const video=document.createElement('video'),source=URL.createObjectURL(new Blob([bytes],{type:'video/mp4'}));
        try{await new Promise((ok,no)=>{video.onloadedmetadata=ok;video.onerror=()=>no(Error('Invalid gameplay film'));video.src=source;});
          return {gameplay_pixels:[video.videoWidth,video.videoHeight],gameplay_seconds:video.duration,
            gameplay_sha256:Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('')};}
        finally{video.removeAttribute('src');video.load();URL.revokeObjectURL(source);}
      })()`);
      Object.assign(saved,published);
      assert.deepEqual(saved.gameplay_pixels,[1600,900]);
      assert.equal(saved.gameplay_sha256,hash(await readFile(join(local,'gate-drive.mp4'))));
    }
    await evaluate("document.querySelector('a[href*=\"Factory-Square.html#drive\"]').click()");
  }
  await until(()=>evaluate("document.querySelector('#pilot')?.open && Number(document.querySelector('#pilot').dataset.x)>39"),"ready driver");
  if(publicURL){
    saved.driving_navigation=await evaluate("(()=>{const n=performance.getEntriesByType('navigation')[0];return {elapsed_ms_until_check:Math.round(performance.now()),encoded_bytes:n.encodedBodySize,decoded_bytes:n.decodedBodySize}})()");
    const served=await evaluate(`(async()=>{
      const response=await fetch(location.pathname,{credentials:'omit',cache:'reload'});
      if(!response.ok)throw Error('Public map unavailable');
      const raw=await response.arrayBuffer(),html=new TextDecoder().decode(raw);
      const digest=async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),v=>v.toString(16).padStart(2,'0')).join('');
      const wire=await digest(raw),suffix='</body></html>\\n',start=html.lastIndexOf('<script>');
      let origin=html,edgeBytes=0;
      if(start>=0 && html.endsWith(suffix)){
        const addition=html.slice(start,-suffix.length);
        if(addition.length<2600 && addition.startsWith('<script>(function(){function c(){') &&
           addition.endsWith('</script>') && addition.includes('window.__CF$cv$params=') &&
           addition.includes('/cdn-cgi/challenge-platform/scripts/jsd/main.js') && addition.indexOf('<script',1)<0){
          origin=html.slice(0,start)+suffix;edgeBytes=addition.length;
        }
      }
      return {served_page_sha256:wire,application_html_sha256:await digest(new TextEncoder().encode(origin)),edge_script_bytes:edgeBytes};
    })()`);
    Object.assign(saved,served);assert.equal(saved.application_html_sha256,saved.page_sha256);
  }
  const cinema=await evaluate("document.querySelector('#pilotCamera').textContent==='Chase view'");
  if(cinema)saved.dispatch_camera=await waitState(p=>p.camera==="start"&&p.sceneDepth==="true"&&p.shopLighting==="true"&&p.subjectSurface==="true","calibrated dispatch camera, surface and shop light probe");
  assert.equal(+(await state()).x,39.6);await capture("desktop");
  if(cinema)await click("pilotCamera");
  if(await evaluate("document.querySelector('#pilotCamera').textContent==='Front view'")){
    await click("pilotCamera");await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");await capture("front");
    await click("pilotCamera");await click("pilotCamera");
  }
  if(cinema){
    // Stop the moving rover at the photographic gate using the same controls as a visitor.
    if(!publicURL)await evaluate(`(()=>{
      const surface=document.querySelector('#pilot #world');
      const mime=['video/mp4;codecs=avc1.420032','video/webm;codecs=vp9','video/webm;codecs=vp8'].find(m=>MediaRecorder.isTypeSupported(m));
      if(!mime)throw Error('No browser canvas encoder available');
      const stream=surface.captureStream(30),rec=new MediaRecorder(stream,{mimeType:mime,videoBitsPerSecond:7500000}),parts=[];
      const done=new Promise((resolve,reject)=>{rec.ondataavailable=e=>{if(e.data.size)parts.push(e.data)};
        rec.onerror=e=>reject(e.error);rec.onstop=async()=>{stream.getTracks().forEach(t=>t.stop());
          const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(reader.error);
          reader.readAsDataURL(new Blob(parts,{type:mime}));}});
      window.finishPracticeRecording=async()=>{rec.stop();return {mime,elapsed_s:(performance.now()-start)/1000,bytes:await done}};
      const start=performance.now();rec.start();
    })()`);
    await key("KeyW",true);
    await evaluate(`new Promise(resolve=>{const poll=()=>{const p=document.querySelector('#pilot').dataset;
      if(Number(p.x)>=42.60-Number(p.speed)**2/5.6){resolve();return;}requestAnimationFrame(poll)};poll()})`);
    await key("Space",true);await key("KeyW",false);
    saved.gate_camera=await waitState(p=>p.camera==="gate"&&p.sceneDepth==="true"&&Math.abs(+p.speed)<.01,"brake at the registered gate");
    assert.ok(Math.abs(+saved.gate_camera.x-42.60)<.23);assert.equal(+saved.gate_camera.y,1.5);
    await capture("gate");
    const pixels=await evaluate("new Promise(r=>requestAnimationFrame(()=>r(document.querySelector('#pilot #world').toDataURL('image/jpeg',.94).split(',')[1])))");
    const raster=Buffer.from(pixels,"base64");saved.gate_canvas_sha256=hash(raster);await writeFile(join(dir,"gate-view.jpg"),raster);
    await key("Space",false);
  }
  await key("KeyW",true);await waitState(p=>+p.x>44.5,"cross the shipping shutter");
  // Approach the marked point at low speed to brake inside the dock tolerance.
  await key("KeyW",false);await waitState(p=>+p.x>45.6||+p.speed<.1,"approach shipping");
  if(+(await state()).x<45.98){await key("KeyW",true);await waitState(p=>+p.x>=45.98,"align with bay");await key("KeyW",false);}
  await key("Space",true);saved.arrival=await waitState(p=>p.complete==="true","park the carrier at Shipping F");await key("Space",false);
  if(cinema)saved.dock_camera=await waitState(p=>p.complete==="true"&&p.camera==="dock"&&p.sceneDepth==="true","dock camera");
  if(cinema&&!publicURL){
    const {mime,elapsed_s,bytes}=await evaluate("window.finishPracticeRecording()");
    const recording=Buffer.from(bytes,"base64"),fileName=mime.startsWith("video/mp4")?"gate-drive.mp4":"gate-drive.webm";
    assert.ok(recording.length>30000);await writeFile(join(dir,fileName),recording);
    saved.gameplay={file:fileName,mime,elapsed_s,sha256:hash(recording),source:"Live WebGL canvas during keyboard driving from Dispatch E to Shipping F"};
  }
  await evaluate("document.querySelector('#pilotDestination').value='dispatch'; document.querySelector('#pilotDestination').dispatchEvent(new Event('change'))");
  const autonomous=await evaluate("!!document.querySelector('#pilotDispatch')");
  const backKey=autonomous?"KeyS":"KeyW";
  if(autonomous)assert.ok(Math.abs(+(await state()).x-+saved.arrival.x)<.01,"Selecting a new bay must keep the parked vehicle in place");
  await key(backKey,true);saved.returnTrip=await waitState(p=>+p.x<45.9,"depart back to Dispatch");await key(backKey,false);
  await click("resetPilot");await key("KeyA",true);await key("KeyW",true);saved.boundary=await waitState(p=>p.blocked==="true","stop at the aisle boundary");await key("KeyA",false);await key("KeyW",false);
  await click("resetPilot");saved.reset=await state();assert.equal(+saved.reset.speed,0);assert.equal(+saved.reset.x,autonomous?39.6:46.3);
  if(autonomous){
    await click("pilotDispatch");await waitState(p=>p.mission==="auto"&&+p.speed>.5,"autonomous departure without driver input");
    await click("pilotDispatch");saved.autoPaused=await waitState(p=>p.mission==="paused"&&+p.speed===0,"autonomous pause");
    await click("pilotDispatch");await waitState(p=>p.mission==="auto"&&+p.speed>.4,"resume");
    await key("Space",true);saved.takenOver=await waitState(p=>p.mission==="manual"&&+p.speed===0,"operator braking takeover");await key("Space",false);
    await click("pilotDispatch");saved.autoOutbound=await waitState(p=>p.mission==="docked","autonomous Shipping F arrival");
    await evaluate("document.querySelector('#pilotDestination').value='dispatch';document.querySelector('#pilotDestination').dispatchEvent(new Event('change'))");
    assert.equal((await state()).x,saved.autoOutbound.x);
    await click("pilotDispatch");saved.autoReturn=await waitState(p=>p.mission==="docked","autonomous Dispatch E return");
  }
  await click("leavePilot");assert.ok(await evaluate("!document.querySelector('#pilot').open && document.querySelector('#map #world')!==null"));
  await size(390,844,true);await cdp("Emulation.setTouchEmulationEnabled",{enabled:true});
  await click("takeControl");await evaluate("document.querySelector('#pilotDestination').value='shipping'; document.querySelector('#pilotDestination').dispatchEvent(new Event('change'))");
  const pad=await evaluate("(()=>{const stick=document.querySelector('#pilotStick'),r=(stick||document.querySelector('[data-drive=forward]')).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,radius:stick?r.height/2:0}})()");
  const touchPoint={x:pad.x,y:pad.y,id:1};
  if(cinema)await waitState(p=>p.camera==="start"&&p.sceneDepth==="true","phone floor camera");
  await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[touchPoint]});
  if(pad.radius)await cdp("Input.dispatchTouchEvent",{type:"touchMove",touchPoints:[{...touchPoint,y:pad.y-pad.radius*.72}]});
  saved.touch=await waitState(p=>+p.x>39.93,"phone touch acceleration");
  if(pad.radius){
    saved.touch_stick=await evaluate("({...document.querySelector('#pilotStick').dataset})");assert.ok(+saved.touch_stick.y>.3);
  }
  await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});await waitState(p=>+p.speed===0,"release control");
  assert.ok(await evaluate("document.querySelector('#pilot').scrollWidth<=innerWidth+1"));await capture("phone");
  await click("leavePilot");
  if(publicURL){
    assert.equal(await evaluate("document.querySelector('#liveDesk').hidden"),true);
    saved.public_authority=await evaluate("squareInspection().authority");assert.equal(saved.public_authority,"RECORDED_QNX");
    assert.ok(await evaluate("!!squareInspection().seq && document.querySelector('#wireDownload').href.startsWith('blob:')"));
  }
  saved.errors=exceptions;assert.deepEqual(exceptions,[]);
});
await writeFile(join(dir,"practice.json"),JSON.stringify(saved,null,2)+"\n");
console.log("PASS shipping dock, return, steering boundary, reset, touch, recorded-map restoration.",saved.arrival.x,saved.touch.x);
