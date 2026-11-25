// Verify stock selection against the original Shipping F fixture, independent of graphics hardware.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {fileURLToPath, pathToFileURL} from "node:url";
import path from "node:path";
import {until,withBrowser} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url)), [option,py,chrome]=process.argv.slice(2);
const source=await readFile(path.join(root,"submission/Factory-Square.html"),"utf8");
const shipping={site:JSON.parse(await readFile(path.join(root,"sim/shipping_f.json")))};
const compile="from pathlib import Path;from operator_ui.shipping_rack_source import rack_geometry_script;print(rack_geometry_script(Path('operator_ui/static')))";
const script=execFileSync(py||"python",["-c",compile],{cwd:root,encoding:"utf8"});
const register=Function(script+";return registerShippingRackStock")();
const T=createRequire(import.meta.url)("./vendor/three-r160/three.min.js");
const racks=shipping.site.fixtures.filter(f=>f.kind==="rack");
const reg={south:new T.Group()},hall=new T.Group(),shapes=new Map();
hall.name="Shipping F";reg.south.add(hall);
const start=source.indexOf("  for(const item of spec.fixtures){");
const end=source.indexOf("  for(const [k,m] of Object.entries(data.vehicle.materials))",start);
assert.ok(start>0&&end>start);
Function("spec","hall","plate",source.slice(start,end))({fixtures:racks},hall,(_g,mat,x,y,z,w,d,h)=>{
  if (!shapes.has(mat)) shapes.set(mat,[]);
  shapes.get(mat).push(new T.Matrix4().makeScale(w,d,h).setPosition(x,y,z));
});
for (const [material,matrices] of shapes) {
  const batch=new T.InstancedMesh(new T.BoxGeometry(),new T.MeshBasicMaterial({name:"Shipping / "+material}),matrices.length);
  matrices.forEach((m,i)=>batch.setMatrixAt(i,m));hall.add(batch);
}
const actual=register(T,reg,shipping),plan=register(T,null,shipping);
assert.equal(actual.items.length,30);assert.equal(actual.meshes.length,3);
assert.deepEqual(actual.items.map(s=>s.id),plan.items.map(s=>s.id));
for (const [i,s] of actual.items.entries()) {
  const rack=racks[Math.floor(i/15)],level=Math.floor(i%15/5)+1,bay=i%5+1,base=[.341,1.511,2.711][level-1];
  const xyz=[rack.center_xy_m[0]+(bay-3)*.81,7.34,base+(bay%2?.49:.59)/2];
  assert.equal(s.id,`F-N${Math.floor(i/15)+1}-L${level}-B${bay}`);
  assert.ok(s.center_xyz_m.every((v,i)=>Math.abs(v-xyz[i])<1e-8));
  assert.equal(s.provenance,"display-stock");
  for (const part of s.parts) assert.equal(actual.lookup(part.mesh,part.instanceId),s);
  const ray=new T.Raycaster(new T.Vector3(xyz[0],3,xyz[2]),new T.Vector3(0,1,0));
  const hit=ray.intersectObjects(actual.meshes,false)[0];
  assert.equal(actual.lookup(hit.object,hit.instanceId),s);
}
assert.equal(actual.lookup(null,-1),null);
if (option==="--browser") {
  assert.ok(py&&chrome,"--browser PYTHON CHROME");
  await withBrowser(py,chrome,async({cdp,evaluate})=>{
    await cdp("Page.navigate",{url:pathToFileURL(path.join(root,"submission/Factory-Square.html")).href+"?photo=1"});
    await until(()=>evaluate("!!window.squarePhoto?.bindings?.south"),"registered floor scene");
    const observed=await evaluate(`(()=>{${script};const r=registerShippingRackStock(THREE,squarePhoto.bindings,${JSON.stringify(shipping)});
      return r.items.map(s=>[s.id,s.parts.length,s.parts.every(p=>r.lookup(p.mesh,p.instanceId)===s)]);})()`);
    assert.deepEqual(observed,actual.items.map(s=>[s.id,3,true]));
  });
} else assert.equal(option,"--check","--check [PYTHON] or --browser PYTHON CHROME");
console.log("PASS 30 Shipping F carton locations, 90 original mesh-part bindings, 30 independent frontal rays and plan agreement");
