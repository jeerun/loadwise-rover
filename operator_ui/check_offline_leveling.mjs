// Compare visible suspension measurements with the archived poses and force samples offline.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,readdir,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
const [python,chrome,html="submission/Suspension-Lab.html",out="results/leveling-study"]=process.argv.slice(2);
if(!chrome)throw Error("Pass Python, Chrome, optional HTML and output directory.");
const root="results/leveling-study",temp=await mkdtemp(path.join(tmpdir(),"loadwise-axles-"));
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");
try{
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:temp});
  const resize=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile,deviceScaleFactor:1});
  await resize(1360,880,false);
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
  await until(()=>evaluate("Boolean(window.suspensionLab)"),"suspension API");
  await evaluate("suspensionLab.ready");
  assert.equal(await evaluate("navigator.onLine"),false);
  const checks={};
  for(const step of ["2ms","1ms"]){
    await evaluate("suspensionLab.select("+JSON.stringify(step)+")");
    const records={};
    for(const policy of ["locked","active"]){
      const dir=root+"/"+policy+"-"+step;
      const poses=JSON.parse(gunzipSync(await readFile(dir+"/poses.json.gz")));
      const mission=JSON.parse(await readFile(dir+"/mission.json"));
      const [head,...lines]=(await readFile(dir+"/trace.csv","utf8")).trimEnd().split(/\r?\n/);
      const keys=head.split(",");
      records[policy]={poses,mission,trace:lines.map(line=>Object.fromEntries(line.split(",").map((s,i)=>[keys[i],Number(s)])))};
    }
    for(const event of ["peak","split","end",4.2]){
      const cmd=typeof event==="number"?"seek("+event+")":"jump("+JSON.stringify(event)+")";
      const s=await evaluate("suspensionLab."+cmd);
      for(const policy of ["locked","active"]){
        const {poses,mission,trace}=records[policy],row=trace[s.index],f=poses.frames[s.index];
        assert.equal(s[policy].run_id,mission.run_id);assert.equal(s.time_s,row.time_s);assert.deepEqual(s[policy].poses,f.poses);
        for(const side of ["front","rear"]){
          for(const [i,k] of ["q_m","target_m","force_n","pad_top_z_m","pad_target_z_m"].entries())
            assert.ok(Math.abs(s[policy][side][i]-row[side+"_"+k])<1e-8);
          const force=await evaluate("document.querySelector('.bench."+policy+" [data-value="+side+"-force]').textContent");
          assert.equal(force,(Math.abs(row[side+"_force_n"])<.05?0:row[side+"_force_n"]).toFixed(1));
        }
        assert.equal(await evaluate("document.querySelector('.bench."+policy+" [data-field=pitch]').textContent"),row.deck_pitch_deg.toFixed(2)+"°");
      }
    }
    checks[step]=Object.fromEntries(Object.entries(records).map(([p,x])=>[p,{run_id:x.mission.run_id,rms_pitch_deg:x.mission.grade_rms_pitch_deg}]));
  }
  await evaluate("suspensionLab.select('2ms');suspensionLab.seek(4.2);true");
  await evaluate("document.getElementById('receipt').click()");
  await until(async()=>(await readdir(temp)).includes("suspension-2ms-receipt.json"),"paired receipt export");
  const receipt=JSON.parse(await readFile(path.join(temp,"suspension-2ms-receipt.json")));
  assert.equal(receipt.runs.active.digests["world.sdf"],digest(await readFile(root+"/active-2ms/world.sdf")));
  const png=async()=>Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
  const desktop=await png();
  await evaluate("document.getElementById('scrub').focus()");
  const old=(await evaluate("suspensionLab.state()")).index;
  for(const type of ["rawKeyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
  assert.equal((await evaluate("suspensionLab.state()")).index,old+1);
  await evaluate("suspensionLab.play();true");await until(async()=>(await evaluate("suspensionLab.state()")).index>old+3,"playback");
  await evaluate("suspensionLab.pause();true");
  await resize(390,844,true);
  await evaluate("suspensionLab.seek(4.2);true");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  const mobile=await png(),requests=await evaluate("performance.getEntriesByType('resource').filter(x=>/^https?:/.test(x.name)).length");
  assert.equal(requests,0);assert.deepEqual(exceptions,[]);
  await mkdir(out,{recursive:true});
  const evidence={schema:"loadwise-suspension-browser/1",browser:info.product,html_sha256:digest(await readFile(html)),
    desktop_sha256:digest(desktop),mobile_sha256:digest(mobile),keyboard_and_playback:true,
    geometry_and_effort_witnesses:4,export_checked:true,http_requests:requests,runs:checks};
  await writeFile(path.join(out,"playback-desktop.png"),desktop);await writeFile(path.join(out,"playback-mobile.png"),mobile);
  await writeFile(path.join(out,"playback.json"),JSON.stringify(evidence,null,2)+"\n");console.log(JSON.stringify(evidence));
});
}finally{await rm(temp,{recursive:true,force:true});}
