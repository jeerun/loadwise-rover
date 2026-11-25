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
  const waitState=(fn,msg)=>until(async()=>{const p=await state();return fn(p)?p:false;},msg,90000);
  const capture=async n=>{const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});const b=Buffer.from(data,"base64");
    saved[n+"_sha256"]=hash(b);await writeFile(join(dir,n+".jpg"),b);};
  const size=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
  await size(1440,900,false);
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
  assert.equal(+(await state()).x,39.6);await capture("desktop");
  if(await evaluate("document.querySelector('#pilotCamera').textContent==='Front view'")){
    await click("pilotCamera");await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");await capture("front");
    await click("pilotCamera");await click("pilotCamera");
  }
  await key("KeyW",true);await waitState(p=>+p.x>44.5,"cross the shipping shutter");
  // Approach the marked point at low speed to brake inside the dock tolerance.
  await key("KeyW",false);await waitState(p=>+p.x>45.6||+p.speed<.1,"approach shipping");
  if(+(await state()).x<45.98){await key("KeyW",true);await waitState(p=>+p.x>=45.98,"align with bay");await key("KeyW",false);}
  await key("Space",true);saved.arrival=await waitState(p=>p.complete==="true","park the carrier at Shipping F");await key("Space",false);
  await evaluate("document.querySelector('#pilotDestination').value='dispatch'; document.querySelector('#pilotDestination').dispatchEvent(new Event('change'))");
  await key("KeyW",true);saved.returnTrip=await waitState(p=>+p.x<45.9,"depart back to Dispatch");await key("KeyW",false);
  await click("resetPilot");await key("KeyA",true);await key("KeyW",true);saved.boundary=await waitState(p=>p.blocked==="true","stop at the aisle boundary");await key("KeyA",false);await key("KeyW",false);
  await click("resetPilot");saved.reset=await state();assert.equal(+saved.reset.speed,0);assert.equal(+saved.reset.x,46.3);
  await click("leavePilot");assert.ok(await evaluate("!document.querySelector('#pilot').open && document.querySelector('#map #world')!==null"));
  await size(390,844,true);await cdp("Emulation.setTouchEmulationEnabled",{enabled:true});
  await click("takeControl");await evaluate("document.querySelector('#pilotDestination').value='shipping'; document.querySelector('#pilotDestination').dispatchEvent(new Event('change'))");
  const touchPoint=await evaluate("(()=>{const r=document.querySelector('[data-drive=forward]').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()");
  await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[touchPoint]});saved.touch=await waitState(p=>+p.x>39.93,"phone touch acceleration");
  await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});await waitState(p=>+p.speed===0,"release pedal");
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
