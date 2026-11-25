// Record the ordinary mouse/keyboard workflow through the offline fleet edition.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {copyFile,mkdir,mkdtemp,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));
const page="submission/Fleet-Dispatch.html",carton="F-N1-L3-B3",fps=12,width=1600,height=900;
const out=path.join(root,"results/endurance-review/factory-square/rack-inspection");
const movie="rack-inspection.mp4",source=fileURLToPath(import.meta.url),args=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex"),hash=async p=>sha(await readFile(p));
const lfHash=async p=>sha((await readFile(p,"utf8")).replaceAll("\r\n","\n"));
const run=(bin,argv,cwd)=>execFileSync(bin,argv,{cwd,encoding:"utf8",windowsHide:true,maxBuffer:8e6});
function decoded(ff,folder){
  const raw=run(ff,["-v","error","-i",movie,"-map","0:v:0","-pix_fmt","yuv420p","-f","framehash","-hash","sha256","-"],folder);
  return raw.split(/\r?\n/).filter(s=>/^\d/.test(s)).map(s=>s.split(",").at(-1).trim());
}
async function verify(folder,ff){
  const rec=JSON.parse(await readFile(path.join(folder,"receipt.json")));
  assert.equal(rec.schema,"loadwise-rack-inspection-tour/1");assert.equal(rec.page,page);
  assert.equal(rec.page_sha256,await hash(path.join(root,page)));assert.equal(rec.producer_sha256_lf,await lfHash(source));
  assert.deepEqual(rec.dimensions,[width,height]);assert.equal(rec.fps,fps);assert.equal(rec.audio_streams,0);
  assert.equal(rec.frames,rec.samples.length);assert.equal(rec.duration_s,rec.frames/fps);assert.ok(rec.duration_s>=10&&rec.duration_s<=16);
  assert.equal(rec.video.file,movie);assert.equal(rec.video.sha256,await hash(path.join(folder,movie)));
  assert.equal(rec.video.bytes,(await readFile(path.join(folder,movie))).length);assert.ok(rec.video.bytes<=3e6);
  assert.ok(rec.samples.every((s,i)=>s.frame===i&&/^[0-9a-f]{64}$/.test(s.screenshot_sha256)));
  const stages=["Whole factory","Shipping F","North rack N1","Upper carton","Carton detail","Reach status"];
  assert.deepEqual(rec.chapters.map(c=>c.title),stages);
  assert.ok(rec.chapters.every((c,i)=>c.first<c.end&&c.first===(i?rec.chapters[i-1].end:0)));
  for(const c of rec.chapters){assert.equal(c.state.route_count,0);assert.equal(c.state.pick_count,0);}
  const final=rec.chapters.at(-1).state;
  assert.equal(final.section,"F");assert.equal(final.source,"mesh");assert.equal(final.selected,carton);
  assert.equal(final.lens,"carton");assert.match(final.reach,/above the 0.95 m deck/);
  assert.equal(final.above_reference,true);assert.equal(final.native_pickup,false);assert.equal(final.level,3);assert.equal(final.bay,3);
  assert.ok(rec.events.some(e=>e.target==="world"&&e.type==="pointerup"));
  assert.ok(rec.events.some(e=>e.target==="fleetStockDetail"&&e.type==="click"));
  assert.ok(rec.events.some(e=>e.target==="fleetSection"&&e.type==="change"));
  if(ff){const d=decoded(ff,folder);assert.equal(d.length,rec.frames);assert.equal(sha(d.join("\n")),rec.decoded_sequence_sha256);}
  return rec;
}
async function capture(python,chrome,ff){
  const stage=await mkdtemp(path.join(root,"build/rack-tour-"));
  const pageSha=await hash(path.join(root,page)),samples=[],chapters=[];let browser,events;
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
    browser=info.product;
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await cdp("Page.navigate",{url:pathToFileURL(path.join(root,page)).href});
    await until(()=>evaluate("window.squareFleetInspection?.().active&&squareInspection().texturesReady"),"populated whole factory");
    // Headless Chrome does not capture its hardware cursor. Draw its real input position as a small ring.
    await evaluate(`(()=>{const dot=document.createElement('div');dot.id='recordedPointer';dot.style.cssText='pointer-events:none;position:fixed;z-index:9999;width:15px;height:15px;box-sizing:border-box;border:2px solid white;border-radius:50%;box-shadow:0 0 0 2px #1d2b2a;transform:translate(-50%,-50%);display:none';document.body.append(dot);window.tourEvents=[];
      document.addEventListener('pointermove',e=>{if(e.isTrusted){dot.style.left=e.clientX+'px';dot.style.top=e.clientY+'px';dot.style.display='block';}});
      for(const type of ['pointerdown','pointerup','click','change','keydown'])document.addEventListener(type,e=>{if(e.isTrusted){tourEvents.push({type,target:e.target.id,key:e.key,x:e.clientX,y:e.clientY});if(type==='pointerdown')dot.style.background='#f6bc60';if(type==='pointerup')dot.style.background='transparent';}},true);})()`);
    let point={x:width-40,y:height-30};
    const move=async p=>{point={x:p.x,y:p.y};await cdp("Input.dispatchMouseEvent",{type:"mouseMoved",...point});};
    const press=async()=>{for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...point});};
    const key=async(name,code)=>{for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:name,code:name,windowsVirtualKeyCode:code});};
    const center=id=>evaluate("(()=>{const r=document.getElementById("+JSON.stringify(id)+").getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()");
    async function frames(n,step){
      for(let i=0;i<n;i++){if(step)await step((i+1)/n);await evaluate("new Promise(r=>requestAnimationFrame(r))");
        const im=await cdp("Page.captureScreenshot",{format:"jpeg",quality:91,fromSurface:true});
        const b=Buffer.from(im.data,"base64"),frame=samples.length;
        await writeFile(path.join(stage,String(frame).padStart(3,"0")+".jpg"),b);samples.push({frame,screenshot_sha256:sha(b)});
      }
    }
    async function travel(p,n=7){const a={...point};await frames(n,t=>move({x:a.x+(p.x-a.x)*t,y:a.y+(p.y-a.y)*t}));}
    async function chapter(title,actions){const first=samples.length;await actions();
      const state=await evaluate(`(()=>{const s=squareFleetInspection(),r=s.stock,i=r.item;return {section:s.section,selected:r.selected,lens:r.lens,source:r.source,level:i?.level,bay:i?.bay,center_xyz_m:i?.center_xyz_m,bottom_m:i?.bottom_m,above_reference:i?.above_reference,native_pickup:i?.native_pickup,reach:fleetStockReach.textContent,route_count:s.history.length,pick_count:r.requests.length}})()`);
      chapters.push({title,first,end:samples.length,state});}
    await chapter("Whole factory",async()=>{await frames(12);await travel(await center("fleetSection"));});
    await chapter("Shipping F",async()=>{await press();await key("End",35);await key("Enter",13);
      await until(()=>evaluate("squareFleetInspection().section==='F'"),"actual F section");await frames(15);await travel(await center("fleetStockZoom"));});
    await chapter("North rack N1",async()=>{await press();await frames(19);
      const p=await evaluate(`(()=>{const b=document.getElementById('map').getBoundingClientRect(),i=squareFleetInspection().stock.items.find(c=>c.id==='${carton}');return {x:b.left+i.screen_xy[0],y:b.top+i.screen_xy[1]}})()`);await travel(p,9);});
    await chapter("Upper carton",async()=>{await press();await until(()=>evaluate("squareFleetInspection().stock.source==='mesh'"),"original carton raycast");await frames(13);
      // Scroll with ordinary wheel input until the physical carton and its controls share the viewport.
      const dy=await evaluate("Math.max(0,document.getElementById('fleetStockReach').getBoundingClientRect().bottom-innerHeight+42)");
      await move({x:width-25,y:height*.7});
      for(let i=0;i<10;i++){await cdp("Input.dispatchMouseEvent",{type:"mouseWheel",x:point.x,y:point.y,deltaX:0,deltaY:dy/10});await frames(1);}
      await travel(await center("fleetStockDetail"));});
    await chapter("Carton detail",async()=>{await press();await frames(23);});
    await chapter("Reach status",async()=>{await travel(await center("fleetStockReach"));await frames(25);});
    events=await evaluate("tourEvents");assert.deepEqual(exceptions,[]);
  });
  assert.equal(await hash(path.join(root,page)),pageSha);
  run(ff,["-hide_banner","-v","error","-y","-framerate",String(fps),"-i","%03d.jpg","-an","-vf","scale=in_range=full:out_range=tv:out_color_matrix=bt709",
    "-c:v","libx264","-preset","medium","-crf","22","-pix_fmt","yuv420p","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-movflags","+faststart",movie],stage);
  const probe=path.join(path.dirname(ff),"ffprobe"+path.extname(ff));
  const meta=JSON.parse(run(probe,["-v","error","-count_frames","-show_format","-show_streams","-of","json",movie],stage));
  assert.equal(meta.streams.length,1);const v=meta.streams[0];
  assert.equal(v.codec_name,"h264");assert.equal(v.width,width);assert.equal(v.height,height);assert.equal(+v.nb_read_frames,samples.length);
  assert.ok(Math.abs(+meta.format.duration-samples.length/fps)<.001);const d=decoded(ff,stage);
  const receipt={schema:"loadwise-rack-inspection-tour/1",scope:"Offline Chromium operator navigation. Each frame is a browser screenshot. A small ring follows trusted cursor input. Reading holds are paced at 12 fps. No jobs or carton picks are requested.",
    page,page_sha256:pageSha,producer_sha256_lf:await lfHash(source),browser,dimensions:[width,height],fps,frames:samples.length,duration_s:samples.length/fps,audio_streams:0,
    video:{file:movie,sha256:await hash(path.join(stage,movie)),bytes:+meta.format.size,codec:v.codec_name,pixel_format:v.pix_fmt},
    decoded_sequence_sha256:sha(d.join("\n")),events,chapters,samples};
  await writeFile(path.join(stage,"receipt.json"),JSON.stringify(receipt,null,2)+"\n");
  await verify(stage,ff);await mkdir(out,{recursive:true});for(const f of [movie,"receipt.json"])await copyFile(path.join(stage,f),path.join(out,f));
  console.log("Raw screenshots:",stage);
}
if(args[0]!=="--check"){if(args.length!==3)throw Error("Usage: node operator_ui/capture_rack_inspection.mjs PYTHON CHROME FFMPEG | --check [FFMPEG]");await capture(args[0],args[1],path.resolve(args[2]));}
const receipt=await verify(out,args[0]==="--check"&&args[1]?path.resolve(args[1]):null);
console.log("PASS",receipt.frames,"actual browser frames,",receipt.duration_s,"s;",receipt.video);
