// Exercise the photographed slot, the native positive/refused recordings and the actual film clock.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const root=fileURLToPath(new URL("../",import.meta.url)),args=process.argv.slice(2);
const read=name=>readFile(path.join(root,name)),hash=bytes=>createHash("sha256").update(bytes).digest("hex");
const json=async name=>JSON.parse(await read(name)),unz=async name=>JSON.parse(gunzipSync(await read(name)));
const [python,chrome,url,externalDir]=args,remote=python==="--check-public"||Boolean(url?.startsWith("https://"));
const passive=python==="--check"||python==="--check-public";
const page="submission/Shipping-Pick.html",rack="submission/Shipping-Rack-Camera.html";
const raw="results/endurance-v2/shipping-pick/",optics="results/endurance-review/shipping-pick/";
const output=externalDir||path.join(root,optics,remote?"online":"browser");
const html=await read(page),source=url||pathToFileURL(path.join(root,page)).href;
const camera=await json(optics+"camera.json"), audit=await json(raw+"report.json"),plan=await json(raw+"plan.json");
const data=JSON.parse(html.toString().match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/)[1]);
const rackSpots=JSON.parse((await read(rack)).toString().match(/<script id="data" type="application\/json">([^<]+)<\/script>/)[1]).views[0].spots;
const cases=["native","native-flat"],slot="F-N1-L1-B1",other="F-N1-L3-B3";
const wire={},trace={},poses={},trial={},media={};
for(const key of cases){
  const dir=raw+key+"/";
  trial[key]=await json(dir+"trial.json");wire[key]=await unz(dir+"wire.json.gz");poses[key]=await unz(dir+"poses.json.gz");
  const [header,...rows]=(await read(dir+"trace.csv")).toString().trimEnd().split(/\r?\n/);const cols=header.split(",");
  trace[key]=rows.map(line=>Object.fromEntries(line.split(",").map((v,i)=>[cols[i],v])));
  assert.equal(trial[key].run_id,audit.cases[key].run_id);
  const sequence=data.cases[key].frames;
  assert.equal(sequence.length,Math.ceil(trace[key].length/5));
  for(const [i,frame] of sequence.entries()){
    const n=i*5,row=trace[key][n],msg=wire[key][n],physical=poses[key].frames[n];
    assert.equal(frame.seq,msg.seq);assert.equal(frame.seq,physical.seq);assert.equal(frame.seq,Number(row.seq));
    assert.equal(frame.t,physical.time_s);assert.equal(frame.t,Number(row.time_s));
    assert.deepEqual(frame.poses,physical.poses);assert.equal(frame.wire,msg.command);
    assert.equal(frame.phase,row.phase);assert.equal(frame.bottom,Number(row.box_bottom_m));
    assert.deepEqual(frame.contacts,["left","right","donor","receiver"].map(k=>Number(row[k+"_contact"])));
    assert.deepEqual([frame.yr,frame.zr,frame.fy,frame.fz],msg.command.trim().split(/\s+/).slice(5).map(Number));
    if(key==="native")assert.deepEqual(camera.film.source_samples[i].slice(0,2),[frame.seq,frame.t]);
  }
}
for(const kind of ["film","still"]){
  const asset=camera[kind];
  assert.equal(asset.sha256,hash(await read(optics+asset.file)));media[kind]={file:asset.file,sha256:asset.sha256};
  assert.equal(data[kind==="film"?"movie":"still"],"../"+optics+asset.file);
}
assert.equal(camera.run_id,trial.native.run_id);assert.equal(camera.slot,slot);
const receipt={schema:"loadwise-shipping-pick-browser/1",page,source:remote?url:page,
  page_sha256:hash(html),rack_page_sha256:hash(await read(rack)),camera_sha256:hash(await read(optics+"camera.json")),
  report_sha256:hash(await read(raw+"report.json")),media,views:{},images:{}};
