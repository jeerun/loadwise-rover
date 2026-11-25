// Photograph the approach, 90-degree corner and exit at the native journal's original clock.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url)),args=process.argv.slice(2);
const folder=path.join(root,"results/endurance-review/factory-square/rail-film");
const app=path.join(root,"submission/Factory-Square.html");
const source=path.join(root,"results/endurance-v2/rail-curve/report.json");
const hash=b=>createHash("sha256").update(b).digest("hex");
const raw=await readFile(source),report=JSON.parse(raw),page_sha256=hash(await readFile(app));
const samples=report.cases.corner_north.frames.filter(frame=>frame.tick%2===0 && frame.time_s>=14.8 && frame.time_s<=36.8);
const hero=samples.reduce((a,b)=>Math.abs(a.yaw_rad-Math.PI/4)<Math.abs(b.yaw_rad-Math.PI/4)?a:b);
const fps=25,output=path.resolve(args[4]||folder);
function run(file,params){return execFileSync(file,params,{windowsHide:true,encoding:"utf8",maxBuffer:4*1024*1024});}
function state(frame){return {tick:frame.tick,seq:frame.seq,time_s:frame.time_s,x_m:frame.x_m,y_m:frame.y_m,
  yaw_rad:frame.yaw_rad,s_m:frame.s_m,reason:frame.reason};}
async function verify(){
  const proof=JSON.parse(await readFile(path.join(output,"camera.json")));
  assert.equal(proof.schema,"loadwise-rail-browser-film/1");assert.equal(proof.page_sha256,page_sha256);
  assert.equal(proof.run_id,report.run_id);assert.equal(proof.report_sha256,hash(raw));assert.equal(proof.site_sha256,report.site_sha256);
  assert.deepEqual(proof.samples.map(({image_sha256,...s})=>s),samples.map(state));
  assert.ok(new Set(proof.samples.map(s=>s.image_sha256)).size>samples.length*.92);
  assert.equal(proof.frame_count,samples.length);assert.equal(proof.fps,fps);assert.equal(proof.seconds,samples.length/fps);
  assert.deepEqual(proof.dimensions,[1280,720]);assert.equal(proof.decoder,"h264");
  assert.equal(proof.poster.tick,hero.tick);
  for(const f of [proof.movie,proof.poster]){const b=await readFile(path.join(output,f.file));assert.equal(hash(b),f.sha256);assert.equal(f.bytes,b.length);}
  assert.equal(proof.poster.sha256,proof.samples.find(s=>s.tick===proof.poster.tick).image_sha256);
  console.log("PASS real-time rail film",proof.frame_count,"source-synced frames",proof.seconds,"s",proof.movie.bytes,"bytes");
}
if(args[0]==="--check"){await verify();process.exit(0);}
const [python,browser,encoder,alternate]=args;
assert.ok(python&&browser&&encoder,"Use PYTHON CHROME FFMPEG [page.html] [out], or --check");
await mkdir(output,{recursive:true});
const scratch=await mkdtemp(path.join(root,"build/rail-film-"));
const target=pathToFileURL(path.resolve(alternate||app));target.hash="rail";
const receipt={schema:"loadwise-rail-browser-film/1",page_sha256:hash(await readFile(fileURLToPath(target))),
  run_id:report.run_id,report_sha256:hash(raw),site_sha256:report.site_sha256,trial:"corner_north",fps,
  source:"Real Chrome WebGL pixels at original QNX/host commissioning samples",samples:[]};
