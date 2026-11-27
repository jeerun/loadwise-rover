// Compare values visible in Chromium with the native journals and Gazebo traces on disk.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const [python,chrome,url,external]=process.argv.slice(2);
const remote=python==="--check-public"||Boolean(url?.startsWith("https://"));
const check=python==="--check"||python==="--check-public";
const archive=resolve("results/endurance-v2/twin-mobile-pick");
const optics=resolve("results/endurance-review/twin-mobile-pick");
const page=resolve("submission/Twin-Mobile-Pick.html");
const out=external||join(optics,"browser",remote?"online":"offline");
const sha=data=>createHash("sha256").update(data).digest("hex");
const json=async path=>JSON.parse(await readFile(path));
const source={};
for(const [key,name] of [["aligned","native"],["offset","native-offset"]]){
  const dir=join(archive,name), [head,...lines]=(await readFile(join(dir,"trace.csv"),"utf8")).trim().split(/\r?\n/);
  const cols=head.split(",");
  source[key]={rows:lines.map(line=>Object.fromEntries(line.split(",").map((v,i)=>[cols[i],v]))),
    wire:JSON.parse(gunzipSync(await readFile(join(dir,"wire.json.gz")))),
    trial:await json(join(dir,"trial.json")),camera:await json(join(optics,name,"camera.json"))};
}
const record={schema:"loadwise-mobile-pair-browser/2",page_sha256:sha(await readFile(page)),
  source:remote?url:"submission/Twin-Mobile-Pick.html",views:{},images:{}};
