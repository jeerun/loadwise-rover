// Check the editable freight train in its factory coordinate system, including
// the registered wheel/rail tangency and outboard hangers as the train travels.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {runInNewContext} from "node:vm";

const T=createRequire(import.meta.url)("./vendor/three-r160/three.min.js");
const file=s=>new URL("../"+s,import.meta.url);
const src=await readFile(file("operator_ui/static/square_rail_mesh.js"),"utf8");
const specBytes=await readFile(file("sim/square_rail.json"),"utf8"),spec=JSON.parse(specBytes);
const make=runInNewContext(src+"\nbuildSquareRailMesh",{});
const mesh=make(T,new T.Scene(),spec),w=spec.stations[0],e=spec.stations[1],t=spec.track,c=spec.car;
mesh.setState({x_m:w.x_m,v_mps:0});mesh.root.updateWorldMatrix(true,true);
const eps=.00010; // Float32 mesh tolerance of 0.10 mm; tyre/rail contact is intentional.
function box(name,x0,x1,y0,y1,z0,z1){
  return {name,box:new T.Box3(new T.Vector3(x0+eps,y0+eps,z0+eps),new T.Vector3(x1-eps,y1-eps,z1-eps))};
}
const fixedBeams=[];
const wheelSweeps=[];
for(const sign of [-1,1]){
  const y=t.center_y_m+sign*t.gauge_m/2,top=t.beam_top_m-t.upper_flange_thickness_m;
  const range=t.x_m,fl=t.beam_width_m/2,web=t.beam_web_width_m/2;
  fixedBeams.push(box("lower flange",...range,y-fl,y+fl,t.beam_bottom_m,t.running_surface_m),
    box("web",...range,y-web,y+web,t.running_surface_m,top),
    box("upper flange",...range,y-fl,y+fl,top,t.beam_top_m));
  for(const bogie of c.bogie_center_offsets_x_m)for(const axle of c.axle_offsets_x_m){
    const center=y+sign*c.wheel_offset_outboard_m;
    const offset=bogie+axle;
    // Inside the actual tread swept volume, excluding end caps and tangency.
    wheelSweeps.push(box("running wheel",w.x_m+offset,e.x_m+offset,
      center-c.wheel_width_m/2,center+c.wheel_width_m/2,t.running_surface_m,t.running_surface_m+2*c.wheel_radius_m));
  }
}
const tri=new T.Triangle(),v=new T.Vector3(),local=new T.Matrix4(),wm=new T.Matrix4(),aabb=new T.Box3();
// In the car's west-berth frame each fixed part moves -X by the entire travel
// distance. Sweeping its transformed AABB is exact for aligned boxes and
// conservative for the painted braces, cylinders and fasteners.
const reverseSweep=[];
mesh.track.traverse(o=>{
  if(!o.isMesh)return;
  if(!o.geometry.boundingBox)o.geometry.computeBoundingBox();
  for(let i=0;i<(o.isInstancedMesh?o.count:1);i++){
    if(o.isInstancedMesh)o.getMatrixAt(i,local);else local.identity();
    wm.multiplyMatrices(o.matrixWorld,local);
    const b=o.geometry.boundingBox.clone().applyMatrix4(wm);
    reverseSweep.push(box(o.name+" "+i,b.min.x-(e.x_m-w.x_m),b.max.x,
      b.min.y,b.max.y,b.min.z,b.max.z));
  }
});
function inspect(group,tests){
  let triangles=0,parts=0;const bad=[];
  group.traverse(o=>{
    if(!o.isMesh)return;
    const g=o.geometry,p=g.getAttribute("position"),index=g.index,count=index?index.count:p.count;
    if(!g.boundingBox)g.computeBoundingBox();
    for(let n=0;n<(o.isInstancedMesh?o.count:1);n++){
      parts++;
      if(o.isInstancedMesh)o.getMatrixAt(n,local);else local.identity();
      wm.multiplyMatrices(o.matrixWorld,local);
      aabb.copy(g.boundingBox).applyMatrix4(wm);triangles+=count/3;
      const candidates=tests.filter(test=>aabb.intersectsBox(test.box));
      if(!candidates.length)continue;
      for(let i=0;i<count;i+=3){
        [tri.a,tri.b,tri.c].forEach((out,j)=>out.fromBufferAttribute(p,index?index.getX(i+j):i+j).applyMatrix4(wm));
        const hit=candidates.find(q=>q.box.intersectsTriangle(tri));
        if(hit){
          bad.push({part:o.name,instance:n,hit:hit.name,centre:aabb.getCenter(v).toArray().map(x=>+x.toFixed(4))});break;
        }
      }
    }
  });
  return {parts,triangles,bad};
}
const car=inspect(mesh.car,fixedBeams),track=inspect(mesh.track,wheelSweeps),fittings=inspect(mesh.car,reverseSweep);
if(car.bad.length||track.bad.length||fittings.bad.length)console.error(JSON.stringify({car:car.bad,track:track.bad,fittings:fittings.bad}));
assert.equal(car.bad.length,0,"Freight-car mesh penetrates the rail");
assert.equal(track.bad.length,0,"Fixed fittings penetrate the travelling wheel tread");
assert.equal(fittings.bad.length,0,"Travelling hardware intersects a fixed fitting envelope");
const evidence=mesh.inspection();assert.equal(evidence.wheel_centres_m.length,8);
for(const [x,y,z] of evidence.wheel_centres_m){
  assert.ok(Math.abs(z-c.wheel_radius_m-t.running_surface_m)<1e-8);
  assert.ok(Math.abs(Math.abs(y-t.center_y_m)-t.gauge_m/2-c.wheel_offset_outboard_m)<1e-8);
  assert.ok(x>w.x_m-c.length_m/2&&x<w.x_m+c.length_m/2);
}
const sha=s=>createHash("sha256").update(s.replaceAll("\r\n","\n")).digest("hex");
const result={schema:"loadwise-freight-running-gear/1",survey_sha256_lf:sha(specBytes),mesh_sha256_lf:sha(src),
  wheel_centres_west_m:Array.from(evidence.wheel_centres_m,a=>Array.from(a,v=>+v.toFixed(6))),wheel_count:8,pallets:evidence.pallet_count,
  overlap_tolerance_mm:eps*1000,zero_penetration:{car,track,fittings},
  scope:"The full 19.65 m translation of every moving part is checked against conservative fixed-fitting volumes, as well as both continuous flange/web sections and the eight tread sweeps. The freight wheels are axisymmetric, and nominal tangent contact is permitted within the stated mesh tolerance. Engraved label textures are outside this mechanical test."};
const out=file("results/endurance-review/factory-square/rail-running-gear.json");
if(process.argv[2]==="--write")await writeFile(out,JSON.stringify(result,null,2)+"\n");
else{assert.equal(process.argv[2],"--check");assert.deepEqual(result,JSON.parse(await readFile(out)));}
console.log(JSON.stringify({car_parts:car.parts,car_triangles:car.triangles,track_parts:track.parts,track_triangles:track.triangles,wheels:8}));