const receiptFile=path.join(output,"browser.json");
const near=(a,b,t)=>assert.ok(Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=t,`${a} vs ${b}`);
const visible=id=>`(()=>{const e=document.getElementById(${JSON.stringify(id)});return !!e&&e.getClientRects().length>0&&getComputedStyle(e).visibility!=='hidden'})()`;
const heights=cases.flatMap(k=>trace[k].filter((_,i)=>i%5===0).map(r=>(Number(r.box_bottom_m)-plan.support_top_m)*1000));
const axis={min:Math.min(0,25*Math.floor(Math.min(...heights)/25)),max:Math.max(25,25*Math.ceil(Math.max(...heights)/25)),end:Math.ceil(Number(trace.native.at(-1).time_s))};
function project(t,h,width){
  return [31+(width-43)*t/axis.end,65-56*(h-axis.min)/(axis.max-axis.min)];
}
const pointDigest=pts=>hash(JSON.stringify(pts.map(p=>p.map(v=>Math.round(v*1000)))));
function verifyPlot(plot,key){
  assert.equal(plot.key,key);assert.deepEqual(plot.axis,axis);
  const expected=data.cases[key].frames.map(f=>project(f.t,(f.bottom-plan.support_top_m)*1000,plot.width));
  assert.equal(plot.count,expected.length);assert.equal(plot.points_sha256,pointDigest(expected));
}

function verifySample(s,key){
  const f=data.cases[key].frames[s.index],index=f.seq-1,row=trace[key][index],msg=wire[key][index];
  assert.equal(s.key,key);assert.equal(s.run,trial[key].run_id);assert.equal(s.seq,msg.seq);assert.equal(f.seq,msg.seq);
  assert.equal(s.reply,msg.command);assert.equal(f.wire,msg.command);assert.equal(s.phase,row.phase);
  assert.equal(s.phase,msg.command.split(" ")[4]);near(s.time,Number(row.time_s),.0051);
  near(s.bottom,Number(row.box_bottom_m),.00051);near(s.fy,Number(row.reach_force_n),.051);near(s.fz,Number(row.mast_force_n),.051);
  assert.deepEqual(s.contacts,["left","right","donor","receiver"].map(k=>Number(row[k+"_contact"])));
  assert.deepEqual([s.graph.index,s.graph.seq,s.graph.t],[s.index,msg.seq,Number(row.time_s)]);
  const height=(Number(row.box_bottom_m)-plan.support_top_m)*1000;
  near(s.graph.height,height,1e-8);
  const [x,y]=project(s.graph.t,height,s.graph.width);near(s.graph.x,x,.00015);near(s.graph.y,y,.00015);
  const result=audit.cases[key];
  assert.equal(s.clearance,Math.round(result.insertion_clearance_m*1000));near(s.travel,result.measured_horizontal_travel_m,.00051);
  if(key==="native-flat"){
    assert.deepEqual([...s.why.matchAll(/(\d+) mm/g)].map(m=>Number(m[1])),
      [s.clearance,Math.round(plan.channel_min_m*1000),Math.round(plan.fork_thickness_m*1000)]);
    assert.equal(s.lift,"No lift");
  }else near(Number.parseFloat(s.lift),result.peak_bottom_above_nominal_donor_m*1000,.051);
  assert.equal(poses[key].frames[index].seq,msg.seq);
  if(key==="native")assert.deepEqual(camera.film.source_samples[s.index].slice(0,2),[msg.seq,Number(row.time_s)]);
}