const phase={CHECK:"Checking",APPROACH:"Approach",LIFT:"Lift",CARRY:"Carry",LOWER:"Lower",WITHDRAW:"Withdraw",PARKED:"Parked",OFFSET_HOLD:"Offset hold"};
const action={CHECK:"Checking",APPROACH:"Approaching",LIFT:"Lifting",CARRY:"Carrying",LOWER:"Lowering",WITHDRAW:"Withdrawing",PARKED:"Parked",OFFSET_HOLD:"Holding"};
const fmt=(num,unit)=>Number(num).toFixed(1).replace(/^-0\.0$/,"0.0")+" "+unit;
function verifySample(s){
  const ref=source[s.key], row=ref.rows[s.index], packet=ref.wire[s.index];
  assert.equal(s.run,ref.trial.run_id);
  assert.equal(s.seq,packet.seq);assert.equal(s.t,Number(row.time_s));assert.equal(s.index+1,s.seq);
  assert.equal(s.recorded.split("\n")[1],packet.command);
  assert.ok(s.recorded.includes("QNX 8.0.0 x86_64 virtual machine")&&s.recorded.includes("Motion and contact: Gazebo simulation"));
  assert.ok(s.recorded.includes(ref.trial.files["world.sdf"])&&s.recorded.includes(ref.trial.files["wire.json.gz"]));
  assert.equal(s.clock,s.t.toFixed(2)+" s");assert.equal(s.range,String(s.index));
  assert.equal(s.visible,s.view);assert.equal(s.chartRows.length,2);assert.deepEqual(s.chartRows,[ref.rows.length,ref.rows.length]);
  for(const [i,b] of ["a","b"].entries()){
    const status=row[b+"_phase"], height=Math.round(Number(row[b+"_bottom_m"])*1000);
    const lateral=Math.abs(Number(ref.rows[0][b+"_pallet_y_m"])-Number(source.aligned.rows[0][b+"_pallet_y_m"]));
    assert.deepEqual(s.decisions[i],["Truck "+b.toUpperCase(),action[status],status==="OFFSET_HOLD"?
      Math.round(lateral*1000)+" mm off the fork line":height>0?"Pallet "+height+" mm above floor":"Pallet at floor level"]);
    assert.equal(s.pins[i].visible,s.view==="still");
    if(s.view==="still"){
      const [[left,top],[right]]=ref.camera.actors["forklift_"+b].image_bounds_uv;
      assert.ok(Math.abs(s.pins[i].x-(left+right)/2)<.002 && Math.abs(s.pins[i].y-top)<.002,"Pin must mark the recorded truck's bounds");
    }
    assert.deepEqual(s.lanes[i],[phase[row[b+"_phase"]],fmt(Number(row[b+"_bottom_m"])*1000,"mm"),fmt(row[b+"_drive_n"],"N"),fmt(row[b+"_mast_n"],"N")]);
    assert.equal(s.heights[i],(142-117*Number(row[b+"_bottom_m"])/.2).toFixed(5));
  }
}
async function verify(r){
  assert.equal(r.page_sha256,record.page_sha256);assert.equal(r.schema,record.schema);
  if(remote){assert.ok(r.source.startsWith("https://"));assert.equal(r.application_html_sha256,r.page_sha256);}
  for(const [name,width] of [["desktop",1440],["phone",390]]){
    const v=r.views[name];assert.equal(v.width,width);assert.ok(v.fits&&v.trusted&&v.played);
    assert.deepEqual(v.links,["Fleet-Orders.html","Twin-Lifts.html"]);assert.deepEqual(v.images,["aligned","offset"].map(k=>source[k].camera.web_view.sha256));
    for(const s of Object.values(v.samples))verifySample(s);
    assert.equal(v.samples.initial.key,name==="desktop"?"aligned":"offset");
    assert.equal(v.samples.other.seq,v.samples.initial.seq);assert.equal(v.samples.initial.seq,source.aligned.camera.seq);
    assert.notEqual(v.samples.other.key,v.samples.initial.key);assert.equal(v.samples.initial.view,"still");
    assert.equal(v.samples.carry.view,"plan");assert.equal(v.samples.carry.lanes[0][0],"Carry");
    assert.equal(v.samples.parked.lanes[0][0],"Parked");assert.equal(v.samples.last.seq,source.aligned.rows.length);
    assert.equal(v.samples.parked.lanes[1][0],"Offset hold");assert.equal(v.samples.last.view,"plan");
    assert.equal(v.samples.first.seq,1);assert.equal(v.samples.restored.seq,source.offset.camera.seq);
    assert.ok(v.samples.restored.view==="still"&&v.samples.restored.key==="offset");
    assert.deepEqual(v.initialOverview,{image:true,states:true,details:true,switches:true});
    assert.equal(v.evidenceFocus,"evidenceTitle");assert.ok(v.evidenceOpen);
    assert.ok(v.caseAnnouncement.includes("seconds. Truck A Carrying. Truck B "));
    assert.equal(sha(await readFile(join(out,name+".jpg"))),r.images[name+".jpg"]);
  }
  assert.ok(r.fitsAt320);assert.equal(sha(await readFile(join(out,"plan.jpg"))),r.images["plan.jpg"]);
}
if(check){await verify(await json(join(out,"browser.json")));console.log("PASS saved paired-transfer browser evidence");process.exit(0);}
assert.ok(python&&chrome,"PYTHON CHROME [HTTPS_URL] [OUT], --check or --check-public");
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
  record.browser=info.product;
  for(const [label,width,height,touch] of [["desktop",1440,900,false],["phone",390,844,true]]){
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch,maxTouchPoints:2});
    const target=new URL(url||pathToFileURL(page).href);
    if(touch)target.searchParams.set("case","offset");
    await cdp("Page.navigate",{url:target.href});await until(()=>evaluate("!!window.twinMobileInspection"),"ready recorded trial",30000);
    if(remote&&!touch)Object.assign(record,await evaluate("("+publicSquareIdentity.toString()+")()"));
    const v={width,height,samples:{}};record.views[label]=v;
    await evaluate("window.trustedInputs=[];document.addEventListener('click',e=>{if(e.isTrusted)trustedInputs.push(e.target.id)},true)");
    const sample=()=>evaluate(`(()=>{const g=id=>document.getElementById(id);
      const image=g("still").getBoundingClientRect();
      return {...twinMobileInspection(),recorded:g("recorded").textContent,clock:g("clock").textContent,range:g("seek").value,
        decisions:["A","B"].map(b=>{const el=g("decision"+b);return ["h3","[data-state]","[data-detail]"].map(sel=>el.querySelector(sel).textContent)}),
        pins:["A","B"].map(b=>{const box=g("pin"+b).getBoundingClientRect();return box.height>0?
          {visible:true,x:((box.left+box.right)/2-image.left)/image.width,y:(box.bottom+7-image.top)/image.height}:{visible:false}}),
        visible:g("still").getBoundingClientRect().height>0&&g("plan").getBoundingClientRect().height===0?"still":
          g("plan").getBoundingClientRect().height>0&&g("still").getBoundingClientRect().height===0?"plan":"ambiguous",
        chartRows:[...g("chart").querySelectorAll("polyline")].map(l=>l.points.numberOfItems),
        heights:[...g("chart").querySelectorAll("circle")].map(c=>(+c.getAttribute("cy")).toFixed(5)),
        lanes:[...document.querySelectorAll(".lane")].map(l=>[l.querySelector(".phase").textContent,...[...l.querySelectorAll("dd")].map(d=>d.textContent)])};})()`);
    const capture=async label=>{v.samples[label]=await sample();verifySample(v.samples[label]);};
    const photo=()=>evaluate(`(async()=>{const img=document.getElementById("still");await img.decode();
      if(img.naturalWidth!==1440||img.naturalHeight!==810)throw Error("Lost registered photo");
      return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",await(await fetch(img.src)).arrayBuffer())),b=>b.toString(16).padStart(2,'0')).join("");})()`);
    const fits=()=>evaluate("document.documentElement.scrollWidth<=innerWidth+1");
    async function tap(id){
      const point=await evaluate(`(()=>{const el=document.getElementById(${JSON.stringify(id)});el.scrollIntoView({block:'center',behavior:'instant'});
        const b=el.getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2;return el.contains(document.elementFromPoint(x,y))?{x,y}:null})()`);
      assert.ok(point,"reachable "+id);
      if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});}
      else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,button:"left",clickCount:1,...point});
    }
    async function screen(name){
      await evaluate("scrollTo(0,0)");const b=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");
      await writeFile(join(out,name+".jpg"),b);record.images[name+".jpg"]=sha(b);
    }
    await capture("initial");const firstPhoto=await photo();await screen(label);
    v.initialOverview=await evaluate(`(()=>{function visible(el){const r=el.getBoundingClientRect();return r.width>0&&r.height>0&&r.top>=0&&r.bottom<=innerHeight&&r.left>=0&&r.right<=innerWidth;}
      const all=s=>[...document.querySelectorAll(s)].every(visible);
      return {image:visible(document.getElementById("still")),states:all(".decision [data-state]"),details:all(".decision [data-detail]"),switches:all(".switch button")};})()`);
    v.links=await evaluate("[...document.querySelectorAll('nav a')].map(a=>a.getAttribute('href'))");
    await tap(touch?"aligned":"offset");await capture("other");const secondPhoto=await photo();
    v.caseAnnouncement=await evaluate("document.querySelector('[role=status]').textContent");
    v.images=touch?[secondPhoto,firstPhoto]:[firstPhoto,secondPhoto];
    if(touch)await tap("offset");
    await tap("jumpCARRY");await capture("carry");if(!touch)await screen("plan");
    await tap("play");await until(()=>evaluate("twinMobileInspection().seq>"+v.samples.carry.seq),"running playback");
    await tap("play");v.played=await evaluate("!twinMobileInspection().playing");
    await tap("jumpPARKED");await capture("parked");
    async function press(key,code){await evaluate("document.getElementById('seek').focus()");
      for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key,code:key,windowsVirtualKeyCode:code});}
    await press("End",35);await capture("last");await press("Home",36);await capture("first");
    await tap("lens");await capture("restored");
    await tap("commandJump");v.evidenceFocus=await evaluate("document.activeElement.id");v.evidenceOpen=await evaluate("document.getElementById('evidence').open");
    v.trusted=await evaluate("['play','jumpCARRY','jumpPARKED','lens'].every(id=>trustedInputs.includes(id))");
    v.fits=await fits();
    if(touch){await cdp("Emulation.setDeviceMetricsOverride",{width:320,height:700,deviceScaleFactor:1,mobile:true});record.fitsAt320=await fits();}
  }
  assert.deepEqual(exceptions,[]);
});
await verify(record);await writeFile(join(out,"browser.json"),JSON.stringify(record,null,2)+"\n");
console.log("PASS both native cases, matched cameras, chart markers, touch/pointer, keyboard, and recorded commands");
