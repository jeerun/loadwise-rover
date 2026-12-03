// Compare the live browser cameras at matched, independently dispatched forklift poses.
// PYTHON CHROME STAGED_URL baseline|candidate [OUT] ; --check [OUT] verifies saved observations.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {deflateSync,inflateSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,url,edition,path]=process.argv.slice(2);
const folder=(python==="--check"?chrome:path)||"results/endurance-review/twin-mobile-pick/paired-optics";
const digest=b=>createHash("sha256").update(b).digest("hex");
const read=async name=>JSON.parse(await readFile(name));
const native=await read("results/endurance-v2/square-dispatch/report.json");
const ids=["forklift","forklift-2"],sequences=[99,65];
const times=[12,16];
const historicalRevision="8e9ce5fdf6442a2566316317add6491ed1be79d4";
const historicalManifest="a52f1f70cd3344d0e017bdd588e4a324a6ec75072413bde558abd18bef9e2012";
const historicalCameraManifest="238232a69ec8ecddf2a66ecf5c2170037fa277a336894fe4e1321707b5893188";
const archivedPages=["Run-Forklifts.html","paired-dispatch.js"];
const slug=t=>String(t).padStart(2,"0")+"s";
function assertRoute(id,xy){
  const route=native.cases.find(c=>c.seq===sequences[ids.indexOf(id)]);
  assert.ok(route.xy_m.slice(1).some(([x,y],i)=>{
    const [x0,y0]=route.xy_m[i],dx=x-x0,dy=y-y0;
    const t=Math.min(1,Math.max(0,((xy[0]-x0)*dx+(xy[1]-y0)*dy)/(dx*dx+dy*dy)));
    return Math.hypot(x0+t*dx-xy[0],y0+t*dy-xy[1])<1e-6;
  }),"On its own admitted route: "+id);
}
const pixels=shot=>inflateSync(Buffer.from(shot.rgb48x24_zlib,"base64"));
function difference(a,b){
  const l=pixels(a),r=pixels(b);assert.equal(l.length,48*24*3);assert.equal(l.length,r.length);
  let total=0,changed=0;
  for(let i=0;i<l.length;i+=3){
    const d=[0,1,2].map(k=>Math.abs(r[i+k]-l[i+k]));total+=d[0]+d[1]+d[2];
    if(Math.max(...d)>=8)changed++;
  }
  return {mean_abs_rgb:total/l.length,pixels_delta8:changed/(l.length/3)};
}
function matched(before,after){
  const result={};
  for(const time of times){
    result[time]={};
    for(const id of ids){
      const a=before.samples[time].registered[id],b=after.samples[time].registered[id];
      for(const key of ["xy_m","eye_m","forward","local_mount_m","heading_rad","pitch_rad","width","height"]){
        assert.deepEqual(a[key],b[key],"Matched projection "+id+" "+key);
      }
      const value=difference(a,b);
      assert.ok(value.pixels_delta8>0.10,"Change visible over a substantial part of "+id+" at "+time);
      result[time][id]=value;
    }
  }
  return result;
}
async function verify(r){
  assert.equal(r.schema,"loadwise-paired-optics/1");assert.equal(r.native_run,native.run_id);
  assert.match(r.manifest_sha256,/^[0-9a-f]{64}$/);
  if(r.edition==="baseline"){assert.equal(r.historical_revision,historicalRevision);assert.equal(r.manifest_sha256,historicalManifest);}
  assert.deepEqual(r.viewport,[1440,900]);assert.deepEqual(r.errors,[]);
  for(const t of times){
    const s=r.samples[t];assert.ok(Math.abs(s.solver.time_s-t)<1e-7);
    for(const [i,id] of ids.entries()){
      const actor=s.solver.vehicles.find(v=>v.id===id);
      assert.deepEqual([actor.state,actor.seq,actor.authority,actor.mass_kg],["Moving",sequences[i],"RECORDED_QNX",33]);
      assertRoute(id,actor.xy);
      for(const frame of [s.registered[id],s.onscreen[id]]){
        assert.equal(frame.vehicle,id);assert.ok(Math.abs(frame.elapsed_s-t)<1e-7);
        assert.deepEqual(frame.xy_m,actor.xy);assert.ok(frame.luma_sd>8&&frame.colors>30,"Nonblank lens "+id);
        assert.ok(frame.width>=350&&frame.height>=150&&frame.eye_m.every(Number.isFinite));
      }
      assert.deepEqual([s.registered[id].width,s.registered[id].height],[768,384]);
      assert.equal(s.repeat_delta[id].mean_abs_rgb,0,"Paused optical projection is stable across successive renders");
    }
    assert.notEqual(s.registered[ids[0]].rgb48x24_zlib,s.registered[ids[1]].rgb48x24_zlib);
  }
  for(const m of r.cadence.lenses){
    assert.ok(m.samples>=3&&m.sim_seconds>0&&m.interval_median_ms>0&&m.interval_p95_ms>0);
    assert.ok(m.blank_samples===0 && m.min_luma_sd>8,"No blank sampled moving frame");
    assert.equal(m.isolated_flashes,0,"No isolated full-field brightness spikes in the moving sample");
  }
  const expectedPhotos=[r.edition+"-two-front-12s.jpg"];
  if(r.edition==="candidate")expectedPhotos.push("candidate-tracking-opening.jpg","candidate-expanded-forklift-16s.jpg",...ids.map(id=>"candidate-chase-"+id+"-16s.jpg"));
  assert.deepEqual(Object.keys(r.photos).sort(),expectedPhotos.sort());
  for(const [file,hash] of Object.entries(r.photos))assert.equal(digest(await readFile(join(folder,file))),hash);
  if(r.edition==="candidate"){
    assert.equal(r.motion_preference,"no-preference");assert.equal(r.reduced_starts_map,true);assert.equal(r.reduced_opt_in,true);
    // These equal-pose images precede the continuous steering model. Keep the full
    // numerical and pixel checks, including the deployed bytes from that revision.
    assert.equal(r.manifest_sha256,historicalCameraManifest);
    if(python!=="--check"){
      const frozen=await read("results/endurance-review/twin-mobile-pick/paired-optics/candidate.json");
      assert.deepEqual(r.served,frozen.served,"The camera comparison uses the archived served assets");
    }
    assert.equal(r.opens_in_tracking,true);assert.equal(r.opening_chase.vehicle,"forklift");
    assert.ok(r.opening_chase.width>=550 && r.opening_chase.luma_sd>8);
    assert.equal(r.expanded.vehicle,"forklift");assert.ok(Math.abs(r.expanded.elapsed_s-16)<1e-7);
    assert.ok(r.expanded.height>r.chase.forklift.height*1.4 && r.expanded.luma_sd>8 && r.chase_restored);
    assert.deepEqual(Object.keys(r.chase).sort(),ids.slice().sort());
    for(const id of ids){
      const shot=r.chase[id];assert.equal(shot.vehicle,id);assert.ok(shot.luma_sd>8&&shot.width>=550);
      const lens=r.samples[16].registered[id];
      assert.ok(Math.hypot(...shot.eye_m.map((v,i)=>v-lens.eye_m[i]))>0.5,"Chase eye outside front mount");
      assert.deepEqual(shot.xy_m,lens.xy_m);
    }
  }
}

