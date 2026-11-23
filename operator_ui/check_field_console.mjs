// Inspect the ordinary operator workflow and the rear elevation on two viewport widths.
import assert from "node:assert/strict";
import {mkdir,writeFile} from "node:fs/promises";
import path from "node:path";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,output]=process.argv.slice(2);
if (!output) throw Error("Pass Python, Chrome and an output directory.");
await mkdir(output,{recursive:true});
await withBrowser(python,chrome,async({origin,cdp,evaluate,click,info,exceptions})=>{
  async function screenshot(name){
    const snap=await cdp("Page.captureScreenshot",{format:"png"});
    await writeFile(path.join(output,name+".png"),Buffer.from(snap.data,"base64"));
  }
  async function width(pixels,height,mobile){
    await cdp("Emulation.setDeviceMetricsOverride",{width:pixels,height,deviceScaleFactor:1,mobile});
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"),"page overflows "+pixels);
  }
  await width(1360,880,false);
  await cdp("Page.navigate",{url:origin});
  await until(()=>evaluate("document.querySelector('#rack-plane')?.getAttribute('aria-label')?.includes('mm above')"),"rear elevation");
  const geometry=await (await fetch(origin+"/api/catalog")).json();
  const profiles={};
  for(const name of ["low_centered","raised_centered","raised_offset"]){
    await evaluate("{const s=document.querySelector('#profile');s.value="+JSON.stringify(name)+";s.dispatchEvent(new Event('change'));}true");
    const label=await evaluate("document.querySelector('#rack-plane').getAttribute('aria-label')");
    const center=geometry.profile_parameters[name].com_m;
    assert.ok(label.includes(Math.round(1000*center[2])+" mm above"));
    assert.ok(label.includes("lateral position "+Math.round(1000*center[1])+" mm"));
    profiles[name]=label;
  }
  assert.equal(await evaluate("document.querySelector('.study-link img').naturalWidth"),880);
  await until(()=>evaluate("Number(document.querySelector('#sample').max)>0 && document.querySelector('#case-name').textContent.includes('offset') && document.querySelectorAll('#comparison tr').length===3"),"initial comparison");
  await screenshot("desktop");
  const views=[];
  for(const id of ["faults","supervisor","missions"]){
    await click(id);
    await until(()=>evaluate("document.getElementById("+JSON.stringify(id)+").getAttribute('aria-pressed')==='true'"),id);
    views.push(await evaluate("document.querySelector('#heading').textContent"));
  }
  await width(390,844,true);
  await screenshot("mobile");
  const receipts={};
  for(const url of ["/timing","/terrain","/suspension","/downhill","/grades","/drive","/chicane","/simulation-desk","/scout"]){
    await evaluate("document.querySelector('.record-index').open=true");
    const anchor=".record-index a[href='"+url+"']";
    assert.ok(await evaluate("Boolean(document.querySelector("+JSON.stringify(anchor)+")?.getClientRects().length)"));
    await evaluate("document.querySelector("+JSON.stringify(anchor)+").click()");
    await until(()=>evaluate("location.pathname==="+JSON.stringify(url)),"record "+url);
    await until(()=>evaluate("document.title.includes('LoadWise Rover')"),"loaded recording "+url,10000);
    receipts[url]=await evaluate("document.title");
    assert.match(receipts[url],/LoadWise Rover/i);
    if(url==="/drive"){
      await until(()=>evaluate("Boolean(window.drive3d?.state?.().renderedFrames > 2 && window.drive3d.state().yardTriangles > 1000 && window.drive3d.state().directionalShadows)"),"served WebGL yard drawing frames",15000);
    }
    await cdp("Page.navigate",{url:origin});
    await until(()=>evaluate("document.querySelector('#rack-plane')?.getAttribute('aria-label')?.includes('mm above')"),"mission console");
  }
  assert.deepEqual(exceptions,[]);
  await writeFile(path.join(output,"browser.json"),JSON.stringify({browser:info.product,profiles,views,
    recordings:receipts,desktop:[1360,880],mobile:[390,844],utc:new Date().toISOString()},null,2)+"\n");
});
