// Rephotograph the shipping practice at one unchanged pose and lens on the previous and current site.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import {resolve,join} from "node:path";
import {pathToFileURL} from "node:url";
import {withBrowser,until} from "./chromium.mjs";

const [python,chrome,prior]=process.argv.slice(2);
const out=resolve("results/endurance-review/factory-square/aisle"),page=resolve("submission/Factory-Square.html");
const oldSha="3305ed2d038c1266893185e4597740501dae01be60d5c52664adf20a57529944";
const sha=b=>createHash("sha256").update(b).digest("hex");
const lens={eye:[37.85,1.90,.97],aim:[40.15,1.50,.26],vertical_fov_deg:52,near_m:.045,far_m:115};
const formats={desktop:[1280,800],phone:[390,700]};
const proofFile=join(out,"camera.json");
async function verify(p){
  assert.equal(p.schema,"loadwise-square-aisle-optics/1");assert.deepEqual(p.lens,lens);
  assert.equal(p.before.page_sha256,oldSha);assert.equal(p.after.page_sha256,sha(await readFile(page)));
  for(const [key,size] of Object.entries(formats)){
    for(const k of ["before","after"]){
      const v=p[k].views[key],b=await readFile(join(out,k+"-"+key+".jpg"));
      assert.deepEqual(v.pixels,size);assert.deepEqual(v.vehicle_origin_xyz_m,[39.6,1.5,0]);
      assert.equal(v.sha256,sha(b));assert.equal(b.readUInt16BE(0),0xffd8);assert.ok(v.draw_calls>0&&v.triangles>0);
    }
    assert.notEqual(p.after.views[key].sha256,p.before.views[key].sha256);
  }
}
if(python==="--check"){
  await verify(JSON.parse(await readFile(proofFile)));console.log("PASS matched shipping-aisle floor lens and real browser vehicle poses.");process.exit(0);
}
if(!python||!chrome||!prior)throw Error("Supply Python, Chrome, and the original Factory-Square.html from the 63f6f14 release.");
assert.equal(sha(await readFile(prior)),oldSha);await mkdir(out,{recursive:true});
const proof={schema:"loadwise-square-aisle-optics/1",scope:"Browser manual driving practice, stopped at the dispatch bay. Fixed comparison lens. Phone is a Chrome viewport emulation.",lens};
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
  proof.browser=info.product;
  for(const [edition,file] of [["before",resolve(prior)],["after",page]]){
    const rec=proof[edition]={page_sha256:sha(await readFile(file)),views:{}};
    for(const [name,[w,h]] of Object.entries(formats)){
      await cdp("Emulation.setDeviceMetricsOverride",{width:w,height:h,deviceScaleFactor:1,mobile:name==="phone"});
      await cdp("Page.navigate",{url:pathToFileURL(file).href+"?photo=1#drive"});
      await until(()=>evaluate("document.querySelector('#pilot')?.open&&window.squarePhoto&&document.querySelector('#pilot')?.dataset.x==='39.600'"),"stationary dispatch practice");
      if(edition==="after" && (await readFile(file,"utf8")).includes("function createSquareDriveCamera(")){
        // This historical comparison uses a single fixed survey lens on the full 3D scene.
        await evaluate("document.getElementById('pilotCamera').click()");
        await until(()=>evaluate("document.getElementById('pilot').dataset.camera==='chase'"),"uncomposited registration view");
      }
      const shot=await evaluate(`(async()=>{
        const stage=window.squarePhoto,renderer=stage.renderer,old=renderer.render.bind(renderer);
        const spec=${JSON.stringify(lens)},cam=new THREE.PerspectiveCamera(spec.vertical_fov_deg,1,spec.near_m,spec.far_m);
        cam.up.set(0,0,1);cam.position.fromArray(spec.eye);cam.lookAt(...spec.aim);
        let cameraShots=0;renderer.render=(s,actual)=>{
          cam.aspect=actual.aspect;cam.updateProjectionMatrix();old(s,cam);cameraShots++;
        };
        const next=()=>new Promise(r=>requestAnimationFrame(r));for(let i=0;i<14;i++)await next();
        let t=await next();const times=[];for(let i=0;i<30;i++){const n=await next();times.push(n-t);t=n;}
        times.sort((a,b)=>a-b);const frame=renderer.domElement.toDataURL("image/jpeg",.92);
        renderer.render=old;const state=document.querySelector("#pilot").dataset;
        return {image:frame,pixels:[renderer.domElement.width,renderer.domElement.height],vehicle_origin_xyz_m:[+state.x,+state.y,0],
          draw_calls:renderer.info.render.calls,triangles:renderer.info.render.triangles,shutters:cameraShots,
          desktop_host_frame_timing_ms:{samples:times.length,median:times[15],p90:times[27]}};
      })()`);
      const b=Buffer.from(shot.image.split(",")[1],"base64");delete shot.image;
      await writeFile(join(out,edition+"-"+name+".jpg"),b);rec.views[name]={...shot,sha256:sha(b)};
    }
  }
  assert.deepEqual(exceptions,[]);
});
await verify(proof);await writeFile(proofFile,JSON.stringify(proof,null,2)+"\n");
console.log("PASS original and revised factory scene, fixed lens and vehicle pose at desktop and phone sizes.");
