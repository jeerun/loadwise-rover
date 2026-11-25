// A map operator can replay a selected pallet without resetting the five queued routes.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));
const [python,chrome,target,dest]=process.argv.slice(2);
const inputsOnly=target==="--map-inputs";
const remote=python==="--check-public"||/^https:\/\//.test(target||"");
const output=dest||path.join(root,"results/endurance-review/pallet-rack",remote?"fleet-online":"fleet-browser");
const sha=b=>createHash("sha256").update(b).digest("hex");
const file=name=>readFile(path.join(root,name));
const page="submission/Pallet-Fleet.html",raw="results/endurance-v2/shipping-pallet-matrix/";
const fleet=await file("submission/Fleet-Dispatch.html"),active=await file(page);
const rack=inputsOnly?null:await file("submission/Pallet-Rack.html");
const html=active.toString("utf8");
const match=html.match(/<script id="palletFleetEdition" data-fleet-sha256="([a-f0-9]{64})">[\s\S]*?<\/script>\n(?=<\/body>)/);
assert.ok(match);assert.equal(match[1],sha(fleet));assert.deepEqual(Buffer.from(html.replace(match[0],"")),fleet);
const proof={schema:"loadwise-pallet-fleet-visit/1",page_sha256:sha(active),fleet_source_sha256:sha(fleet),
  rack_page_sha256:rack&&sha(rack),views:{},images:{}};
