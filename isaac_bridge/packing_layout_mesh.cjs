// Write the actual web scene's metric instance matrices and source triangles to stdout.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const root = path.resolve(__dirname, "..");
const T = require(path.join(root, "operator_ui/vendor/three-r160/three.min.js"));
const zone = JSON.parse(fs.readFileSync(path.join(root,"operator_ui/factory_annex.json")));
const context = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(root,"operator_ui/static/factory_annex.js"),"utf8"),context);
vm.runInContext(fs.readFileSync(path.join(root,"operator_ui/static/factory_interior.js"),"utf8"),context);
const group = context.buildPackingAnnex(T,new T.Scene(),zone);
const architecture = context.factoryInterior(T,new T.Scene(),zone);
const names = {425258:"skirt",b9b6a8:"concrete","868c80":"seam","354c53":"steel","8d9e9c":"zinc",
  ad8560:"wood","526f67":"despatch",be9365:"kraft",e4c996:"tape","29353a":"rubber",e3a44c:"yellow",efedde:"paper"};
const catalog = {geometry:{},materials:{},instances:[],fixture_ids:group.userData.fixtureIds,annex_count:group.userData.instanceCount};
for(const [collection,keyPrefix] of [[group,"annex"],[architecture,"architecture"]]){
collection.updateMatrixWorld(true);
collection.traverse(node=>{
  if(!node.isMesh)return;
  const geom = node.geometry;
  const key = keyPrefix+(geom.name||geom.type);
  if (!(key in catalog.geometry)) {
    catalog.geometry[key] = {positions:Array.from(geom.attributes.position.array), indices:Array.from(geom.index.array),
      normals:Array.from(geom.attributes.normal.array)};
  }
  const hex=node.material.color.getHexString(),finish=node.material.name||names[hex];
  if (!finish) throw Error("Unspecified annex finish "+hex);
  const mat=keyPrefix+finish.replaceAll(" ","_"),srgb=node.material.color.clone().convertLinearToSRGB().toArray();
  catalog.materials[mat]={name:finish,color:srgb,color_srgb:srgb,roughness:node.material.roughness,
    metalness:node.material.metalness,emissive:node.material.emissive.toArray()};
  for(let i=0;i<(node.isInstancedMesh?node.count:1);i++){
    const local=new T.Matrix4();if(node.isInstancedMesh)node.getMatrixAt(i,local);local.premultiply(node.matrixWorld);
    catalog.instances.push({geometry:key,material:mat,matrix:local.toArray(),views:["hall"]});
  }
});
}
catalog.architecture_count=architecture.children.reduce((total,node)=>total+node.count,0);
if(catalog.instances.length!==catalog.annex_count+catalog.architecture_count)throw Error("Lost a layout instance");
const [sx,sy]=zone.entry_xy_m,[,,low,high]=zone.transfer_aisle_bounds_xy_m;
function crossings(y,z){
  const ray=new T.Raycaster(new T.Vector3(sx-.58,y,z),new T.Vector3(1,0,0),0,1.16);
  return ray.intersectObjects([architecture,group],true).length;
}
catalog.portal_rays=[];
for(const y of [low+.10,sy,high-.10])for(const z of [.12,1.34,zone.clear_height_m-.10]){
  const hits=crossings(y,z);if(hits)throw Error("A physical-scale layout part blocks the proposed opening");
  catalog.portal_rays.push({y_m:y,z_m:z,crossings:hits});
}
catalog.wall_control_crossings=crossings(high+.60,1.34);
if(!catalog.wall_control_crossings)throw Error("Missing adjacent solid wall for the doorway check");
catalog.floor_profiles=zone.floor_features.map(f=>{
  const mesh=group.getObjectByName("Floor feature · "+f.id),samples=[];
  for(let i=1;i<f.profile_xz_m.length;i++){
    const [ax,az]=f.profile_xz_m[i-1],[bx,bz]=f.profile_xz_m[i];
    for(const t of [.25,.50,.75]){
      const x=ax+t*(bx-ax),expected=az+t*(bz-az),y=f.center_y_m;
      const ray=new T.Raycaster(new T.Vector3(x,y,.25),new T.Vector3(0,0,-1));
      const hit=ray.intersectObject(mesh,true)[0];
      if(!hit||Math.abs(hit.point.z-expected)>1e-6)throw Error("Floor cross-section differs: "+f.id);
      samples.push({x_m:x,y_m:y,expected_z_m:expected,mesh_z_m:hit.point.z});
    }
  }
  return {...f,samples};
});
process.stdout.write(JSON.stringify(catalog));
