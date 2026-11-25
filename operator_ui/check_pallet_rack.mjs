// Compare the published desk, photographs, native words and articulated links at each selected address.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));
const [python,chrome,url,dest]=process.argv.slice(2);
const page="submission/Pallet-Rack.html",art="results/endurance-review/pallet-rack/",raw="results/endurance-v2/shipping-pallet-matrix/";
const absolute=n=>path.join(root,n),read=n=>readFile(absolute(n)),json=async n=>JSON.parse(await read(n));
const digest=b=>createHash("sha256").update(b).digest("hex"),gz=async n=>JSON.parse(gunzipSync(await read(n)));
const remote=python==="--check-public"||url?.startsWith("https://"),passive=python?.startsWith("--check");
const output=dest||absolute(art+(remote?"online":"browser")),location=url||pathToFileURL(absolute(page)).href;
const html=await read(page),data=JSON.parse(html.toString().match(/<script id="index" type="application\/json">([^<]+)<\/script>/)[1]);
const report=await json(raw+"report.json"),snapshot=await json(art+"camera.json"),media={},cases={};
const isolation=await json(art+"isolation.json");
const fileOf=url=>path.posix.normalize(path.posix.join("submission",url));
async function asset(file,expected){
  const sum=digest(await read(file));if(expected!==undefined)assert.equal(sum,expected,file);
  media[file]=sum;return sum;
}
assert.equal(data.slots.length,30);assert.equal(report.native_trials,30);
assert.equal(new Set(data.slots.map(s=>s.run)).size,30);assert.equal(new Set(data.slots.map(s=>s.world)).size,30);
assert.equal(data.reportSha256,digest(await read(raw+"report.json")));assert.equal(data.model,report.model_id);
assert.equal(data.isolationSha256,digest(await read(art+"isolation.json")));
assert.equal(isolation.independent_capture_processes,30);assert.equal(isolation.shutters,90);
assert.equal(data.planSha256,report.plan_sha256);assert.equal(data.planSha256,digest(await read(raw+"plan.json")));
await asset(fileOf(data.photo),snapshot.views.rack.sha256);assert.equal(data.photoSha256,snapshot.views.rack.sha256);
const truck=await json(art+"truck.json");
assert.equal(truck.payload_sha256,data.truckSha256);await asset(fileOf(data.truck),truck.file_sha256);
const plotFile=art+"slots/F-N2-L3-B5/stability.png",plotBytes=await read(plotFile);
assert.ok(plotBytes.subarray(0,8).equals(Buffer.from("89504e470d0a1a0a","hex")));
const plotSize=[plotBytes.readUInt32BE(16),plotBytes.readUInt32BE(20)];
assert.ok(plotSize[0]>=1600&&plotSize[1]>=900);await asset(plotFile);
const photos=["entry","carry","placed"];
const photographed=new Set();
for(const s of data.slots){
  const dir=raw+s.id+"/",optic=art+"slots/"+s.id+"/",stat=report.cases[s.id];
  const journal=await json(dir+"trial.json"),rec=await json(optic+"record.json"),camera=await json(optic+"camera.json");
  assert.equal(s.run,stat.run_id);assert.equal(s.run,rec.run);assert.equal(s.run,camera.run_id);
  assert.equal(isolation.cases[s.id].camera_sha256,digest(await read(optic+"camera.json")));
  assert.equal(s.world,journal.world_sha256);assert.equal(s.elf,stat.control_elf_sha256);
  assert.equal(s.dataSha256,rec.payload_sha256);assert.equal(s.wireSha256,journal.files["wire.json.gz"]);assert.equal(s.posesSha256,journal.files["poses.json.gz"]);
  const file=fileOf(s.dataPath),script=await read(file);media[file]=digest(script);assert.equal(media[file],rec.script_sha256);
  const match=script.toString().match(/^window\.LoadWiseRackRun\("([^"]+)","([A-Za-z0-9+/=]+)"\);\s*$/);
  assert.ok(match,file);assert.equal(match[1],s.id);
  const packed=Buffer.from(match[2],"base64");assert.equal(digest(packed),s.dataSha256);
  const series=JSON.parse(gunzipSync(packed)),links=await gz(dir+"poses.json.gz"),transactions=await gz(dir+"wire.json.gz");
  const coordinates=Buffer.from(series.poses,"base64"),idx=Object.fromEntries(series.columns.map((v,i)=>[v,i]));
  assert.equal(series.run,s.run);assert.equal(series.slot,s.id);
  const ordered=Object.entries(links.link_order).flatMap(([body,ln])=>ln.map((link,i)=>[body,link,i]));
  assert.deepEqual(series.order,ordered.map(([m,l])=>m+"/"+l));assert.equal(coordinates.length,series.samples.length*ordered.length*7*8);
  let offset=0;
  for(const [i,sample] of series.samples.entries()){
    const f=links.frames[i*2],q=transactions[i*2],obs=q.request.split(" "),reply=q.command.split(" ");
    assert.deepEqual(obs.slice(0,4),["LWPM1",s.run,s.world,String(f.seq)]);assert.equal(obs[5],s.id);
    assert.equal(sample[idx.seq],f.seq);assert.equal(sample[idx.time_s],f.time_s);assert.equal(sample[idx.reply],q.command);
    assert.equal(sample[idx.phase],reply[4]);
    for(const [label,n] of [["speed_mps",9],["mast_m",11],["carton_bottom_m",24],["pallet_bottom_m",15],
      ["left",16],["right",17],["donor",18],["receiver",19],["carton_on_pallet",21],["wheels",20]])assert.equal(sample[idx[label]],Number(obs[n]));
    assert.equal(sample[idx.drive_n],Number(reply[7]));assert.equal(sample[idx.mast_n],Number(reply[8]));
    for(const [body,,j] of ordered)for(const v of f.poses[body][j]){assert.equal(coordinates.readDoubleLE(offset),v);offset+=8;}
  }
  const shots={};
  for(const k of photos){
    const e=s.photos[k],m=camera.photos[k],f=links.frames[e.seq-1],audit=isolation.cases[s.id].shutters[k];
    assert.deepEqual([audit.seq,audit.rgb_sha256,audit.depth_sha256],[e.seq,e.sha256,m.depth_sha256]);
    assert.equal(e.seq,m.seq);assert.equal(e.time_s,f.time_s);assert.equal(e.seq%2,1);await asset(fileOf(e.url),m.sha256);
    assert.equal(e.phase,transactions[e.seq-1].command.split(" ")[4]);
    assert.ok(!photographed.has(m.sha256),"Reused exposure for "+s.id+"/"+k);photographed.add(m.sha256);
    shots[k]={seq:e.seq,t:f.time_s,file:fileOf(e.url),phase:transactions[e.seq-1].command.split(" ")[4]};
  }
  assert.equal(Boolean(s.film),s.id==="F-N2-L3-B5");
  assert.equal(Boolean(s.stability),s.id==="F-N2-L3-B5");
  if(s.stability){
    assert.equal(fileOf(s.stability.url),plotFile);assert.equal(s.stability.sha256,media[plotFile]);
    assert.equal(s.stability.run,s.run);assert.equal(s.stability.seq,s.photos.carry.seq);
    assert.equal(s.stability.traceSha256,journal.files["trace.csv"]);
  }
  if(s.film){
    const film=camera.film;
    assert.equal(s.film.fps,25);assert.equal(s.film.playback_rate,4);
    assert.deepEqual(s.film.seq,film.seq);assert.ok(s.film.seq.length>2);
    assert.ok(s.film.seq.every((q,i)=>q===i*8+1&&links.frames[q-1].seq===q));
    await asset(fileOf(s.film.url),film.sha256);
  }
  cases[s.id]={s,shots,series:{samples:series.samples,idx,order:series.order,coordinates}};
}
assert.equal(photographed.size,90);
const proof={schema:"loadwise-pallet-rack-browser/1",page,page_sha256:digest(html),report_sha256:data.reportSha256,isolation_sha256:data.isolationSha256,
             source:remote?url:page,camera_sha256:digest(await read(art+"camera.json")),media,images:{},views:{}};
