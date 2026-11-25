// Export the actual cutaway and recorded actor poses for the still cameras.
// The instrumentation lives only in an ignored local copy of the offline page.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,html="submission/index.html",out="build/optics/hall.json"]=process.argv.slice(2);
if(!chrome)throw Error("Pass the Python and Chromium executable paths.");
const root=path.dirname(path.resolve(out));
await mkdir(root,{recursive:true});
const original=await readFile(html,"utf8");
const hook="renderer.render(scene,mapCamera);";
assert.equal(original.split(hook).length,2,"Expected one dispatch renderer");
const capture=path.join(root,"instrumented.html");
await writeFile(capture,original.replace(hook,"window.opticalFloor={scene,camera:mapCamera,run,index};"+hook));

function sample(view){
  const {scene,camera,run,index}=window.opticalFloor;
  const T=window.THREE;
  const cache=window.floorExport??={geometry:{},materials:{},instances:{},cameras:{},anchors:{},sources:{},surfaces:new Map(),meshes:new Map()};
  const round=v=>Math.round(v*1e7)/1e7;
  const list=a=>Array.from(a,round);
  const tmp=new T.Matrix4(),world=new T.Matrix4();
  scene.updateMatrixWorld(true);
  const actorRoots=new Map();
  if(view==="inspection"){
    for(const [link,name] of Object.entries({body:"Scout instrument enclosure",left:"Scout left drive wheel",right:"Scout right drive wheel"})){
      const root=scene.getObjectByName(name);
      if(!root?.parent)throw Error("Missing recorded Scout link "+link);
      actorRoots.set(root,{link,group:root.parent});
    }
  }
  scene.traverseVisible(m=>{
    if(!m.isMesh)return;
    const g=m.geometry,mat=m.material;
    if(Array.isArray(mat))throw Error("Multi-material source requires geometry group handling");
    const gkey=cache.meshes.get(g)??"g"+cache.meshes.size;
    const mkey=cache.surfaces.get(mat)??"m"+cache.surfaces.size;
    if(!cache.meshes.has(g)){
      cache.meshes.set(g,gkey);
      cache.geometry[gkey]={positions:list(g.attributes.position.array),indices:g.index?Array.from(g.index.array):null,
        normals:g.attributes.normal?list(g.attributes.normal.array):null};
    }
    if(!cache.surfaces.has(mat)){
      cache.surfaces.set(mat,mkey);
      const color=list(mat.color.clone().convertLinearToSRGB().toArray());
      cache.materials[mkey]={name:mat.name||m.name||mkey,color,color_srgb:color,roughness:mat.roughness??.80,metalness:mat.metalness??0,
        emissive:mat.emissive?list(mat.emissive.toArray()):[0,0,0]};
    }
    const n=m.isInstancedMesh?m.count:1;
    for(let j=0;j<n;j++){
      if(m.isInstancedMesh){m.getMatrixAt(j,tmp);world.multiplyMatrices(m.matrixWorld,tmp);}else world.copy(m.matrixWorld);
      const matrix=list(world.elements), key=m.id+"/"+j+"/"+matrix.join(",");
      if(!cache.instances[key])cache.instances[key]={geometry:gkey,material:mkey,matrix,views:[]};
      cache.instances[key].views.push(view);
      for(let parent=m;parent;parent=parent.parent){
        const actor=actorRoots.get(parent);
        if(!actor)continue;
        cache.instances[key].actor_link=actor.link;
        cache.instances[key].link_local_matrix=list(actor.group.matrixWorld.clone().invert().multiply(world).elements);
        break;
      }
    }
  });
  const cam={type:camera.isPerspectiveCamera?"perspective":"orthographic",fov:camera.fov,aspect:camera.aspect,left:camera.left,right:camera.right,top:camera.top,bottom:camera.bottom,near:camera.near,far:camera.far,
    matrixWorld:camera.matrixWorld.toArray(),projectionMatrix:camera.projectionMatrix.toArray(),width:1600,height:900};
  cache.cameras[view]=cam;
  const anchors=factoryStationAnchors(data.handoffs);
  cache.anchors=anchors;
  const scout=mapJob==="scout",i=scout?+document.getElementById("floorMap").dataset.frame:index;
  cache.sources[view]={mode:scout?"Recorded host Scout poses in registered layout":"Recorded Gazebo poses, native QNX approval",
    run_id:scout?data.scout.mission:run.run_id,frame:i,simulation_s:scout?data.scout.frames[i][0]:run.poses[i][0],
    source:scout?data.scout.source:run.source,model_sha256:scout?null:data.model_sha256};
  if(actorRoots.size){
    cache.sources[view].link_matrices=Object.fromEntries([...actorRoots.values()].map(({link,group})=>[link,group.matrixWorld.toArray()]));
  }
  return {instances:Object.keys(cache.instances).length,cam,anchors};
}

