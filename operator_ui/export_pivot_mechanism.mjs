// Build the optical twin of the rotary study from its actual link geometry.
// Usage: node operator_ui/export_pivot_mechanism.mjs path/to/geometry.json [--check]
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {existsSync,mkdirSync,readFileSync,writeFileSync} from "node:fs";
import {createRequire} from "node:module";
import path from "node:path";
import {fileURLToPath} from "node:url";
import vm from "node:vm";
import {gunzipSync,gzipSync} from "node:zlib";

process.chdir(fileURLToPath(new URL("../",import.meta.url)));
const dst=process.argv.find(arg=>arg.startsWith("--out="))?.slice(6)||"results/scout-pivot-grip/mechanism.json.gz",baker="operator_ui/export_pivot_mechanism.mjs";
const design="operator_ui/static/pivot_scout_tooling.js",stock="results/scout-grip-review/mechanism.json.gz";
const registered="results/scout-balanced/native/place/2g-2ms/motion/geometry.json",library="operator_ui/vendor/three-r160/three.min.js";
const source=process.argv[2];
if(!source||source.startsWith("--"))throw Error("Supply the pivot trial's geometry.json path");
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const read=file=>readFileSync(file);
const geometryFile=JSON.parse(read(source)),reference=JSON.parse(read(registered)),base=JSON.parse(gunzipSync(read(stock)));
const dir=path.dirname(source),world=read(path.join(dir,"world.sdf")),trialFile=path.join(dir,"receipt.json");
assert.equal(sha(world),geometryFile.world_sha256);
let binding={};
if(existsSync(trialFile)){
  const trial=JSON.parse(read(trialFile)),frames=read(path.join(dir,"frames.ndjson.gz"));
  assert.equal(trial.schema,"loadwise-scout-pivot-pickup/1");
  assert.equal(trial.recorded_sha256["geometry.json"],sha(read(source)));
  assert.equal(trial.recorded_sha256["world.sdf"],sha(world));
  assert.equal(trial.recorded_sha256["frames.ndjson.gz"],sha(frames));
  const rows=gunzipSync(frames).toString().trim().split(/\r?\n/).map(JSON.parse);
  assert.equal(rows.length,trial.pose_count);
  for(const row of rows)assert.equal(row.session_id,trial.run_id);
  binding={run_id:trial.run_id,source_receipt_sha256:sha(read(trialFile)),source_poses_sha256:sha(frames),
    decision_owner:trial.decision_owner,hand_owner:trial.hand_owner};
}
const parent=new Map(geometryFile.links.map(l=>[l.name,l]));
const T=createRequire(import.meta.url)("./vendor/three-r160/three.min.js");
const context=vm.createContext({});
vm.runInContext(read(design).toString(),context);
const tooling=context.pivotScoutTooling(T);
const geometry={},materials={},instances=[],joints={};
const common=["body","left","right","specimen","source"];
for(const link of common){
  const old=reference.links.find(l=>l.name===link);
  const current=parent.get(link).visuals;
  let tongueScale=1;
  if(link==="source"){
    const originalSupport=old.visuals.find(v=>v.name==="support");
    const longerSupport=current.find(v=>v.name==="support");
    assert.deepEqual({...longerSupport,size:originalSupport.size},originalSupport);
    assert.deepEqual(longerSupport.size.slice(1),originalSupport.size.slice(1));
    tongueScale=longerSupport.size[0]/originalSupport.size[0];
    assert.deepEqual(current.filter(v=>v.name!=="support"),old.visuals.filter(v=>v.name!=="support"));
  }else assert.deepEqual(current,old.visuals,link+" differs from the shared part drawing");
  for(const p of base.instances.filter(i=>i.link===link)){
    geometry[p.geometry]=base.geometry[p.geometry];materials[p.material]=base.materials[p.material];
    const copy={...p,matrix:p.matrix.slice()};
    if(tongueScale!==1&&p.part==="Machined transfer nest"){
      for(const i of [0,4,8,12])copy.matrix[i]*=tongueScale;
    }
    if(tongueScale!==1&&p.part==="Station datum")copy.matrix[12]*=tongueScale;
    instances.push(copy);
  }
}
const num=x=>Math.round(x*1e9)/1e9, geometryIds=new Map(), matIds=new Map();
function geoId(g){
  if(geometryIds.has(g))return geometryIds.get(g);
  const positions=[],normals=[],indices=[],vertices=new Map();
  const a=g.attributes.position,b=g.attributes.normal;
  for(let k=0;k<(g.index?.count??a.count);k++){
    const i=g.index?g.index.getX(k):k;
    const v=[a.getX(i),a.getY(i),a.getZ(i),b.getX(i),b.getY(i),b.getZ(i)].map(num);
    const key=v.join("/");
    if(!vertices.has(key)){vertices.set(key,positions.length/3);positions.push(...v.slice(0,3));normals.push(...v.slice(3));}
    indices.push(vertices.get(key));
  }
  const id="pivot"+geometryIds.size;geometryIds.set(g,id);
  geometry[id]={positions,normals,indices};return id;
}
function matId(m){
  if(matIds.has(m))return matIds.get(m);
  const id="pivot"+matIds.size;matIds.set(m,id);
  materials[id]={name:m.name,color_srgb:m.color.clone().convertLinearToSRGB().toArray().map(num),
    roughness:m.roughness,metalness:m.metalness,emissive:m.emissive.toArray().map(num)};
  return id;
}
for(const side of ["l","r"]){
  for(const member of ["upper","lower","wrist","pad"]){
    const id=member+"_"+side,link=parent.get(id);
    const g=new T.Group(),sign=side==="l"?1:-1;
    if(member==="pad")tooling.pad(g,sign,link.visuals);
    else{
      const beam=link.visuals.find(v=>v.name==="beam");assert.equal(beam.type,"box");
      const q=new T.Quaternion().fromArray(beam.pose,3);
      const end=new T.Vector3(beam.size[0],0,0).applyQuaternion(q);
      const midpoint=new T.Vector3().fromArray(beam.pose).multiplyScalar(2);
      assert(end.distanceTo(midpoint)<1e-8,"Drawing midpoint does not bisect its rotary link");
      if(member==="wrist")tooling.wrist(g,sign,beam);else tooling.boom(g,member,midpoint.toArray(),sign);
      joints[id]={origin_m:[0,0,0],distal_m:midpoint.toArray().map(num),axis:[0,1,0]};
    }
    g.updateMatrixWorld(true);
    g.traverse(m=>{
      if(!m.isMesh)return;
      assert(Math.abs(m.matrixWorld.determinant())>1e-17);
      instances.push({link:id,part:m.name,geometry:geoId(m.geometry),material:matId(m.material),matrix:m.matrixWorld.toArray().map(num)});
    });
  }
}
const coverage=new Set(instances.map(p=>p.link));
assert.deepEqual([...coverage].sort(),[...parent.keys()].filter(n=>n!=="floor").sort());
const armKeys=Object.keys(joints);assert.equal(armKeys.length,6);
const result={schema:"loadwise-scout-gripper-mechanism/1",model_id:"scout-pivot-pickup-v1",
  ...binding,
  units:"m",frame:"Gazebo link-local, xyzw poses, column-major matrices",joints,
  source_geometry_sha256:sha(read(source)),geometry_links_sha256:sha(JSON.stringify(geometryFile.links)),
  source_world_sha256:geometryFile.world_sha256,shared_tooling_sha256:sha(read(stock)),
  sources_sha256_lf:Object.fromEntries([baker,design,library].map(f=>[f,sha(read(f).toString().replace(/\r\n/g,"\n"))])),
  geometry,materials,instances};
const json=Buffer.from(JSON.stringify(result));
if(process.argv.includes("--check"))assert.deepEqual(gunzipSync(read(dst)),json);
else{mkdirSync(path.dirname(dst),{recursive:true});writeFileSync(dst,gzipSync(json,{level:9}));}
console.log(JSON.stringify({occupied_links:coverage.size,instances:instances.length,prototypes:Object.keys(geometry).length,
  articulation:joints,bytes:read(dst).length,sha256:sha(read(dst))}));
