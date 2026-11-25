// Verify the standalone desk against independently read controller and plant journals.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
const root=fileURLToPath(new URL("../",import.meta.url));
const [python,browser,outArg]=process.argv.slice(2);
const checking=python==="--check";
if(!checking&&(!python||!browser))throw Error("Usage: node operator_ui/check_mobile_battery.mjs <python> <chrome> [output] or --check [folder]");
const base=path.join(root,"results/endurance-v2/mobile-battery"),file=path.join(root,"submission/Mobile-Battery.html");
const alternate=checking?browser:outArg,output=alternate?path.resolve(alternate):path.join(root,"results/endurance-review/mobile-battery");
const sha=b=>createHash("sha256").update(b).digest("hex"),hash=async file=>sha(await readFile(file));
if(!checking)await mkdir(output,{recursive:true});
const proof={schema:"loadwise-mobile-battery-web/1",html_sha256:await hash(file),audit_sha256:await hash(path.join(base,"native-audit.json")),views:{},trials:{}};
const dossiers=await Promise.all(["native","native-wrong-id"].map(async key=>{
  const folder=path.join(base,key),data=await readFile(path.join(folder,"poses.json.gz"));
  const poses=JSON.parse(gunzipSync(data)),text=(await readFile(path.join(folder,"trace.csv"),"utf8")).trim().split(/\r?\n/);
  const cols=text.shift().split(","),trace=new Map(text.map(raw=>{const values=raw.split(",");return [+values[0],Object.fromEntries(cols.map((k,i)=>[k,values[i]]))];}));
  return {key,poses,trace,sha:sha(data)};
}));
function jpegSize(raw){
  assert.equal(raw.readUInt16BE(0),0xffd8);
  for(let i=2;i<raw.length-8;){
    assert.equal(raw[i++],0xff);const marker=raw[i++],len=raw.readUInt16BE(i);
    if([0xc0,0xc1,0xc2].includes(marker))return [raw.readUInt16BE(i+5),raw.readUInt16BE(i+3)];
    assert.ok(len>=2);i+=len;
  }
  throw Error("Missing JPEG frame dimensions");
}
async function saved(){
  const r=JSON.parse(await readFile(path.join(output,"browser.json"),"utf8"));
  assert.equal(r.schema,proof.schema);assert.equal(r.html_sha256,proof.html_sha256);assert.equal(r.audit_sha256,proof.audit_sha256);
  const sourceRows=row=>{const source=dossiers.find(d=>d.poses.run_id===row.run_id);assert.ok(source);
    const sample=source.poses.frames.find(f=>f.tick===row.tick),raw=source.trace.get(row.tick);
    assert.equal(source.sha,row.poses_sha256);assert.equal(sample.time_s,row.time_s);assert.equal(raw.reason,row.reason);
    assert.equal(raw.action,row.action);assert.equal(raw.old_surface,row.old_surface);assert.equal(raw.new_surface,row.new_surface);
    assert.ok(row.camera.length===3&&row.camera.every(Number.isFinite)&&row.camera_quaternion.length===4);
    return raw;};
  const sizes={"desktop.jpg":[1440,900],"phone.jpg":[390,844],"workcell-4k.jpg":[3840,2160],"pack-detail-4k.jpg":[3840,2160]};
  assert.deepEqual(Object.keys(r.views).sort(),Object.keys(sizes).sort());
  for(const [name,sz] of Object.entries(sizes)){
    const raw=await readFile(path.join(output,name)),v=r.views[name];
    assert.equal(sha(raw),v.sha256);assert.deepEqual(jpegSize(raw),sz);assert.deepEqual([v.width,v.height],sz);
    sourceRows(v);
  }
  for(const d of dossiers){const rows=r.trials[d.key];assert.equal(rows.length,7);rows.forEach(row=>{assert.equal(row.run_id,d.poses.run_id);sourceRows(row);});
    assert.equal(rows[0].tick,d.poses.frames[0].tick);assert.equal(rows.at(-1).tick,d.poses.frames.at(-1).tick);
    assert.ok(rows.some(v=>d.key==="native"?v.action==="DEPART":v.reason==="PACK_ID"));}
  assert.equal(r.views["phone.jpg"].reason,"PACK_ID");assert.equal(r.views["pack-detail-4k.jpg"].action,"INSERT");
  assert.equal(r.views["workcell-4k.jpg"].run_id,dossiers[0].poses.run_id);
  console.log("PASS offline mobile battery photographs, both recorded QNX sessions and saved browser evidence");
}
if(!checking)await withBrowser(python,browser,async({cdp,evaluate,click,info,exceptions})=>{
  proof.browser=info.product;await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  const size=async(w,h)=>{await cdp("Emulation.setDeviceMetricsOverride",{width:w,height:h,deviceScaleFactor:1,mobile:false});};
  async function load(query=""){
    await cdp("Page.navigate",{url:pathToFileURL(file).href+query});await until(()=>evaluate('document.body?.dataset.ready==="yes"'),"mobile carrier review");
    await until(()=>evaluate("window.mobileBatteryInspection().texturesReady"),"pack and concrete optics");
  }
  const paint=()=>evaluate("new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))");
  async function join(source){
    const v=await evaluate("mobileBatteryInspection()"),f=source.poses.frames.find(o=>o.tick===v.tick),r=source.trace.get(v.tick);
    assert.equal(v.run_id,source.poses.run_id);assert.equal(v.time_s,f.time_s);assert.equal(v.scope,"QNX");
    for(const [model,group] of Object.entries(f.poses))assert.deepEqual(v.binds[model],group);
    assert.equal(await evaluate('document.getElementById("approved").value'),(+r.approved_mps).toFixed(3));
    assert.equal(await evaluate('document.getElementById("position").value'),(+r.x_m).toFixed(3));
    return {run_id:v.run_id,tick:v.tick,time_s:v.time_s,action:r.action,reason:r.reason,old_surface:r.old_surface,new_surface:r.new_surface,
      mode:v.mode,camera:v.camera,camera_quaternion:v.cameraQuaternion,fov_deg:v.fov,poses_sha256:source.sha};
  }
  async function capture(filename,source,width,height){
    await paint();const identity=await join(source);
    const shot=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:95,fromSurface:true})).data,"base64");
    await writeFile(path.join(output,filename),shot);proof.views[filename]={...identity,width,height,sha256:sha(shot)};
  }
  await size(1440,900);await load();
  proof.renderer=await evaluate(`(()=>{let g=document.getElementById("machine").getContext("webgl2"),d=g.getExtension("WEBGL_debug_renderer_info");return d?g.getParameter(d.UNMASKED_RENDERER_WEBGL):g.getParameter(g.RENDERER);})()`);
  const source=dossiers[0],bad=dossiers[1];
  await capture("desktop.jpg",source,1440,900);
  for(const [idx,ds] of dossiers.entries()){
    await evaluate("document.getElementById('conditions').children["+idx+"].click()");
    const witnessed=[];
    for(const button of ["Start","Dock","Extract","Index","Insert",idx?"ID refusal":"Release","End"]){
      const done=await evaluate(`(()=>{const b=[...document.querySelectorAll('#events button')].find(b=>b.textContent===${JSON.stringify(button)});if(!b)return false;b.click();return true;})()`);
      assert.ok(done,button);witnessed.push(await join(ds));
    }
    proof.trials[ds.key]=witnessed;
  }
  assert.equal(proof.trials["native-wrong-id"].at(-1).reason,"PACK_ID");
  await evaluate("document.querySelector('[data-view=plan]').click()");
  assert.equal((await join(bad)).mode,"plan");
  await evaluate("document.querySelector('[data-view=pack]').click()");await click("play");
  await new Promise(ok=>setTimeout(ok,350));await click("play");assert.ok((await join(bad)).time_s>.12);
  await size(390,844);await load("#wrong-id");
  const firstDenied=bad.poses.frames.find(f=>bad.trace.get(f.tick).reason==="PACK_ID").tick;
  await until(()=>evaluate("mobileBatteryInspection().tick==="+firstDenied),"wrong-ID link selects refusal");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth+1"));
  await capture("phone.jpg",bad,390,844);
  await size(3840,2160);
  const contact=source.poses.frames.find(f=>source.trace.get(f.tick).action==="INSERT");
  const release=source.poses.frames.find(f=>source.trace.get(f.tick).action==="DEPART");
  const targets=[["workcell-4k.jpg","station",release.tick+340],["pack-detail-4k.jpg","pack",contact.tick+150]];
  for(const [name,view,tick] of targets){
    await load("?photo=1&view="+view+"&tick="+tick);
    await capture(name,source,3840,2160);
  }
  assert.deepEqual(exceptions,[]);
  await writeFile(path.join(output,"browser.json"),JSON.stringify(proof,null,2)+"\n");
});
await saved();
