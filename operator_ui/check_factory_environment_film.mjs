// Capture controls for the operator film, plus portable checks of the saved movie and source records.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {gunzipSync} from "node:zlib";
import {until} from "./chromium.mjs";
import {environmentSource} from "./factory_environment_source.mjs";

export async function inspectEnvironmentFilm(evaluate){
  return evaluate(`(()=>{
    const w=pairFloor.contentWindow, s=w.squareFleetInspection(), d=w.document;
    const sample=c=>{
      const a=JSON.parse(c.dataset.cameraSample||"null");
      return a && {vehicle:a.vehicle,elapsed_s:a.elapsed_s,xy_m:a.xy_m,eye_m:a.eye_m,forward:a.forward};
    };
    return {mode:s.mode,section:s.section,section_anchor:s.section_anchor_xy_m,
      projection:!trackingRoom.hidden?"tracking":!pairLenses.hidden?"fronts":"map",
      large:trackingRoom.hasAttribute("data-large"),
      environment:d.documentElement.dataset.factoryEnvironment,
      motion_source:s.physical_motion_source, native_source:s.route_source,
      wire:[...d.querySelectorAll("#fleetWireConsole code")].map(e=>e.textContent.trim()),
      cameras:!trackingRoom.hidden?[sample(trackingCanvas)]:!pairLenses.hidden?[...pairLenses.querySelectorAll("canvas")].map(sample):[]};
  })()`);
}