async function verify(r){
  for(const k of ["schema","page","page_sha256","rack_page_sha256","report_sha256","camera_sha256","media"])
    assert.deepEqual(r[k],receipt[k],k);
  if(remote){
    assert.match(r.source,/^https:\/\/.+\/submission\/Shipping-Pick\.html$/);assert.equal(r.application_html_sha256,r.page_sha256);
    for(const kind of Object.keys(media))assert.equal(r.public_media[kind],media[kind].sha256);
  }else assert.equal(r.source,page);
  for(const [name,width,mobile] of [["desktop",1440,false],["phone",390,true]]){
    const v=r.views[name];assert.equal(v.width,width);assert.equal(v.emulated_touch,mobile);assert.equal(v.overflow,0);
    assert.ok(v.rack_pristine,"Pristine rack should offer the tested workcell");
    assert.ok(v.other_has_no_physical_pick,"An unrelated carton offered the wrong physical workcell");
    assert.ok(v.slot_link,"Selected station carton must link to its registered replay");
    assert.match(v.entry_url,/\/Shipping-Pick(?:\.html)?$/);
    for(const kind of ["film","still"])assert.equal(v.media_paths[kind],optics+media[kind].file);
    verifySample(v.initial,"native");assert.equal(v.initial.index,data.hero);assert.equal(v.initial.seq,camera.still.seq);
    assert.deepEqual(v.original_pixels,camera.still.dimensions);assert.ok(v.film_paused_initially&&v.evidence_opened&&v.same_pose_movie&&v.still_restored);
    verifySample(v.movie_sample,"native");assert.ok(v.movie_sample.index>v.initial.index);
    assert.equal(Math.floor(v.presented_film_time_s*camera.film.fps+1e-6),v.movie_sample.index);
    assert.deepEqual(v.encoded_dimensions,camera.film.dimensions);assert.ok(v.pause_held);
    verifySample(v.flat,"native-flat");assert.equal(v.flat.phase,"CLEARANCE_HOLD");assert.equal(v.flat.index,data.cases["native-flat"].frames.length-1);
    verifyPlot(v.charts.native,"native");verifyPlot(v.charts.flat,"native-flat");
    verifySample(v.chart_tap,"native-flat");assert.ok(v.chart_tap.index>100&&v.chart_tap.index<400);
    assert.ok(v.flat_without_movie&&v.elevation_shown&&v.saw_side_playback);
    verifySample(v.placed,"native");assert.equal(v.placed.phase,"PLACED");
    assert.deepEqual(v.fleet,{selected:slot,orders:0,requests:0});assert.ok(v.trusted_actions>=5);
  }
  for(const name of ["desktop.jpg","phone.jpg","flat.jpg"]){
    assert.equal(hash(await readFile(path.join(output,name))),r.images[name],name);
  }
}
if(passive){await verify(JSON.parse(await readFile(receiptFile)));console.log("PASS saved Shipping F optical, native command, carton and visitor checks");process.exit(0);}
assert.ok(python&&chrome,"PYTHON CHROME [URL] [OUT] | --check | --check-public");
await mkdir(output,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
  receipt.browser=info.product;
  if(remote){
    receipt.public_media={};
    for(const [kind,file] of Object.entries(media)){
      const res=await fetch(new URL("../"+optics+file.file,source),{credentials:"omit"});assert.equal(res.status,200);
      receipt.public_media[kind]=hash(Buffer.from(await res.arrayBuffer()));assert.equal(receipt.public_media[kind],file.sha256);
    }
  }
  for(const [name,width,height,mobile] of [["desktop",1440,900,false],["phone",390,844,true]]){
    const v={width,height,emulated_touch:mobile};
    await cdp("Page.navigate",{url:"about:blank"});await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:mobile?2:1,mobile});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:mobile,maxTouchPoints:2});
    async function tapXY(xy){
      if(mobile){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[xy]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...xy});
    }
    async function tap(selector){
      const p=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e)return null;
        e.scrollIntoView({block:"center",inline:"center",behavior:"instant"});const b=e.getBoundingClientRect();
        const x=b.x+b.width/2,y=b.y+b.height/2;return e.contains(document.elementFromPoint(x,y))?{x,y}:null;})()`);
      assert.ok(p,selector+" is not visible or clickable");await tapXY(p);
    }
    async function photoPick(id){
      const point=rackSpots.find(s=>s.id===id).point;
      const p=await evaluate(`(()=>{targets.scrollIntoView({block:"center",behavior:"instant"});const at=new DOMPoint(...${JSON.stringify(point)}).matrixTransform(targets.getScreenCTM());return document.elementFromPoint(at.x,at.y)?.dataset.id===${JSON.stringify(id)}?{x:at.x,y:at.y}:null})()`);
      assert.ok(p,"Surveyed carton pixel is not visible: "+id);await tapXY(p);
    }
    async function keypress(id,key,code){
      await evaluate(`document.getElementById(${JSON.stringify(id)}).focus()`);
      for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key,code:key,windowsVirtualKeyCode:code});
    }
    async function screenshot(file){
      await evaluate("scrollTo(0,0);new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
      const img=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:92})).data,"base64");await writeFile(path.join(output,file),img);receipt.images[file]=hash(img);
    }
    const readDesk=`(()=>{const el=id=>document.getElementById(id), val=id=>el(id).textContent.trim(),c=el('heightCursor'),g=c.dataset;
      const number=id=>Number(val(id).match(/-?[\\d.]+/)[0]);
      return {key:el('desk').dataset.case,index:Number(el('desk').dataset.index),run:val('runId'),seq:number('seq'),
        phase:val('phase'),time:number('clock'),bottom:number('bottom'),fy:number('reachForce'),fz:number('mastForce'),
        clearance:number('clearance'),travel:number('travel'),lift:val('lift'),why:val('why'),
        graph:{index:+g.index,seq:+g.seq,t:+g.timeS,height:+g.heightMm,width:el('heightPlot').viewBox.baseVal.width,
          x:c.transform.baseVal.getItem(0).matrix.e,y:+c.querySelector('circle').getAttribute('cy')},
        reply:val('wire'),contacts:['left','right','donor','receiver'].map(k=>Number(el('contact-'+k).dataset.contact))};})()`;
    const snap=()=>evaluate(readDesk);
    async function readPlot(){
      const result=await evaluate(`(()=>{const p=document.getElementById('heightPlot'),d=p.dataset;
        return {key:d.case,width:p.viewBox.baseVal.width,axis:{min:+d.minMm,max:+d.maxMm,end:+d.endS},
          points:document.getElementById('heightTrace').getAttribute('points').split(' ').map(v=>v.split(',').map(Number))}})()`);
      const {points,...metrics}=result;
      return {...metrics,count:points.length,points_sha256:pointDigest(points)};
    }
    const rackURL=new URL("Shipping-Rack-Camera.html",source).href;
    await cdp("Page.navigate",{url:rackURL});await until(()=>evaluate("document.getElementById('photo')?.naturalWidth===3840"),"rack still");
    v.rack_pristine=await evaluate("stock.value===''&&detail.hidden&&"+visible("testedWorkcell"));
    await photoPick(other);await until(()=>evaluate("stock.value==="+JSON.stringify(other)),"other carton selected");
    v.other_has_no_physical_pick=!(await evaluate(visible("openPick")));
    await photoPick(slot);await until(()=>evaluate("stock.value==="+JSON.stringify(slot)),"registered test carton");
    v.slot_link=await evaluate(visible("openPick")+"&&document.getElementById('openPick').getAttribute('href')==='Shipping-Pick.html'");
    await tap("#openPick");await until(()=>evaluate("document.getElementById('desk')?.dataset.case==='native'"),"selected rack trial");
    v.entry_url=await evaluate("location.pathname.split('/').slice(-2).join('/')");v.entry_url="/"+v.entry_url;
    if(remote&&!mobile)Object.assign(receipt,await evaluate("("+publicSquareIdentity.toString()+")()"));
    await evaluate("window.pickActions=0;for(const t of ['click','keydown'])document.addEventListener(t,e=>{if(e.isTrusted)window.pickActions++},true);");
    await until(()=>evaluate("document.getElementById('still')?.naturalWidth===3840"),"4K still decoded");
    v.media_paths=await evaluate("Object.fromEntries([['film',movie],['still',still]].map(([k,e])=>{const p=new URL(e.currentSrc||e.src).pathname;return [k,p.slice(p.lastIndexOf('/results/')+1)]}))");
    v.initial=await snap();verifySample(v.initial,"native");v.charts={native:await readPlot()};v.original_pixels=await evaluate("[still.naturalWidth,still.naturalHeight]");
    v.film_paused_initially=await evaluate("movie.paused");await screenshot(name+".jpg");
    await tap("#filmView");await until(()=>evaluate("!movie.seeking&&movie.readyState>=2"),"same-pose movie frame");
    v.same_pose_movie=await evaluate(visible("movie")+"&&filmView.getAttribute('aria-pressed')==='true'&&Number(desk.dataset.index)==="+data.hero);
    await tap("#heroFrame");v.still_restored=await evaluate(visible("still")+"&&heroFrame.getAttribute('aria-pressed')==='true'&&Number(desk.dataset.index)==="+data.hero);
    await tap("#evidence > summary");v.evidence_opened=await evaluate("evidence.open&&"+visible("wire"));
    await tap("#evidence > summary");
    await tap("#play");await until(()=>evaluate("!movie.paused&&Number(desk.dataset.index)>"+(v.initial.index+2)),"movie clock advances actual samples");
    const presented=await evaluate(`new Promise(resolve=>movie.requestVideoFrameCallback((_,frame)=>
      requestAnimationFrame(()=>resolve({t:frame.mediaTime,sample:${readDesk}}))))`);
    await tap("#play");await until(()=>evaluate("movie.paused&&!movie.seeking"),"movie paused");
    v.movie_sample=presented.sample;v.presented_film_time_s=presented.t;v.encoded_dimensions=await evaluate("[movie.videoWidth,movie.videoHeight]");
    v.pause_held=await evaluate("new Promise(resolve=>{const saved=desk.dataset.index;setTimeout(()=>resolve(movie.paused&&desk.dataset.index===saved),150)})");
    await tap("#flat");await until(()=>evaluate("desk.dataset.case==='native-flat'&&desk.dataset.view!=='film'"),"original shelf refusal");
    v.flat_without_movie=await evaluate("movie.paused&&!"+visible("movie")+"&&!"+visible("still")+"&&(filmView.disabled||!"+visible("filmView")+")");
    v.elevation_shown=await evaluate(visible("elevation"));
    v.charts.flat=await readPlot();await tap("#heightPlot");v.chart_tap=await snap();
    await keypress("scrub","Home",36);await until(()=>evaluate("Number(desk.dataset.index)===0"),"scrub to initial hold");
    await tap("#play");await until(()=>evaluate("Number(desk.dataset.index)>2"),"separate refused-case replay");await tap("#play");v.saw_side_playback=true;
    await keypress("scrub","End",35);await until(()=>evaluate("Number(desk.dataset.index)===Number(scrub.max)"),"last refused sample");
    v.flat=await snap();if(!mobile)await screenshot("flat.jpg");
    await tap("#adapted");await keypress("scrub","End",35);await until(()=>evaluate("desk.dataset.case==='native'&&document.getElementById('phase').textContent.trim()==='PLACED'"),"final placed sample");
    v.placed=await snap();v.overflow=await evaluate("Math.max(0,document.documentElement.scrollWidth-innerWidth)");
    v.trusted_actions=await evaluate("window.pickActions");await tap("#openFleet");
    await until(()=>evaluate("window.squareFleetInspection?.().stock?.selected==="+JSON.stringify(slot)),"same carton in dispatch");
    v.fleet=await evaluate("(()=>{const s=squareFleetInspection();return {selected:s.stock.selected,orders:s.history.length,requests:s.stock.requests.length}})()");
    receipt.views[name]=v;
  }
  assert.deepEqual(exceptions,[]);
});
await verify(receipt);await writeFile(receiptFile,JSON.stringify(receipt,null,2)+"\n");
console.log("PASS Shipping F photo-to-workcell, two real native trials, movie synchronization, pointer/touch and keyboard");
