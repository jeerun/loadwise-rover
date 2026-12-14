// Check the delivered map, including handoff holds, real WebGL link poses,
// lazy source reads and the recorded/estimated boundary. No guest required.
// node operator_ui/check_reach_lens.mjs chromium|webkit URL OUTPUT [WIDTHxHEIGHT]
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";
import {gunzipSync} from "node:zlib";
import {testClock} from "./fleet_review_clock.mjs";

const [engine,root,out,size="1440x900"]=process.argv.slice(2);
assert.ok(out&&root.endsWith("/"));
const [width,height]=size.split("x").map(Number), touch=width<900;
const local=["localhost","127.0.0.1"].includes(new URL(root).hostname);
const runner=createRequire(import.meta.url)("playwright")[engine];
const browser=await runner.launch(engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{}), files=new Set();
const sha=b=>createHash("sha256").update(b).digest("hex");
const near=(a,b,d=1e-8)=>assert.ok(Math.abs(a-b)<d,a+" differs from "+b);
const item="F-N2-L3-B5", id="#rackRelay ", study="results/endurance-v2/shipping-loaded-turn/";
const read=async f=>readFile(new URL("../"+study+f,import.meta.url));
const doc=async f=>JSON.parse(gunzipSync(await read(f)));
const note={schema:"loadwise-reach-lens/1",root,engine,version:browser.version(),width,height,touch,
  scope:"Browser simulation with fixed delivery clock. Three independent Gazebo recordings. Viewport emulation only.",
  started_utc:new Date().toISOString(),images:{},poses:[],pairs:[],events:[],errors:[]};
