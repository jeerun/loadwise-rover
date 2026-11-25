// Record matched lossless WebGL frames, then package a compact review sheet.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));
process.chdir(root);
const output="results/factory-studio/surfaces", scratch="build/factory-surface-audit";
const script="operator_ui/static/factory_surface.js", reference="results/endurance-review/hero.jpg";
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const shaSource=async file=>sha((await readFile(file,"utf8")).replaceAll("\r\n","\n"));
const digest=async file=>sha(await readFile(file));
const reportFile=path.join(output,"inspection.json");
const shots=["cargo","floor","station"], canvasIds=["vehicleView","floorMap","handoffMap"];
const maps={factoryHDR:"machine_shop_01_1k.hdr",floorGrain:"concrete_floor_02_diff_1k.jpg",
  floorRelief:"concrete_floor_02_nor_gl_1k.jpg",palletGrain:"plywood_diff_1k.jpg"};

async function check(record) {
  assert.equal(record.schema,"loadwise-webgl-surface-inspection/1");
  assert.equal(await shaSource(script),record.surface_sha256_lf);
  for (const [file,hash] of Object.entries(record.sources_sha256_lf))assert.equal(await shaSource(file),hash);
  for (const [file,hash] of Object.entries(record.optical_assets_sha256))assert.equal(await digest(file),hash);
  assert.equal(record.studio_receipt_sha256,await digest("results/factory-studio/studio.json"));
  assert.equal(await digest(reference),record.reference.sha256);
  assert.equal(await digest(path.join(output,record.comparison.file)),record.comparison.sha256);
  const traces=new Map();
  for (const d of Object.values(record.source_files)){
    const packed=await readFile(d.path);assert.equal(sha(packed),d.sha256);
    const poses=JSON.parse(gunzipSync(packed)), csv=await readFile(path.join(path.dirname(d.path),"trace.csv"),"utf8");
    const [columns,...rows]=csv.trim().split(/\r?\n/), headers=columns.split(",");
    const t=headers.indexOf("time_s"), cmd=headers.includes("command_seq")?headers.indexOf("command_seq"):headers.indexOf("seq");
    assert.ok(t>=0&&cmd>=0);
    traces.set(poses.run_id,{poses:poses.frames,commands:new Map(rows.map(row=>{const v=row.split(",");return [+v[t],+v[cmd]]}))});
  }
  for (const view of shots) {
    const r=record.views[view];
    assert.equal(r.before.run_id,r.after.run_id);assert.equal(r.before.sample_time_s,r.after.sample_time_s);
    assert.equal(r.before.command_seq,r.after.command_seq);
    assert.equal(r.before.renderer,r.after.renderer);assert.notEqual(r.before.sha256,r.after.sha256);
    assert.ok(r.rgb_difference.mean_absolute_255>0);
    const trace=traces.get(r.after.run_id);assert.ok(trace);
    assert.equal(trace.commands.get(r.after.sample_time_s),r.after.command_seq);
    assert.ok(trace.poses.some(f=>Math.abs(f.time_s-r.after.sample_time_s)<1e-8));
  }
}
if(process.argv[2]==="--check"){
  await check(JSON.parse(await readFile(reportFile,"utf8")));
  console.log("PASS recorded browser photos, physical evidence and optical shader identities.");
  process.exit(0);
}
const [python,chrome,html="submission/index.html"]=process.argv.slice(2);
if(!chrome)throw Error("Supply host Python, Chrome or Edge executable, and the current exported HTML.");
await Promise.all([mkdir(scratch,{recursive:true}),mkdir(output,{recursive:true})]);
const original=await readFile(html,"utf8"), signature="function finishFactorySurface(T, scene, renderer, kind) {";
assert.equal(original.split(signature).length,2,"Export the current operator UI first.");
const input=original.replace(signature,signature+'\n  if(location.search==="?baseline")return {decorate(){}};');
const testPage=path.resolve(scratch,"surface-capture.html");await writeFile(testPage,input);
const report={schema:"loadwise-webgl-surface-inspection/1",surface_sha256_lf:await shaSource(script),
  html_sha256:sha(original),sources_sha256_lf:{},optical_assets_sha256:{},
  compared:"Identical measured poses, assets, source camera, viewport and frozen replay time. The baseline disables the optical finish function.",
  reference:{file:reference,sha256:await digest(reference)},views:{},source_files:{},
  timing_scope:"Twenty synchronous repeated redraw and gl.finish calls after one warm-up. Main-thread wall time includes the visible views updated by the operator. It does not measure simulator FPS."};
