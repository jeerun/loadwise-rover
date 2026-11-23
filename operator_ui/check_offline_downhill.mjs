// Verify raw pose/effort records, spatial matching, real wheel rotation and both terminal outcomes.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,readdir,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
const [python,chrome,html="submission/Downhill-Drive.html",out="results/leveling-drive-approach"]=process.argv.slice(2);
if(!chrome)throw Error("Pass Python, Chrome, optional HTML and output directory.");
const hash=b=>createHash("sha256").update(b).digest("hex"),dir=await mkdtemp(path.join(tmpdir(),"loadwise-downhill-"));
try{
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Network.enable");await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:dir});
  const resize=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile,deviceScaleFactor:1});
  await resize(1360,880,false);await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
  await until(()=>evaluate("Boolean(window.downhillDrive)"),"drive API");await evaluate("downhillDrive.ready");
  const runs={};
  for(const approach of ["original","revised","qnx"]){
    const root="results/leveling-drive"+(approach==="original"?"":"-approach"),audit=JSON.parse(await readFile(root+"/audit.json"));
    for(const step of ["2ms","1ms"]){
      await evaluate("downhillDrive.select('"+approach+"','"+step+"')");
      for(const p of ["active","locked"]){
        const native=approach==="qnx"&&p==="active"?"results/leveling-native"+(step==="1ms"?"-1ms":""):null;
        const base=native?native+"/motion":root+"/"+p+"-"+step,mission=JSON.parse(await readFile(base+"/mission.json"));
        const messages=native?gunzipSync(await readFile(native+"/exchange.jsonl.gz")).toString().trimEnd().split("\n").map(JSON.parse):null;
        const poses=JSON.parse(gunzipSync(await readFile(base+"/poses.json.gz")));
        const [head,...lines]=(await readFile(base+"/trace.csv","utf8")).trimEnd().split(/\r?\n/),fields=head.split(",");
        let previous;
        for(const cmd of ["station(1)","station(2)","station(3)","seek(5)","jump('end')"]){
          const s=await evaluate("downhillDrive."+cmd),f=s[p],raw=poses.frames[f.index],cells=lines[f.index].split(",");
          const get=n=>Number(cells[fields.indexOf(n)]);assert.equal(f.time_s,raw.time_s);assert.equal(f.run_id,mission.run_id);
          assert.deepEqual(f.xyz,raw.poses[0].slice(0,3));assert.ok(Math.abs(f.pitch_deg-get("deck_pitch_deg"))<1e-7);
          if(native){
            assert.deepEqual(f.wire,[messages[f.index].request,messages[f.index].reply]);
            assert.equal(await evaluate("document.getElementById('wire').textContent"),messages[f.index].reply);
          }
          if(s.mode==="station"){assert.ok(Math.abs(s.value-f.xyz[0])<.012);if(previous)assert.ok(f.xyz[0]-previous>.97);previous=f.xyz[0];}
          for(const [i,w] of ["fl","fr","rl","rr"].entries())assert.equal(f.torque_nm[i],get(w+"_torque_nm"));
          for(const side of ["front","rear"]){assert.equal(f[side][0],get(side+"_q_m"));assert.equal(f[side][2],get(side+"_force_n"));}
          // Spheres are depth-ordered left then right in the X–Z section; the final outline is the rear-right tire.
          const mark=f.drawing.at(-1),[x,,z,qx,qy,qz,qw]=raw.poses[6],radius=.08*.72;
          const expected=[x+(1-2*(qy*qy+qz*qz))*radius,z+2*(qx*qz-qw*qy)*radius];
          assert.ok(Math.hypot(mark[1][0]-expected[0],mark[1][1]-expected[1])<.000008);
          assert.equal(await evaluate("document.querySelector('#"+p+" .pitch').textContent"),get("deck_pitch_deg").toFixed(2)+"°");
          if(cmd.includes("end"))assert.equal(f.time_s,mission.terminal.time_s);
        }
        const independently=audit.runs[p+"-"+step];
        if(!native)assert.ok((await evaluate("document.getElementById('pitch-result').textContent")).includes(independently.grade_rms_pitch_deg.toFixed(3)+"°"));
        assert.ok((await evaluate("document.getElementById('dock-result').textContent")).includes(mission.outcome==="docked"?"docked":"timeout"));
        runs[approach+"-"+p+"-"+step]={run_id:mission.run_id,outcome:mission.outcome,final_s:mission.terminal.time_s,native_replies:messages?.length||0};
      }
    }
  }
  await evaluate("downhillDrive.select('qnx','2ms');downhillDrive.station(2.0);document.getElementById('save').click();true");
  await until(async()=>(await readdir(dir)).includes("downhill-qnx-2ms.json"),"rolling receipt");
  const receipt=JSON.parse(await readFile(path.join(dir,"downhill-qnx-2ms.json")));
  assert.equal(receipt.runs.active.digests["trace.csv"],hash(await readFile("results/leveling-native/motion/trace.csv")));
  assert.equal(receipt.runs.active.native.journal_sha256,hash(await readFile("results/leveling-native/exchange.jsonl.gz")));
  const png=async()=>Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
  const desktop=await png();await evaluate("document.getElementById('scrub').focus()");
  const old=(await evaluate("downhillDrive.state()")).value;
  for(const type of ["rawKeyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
  assert.ok((await evaluate("downhillDrive.state()")).value>old);
  await evaluate("downhillDrive.seek(1.0);downhillDrive.play();true");await until(async()=>(await evaluate("downhillDrive.state()")).active.time_s>1.2,"recorded motion");
  await evaluate("downhillDrive.pause();downhillDrive.station(2);true");await resize(390,844,true);
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));const mobile=await png();
  const requests=await evaluate("performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)).length");
  assert.equal(requests,0);assert.deepEqual(exceptions,[]);assert.equal(await evaluate("navigator.onLine"),false);
  await mkdir(out,{recursive:true});await writeFile(path.join(out,"rolling-desktop.png"),desktop);await writeFile(path.join(out,"rolling-mobile.png"),mobile);
  const record={schema:"loadwise-downhill-browser/1",browser:info.product,html_sha256:hash(await readFile(html)),http_requests:requests,
    desktop_sha256:hash(desktop),mobile_sha256:hash(mobile),raw_witnesses_per_run:5,verified_wheel_quaternion_projection:true,
    verified_force_and_torque:true,spatial_and_temporal_modes:true,keyboard_playback_and_export:true,runs};
  await writeFile(path.join(out,"rolling-playback.json"),JSON.stringify(record,null,2)+"\n");console.log(JSON.stringify(record));
});
}finally{await rm(dir,{recursive:true,force:true});}
