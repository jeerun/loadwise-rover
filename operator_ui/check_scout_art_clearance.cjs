// Broad-phase audit of the factory artwork against recorded Gazebo geometry and poses.
// From the repository root: node operator_ui/check_scout_art_clearance.cjs
"use strict";
const fs=require("node:fs"), path=require("node:path"), vm=require("node:vm");
const {gunzipSync}=require("node:zlib"),{execFileSync}=require("node:child_process"),{createHash}=require("node:crypto");
const root=path.resolve(__dirname,".."), base=path.join(root,"results/scout-live");
function loadArt(file){const ctx={window:{}};vm.runInNewContext(fs.readFileSync(file,"utf8"),ctx);return ctx.window.scoutFactoryArt;}
const target=path.join(__dirname,"static/scout_floor_art.js"),current=loadArt(target);
const opt=k=>process.argv.includes(k)?process.argv[process.argv.indexOf(k)+1]:null;
const art=opt("--art")?loadArt(path.resolve(opt("--art"))):current;
const bounds=current.geometryBounds, getWarehouse=bounds(art.warehouse);
const hash=x=>createHash("sha256").update(x).digest("hex");
const epsilon=.0001; // Disregard coplanar pigment below 0.1 mm. Physical contact is independently scored by Gazebo.
const mobile=n=>["body","left","right","trim","specimen"].includes(n)||/^(forearm|pad|carriage)_/.test(n);
const parked=n=>n==="mother"||n.startsWith("wheel_");
const cases=[["floor","dispatch"],["factory-view/terrain","terrain"],
 ...["crossing","straight"].flatMap(m=>[1,2].map(s=>["crossing/"+m+"-"+s+"ms",m])),
 ...[1,2].map(s=>["handling/handling-open-"+s+"ms","handling-open"]),
 ...[2,4,8].flatMap(g=>[1,2].map(s=>["payload-weights/"+g+"g-"+s+"ms","handling"]))];
