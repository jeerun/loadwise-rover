// Drive the immersive operator controls in a real Chromium process and audit the GPU light probe.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {createServer} from "node:http";
import {once} from "node:events";
import {setTimeout as delay} from "node:timers/promises";
import {until,withBrowser} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));process.chdir(root);
const hash=b=>createHash("sha256").update(b).digest("hex");
const [python,browser,html="submission/index.html",out="results/factory-studio/surfaces/workspace.json"]=process.argv.slice(2);
if(!browser)throw Error("Supply Python, Chrome or Edge, and the exported factory HTML.");
const raw=await readFile(html),page=raw.toString();
const decode=id=>Buffer.from(page.match(new RegExp('id="'+id+'">([^<]+)<'))[1],"base64");
const records=JSON.parse(gunzipSync(decode("recordData")));
const hdr="assets/factory-optics/machine_shop_01_1k.hdr";
assert.equal(hash(decode("factoryHDR")),hash(await readFile(hdr)));
const report={schema:"loadwise-immersive-workspace/1",html_sha256:hash(raw),hdr_sha256:hash(decode("factoryHDR")),
  studio_sha256:records.factory_studio?.receipt_sha256||null,sources_sha256_lf:{}};
for(const file of ["factory_surface.js","endurance_scene.js","factory_interior.js","factory_floor_tools.js","factory_map.js","endurance.js"]){
  report.sources_sha256_lf[file]=hash((await readFile("operator_ui/static/"+file,"utf8")).replaceAll("\r\n","\n"));
}

