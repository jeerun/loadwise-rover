// Verify the actual lit carrier pixels in the registered practice cameras.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {resolve,join} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const [python,browser,target,output]=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex");
const root=resolve("results/endurance-review/factory-square/practice-visibility");
const app=resolve("submission/Fleet-Orders.html");
const before=python==="--before";
const [runtime,chrome,entry,folder]=before?process.argv.slice(3,7):[python,browser,target,output];
const hosted=/^https?:/.test(entry||"");
const url=hosted?entry:pathToFileURL(resolve(entry||app)).href;
const publicOrigin='https://loadwise-factory-drive.biggersole5.chatgpt.site';
const publicEntry=publicOrigin+'/submission/Fleet-Orders.html';
const edition=before?'before':!hosted?'offline':url===publicEntry?'online':'stage';
if(edition==='stage'&&!folder)throw Error('A staged run needs a separate output directory');
const dir=folder?resolve(folder):join(root,edition);
if(edition==='stage'&&[root,join(root,'before'),join(root,'offline'),join(root,'online')].includes(dir))throw Error('Staging cannot overwrite signed evidence');
const archivedDigest="a0390c0fa53eb1461cc101c0c70df29e21cb4479a2f257f4fd8b2e2c054bd8b2";
const archivedRevision="34fd60ef9222083042083a3f74f714a272da8637";
const pageHash=before?archivedDigest:sha(await readFile(app));
const poses=["departure","gate","shipping","reverse","dispatch","restart"];
const cameras=["start","gate","dock","gate","start","start"];
const qnx=JSON.parse(await readFile("results/endurance-v2/square-dispatch/report.json"));
const dimensions={desktop:[1440,900,1],phone:[390,844,2]};
const mountOffsets={'onboard-front':[.5308,.016,.152],'onboard-rear':[-.527,0,.160]};

function checkMount(sample,mode){
  assert.ok(sample.unstable_pixels<32&&sample.outside_mesh_pixels<32,'stable mounted-camera shutter');
  assert.equal(sample.pose.camera,mode);assert.equal(sample.follow.mode,mode);assert.equal(sample.follow.link,'base');
  const m=sample.camera.base_world,offset=mountOffsets[mode],radians=4.5*Math.PI/180;
  const axis=[(mode==='onboard-front'?1:-1)*Math.cos(radians),0,-Math.sin(radians)];
  function world(v,point){return [0,1,2].map(i=>m[i]*v[0]+m[i+4]*v[1]+m[i+8]*v[2]+(point?m[i+12]:0));}
  function near(a,b,tol=.0001){assert.equal(a.length,b.length);assert.ok(Math.hypot(...a.map((v,i)=>v-b[i]))<tol,JSON.stringify([a,b]));}
  near(sample.follow.mount_local_m,offset);near(sample.follow.optical_axis_local,axis);
  near(sample.camera.eye,world(offset,true));near(sample.camera.axis,world(axis,false));
  near(sample.follow.eye_m,sample.camera.eye);near(sample.follow.forward_world,sample.camera.axis);
  assert.ok(sample.camera.vertical_fov_deg>=62-1e-6&&sample.camera.vertical_fov_deg<=99.001);
  const hfov=2*Math.atan(Math.tan(sample.camera.vertical_fov_deg*Math.PI/360)*sample.width/sample.height)*180/Math.PI;
  assert.ok(hfov>=55-.1||sample.camera.vertical_fov_deg>=98.99);
  assert.ok(sample.central_body_pixels<sample.width*sample.height*.01,'front or rear camera obstructed by body');
  assert.ok(sample.scene_color_bins>18,'missing scene detail in onboard image');
}

function checkFollow(sample) {
  assert.ok(sample.unstable_pixels<32&&sample.outside_mesh_pixels<32,'stable follow-camera shutter');
  assert.equal(sample.pose.camera,"follow");assert.equal(sample.follow.mode,"follow");
  assert.equal(sample.visible_links,9);assert.ok(sample.body_pixels>sample.width*sample.height*.004);
  assert.ok(sample.unobstructed_samples>45);
  for(const p of [sample.follow.subject_uv,sample.follow.road_uv])assert.ok(p.every(n=>n>0&&n<1));
}

