// Film the shipped fleet desk through actual pointer and keyboard inputs.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {spawnSync} from "node:child_process";
import {setTimeout as delay} from "node:timers/promises";
import {withBrowser,until} from "./chromium.mjs";

const [python,chrome,ffmpeg,workArg="build/dispatch-film-screen",only]=process.argv.slice(2);
assert.ok(python&&chrome&&ffmpeg,"PYTHON CHROME FFMPEG [WORK]");
const work=resolve(workArg),page=resolve(only==="workcell"?"submission/Pallet-Fleet.html":"submission/Fleet-Dispatch.html");
const archive=resolve("results/endurance-review/factory-square/dispatch-film-screen");
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const proof={schema:"loadwise-dispatch-film-screen/1",page:"submission/"+page.split(/[\\/]/).at(-1),
  page_sha256:sha(await readFile(page)),size:[1920,1080],actions:[],takes:{}};
await mkdir(work,{recursive:true});
await mkdir(archive,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  proof.browser=info.product;
  await cdp("Emulation.setDeviceMetricsOverride",{width:1536,height:864,deviceScaleFactor:1.25,mobile:false});
  const url=pathToFileURL(page);
  if(only==="workcell")url.search="?section=F&carton=F-N2-L3-B5";
  await cdp("Page.navigate",{url:url.href});
  const state=()=>evaluate("squareFleetInspection()");
  await until(()=>evaluate("window.squareFleetInspection?.().active"),"fleet map");
  const click=async selector=>{
    const xy=await evaluate(`(()=>{const el=document.querySelector(${JSON.stringify(selector)});
      if(!el||el.disabled)return null; el.scrollIntoView({block:'nearest',behavior:'instant'});
      let r=el.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
      return el.contains(document.elementFromPoint(x,y))?{x,y}:null;})()`);
    assert.ok(xy,"Unavailable control "+selector);
    for(const type of ["mouseMoved","mousePressed","mouseReleased"])
      await cdp("Input.dispatchMouseEvent",{type,button:type==="mouseMoved"?"none":"left",clickCount:1,...xy});
    proof.actions.push({selector,sim_s:(await state()).time_s});
  };
  async function capture(name,seconds,events=[]){
    const dir=join(work,name);
    await mkdir(dir,{recursive:true});
    const shots=[],start=performance.now();
    let fired=0;
    while((performance.now()-start)/1000<seconds||shots.length===0){
      const t=(performance.now()-start)/1000;
      if(fired<events.length&&t>=events[fired][0])await events[fired++][1]();
      const jpg=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90,fromSurface:true});
      const stamp=(performance.now()-start)/1000;
      const file="frame-"+String(shots.length).padStart(5,"0")+".jpg";
      await writeFile(join(dir,file),Buffer.from(jpg.data,"base64"));
      shots.push({file,stamp});
      await delay(Math.max(0,82-(performance.now()-start-1000*t)));
    }
    assert.equal(fired,events.length);
    const durations=shots.map((s,i)=>i+1<shots.length?shots[i+1].stamp-s.stamp:1/12);
    const lines=["ffconcat version 1.0"];
    shots.forEach((s,i)=>lines.push("file '"+s.file+"'","duration "+durations[i].toFixed(6)));
    lines.push("file '"+shots.at(-1).file+"'");
    await writeFile(join(dir,"frames.ffconcat"),lines.join("\n")+"\n");
    const out=join(archive,name+".mp4");
    const encode=spawnSync(ffmpeg,["-y","-v","error","-f","concat","-safe","1","-i",join(dir,"frames.ffconcat"),
      "-vf","fps=25","-an","-c:v","libx264","-preset","veryfast","-crf","17","-threads","4","-pix_fmt","yuv420p",
      "-movflags","+faststart",out],{stdio:"inherit",windowsHide:true});
    assert.equal(encode.status,0);
    const s=await state();
    proof.takes[name]={file:name+".mp4",sha256:sha(await readFile(out)),captured:shots.length,
      represented_s:durations.reduce((a,b)=>a+b,0),history:s.history,arrivals:s.arrivals,clock:s.time_s};
    console.log(name,shots.length,s.history.length,flushLabel(s));
  }
  function flushLabel(s){return s.vehicles.map(v=>v.id+"="+v.state).join(" ");}
  if(only==="workcell"){
    await until(()=>evaluate("document.querySelector('#palletWorkcell')&&!document.getElementById('palletWorkcell').disabled"),"selected slot on map");
    await click("#fleetStockPick");
    await click("#fleetShift");
    const address=(await state()).stock.selected;
    const orders=s=>s.history.map(h=>[h.order,h.vehicle,h.run_id,h.seq]);
    const before=await state();
    assert.equal(before.history.length,5);
    const native=JSON.parse(await readFile(resolve("results/endurance-v2/shipping-pallet-matrix",address,"trial.json"),"utf8"));
    await capture("workcell",10,[[1,()=>click("#palletWorkcell")],[6,async()=>{
      const identity=await until(()=>evaluate(`(()=>{const d=document.querySelector('#palletWorkcellDialog');
        return d.open&&d.dataset.ready==='true'&&{address:d.dataset.slot,run:d.dataset.run};})()`),"registered workcell opened");
      assert.equal(identity.address,address);
      assert.equal(identity.run,native.run_id);
      proof.workcell=identity;
      proof.workcell.page="submission/Pallet-Rack.html";
      proof.workcell.page_sha256=sha(await readFile(resolve(proof.workcell.page)));
    }],[8,()=>click("#palletClose")]]);
    assert.ok(!await evaluate("document.getElementById('palletWorkcellDialog').open"));
    const after=await state();
    assert.equal(after.stock.selected,"F-N2-L3-B5");
    assert.deepEqual(orders(after),orders(before));
    assert.ok(after.time_s>before.time_s);
    proof.workcell.retained_orders=orders(after);
    proof.workcell.clock_s=[before.time_s,after.time_s];
    assert.equal(exceptions.length,0);
    return;
  }
  if(only==="stock"){
    async function choose(id,value){
      const pos=await evaluate(`(()=>{let el=document.getElementById(${JSON.stringify(id)});el.scrollIntoView({block:'nearest'});el.focus();return [...el.options].findIndex(o=>o.value===${JSON.stringify(value)});})()`);
      assert.ok(pos>=0);
      const key=async(key,code)=>{for(const type of ["keyDown","keyUp"])
        await cdp("Input.dispatchKeyEvent",{type,key,code:key,windowsVirtualKeyCode:code});};
      await key("Home",36);
      for(let i=0;i<pos;i++)await key("ArrowDown",40);
      assert.equal(await evaluate(`document.getElementById(${JSON.stringify(id)}).value`),value);
      proof.actions.push({field:id,value,sim_s:(await state()).time_s});
    }
    await capture("stock",12,[[1,()=>choose("fleetSection","F")],[3,()=>click("#fleetStockZoom")],
      [5.5,()=>choose("fleetStockRack","f_rack_n2")],[6.8,()=>choose("fleetStockTier","3")],
      [8.4,()=>choose("fleetStockItem","F-N2-L3-B5")]]);
    assert.equal((await state()).stock.selected,"F-N2-L3-B5");
    assert.equal(exceptions.length,0);
    return;
  }
  await capture("dispatch",12,[[1.15,()=>click("#fleetShift")]]);
  assert.equal((await state()).history.length,5);
  await capture("plan",7,[[.7,()=>click('[data-mode="plan"]')],[4,()=>click('[data-mode="orbit"]')]]);
  await evaluate("document.getElementById('fleetRate').focus()");
  for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"End",code:"End",windowsVirtualKeyCode:35});
  await until(()=>evaluate("!!document.querySelector('[data-next-order]')"),"arrival");
  await capture("next",8,[[1,()=>click("#fleetEditMapOrder")],[4.2,()=>click("#fleetAssign")]]);
  assert.equal((await state()).history.length,6);
  await click("#fleetReset");
  await capture("twins",9,[[.75,()=>click("#fleetTwinLift")]]);
  assert.ok((await state()).history.length>=2);
  assert.equal(exceptions.length,0);
});
await writeFile(join(archive,only==="stock"?"stock.json":only==="workcell"?"workcell.json":"screen.json"),JSON.stringify(proof,null,2)+"\n");
