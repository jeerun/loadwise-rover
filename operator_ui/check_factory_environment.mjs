// Compare the real interactive map and both browser lenses on the same completed-stage release clock.
// PYTHON CHROME LOOPBACK_URL baseline|candidate [OUT], or --check [OUT] for the saved comparison.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {deflateSync,inflateSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
import {testClock} from "./fleet_review_clock.mjs";
import {environmentSource} from "./factory_environment_source.mjs";

const [python,chrome,url,edition,output]=process.argv.slice(2);
const folder=(python==="--check"?chrome:output)||"results/endurance-review/twin-mobile-pick/factory-environment";
const sha=b=>createHash("sha256").update(b).digest("hex");
const read=async name=>JSON.parse(await readFile(name));
const site=await read("sim/factory_square.json");
const routes=await read("results/endurance-v2/square-dispatch/report.json");
const baseManifest="581888bbe2084046bde2aa9d5526b9eba49cde14f28ee18063457a0e3d46c1f8";
const desk="submission/Fleet-Orders.html?drive=curves",pair="submission/Run-Forklifts.html";
const time=10.75,ids=["forklift","forklift-2"],seq=[99,65],views=["map-desktop","map-touch","tracking","fronts"];
const close=(a,b,eps=1e-7)=>assert.ok(Math.abs(a-b)<eps,`${a} differs from ${b}`);
const call=(fn,...args)=>"("+fn.toString()+")("+args.map(a=>JSON.stringify(a)).join(",")+")";

// Test actual triangles inside the declared door opening. The thin volume crosses the wall normal;
// a 50 mm jamb margin excludes frame trim and the lowest 120 mm excludes paint and thresholds.
// The full scene is held at the same time in both releases, including static doors and moving rigs.
function surveyOpenings(portals) {
  const {T,world}=fleetVehicleCameraScene(),point=()=>new T.Vector3();
  const targets=portals.map(p=>{
    const [x,y]=p.xy_m,h=p.height_m-.05,w=p.width_m/2-.05,dx=p.axis==="x"?.12:w,dy=p.axis==="x"?w:.12;
    return {id:p.id,box:new T.Box3(new T.Vector3(x-dx,y-dy,.12),new T.Vector3(x+dx,y+dy,h)),hits:{}};
  });
  const triangle=new T.Triangle(point(),point(),point()),local=new T.Matrix4(),matrix=new T.Matrix4(),bounds=new T.Box3();
  world.updateMatrixWorld(true);
  world.traverse(o=>{
    if(!o.isMesh || !o.geometry.attributes.position)return;
    const g=o.geometry,pos=g.attributes.position,index=g.index,triCount=Math.floor((index?.count??pos.count)/3);
    if(!g.boundingBox)g.computeBoundingBox();
    const label=[o.name,...(Array.isArray(o.material)?o.material:[o.material]).map(m=>m.name)].join("/");
    for(let instance=0;instance<(o.isInstancedMesh?o.count:1);instance++){
      if(o.isInstancedMesh)o.getMatrixAt(instance,local);else local.identity();
      matrix.multiplyMatrices(o.matrixWorld,local);
      bounds.copy(g.boundingBox).applyMatrix4(matrix);
      for(const target of targets){
        if(!bounds.intersectsBox(target.box))continue;
        for(let n=0;n<triCount;n++){
          for(const [i,v] of [triangle.a,triangle.b,triangle.c].entries()){
            const at=n*3+i;v.fromBufferAttribute(pos,index?index.getX(at):at).applyMatrix4(matrix);
          }
          if(target.box.intersectsTriangle(triangle)){
            target.hits[label]=(target.hits[label]||0)+1;break;
          }
        }
      }
    }
  });
  return Object.fromEntries(targets.map(t=>[t.id,t.hits]));
}

function cameraCadence() {
  const samples=[],now=performance.now(),c=document.querySelector("#pairLenses canvas");
  return new Promise(done=>{
    function next(t){
      const s=JSON.parse(c.dataset.cameraSample),last=samples.at(-1);
      if(!last||last.frame!==s.frame)samples.push({t,frame:s.frame,sim:s.elapsed_s});
      if(t-now<4500){requestAnimationFrame(next);return;}
      const deltas=samples.slice(1).map((row,i)=>row.t-samples[i].t).sort((a,b)=>a-b);
      const q=p=>deltas[Math.floor(p*(deltas.length-1))];
      done({view:"two simultaneous front lenses",samples:samples.length,wall_ms:t-now,
        advanced_s:samples.at(-1).sim-samples[0].sim,median_ms:q(.5),p95_ms:q(.95)});
    } requestAnimationFrame(next);
  });
}