const merge=(a,b)=>a.map((v,i)=>i<3?Math.min(v,b[i]):Math.max(v,b[i]));
function sweep(part,a,b,previous,current){
 const bounds=merge(a,b);
 // Each material point follows a circular arc under shortest-path quaternion
 // interpolation. The chord's maximum interpolation error is at most R*theta²/8.
 // The unknown continuous Gazebo trajectory between observations is not reconstructed.
 const dot=previous.slice(3).reduce((sum,q,i)=>sum+q*current[i+3],0);
 const theta=2*Math.acos(Math.min(1,Math.abs(dot)));
 const radius=Math.hypot(...part.center)+(part.type==="sphere"?0:part.half?Math.hypot(...part.half):Math.hypot(part.r,part.length/2));
 const padding=radius*theta*theta/8;
 return bounds.map((v,i)=>i<3?v-padding:v+padding);
}
const overlap=(a,b,tol=0)=>a[0]<b[3]-tol&&b[0]<a[3]-tol&&a[1]<b[4]-tol&&b[1]<a[4]-tol&&a[2]<b[5]-tol&&b[2]<a[5]-tol;
function rotate(q,p){
 const [x,y,z,w]=q,[a,b,c]=p,tx=2*(y*c-z*b),ty=2*(z*a-x*c),tz=2*(x*b-y*a);
 return [a+w*tx+y*tz-z*ty,b+w*ty+z*tx-x*tz,c+w*tz+x*ty-y*tx];
}
function physicalPart(link,v){
 const local=v.pose.slice(3),axes=[[1,0,0],[0,1,0],[0,0,1]].map(v=>rotate(local,v));
 return {name:link+"/"+v.name,center:v.pose.slice(0,3),axes,half:v.size?.map(x=>x/2),
  type:v.type,r:v.radius,length:v.length};
}
function graphicPart(link,b){
 const center=b.min.map((v,i)=>(v+b.max[i])/2),half=b.max.map((v,i)=>(v-b.min[i])/2);
 return {name:link+"/"+b.name,center,half,axes:[[1,0,0],[0,1,0],[0,0,1]],type:"box"};
}
function aabb(part,p){
 const q=p.slice(3),c=rotate(q,part.center).map((v,i)=>v+p[i]);let e;
 if(part.type==="sphere")e=[part.r,part.r,part.r];
 else if(part.type==="cylinder"){const n=rotate(q,part.axes[2]);e=n.map(v=>Math.abs(v)*part.length/2+Math.sqrt(Math.max(0,1-v*v))*part.r);}
 else {const a=part.axes.map(v=>rotate(q,v));e=c.map((_,i)=>Math.abs(a[0][i])*part.half[0]+Math.abs(a[1][i])*part.half[1]+Math.abs(a[2][i])*part.half[2]);}
 return [...c.map((v,i)=>v-e[i]),...c.map((v,i)=>v+e[i])];
}
function scene(dir,mode,step){
 const saved=path.join(dir,"geometry.json");if(fs.existsSync(saved))return JSON.parse(fs.readFileSync(saved));
 const envPython=path.join(root,process.platform==="win32"?".venv/Scripts/python.exe":".venv/bin/python");
 const python=process.env.PYTHON|| (fs.existsSync(envPython)?envPython:"python3");
 const script="import json,sys;from sim.scout_floor_scene import floor_scene; print(json.dumps(floor_scene(sys.argv[1],float(sys.argv[2]))))";
 return JSON.parse(execFileSync(python,["-c",script,mode,String(step)],{cwd:root}));
}
const solids=getWarehouse.filter(b=>{
 if(opt("--art"))return b.section!=="floor marking"&&b.max[2]>.0015; // Historical artwork had no material groups.
 if(b.section!=="floor marking")return true;
 if(b.max[2]!==b.min[2]||b.max[2]>.0001)throw Error("Raised solid registered as floor paint: "+b.name);
 return false;
}).map(b=>({id:"set/"+b.name,v:[...b.min,...b.max]}));
const frameFiles={};function run(folder,mode){
 const dir=path.join(base,folder),file=["control.ndjson.gz","frames.ndjson.gz"].map(n=>path.join(dir,n)).find(fs.existsSync);
 const bytes=fs.readFileSync(file),rows=gunzipSync(bytes).toString().trimEnd().split("\n");
 const initial=JSON.parse(rows[0]),links=initial.links,model=scene(dir,mode,initial.step_s||.002),groups=[],frames=[];
 const armed=links.includes("pad_l");
 const world=path.join(dir,"world.sdf");
 if(fs.existsSync(world)&&hash(fs.readFileSync(world,"utf8").replace(/\r\n/g,"\n"))!==model.world_sha256)throw Error("World hash mismatch: "+dir);
 for(const l of model.links){
  const i=links.indexOf(l.name);if(i<0)throw Error("Missing recorded link "+l.name);
  if(l.name==="floor")continue;
  const physical=l.visuals.map(v=>physicalPart(l.name,v));
  const trim=bounds(m=>art.dress(m,l.name,l.visuals,armed)).map(b=>graphicPart(l.name,b));
  groups.push({name:l.name,i,physical,trim});
 }
 const subjects=groups.filter(g=>mobile(g.name)||parked(g.name)).flatMap(g=>g.physical.map(part=>({part,i:g.i,parked:parked(g.name)})));
 const finishes=groups.filter(g=>mobile(g.name)).flatMap(g=>g.trim.map(part=>({part,i:g.i})));
 const fixtures=groups.filter(g=>!mobile(g.name)).flatMap(g=>g.physical.map(part=>({part,i:g.i})));
 const decorations=groups.filter(g=>!mobile(g.name)).flatMap(g=>g.trim.map(part=>({part,i:g.i})));
 // Solids on nearly static links are resolved on every distinct measured pose.
 function history(part,i){return {part,i,boxes:[],sweeps:[],all:null,previousPose:null,previousBox:null};}
 const sh=subjects.map(s=>({...history(s.part,s.i),parked:s.parked})),dh=decorations.map(s=>history(s.part,s.i));
 const rh=finishes.map(s=>history(s.part,s.i)),fh=fixtures.map(s=>history(s.part,s.i)),all=[...sh,...dh,...rh,...fh];
 for(const line of rows){
  const row=JSON.parse(line);frames.push(row.time_s);
  for(const h of all){
   const p=row.poses[h.i],same=h.previousPose&&p.every((x,k)=>x===h.previousPose[k]);
   const b=same?h.previousBox:aabb(h.part,p);
   const envelope=same||!h.previousPose?b:sweep(h.part,h.previousBox,b,h.previousPose,p);
   h.boxes.push(b);h.sweeps.push(envelope);if(!same)h.all=h.all?merge(h.all,envelope):envelope;
   h.previousPose=p;h.previousBox=b;
  }
 }
 function check(subjects,targets){
 const records={};let checked=0;
 for(const s of subjects){
  const name=s.part.name;
  const dynamic=targets.filter(d=>!s.parked&&overlap(s.all,d.all,epsilon));
  // Attached decoration on the mother is intended to touch the carrier itself.
  const fixed=solids.filter(d=>overlap(s.all,d.v,epsilon));
  for(const d of [...fixed,...dynamic]){
   checked++;
   let hits=0,sweeps=0,first_s,last_s,max_depth_m=0;
   for(let i=0;i<frames.length;i++){
    const a=s.boxes[i],b=d.v||d.boxes[i];
    if(overlap(a,b,epsilon)){
     hits++;const dep=Math.min(...[0,1,2].map(j=>Math.min(a[j+3],b[j+3])-Math.max(a[j],b[j])));
     max_depth_m=Math.max(max_depth_m,dep);first_s??=frames[i];last_s=frames[i];
    }
    if(i&&overlap(s.sweeps[i],d.v||d.sweeps[i],epsilon))sweeps++;
   }
   if(hits||sweeps)records[name+" vs "+(d.id||d.part.name)]={hits,sweeps,first_s,last_s,max_depth_mm:+(1000*max_depth_m).toFixed(3)};
  }
 }
 return {broad_phase_candidates:checked,hits:records};
 }
 const physical=check(sh,dh),rendered=check(rh,[...dh,...fh]);
 const armFinish=groups.filter(g=>/^(forearm|pad|carriage)_/.test(g.name)).reduce((a,g)=>a+g.trim.length,0);
 frameFiles[folder]=hash(bytes);
 return {frames:frames.length,archive:path.basename(file),physical_shapes:sh.length,
  world_sha256:model.world_sha256,attached_scene_shapes:dh.length,
  mobile_finish_shapes:rh.length,arm_finish_shapes:armFinish,physical,rendered};
}
const report={warehouse_bounds:solids.length,overlap_tolerance_mm:epsilon*1000,runs:{}};
for(const [folder,mode] of cases)if(!opt("--only")||folder.includes(opt("--only")))report.runs[folder]=run(folder,mode);
report.source_lf_sha256=hash(fs.readFileSync(opt("--art")||target,"utf8").replace(/\r\n/g,"\n"));
report.archives=frameFiles;
function verify(){
 const sceneCode=fs.readFileSync(path.join(__dirname,"static/scout_floor_scene.js"),"utf8");
 if(sceneCode.includes("function linkage(")||sceneCode.includes("guideBuffer"))throw Error("Unexpected generated spanning guides in physical replay");
 if(current.cameraProps().length!==solids.length)throw Error("Artwork and camera disagree on fixed obstacles");
 for(const [folder,r] of Object.entries(report.runs)){
  if(r.arm_finish_shapes!==0)throw Error("Unexpected manufactured gripper geometry: "+folder);
  // Retained collision ablations have geometric overlap with paint on the same
  // solver bodies; the physical terrain course puts the wheels on cable/ramps.
  const allowed=new Set(folder.includes("straight-")?["trolley"]:
   folder==="payload-weights/2g-2ms"?["south_wall"]:folder.endsWith("/terrain")?["floor_ramp","floor_cable"]:[]);
  for(const key of [...Object.keys(r.physical.hits),...Object.keys(r.rendered.hits)]){
   const obstacle=key.split(" vs ")[1].split("/")[0];
   if(!allowed.has(obstacle))throw Error("Review unexpected intersection: "+folder+" "+key);
  }
 }
}
const output=JSON.stringify(report,null,2)+"\n";
if(!opt("--art"))verify();
if(opt("--write"))fs.writeFileSync(opt("--write"),output);
else if(process.argv.includes("--check")){
 const saved=fs.readFileSync(path.join(base,"clearance-review/artwork.json"),"utf8").replace(/\r\n/g,"\n");
 if(saved!==output)throw Error("Recorded art audit differs; inspect individual witnesses.");
 console.log("Verified",report.warehouse_bounds,"factory solids across",Object.keys(report.runs).length,"runs and",
  Object.values(report.runs).reduce((sum,r)=>sum+r.frames,0),"Gazebo frames.");
} else console.log(output);
