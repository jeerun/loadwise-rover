// node operator_ui/check_lens_ready.mjs chromium|webkit http://localhost:PORT/ build/lens
// Exercise the shipped code on a fresh context, then the isolated driver's exceptional paths.
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {runInNewContext} from "node:vm";

async function driverPaths() {
  const source=await readFile(new URL("./static/fleet_focus_lens.js",import.meta.url),"utf8");
  const prepare=source.slice(0,source.indexOf("const frameFleetLensShadow ="));
  const document=new EventTarget(), timers=new Map();
  let wakes=0, jobs=[], seq=0;
  document.addEventListener("loadwise:lens-ready",()=>wakes++);
  const start=runInNewContext(prepare+"\nprepareFleetLens",{
    document, Event,
    setTimeout(f,ms){assert.equal(ms,5000);timers.set(++seq,f);return seq;},
    clearTimeout(id){timers.delete(id);}
  });
  const renderer={
    domElement:new EventTarget(),
    extensions:{has:()=>false},
    compileAsync(){return new Promise((resolve,reject)=>jobs.push({resolve,reject}));}
  };
  const scene={world:{}}, lens={layers:{mask:1}};
  const canvas={closest:id=>id==="#fleetCameras",dataset:{cameraSample:"previous frame"}};
  const draw=()=>start(scene,renderer,lens,canvas);
  assert.equal(draw(),false);
  renderer.extensions.has=key=>key==="KHR_parallel_shader_compile";
  assert.equal(start(scene,renderer,lens,{closest:()=>null}),false);
  assert.equal(jobs.length,0);
  assert.equal(draw(),true);
  assert.deepEqual(canvas.dataset,{cameraStatus:"preparing"});
  assert.equal(draw(),true);
  lens.layers.mask=2;
  assert.equal(draw(),true);
  assert.equal(jobs.length,1,"Do not enqueue parallel compiles for a switch");
  renderer.domElement.dispatchEvent(new Event("webglcontextlost"));
  assert.equal(draw(),true);
  jobs[0].resolve();await Promise.resolve();
  assert.equal(wakes,0,"Lost context cannot trigger a frame");
  assert.equal(draw(),true);
  jobs[1].resolve();await Promise.resolve();
  assert.equal(wakes,1);
  assert.equal(draw(),false);
  lens.layers.mask=1;
  assert.equal(draw(),true);
  jobs[2].reject(new Error("compile rejected"));await Promise.resolve();
  assert.equal(draw(),false,"A rejected compile falls back to drawing");
  lens.layers.mask=4;assert.equal(draw(),true);
  const alarm=timers.get(seq);alarm();
  assert.equal(draw(),false);
  jobs[3].resolve();await Promise.resolve();
  assert.equal(wakes,3,"Late driver completion cannot wake twice");
  renderer.compileAsync=()=>{throw Error("unsupported");};
  lens.layers.mask=8;
  assert.equal(draw(),false);
  assert.equal(wakes,4);
  assert.equal(timers.size,0);

  // The linear glass pass must restore its target and exposure before it
  // yields, including a driver exception, a lost context or a switch.
  const previousTarget={}, queued=[], passes=[];
  let disposed=0;
  const T={NoToneMapping:0,WebGLRenderTarget:class {
    constructor(w,h){assert.deepEqual([w,h],[1,1]);}
    dispose(){disposed++;}
  }};
  const gpu={
    domElement:new EventTarget(),extensions:renderer.extensions,toneMapping:4,target:previousTarget,
    getRenderTarget(){return this.target;},
    setRenderTarget(t){this.target=t;},
    compileAsync(world,camera){
      assert.equal(world,scene.world);
      passes.push([this.target===previousTarget,this.toneMapping,camera.layers.mask]);
      return new Promise((resolve,reject)=>queued.push({resolve,reject}));
    }
  };
  const prepareView=()=>{
    const pending=start({world:scene.world,T},gpu,lens,canvas);
    assert.equal(gpu.target,previousTarget);
    assert.equal(gpu.toneMapping,4);
    return pending;
  };
  lens.layers.mask=1;
  assert.equal(prepareView(),true);
  assert.equal(disposed,1);
  assert.equal(prepareView(),true);
  lens.layers.mask=1|(1<<28);
  assert.equal(prepareView(),true);
  assert.deepEqual(passes,[[false,0,1]]);
  queued[0].resolve();await Promise.resolve();
  assert.equal(prepareView(),true);
  assert.deepEqual(passes[1],[true,4,lens.layers.mask]);
  queued[1].resolve();await Promise.resolve();
  assert.equal(prepareView(),false);
  lens.layers.mask=1;
  assert.equal(prepareView(),true);
  assert.deepEqual(passes[2],[true,4,1]);
  queued[2].resolve();await Promise.resolve();
  assert.equal(prepareView(),false);
  assert.equal(disposed,1);
  gpu.domElement.dispatchEvent(new Event("webglcontextlost"));
  assert.equal(prepareView(),true);
  assert.equal(disposed,2);
  timers.get(seq)();
  assert.equal(prepareView(),false,"Timed out glass pass must allow normal rendering");
  const wakeCount=wakes;
  queued[3].resolve();await Promise.resolve();
  assert.equal(wakes,wakeCount);
  gpu.domElement.dispatchEvent(new Event("webglcontextlost"));
  gpu.compileAsync=()=>{throw Error("driver failed");};
  assert.equal(prepareView(),false);
  assert.equal(disposed,3);
  assert.equal(timers.size,0);

  const api={},ctx={window:api,navigator:{hardwareConcurrency:8},devicePixelRatio:1,matchMedia:()=>({matches:true})};
  runInNewContext(source.slice(source.indexOf("window.renderFleetView =")),ctx);
  const rect={width:1066,height:689},screen={dataset:{cameraStatus:"ready"}};
  let clock=50;
  const size=(dt=16)=>api.fleetLensScale(rect,screen,true,clock+=dt);
  assert.equal(size(),1.5);
  ctx.navigator.hardwareConcurrency=4;
  assert.equal(size(),1,"Scale cap on a smaller CPU");
  ctx.navigator.hardwareConcurrency=8;
  assert.equal(api.fleetLensScale({width:3840,height:2160},screen,true,clock+=16),.5);
  for(let i=0;i<80;i++)assert.equal(size(16),1.5);
  for(let i=0;i<80;i++)assert.equal(size(700),1.5,"Discard long gaps");
  for(let i=0;i<32;i++)size(43);
  for(let i=0;i<100;i++)assert.equal(size(),1,"Slow device must not oscillate");
  // Force a failed draw after the light change and verify all public values.
  const color=(value)=>({value,clone(){return color(this.value);},copy(c){this.value=c.value;},setHex(v){this.value=v;}});
  const key={isDirectionalLight:true,castShadow:true,intensity:2.8,color:color(1)};
  const sky={isHemisphereLight:true,intensity:.68,color:color(2),groundColor:color(3)};
  const sceneMap={userData:{},children:[key,sky],environmentIntensity:.52};
  const gl={toneMappingExposure:.9,render(){throw Error("abort draw");}};
  const values=()=>JSON.stringify([gl,sceneMap]);
  const base=values();
  api.fleetEnvironmentInspection=()=>({});
  gl.render=()=>{assert.notEqual(values(),base);throw Error("abort draw");};
  assert.throws(()=>api.renderFleetView(gl,sceneMap,{isOrthographicCamera:true}),/abort draw/);
  assert.equal(values(),base);
  assert.throws(()=>api.renderFleetView(gl,sceneMap,{},canvas),/abort draw/);
  assert.equal(values(),base);
  sceneMap.userData.pairedFinishes=true;
  gl.render=()=>assert.equal(gl.toneMappingExposure,.9);
  api.renderFleetView(gl,sceneMap,{isOrthographicCamera:true});
}
await driverPaths();

