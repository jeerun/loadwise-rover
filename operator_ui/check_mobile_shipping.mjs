// Test each surveyed bay against its own physical recording, resource and native reply.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));
const [python,chrome,url,out]=process.argv.slice(2);
const remote=python==="--check-public"||url?.startsWith("https://"),passive=python?.startsWith("--check");
const read=n=>readFile(path.join(root,n)),hash=b=>createHash("sha256").update(b).digest("hex");
const json=async n=>JSON.parse(await read(n)),gzip=async n=>JSON.parse(gunzipSync(await read(n)));
const optics="results/endurance-review/shipping-mobile-pick/",raw="results/endurance-v2/shipping-mobile-pick/";
const palletOptics="results/endurance-review/shipping-pallet-pick/",palletRaw="results/endurance-v2/shipping-pallet-pick/";
const page="submission/Shipping-Forklift.html",rack="submission/Shipping-Rack-Camera.html",bytes=await read(page);
const data=JSON.parse(bytes.toString().match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
const urlOrFile=url||pathToFileURL(path.join(root,page)).href,output=out||path.join(root,optics,remote?"online":"browser");
const movable=["native","native-east","pallet"],all=[...movable,"native-flat","native-upper","native-blocked","bare"];
const by=Object.fromEntries(data.columns.map((name,i)=>[name,i]));
const source=await json(raw+"report.json"),palletSource=await json(palletRaw+"report.json");
const packet={},camera={},cameraSha={},media={},outcome={};
const rackSpots=JSON.parse((await read(rack)).toString().match(/<script id="data" type="application\/json">([^<]+)<\/script>/)[1]).views[0].spots;
// Pixel-center of the B4 orange label on the 3840 x 2160 registered rack photograph.
const beamPixel=[1697.5,1740.5];
const states=data.cases,near=(a,b,t)=>assert.ok(Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=t,`${a} != ${b}`);
const slot=key=>states[key].slot;
assert.deepEqual(Object.keys(states).sort(),all.toSorted());
const inventory=data.slots.filter(row=>!all.some(k=>slot(k)===row.id)).map(r=>r.id);
assert.equal(data.slots.length,30);assert.equal(inventory.length,25);
function resource(rel){return path.posix.normalize(path.posix.join("submission",rel));}
for(const key of all){
  const c=states[key],address=({pallet:"native",bare:"native-bare"})[key],folder=address||key;
  const dir=(address?palletRaw:raw)+folder+"/",mediaDir=(address?palletOptics:optics)+folder+"/";
  outcome[key]=(address?palletSource:source).cases[folder];
  const trial=await json(dir+"trial.json"),wire=await gzip(dir+"wire.json.gz"),poses=await gzip(dir+"poses.json.gz");
  const [first,...lines]=(await read(dir+"trace.csv")).toString().trim().split(/\r?\n/),names=first.split(",");
  assert.equal(c.run,outcome[key].run_id);assert.equal(c.run,trial.run_id);assert.equal(c.slot,trial.slot);
  assert.equal(c.world,trial.world_sha256);assert.equal(c.elf,outcome[key].control_elf_sha256);
  if(movable.includes(key)){
    camera[key]=await json(mediaDir+"camera.json");const opticsFile=camera[key];
    assert.equal(opticsFile.run_id,c.run);assert.equal(opticsFile.slot,c.slot);
    cameraSha[key]=hash(await read(mediaDir+"camera.json"));assert.equal(cameraSha[key],c.camera_sha256);
    for(const [kind,ref] of [["film",c.movie],["still",c.still]]){
      const record=opticsFile[kind],file=resource(ref);
      assert.equal(file,mediaDir+record.file);assert.equal(hash(await read(file)),record.sha256);
      media[key+"/"+kind]={file,sha256:record.sha256};
    }
  }else assert.ok(!c.movie&&!c.still);
  assert.equal(c.frames.length,wire.length/2);
  packet[key]=c.frames.map((frame,i)=>{
    const n=i*2,msg=wire[n],p=poses.frames[n],cols=lines[n].split(",");
    const r=Object.fromEntries(names.map((k,j)=>[k,cols[j]]));
    const measured=(k)=>Number(r[k]);
    const values={seq:msg.seq,t:measured("time_s"),phase:r.phase,x:p.poses.rover[0][0],y:p.poses.rover[0][1],speed:measured("forward_mps"),
      mast:measured("mast_m"),bottom:measured("box_bottom_m"),drive:measured("drive_force_n"),lift:measured("mast_force_n"),
      left:measured("left_contact"),right:measured("right_contact"),donor:measured("donor_contact"),receiver:measured("receiver_contact"),
      wheels:measured("wheel_mask"),wire:msg.command,cartonY:p.poses.selected_carton[0][1],
      palletBottom:key==="pallet"?measured("pallet_bottom_m"):null,palletY:key==="pallet"?p.poses.pallet[0][1]:null,
      cartonOnPallet:key==="pallet"?Number(msg.request.split(" ")[21]):null};
    for(const [k,value] of Object.entries(values))assert.equal(frame[by[k]],value,k);
    assert.equal(msg.request.split(" ")[5],c.slot);assert.equal(msg.seq,p.seq);assert.equal(values.t,p.time_s);
    if(camera[key])assert.deepEqual(camera[key].film.observations[i].slice(0,2),[msg.seq,values.t]);
    return values;
  });
}
const rackFile=resource(data.photo);assert.equal(hash(await read(rackFile)),data.photo_sha256);
media.rack={file:rackFile,sha256:data.photo_sha256};
const receipt={schema:"loadwise-shipping-mobile-browser/1",page,source:remote?url:page,page_sha256:hash(bytes),
  rack_page_sha256:hash(await read(rack)),camera_sha256:cameraSha,report_sha256:hash(await read(raw+"report.json")),
  pallet_report_sha256:hash(await read(palletRaw+"report.json")),media,views:{},images:{}};
const record=path.join(output,"browser.json");
const graphPoint=(time,mast,width,key)=>[30+(width-42)*time/Math.ceil(packet[key].at(-1).t),57-49*(mast*1000+25)/550];
const pointsHash=a=>hash(JSON.stringify(a.map(p=>p.map(v=>Math.round(1000*v)))));
function sample(s,key){
  const expected=packet[key][s.i],c=states[key];
  assert.equal(s.case,key);assert.equal(s.slot,c.slot);assert.equal(s.run,c.run);assert.equal(s.seq,expected.seq);
  assert.equal(s.wire,expected.wire);assert.equal(s.phase,expected.phase);assert.equal(s.mask,expected.wheels);
  assert.deepEqual(s.support,[expected.left,expected.right]);near(s.time,expected.t,.0051);
  assert.equal(s.carton_contact,expected.cartonOnPallet);
  assert.equal(s.pocket_shown,["pallet","bare"].includes(key));
  for(const k of ["speed","mast","bottom"])near(s[k],expected[k],.00051);
  for(const k of ["drive","lift"])near(s[k],expected[k],.051);
  assert.deepEqual([s.marker.index,s.marker.seq,s.marker.t],[s.i,s.seq,expected.t]);near(s.marker.mm,expected.mast*1000,1e-8);
  const [x,y]=graphPoint(expected.t,expected.mast,s.marker.width,key);near(s.marker.x,x,.00015);near(s.marker.y,y,.00015);
}
async function verify(r){
  for(const key of ["schema","page","page_sha256","rack_page_sha256","report_sha256","pallet_report_sha256","camera_sha256","media"])assert.deepEqual(r[key],receipt[key]);
  if(remote){assert.match(r.source,/^https:\/\/.+\/submission\/Shipping-Forklift.html$/);assert.equal(r.application_html_sha256,r.page_sha256);
    assert.deepEqual(r.public_media,Object.fromEntries(Object.entries(media).map(([k,v])=>[k,v.sha256])));}else assert.equal(r.source,page);
  for(const [name,width,mobile] of [["desktop",1440,false],["phone",390,true]]){
    const v=r.views[name];assert.equal(v.width,width);assert.equal(v.emulated_touch,mobile);assert.equal(v.overflow,0);
    sample(v.default_pallet,"pallet");assert.equal(v.default_pallet.i,states.pallet.hero);assert.ok(v.default_paused);
    assert.ok(v.trusted_actions>=12&&v.actual_rack_entry);assert.deepEqual(v.inventory,inventory);
    for(const key of all){
      const e=v.cases[key];sample(e.initial,key);sample(e.end,key);
      assert.equal(e.end.i,packet[key].length-1);assert.equal(e.prior_paused,true);
      assert.equal(e.curve_sha256,pointsHash(packet[key].map(f=>graphPoint(f.t,f.mast,e.initial.marker.width,key))));
      if(key==="pallet")assert.deepEqual(e.beam_pixel,beamPixel);
      if(movable.includes(key)){
        assert.equal(e.still_file,media[key+"/still"].file);assert.equal(e.film_file,media[key+"/film"].file);
        assert.deepEqual([e.initial.seq,packet[key][e.initial.i].t],camera[key].still.observation.slice(0,2));
        assert.deepEqual(e.uhd,camera[key].still.dimensions);assert.deepEqual(e.hd,camera[key].film.dimensions);
        sample(e.film,key);assert.equal(Math.floor(e.media_time*data.fps+1e-6),e.film.i);assert.ok(e.film.i>e.initial.i);
        assert.equal(e.end.phase,"PARKED");assert.ok(e.paused_holds&&e.evidence_open);
      }else{
        assert.equal(e.still_file,media.rack.file);assert.ok(e.original_outlined&&e.no_movie);
        sample(e.refusal_play,key);assert.ok(e.refusal_play.i>e.initial.i);
        assert.equal(e.end.phase,outcome[key].phases.at(-1));
      }
    }
    assert.deepEqual(v.fleet,{selected:inventory[0],requests:0,orders:0});assert.ok(v.keyboard_inventory);
  }
  for(const file of ["desktop.jpg","phone.jpg","second-bay.jpg","refusal.jpg","pallet.jpg"])
    assert.equal(r.images[file],hash(await readFile(path.join(output,file))),file);
}
if(passive){await verify(JSON.parse(await readFile(record)));console.log("PASS stored forklift browser and registered bay evidence");process.exit(0);}
assert.ok(python&&chrome,"PYTHON CHROME [URL] [OUT] | --check | --check-public");
await mkdir(output,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
  receipt.browser=info.product;
  if(remote){
    receipt.public_media={};
    for(const [k,entry] of Object.entries(media)){
      const res=await fetch(new URL("../"+entry.file,urlOrFile),{credentials:"omit"});assert.equal(res.status,200);
      receipt.public_media[k]=hash(Buffer.from(await res.arrayBuffer()));assert.equal(receipt.public_media[k],entry.sha256);
    }
  }
  for(const [name,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
    const v={width,height,emulated_touch:mobile,cases:{}};receipt.views[name]=v;
    await cdp("Page.navigate",{url:"about:blank"});await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:mobile?2:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});
    async function pointer(xy){
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...xy});
    }
    async function tap(selector){
      const xy=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e)return null;e.scrollIntoView({block:"center",behavior:"instant"});
        const b=e.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2;return e.contains(document.elementFromPoint(x,y))?{x,y}:null})()`);
      assert.ok(xy,selector+" cannot receive a pointer");
      await pointer(xy);
    }
    async function key(id,symbol,code){await evaluate("document.getElementById("+JSON.stringify(id)+").focus()");
      for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:symbol,code:symbol,windowsVirtualKeyCode:code});}
    async function photoPoint(id,p){
      const xy=await evaluate(`(()=>{const svg=document.querySelector("#targets"),s=svg.querySelector('[data-id="'+${JSON.stringify(id)}+'"]');
        svg.scrollIntoView({block:"center",behavior:"instant"});const pt=new DOMPoint(...${JSON.stringify(p)}).matrixTransform(svg.getScreenCTM());
        return document.elementFromPoint(pt.x,pt.y)===s?{x:pt.x,y:pt.y}:null})()`);
      assert.ok(xy,"Registered photograph pixel must target "+id);await pointer(xy);
    }
    async function photoPick(id,beam=false){
      await tap("#choosePhoto");await until(()=>evaluate("rackDialog.open&&rackImage.naturalWidth===3840"),"registered stock sheet");
      await photoPoint(id,beam?beamPixel:rackSpots.find(s=>s.id===id).point);
      await until(()=>evaluate("!rackDialog.open&&desk.dataset.slot==="+JSON.stringify(id)),"specific stock address");
    }
    async function shot(file){
      await evaluate("scrollTo(0,0);new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
      const img=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:92})).data,"base64");
      await writeFile(path.join(output,file),img);receipt.images[file]=hash(img);
    }
    const uri=id=>evaluate(`(()=>{const e=document.getElementById(${JSON.stringify(id)}),s=new URL(e.currentSrc||e.src).pathname;return s.slice(s.lastIndexOf('/results/')+1)})()`);
    const state=`(()=>{const el=id=>document.getElementById(id),val=id=>el(id).textContent.trim(),num=id=>parseFloat(val(id));
      const c=el("cursor"),d=c.dataset;return {case:desk.dataset.case,slot:desk.dataset.slot,i:+desk.dataset.index,
        run:val("runId"),phase:val("phase"),seq:num("seq"),time:num("clock"),speed:num("speed"),mast:num("mast"),bottom:num("bottom"),
        drive:num("drive"),lift:num("liftForce"),mask:+el("wheelMask").dataset.mask,support:[+el("left").dataset.on,+el("right").dataset.on],
        carton_contact:el("palletContact").hidden?null:+el("cartonContact").dataset.on,pocket_shown:!el("pocket").hidden,
        wire:val("wire"),marker:{index:+d.index,seq:+d.seq,t:+d.timeS,mm:+d.heightMm,width:el("heightPlot").viewBox.baseVal.width,
        x:c.transform.baseVal.getItem(0).matrix.e,y:+c.lastChild.getAttribute("cy")}}})()`;
    await cdp("Page.navigate",{url:urlOrFile});
    await until(()=>evaluate("document.getElementById('desk')?.dataset.case==='pallet'&&still.naturalWidth===3840"),"default B4 intact-rack presentation");
    v.default_pallet=await evaluate(state);v.default_paused=await evaluate("movie.paused&&desk.dataset.view==='still'");
    await shot(name+".jpg");
    await cdp("Page.navigate",{url:new URL("Shipping-Rack-Camera.html",urlOrFile).href});
    await until(()=>evaluate("document.getElementById('photo')?.naturalWidth===3840"),"rack photograph");
    await photoPoint(slot("native"),rackSpots.find(s=>s.id===slot("native")).point);await until(()=>evaluate("stock.value==="+JSON.stringify(slot("native"))),"physical B1 on rack");
    await tap("#openTruck");await until(()=>evaluate("document.getElementById('desk')?.dataset.case==='native'"),"mobile forklift desk");
    v.actual_rack_entry=await evaluate("new URL(location.href).searchParams.get('carton')===desk.dataset.slot");
    if(remote&&!mobile)Object.assign(receipt,await evaluate("("+publicSquareIdentity.toString()+")()"));
    await evaluate("window.trustedTruck=0;for(const event of ['click','keydown'])document.addEventListener(event,e=>{if(e.isTrusted)trustedTruck++},true)");
    for(const k of ["native","native-flat","native-east","native-blocked","native-upper","pallet","bare"]){
      if(k==="native-flat"||k==="bare")await tap("#otherShelf");else if(k!=="native")await photoPick(slot(k),k==="pallet");
      await until(()=>evaluate("desk.dataset.case==="+JSON.stringify(k)+"&&still.complete&&still.naturalWidth===3840"),k+" presented");
      const e={initial:await evaluate(state),prior_paused:await evaluate("movie.paused"),still_file:await uri("still")};v.cases[k]=e;
      sample(e.initial,k);
      if(k==="pallet")e.beam_pixel=beamPixel;
      const points=await evaluate("document.getElementById('heightTrace').getAttribute('points').split(' ').map(v=>v.split(',').map(Number))");
      e.curve_sha256=pointsHash(points);
      if(!mobile&&k==="native-east")await shot("second-bay.jpg");
      if(!mobile&&k==="pallet")await shot("pallet.jpg");
      if(movable.includes(k)){
        e.uhd=await evaluate("[still.naturalWidth,still.naturalHeight]");
        await tap("#evidence > summary");e.evidence_open=await evaluate("evidence.open&&wire.getClientRects().length>0");await tap("#evidence > summary");
        await tap("#play");await until(()=>evaluate("!movie.paused&&+desk.dataset.index>"+(e.initial.i+2)),"decoded "+k+" movie");
        const frame=await evaluate(`new Promise(resolve=>movie.requestVideoFrameCallback((_,m)=>requestAnimationFrame(()=>resolve({t:m.mediaTime,s:${state}}))))`);
        e.film=frame.s;e.media_time=frame.t;e.hd=await evaluate("[movie.videoWidth,movie.videoHeight]");e.film_file=await uri("movie");
        await tap("#play");e.paused_holds=await evaluate("new Promise(r=>{const s=desk.dataset.index;setTimeout(()=>r(movie.paused&&s===desk.dataset.index),150)})");
      }else{
        e.original_outlined=await evaluate("!outline.hasAttribute('hidden')&&outlineEdge.getAttribute('d')===data.slots.find(s=>s.id===desk.dataset.slot).hit");
        e.no_movie=await evaluate("desk.dataset.view==='photo'&&movie.hidden&&movie.paused&&!movie.getAttribute('src')&&cameraTools.hidden");
        await tap("#play");await until(()=>evaluate("+desk.dataset.index>2"),"advance refusal observation");
        await tap("#play");e.refusal_play=await evaluate(state);
        if(!mobile&&k==="native-upper")await shot("refusal.jpg");
      }
      await key("scrub","End",35);await until(()=>evaluate("+desk.dataset.index===+scrub.max"),"last native observation");e.end=await evaluate(state);
    }
    await photoPick(inventory[0]);
    v.inventory=await evaluate(`(()=>{const result=[];for(const id of ${JSON.stringify(inventory)}){
      stock.value=id;stock.dispatchEvent(new Event("change"));if(desk.dataset.case!=="inventory"||desk.dataset.slot!==id||
        inventoryState.hidden||!telemetry.hidden||!evidence.hidden||!playback.hidden||wire.textContent!==""||seq.textContent!==""||
        !movie.paused||movie.getAttribute("src")||outline.hasAttribute("hidden")||document.getElementById("cursor"))throw Error("Stale result "+id);result.push(id)}return result})()`);
    await key("stock","Home",36);const i=data.slots.findIndex(s=>s.id===inventory[0]);
    for(let n=0;n<i;n++)await key("stock","ArrowDown",40);
    v.keyboard_inventory=await evaluate("desk.dataset.case==='inventory'&&stock.value==="+JSON.stringify(inventory[0]));
    v.overflow=await evaluate("Math.max(0,document.documentElement.scrollWidth-innerWidth)");v.trusted_actions=await evaluate("trustedTruck");
    await tap("#openFleet");await until(()=>evaluate("window.squareFleetInspection?.().stock?.selected==="+JSON.stringify(inventory[0])),"selected stock preserved on dispatch");
    v.fleet=await evaluate("(()=>{const f=squareFleetInspection();return {selected:f.stock.selected,requests:f.stock.requests.length,orders:f.history.length}})()");
  }
  assert.deepEqual(exceptions,[]);
});
await verify(receipt);await writeFile(record,JSON.stringify(receipt,null,2)+"\n");
console.log("PASS mobile wheeled forklift, three films, seven native cases, B4 orange shelf label and 25 inventory-only addresses");
