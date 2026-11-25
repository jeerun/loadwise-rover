// Check the production body, same-camera comparison and offline image controls.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,page="submission/Recovery.html",out="build/finish-browser"]=process.argv.slice(2);
if(!chrome)throw Error("Pass the Python and Chrome executables");
const hash=data=>createHash("sha256").update(data).digest("hex");
const raw=await readFile(page),html=raw.toString();
const folder="results/industrial-linear-hop/production";
const report=JSON.parse(await readFile(path.join(folder,"production-camera.json")));
const studioBytes=await readFile(path.join(folder,"studio/studio-camera.json"));
const studio=JSON.parse(studioBytes);
const original=JSON.parse(await readFile("results/industrial-linear-hop/apex-camera.json"));
for(const [id,expected] of Object.entries({
  "photo-apex":original.sha256,"photo-production-apex":report.sha256,
  "photo-production-hero":studio.hero.sha256,"photo-production-detail":studio.detail.sha256,"film-production-hop":report.movie.sha256
})){
  const payload=html.match(new RegExp('id="'+id+'">([A-Za-z0-9+/=]+)</script>'));
  assert.ok(payload,id);assert.equal(hash(Buffer.from(payload[1],"base64")),expected,id);
}

await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
  await cdp("Network.enable");
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Emulation.setDeviceMetricsOverride",{width:1500,height:1000,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(page)).href+"#finishReview"});
  await until(()=>evaluate("!!document.querySelector('#finishReview summary')"),"finish inspection available");
  await until(()=>evaluate("document.querySelector('#finishReview').open"),"direct vehicle-inspection link");
  const loaded=id=>evaluate(`document.getElementById('${id}').complete&&document.getElementById('${id}').naturalWidth>1000`);
  await until(()=>loaded("finishBase"),"decoded production portrait");
  async function capture(name){const pic=await cdp("Page.captureScreenshot",{format:"jpeg",quality:90});await writeFile(path.join(out,name+".jpg"),Buffer.from(pic.data,"base64"));}
  assert.ok((await evaluate("document.getElementById('finishStamp').textContent")).includes("Frame "+studio.hero.seq+" ·"));
  await capture("portrait");
  await evaluate("document.querySelector('[data-finish-view=detail]').click()");
  await until(()=>loaded("finishBase"),"decoded drive detail");
  await evaluate("document.querySelector('[data-finish-view=match]').click()");
  await until(async()=>await loaded("finishRevised")&&await loaded("finishBase"),"both aligned native photographs");
  assert.deepEqual(await evaluate("[finishBase.naturalWidth,finishRevised.naturalWidth]"),[3840,3840]);
  await evaluate("document.querySelector('#finishSlider input').focus()");
  await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"ArrowRight",windowsVirtualKeyCode:39});
  await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"ArrowRight",windowsVirtualKeyCode:39});
  assert.equal(await evaluate("document.querySelector('#finishSlider input').value"),"51");
  assert.ok((await evaluate("document.getElementById('finishStamp').textContent")).includes("Frame "+original.seq+" ·"));
  await capture("matched");
  await evaluate("document.querySelector('[data-finish-view=film]').click();document.querySelector('#finishFilm').play()");
  await until(()=>evaluate("document.querySelector('#finishFilm').currentTime>0.1"),"offline film playback");
  const duration=await evaluate("document.querySelector('#finishFilm').duration");
  assert.ok(Math.abs(duration-report.movie.frames/report.movie.fps)<0.04);
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:false});
  await evaluate("document.querySelector('#finishReview').scrollIntoView();document.querySelector('[data-finish-view=hero]').click()");
  await until(()=>loaded("finishBase"),"phone-width portrait");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  await capture("phone");
  await evaluate("document.querySelector('#openRecoveryStruts').click()");
  await until(()=>evaluate("document.querySelector('#recoveryFilm').open && document.querySelector('#trial').value==='active-1ms' && document.querySelector('#selfRightPlayer').hasAttribute('src')"),"recovery struts from the jump prototype");
  assert.ok(await evaluate("!document.querySelector('#finishReview').open"));
  assert.deepEqual(exceptions,[]);
  const receipt={schema:"loadwise-scout-finish-review/1",page_sha256:hash(raw),camera_sha256:hash(await readFile(path.join(folder,"production-camera.json"))),
    studio_sha256:hash(studioBytes),hero_seq:studio.hero.seq,run_id:report.run_id,seq:report.seq,time_s:report.time_s,browser:info.product,offline:true,viewports:[[1500,1000],[390,844]]};
  await writeFile(path.join(out,"receipt.json"),JSON.stringify(receipt,null,2)+"\n");
  console.log(JSON.stringify(receipt));
});
