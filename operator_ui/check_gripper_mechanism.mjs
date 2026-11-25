// Compare the embedded display mesh with the independent Gazebo free-body record.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";
import vm from "node:vm";
import {gunzipSync} from "node:zlib";

process.chdir(fileURLToPath(new URL("../",import.meta.url)));
const T=createRequire(import.meta.url)("./vendor/three-r160/three.min.js");
const sha=data=>createHash("sha256").update(data).digest("hex");
const readJSON=file=>JSON.parse(readFileSync(file));
const art=JSON.parse(gunzipSync(readFileSync("results/scout-grip-review/mechanism.json.gz")));
const base=art.source_dir+"/";
const source=readJSON(base+"geometry.json"),receipt=readJSON(base+"receipt.json");
assert.equal(art.run_id,receipt.session_id);
assert.equal(sha(readFileSync(base+"world.sdf")),art.source_world_sha256);
assert.equal(sha(readFileSync(base+"geometry.json")),art.source_geometry_sha256);
for(const [file,h] of Object.entries(art.sources_sha256_lf)){
  assert.equal(sha(readFileSync(file,"utf8").replaceAll("\r\n","\n")),h);
}
const framesRaw=gunzipSync(readFileSync(base+"frames.ndjson.gz"));
assert.equal(sha(framesRaw),receipt.artifact_sha256["frames.ndjson"]);
const frames=framesRaw.toString().trim().split(/\r?\n/).map(JSON.parse);
const links=Object.fromEntries(source.links.map(row=>[row.name,new T.Group()]));
const scope=vm.createContext({});
vm.runInContext(readFileSync("operator_ui/static/factory_gripper_mechanism.js","utf8"),scope);
const model=scope.factoryGripperMechanism(T,links,{mechanism:art,geometry:source});
assert.equal(model.replacedLinks.length,19);
for(const name of ["body","left","right","forearm_l","forearm_r","pad_l","pad_r","carriage_l","carriage_r",
  "left_mount","right_mount","left_lever","right_lever","specimen","source","receiver"]){
  assert(model.replacedLinks.includes(name));
}
assert(!model.replacedLinks.includes("floor"));
let triangles=0,draws=0;
for(const root of model.roots)root.traverse(mesh=>{
  if(!mesh.isMesh)return;
  const g=mesh.geometry;
  assert(g.attributes.position.count===g.attributes.normal.count);
  assert(g.boundingSphere.radius>0&&Number.isFinite(g.boundingSphere.radius));
  assert([...g.attributes.normal.array].every(Number.isFinite));
  triangles+=g.index.count/3;draws++;
});
assert(triangles>10000&&draws<160);
const shape=name=>source.links.find(l=>l.name===name).visuals[0];
const bounds=()=>new T.Box3().setFromObject(links.specimen,true);
const box=bounds(),proxy=shape("specimen").size;
for(let i=0;i<3;i++){
  assert(Math.abs(box.min.getComponent(i)+proxy[i]/2)<.00015);
  assert(Math.abs(box.max.getComponent(i)-proxy[i]/2)<.00015);
}
for(const root of model.roots)root.visible=false;
assert(Object.values(links).every(l=>l.visible)); // Source/link visibility lives with the operator.
for(const root of model.roots)root.visible=true;
const examples=[[.01,"source"],[6,"source"],[38.50,"receiver"]],checks=[];
for(const [time,support] of examples){
  const f=frames.find(r=>Math.abs(r.time_s-time)<1e-7);assert(f&&f.session_id===art.run_id);
  for(const [i,name] of f.links.entries()){
    links[name].position.fromArray(f.poses[i]);
    links[name].quaternion.fromArray(f.poses[i],3);
    links[name].updateMatrixWorld(true);
  }
  const sample=bounds(),supportTop=links[support].position.z+shape(support).size[2]/2;
  const gap=sample.min.z-supportTop;
  if(time===6)assert(gap>.024&&gap<.028);
  else assert(Math.abs(gap)<.0003);
  const caseCenter=sample.getCenter(new T.Vector3());
  assert(Math.abs(caseCenter.x-links[support].position.x)<.04);
  checks.push({time_s:time,support,case_to_support_mm:Number((gap*1000).toFixed(3))});
}
console.log(JSON.stringify({run_id:art.run_id,source_frames:frames.length,draws,triangles,checks},null,2));
