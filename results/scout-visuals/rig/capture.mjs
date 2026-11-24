import path from "node:path";
import {createHash} from "node:crypto";
import {pathToFileURL} from "node:url";
import {mkdir,readFile,writeFile} from "node:fs/promises";
const {withBrowser,until}=await import(pathToFileURL(path.resolve("operator_ui/chromium.mjs")));
const [python,chrome,page,output]=process.argv.slice(2);
if(!output)throw Error("Pass host Python, Chromium executable, exported geometry page and output directory.");
const folder=path.resolve(output);await mkdir(folder,{recursive:true});
const sha=b=>createHash("sha256").update(b).digest("hex");
await withBrowser(path.resolve(python),chrome,async({cdp,evaluate,exceptions,info})=>{
 await cdp("Network.enable");await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
 await cdp("Emulation.setDeviceMetricsOverride",{width:1600,height:960,deviceScaleFactor:1,mobile:false});
 await cdp("Page.navigate",{url:pathToFileURL(path.resolve(page)).href});await until(()=>evaluate("!!window.studio"),"initialization");
 await evaluate("studio.select(26)");await evaluate("(()=>{const c=JSON.parse(document.getElementById('recordings').textContent)[26];studio.seek(Math.round(6/(c.last-c.first)*(c.count-1)));studio.camera('detail')})()");
 const rect=await evaluate("(()=>{const b=document.getElementById('viewport').getBoundingClientRect();return {x:b.left,y:b.top,width:b.width,height:b.height}})()");
 async function orbit(dx,dy){
  const x=rect.x+rect.width*.53,y=rect.y+rect.height*.48;
  await cdp("Input.dispatchMouseEvent",{type:"mousePressed",x,y,button:"left",buttons:1,clickCount:1});
  await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",x:x+dx,y:y+dy,button:"left",buttons:1});
  await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",x:x+dx,y:y+dy,button:"left",buttons:0});
 }
 const out={page_sha256:sha(await readFile(path.resolve(page))),browser:info.product,shots:[]};
 for(const [name,dx,dy] of [["grip-front",0,0],["grip-side",134,0],["grip-rear",180,23]]){
  if(dx||dy)await orbit(dx,dy);
  await evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))");
  const state=await evaluate("(()=>{const s=studio.state(),c=studio.capture();return {run:c.run,sim_time:c.time,sequence:s.frame,eye:c.eye,target:c.target,triangles:s.triangles,meshes:c.instances.length}})()");
  const image=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:92,clip:{...rect,scale:1}})).data,"base64");
  await writeFile(path.join(folder,name+".jpg"),image);out.shots.push({name,sha256:sha(image),...state});
 }
 if(exceptions.length)throw Error(JSON.stringify(exceptions));
 await writeFile(path.join(folder,"angles.json"),JSON.stringify(out,null,2));console.log(out);
});
