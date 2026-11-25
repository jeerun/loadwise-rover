// Bake the recorded Scout's link-local presentation tooling for both Three.js and USD.
// Run from the checkout root with Node; the sole library is the repository's pinned Three.js.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync, writeFileSync, mkdirSync} from "node:fs";
import {createRequire} from "node:module";
import {dirname, join} from "node:path";
import {fileURLToPath} from "node:url";
import vm from "node:vm";
import {gzipSync, gunzipSync} from "node:zlib";

const root=fileURLToPath(new URL("../",import.meta.url));
const library="operator_ui/vendor/three-r160/three.min.js";
const shell="operator_ui/static/factory_scout_mechanism.js";
const tooling="operator_ui/static/studio_scout_rig.js";
const baker="operator_ui/export_gripper_mechanism.mjs";
const take="results/scout-balanced/native/place/2g-2ms/motion";
const run="scout-floor-6ceaef9c535d4bdb";
const read=path=>readFileSync(join(root,path));
const sha=data=>createHash("sha256").update(data).digest("hex");
const normalized=path=>sha(read(path).toString().replace(/\r\n/g,"\n"));
const receipt=JSON.parse(read(take+"/receipt.json"));
const record=JSON.parse(read(take+"/geometry.json"));
assert.equal(receipt.session_id,run);
assert.equal(receipt.step_s,.002);
for(const file of ["geometry.json","world.sdf"]){
  assert.equal(sha(read(take+"/"+file)),receipt.artifact_sha256[file]);
}
const T=createRequire(import.meta.url)(join(root,library));
assert.equal(T.REVISION,"160");
const scope=vm.createContext({window:{}});
vm.runInContext(read(shell).toString(),scope);
vm.runInContext(read(tooling).toString(),scope);
const authored=new Map(), stock=new Map();
function material(color,metalness,roughness){
  const key=[color,metalness,roughness].join(" ");
  if(!stock.has(key))stock.set(key,new T.MeshStandardMaterial({name:"Tooling "+color,color,metalness,roughness}));
  return stock.get(key);
}
function mesh(parent,geo,finish,pos,scale){
  const m=new T.Mesh(geo,finish);
  if(pos)m.position.fromArray(pos);
  if(scale)m.scale.fromArray(scale);
  parent.add(m);
  return m;
}
const solids=new Map();
function rounded(parent,pos,dimensions,finish){
  const key=dimensions.join("/");
  if(!solids.has(key)){
    const [x,y,z]=dimensions,r=Math.min(x,y,z)*.16,b=.40*r,a=x/2-b,c=y/2-b;
    const shape=new T.Shape();
    shape.moveTo(-a+r,-c);shape.lineTo(a-r,-c);shape.quadraticCurveTo(a,-c,a,-c+r);
    shape.lineTo(a,c-r);shape.quadraticCurveTo(a,c,a-r,c);
    shape.lineTo(-a+r,c);shape.quadraticCurveTo(-a,c,-a,c-r);
    shape.lineTo(-a,-c+r);shape.quadraticCurveTo(-a,-c,-a+r,-c);
    const geo=new T.ExtrudeGeometry(shape,{depth:z-2*b,bevelThickness:b,bevelSize:b,bevelSegments:2,curveSegments:4,steps:1});
    geo.translate(0,0,-z/2+b);solids.set(key,geo);
  }
  return mesh(parent,solids.get(key),finish,pos);
}
const ctx={T,material,mesh,rounded};
const alloy=material("#92a5a5",.76,.31), iron=material("#45595c",.59,.39);
const graphite=material("#293639",.46,.47), polymer=material("#263031",.03,.76);
const orange=material("#ca632c",.07,.45),orangeLid=material("#df7742",.10,.40);
const ivory=material("#dacdb0",.03,.66),mark=material("#3a4240",.10,.55);
const mm=xs=>xs.map(v=>v*.001);
const groups=Object.fromEntries(record.links.map(link=>[link.name,new T.Group()]));
const topScrew=new T.CylinderGeometry(1,1,1,6);
function screw(parent,x,y,z,r,height=.30){
  const m=mesh(parent,topScrew,alloy,mm([x,y,z]),mm([r,height,r]));m.rotation.x=Math.PI/2;m.name="Socket head";
}
function fixture(parent,name,vis,station){
  const [x,y,z]=vis.size.map(v=>v*1000);
  if(name==="support"){
    // The optical work surface is flush with the solver's physical support plane.
    rounded(parent,[0,0,0],vis.size,alloy).name="Machined transfer nest";
    const id=station==="source"?1:2;
    for(let j=0;j<id;j++){
      rounded(parent,mm([x*.25+j*2,-y/2+.006,-.35]),mm([.9,.22,1.5]),orange).name="Station datum";
    }
    if(station==="receiver")for(const sign of [-1,1])for(const dir of [-1,1]){
      screw(parent,sign*(x/2-3.2),dir*(y/2-3),z/2-.13,1.35,.19);
    }
  }else if(name==="bracket"){
    // Layer the rail inside the measured 220 mm reach. A bolted gusset supports
    // its root on the post side; the robot enters at the other end.
    rounded(parent,[0,0,0],mm([x,y,z]),iron).name="Cantilever box section";
    rounded(parent,mm([0,0,-z*.37]),mm([x*1.08,y*.97,.90]),graphite).name="Rolled lower flange";
    for(const sign of [-1,1]){
      const shape=new T.Shape();
      shape.moveTo(.053,-.002);shape.lineTo(.106,-.002);shape.lineTo(.106,-.031);
      shape.lineTo(.101,-.031);shape.quadraticCurveTo(.091,-.013,.053,-.004);shape.closePath();
      const hole=new T.Path();hole.absellipse(.097,-.011,.0045,.0038,0,2*Math.PI,true);shape.holes.push(hole);
      const rib=new T.ExtrudeGeometry(shape,{depth:.0014,bevelThickness:.00017,bevelSize:.00017,bevelSegments:2,curveSegments:5});
      // Shape coordinates (y,z) with an extrusion along x.
      const m=mesh(parent,rib,iron,[sign*.0061,0,0]);m.quaternion.set(.5,.5,.5,.5);m.name="Pierced root gusset";
    }
  }else if(name==="post"){
    rounded(parent,[0,0,0],vis.size,iron).name="Pedestal";
    rounded(parent,mm([0,0,-z/2+1.9]),mm([24.5,21.8,3.8]),graphite).name="Anchor foot";
    for(const sign of [-1,1])screw(parent,sign*9,0,-z/2+4.10,1.60,.56);
    rounded(parent,mm([0,-y/2+.03,z*.22]),mm([x*.64,.28,10]),ivory).name="Inspection tag";
    for(let k=0;k<4;k++)rounded(parent,mm([-1.5+k*.79,-y/2-.13,z*.22]),mm([.38,.11,5.8-k*.3]),mark).name="Etched scale";
  }else rounded(parent,[0,0,0],vis.size,alloy).name="Nest spacer";
}
function specimen(parent,vis){
  const [x,y,z]=vis.size.map(v=>v*1000);
  const block=(pos,size,mat,label)=>{rounded(parent,mm(pos),mm(size),mat).name=label;};
  // Recess the dark seam in the true 27 x 30 x 20 mm free specimen envelope.
  block([0,0,-1.6],[x-.20,y-.20,z-3.2],orange,"Sample cartridge");
  block([0,0,z/2-3.14],[x-.40,y-.40,.65],graphite,"Lid seal");
  block([0,0,z/2-1.60],[x,y,3.20],orangeLid,"Formed lid");
  block([0,-1.8,z/2-.08],[14,10.8,.16],ivory,"Printed stock label");
  for(let i=0;i<12;i++){
    const width=[.39,.73,.25,.49][i%4];
    block([-5.1+i*.91,-3.1,z/2-.015],[width,4.8,.035],mark,"Stock code");
  }
  for(const sign of [-1,1])block([sign*(x/2-1.6),0,z/2-.16],[.8,y*.70,.27],orange,"Stacking skid");
}
const focus=new Set(["body","left","right","trim","forearm_l","forearm_r","pad_l","pad_r",
  "carriage_l","carriage_r","left_mount","right_mount","left_lever","right_lever",
  "balance_high","balance_low","specimen","source","receiver"]);
