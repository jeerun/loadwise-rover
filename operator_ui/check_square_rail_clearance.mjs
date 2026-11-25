// Intersect the entire moving freight envelope and every new pier/bridge with the
// previously photographed factory's actual indexed and instanced 3D triangles.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {gunzipSync} from "node:zlib";

const repo = fileURLToPath(new URL("../",import.meta.url));
const resultDir = path.join(repo,"results/endurance-review/factory-square");
const resultFile = path.join(resultDir,"rail-triangles.json");
const read = async file => JSON.parse(await readFile(file));
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const [mode,python,modelFile] = process.argv.slice(2);
const plates = await read(path.join(resultDir,"drive-plates/plates.json"));
const survey = await read(path.join(resultDir,"rail-survey.json"));
const header = {schema:"loadwise-square-rail-triangles/1",factory_geometry_sha256:plates.geometry_sha256,
  rail_survey_sha256_lf:survey.sources_sha256_lf["sim/square_rail.json"]};
const verified = result => {
  for(const [key,value] of Object.entries(header))assert.equal(result[key],value);
  assert.ok(result.instances>9000 && result.original_triangles>50000);
  assert.equal(Object.keys(result.tested_boxes).length,28);
  assert.deepEqual(result.hits,[]);
  assert.deepEqual(result.first_installation_intersections,["Factory finish / A facade","Factory finish / B facade","Factory finish / E facade"]);
};
if(mode==="--check" && !modelFile){
  verified(await read(resultFile));console.log("PASS: signed scene and registered envelope receipt");process.exit();
}
assert.ok(python && modelFile && ["--write","--check"].includes(mode),
  "Usage: node operator_ui/check_square_rail_clearance.mjs --write|--check PYTHON EXPORTED_FACTORY.json.gz");
const T=createRequire(import.meta.url)("./vendor/three-r160/three.min.js");
const boxes=JSON.parse(execFileSync(python,["-m","sim.square_rail","--boxes"],{cwd:repo,encoding:"utf8"}));
const tests=Object.entries(boxes).map(([name,xyz])=>({name,box:new T.Box3(
  new T.Vector3(...xyz.map(a=>a[0])),new T.Vector3(...xyz.map(a=>a[1])))}));
// Repeat the original installation check. Its columns were closer to the walls
// and crossed three mounted department signs. The moving track never hit them.
const commissioning=tests.filter(t=>t.name.startsWith("column_")).map(t=>{
  const oldCenterY=t.name.endsWith("_0")?9.53:15.36;
  const b=t.box.clone(),newCenter=b.getCenter(new T.Vector3());
  return {name:t.name,box:b.translate(new T.Vector3(0,oldCenterY-newCenter.y,0)),commissioning:true};
});
const scene=JSON.parse(gunzipSync(await readFile(modelFile)));
assert.equal(hash(JSON.stringify([scene.geometry,scene.materials,scene.instances])),header.factory_geometry_sha256);
assert.equal(scene.site_sha256,survey.sources_sha256_lf["sim/factory_square.json"]);
assert.equal(scene.inventory_sha256,survey.sources_sha256_lf["sim/square_equipment.json"]);
const decoded=scene.geometry.map(g=>{
  const positions=Buffer.from(g.p,"base64"),indices=Buffer.from(g.i,"base64");
  const points=new Float32Array(positions.buffer,positions.byteOffset,positions.byteLength/4);
  const order=new Uint32Array(indices.buffer,indices.byteOffset,indices.byteLength/4);
  const bounding=new T.Box3(),v=new T.Vector3();
  for(const index of order)bounding.expandByPoint(v.fromArray(points,3*index));
  return {points,order,bounding};
});
const hit=[],previousHits=new Set(),instanceBox=new T.Box3(),m=new T.Matrix4(),tri=new T.Triangle();
let triangles=0,exact=0;
for(const [instanceIndex,[,gid,materialId,matrix]] of scene.instances.entries()){
  const g=decoded[gid];triangles+=g.order.length/3;
  m.fromArray(matrix);instanceBox.copy(g.bounding).applyMatrix4(m);
  const candidates=[...tests,...commissioning].filter(t=>t.box.intersectsBox(instanceBox));
  if(!candidates.length)continue;
  for(let i=0;i<g.order.length;i+=3){
    tri.a.fromArray(g.points,3*g.order[i]).applyMatrix4(m);
    tri.b.fromArray(g.points,3*g.order[i+1]).applyMatrix4(m);
    tri.c.fromArray(g.points,3*g.order[i+2]).applyMatrix4(m);
    for(const t of candidates){
      ++exact;
      if(!t.box.intersectsTriangle(tri))continue;
      if(t.commissioning)previousHits.add(scene.materials[materialId].name);
      else if(hit.length<20)hit.push({instanceIndex,triangle:i/3,envelope:t.name});
    }
  }
}
const answer={...header,instances:scene.instances.length,original_triangles:triangles,exact_candidate_tests:exact,
  tested_boxes:boxes,hits:hit,first_installation_intersections:[...previousHits].sort(),
  scope:"Previous factory display meshes against the travelling platform and its new track and gantry envelopes. The foot check starts eleven millimetres above the slab to allow surface paint and flush gratings. The separate underlying structural slab and photographic lights are outside this mesh test."};
if(hit.length)console.error(JSON.stringify(hit));
verified(answer);
if(mode==="--write")await writeFile(resultFile,JSON.stringify(answer,null,2)+"\n");
else assert.deepEqual(answer,await read(resultFile));
console.log(JSON.stringify({instances:answer.instances,triangles,candidate_tests:exact,envelopes:tests.length,hits:hit.length}));
