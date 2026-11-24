import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,browser,html="submission/LoadWise-Rover.html",out="results/rover-site"] = process.argv.slice(2);
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const audit = JSON.parse(await readFile("results/platform-lift/audit.json","utf8"));
const result={page_sha256:hash(await readFile(html)),views:{}};
await mkdir(out,{recursive:true});
await withBrowser(python,browser,async ({cdp,evaluate,exceptions,info})=>{
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  const state=()=>evaluate(`(()=>{const d=document.querySelector(".floor-monitor");if(!d?.open)return null;
    const v=d.querySelector("video"), c=d.querySelector(".fm-plan");return {run:d.dataset.run,tick:+d.dataset.tick,
    approved:d.querySelector(".fm-approved").textContent,measured:d.querySelector(".fm-measured").textContent,
    deck:d.querySelector(".fm-deck").textContent,canvas:[v.videoWidth,v.videoHeight], filmReady:v.readyState>=2&&!v.seeking, filmTime:v.currentTime, angle:d.querySelector("[data-angle][aria-pressed=true]")?.dataset.angle,
    horizontalOverflow:d.scrollWidth>d.clientWidth+1};})()`);
  for(const [name,width,height] of [["desktop",1440,900],["mobile",390,844]]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href+"#cargo/floor-monitor"});
    await until(async()=>{try{return (await state())?.filmReady;}catch{return null;}},"floor cutaway",20000);
    for(const preset of ["high","low"]) {
      const trial=audit.trials.find(t=>t.height===preset&&t.step_s===.002);
      await evaluate(`document.querySelector('.floor-monitor [data-height="${preset}"]').click()`);
      await until(async()=>{const v=await state();return v?.filmReady && v.angle==="film" && Math.abs(v.filmTime+.04-trial.turn.time_s)<.025;},"native turn in decoded camera",18000);
      const s=await state();
      assert.equal(s.run,trial.run_id);assert.equal(s.tick,trial.turn.tick);
      assert.equal(s.approved,trial.turn.approved_mps.toFixed(3)+" m/s");
      assert.equal(s.measured,trial.turn.speed_mps.toFixed(3)+" m/s");
      assert.ok(!s.horizontalOverflow);assert.deepEqual(s.canvas,[1920,1080]);
      if(preset==="high") {
        const photo=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:93})).data,"base64");
        const file=name+"-floor-monitor.jpg";await writeFile(path.join(out,file),photo);
        result.views[name]={...s,file,sha256:hash(photo)};
        for(const angle of ["top","iso","follow"]) {
          await evaluate(`document.querySelector('.floor-monitor [data-angle="${angle}"]').click()`);
          const visible=await evaluate(`(()=>{const f=document.querySelector('.floor-monitor');const c=f.querySelector('${angle==="top"?".fm-plan":".fm-scene canvas"}');return !!c&&c.getBoundingClientRect().height>150&&f.dataset.tick==${trial.turn.tick};})()`);
          assert.ok(visible,angle+" does not show the same turn");
          if(angle==="top") {
            const bytes=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:93})).data,"base64");
            const file=name+"-floor-plan.jpg";await writeFile(path.join(out,file),bytes);
            result.views[name].plan={file,sha256:hash(bytes)};
          }
        }
        await evaluate("document.querySelector('.floor-monitor [data-angle=film]').click()");
      }
      await evaluate(`document.querySelectorAll('.fm-events button')[2].click()`);
      assert.ok((await state()).tick>trial.turn.tick);
    }
    await evaluate(`document.querySelector('.floor-monitor [data-angle="top"]').click();
      document.querySelector('.floor-monitor [data-play]').click()`);
    const before=(await state()).tick;
    await until(async()=> (await state()).tick>before,"physical replay progresses",5000);
    await evaluate(`document.querySelector('.floor-monitor [data-close]').click()`);
    assert.equal(await state(),null);
  }
  assert.deepEqual(exceptions,[]);result.browser=info.product;
});
await writeFile(path.join(out,"floor-browser.json"),JSON.stringify(result,null,2)+"\n");
console.log(JSON.stringify(result));