export async function filmFactoryFloor({cdp,evaluate,click,mark,untilScreen}){
  await mark("Whole factory · two deliveries");
  await untilScreen(3.15);
  await evaluate("pairFloor.contentDocument.getElementById('fleetSection').focus({preventScroll:true})");
  // D is the initial letter of the ordinary 'D · Packing' option.
  for(const type of ["keyDown","keyUp"])
    await cdp("Input.dispatchKeyEvent",{type,key:"d",code:"KeyD",text:type==="keyDown"?"d":"",windowsVirtualKeyCode:68});
  await until(()=>evaluate("pairFloor.contentWindow.squareFleetInspection().section==='D'"),"focus Packing D from the map",2500);
  await mark("Packing D · section map");
  await untilScreen(6.45);
  await click("#pairTracking");await click("#trackExpand");
  await until(()=>evaluate("trackingRoom.hasAttribute('data-large') && trackingCanvas.height>800 && trackingCanvas.dataset.cameraStatus==='ready' && Math.abs(JSON.parse(trackingCanvas.dataset.cameraSample).elapsed_s-pairFloor.contentWindow.squareFleetInspection().time_s)<.30"),"current expanded tracking camera");
  await mark("Forklift 01 · exterior tracking");
  await untilScreen(11.8);
  for(const type of ["rawKeyDown","keyUp"])
    await cdp("Input.dispatchKeyEvent",{type,key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
  await click("#pairCameras");
  await until(()=>evaluate("!pairLenses.hidden && [...pairLenses.querySelectorAll('canvas')].every(c=>c.dataset.cameraStatus==='ready')"),"both independently rendered front cameras");
  await mark("Onboard · both working vehicles");
  await untilScreen(16.25);
}

const sha=b=>createHash("sha256").update(b).digest("hex");
// Read the registered H.264 track without requiring FFmpeg to inspect the delivered file.
function box(bytes,type){
  for(let i=0;i<bytes.length;){
    const n=bytes.readUInt32BE(i);assert.ok(n>=8&&i+n<=bytes.length);
    if(bytes.toString("ascii",i+4,i+8)===type)return bytes.subarray(i+8,i+n);
    i+=n;
  }
  assert.fail("Missing MP4 box "+type);
}
function timestamps(table){
  const values=[];
  for(let p=8;p<table.length;p+=8){
    const count=table.readUInt32BE(p),value=table[0]===1?table.readInt32BE(p+4):table.readUInt32BE(p+4);
    for(let i=0;i<count;i++)values.push(value);
  }
  return values;
}
async function verify(folder){
  const read=async name=>JSON.parse(await readFile(name));
  const movie=await read(join(folder,"factory-run-capture.json")), receipt=await read(join(folder,"candidate.json"));
  assert.equal(movie.schema,"loadwise-factory-environment-film/1");
  assert.equal(movie.manifest_sha256,receipt.manifest_sha256);
  assert.equal(movie.environment_sha256,receipt.environment_sha256);
  assert.equal(movie.drive_application_sha256,receipt.application);
  assert.equal(movie.native_run,receipt.native_run);
  assert.equal(await environmentSource(await readFile(join(folder,"factory-run-capture.json"))),movie.environment_sha256);
  const site=await read("sim/factory_square.json"), journal="results/endurance-v2/square-dispatch/wire.json.gz";
  const archived=await readFile(journal), rows=JSON.parse(gunzipSync(archived));
  assert.equal(movie.route_evidence.path,journal);assert.equal(movie.route_evidence.sha256,sha(archived));
  assert.deepEqual(movie.route_evidence.sequences,[99,65]);
  const replies=movie.route_evidence.sequences.map(seq=>rows.find(p=>p.command.startsWith("LWSQ1 C "+movie.native_run+" "+seq+" ADMIT ")));
  assert.ok(replies.every(Boolean),"Native QNX route exchanges");
  assert.equal(movie.file,"LoadWise-factory-floor.mp4");assert.equal(movie.poster,"factory-run-poster.jpg");
  const bytes=await readFile(join(folder,movie.file));
  assert.equal(movie.sha256,sha(bytes));assert.equal(movie.bytes,bytes.length);assert.ok(bytes.length<25*1024*1024);
  assert.equal(movie.poster_sha256,sha(await readFile(join(folder,movie.poster))));
  const moov=box(bytes,"moov"),clock=box(moov,"mvhd"),track=box(moov,"trak"),header=box(track,"tkhd"),media=box(track,"mdia");
  assert.deepEqual([header.readUInt32BE(header.length-8)/65536,header.readUInt32BE(header.length-4)/65536],movie.dimensions);
  assert.deepEqual(movie.dimensions,[1600,900]);assert.equal(movie.codec,"h264");
  const stbl=box(box(media,"minf"),"stbl"),mdhd=box(media,"mdhd");
  assert.equal(box(stbl,"stsd").toString("ascii",12,16),"avc1");assert.equal(box(stbl,"stsz").readUInt32BE(8),movie.actual_frames);
  assert.equal(mdhd[0],0);assert.equal(clock[0],0);
  assert.equal(clock.readUInt32BE(16)/clock.readUInt32BE(12),movie.duration_s);
  assert.ok(movie.duration_s>=12&&movie.duration_s<=18&&movie.actual_frames>=100);
  const offsets=timestamps(box(stbl,"ctts")), durations=timestamps(box(stbl,"stts"));
  assert.equal(offsets.length,movie.actual_frames);assert.equal(durations.length,movie.actual_frames);
  let decodeTime=0;
  const pts=durations.map((ticks,i)=>{const shown=decodeTime+offsets[i];decodeTime+=ticks;return shown;}).sort((a,b)=>a-b);
  assert.equal(decodeTime,mdhd.readUInt32BE(16));
  // B-frame decoding starts before presentation. The edit list maps the first shown
  // shutter to movie time zero and expresses the playable duration in movie-clock ticks.
  const edit=box(box(track,"edts"),"elst");
  assert.equal(edit[0],0);assert.equal(edit.readUInt32BE(4),1);assert.equal(edit.readUInt32BE(8),clock.readUInt32BE(16));
  assert.equal(edit.readInt32BE(12),pts[0]);assert.equal(edit.readUInt32BE(16),65536);
  const timeScale=mdhd.readUInt32BE(12), gaps=pts.slice(1).map((p,i)=>(p-pts[i])*1000/timeScale).sort((a,b)=>a-b);
  assert.equal(gaps[Math.floor(gaps.length/2)],movie.interval_p50_ms);
  assert.equal(gaps[Math.floor(gaps.length*.95)],movie.interval_p95_ms);
  assert.deepEqual(movie.marks.map(m=>m.s.view.projection),["map","map","tracking","fronts"]);
  assert.deepEqual(movie.marks.slice(0,2).map(m=>m.s.view.section),[null,"D"]);
  assert.deepEqual(movie.marks[1].s.view.section_anchor,site.departments.find(d=>d.id==="D").anchor_xy_m);
  assert.equal(movie.marks[2].s.view.large,true);
  assert.deepEqual(movie.marks[2].s.view.cameras.map(c=>c.vehicle),["forklift"]);
  assert.deepEqual(movie.marks[3].s.view.cameras.map(c=>c.vehicle),["forklift","forklift-2"]);
  assert.deepEqual(movie.samples.map(s=>s.view),["map","section","poster","fronts"]);
  for(const [i,m] of movie.marks.entries()){
    const v=m.s.view, start=m.video_s, end=movie.marks[i+1]?.video_s??movie.duration_s;
    assert.ok(start>=0&&start<end);
    assert.equal(m.s.rate,1);assert.equal(v.mode,"orbit");assert.equal(v.environment,"industrial-floor/1");
    assert.equal(v.motion_source,"browser kinematics");assert.equal(v.native_source,movie.native_run);
    assert.deepEqual(m.s.rows.map(r=>r.seq),[99,65]);assert.ok(m.s.trucks.every(t=>t.state==="Moving"));
    for(const p of replies)assert.ok(v.wire.includes(p.request.trim())&&v.wire.includes(p.command.trim()));
    for(const camera of v.cameras){
      const truck=m.s.trucks.find(t=>t.id===camera.vehicle);
      assert.ok(Math.abs(camera.elapsed_s-m.s.t)<.5 && Math.hypot(camera.xy_m[0]-truck.xy[0],camera.xy_m[1]-truck.xy[1])<.6);
      assert.ok(camera.eye_m.length===3&&camera.forward.length===3);
    }
    const shot=movie.samples[i],shutter=pts.find(t=>(t-pts[0])/timeScale>=shot.seek_s);
    assert.ok(shot.seek_s>=start&&shot.source_frame_ms/1000<end);
    assert.equal((shutter-pts[0])*1000/timeScale,shot.source_frame_ms);
    assert.match(movie.samples[i].source_jpeg_sha256,/^[0-9a-f]{64}$/);
    if(i){for(const t of m.s.trucks){
      const old=movie.marks[i-1].s.trucks.find(truck=>truck.id===t.id);
      assert.ok(Math.hypot(t.xy[0]-old.xy[0],t.xy[1]-old.xy[1])>.10,"Vehicle moved between cuts");
    }}
  }
  assert.equal(movie.samples[2].decoded_jpeg_sha256,movie.poster_sha256);
  console.log("PASS actual two-forklift environment film, whole map, Packing section, tracking, two onboard cameras and archived QNX exchanges");
}
if(process.argv[1]?.endsWith("check_factory_environment_film.mjs")){
  assert.equal(process.argv[2],"--check");await verify(process.argv[3]||"results/endurance-review/twin-mobile-pick/factory-environment");
}
