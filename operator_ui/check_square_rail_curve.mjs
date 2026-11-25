// Continuous, padded sweep of the rigid freight deck against the prior factory
// scene and against the ground columns of the proposed curved installation.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {gunzipSync} from "node:zlib";
import {runInNewContext} from "node:vm";

const root=fileURLToPath(new URL("../",import.meta.url)),dir=path.join(root,"results/endurance-review/factory-square");
const read=async p=>JSON.parse(await readFile(p)),sha=b=>createHash("sha256").update(b).digest("hex");
const [mode,python,file]=process.argv.slice(2),out=path.join(dir,"rail-curve-triangles.json");
const T=createRequire(import.meta.url)("./vendor/three-r160/three.min.js");
const survey=await read(path.join(dir,"rail-curve-survey.json")),spec=await read(path.join(root,"sim/square_rail_curve.json"));
const base=await read(path.join(root,"sim/square_rail.json")),prior=await read(path.join(dir,"drive-plates/plates.json"));
const meshSource=await readFile(path.join(root,"operator_ui/static/square_rail_mesh.js"),"utf8");
function check(data){
  assert.equal(data.curve_sha256_lf,survey.source_sha256_lf);
  assert.equal(data.factory_geometry_sha256,prior.geometry_sha256);
  assert.ok(data.factory_triangles>700000&&data.instances>9000&&data.poses>=1400);
  assert.equal(data.hits.length,0);
  assert.ok(data.bogie_clearance.minimum_flange_to_lower_beam_m>0);
  assert.ok(data.bogie_clearance.max_deck_pose_error_m<1e-8);
  assert.equal(data.bogie_clearance.mesh_sha256_lf,sha(meshSource.replaceAll("\r\n","\n")));
  assert.ok(data.bogie_clearance.sampled_wheel_flange_vertices>300000);
}
if(mode==="--check"&&!file){check(await read(out));console.log("PASS recorded curved freight sweep");process.exit();}
assert.ok(python&&file);
const poses=JSON.parse(execFileSync(python,["-m","sim.square_rail_curve","--poses"],{cwd:root,encoding:"utf8"}));
const scene=JSON.parse(gunzipSync(await readFile(file)));
assert.equal(sha(JSON.stringify([scene.geometry,scene.materials,scene.instances])),prior.geometry_sha256);
const car=base.car,pad=spec.mesh_check.swept_padding_m;
const min=new T.Vector3(-car.length_m/2-pad,-car.width_m/2-pad,car.bottom_m-.002);
const max=new T.Vector3(car.length_m/2+pad,car.width_m/2+pad,car.top_m+.002);
const localBody=new T.Box3(min,max),worldMatrix=new T.Matrix4();
const tests=[];
for(const [x,y,yaw] of poses){
  worldMatrix.makeRotationZ(yaw).setPosition(x,y,0);
  tests.push({name:"deck",aabb:localBody.clone().applyMatrix4(worldMatrix),box:localBody,
    matrix:worldMatrix.clone().invert(),x:+x.toFixed(4),y:+y.toFixed(4)});
}
function block(name,x,y,z,dx,dy,dz,yaw){
  worldMatrix.makeRotationZ(yaw).setPosition(x,y,z);
  const b=new T.Box3(new T.Vector3(-dx/2,-dy/2,-dz/2),new T.Vector3(dx/2,dy/2,dz/2));
  tests.push({name,aabb:b.clone().applyMatrix4(worldMatrix),box:b,matrix:worldMatrix.clone().invert(),x,y});
}
const arc=spec.segments[1],s0=spec.control.curve_entry_s_m,s1=spec.control.curve_exit_s_m;
function reference(s){
  const west=spec.stations[0],end=spec.segments[2].start_xy_m;
  if(s<=s0)return [west.xy_m[0]+s,west.xy_m[1],0];
  if(s>=s1)return [end[0],end[1]+s-s1,Math.PI/2];
  const a=(s-s0)/arc.radius_m;
  return [arc.center_xy_m[0]+arc.radius_m*Math.sin(a),arc.center_xy_m[1]-arc.radius_m*Math.cos(a),a];
}
const details=spec.support_details,columns=[];
for(const support of spec.supports){
  const [px,py]=support.column_xy_m,[tx,ty,yaw]=reference(support.s_m);
  const h=details.underface_m;
  block(support.id+" shoe",px,py,.026, ...details.shoe_xy_m,.028,0);
  block(support.id+" column",px,py,(h+.03)/2,...details.column_xy_m,h-.03,0);
  columns.push(tests.at(-1));
  const z=(h+details.top_m)/2,depth=details.top_m-h;
  block(support.id+" cantilever",(px+tx)/2,(py+ty)/2,z,Math.hypot(px-tx,py-ty),details.member_width_m,depth,Math.atan2(ty-py,tx-px));
  block(support.id+" crosshead",tx,ty,z,2*details.crosshead_half_span_m,details.member_width_m,depth,yaw+Math.PI/2);
}
// Cover the full curved/extended running beams by short overlapping oriented
// boxes. The allowance covers circular chord sag for each interval.
const end=spec.stations[1].s_m+spec.track_end_allowance_m;
for(let s=base.track.x_m[1]-spec.stations[0].xy_m[0];s<end;s+=.15){
  const next=Math.min(end,s+.15),mid=(s+next)/2,[x,y,yaw]=reference(mid);
  for(const side of [-1,1]){
    const shift=side*base.track.gauge_m/2;
    block("track extension",x-shift*Math.sin(yaw),y+shift*Math.cos(yaw),
      (base.track.beam_bottom_m+base.track.beam_top_m)/2,(next-s)*(1+base.track.gauge_m/2/arc.radius_m)+.004,
      base.track.beam_width_m+.004,base.track.beam_top_m-base.track.beam_bottom_m,yaw);
  }
}
const geometry=scene.geometry.map(g=>{
  const v=Buffer.from(g.p,"base64"),idx=Buffer.from(g.i,"base64");
  const p=new Float32Array(v.buffer,v.byteOffset,v.byteLength/4),ids=new Uint32Array(idx.buffer,idx.byteOffset,idx.byteLength/4);
  const bounds=new T.Box3(),vector=new T.Vector3();
  for(const i of ids)bounds.expandByPoint(vector.fromArray(p,3*i));
  return {bounds,p,ids};
});
const tri=new T.Triangle(),xf=new T.Matrix4(),bb=new T.Box3(),hits=[];
let triangles=0,exact=0;
function instance(g,world,desc,candidates){
  bb.copy(g.bounds).applyMatrix4(world);
  const filtered=candidates.filter(q=>q.aabb.intersectsBox(bb));
  for(const f of filtered){
    xf.multiplyMatrices(f.matrix,world);
    for(let i=0;i<g.ids.length;i+=3){
      ++exact;
      tri.a.fromArray(g.p,3*g.ids[i]).applyMatrix4(xf);
      tri.b.fromArray(g.p,3*g.ids[i+1]).applyMatrix4(xf);
      tri.c.fromArray(g.p,3*g.ids[i+2]).applyMatrix4(xf);
      if(f.box.intersectsTriangle(tri)){
        if(hits.length<30&&!hits.some(h=>h.desc===desc&&h.name===f.name))hits.push({desc,name:f.name,xy:[f.x,f.y]});
        break;
      }
    }
  }
}
for(const [,gid,mi,matrix] of scene.instances){
  const g=geometry[gid];triangles+=g.ids.length/3;
  instance(g,worldMatrix.fromArray(matrix),scene.materials[mi].name,tests);
}
const unit=new T.BoxGeometry(1,1,1),bodyTests=tests.slice(0,poses.length);
const cube={bounds:new T.Box3(new T.Vector3(-.5,-.5,-.5),new T.Vector3(.5,.5,.5)),p:unit.attributes.position.array,ids:unit.index.array};
for(const c of columns){
  const extent=c.aabb.getSize(new T.Vector3()),center=c.aabb.getCenter(new T.Vector3());
  worldMatrix.makeScale(extent.x,extent.y,extent.z).setPosition(center);
  instance(cube,worldMatrix,"new "+c.name,bodyTests);
}
// Independently compare the rendered articulation with Python's fixed chord.
// For each coned wheel flange, test its cross-section below the running surface
// against the straight/annular/straight lower flanges of the surveyed rails.
const art=runInNewContext(meshSource+"\nbuildSquareRailMesh",{})(T,new T.Scene(),base,spec);
art.setVisible(true);
function lateral(x,y){
  const [cx,cy]=arc.center_xy_m;
  if(x<=cx)return y-spec.stations[0].xy_m[1];
  if(y>=cy)return spec.stations[1].xy_m[0]-x;
  return arc.radius_m-Math.hypot(x-cx,y-cy);
}
const centre=new T.Vector3(),v=new T.Vector3(),iw=new T.Matrix4(),mw=new T.Matrix4();
const round=n=>+n.toFixed(8);
let maxError=0,minGap=Infinity,maxOff=0,sampled=0;
for(let j=0;j<poses.length;j++){
  const s=j*(spec.stations[1].s_m/(poses.length-1));
  art.setState({route_id:spec.id,path_s_m:s});art.root.updateWorldMatrix(true,true);
  art.car.getWorldPosition(centre);
  const expected=poses[j];
  maxError=Math.max(maxError,Math.hypot(centre.x-expected[0],centre.y-expected[1]));
  assert.ok(Math.abs(expected[2]-art.car.rotation.z)<1e-8);
  for(const wheel of art.wheels){
    wheel.getWorldPosition(centre);
    const actual=lateral(centre.x,centre.y),side=Math.sign(actual);
    const axis=side*(base.track.gauge_m/2+car.wheel_offset_outboard_m);
    maxOff=Math.max(maxOff,Math.abs(actual-axis));
    const ring=wheel.children.find(o=>o.isInstancedMesh&&o.material.name==="Rail · steel");
    assert.ok(ring);
    // The first steel cylinder in the wheel is the outer flange ring.
    ring.getMatrixAt(0,iw);mw.multiplyMatrices(ring.matrixWorld,iw);
    const vertex=ring.geometry.getAttribute("position");
    for(let k=0;k<vertex.count;k++){
      v.fromBufferAttribute(vertex,k).applyMatrix4(mw);
      if(v.z>=base.track.running_surface_m+0.001 || v.z<=base.track.beam_bottom_m)continue;
      minGap=Math.min(minGap,side*lateral(v.x,v.y)-base.track.gauge_m/2-base.track.beam_width_m/2);
      sampled++;
    }
  }
}
assert.ok(sampled>100000);
assert.ok(minGap>=0,"Rendered wheel flange cuts the lower steel rail: "+minGap+" m");
const result={schema:"loadwise-rail-curve-triangles/1",factory_geometry_sha256:prior.geometry_sha256,curve_sha256_lf:survey.source_sha256_lf,
  poses:poses.length,instances:scene.instances.length,factory_triangles:triangles,registered_oriented_volumes:tests.length,
  candidate_triangle_tests:exact,pad_m:pad,hits,bogie_clearance:{mesh_sha256_lf:sha(meshSource.replaceAll("\r\n","\n")),
    curve_poses:poses.length,sampled_wheel_flange_vertices:sampled,max_deck_pose_error_m:round(maxError),
    maximum_axle_off_center_m:round(maxOff),minimum_flange_to_lower_beam_m:round(minGap)}};
if(hits.length)console.error(JSON.stringify(hits));
check(result);
if(mode==="--write")await writeFile(out,JSON.stringify(result,null,2)+"\n");
else {assert.equal(mode,"--check");assert.deepEqual(result,await read(out));}
console.log(JSON.stringify(result));
