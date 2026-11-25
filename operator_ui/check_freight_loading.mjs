// Independent browser check of 50 Hz world poses, solver contact masks and recorded native permits.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {gunzipSync} from "node:zlib";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL,fileURLToPath} from "node:url";
import {withBrowser,until} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const args=process.argv.slice(2),checking=args[0]?.startsWith("--check");
const page=resolve("submission/Freight-Loading.html"),source=resolve("results/endurance-v2/freight-berth");
const remote=args[0]==="--check-public"||(!checking&&args[2]?.startsWith("https://"));
const folder=resolve("results/endurance-review/factory-square"),out=args[3]?resolve(args[3]):join(folder,remote?"online/loading":"loading");
const url=args[2]?(/^(file|https?):/.test(args[2])?new URL(args[2]):pathToFileURL(resolve(args[2]))):pathToFileURL(page);
const digest=b=>createHash("sha256").update(b).digest("hex"),json=async p=>JSON.parse(await readFile(p));
const pageSha=digest(await readFile(!checking&&url.protocol==="file:"?fileURLToPath(url):page));
const keys=["native","native-offset"],journals={},studies={};
for(const key of keys){
  const dir=join(source,key),native=await json(join(dir,"native.json")),trial=await json(join(dir,"trial.json"));
  const poses=await readFile(join(dir,"poses.json.gz")),wire=await readFile(join(dir,"wire.jsonl.gz")),csv=await readFile(join(dir,"trace.csv"));
  const rows=csv.toString().trim().split(/\r?\n/),columns=rows.shift().split(",");
  const trace=new Map(rows.map(line=>{const a=line.split(","),r=Object.fromEntries(columns.map((k,i)=>[k,a[i]]));return [Number(r.seq),r];}));
  const frames=JSON.parse(gunzipSync(poses)).frames;
  const decisions=new Map(gunzipSync(wire).toString().trim().split(/\r?\n/).map(line=>{const v=JSON.parse(line);return [v.seq,v];}));
  const identity={run_id:trial.run_id,poses_sha256:digest(poses),wire_sha256:digest(wire),trace_sha256:digest(csv),
    world_sha256:digest(await readFile(join(dir,"world.sdf"))),native_sha256:digest(await readFile(join(dir,"native.json"))),elf_sha256:native.guest_elf_sha256};
  assert.equal(native.run_id,identity.run_id);assert.equal(native.world_sha256,identity.world_sha256);
  assert.equal(native.mode,"QNX");assert.equal(native.wire_sha256,identity.wire_sha256);assert.equal(native.guest_identity.release,"8.0.0");assert.equal(native.build.elf_sha256,identity.elf_sha256);
  assert.equal(trial.gross_pallet_mass_kg,120);assert.equal(decisions.size,native.samples);
  studies[key]=identity;journals[key]={frames,trace,decisions};
}
const near=(a,b,eps=1e-7)=>assert.ok(Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<eps,`${a} != ${b}`);
const equalPose=(a,b)=>{assert.equal(a.length,b.length);b.forEach((v,i)=>near(a[i],v));};
function checkState(q,key){
  const {frames,trace,decisions}=journals[key],f=frames[q.frame_index],packet=decisions.get(f.tick),row=trace.get(f.tick);
  assert.equal(q.run_id,studies[key].run_id);assert.equal(q.time_s,f.time_s);assert.equal(Number(row.time_s),q.time_s);
  assert.equal(packet.applied.action,q.action);assert.equal(packet.applied.reason,q.reason);assert.equal(q.reason,row.reason);
  assert.equal(q.lift_contacts,Number(row.lift_contacts));assert.equal(q.train_contacts,Number(row.train_contacts));equalPose(q.pallet_xyz,f.poses.freight[0].slice(0,3));
  if(q.view==="studio"){
    assert.ok(q.mesh.visible);assert.equal(q.mesh.tick,f.tick);assert.equal(q.mesh.source_pallets,1);
    assert.equal(q.mesh.nominal_parked_hardware,key==="native");
    for(const [model,poses] of Object.entries(f.poses)){
      assert.equal(q.mesh.poses[model].length,poses.length);
      poses.forEach((p,i)=>equalPose(q.mesh.poses[model][i],p));
    }
    near(q.mesh.physical_deck_top_m,f.poses.lift[1][2]+.05);
    near(q.mesh.physical_receiver_top_m,f.poses.train[0][2]+.065);
  }
}
function checkView(v){
  assert.ok(v.inputs_trusted&&v.fits&&v.played);
  for(const [key,q] of Object.entries(v.states))checkState(q,key==="offset"?"native-offset":"native");
  const {ground,aligned,received,terminal,offset,section}=v.states;
  for(const q of [ground,aligned,received,terminal,offset])assert.equal(q.view,"studio");
  assert.equal(section.view,"section");assert.equal(ground.frame_index,0);assert.equal(ground.lift_contacts,7);
  assert.ok(Math.abs(ground.pallet_xyz[2])<.003);assert.equal(aligned.action,"FEED");assert.ok(Math.abs(aligned.mesh.physical_deck_top_m-2.88)<.005);
  assert.equal(received.train_contacts,7);assert.equal(received.action,"RETRACT");
  assert.equal(terminal.action,"COMPLETE");assert.equal(terminal.train_contacts,7);assert.ok(terminal.mesh.physical_deck_top_m<.011);
  assert.ok(terminal.pallet_xyz[0]-ground.pallet_xyz[0]>1.47);assert.ok(Math.abs(terminal.pallet_xyz[2]-2.88)<.003);
  assert.equal(offset.action,"HOLD");assert.equal(offset.reason,"UNDOCKED");assert.ok(offset.lift_contacts===7&&offset.train_contacts===0);
  assert.ok(v.unavailable_events);
}
async function verify(r){
  assert.equal(r.schema,"loadwise-freight-loading-browser/1");assert.equal(r.page_sha256,pageSha);assert.deepEqual(r.studies,studies);
  if(remote){assert.ok(r.source.startsWith("https://"));assert.equal(r.application_html_sha256,pageSha);assert.match(r.served_page_sha256,/^[a-f0-9]{64}$/);}
  for(const [name,w] of [["desktop",1440],["phone",390]]){assert.equal(r.views[name].width,w);checkView(r.views[name]);}
  for(const file of ["ground.jpg","transfer.jpg","phone.jpg"]){const bytes=await readFile(join(out,file));assert.equal(bytes.readUInt16BE(),0xffd8);assert.equal(digest(bytes),r.images[file]);}
}
if(checking){await verify(await json(join(out,"browser.json")));console.log("PASS actual floor, lifted/received pallet, empty table return and displaced native hold.");process.exit(0);}
assert.ok(args[0]&&args[1],"PYTHON CHROME [file-or-URL] [out] / --check / --check-public");
await mkdir(out,{recursive:true});const report={schema:"loadwise-freight-loading-browser/1",page_sha256:pageSha,studies,images:{},views:{},
  source:url.protocol==="file:"?"submission/Freight-Loading.html":url.href};
