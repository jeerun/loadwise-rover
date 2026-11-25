// Extract the live stock artwork and original instance registration on the retained E/F factory.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gzipSync} from "node:zlib";
import {until,withBrowser} from "../operator_ui/chromium.mjs";

const [python,chrome,out]=process.argv.slice(2);
assert.ok(python&&chrome&&out,"PYTHON CHROME OUT.json.gz");
const page=path.resolve("submission/Factory-Square.html");
const site=JSON.parse(await readFile("sim/shipping_f.json"));
const source=execFileSync(python,["-c","from pathlib import Path;from operator_ui.shipping_rack_source import rack_geometry_script;print(rack_geometry_script(Path('operator_ui/static')))"],{encoding:"utf8"});
const finish=await readFile("operator_ui/static/fleet_carton_finish.js","utf8");
await withBrowser(python,chrome,async({cdp,evaluate})=>{
  await cdp("Page.navigate",{url:pathToFileURL(page).href+"?photo=1"});
  await until(()=>evaluate("!!window.squarePhoto?.bindings?.south"),"original Shipping F square");
  const result=await evaluate(`(()=>{${source};${finish};const spec=${JSON.stringify(site)};
    const r=registerShippingRackStock(THREE,squarePhoto.bindings,{site:spec});
    const added=applyFleetCartonFinish(THREE,r.items,squarePhoto.scene,spec.fixtures);
    added.updateWorldMatrix(true,true);
    const pieces=added.children.map(o=>{
      const g=o.geometry,attr=k=>Array.from(g.getAttribute(k).array);
      return {name:o.name,positions:attr("position"),normals:attr("normal"),uv:attr("uv"),matrix:o.matrixWorld.toArray(),
        texture:o.material.map.image.toDataURL("image/png").split(",")[1],roughness:o.material.roughness};
    });
    return {pieces,slots:r.items.map(s=>({id:s.id,center_xyz_m:s.center_xyz_m,size_m:s.size_m,bottom_m:s.bottom_m,
      rack_id:s.rack_id,parts:s.parts.map(p=>({material:p.material,instance_id:p.instanceId,center_xyz_m:p.center_xyz_m,size_m:p.size_m}))}))};
  })()`);
  assert.equal(result.slots.length,30);assert.equal(result.pieces.length,4);
  const bytes=await readFile(page);result.source_page_sha256=createHash("sha256").update(bytes).digest("hex");
  result.artwork_sha256_lf=createHash("sha256").update(finish.replace(/\r\n/g,"\n")).digest("hex");
  await mkdir(path.dirname(path.resolve(out)),{recursive:true});
  await writeFile(out,gzipSync(JSON.stringify(result),{level:6,mtime:0}));
  console.log("Exported 30 stock slots, 90 original links and four real textured face meshes",out);
});
