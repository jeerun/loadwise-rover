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
  started_utc:new Date().toISOString(),images:{},poses:[],events:[],errors:[]};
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
    window.renderRackRelay=(gl,cam)=>{
      const render=gl.render;
      gl.render=function(scene,...args){
        const r=render.call(gl,scene,...args);
        if(scene.name==="F-RT balance"&&scene.visible){
          const values={};
          for(const node of scene.children)if(node.name&&node.visible)
            values[node.name]=node.position.toArray().concat(node.quaternion.toArray());
          window.lastReachFrame=values;
        }
        return r;
      };
      try{return show(gl,cam);}finally{gl.render=render;}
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
  await eq("[data-observed]","2.306 mm");await capture("raised");
  assert.deepEqual([...files].sort(),["direct-high/poses.json.gz","direct-high/trace.csv"]);
  await click("[data-study=direct-low]");await compare("direct-low",289);
  await capture("matched");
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
  await eq("[data-speed]","0.65 m/s");await eq("[data-command]","0.00 m/s");await capture("hold");
  await click("[data-jump]");await compare("native-high",686);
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
  }
  await page.goto(link("brake"));await ready();await compare("direct-high",289);
  assert.equal(await state(),null);
  await click("[data-exit]");await click("[data-close]");
  assert.ok(await page.isVisible("#deliveryRelay"));
  assert.deepEqual(note.errors,[]);
  assert.equal(sha(await request("manifest.json")),note.manifest);
  note.pass=true;
  await writeFile(join(out,"lens.json"),JSON.stringify(note,null,2)+"\n");
  console.log("PASS",engine,size,note.manifest,note.poses.length,"pose comparisons");
}catch(error){
  await page.screenshot({path:join(out,"failure.jpg")}).catch(()=>{});
  console.error(note.errors.slice(0,3),note.poses.at(-1)?.key,note.events.at(-1)?.phase,
    await el("[data-t]").textContent({timeout:500}).catch(()=>"unavailable"));
  throw error;
}finally{await browser.close();}
