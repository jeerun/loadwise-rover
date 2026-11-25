// Extract the registered Three meshes and materials at the exact INSERT shutter for USD.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gzipSync} from "node:zlib";
import {until,withBrowser} from "../operator_ui/chromium.mjs";
const root=fileURLToPath(new URL("../",import.meta.url)),[py,chrome,output]=process.argv.slice(2);
if(!py||!chrome||!output)throw Error("Usage: node isaac_bridge/export_mobile_stage.mjs <python> <chrome> <build/cache.json.gz>");
const target=path.resolve(output),html=path.join(root,"submission/Mobile-Battery.html"),sha=b=>createHash("sha256").update(b).digest("hex");
await mkdir(path.dirname(target),{recursive:true});
await withBrowser(py,chrome,async({cdp,evaluate})=>{
  await cdp("Page.navigate",{url:pathToFileURL(html).href+"?photo=1&view=pack&tick=1496"});
  await until(()=>evaluate("document.body?.dataset.ready==='yes'&&mobileBatteryInspection().texturesReady"),"recorded 14.96 s photograph");
  // Observe the source scene after application of the 14 archived link transforms.
  await evaluate("THREE.Scene.prototype.onBeforeRender=function(){window.mobileSourceScene=this};window.dispatchEvent(new Event('resize'))");
  const model=await evaluate(`(()=>{
    const S=mobileSourceScene,T=THREE;S.updateMatrixWorld(true);
    const out={geometry:[],materials:[],instances:[],source:mobileBatteryInspection()},geos=new Map(),mats=new Map();
    S.traverseVisible(n=>{
      if(!n.isMesh||n.material.transparent)return;
      let root=n.parent;while(root&&!(Object.keys(out.source.binds).some(k=>root.name.startsWith(k+"/"))))root=root.parent;
      const group=root?.name||"hall";
      if(!geos.has(n.geometry.uuid)){
        const g=n.geometry,attr=(key)=>g.attributes[key]?Array.from(g.attributes[key].array):null;
        geos.set(g.uuid,out.geometry.length);out.geometry.push({p:attr("position"),n:attr("normal"),uv:attr("uv"),i:g.index?Array.from(g.index.array):null});
      }
      const m=n.material;
      if(!mats.has(m.uuid)){
        const img=m.map?.image;let map=null;
        if(img instanceof HTMLCanvasElement)map=img.toDataURL("image/png").split(",")[1];
        else if(img&&m.normalMap)map="concrete";
        mats.set(m.uuid,out.materials.length);out.materials.push({name:m.name,color:m.color.toArray(),rough:m.roughness,metal:m.metalness,
          emission:m.emissive?.toArray()||[0,0,0],map});
      }
      const local=root?root.matrixWorld.clone().invert():new T.Matrix4();
      const world=local.multiply(n.matrixWorld),temp=new T.Matrix4();
      for(let i=0;i<(n.isInstancedMesh?n.count:1);i++){
        if(n.isInstancedMesh)n.getMatrixAt(i,temp);else temp.identity();
        out.instances.push([group,geos.get(n.geometry.uuid),mats.get(m.uuid),world.clone().multiply(temp).toArray()]);
      }
    });return out;
  })()`);
  assert.equal(model.source.tick,1496);assert.equal(Object.keys(model.source.binds).length,4);
  model.source_page_sha256=sha(await readFile(html));const b=Buffer.from(JSON.stringify(model));
  await writeFile(target,gzipSync(b,{level:6}));console.log("Real optical register:",model.instances.length,"instances,",model.materials.length,"materials,",model.geometry.length,"geometries");
});
