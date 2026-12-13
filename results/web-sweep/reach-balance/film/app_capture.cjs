// Record the local published stage with the browser's normal input and render paths.
// The observer reads the draw call without modifying the scene, camera or controls.
// node app_capture.cjs http://127.0.0.1:8265/ OUTPUT [test]
const {strict:assert}=require("node:assert");
const {mkdirSync,readFileSync,writeFileSync}=require("node:fs");
const {createHash}=require("node:crypto");
const {gunzipSync}=require("node:zlib");
const {join}=require("node:path");
const {chromium}=require("playwright");
const [root,out,mode]=process.argv.slice(2);
assert.equal(new URL(root).hostname,"127.0.0.1");
const test=mode==="test";
const width=1440,height=900,dpr=2.5;
const base="results/endurance-v2/shipping-loaded-turn/";
const sha=v=>createHash("sha256").update(v).digest("hex");
const read=f=>readFileSync(join(base,f));
const unzip=f=>JSON.parse(gunzipSync(read(f)));
const f3=v=>+Number(v).toFixed(3);
const radius=JSON.parse(read("../shipping-pallet-matrix/plan.json")).wheel_radius_m;
const near=(x,y,eps=1e-10)=>assert.ok(Math.abs(x-y)<=eps,x+" differs from "+y);
const item="F-N2-L3-B5";
const pause=async p=>p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r()))));
async function main(){
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH});
  const q={schema:"loadwise-lift-balance-film/1",program:"Browser model and three independent recorded trials",
    width,height,dpr,item,browser:browser.version(),files:{},errors:[],runs:{}};
  try{
    mkdirSync(out,{recursive:false});
    const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:dpr,reducedMotion:"reduce"});
    const el=s=>page.locator("#rackRelay "+s);
    const click=async s=>{await el(s).click();await page.mouse.move(0,0)};
    const manifest=await page.request.get(root+"manifest.json");assert.ok(manifest.ok());
    q.manifest=sha(await manifest.body());
    page.on("pageerror",err=>q.errors.push(String(err).slice(0,180)));
    page.on("response",r=>{if(r.status()>=400&&new URL(r.url()).pathname!=="/api/square/status")q.errors.push(r.status()+" "+r.url())});
    page.on("request",r=>{if(!["GET","HEAD"].includes(r.method()))q.errors.push(r.method())});
    await page.goto(root+"?relay="+item+"&view=balance");
    await page.waitForSelector("#rackRelay[open] #reachPanel");
    await page.waitForFunction(()=>typeof window.renderRackRelay==="function");
    await page.evaluate(()=>{
      const original=window.renderRackRelay;
      window.renderRackRelay=(gl,cam)=>{
        const render=gl.render;
        gl.render=function(scene,...args){
          const v=render.call(gl,scene,...args);
          if(scene.name==="F-RT balance"&&scene.visible){
            const nodes={};
            for(const node of scene.children)if(node.name&&node.visible)
              nodes[node.name]=node.position.toArray().concat(node.quaternion.toArray());
            window.balanceDraw=nodes;
          }
          return v;
        };
        try{return original(gl,cam);}finally{gl.render=render;}
      };
    });
    await page.waitForFunction(()=>window.balanceDraw?.["F-RT rack pallet"]);
    await page.evaluate(()=>document.fonts.ready);
    const capture=async (id,meta={})=>{
      await pause(page);
      const frame=await page.evaluate(()=>{
        const dlg=document.querySelector("#rackRelay");
        const get=s=>dlg.querySelector(s);
        const fields={};
        for(const k of ["edge","stroke","cg","forks","speed","command","third","scene-note","observed","packet","macro-number","t"]){
          const node=get("[data-"+k+"]");
          if(node?.offsetWidth)fields[k]=node.textContent;
        }
        const boxes={};
        for(const k of [".relayViewport","[data-macro]",".benchStats","[data-packet]","[data-mass]","[data-wheel]","[data-scrub]","#reachPanel"]){
          const node=get(k);
          if(node?.getBoundingClientRect().width){
            const b=node.getBoundingClientRect();
            boxes[k]=[b.x,b.y,b.width,b.height].map(x=>+x.toFixed(3));
          }
        }
        return {fields,boxes,gaps:Array.from(dlg.querySelectorAll(".tireReadings td"),e=>Number(e.textContent)),nodes:window.balanceDraw};
      });
      const {nodes,...screen}=frame;
      if(meta.seq){
        const {seq,key}=meta;
        const run=archive[key];
        const row=run.frames[seq-1], names=run.link_order.rover;
        assert.equal(frame.fields.t,row.time_s.toFixed(2)+" s");
        const match=(id,v)=>{
          assert.equal(nodes[id]?.length,7,id);
          v.forEach((val,n)=>near(val,nodes[id][n]));
        };
        names.forEach((k,i)=>match("F-RT/"+k,row.poses.rover[i]));
        match(item,row.poses.selected_carton[0]);
        match("F-RT rack pallet",row.poses.pallet[0]);
        ["fl","fr","rl","rr"].forEach((n,i)=>near(frame.gaps[i],(row.poses.rover[names.indexOf("wheel_"+n)][2]-radius)*1000,.000501));
        if(key==="native-high")assert.equal(frame.fields.packet,wire[seq-1].command);
        screen.verifiedLinks=names.length+2;
      }
      const data=await page.screenshot({path:join(out,id+".jpg"),type:"jpeg",quality:97});
      assert.ok(data.length>150000);
      q.files[id]={...meta,...screen,sha256:sha(data)};
      if(Object.keys(q.files).length%25===1)console.log(Object.keys(q.files).length,id,data.length);
    };
    const archive={},wire=unzip("native-high/wire.json.gz");
    await capture("ballast");
    assert.equal(q.files.ballast.fields.edge,"222.2 mm behind");
    await click("[data-ballast]");await capture("empty");
    assert.equal(q.files.empty.fields.edge,"61.9 mm past");
    await click("[data-ballast]");await click("[data-trials]");
    const series=Array.from({length:46},(_,i)=>267+i);
    const native=[75,...Array.from({length:92},(_,i)=>75+Math.round(i*200/30)),
      686,...Array.from({length:48},(_,i)=>686+Math.round(i*50/30))];
    for(const key of ["direct-high","direct-low","native-high"]){
      const file=key+"/poses.json.gz",run=archive[key]=unzip(file);
      q.runs[key]={id:run.run_id,poses:sha(read(file)),trace:sha(read(key+"/trace.csv"))};
      if(key==="native-high")q.runs[key].wire=sha(read(key+"/wire.json.gz"));
      if(key!=="direct-high")await click("[data-study="+key+"]");
      await page.waitForFunction(k=>document.querySelector("#rackRelay [data-run-id]").textContent===k,run.run_id);
      const indexes=key==="native-high"?(test?[75,457,686,754]:native):(test?[267,289,297]:series);
      for(const seq of new Set(indexes)){
        const sample=run.frames[seq-1];
        await el("[data-scrub]").evaluate((e,v)=>{
          e.value=v;e.dispatchEvent(new Event("input",{bubbles:true}));
          if(+e.value!==v)throw Error("Clamped control");
        },seq-1);
        await page.waitForFunction(([time,z])=>document.querySelector("#rackRelay [data-t]")?.textContent===time&&
          window.balanceDraw?.["F-RT/fork"]?.[2]===z,[sample.time_s.toFixed(2)+" s",sample.poses.rover[run.link_order.rover.indexOf("fork")][2]]);
        await capture(key+"-"+seq,{key,seq});
      }
    }
    assert.deepEqual(q.errors,[]);
    if(!test)assert.equal(Object.keys(q.files).length,234);
    q.passed=true;
    console.log("VERIFIED",Object.keys(q.files).length,q.manifest);
  }finally{
    await browser.close();
    writeFileSync(join(out,"captures.json"),JSON.stringify(q,null,2)+"\n");
  }
}
main().catch(e=>{console.error(e);process.exitCode=1});
