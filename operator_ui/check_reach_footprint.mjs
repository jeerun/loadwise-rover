// Exercise the real embeds through the factory entry, with no direct simulator access.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";

const [engine,root,output,size="1440x900",mode="direct"]=process.argv.slice(2);
assert.ok(root?.endsWith("/") && output && ["direct","open","interrupt"].includes(mode));
const [width,height]=size.split("x").map(Number),touch=width<900;
const runner=createRequire(import.meta.url)("playwright")[engine];
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const python=args=>execFileSync(process.env.PYTHON||"python",["-B",...args],{maxBuffer:2**22});
const local=["127.0.0.1","localhost"].includes(new URL(root).hostname);
assert.ok(local || mode!=="interrupt","Only interrupt loopback requests");
const raw=JSON.parse(python(["-m","scripts.check_reach_floor","--expected"]));
const asset="submission/relay-footprint.js",href=new URL(asset,root).href;
const url=new URL("?relay=F-N2-L3-B5&view="+(mode==="open"?"compare":"qnx"),root).href;
await mkdir(output,{recursive:true});
const browser=await runner.launch(engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
const page=await browser.newPage({viewport:{width,height},isMobile:touch,hasTouch:touch,reducedMotion:"reduce"});
const note={schema:"reach-footprint/1",engine,version:browser.version(),width,height,mode,root,url,
  scope:"Desktop browser engines, archived QNX commands and measured Gazebo poses. No live plant.",
  run:raw.run,trial:raw.trial,images:{},requests:[],errors:[],instants:0,max_error_px:0,missing:0,measured:0,zeros:0};
const loc=s=>page.locator("#rackRelay "+s);
const tap=async s=>touch?loc(s).tap():loc(s).click();
const visible=seq=>page.waitForSelector('.reachFloor[data-seq="'+seq+'"]');
const settle=()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
const floor=".floorBox button";
page.on("request",r=>{
  if(!["GET","HEAD"].includes(r.method()))note.errors.push(r.method());
  if(r.url()===href)note.requests.push(href);
});
page.on("response",r=>{
  const path=new URL(r.url()).pathname;
  if(r.status()>=400 && !(["/api/square/status","/favicon.ico"].includes(path)&&r.status()===404))
    note.errors.push(path+" "+r.status());
});
page.on("pageerror",e=>note.errors.push(String(e).slice(0,200)));

async function capture(label){
  await settle();
  const bytes=await page.screenshot({type:"jpeg",quality:94});
  await writeFile(join(output,label+".jpg"),bytes);
  note.images[label]=sha(bytes);
}
async function plan(open) {
  if(await loc(floor).getAttribute("aria-expanded")!==String(open))await tap(floor);
  assert.equal(await loc("#reachFootprint").isVisible(),open);
}
async function seek(n){
  await loc("[data-scrub]").evaluate((slider,i)=>{
    slider.value=i-1;slider.dispatchEvent(new Event("input",{bubbles:true}));
  },n);
  await visible(n);
}

// Rebuild the two orthographic axes independently of the Three.js scene.
function project(row,angle,w,h){
  const [x,y,z]=[[6.7,-6.7,2.5],[0,-10,.9],[5.7,-8,3.05]][angle];
  const yaw=Math.atan2(y,x)+(angle?row.yaw:0),pitch=Math.atan2(z,Math.hypot(x,y));
  const open=w<760?Math.max(.3*w,.38*w-20):Math.min(.42*w,.92*w-476);
  const scale=Math.min(w/3,open/2.08,Math.max(h-84,h*.5)/3.94,h/(h<300?5.65:h<480||w<620?5.08:4.62));
  const cx=row.base[0]+.38*Math.cos(row.yaw),cy=row.base[1]+.38*Math.sin(row.yaw);
  return ([a,b,c])=>{
    const dx=a-cx,dy=b-cy,dz=c-1.72;
    const right=dy*Math.cos(yaw)-dx*Math.sin(yaw);
    const above=dz*Math.cos(pitch)-(dx*Math.cos(yaw)+dy*Math.sin(yaw))*Math.sin(pitch);
    return [w/2+scale*right,h/2-scale*above];
  };
}

function unobstructed(row,angle,obstacles,w,h){
  const draw=project(row,angle,w,h);
  const [x,y,z,a,b,c,d]=row.box, corners=[];
  for(let i=0;i<8;i++){
    const [u,v,s]=raw.size.map((n,k)=>n*((i & (1<<k)) ? .5 : -.5));
    corners.push(draw([x+u*(1-2*(b*b+c*c))+2*v*(a*b-c*d)+2*s*(a*c+b*d),
      y+v*(1-2*(a*a+c*c))+2*u*(a*b+c*d)+2*s*(b*c-a*d),
      z+s*(1-2*(a*a+b*b))+2*u*(a*c-b*d)+2*v*(b*c+a*d)]));
  }
  const xs=corners.map(p=>p[0]),ys=corners.map(p=>p[1]);
  const left=Math.min(...xs),top=Math.min(...ys),right=Math.max(...xs),bottom=Math.max(...ys);
  assert.ok(left>=0 && top>=0 && right<=w && bottom<=h,"Carton falls outside camera");
  for(const [name,l,t,r,bottomEdge] of obstacles){
    const gap=Math.max(l-right,t-bottom,left-r,top-bottomEdge);
    assert.ok(gap>0,"Carton occluded by "+name+" #"+row.seq+" camera "+angle+" "+gap+" px");
  }
}

async function projections(samples,angle,collect) {
  const areas=await loc(".reachHUD").evaluate(el=>{
    const p=el.getBoundingClientRect();
    const groups=[".wheelDetail",".tireReadings",".floorBox",".balanceTools > *",".benchCaption"];
    return groups.flatMap(selector=>[...el.querySelectorAll(selector)].flatMap(e=>{
      const r=e.getBoundingClientRect();
      if(!r.width || !r.height || getComputedStyle(e).visibility==="hidden")return [];
      return [[selector,r.left-p.left,r.top-p.top,r.right-p.left,r.bottom-p.top]];
    }));
  });
  const actual=await page.evaluate(async ({ids,collect})=>{
    const q=s=>document.querySelector("#rackRelay "+s);
    const frame=document.querySelector("#reachPanel [data-scrub]");
    const numbers=path=>path.match(/-?\d*\.?\d+(?:e[+-]?\d+)?/gi).map(Number);
    const marker=s=>numbers(q(s).getAttribute("transform"));
    const corners=[...document.querySelectorAll("#rackRelay [data-corner]")];
    const read=n=>{
      const el=q(".reachFloor");
      if(!el.offsetWidth||el.hidden||+el.dataset.seq!==n)throw Error("Stale floor "+n);
      return {
        run:el.dataset.run,seq:+el.dataset.seq,t:q("[data-t]").textContent,
        wire:q("[data-packet]").textContent,stroke:q("[data-observed]").textContent,
        speeds:["speed","command","third"].map(name=>q("[data-"+name+"]").textContent),
        view:numbers(q(".floorDrop").getAttribute("viewBox")).slice(2),
        cg:marker(".floorDrop g"),drop:marker(".floorDrop circle"),
        outline:numbers(q(".floorDrop .floorOutline").getAttribute("d")),
        line:numbers(q(".floorDrop .plumbLine").getAttribute("d")),
        height:q(".floorBox button b").textContent,
        margins:[...el.querySelectorAll(".floorMargins b")].map(v=>v.textContent),
        top:[marker(".floorCG"),...corners.map(e=>numbers(e.getAttribute("transform")))],
        forces:corners.map(e=>[e.querySelector("text").textContent,e.classList.contains("noPacket"),
          +e.querySelector(".floorLoad").getAttribute("r")])
      };
    };
    const out=[];
    for(const seq of ids){
      if(collect){
        frame.value=seq-1;frame.dispatchEvent(new Event("input",{bubbles:true}));
        for(let n=0;n<12 && +q(".reachFloor").dataset.seq!==seq;n++)await new Promise(requestAnimationFrame);
      }
      out.push(read(seq));
    }
    return out;
  },{ids:samples.map(r=>r.seq),collect});
  assert.equal(actual.length,samples.length);
  if(collect)note.display=sha(JSON.stringify(actual.map(a=>[a.seq,a.wire,a.t,a.stroke,
    a.speeds,a.height,a.margins,a.forces.map(([label,gone])=>[label,gone])])));
  for(const [i,a] of actual.entries()){
    const row=samples[i];
    assert.equal(a.run,raw.run);
    assert.equal(a.seq,row.seq);
    assert.equal(a.wire,row.wire);
    assert.equal(a.t,(row.seq/50).toFixed(2)+" s");
    assert.equal(a.stroke,row.mast.toFixed(3)+" m");
    assert.deepEqual(a.speeds,row.speeds.map(n=>n.toFixed(2)+" m/s"));
    assert.equal(a.height,row.cg[2].toFixed(3)+" m");
    assert.deepEqual(a.margins,row.margins.map(v=>Math.round(v*1000)+" mm"));
    assert.equal(a.forces.length,4);
    for(const [k,[label,gone,r]] of a.forces.entries()){
      const v=row.forces[k];
      assert.equal(gone,v===null);
      assert.equal(label,v===null?"—":v>0&&v<.05?"<0.1":v.toFixed(1));
      assert.ok(Math.abs(r*r/.09-(v??0))<=5.01e-7);
      if(collect){if(gone)note.missing++;else note.measured++;if(v===0)note.zeros++;}
    }
    unobstructed(row,angle,areas,...a.view);
    const draw=project(row,angle,...a.view),dot=draw(row.cg),lower=draw([row.cg[0],row.cg[1],0]);
    const outline=[0,1,3,2].flatMap(k=>draw([...row.hubs[k].slice(0,2),0]));
    const want=[...dot,...lower,...outline,...dot,...lower,...row.plan.flat()];
    const got=[...a.cg,...a.drop,...a.outline,...a.line,...a.top.flat()];
    assert.equal(got.length,want.length);
    const diff=Math.max(...got.map((n,j)=>Math.abs(n-want[j])));
    assert.ok(diff<.001,"Marker offset at #"+row.seq+" angle "+angle+" by "+diff);
    if(angle===1){
      // In profile the two axle centers separate horizontally. At rest a
      // view along the guides would stack both centers in the same column.
      const [fl,,fr,,rr,,rl]=a.outline;
      const span=(fl+fr-rr-rl)/2;
      assert.ok(span>.67*(draw([0,0,0])[1]-draw([0,0,1])[1]),"Side view looks along the forks");
      assert.ok(a.drop[0]>(rl+rr)/2 && a.drop[0]<(fl+fr)/2,"Gravity misses the observed wheelbase");
    }
    note.max_error_px=Math.max(note.max_error_px,diff);
    if(collect)note.instants++;
  }
}
try{
  const manifest=await page.request.get(new URL("manifest.json",root).href);
  note.manifest=sha(await manifest.body());
  const file=(await manifest.json()).files[asset];
  const bytes=python(["-c",
    "from operator_ui.rack_carrier_edition import footprint_display; import sys; sys.stdout.buffer.write(footprint_display())"]);
  assert.deepEqual(file,{bytes:bytes.length,sha256:sha(bytes)});
  assert.ok(file.bytes<65536);
  note.asset=file;
  if(mode==="interrupt")await page.route(href,r=>r.abort(),{times:1});
  await page.goto(url);
  if(mode==="open"){
    await page.waitForSelector('#rackRelay [data-tires]');
    assert.equal(note.requests.length,0);
    await tap("[data-study=native-high]");
  }else if(mode==="interrupt"){
    await page.waitForSelector('#rackRelay [data-kind]:has-text("Floor view unavailable")');
    assert.equal(await loc(".reachFloor").count(),0);
    assert.equal(await loc("[data-packet]").textContent(),raw.rows[0].wire);
    await tap("[data-study=native-high]");
  }
  await visible(75);
  const pin=await page.locator('script[src="relay-footprint.js"]').last().evaluate(s=>[s.integrity,s.crossOrigin]);
  assert.deepEqual(pin,["sha256-"+Buffer.from(file.sha256,"hex").toString("base64"),"anonymous"]);
  await capture("hold");
  await plan(true);
  note.plan_scroll=await loc(".floorBox").evaluate(el=>Math.max(el.scrollHeight-el.clientHeight,el.scrollWidth-el.clientWidth));
  assert.equal(note.plan_scroll,0);
  assert.match(await loc(".floorMargins p").textContent(),/48 kg/);
  await capture("plan");
  if(await loc(".floorMini").count())await plan(false);
  note.angles=0;
  for(const angle of [0,1,2]){
    await settle();await projections(raw.rows.slice(0,1),angle,false);
    if(angle) {
      await capture(angle===1?"side":"nose");
      const tracked=[75,686,820,888,961];
      for(const seq of tracked.slice(1)){
        await seek(seq);
        await projections([raw.rows[seq-75]],angle,false);
        if(angle===1&&seq===686)await capture("low-side");
      }
      note.tracked=tracked;
      await seek(75);
    }
    note.angles++;
    await tap("[data-angle]");
  }
  await tap("[data-jump]");
  await visible(686);
  note.grant=+await loc(".reachFloor").getAttribute("data-seq");
  const grant=await loc(".floorMargins p").textContent();
  assert.match(grant,/QNX grants travel/);
  note.lowered_mm=+grant.match(/(\d+) mm/)[1];
  assert.equal(note.lowered_mm,523);
  await capture("grant");
  await plan(true);
  for(const [seq,key] of [[888,"missing"],[889,"zero"]]){
    await seek(seq);await capture(key);
  }
  if(await loc(".floorMini").count())await plan(false);
  await projections(mode==="direct"?raw.rows:raw.spots.map(seq=>raw.rows[seq-75]),0,true);
  await plan(false);
  await tap("[data-study=compare]");
  await page.waitForSelector("#rackRelay [data-tires]");
  assert.equal(await loc(".reachFloor").isVisible(),false);
  await tap("[data-study=native-high]");await visible(75);
  assert.equal(await loc(".reachFloor").count(),1);
  await tap("[data-home]");
  assert.equal(await loc(".reachFloor").isVisible(),false);
  assert.equal(await page.evaluate(()=>window.factoryWorkcells.inspection().direct_delivery),null);
  note.returned=true;
  assert.equal(note.requests.length,mode==="interrupt"?2:1);
  assert.deepEqual(note.errors,[]);
  await writeFile(join(output,"check.json"),JSON.stringify(note,null,2)+"\n");
  console.log("PASS",engine,size,mode,note.instants,"instants",note.measured,"readings",note.missing,"missing",note.zeros,"zero");
}finally{await browser.close();}
