// Match the standalone top-down display to the native journal, measured wheel poses and solver events.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,html="submission/Simulation-Desk.html",out="results/chicane/simulation-desk"]=process.argv.slice(2);
if(!chrome)throw Error("Pass Python and Chromium executables.");
const temp=await mkdtemp(path.join(tmpdir(),"loadwise-desk-"));
const sha=b=>createHash("sha256").update(b).digest("hex");
const sources={};
for(const k of ["early","late"]){
  const folder="results/chicane/qnx-"+k+"-2ms/";
  sources[k]={mission:JSON.parse(await readFile(folder+"mission.json")),
    poses:JSON.parse(gunzipSync(await readFile(folder+"poses.json.gz"))).frames,
    wire:gunzipSync(await readFile(folder+"native-session/interactions.jsonl.gz")).toString().trimEnd().split("\n").map(JSON.parse),
    trace:(await readFile(folder+"trace.csv","utf8")).trimEnd().split(/\r?\n/).slice(1)};
}
try{
  await mkdir(out,{recursive:true});
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
    await cdp("Network.enable");
    await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
    await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:temp});
    const open=async(width,height,mobile)=>{
      await cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile,deviceScaleFactor:1});
      await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
      await until(()=>evaluate("Boolean(window.simDesk)"),"decoded simulation desk");
    };
    const png=async n=>{
      const raw=Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
      await writeFile(path.join(out,n+".png"),raw);return sha(raw);
    };
    const state=()=>evaluate("simDesk.state()");
    const click=selector=>evaluate("document.querySelector("+JSON.stringify(selector)+").click();true");
    await open(1350,875,false);
    assert.equal((await state()).t,sources.early.mission.events.release_s);
    assert.equal(await evaluate("document.querySelectorAll('[data-wheel]').length"),8);
    assert.equal(await evaluate("document.getElementById('launch').hidden"),true);
    assert.equal(await evaluate("document.getElementById('scout').getAttribute('href')"),"Scout-Transfer.html");
    assert.match(await evaluate("document.getElementById('sourceLabel').textContent"),/QNX/);
    await click("#scope");assert.equal(await evaluate("document.getElementById('scope').getAttribute('aria-pressed')"),"false");
    await click("#scope");
    const verify=async()=>{
      const s=await state();
      for(const row of s.frames){
        const src=sources[row.case];
        const index=Math.min(src.poses.length-1,Math.floor((s.t+1e-9)/.02)-1);
        const match=src.poses[index];
        assert.equal(row.run_id,src.mission.run_id);assert.equal(row.sample,match.time_s);
        assert.deepEqual(row.poses,match.poses);
        assert.deepEqual(row.wire,src.wire.slice(index*2,index*2+2).flatMap(r=>[r.request,r.reply]));
        assert.deepEqual(row.reply,[Number(row.wire[1].split(" ")[0]),Number(row.wire[3].split(" ")[0])]);
      }
      return s;
    };
    await verify();
    const snapshots={};
    for(const [index,key] of ["early","late","contact","gate B","dock"].entries()){
      await click("#events button:nth-child("+(index+1)+")");
      const current=await verify();
      assert.equal(current.playing,false);snapshots[key]=current.t;
      if(key==="contact"){
        assert.equal(current.t,sources.late.mission.events.contact_s);
        assert.ok(current.frames[1].sample<current.t);
        assert.equal(sources.late.mission.contact_pairs[0],"block_a::barrier::body | rover::wheel_fr::tire");
      }
    }
    assert.equal(snapshots.dock,sources.early.mission.events.docked_s);
    assert.ok((await state()).frames[1].sample < snapshots.dock);
    await evaluate("document.getElementById('time').focus();true");
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"ArrowLeft",code:"ArrowLeft",windowsVirtualKeyCode:37});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"ArrowLeft",code:"ArrowLeft",windowsVirtualKeyCode:37});
    assert.ok((await state()).t<snapshots.dock);
    await evaluate("simDesk.seek("+String(snapshots.dock-.08)+")");await click("#play");
    await until(async()=>!(await state()).playing && (await state()).t===snapshots.dock,"terminal playback stop");
    await click("#events button:nth-child(3)");await click("#zoom");assert.equal((await state()).follow,true);
    await click("#zoom");const desktop=await png("desktop");
    await click("#details summary");await click("#csv");
    const csvFile=path.join(temp,"loadwise-native-chicane.csv");
    await until(async()=>{try{return (await readFile(csvFile)).length>1000;}catch{return false;}},"downloaded CSV");
    const csv=await readFile(csvFile),lines=csv.toString().trimEnd().split(/\r?\n/),names=lines[0].split(",");
    assert.equal(lines.length,1+sources.early.trace.length+sources.late.trace.length);
    for(const [k,offset] of [["early",1],["late",1+sources.early.trace.length]]){
      for(let i=0;i<sources[k].trace.length;i++){
        const line=lines[offset+i].split(","),src=sources[k].trace[i].split(",");
        assert.equal(line[0],k);assert.equal(line[1],sources[k].mission.run_id);
        for(const [col,idx] of [["time_s",0],["x_m",1],["y_m",2],["curvature_1pm",11],["target_mps",9]])
          assert.equal(Number(line[names.indexOf(col)]),Number(src[idx]));
      }
    }
    await open(390,844,true);assert.equal((await state()).follow,true);
    await click("#events button:nth-child(3)");await verify();const mobile=await png("mobile");
    assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
    assert.deepEqual(exceptions,[]);
    assert.equal(await evaluate("performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)).length"),0);
    const receipt={schema:"loadwise-simulation-desk-browser/1",browser:info.product,html_sha256:sha(await readFile(html)),
      source_runs:Object.fromEntries(Object.entries(sources).map(([k,v])=>[k,v.mission.run_id])),
      recorded_pose_links_per_rover:5,visible_wheel_shapes_per_rover:4,event_times_gazebo_s:snapshots,
      checks:["original native wire and world pose at every jump","four wheel shapes per run","exact off-sample solver contact",
        "terminal hold and automatic playback stop","mobile follow view and layout","downloaded both command/pose traces with exact values","offline"],
      exported_rows:lines.length-1,csv_sha256:sha(csv),screenshots_sha256:{desktop,mobile}};
    await writeFile(path.join(out,"browser.json"),JSON.stringify(receipt,null,2)+"\n");console.log(JSON.stringify(receipt));
  });
}finally{await rm(temp,{recursive:true,force:true});}