function instrument() {
  // Observe the finished, composited framebuffer. A diagnostic shutter disables only
  // the color writes of solid car parts: the floor, cast shadows, decals, ring,
  // contact planes and calibrated depth all keep rendering normally.
  const ctx=HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext=function(kind,...args){
    const result=ctx.call(this,kind,...args);
    if(!result||this.id!=="world"||!kind.startsWith("webgl")||window.practiceShutter||!window.THREE)return result;
    const T=THREE, proto=T.Scene.prototype, savedBefore=proto.onBeforeRender,savedAfter=proto.onAfterRender;
    let plate=null,plateCamera=null,actor=null,group=null,camera=null,renderer=null,busy=false,photo=false;
    function shutter(checkOcclusion=false){
      if(!group||!actor||!camera||!renderer||(photo&&!plate))throw Error("No composited driving frame");
      const solid=[];
      const links=group.children.slice(0,9);
      for(const link of links)link.traverse(o=>{
        if(!o.isMesh||o.geometry.type==="PlaneGeometry")return;
        if((Array.isArray(o.material)?o.material:[o.material]).some(m=>!m.transparent&&m.colorWrite))solid.push(o);
      });
      const gl=renderer.getContext(),canvas=renderer.domElement;
      const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
      const crop=renderer.getViewport(new T.Vector4()),scissor=renderer.getScissor(new T.Vector4()),clear=new T.Color();
      const color=renderer.getClearColor(clear).clone(),alpha=renderer.getClearAlpha(),auto=renderer.autoClear,oldScissor=renderer.getScissorTest();
      const shot=window.__practiceLastViewport, panel=document.getElementById("pilot");
      const dpi=renderer.getPixelRatio(),screen=canvas.getBoundingClientRect();
      const rgb=()=>{const pixels=new Uint8Array(w*h*4);gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);return pixels;};
      function draw(){renderer.clear(true,true,true);if(photo)renderer.render(plate,plateCamera);renderer.render(actor,camera);}
      function projectedBounds(){
        const box=new T.Box3(),v=new T.Vector3();for(const o of solid)box.expandByObject(o);
        let x0=w,y0=h,x1=0,y1=0;
        for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
          v.set(x,y,z).applyMatrix4(camera.matrixWorldInverse);
          if(v.z>=-camera.near)return [0,0,w,h]; // The onboard eye is on the body envelope.
          v.applyMatrix4(camera.projectionMatrix);
          const px=(shot[0]+(v.x+1)*.5*shot[2])*dpi,py=(shot[1]+(v.y+1)*.5*shot[3])*dpi;
          x0=Math.min(x0,px);x1=Math.max(x1,px);y0=Math.min(y0,py);y1=Math.max(y1,py);
        }
        return [Math.floor(x0)-2,Math.floor(y0)-2,Math.ceil(x1)+2,Math.ceil(y1)+2];
      }
      function measure(){
        const envelope=projectedBounds();
        draw();const visible=rgb();
        const sceneColors=new Set();for(let y=0;y<h;y+=12)for(let x=0;x<w;x+=12){const i=(y*w+x)*4;
          sceneColors.add((visible[i]>>4)*256+(visible[i+1]>>4)*16+(visible[i+2]>>4));}
        // Restrict the color mask to the individual meshes even when the main factory scene shares their materials.
        const originals=solid.map(o=>[o,o.onBeforeRender,o.onAfterRender]);
        for(const [o,prev,next] of originals){
          o.onBeforeRender=function(...args){prev.apply(this,args);const m=args[4];if(!m.transparent)m.colorWrite=false;};
          o.onAfterRender=function(...args){const m=args[4];if(!m.transparent)m.colorWrite=true;next.apply(this,args);};
        }
        let hidden;
        try{draw();hidden=rgb();}finally{for(const [o,prev,next] of originals){o.onBeforeRender=prev;o.onAfterRender=next;}}
        draw();const restored=rgb(); // Same pose and camera, including the GPU's first lighting/shader warm-up.
        let count=0,central=0,unstable=0,outside=0,visibleSamples=0,xmin=w,ymin=h,xmax=-1,ymax=-1;
        for(let y=0;y<h;y++)for(let x=0;x<w;x++){
          const i=(y*w+x)*4;
          if(Math.max(Math.abs(visible[i]-restored[i]),Math.abs(visible[i+1]-restored[i+1]),Math.abs(visible[i+2]-restored[i+2]))>1){unstable++;continue;}
          if(Math.max(Math.abs(visible[i]-hidden[i]),Math.abs(visible[i+1]-hidden[i+1]),Math.abs(visible[i+2]-hidden[i+2]))<12)continue;
          if(x<envelope[0]||y<envelope[1]||x>envelope[2]||y>envelope[3]){outside++;continue;}
          count++;xmin=Math.min(xmin,x);xmax=Math.max(xmax,x);ymin=Math.min(ymin,y);ymax=Math.max(ymax,y);
          if(x>w*.3&&x<w*.7&&y>h*.3&&y<h*.7)central++;
          if((x&7)===0&&(y&7)===0&&document.elementFromPoint(screen.left+(x+.5)/w*screen.width,screen.top+(h-y-.5)/h*screen.height)===canvas)visibleSamples++;
        }
        return {body_pixels:count,unstable_pixels:unstable,outside_mesh_pixels:outside,central_body_pixels:central,scene_color_bins:sceneColors.size,unobstructed_samples:visibleSamples,bbox:count?[xmin,h-ymax-1,xmax,h-ymin-1]:null};
      }
      const depth=photo?plate.children[0].material:null,oldDepth=depth?.depthWrite;
      const position=group.position.clone();
      let normal,occlusion;
      busy=true;
      try{
        renderer.autoClear=false;renderer.setScissorTest(false);renderer.setClearColor(0x17211f,1);
        renderer.setViewport(...shot);
        // A slow first shader compilation must not turn a whole-viewport transition into measured car pixels.
        for(let pass=0;pass<3;pass++){
          normal=measure();normal.redraw_attempts=pass+1;
          if(normal.unstable_pixels<32&&normal.outside_mesh_pixels<32)break;
        }
        if(checkOcclusion){
          // A diagnostic below-floor pose establishes that real plate depth still rejects car fragments.
          // This fixture is restored before returning. It is not an operating pose or a route outcome.
          group.position.z-=1.1;group.updateWorldMatrix(true,true);
          const occluded=measure();depth.depthWrite=false;
          const exposed=measure();occlusion={buried_body_pixels:occluded.body_pixels,without_floor_depth:exposed.body_pixels};
        }
      }finally{
        if(depth)depth.depthWrite=oldDepth;group.position.copy(position);group.updateWorldMatrix(true,true);draw();
        renderer.autoClear=auto;renderer.setClearColor(color,alpha);renderer.setViewport(crop);renderer.setScissor(scissor);renderer.setScissorTest(oldScissor);busy=false;
      }
      const gpu=gl.getExtension("WEBGL_debug_renderer_info");
      return {...normal,...(occlusion?{occlusion}:{}),visible_links:links.filter(o=>o.visible).length,link_count:links.length,
        width:w,height:h,dpr:dpi,gpu:gpu?gl.getParameter(gpu.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),
        depth_writes:oldDepth,pose:{...panel.dataset},follow:window.squareDriveView?.(),camera:{eye:camera.getWorldPosition(new T.Vector3()).toArray(),
          axis:camera.getWorldDirection(new T.Vector3()).toArray(),vertical_fov_deg:camera.fov,base_world:links[0].matrixWorld.toArray()}};
    }
    window.practiceShutter=shutter;
    proto.onBeforeRender=function(r,s,c,...rest){
      if(!busy&&this.children.some(o=>o.material?.uniforms?.depthMM)){plate=this;plateCamera=c;}
      return savedBefore.call(this,r,s,c,...rest);
    };
    proto.onAfterRender=function(r,s,c,...rest){
      if(!busy){const machine=this.children.find(o=>o.visible&&(o.name==="Practice carrier"||o.name==="Photographic practice / live articulated carrier"||
          o.children[0]?.name==="rover/base"&&o.children[8]?.name?.startsWith("rover/")));
        if(machine){actor=this;group=machine;camera=c;renderer=r;photo=machine.name==="Photographic practice / live articulated carrier";
          window.__practiceLastViewport=r.getViewport(new T.Vector4()).toArray();}
      }
      return savedAfter.call(this,r,s,c,...rest);
    };
    return result;
  };
}