// Project the actual bevelled apron mesh through the operator's currently rendered camera.
// The map has a separate telemetry column on desktop. Count only the visible map canvas.
function apronFrame() {
  const {T,world}=fleetVehicleCameraScene(),apron=world.getObjectByName("Service perimeter apron");
  if(!apron)return null;
  return new Promise((resolve,reject)=>{
    const old=world.onBeforeRender;
    const timer=setTimeout(()=>{world.onBeforeRender=old;reject(Error("No rendered overview camera"));},8000);
    world.onBeforeRender=function(renderer,scene,camera,...rest){
      old.call(this,renderer,scene,camera,...rest);
      if(renderer.domElement!==document.getElementById("world")||!camera.isOrthographicCamera)return;
      clearTimeout(timer);world.onBeforeRender=old;
      const box=renderer.domElement.getBoundingClientRect(),p=new T.Vector3(),pos=apron.geometry.attributes.position;
      const extent=[Infinity,Infinity,-Infinity,-Infinity];
      for(let i=0;i<pos.count;i++){
        p.fromBufferAttribute(pos,i).applyMatrix4(apron.matrixWorld).project(camera);
        const x=(1+p.x)*box.width/2+box.left,y=(1-p.y)*box.height/2+box.top;
        extent[0]=Math.min(extent[0],x);extent[1]=Math.min(extent[1],y);
        extent[2]=Math.max(extent[2],x);extent[3]=Math.max(extent[3],y);
      }
      const visible=[Math.max(0,box.left),Math.max(0,box.top),Math.min(innerWidth,box.right),Math.min(innerHeight,box.bottom)];
      const monitor=document.getElementById("motionMonitor").getBoundingClientRect();
      if(monitor.height>=box.height*.85 && monitor.left<=visible[0]+2)visible[0]=Math.max(visible[0],monitor.right);
      resolve({extent,visible,clear_px:[extent[0]-visible[0],extent[1]-visible[1],visible[2]-extent[2],visible[3]-extent[3]]});
    };
  });
}

