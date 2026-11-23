// Offline desktop/mobile acceptance for the signed axle response on opposite grades.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,readdir,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
const [python,chrome,html="submission/Grade-Drive.html",out="results/leveling-climb"]=process.argv.slice(2);
if(!chrome)throw Error("Pass Python, Chrome, optional HTML and output directory.");
const hash=b=>createHash("sha256").update(b).digest("hex"),temp=await mkdtemp(path.join(tmpdir(),"loadwise-grade-"));
try{
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Network.enable");await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:temp});
  const resize=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile,deviceScaleFactor:1});
  await resize(1360,880,false);await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
  await until(()=>evaluate("Boolean(window.gradeDrive)"),"grade API");await evaluate("gradeDrive.ready");
  const runs={};
  for(const step of ["1ms","2ms"])for(const p of ["active","host-active","locked"]){
    await evaluate("gradeDrive.select('"+p+"','"+step+"')");
    for(const k of ["ascent","descent"]){
      const native=p==="active",mode=p==="locked"?"locked":"active";
      const dir=native?"results/leveling-"+(k==="ascent"?"climb-":"")+"native"+(step==="1ms"?"-1ms":""):
        "results/"+(k==="ascent"?"leveling-climb":"leveling-drive-approach")+"/"+mode+"-"+step;
      const base=native?dir+"/motion":dir,mission=JSON.parse(await readFile(base+"/mission.json"));
      const poses=JSON.parse(gunzipSync(await readFile(base+"/poses.json.gz")));
      const [head,...lines]=(await readFile(base+"/trace.csv","utf8")).trimEnd().split(/\r?\n/),fields=head.split(",");
      const wire=native?gunzipSync(await readFile(dir+"/exchange.jsonl.gz")).toString().trimEnd().split("\n").map(JSON.parse):[];
      for(const cmd of ["station(1)","station(2)","station(3)","seek(5)","jump('end')"]){
        const s=await evaluate("gradeDrive."+cmd),f=s[k],obs=poses.frames[f.index],cells=lines[f.index].split(",");
        const num=n=>Number(cells[fields.indexOf(n)]);
        assert.equal(f.time_s,obs.time_s);assert.deepEqual(f.poses,obs.poses);assert.equal(f.run_id,mission.run_id);
        assert.ok(Math.abs(f.pitch_deg-num("deck_pitch_deg"))<1e-7);
        for(const side of ["front","rear"])assert.ok(["q_m","target_m","force_n"].every((n,i)=>f[side][i]===num(side+"_"+n)));
        assert.ok(["fl","fr","rl","rr"].every((w,i)=>f.torque_nm[i]===num(w+"_torque_nm")));
        if(s.mode==="station")assert.ok(Math.abs(f.poses[0][0]-s.value)<.015);
        if(native){assert.equal(f.reply,wire[f.index].reply);assert.equal(await evaluate("document.querySelector('#"+k+" .native').title"),f.reply);}
        if(cmd==="station(2)"){
          if(p==="locked")assert.ok(Math.max(Math.abs(f.front[0]),Math.abs(f.rear[0]))<.0001);
          else {const sign=k==="ascent"?-1:1;assert.ok(sign*f.front[0]>.02&&sign*f.rear[0]<-.02);
            assert.equal(await evaluate("document.querySelector('#"+k+" [data-axle=front] i').classList.contains('negative')"),sign<0);}
        }
        if(cmd==="jump('end')")assert.equal(f.time_s,mission.terminal.time_s);
      }
      runs[k+"-"+p+"-"+step]={run_id:mission.run_id,terminal_s:mission.terminal.time_s,outcome:mission.outcome,native_replies:wire.length};
    }
  }
  await evaluate("gradeDrive.select('active','2ms');gradeDrive.station(2);document.getElementById('receipt').click();true");
  await until(async()=>(await readdir(temp)).includes("grade-active-2ms-receipt.json"),"paired grade receipt");
  const receipt=JSON.parse(await readFile(path.join(temp,"grade-active-2ms-receipt.json")));
  for(const [key,dir] of [["ascent","leveling-climb-native"],["descent","leveling-native"]])
    assert.equal(receipt.runs[key].native.exchange_sha256,hash(await readFile("results/"+dir+"/exchange.jsonl.gz")));
  const png=async()=>Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
  const desktop=await png();
  await evaluate("document.getElementById('scrub').focus()");
  for(const type of ["rawKeyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
  assert.ok((await evaluate("gradeDrive.state()")).value>2);
  await evaluate("gradeDrive.seek(1.0);gradeDrive.play();true");await until(async()=>(await evaluate("gradeDrive.state()")).ascent.time_s>1.2,"motion advances");
  await evaluate("gradeDrive.pause();gradeDrive.station(2);true");await resize(390,844,true);
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));const mobile=await png();
  const requests=await evaluate("performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)).length");
  assert.equal(requests,0);assert.deepEqual(exceptions,[]);assert.equal(await evaluate("navigator.onLine"),false);
  await mkdir(out,{recursive:true});await writeFile(path.join(out,"grade-desktop.png"),desktop);await writeFile(path.join(out,"grade-mobile.png"),mobile);
  const result={schema:"loadwise-grade-browser/1",browser:info.product,html_sha256:hash(await readFile(html)),http_requests:requests,
    desktop_sha256:hash(desktop),mobile_sha256:hash(mobile),raw_witnesses_per_run:5,full_3d_journals:true,
    verified_signed_gauges:true,checked_native_wire_and_receipt:true,keyboard_and_playback:true,runs};
  await writeFile(path.join(out,"grade-playback.json"),JSON.stringify(result,null,2)+"\n");console.log(JSON.stringify(result));
});
}finally{await rm(temp,{recursive:true,force:true});}