await withBrowser(python,chrome,async({cdp,evaluate,exceptions})=>{
  await cdp("Emulation.setDeviceMetricsOverride",{width:1800,height:1080,deviceScaleFactor:1,mobile:false});
  await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
  await cdp("Page.navigate",{url:pathToFileURL(capture).href});
  await until(()=>evaluate("document.body?.dataset.ready==='true'"),"recording loaded",60000);
  await evaluate("document.getElementById('floor').scrollIntoView();document.getElementById('factoryOrbitMode')?.click();");
  await until(()=>evaluate("!!window.opticalFloor"),"actual 3D dispatch",60000);
  // A fixed canvas rectangle defines the optical gate without changing the camera fit.
  await evaluate("const fc=document.getElementById('floorMap');fc.style.setProperty('width','1600px','important');fc.style.setProperty('height','900px','important');update()");
  for(const [view,station] of [["hall","cell-b"],["storage","cell-a"],["outfeed","cell-b"],["inspection",null],["aisle","cell-b"],["line","cell-b"]]){
    if(view==="hall")await evaluate("select(primary('raised_offset','adaptive','cell-b'),true);time=data.hero.time_s;update()");
    else if(station){
      const handoff=station==="cell-a"?"raised":"conveyor";
      await evaluate("select(data.runs.find(r=>r.run_id===data.handoffs.find(h=>h.key==="+JSON.stringify(handoff)+").arrival),true);time=run.event_s;update()");
    }else await evaluate("document.getElementById('scoutPin').click();update()");
    await evaluate("document.getElementById('"+(view==="hall"?"mapHome":view==="aisle"?"mapAisle":view==="line"?"mapCell":"mapFocus")+"').click();update()");
    await evaluate("("+sample.toString()+")("+JSON.stringify(view)+")");
    {
      const image=await evaluate("(()=>{const e=window.opticalFloor;update();return document.getElementById('floorMap').toDataURL('image/png').split(',')[1];})()");
      await writeFile(path.join(root,"before-"+view+".png"),Buffer.from(image,"base64"));
    }
  }
  assert.deepEqual(exceptions,[]);
  const scene=await evaluate("(()=>{const b=window.floorExport;return {schema:'loadwise-optical-floor/1',geometry:b.geometry,materials:b.materials,instances:Object.values(b.instances),cameras:b.cameras,anchors:b.anchors,sources:b.sources};})()");
  assert.ok(scene.instances.length>100&&Object.keys(scene.cameras).length===6);
  scene.source={units:"metre",up:"+Z",matrix_order:"column-major",material_color_space:"sRGB",views:scene.sources};
  const payload=JSON.stringify(scene);
  await writeFile(out,payload+"\n");
  console.log(JSON.stringify({file:out,instances:scene.instances.length,geometries:Object.keys(scene.geometry).length,views:Object.keys(scene.cameras),
    source_html_sha256:createHash("sha256").update(original).digest("hex"),export_sha256:createHash("sha256").update(payload+"\n").digest("hex")}));
});