// Observe the real convolved light texture. A separate tiny GPU pass samples and
// log-encodes its actual values for an unsigned-byte readback on any WebGL2 driver.
function observeGpu(){
  const T=window.THREE, observed={}, contexts={};window.workspaceGraphics=observed;window.workspaceCameras=contexts;
  const fn=T.PMREMGenerator.prototype.fromEquirectangular;
  T.PMREMGenerator.prototype.fromEquirectangular=function(source,...options){
    const target=fn.call(this,source,...options),renderer=this._renderer,key=renderer.domElement.id;
    const gl=renderer.getContext(),identity=gl.getExtension("WEBGL_debug_renderer_info");
    const native=source.image,chan=native.data;let max=0,nAbove=0;
    for(let i=0;i<chan.length;i++)if(i%4!==3){
      const value=source.type===T.HalfFloatType?T.DataUtils.fromHalfFloat(chan[i]):chan[i];max=Math.max(value,max);if(value>1)nAbove++;
    }
    const probe=new T.WebGLRenderTarget(96,64,{depthBuffer:false,stencilBuffer:false,type:T.UnsignedByteType});
    const material=new T.ShaderMaterial({uniforms:{image:{value:target.texture}},
      vertexShader:"varying vec2 xy;void main(){xy=uv;gl_Position=vec4(position.xy,0.,1.);}",
      fragmentShader:"uniform sampler2D image;varying vec2 xy;void main(){gl_FragColor=vec4(log2(1.+max(texture2D(image,xy).rgb,vec3(0.)))/8.,1.);}"});
    const geometry=new T.PlaneGeometry(2,2),stage=new T.Scene(),camera=new T.Camera();
    stage.add(new T.Mesh(geometry,material));const previous=renderer.getRenderTarget();
    const pixels=new Uint8Array(96*64*4);renderer.setRenderTarget(probe);renderer.render(stage,camera);
    renderer.readRenderTargetPixels(probe,0,0,96,64,pixels);renderer.setRenderTarget(previous);
    probe.dispose();material.dispose();geometry.dispose();
    let high=0,peak=0;for(let i=0;i<pixels.length;i++)if(i%4!==3){peak=Math.max(peak,pixels[i]);if(pixels[i]>=33)high++;}
    observed[key]={device:identity?gl.getParameter(identity.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),
      source_size:[native.width,native.height],input_peak:max,input_channels_above_one:nAbove,convolved_size:[target.width,target.height],
      log_byte_peak:peak,convolved_channels_certainly_above_one:high,convolved_sample_channels:96*64*3,
      lighting_used_in_measured_scene:false,gl_error:gl.getError()};
    const draw=renderer.render;renderer.render=function(scene,camera){
      if(scene.environment===target.texture){
        observed[key].lighting_used_in_measured_scene=true;
        contexts[key]={perspective:!!camera.isPerspectiveCamera,up:camera.up.toArray(),position:camera.position.toArray(),
          fov:camera.fov??null,left:camera.left??null,right:camera.right??null,zoom:camera.zoom};
      }
      return draw.call(this,scene,camera);
    };
    return target;
  };
}
const server=createServer((req,res)=>{if(req.url!=="/inspection"){res.writeHead(404);res.end();return;}res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});res.end(raw);});
server.listen(0,"127.0.0.1");await once(server,"listening");
const origin="http://127.0.0.1:"+server.address().port;
try {await withBrowser(python,browser,async({cdp,evaluate,click,info,logs,exceptions})=>{
  report.browser=info.product;await cdp("Log.enable");
  await cdp("Emulation.setDeviceMetricsOverride",{width:1540,height:960,deviceScaleFactor:1,mobile:false});
  await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
  await cdp("Page.navigate",{url:origin+"/inspection"});
  await until(()=>evaluate("document.body?.dataset.ready==='true'"),"measured recordings");
  await evaluate("(async()=>{await assets();("+observeGpu.toString()+")()})()");
  await evaluate("window.immersiveErrors=[];const prev=console.error;console.error=(...args)=>{immersiveErrors.push(args.join(' '));prev.apply(console,args)}");
  await evaluate("$('floor').scrollIntoView({block:'start',behavior:'instant'});if(!$('factoryViewMode').hidden)$('factoryOrbitMode').click()");
  await until(()=>evaluate("!!$('floorMap').dataset.run"),"actual interactive floor");
  await evaluate("window.fsAttempt={};const full=Element.prototype.requestFullscreen; Element.prototype.requestFullscreen=async function(...a){fsAttempt={active:navigator.userActivation.isActive,enabled:document.fullscreenEnabled,focused:document.hasFocus()};try{return await full.apply(this,a)}catch(e){fsAttempt.error=e.name+' '+e.message;throw e}}");
  async function mouse(id){
    const coords=await evaluate(`(async()=>{const element=$('${id}');element.scrollIntoView({block:'center',behavior:'instant'});await new Promise(r=>requestAnimationFrame(r));const r=element.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;if(document.elementFromPoint(x,y)!==element)throw Error("Occluded control "+element.id+" by "+document.elementFromPoint(x,y)?.outerHTML.slice(0,110));return {x,y}})()`);
    for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...coords,button:"left",clickCount:1});
  }
  await mouse("mapExpand");
  await until(()=>evaluate("$('mapExpand').getAttribute('aria-expanded')==='true'"),"fullscreen request settled");
  const defaultNative=await evaluate("!!document.fullscreenElement");
  if(!defaultNative && await evaluate("!!fsAttempt.error")){
    console.log("Default local fullscreen:",await evaluate("fsAttempt"));
    assert.equal(await evaluate("$('mapExpand').getAttribute('aria-expanded')"),"true");
    await mouse("mapExpand");
    await cdp("Browser.setPermission",{permission:{name:"fullscreen",allowWithoutGesture:true},setting:"granted",origin});
    await mouse("mapExpand");
  }
  await until(()=>evaluate("document.fullscreenElement===$('floor')&&$('mapExpand').getAttribute('aria-expanded')==='true'"),"native Fullscreen API entry",5000);
  for(const type of ["rawKeyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:"Escape",code:"Escape",windowsVirtualKeyCode:27,nativeVirtualKeyCode:27});
  console.log("After Escape:",await evaluate("({target:document.fullscreenElement?.id,focus:document.activeElement?.id,request:fsAttempt,expanded:$('mapExpand').getAttribute('aria-expanded')})"));
  await until(()=>evaluate("!document.fullscreenElement&&document.activeElement===$('mapExpand')&&$('mapExpand').getAttribute('aria-expanded')==='false'"),"Escape and restored focus",4500);
  report.fullscreen={native_element:"floor",button_exit_under_default_policy:!defaultNative,escape_exit:true,restored_focus:"mapExpand",
    permission:defaultNative?"Default Chrome policy":"Fullscreen granted only to this disposable loopback test origin after the default fallback was verified"};

  const orbit=async()=>{
    await evaluate("if(!$('factoryViewMode').hidden)$('factoryOrbitMode').click();$('floorMap').scrollIntoView({block:'center',behavior:'instant'})");
    await until(()=>evaluate("floorVisible&&!!floorScene&&!!$('floorMap').clientHeight"),"visible interactive map",7500);
  };
  await evaluate("$('floorMap').scrollIntoView({block:'center',behavior:'instant'})");
  await until(()=>evaluate("floorVisible && !!floorScene"),"visible measured map after leaving fullscreen");
  await evaluate("select(primary('raised_offset','adaptive','cell-b'),true);$('mapHome').click();update()");
  await orbit();
  await click("mapReplay");await until(()=>evaluate("playing && time>.10"),"moving map replay");
  await click("mapReplay");assert.equal(await evaluate("playing"),false);
  await evaluate("const slider=$('mapClock');slider.value='2.8';slider.dispatchEvent(new Event('input'))");
  const readSample=async()=>{
    await until(()=>evaluate("floorVisible && $('floorMap').dataset.run===run.run_id && +$('floorMap').dataset.frame===idx(run,time)"),"displayed sample on the visible map",5000);
    return evaluate("({run:run.run_id,frame:Number($('floorMap').dataset.frame),time:Number($('mapClock').value),proof:JSON.parse($('proof').textContent),stamp:$('floorClockTime').textContent})");
  };
  const verifySource=async sample=>{
    const r=records.runs.find(x=>x.run_id===sample.run),csv=(await readFile(r.source+"/trace.csv","utf8")).trim().split(/\r?\n/);
    const headers=csv.shift().split(","),rows=csv.map(row=>row.split(","));
    const read=(row,name)=>row[headers.indexOf(name)];
    const record=rows.find(row=>Math.abs(+read(row,"time_s")-sample.time)<1e-9);
    assert.ok(record);assert.equal(+read(record,"command_seq"),sample.proof.applied_command);
    const poses=JSON.parse(gunzipSync(await readFile(r.source+"/poses.json.gz")));
    assert.equal(poses.run_id,sample.run);
    const sourceIndex=poses.frames.findIndex(f=>Math.abs(f.time_s-sample.time)<1e-8);
    assert.ok(sourceIndex>=0);const sourceFrame=poses.frames[sourceIndex],rendered=r.poses[sample.frame];
    assert.ok(Math.abs(rendered[0]-sourceFrame.time_s)<1e-8);
    sourceFrame.poses.forEach((p,i)=>p.forEach((v,k)=>assert.ok(Math.abs(v-rendered[1][i][k])<1e-7)));
    return {run_id:sample.run,render_index:sample.frame,source_frame_index:sourceIndex,time_s:sample.time,command_seq:sample.proof.applied_command,reason:read(record,"reason")};
  };
  const scrub=await readSample();assert.equal(scrub.time,2.8);report.scrub=await verifySource(scrub);
  await click("floorTurn");const turn=await readSample();report.turn=await verifySource(turn);
  const tr=records.runs.find(r=>r.run_id===turn.run),at=n=>records.fields.indexOf(n);
  const recorded=tr.samples.filter(s=>s[at("reason")]==="TURN" && Number.isFinite(s[at("approved")]));
  const largest=Math.max(...recorded.map(s=>s[at("requested")]-s[at("approved")]));
  assert.equal(recorded.find(s=>s[at("requested")]-s[at("approved")]===largest)[0],turn.time);
  assert.equal(report.turn.reason,"TURN");
  await evaluate("document.querySelector('[data-view=detail]').click();$('vehicleView').scrollIntoView({block:'center',behavior:'instant'})");
  await until(()=>evaluate("!!workspaceGraphics.vehicleView?.lighting_used_in_measured_scene && view==='detail'"),"rendered vehicle detail");
  report.detail=await evaluate("workspaceCameras.vehicleView");
  await evaluate("$('floorMap').scrollIntoView({block:'center',behavior:'instant'});$('mapCell').click();update()");
  await until(()=>evaluate("$('mapCell').getAttribute('aria-pressed')==='true' && !!workspaceCameras.floorMap?.perspective"),"perspective machining cell");
  const line=await readSample();report.line={...await verifySource(line),camera:await evaluate("workspaceCameras.floorMap")};
  assert.equal(report.line.run_id,records.handoffs.find(h=>h.key==="conveyor").arrival);
  assert.equal(report.line.time_s,records.runs.find(x=>x.run_id===report.line.run_id).delivery_s);
  await click("mapAisle");report.aisle=await evaluate("workspaceCameras.floorMap");
  assert.ok(report.aisle.perspective&&Math.abs(report.aisle.fov-report.line.camera.fov)>2);
  await click("scoutPin");await click("mapFocus");await click("floorEnd");
  assert.equal(await evaluate("$('floorScale').hidden && workspaceCameras.floorMap.perspective"),true);
  await click("mapPlan");
  const scout=await evaluate("({run:$('floorMap').dataset.run,index:Number($('floorMap').dataset.frame),time:Number($('mapClock').value),label:$('mapReadout').textContent,scale:$('floorScale').textContent,px:$('floorScale').getBoundingClientRect().width,width:$('floorMap').clientWidth,camera:workspaceCameras.floorMap})");
  const poses=JSON.parse(gunzipSync(await readFile(scout.run+"/poses.json.gz"))).frames;
  const last=poses.at(-1);assert.equal(scout.index,poses.length-1);assert.equal(scout.time,last.time_s);
  assert.ok(scout.label.includes(last.poses[0][0].toFixed(3)));const metres=Number.parseFloat(scout.scale);
  const expected=metres*scout.width*scout.camera.zoom/(scout.camera.right-scout.camera.left);
  assert.ok(Math.abs(scout.px-expected)<2);report.scout={run:scout.run,index:scout.index,time_s:scout.time,
    axle_x_m:last.poses[0][0],scale_m:metres,projected_css_px:expected,bar_css_px:scout.px};
  await evaluate("window.factoryHandoffSelect('conveyor',true);$('handoffMap').scrollIntoView({block:'center',behavior:'instant'})");
  await until(()=>evaluate("!!workspaceGraphics.handoffMap?.lighting_used_in_measured_scene"),"station renderer");
  report.lighting=await evaluate("workspaceGraphics");
  for(const k of ["vehicleView","floorMap","handoffMap"]){
    const gpu=report.lighting[k];assert.ok(gpu.lighting_used_in_measured_scene&&gpu.input_peak>1&&gpu.convolved_channels_certainly_above_one>0);
    assert.equal(gpu.gl_error,0);
  }
  assert.deepEqual(await evaluate("immersiveErrors"),[]);assert.deepEqual(exceptions,[]);
  assert.deepEqual(logs.filter(l=>/Shader Error|GL_INVALID|validate_status/i.test(l.text)),[]);
});}finally{server.close();}
await mkdir(path.dirname(out),{recursive:true});await writeFile(out,JSON.stringify(report,null,2)+"\n");
console.log("PASS native fullscreen, timeline, physical scale, true perspective, and HDR GPU readback.",out);