for(const file of ["factory_surface.js","factory_interior.js","factory_hall.js","endurance_scene.js","factory_map.js"]){
  const p="operator_ui/static/"+file;report.sources_sha256_lf[p]=await shaSource(p);
}
for(const [id,file] of Object.entries(maps)){
  const bytes=Buffer.from(original.match(new RegExp('id="'+id+'">([^<]+)<'))[1],"base64");
  const disk="assets/factory-optics/"+file;assert.equal(sha(bytes),await digest(disk));report.optical_assets_sha256[disk]=sha(bytes);
}
report.studio_receipt_sha256=await digest("results/factory-studio/studio.json");
const images={};
const fixed=(value,digits=3)=>Number(value.toFixed(digits));
function percentile(sorted,q){const at=(sorted.length-1)*q,low=Math.floor(at),high=Math.ceil(at);return sorted[low]+(at-low)*(sorted[high]-sorted[low]);}

// This function runs in a fresh browser document. Decode the captured PNGs
// using Chromium itself so the audit needs no third-party image library.
async function contactSheet(urls){
  const canvas=document.createElement("canvas");canvas.width=1240;canvas.height=1020;
  const cc=canvas.getContext("2d");cc.fillStyle="#151b1e";cc.fillRect(0,0,1240,1020);
  const load=async src=>{const i=new Image();i.src=src;await i.decode();return i;};
  const pixels=image=>{const c=document.createElement("canvas");c.width=image.width;c.height=image.height;
    const ctx=c.getContext("2d",{willReadFrequently:true});ctx.drawImage(image,0,0);return ctx.getImageData(0,0,c.width,c.height);};
  function patch(image){
    const pix=pixels(image), values=[[],[],[]];
    for(let y=Math.floor(.80*pix.height);y<Math.floor(.86*pix.height);y++)
      for(let x=Math.floor(.12*pix.width);x<Math.floor(.20*pix.width);x++)
        for(let k=0;k<3;k++)values[k].push(pix.data[4*(y*pix.width+x)+k]);
    return values.map(v=>{v.sort((a,b)=>a-b);const h=v.length>>1;return v.length%2?v[h]:(v[h]+v[h-1])/2;});
  }
  const medians={reference:patch(await load(urls.reference))}, measurements={};
  const names=["Cargo route","Factory workcell","Receiving conveyor"];
  for(const [index,key] of ["cargo","floor","station"].entries()){
    const pairs=[];
    for(const [j,variant] of ["before","after"].entries()){
      const im=await load(urls[key+"-"+variant]);pairs.push(pixels(im));
      if(key==="cargo")medians[variant]=patch(im);
      const sf=Math.min(598/im.width,290/im.height),x=15+j*620,y=index*338;
      cc.fillStyle="#f4f1e8";cc.font="600 16px sans-serif";cc.fillText(names[index]+"   /   "+variant,x,y+23);
      cc.drawImage(im,x,y+34,im.width*sf,im.height*sf);
    }
    const [a,b]=pairs;
    if(a.width!==b.width||a.height!==b.height)throw Error("Camera dimensions differ.");
    let total=0,changed=0;
    for(let i=0;i<a.data.length;i+=4){let d=0;for(let k=0;k<3;k++)d+=Math.abs(a.data[i+k]-b.data[i+k]);
      total+=d;changed+=Number(d>9);}
    measurements[key]={dimensions:[a.width,a.height],mean_absolute_255:+(total/(3*a.width*a.height)).toFixed(3),
      fraction_mean_delta_above_three:+(changed/(a.width*a.height)).toFixed(4)};
  }
  return {jpeg:canvas.toDataURL("image/jpeg",.91),medians,measurements};
}

