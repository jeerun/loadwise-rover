// No network or controller. Each screen reads its own recorded clock and original bodies.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";

const [engine, file, cache, out, size="1440x900", mode="test"]=process.argv.slice(2);
assert.ok(["chromium","webkit"].includes(engine) && file && out && cache && ["test","film"].includes(mode));
const [width,height]=size.split("x").map(Number);
const touch=width<960;
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const source=new URL("../results/endurance-v2/shipping-loaded-turn/",import.meta.url);
const check=JSON.parse(await readFile(join(cache,"index.json")));
const html=await readFile(resolve(file),"utf8");
const sets=[["direct-high","direct-low"],["direct-high-fine","direct-low-fine"],["native-high","native-low"]];
const index={}, data={}, packets={};
const note={schema:"loadwise-brake-check/1",engine,width,height,touch,html:sha(html),index:sha(await readFile(join(cache,"index.json"))),
  scope:"Six recorded Gazebo pad tests. Clocks aligned on each brake request. Desktop browser, emulated touch.",
  inspected:0,checks:[],images:{},errors:[],network:[]};
const rounded=(v,n)=>Math.abs(v)<.5*10**-n?(0).toFixed(n):v.toFixed(n);
const same=(x,y,eps=1e-11)=>assert.ok(Math.abs(x-y)<eps,"Value "+x+" differs from "+y);
for(const key of sets.flat()){
  const report=check.runs[key];
  const archive=await readFile(join(cache,key+".gz"));
  assert.equal(sha(archive),report.sha);
  const {meta,frames}=JSON.parse(gunzipSync(archive));
  index[key]=meta;data[key]=frames;
  const raw=async name=>{
    const bytes=await readFile(new URL(key+"/"+name,source));
    assert.equal(sha(bytes),meta.sources[name],name);
    return bytes;
  };
  const trial=JSON.parse(await raw("trial.json"));
  assert.equal(sha(await raw("trial.json")),report.trial);
  assert.equal(trial.run_id,meta.run);
  assert.equal(trial.files["contact-packets.json.gz"],meta.sources["contact-packets.json.gz"]);
  await raw("contact-packets.json.gz");
  const poses=JSON.parse(gunzipSync(await raw("poses.json.gz")));
  const [header,...lines]=(await raw("trace.csv")).toString().trim().split(/\r?\n/).map(s=>s.split(","));
  const rows=lines.map(line=>Object.fromEntries(header.map((k,j)=>[k,line[j]])));
  const wire=meta.mode==="QNX"?JSON.parse(gunzipSync(await raw("wire.json.gz"))):null;
  packets[key]=wire;
  assert.equal(poses.run_id,trial.run_id);
  assert.equal(meta.stop*20,Math.round(trial.stop_request_s*1000));
  assert.equal(frames.length,meta.last-meta.request+1);
  frames.forEach((f,j)=>{
    assert.equal(f.seq,meta.request+j);
    const r=rows[f.seq-1],p=poses.frames[f.seq-1];
    assert.equal(f.t,p.time_s);assert.equal(f.t,+r.time_s);
    assert.equal(f.phase,r.reason);
    for(const k of ["mast_m","speed_mps","requested_speed_mps","approved_speed_mps","roll_rad","pitch_rad","drive_force_n","mast_force_n"])
      assert.equal(f[k],Number(r[k]));
    assert.equal(f.pose.length,13);
    for(const [i,k] of meta.order.entries()){
      const [model,link]=k.split("/");
      const v=p.poses[model][poses.link_order[model].indexOf(link)];
      assert.deepEqual(f.pose[i],v);
    }
    for(const [i,k] of ["fl","fr","rl","rr"].entries()){
      const axle=poses.link_order.rover.indexOf("wheel_"+k);
      same(f.gap[i],1000*(p.poses.rover[axle][2]-meta.radii[k]-meta.floor));
    }
    if(wire)assert.deepEqual(f.wire,[wire[f.seq-1].request,wire[f.seq-1].command]);
    else assert.equal(f.wire,null);
    if(f.seq===meta.stop+14)assert.deepEqual(f.forces,report.marker_forces_n);
    note.inspected++;
  });
}
assert.equal(note.inspected,2267);
await mkdir(out);
const browser=await createRequire(import.meta.url)("playwright")[engine].launch(
  engine==="chromium"&&process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{});
