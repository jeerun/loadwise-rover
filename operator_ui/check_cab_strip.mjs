// Capture the selected cab control as seen by the operator, without scrolling it into view.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";

const [python,chrome,stage,edition,out,ui,server] = process.argv.slice(2);
const digest = bytes => createHash("sha256").update(bytes).digest("hex");
const baseline = "52aac7e7ea26cedfb35c4c0f973cf175bb5727fd7f836009763dc2f059a0577f";
const candidate = "50cb7066194f3680c656921313d2509d3737d05695ffac7bd6d59cbc3bf39ec1";
function observe(){
  const bank=document.getElementById("fleetCameraVehicles");
  const box=bank.getBoundingClientRect();
  const key=document.querySelector("[data-camera-switch][aria-pressed=true]");
  const rect=key.getBoundingClientRect(),back=document.getElementById("fleetCameraBack").getBoundingClientRect();
  const covered=Math.max(0,Math.min(box.right,rect.right,innerWidth)-Math.max(box.left,rect.left,0));
  return {view:fleetCameras.dataset.view,subject:fleetCameras.dataset.vehicle,pressed:key.dataset.cameraSwitch,
    selected:squareFleetInspection().selected,orders:squareFleetInspection().history.map(o=>[o.order,o.vehicle,o.seq]),
    frame:JSON.parse(fleetCameraPicture.dataset.cameraSample||"null")?.vehicle,
    scroll:bank.scrollLeft,docScroll:document.scrollingElement.scrollLeft,
    fraction:covered/rect.width,visiblePx:covered,buttonWidth:rect.width,bankWidth:bank.clientWidth,
    bankScrollWidth:bank.scrollWidth,backX:back.left,backRight:back.right,focus:document.activeElement.id};
}
async function verify(r,tag,folder){
  assert.equal(r.schema,"loadwise-cab-strip/1");
  assert.ok(tag==="baseline" || tag==="candidate");
  assert.equal(r.manifest,tag==="baseline" ? baseline : candidate);
  assert.deepEqual(Object.keys(r.cases).sort(),["desktop","phone320","phone390"]);
  for(const [key,run] of Object.entries(r.cases)){
    const touch = key!=="desktop";
    for(const [id,row] of [["carrier-2",run.last],["carrier",run.first]]) {
      assert.equal(row.subject,id);assert.equal(row.pressed,id);assert.equal(row.frame,id);
      assert.equal(row.selected,id);assert.deepEqual(row.orders,[]);assert.equal(row.view,"camera");
      assert.ok(row.backX>=0 && row.backRight<=run.width && row.docScroll===0);
      if(tag==="candidate" || !touch)assert.ok(row.fraction>.99,key+" "+id+" clipped: "+row.fraction);
    }
    if(touch && tag==="baseline")assert.ok(run.last.fraction<.9,key+" did not reproduce");
    if(touch){
      assert.ok(run.wide.fraction>.99 && run.wide.scroll===0);
      if(tag==="candidate")assert.ok(run.resized.fraction>.99,key+" resize concealed the selected cab");
      assert.equal(run.browsed.scroll,0);assert.ok(run.browsed.fraction<.9);
      for(const step of [run.wide,run.resized,run.browsed]){
        assert.equal(step.subject,run.last.subject);assert.equal(step.focus,run.last.focus);
        assert.equal(step.docScroll,0);
      }
    }
    if(!touch)assert.equal(run.last.scroll,0);
    assert.equal(digest(await readFile(join(folder,run.photo.name))),run.photo.sha256);
  }
}
if(python==="--check"){
  const [a,b]=await Promise.all(["baseline","candidate"].map(k=>readFile(join(chrome,k+".json"),"utf8").then(JSON.parse)));
  await verify(a,"baseline",chrome);await verify(b,"candidate",chrome);
  assert.equal(a.browser,b.browser);
  for(const k of Object.keys(a.cases)){
    for(const n of ["first","last"])for(const f of ["view","subject","pressed","selected","orders","frame","focus"]){
      assert.deepEqual(a.cases[k][n][f],b.cases[k][n][f]);
    }
  }
  console.log("PASS selected cab visible on entry and resize, mounted camera identity and map selection preserved");process.exit(0);
}
const folder=resolve(out);await mkdir(folder,{recursive:true});
const {withBrowser,until}=await import(new URL("chromium.mjs",pathToFileURL(resolve(ui)+"/")));
const r={schema:"loadwise-cab-strip/1",cases:{}};
process.env.PYTHONDONTWRITEBYTECODE="1";
await withBrowser(python,chrome,async({origin,cdp,evaluate,info,exceptions})=>{
  r.manifest=digest(Buffer.from(await(await fetch(origin+"/manifest.json")).arrayBuffer()));r.browser=info.product;
  const wait=(expr,label)=>until(()=>evaluate(expr).catch(()=>false),label,20000);
  for(const [key,width,height,touch] of [["phone320",320,740,true],["phone390",390,844,true],["desktop",1440,900,false]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch,maxTouchPoints:5});
    await cdp("Page.navigate",{url:origin+"/submission/Fleet-Orders.html?drive=curves"});
    await wait("window.squareFleetInspection && fleetCameras.dataset.ready==='true' && !deliverySend.disabled","first page");
    await evaluate("window.switchObservation="+observe.toString());
    async function press(selector){
      const query=JSON.stringify(selector);
      const pos=await wait("(()=>{const el=document.querySelector("+query+");if(!el?.checkVisibility() || el.disabled)return false;el.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});const r=el.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;return el.contains(document.elementFromPoint(x,y))&&{x,y}})()",selector);
      if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pos]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...pos,button:"left",clickCount:1});
    }
    const run=r.cases[key]={width,height};
    for(const [label,id] of [["last","carrier-2"],["first","carrier"]]){
      await evaluate("(()=>{fleetVehicle.value="+JSON.stringify(id)+";fleetVehicle.dispatchEvent(new Event('change',{bubbles:true}));})()");
      await wait("squareFleetInspection().selected==="+JSON.stringify(id),"current map truck");
      await press(touch?"[data-touch-vehicle-camera]":"#fleetCameraBrowse");
      await wait("fleetCameraPicture.dataset.cameraStatus==='ready' && JSON.parse(fleetCameraPicture.dataset.cameraSample||'null')?.vehicle==="+JSON.stringify(id),"rendered exact mounted camera");
      run[label]=await evaluate("switchObservation()");
      console.log(key,id,run[label].visiblePx,run[label].buttonWidth,run[label].scroll);
      if(label==="last"){
        const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:88})).data,"base64");
        const file=key+"-"+edition+".jpg";await writeFile(join(folder,file),b);run.photo={name:file,sha256:digest(b)};
        if(touch){
          async function resize(w){
            await cdp("Emulation.setDeviceMetricsOverride",{width:w,height,deviceScaleFactor:1,mobile:true});
            await wait("innerWidth==="+w,"resized viewport");
            await evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))");
            return evaluate("switchObservation()");
          }
          run.wide=await resize(680);
          run.resized=await resize(width);
          // Browsing other choices is separate from selecting a camera. Repainting a moving
          // lens must not continually pull the strip back to the currently viewed vehicle.
          await evaluate("fleetCameraVehicles.scrollTo({left:0,behavior:'instant'});new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))");
          run.browsed=await evaluate("switchObservation()");
        }
      }
      await press("#fleetCameraBack");
      await wait("fleetCameras.dataset.view==='map'","back to map");
    }
  }
  assert.deepEqual(exceptions,[]);
},["--stage",resolve(stage)],resolve(server));
await writeFile(join(folder,edition+".json"),JSON.stringify(r,null,2)+"\n");
await verify(r,edition,folder);