const ids=data.slots.map(s=>s.id),piclist=["desktop.jpg","phone.jpg","tier-three.jpg","orbit.jpg"];
const precise=(a,b,tol)=>assert.ok(Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=tol,`${a} / ${b}`);
function sample(observation,id){
  const c=cases[id],s=c.s,{idx,samples}=c.series,f=samples[observation.index];
  assert.ok(f,id+" received an unregistered clock");assert.equal(observation.slot,id);assert.equal(observation.seq,f[idx.seq]);
  assert.equal(observation.run,s.run);assert.equal(observation.phase,f[idx.phase]);assert.equal(observation.reply,f[idx.reply]);
  precise(observation.clock,f[idx.time_s],.006);precise(observation.drive,f[idx.drive_n],.11);
  precise(observation.mast,f[idx.mast_m],.0011);precise(observation.bottom,f[idx.carton_bottom_m],.0011);
  precise(observation.speed,f[idx.speed_mps],.0011);precise(observation.lift,f[idx.mast_n],.11);
  const source=report.cases[id];
  assert.equal(observation.wheels_min,source.minimum_loaded_wheel_contact_count);
  precise(observation.clearance_mm,source.minimum_rack_clearance_while_lowering_m*1000,.051);
  precise(observation.placement_error_mm,source.receiver_center_error_m*1000,.051);
  assert.deepEqual(observation.contacts,["left","right","receiver","carton_on_pallet","wheels"].map(k=>f[idx[k]]));
  assert.deepEqual(observation.marker,[f[idx.seq],f[idx.time_s],f[idx.mast_m]]);
  const [w,end,startX,endX,y,pointCount]=observation.plot;
  assert.equal(end,Math.ceil(samples.at(-1)[idx.time_s]));assert.equal(pointCount,samples.length);
  const x=t=>31+(w-43)*t/end;
  precise(startX,x(samples[0][idx.time_s]),.001);precise(endX,x(samples.at(-1)[idx.time_s]),.001);
  precise(y,52-46*(f[idx.mast_m]+.04)/3.08,.001);
}
function dynamicFrame(v,id){
  sample(v,id);const {coordinates,order}=cases[id].series;
  assert.equal(v.orbit.slot,id);assert.equal(v.orbit.index,v.index);
  assert.deepEqual(Object.keys(v.orbit.links).sort(),order.toSorted());
  order.forEach((k,j)=>{assert.equal(v.orbit.links[k].length,7);for(let i=0;i<7;i++)
    precise(v.orbit.links[k][i],coordinates.readDoubleLE((v.index*order.length*7+j*7+i)*8),1e-7);});
}
async function stored(r){
  for(const k of ["schema","page","page_sha256","report_sha256","isolation_sha256","camera_sha256","media"])assert.deepEqual(r[k],proof[k]);
  if(remote){assert.match(r.source,/^https:\/\/.+\/submission\/Pallet-Rack.html$/);assert.equal(r.application_html_sha256,r.page_sha256);assert.deepEqual(r.public_media,media);}
  else assert.equal(r.source,page);
  for(const [name,w,mobile] of [["desktop",1440,false],["phone",390,true]]){
    const v=r.views[name];assert.equal(v.width,w);assert.equal(v.touch_emulated,mobile);assert.equal(v.overflow,0);
    assert.deepEqual(Object.keys(v.selections),ids);assert.ok(v.trusted_events>=8);
    if(mobile)assert.equal(v.cancelled_camera_drag,true);
    for(const id of ids){
      const at=v.selections[id];sample(at,id);assert.equal(at.seq,cases[id].shots[at.view].seq);
      assert.equal(at.image,cases[id].shots[at.view].file);
    }
    for(const id of ["F-N1-L1-B4","F-N1-L2-B3","F-N2-L3-B5"]){
      const q=v.details[id];assert.ok(q.pixel_registered);
      for(const k of photos){sample(q[k],id);assert.equal(q[k].seq,cases[id].shots[k].seq);assert.equal(q[k].image,cases[id].shots[k].file);}
      dynamicFrame(q.geometry,id);assert.ok(q.camera_drag_m>.01);
    }
    const id="F-N2-L3-B5";dynamicFrame(v.playback,id);assert.ok(v.playback.index>v.start_index&&v.pause_stable);
    const film=cases[id].s.film;sample(v.film.sample,id);assert.equal(v.film.sample.view,"film");
    assert.equal(v.film.sample.seq,film.seq[Math.floor(v.film.media_time*film.fps+1e-6)]);
    assert.equal(v.film.file,fileOf(film.url));assert.ok(v.film.paused&&v.film.width>=1280);
    assert.ok(v.keyboard_end&&v.source_shapes&&v.film_hidden_on_b4);
    assert.ok(v.plot_hidden_on_b4&&v.plot_open.opened&&v.plot_open.main_held);
    assert.equal(v.plot_open.file,plotFile);assert.deepEqual(v.plot_open.size,plotSize);
  }
  for(const name of piclist)assert.equal(r.images[name],digest(await readFile(path.join(output,name))));
}
if(passive){await stored(JSON.parse(await readFile(path.join(output,"browser.json"))));console.log("PASS 30 registered native trials, photographed stock and actual WebGL visitor evidence");process.exit(0);}
assert.ok(python&&chrome,"PYTHON CHROME [URL] [OUT] | --check | --check-public");await mkdir(output,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
  proof.browser=info.product;
  if(remote){
    proof.public_media={};
    const entries=Object.entries(media);
    for(let i=0;i<entries.length;i+=4){
      await Promise.all(entries.slice(i,i+4).map(async([file,expected])=>{
        const res=await fetch(new URL("../"+file,location),{credentials:"omit"});assert.equal(res.status,200,file);
        proof.public_media[file]=digest(Buffer.from(await res.arrayBuffer()));assert.equal(proof.public_media[file],expected,file);
      }));
    }
  }
  for(const [name,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
    const v={width,height,touch_emulated:mobile,selections:{},details:{}};proof.views[name]=v;
    await cdp("Page.navigate",{url:"about:blank"});await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:mobile?2:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});await cdp("Page.navigate",{url:location});
    await until(()=>evaluate("document.getElementById('rackPhoto')?.naturalWidth===3840&&typeof window.inspectPalletRack==='function'"),"palletized rack shutter and controls");
    if(remote&&!mobile)Object.assign(proof,await evaluate("("+publicSquareIdentity.toString()+")()"));
    await evaluate("window.trustedRack=0;window.rackInput=[];for(const e of ['click','keydown','pointerup','pointerdown','pointercancel'])document.addEventListener(e,x=>{if(x.isTrusted){trustedRack++;rackInput.push([x.type,x.target.id||x.target.tagName,x.clientX,x.clientY,Math.round(performance.now())]);if(rackInput.length>16)rackInput.shift()}},true)");
    async function input(point){
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...point});
    }
    async function tap(id){
      const pos=await evaluate(`(async()=>{const e=document.getElementById(${JSON.stringify(id)});e.scrollIntoView({block:"center",behavior:"instant"});
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        const b=e.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;return e.contains(document.elementFromPoint(x,y))?{x,y}:false})()`);
      assert.ok(pos,id+" cannot receive pointer");await input(pos);
    }
    async function screen(file){
      await evaluate("scrollTo(0,0);new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
      const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:92,fromSurface:true})).data,"base64");
      await writeFile(path.join(output,file),b);proof.images[file]=digest(b);
    }
    async function photo(id,bar=false){
      await tap("rackHome");
      try{
        await until(()=>evaluate("inspectPalletRack().view==='rack'&&!document.getElementById('hotspots').hasAttribute('hidden')"),"rack visible before physical tap "+id,4000);
      }catch(error){
        throw Error(error.message+" "+JSON.stringify(await evaluate("({view:inspectPalletRack().view,scroll:scrollY,scale:visualViewport.scale,button:document.getElementById('rackHome').getBoundingClientRect().toJSON(),events:rackInput})")));
      }
      await evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))");
      const row=cases[id].s;
      // Return a real pixel from the visible strip on the original-depth shutter, not from the label bounding box.
      const pos=await evaluate(`(()=>{const svg=document.getElementById('hotspots'),target=svg.querySelector('[data-id="'+${JSON.stringify(id)}+'"]');
        svg.scrollIntoView({block:"center",behavior:"instant"});let point=${JSON.stringify(row.point)};
        if(${bar}){const path=document.createElementNS("http://www.w3.org/2000/svg","path");path.setAttribute('d',${JSON.stringify(row.beam_hit||"")});svg.append(path);
          const b=path.getBBox();let best=-Infinity;
          for(let y=Math.floor(b.y);y<b.y+b.height;y++)for(let x=Math.floor(b.x);x<b.x+b.width;x++){
            if(!path.isPointInFill(new DOMPoint(x+.5,y+.5)))continue;
            const dx=(x+.5-b.x)/b.width-.5,dy=(y+.5-b.y)/b.height-.5,quality=-(dx*dx+dy*dy);
            if(quality>best){point=[x+.5,y+.5];best=quality}}
          path.remove();if(best===-Infinity)return null}
        const q=new DOMPoint(...point).matrixTransform(svg.getScreenCTM()),hit=document.elementFromPoint(q.x,q.y);
        return {x:q.x,y:q.y,pixel:point,matched:hit===target,hit:hit?.id||hit?.dataset.id||hit?.tagName,
          viewport:[visualViewport.offsetLeft,visualViewport.offsetTop,visualViewport.scale],stage:svg.getBoundingClientRect().toJSON()}})()`);
      assert.ok(pos?.matched,"Registered "+(bar?"orange label":"carton")+" inaccessible for "+id+" "+JSON.stringify(pos));
      await input({x:pos.x,y:pos.y});await until(()=>evaluate("document.getElementById('stock').value==="+JSON.stringify(id)),"physical slot "+id);
      return pos.pixel;
    }
    const snap=`(()=>{const el=id=>document.getElementById(id),state=inspectPalletRack(),n=id=>parseFloat(el(id).textContent),src=el("hero").currentSrc||el("hero").src;
      const name=src?new URL(src).pathname:"";return {slot:state.slot,index:state.index,seq:state.seq,view:state.view,run:el("runId").textContent.trim(),
      phase:el("phase").textContent.trim(),reply:el("wire").textContent.trim(),clock:n("clock"),drive:n("drive"),mast:n("mast"),bottom:n("boxHeight"),
      speed:n("speed"),lift:n("mastForce"),contacts:[+el("tines").dataset.left,+el("tines").dataset.right,+el("receiver").dataset.on,+el("cartonContact").dataset.on,+el("wheel").dataset.mask],
      wheels_min:n("supportMin"),clearance_mm:n("clearance"),placement_error_mm:n("placementError"),
      marker:[+el("marker").dataset.seq,+el("marker").dataset.timeS,+el("marker").dataset.mastM],
      plot:[el("heightPlot").viewBox.baseVal.width,+el("heightPlot").dataset.endS,el("mastTrace").points.getItem(0).x,
        el("mastTrace").points.getItem(el("mastTrace").points.numberOfItems-1).x,+el("marker").lastChild.getAttribute("cy"),el("mastTrace").points.numberOfItems],
      image:!el("hero").hidden?name.slice(name.lastIndexOf("/results/")+1):null,...(state.view==="orbit"?{orbit:state.orbit}:{})}})()`;
    async function photoMode(k,id){
      await tap(k);
      await until(()=>evaluate(`(()=>{const s=window.inspectPalletRack(),e=document.getElementById("hero");return s.slot===${JSON.stringify(id)}
        && s.view===${JSON.stringify(k)} && s.seq===${cases[id].shots[k].seq} && e.complete&&e.naturalWidth>0&&!e.hidden})()`),"registered "+k+" shutter "+id);
      const obs=await evaluate(snap);sample(obs,id);return obs;
    }
    await screen(name+".jpg");
    v.film_hidden_on_b4=await evaluate("document.getElementById('stock').value==='F-N1-L1-B4'&&document.getElementById('filmView').hidden");
    v.plot_hidden_on_b4=await evaluate("document.getElementById('stabilityPlot').hidden&&!document.getElementById('stabilityPlot').hasAttribute('href')");
    // Audit each public selection, including full lazy resource switching. More detailed optical/orbit checks follow at each tier.
    for(const id of ids){
      await evaluate(`{const e=document.getElementById('stock');e.value=${JSON.stringify(id)};e.dispatchEvent(new Event('change',{bubbles:true}))}`);
      v.selections[id]=await photoMode("entry",id);
    }
    for(const id of ["F-N1-L1-B4","F-N1-L2-B3","F-N2-L3-B5"]){
      const d={};v.details[id]=d;d.pixel_registered=await photo(id,id==="F-N1-L1-B4");
      for(const k of photos){
        d[k]=await photoMode(k,id);
        if(!mobile&&id==="F-N2-L3-B5"&&k==="carry")await screen("tier-three.jpg");
      }
      await tap("orbitView");await until(()=>evaluate("inspectPalletRack()?.orbit?.slot==="+JSON.stringify(id)+"&&inspectPalletRack().view==='orbit'"),"rendered 3D "+id);
      d.geometry=await evaluate(snap);dynamicFrame(d.geometry,id);
      const pos=await evaluate("(()=>{const e=document.getElementById('orbit');e.scrollIntoView({block:'center',behavior:'instant'});const b=e.getBoundingClientRect();return {x:b.x+b.width*.5,y:b.y+b.height*.6}})()");
      if(mobile){
        await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pos]});
        await cdp("Input.dispatchTouchEvent",{type:"touchMove",touchPoints:[{x:pos.x+38,y:pos.y-12}]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
        // Chrome can classify a second touch only 5 ms after a drag as the same gesture and suppress its click.
        // Leave time for a finger to reach the remote Stock rack control before the next trusted tap.
        await new Promise(resolve=>setTimeout(resolve,350));
      }else{
        await cdp("Input.dispatchMouseEvent",{type:"mousePressed",button:"left",clickCount:1,...pos});
        await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",buttons:1,x:pos.x+38,y:pos.y-12});
        await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",button:"left",x:pos.x+38,y:pos.y-12});
      }
      const cam=await evaluate("inspectPalletRack().orbit.camera");
      d.camera_drag_m=Math.hypot(...cam.slice(0,3).map((x,i)=>x-d.geometry.orbit.camera[i]));
      if(mobile&&id==="F-N1-L1-B4"){
        const xy=await evaluate(`(async()=>{const e=document.getElementById("rackHome");e.scrollIntoView({block:"center",behavior:"instant"});
          await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));const b=e.getBoundingClientRect();
          return {x:b.x+b.width/2,y:b.y+b.height/2}})()`);
        await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});
        await cdp("Input.dispatchTouchEvent",{type:"touchMove",touchPoints:[{x:xy.x+82,y:xy.y}]});
        await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
        await new Promise(resolve=>setTimeout(resolve,350));
        v.cancelled_camera_drag=await evaluate("inspectPalletRack().view==='orbit'");
      }
      if(!mobile&&id==="F-N2-L3-B5")await screen("orbit.jpg");
    }
    const last="F-N2-L3-B5";
    await photoMode("carry",last);await tap("orbitView");v.start_index=await evaluate("inspectPalletRack().index");
    await tap("play");await until(()=>evaluate("inspectPalletRack().index>"+(v.start_index+3)),"measured moving links");
    await tap("play");v.playback=await evaluate(snap);dynamicFrame(v.playback,last);
    v.pause_stable=await evaluate("new Promise(r=>{const s=inspectPalletRack().seq;setTimeout(()=>r(s===inspectPalletRack().seq),160)})");
    await tap("sourceShapes");v.source_shapes=await evaluate("inspectPalletRack().orbit.sourceShapes===true");await tap("sourceShapes");
    await evaluate("document.getElementById('scrub').focus()");
    for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"End",code:"End",windowsVirtualKeyCode:35});
    await until(()=>evaluate("inspectPalletRack().index===+document.getElementById('scrub').max"),"keyboard last sample");
    v.keyboard_end=await evaluate("document.getElementById('phase').textContent==='PARKED'");
    await tap("filmView");await until(()=>evaluate("inspectPalletRack().view==='film'&&document.getElementById('film').readyState>=2"),"registered four-times film");
    await evaluate("document.getElementById('scrub').focus()");
    for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"Home",code:"Home",windowsVirtualKeyCode:36});
    await until(()=>evaluate("inspectPalletRack().seq===1&&!document.getElementById('film').seeking"),"start of registered film");
    await tap("play");await until(()=>evaluate("!document.getElementById('film').paused&&inspectPalletRack().index>8"),"decoded four-times sequence");
    v.film=await evaluate(`new Promise(r=>{const e=document.getElementById("film");e.requestVideoFrameCallback((_,m)=>requestAnimationFrame(()=>{const s=new URL(e.currentSrc).pathname;r({media_time:m.mediaTime,sample:${snap},file:s.slice(s.lastIndexOf("/results/")+1),width:e.videoWidth})}))})`);
    await tap("play");v.film.paused=await evaluate("new Promise(r=>{const seq=inspectPalletRack().seq;setTimeout(()=>r(document.getElementById('film').paused&&inspectPalletRack().seq===seq),140)})");
    const beforePlot=await evaluate("inspectPalletRack().seq"),expectedPlotURL=await evaluate("document.getElementById('stabilityPlot').href");
    await tap("stabilityPlot");
    const plotTab=await until(async()=>(await cdp("Target.getTargets")).targetInfos.find(t=>t.type==="page"&&t.url===expectedPlotURL),"separate stability chart");
    const decodedPlot=await evaluate(`(async()=>{const img=new Image();img.src=document.getElementById("stabilityPlot").href;await img.decode();
      const s=new URL(img.src).pathname;return {size:[img.naturalWidth,img.naturalHeight],file:s.slice(s.lastIndexOf("/results/")+1)} })()`);
    v.plot_open={...decodedPlot,opened:true,main_held:await evaluate("inspectPalletRack().slot==='F-N2-L3-B5'&&inspectPalletRack().seq==="+beforePlot)};
    await cdp("Target.closeTarget",{targetId:plotTab.targetId});
    v.trusted_events=await evaluate("trustedRack");v.overflow=await evaluate("Math.max(0,document.documentElement.scrollWidth-innerWidth)");
  }
  assert.deepEqual(exceptions,[]);
});
await stored(proof);await writeFile(path.join(output,"browser.json"),JSON.stringify(proof,null,2)+"\n");
console.log("PASS all 30 physical addresses, selected RGB shutters and measured 3D transformations on Chrome");
