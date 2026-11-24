// Decode originals from a local gallery and exercise the controls with the browser offline.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,browser,root="build/master-4k",out="build/master-4k-browser"]=process.argv.slice(2);
const html=path.join(root,"index.html");
const evidence={page_sha256:createHash("sha256").update(await readFile(html)).digest("hex"),views:{}};
await mkdir(out,{recursive:true});
await withBrowser(python,browser,async({cdp,evaluate,exceptions,info})=>{
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  evidence.browser=info.product;
  for(const [layout,width,height] of [["desktop",1440,900],["mobile",390,844]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href});
    await until(()=>evaluate("document.querySelectorAll('nav button').length"),"contact sheet");
    const count=await evaluate("document.querySelectorAll('nav [data-index]').length"),checked=[];
    const photo=async()=>until(()=>evaluate("(()=>{const i=document.querySelector('.frame img');return i.complete&&i.naturalWidth>0&&i.currentSrc===document.getElementById('original').href;})()"),"full resolution photograph");
    await photo();
    const capture=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:92})).data,"base64");
    const still=layout+"-masters.jpg";await writeFile(path.join(out,still),capture);
    for(let i=0;i<count;i++){
      await evaluate(`(()=>{const b=document.querySelector('nav button[data-index="${i}"]');const d=b.closest("details");if(d)d.open=true;b.click();})()`);
      const isFilm=await evaluate("!document.querySelector('video').hidden");
      if(isFilm){
        await until(()=>evaluate("document.querySelector('video').readyState>=1"),"video dimensions");
        await evaluate("document.querySelector('video').currentTime=Math.min(0.6,document.querySelector('video').duration/2)");
        await until(()=>evaluate("document.querySelector('video').readyState>=2&&!document.querySelector('video').seeking"),"native frame");
      }else{
        await photo();await evaluate("document.getElementById('magnify').click()");
        assert.ok(await evaluate("document.querySelector('.frame').classList.contains('zoom')"));
        assert.ok(await evaluate("(()=>{const f=document.querySelector('.frame');return f.scrollWidth<=f.clientWidth||f.scrollLeft>0;})()"));
        await evaluate("document.getElementById('magnify').click()");
      }
      const state=await evaluate(`(()=>{const v=document.querySelector('video'),img=document.querySelector('.frame img');
        return {title:document.querySelector('h1').textContent,source:document.getElementById('run').textContent,
        dimensions:v.hidden?[img.naturalWidth,img.naturalHeight]:[v.videoWidth,v.videoHeight],film:!v.hidden,
        fits:document.documentElement.scrollWidth<=innerWidth+1,original:document.getElementById('original').protocol};})()`);
      assert.equal(state.original,"file:");assert.ok(state.source&&state.fits);
      if(!state.title.includes("1080p and 4K detail")){
        const expected=await evaluate(`JSON.parse(document.getElementById("catalog").textContent)[${i}].dimensions||[3840,2160]`);
        assert.deepEqual(state.dimensions,expected);
      }
      checked.push(state);
    }
    let compared=false;
    if(await evaluate("!!document.querySelector('nav button:not([data-index])')")){
      await evaluate("document.querySelector('nav button:not([data-index])').click()");
      await until(()=>evaluate("[...document.querySelectorAll('#pair video')].every(v=>v.videoWidth===3840&&v.readyState>=2&&!v.seeking)"),"paired UHD decoders");
      // A 25 Hz film has a measured exposure at 8.52 s. The 8.54 s path-traced still is a separate exposure.
      const reference=await evaluate(`(()=>{const c=JSON.parse(document.getElementById('catalog').textContent);
        const s=c.find(x=>x.mission?.preset==='low');
        return s.mission.readings.findIndex(r=>Math.abs(r[1]-8.52)<1e-7);})()`);
      assert.ok(reference>=0);
      await evaluate(`const r=document.getElementById('pair-time');r.value=${reference};r.dispatchEvent(new Event('input'));`);
      await until(()=>evaluate("[...document.querySelectorAll('#pair video')].every(v=>!v.seeking)&&[...document.querySelectorAll('.witness')].every(w=>w.dataset.tick==='425')"),"two photographed QNX sample IDs");
      assert.equal(await evaluate("document.getElementById('pair-clock').textContent"),"8.52 s");
      for(const [i,profile] of ["low","high"].entries()){
        const trace=await readFile(new URL("../results/platform-lift/qnx-"+profile+"/trace.csv",import.meta.url),"utf8");
        const [header,...rows]=trace.trim().split(/\r?\n/).map(row=>row.split(","));
        const row=rows.find(r=>r[header.indexOf("tick")]==="425");
        const actual=await evaluate(`[...document.querySelectorAll('#pair figcaption')[${i}].querySelectorAll('dd')].map(x=>x.textContent)`);
        assert.deepEqual(actual,["approved_mps","speed_mps","deck_z_m"].map((key,j)=>Number(row[header.indexOf(key)]).toFixed(3)+(j===2?" m":" m/s")));
      }
      await evaluate("document.getElementById('pair-play').click()");
      await until(()=>evaluate("parseFloat(document.getElementById('pair-clock').textContent)>8.64"),"paired playback");
      await evaluate("document.getElementById('pair-play').click()");
      compared=true;
    }
    const pose=await evaluate(`(()=>{const list=JSON.parse(document.getElementById("catalog").textContent);
      const i=list.findIndex(s=>s.motion_case===26);if(i<0)return null;
      document.querySelector('button[data-index="'+i+'"]').click();
      return {url:document.querySelector('#motion').href,time:list[i].motion_time,index:list[i].motion_case,
              hasPlates:list.some(s=>s.library)};})()`);
    let orbit=null;
    if(pose){
      await cdp("Page.navigate",{url:pose.url});
      await until(()=>evaluate(`window.studio?.state().index===${pose.index}&&Math.abs(window.studio.state().time-${pose.time})<.0001`),"orbitable recorded physical pose");
      orbit=await evaluate("window.studio.state()");
      assert.ok(orbit.triangles>0);
      await evaluate("const q=document.getElementById('studio-resolution');q.value='uhd';q.dispatchEvent(new Event('change'));");
      const fine=await evaluate("window.studio.state()");
      assert.equal(fine.frame,orbit.frame);assert.equal(fine.time,orbit.time);
      assert.ok(fine.renderWidth<=3840&&fine.renderHeight<=2160&&(fine.renderWidth>=3839||fine.renderHeight>=2159));
      orbit.uhd_raster=[fine.renderWidth,fine.renderHeight];
      if(layout==="desktop"){
        const screen=await cdp("Page.captureScreenshot",{format:"jpeg",quality:91});
        await writeFile(path.join(out,"desktop-orbit.jpg"),Buffer.from(screen.data,"base64"));
      }
      await evaluate("document.getElementById('rtx-still').click()");
      await until(()=>evaluate("document.getElementById('atlas-photo').complete&&document.getElementById('atlas-photo').naturalWidth>0"),"photographic cross-check inside the 3D recording");
      orbit.still_width=await evaluate("document.getElementById('atlas-photo').naturalWidth");
      assert.equal(orbit.still_width,pose.hasPlates?3840:1920);
      assert.equal(await evaluate("document.querySelector('header a').getAttribute('href')"),"index.html");
      assert.equal(await evaluate("document.querySelector('#analysis').getBoundingClientRect().width"),0);
      if(layout==="desktop"&&pose.hasPlates){
        await evaluate("document.getElementById('rtx-still').click()");
        orbit.trials=[];
        for(let index=0;index<30;index++){
          const trial=await evaluate(`(async()=>{const s=JSON.parse(document.getElementById('atlas-shots').textContent)[${index}];
            await window.studio.select(s.index);window.studio.seek(s.frame);window.studio.camera(s.camera);
            const v=window.studio.state();return {index:v.index,time:v.time,expected:s.time,source:v.frame===s.frame&&v.title===s.title,
              links:v.links,triangles:v.triangles,width:v.renderWidth,height:v.renderHeight};})()`);
          assert.ok(trial.source&&trial.triangles>0&&trial.links>0&&Math.abs(trial.time-trial.expected)<.0001);
          assert.equal(trial.width,fine.renderWidth);assert.equal(trial.height,fine.renderHeight);
          orbit.trials.push(trial);
        }
      }
    }
    evidence.views[layout]={checked,compared,orbit,cover:still,cover_sha256:createHash("sha256").update(capture).digest("hex")};
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(out,"browser.json"),JSON.stringify(evidence,null,2)+"\n");
console.log(evidence.browser,evidence.page_sha256,evidence.views.desktop.checked.length,"decoded assets per viewport");
