// Verify and film the actual factory arms, contact scale, transfer and mass selector in Chrome.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {setTimeout as delay} from "node:timers/promises";
import {until,withBrowser} from "./chromium.mjs";
const [python,chrome,work,output,kind,ffmpeg]=process.argv.slice(2);
const scratch=path.resolve(work),out=path.resolve(output);
await mkdir(scratch,{recursive:false});await mkdir(out,{recursive:true});
const hash=b=>createHash("sha256").update(b).digest("hex");
await withBrowser(python,chrome,async({origin,cdp,evaluate,click,exceptions})=>{
 const start=kind==="live"?origin+"/floor":pathToFileURL(path.resolve("submission/Scout-Factory.html")).href;
 const state=()=>evaluate("window.scoutFloor?.state?.()");
 const wait=(pred,name)=>until(async()=>{const x=await state();return x&&pred(x)?x:null;},name,60000);
 async function snap(name){
   const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
   await writeFile(path.join(out,name+".png"),b);return hash(b);
 }
 const records=[],files={},cameraFrames=[];
 async function witness(label,s){
   const raw=await evaluate("Object.fromEntries(['scaleReading','lift','closure','effort'].map(k=>[k,document.getElementById(k).textContent]))");
   const keys=["left","right","carriage_l","carriage_r","forearm_l","forearm_r","pad_l","pad_r","specimen"];
   for(const name of keys)assert.equal(s.poses[name]?.length,7,name);
   assert.equal(s.poses.body.length,7);assert.equal(s.mode,"handling");
   records.push({label,run_id:s.run_id,time_s:s.time_s,camera:s.camera.mode,payload_g:s.payload_g,
     scale_mass_g:s.scale_mass_g,scale_force_n:s.scale_force_n,scale_status:s.scale_status,phase:s.phase,
     poses:Object.fromEntries(keys.map(k=>[k,s.poses[k]])),display:raw});
 }
 try {
   await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:900,deviceScaleFactor:1,mobile:false});
   await cdp("Page.navigate",{url:start+"?course=handling&mass=4&start=1"});
   let s=await wait(z=>z.payload_g===4&&z.status==="running"&&z.scale_status==="weighed","real 4 g trial and scale");
   assert.ok(Math.abs(s.scale_mass_g-4)<.05);assert.ok(Math.abs(s.scale_force_n-.03924)<.001);
   await evaluate('document.querySelector("[data-camera=hands]").click()');
   await wait(z=>z.camera.mode==="hands","both grippers visible");
   await witness("weighed",s);files.weighed=await snap("weighed");
   let step=0;
   do{
     s=await state();
     if(step===0&&s.time_s>=5.50){await witness("lift",s);files.lift=await snap("lift");step++;}
     if(step===1&&s.time_s>=16.5){await witness("carry",s);files.carry=await snap("carry");
       await evaluate('document.querySelector("[data-camera=chase]").click()');step++;}
     if(step===2&&s.time_s>=28){await evaluate('document.querySelector("[data-camera=hands]").click()');step++;}
     if(step===3&&s.time_s>=36.6){await witness("placed",s);files.placed=await snap("placed");step++;}
     if(ffmpeg&&s.time_s!==cameraFrames.at(-1)?.t){
       const file=String(cameraFrames.length).padStart(5,"0")+".jpg";
       const result=await cdp("Page.captureScreenshot",{format:"jpeg",quality:88});
       await writeFile(path.join(scratch,file),Buffer.from(result.data,"base64"));cameraFrames.push({file,t:s.time_s});
     }
     await delay(95);
   }while(s.status!=="complete");
   assert.equal(step,4);assert.equal(s.time_s,38.5);assert.ok(s.poses.specimen[0]>1);assert.ok(s.poses.specimen[2]>.11);
   let movie=null;
   if(ffmpeg){
     const lines=["ffconcat version 1.0"];
     cameraFrames.forEach(({file,t},i)=>lines.push("file "+file,"duration "+(cameraFrames[i+1]?Math.max(.04,cameraFrames[i+1].t-t):1.2)));
     lines.push("file "+cameraFrames.at(-1).file);
     await writeFile(path.join(scratch,"screens.txt"),lines.join("\n")+"\n");
     const film=path.join(out,"Weigh-and-Carry.mp4");execFileSync(ffmpeg,["-loglevel","error","-y","-f","concat","-safe","1","-i","screens.txt","-vf","fps=24","-c:v","libx264","-crf","21","-pix_fmt","yuv420p","-movflags","+faststart",film],{cwd:scratch,windowsHide:true});
     execFileSync(ffmpeg,["-loglevel","error","-xerror","-i",film,"-f","null","-"],{windowsHide:true});
     movie={file:"Weigh-and-Carry.mp4",sha256:hash(await readFile(film)),captures:cameraFrames.length,run_id:s.run_id};
   }
   const requested=[];
   for (const grams of [8,2]){
     await evaluate('document.getElementById("sampleMass").value="'+grams+'";document.getElementById("sampleMass").dispatchEvent(new Event("change"))');await click("again");
     const r=await wait(z=>z.payload_g===grams&&z.status==="running"&&z.scale_status==="weighed","different physical load "+grams);
     assert.ok(Math.abs(r.scale_mass_g-grams)<.05);
     await witness("changed-load",r);requested.push(r.run_id);
   }
   assert.equal(new Set(requested).size,2);
   await click("run");const paused=await wait(r=>r.status==="paused","holding poses");
   await delay(280);assert.deepEqual((await state()).poses,paused.poses);
   await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
   assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
   files.mobile=await snap("mobile");assert.deepEqual(exceptions,[]);
   if(kind==="offline")assert.equal(await evaluate('performance.getEntriesByType("resource").filter(r=>/^https?:/.test(r.name)).length'),0);
   const report={schema:"loadwise-factory-hands-browser/1",kind,records,files,movie};
   await writeFile(path.join(out,kind+".json"),JSON.stringify(report,null,2)+"\n");
   console.log(JSON.stringify({kind,runs:[...new Set(records.map(r=>r.run_id))],movie}));
 }finally{
   if(kind==="live"){const conf=await(await fetch(origin+"/api/floor-scene")).json();
     await fetch(origin+"/api/floor-stop",{method:"POST",headers:{"X-LoadWise-Token":conf.token},body:"{}"}).catch(()=>{});}
 }
},kind==="live"?["--world","factory","--output",scratch]:[],kind==="live"?"operator_ui/scout_live_server.py":"operator_ui/server.py");
