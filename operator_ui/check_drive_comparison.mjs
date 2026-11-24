// Re-open the committed reference and the current shipped page using the same real Detail control.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {withBrowser,until} from "./chromium.mjs";

const [python,chrome,archive,current="submission/Drive-3D.html",out="results/driving-game"]=process.argv.slice(2);
if(!archive)throw Error("Pass Python, Chromium and the archived HTML exported from the reference commit");
const sha=b=>createHash("sha256").update(b).digest("hex"),files=[archive,current];
const original="4778d015a579802988146be0c2d20906f7c35a23d284aceaee7d6088fe683ac9";
const originalImage="f5c72c5a55640770f3b81d2b02d853830e6c7ffef21fef8a0cb14a6556407ac6";
const receipt=JSON.parse(await readFile(path.join(out,"browser.json"),"utf8"));
const hashes=await Promise.all(files.map(async f=>sha(await readFile(f))));
assert.equal(hashes[0],original);assert.equal(hashes[1],receipt.html_sha256);
assert.equal(sha(await readFile(path.join(out,"before-detail.png"))),originalImage);
assert.equal(sha(await readFile(path.join(out,"inspection-hd.png"))),receipt.screenshots["inspection-hd"]);
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  const views=[];
  await cdp("Network.enable");await cdp("Network.setBlockedURLs",{urls:["http://*","https://*"]});
  await cdp("Emulation.setDeviceMetricsOverride",{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
  for(const f of files){
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(f)).href});
    await until(()=>evaluate("Boolean(window.drive3d?.state)&&drive3d.state().renderedFrames>2"),"Shipped driver station",20000);
    await evaluate("document.querySelector('[data-camera=Detail]').click()");
    await evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))");
    const s=await evaluate("drive3d.state()");
    views.push({eye_m:s.camera.eye,orbit_m:s.camera.distance,pan_rad:s.camera.pan,tilt_rad:s.camera.tilt,
      sim_tick:s.simulationSteps,vehicle_xy_yaw:[s.x,s.y,s.yaw],drawing_buffer_px:s.renderBuffer});
  }
  for(let k=0;k<3;k++)assert.ok(Math.abs(views[0].eye_m[k]-views[1].eye_m[k])<1e-8);
  for(const key of Object.keys(views[0]).filter(k=>k!=="eye_m"))assert.deepEqual(views[0][key],views[1][key]);
  assert.equal(views[0].sim_tick,0);assert.deepEqual(exceptions,[]);
  const report={schema:"loadwise-drive-render-comparison/1",browser:info.product,viewport_px:[1920,1080],camera:"Detail",
    before:{revision:"1111c89cd5b6819609a8f4a3f2eb658aa2ac9e49",html_sha256:hashes[0],image:"before-detail.png",sha256:originalImage,...views[0]},
    after:{html_sha256:hashes[1],image:"inspection-hd.png",sha256:receipt.screenshots["inspection-hd"],...views[1]},
    scope:"Same camera and vehicle pose, standalone practice builds. The newer scene contains transfer carts and revised industrial staging."};
  await writeFile(path.join(out,"comparison.json"),JSON.stringify(report,null,2)+"\n");console.log("Verified matching 1080p camera, buffer, reset state and both source-image hashes.");
});