const [engine,base,out]=process.argv.slice(2);
assert.ok(["chromium","webkit"].includes(engine)&&base.endsWith("/")&&out);
const browser=await createRequire(import.meta.url)("playwright")[engine].launch(
  engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
const report={engine,version:browser.version(),errors:[]};
try {
  const page=await browser.newPage({viewport:{width:1366,height:800}});
  page.on("pageerror",error=>report.errors.push(error.message));
  await page.goto(base,{waitUntil:"commit"});
  await page.waitForFunction(()=>window.fleetVehicleCameraScene?.()?.actors?.size &&
    document.querySelector("#fleetCameras[data-ready=true]")&&document.querySelector("#deliverySend:enabled"));
  await page.evaluate(()=>document.fonts.ready);
  report.mapFrames=[];
  for (const [width,height] of [[1080,760],[1280,720],[1366,768],[1440,900],[1366,800]]) {
    await page.setViewportSize({width,height});
    const fit=await page.evaluate(async()=>{
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())));
      const box=id=>document.querySelector(id).getBoundingClientRect();
      const map=box("#world"),tools=box(".fleetTools"),mast=box(".fleetMast"),desk=box("#deliveryDesk");
      const covered=["#dispatchShift","#dispatchPair","#deliveryRelay","#dispatchOpen","#deliverySend",
        "#fleetSection","#deliveryRackMap","#deliveryCartons","#fleetCameraBrowse"].filter(id=>{
          const {x,y,width,height}=box(id);
          return !document.querySelector(id).contains(document.elementFromPoint(x+width/2,y+height/2));
        });
      return {width:innerWidth,height:innerHeight,top:map.top,bottom:map.bottom,fine:matchMedia("(pointer:fine)").matches,
        mapHeight:document.querySelector("#world").clientHeight,overflow:document.documentElement.scrollWidth-innerWidth,covered,
        gap:desk.left-mast.right,overlap:Math.max(mast.bottom,desk.bottom)-tools.top};
    });
    report.mapFrames.push(fit);
    assert.equal(fit.overflow,0,"The factory controls should fit the desktop");
    if (fit.fine) {
      assert.ok(fit.gap>0&&fit.overlap<=0,JSON.stringify(fit));
      assert.ok(fit.mapHeight>=height-273&&fit.bottom<=height,JSON.stringify(fit));
      assert.deepEqual(fit.covered,[],"Covered desktop controls");
    }
  }
  await page.evaluate(()=>{
    const frame=document.getElementById("fleetCameraPicture");
    window.switchEvents=[];
    function check(){
      const state=frame.dataset;
      const fallback=frame.nextElementSibling.textContent;
      const sample=state.cameraSample&&JSON.parse(state.cameraSample);
      const hidden=getComputedStyle(frame).visibility==="hidden";
      const item={status:state.cameraStatus,id:state.cameraVehicle,vehicle:sample?.vehicle||null,fallback,hidden};
      if(JSON.stringify(item)!==JSON.stringify(window.switchEvents.at(-1)))window.switchEvents.push(item);
    }
    new MutationObserver(check).observe(frame,{attributes:true,attributeFilter:["data-camera-status","data-camera-vehicle"]});
  });
  const camera=page.locator("#fleetCameraBrowse");
  const back=page.locator("#fleetCameraBack");
  const dock=page.locator("#fleetCameras");
  await camera.click();
  const first=await dock.getAttribute("data-vehicle");
  const other=page.locator('[data-camera-switch]:not([aria-pressed="true"])').first();
  const id=await other.getAttribute("data-camera-switch");
  assert.ok(first&&id&&first!==id);
  await other.click();
  await back.click();
  assert.equal(await dock.getAttribute("data-view"),"map");
  await camera.click();
  const view=page.locator('[data-camera-switch="'+id+'"]');
  await view.click();
  await page.waitForFunction(id=>{
    const p=document.getElementById("fleetCameraPicture");
    return p.dataset.cameraStatus==="ready" && JSON.parse(p.dataset.cameraSample).vehicle===id;
  },id,{timeout:20000});
  report.visits=await page.evaluate(()=>window.switchEvents);
  for (const e of report.visits) {
    assert.notEqual(e.status,"unavailable");
    if(e.status==="preparing"){
      assert.equal(e.vehicle,null);
      assert.equal(e.hidden,true);
      assert.equal(e.fallback,"Opening camera…");
    }
    if(e.status==="ready"){
      assert.equal(e.id,e.vehicle);
      assert.equal(e.hidden,false);
    }
  }
  assert.ok(report.visits.some(e=>e.status==="ready"&&e.vehicle===id));
  await page.keyboard.press("Escape");
  assert.equal(await dock.getAttribute("data-view"),"map");
  assert.deepEqual(report.errors,[]);
  await mkdir(out,{recursive:true});
  await writeFile(join(out,"lens-ready.json"),JSON.stringify(report,null,2)+"\n");
  console.log("PASS",engine,first,"→",id,"→ map, context loss, rejection, timeout and layer switches");
} finally {
  await browser.close();
}
