// Export original shipping-workcell meshes in the measured link-local frames for USD.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync,gzipSync} from "node:zlib";
import {until,withBrowser} from "../operator_ui/chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));
const [py,chrome,tickString,output,previewHtml]=process.argv.slice(2),tick=Number(tickString);
assert.ok(py&&chrome&&Number.isInteger(tick)&&tick>0&&output,"Usage: node isaac_bridge/export_shipping_door_stage.mjs PYTHON CHROME TICK BUILD.json.gz [HTML]");
const raw=path.join(root,"results/endurance-v2/shipping-door/nominal");
const poses=JSON.parse(gunzipSync(await readFile(path.join(raw,"poses.json.gz"))));
const frame=poses.frames.find(f=>f.tick===tick);
assert.ok(frame,"Requested shutter tick absent from measured run");
const html=previewHtml?path.resolve(previewHtml):path.join(root,"submission/Shipping-F.html");
const target=path.resolve(output),sha=b=>createHash("sha256").update(b).digest("hex");
await mkdir(path.dirname(target),{recursive:true});
await withBrowser(py,chrome,async({cdp,evaluate})=>{
  await cdp("Page.navigate",{url:pathToFileURL(html).href+`?photo=1&tick=${tick}&view=gate`});
  await until(()=>evaluate(`typeof shippingDoorInspection==='function'&&shippingDoorInspection()?.tick===${tick}&&shippingDoorInspection().texturesReady&&shippingDoorInspection().sceneDraw`),"recorded native shipping frame");
  await evaluate("THREE.Scene.prototype.onBeforeRender=function(){window.__shippingPhotograph=this};document.getElementById('resetCamera').click()");
  await until(()=>evaluate("!!window.__shippingPhotograph"),"current shipping scene");
  const model=await evaluate(`(()=>{
    const T=THREE,S=window.__shippingPhotograph,src=shippingDoorInspection();
    S.updateMatrixWorld(true);
    const out={geometry:[],materials:[],instances:[],source:{run_id:src.run_id,tick:src.tick,time_s:src.time_s,binds:src.binds},groups:{}};
    const truck=S.getObjectByName("Shipping F · parked van");
    if(!truck || !truck.visible)throw new Error("Missing shared parked delivery vehicle");
    const box=new T.Box3().setFromObject(truck,true);let meshCount=0;
    truck.traverseVisible(n=>{if(n.isMesh)meshCount++;});
    out.parked_van={role:"Parked optical scenery",bounds_xyz_m:[box.min.toArray(),box.max.toArray()],meshes:meshCount};
    const geos=new Map(),mats=new Map(),names=new Set(${JSON.stringify(Object.entries(poses.link_order).flatMap(([name,links])=>links.map(link=>name+"/"+link)))});
    function indexGeometry(g,start,count) {
      const id=g.uuid+"|"+start+"|"+count;
      if(!geos.has(id)){
        const attr=key=>g.getAttribute(key)?Array.from(g.getAttribute(key).array):null;
        const ix=g.index?Array.from(g.index.array):Array.from({length:g.getAttribute("position").count},(_,k)=>k);
        geos.set(id,out.geometry.length);
        out.geometry.push({p:attr("position"),n:attr("normal"),uv:attr("uv"),i:ix.slice(start,start+count)});
      }
      return geos.get(id);
    }
    function indexMaterial(m) {
      if(!mats.has(m.uuid)){
        const im=m.map?.image, name=m.name||"";
        let map=null;
        if(im instanceof HTMLCanvasElement)map=im.toDataURL("image/png").split(",")[1];
        else if(im && /floor|slab|concrete/i.test(name))map="concrete";
        mats.set(m.uuid,out.materials.length);
        out.materials.push({name,color:m.color?.toArray()||[.4,.4,.4],rough:m.roughness??.6,metal:m.metalness??0,
          emission:m.emissive?.toArray()||[0,0,0],map});
      }
      return mats.get(m.uuid);
    }
    S.traverseVisible(n=>{
      if(!n.isMesh || !n.geometry?.getAttribute("normal"))return;
      let bone=n;while(bone&&!names.has(bone.name))bone=bone.parent;
      const group=bone?.name||"hall";
      if(bone)out.groups[group]={position:bone.getWorldPosition(new T.Vector3()).toArray(),orientation:bone.getWorldQuaternion(new T.Quaternion()).toArray()};
      const reg=bone?bone.matrixWorld.clone().invert():new T.Matrix4();
      const matrix=reg.multiply(n.matrixWorld),temp=new T.Matrix4(),g=n.geometry;
      const total=g.index?g.index.count:g.getAttribute("position").count;
      const groups=Array.isArray(n.material)?g.groups:[{start:0,count:total,materialIndex:0}];
      for(const range of groups){
        const mat=Array.isArray(n.material)?n.material[range.materialIndex]:n.material;
        if(!mat || (mat.transparent&&mat.opacity<.55))continue;
        const gi=indexGeometry(g,range.start,range.count),mi=indexMaterial(mat);
        for(let j=0;j<(n.isInstancedMesh?n.count:1);j++){
          if(n.isInstancedMesh)n.getMatrixAt(j,temp);else temp.identity();
          out.instances.push([group,gi,mi,matrix.clone().multiply(temp).toArray()]);
        }
      }
    });
    return out;
  })()`);
  assert.equal(model.source.run_id,poses.run_id);
  for(const [name,links] of Object.entries(poses.link_order)){
    if(!["gate","rover"].includes(name))continue;
    for(const [i,link] of links.entries()){
      const group=model.groups[name+"/"+link],p=frame.poses[name][i];
      assert.ok(group,name+"/"+link);
      assert.ok(group.position.every((x,j)=>Math.abs(x-p[j])<2e-6),"Unregistered translation for "+link);
      const dot=group.orientation.reduce((a,v,j)=>a+v*p[3+j],0);
      assert.ok(Math.abs(1-Math.abs(dot))<2e-7,"Unregistered rotation for "+link);
    }
  }
  model.source_page_sha256=sha(await readFile(html));
  await writeFile(target,gzipSync(Buffer.from(JSON.stringify(model)),{level:6}));
  console.log("Verified link-local optics",model.source.run_id,tick,model.instances.length,"instances");
});
