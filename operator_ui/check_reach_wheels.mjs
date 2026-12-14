// Exercise the real control and compare every wheel readout with an extraction
// from the archived Gazebo packets. No native process or simulator is started.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {mkdir,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";

const [engine,root,output,size="1440x900",mode="direct"]=process.argv.slice(2);
assert.ok(root?.endsWith("/") && output && ["direct","open","interrupt"].includes(mode));
const [width,height]=size.split("x").map(Number),touch=width<900;
const runner=createRequire(import.meta.url)("playwright")[engine];
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const local=["127.0.0.1","localhost"].includes(new URL(root).hostname);
assert.ok(local||mode!=="interrupt","Interruptions are tested only on loopback");
const archive=JSON.parse(execFileSync(process.env.PYTHON||"python",["-B","-c",
  "from operator_ui.reach_balance import contact_readings; import json; print(json.dumps(contact_readings()))"]));
const strip=archive.map(r=>r.newtons);
const asset="submission/relay-wheels.js",href=new URL(asset,root).href;
const url=new URL("?relay=F-N2-L3-B5&view=compare"+(mode==="direct"?"&detail=tires":""),root).href;
await mkdir(output,{recursive:true});
const browser=await runner.launch(engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
const page=await browser.newPage({viewport:{width,height},isMobile:touch,hasTouch:touch,reducedMotion:"reduce"});
const note={schema:"reach-wheels/1",root,engine,version:browser.version(),width,height,mode,
  url,scope:"Desktop engine. Recorded host-controlled stops. No live QNX or vehicle.",assets:[],images:{},errors:[]};
const button=page.locator("#rackRelay [data-tires]");
const card=page.locator("#rackRelay .tireSupport");
const visible=n=>page.waitForFunction(k=>[...document.querySelectorAll(".tireSupport")].filter(
  e=>e.offsetWidth>0 && +e.dataset.seq===k).length===2,n);
const tap=el=>touch?el.tap():el.click();
page.on("pageerror",e=>note.errors.push(String(e).slice(0,180)));
page.on("request",r=>{
  if(!["GET","HEAD"].includes(r.method()))note.errors.push(r.method());
  if(r.url()===href)note.assets.push(r.url());
});
page.on("response",r=>{
  const path=new URL(r.url()).pathname;
  if(r.status()>=400 && !(path==="/api/square/status"&&r.status()===404))note.errors.push(path+" "+r.status());
});
async function capture(label){
  const bytes=await page.screenshot({type:"jpeg",quality:93});
  await writeFile(join(output,label+".jpg"),bytes);
  note.images[label]=sha(bytes);
}
try{
  const manifest=await page.request.get(new URL("manifest.json",root).href);
  note.manifest=sha(await manifest.body());
  const file=(await manifest.json()).files[asset];
  assert.ok(file&&file.bytes<65536);
  const reference=execFileSync(process.env.PYTHON||"python",["-B","-c",
    "from operator_ui.rack_carrier_edition import wheel_display; import sys; sys.stdout.buffer.write(wheel_display())"]);
  assert.equal(file.sha256,sha(reference));
  note.asset=file;
  if(mode==="interrupt")await page.route(href,r=>r.abort(),{times:1});
  await page.goto(url);
  await page.waitForSelector("#rackRelay [data-tires]");
  if(mode!=="direct"){
    assert.equal(note.assets.length,0,"Optional loads requested before zoom");
    await tap(button);
  }
  if(mode==="interrupt"){
    await page.waitForSelector("#rackRelay [data-load-state]:has-text('unavailable')");
    assert.equal(await card.count(),0);
    await tap(button);
    await tap(button);
  }
  await visible(289);
  const pin=await page.locator('script[src="relay-wheels.js"]').evaluate(s=>[s.integrity,s.crossOrigin]);
  assert.deepEqual(pin,["sha256-"+Buffer.from(file.sha256,"hex").toString("base64"),"anonymous"]);
  assert.equal(await card.count(),2);
  assert.deepEqual(await card.evaluateAll(list=>list.map(e=>e.dataset.run)),archive.map(a=>a.run));
  note.runs=archive.map(r=>r.run);
  note.controls=await page.evaluate(()=>{
    const box=s=>document.querySelector("#rackRelay "+s).getBoundingClientRect();
    const p=box(".balanceBody");
    return [".cases","[data-trace]",".brakePlot","[data-scrub]","[data-jump]"].filter(s=>{
      const r=box(s);
      return !r.height||!r.width||r.top<p.top-.5||r.bottom>p.bottom+.5||r.left<p.left-.5||r.right>p.right+.5;
    });
  });
  assert.deepEqual(note.controls,[],"Clipped graph, switch or play controls");
  const ledger=await page.evaluate(()=>{
    const q=s=>document.querySelector("#rackRelay "+s);
    const slider=q("[data-scrub]"), cards=[...document.querySelectorAll("#rackRelay .tireSupport")];
    const series=[];
    for(let i=+slider.min;i<=+slider.max;i++){
      slider.value=i;slider.dispatchEvent(new Event("input",{bubbles:true}));
      series.push([+q("[data-t]").textContent.split(" ")[0],...cards.map(c=>[
        +c.dataset.seq,c.querySelector("time").textContent,...[...c.querySelectorAll(".loadCell")].map(e=>
          [e.dataset.wheel,e.querySelector("b").textContent,e.classList.contains("unknown"),
           +e.querySelector(".loadDot").getAttribute("r")])])]);
    }
    return series;
  });
  assert.equal(ledger.length,276);
  note.matches=[0,0];note.missing=[0,0];note.digests=archive.map(t=>t.source);
  for(const [index,row] of ledger.entries()){
    const t=(index+75)/50;
    assert.equal(row[0],t);
    for(const [k,side] of row.slice(1).entries()){
      assert.equal(side[0],index+75);assert.equal(side[1],t.toFixed(2)+" s");
      assert.equal(side.length,6);
      for(const [j,[wheel,label,missing,r]] of side.slice(2).entries()){
        const v=strip[k][index][j];
        assert.equal(wheel,["fl","fr","rl","rr"][j]);
        assert.equal(missing,v===null);
        assert.equal(label,v===null?"—":v>0&&v<.05?"<0.1":v.toFixed(1));
        assert.ok(Math.abs(4*r*r-(v??0))<1e-8);
        if(missing)note.missing[k]++;else note.matches[k]++;
      }
    }
  }
  note.readings=sha(JSON.stringify(ledger));
  async function seek(n, label) {
    await page.locator("#rackRelay [data-scrub]").evaluate((range,i)=>{
      range.value=i-1;
      range.dispatchEvent(new Event("input",{bubbles:true}));
    },n);
    await visible(n);
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
    const problems=await page.evaluate(()=>{
      const area=document.querySelector("#rackRelay .twinInk").getBoundingClientRect();
      const issues=[];
      const within=(a,b)=>a.left>=b.left-.5&&a.right<=b.right+.5&&a.top>=b.top-.5&&a.bottom<=b.bottom+.5;
      for(const half of document.querySelectorAll("#rackRelay .testHalf")){
        const box=half.getBoundingClientRect();
        for(const node of half.querySelectorAll(".tireSupport,.testContact,.testName,.loadLegend,.loadTitle,.loadCell b")){
          const rect=node.getBoundingClientRect();
          if(!within(rect,area)||!within(rect,box)||node.scrollWidth>node.clientWidth+1)
            issues.push([node.className,node.textContent.slice(0,30),"clipping"]);
        }
        const gauge=half.querySelector(".wheelScale");
        if(gauge.offsetHeight){
          const ref=gauge.parentElement.getBoundingClientRect(),bar=gauge.getBoundingClientRect();
          if(Math.abs(bar.height-ref.height/23)>.1||Math.abs(bar.bottom-ref.top-.76*ref.height)>.1)
            issues.push(["scale",bar.height,ref.height]);
        }
        for(const cell of half.querySelectorAll(".loadCell")){
          const text=cell.querySelector("div").getBoundingClientRect();
          const circle=cell.querySelector("svg").getBoundingClientRect();
          if(!within(text,cell.getBoundingClientRect())||Math.min(text.right,circle.right)-Math.max(text.left,circle.left)>.5)
            issues.push([cell.dataset.wheel,cell.textContent,"label collision"]);
        }
      }
      return issues;
    });
    if(label)await capture(label);
    assert.deepEqual(problems,[],"Wheel display "+size+" at "+n+": "+JSON.stringify(problems));
  }
  await seek(289,"peak");
  await seek(275,"brake");
  await seek(281,"swing");
  for(const series of strip) {
    const largest=Math.max(...series.flat().filter(Number.isFinite));
    await seek(75+series.findIndex(row=>row.includes(largest)));
  }
  await tap(button);
  assert.equal(await card.first().isVisible(),false);
  await tap(button);
  assert.ok(await card.first().isVisible());
  await tap(page.locator("#rackRelay [data-study=native-high]"));
  await page.waitForSelector('#rackRelay [data-study="native-high"][aria-pressed="true"]');
  assert.equal(await card.first().isVisible(),false,"Host loads shown on the QNX run");
  await page.waitForFunction(()=>document.querySelector("#rackRelay [data-packet]")?.textContent.includes("LWLT1"));
  await tap(page.locator("#rackRelay [data-study=compare]"));
  await page.waitForSelector("#rackRelay [data-tires]");
  await tap(button);await visible(289);
  if(mode==="open"){
    // Rotate across the ETA breakpoint. The chart should remain attached
    // to the actual fleet map after the shared canvas moves back.
    note.rotated=[];
    for(const [w,h] of [[844,390],[568,320],[390,844]]){
      await page.setViewportSize({width:w,height:h});
      await page.waitForFunction(w=>innerWidth===w,w);
      await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
      await visible(289);
      const status=await page.locator("#motionMonitor").evaluate(el=>
        el.closest("#rackRelay") && el.offsetWidth>0 ? "overlap" : "separate");
      assert.equal(status,"separate");
      note.rotated.push([w,h]);
    }
    await tap(page.locator("#rackRelay [data-home]"));
    await tap(page.locator("#rackRelay [data-close]"));
    await page.waitForFunction(()=>{
      const el=document.getElementById("motionMonitor"),map=document.getElementById("map");
      return el?.offsetWidth && el.nextElementSibling===map && map.closest(".workspace");
    });
    note.monitor="restored";
  }
  const model=await page.evaluate(()=>window.factoryWorkcells.inspection().direct_delivery);
  assert.equal(model,null,"Viewing wheel loads placed a new factory order");
  assert.equal(note.assets.length,mode==="interrupt"?2:1);
  assert.deepEqual(note.errors,[]);
  await writeFile(join(output,"check.json"),JSON.stringify(note,null,2)+"\n");
  console.log("PASS",engine,size,mode,"276 instants, 2,208 wheel slots",note.matches,note.missing);
}finally{await browser.close();}
