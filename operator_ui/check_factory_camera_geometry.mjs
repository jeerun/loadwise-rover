// Exercise the factory camera on the measured pose sequences shipped in the standalone.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {gunzipSync} from "node:zlib";
globalThis.window=globalThis;
globalThis.ScoutLiveScene=class{};
await import("./static/scout_floor_art.js");
await import("./static/scout_floor_scene.js");
const output="results/scout-live/camera-audit", html=await readFile("submission/Scout-Factory.html","utf8");
const files=JSON.parse(html.match(/<script type="application\/json" id="factory-recordings">([\s\S]+?)<\/script>/)[1]);
const hash=x=>createHash("sha256").update(x).digest("hex");
const vec=(a,b)=>a.map((v,i)=>v-b[i]),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
function inBoxSegment(eye,pivot,box,radius){
 // Independent separating-axis test for a segment and a box, in box-local axes.
 const midpoint=eye.map((v,i)=>(v+pivot[i])*.5-box.center[i]);
 const half=vec(eye,pivot).map(v=>v*.5);
 const m=box.axes.map(a=>dot(a,midpoint)),d=box.axes.map(a=>dot(a,half)),h=box.half.map(x=>x+radius-1e-8);
 if(m.some((v,i)=>Math.abs(v)>h[i]+Math.abs(d[i])))return false;
 for(let i=0;i<3;i++){const j=(i+1)%3,k=(i+2)%3;
  if(Math.abs(m[j]*d[k]-m[k]*d[j])>h[j]*Math.abs(d[k])+h[k]*Math.abs(d[j])+1e-12)return false;}
 return true;
}
const cameras=["chase","orbit","onboard","hands"];
const totals={tests:0,old_sweeps_intersecting:0,corrected_sweeps_intersecting:0},records={},errors=[];
for(const [key,data] of Object.entries(files)){
 if(key.startsWith("recovery-"))continue; // Covered by the combined recovery browser check.
 const raw=gunzipSync(Buffer.from(data.frames_gzip,"base64")),rows=raw.toString().trim().split("\n").map(JSON.parse);
 const solids=new ScoutFactoryCamera(data.scene.links);
 const item=records[key]={journal_sha256:hash(raw),tests:0,old_sweeps_intersecting:0,min_eye_clearance_mm:Infinity,closest_armed_receiver:null,obstructions:{}};
 for(let i=0;i<rows.length;i+=10){
  const row=rows[i],poses=Object.fromEntries(row.links.map((n,k)=>[n,row.poses[k]]));
  for(const mode of cameras){
   if(mode==="hands"&&!poses.pad_l)continue;
   for(const aspect of [2.23,.85]){
    for(const yaw of mode==="orbit"?[-2.54,-1.57,0,1.57]:[-2.54]){
     const desired=ScoutFloorScene.prototype.cameraRequest.call({mode,poses,zoom:1,yaw,tilt:.47},aspect);
     const {eye,guard}=solids.resolve(mode,poses,desired.eye,desired.target,aspect);
     const boxes=solids.nearby(poses,guard.pivot,Math.hypot(...vec(eye,guard.pivot))+.035);
     const hit=boxes.find(b=>inBoxSegment(eye,guard.pivot,b,guard.radius_m));
     const nearest=Math.min(...boxes.map(b=>Math.hypot(...b.axes.map((a,k)=>Math.max(0,Math.abs(dot(a,vec(eye,b.center)))-b.half[k])))));
     item.min_eye_clearance_mm=Math.min(item.min_eye_clearance_mm,nearest*1000);
     if(hit){totals.corrected_sweeps_intersecting++;if(errors.length<20)errors.push({key,mode,t:row.time_s,obstacle:hit.id});}
     if(guard.obstacle){totals.old_sweeps_intersecting++;item.old_sweeps_intersecting++;item.obstructions[guard.obstacle]=(item.obstructions[guard.obstacle]??0)+1;}
     if(key==="handling-4g"&&guard.obstacle&&Math.abs(row.telemetry.axle_x_m-1.03)<.035&&aspect===2.23){
      const last=item.receiver_obstruction;
      if(!last||Math.abs(row.telemetry.axle_x_m-1.03)<Math.abs(last.axle_x_m-1.03)){
       item.receiver_obstruction={mode,yaw,axle_x_m:row.telemetry.axle_x_m,time_s:row.time_s,obstacle:guard.obstacle,eye,desired_eye:desired.eye};}
     }
     if(key==="handling-4g"&&mode==="orbit"&&aspect===2.23&&yaw===-1.57&&(!item.closest_armed_receiver||Math.abs(row.telemetry.axle_x_m-1.03)<Math.abs(item.closest_armed_receiver.axle_x_m-1.03))){
      item.closest_armed_receiver={time_s:row.time_s,axle_x_m:row.telemetry.axle_x_m,camera:mode,old_eye:desired.eye,eye,guard};
     }
     item.tests++;totals.tests++;
    }
   }
  }
 }
 for(const mode of cameras){
  if(mode==="hands"&&!rows[0].links.includes("pad_l"))continue;
  solids.previous=null;
  for(const row of rows){
   const poses=Object.fromEntries(row.links.map((n,k)=>[n,row.poses[k]])),aspect=2.23;
   const desired=ScoutFloorScene.prototype.cameraRequest.call({mode,poses,zoom:1,yaw:-2.54,tilt:.47},aspect);
   const out=solids.track(solids.resolve(mode,poses,desired.eye,desired.target,aspect),mode,poses,{time_s:row.time_s,run_id:row.session_id});
   const {eye,guard}=out,boxes=solids.nearby(poses,guard.pivot,Math.hypot(...vec(eye,guard.pivot))+.035);
   const hit=boxes.find(b=>inBoxSegment(eye,guard.pivot,b,guard.radius_m));
   if(hit){totals.corrected_sweeps_intersecting++;errors.push({key,mode,t:row.time_s,hit:hit.id});}
   totals.continuous_frames=(totals.continuous_frames??0)+1;
  }
 }
 item.min_eye_clearance_mm=Number(item.min_eye_clearance_mm.toFixed(3));if(!item.closest_armed_receiver)delete item.closest_armed_receiver;
}
const receipt={schema:"loadwise-factory-camera/1",scope:"Seven Gazebo pose journals sampled every tenth published frame, 2.23:1 and 0.85:1 views. Orbit sampled at four bearings, plus Chase, Onboard and armed Hands. Each published frame was also checked during continuously tracked playback. The independent test uses box-segment separating axes. Sphere/cylinder solids use conservative oriented boxes. The near plane lies inside the padded eye sweep.",totals,records,errors};
console.log(JSON.stringify({totals,errors}));assert.ok(totals.old_sweeps_intersecting>0);assert.equal(totals.corrected_sweeps_intersecting,0);
if(process.argv.includes("--write")){await mkdir(output,{recursive:true});await writeFile(output+"/camera.json",JSON.stringify(receipt,null,2)+"\n");}