await withBrowser(python,browser,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Emulation.setDeviceMetricsOverride",{width:1792,height:990,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:target.href});
  await until(()=>evaluate("window.squareRailInspection?.().active && !document.querySelector('#world').hidden"),"original rail inspection");
  await evaluate("(()=>{const map=document.querySelector('#map');map.style.cssText+=';width:1280px!important;height:720px!important;min-height:720px!important;max-height:720px!important;box-sizing:content-box!important;';window.dispatchEvent(new Event('resize'));})()");
  await until(()=>evaluate("world.width===1280 && world.height===720"),"native 1280 × 720 optical surface",8000);
  await evaluate("(()=>{const dest=document.querySelector('#railDestination');dest.value='north';dest.dispatchEvent(new Event('change'));document.querySelector('#railBend').click();})()");
  const src=await evaluate("squareRailInspection()");assert.equal(src.run_id,report.run_id);assert.equal(src.case,"corner_north");
  receipt.browser=info.product;receipt.dimensions=[1280,720];
  receipt.map_background=await evaluate(`(()=>{const map=document.querySelector('#map'),source=document.querySelector('#world');
    const bg=getComputedStyle(map).backgroundColor,plate=document.createElement('canvas');plate.width=source.width;plate.height=source.height;
    const ctx=plate.getContext('2d',{alpha:false});window.railFilmFrame=()=>{ctx.fillStyle=bg;ctx.fillRect(0,0,plate.width,plate.height);
      ctx.drawImage(source,0,0);return plate.toDataURL('image/jpeg',.92).split(',')[1]};return bg})()`);
  for(const [i,f] of samples.entries()){
    const shot=await evaluate(`(()=>{const seek=document.querySelector('#railSeek');seek.value=${JSON.stringify(String(f.time_s))};seek.dispatchEvent(new Event('input'));const s=squareRailInspection();return {tick:s.frame_index,x:s.x_m,y:s.y_m,yaw:s.yaw_rad,seq:s.seq,reason:s.reason,data:railFilmFrame()}})()`);
    assert.equal(shot.tick,f.tick);assert.equal(shot.seq,f.seq);assert.equal(shot.x,f.x_m);assert.equal(shot.reason,f.reason);
    assert.equal(shot.y,f.y_m);assert.equal(shot.yaw,f.yaw_rad);
    const bytes=Buffer.from(shot.data,"base64");assert.ok(bytes.length>8000);
    const file=path.join(scratch,String(i).padStart(5,"0")+".jpg");
    await writeFile(file,bytes);receipt.samples.push({...state(f),image_sha256:hash(bytes)});
    if(f.tick===hero.tick){
      await writeFile(path.join(output,"shuttle.jpg"),bytes);
      receipt.poster={file:"shuttle.jpg",sha256:hash(bytes),bytes:bytes.length,tick:f.tick,time_s:f.time_s};
    }
  }
  assert.deepEqual(exceptions,[]);
});
const movie=path.join(output,"freight.mp4");
run(encoder,["-loglevel","error","-y","-framerate",String(fps),"-start_number","0","-i",path.join(scratch,"%05d.jpg"),
  "-an","-c:v","libx264","-preset","medium","-crf","20","-maxrate","2000k","-bufsize","2500k","-pix_fmt","yuv420p","-movflags","+faststart",movie]);
const probe=path.join(path.dirname(encoder),"ffprobe"+path.extname(encoder));
const {streams:[stream]}=JSON.parse(run(probe,["-v","error","-count_frames","-select_streams","v:0","-show_entries",
  "stream=width,height,codec_name,nb_read_frames,duration,r_frame_rate","-of","json",movie]));
assert.equal(Number(stream.nb_read_frames),samples.length);assert.equal(stream.r_frame_rate,"25/1");
assert.equal(stream.codec_name,"h264");assert.deepEqual([stream.width,stream.height],receipt.dimensions);
run(encoder,["-v","error","-xerror","-i",movie,"-f","null","-"]);
receipt.decoder=stream.codec_name;receipt.frame_count=Number(stream.nb_read_frames);receipt.seconds=Number(stream.duration);
const film=await readFile(movie);receipt.movie={file:"freight.mp4",sha256:hash(film),bytes:film.length};
await writeFile(path.join(output,"camera.json"),JSON.stringify(receipt,null,2)+"\n");
if(!alternate)await verify();else console.log("Commissioning capture",scratch,film.length);
