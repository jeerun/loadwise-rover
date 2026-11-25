// Check real pointer and keyboard selection against the independent nearest-visible face receipt.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const root=fileURLToPath(new URL("../",import.meta.url)),args=process.argv.slice(2);
const page="submission/Shipping-Rack-Camera.html",folder="results/endurance-review/factory-square/shipping-stock-optics";
const localFile=p=>path.join(root,p),sha=b=>createHash("sha256").update(b).digest("hex"),read=p=>readFile(localFile(p));
const html=await read(page),source=JSON.parse(html.toString().match(/<script id="data" type="application\/json">([^<]+)<\/script>/)[1]);
const picks=JSON.parse(await read(folder+"/picks.json")),camera=JSON.parse(await read(folder+"/camera.json"));
const available=picks.items.filter(v=>v.visible),unavailable=picks.items.filter(v=>!v.visible).map(v=>v.id);
const byId=new Map(available.map(v=>[v.id,v])),view=source.views[0],ids=view.spots.map(v=>v.id);
assert.deepEqual(ids,[...byId.keys()].sort());assert.equal(view.sha256,sha(await read(folder+"/rack.jpg")));
const requested=available.find(v=>v.id==="F-N1-L3-B3")||available.toSorted((a,b)=>b.verified_pixels-a.verified_pixels)[0];
const sourcePhoto=source.views[0].image,passive=args[0]?.startsWith("--check"),remote=args[0]==="--check-public"||/^https:\/\//.test(args[2]||"");
const target=args[2]||pathToFileURL(localFile(page)).href;
const output=path.resolve(args[3]||localFile("results/endurance-review/factory-square/rack-camera/"+(remote?"online":"browser")));
const proof={schema:"loadwise-rack-photo-browser/1",page,source:remote?target:page,page_sha256:sha(html),
  camera_sha256:sha(await read(folder+"/camera.json")),pick_sha256:sha(await read(folder+"/picks.json")),image_sha256:view.sha256,
  visible_count:available.length,unavailable_ids:unavailable,dimensions:camera.views.rack.dimensions,views:{},images:{}};
