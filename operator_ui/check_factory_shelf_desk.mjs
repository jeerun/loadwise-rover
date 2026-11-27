// Enter through the operating map, place an address-specific request and verify its real download.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,rmdir,unlink,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,entry,output]=process.argv.slice(2);
const file=entry?.startsWith("file:") ? fileURLToPath(entry) : resolve("submission/Fleet-Orders.html");
const url=entry||pathToFileURL(file).href;
const check=["--check","--check-public"].includes(python),remote=python==="--check-public"||/^https:/.test(url);
const out=resolve(output||"results/endurance-review/factory-square/shelf-directory/"+(remote?"online":"offline"));
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const brief={schema:"loadwise-factory-shelf-ui/1",application_sha256:sha(await readFile(file)),views:{}};
async function verify(proof){
  assert.equal(proof.schema,brief.schema);assert.equal(proof.application_sha256,brief.application_sha256);assert.deepEqual(proof.exceptions,[]);
  if(remote){assert.equal(proof.served.manifest,brief.application_sha256);assert.equal(proof.served.offline,brief.application_sha256);}
  for(const [name,width,height] of [["desktop",1440,900],["phone",390,844]]){
    const v=proof.views[name];assert.deepEqual([v.width,v.height,v.addresses],[width,height,163]);assert.ok(v.overflow<=1);
    assert.equal(v.requests.length,1);const request=v.requests[0];
    assert.deepEqual([request.from,request.to,request.gross_mass_kg,request.dispatch_authority,request.status],
      ["D-D02-L3-B4","A-R03-L3-B2",null,null,"engineering review"]);
    assert.deepEqual([request.pickup_m[2],request.destination_m[2]],[1.57,1.729]);
    assert.equal(v.inventory_move.state,"received");assert.equal(v.inventory_move.pickup_after,"Empty");
    assert.equal(v.inventory_move.destination_after,"Occupied");assert.match(v.inventory_move.label,/LOT\/D-D02-L3-B4/);
    assert.deepEqual(v.job,{from:"F-N2-L3-B5",to:"F-STAND-1",mass_kg:16,scope:"browser workcell"});
    for(const xy of [v.marker.orbit,v.marker.plan])assert.ok(xy.length===2&&xy.every(s=>Number.isFinite(parseFloat(s))));
    assert.equal(sha(await readFile(join(out,name+"-shelf-transfer.jpg"))),v.screenshot_sha256);
  }
}
if(check){await verify(JSON.parse(await readFile(join(out,"browser.json"),"utf8")));console.log("PASS registered shelf transfer browser receipt");process.exit(0);}
assert.ok(python&&chrome,"PYTHON CHROME [URL] [OUTPUT]");await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
  brief.browser=info.product;
  for(const [view,width,height] of [["desktop",1440,900],["phone",390,844]]){
    const mobile=view==="phone", part=brief.views[view]={width,height};
    const downloads=await mkdtemp(join(tmpdir(),"loadwise-shelf-request-"));
    await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:downloads});
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});
    await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
    await cdp("Page.navigate",{url:"about:blank"});await until(()=>evaluate("location.href==='about:blank'"),"clean shift");
    await cdp("Page.navigate",{url});
    await until(()=>evaluate("!!document.getElementById('factoryControlButton')"),"factory map",45000);
    if(/^https?:/.test(url)&&!brief.served){
      brief.served=await evaluate(`(async()=>{const [m,h]=await Promise.all([
        fetch(new URL('../manifest.json',location.href),{cache:'reload'}).then(r=>r.json()),
        fetch(location.href,{cache:'reload'}).then(r=>r.text())]);
        return {location:location.href,manifest:m.fleet_orders_application_sha256,offline:h.match(/data-offline-sha256="([0-9a-f]{64})"/)?.[1]};})()`);
      assert.equal(brief.served.manifest,brief.application_sha256);assert.equal(brief.served.offline,brief.application_sha256);
    }
    const field=id=>evaluate(`document.getElementById(${JSON.stringify(id)}).value`);
    const text=id=>evaluate(`document.getElementById(${JSON.stringify(id)}).textContent`);
    async function tap(css){
      const pt=await evaluate(`(async()=>{const el=document.querySelector(${JSON.stringify(css)});if(!el||el.disabled||!el.clientWidth)return null;
        el.scrollIntoView({block:'center',behavior:'instant'});await new Promise(requestAnimationFrame);const r=el.getBoundingClientRect();
        const x=r.x+r.width/2,y=r.y+r.height/2;return el.contains(document.elementFromPoint(x,y))?{x,y}:null;})()`);
      assert.ok(pt,"Touchable "+css);
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pt]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...pt,clickCount:1,button:"left"});
    }
    async function select(id,value){
      const v=String(value);
      assert.ok(await evaluate(`(()=>{const s=document.getElementById(${JSON.stringify(id)});s.value=${JSON.stringify(v)};
        s.dispatchEvent(new Event('change',{bubbles:true}));return s.value===${JSON.stringify(v)};})()`),id+" option "+v);
    }
    async function choose(zone,bank,level,id){
      await select("shelfZone",zone);await select("shelfRack",bank);await select("shelfLevel",level);
      await tap('[data-shelf-bay="'+id+'"]');
    }
    const launch=async()=>{await tap("#factoryControlButton");await tap("#deliveryShelfDirectory");};
    await launch();
    const all=await evaluate(`(()=>{const cells=new Set(),get=id=>document.getElementById(id);
      const options=id=>[...get(id).options].map(o=>o.value),choose=(id,val)=>{get(id).value=val;get(id).dispatchEvent(new Event('change',{bubbles:true}));};
      for(const zone of options('shelfZone')){choose('shelfZone',zone);for(const rack of options('shelfRack')){choose('shelfRack',rack);
        for(const level of options('shelfLevel')){choose('shelfLevel',level);for(const b of document.querySelectorAll('[data-shelf-bay]')){
          if(b.disabled||!b.clientWidth||!b.getAttribute('aria-label').includes(b.dataset.shelfBay))throw Error('Unreachable bay');cells.add(b.dataset.shelfBay);}}}}
      return [...cells];})()`);
    part.addresses=all.length;assert.equal(part.addresses,163);
    await tap("#shelfFrom");await choose("D","D02",3,"D-D02-L3-B4");
    await tap("#shelfTo");await choose("E","E03",3,"E-E03-L3-B3");
    assert.match(await text("shelfReason"),/occupied/i);assert.equal(await evaluate("document.getElementById('shelfIssue').disabled"),true);
    await choose("A","R03",3,"A-R03-L3-B2");await tap("#shelfIssue");
    assert.match(await text("shelfReason"),/saved for review/i);assert.match(await text("shelfRequests"),/D-D02-L3-B4 → A-R03-L3-B2/);
    part.requests=await evaluate("factoryWorkcells.inspection().shelf_requests");assert.equal(part.requests.length,1);
    assert.equal(part.requests[0].status,"engineering review");assert.equal(part.requests[0].gross_mass_kg,null);
    await tap("#shelfDownload");
    const doc=await until(async()=>{try{return JSON.parse(await readFile(join(downloads,"factory-shelf-requests.json"),"utf8"));}catch{return null;}},"real shelf request download");
    await unlink(join(downloads,"factory-shelf-requests.json"));await rmdir(downloads);
    assert.deepEqual(doc.requests,part.requests);assert.equal(doc.schema,"loadwise-factory-shelf-requests/1");
    await evaluate("document.getElementById('factoryShelfDesk').scrollTo(0,0)");
    part.overflow=await evaluate("(()=>{const d=document.getElementById('factoryShelfDesk');return d.scrollWidth-d.clientWidth;})()");assert.ok(part.overflow<=1);
    const image=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");
    await writeFile(join(out,view+"-shelf-transfer.jpg"),image);part.screenshot_sha256=sha(image);
    await tap("#shelfLocate");
    await until(()=>evaluate("document.getElementById('factoryShelfPin')?.offsetWidth>0"),"selected A bay marker");
    assert.equal(await text("factoryShelfPin"),"A-R03-L3-B2");assert.equal(await field("fleetSection"),"A");
    const pinPoint=()=>evaluate("(()=>{const pin=document.getElementById('factoryShelfPin');return pin.hidden?null:[pin.style.left,pin.style.top];})()");
    part.marker={orbit:await pinPoint()};await tap('[data-mode="plan"]');
    await until(()=>evaluate("squareFleetInspection().mode==='plan'"),"plan projection");
    part.marker.plan=await until(pinPoint,"same bay in 2D plan");
    await tap('#factoryShelfPin');assert.equal(await text("shelfTo"),"Deliver toA-R03-L3-B2");
    await tap('[data-remove-plan="1"]');assert.equal(await evaluate("factoryWorkcells.inspection().shelf_requests.length"),0);
    await tap("#shelfMove");assert.match(await text("shelfMoves"),/D-D02-L3-B4 → A-R03-L3-B2 · reserved/);
    assert.equal(await evaluate("document.getElementById('shelfMove').disabled"),true);
    await tap('[data-stock-action="pickup"]');assert.match(await text("shelfMoves"),/in transit/);
    await tap('[data-stock-action="place"]');assert.match(await text("shelfMoves"),/D-D02-L3-B4 → A-R03-L3-B2 · received/);
    const movement=await text("shelfMoves");
    part.inventory_move={label:movement,state:movement.split(" · ").at(-1),
      destination_after:await evaluate("document.querySelector('[data-shelf-bay=\"A-R03-L3-B2\"]').dataset.occupancy")};
    assert.equal(part.inventory_move.destination_after,"Occupied");
    await tap("#shelfFrom");part.inventory_move.pickup_after=await evaluate("document.querySelector('[data-shelf-bay=\"D-D02-L3-B4\"]').dataset.occupancy");
    assert.equal(part.inventory_move.pickup_after,"Empty");
    await tap("#shelfTo");
    await choose("A","INTAKE",2,"A-INTAKE-L2-B1");await tap("#shelfSpecial");
    assert.equal(await field("deliveryLoad"),"parts-case");assert.equal(await field("deliveryTo"),"storage-raised");
    const deep=new URL(url);deep.searchParams.set("shelf","F-N2-L3-B5");await cdp("Page.navigate",{url:deep.href});
    await until(()=>evaluate("document.querySelector('#factoryShelfDesk[open] #shelfFrom strong')?.textContent==='F-N2-L3-B5'"),"upper bay direct link",45000);
    await tap("#shelfTo");await choose("F","STANDS",1,"F-STAND-1");await tap("#shelfIssue");
    part.job=await evaluate("(()=>{const j=squareFleetInspection().rack_workcell.active;return j&&{from:j.from,to:j.to,mass_kg:j.mass_kg,scope:j.scope};})()");
    assert.deepEqual(part.job,{from:"F-N2-L3-B5",to:"F-STAND-1",mass_kg:16,scope:"browser workcell"});
    assert.equal(await evaluate("factoryWorkcells.inspection().shelf_requests.length"),0);
  }
  assert.deepEqual(exceptions,[]);brief.exceptions=exceptions;
});
assert.equal(sha(await readFile(file)),brief.application_sha256,"Application changed during visit");
await verify(brief);
await writeFile(join(out,"browser.json"),JSON.stringify(brief,null,2)+"\n");
console.log("PASS floor entry, all 163 addresses, occupied hold, real plan export, prepared upper intake and selected F pickup on desktop/phone viewport");
