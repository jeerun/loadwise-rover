// Record the offline Shipping F desk at exact Gazebo samples and native QNX replies.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {copyFile,mkdir,mkdtemp,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));
const page="submission/Shipping-F.html",base="results/endurance-v2/shipping-door";
const destination=path.join(root,"results/endurance-review/shipping-door/tour");
const fps=25,width=1280,height=800,viewportHeight=754;
const chapters=[
  {id:"factory",trial:"nominal",place:"site",tick:1,count:52,caption:"Factory A–F   /   A 30 kg load travels from Outbound E to Shipping F."},
  {id:"open",trial:"nominal",place:"gate",tick:217,count:102,caption:"Normal passage   /   QNX holds traction while the door rises and its locking pin engages."},
  {id:"cross",trial:"nominal",place:"gate",tick:421,count:84,caption:"Crossing   /   The 0.84 m cargo top passes below the locked door."},
  {id:"jam",trial:"jammed",place:"gate",tick:213,count:86,caption:"Mechanical jam   /   The door stalls. QNX holds the carrier at the waiting line."},
  {id:"reopen",trial:"obstruction",place:"gate",tick:575,count:85,caption:"Curtain interrupted   /   During closing, the test bar enters the opening. QNX reverses the door."},
  {id:"close",trial:"obstruction",place:"gate",tick:853,count:60,caption:"Curtain clears   /   The test bar withdraws. The door completes its closing cycle."}
];
const sha=v=>createHash("sha256").update(v).digest("hex");
const hash=async f=>sha(await readFile(f)),json=async f=>JSON.parse(await readFile(f));
const posix=s=>path.join(root,s),sourceFile=fileURLToPath(import.meta.url);
const count=chapters.reduce((n,ch)=>n+ch.count,0);
const run=(bin,args,cwd)=>execFileSync(bin,args,{cwd,encoding:"utf8",windowsHide:true,maxBuffer:12*1024*1024});
async function inputs(){
  const datasets={};
  for(const k of ["nominal","jammed","obstruction"]){
    const dir=posix(base+"/"+k),j=JSON.parse(gunzipSync(await readFile(path.join(dir,"poses.json.gz"))));
    const wire=JSON.parse(gunzipSync(await readFile(path.join(dir,"wire.json.gz"))));
    const proof=await json(path.join(dir,"native.json"));
    assert.equal(j.run_id,proof.run_id);assert.equal(proof.mode,"QNX");assert.equal(proof.guest_identity.release,"8.0.0");
    assert.equal(proof.verified_elf_sha256,proof.build.elf_sha256);assert.equal(wire.length,j.frames.length);
    const files={};for(const n of ["world.sdf","poses.json.gz","wire.json.gz","native.json"])files[n]=await hash(path.join(dir,n));
    datasets[k]={poses:j,wire,byTick:new Map(j.frames.map((f,i)=>[f.tick,i])),identity:{run_id:j.run_id,source:base+"/"+k,files}};
  }
  return datasets;
}
function rowFor(ch,j,data){
  const tick=ch.tick+2*j,rawIndex=data.byTick.get(tick),frame=data.poses.frames[rawIndex];
  assert.ok(frame);const command=data.wire[rawIndex].command,q=command.split(/\s+/);
  assert.equal(q[0],"LWDOOR1");assert.equal(q[2],data.poses.run_id);assert.equal(+q[3],tick);
  return {row:{chapter:ch.id,run_id:data.poses.run_id,tick,time_s:frame.time_s,phase:q[7],approved_mps:+q[4],
    pose_sha256:sha(JSON.stringify(frame.poses)),command_sha256:sha(command)},frame,rawIndex};
}
async function validate(folder,data){
  const r=await json(path.join(folder,"receipt.json"));assert.equal(r.schema,"loadwise-shipping-f-tour/1");
  assert.deepEqual(r.page,{file:page,sha256:await hash(posix(page))});assert.deepEqual(r.chapters,chapters);
  assert.equal(r.producer_sha256_lf,sha((await readFile(sourceFile,"utf8")).replaceAll("\r\n","\n")));
  assert.deepEqual(r.dimensions,[width,height]);assert.equal(r.frames,count);assert.equal(r.fps,fps);assert.equal(r.duration_s,count/fps);
  assert.equal(r.audio_streams,0);assert.equal(r.samples.length,count);assert.equal(r.decoded_frames,count);
  assert.equal(r.codec,"h264");assert.equal(r.pixel_format,"yuv420p");assert.match(r.renderer,/./);
  assert.deepEqual(r.sources,Object.fromEntries(Object.entries(data).map(([k,v])=>[k,v.identity])));
  assert.deepEqual(r.files,{"dispatch.mp4":await hash(path.join(folder,"dispatch.mp4")),"contact-sheet.jpg":await hash(path.join(folder,"contact-sheet.jpg"))});
  assert.equal(r.bytes,(await readFile(path.join(folder,"dispatch.mp4"))).length);assert.ok(r.bytes<10000000);
  const decoded=[];let i=0;
  for(const ch of chapters){const shots=new Set(),phase=new Set();
    for(let j=0;j<ch.count;j++,i++){const wanted=rowFor(ch,j,data[ch.trial]).row,s=r.samples[i];
      const {frame,screenshot_sha256,decoded_yuv_sha256,...observed}=s;
      assert.equal(frame,i);assert.deepEqual(observed,wanted);assert.match(screenshot_sha256,/^[a-f0-9]{64}$/);
      assert.match(decoded_yuv_sha256,/^[a-f0-9]{64}$/);shots.add(screenshot_sha256);phase.add(s.phase);decoded.push(decoded_yuv_sha256);}
    assert.ok(shots.size>ch.count*.96);
    if(ch.id==="cross")assert.ok(phase.has("CROSS"));if(ch.id==="jam")assert.ok(phase.has("JAM_HOLD"));
    if(ch.id==="reopen")assert.ok(phase.has("REOPEN")&&phase.has("CURTAIN_HOLD"));
    if(ch.id==="close")assert.ok(phase.has("SECURED"));
  }
  assert.equal(r.decoded_sequence_sha256,sha(decoded.join("\n")));return r;
}
function decodedHashes(ffmpeg,movie,cwd){
  const listing=run(ffmpeg,["-v","error","-i",movie,"-map","0:v:0","-pix_fmt","yuv420p","-f","framehash","-hash","sha256","-"],cwd);
  const rows=listing.trim().split(/\r?\n/).filter(s=>!s.startsWith("#")).map(s=>s.split(",").at(-1).trim());
  assert.equal(rows.length,count);assert.ok(rows.every(h=>/^[0-9a-f]{64}$/.test(h)));return rows;
}
async function record(data,python,chrome,ffmpeg,font){
  const stage=await mkdtemp(posix("build/shipping-f-tour-")),ff=path.resolve(ffmpeg);
  const probe=path.join(path.dirname(ff),"ffprobe"+path.extname(ff)),pageSha=await hash(posix(page));
  const rows=[];let browser,renderer;
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
    browser=info.product;await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await cdp("Emulation.setDeviceMetricsOverride",{width,height:viewportHeight,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:pathToFileURL(posix(page)).href});
    await until(()=>evaluate("document.body?.dataset.ready==='yes' && shippingDoorInspection().texturesReady"),"operator desk with original assets");
    renderer=await evaluate("(()=>{const g=floor3d.getContext('webgl2'),ext=g.getExtension('WEBGL_debug_renderer_info');return g.getParameter(ext?ext.UNMASKED_RENDERER_WEBGL:g.RENDERER);})()");
    for(const ch of chapters){
      await evaluate("document.querySelector('[data-case="+ch.trial+"]').click();document.querySelector('[data-place="+ch.place+"]').click()");
      for(let j=0;j<ch.count;j++){const {row,rawIndex,frame}=rowFor(ch,j,data[ch.trial]);
        const state=await evaluate("(()=>{const slider=document.getElementById('time');slider.value="+rawIndex+";slider.dispatchEvent(new Event('input'));return shippingDoorInspection();})()");
        assert.equal(state.run_id,row.run_id);assert.equal(state.tick,row.tick);assert.equal(state.time_s,row.time_s);
        assert.equal(state.place,ch.place);assert.equal(state.mode,"orbit");assert.equal(state.phase,row.phase);assert.equal(state.scope,"QNX");
        assert.deepEqual(state.binds,frame.poses);
        const capture=await cdp("Page.captureScreenshot",{format:"jpeg",quality:92,fromSurface:true});
        const bytes=Buffer.from(capture.data,"base64"),idx=rows.length;
        await writeFile(path.join(stage,String(idx).padStart(4,"0")+".jpg"),bytes);
        rows.push({frame:idx,...row,screenshot_sha256:sha(bytes)});
      }
      console.log("Captured",ch.id,rows.length,"/",count);
    }
    assert.deepEqual(exceptions,[]);
  });
  await copyFile(font,path.join(stage,"caption.ttf"));
  let filter="scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p,pad="+width+":"+height+":0:0:color=0x172d29",cursor=0;
  const middle=[];
  for(const ch of chapters){const name=ch.id+".txt";await writeFile(path.join(stage,name),ch.caption);
    filter+=",drawtext=fontfile=caption.ttf:textfile="+name+":fontsize=20:fontcolor=0xf5efe0:x=21:y="+(viewportHeight+9)+":enable='between(n,"+cursor+","+(cursor+ch.count-1)+")'";
    middle.push(cursor+Math.floor(ch.count*.67));cursor+=ch.count;}
  const movie=path.join(stage,"dispatch.mp4");
  run(ff,["-hide_banner","-v","error","-y","-framerate",String(fps),"-i","%04d.jpg","-vf",filter,
    "-an","-c:v","libx264","-preset","medium","-crf","19","-maxrate","3M","-bufsize","5M","-pix_fmt","yuv420p",
    "-color_range","tv","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-movflags","+faststart","dispatch.mp4"],stage);
  const meta=JSON.parse(run(probe,["-v","error","-count_frames","-show_streams","-show_format","-of","json",movie],stage));
  assert.equal(meta.streams.length,1);const v=meta.streams[0];
  assert.equal(+v.nb_read_frames,count);assert.equal(v.codec_name,"h264");assert.equal(v.avg_frame_rate,"25/1");
  assert.equal(v.width,width);assert.equal(v.height,height);assert.ok(Math.abs(+meta.format.duration-count/fps)<.00001);
  const decoded=decodedHashes(ff,movie,stage);rows.forEach((r,i)=>r.decoded_yuv_sha256=decoded[i]);
  run(ff,["-hide_banner","-v","error","-y","-i",movie,"-vf","select='"+middle.map(i=>"eq(n,"+i+")").join("+")+"',scale=512:320,tile=2x3",
    "-frames:v","1","-q:v","2","contact-sheet.jpg"],stage);
  assert.equal(pageSha,await hash(posix(page)));
  const receipt={schema:"loadwise-shipping-f-tour/1",page:{file:page,sha256:pageSha},browser,renderer,
    producer_sha256_lf:sha((await readFile(sourceFile,"utf8")).replaceAll("\r\n","\n")),ffmpeg:run(ff,["-version"],stage).split(/\r?\n/)[0],
    dimensions:[width,height],fps,frames:count,duration_s:count/fps,bytes:+meta.format.size,audio_streams:0,codec:v.codec_name,pixel_format:v.pix_fmt,
    decoded_frames:decoded.length,decoded_sequence_sha256:sha(decoded.join("\n")),chapters,
    sources:Object.fromEntries(Object.entries(data).map(([k,v])=>[k,v.identity])),files:{"dispatch.mp4":await hash(movie),"contact-sheet.jpg":await hash(path.join(stage,"contact-sheet.jpg"))},samples:rows};
  await writeFile(path.join(stage,"receipt.json"),JSON.stringify(receipt,null,2)+"\n");await validate(stage,data);
  await mkdir(destination,{recursive:true});for(const name of ["dispatch.mp4","contact-sheet.jpg","receipt.json"])await copyFile(path.join(stage,name),path.join(destination,name));
}
const args=process.argv.slice(2),data=await inputs();
if(args[0]!=="--check"){
  if(args.length<3||args.length>4)throw Error("Usage: node operator_ui/capture_shipping_tour.mjs <python> <chrome> <ffmpeg> [font] or --check [ffmpeg]");
  const font=args[3]||(process.platform==="win32"?path.join(process.env.SystemRoot||"C:/Windows","Fonts/segoeui.ttf"):"/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf");
  await record(data,args[0],args[1],args[2],font);
}
const receipt=await validate(destination,data);
if(args[0]==="--check"&&args[1]){
  const decoded=decodedHashes(path.resolve(args[1]),"dispatch.mp4",destination);
  assert.deepEqual(decoded,receipt.samples.map(r=>r.decoded_yuv_sha256));
}
console.log("PASS Shipping F |",receipt.frames,"frames |",receipt.duration_s,"s |",receipt.bytes,"bytes |",receipt.files["dispatch.mp4"]);
