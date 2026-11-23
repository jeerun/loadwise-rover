// Validate rendered Chromium cameras independently of the renderer's protective geometry.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {withBrowser,until} from "./chromium.mjs";
const [python,chrome,input,dir,version]=process.argv.slice(2);
const before=version==="before",out=path.resolve(dir);
await mkdir(out,{recursive:true});
const hash=b=>createHash("sha256").update(b).digest("hex");
const sub=(a,b)=>a.map((v,i)=>v-b[i]),unit=a=>a.map(v=>v/Math.hypot(...a));
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
function local(p,pose){
 const v=sub(p,pose),q=pose.slice(3,6).map(n=>-n),t=cross(q,v).map(n=>2*n),u=cross(q,t);
 return v.map((n,i)=>n+pose[6]*t[i]+u[i]);
}
function penetration(p,s){
 if(s.type==="sphere")return s.radius-Math.hypot(...p);
 if(s.type==="box")return Math.min(...p.map((n,i)=>s.size[i]/2-Math.abs(n)));
 if(s.type==="cylinder")return Math.min(s.radius-Math.hypot(p[0],p[1]),s.length/2-Math.abs(p[2]));
 throw Error("Unknown geometry "+s.type);
}
const env=new Set(["mother","north_wall","south_wall","source","receiver","floor","wheel_fl","wheel_fr","wheel_rl","wheel_rr","trolley","floor_ramp","floor_cable"]);
function cameraPoints(camera,aspect){
 const {eye,target,mode}=camera,f=unit(sub(target,eye)),r=unit(cross(f,[0,0,1])),u=cross(r,f);
 const near=.004, height=near*Math.tan((mode==="onboard"?.99:.88)/2);
 return [eye,...[-1,1].flatMap(x=>[-1,1].map(y=>eye.map((n,i)=>n+near*f[i]+height*(x*aspect*r[i]+y*u[i]))))];
}
await withBrowser(python,chrome,async({cdp,evaluate,exceptions})=>{
 await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"window.testClock=1000;Object.defineProperty(performance,'now',{value:()=>window.testClock})"});
 await cdp("Emulation.setDeviceMetricsOverride",{width:1160,height:800,deviceScaleFactor:1,mobile:false});
 await cdp("Page.navigate",{url:pathToFileURL(path.resolve(input)).href});
 const wait=(pred,label)=>until(async()=>{const s=await evaluate("window.scoutFloor?.state?.()");return s&&pred(s)?s:null;},label,15000);
 await wait(s=>s.status==="paused","first real pose");
 const scenes=await evaluate("Object.fromEntries(Object.entries(JSON.parse(document.querySelector('#factory-recordings').textContent)).map(([k,v])=>[k,v.scene.links]))");
 const aspect=await evaluate("floorView.clientWidth/floorView.clientHeight"),hits=[],pictures={},counts={};
 let views=0;
 for(const [key,links] of Object.entries(scenes)){
  if(key.startsWith("recovery-")||(before&&key!=="handling-4g"))continue;
  const armed=key.startsWith("handling-"),mode=armed?"handling":key,grams=Number(key.match(/handling-(\d+)/)?.[1]||2);
  await evaluate(`document.querySelector('#floorCourse').value=${JSON.stringify(mode)};document.querySelector('#floorCourse').dispatchEvent(new Event('change'));document.querySelector('#sampleMass').value='${grams}';document.querySelector('#again').click()`);
  const first=await wait(s=>s.mode===mode&&s.status==="running"&&(!armed||s.payload_g===grams),"start "+key);
  const epoch=await evaluate("testClock");
  for(const t of (armed?[.04,5.6,6.30,8.6,12.5,17.4,22.5,28.4,34]:[.04,4.8,6.6,7.2,8.4,11,17.7,22])){
   await evaluate("window.testClock="+(epoch+t*1000));await wait(s=>s.run_id===first.run_id&&Math.abs(s.time_s-t)<.045,"journal row "+t);
   for(const cam of (armed?["hands","chase","onboard","orbit"]:["chase","onboard","orbit"])){
    await evaluate(`document.querySelector('[data-camera=${cam}]').click()`);const s=await wait(z=>z.camera.mode===cam,"camera "+cam);
    const points=cameraPoints(s.camera,aspect);views++;counts[key]=(counts[key]||0)+1;
    for(const link of links){
     if(!env.has(link.name))continue;
     for(const item of link.visuals){
      const d=Math.max(...points.map(p=>penetration(local(local(p,s.poses[link.name]),item.pose),item)));
      if(d>.0001)hits.push({course:key,time_s:s.time_s,cam,shape:link.name+"/"+item.name,mm:1000*d});
     }
    }
    if(key==="handling-4g" && ((t===17.4&&cam==="orbit")||(t===6.30&&cam==="hands"))){
     const file=(cam==="hands"?"pickup-":"")+version+".png";
     const pic=Buffer.from((await cdp("Page.captureScreenshot",{format:"png"})).data,"base64");
     pictures[file]=hash(pic);await writeFile(path.join(out,file),pic);
    }
   }
  }
 }
 assert.deepEqual(exceptions,[]);
 const report={version,input_sha256:hash(await readFile(input)),views,points:views*5,counts,hits,pictures,tolerance_mm:.1,
  description:"Chromium eye and four near-plane corners in SDF geometry, at exact archived simulation times."};
 await writeFile(path.join(out,version+".json"),JSON.stringify(report,null,2)+"\n");
 console.log(JSON.stringify({views,points:views*5,hits:hits.length}));
 if(!before)assert.deepEqual(hits,[]);
});