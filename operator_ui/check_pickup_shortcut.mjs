// Exercise the in-map shortcut and compare its WebGL objects with independent Gazebo data.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {gunzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, stage, out, live] = process.argv.slice(2);
assert.ok(out, "Usage: <python> <chrome> <stage> <output directory> [public root URL]");
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const read = file => readFile(join(stage, file));
const manifest = await read("manifest.json");
// The offline walker checks the standalone pages. Verify the guide's online
// steps against visible controls in the map and its same-origin dialog here.
const guide = await readFile(new URL("../docs/JUDGES.md",import.meta.url),"utf8");
const section = guide.split(/^## /m).find(s=>s.startsWith("Web pickup comparison"));
assert.ok(section,"The judge guide needs a Web pickup comparison section");
const expectedLabels = [...section.matchAll(/\*\*(.+?)\*\*/g)].flatMap(m=>m[1].split(" → "));
assert.ok(expectedLabels.length>0,"No named controls in the web pickup comparison");
const bytes = await read("submission/pickup-poses.bin");
const data = gunzipSync(bytes), split = data.indexOf(10);
const meta = JSON.parse(data.subarray(0, split));
const evidence = {schema:"loadwise-map-pickup/1", source:live || "local HTTP", manifest_sha256:sha(manifest),
  motion_sha256:sha(bytes), motion_bytes:bytes.length, runs:[], views:{}, transforms:0, max_distance_m:0, max_angle_rad:0};
assert.equal(meta.version, 1);
assert.equal(meta.scale, 4000);
assert.equal(meta.period, .01);
assert.equal(meta.count, 2500);
assert.deepEqual(meta.runs.map(r=>r.key), ["aligned","offset"]);
const cases = new Map();
const links = meta.links.flatMap(([model,names]) => names.map((name,i)=>[model+"/"+name,model,i]));
assert.equal(links.length, 24);
function comparePose(raw, drawn) {
  const diffs = raw.slice(0,3).map((value,i) => Math.abs(value-drawn[i]));
  assert.ok(Math.max(...diffs) <= .00012500001, "A coordinate left its quarter-millimetre bin");
  const src = raw.slice(3), q = drawn.slice(3);
  assert.ok(Math.abs(Math.hypot(...q)-1) < 1e-8);
  const dot = q.reduce((total,v,i)=>total+v*src[i],0) / Math.hypot(...src);
  const angle = 2*Math.acos(Math.min(1,Math.abs(dot)));
  assert.ok(angle <= .000501, "A quaternion differs by more than its rounding bound");
  return [Math.hypot(...diffs),angle];
}
// Decode independently, accumulating modulo 65536. Check ALL axes, including
// unexposed knuckles and wheel rotations, for every decision on both recordings.
let offset = split+1;
for (const run of meta.runs) {
  const folder = run.key === "aligned" ? "native" : "native-offset";
  const root = join("results/endurance-v2/twin-mobile-pick", folder);
  const source = await readFile(join(root,"poses.json.gz"));
  const {frames,link_order,run_id} = JSON.parse(gunzipSync(source));
  const wire = JSON.parse(gunzipSync(await readFile(join(root,"wire.json.gz"))));
  const camera = JSON.parse(await readFile(join("results/endurance-review/twin-mobile-pick", folder, "camera.json")));
  assert.equal(sha(source),run.sha256);
  assert.equal(run_id,run.id);
  assert.equal(camera.run_id,run_id);
  assert.deepEqual(camera.lens,meta.lens);
  assert.deepEqual(Object.entries(link_order),meta.links);
  assert.equal(frames.length,meta.count);
  assert.equal(wire.length,frames.length);
  cases.set(run.key,{frames,wire,camera,run_id});
  const counts = {};
  for (const [j,frame] of frames.entries()) {
    assert.equal(frame.seq,j+1);
    assert.ok(Math.abs(frame.time_s-(j+1)*meta.period)<1e-8);
    assert.equal(wire[j].seq,frame.seq);
    assert.ok(wire[j].command.startsWith("LWTM1 C "+run_id+" "+frame.seq+" "));
    const decision = wire[j].command.split(" ")[9];
    counts[decision] = (counts[decision]||0)+1;
  }
  assert.equal(counts.OFFSET_HOLD||0,run.key==="offset"?frames.length:0);
  evidence.runs.push({id:run_id,key:run.key,poses:sha(source),truck_b:counts});
  for (const [,model,index] of links) {
    const samples = new Int16Array(7);
    for (const [j,frame] of frames.entries()) {
      for (let k=0;k<7;k++) samples[k] += data.readUInt16LE(offset+2*(k*frames.length+j));
      const norm = Math.hypot(...samples.slice(3));
      const decoded = Array.from(samples,(n,i)=>n/(i<3?meta.scale:norm));
      const [distance,angle] = comparePose(frame.poses[model][index],decoded);
      evidence.max_distance_m = Math.max(evidence.max_distance_m,distance);
      evidence.max_angle_rad = Math.max(evidence.max_angle_rad,angle);
      evidence.transforms++;
    }
    offset += 14*frames.length;
  }
}
assert.equal(offset,data.length);
assert.equal(evidence.transforms,120000);
console.log("Checked",evidence.transforms,"recorded transforms. Maximum error",evidence.max_distance_m,"m,",evidence.max_angle_rad,"rad.");

await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async ({origin,cdp,evaluate,onEvent,exceptions,info})=>{
  const root = new URL(live || origin);
  evidence.browser = info.product;
  onEvent("Runtime.exceptionThrown",({exceptionDetails:e})=>{
    console.error(e.url,e.lineNumber,e.columnNumber,e.exception?.description || e.text);
  });
  await cdp("Network.enable");
  await cdp("Network.setCacheDisabled",{cacheDisabled:true});
  const requests = [];
  const assets = ["Twin-Mobile-Pick.html","pickup-scene.js","pickup-poses.bin"];
  onEvent("Network.requestWillBeSent",({request})=>{
    const name=new URL(request.url).pathname.split("/").at(-1);
    if(assets.includes(name))requests.push(name);
  });
  const wait = (expr,name) => until(()=>evaluate(expr).catch(()=>false),name,60000);
  const inner = "document.querySelector('#fleetProofDialog iframe').contentDocument";
  const inStudy = expr => "((d,w)=>("+expr+"))("+inner+","+inner+".defaultView)";
  const shift = () => evaluate("squareFleetInspection().history.map(o=>[o.order,o.vehicle,o.to,o.seq,o.decision])");
  const opened = () => wait(inStudy("d.body.dataset.pickupView==='still' && d.getElementById('still').naturalWidth && !d.querySelector('#pickupReply').hidden"),"3D study controls");
  const returned = () => wait("!document.querySelector('#fleetProofDialog') && !history.state?.fleetProof","back to map");
  evidence.captures={};
  const capture = async name => {
    const {data} = await cdp("Page.captureScreenshot",{format:"jpeg",quality:94});
    const image=Buffer.from(data,"base64");
    evidence.captures[name+".jpg"]=sha(image);
    await writeFile(join(out,name+".jpg"),image);
  };
  async function key(key,windowsVirtualKeyCode) {
    for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key,code:key,windowsVirtualKeyCode,
      ...(type==="keyDown" && key==="Enter"?{text:"\r"}:{})});
  }
  let touch;
  async function press(selector, main=false, scroll=true) {
    const point = await wait("((d)=>{"+
      "const el=d.querySelector("+JSON.stringify(selector)+");if(!el)return false;"+
      (scroll?"el.scrollIntoView({block:'nearest',behavior:'instant'});":"")+
      "const r=el.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;"+
      "const frame=d.defaultView.frameElement?.getBoundingClientRect();"+
      "if(!el.contains(d.elementFromPoint(x,y)))return false;"+
      "return {x:x+(frame?.x||0),y:y+(frame?.y||0)};})("+(main?"document":inner)+")","visible "+selector);
    if(touch){
      await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
      await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    }else for(const type of ["mousePressed","mouseReleased"]) {
      await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...point});
    }
  }
  const shot = async (name, record, view, angle, mode) => {
    const snapshot = await evaluate(inStudy("({sample:w.twinMobileInspection(),scene:w.pickupSceneInspection?.(),"+
      "view:d.body.dataset.pickupView, line:d.querySelector('#pickupReply pre').textContent,"+
      "label:d.querySelector('#pickupReply b').textContent, mark:d.querySelector('#pickupReply summary span:last-of-type').textContent,"+
      "overflow:d.documentElement.scrollWidth-d.documentElement.clientWidth, outcome:d.getElementById('outcome').textContent,"+
      "clock:d.getElementById('clock').textContent,article:d.querySelector('#recorded').textContent,"+
      "linked:document.querySelector('.pickupTab').href, "+
      "measure:d.querySelector('.pickupDimension b')?.innerText, "+
      "marker:d.querySelector('.pickupDimension')?.hidden, "+
      "selected:d.querySelector('.pickupView [aria-pressed=true]')?.dataset.pickup})"));
    const {sample,scene,line} = snapshot;
    assert.equal(snapshot.overflow,0);
    assert.equal(sample.key,mode);
    const {run_id,wire,camera,frames} = cases.get(mode);
    const frame = frames[sample.index];
    assert.equal(run_id,sample.run);
    assert.equal(sample.playing,false);
    assert.equal(sample.seq,frame.seq);
    assert.equal(sample.t,frame.time_s);
    assert.equal(snapshot.clock,frame.time_s.toFixed(2)+" s");
    assert.equal(snapshot.label,"QNX reply #"+frame.seq);
    assert.equal(line,wire[sample.index].command);
    assert.equal(line,snapshot.article.split("\n")[1]);
    assert.equal(snapshot.mark,"B "+line.split(" ")[9]);
    assert.equal(snapshot.selected,view);
    assert.equal(snapshot.view,view);
    assert.match(snapshot.outcome,mode==="offset"?/2,500 decisions/:/4\.58 s/);
    const link=new URL(snapshot.linked);
    assert.equal(link.searchParams.get("run"),run_id);
    assert.equal(link.searchParams.get("sample"),String(frame.seq));
    if(view==="still")assert.equal(sample.seq,camera.seq);
    if(view==="3d"){
      assert.equal(scene.angle,angle);
      assert.equal(scene.seq,frame.seq);
      assert.equal(scene.time_s,sample.t);
      assert.equal(scene.run,run_id);
      assert.equal(scene.poses,camera.source_files["poses.json.gz"]);
      assert.ok(scene.draws>0);
      if(angle==="pair")assert.deepEqual(scene.camera,camera.lens.eye_m);
      if(angle!=="pair" && sample.seq===camera.seq){
        assert.equal(snapshot.marker,false);
        const z=frame.poses["pallet_"+angle][0][2];
        const off=frame.poses.pallet_b[0][1]-frame.poses.forklift_b[0][1];
        assert.equal(snapshot.measure,angle==="b" && mode==="offset"
          ?Math.round(off*1000)+" mm offset":Math.round(z*1000)+" mm lift");
      }
      assert.equal(Object.keys(scene.transforms).length,links.length);
      for(const [id,model,i] of links)comparePose(frame.poses[model][i],scene.transforms[id]);
    }else assert.equal(scene,null);
    record.samples.push({view,angle,seq:sample.seq,t:sample.t,reply:line});
    if(name)await capture(name);
    return sample;
  };

  const choose = id => press("[data-pickup='"+id+"']");
  for(const [name,width,height] of [["desktop",1440,900],["phone",390,844],["narrow",320,700]]){
    touch=name!=="desktop";
    const record=evidence.views[name]={width,height,touch,samples:[]};
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile:touch,deviceScaleFactor:1});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
    await cdp("Page.navigate",{url:"about:blank"});
    await wait("location.href==='about:blank'","new document");
    requests.length=0;
    await cdp("Page.navigate",{url:root.href});
    await wait("!!window.squareFleetInspection && !deliverySend.disabled && document.querySelector('#fleetPickupProof') && !document.querySelector('dialog[open]')","fleet map");
    await wait("(()=>{const e=document.querySelector('#fleetPickupProof'),r=e.getBoundingClientRect();return r.top>=0 && r.bottom<=innerHeight && r.right<=innerWidth && e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))})()","first screen shortcut");
    assert.deepEqual(requests,[],"No pickup assets before opening the shortcut");
    const labels = [await evaluate("document.getElementById('fleetPickupProof').innerText")];
    assert.equal(await evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth"),0);
    if(!touch){
      const deployed = await evaluate("fetch('../manifest.json',{cache:'no-store'}).then(r=>r.text())");
      assert.equal(sha(deployed),evidence.manifest_sha256);
      await press("#deliverySend",true);
      await wait("squareFleetInspection().history.length===1","dispatch survives proof");
    }
    const before=await shift();
    if(!touch){
      assert.equal(before[0][4],"ADMIT");
      await evaluate("document.querySelector('#fleetPickupProof').focus()");
      await key("Enter",13);
    }else await press("#fleetPickupProof",true,false);
    await opened();
    assert.equal(await evaluate("new URL(location.href).searchParams.get('pickup')"),"offset");
    assert.deepEqual([...requests].sort(),[...assets].sort());
    await shot(name+"-still",record,"still",null,"offset");
    labels.push(await evaluate("document.querySelector('#fleetProofDialog>button').innerText"),
      ...await evaluate(inStudy("Array.from(d.querySelectorAll('#watchPickup,#aligned,#offset,#pickupReply b,[data-pickup]'))"+
        ".filter(e=>e.getClientRects().length).map(e=>e.innerText)")));
    await press("#watchPickup");
    await wait(inStudy("w.twinMobileInspection().playing && w.pickupSceneInspection()?.seq>5"),"play from first decision");
    await press("#play");
    const start=await shot(null,record,"3d","pair","offset");
    assert.ok(start.seq<record.samples[0].seq,"Start should play before the still");
    await choose("still");
    await choose("3d");
    await shot(name+"-pair",record,"3d","pair","offset");
    await choose("b");
    const b=await shot(name+"-b",record,"3d","b","offset");
    labels.push(...await evaluate(inStudy("Array.from(d.querySelectorAll('[data-pickup]'))"+
      ".filter(e=>e.getClientRects().length).map(e=>e.innerText)")));
    const shown = labels.map(label=>label.replace(/\s+/g," ").toLowerCase());
    assert.deepEqual(expectedLabels.filter(label=>!shown.some(text=>text.includes(label.toLowerCase()))),[],
      "Controls missing from the "+name+" web pickup path");
    record.guide_labels=expectedLabels;
    await press("#aligned");
    const matched=await shot(name+"-aligned",record,"3d","b","aligned");
    assert.equal(matched.t,b.t);
    assert.notEqual(matched.run,b.run);
    await choose("a");
    await shot(null,record,"3d","a","aligned");
    await press("#offset");
    await choose("pair");
    await press("#jumpLIFT");
    const lift=await shot(null,record,"3d","pair","offset");
    await press("#play");
    await wait(inStudy("w.twinMobileInspection().seq>"+(lift.seq+20)),"measured motion");
    await press("#pickupReply summary");
    await wait(inStudy("!w.twinMobileInspection().playing && d.getElementById('pickupReply').open"),"tap raw packet pauses");
    const stopped=await shot(name+"-reply",record,"3d","pair","offset");
    assert.ok(stopped.seq>lift.seq);
    await press("#pickupReply summary");
    await press("#jumpPARKED");
    const parked=await shot(null,record,"3d","pair","offset");
    assert.equal(parked.t,14.65);
    await press("#chart");
    const graph=await shot(null,record,"3d","pair","offset");
    assert.ok(graph.t>10 && graph.t<14);
    await choose("plan");
    assert.equal((await shot(null,record,"plan",null,"offset")).t,graph.t);
    await choose("still");
    await shot(null,record,"still",null,"offset");
    await press("#commandJump");
    await wait(inStudy("d.getElementById('evidence').open"),"independent journal");
    if(!touch)await key("Escape",27);
    else await press("#fleetProofDialog>button",true);
    await returned();
    assert.equal(await evaluate("new URL(location.href).searchParams.has('pickup')"),false);
    assert.deepEqual(await shift(),before);
    assert.equal(await evaluate("document.activeElement.id"),"fleetPickupProof");
    if(!touch){
      await press("#fleetPickupProof",true);
      await opened();
      await evaluate("history.back()");
      await returned();
      await evaluate("history.forward()");
      await opened();
      await press("#fleetProofDialog>button",true);
      await returned();
      assert.deepEqual(await shift(),before);
    }
    console.log("PASS",name,record.samples.length,"study samples, contacts link, focus and shift");
  }
  const direct=new URL(root.href);
  direct.searchParams.set("pickup","offset");
  await cdp("Page.navigate",{url:direct.href});
  await opened();
  await press("#fleetProofDialog>button",true);
  await returned();
  await wait("!!window.squareFleetInspection && !deliverySend.disabled","direct link returns to usable map");
  assert.equal(await evaluate("new URL(location.href).searchParams.has('pickup')"),false);
  evidence.direct=true;
  if(!live){
    // Let the iframe finish loading while its actual journal is still pending.
    // Even a hot WebGL cache must wait for the first verified command pair.
    const gate=await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`(()=>{
      if(!location.pathname.endsWith("/Twin-Mobile-Pick.html"))return;
      const decode=Response.prototype.json;
      Response.prototype.json=async function(...args){
        const payload=await decode.apply(this,args);
        await new Promise(resolve=>window.releaseJournal=resolve);
        return payload;
      };
    })()`});
    await press("#fleetPickupProof",true);
    await wait(inStudy("!!w.releaseJournal && !!d.querySelector('#pickupReply')"),"pending journal");
    assert.equal(await evaluate(inStudy("!!d.querySelector('script[src$=\"pickup-scene.js\"]')")),false);
    await cdp("Page.removeScriptToEvaluateOnNewDocument",{identifier:gate.identifier});
    await evaluate(inStudy("w.releaseJournal()"));
    await opened();
    await wait(inStudy("d.querySelector('[data-pickup=\"3d\"]')?.innerText==='3D replay'"),"warm scene with late journal");
    await choose("3d");
    await wait(inStudy("w.pickupSceneInspection?.()?.seq===720"),"late journal matches shutter");
    evidence.delayed_journal=await evaluate(inStudy("w.pickupSceneInspection().seq"));
    await press("#fleetProofDialog>button",true);
    await returned();
  }
  // Force the actual renderer to outlive the child document. No motion,
  // WebGL output or QNX packet is mocked. Instrument this one local tab only.
  if(!live){
    await evaluate(`(()=>{
      const {T}=fleetVehicleCameraScene(), Renderer=T.WebGLRenderer;
      const counts=window.closeDuringCompile={created:0,compiled:0,released:0,premature:0};
      T.WebGLRenderer=class extends Renderer {
        constructor(options){
          super(options);
          if(options.canvas?.id!=="pickup3D")return;
          counts.created++;
          let busy=false;
          const release=this.dispose, compile=this.compileAsync;
          this.dispose=()=>{
            if(busy)counts.premature++;
            counts.released++;
            release.call(this);
          };
          this.compileAsync=async(...args)=>{
            busy=true;
            const actual=compile.apply(this,args);
            setTimeout(()=>document.querySelector("#fleetProofDialog>button")?.click(),5);
            await new Promise(resolve=>setTimeout(resolve,230));
            const result=await actual;
            counts.compiled++;
            busy=false;
            return result;
          };
        }
      };
    })()`);
    for(let i=1;i<=3;i++){
      await press("#fleetPickupProof",true);
      await wait("closeDuringCompile.created==="+i,"start WebGL compilation");
      await returned();
    }
    await wait("closeDuringCompile.released===3","renderer releases after fast return");
    evidence.forced_close=await evaluate("closeDuringCompile");
    assert.deepEqual(evidence.forced_close,{created:3,compiled:3,released:3,premature:0});
  }
  // Even a corrupt body delivered with status 200 must leave the original 2D player usable.
  const corrupted=Buffer.from(bytes);
  corrupted[12]^=1;
  const off=onEvent("Fetch.requestPaused",({requestId})=>{
    cdp("Fetch.fulfillRequest",{requestId,responseCode:200,body:corrupted.toString("base64")});
  });
  await cdp("Fetch.enable",{patterns:[{urlPattern:"*/pickup-poses.bin"}]});
  await press("#fleetPickupProof",true);
  await wait(inStudy("d.body.innerText.includes('3D unavailable')"),"corrupt motion rejected");
  await press("#lens");
  await wait(inStudy("!d.querySelector('#pickup3D') && !d.querySelector('#plan').hasAttribute('hidden')"),"fallback plan");
  await cdp("Fetch.disable");
  off();
  evidence.corruption_rejected=true;
  assert.deepEqual(exceptions,[]);
},["--stage",resolve(stage)],resolve("operator_ui/serve_camera_stage.py"));
await writeFile(join(out,"receipt.json"),JSON.stringify(evidence,null,2)+"\n");
console.log("PASS 3D links, QNX replies, same-time cases, graph seek, lazy assets and corrupt motion fallback.");
