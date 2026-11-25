// Rehydrate the exact presentation mesh and check its registration to free-body observations.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync,writeFileSync} from "node:fs";
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";
import vm from "node:vm";
import {gunzipSync} from "node:zlib";

process.chdir(fileURLToPath(new URL("../",import.meta.url)));
const T=createRequire(import.meta.url)("./vendor/three-r160/three.min.js"),read=p=>readFileSync(p);
const sha=b=>createHash("sha256").update(b).digest("hex"),json=p=>JSON.parse(read(p));
const dir="results/scout-pivot-grip",source=dir+"/native/motion/",asset=dir+"/mechanism.json.gz";
const helper="operator_ui/static/factory_gripper_mechanism.js";
const art=JSON.parse(gunzipSync(read(asset))),record=json(source+"receipt.json"),geom=json(source+"geometry.json");
assert.equal(sha(read(source+"geometry.json")),art.source_geometry_sha256);
assert.equal(sha(read(source+"world.sdf")),art.source_world_sha256);
assert.equal(sha(read(source+"receipt.json")),art.source_receipt_sha256);
assert.equal(sha(read(source+"frames.ndjson.gz")),art.source_poses_sha256);
assert.equal(art.run_id,record.run_id);
assert.equal(art.decision_owner,"QNX wheel torque");
const scopes=new Map(geom.links.map(link=>[link.name,link.visuals]));
const frames=gunzipSync(read(source+"frames.ndjson.gz")).toString().trim().split(/\r?\n/).map(JSON.parse);
const links=Object.fromEntries(geom.links.map(row=>[row.name,new T.Group()]));
const context=vm.createContext({});
vm.runInContext(read(helper).toString(),context);
const tooling=context.factoryGripperMechanism(T,links,{geometry:geom,mechanism:art});
assert.deepEqual([...tooling.replacedLinks].sort(),Object.keys(links).filter(n=>n!=="floor").sort());
const positionTolerance=.00020;
let parts=0,triangles=0,jawVertices=0,maxExcess=0,maxJointError=0;
for(const m of tooling.roots)m.traverse(o=>{if(o.isMesh){parts++;triangles+=o.geometry.index.count/3;}});
function boxExcess(point,box){
  return Math.max(...box.size.map((v,i)=>Math.abs(point.getComponent(i)-box.pose[i])-v/2));
}
for(const l of ["pad_l","pad_r"]){
  const solids=scopes.get(l);
  assert.deepEqual(solids.map(s=>s.name).sort(),["cross","face"]);
  for(const s of solids)assert.deepEqual(s.pose.slice(3),[0,0,0,1]);
  links[l].traverse(m=>{
    if(!m.isMesh)return;
    const a=m.geometry.attributes.position,p=new T.Vector3();
    for(let i=0;i<a.count;i++){
      p.fromBufferAttribute(a,i);jawVertices++;
      // A concealed optical shelf would fall outside both physical boxes.
      maxExcess=Math.max(maxExcess,Math.min(...solids.map(s=>boxExcess(p,s))));
    }
  });
}
assert(maxExcess<.00005,`Optical jaw exceeds contact geometry by ${maxExcess} metres`);
const top=scopes.get("source").find(s=>s.name==="support");
const tongue=art.instances.find(p=>p.link==="source"&&p.part==="Machined transfer nest");
const vertices=art.geometry[tongue.geometry].positions,matrix=new T.Matrix4().fromArray(tongue.matrix);
const tongueBounds=new T.Box3();
for(let i=0;i<vertices.length;i+=3)tongueBounds.expandByPoint(new T.Vector3().fromArray(vertices,i).applyMatrix4(matrix));
const tongueDimensions=tongueBounds.getSize(new T.Vector3()).toArray();
for(let i=0;i<3;i++)assert(Math.abs(top.size[i]-tongueDimensions[i])<.00005);
const jointComparisons=[];
for(const s of ["l","r"]){
  jointComparisons.push(["upper_"+s,"lower_"+s],["lower_"+s,"wrist_"+s]);
}
let minOpticalGap=Infinity,minPhysicalGap=Infinity,maxDifference=0,holdFrames=0;
for(const frame of frames){
  assert.equal(frame.session_id,art.run_id);
  for(let i=0;i<frame.links.length;i++){
    const group=links[frame.links[i]],pose=frame.poses[i];
    group.position.fromArray(pose);group.quaternion.fromArray(pose,3);group.updateMatrixWorld(true);
  }
  for(const [a,b] of jointComparisons){
    const end=new T.Vector3().fromArray(art.joints[a].distal_m).applyMatrix4(links[a].matrixWorld);
    maxJointError=Math.max(maxJointError,end.distanceTo(links[b].position));
  }
  if(frame.time_s>=record.hold_window_s[0]&&frame.time_s<=record.hold_window_s[1]){
    const bottom=new T.Box3().setFromObject(links.specimen,true).min.z;
    const gap=bottom-(links.source.position.z+top.pose[2]+top.size[2]/2);
    minOpticalGap=Math.min(gap,minOpticalGap);minPhysicalGap=Math.min(frame.telemetry.clearance_m,minPhysicalGap);
    maxDifference=Math.max(maxDifference,Math.abs(gap-frame.telemetry.clearance_m));holdFrames++;
  }
}
assert(holdFrames>0&&minPhysicalGap>.020);
assert(maxJointError<positionTolerance);
// The visual cartridge has eased edges, so at a slight tilt its bottom can lie
// just above the perfectly sharp corner used by the physical contact model.
assert(maxDifference<positionTolerance);
const mm=v=>Number((v*1000).toFixed(5));
const report={schema:"loadwise-pivot-optical-registration/1",run_id:art.run_id,
  source_receipt_sha256:art.source_receipt_sha256,source_frames_sha256:art.source_poses_sha256,mesh_sha256:sha(read(asset)),
  observer_sha256_lf:sha(read("operator_ui/check_pivot_optics.mjs").toString().replaceAll("\r\n","\n")),
  renderer_sha256_lf:sha(read(helper).toString().replaceAll("\r\n","\n")),displayed_links:tooling.roots.length,
  merged_draws:parts,triangles,jaw_vertices:jawVertices,jaw_envelope_excess_mm:mm(maxExcess),
  receiving_tongue_size_mm:tongueDimensions.map(mm),joint_endpoint_joins:jointComparisons.length*frames.length,
  maximum_endpoint_error_mm:mm(maxJointError),hold_frames_at_25_hz:holdFrames,
  minimum_optical_part_clearance_mm:mm(minOpticalGap),minimum_sampled_solver_part_clearance_mm:mm(minPhysicalGap),
  maximum_display_to_solver_clearance_difference_mm:mm(maxDifference),registration_tolerance_mm:mm(positionTolerance)};
const output=dir+"/optical-registration.json";
if(process.argv.includes("--write"))writeFileSync(output,JSON.stringify(report,null,2)+"\n");
else assert.deepEqual(report,json(output));
console.log(JSON.stringify(report,null,2));