await mkdir(out,{recursive:true});
const page=await browser.newPage({viewport:{width,height},isMobile:touch,hasTouch:touch,reducedMotion:"reduce"});
const request=async f=>{
  const response=await page.request.get(new URL(f,root).href);
  assert.ok(response.ok(),f+" unavailable");return response.body();
};
page.on("request",r=>{
  if(!["GET","HEAD"].includes(r.method()))note.errors.push("Unexpected "+r.method());
  const {pathname}=new URL(r.url());
  if(pathname.includes(study))files.add(pathname.split(study)[1]);
});
page.on("pageerror",e=>note.errors.push(String(e).slice(0,220)));
page.on("response",r=>{
  const path=new URL(r.url()).pathname;
  if(local&&path==="/api/square/status"&&r.status()===404)return;
  if(r.status()>=400)note.errors.push(r.status()+" "+path);
});
const el=s=>page.locator(id+s);
const click=s=>touch?el(s).tap():el(s).click();
const text=s=>el(s).innerText();
const state=()=>page.evaluate(()=>window.factoryWorkcells.inspection().direct_delivery);
const eq=async(s,v)=>assert.equal(await text(s),v,s);
const until=async(s,v)=>page.waitForFunction(([k,x])=>document.querySelector(k)?.textContent===x,[id+s,v]);
const pose=()=>page.evaluate(()=>window.lastReachFrame);
const ready=async()=>{
  await page.waitForSelector("#rackRelay[open]");
  await page.waitForFunction(()=>window.opticsClock?.matched>2&&
    window.fleetVehicleCameraScene().world.getObjectByName("F-RT/fork")?.children.length>0);
  await page.evaluate(()=>{
    // Observe the last frame sent to the renderer. Never move a node or
    // replace the simulation's camera or its input history.
    const show=window.renderRackRelay;
    const {Vector4,Vector2}=window.fleetVehicleCameraScene().T;
    window.renderRackRelay=(gl,cam)=>{
      const render=gl.render,batch=[],insets=[];
      const scan=()=>[gl.getScissorTest(),...gl.getScissor(new Vector4()).toArray(),
        ...gl.getViewport(new Vector4()).toArray(),gl.toneMappingExposure];
      const before=scan();
      gl.render=function(scene,...args){
        const r=render.call(gl,scene,...args);
        if(scene.name==="F-RT balance"&&scene.visible){
          const values={};
          for(const node of scene.children)if(node.name&&node.visible)
            values[node.name]=node.position.toArray().concat(node.quaternion.toArray());
          window.lastReachFrame=values;
          if(gl.getScissorTest())batch.push({values,viewport:gl.getViewport(new Vector4()).toArray(),
            clip:gl.getScissor(new Vector4()).toArray(),matrix:args[0].projectionMatrix.toArray(),
            rotation:args[0].quaternion.toArray()});
        }else if(batch.length&&scene.children.some(n=>n.name==="F-RT/wheel_rl")){
          const wheel=scene.getObjectByName("F-RT/wheel_rl");
          insets.push({height:wheel.position.z,rotation:wheel.quaternion.toArray(),span:args[0].top-args[0].bottom});
        }
        return r;
      };
      try{return show(gl,cam);}finally{
        gl.render=render;
        window.reachPair=batch.length?{batch,before,after:scan(),insets,size:gl.getSize(new Vector2()).toArray()}:null;
      }
    };
  });
};
async function capture(name){
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
  const bytes=await page.screenshot({type:"jpeg",quality:93,path:join(out,name+".jpg")});
  const stats=await page.evaluate(async data=>{
    const image=new Image();image.src="data:image/jpeg;base64,"+data;await image.decode();
    const view=document.querySelector("#rackRelay .relayViewport").getBoundingClientRect();
    const c=document.createElement("canvas");c.width=100;c.height=80;
    const ctx=c.getContext("2d");
    ctx.drawImage(image,view.x+view.width*.27,view.y+view.height*.17,view.width*.46,view.height*.65,0,0,100,80);
    const raw=ctx.getImageData(0,0,100,80).data,bins=new Set();
    for(let i=0;i<raw.length;i+=4)bins.add((raw[i]>>4)*256+(raw[i+1]>>4)*16+(raw[i+2]>>4));
    const overflow=[document.documentElement,...document.querySelectorAll("#rackRelay,#rackRelay .balanceBody,#reachPanel,#rackRelay .relayBody")]
      .filter(el=>el.clientWidth&&el.scrollWidth>el.clientWidth+1).map(el=>[el.className||el.id,el.clientWidth,el.scrollWidth]);
    return {bins:bins.size,overflow};
  },bytes.toString("base64"));
  assert.deepEqual(stats.overflow,[],name+" overflow");
  assert.ok(stats.bins>16,name+" empty camera "+stats.bins);
  note.images[name]={sha256:sha(bytes),colours:stats.bins};
  assert.deepEqual(note.errors,[]);
}
async function compare(key,seq){
  const source=await doc(key+"/poses.json.gz");
  const sample=source.frames[seq-1], rover=source.link_order.rover;
  await until("[data-t]",sample.time_s.toFixed(2)+" s");
  await page.waitForFunction(z=>window.lastReachFrame?.["F-RT/fork"]?.[2]===z,
    sample.poses.rover[rover.indexOf("fork")][2]);
  const frame=await pose();
  const comparePose=(key,expected)=>{
    assert.equal(frame[key]?.length,7,key);
    expected.forEach((n,i)=>near(frame[key][i],n,1e-10));
  };
  rover.forEach((k,i)=>comparePose("F-RT/"+k,sample.poses.rover[i]));
  comparePose(item,sample.poses.selected_carton[0]);
  comparePose("F-RT rack pallet",sample.poses.pallet[0]);
  const gaps=(await el(".tireReadings td").allInnerTexts()).map(Number);
  const trial=JSON.parse(await read(key+"/trial.json"));
  const radius=JSON.parse(await read("../shipping-pallet-matrix/plan.json")).wheel_radius_m;
  assert.equal(source.run_id,trial.run_id);
  assert.equal(gaps.length,4);
  ["fl","fr","rl","rr"].forEach((k,i)=>near(gaps[i],(sample.poses.rover[rover.indexOf("wheel_"+k)][2]-radius)*1000,.000501));
  assert.equal(await text("[data-macro-number]"),gaps[2].toFixed(3)+" mm");
  const packet=await text("[data-packet]");
  if(key==="native-high")assert.equal(packet,(await doc(key+"/wire.json.gz"))[seq-1].command);
  note.poses.push({key,run:source.run_id,seq,time:sample.time_s,links:rover.length+2,gaps,packet});
}
const pairSources=await Promise.all(["direct-high","direct-low"].map(async key=>({
  track:await doc(key+"/poses.json.gz"),trace:(await read(key+"/trace.csv")).toString().trim().split(/\r?\n/).map(s=>s.split(","))
})));
const radius=JSON.parse(await read("../shipping-pallet-matrix/plan.json")).wheel_radius_m;
const graphPaths=()=>el(".brakePlot").evaluate(svg=>["","low-"].map(prefix=>{
  const find=id=>svg.querySelector("[data-"+prefix+id+"]");
  return {x:+find(prefix?"dot":"current-dot").getAttribute("cx"),y:+find(prefix?"dot":"current-dot").getAttribute("cy"),
    points:find("curve").getAttribute("d").slice(1).split("L").map(p=>p.split(" ").map(Number))};
}));
async function paired(seq,zoom=false){
  const time=pairSources[0].track.frames[seq-1].time_s;
  await until("[data-t]",time.toFixed(2)+" s");
  await page.waitForFunction(({z,zoom})=>window.reachPair?.batch?.length===2&&
    window.reachPair.batch.every((v,i)=>v.values["F-RT/fork"]?.[2]===z[i])&&
    (!zoom||window.reachPair.insets.length===2),{z:pairSources.map(s=>s.track.frames[seq-1].poses.rover[s.track.link_order.rover.indexOf("fork")][2]),zoom});
  const {batch,before,after,insets,size}=await page.evaluate(()=>window.reachPair);
  assert.deepEqual(after,before,"Viewport, scissor or exposure leaked");
  assert.equal(batch.length,2);
  assert.equal(insets.length,zoom?2:await el(".testContact svg:visible").count());
  const [w,h]=size, split=Math.floor(w/2);
  const states=[];
  for(const [i,{track,trace}] of pairSources.entries()){
    const {values,viewport,clip,rotation,matrix}=batch[i];
    assert.deepEqual(viewport,i?[split,0,w-split,h]:[0,0,split,h]);
    assert.deepEqual(clip,viewport);
    assert.deepEqual(matrix,batch[0].matrix);
    rotation.forEach((v,j)=>near(v,batch[0].rotation[j]));
    const {poses,time_s}=track.frames[seq-1],ids=track.link_order.rover;
    assert.equal(time_s,time);
    const same=(name,p)=>p.forEach((v,j)=>near(values[name][j],v,1e-10));
    ids.forEach((name,j)=>same("F-RT/"+name,poses.rover[j]));
    same(item,poses.selected_carton[0]);same("F-RT rack pallet",poses.pallet[0]);
    const wheel=poses.rover[ids.indexOf("wheel_rl")];
    if(insets.length){
      near(insets[i].height,wheel[2],1e-10);
      near(insets[i].span,.046);
      insets[i].rotation.forEach((v,j)=>near(v,wheel[3+j],1e-10));
    }
    const field=k=>trace[seq][trace[0].indexOf(k)];
    const actual={id:track.run_id,links:ids.length+2,
      gap_mm:parseFloat(await text("[data-gap-"+i+"]")),speed_mps:parseFloat(await text("[data-velocity-"+i+"]")),
      stroke_m:parseFloat(await text("[data-fork-"+i+"]"))};
    assert.equal(await text("[data-lift-"+i+"]"),await text("[data-gap-"+i+"]"));
    assert.equal(await text("[data-level-"+i+"]"),await text("[data-fork-"+i+"]"));
    near(actual.gap_mm,(wheel[2]-radius)*1000,.000501);
    near(actual.stroke_m,+field("mast_m"),.000501);
    near(actual.speed_mps,+field("speed_mps"),.00501);
    await eq("[data-packet]","Host · #"+seq+" "+field("reason")+" "+(+field("requested_speed_mps")).toFixed(2)+" m/s");
    states.push(actual);
  }
  const chart=await graphPaths();
  const frames=pairSources.map(({track:t})=>t.frames.slice(74,350).map(sample=>
    (sample.poses.rover[t.link_order.rover.indexOf("wheel_rl")][2]-radius)*1000));
  const lo=Math.min(0,...frames.flat()),hi=Math.ceil(Math.max(...frames[0])*2)/2;
  for(const [i,series] of chart.entries()){
    assert.equal(series.points.length,frames[i].length);
    series.points.forEach(([x,y],j)=>{
      near(x,4+292*j/(frames[i].length-1),.00501);
      near(y,88-80*(frames[i][j]-lo)/(hi-lo),.00501);
      if(j===seq-75){near(series.x,x,.00501);near(series.y,y,.00501);}
    });
  }
  note.pairs.push({seq,time,states,points:chart[0].points.length,insets:insets.length,zoom});
}
// Independent check using the two support basis vectors in world space.
// The roll channel comes directly from the simulator trace.
function measured(key,{track,trace}){
  const roll=trace[0].indexOf("roll_rad");
  const samples=track.frames.slice(74,350);
  if(key==="roll")return samples.map(({seq})=>Math.abs(Number(trace[seq][roll]))*180/Math.PI);
  const local=({poses:p})=>{
    const [base,load]=key==="pallet"?[p.rover[track.link_order.rover.indexOf("fork")],p.pallet[0]]:
      [p.pallet[0],p.selected_carton[0]];
    const [, , ,x,y,z,w]=base;
    const axes=[[1-2*(y*y+z*z),2*(x*y+w*z),2*(x*z-w*y)],[2*(x*y-w*z),1-2*(x*x+z*z),2*(y*z+w*x)]];
    return axes.map(axis=>axis.reduce((s,v,i)=>s+v*(load[i]-base[i]),0));
  };
  const [x,y]=local(samples[0]);
  return samples.map(frame=>{const [a,b]=local(frame);return 1000*Math.hypot(a-x,b-y);});
}
async function checkChannel(key,from=289){
  const records=pairSources.map(source=>measured(key,source)),high=Math.max(...records.flat());
  const peak=75+records[0].findIndex((v,i)=>Math.max(v,records[1][i])===high);
  const label=n=>n.toFixed(3)+(key==="roll"?"°":" mm");
  const checkCursor=async seq=>{
    const time=(seq*.02).toFixed(2)+" s";
    await until("[data-t]",time);
    const paths=await graphPaths();
    const info=await el("[data-scrub]").getAttribute("aria-valuetext");
    assert.ok(info.startsWith(time));
    for(const [i,channel] of paths.entries()){
      const value=label(records[i][seq-75]);
      await eq("[data-value-"+i+"]",value);
      assert.ok(info.includes(value));
      assert.equal(channel.points.length,276);
      channel.points.forEach(([x,y],j)=>{
        near(x,4+292*j/275,.00501);
        near(y,88-80*records[i][j]/(1.14*high),.00501);
        if(j===seq-75){near(channel.x,x,.00501);near(channel.y,y,.00501);}
      });
    }
  };
  await el("[data-trace]").selectOption(key);
  await checkCursor(from);
  assert.equal(await el("[data-ref-label]").textContent(),label(high));
  await eq("[data-jump]","Peak in view");
  await click("[data-jump]");
  await checkCursor(peak);
  await page.waitForFunction(()=>{
    const view=document.querySelector("#reachPanel .balanceBody").getBoundingClientRect();
    return ["trace","value-0","value-1","t","jump"].every(key=>{
      const r=document.querySelector("#reachPanel [data-"+key+"]").getBoundingClientRect();
      return r.width>0&&r.height>0&&r.top>=view.top&&r.bottom<=view.bottom;
    });
  });
  await capture(key);
  note.channels??={};
  note.channels[key]={peak,maximum:label(high),points_per_run:records[0].length,
    at_peak:records.map(r=>label(r[peak-75])),at_change:records.map(r=>label(r[from-75]))};
  await el("[data-trace]").selectOption("gap");
  await eq("[data-t]",(peak*.02).toFixed(2)+" s");
  await click("[data-jump]");
  await eq("[data-t]","5.78 s");
}
const advance=async t=>{
  const end=await page.evaluate(n=>window.opticsClock.target+=Math.round(n*1000),t);
  await page.waitForFunction(x=>window.opticsClock.stamp===x,end,{timeout:90000});
};
const go=async seconds=>{
  const before=await state();
  await advance((seconds-before.elapsed_s)/12);
  const job=await state();
  note.events.push({phase:job.phase,seconds:job.elapsed_s,owner:job.owner,loaded:job.cart.on_forks,stroke:job.cart.mast_m});
  return job;
};