await withBrowser(python,chrome,async({cdp,info,exceptions,logs,evaluate})=>{
  await cdp("Log.enable");report.browser=info.product;
  await cdp("Emulation.setDeviceMetricsOverride",{width:1552,height:1024,deviceScaleFactor:1.25,mobile:false});
  await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
  for(const variant of ["before","after"]){
    await cdp("Page.navigate",{url:pathToFileURL(testPage).href+(variant==="before"?"?baseline":"")});
    await until(()=>evaluate("document.body?.dataset.ready==='true'"),"measured recordings");
    await evaluate("window.surfaceErrors=[];const prev=console.error;console.error=(...v)=>{surfaceErrors.push(v.join(' '));prev.apply(console,v)}");
    await evaluate("(async()=>{pairMode='single';select(primary('raised_offset','adaptive','cell-b'));time=2.80;view='follow';stop();await inspect();update()})()");
    for(const [j,key] of shots.entries()){
      const id=canvasIds[j];
      if(key==="floor")await evaluate("if(!$('factoryViewMode').hidden)$('factoryOrbitMode').click()");
      await evaluate(`$('${id}').scrollIntoView({block:'center',behavior:'instant'})`);
      if(key==="floor"){await until(()=>evaluate("!!$('floorMap').dataset.run"),"WebGL floor");await evaluate("$('mapFocus').click()");}
      if(key==="station"){await evaluate("window.factoryHandoffSelect('conveyor');const t=$('handoffTime');t.value='6.8';t.dispatchEvent(new Event('input'));");
        await until(()=>evaluate("!!$('handoffMap').dataset.run"),"WebGL handoff");}
      await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(r))))");
      const proof=await evaluate(`(()=>{const c=$('${id}'),rect=c.getBoundingClientRect(),gl=c.getContext('webgl2'),ext=gl.getExtension('WEBGL_debug_renderer_info');
        const station='${key}'==='station', raw=station?data.handoffs.find(h=>h.run_id===c.dataset.run):run;
        const s=station?raw.samples.find(v=>v[8]===Number(c.dataset.seq)):raw.samples[idx(raw,time)];
        const paint=()=>{if(station)$('handoffCamera').dispatchEvent(new Event('change'));else update();gl.finish()};
        paint();const times=[];for(let i=0;i<20;i++){const start=performance.now();paint();times.push(performance.now()-start)}
        return {clip:{x:rect.x+scrollX,y:rect.y+scrollY,width:rect.width,height:rect.height,scale:1},
          run_id:raw.run_id,source:raw.source,sample_time_s:s[0],command_seq:station?s[8]:s[fields.command],
          renderer:ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),times}
      })()`);
      const {clip,times,source,...state}=proof;assert.ok(state.renderer&&state.run_id&&source);
      const capture=await cdp("Page.captureScreenshot",{format:"png",captureBeyondViewport:true,clip});
      const png=Buffer.from(capture.data,"base64");await writeFile(path.join(scratch,`${variant}-${key}.png`),png);
      images[key+"-"+variant]="data:image/png;base64,"+capture.data;
      times.sort((a,b)=>a-b);
      (report.views[key]??={})[variant]={...state,sha256:sha(png),redraw_ms:{n:times.length,p50:fixed(percentile(times,.5)),p95:fixed(percentile(times,.95))}};
      const pose=path.posix.join(source,"poses.json.gz");
      report.source_files[pose]={path:pose,sha256:await digest(pose)};
    }
    assert.deepEqual(await evaluate("surfaceErrors"),[]);
  }
  assert.deepEqual(exceptions,[]);assert.deepEqual(logs.filter(l=>/shader error|validate_status|shader failed/i.test(l.text)),[]);
  images.reference="data:image/jpeg;base64,"+(await readFile(reference)).toString("base64");
  await cdp("Page.navigate",{url:"about:blank"});
  const artifact=await evaluate(`(${contactSheet.toString()})(${JSON.stringify(images)})`);
  const sheet=Buffer.from(artifact.jpeg.split(",")[1],"base64");
  await writeFile(path.join(output,"comparison.jpg"),sheet);
  report.comparison={file:"comparison.jpg",sha256:sha(sheet),bytes:sheet.length};
  report.foreground_floor={patch_fraction_xy:[.12,.80,.20,.86],median_rgb_255:artifact.medians,
    scope:"Unmarked concrete at each camera's foreground. The Isaac reference viewpoint differs and only illustrates floor exposure."};
  for(const key of shots)report.views[key].rgb_difference=artifact.measurements[key];
});
await check(report);
await writeFile(reportFile,JSON.stringify(report,null,2)+"\n");
console.log("PASS three paired WebGL views, geometry provenance, draw timings and reference exposure.",report.comparison);
