// Compare all authored pose inputs and selected live WebGL coordinates with Gazebo.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,browser,html="submission/Industrial-Scout.html",out="build/workcell-scout-browser"]=process.argv.slice(2);
if(!browser)throw Error("Pass Python and Chromium executables.");
const root=fileURLToPath(new URL("../",import.meta.url));
const study=path.join(root,"results/shoulder-transfer");
const frames=gunzipSync(await readFile(path.join(study,"host-1ms/frames.ndjson.gz"))).toString().trim().split("\n").map(JSON.parse);
const shaft=await readFile(path.join(study,"service-finish/mechanism.json.gz"));
const page=await readFile(html),sha=s=>createHash("sha256").update(s).digest("hex");
const embedded=Buffer.from(page.toString().match(/id="relayOrbitMesh">([^<]+)<\/script>/)[1],"base64");
assert.deepEqual(embedded,shaft);
const motion=JSON.parse(gunzipSync(Buffer.from(page.toString().match(/id="relayOrbitMotion">([^<]+)<\/script>/)[1],"base64")));
assert.deepEqual(motion.links,frames[0].links);
assert.deepEqual(motion.frames,frames.map(f=>[f.seq,f.time_s,f.poses]));
const proof={html_sha256:sha(page),optical_sha256:sha(shaft),run_id:frames[0].session_id,frames:frames.length,viewports:{}};
const sourceFrame=f=>({seq:String(f.seq),run:f.session_id,links:String(f.links.length),
  shoulder:f.poses[f.links.indexOf("upper_l")].slice(0,3).join(","),specimen:f.poses[f.links.indexOf("specimen")].slice(0,3).join(",")});
await mkdir(out,{recursive:true});
await withBrowser(python,browser,async({cdp,evaluate,click,info,exceptions})=>{
  proof.browser=info.product;
  for(const [name,width,height] of [["desktop",1440,900],["phone",390,844]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href+"#transfer-3d"});
    await until(()=>evaluate("document.getElementById('relayOrbit')?.dataset.run"),"recorded transfer GPU view");
    const seen=[];
    for(const i of [0,289,669]){
      await evaluate(`{const s=document.getElementById('relayFrame');s.value=${i};s.dispatchEvent(new Event('input'))}`);
      await until(()=>evaluate(`relayOrbit.dataset.seq==='${i+1}'`),"recorded transfer index");
      const state=await evaluate("Object.fromEntries(['seq','run','links','shoulder','specimen'].map(k=>[k,relayOrbit.dataset[k]]))");
      assert.deepEqual(state,sourceFrame(frames[i]));
      seen.push(frames[i].seq);
      if(i===289){
        await evaluate("relayOrbit.scrollIntoView({block:'center'})");
        const shot=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});
        await writeFile(path.join(out,name+".jpg"),Buffer.from(shot.data,"base64"));
      }
    }
    await click("relayHome");await click("relayPlaneOpen");
    assert.equal(await evaluate("relayOrbit.hidden && !relayDrawing.hidden"),true);
    proof.viewports[name]=seen;
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(out,"receipt.json"),JSON.stringify(proof,null,2)+"\n");
console.log(proof.browser,proof.run_id,proof.viewports);