// Read the encoder's actual movie and track headers. The workstation's ffprobe is only needed
// when capturing. Teammates and CI can validate the stored film and its source digests in Node.
function childBox(bytes,kind){
  for(let p=0;p+8<=bytes.length;){
    const n=bytes.readUInt32BE(p);
    assert.ok(n>=8&&p+n<=bytes.length,"Valid MP4 box");
    if(bytes.toString("ascii",p+4,p+8)===kind)return bytes.subarray(p+8,p+n);
    p+=n;
  }
  assert.fail("Missing MP4 box "+kind);
}
async function verifyFilm(candidate){
  const r=await read(join(folder,"factory-run-capture.json"));
  assert.equal(r.schema,"loadwise-factory-browser-film/1");assert.equal(r.file,"LoadWise-factory-run.mp4");
  assert.equal(r.poster,"factory-run-poster.jpg");assert.equal(r.manifest_sha256,candidate.manifest_sha256);
  assert.equal(r.source_document,"submission/Run-Forklifts.html");assert.equal(r.native_run,native.run_id);
  assert.deepEqual(r.route_evidence.sequences,sequences);assert.equal(r.route_evidence.path,"results/endurance-v2/square-dispatch/wire.json.gz");
  assert.equal(digest(await readFile(r.route_evidence.path)),r.route_evidence.sha256);
  const film=await readFile(join(folder,r.file));
  assert.equal(film.length,r.bytes);assert.ok(film.length<25*1024*1024);assert.equal(digest(film),r.sha256);
  assert.equal(digest(await readFile(join(folder,r.poster))),r.poster_sha256);
  const moov=childBox(film,"moov"),trak=childBox(moov,"trak"),track=childBox(trak,"tkhd"),mdia=childBox(trak,"mdia");
  const stbl=childBox(childBox(mdia,"minf"),"stbl"),mvhd=childBox(moov,"mvhd");
  assert.equal(childBox(mdia,"hdlr").toString("ascii",8,12),"vide");
  assert.equal(childBox(stbl,"stsd").toString("ascii",12,16),"avc1");assert.equal(r.codec,"h264");
  const dimensions=[track.readUInt32BE(track.length-8)/65536,track.readUInt32BE(track.length-4)/65536];
  assert.deepEqual(r.dimensions,dimensions);assert.deepEqual(dimensions,[1600,900]);
  assert.equal(childBox(stbl,"stsz").readUInt32BE(8),r.actual_frames);
  const mediaHeader=childBox(mdia,"mdhd");
  assert.equal(mediaHeader[0],0);assert.equal(mvhd[0],0);
  const duration=mediaHeader.readUInt32BE(16)/mediaHeader.readUInt32BE(12);
  const movieDuration=mvhd.readUInt32BE(16)/mvhd.readUInt32BE(12);
  assert.ok(duration>=12&&duration<=18);assert.equal(duration,r.duration_s);
  assert.ok(movieDuration>=duration&&movieDuration-duration<.1,"Container and media clocks agree within a captured frame interval");
  assert.ok(Math.abs(r.mean_compositor_fps-(r.actual_frames-1)/duration)<.2);
  assert.deepEqual(r.samples.map(f=>f.view),["poster","truck-02","fronts","map"]);
  assert.equal(r.samples[0].decoded_jpeg_sha256,r.poster_sha256);
  for(const f of r.samples){assert.match(f.source_jpeg_sha256,/^[0-9a-f]{64}$/);assert.ok(f.source_frame_ms>=f.seek_s*1000&&f.source_frame_ms<duration*1000);}
  assert.equal(r.marks.length,4);
  for(const [index,m] of r.marks.entries()){
    assert.ok(m.video_s>=0&&m.video_s<duration&&(index===0||m.video_s>r.marks[index-1].video_s));
    assert.equal(m.s.rate,1);assert.deepEqual(m.s.rows.map(row=>row.seq),sequences);
    assert.deepEqual(m.s.trucks.map(v=>v.id),ids);
    for(const v of m.s.trucks){assertRoute(v.id,v.xy);if(index<2)assert.equal(v.state,"Moving");}
  }
}

