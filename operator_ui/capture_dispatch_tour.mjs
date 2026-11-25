// Capture the installed offline operator interface at exact measured state samples.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {access,copyFile,mkdir,mkdtemp,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));
const page="submission/Mixed-Floor-3D.html",destination="results/endurance-review/mixed-floor/tour";
const base="results/endurance-v2";
const locationOf={lift:base+"/mixed-floor",outfeed:base+"/outbound-dispatch/outfeed",scout:base+"/outbound-service",
  arm:base+"/outbound-arm/native",elevator:base+"/floor-lift/nominal",battery:base+"/battery-exchange/native"};
const cellNames={arm:"arm",elevator:"lift",battery:"battery"};
const fps=25,dimensions=[1920,1080],sha=b=>createHash("sha256").update(b).digest("hex");
const absolute=p=>path.join(root,p);
const hashFile=async p=>sha(await readFile(p));
const args=process.argv.slice(2);

async function inputs(){
  const result={};
  for(const [key,dir] of Object.entries(locationOf)){
    const relative=dir+"/poses.json.gz",raw=await readFile(absolute(relative));
    const poses=JSON.parse(gunzipSync(raw));
    const native=dir+(key==="lift"?"/native-session/native.json":"/native.json");
    const verified=(key==="outfeed"||key in cellNames?path.posix.dirname(dir):dir)+"/report.json";
    const report=JSON.parse(await readFile(absolute(verified),"utf8"));
    assert.equal(report.status,"PASS");
    if(key==="lift"){
      assert.equal(report.run_id,poses.run_id);assert.equal(report.mass_kg.pallet,33);
      assert.equal(Math.round(report.minimum_held_runner_height_m*1000),428);
    }else if(key==="outfeed"){
      assert.equal(report.runs.outfeed.run_id,poses.run_id);
      assert.ok(report.runs.outfeed.final_speed_mps<.01);
    }else if(key==="elevator")assert.equal(report.runs.nominal.run_id,poses.run_id);
    else assert.equal(report.run_id,poses.run_id);
    result[key]={poses,identity:{key,run_id:poses.run_id,file:relative,sha256:sha(raw),
      native_file:native,native_sha256:await hashFile(absolute(native)),validation_file:verified,validation_sha256:await hashFile(absolute(verified))}};
  }
  return result;
}
function run(bin,argv,cwd){
  return execFileSync(bin,argv,{cwd,encoding:"utf8",windowsHide:true,maxBuffer:8*1024*1024});
}
async function check(folder){
  const r=JSON.parse(await readFile(path.join(folder,"receipt.json"),"utf8")),sources=await inputs();
  assert.equal(r.schema,"loadwise-dispatch-tour/1");
  assert.deepEqual(r.source_page,{file:page,sha256:await hashFile(absolute(page))});
  assert.equal(r.producer_sha256_lf,sha((await readFile(fileURLToPath(import.meta.url),"utf8")).replaceAll("\r\n","\n")));
  assert.deepEqual(r.sources,Object.fromEntries(Object.entries(sources).map(([k,v])=>[k,v.identity])));
  assert.equal(r.fps,fps);assert.deepEqual(r.dimensions,dimensions);assert.equal(r.audio_streams,0);
  assert.equal(r.frames,r.samples.reduce((a,b)=>a+b.count,0));
  assert.ok(r.frames>=16*fps&&r.frames<30*fps&&r.duration_s===r.frames/fps);
  for(const [name,digest] of Object.entries(r.files))assert.equal(await hashFile(path.join(folder,name)),digest);
  assert.deepEqual(Object.keys(r.files).sort(),["contact-sheet.jpg","dispatch.mp4"]);
  assert.equal(r.bytes,(await readFile(path.join(folder,"dispatch.mp4"))).length);assert.ok(r.bytes<10_000_000);
  let cursor=0;
  for(const s of r.samples){
    assert.equal(s.frame,cursor);cursor+=s.count;
    assert.equal(sources[s.source].poses.frames[s.raw_index].tick,s.tick);
    assert.equal(sources[s.source].poses.frames[s.raw_index].time_s,s.time_s);
    assert.equal(typeof s.screenshot_sha256,"string");assert.equal(s.screenshot_sha256.length,64);
  }
  for(const [key,minimum] of Object.entries({"lift-motion":75,arrive:100,"service-motion":40,"arm-motion":106,"elevator-motion":65,"battery-motion":41})){
    const entries=r.samples.filter(v=>v.chapter===key);assert.ok(entries.length>=minimum);
    for(let i=1;i<entries.length;i++){
      assert.equal(entries[i].raw_index-entries[i-1].raw_index,2);
      assert.ok(Math.abs(entries[i].time_s-entries[i-1].time_s-.04)<1e-8);
    }
    assert.ok(new Set(entries.map(s=>s.screenshot_sha256)).size>=.95*entries.length);
  }
  assert.deepEqual(r.samples.filter(v=>v.chapter==="scout-plan").map(v=>[v.actor,v.job,v.mode]),
    [["scout","maintenance","plan"]]);
  const main=r.samples.find(v=>v.chapter==="dispatch-main"),south=r.samples.find(v=>v.chapter==="dispatch-south");
  assert.equal(main.route_control,"main");assert.equal(south.route_control,"south");
  assert.equal(main.assignment.machine,"endurance");assert.equal(main.assignment.destination,south.assignment.destination);
  assert.notDeepEqual(main.assignment.gates,south.assignment.gates);assert.ok(main.assignment.metres<south.assignment.metres);
  assert.equal(r.samples.at(-1).tick,sources.outfeed.poses.frames.at(-1).tick);
  return r;
}

