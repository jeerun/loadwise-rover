// Drive the live viewport and compare each displayed witness with its Gazebo process journal.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {mkdir,readFile,readdir,writeFile} from "node:fs/promises";
import path from "node:path";
import {setTimeout as delay} from "node:timers/promises";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,output,sessionDir,ffmpeg]=process.argv.slice(2);
if(!sessionDir)throw Error("Pass host Python, Chrome, evidence directory, new session directory, and optionally FFmpeg.");
const scratch=path.resolve(sessionDir),out=path.resolve(output);
await mkdir(scratch,{recursive:false});await mkdir(out,{recursive:true});
const hash=b=>createHash("sha256").update(b).digest("hex");
const witnesses=[],screenshots={};
const get=async(evaluate)=>evaluate("window.scoutLive?.state?.()");
await withBrowser(python,chrome,async({origin,cdp,evaluate,click,info,exceptions})=>{
  const meta=await (await fetch(origin+"/api/scene")).json();
  const send=(action, data={})=>fetch(origin+"/api/"+action,{method:"POST",headers:{"X-LoadWise-Token":meta.token,"Content-Type":"application/json"},body:JSON.stringify(data)});
  async function waitFor(pred,description){
    return until(async()=>{const s=await get(evaluate);return s&&pred(s)?s:null;},description,40000);
  }
  const inspect=(kind,s)=>witnesses.push({kind,run_id:s.run_id,time_s:s.time_s,state:s});
  async function shot(key){const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");screenshots[key]=hash(b);await writeFile(path.join(out,key+".png"),b);}
  try{
    await cdp("Emulation.setDeviceMetricsOverride",{width:1180,height:780,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:origin});
    const first=await waitFor(s=>s.status==="paused","initial physics sample");
    assert.equal(first.time_s,.01);
    assert.equal(Object.keys(first.poses).length,14);
    assert.ok(first.triangle_count>100 && first.mesh_count>=22);
    assert.equal(first.world_sha256,meta.world_sha256);
    const [a,b]=[first.projected_centers_px.left,first.projected_centers_px.right];
    assert.ok(Math.hypot(a[0]-b[0],a[1]-b[1])>22,"two separate projected wheel positions");
    inspect("first",first);await shot("initial");
    await click("zoomIn");await waitFor(s=>s.camera.zoom!==first.camera.zoom,"camera zoom");
    await click("home");
    await cdp("Input.dispatchMouseEvent",{type:"mousePressed",x:400,y:320,button:"left",buttons:1,clickCount:1});
    await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",x:470,y:336,button:"left",buttons:1});
    await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",x:470,y:336,button:"left",buttons:0});
    await waitFor(s=>Math.abs(s.camera.yaw_rad-first.camera.yaw_rad)>.05 && s.time_s===first.time_s,"orbit while physics is paused");
    await click("home");await click("action");
    await waitFor(s=>s.status==="running"&&s.time_s>=5.16,"live lift");
    await click("action");const paused=await waitFor(s=>s.status==="paused","pause command");
    await delay(370);
    const held=await get(evaluate);assert.equal(held.time_s,paused.time_s);assert.deepEqual(held.poses,paused.poses);
    inspect("paused lift",held);await shot("lift");
    await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
    assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
    await shot("mobile");
    await cdp("Emulation.setDeviceMetricsOverride",{width:1180,height:780,deviceScaleFactor:1,mobile:false});
    await click("action");inspect("carrying",await waitFor(s=>s.time_s>=9.4 && s.status==="running","carry"));
    const closed=await waitFor(s=>s.status==="complete","closed trial finished");
    inspect("deposited",closed);await shot("complete");
    const openRadio='document.querySelector("input[value=open]").click()';
    await evaluate(openRadio);await click("restart");
    const open=await waitFor(s=>s.mode==="open" && s.run_id!==closed.run_id && s.status==="running","separate open world");
    inspect("open control",open);
    const controlEnd=await waitFor(s=>s.mode==="open"&&s.status==="complete","open trial completion");
    assert.ok(Math.abs(controlEnd.poses.specimen[0]-.079)<.005);
    assert.ok(closed.poses.specimen[0]-controlEnd.poses.specimen[0]>.11);
    inspect("open final",controlEnd);
    let movie=null;
    if(ffmpeg){
      const dir=path.join(scratch,"video");await mkdir(dir);
      await evaluate('document.querySelector("input[value=both]").click()');await click("restart");
      await waitFor(s=>s.status==="running"&&s.mode==="both"&&s.run_id!==closed.run_id,"new filmed live world");
      const frames=[];
      const endpoints={};
      for(let i=0;i<700;i++){
        const begin=performance.now();
        const {s,display}=await evaluate("({s:window.scoutLive.state(),display:Object.fromEntries(['timer','left','right','speed','pitch','height'].map(id=>[id,document.getElementById(id).textContent]))})");
        if(i===0||s.status==="complete"){
          endpoints[i===0?"first":"last"]={time_s:s.time_s,display,specimen:s.poses.specimen,
            pitch_deg:s.pitch_deg,run_id:s.run_id};
        }
        const frame="f"+String(i).padStart(4,"0")+".jpg";
        const image=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:86})).data,"base64");
        await writeFile(path.join(dir,frame),image);frames.push({frame,time_s:s.time_s,seq:s.seq});
        if(s.status==="complete"){inspect("filmed final",s);break;}
        await delay(Math.max(0,85-(performance.now()-begin)));
      }
      assert.ok(frames.length>35&&frames.at(-1).time_s>=18.5,"full capture");
      await writeFile(path.join(dir,"endpoints.json"),JSON.stringify(endpoints));
      const seq=["ffconcat version 1.0"];
      for(let i=0;i<frames.length;i++){
        const duration=i+1<frames.length?frames[i+1].time_s-frames[i].time_s:1.25;
        if(duration>0)seq.push("file '"+frames[i].frame+"'","duration "+duration.toFixed(5));
      }
      seq.push("file '"+frames.at(-1).frame+"'");
      await writeFile(path.join(dir,"screen.ffconcat"),seq.join("\n")+"\n");
      const mp4=path.join(out,"Scout-Live.mp4");
      execFileSync(ffmpeg,["-v","error","-y","-f","concat","-safe","1","-i","screen.ffconcat","-vf","fps=24",
        "-c:v","libx264","-preset","fast","-crf","20","-pix_fmt","yuv420p","-movflags","+faststart",mp4],{cwd:dir,windowsHide:true});
      execFileSync(ffmpeg,["-v","error","-xerror","-i",mp4,"-f","null","-"],{windowsHide:true});
      movie={run_id:witnesses.at(-1).run_id,screen_captures:frames.length,first_s:frames[0].time_s,last_s:frames.at(-1).time_s,
             filename:"Scout-Live.mp4",sha256:hash(await readFile(mp4)),full_decode:true};
    }
    assert.deepEqual(exceptions,[]);
    // Match displayed world coordinates to journalled, unrounded in-process samples from this test.
    const sessions={};
    for(const name of await readdir(scratch)){
      if(!name.startsWith("session-")||name.endsWith(".log"))continue;
      const folder=path.join(scratch,name),receipt=JSON.parse(await readFile(path.join(folder,"receipt.json")));
      const raw=await readFile(path.join(folder,"frames.ndjson"));
      assert.equal(hash(raw),receipt.artifact_sha256["frames.ndjson"]);
      const data=raw.toString().trim().split("\n").map(l=>JSON.parse(l));
      sessions[data[0].session_id]={receipt,data};
    }
    const matched=witnesses.map(({kind,run_id,time_s,state})=>{
      const {data,receipt}=sessions[run_id];
      const raw=data.find(r=>Math.abs(r.time_s-time_s)<1e-9);
      assert.ok(raw);assert.deepEqual(state.poses,Object.fromEntries(raw.links.map((k,i)=>[k,raw.poses[i]])));
      for(const k of ["left_omega_radps","right_omega_radps","pitch_deg","obj_low_m","source_top_m"])assert.equal(state[k],raw.telemetry[k]);
      return {kind,run_id,time_s,links:raw.links.length,specimen:state.poses.specimen,pitch_deg:state.pitch_deg,
              sha256_journal:receipt.artifact_sha256["frames.ndjson"]};
    });
    const sources={};
    for(const name of ["scout_live.html","scout_live.css","scout_live.js","scout_live_scene.js"]){
      sources[name]=hash(await readFile(path.join("operator_ui/static",name)));
    }
    await writeFile(path.join(out,"browser.json"),JSON.stringify({schema:"loadwise-live-scout-browser/1",browser:info.product,
      real_dynamics:"Gazebo Harmonic / DART on Windows",world_sha256:meta.world_sha256,source_sha256:sources,rendered_meshes:first.mesh_count,
      rendered_triangles:first.triangle_count,wheel_separation_px:Math.hypot(a[0]-b[0],a[1]-b[1]),
      pause_holds_physics:true,orbit_and_zoom:true,desktop:[1180,780],mobile:[390,844],matched,screenshots,movie},null,2)+"\n");
    if(ffmpeg)execFileSync(python,["operator_ui/check_scout_live_evidence.py","--browser",out,"--attach",scratch],{stdio:"inherit",windowsHide:true});
    console.log(matched.map(m=>[m.kind,m.time_s,m.links]),movie);
  }finally{await send("stop").catch(()=>{});}
},["--output",scratch],"operator_ui/scout_live_server.py");