function inPolygon(x,y,p){
  let within=false;for(let i=0,j=p.length-1;i<p.length;j=i++){
    const [a,b]=p[i],[c,d]=p[j];if((b>y)!==(d>y)&&x<(c-a)*(y-b)/(d-b)+a)within=!within;
  }return within;
}
function clearPoint(){
  for(const y of [.08,.85,.92,.3,.51])for(const x of [.15,.8,.50,.1,.3,.96]){
    const p=[Math.floor(x*view.w),Math.floor(y*view.h)];
    if(available.every(r=>!inPolygon(...p,r.pick_polygon_px)))return p;
  }throw Error("No clear control pixel");
}
const blank=clearPoint(),point=view.spots.find(r=>r.id===requested.id).point;
const beamSlot="F-N1-L1-B4",beamPixel=[1697.5,1740.5];
assert.ok(view.spots.find(s=>s.id===beamSlot).beam_hit.length>0);
assert.ok(inPolygon(...point,requested.pick_polygon_px));
async function verify(){
  const r=JSON.parse(await readFile(path.join(output,"browser.json")));
  for(const k of ["schema","page","page_sha256","camera_sha256","pick_sha256","image_sha256","dimensions","visible_count","unavailable_ids"])assert.deepEqual(r[k],proof[k]);
  if(remote){assert.match(r.source,/^https:\/\/.+\/submission\/Shipping-Rack-Camera\.html$/);assert.equal(r.application_html_sha256,r.page_sha256);assert.equal(r.served_image_sha256,proof.image_sha256);}
  for(const [w,mobile] of [[1440,false],[390,true]]){
    const v=r.views[w];assert.equal(v.mobile,mobile);assert.equal(v.blank_cleared,true);assert.deepEqual(v.blank_pixel,blank);
    assert.equal(v.mouse_or_touch_pick,requested.id);assert.deepEqual(v.pick_pixel,point);assert.equal(v.keyboard_pick,ids[0]);
    assert.equal(v.cleared_after_selection,true);
    assert.deepEqual(v.beam,{slot:beamSlot,pixel:beamPixel,truck:"Shipping-Forklift.html?carton="+beamSlot});
    assert.ok(Math.abs(v.source_pixels_per_device_pixel-1)<.001);assert.equal(v.overflow,0);assert.equal(v.pristine,true);
    assert.equal(v.fleet.id,requested.id);assert.equal(v.fleet.lens,"carton");assert.equal(v.fleet.submitted,0);assert.equal(v.fleet.queued,0);
    assert.equal(v.fleet.source,"link");assert.ok(v.trusted_event_count>=3);
  }
  for(const k of ["desktop.jpg","selected.jpg","phone.jpg"])assert.equal(r.images[k],sha(await readFile(path.join(output,k))));
}
if(passive){await verify();console.log("PASS registered rack camera browser evidence");process.exit(0);}
assert.ok(args[0]&&args[1],"PYTHON CHROME [URL] [OUT]; --check or --check-public");await mkdir(output,{recursive:true});
await withBrowser(args[0],args[1],async({cdp,evaluate,exceptions,info})=>{
  proof.browser=info.product;
  if(remote){
    const response=await fetch(new URL(sourcePhoto,target));assert.equal(response.status,200);
    proof.served_image_sha256=sha(Buffer.from(await response.arrayBuffer()));assert.equal(proof.served_image_sha256,view.sha256);
  }
  for(const [w,h,dpr,mobile] of [[1440,900,1,false],[390,844,2,true]]){
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Emulation.setDeviceMetricsOverride",{width:w,height:h,deviceScaleFactor:dpr,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});await cdp("Page.navigate",{url:target});
    await until(()=>evaluate("document.getElementById('photo')?.naturalWidth===3840"),"recorded rack photo");
    if(remote&&!mobile)Object.assign(proof,await evaluate("("+publicSquareIdentity.toString()+")()"));
    await evaluate("window.trustedInputs=[];for(const type of ['click','pointerup','keydown'])document.addEventListener(type,e=>{if(e.isTrusted)trustedInputs.push([type,e.pointerType||''])},true)");
    const state={mobile,pristine:await evaluate("detail.hidden&&!document.querySelector('.selectedOuter').getAttribute('d')&&stock.value===''")};
    const options=await evaluate("[...stock.options].slice(1).map(x=>x.value)");assert.deepEqual(options,ids);
    async function shot(name){const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90,fromSurface:true})).data,"base64");await writeFile(path.join(output,name),b);proof.images[name]=sha(b);}
    async function tap(p){
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[p]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...p});
    }
    async function button(id){
      const p=await evaluate("(()=>{const e=document.getElementById("+JSON.stringify(id)+");e.scrollIntoView({block:'center',behavior:'instant'});const b=e.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;return e.contains(document.elementFromPoint(x,y))?{x,y}:false;})()");
      assert.ok(p,id);await tap(p);
    }
    async function photoPoint(p){
      const hit=await evaluate("(()=>{viewport.scrollIntoView({block:'center',behavior:'instant'});const r=targets.getBoundingClientRect();return {x:r.x+"+p[0]+"*r.width/"+view.w+",y:r.y+"+p[1]+"*r.height/"+view.h+"}})()");
      await tap(hit);
    }
    if(!mobile)await shot("desktop.jpg");
    await photoPoint(blank);state.blank_pixel=blank;state.blank_cleared=await evaluate("stock.value===''&&detail.hidden");
    await photoPoint(beamPixel);await until(()=>evaluate("stock.value==="+JSON.stringify(beamSlot)),"original orange shelf label");
    state.beam={slot:await evaluate("stock.value"),pixel:beamPixel,truck:await evaluate("openTruck.getAttribute('href')")};
    await photoPoint(point);await until(()=>evaluate("stock.value==="+JSON.stringify(requested.id)),"depth-verified face tap");
    state.mouse_or_touch_pick=await evaluate("stock.value");state.pick_pixel=point;assert.equal(await evaluate("openFleet.getAttribute('href')"),"Fleet-Dispatch.html?section=F&carton="+requested.id);
    const shown=await evaluate("({id:heading.textContent,base:base.textContent,rack:rack.textContent,level:tier.textContent,bay:bay.textContent})");
    const slot=camera.slots.find(s=>s.id===requested.id),match=requested.id.match(/^F-(N\d+)-L(\d+)-B(\d+)$/);
    assert.deepEqual(shown,{id:requested.id,base:slot.bottom_m.toFixed(3)+" m",rack:match[1],level:match[2],bay:match[3]});
    if(mobile)await evaluate("scrollTo(0,0)");await shot(mobile?"phone.jpg":"selected.jpg");
    await button("pixels");state.source_pixels_per_device_pixel=await evaluate("photo.naturalWidth/(stage.getBoundingClientRect().width*devicePixelRatio)");
    await button("fit");await photoPoint(blank);
    await until(()=>evaluate("stock.value===''&&detail.hidden&&!testedWorkcell.hidden"),"empty shelf pixel clears prior carton");
    state.cleared_after_selection=true;await evaluate("stock.focus()");
    for(const [key,num] of [["Home",36],["ArrowDown",40]]){
      for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key,code:key,windowsVirtualKeyCode:num});
    }
    state.keyboard_pick=await evaluate("stock.value");await photoPoint(point);
    await until(()=>evaluate("stock.value==="+JSON.stringify(requested.id)),"selected carton restored");
    state.overflow=await evaluate("Math.max(0,document.documentElement.scrollWidth-innerWidth)");
    state.trusted_event_count=await evaluate("trustedInputs.length");await button("openFleet");
    await until(()=>evaluate("window.squareFleetInspection?.().stock?.source==='link'"),"real fleet detail page");
    state.fleet=await evaluate("(()=>{const s=squareFleetInspection();return {id:s.stock.selected,lens:s.stock.lens,source:s.stock.source,submitted:s.history.length,queued:s.stock.requests.length}})()");
    proof.views[w]=state;
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(output,"browser.json"),JSON.stringify(proof,null,2)+"\n");await verify();
console.log("PASS 4K rack photograph, real blank/visible touch and mouse hits, keyboard, one-to-one zoom, fleet sample "+requested.id);