const proxy=record.links.flatMap(l=>l.visuals.map(v=>({...v,shape:v.type,link:l.name})));
scope.factoryScoutMechanism(T,groups,{meshes:proxy});
for(const {name:link,visuals} of record.links){
  if(!focus.has(link)||["body","left","right"].includes(link))continue;
  for(const vis of visuals){
    const g=new T.Group();g.name=vis.name;g.position.fromArray(vis.pose);g.quaternion.fromArray(vis.pose,3);
    groups[link].add(g);
    if(scope.window.buildStudioScoutRig(g,{...vis,anchor:link},ctx))continue;
    if(link==="source"||link==="receiver")fixture(g,vis.name,vis,link);
    else if(link==="specimen")specimen(g,vis);
    else if(link==="trim"||link.startsWith("balance_"))rounded(g,[0,0,0],vis.size,graphite).name="Trim mass";
    else throw new Error(link+"/"+vis.name+" is missing optics");
  }
}
const geometry={},materials={},instances=[];
const byGeom=new Map(),byMaterial=new Map(),byContent=new Map();
const precise=n=>Math.round(n*1e9)/1e9;
function geoKey(geo){
  if(byGeom.has(geo))return byGeom.get(geo);
  const pos=geo.getAttribute("position"),norm=geo.getAttribute("normal"),positions=[],normals=[],indices=[],unique=new Map();
  const count=geo.index?.count??pos.count;
  for(let k=0;k<count;k++){
    const i=geo.index?geo.index.getX(k):k;
    const p=[pos.getX(i),pos.getY(i),pos.getZ(i)].map(precise),n=[norm.getX(i),norm.getY(i),norm.getZ(i)].map(precise),key=[...p,...n].join("/");
    if(!unique.has(key)){unique.set(key,positions.length/3);positions.push(...p);normals.push(...n);}
    indices.push(unique.get(key));
  }
  const body={positions,normals,indices},fingerprint=sha(JSON.stringify(body));
  if(!byContent.has(fingerprint)){
    const id="g"+Object.keys(geometry).length;geometry[id]=body;byContent.set(fingerprint,id);
  }
  const id=byContent.get(fingerprint);byGeom.set(geo,id);return id;
}
function matKey(mat){
  if(!byMaterial.has(mat)){
    const id="m"+byMaterial.size;byMaterial.set(mat,id);
    materials[id]={name:mat.name,color_srgb:mat.color.clone().convertLinearToSRGB().toArray().map(precise),
      roughness:mat.roughness,metalness:mat.metalness,emissive:mat.emissive.toArray().map(precise)};
  }
  return byMaterial.get(mat);
}
for(const link of focus){
  const group=groups[link];group.updateMatrixWorld(true);
  group.traverse(node=>{
    if(!node.isMesh)return;
    function add(matrix){
      assert(Math.abs(matrix.determinant())>1e-17,link+" singular transform");
      instances.push({link,part:node.name||node.material.name,geometry:geoKey(node.geometry),material:matKey(node.material),
        matrix:matrix.toArray().map(precise)});
    }
    if(node.isInstancedMesh)for(let i=0;i<node.count;i++){
      const local=new T.Matrix4();node.getMatrixAt(i,local);add(node.matrixWorld.clone().multiply(local));
    }else add(node.matrixWorld);
  });
}
assert.equal(new Set(instances.map(row=>row.link)).size,focus.size);
const sources=[baker,shell,tooling,library];
const asset={schema:"loadwise-scout-gripper-mechanism/1",run_id:run,units:"m",frame:"Gazebo link-local, xyzw poses, column-major matrices",
  source_dir:take,source_world_sha256:receipt.artifact_sha256["world.sdf"],source_geometry_sha256:receipt.artifact_sha256["geometry.json"],
  sources_sha256_lf:Object.fromEntries(sources.map(path=>[path,normalized(path)])),geometry,materials,instances};
const raw=Buffer.from(JSON.stringify(asset)),out=join(root,"results/scout-grip-review/mechanism.json.gz");
if(process.argv.includes("--check"))assert.deepEqual(gunzipSync(readFileSync(out)),raw);
else{mkdirSync(dirname(out),{recursive:true});writeFileSync(out,gzipSync(raw,{level:9}));}
console.log(JSON.stringify({links:focus.size,parts:instances.length,prototypes:Object.keys(geometry).length,bytes:readFileSync(out).length,sha256:sha(readFileSync(out))}));
