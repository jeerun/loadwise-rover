// Capture the same surveyed machine the interactive desk draws, under its 50 Hz journal.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gzipSync} from "node:zlib";
import {until,withBrowser} from "../operator_ui/chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url)),[python,chrome,pageArg,outArg]=process.argv.slice(2);
assert.ok(outArg,"Usage: node isaac_bridge/export_ground_freight_stage.mjs PYTHON CHROME GROUND.html SCENE.json.gz");
const out=path.resolve(outArg),page=path.resolve(pageArg),sha=b=>createHash("sha256").update(b).digest("hex");
const sourcePage=await readFile(page,"utf8");
const script=[...sourcePage.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(r=>r[1]).find(s=>s.includes("function groundFreightWorkshop("));
const mark="/* The ground carrier and both sidings";
const embedded=script?.includes(mark)?script.slice(script.indexOf(mark)):null;
assert.ok(embedded,"The page must contain its standalone ground vehicle optical source");
const signed=JSON.parse(await readFile(path.join(root,"results/endurance-v2/ground-freight/report.json")));
await mkdir(path.dirname(out),{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,exceptions})=>{
  await cdp("Page.navigate",{url:pathToFileURL(page).href});
  await until(()=>evaluate("typeof THREE!=='undefined' && typeof buildGroundFreightMesh==='function' && !!document.getElementById('record')"),"attached serving optics");
  const result=await evaluate(`(async()=>{
    const d=await new Response(new Blob([Uint8Array.from(atob(document.getElementById("record").textContent),c=>c.charCodeAt(0))]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
    const s=new THREE.Scene(),rig=buildGroundFreightMesh(THREE,s,d),frames=d.cases.occupied.frames;
    const body=s.getObjectByName("Low-lift pallet AGV"),load=s.getObjectByName("Single 120 kg gross pallet");
    const fork=s.getObjectByName("Source-height fork carriage"),floor=s.getObjectByName("Registered ground freight floor");
    const groups=new Map([[body,"body"],[load,"load"],[fork,"fork"]]);
    let rollers=0,linkage=0;
    body.traverse(o=>{if(/^(Power wheel |Fork load roller )/.test(o.name))groups.set(o,"wheel_"+rollers++);
        if(o.name==="Roller carrier arm")groups.set(o,"linkage_"+linkage++);});
    if(!body||!load||!fork||!floor||rollers!==4||linkage!==4)throw Error("Unregistered ground-freight geometry");
    const selected=[...frames.filter(f=>f.tick%2===0),frames.at(-1)].filter((f,i,a)=>!i||a[i-1].tick!==f.tick);
    rig.setFrame(frames[0]);s.updateMatrixWorld(true);
    const parts=[],mats=[],groupsOut=[...groups.values()],textures={},materials=new Map(),geometry=[],geo=new Map(),mm=new THREE.Matrix4();
    const packed=arr=>{let text="";const b=new Uint8Array(arr.buffer);for(let i=0;i<b.length;i+=24576)text+=String.fromCharCode(...b.subarray(i,i+24576));return btoa(text);};
    function tex(t) {
      if(!t?.image)return null;const img=t.image,k=t.uuid;
      if(!textures[k]){
        let cv=img;if(!(img instanceof HTMLCanvasElement)){if(!img.naturalWidth)return null;cv=document.createElement("canvas");cv.width=img.naturalWidth;cv.height=img.naturalHeight;cv.getContext("2d").drawImage(img,0,0);}
        textures[k]=cv.toDataURL("image/png").split(",")[1];
      }return k;
    }
    function material(m){
      if(!materials.has(m)){materials.set(m,mats.length);mats.push({name:m.name,color:m.color.toArray(),rough:m.roughness??.65,metal:m.metalness??0,
        emission:m.emissive?.toArray().map(v=>v*(m.emissiveIntensity??1))??[0,0,0],albedo:tex(m.map),normal:tex(m.normalMap),roughness_map:tex(m.roughnessMap),
        normal_scale:m.normalScale?.toArray()??[1,1],clearcoat:m.clearcoat??0,clearcoat_roughness:m.clearcoatRoughness??.3});}
      return materials.get(m);
    }
    function shape(g,start,count){
      const key=g.uuid+":"+start+":"+count;if(!geo.has(key)){
        const attr=(name,n)=>{const a=g.getAttribute(name);if(!a)return null;const b=new Float32Array(n*a.count);
          for(let i=0;i<a.count;i++){b[n*i]=a.getX(i);b[n*i+1]=a.getY(i);if(n===3)b[n*i+2]=a.getZ(i);}return packed(b);};
        geo.set(key,geometry.length);geometry.push({p:attr("position",3),n:attr("normal",3),uv:attr("uv",2),
          i:packed(Uint32Array.from({length:count},(_,j)=>g.index?g.index.getX(start+j):start+j))});
      }return geo.get(key);
    }
    function mesh(o,owner){
      if(!o.isMesh||!o.geometry.getAttribute("normal"))return;
      const a=o.geometry,ranges=Array.isArray(o.material)?a.groups:[{start:0,count:a.index?a.index.count:a.attributes.position.count,materialIndex:0}];
      const inv=owner?owner.matrixWorld.clone().invert():new THREE.Matrix4();
      for(const range of ranges){const m=Array.isArray(o.material)?o.material[range.materialIndex]:o.material;
        if(!m||m.transparent&&m.opacity<.5)continue;
        const id=shape(a,range.start,range.count),mi=material(m);
        for(let i=0;i<(o.isInstancedMesh?o.count:1);i++){
          if(o.isInstancedMesh)o.getMatrixAt(i,mm);else mm.identity();
          parts.push([owner?groups.get(owner):"marks",id,mi,inv.clone().multiply(o.matrixWorld).multiply(mm).toArray()]);
        }
      }
    }
    const maps=new Set();
    for(const parent of [body,load])parent.traverseVisible(o=>{if(o.isMesh)for(const m of [].concat(o.material))for(const t of [m.map,m.normalMap,m.roughnessMap])if(t)maps.add(t);});
    const ready=t=>t.image instanceof HTMLCanvasElement||(t.image instanceof HTMLImageElement&&t.image.complete&&t.image.naturalWidth>0);
    const end=Date.now()+10000;
    while(![...maps].every(ready)){if(Date.now()>end)throw Error("Ground machine finish maps did not load");await new Promise(r=>setTimeout(r,25));}
    for(const parent of [body,load])parent.traverseVisible(o=>{let n=o;while(n&&!groups.has(n))n=n.parent;mesh(o,n);});
    floor.traverseVisible(o=>{if(/^(Pocket (epoxy|edge|end)|Crossing stop stripe|Outbound E floor pocket|Shipping F floor pocket)/.test(o.name))mesh(o,null);});
    const poses=selected.map(f=>{rig.setFrame(f);s.updateMatrixWorld(true);const actual=rig.inspection();
      if(Math.hypot(actual.x_m-f.x_m,actual.y_m-f.y_m)>1e-8||Math.abs(actual.fork_top_m-f.fork_top_m)>1e-8)throw Error("Wrong frame");
      return {tick:f.tick,seq:f.seq,transforms:Array.from(groups.keys(),g=>g.matrixWorld.toArray())};
    });
    return {geometry,materials:mats,textures,instances:parts,group_order:groupsOut,poses};
  })()`);
  assert.equal(exceptions.length,0);assert.equal(result.poses[0].seq,signed.cases.occupied.frames[0].seq);
  result.run_id=signed.run_id;result.report_sha256=sha(await readFile(path.join(root,"results/endurance-v2/ground-freight/report.json")));
  result.source_page_sha256=sha(await readFile(page));
  result.mesh_source_sha256_lf=sha(embedded.replaceAll("\r\n","\n"));
  await writeFile(out,gzipSync(JSON.stringify(result),{level:6}));console.log(result.instances.length,"mesh instances;",result.group_order.length,"registered moving nodes;",result.poses.length,"actual source shutters");
});