// Keep normal RAF scheduling in both documents. Feed only the fleet integrator fixed timestamps so
// the real order admission, pick delays, turns and cameras can be compared at the same simulation time.
function testClock(){
  if(!location.pathname.endsWith("/Fleet-Orders.html"))return;
  const request=window.requestAnimationFrame.bind(window);
  const clock=window.opticsClock={stamp:1000,target:1000,real:false,matched:0};
  let previousReal;
  window.requestAnimationFrame=function(fn){
    if(fn.name!=="animate"||!Function.prototype.toString.call(fn).includes("model.update(dt)"))return request(fn);
    return request(now=>{
      clock.matched++;
      if(clock.real&&previousReal!=null)clock.stamp+=Math.max(0,now-previousReal);
      else if(!clock.real)clock.stamp=Math.min(clock.stamp+100,clock.target);
      previousReal=now;fn(clock.stamp);
    });
  };
}
function samplePixels(canvas){
  const view=JSON.parse(canvas.dataset.cameraSample);
  const thumb=document.createElement("canvas");thumb.width=48;thumb.height=24;
  const ctx=thumb.getContext("2d",{willReadFrequently:true});ctx.drawImage(canvas,0,0,48,24);
  const bytes=ctx.getImageData(0,0,48,24).data,rgb=[],colors=new Set();let sum=0,squares=0;
  for(let i=0;i<bytes.length;i+=4){
    const r=bytes[i],g=bytes[i+1],b=bytes[i+2],y=.2126*r+.7152*g+.0722*b;
    rgb.push(r,g,b);colors.add((r>>3)*1024+(g>>3)*32+(b>>3));sum+=y;squares+=y*y;
  }
  return {...view,width:canvas.width,height:canvas.height,colors:colors.size,
    mean_luma:sum/(48*24),luma_sd:Math.sqrt(Math.max(0,squares/(48*24)-(sum/(48*24))**2)),rgb};
}
function pack(frame){
  const {rgb,...rest}=frame;
  return {...rest,rgb48x24_zlib:deflateSync(Buffer.from(rgb)).toString("base64")};
}
async function record(){
  assert.ok(["baseline","candidate"].includes(edition),"Choose baseline or candidate");
  const root=new URL(url.endsWith("/")?url:url+"/");
  assert.ok(["127.0.0.1","localhost","[::1]"].includes(root.hostname),"Use a loopback staged release");
  const manifestBody=Buffer.from(await(await fetch(new URL("manifest.json",root))).arrayBuffer());
  const manifest=JSON.parse(manifestBody);
  const report={schema:"loadwise-paired-optics/1",edition,native_run:native.run_id,viewport:[1440,900],
    methodology:"Two ordinary form orders. Solver RAF time held for paired optical samples; real RAF pace for cadence. Native route admissions with browser kinematics.",
    served:{},manifest_sha256:digest(manifestBody),samples:{},photos:{}};
  if(edition==="baseline"){assert.equal(report.manifest_sha256,historicalManifest);report.historical_revision=historicalRevision;}
  else assert.equal(report.manifest_sha256,historicalCameraManifest,"Use the historical optical release to reproduce this matched-pose comparison");
  const servedFiles=edition==="candidate"?[...archivedPages,"paired-camera-layout.json","paired-optics.min.js"]:archivedPages;
  for(const name of [...servedFiles,"Fleet-Orders.html"].map(s=>"submission/"+s)){
    report.served[name]=manifest.files[name].sha256;
    assert.equal(digest(Buffer.from(await(await fetch(new URL(name,root))).arrayBuffer())),report.served[name]);
  }
  await mkdir(folder,{recursive:true});
  await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
    report.browser=info.product;
    await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
    await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"no-preference"}]});
    report.motion_preference=await evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches ? 'reduce' : 'no-preference'");
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+testClock.toString()+")()"});
    await cdp("Page.navigate",{url:new URL("submission/Run-Forklifts.html",root).href});
    await until(()=>evaluate("document.body?.dataset.pair==='ready'"),"ordinary paired dispatch",90000);
    const solver=()=>evaluate(`(()=>{const s=pairFloor.contentWindow.squareFleetInspection();return {time_s:s.time_s,
      vehicles:s.vehicles.filter(v=>v.kind==='forklift').map(v=>({id:v.id,state:v.state,seq:v.seq,authority:v.authority,xy:v.xy,mass_kg:v.cargo_aboard?.mass_kg}))}})()`);
    assert.ok(await evaluate("pairFloor.contentWindow.opticsClock.matched>0 && pairFloor.contentWindow.squareFleetInspection().time_s===0"),"Matched clock enabled before order admission");
    async function press(id){
      const xy=await evaluate(`(()=>{const e=document.getElementById(${JSON.stringify(id)});if(!e||e.disabled)return null;
        e.scrollIntoView({block:'nearest',behavior:'instant'});const b=e.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;
        return e.contains(document.elementFromPoint(x,y))?{x,y}:null})()`);
      assert.ok(xy,"Visible control "+id);
      for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...xy,button:"left",clickCount:1});
    }
    async function photo(label){
      const file=edition+"-"+label+".jpg";
      const img=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");
      await writeFile(join(folder,file),img);report.photos[file]=digest(img);
    }
    async function trackingSample(){
      // This camera renders directly to a WebGL canvas without retaining its back buffer.
      // Read the presented viewport. Its central 80% excludes labels and buttons.
      const pose=await evaluate(`(()=>{const c=trackingCanvas,b=c.getBoundingClientRect();
        return {sample:JSON.parse(c.dataset.cameraSample),width:c.width,height:c.height,
          clip:{x:b.left+b.width*.1,y:b.top+b.height*.1,width:b.width*.8,height:b.height*.8,scale:.25}}})()`);
      const {data}=await cdp("Page.captureScreenshot",{format:"png",clip:pose.clip});
      const frame=await evaluate(`(async()=>{const img=new Image();img.src='data:image/png;base64,'+${JSON.stringify(data)};await img.decode();
        const c=document.createElement('canvas');c.width=img.naturalWidth;c.height=img.naturalHeight;
        c.dataset.cameraSample=${JSON.stringify(JSON.stringify(pose.sample))};c.getContext('2d').drawImage(img,0,0);
        return (${samplePixels.toString()})(c)})()`);
      return pack({...frame,width:pose.width,height:pose.height,pixel_source:"center 80% of composited camera viewport"});
    }
    if(edition==="candidate"){
      report.opens_in_tracking=await until(()=>evaluate(`(()=>{const c=document.getElementById('trackingCanvas');
        return document.getElementById('trackingRoom')?.checkVisibility() && c?.dataset.cameraStatus==='ready' &&
          JSON.parse(c.dataset.cameraSample||'null')?.vehicle==='forklift'})()`),"initial moving-scene inspection view",20000).catch(async error=>{
          console.error("Tracking start",await evaluate("({state:document.body.dataset.pair,disabled:pairTracking.disabled,room:trackingRoom.hidden,notice:trackingError.textContent,surface:trackingCanvas.dataset.cameraStatus})"));
          throw error;
        });
      report.opening_chase=await trackingSample();
      await photo("tracking-opening");
    }
    if(await evaluate("document.getElementById('pairLenses').hidden"))await press("pairCameras");
    async function sampleCanvases(registered){
      return evaluate(`(()=>{const sample=${samplePixels.toString()};let canvases;
        if(${registered}){
          canvases=['forklift','forklift-2'].map(vehicle=>{const c=document.createElement('canvas');c.dataset.vehicle=vehicle;c.width=768;c.height=384;return c});
          const count=pairFloor.contentWindow.renderFleetVehicleCameras(canvases.map(canvas=>({canvas,vehicle:canvas.dataset.vehicle})));
          if(count!==2)throw Error('Registered cameras unavailable');
        }else canvases=[...document.querySelectorAll('#pairLenses canvas')];
        return Object.fromEntries(canvases.map(c=>[c.dataset.vehicle,sample(c)]));})()`);
    }
    for(const time of times){
      // The real selected rate is 4x, so 250 ms on its RAF clock is one second in the store.
      await evaluate("pairFloor.contentWindow.opticsClock.target="+(1000+time*250));
      await until(()=>evaluate(`[...document.querySelectorAll('#pairLenses canvas')].every(c=>c.dataset.cameraStatus==='ready' && Math.abs(JSON.parse(c.dataset.cameraSample).elapsed_s-${time})<1e-7)`),"both cameras at "+time+" s",90000);
      const s=report.samples[time]={solver:await solver(),registered:{},onscreen:{},repeat_delta:{}};
      for(const kind of ["registered","onscreen"]){
        const sample=await sampleCanvases(kind==="registered");
        for(const id of ids)s[kind][id]=pack(sample[id]);
      }
      const repeat=await sampleCanvases(true);
      for(const id of ids)s.repeat_delta[id]=difference(s.registered[id],pack(repeat[id]));
      if(time===12)await photo("two-front-"+slug(time));
    }
    if(edition==="candidate"){
      await press("pairTracking");
      report.chase={};
      for(const id of ids){
        const choice=await evaluate(`(()=>{const e=document.getElementById('trackingVehicle');
          if(!e || ![...e.options].some(o=>o.value===${JSON.stringify(id)}))return false;
          e.value=${JSON.stringify(id)};e.dispatchEvent(new Event('change',{bubbles:true}));return true})()`);
        assert.ok(choice,"Available tracking vehicle "+id);
        await until(()=>evaluate(`(()=>{const c=document.getElementById('trackingCanvas'),s=JSON.parse(c?.dataset.cameraSample||'null');
          return document.getElementById('trackingRoom')?.checkVisibility() && s?.vehicle===${JSON.stringify(id)} && Math.abs(s.elapsed_s-16)<1e-7})()`),"tracking "+id,40000);
        report.chase[id]=await trackingSample();
        await photo("chase-"+id+"-"+slug(16));
        if(id==="forklift"){
          await press("trackExpand");
          const originalHeight=report.chase[id].height;
          await until(()=>evaluate(`trackingRoom.hasAttribute('data-large') && trackingCanvas.height>${originalHeight}*1.4 && trackingCanvas.dataset.cameraStatus==='ready'`),"larger actual tracking surface");
          report.expanded=await trackingSample();
          await photo("expanded-forklift-"+slug(16));
          for(const type of ["rawKeyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
          report.chase_restored=await until(()=>evaluate(`!trackingRoom.hasAttribute('data-large') && !trackingRoom.hidden && trackingCanvas.height===${originalHeight}`),"Escape restores the tracking camera with factory map");
        }
      }
      await press("pairCameras");
      await until(()=>evaluate("!document.getElementById('pairLenses').hidden"),"onboard views restored for moving-frame measurement");
    }
    await evaluate("pairFloor.contentWindow.opticsClock.real=true");
    report.cadence=await evaluate(`(async()=>{
      const sample=${samplePixels.toString()},els=[...document.querySelectorAll('#pairLenses canvas')];
      const tracks=els.map(()=>[]);let start=performance.now();
      await new Promise(done=>{function watch(now){
        for(const [i,c] of els.entries()){
          const f=JSON.parse(c.dataset.cameraSample),rows=tracks[i],prev=rows.at(-1);
          if(!prev||prev.frame!==f.frame){const p=sample(c);rows.push({now,frame:f.frame,time:f.elapsed_s,sd:p.luma_sd,y:p.mean_luma})}
        }
        if(now-start>4500)done();else requestAnimationFrame(watch);
      }requestAnimationFrame(watch)});
      return {duration_ms:Math.round(performance.now()-start),lenses:tracks.map((rows,i)=>{
        const gaps=rows.slice(1).map((r,j)=>r.now-rows[j].now).sort((a,b)=>a-b);
        const q=p=>gaps[Math.floor((gaps.length-1)*p)];
        // Flag a whole-view flash that lasts just one sampled frame. Sustained changes on turns are expected.
        const flashes=rows.slice(1,-1).filter((r,j)=>Math.abs(r.y-rows[j].y)>64 &&
          Math.abs(r.y-rows[j+2].y)>64 && Math.abs(rows[j].y-rows[j+2].y)<24).length;
        return {vehicle:els[i].dataset.vehicle,samples:rows.length,sim_seconds:rows.at(-1).time-rows[0].time,
          interval_median_ms:q(.5),interval_p95_ms:q(.95),min_luma_sd:Math.min(...rows.map(r=>r.sd)),
          blank_samples:rows.filter(r=>r.sd<=8).length,isolated_flashes:flashes,width:els[i].width,height:els[i].height};})};
    })()`);
    if(edition==="candidate"){
      await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
      await cdp("Page.navigate",{url:new URL("submission/Run-Forklifts.html",root).href});
      await until(()=>evaluate("document.body?.dataset.pair==='ready'"),"reduced-motion paired dispatch",60000);
      report.reduced_starts_map=await evaluate("matchMedia('(prefers-reduced-motion:reduce)').matches && trackingRoom.hidden && pairLenses.hidden");
      await press("pairTracking");
      report.reduced_opt_in=await until(()=>evaluate("!trackingRoom.hidden && trackingCanvas.dataset.cameraStatus==='ready'"),"reduced-motion explicit tracking view",30000);
    }
    report.errors=[...exceptions];
  });
  if(edition==="candidate")report.matched_changes=matched(await read(join(folder,"baseline.json")),report);
  await verify(report);
  await writeFile(join(folder,edition+".json"),JSON.stringify(report,null,2)+"\n");
  console.log("PASS",edition,report.cadence);
}

if(python==="--check"){
  // Immutable originals from a469b2c00fe94e039bb453915fd4ebebadd811b6.
  for(const [file,hash] of Object.entries({
    "baseline.json":"c12618c66922b4af33cc4551e65cb1e3d7f09c8056015bd565d15b48e8cd0c4c",
    "candidate.json":"1792770990b2ab7455750fa531e2cfc1c01e7816aec03fdc37c9a251fe70bdb0",
    "factory-run-capture.json":"d74f6856c9697d2e6dcf330403341402cd43d66d439491e9d0de91edc1d8b57c"
  }))assert.equal(digest((await readFile(join(folder,file),"utf8")).replaceAll("\r\n","\n")),hash,file);
  const baseline=await read(join(folder,"baseline.json")),candidate=await read(join(folder,"candidate.json"));
  await verify(baseline);await verify(candidate);assert.deepEqual(matched(baseline,candidate),candidate.matched_changes);
  await verifyFilm(candidate);console.log("PASS matched paired cameras and compositor film");
}else await record();