await withBrowser(args[0],args[1],async({cdp,evaluate,exceptions,logs,info})=>{
  report.browser=info.product;await cdp("Log.enable");
  for(const [name,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
    const v={width,height,states:{}};
    await cdp("Page.navigate",{url:"about:blank"});await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});await cdp("Page.navigate",{url:url.href});
    await until(()=>evaluate("!!window.freightLoadingInspection?.().run_id"),"recorded berth");
    await evaluate("window.loadingClicks=new Set();document.addEventListener('click',e=>{if(e.isTrusted&&e.target.id)loadingClicks.add(e.target.id)},true)");
    const snap=()=>evaluate("freightLoadingInspection()");
    const tap=async id=>{
      const xy=await evaluate(`(()=>{const e=document.getElementById(${JSON.stringify(id)});e.scrollIntoView({block:'center',behavior:'instant'});const p=e.getBoundingClientRect(),x=p.left+p.width/2,y=p.top+p.height/2;return !e.disabled&&e.contains(document.elementFromPoint(x,y))?{x,y}:null})()`);
      assert.ok(xy,"Inaccessible "+id);
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...xy});
    };
    const shot=async file=>{
      await evaluate("document.querySelector('.figure').scrollIntoView({block:'center',behavior:'instant'})");
      const img=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91,fromSurface:true})).data,"base64");
      await writeFile(join(out,file),img);report.images[file]=digest(img);
    };
    await tap("studio");await until(()=>evaluate("freightLoadingInspection().view==='studio'"),"real WebGL");
    await tap("ground");v.states.ground=await snap();if(!mobile)await shot("ground.jpg");
    await tap("play");await until(()=>evaluate("freightLoadingInspection().frame_index>2"),"recorded clock advanced");await tap("play");v.played=(await snap()).frame_index>2;
    await tap("aligned");v.states.aligned=await snap();
    await tap("received");v.states.received=await snap();await shot(mobile?"phone.jpg":"transfer.jpg");
    await tap("section");v.states.section=await snap();assert.equal(v.states.section.frame_index,v.states.received.frame_index);
    await tap("studio");
    const end=async()=>{await evaluate("document.getElementById('scrub').focus()");for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"End",code:"End",windowsVirtualKeyCode:35});};
    await end();v.states.terminal=await snap();
    await evaluate("const t=document.getElementById('trial');t.value='native-offset';t.dispatchEvent(new Event('change',{bubbles:true}))");
    await until(()=>evaluate("freightLoadingInspection().run_id!=="+JSON.stringify(studies.native.run_id)),"displaced receiver loaded");
    await end();v.states.offset=await snap();
    v.unavailable_events=await evaluate("document.getElementById('aligned').disabled&&document.getElementById('received').disabled");
    v.inputs_trusted=await evaluate("['ground','aligned','received','play','studio','section'].every(k=>loadingClicks.has(k))");
    v.fits=await evaluate("document.documentElement.scrollWidth<=innerWidth+1");
    checkView(v);report.views[name]=v;
    if(remote&&!mobile)Object.assign(report,await evaluate("("+publicSquareIdentity.toString()+")()"));
  }
  assert.deepEqual(exceptions,[]);assert.ok(!logs.some(m=>m.level==="error"&&/shader|webgl/i.test(m.text)));
});
await verify(report);await writeFile(join(out,"browser.json"),JSON.stringify(report,null,2)+"\n");console.log("PASS floor to train QNX, five independent pose roots and positive/offset browser controls",pageSha);