// Playwright WebKit blocks even the file: navigation in offline mode. Block
// network schemes from the outset and set offline immediately after opening.
const page=await browser.newPage({viewport:{width,height},offline:engine==="chromium",hasTouch:touch,reducedMotion:"reduce"});
await page.route(/^(https?|wss?):/i,route=>route.abort("internetdisconnected"));
page.on("pageerror",err=>note.errors.push(err.message));
page.on("request",req=>{if(/^https?:/.test(req.url()))note.network.push(new URL(req.url()).origin)});
page.on("console",e=>{if(e.type()==="error")note.errors.push(e.text().slice(0,240))});
const locator=sel=>page.locator(sel);
const hit=async sel=>touch?locator(sel).tap():locator(sel).click();
const ready=async set=>{
  await page.waitForFunction(set=>document.querySelector("#app").getAttribute("aria-busy")==="false"&&
    document.querySelector("[data-set='"+set+"']").getAttribute("aria-pressed")==="true"||
    !document.getElementById("error").hidden,set);
  assert.equal(await locator("#error").innerText(),"");
  assert.equal(await locator("#noweb").isVisible(),false);
};
const photo=async id=>{
  await page.evaluate(()=>new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(()=>ok()))));
  const bytes=await page.screenshot({type:"jpeg",quality:92,fullPage:true});
  assert.ok(bytes.length>13000);
  await writeFile(join(out,id+".jpg"),bytes);note.images[id]=sha(bytes);
};
const skip=async pos=>locator("#seek").evaluate((e,pos)=>{
  e.value=pos;e.dispatchEvent(new Event("input",{bubbles:true}));
},pos);
const chart=async()=>sha(await locator("#plot").evaluate(e=>e.toDataURL()));
async function sizeCheck(){
  const wrong=await page.evaluate(()=>[...document.querySelectorAll(
    "body,header,main,article,button,select,#comparison,.data,.head,.profile,footer,dialog[open],#buttons,.legend,.plotHead"
  )].filter(e=>e.offsetWidth&&e.scrollWidth>e.clientWidth+2).map(e=>[e.id||e.className||e.tagName,e.scrollWidth,e.clientWidth]));
  assert.deepEqual(wrong,[]);
}
async function verify(set,offset,tire=2){
  const obs=await page.evaluate(()=>{
    const graph=document.querySelector("#world");
    return {pose:JSON.parse(graph.dataset.poses),offset:+document.querySelector("#seek").value,
      draw:window.lastDrawn.slice(-2),cards:Array.from(document.querySelectorAll("article"),a=>{
        const get=id=>a.querySelector("[data-id='"+id+"']");
        return {fields:Object.fromEntries(["time","phase","mast","speed","label","gap"].map(k=>[k,get(k).textContent])),
          rows:Array.from(a.querySelectorAll(".tire"),r=>[r.getAttribute("aria-pressed"),r.children[1].textContent,r.children[2].textContent]),
          profile:+get("profile").dataset.gap,scale:+get("profile").dataset.px};
      })};
  });
  assert.equal(obs.offset,offset);
  assert.equal(obs.draw.length,2);
  const test={offset,tire,source:[]};
  for(const [i,k] of sets[set].entries()){
    const {run,order,stop,request}=index[k],row=data[k][stop-request+offset];
    assert.equal(obs.pose[i].run,run);assert.equal(obs.pose[i].seq,row.seq);
    const {fields,rows,profile,scale}=obs.cards[i];
    assert.equal(fields.time,row.t.toFixed(2)+" s");
    assert.equal(fields.phase,row.phase.replace("HOST_","").replaceAll("_"," "));
    assert.equal(fields.mast,rounded(row.mast_m,3)+" m");assert.equal(fields.speed,rounded(row.speed_mps,2)+" m/s");
    assert.equal(fields.gap,rounded(row.gap[tire],3)+" mm");assert.equal(profile,row.gap[tire]);
    assert.ok(scale>0);
    assert.equal(rows.length,4);
    rows.forEach(([picked,gap,force],j)=>{
      assert.equal(picked,String(j===tire));
      assert.equal(gap,rounded(row.gap[j],3));
      assert.equal(force,row.forces[j]===null?"—":row.forces[j].toFixed(1));
    });
    assert.equal(Object.keys(obs.draw[i]).length,13);
    order.forEach((id,j)=>{
      const obj=obs.draw[i][id];
      assert.equal(obj.length,7,id);
      row.pose[j].forEach((v,d)=>same(v,obj[d]));
    });
    test.source.push([k,row.seq,row.t,row.gap[tire],row.forces[tire]]);
  }
  same(obs.cards[0].scale,obs.cards[1].scale);
  note.checks.push(test);
  return obs;
}
try{
  await page.goto(pathToFileURL(resolve(file)).href);
  await page.context().setOffline(true);
  await ready(0);
  await page.evaluate(()=>{
    window.lastDrawn=[];
    const original=THREE.Scene.prototype.onBeforeRender;
    THREE.Scene.prototype.onBeforeRender=function(...args){
      if(this.children.some(o=>o.name==="rover/base")){
        const actors=this.children.filter(o=>o.name.includes("/"));
        window.lastDrawn.push(Object.fromEntries(actors.map(o=>[o.name,o.position.toArray().concat(o.quaternion.toArray())])));
        if(window.lastDrawn.length>2)window.lastDrawn.shift();
      }
      return original.call(this,...args);
    };
  });
  await skip(14);
  const first=await verify(0,14);await sizeCheck();
  await photo("compare");
  const digest=await chart();
  await locator("#seek").focus();
  await page.keyboard.press("ArrowRight");await verify(0,15);
  await page.keyboard.press("ArrowLeft");await verify(0,14);
  assert.equal(await chart(),digest);
  if(await locator("#allTires").isVisible())await hit("#allTires");
  await sizeCheck();
  await hit("#tires");await verify(0,14);await photo("wheel");
  await hit("#simple");await verify(0,14);
  await hit("#reset");
  const view=locator("article .scene").first();
  await view.scrollIntoViewIfNeeded();
  const box=await view.boundingBox();
  const x=box.x+box.width*.5,y=box.y+box.height*.45;
  await page.mouse.move(x,y);await page.mouse.down();
  await page.mouse.move(x-90,y+35,{steps:3});await page.mouse.up();
  await page.waitForTimeout(160);
  const rotated=await verify(0,14);
  assert.notDeepEqual(rotated.pose[0].eye,first.pose[0].eye);
  assert.notDeepEqual(rotated.pose[1].eye,first.pose[1].eye);
  await hit("#reset");
  assert.deepEqual((await verify(0,14)).pose,first.pose);
  for(const set of [0,1,2]){
    if(set){await hit("[data-set='"+set+"']");await ready(set)}
    for(const n of [-200,-32,-1,0,1,13,14,15,17,54,75]){
      await skip(n);await verify(set,n);
    }
    await hit("#brake");await verify(set,0);
    await hit("#peak");
    const best=check.runs[sets[set][0]];
    await verify(set,best.peak_seq-best.stop);
    await skip(14);
    for(const j of [0,3,1,2]){
      await locator("article").nth(j%2).locator(".tire").nth(j).click();
      await verify(set,14,j);
    }
    await sizeCheck();
    if(set===2){
      await photo("qnx");
      await hit("#info");
      const detail=await locator("#body").textContent();
      for(const k of sets[set]){
        const row=packets[k][index[k].stop+13];
        assert.ok(detail.includes(row.request)&&detail.includes(row.command));
      }
      await page.keyboard.press("Escape");
      await hit("#hold");
      for(const [id,j] of [[0,75],[1,380],[2,685],[3,686]]){
        await locator("#body button").nth(id).click();
        const body=await locator("#body").textContent(), row=packets["native-high"][j-1];
        assert.ok(body.includes(row.request)&&body.includes(row.command),row.command);
      }
      await sizeCheck();await photo("admit");
      await hit("#close");
    }
  }
  await hit("[data-set='0']");await ready(0);
  await hit("#play");
  await page.waitForFunction(()=>+document.querySelector("#seek").value<0);
  await hit("#play");
  const held=Number(await locator("#seek").inputValue());
  await page.waitForTimeout(220);
  await verify(0,held);
  await hit("#play");
  await page.waitForFunction(n=>+document.querySelector("#seek").value>n,held);
  await hit("#brake");await verify(0,0);
  await hit("#turn");
  await page.waitForFunction(()=>+document.querySelector("#seek").value===75);
  await verify(0,75);
  const links=await page.evaluate(()=>Array.from(document.querySelectorAll("header a"),e=>e.getAttribute("href")));
  assert.deepEqual(links,["https://loadwiserover.com/","LoadWise-Wheel-Loads.html",
    "https://loadwiserover.com/?relay=F-N2-L3-B5&view=brake"]);
  if(mode==="film"){
    await hit("#watch");
    note.movie=await page.evaluate(async()=>{
      const el=document.querySelector("video");
      el.muted=true;
      await el.play();el.pause();
      const track=el.querySelector("track").track;
      track.mode="hidden";
      const near=async t=>{
        await new Promise((yes,no)=>{
          el.onseeked=yes;el.onerror=no;el.currentTime=t;
        });
      };
      await near(29);
      for(let k=0;k<150&&!track.cues?.length;k++)await new Promise(r=>setTimeout(r,20));
      const captions=Array.from(track.cues||[],c=>c.text);
      await near(57);
      return [el.videoWidth,el.videoHeight,Math.round(el.duration*30),captions.length,captions[0]];
    });
    assert.deepEqual(note.movie,[1920,1080,1780,16,"Could this truck tip over?"]);
    await hit("#close");
    // The dialog's native close event runs in a later task. Wait for the
    // listener to release media, then check both DOM removal and focus.
    await locator("video").waitFor({state:"detached"});
    assert.equal(await locator("video").count(),0);
    assert.equal(await page.evaluate(()=>document.activeElement?.id),"watch");
  }
  // Damage one bound payload in memory only. No overwritten files or sensor edits.
  const bad=await browser.newPage({offline:engine==="chromium"});
  await bad.route(/^(https?|wss?):/i,route=>route.abort("internetdisconnected"));
  await bad.goto(pathToFileURL(resolve(file)).href);
  await bad.context().setOffline(true);
  await bad.waitForSelector("#app[aria-busy=false]");
  await bad.evaluate(()=>{
    const script=document.querySelector("#trial-direct-low-fine");
    script.textContent="AAAA"+script.textContent.slice(4);
    document.querySelector("[data-set='1']").click();
  });
  await bad.waitForSelector("#error:not([hidden])");
  assert.match(await bad.locator("#error").textContent(),/digest does not match/);
  await bad.close();note.rejected=true;
  assert.deepEqual(note.errors,[]);assert.deepEqual(note.network,[]);
  console.log("PASS",engine,width,height,note.inspected,"verified source frames",note.checks.length,"paired visits");
  note.pass=true;
}finally{
  await browser.close();
  await writeFile(join(out,"check.json"),JSON.stringify(note,null,2)+"\n");
}
