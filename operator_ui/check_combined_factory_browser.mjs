// Check the factory recovery replay through the controls a reviewer uses.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {setTimeout as sleep} from "node:timers/promises";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {withBrowser, until} from "./chromium.mjs";

const [python, chrome, kind, work, output, ffmpeg] = process.argv.slice(2);
assert.ok(["offline","server"].includes(kind));
const standalone = path.resolve("submission/Scout-Factory.html");
const html = await readFile(standalone, "utf8");
const catalog = JSON.parse(html.match(/id="factory-recordings">([\s\S]*?)<\/script>/)[1]);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const scratch = path.resolve(work);
await mkdir(output, {recursive:true});
if(ffmpeg)await mkdir(scratch,{recursive:true});

await withBrowser(python, chrome, async ({origin, evaluate, click, cdp, info, exceptions}) => {
  const source = kind === "offline" ? pathToFileURL(standalone).href : origin + "/floor";
  const read = () => evaluate("window.scoutFloor?.state?.()");
  const wait = (test, label) => until(async () => {
    const s = await read();
    return s && test(s) ? s : null;
  }, label, 20000);
  const set = (id, value, event) => evaluate(`(()=>{const el = document.getElementById(${JSON.stringify(id)}); el.value=${JSON.stringify(value)}; el.dispatchEvent(new Event(${JSON.stringify(event)},{bubbles:true}));})()`);
  const witness = async (row, key) => {
    await set("recordSeek", String(row.time_s + .01), "change");
    const current = await wait(s => s.record_key === key && ["paused","complete"].includes(s.status) && s.time_s === row.time_s, "seek to "+row.time_s);
    assert.equal(current.run_id,row.session_id);
    assert.equal(current.phase,row.phase);
    assert.deepEqual(current.poses,Object.fromEntries(row.links.map((id,i)=>[id,row.poses[i]])));
    assert.equal(current.world_sha256,catalog[key].scene.world_sha256);
    return current;
  };
  const image = async filename => {
    const bytes = Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
    await writeFile(path.join(output,filename),bytes);
    return sha(bytes);
  };
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:900,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:source+"?course=recovery&step=1&policy=lever&start=1"});
  const report = {renderer:info.product,source:kind,standalone_sha256:kind==="offline"?sha(await readFile(standalone)):null,runs:{},images:{}};
  try {
    for(const key of Object.keys(catalog).filter(k=>k.startsWith("recovery-")).sort()){
      const [,policy,step]=key.match(/^recovery-(lever|wheels)-(1|2)ms$/);
      if(key!=="recovery-lever-1ms"){
        await set("recoveryPolicy",policy,"change");
        await set("recoveryStep",step,"change");
        await click("again");
      }
      await wait(s=>s.record_key===key && s.status==="running","start "+key);
      const raw=gunzipSync(Buffer.from(catalog[key].frames_gzip,"base64"));
      const rows=raw.toString().trim().split("\n").map(JSON.parse);
      const first=rows[0],last=rows.at(-1);
      for(const name of ["body","left","right","carriage_l","carriage_r","forearm_l","forearm_r","pad_l","pad_r","specimen","left_lever","right_lever"])assert.ok(first.links.includes(name),name);
      const probes=[first,...rows.filter((r,i)=>i>0&&r.phase!==rows[i-1].phase),last];
      for(const row of probes)await witness(row,key);
      const markers=await evaluate("Array.from(document.querySelectorAll('#phaseMarkers button'), b=>({label:b.textContent,t:b.dataset.time}))");
      assert.ok(markers.length>0);
      await evaluate("document.querySelector('#phaseMarkers button').click()");
      await wait(s=>s.status==="paused" && s.time_s<last.time_s,"jump backwards");
      const near=t=>rows.reduce((a,b)=>Math.abs(a.time_s-t)<=Math.abs(b.time_s-t)?a:b);
      if(key==="recovery-lever-1ms"){
        for(const [label,t] of [["lift",6.3],["carrying",16.8],["fallen",17.48],["pushing",18.3],["final",last.time_s]]){
          const s=await witness(near(t),key);
          const filename=kind+"-"+label+".png";
          report.images[filename]={sha256:await image(filename),t:s.time_s,run:s.run_id};
        }
        await evaluate("document.querySelector('[data-camera=hands]').click()");
        await wait(s=>s.camera.mode==="hands","hands close-up");
        await evaluate("document.querySelector('[data-camera=mechanism]').click()");
        await wait(s=>s.camera.mode==="mechanism","recovery camera");
        if(ffmpeg){
          // Film consecutive observed poses, starting before pickup. Use the Gazebo clock for frame durations.
          await witness(near(2.5),key);
          await click("run");
          const frames=[];
          await wait(s=>s.status==="running","resume the film");
          while(true){
            const s=await read();
            if(s.run_id!==first.session_id)throw Error("Recording switched trial");
            if(s.time_s!==frames.at(-1)?.time){
              const name=String(frames.length).padStart(5,"0")+".jpg";
              const bytes=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:88})).data,"base64");
              await writeFile(path.join(scratch,name),bytes);
              frames.push({name,time:s.time_s});
            }
            if(s.status==="complete")break;
            await sleep(75);
          }
          assert.ok(frames.length>50);
          const lines=["ffconcat version 1.0"];
          frames.forEach((f,i)=>lines.push("file "+f.name,"duration "+(frames[i+1]?frames[i+1].time-f.time:1)));
          lines.push("file "+frames.at(-1).name);
          await writeFile(path.join(scratch,"frames.txt"),lines.join("\n")+"\n");
          const movie=path.resolve(output,"Loaded-Fall.mp4");
          execFileSync(ffmpeg,["-loglevel","error","-y","-f","concat","-safe","1","-i","frames.txt","-vf","fps=24","-c:v","libx264","-crf","21","-pix_fmt","yuv420p","-movflags","+faststart",movie],{cwd:scratch,windowsHide:true});
          execFileSync(ffmpeg,["-loglevel","error","-xerror","-i",movie,"-f","null","-"],{windowsHide:true});
          report.movie={name:path.basename(movie),session:first.session_id,first_s:frames[0].time,last_s:frames.at(-1).time,captures:frames.length,sha256:sha(await readFile(movie))};
        }
      }
      report.runs[key]={journal_sha256:sha(raw),world_sha256:catalog[key].scene.world_sha256,run_id:first.session_id,checked_times:probes.map(r=>r.time_s),markers};
    }
    const independent=[...new Set(Object.values(report.runs).map(r=>r.run_id))];
    assert.equal(independent.length,Object.keys(report.runs).length);
    assert.ok(independent.length>=2);
    await set("floorCourse","handling","change");
    await set("sampleMass","4","change");
    await click("again");
    await wait(s=>s.mode==="handling" && s.payload_g===4 && s.status==="running","return to the factory handling course");
    await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
    assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"),"mobile width");
    if(kind==="offline")assert.equal(await evaluate("performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)).length"),0);
    assert.deepEqual(exceptions,[]);
    await writeFile(path.join(output,kind+".json"),JSON.stringify(report,null,2)+"\n");
    console.log(JSON.stringify({kind,runs:independent,checks:Object.values(report.runs).map(r=>r.checked_times.length)}));
  } finally{
    if(kind==="server"){
      const scene=await(await fetch(origin+"/api/floor-scene")).json();
      await fetch(origin+"/api/floor-stop",{method:"POST",headers:{"X-LoadWise-Token":scene.token},body:"{}"}).catch(()=>{});
    }
  }
},kind==="server"?["--world","factory","--output",scratch]:[],kind==="server"?"operator_ui/scout_live_server.py":"operator_ui/server.py");
