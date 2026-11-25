// Check the static factory photographs, their USD-derived workcell pins and the 3-D route link.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const defaultSource=fileURLToPath(new URL("../results/factory-studio/",import.meta.url));
const [python,chrome,html="submission/index.html",out="build/factory-studio-browser",ref=defaultSource]=process.argv.slice(2);
if(!chrome) throw Error("Supply Python and a Chromium browser executable.");
const hash=bytes=>createHash("sha256").update(bytes).digest("hex");
const bytes=await readFile(html), page=bytes.toString();
const catalog=JSON.parse(gunzipSync(Buffer.from(page.match(/id="recordData">([^<]+)</)[1],"base64")));
const receiptBytes=await readFile(path.join(ref,"studio.json")), receipt=JSON.parse(receiptBytes);
assert.equal(catalog.factory_studio.receipt_sha256,hash(receiptBytes));
const views=Object.keys(receipt.views);
assert.deepEqual(views.toSorted(),["aisle","hall","inspection","line","outfeed","storage"]);
for(const key of views){
  const shot=receipt.views[key];
  const blob=Buffer.from(page.match(new RegExp('id="layoutPhoto-'+key+'">([^<]+)<'))[1],"base64");
  assert.equal(hash(blob),shot.sha256);
  assert.ok(blob.equals(await readFile(path.join(ref,shot.file))));
}
const proof={schema:"loadwise-factory-camera-browser/1",html_sha256:hash(bytes),studio_sha256:hash(receiptBytes),
  viewports:{},screenshots:{}};
await mkdir(out,{recursive:true});

