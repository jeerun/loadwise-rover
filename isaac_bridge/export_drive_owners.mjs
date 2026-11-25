// Join original baked instances to the actual animated Three.js link subtrees.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import {gunzipSync} from "node:zlib";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "../operator_ui/chromium.mjs";

const [py,chrome,html,stage,output]=process.argv.slice(2);
assert.ok(output,"Usage: node isaac_bridge/export_drive_owners.mjs PYTHON CHROME SOURCE.html MODEL.json.gz OWNERS.json");
const digest=b=>createHash("sha256").update(b).digest("hex");
const stageBytes=await readFile(stage), source=JSON.parse(gunzipSync(stageBytes));
assert.equal(digest(await readFile(html)),source.source_page_sha256);
const keys=Object.keys(source.shipping_poses);
let witness;
await withBrowser(py,chrome,async({cdp,evaluate,exceptions})=>{
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href+"?photo=1"});
  await until(()=>evaluate("!!window.squarePhoto?.scene?.getObjectByName('Square factory')"),"square stage");
  const capture=await evaluate(`(async()=>{
    const root=squarePhoto.scene.getObjectByName("Square factory");root.updateWorldMatrix(true,true);
    const keys=${JSON.stringify(keys)}, originals=new Map(keys.map(k=>[root.getObjectByName("rover/"+k),k]));
    const bufferHash=async b=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",b)),n=>n.toString(16).padStart(2,"0")).join("");
    const instances=[], geometry=[], cached=new Map(), poses={};
    for(const [o,k] of originals){if(!o)throw Error("Missing "+k);poses[k]=[...o.getWorldPosition(new THREE.Vector3()).toArray(),...o.getWorldQuaternion(new THREE.Quaternion()).toArray()];}
    let ordinal=0;const local=new THREE.Matrix4();
    root.traverseVisible(m=>{
      if(!m.isMesh||m.isInstancedMesh&&m.count===0)return;
      const g=m.geometry,p=g.getAttribute("position"),n=g.getAttribute("normal");if(!p||!n)return;
      let owner=null;for(let o=m;o;o=o.parent)if(originals.has(o)){owner=originals.get(o);break;}
      for(const seg of Array.isArray(m.material)?g.groups:[{start:0,count:g.index?g.index.count:p.count,materialIndex:0}]){
        const mat=Array.isArray(m.material)?m.material[seg.materialIndex]:m.material;
        if(!mat||mat.transparent&&mat.opacity<.55)continue;
        const count=m.isInstancedMesh?m.count:1;
        if(owner){
          const key=g.uuid+"|"+seg.start+"|"+seg.count;
          if(!cached.has(key)){
            const pp=new Float32Array(p.count*3),nn=new Float32Array(n.count*3);
            for(let i=0;i<p.count;i++){pp.set([p.getX(i),p.getY(i),p.getZ(i)],3*i);nn.set([n.getX(i),n.getY(i),n.getZ(i)],3*i);}
            const indices=Uint32Array.from({length:seg.count},(_,i)=>g.index?g.index.getX(seg.start+i):seg.start+i);
            cached.set(key,geometry.length);geometry.push(Promise.all([pp,nn,indices].map(a=>bufferHash(a.buffer))));
          }
          for(let j=0;j<count;j++){
            if(m.isInstancedMesh)m.getMatrixAt(j,local);else local.identity();
            instances.push({idx:ordinal+j,owner,geometry:cached.get(key),material:mat.name||"",world:m.matrixWorld.clone().multiply(local).toArray()});
          }
        }
        ordinal+=count;
      }
    });
    return {instances,geometry:await Promise.all(geometry),total:ordinal,poses};
  })()`);
  assert.equal(exceptions.length,0);witness=capture;
});
assert.equal(witness.total,source.instances.length);assert.deepEqual(witness.poses,source.shipping_poses);
const remove=Object.fromEntries(keys.map(k=>[k,[]]));
const hashes=new Map();
for(const row of witness.instances){
  const [group,geo,mat,world]=source.instances[row.idx];
  assert.equal(group,"hall");assert.deepEqual(row.world,world);
  assert.equal(row.material,source.materials[mat].name);
  if(!hashes.has(geo))hashes.set(geo,["p","n","i"].map(k=>digest(Buffer.from(source.geometry[geo][k],"base64"))));
  assert.deepEqual(hashes.get(geo),witness.geometry[row.geometry]);remove[row.owner].push(row.idx);
}
assert.equal(keys.length,9);assert.ok(keys.every(k=>remove[k].length>0));
const target=path.resolve(output);await mkdir(path.dirname(target),{recursive:true});
await writeFile(target,JSON.stringify({schema:"loadwise-drive-owner-index/1",source_page_sha256:source.source_page_sha256,
  stage_sha256:digest(stageBytes),total_instances:witness.total,geometry_sha256:digest(JSON.stringify([source.geometry,source.materials,source.instances])),
  matched_positions_normals_triangles_materials_and_world_transforms:true,poses:witness.poses,remove},null,2)+"\n");
console.log("Matched",witness.instances.length,"instances across",keys.length,"recorded rover bodies from",witness.total,"survey instances.");