const url=target&&!inputsOnly?target:pathToFileURL(path.join(root,page)).href;
const specs=[["desktop",1440,900,false,"F-N1-L3-B3"],["phone",390,844,true,"F-N1-L1-B4"]];
function orders(s){return s.history.map(h=>[h.order,h.vehicle,h.run_id,h.seq,h.decision]);}
function queue(s){return s.stock.requests.map(q=>[q.id,q.carton_id,q.vehicle,q.pickup_confirmed]);}
async function validate(r){
  for(const k of ["schema","page_sha256","fleet_source_sha256","rack_page_sha256"])assert.equal(r[k],proof[k],k);
  if(remote)assert.equal(r.application_html_sha256,proof.page_sha256);
  for(const [name,w,h,mobile,slot] of specs){
    const v=r.views[name],trial=JSON.parse(await file(raw+slot+"/trial.json"));
    assert.deepEqual([v.width,v.height,v.touch_emulated,v.slot,v.run,v.world],
      [w,h,mobile,slot,trial.run_id,trial.world_sha256]);
    assert.equal(v.pick_method,mobile?"plan":"mesh");
    assert.equal(v.orders_before.length,5);assert.deepEqual(v.orders_before,v.orders_after);
    assert.equal(new Set(v.orders_before.map(x=>x[1])).size,5);
    assert.deepEqual(v.queue_before,v.queue_after);assert.deepEqual(v.queue_before[0].slice(1),[slot,"carrier",false]);
    assert.ok(v.map_time_after_s>v.map_time_inside_s&&v.map_time_inside_s>=v.map_time_before_s);
    assert.equal(v.retained_document,true);assert.equal(v.returned_focus,true);assert.equal(v.dialog_within_viewport,true);
    assert.ok(v.moving_before>=2);
    for(const kind of ["map","pickup"]){
      const n=name+"-"+kind+".jpg";assert.equal(r.images[n],sha(await readFile(path.join(output,n))));
    }
  }
}
if(python?.startsWith("--check")){
  await validate(JSON.parse(await readFile(path.join(output,"browser.json"))));
  console.log("PASS recorded desktop and touch fleet-to-pallet visits");process.exit(0);
}
assert.ok(python&&chrome,"PYTHON CHROME [URL] [OUT] | --check | --check-public");
await mkdir(output,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  proof.browser=info.product;
  const snap=()=>evaluate("window.squareFleetInspection()");
  for(const [name,width,height,mobile,slot] of specs){
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});
    const openURL=new URL(url);openURL.searchParams.set("section","F");
    await cdp("Page.navigate",{url:openURL.href});
    await until(()=>evaluate("window.squareFleetInspection?.().active&&!!document.querySelector('#palletWorkcell')"),"five-vehicle F map");
    if(remote){
      const {frameTree:{frame}}=await cdp("Page.getResourceTree");
      const resource=await cdp("Page.getResourceContent",{frameId:frame.id,url:frame.url});
      const identity=await publicSquareIdentity(Buffer.from(resource.content,resource.base64Encoded?"base64":"utf8"));
      assert.equal(identity.application_html_sha256,proof.page_sha256);
      if(!mobile)Object.assign(proof,identity);
    }
    const press=async xy=>{
      if(mobile){
        await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});
        await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      }else for(const type of ["mousePressed","mouseReleased"])
        await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...xy});
    };
    const tap=async selector=>{
      const p=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});
        e.scrollIntoView({block:"center",behavior:"instant"});const r=e.getBoundingClientRect();
        const x=r.left+r.width*.5,y=r.top+r.height*.5;return !e.disabled&&e.contains(document.elementFromPoint(x,y))?{x,y}:null})()`);
      assert.ok(p,"Unreachable control "+selector);await press(p);
    };
    async function image(kind){
      const key=name+"-"+kind+".jpg";
      const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:92,fromSurface:true})).data,"base64");
      await writeFile(path.join(output,key),b);proof.images[key]=sha(b);
    }
    const origin=await evaluate("performance.timeOrigin");
    await tap("#fleetStockZoom");
    if(mobile)await tap('[data-mode="plan"]');
    const p=await evaluate(`(()=>{const map=document.getElementById("map");map.scrollIntoView({block:"center",behavior:"instant"});
      const row=window.squareFleetInspection().stock.items.find(s=>s.id===${JSON.stringify(slot)});
      const r=map.getBoundingClientRect(),x=r.left+row.screen_xy[0],y=r.top+row.screen_xy[1];
      return document.elementFromPoint(x,y)?.matches("canvas")?{x,y}:null})()`);
    assert.ok(p,"Source carton not under map cursor "+slot);await press(p);
    await until(()=>evaluate("document.getElementById('palletWorkcell').dataset.slot==="+JSON.stringify(slot)),"registered map pick");
    await tap("#fleetStockPick");await tap("#fleetShift");
    const before=await until(async()=>{
      const s=await snap();return s.history.length===5&&s.vehicles.filter(v=>v.state==="Moving").length>=2?s:null;
    },"two moving vehicles and five queued route admissions");
    if(inputsOnly){
      assert.equal(before.stock.selected,slot);assert.equal(before.stock.requests[0].carton_id,slot);
      assert.equal(before.stock.source,mobile?"plan":"mesh");
      console.log(name,slot,before.stock.source,orders(before).length,"active orders");
      continue;
    }
    await evaluate("document.getElementById('palletWorkcell').scrollIntoView({block:'center',behavior:'instant'})");
    await image("map");await tap("#palletWorkcell");
    const lens=await until(()=>evaluate(`(()=>{const d=document.getElementById("palletWorkcellDialog");
      return d.open&&d.dataset.ready==="true"?{...d.dataset}:null})()`),"registered native workcell "+slot);
    assert.equal(lens.slot,slot);
    const dims=await evaluate(`(()=>{const r=document.getElementById("palletWorkcellDialog").getBoundingClientRect();
      return r.left>=-1&&r.top>=-1&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1})()`);
    const inside=await snap();
    await image("pickup");
    // The modal's own button is reachable by a real pointer; Escape is also a normal desktop exit.
    if(mobile)await tap("#palletClose");
    else{
      await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
      await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
    }
    await until(()=>evaluate("!document.getElementById('palletWorkcellDialog').open"),"return to operating fleet");
    const after=await until(async()=>{const s=await snap();return s.time_s>inside.time_s?s:null;},"same fleet clock advancing");
    proof.views[name]={width,height,touch_emulated:mobile,slot,run:lens.run,world:lens.world,pick_method:before.stock.source,
      moving_before:before.vehicles.filter(v=>v.state==="Moving").length,orders_before:orders(before),orders_after:orders(after),
      queue_before:queue(before),queue_after:queue(after),map_time_before_s:before.time_s,map_time_inside_s:inside.time_s,map_time_after_s:after.time_s,
      retained_document:origin===await evaluate("performance.timeOrigin"),dialog_within_viewport:dims,
      returned_focus:await evaluate("document.activeElement.id==='palletWorkcell'")};
    console.log(name,slot,lens.run,"five orders retained");
  }
  assert.deepEqual(exceptions,[]);
});
if(!inputsOnly){
  await validate(proof);await writeFile(path.join(output,"browser.json"),JSON.stringify(proof,null,2)+"\n");
}