try{
  const manifest=await request("manifest.json");
  note.manifest=sha(manifest);
  const path="submission/relay-balance.js";
  note.bundle_sha256=sha(await request(path));
  assert.equal(note.bundle_sha256,JSON.parse(manifest).files[path].sha256);
  await page.addInitScript(testClock);
  const link=tab=>root+"?relay="+item+"&view="+tab;
  await page.goto(link("balance"));
  await ready();
  await page.waitForSelector("#reachPanel");
  await page.waitForFunction(()=>window.lastReachFrame?.["F-RT rack pallet"]);
  assert.equal(await state(),null,"An inspection link must never start an order");
  assert.equal(files.size,0,"Recorded sources must be on demand");
  await eq("[data-forks]","16 kg");await eq("[data-cg]","1.075 m");await eq("[data-edge]","222.2 mm behind");
  assert.match(await text("[data-withdrawal]"),/0.055 m\/s.*0.11 m\/s².*11.0 N.*210.2 mm/);
  await capture("balance");
  await click("[data-ballast]");await eq("[data-edge]","61.9 mm past");
  assert.equal(await el("#reachPanel").evaluate(e=>e.classList.contains("outside")),true);
  await capture("ballast");
  await click("[data-ballast]");await click("[data-max]");
  await eq("[data-edge]","3.1 mm behind");await capture("braking");
  await click("[data-setting=low]");await eq("[data-edge]","109.4 mm behind");
  await eq("[data-cg]","0.553 m");await eq("[data-stroke]","0.455 m");
  await click("[data-angle]");await capture("lowered");
  await click("[data-angle]");await click("[data-angle]");
  await click("[data-trials]");
  await compare("direct-high",289);
  await eq("[data-action]","Rear wheel lifted briefly");await eq("[data-limit]","Stopped upright");
  await eq("[data-observed]","2.306 mm");await capture("raised");
  assert.deepEqual([...files].sort(),["direct-high/poses.json.gz","direct-high/trace.csv"]);
  await click("[data-study=direct-low]");await compare("direct-low",289);
  await eq("[data-action]","Lowered load");await eq("[data-limit]","Stopped upright");
  await capture("matched");
  await click("[data-study=compare]");await paired(289);
  assert.equal(files.size,4);
  await eq("[data-observed]","0.28 s after brake");
  await eq("[data-action]","Brief wheel lift when raised");await eq("[data-limit]","Both upright");
  await capture("paired");
  const visible=await el("[data-watch]").evaluate(b=>{
    const r=b.getBoundingClientRect();
    return r.y>=0&&r.bottom<=innerHeight&&b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
  });
  assert.ok(visible,"Slow replay must be within the viewport");
  await click("[data-tires]");await paired(289,true);
  await page.waitForSelector('#rackRelay .tireSupport[data-seq="289"]');
  await capture("tires");
  await click("[data-slow]");await paired(275,true);
  await eq("[data-observed]","Brake request");
  await el("[data-scrub]").press("ArrowRight");
  await el("[data-scrub]").press("ArrowRight");
  await paired(277,true);
  await eq("[data-gap-1]","0.031 mm");
  await click("[data-watch]");
  await page.waitForFunction(()=>document.querySelector("#rackRelay [data-watch]").getAttribute("aria-pressed")==="true"&&
    parseFloat(document.querySelector("#rackRelay [data-t]").textContent)<5.5);
  await page.waitForFunction(()=>document.querySelector("#rackRelay [data-watch]").getAttribute("aria-pressed")==="false");
  await paired(289,true);note.play_to_peak=true;
  await click("[data-tires]");await click("[data-angle]");await capture("paired-side");
  await click("[data-angle]");await click("[data-angle]");await paired(289);
  await click("[data-study=direct-low]");
  await click("[data-jump]");await compare("direct-low",277);
  await click("[data-study=direct-high]");await compare("direct-high",277);
  await click("[data-slow]");
  await page.waitForFunction(()=>document.querySelector("#reachPanel [data-t]").textContent>"5.46 s");
  await click("[data-play]");
  const t=await text("[data-t]");
  assert.ok(parseFloat(t)>=5.46&&parseFloat(t)<6.70,"Quarter-speed pause "+t);
  await advance(.3);
  await eq("[data-t]",t);
  await click("[data-jump]");
  await el("[data-scrub]").press("ArrowRight");
  await compare("direct-high",290);
  await click("[data-study=native-high]");await compare("native-high",75);
  await eq("[data-action]","Travel held · Lowering forks");await eq("[data-limit]","QNX 0.00 m/s");
  await eq("[data-speed]","0.65 m/s");await eq("[data-command]","0.00 m/s");await capture("hold");
  await click("[data-jump]");await compare("native-high",686);
  await eq("[data-action]","Forks low · Travel allowed");await eq("[data-limit]","QNX 0.65 m/s");
  await eq("[data-command]","0.65 m/s");await eq("[data-third]","0.00 m/s");await capture("grant");
  await click("[data-play]");
  await page.waitForFunction(()=>parseFloat(document.querySelector("#reachPanel [data-t]").textContent)>14.8);
  await click("[data-play]");
  assert.equal(await state(),null);
  assert.equal(files.size,7);
  note.archives=[...files].sort();
  if(touch)await click("[data-home]");else await page.keyboard.press("Escape");
  await page.waitForSelector("#reachPanel",{state:"hidden"});
  assert.equal(await el(".weighOpen").evaluate(e=>e===document.activeElement),true);
  await click("[data-start]");
  await page.selectOption(id+"[data-rate]","4");await page.selectOption(id+"[data-rate]","12");
  await advance(.5);
  const lift=await go(73);
  assert.equal(lift.phase,"extract");assert.equal(lift.owner,"F-RT");
  assert.equal(lift.withdrawal.speed_cap_mps,.055);
  near(lift.withdrawal.front_margin_at_start_m,.210181510786);
  note.withdrawal=lift.withdrawal;
  await capture("extract");
  await click(".weighOpen");
  await eq("[data-forks]","16 kg");await eq("[data-stroke]","2.825 m");
  await eq("[data-exit]","Resume factory");
  await advance(.7);assert.deepEqual(await state(),lift,"Both vehicles must be held");
  await click("[data-trials]");await compare("direct-high",289);
  await advance(.4);assert.deepEqual(await state(),lift,"Recorded turn leaked into factory time");
  await click("[data-model]");await eq("[data-forks]","16 kg");
  await click("[data-compare]");await paired(289);
  if(["1440x900","390x844"].includes(size)){
    await el("[data-trace]").selectOption("pallet");
    await eq("[data-t]","5.78 s");
    await eq("[data-value-0]","0.474 mm");
    await eq("[data-value-1]","4.059 mm");
    await click("[data-jump]");
    await eq("[data-t]","5.56 s");
    await el("[data-trace]").selectOption("box");
    await advance(.3);
    assert.deepEqual(await state(),lift,"Changing the measured body advanced the carrier order");
    note.held_channels={phase:lift.phase,owner:lift.owner,stamp:lift.elapsed_s};
    await el("[data-trace]").selectOption("gap");
  }
  await click("[data-watch]");await advance(.5);
  assert.deepEqual(await state(),lift,"Comparing two turns moved F-RT");
  await click("[data-exit]");await eq("[data-pause]","Pause");
  await advance(.3);
  assert.ok((await state()).elapsed_s>lift.elapsed_s);
  const pt1=await go(148.2);
  assert.ok(pt1.seated&&!pt1.clear&&!pt1.released&&pt1.owner==="PT1");
  await capture("seated");
  await click("[data-pause]");await click(".weighOpen");await eq("[data-forks]","0 kg");
  assert.equal(await text("[data-exit]"),"Return to relay");
  await capture("empty");
  assert.ok(!Object.hasOwn(await pose(),item),"Transferred carton still drawn on F-RT");
  await click("[data-exit]");await eq("[data-pause]","Resume");
  await advance(.9);assert.deepEqual(await state(),pt1,"Operator pause was overwritten");
  await click("[data-pause]");await advance(.25);
  await go(200);
  const parked=await state();
  assert.equal(parked.phase,"check");assert.equal(parked.released,false);
  await click(".weighOpen");await click("[data-exit]");
  await advance(.25);assert.deepEqual(await state(),parked);
  if(local){
    const target="**/shipping-loaded-turn/native-high/wire.json.gz";
    await page.route(target,r=>r.fulfill({body:"changed archive",status:200}));
    await page.goto(link("qnx"));await ready();
    await page.waitForSelector("#reachPanel [data-failed]");
    assert.equal(await el("[data-observer]").isVisible(),false);
    assert.equal(await el(".tireReadings").isVisible(),false);
    assert.equal(await state(),null);
    await page.unroute(target);await click("[data-retry]");
    await compare("native-high",75);
    note.corrupt_archive_rejected=true;
    const bad="**/shipping-loaded-turn/direct-low/poses.json.gz";
    await page.route(bad,r=>r.fulfill({body:"invalid lower trial",status:200}));
    await page.goto(link("compare"));await ready();
    await page.waitForSelector("#reachPanel [data-failed]");
    assert.equal(await el("[data-observer]").isVisible(),false);
    assert.equal(await el("[data-halves]").isVisible(),false);
    assert.equal(await state(),null);
    note.corrupt_pair_rejected=true;
    await page.unroute(bad);
    // Return the authentic bytes late, even after abort. The renderer must
    // discard a completed stale read as well as a cancelled connection.
    await page.evaluate(()=>{
      const original=Response.prototype.arrayBuffer;
      Response.prototype.arrayBuffer=async function(){
        const bytes=await original.call(this);
        if(this.url.endsWith("/direct-low/poses.json.gz")){
          Response.prototype.arrayBuffer=original;
          await new Promise(resume=>window.releasePair=resume);
          window.lateBytes=bytes.byteLength;
        }
        return bytes;
      };
    });
    await click("[data-retry]");
    await page.waitForFunction(()=>typeof window.releasePair==="function");
    assert.equal(await el("[data-observer]").isVisible(),false);
    await click("[data-study=direct-high]");
    await page.waitForSelector("#rackRelay [data-observer]");
    await page.evaluate(()=>window.releasePair());
    await page.waitForFunction(n=>window.lateBytes===n,(await read("direct-low/poses.json.gz")).length);
    await advance(.5);
    assert.equal(await el("[data-halves]").isVisible(),false);
    assert.equal(await el("[data-study=direct-high]").getAttribute("aria-pressed"),"true");
    await eq("[data-observed]","2.306 mm");note.stale_pair_cancelled=true;
  }
  await page.goto(link("compare"));await ready();await paired(289);
  for(const key of ["pallet","box","roll"])await checkChannel(key);
  assert.equal(await state(),null);
  await page.goto(link("compare")+"&metric=pallet");await ready();
  await until("[data-t]","5.56 s");
  assert.equal(await el("[data-trace]").inputValue(),"pallet");
  await eq("[data-value-1]","4.540 mm");
  await click("[data-watch]");
  await page.waitForFunction(()=>document.querySelector("#rackRelay [data-watch]").getAttribute("aria-pressed")==="false");
  await eq("[data-t]","5.56 s");
  await eq("[data-value-1]","4.540 mm");
  await page.goto(link("compare")+"&metric=constructor");await ready();
  await until("[data-t]","5.78 s");
  assert.equal(await el("[data-trace]").inputValue(),"gap");
  assert.equal(await state(),null);
  await page.goto(link("brake"));await ready();await compare("direct-high",289);
  assert.equal(await state(),null);
  await click("[data-exit]");await click("[data-close]");
  assert.ok(await page.isVisible("#deliveryRelay"));
  assert.deepEqual(note.errors,[]);
  assert.equal(sha(await request("manifest.json")),note.manifest);
  note.pass=true;
  await writeFile(join(out,"lens.json"),JSON.stringify(note,null,2)+"\n");
  console.log("PASS",engine,size,note.manifest,note.poses.length,"solo and",note.pairs.length,"paired pose comparisons");
}catch(error){
  await page.screenshot({path:join(out,"failure.jpg")}).catch(()=>{});
  console.error(note.errors.slice(0,3),note.poses.at(-1)?.key,note.events.at(-1)?.phase,
    await el("[data-t]").textContent({timeout:500}).catch(()=>"unavailable"));
  throw error;
}finally{await browser.close();}
