// Launch from the public root and verify the live header choreography, repeat visit and reduced motion.
import assert from "node:assert/strict";
import {mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {withBrowser,until} from "./chromium.mjs";

const [python,chrome,address,output]=process.argv.slice(2);
const root = new URL(address);
assert.ok(["localhost","127.0.0.1","[::1]"].includes(root.hostname));
if (output) await mkdir(output,{recursive:true});

function observeBrand() {
  const native = Element.prototype.animate;
  window.brandVisit = [];
  Element.prototype.animate = function(...args) {
    const animation = native.apply(this,args);
    if (!this.closest("body > header a.brand")) return animation;
    const delivery = document.getElementById("deliverySend");
    const brand = this.closest("a"), box = brand.getBoundingClientRect();
    const row = {tag:this.tagName,delay:animation.effect.getTiming().delay,
      ready:!!delivery && !delivery.disabled,visible:box.width>0 && box.height>0,
      hit:!!document.elementFromPoint(box.left+box.width/2,box.top+box.height/2)?.closest("a.brand"),
      overlay:!!document.querySelector("[data-loadwise-intro]"),finished:false};
    window.brandVisit.push(row);
    if (this.tagName==="SPAN") {
      row.painted=[];
      const sample=()=>{
        const progress=animation.effect.getComputedTiming().progress;
        if (progress>0 && progress<1) row.painted.push([progress,getComputedStyle(this).clipPath]);
        if (!row.finished) requestAnimationFrame(sample);
      };
      requestAnimationFrame(sample);
    }
    animation.addEventListener("finish",()=>{row.finished=true},{once:true});
    return animation;
  };
}

await withBrowser(python,chrome,async ({cdp,evaluate,exceptions})=>{
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+observeBrand.toString()+")()"});
  async function open(expectMotion,name,reload=false) {
    if (reload) await cdp("Page.reload",{ignoreCache:false});
    else await cdp("Page.navigate",{url:root.href});
    const brand = "document.querySelector('body > header a.brand')";
    await until(()=>evaluate(`location.pathname.endsWith('Fleet-Orders.html') && ${brand}?.querySelectorAll('b i').length===3 && !!document.getElementById('deliverySend') && !deliverySend.disabled`).catch(()=>false),"normal dispatch and striped wordmark",60000);
    if (expectMotion) {
      await until(()=>evaluate("brandVisit.length===4"),"three stripes and wordmark on first visit");
      if (output) {
        const {data} = await cdp("Page.captureScreenshot",{format:"png"});
        await writeFile(join(output,name+"-opening.png"),Buffer.from(data,"base64"));
      }
      await until(()=>evaluate("brandVisit.every(a=>a.finished)"),"first-visit animation completes");
      const motion = await evaluate("brandVisit");
      assert.ok(motion.every(a=>a.ready && a.visible && a.hit && !a.overlay),JSON.stringify(motion));
      assert.deepEqual(motion.filter(a=>a.tag==="I").map(a=>a.delay),[120,300,480]);
      const word=motion.find(a=>a.tag==="SPAN");
      assert.ok(new Set(word.painted.map(p=>p[1])).size>=2,"At least two distinct intermediate wordmark masks reached an animation frame");
      console.log(name,"intermediate wordmark frames",word.painted.length);
    } else {
      // Give a normal start and finish a chance to fire even with a cold GPU.
      await evaluate("new Promise(r=>setTimeout(r,1250))");
      assert.deepEqual(await evaluate("brandVisit"),[]);
    }
    const state = await evaluate(`(()=>{
      const b=${brand};
      return {identity:b.textContent.trim(),hidden:b.querySelector("b").getAttribute("aria-hidden"),
        seen:sessionStorage.getItem("loadwise.header-ident.seen"),clock:squareFleetInspection().time_s,
        hash:location.hash,drive:new URL(location.href).searchParams.get("drive"),
        overflow:document.documentElement.scrollWidth-innerWidth,overlay:!!document.querySelector("[data-loadwise-intro]")};
    })()`);
    assert.equal(state.identity,"LoadWise Rover");assert.equal(state.hidden,"true");
    assert.equal(state.seen,"1");assert.equal(state.drive,"curves");
    assert.ok(state.clock>=0 && state.overflow<=1 && !state.overlay,JSON.stringify(state));
    if(output) await writeFile(join(output,name+"-samples.json"),JSON.stringify({state,animations:await evaluate("brandVisit")},null,2)+"\n");
    console.log(name,expectMotion?"animated while controls were ready":"static",JSON.stringify(state));
  }
  await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"no-preference"}]});
  for (const [name,width,height,touch] of [["desktop",1440,900,false],["phone",390,844,true]]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
    if (touch) await evaluate("sessionStorage.clear()");
    await open(true,name);
    await open(false,name+(touch?"-return":"-reload"),!touch);
  }
  await evaluate("sessionStorage.clear()");
  await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"reduce"}]});
  await open(false,"reduced-motion");
  await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:"no-preference"}]});
  const original = await evaluate("location.href");
  const replay = await evaluate(`(()=>{
    const menu=document.getElementById("deliveryEvidence");
    menu.querySelector("summary").click();
    const link=document.getElementById("mapReplayOpening");
    if (!menu.open || !link.checkVisibility() || link.target!=="_blank") throw Error("Opening replay link unavailable");
    link.scrollIntoView({block:"nearest"});
    const box=link.getBoundingClientRect(),x=box.left+box.width/2,y=box.top+box.height/2;
    if (document.elementFromPoint(x,y)!==link) throw Error("Opening replay link obscured");
    return {url:link.href,x,y};
  })()`);
  await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x:replay.x,y:replay.y}]});
  await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
  const popup = await until(async()=> (await cdp("Target.getTargets")).targetInfos.find(t=>t.type==="page" && t.url===replay.url),"opening replay in its own tab");
  assert.equal(await evaluate("location.href"),original);
  await cdp("Target.closeTarget",{targetId:popup.targetId});
  await cdp("Page.navigate",{url:replay.url});
  await until(()=>evaluate("document.documentElement.dataset.mode===\"entrance\" && document.getElementById(\"skipIntro\")?.checkVisibility()").catch(()=>false),"original cinematic replay");
  await evaluate("document.getElementById(\"skipIntro\").click()");
  await until(()=>evaluate("location.pathname.endsWith(\"/Fleet-Orders.html\") && document.getElementById(\"deliverySend\")").catch(()=>false),"skip replay to the map");
  console.log("Replay opening reached the original cinematic and returned to the map");
  assert.deepEqual(exceptions,[]);
});
