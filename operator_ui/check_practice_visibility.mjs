// Verify the actual lit carrier pixels in the registered practice cameras.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {dirname,resolve,join} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
import {observePracticeFrame} from "./practice_shutter.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";
import {publishedReleases} from "./published_release.mjs";

const [python,browser,target,output]=process.argv.slice(2);
const sha=b=>createHash("sha256").update(b).digest("hex");
const root=resolve("results/endurance-review/factory-square/practice-visibility");
const app=resolve("submission/Fleet-Orders.html");
const before=python==="--before";
const [runtime,chrome,entry,folder]=before?process.argv.slice(3,7):[python,browser,target,output];
const hosted=/^https?:/.test(entry||"");
const url=hosted?entry:pathToFileURL(resolve(entry||app)).href;
// A hosted run on loopback is a staged release; any other https site is a published release, at its
// root or under a project path such as https://<owner>.github.io/loadwise-rover/.
const loopback=hosted&&["localhost","127.0.0.1","[::1]"].includes(new URL(url).hostname);
const edition=before?'before':!hosted?'offline':loopback||!url.startsWith('https:')?'stage':'online';
if(edition==='stage'&&!folder)throw Error('A staged run needs a separate output directory');
const dir=folder?resolve(folder):join(root,edition);
if(edition==='stage'&&[root,join(root,'before'),join(root,'offline'),join(root,'online')].includes(dir))throw Error('Staging cannot overwrite signed evidence');
if(edition==='online'&&python!=='--check'&&python!=='--check-offline')(await publishedReleases()).guardOutput(join(dir,'check.json'));
// The site folder of a hosted source .../submission/Fleet-Orders.html: '/' or a project path.
const sitePath=source=>new URL('..',source).pathname;
const archivedDigest="a0390c0fa53eb1461cc101c0c70df29e21cb4479a2f257f4fd8b2e2c054bd8b2";
const archivedRevision="34fd60ef9222083042083a3f74f714a272da8637";
const pageHash=before?archivedDigest:sha(await readFile(app));
const poses=["departure","gate","shipping","reverse","dispatch","restart"];
const cameras=["start","gate","dock","gate","start","start"];
const qnx=JSON.parse(await readFile("results/endurance-v2/square-dispatch/report.json"));
const dimensions={desktop:[1440,900,1],phone:[390,844,2]};
// Offline receipts name local pages relative to the checkout, so no workstation path enters the record.
const checkout=pathToFileURL(resolve(".")).href.replace(/\/?$/,"/");
function repositoryURL(href){
  if(!href.startsWith("file:"))return href;
  assert.ok(href.toLowerCase().startsWith(checkout.toLowerCase()),"Local page outside the checkout: "+href);
  return href.slice(checkout.length);
}
const repositoryBase="file:///checkout/";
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
  assert.ok(sample.follow.optics.active && sample.follow.optics.ground && sample.optical_pixel_delta_fraction>.35,
    'Onboard camera must visibly render the photographed factory surfaces');
}

function checkFollow(sample) {
  assert.ok(sample.unstable_pixels<32&&sample.outside_mesh_pixels<32,'stable follow-camera shutter');
  assert.equal(sample.pose.camera,"follow");assert.equal(sample.follow.mode,"follow");
  assert.equal(sample.visible_links,9);assert.ok(sample.body_pixels>sample.width*sample.height*.004);
  assert.ok(sample.unobstructed_samples>45);
  for(const p of [sample.follow.subject_uv,sample.follow.road_uv])assert.ok(p.length===2&&p.every(n=>n>0&&n<1),
    'the followed truck and its road point lie inside the image');
}

