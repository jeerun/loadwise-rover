// Read the same two archived command journals through the offline or HTTPS operator page.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const [python,chrome,url,externalDir]=process.argv.slice(2);
const remote=python==="--check-public"||Boolean(url?.startsWith("https://"));
const checked=python==="--check"||python==="--check-public";
const page=resolve("submission/Twin-Lifts.html"),raw=resolve("results/endurance-v2/twin-forklift");
const root=resolve("results/endurance-review/factory-square");
const out=externalDir||join(root,remote?"online/twin-lifts":"twin-lifts");
const file=join(out,"browser.json"),sha=b=>createHash("sha256").update(b).digest("hex");
const camera=JSON.parse(await readFile(join(root,"twin-optics/camera.json")));
const reports={};const journals={};const traces={};
for(const key of ["native","native-offset"]){
  const dir=join(raw,key);
  reports[key]=JSON.parse(await readFile(join(dir,"trial.json")));
  journals[key]=JSON.parse(gunzipSync(await readFile(join(dir,"wire.json.gz"))));
  const [header,...rows]=(await readFile(join(dir,"trace.csv"),"utf8")).trim().split(/\r?\n/);
  const cols=header.split(",");traces[key]=rows.map(row=>Object.fromEntries(row.split(",").map((v,i)=>[cols[i],v])));
}
const record={schema:"loadwise-twin-lifts-browser/1",page_sha256:sha(await readFile(page)),
  source:remote?url:"submission/Twin-Lifts.html",views:{},images:{}};
function verifySample(key,s){
  const wire=journals[key][s.index],trace=traces[key][s.index];
  assert.equal(reports[key].run_id,s.run_id);assert.equal(wire.seq,s.sample.seq);
  assert.equal(wire.command,s.sample.reply);assert.equal(s.sample.time_s,Number(trace.time_s));
  for(const k of ["a","b"]){
    const v=s.sample[k];
    assert.equal(v.reason,trace[k+"_reason"]);
    for(const field of ["bottom_m","force_n","q_m","target_m"])assert.equal(v[field],Number(trace[k+"_"+field]));
    assert.equal(s.display[k+"Height"],(v.bottom_m*1000).toFixed(1)+" mm");
    assert.equal(s.display[k+"Reason"],v.reason);assert.equal(s.display[k+"Force"],v.force_n.toFixed(1)+" N");
  }
}
async function verify(r){
  assert.equal(r.schema,record.schema);assert.equal(r.page_sha256,record.page_sha256);
  if(remote){assert.equal(r.application_html_sha256,record.page_sha256);assert.match(r.source,/^https:/);}
  for(const [label,w] of [["desktop",1440],["phone",390]]){
    const v=r.views[label];assert.equal(v.width,w);assert.ok(v.fits&&v.played&&v.trusted);
    for(const k of Object.keys(journals)){verifySample(k,v[k]);assert.ok(v[k].sample.a.bottom_m>.40);}
    assert.deepEqual(v.optics,{size:[1440,810],sha256:camera.web_view.sha256,seq:camera.seq});
    assert.equal(v.separate_bay_photo_hidden,true);
    assert.ok(v.native.sample.b.bottom_m>.26&&v["native-offset"].sample.b.bottom_m<.003);
    assert.equal(v["native-offset"].sample.b.reason,"OFFSET_HOLD");
    const b=await readFile(join(out,label+".jpg"));assert.equal(sha(b),r.images[label+".jpg"]);
  }
}
if(checked){await verify(JSON.parse(await readFile(file)));console.log("PASS chart and native mast commands from two recorded worlds");process.exit(0);}
assert.ok(python&&chrome,"PYTHON CHROME [URL] [OUT], --check or --check-public");await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
 record.browser=info.product;
 for(const [label,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
  await cdp("Page.navigate",{url:"about:blank"});await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
  await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});await cdp("Page.navigate",{url:url||pathToFileURL(page).href});
  await until(()=>evaluate("!!window.twinLiftInspection"),"registered lift chart");
  if(!mobile&&remote)Object.assign(record,await evaluate("("+publicSquareIdentity.toString()+")()"));
  await evaluate("window.liftClicks=[];document.addEventListener('click',e=>{if(e.isTrusted)liftClicks.push(e.target.id);},true)");
  const snap=()=>evaluate(`({...twinLiftInspection(),display:Object.fromEntries([...document.querySelectorAll('.reading')].flatMap((el,i)=>{let k=i?'b':'a',d=el.querySelectorAll('dd');return [[k+'Height',el.querySelector('.height').textContent],[k+'Force',d[1].textContent],[k+'Reason',d[2].textContent]];}))})`);
  async function tap(id){
    const xy=await evaluate(`(()=>{const el=document.getElementById(${JSON.stringify(id)});el.scrollIntoView({block:'center',behavior:'instant'});const b=el.getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2;return el.contains(document.elementFromPoint(x,y))?{x,y}:null})()`);
    assert.ok(xy,id);
    if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
    else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...xy});
  }
  const view={width,height};
  async function captureView(){
    await evaluate("scrollTo(0,0)");
    const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:89})).data,"base64");
    await writeFile(join(out,label+".jpg"),b);record.images[label+".jpg"]=sha(b);
  }
  await tap("rise");await tap("inspectPhoto");view.native=await snap();verifySample("native",view.native);
  view.optics=await evaluate(`(async()=>{let img=document.getElementById('workcellPhoto');await img.decode();
    const hash=await crypto.subtle.digest('SHA-256',await (await fetch(img.src)).arrayBuffer());
    return {size:[img.naturalWidth,img.naturalHeight],sha256:Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,'0')).join(''),seq:twinLiftInspection().sample.seq};})()`);
  if(!mobile)await captureView();
  await tap("play");await until(async()=>(await snap()).index>view.native.index,"advance the recording");await tap("play");view.played=!(await snap()).playing;
  await evaluate("document.getElementById('trial').focus()");
  for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"End",code:"End",windowsVirtualKeyCode:35});
  await until(()=>evaluate("twinLiftInspection().trial==='native-offset'"),"displaced trial");
  await tap("top");view["native-offset"]=await snap();verifySample("native-offset",view["native-offset"]);
  view.separate_bay_photo_hidden=await evaluate("document.getElementById('shutter').hidden");
  view.trusted=await evaluate("liftClicks.includes('play')&&liftClicks.includes('top')");
  view.fits=await evaluate("document.documentElement.scrollWidth<=innerWidth+1");record.views[label]=view;
  if(mobile)await captureView();
 }
 assert.deepEqual(exceptions,[]);
});
await verify(record);await writeFile(file,JSON.stringify(record,null,2)+"\n");console.log("PASS simultaneous native lift and independent bay refusal at desktop and touch widths");