async function capture(){
  assert.ok(["baseline","candidate"].includes(edition));
  const root=new URL(url);assert.ok(["localhost","127.0.0.1","[::1]"].includes(root.hostname));
  const body=Buffer.from(await(await fetch(new URL("manifest.json",root))).arrayBuffer()),m=JSON.parse(body);
  const r={schema:"loadwise-factory-environment/1",edition,manifest_sha256:sha(body),application:m.forklift_driving_application_sha256,
    environment_sha256:m.factory_environment_sha256??null,native_run:routes.run_id,photos:{},map:{},lenses:{}};
  if(edition==="baseline")assert.equal(r.manifest_sha256,baseManifest);
  else assert.equal(r.environment_sha256,m.files["submission/factory-environment.min.js"]?.sha256);
  await mkdir(folder,{recursive:true});
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
    r.browser=info.product;
    const ev=(fn,...args)=>evaluate(call(fn,...args));
    const inside=(fn,...args)=>evaluate("pairFloor.contentWindow.eval("+JSON.stringify(call(fn,...args))+")");
    const paint=()=>evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
    async function metrics(width,height,touch){
      await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
      await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch,maxTouchPoints:touch?2:1});
    }
    async function press(id,touch=false){
      const xy=await ev(id=>{const e=document.getElementById(id);if(!e||e.disabled)return null;
        e.scrollIntoView({block:"nearest",behavior:"instant"});const b=e.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;
        return e.contains(document.elementFromPoint(x,y))?{x,y,w:b.width,h:b.height}:null;},id);
      assert.ok(xy,"Clickable "+id);const {x,y}=xy;
      if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x,y}]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,x,y,button:"left",clickCount:1});
      return xy;
    }
    async function photo(label){
      await paint();
      const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:88});
      const bytes=Buffer.from(data,"base64"),file=edition+"-"+label+".jpg";
      // Sample the centre portion of the composited screenshot, avoiding the desk title and bottom controls.
      const rgb=await ev(async jpg=>{const img=new Image();img.src="data:image/jpeg;base64,"+jpg;await img.decode();
        const c=document.createElement("canvas");c.width=96;c.height=64;const ctx=c.getContext("2d");
        ctx.drawImage(img,img.width*.08,img.height*.20,img.width*.84,img.height*.66,0,0,c.width,c.height);
        const pixels=ctx.getImageData(0,0,c.width,c.height).data;
        return Array.from(pixels).filter((v,i)=>i%4!==3);},data);
      await writeFile(join(folder,file),bytes);
      r.photos[label]={file,sha256:sha(bytes),rgb:deflateSync(Buffer.from(rgb)).toString("base64")};
    }
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:call(testClock)});
    // Open and expand the normal factory, including its visible controls, with the actual desktop/touch input.
    for(const [name,w,h,touch] of [["desktop",1440,900,false],["touch",390,844,true]]){
      await metrics(w,h,touch);await cdp("Page.navigate",{url:new URL(desk,root).href});
      await until(()=>evaluate("!!window.fleetVehicleCameraScene?.()?.rigs.size && !!window.squareFleetInspection && !!document.getElementById('mapSizeToggle') && !document.querySelector('[data-loadwise-intro]')").catch(()=>false),"default 3D map ready",60000);
      const toggle=await press("mapSizeToggle",touch);
      await until(()=>evaluate("mapSizeToggle.getAttribute('aria-expanded')==='true'"),"expanded entire factory");await paint();
      const model=await ev(()=>({drive:document.documentElement.dataset.driveEdition,environment:document.documentElement.dataset.factoryEnvironment??null}));
      const gap=()=>ev(()=>{const rects=[...document.querySelectorAll(".fleetCarPin")].map(e=>e.getBoundingClientRect());
        return Math.max(...rects.flatMap(a=>rects.map(b=>Math.hypot(a.x-b.x,a.y-b.y))));});
      const before=await gap();const apron=edition==="candidate"?await ev(apronFrame):null;
      await photo("map-"+name);const zoom=await press("mapZoomIn",touch);
      await until(async()=>(await gap())>before*1.12,"zoom changes real pin projection");const after=await gap();
      await press("mapZoomOut",touch);await paint();
      const restored=await gap();let pan=null;
      if(edition==="candidate"){
        await ev(()=>{window.environmentGesture=[];for(const type of ["touchstart","touchend","pointerdown","pointerup","click"])
          document.addEventListener(type,e=>{if(e.isTrusted)window.environmentGesture.push({type,ms:performance.now(),
            target:e.target.closest("[id]")?.id,button:e.target.closest("button")?.id,focus:document.activeElement?.id});},true);});
        const p=await ev(()=>{const c=document.getElementById("world"),b=c.getBoundingClientRect();
          for(const fx of [.6,.5,.7,.32])for(const fy of [.53,.62,.40,.72]){
            const x=b.left+fx*b.width,y=b.top+fy*b.height;
            if([0,1].every(i=>document.elementFromPoint(x+i*30,y+i*15)===c))return {x,y};
          }return null;});assert.ok(p,"A free drag surface on the map");
        const corner=()=>evaluate("squareInspection().world_corners[0].screen");
        const start=await corner(),push=(type,x,y,down=true)=>touch?
          cdp("Input.dispatchTouchEvent",{type,touchPoints:down?[{x,y,id:1}]:[]}):
          cdp("Input.dispatchMouseEvent",{type,x,y,button:"left",buttons:down?1:0,clickCount:1});
        await push(touch?"touchStart":"mousePressed",p.x,p.y);
        for(let i=1;i<=5;i++)await push(touch?"touchMove":"mouseMoved",p.x+i*6,p.y+i*3);
        await push(touch?"touchEnd":"mouseReleased",p.x+30,p.y+15,false);await paint();
        const end=await corner();pan={input:touch?"touch":"mouse",requested:[30,15],actual:end.map((v,i)=>v-start[i])};
        assert.ok(Math.hypot(pan.actual[0]-30,pan.actual[1]-15)<6,"Pan the registered ground with the real pointer");
        // Chrome may consume a tap in the first ~100 ms after a touch swipe without synthesizing a click.
        // Issue a single, distinct operator tap after the swipe, and save the actual trusted event timing.
        if(touch)await new Promise(resolve=>setTimeout(resolve,450));
      }
      await press("mapSizeToggle",touch);
      await until(()=>evaluate("mapSizeToggle.getAttribute('aria-expanded')==='false'"),"restored control desk",1800).catch(async e=>{
        console.error("Restore gesture",name,await evaluate("JSON.stringify(window.environmentGesture)"));throw e;});
      if(pan)pan.events=await evaluate("window.environmentGesture");
      r.map[name]={viewport:[w,h],touch,model,toggle,zoom,before,after,restored,apron,pan,order_count:await evaluate("squareFleetInspection().history.length")};
    }
    await metrics(1440,900,false);await cdp("Page.navigate",{url:new URL(pair,root).href});
    await until(()=>evaluate("document.body?.dataset.pair==='ready'").catch(()=>false),"paired factory shift",90000);
    assert.equal(await inside(()=>squareFleetInspection().time_s),0);
    await inside(ms=>opticsClock.target=1000+ms,time*1000);
    const at=t=>typeof t==="number"&&Math.abs(t-time)<1e-7;
    await until(async()=>at(await inside(()=>squareFleetInspection().time_s)),"both moving trucks at the same instant",80000);
    r.solver=await inside(()=>{
      const s=squareFleetInspection(),v=s.vehicles.filter(v=>v.kind==="forklift");
      return {time:s.time_s,rate:s.rate,orders:s.history.map(h=>({vehicle:h.vehicle,seq:h.seq,from:h.from,to:h.to})),
        trucks:v.map(a=>({id:a.id,xy:a.xy,angle:a.angle,turn:a.turn_motion,kg:a.cargo_aboard.mass_kg}))};
    });
    if(await evaluate("trackingRoom.hidden"))await press("pairTracking");
    await until(async()=>at(await evaluate("JSON.parse(trackingCanvas.dataset.cameraSample||'{}').elapsed_s")),"real tracking camera shutter");
    r.lenses.tracking=await evaluate("JSON.parse(trackingCanvas.dataset.cameraSample)");await photo("tracking");
    await press("pairCameras");
    await until(()=>evaluate(`!pairLenses.hidden && [...pairLenses.querySelectorAll('canvas')].every(c=>Math.abs((JSON.parse(c.dataset.cameraSample||'{}').elapsed_s??-99)-${time})<1e-7)`),"both real front camera shutters");
    r.lenses.fronts=await evaluate("[...pairLenses.querySelectorAll('canvas')].map(c=>JSON.parse(c.dataset.cameraSample))");await photo("fronts");
    r.openings=await inside(surveyOpenings,site.portals);
    r.environment=await inside(()=>window.fleetEnvironmentInspection?.()??null);
    await inside(()=>{opticsClock.real=true;});
    r.cadence=await ev(cameraCadence);r.errors=[...exceptions];
  });
  await verify(r);
  if(edition==="candidate")r.comparison=compare(await read(join(folder,"baseline.json")),r);
  await writeFile(join(folder,edition+".json"),JSON.stringify(r,null,2)+"\n");
  console.log("PASS",edition,r.manifest_sha256,r.cadence,r.comparison?.image_delta);
}
async function verify(r,receipt){
  assert.equal(r.schema,"loadwise-factory-environment/1");assert.equal(r.native_run,routes.run_id);
  assert.deepEqual(r.errors,[]);assert.equal(r.solver.rate,1);close(r.solver.time,time);
  assert.deepEqual(r.solver.orders.map(v=>v.seq),seq);assert.deepEqual(r.solver.trucks.map(v=>v.id),ids);
  for(const order of r.solver.orders){
    const grant=routes.cases.find(row=>row.seq===order.seq);
    assert.deepEqual([order.from,order.to,grant.decision],[grant.origin_station,grant.destination,"ADMIT"]);
  }
  assert.ok(r.solver.trucks.every(v=>v.kg===33));
  for(const [key,view] of Object.entries(r.map)){
    assert.equal(view.model.drive,"forklift-corner/1");assert.equal(view.order_count,0);assert.ok(view.after>view.before*1.12);close(view.restored,view.before,2);
    if(key==="touch")assert.ok(view.zoom.w>=40&&view.zoom.h>=40);
  }
  assert.equal(r.lenses.tracking.vehicle,ids[0]);assert.deepEqual(r.lenses.fronts.map(s=>s.vehicle),ids);
  for(const v of [r.lenses.tracking,...r.lenses.fronts]){close(v.elapsed_s,time);assert.ok(v.eye_m.every(Number.isFinite));}
  assert.deepEqual(Object.keys(r.openings),site.portals.map(p=>p.id));
  assert.ok(r.cadence.samples>=12&&r.cadence.advanced_s>=2&&r.cadence.p95_ms<270);
  for(const key of views){const p=r.photos[key];assert.equal(p.sha256,sha(await readFile(join(folder,p.file))));assert.equal(inflateSync(Buffer.from(p.rgb,"base64")).length,96*64*3);}
  if(r.edition==="baseline"){assert.equal(r.manifest_sha256,baseManifest);assert.equal(r.environment_sha256,null);assert.equal(r.environment,null);}
  else {
    assert.equal(r.environment_sha256,await environmentSource(receipt));
    assert.equal(r.environment?.version,"industrial-floor/1");
    assert.ok(Object.values(r.map).every(v=>v.model.environment===r.environment.version));
    for(const v of Object.values(r.map)){
      assert.ok(v.apron.clear_px.every(m=>m>=-1),"Entire apron should fit the operator's map viewport: "+v.apron.clear_px);
      assert.ok(Math.hypot(v.pan.actual[0]-30,v.pan.actual[1]-15)<6);
      assert.ok(v.pan.events.some(e=>e.type==="click"&&e.button==="mapSizeToggle"));
    }
  }
}
function compare(a,b){
  // Both camera surfaces update at a lower cadence than display refresh. Compare actual compositor updates
  // on the same workstation, with one display interval of median and two intervals of tail headroom.
  assert.ok(b.cadence.median_ms<=a.cadence.median_ms+18,"Median camera update regressed by more than one display interval");
  assert.ok(b.cadence.p95_ms<=a.cadence.p95_ms+35,"Tail camera update regressed by more than two display intervals");
  assert.deepEqual(b.solver,a.solver,"The environment must preserve order history, actual trajectories and actuator states at the shutter");
  for(const [old,next] of [[a.lenses.tracking,b.lenses.tracking],...a.lenses.fronts.map((v,i)=>[v,b.lenses.fronts[i]])]){
    for(const key of ["eye_m","forward","xy_m"])old[key].forEach((val,i)=>close(next[key][i],val));
  }
  const extra=[];
  for(const [portal,hits] of Object.entries(b.openings))for(const [mesh,count] of Object.entries(hits)){
    if(count>(a.openings[portal][mesh]??0))extra.push({portal,mesh,count,before:a.openings[portal][mesh]??0});
  }
  assert.deepEqual(extra,[],"New geometry intersects a surveyed opening");
  const image_delta={};
  for(const key of views){const one=inflateSync(Buffer.from(a.photos[key].rgb,"base64")),two=inflateSync(Buffer.from(b.photos[key].rgb,"base64"));
    // Both camera layouts include the live operator map below the optics. Restrict the optical comparison
    // to rows of the photograph inside the lenses (screen y=180..347 at 1440×900). Split their left/right fields.
    const regions=key==="fronts"?[["front-01",0,48,18],["front-02",48,96,18]]:
      [[key,0,96,key==="tracking"?18:64]];
    for(const [label,left,right,rows] of regions){
      let sum=0,count=0;
      for(let y=0;y<rows;y++)for(let x=left;x<right;x++){
        const i=3*(96*y+x),d=[0,1,2].map(j=>Math.abs(one[i+j]-two[i+j]));
        sum+=d[0]+d[1]+d[2];count+=Math.max(...d)>=8;
      }
      const pixels=(right-left)*rows;
      image_delta[label]={mean_abs_rgb:sum/(3*pixels),pixels_delta8:count/pixels};
      assert.ok(image_delta[label].pixels_delta8>.025,label+" must actually show a scene change");
    }
  }
  return {image_delta,additional_portal_intersections:extra,p95_change_ms:b.cadence.p95_ms-a.cadence.p95_ms};
}
if(python==="--check"){
  const bytes=await readFile(join(folder,"candidate.json"));
  const a=await read(join(folder,"baseline.json")),b=JSON.parse(bytes);
  await verify(a);await verify(b,bytes);assert.deepEqual(b.comparison,compare(a,b));console.log("PASS stored, surveyed factory environment and matched real cameras.");
}else await capture();