async function verify(record,expected,edition){
  const negative=edition==='before';
  assert.equal(record.schema,"loadwise-aisle-body-visibility/1");assert.equal(record.page_sha256,expected);
  if(edition==='online')assert.equal(record.source,publicEntry,'Live public source must match the judge site');
  if(edition==='offline')assert.equal(record.source,'submission/Fleet-Orders.html','Offline source identity');
  if(negative)assert.equal(record.source,archivedRevision+':submission/Fleet-Orders.html','Original revision and page identity');
  if(edition==='online'||edition==='stage'){
    for(const [key,id] of [['entry','Fleet-Orders.html'],['shortcut','Factory-Square.html']]){
      const served=record.network[key];assert.equal(served.file,'submission/'+id);
      assert.equal(served.application_html_sha256,served.manifest_file);
      assert.equal(served.manifest_fleet,expected);
      const finalURL=new URL(served.actual_path);assert.equal(finalURL.origin,new URL(record.source).origin);
      assert.ok(['/submission/'+id,'/submission/'+id.slice(0,-5)].includes(finalURL.pathname));
      if(key==='entry')assert.equal(served.declared_app_sha256||served.application_html_sha256,expected);
    }
  }
  for(const [name,[width,height,dpr]] of Object.entries(dimensions)){
    const view=record.views[name];assert.deepEqual(view.viewport,[width,height,dpr]);
    for(const [i,id] of poses.entries()){
      const sample=view.frames[id],p=sample.pose;
      assert.equal(p.camera,cameras[i],id);assert.equal(p.sceneDepth,"true");assert.equal(sample.depth_writes,true);
      assert.equal(sample.link_count,9);
      assert.ok(sample.unstable_pixels<32&&sample.outside_mesh_pixels<32,'stable matched shutter at '+id);
      if(negative){assert.equal(sample.visible_links,0);assert.equal(sample.body_pixels,0);}
      else{
        assert.equal(sample.visible_links,9);
        assert.ok(sample.body_pixels>sample.width*sample.height*.012,id+" car covers a readable area");
        assert.ok(sample.unobstructed_samples>120,id+" opaque car pixels visible outside controls");
        assert.ok(sample.bbox[2]-sample.bbox[0]>sample.width*.16,id+" body spans the camera");
      }
      if(id==="gate"||id==="reverse")assert.ok(+p.x>41.75 && +p.x<43.85);
      if(id==="shipping"||id==="dispatch"){
        assert.equal(p.mission,"docked");assert.ok(Math.abs(+p.x-(id==="shipping"?46.3:39.6))<.09);
        const source=qnx.cases.find(c=>c.case===p.route);
        assert.equal(source.seq,+p.routeSeq);assert.equal(source.decision,"ADMIT");assert.equal(p.routeRun,qnx.run_id);
      }
    }
    if(!negative){const control=view.frames.gate.occlusion;assert.ok(control.without_floor_depth>1000);
      assert.ok(control.buried_body_pixels<control.without_floor_depth*.05);
      assert.deepEqual(Object.keys(view.follow).sort(),['dispatch','entry','gate','reverse','shipping','shortcut','steering']);
      assert.deepEqual(Object.keys(view.onboard).sort(),['front','front_turn','preset_onboard-front','preset_onboard-rear','rear','rear_turn']);
      for(const shot of ['follow','onboard-front','onboard-rear'])assert.match(record.images[name+'-'+shot+'.jpg'],/^[0-9a-f]{64}$/);
      for(const sample of Object.values(view.follow))checkFollow(sample);
      assert.ok(Math.abs(+view.follow.steering.pose.heading)>.04);
      assert.ok(Math.abs(+view.follow.steering.follow.heading_rad)>.005);
      assert.equal(view.follow.shipping.pose.mission,"docked");assert.equal(view.follow.dispatch.pose.mission,"docked");
      assert.ok(view.follow.reverse.follow.reverse_blend>.5);
      assert.equal(view.cold_shortcut,true);
      for(const [id,s] of Object.entries(view.onboard))checkMount(s,id.includes('front')?'onboard-front':'onboard-rear');
      const a=view.onboard.front.camera.axis,b=view.onboard.rear.camera.axis;
      assert.ok(a.reduce((sum,x,i)=>sum+x*b[i],0)<-.98);
      assert.ok(+view.onboard.rear_turn.pose.speed<0&&Math.abs(+view.onboard.rear_turn.pose.heading)>.08);
      for(const mode of Object.keys(mountOffsets)){
        const link=new URL(view.preset_links[mode]);assert.equal(link.searchParams.get('camera'),mode);assert.equal(link.hash,'#drive');
        if(edition==='online'||edition==='stage'){
          assert.equal(link.origin,new URL(record.source).origin);assert.ok(['/submission/Factory-Square','/submission/Factory-Square.html'].includes(link.pathname));
        }else{assert.equal(link.protocol,'file:');assert.ok(link.pathname.endsWith('/submission/Fleet-Orders.html'));}
      }
    }
    assert.ok(view.returned_jobs_preserved&&view.manual_takeover);
    const shot=name+"-shipping.jpg";assert.equal(sha(await readFile(join(record.directory||dir,shot))),record.images[shot]);
    if(!negative)assert.equal(view.fleet_active_on_exit,true);
  }
  for(const [name,digest] of Object.entries(record.images)){assert.match(name,/^(desktop|phone)-[a-z-]+\.jpg$/);assert.equal(sha(await readFile(join(record.directory||dir,name))),digest);}
  assert.deepEqual(record.exceptions,[]);
}
if(python==="--check"||python==="--check-offline"){
  const editions=python==='--check'?["before","offline","online"]:["before","offline"];
  for(const n of editions){const directory=join(root,n);const record=JSON.parse(await readFile(join(directory,"check.json")));
    await verify({...record,directory},n==="before"?archivedDigest:pageHash,n);
    if(n==='offline')await assert.rejects(()=>verify({...record,directory},pageHash,'online'),/Live public source/);}
  console.log("PASS verified driving views:",editions.join(', '));process.exit(0);
}
await mkdir(dir,{recursive:true});
if(!hosted)assert.equal(sha(await readFile(fileURLToPath(url))),pageHash,'Opened local page must have the expected digest');
const record={schema:"loadwise-aisle-body-visibility/1",page_sha256:pageHash,source:hosted?url:before?archivedRevision+":submission/Fleet-Orders.html":"submission/Fleet-Orders.html",views:{},images:{}};
await withBrowser(runtime,chrome,async({cdp,evaluate,info,click,exceptions})=>{
  record.browser=info.product;
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+instrument.toString()+")()"});
  const state=()=>evaluate("({...document.getElementById('pilot')?.dataset})");
  async function physicalPress(selector,mobile){
    const pt=await evaluate(`(async()=>{const el=document.querySelector(${JSON.stringify(selector)});el.scrollIntoView({block:'center',behavior:'instant'});await new Promise(r=>requestAnimationFrame(r));const b=el.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;return el.contains(document.elementFromPoint(x,y))?{x,y}:null;})()`);
    assert.ok(pt,"Visible input "+selector);
    if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pt]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
    else{for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...pt,button:"left",clickCount:1});}
  }
  async function collect(id,camera,condition,occlusion=false){
    await until(async()=>{const p=await state();return p.shopLighting==="true"&&p.subjectSurface==="true"&&p.camera===camera&&condition(p);},id+" at "+camera);
    return evaluate("window.practiceShutter("+occlusion+")");
  }
  async function sourceIdentity(file){
    return evaluate(`(async()=>{const href=location.href;
      const r=await fetch(href,{credentials:'omit',cache:'reload'});if(!r.ok)throw Error('Map fetch failed');
      const raw=await r.arrayBuffer(), identity=await (${publicSquareIdentity.toString()})(raw);
      const wrapper=new TextDecoder().decode(raw).slice(0,1200);
      const m=await fetch(new URL('../manifest.json',href),{credentials:'omit',cache:'reload'}).then(r=>r.json());
      const file=${JSON.stringify(file)}, declared=wrapper.match(/data-offline-sha256="([0-9a-f]{64})"/);
      return {...identity,file,actual_path:r.url,declared_app_sha256:declared?.[1]||null,manifest_file:m.files[file].sha256,manifest_fleet:m.fleet_orders_application_sha256};})()`);
  }
  async function followShot(label,condition){
    await until(async()=>{const p=await state();return p.camera==='follow'&&condition(p);},label);
    const sample=await evaluate('practiceShutter()');
    checkFollow(sample);return sample;
  }
  const choose = (id,value)=>evaluate(`(()=>{const el=document.getElementById(${JSON.stringify(id)});el.value=${JSON.stringify(value)};
    if(el.value!==${JSON.stringify(value)})throw Error('Missing view or station');el.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  const key=(code,down)=>cdp('Input.dispatchKeyEvent',{type:down?'keyDown':'keyUp',code,key:code.slice(-1).toLowerCase(),windowsVirtualKeyCode:code.charCodeAt(3)});
  async function chooseLens(value){
    const idx=await evaluate(`(()=>{const control=document.getElementById('pilotCamera');control.focus();return [...control.options].findIndex(o=>o.value===${JSON.stringify(value)})})()`);
    assert.ok(idx>=0,'Missing selectable camera '+value);
    for(const [key,code] of [['Home',36],...Array.from({length:idx},()=>['ArrowDown',40])]){
      for(const type of ['rawKeyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,code:key,key,windowsVirtualKeyCode:code});
    }
    assert.equal(await evaluate("document.getElementById('pilotCamera').value"),value);
    await evaluate("document.getElementById('pilotCamera').blur()");
  }
  async function onboardShot(mode,condition){
    await until(async()=>{const p=await state();return p.camera===mode&&condition(p);},mode+' settled');
    const sample=await evaluate('practiceShutter()');checkMount(sample,mode);return sample;
  }
  for(const [name,[width,height,dpr]] of Object.entries(dimensions)){
    const mobile=name==="phone";
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:dpr,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});
    await cdp("Page.navigate",{url:"about:blank"});await cdp("Page.navigate",{url});
    await until(()=>evaluate("window.squareFleetInspection?.().active&&!!document.getElementById('deliverySend')"),"active fleet first");
    if(hosted&&!mobile)record.network={entry:await sourceIdentity('submission/Fleet-Orders.html')};
    await physicalPress("#deliverySend",mobile);
    const identity=()=>evaluate("squareFleetInspection().history.map(h=>[h.order,h.vehicle,h.from,h.to,h.seq,h.run_id])");
    const jobs=await until(async()=>{const j=await identity();return j.length===1?j:false;},"signed fleet order before driving");
    await physicalPress("#viewTools summary",mobile);await physicalPress("#takeControl",mobile);
    const frames={};const view={viewport:[width,height,dpr],frames};record.views[name]=view;
    if(!before){
      view.follow={entry:await followShot('default follow view at fleet departure',p=>p.mission==='ready')};
      await chooseLens('floor');
    }
    frames.departure=await collect("departure","start",p=>p.mission==="ready" && +p.x===39.6);
    await physicalPress("#pilotDispatch",mobile);
    frames.gate=await collect("outbound","gate",p=>+p.x>41.9&&+p.x<43.55,!before);
    frames.shipping=await collect("shipping dock","dock",p=>p.mission==="docked");
    const shot=name+"-shipping.jpg",jpg=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");
    await writeFile(join(dir,shot),jpg);record.images[shot]=sha(jpg);
    await evaluate("pilotDestination.value='dispatch';pilotDestination.dispatchEvent(new Event('change',{bubbles:true}))");
    await physicalPress("#pilotDispatch",mobile);
    frames.reverse=await collect("return","gate",p=>+p.x>42.0&&+p.x<43.55);
    frames.dispatch=await collect("dispatch dock","start",p=>p.mission==="docked");
    await physicalPress("#resetPilot",mobile);
    frames.restart=await collect("restart","start",p=>p.mission==="ready");
    await physicalPress("#pilotDispatch",mobile);
    await until(async()=>{const p=await state();return p.mission==="auto";},"moving mission");
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",code:"Space",key:" ",windowsVirtualKeyCode:32});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",code:"Space",key:" ",windowsVirtualKeyCode:32});
    view.manual_takeover=await until(async()=>{const p=await state();return p.mission==="manual";},"manual takeover");
    await physicalPress("#leavePilot",mobile);
    view.fleet_active_on_exit=await evaluate("squareFleetInspection().active");
    if(!view.fleet_active_on_exit){
      await physicalPress('#viewTools summary',mobile);await physicalPress('#fleetMode',mobile);
    }
    view.returned_jobs_preserved=JSON.stringify(await identity())===JSON.stringify(jobs);
    if(!before){
      // Cold shortcut, distinct from opening the pilot after the fleet already hid its source assembly.
      const direct=new URL(hosted?'Factory-Square.html':url,url);direct.hash='drive';
      await cdp('Page.navigate',{url:'about:blank'});await cdp('Page.navigate',{url:direct.href});
      view.follow.shortcut=await followShot('cold direct driving shortcut',p=>p.mission==='ready');
      if(hosted&&!mobile)record.network.shortcut=await sourceIdentity('submission/Factory-Square.html');
      view.cold_shortcut=await evaluate("location.hash==='#drive' && document.getElementById('pilot').open");
      await physicalPress('#pilotDispatch',mobile);
      view.follow.gate=await followShot('automatic gate crossing',p=>p.mission==='auto'&&+p.x>42.05&&+p.x<43.4);
      view.follow.shipping=await followShot('shipping under follow camera',p=>p.mission==='docked');
      const followImage=name+'-follow.jpg',capture=Buffer.from((await cdp('Page.captureScreenshot',{format:'jpeg',quality:90})).data,'base64');
      await writeFile(join(dir,followImage),capture);record.images[followImage]=sha(capture);
      await choose('pilotDestination','dispatch');await physicalPress('#pilotDispatch',mobile);
      view.follow.reverse=await followShot('reverse past gate',p=>p.mission==='auto'&&+p.x>42.05&&+p.x<43.35&&+p.speed<0);
      view.follow.dispatch=await followShot('return to dispatch',p=>p.mission==='docked');
      await physicalPress('#resetPilot',mobile);
      if(mobile){
        const touch=await evaluate("(()=>{const r=document.getElementById('pilotStick').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,r:r.height/2}})()");
        await cdp('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:touch.x,y:touch.y,id:1}]});
        await cdp('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:touch.x+.58*touch.r,y:touch.y-.74*touch.r,id:1}]});
      }else{await key('KeyW',true);await key('KeyD',true);}
      view.follow.steering=await followShot('turn using real '+(mobile?'joystick':'keyboard'),p=>p.mission==='manual'&&Math.abs(+p.heading)>.12);
      if(mobile)await cdp('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
      else{await key('KeyW',false);await key('KeyD',false);}
      await physicalPress('#resetPilot',mobile);view.onboard={};
      for(const id of ['front','rear']){
        const mode='onboard-'+id;await chooseLens(mode);view.onboard[id]=await onboardShot(mode,p=>+p.speed===0);
        const filename=name+'-'+mode+'.jpg',bytes=Buffer.from((await cdp('Page.captureScreenshot',{format:'jpeg',quality:90})).data,'base64');
        await writeFile(join(dir,filename),bytes);record.images[filename]=sha(bytes);
      }
      if(mobile){const pad=await evaluate("(()=>{const r=pilotStick.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,s:r.height/2}})()");
        await cdp('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:pad.x,y:pad.y,id:1}]});
        await cdp('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:pad.x+.55*pad.s,y:pad.y+.78*pad.s,id:1}]});
      }else{await key('KeyS',true);await key('KeyD',true);}
      view.onboard.rear_turn=await onboardShot('onboard-rear',p=>Math.abs(+p.heading)>.11&&+p.speed<-.1);
      if(mobile)await cdp('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
      else{await key('KeyS',false);await key('KeyD',false);}
      await chooseLens('onboard-front');view.onboard.front_turn=await onboardShot('onboard-front',p=>Math.abs(+p.heading)>.08);
      view.preset_links={};
      for(const mode of Object.keys(mountOffsets)){
        const preset=new URL(direct);preset.searchParams.set('camera',mode);
        await cdp('Page.navigate',{url:'about:blank'});await cdp('Page.navigate',{url:preset.href});
        view.onboard['preset_'+mode]=await onboardShot(mode,p=>p.mission==='ready');
        view.preset_links[mode]=await evaluate('location.href');
        assert.equal(await evaluate("document.getElementById('pilotCamera').value"),mode);
      }
    }
    console.log(name,Object.fromEntries(poses.map(id=>[id,frames[id].body_pixels])));
  }
  record.exceptions=exceptions;
});
if(!before)assert.equal(sha(await readFile(app)),pageHash,'Application changed during capture');
await verify(record,pageHash,edition);
await writeFile(join(dir,"check.json"),JSON.stringify(record,null,2)+"\n");
console.log("PASS",before?"reproduced missing carrier":"solid 3D carrier on both routes");