async function verify(record,expected,edition,release=null){
  const negative=edition==='before';
  assert.equal(record.schema,"loadwise-aisle-body-visibility/1");assert.equal(record.page_sha256,expected);
  if(edition==='online'){
    assert.match(record.source,/^https:\/\/[^/]+(?:\/[^?#]*)?\/submission\/Fleet-Orders\.html$/,'Live public source must be a hosted judge site');
    if(release)assert.equal(record.source,release.base+'submission/Fleet-Orders.html','Live public source must match the judge site of release '+release.id);
  }
  if(edition==='offline')assert.equal(record.source,'submission/Fleet-Orders.html','Offline source identity');
  if(negative)assert.equal(record.source,archivedRevision+':submission/Fleet-Orders.html','Original revision and page identity');
  if(edition==='online'||edition==='stage'){
    const site=sitePath(record.source);
    for(const [key,id] of [['entry','Fleet-Orders.html'],['shortcut','Factory-Square.html']]){
      const served=record.network[key];assert.equal(served.file,'submission/'+id);
      assert.equal(served.application_html_sha256,served.manifest_file);
      assert.equal(served.manifest_fleet,expected);
      const finalURL=new URL(served.actual_path);assert.equal(finalURL.origin,new URL(record.source).origin);
      assert.ok([site+'submission/'+id,site+'submission/'+id.slice(0,-5)].includes(finalURL.pathname));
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
        const recorded=view.preset_links[mode];
        if(edition==='online'||edition==='stage'){
          const link=new URL(recorded);assert.equal(link.searchParams.get('camera'),mode);assert.equal(link.hash,'#drive');
          const site=sitePath(record.source);
          assert.equal(link.origin,new URL(record.source).origin);assert.ok([site+'submission/Factory-Square',site+'submission/Factory-Square.html'].includes(link.pathname));
        }else{
          // A local preset is recorded relative to the checkout, never as a workstation file URL.
          assert.ok(!/^[a-z][a-z0-9+.-]*:/i.test(recorded)&&!recorded.startsWith('/'),'Checkout-relative preset link: '+recorded);
          const link=new URL(recorded,repositoryBase);assert.equal(link.searchParams.get('camera'),mode);assert.equal(link.hash,'#drive');
          assert.equal(link.pathname,'/checkout/submission/Fleet-Orders.html');
        }
      }
    }
    assert.ok(view.returned_jobs_preserved&&view.manual_takeover);
    const shot=name+"-shipping.jpg";assert.equal(sha(await readFile(join(record.directory||dir,shot))),record.images[shot]);
    if(!negative)assert.equal(view.fleet_active_on_exit,true);
  }
  for(const [name,digest] of Object.entries(record.images)){assert.match(name,/^(desktop|phone)-[a-z-]+\.jpg$/);assert.equal(sha(await readFile(join(record.directory||dir,name))),digest);}
  assert.deepEqual(record.exceptions,[]);
  if(!negative){
    const fallback=record.without_webgl;
    assert.equal(fallback.map_mode,"plan");
    assert.deepEqual(fallback.video_px,[1280,720]);
    assert.deepEqual(fallback.orders.map(order=>[order.vehicle,order.to]),[['forklift','storage'],['forklift-2','shipping']]);
    for(const order of fallback.orders){
      const row=qnx.cases.find(c=>c.seq===order.seq);
      assert.ok(row && row.decision==="ADMIT" && row.vehicle==="forklift" && row.destination===order.to);
      assert.equal(order.run_id,qnx.run_id);
      assert.equal(order.mode,"RECORDED_QNX");
    }
  }
}
if(python==="--check"||python==="--check-offline"){
  // The online editions describe published releases: each registered online receipt is checked against
  // the record of the release it observed. The offline edition covers the page in this checkout.
  const editions=[["before",join(root,"before","check.json"),null],["offline",join(root,"offline","check.json"),null]];
  if(python==='--check')for(const {receipt,release} of (await publishedReleases()).observations('check_practice_visibility.mjs'))
    editions.push(["online",receipt,release]);
  for(const [n,receipt,release] of editions){const directory=dirname(receipt);const record=JSON.parse(await readFile(receipt));
    if(release)await release.drift('submission/Fleet-Orders.html');
    const expected=n==="before"?archivedDigest:n==="online"?release.application('submission/Fleet-Orders.html'):pageHash;
    await verify({...record,directory},expected,n,release);
    if(n==='online')for(const [key,file] of [['entry','submission/Fleet-Orders.html'],['shortcut','submission/Factory-Square.html']])
      assert.equal(record.network[key].manifest_file,release.manifestFile(file),'Published manifest entry for '+file);
    if(n==='offline')await assert.rejects(()=>verify({...record,directory},pageHash,'online'),/Live public source/);}
  console.log("PASS verified driving views:",editions.map(([n,,release])=>release?n+" (release "+release.id+")":n).join(', '));process.exit(0);
}
await mkdir(dir,{recursive:true});
if(!hosted)assert.equal(sha(await readFile(fileURLToPath(url))),pageHash,'Opened local page must have the expected digest');
const record={schema:"loadwise-aisle-body-visibility/1",page_sha256:pageHash,source:hosted?url:before?archivedRevision+":submission/Fleet-Orders.html":"submission/Fleet-Orders.html",views:{},images:{}};
await withBrowser(runtime,chrome,async({cdp,evaluate,info,click,exceptions})=>{
  record.browser=info.product;
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+observePracticeFrame.toString()+")()"});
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
  async function chooseOption(id,value){
    const control='document.getElementById('+JSON.stringify(id)+')';
    const idx=await evaluate(`(()=>{const control=${control};control.focus();return [...control.options].findIndex(o=>o.value===${JSON.stringify(value)})})()`);
    assert.ok(idx>=0,'Missing '+id+' option '+value);
    for(const [key,code] of [['Home',36],...Array.from({length:idx},()=>['ArrowDown',40])]){
      for(const type of ['rawKeyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,code:key,key,windowsVirtualKeyCode:code});
    }
    assert.equal(await evaluate(control+".value"),value);
    await evaluate(control+".blur()");
  }
  const chooseLens=value=>chooseOption('pilotCamera',value);
  async function onboardShot(mode,condition){
    await until(async()=>{const p=await state();return p.camera===mode&&p.onboardOptics==='true'&&condition(p)
      && await evaluate("window.squareDriveView().optics.ground");},mode+' settled');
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
    if(mobile&&!before){
      await physicalPress('#pilot [data-drive="brake"]',true);
    }else{
      // A focused dispatch button owns Space. Operators resume driving shortcuts in the scene.
      if(!before)await physicalPress("#pilot #world",false);
      await cdp("Input.dispatchKeyEvent",{type:"keyDown",code:"Space",key:" ",windowsVirtualKeyCode:32});
      await cdp("Input.dispatchKeyEvent",{type:"keyUp",code:"Space",key:" ",windowsVirtualKeyCode:32});
    }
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
        view.preset_links[mode]=repositoryURL(await evaluate('location.href'));
        assert.equal(await evaluate("document.getElementById('pilotCamera').value"),mode);
      }
    }
    console.log(name,Object.fromEntries(poses.map(id=>[id,frames[id].body_pixels])));
  }
  if(!before){
    const front=new URL(hosted?'Factory-Square.html':url,url);
    front.searchParams.set('camera','onboard-front');front.hash='drive';
    await cdp('Network.enable');
    await cdp('Network.setCacheDisabled',{cacheDisabled:true});
    await cdp('Page.navigate',{url:'about:blank'});
    // Fail only two captures; a healthy neighbouring camera can already be
    // visible when the missing preferred lens becomes available again.
    await cdp('Network.setBlockedURLs',{urls:['*onboard-optics/start-front*','*onboard-optics/floor*']});
    const optics=()=>evaluate("window.squareDriveView?.()?.optics");
    try{
      await cdp('Page.navigate',{url:front.href});
      await until(async()=>{const v=await optics();return v?.active&&!v.ground&&v.errors.some(s=>s.includes('start-front'));},
        'working alternate lens during a transient capture outage',25000);
    }finally{await cdp('Network.setBlockedURLs',{urls:[]});}
    await until(async()=>{const v=await optics();return v?.ground&&v.stations.split(',')[0]==='start-front'&&!v.errors.length;},
      'stationary front lens and floor recover without reload',15000);
    await physicalPress('#pilotDispatch',true);
    await until(async()=>{const v=await state();return v.mission==='auto'&&Number(v.speed)>.3;},'moving shortcut trip');
    await physicalPress('#leavePilot',true);
    assert.ok(await evaluate("!document.getElementById('pilot').open && location.hash!=='#drive' && !!document.getElementById('world').closest('body')"));
  }
  if(!before){
    // Simulate context creation failing on a machine with 2D canvas and video support.
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`(() => {
      const original=HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext=function(kind,...args){
        return /webgl/i.test(kind)?null:original.call(this,kind,...args);
      };
    })()`});
    const direct=new URL(hosted?"Factory-Square.html":url,url);
    direct.hash="drive";
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Page.navigate",{url:direct.href});
    await until(()=>evaluate("document.body?.dataset.ready==='yes'&&document.getElementById('driveFallback')?.hidden===false"),"2D driving fallback");
    const video=await evaluate(`new Promise((resolve,reject)=>{
      const clip=document.createElement('video');
      clip.onloadedmetadata=()=>resolve([clip.videoWidth,clip.videoHeight]);
      clip.onerror=()=>reject(Error('Missing round trip'));
      clip.preload='metadata';clip.src=document.querySelector('#driveFallback a[href$=".mp4"]').href;
    })`);
    await physicalPress('#driveFallback a[href="#fleet"]',true);
    await until(()=>evaluate("squareFleetInspection().active&&document.getElementById('driveFallback').hidden"),"2D dispatcher from unavailable drive");
    if(await evaluate("!!document.getElementById('deliveryAdvanced') && !document.getElementById('deliveryAdvanced').open"))
      await physicalPress('#deliveryAdvanced > summary',true);
    for(const [vehicle,destination] of [['forklift','storage'],['forklift-2','shipping']]){
      await chooseOption('fleetVehicle',vehicle);
      await chooseOption('fleetDestination',destination);
      assert.ok(await evaluate("!document.getElementById('fleetAssign').disabled"),'admissible route '+vehicle);
      await physicalPress('#fleetAssign',true);
      await until(()=>evaluate(`squareFleetInspection().history.some(job=>job.vehicle===${JSON.stringify(vehicle)} && job.to===${JSON.stringify(destination)})`),'manual order '+vehicle,8000);
    }
    const orders=await evaluate("squareFleetInspection().history.map(({vehicle,to,seq,run_id,mode})=>({vehicle,to,seq,run_id,mode}))");
    record.without_webgl={map_mode:await evaluate("squareInspection().mode"),video_px:video,orders};
  }
  record.exceptions=exceptions;
});
if(!before)assert.equal(sha(await readFile(app)),pageHash,'Application changed during capture');
await verify(record,pageHash,edition);
await writeFile(join(dir,"check.json"),JSON.stringify(record,null,2)+"\n");
console.log("PASS",before?"reproduced missing carrier":"solid 3D carrier on both routes");
