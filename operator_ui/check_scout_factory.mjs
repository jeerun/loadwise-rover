// Use the same display pipeline for the live solver and the portable physics recording.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {setTimeout as delay} from "node:timers/promises";
import {withBrowser,until} from "./chromium.mjs";

const [python, chrome, scratchName, destination, kind="live", ffmpeg] = process.argv.slice(2);
if (!destination) throw Error("Pass Python, Chrome, new scratch directory, output directory and live or offline.");
const scratch=path.resolve(scratchName), out=path.resolve(destination);
await mkdir(scratch,{recursive:false}); await mkdir(out,{recursive:true});
const hash=b=>createHash("sha256").update(b).digest("hex");
await withBrowser(python,chrome,async({origin,cdp,evaluate,info,exceptions})=>{
 const start = kind==="live" ? origin+"/floor" : pathToFileURL(path.resolve("submission/Scout-Factory.html")).href;
 const state=()=>evaluate("window.scoutFloor?.state?.()");
 const waitState=(pred,label)=>until(async()=>{const s=await state();return s&&pred(s)?s:null;},label,45000);
 async function camera(name){await evaluate('document.querySelector("[data-camera='+name+']").click()');await waitState(s=>s.camera.mode===name,"camera "+name);}
 async function shot(name){const data=Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");await writeFile(path.join(out,name+".png"),data);return hash(data);}
 const files={},seen=[];
 function witness(s){seen.push({mode:s.mode,run:s.run_id,time_s:s.time_s,phase:s.phase,camera:s.camera.mode,
     links:Object.keys(s.poses),pose:s.poses.body,wheels:[s.left_omega_radps,s.right_omega_radps],x_m:s.axle_x_m,
     y_m:s.axle_y_m,pitch_deg:s.pitch_deg,trolley_pose:s.poses.trolley});}
 try {
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:800,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:start+"?course=crossing&start=1"});
  const entry=await waitState(s=>s.mode==="crossing"&&s.status==="running"&&s.time_s>1,"fresh crossing course");
  assert.ok(entry.poses.trolley&&entry.poses.left&&entry.poses.right);
  assert.ok(entry.triangle_count>3000);witness(entry);
  const frames=[], capturesDir=path.join(scratch,"camera");
  if(ffmpeg)await mkdir(capturesDir);
  let frame, staged=0;
  do {
    frame=await state();
    if(!frame||frame.mode!=="crossing"){await delay(60);continue;}
    if(staged===0&&frame.time_s>=4.85){files.outbound=await shot("outbound");witness(frame);staged=1;}
    if(staged===1&&frame.time_s>=6.15){await camera("onboard");const s=await state();files.onboard=await shot("onboard");witness(s);staged=2;}
    if(staged===2&&frame.time_s>=7.35){await camera("chase");staged=3;}
    if(staged===3&&frame.time_s>=8.30){files.crossing=await shot("crossing");witness(frame);staged=4;}
    if(staged===4&&frame.time_s>=10.20){await camera("orbit");files.orbit=await shot("orbit");witness(await state());staged=5;}
    if(staged===5&&frame.time_s>=13){await camera("chase");staged=6;}
    if(ffmpeg&&frame.time_s!==frames.at(-1)?.t){
      const id=String(frames.length).padStart(5,"0")+".jpg";
      const snap=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});
      await writeFile(path.join(capturesDir,id),Buffer.from(snap.data,"base64"));
      frames.push({id,t:frame.time_s});
    }
    await delay(70);
  }while(!frame||frame.status!=="complete");
  assert.equal(staged,6);assert.equal(frame.time_s,26);witness(frame);
  let movie=null;
  if(ffmpeg){
    assert.ok(frames.length>50);
    const list=["ffconcat version 1.0"];
    frames.forEach(({id,t},i)=>list.push("file "+id,"duration "+(i+1<frames.length?Math.max(.04,frames[i+1].t-t):1.2)));
    list.push("file "+frames.at(-1).id);
    await writeFile(path.join(capturesDir,"capture.txt"),list.join("\n")+"\n");
    const filename=path.join(out,"Factory-Crossing.mp4");
    execFileSync(ffmpeg,["-loglevel","error","-y","-f","concat","-safe","1","-i","capture.txt","-vf","fps=24","-c:v","libx264","-crf","20","-pix_fmt","yuv420p","-movflags","+faststart",filename],{cwd:capturesDir,windowsHide:true});
    execFileSync(ffmpeg,["-loglevel","error","-xerror","-i",filename,"-f","null","-"],{windowsHide:true});
    movie={name:"Factory-Crossing.mp4",sha256:hash(await readFile(filename)),frames:frames.length,first_s:frames[0].t,last_s:frames.at(-1).t,run_id:frame.run_id};
  }
  async function switchCourse(mode){
    await evaluate('document.getElementById("floorCourse").value="'+mode+'";document.getElementById("floorCourse").dispatchEvent(new Event("change"));document.getElementById("again").click()');
    return waitState(s=>s.mode===mode&&s.status==="running","switch to "+mode);
  }
  await switchCourse("terrain");
  await waitState(s=>s.axle_x_m>.84,"approach the cable");
  await evaluate('document.getElementById("run").click()');
  const held=await waitState(s=>s.status==="paused","hold the floor physics");
  assert.ok(held.poses.floor_cable&&held.poses.floor_ramp);
  await delay(340);const same=await state();assert.equal(same.time_s,held.time_s);assert.deepEqual(same.poses,held.poses);witness(held);
  files.cable=await shot("cable");
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  files.mobile=await shot("mobile");
  assert.deepEqual(exceptions,[]);
  const sources={};
  for(const file of ["scout_floor_art.js","scout_floor_scene.js","scout_floor.js","scout_floor.css","scout_floor.html","scout_live_scene.js"]){
    sources[file]=hash((await readFile(path.join("operator_ui/static",file),"utf8")).replaceAll("\r\n","\n"));
  }
  const report={schema:"loadwise-factory-browser/1",kind,browser:info.product,observations:seen,source_sha256_lf:sources,
    triangles:entry.triangle_count,cameras:["chase","orbit","onboard"],pause_holds:true,files,movie};
  await writeFile(path.join(out,kind+".json"),JSON.stringify(report,null,2)+"\n");console.log(JSON.stringify({kind,movie,shots:Object.keys(files),run:entry.run_id}));
 }finally{
   if(kind==="live"){const conf=await(await fetch(origin+"/api/floor-scene")).json();
    await fetch(origin+"/api/floor-stop",{method:"POST",headers:{"X-LoadWise-Token":conf.token},body:"{}"}).catch(()=>{});}
 }
},kind==="live"?["--world","factory","--output",scratch]:[],kind==="live"?"operator_ui/scout_live_server.py":"operator_ui/server.py");
