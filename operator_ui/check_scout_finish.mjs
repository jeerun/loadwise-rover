// Open every offline scout renderer and join its screen state to the embedded physical frame.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {withBrowser, until} from "./chromium.mjs";

const [python, chrome, output] = process.argv.slice(2);
if (!output) throw Error("Pass a host Python, Chromium executable and capture directory.");
await mkdir(output, {recursive:true});
const hash = b => createHash("sha256").update(b).digest("hex");
const cases = [
  ["Scout-QNX", "course=recovery&policy=back-lever&step=1", "recovery-back-lever-1ms", "mechanism", 17.5],
  ["Scout-QNX", "course=handling&mass=4", "handling-4g", "hands", 6],
  ["Scout-Floor", "course=terrain", "terrain", "chase", 3],
  ["Scout-Factory", "course=handling&mass=4", "handling-4g", "hands", 6],
  ["Scout-Transfer", "", "transfer-2", "elevation", 6]
];
await withBrowser(python, chrome, async ({cdp,evaluate,info,exceptions}) => {
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:920,deviceScaleFactor:1,mobile:false});
  const shots = [];
  for(const [page,query,key,camera,time] of cases){
    const file=path.resolve("submission",page+".html");
    const html=await readFile(file,"utf8");
    await cdp("Page.navigate",{url:"about:blank"});
    await until(()=>evaluate("location.href==='about:blank'"),"new document");
    await cdp("Page.navigate",{url:pathToFileURL(file).href+"?"+query});
    let run, simTime, links, triangles, frameHash;
    if(camera==="elevation"){
      await until(()=>evaluate("Boolean(window.scoutDesk)"),"portable planar replay");
      const state=await evaluate(`(()=>{scoutDesk.select("pick","transfer",2);scoutDesk.seek(${time});return scoutDesk.state()})()`);
      const archive=html.match(/id="archiveData" type="application\/octet-stream">([^<]+)</);
      const data=JSON.parse(gunzipSync(Buffer.from(archive[1],"base64")));
      const record=data.runs[key];
      const frame=record.rows.find(r=>r[0]===state.sample);
      assert.deepEqual(frame[2],state.poses);
      assert.equal(record.run_id,state.id);
      assert.ok(await evaluate("document.querySelectorAll('#mainPlot [data-part]').length>5"));
      run=state.id; simTime=state.sample; links=state.links.length; frameHash=hash(JSON.stringify(frame[2]));
    } else {
      const catalog=JSON.parse(html.match(/id="factory-recordings">([\s\S]*?)<\/script>/)[1]);
      const item=catalog[key];
      const rows=gunzipSync(Buffer.from(item.frames_gzip,"base64")).toString().trim().split("\n").map(JSON.parse);
      const frame=rows.reduce((a,b)=>Math.abs(a.time_s-time)<=Math.abs(b.time_s-time)?a:b);
      const state=()=>evaluate("window.scoutFloor?.state()");
      await until(async()=>(await state())?.record_key===key, key);
      await evaluate(`document.querySelector('[data-camera="${camera}"]').click()`);
      await evaluate(`(()=>{const q=document.getElementById("recordSeek");q.value=${frame.time_s+.00001};q.dispatchEvent(new Event("change"))})()`);
      const snap=await until(async()=>{const s=await state();return s?.camera.mode===camera&&s.time_s===frame.time_s?s:null;},key+" measured sample");
      assert.deepEqual(snap.poses,Object.fromEntries(frame.links.map((k,i)=>[k,frame.poses[i]])));
      assert.ok(snap.camera.guard.near_sweep_clear);
      assert.equal(snap.world_sha256,item.scene.world_sha256);
      assert.ok(snap.triangle_count>1000);
      run=snap.run_id; simTime=snap.time_s; links=frame.links.length; triangles=snap.triangle_count;
      frameHash=hash(JSON.stringify(frame.poses));
    }
    const image=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");
    const name=page+"-"+camera+".jpg";
    await writeFile(path.join(output,name),image);
    shots.push({page,key,camera,run,sim_time_s:simTime,measured_links:links,triangles,pose_sha256:frameHash,
                page_sha256:hash(Buffer.from(html)),image:name,image_sha256:hash(image)});
  }
  assert.deepEqual(exceptions,[]);
  const receipt={mode:"RECORDED REPLAY",browser:info.product,viewport:[1440,920],shots};
  await writeFile(path.join(output,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
  console.log(shots.map(s=>s.page+" "+s.camera+" "+s.sim_time_s+" s").join("\n"));
});
