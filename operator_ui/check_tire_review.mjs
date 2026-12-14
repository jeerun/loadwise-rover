// Exercise the local file and read its actual canvases with remote requests blocked.
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {gunzipSync} from "node:zlib";
import {createHash} from "node:crypto";
import {readFile,mkdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";

const [source,out,size="1440x900",engine="chromium",mode="full"]=process.argv.slice(2);
const [width,height]=size.split("x").map(Number);
const landscape=width>=640&&width>height&&height>=360;
assert.ok(source&&out&&width>=320&&(height>=480||landscape)&&["full","layout"].includes(mode));
assert.ok(["chromium","webkit"].includes(engine));
const full=mode==="full",touch=width<800||(engine==="webkit"&&width<=1024),
  root="results/web-sweep/reach-balance/tire";
const sha=b=>createHash("sha256").update(b).digest("hex");
const cargo=JSON.parse(await readFile(join(root,"cargo.json")));
const after=JSON.parse(await readFile(join(root,"rest.json")));
const motion=JSON.parse(gunzipSync(await readFile(join(root,"motion.json.gz"))));
const html=await readFile(source);
const films=JSON.parse(html.toString("utf8").split('id="pictures">')[1].split("</script>")[0]);
const evidence={schema:"loadwise-tire-browser/1",mode,width,height,engine,source:sha(html),
  touch,scope:"Desktop browser with optional touch viewport. No simulator or guest.",frames:[],pictures:0,
  screenshots:{},errors:[]};
if(full){
  const shots=JSON.parse(await readFile(join(root,"browser.json")));
  assert.equal(films.length,4);
  for(const [k,title] of ["rig_high","rig_low","tire_high","tire_low"].entries()){
    assert.equal(shots.frames[k].id,"film_"+title);
    for(const [i,image] of films[k].entries()){
      const raw=Buffer.from(image,"base64");
      const [n,,sum,length]=shots.frames[k].samples[i];
      assert.equal(n,i+267);assert.equal(raw.length,length);assert.equal(sha(raw),sum);
    }
  }
}
const browser=await createRequire(import.meta.url)("playwright")[engine].launch(
    engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
try{
  await mkdir(out);
  evidence.version=browser.version();
  const p=await browser.newPage({viewport:{width,height},hasTouch:touch,reducedMotion:"reduce"});
  p.setDefaultTimeout(12000);
  p.on("pageerror",e=>evidence.errors.push(e.message));
  p.on("request",r=>{if(!r.url().startsWith("file:"))evidence.errors.push("Unexpected request "+r.url().slice(0,100))});
  if(engine==="chromium")await p.context().setOffline(true);
  else await p.route(/^https?:/,r=>r.abort());
  const see=async(name,all=false)=>{
    const b=await p.screenshot({type:"jpeg",quality:92,fullPage:all});
    await writeFile(join(out,name+".jpg"),b);
    evidence.screenshots[name]=sha(b);
  };
  const floor=async (name,selector=".footprint")=>{
    const b=await p.locator(selector).screenshot({type:"jpeg",quality:92});
    await writeFile(join(out,name+".jpg"),b);
    evidence.screenshots[name]=sha(b);
  };
  const ready=n=>p.waitForFunction(n=>[...document.querySelectorAll("article")].filter(a=>+a.dataset.seq===n).length===2,n);
  const visit=async n=>{
    await p.locator("#timeline").evaluate((e,i)=>{
      e.value=i;e.dispatchEvent(new Event("input",{bubbles:true}));
    },n-267);
    await ready(n);
  };
  const tap=id=>touch?p.locator("#"+id).tap():p.locator("#"+id).click();
  const status=async(n,crop=false)=>{
    await ready(n);
    const sample=await p.evaluate(()=>{
      const text=sel=>document.querySelector(sel).textContent;
      return {clock:text("#clock"),step:+document.querySelector("#timeline").value,metric:document.querySelector("#metric").value,
        lines:[...document.querySelectorAll("#curve polyline")].map(e=>e.points.numberOfItems),
        counts:document.querySelectorAll("#trials details").length,issue:!document.querySelector("#problem").hidden,
        cards:[...document.querySelectorAll("article")].map(card=>{
          const q=s=>card.querySelector(s);
          return [card.dataset.run,+card.dataset.seq,q(".gap").textContent,q(".speed").textContent,
                  +q(".arc").getAttribute("cy"),q(".glass").getAttribute("viewBox"),q(".stroke").textContent];
        }),labels:[text("#high"),text("#low")],
        forces:[...document.querySelectorAll("#readings tr:nth-child(5) td")].map(e=>e.textContent),
        plan:[...document.querySelectorAll(".axles")].map(q=>({
          clock:q.querySelector(".stamp").textContent,
          cells:[...q.querySelectorAll(".gaugeRead")].map(r=>[r.firstChild.textContent,r.querySelector("b").textContent,
            r.querySelector("span").textContent]),
          marks:[...q.querySelectorAll(".axleMarks circle")].map(c=>[+c.getAttribute("r"),c.getAttribute("stroke-dasharray"),
            +c.getAttribute("cx"),+c.getAttribute("cy")])
        })),
        horizontal:document.documentElement.scrollWidth};
    });
    assert.ok(sample.horizontal<=width);
    assert.deepEqual(sample.lines,[46,46]);
    assert.equal(sample.step,n-267);assert.equal(sample.counts,9);assert.equal(sample.issue,!full);
    const i=n-267;
    for(const [j,key] of ["direct-high","direct-low"].entries()){
      const run=motion.jobs[key],r=run.frames[i];
      const data=cargo.runs.find(x=>x.run===run.run).detail[i];
      const [id,seq,gap,speed,cy,view,stroke]=sample.cards[j];
      assert.equal(id,r.run);assert.equal(seq,n);assert.equal(sample.clock,data.time_s.toFixed(2)+" s");
      assert.ok(Math.abs(cy-(864-12*(80+data.gap_mm)))<1e-8);
      assert.equal(view,crop?"384 456 768 480":"0 0 1536 960");
      assert.equal(speed,r.speed.toFixed(2)+" m/s");assert.equal(stroke,r.stroke.toFixed(3)+" m");
      assert.equal(sample.forces[j],r.forces[2]==null?"—":r.forces[2].toFixed(1)+" N");
      const value=(text,v)=>{
        if(text.includes("<")||text.includes(">"))assert.ok(Math.abs(v)<.001&&text.includes(".001"));
        else assert.equal(parseFloat(text.replace("−","-")),Number(v.toFixed(3)));
      };
      value(gap,data.gap_mm);value(sample.labels[j],data[sample.metric]);
      const plan=sample.plan[j];
      assert.equal(plan.clock,sample.clock);
      assert.equal(plan.cells.length,4);assert.equal(plan.marks.length,8);
      for(const [k,code] of ["fl","fr","rl","rr"].entries()){
        const [label,mm,newtons]=plan.cells[k],f=r.forces[motion.axis.indexOf(code)];
        const height=(r.links["wheel_"+code][2]-.080)*1000;
        assert.equal(label,["Front left","Front right","Rear left","Rear right"][k]);
        value(mm,height);
        assert.equal(newtons,f==null?"—":f.toFixed(1)+" N");
        const [ring,dot]=plan.marks.slice(2*k,2*k+2);
        assert.deepEqual(ring,[21,f==null?"4 4":"none",k%2?91:25,k<2?34:136]);
        assert.deepEqual(dot.slice(2),ring.slice(2));
        assert.ok(Math.abs(dot[0]*dot[0]*4-(f??0))<1e-8);
      }
    }
    if(full){
      const matched=await p.evaluate(async({images,crop})=>{
        const panels=Array.from(document.querySelectorAll("article"));
        const actual=[...panels.map(p=>p.querySelector(".rig")),...panels.map(p=>p.querySelector(".wheel"))];
        return Promise.all(actual.map(async(c,j)=>{
          const src=new Image();
          src.src="data:image/webp;base64,"+images[j];
          await src.decode();
          const expected=document.createElement("canvas");
          expected.width=c.width;expected.height=c.height;
          // Match the presentation canvas. Chromium can otherwise switch
          // only the repeatedly sampled canvas to software after two reads.
          const g=expected.getContext("2d",{alpha:false,willReadFrequently:false});
          if(j>=2&&crop)g.drawImage(src,384,456,768,480,0,0,1536,960);
          else g.drawImage(src,0,0);
          // One independent read across the tire and one cut through the entire truck.
          const n=j<2?[c.width>>1,0,1,c.height]:[0,crop?818:853,c.width,1];
          const a=c.getContext("2d").getImageData(...n).data;
          const b=g.getImageData(...n).data;
          return a.every((v,k)=>v===b[k]);
        }));
      },{images:films.map(set=>set[i]),crop});
      assert.deepEqual(matched,[true,true,true,true]);
      evidence.pictures+=4;
    }
    return [n,sample.clock,sample.labels,sample.forces,sample.plan.map(side=>side.cells.map(c=>c.slice(1)))];
  };
  await p.goto(pathToFileURL(resolve(source)).href);
  await ready(289);
  await see("peak");
  await see("full",true);
  evidence.peak=await status(289);
  await tap("zoom");
  await p.waitForSelector('.glass[viewBox="384 456 768 480"]');
  evidence.zoom=await status(289,true);
  await see("detail");
  await tap("outline");
  assert.equal(await p.locator(".guide").first().isVisible(),false);
  await tap("outline");await tap("zoom");
  await p.waitForSelector('.glass[viewBox="0 0 1536 960"]');
  await floor("footprint");
  // Exercise these controls independently from the camera transport.
  await tap("atBrake");evidence.before=await status(275);
  await tap("rightPeak");evidence.swing=await status(281);await floor("swing");
  await tap("leftPeak");assert.deepEqual(await status(289),evidence.peak);
  await visit(267);
  await tap("play");
  await ready(269);
  await tap("play");
  const now=Number(await p.locator("#timeline").inputValue());
  await p.waitForTimeout(380);
  assert.equal(Number(await p.locator("#timeline").inputValue()),now);
  await tap("brake");await ready(275);
  await tap("prev");await ready(274);
  await tap("next");await ready(275);
  await p.locator("#timeline").focus();await p.keyboard.press("ArrowRight");await ready(276);
  await tap("peak");await ready(289);
  for(const field of ["pallet_mm","box_mm","roll_deg","tip_mm","gap_mm"]){
    await p.locator("#metric").selectOption(field);
    await status(289);
  }
  for(let n=267;n<=312;n++){
    await visit(n);
    evidence.frames.push(await status(n));
  }
  if(full){
    // Delay the first decode after restart until the operator has paused.
    // Screenshots and the normal traversal above use unmodified decoding.
    await p.evaluate(()=>{
      const proto=HTMLImageElement.prototype,decode=proto.decode;
      const wait=new Promise(resolve=>{window.releaseStill=()=>{proto.decode=decode;resolve()}});
      window.outstanding=0;
      proto.decode=async function(){
        window.outstanding++;
        try{await wait;await decode.call(this)}finally{window.outstanding--}
      };
    });
    await tap("play");
    await p.waitForFunction(()=>window.outstanding===4);
    await tap("play");
    assert.equal(await p.locator("#play").textContent(),"Play 0.1×");
    await p.evaluate(()=>window.releaseStill());
    await p.waitForFunction(()=>window.outstanding===0);
    await p.waitForTimeout(240);
    evidence.held=await status(312);
    assert.deepEqual(evidence.held,evidence.frames.at(-1));
  }
  evidence.rest=[];
  const choose=p.locator("#afterRun");
  await tap("seeReturn");
  await p.waitForFunction(()=>location.hash==="#after"&&document.getElementById("afterRun").getBoundingClientRect().top<innerHeight);
  assert.equal(await choose.inputValue(),motion.jobs["direct-high"].run);
  await floor("rest","#after");
  for(let i=0;i<9;i++){
    const series=after.runs[i];
    assert.equal(series.run,cargo.runs[i].run);
    await choose.selectOption(series.run);
    const {points,mask,readouts,mark}=await p.evaluate(()=>{
      const plot=document.querySelector("#returnTrace");
      const left=44,w=(plot.viewBox.baseVal.width-7-left)/301;
      const line=plot.querySelector("path[stroke-width='2']");
      const points=line.getAttribute("d").split(/[ML]/).slice(1).map(t=>t.split(" ").map(Number));
      const cells=Array(301).fill(0);
      for(const bar of plot.querySelectorAll("rect[data-range]")){
        const x=bar.x.baseVal.value,y=bar.y.baseVal.value,dx=bar.width.baseVal.value;
        const [corner,start,end]=bar.dataset.range.split("/").map(Number);
        if(y!==124+20*corner||Math.abs(x-left-w*start)>.001||Math.abs(dx-w*(1+end-start))>.001)
          throw Error("Tire force trace moved");
        for(let j=start;j<=end;j++)cells[j]+=1<<corner;
      }
      return {points:points.map(([x,y])=>[(x-left)/w-.5,(106-y)/37]),mask:cells,
        mark:(plot.querySelector("circle").cx.baseVal.value-left)/w-.5,
        readouts:["afterID","afterPeak","afterComplete","afterSpeed","afterCount"].map(k=>
          document.getElementById(k).textContent).concat([...document.querySelectorAll(".endCheck td")].map(
          c=>c.textContent))};
    });
    assert.equal(points.length,301);
    assert.equal(mask.length,301);
    assert.ok(Math.abs(mark-(series.peak-series.brake))<.001);
    assert.equal(readouts[0],series.run);
    assert.equal(readouts[2],"51 / 51");
    assert.deepEqual(readouts.slice(5),series.rest.final_n.map(v=>v.toFixed(1)+" N"));
    const raw=series.strip.map(([v,k],j)=>{
      assert.ok(Math.abs(points[j][0]-j)<1e-6&&Math.abs(points[j][1]-v)<1e-8);
      assert.equal(mask[j],k);
      return [Math.round(points[j][1]*1e6),mask[j]];
    });
    evidence.rest.push([readouts,sha(JSON.stringify(raw))]);
    const row=p.locator("#trials details").nth(i);
    await row.locator("summary").click();assert.ok(await row.locator(".run-id").isVisible());
    assert.equal(await row.locator(".run-id").textContent(),cargo.runs[i].run);
  }
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.deepEqual(evidence.errors,[]);
  await writeFile(join(out,"check.json"),JSON.stringify(evidence,null,2)+"\n");
  console.log("PASS",mode,engine,size,evidence.frames.length,"instants",evidence.pictures,"image checks");
}finally{await browser.close()}