await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
  proof.browser=info.product;
  async function snap(key){
    const img=await cdp("Page.captureScreenshot",{format:"jpeg",quality:88});
    const raw=Buffer.from(img.data,"base64");
    await writeFile(path.join(out,key+".jpg"),raw);
    proof.screenshots[key]=hash(raw);
  }
  for(const [size,width,height] of [["desktop",1440,900],["phone",390,844]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href+"#floor"});
    await until(()=>evaluate("document.body?.dataset.ready==='true'"),"offline factory site");
    await evaluate('document.getElementById("floor").scrollIntoView()');
    assert.equal(await evaluate('document.getElementById("floor").dataset.display'),"studio");
    const results={};
    for(const key of ["hall","aisle","inspection","storage","outfeed","line"]){
      await evaluate(`document.querySelector('[data-studio-view="${key}"]').click()`);
      await until(()=>evaluate(`document.getElementById("factoryPlate").dataset.ready==="true" && document.getElementById("factoryPlate").dataset.view==="${key}"`),"decoded camera "+key);
      const observed = await evaluate(`(()=>{
        const p=document.getElementById("factoryPlate"),i=document.getElementById("factoryPhoto");
        const b=p.getBoundingClientRect(),r=i.getBoundingClientRect();
        return {dimensions:[i.naturalWidth,i.naturalHeight],image:[r.width,r.height],box:[b.width,b.height],
          station:activeStation,job:mapJob,run:run.run_id,time:mapJob==="scout"?scoutTime:time,
          deck:document.getElementById("deck").value,policy:document.getElementById("policy").value,
          pins:Object.fromEntries([...document.querySelectorAll("[data-floor-anchor]")].map(n=>
          [n.dataset.floorAnchor,{visible:!n.hidden,uv:[n.offsetLeft/b.width,n.offsetTop/b.height]}]))};
      })()`);
      const shot=receipt.views[key];
      assert.ok(Math.abs(observed.time-shot.pose_source.simulation_s)<1e-6);
      if(key!=="inspection"){
        const drive=catalog.runs.find(trial=>trial.run_id===shot.pose_source.run_id);
        assert.equal(observed.run,drive.run_id);
        assert.equal(observed.deck,drive.profile==="low_centered"?"low":"high");
        assert.equal(observed.policy,drive.policy);
        if(key!=="hall")assert.equal(drive.run_id,catalog.handoffs.find(r=>r.key===(key==="storage"?"raised":"conveyor")).arrival);
      }
      if(["inspection","aisle","line"].includes(key))assert.ok(Math.abs(shot.camera.projectionMatrix[11]+1)<1e-7,"Department detail must preserve its perspective lens: "+key);
      assert.deepEqual(observed.dimensions,[shot.width,shot.height]);
      assert.ok(Math.abs(observed.image[0]/observed.image[1]-shot.width/shot.height)<.012,"Photo is cropped or distorted");
      assert.ok(Math.max(...observed.box.map((value,j)=>Math.abs(value-observed.image[j])))<1.2,"Pin surface does not coincide with image");
      for(const [name,pin] of Object.entries(observed.pins)){
        const source=shot.anchors[name];
        const department=key==="inspection"?"service":observed.station;
        assert.equal(pin.visible,source.visible&&(key==="hall"||name===department));
        if(source.visible)assert.ok(source.error_px<=3 && source.pixel_count>=25,"Unverified native camera projection");
        if(pin.visible)source.uv.forEach((v,j)=>assert.ok(Math.abs((pin.uv[j]-v)*observed.box[j])<1.2,key+" "+name+" projection"));
      }
      if(key==="inspection")assert.equal(observed.job,"scout");
      if(["outfeed","aisle","line","storage"].includes(key))assert.equal(observed.station,key==="storage"?"cell-a":"cell-b");
      assert.equal(await evaluate(`document.querySelector('[data-studio-view="${key}"]').getAttribute("aria-pressed")`),"true");
      if(size==="desktop"||["hall","aisle","storage","line"].includes(key))await snap(size+"-"+key);
      results[key]={sha256:shot.sha256,visible_pins:Object.keys(observed.pins).filter(k=>observed.pins[k].visible)};
    }
    await evaluate('document.querySelector("[data-studio-view=hall]").click()');
    await until(()=>evaluate('document.getElementById("factoryPlate").dataset.ready==="true"'),"whole hall again");
    for(const label of ["cell-a","cell-b","service"]){
      assert.ok(receipt.views.hall.anchors[label].visible,"Hall camera must show each selectable department");
      await evaluate(`document.querySelector('[data-floor-anchor="${label}"]').click()`);
      const key=label==="cell-a"?"storage":label==="cell-b"?"outfeed":"inspection";
      assert.equal(await evaluate('document.getElementById("factoryPlate").dataset.view'),key);
      assert.equal(await evaluate(`document.querySelector('[data-floor-anchor="${label}"]').getAttribute("aria-pressed")`),"true");
      if(label!=="service"){
        await click("handoffLink");assert.equal(await evaluate('document.getElementById("shelftransfer").dataset.station'),label);
        await evaluate('document.getElementById("floor").scrollIntoView()');
      }
      await evaluate('document.querySelector("[data-studio-view=hall]").click()');
    }
    await evaluate('(()=>{document.querySelector("[data-studio-view=outfeed]").click();const deck=document.getElementById("deck");deck.value="high";deck.dispatchEvent(new Event("change"));})()');
    assert.equal(await evaluate('document.getElementById("floor").dataset.display'),"orbit","Changed deck must open the selected 3-D trial");
    assert.equal(await evaluate('document.getElementById("deck").value'),"high");
    await click("factoryStudioMode");
    assert.equal(await evaluate('document.getElementById("deck").value'),"low","Reopening the photo must restore its recorded deck");
    await click("factoryOrbitMode");
    await until(()=>evaluate('!!document.getElementById("floorMap").dataset.run'),"separate interactive route renderer");
    assert.equal(await evaluate('document.getElementById("factoryCameraPanel").hidden'),true);
    await click("mapAisle");
    await until(()=>evaluate('document.getElementById("floorMap").dataset.projection==="perspective"'),"perspective orbit frame",10000);
    assert.equal(await evaluate('document.getElementById("floorScale").hidden'),true);
    await click("mapPlan");
    assert.equal(await evaluate('document.getElementById("mapPlan").getAttribute("aria-pressed")'),"true");
    await click("factoryStudioMode");
    await evaluate('document.querySelector("[data-studio-view=hall]").focus()');
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"End"});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"End"});
    assert.equal(await evaluate('document.activeElement.dataset.studioView'),"inspection");
    await click("factoryOrbitMode");await click("scoutPortrait");
    await until(()=>evaluate('document.getElementById("floor").hasAttribute("data-expanded") && document.getElementById("factoryPlate").dataset.ready==="true"'),"full-frame Scout portrait and source decode");
    assert.equal(await evaluate('document.getElementById("floor").dataset.display'),"studio");
    assert.equal(await evaluate('document.getElementById("factoryPlate").dataset.view'),"inspection");
    assert.equal(await evaluate('scoutTime'),receipt.views.inspection.pose_source.simulation_s);
    await snap(size+"-scout-closeup");
    await click("mapExpand");
    await until(()=>evaluate('!document.getElementById("floor").hasAttribute("data-expanded")'),"exit full-frame Scout portrait");
    assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth+1"));
    const requests=await evaluate('performance.getEntriesByType("resource").filter(e=>/^https?:/.test(e.name)).length');
    assert.equal(requests,0);
    proof.viewports[size]={width,height,views:results,http_requests:requests};
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(out,"receipt.json"),JSON.stringify(proof,null,2)+"\n");
console.log("PASS six original studio cameras, projected workcells, receiving links and independent orbit controls on desktop and phone.");