async function capture(){
  const [python,chrome,ffArg,fontArg,...rest]=args;
  if(!python||!chrome||!ffArg||rest.length)throw Error("Usage: node operator_ui/capture_dispatch_tour.mjs <python> <chrome> <ffmpeg> [font-file], or --check.");
  const ff=path.resolve(ffArg),probe=path.join(path.dirname(ff),"ffprobe"+path.extname(ff));
  const font=fontArg|| (process.platform==="win32"?path.join(process.env.SystemRoot||"C:/Windows","Fonts/segoeui.ttf"):
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf");
  await access(probe);await access(font);
  const scratch=await mkdtemp(absolute("build/dispatch-tour-"));
  const sources=await inputs(),pageSha=await hashFile(absolute(page)),samples=[],chapters=[];
  let maxBindingError=0,frameNumber=0,unique=0,browserName="";
  await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
    browserName=info.product;
    await cdp("Network.enable");
    await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await cdp("Emulation.setDeviceMetricsOverride",{width:1664,height:884,deviceScaleFactor:15/13,mobile:false});
    await cdp("Page.navigate",{url:pathToFileURL(absolute(page)).href});
    await until(()=>evaluate('document.body?.dataset.ready==="yes"'),"opening the offline dispatch page");
    const select=(id,v)=>evaluate(`{const s=document.getElementById(${JSON.stringify(id)});s.value=${JSON.stringify(v)};s.dispatchEvent(new Event('change'));}`);
    const chooseMachine=a=>evaluate(`document.querySelector(${JSON.stringify('button[data-machine="'+a+'"]')}).click()`);
    const scrub=i=>evaluate(`{const s=document.getElementById('clock');s.value=${i};s.dispatchEvent(new Event('input'));}`);
    const paint=()=>evaluate("new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)))");
    async function sample(ch,source,count){
      await paint();
      const state=await evaluate("floorInspection()"),archive=sources[source].poses,raw=archive.frames[state.frame];
      assert.ok(state.graphics);assert.equal(state.record,archive.run_id);assert.equal(state.tick,raw.tick);
      if(source in cellNames){assert.equal(state.cellKind,cellNames[source]);assert.equal(state.scope,"cell");}
      for(const [id,poses] of Object.entries(raw.poses)){
        assert.equal(state.binds[id].length,poses.length);
        poses.forEach((p,j)=>p.forEach((v,k)=>{maxBindingError=Math.max(maxBindingError,Math.abs(state.binds[id][j][k]-v));}));
      }
      assert.ok(maxBindingError<1e-6);
      const image=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:94,fromSurface:true})).data,"base64");
      const name=String(unique++).padStart(4,"0")+".jpg";
      await writeFile(path.join(scratch,name),image);
      const row={frame:frameNumber,count,chapter:ch,source,raw_index:state.frame,tick:raw.tick,time_s:raw.time_s,
        actor:state.actor,job:state.job,mode:state.mode,screenshot_sha256:sha(image)};
      if(["scout-plan","dispatch-main","dispatch-south"].includes(ch)){
        row.route_control=await evaluate('document.getElementById("routing").value');
        row.assignment=state.assignments.assignments.find(v=>v.machine===state.actor);
        assert.ok(row.assignment);assert.equal(row.assignment.destination,state.job);
      }
      samples.push(row);
      frameNumber+=count;
    }
    const chapter=(id,caption)=>{chapters.push({id,caption,frame:frameNumber});return id;};
    const lift=sources.lift.poses,arrival=sources.outfeed.poses;
    await click("whole");await sample(chapter("site","Factory dispatch   /   Choose a machine, destination and aisle."),"lift",31);
    await chooseMachine("scout");await select("station","maintenance");await select("routing","main");await click("assign");await click("plan");
    await sample(chapter("scout-plan","Planning   /   The two-wheel Scout fits the E service opening."),"lift",34);
    await click("orbit");await click("arrival");
    const serviceFirst=sources.scout.poses.frames.findIndex(f=>Math.abs(f.time_s-4.64)<1e-8);assert.ok(serviceFirst>=0);
    const service=chapter("service-motion","Service approach   /   QNX controls both Scout wheels in this recorded run.");
    for(let j=0;j<40;j++){await scrub(serviceFirst+2*j);await sample(service,"scout",1);}
    await click("backLift");await chooseMachine("forklift");await select("station","pickup");await click("workcell");
    const first=lift.frames.findIndex(f=>Math.abs(f.time_s-4.16)<1e-8);assert.ok(first>=0);
    await scrub(first);
    await sample(chapter("workcell","Packing D   /   Three machines share one recorded Gazebo trial."),"lift",28);
    await click("inspect");
    const liftPart=chapter("lift-motion","Recorded lift   /   QNX approved the drive. The host controlled the mast.");
    for(let j=0;j<75;j++){await scrub(first+j*2);await sample(liftPart,"lift",1);}
    await scrub(lift.frames.findIndex(f=>f.time_s===10));
    await sample(chapter("held","10.00 s   /   The free 33 kg pallet is 428 mm above the floor."),"lift",20);
    const stations=[
      ["arm",5.68,106,"Outbound tooling   /   The fixed arm lifts a free 180 g part and sets it in nest B."],
      ["elevator",10.40,65,"Vehicle lift   /   The loaded carrier rises to the 0.95 m shelf."],
      ["battery",8.20,41,"Battery fixture   /   The shuttle seats a replacement 6 kg cassette."]
    ];
    for(const [source,start,count,caption] of stations){
      await click("cell-"+cellNames[source]);
      const index=sources[source].poses.frames.findIndex(f=>Math.abs(f.time_s-start)<1e-8);
      assert.ok(index>=0);
      const id=chapter(source+"-motion",caption);
      for(let j=0;j<count;j++){await scrub(index+2*j);await sample(id,source,1);}
    }
    await click("backLift");
    await click("whole");await chooseMachine("endurance");await select("station","belt-arrival");await select("routing","main");await click("assign");await click("plan");
    await sample(chapter("dispatch-main","Dispatch   /   Assign Endurance to the E belt gate via the main aisle."),"lift",28);
    await select("routing","south");await click("assign");
    await sample(chapter("dispatch-south","South aisle   /   A second planned route reaches the same gate."),"lift",38);
    await select("routing","main");await click("assign");
    await click("orbit");await click("arrival");
    const drive=chapter("arrive","Main aisle replay   /   QNX approves the carrier's motion to the E belt gate.");
    for(let i=0;i<arrival.frames.length;i+=2){await scrub(i);await sample(drive,"outfeed",1);}
    await scrub(arrival.frames.length-1);
    await sample(chapter("settled","Belt approach   /   The carrier settles at its measured stopping position."),"outfeed",20);
    assert.deepEqual(exceptions,[]);
  });
  // The captured canvas and page are 1920×1020. Captions occupy a dedicated
  // 60-pixel band, leaving every original operator control visible.
  await copyFile(font,path.join(scratch,"font.ttf"));
  let filter="pad=1920:1080:0:0:color=0x182520";
  for(let i=0;i<chapters.length;i++){
    const ch=chapters[i],stop=chapters[i+1]?.frame??frameNumber;
    const txt="caption-"+i+".txt";await writeFile(path.join(scratch,txt),ch.caption);
    filter+=",drawtext=fontfile=font.ttf:textfile="+txt+":fontsize=29:fontcolor=0xf4f0df:x=34:y=1030:enable='between(n,"+ch.frame+","+(stop-1)+")'";
    ch.end_frame=stop-1;
  }
  const concat=[];
  for(let i=0;i<samples.length;i++){
    const img=String(i).padStart(4,"0")+".jpg";
    for(let j=0;j<samples[i].count;j++)concat.push("file '"+img+"'\nduration 0.04");
  }
  await writeFile(path.join(scratch,"source.ffconcat"),"ffconcat version 1.0\n"+concat.join("\n")+"\n");
  run(ff,["-hide_banner","-loglevel","error","-y","-f","concat","-safe","1","-i","source.ffconcat","-vf",filter,
    "-an","-c:v","libx264","-preset","medium","-crf","20","-maxrate","3M","-bufsize","5M","-pix_fmt","yuv420p","-r",String(fps),
    "-frames:v",String(frameNumber),"-movflags","+faststart","dispatch.mp4"],scratch);
  const streams=JSON.parse(run(probe,["-v","error","-count_frames","-show_streams","-show_format","-of","json","dispatch.mp4"],scratch));
  assert.equal(streams.streams.length,1);
  const vid=streams.streams[0];assert.equal(vid.codec_name,"h264");assert.equal(+vid.nb_read_frames,frameNumber);
  assert.deepEqual([vid.width,vid.height],dimensions);assert.equal(vid.avg_frame_rate,"25/1");
  assert.ok(Math.abs(+streams.format.duration-frameNumber/fps)<1e-5);
  run(ff,["-hide_banner","-loglevel","error","-i","dispatch.mp4","-an","-f","null","-"],scratch);
  const cuts=chapters.filter(c=>["site","service-motion","lift-motion","arm-motion","elevator-motion","battery-motion","dispatch-main","dispatch-south","arrive"].includes(c.id)).map(c=>Math.round((c.frame+c.end_frame)/2));
  run(ff,["-hide_banner","-loglevel","error","-y","-i","dispatch.mp4","-vf",
    "select='"+cuts.map(n=>"eq(n,"+n+")").join("+")+"',scale=640:360,tile=3x3","-frames:v","1","-q:v","3","contact-sheet.jpg"],scratch);
  const digest={};for(const n of ["dispatch.mp4","contact-sheet.jpg"])digest[n]=await hashFile(path.join(scratch,n));
  assert.equal(pageSha,await hashFile(absolute(page)),"The exported page changed during capture.");
  const evidence={schema:"loadwise-dispatch-tour/1",camera:"Offline Chromium operator interface, captured at selected recorded samples.",
    source_page:{file:page,sha256:pageSha},sources:Object.fromEntries(Object.entries(sources).map(([k,v])=>[k,v.identity])),
    browser:browserName,ffmpeg:run(ff,["-version"],scratch).split(/\r?\n/)[0],producer_sha256_lf:sha((await readFile(fileURLToPath(import.meta.url),"utf8")).replaceAll("\r\n","\n")),
    dimensions,fps,frames:frameNumber,duration_s:frameNumber/fps,audio_streams:0,bytes:+streams.format.size,
    max_pose_error:maxBindingError,files:digest,chapters,samples};
  await writeFile(path.join(scratch,"receipt.json"),JSON.stringify(evidence,null,2)+"\n");
  await check(scratch);
  const output=absolute(destination);await mkdir(output,{recursive:true});
  for(const n of ["dispatch.mp4","contact-sheet.jpg","receipt.json"])await copyFile(path.join(scratch,n),path.join(output,n));
  return check(output);
}
const r=args.includes("--check")?await check(absolute(destination)):await capture();
console.log("PASS dispatch walkthrough | "+r.frames+" frames | "+r.duration_s+" s | "+r.bytes+" bytes | "+r.files["dispatch.mp4"]);
