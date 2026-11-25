// Capture the actual square page scene, including cut apertures and displayed equipment.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gzipSync,gunzipSync} from "node:zlib";
import {until,withBrowser} from "../operator_ui/chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));
const [py,chrome,htmlArg,outArg]=process.argv.slice(2);
assert.ok(py&&chrome&&htmlArg&&outArg,"Usage: node isaac_bridge/export_square_factory_stage.mjs PYTHON CHROME SQUARE.html MODEL.json.gz");
const html=path.resolve(htmlArg),out=path.resolve(outArg),sha=s=>createHash("sha256").update(s).digest("hex");
const sitePath=path.join(root,"sim/factory_square.json"),inventoryPath=path.join(root,"sim/square_equipment.json");
const site=JSON.parse(await readFile(sitePath)),inventory=JSON.parse(await readFile(inventoryPath));
const shipping=path.join(root,"results/endurance-v2/shipping-door/nominal"),motion=await readFile(path.join(shipping,"poses.json.gz"));
const original=JSON.parse(gunzipSync(motion)),frame=original.frames.find(f=>f.tick===528);
const native=JSON.parse(await readFile(path.join(shipping,"native.json")));
assert.equal(native.run_id,original.run_id);assert.equal(native.exit_code,0);
await mkdir(path.dirname(out),{recursive:true});
await withBrowser(py,chrome,async({cdp,evaluate,exceptions})=>{
  await cdp("Page.navigate",{url:pathToFileURL(html).href+"?photo=1"});
  await until(()=>evaluate("!!window.squarePhoto?.scene?.getObjectByName('Square factory')"),"actual square scene rendered");
  await until(()=>evaluate(`(()=>{
    const root=window.squarePhoto.scene.getObjectByName("Square factory");let ready=true;
    root.traverseVisible(o=>{if(!o.isMesh)return;for(const m of [].concat(o.material)){
      for(const tex of [m.map,m.normalMap])if(tex&&!(tex.image instanceof HTMLCanvasElement)&&!tex.image?.naturalWidth)ready=false;
    }});return ready;
  })()`),"all factory color maps decoded");
  const model=await evaluate(`(()=>{
    const T=THREE,s=window.squarePhoto.scene,root=s.getObjectByName("Square factory"),p=${JSON.stringify(site.portals)};
    const spec=${JSON.stringify(inventory.equipment)};
    root.updateWorldMatrix(true,true);
    const meshes=[];root.traverseVisible(o=>{if(o.isMesh&&(!o.isInstancedMesh||o.count>0))meshes.push(o);});
    const geometry=[],materials=[],instances=[],gs=new Map(),ms=new Map();
    const encode=a=>{const b=new Uint8Array(a.buffer);let str="";for(let i=0;i<b.length;i+=24576)str+=String.fromCharCode(...b.subarray(i,i+24576));return btoa(str);};
    const bytes=(a,dim)=>{if(!a)return null;const v=new Float32Array(a.count*dim);
      for(let i=0;i<a.count;i++){v[i*dim]=a.getX(i);v[i*dim+1]=a.getY(i);if(dim===3)v[i*dim+2]=a.getZ(i);}return encode(v);};
    function geometryId(g,offset,size){
      const k=g.uuid+"|"+offset+"|"+size;if(!gs.has(k)){
        const n=g.getAttribute("normal"),pp=g.getAttribute("position"),uv=g.getAttribute("uv");
        const ids=Uint32Array.from({length:size},(_,i)=>g.index?g.index.getX(offset+i):offset+i);
        gs.set(k,geometry.length);geometry.push({p:bytes(pp,3),n:bytes(n,3),uv:bytes(uv,2),i:encode(ids)});
      }return gs.get(k);
    }
    function materialId(m){if(!ms.has(m.uuid)){
      const im=m.map?.image,name=m.name||"";let map=null;
      if(im instanceof HTMLCanvasElement)map=im.toDataURL("image/png").split(",")[1];
      else if(im&&/floor|slab|concrete/i.test(name))map="concrete";
      else if(im instanceof HTMLImageElement&&im.naturalWidth){
        const cv=document.createElement("canvas");cv.width=im.naturalWidth;cv.height=im.naturalHeight;
        cv.getContext("2d").drawImage(im,0,0);map=cv.toDataURL("image/png").split(",")[1];
      }
      ms.set(m.uuid,materials.length);materials.push({name,color:m.color?.toArray()||[.4,.4,.4],rough:m.roughness??.65,
        metal:m.metalness??0,emission:m.emissive?.toArray()||[0,0,0],map,
        source_albedo:/^[0-9a-f]{20}$/.test(m.map?.name)?m.map.name:null,
        source_normal:/^[0-9a-f]{20}$/.test(m.normalMap?.name)?m.normalMap.name:null,
        normal_scale:m.normalScale?.toArray()||[1,1],workshop_surface:m.userData?.workshopSurface||null,
        clearcoat:m.clearcoat||0,clearcoat_roughness:m.clearcoatRoughness??.3,
        canvas_normal:m.normalMap?.image instanceof HTMLCanvasElement?m.normalMap.image.toDataURL("image/png").split(",")[1]:null});
    }return ms.get(m.uuid);}
    const local=new T.Matrix4();
    for(const m of meshes){
      const g=m.geometry;if(!g.attributes.position||!g.attributes.normal)continue;
      const ranges=Array.isArray(m.material)?g.groups:[{start:0,count:g.index?g.index.count:g.attributes.position.count,materialIndex:0}];
      for(const seg of ranges){
        const mat=Array.isArray(m.material)?m.material[seg.materialIndex]:m.material;
        if(!mat||mat.transparent&&mat.opacity<.55)continue;
        const gi=geometryId(g,seg.start,seg.count),mi=materialId(mat);
        for(let j=0;j<(m.isInstancedMesh?m.count:1);j++){
          if(m.isInstancedMesh)m.getMatrixAt(j,local);else local.identity();
          instances.push(["hall",gi,mi,m.matrixWorld.clone().multiply(local).toArray()]);
        }
      }
    }
    const pathTest={},rc=new T.Raycaster(),probes=[-.35,0,.35],d=.42;
    for(const door of p.filter(o=>!["shipping_gate","packing_portal"].includes(o.id))){
      const [x,y]=door.xy_m,hits=[];
      for(const lateral of probes)for(const h of [.20,1.03,2.20])for(const sign of [-1,1]){
        const axis=door.axis==="x"?[1,0]:[0,1],cross=door.axis==="x"?[0,1]:[1,0];
        rc.near=.003;rc.far=2*d-.003;
        rc.set(new T.Vector3(x+cross[0]*lateral*door.width_m-sign*d*axis[0],
                            y+cross[1]*lateral*door.width_m-sign*d*axis[1],h),
               new T.Vector3(sign*axis[0],sign*axis[1],0));
        const entry=rc.intersectObjects(meshes,false)[0];
        if(entry)hits.push({lateral,h,sign,hit:entry.object.name||entry.object.material?.name||"mesh",p:entry.point.toArray()});
      }pathTest[door.id]={rays:18,blocked:hits};
    }
    const equipment={};
    for(const e of spec){
      const o=root.getObjectByProperty("userData",e.id)||(()=>{let r=null;root.traverse(e0=>{if(e0.userData.squareEquipmentId===e.id)r=e0;});return r;})();
      if(!o)throw Error("Missing equipment "+e.id);
      const b=new T.Box3().setFromObject(o,true),xyz=o.getWorldPosition(new T.Vector3());
      equipment[e.id]={state:o.userData.squareState,anchor:xyz.toArray(),bounds:[b.min.toArray(),b.max.toArray()],source:o.userData.source||null};
    }
    const full=new T.Box3(),pose={};
    for(const key of ${JSON.stringify(original.link_order.rover)}){
      const link=root.getObjectByName("rover/"+key);
      if(!link)throw Error("Missing source carrier link "+key);
      const b=new T.Box3().setFromObject(link,true);full.union(b);
      pose[key]=[...link.getWorldPosition(new T.Vector3()).toArray(),...link.getWorldQuaternion(new T.Quaternion()).toArray()];
    }
    equipment.carrier_f.bounds=[full.min.toArray(),full.max.toArray()];
    return {geometry,materials,instances,registration:root.userData.square,equipment,portal_rays:pathTest,shipping_poses:pose};
  })()`);
  assert.deepEqual(model.registration.bounds,site.bounds_xy_m);
  assert.equal(Object.keys(model.equipment).length,inventory.equipment.length);
  const blocked=Object.entries(model.portal_rays).filter(([,v])=>v.blocked.length);
  if(blocked.length){console.error(JSON.stringify(blocked).slice(0,3500));throw Error("A registered corridor intersects visible geometry");}
  assert.equal(exceptions.length,0,"Chromium raised an uncaught exception");
  model.site_sha256=sha(await readFile(sitePath));model.inventory_sha256=sha(await readFile(inventoryPath));model.source_page_sha256=sha(await readFile(html));
  for(const [key,p] of Object.entries(model.shipping_poses)){
    const q=frame.poses.rover[original.link_order.rover.indexOf(key)];
    assert.ok(p.slice(0,3).every((v,i)=>Math.abs(v-q[i])<1e-8));
    assert.ok(Math.abs(1-Math.abs(p.slice(3).reduce((v,x,i)=>v+x*q[3+i],0)))<1e-8);
  }
  model.equipment.carrier_f.source={run_id:native.run_id,tick:frame.tick,time_s:frame.time_s,poses_sha256:sha(motion),
    native_sha256:sha(await readFile(path.join(shipping,"native.json"))),wire_sha256:sha(await readFile(path.join(shipping,"wire.json.gz")))};
  await writeFile(out,gzipSync(Buffer.from(JSON.stringify(model)),{level:6}));
  console.log("Square projection:",model.instances.length,"mesh instances,",Object.keys(model.equipment).length,"registered machines,",Object.keys(model.portal_rays).length*18,"clear aperture rays");
});
