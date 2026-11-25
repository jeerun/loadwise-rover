// Compare the offline two-carrier desk to the original Gazebo observations and QNX replies.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,browser,html="submission/index.html",out="build/fleet-review"]=process.argv.slice(2);
if(!python||!browser) throw Error("Supply Python and Chromium executables, followed by optional HTML and output paths.");
const hash=data=>createHash("sha256").update(data).digest("hex");
const rawPage=await readFile(html);
const report={schema:"loadwise-fleet-browser/1",page_sha256:hash(rawPage),offline:true,viewports:{},screenshots:{}};
const keys=["rolling-pass","hold-release","swapped-pass","blocked-bay"];
const evidence=new Map();
const close=(x,y,tol=1e-8)=>assert.ok(Number.isFinite(x)&&Math.abs(x-y)<=tol,`Expected ${y}, received ${x}`);
await mkdir(out,{recursive:true});

for(const key of keys){
  const dir=path.join("results/endurance-v2/traffic",key);
  const [trial,receipt,trace,poses,wire]=await Promise.all(
    ["trial.json","receipt.json","trace.csv","poses.json.gz","exchange.ndjson.gz"].map(file=>readFile(path.join(dir,file))));
  const mission=JSON.parse(trial),native=JSON.parse(receipt),motion=JSON.parse(gunzipSync(poses));
  assert.equal(mission.run_id,motion.run_id);assert.equal(native.run_id,motion.run_id);
  assert.equal(native.execution,"LIVE QNX");assert.equal(native.guest_identity.system,"QNX");
  assert.equal(hash(poses),mission.files["poses.json.gz"]);assert.equal(hash(trace),mission.files["trace.csv"]);
  assert.equal(hash(wire),native.exchange_sha256);
  const [header,...lines]=trace.toString().trim().split(/\r?\n/);
  const fields=header.split(","),packets=gunzipSync(wire).toString().trim().split("\n").map(s=>JSON.parse(s));
  assert.equal(lines.length,motion.frames.length);assert.equal(lines.length,packets.length);
  const rows=lines.map((line,i)=>{
    const cols=line.split(","),values=Object.fromEntries(fields.map((k,j)=>[k,cols[j]]));
    const frame=motion.frames[i],reply=packets[i].reply.split(" "),seq=i+1;
    assert.equal(seq,Number(values.seq));assert.equal(seq,frame.seq);assert.equal(seq,packets[i].seq);
    assert.deepEqual(reply.slice(0,4),["LWTRAFFIC1","C",mission.run_id,String(seq)]);
    assert.equal(values.reason,reply[11]);close(+values.time_s,frame.time_s);
    const cars=["a","b"].map((id,n)=>{
      const pose=frame["poses_"+id][motion.link_order.indexOf("base")];
      close(+values[id+"_x_m"],pose[0]);close(+values[id+"_y_m"],pose[1]);
      close(+values[id+"_cap_mps"],+reply[9+n]);const speed=+values[id+"_speed_mps"];
      return {lane:reply[4+n],hold:reply[6+n]==="1",cap:+reply[9+n],speed,
              x:pose[0],y:pose[1],yaw:+values[id+"_yaw_rad"],state:values[id+"_state"]};
    });
    return {run:mission.run_id,seq,time:frame.time_s,reason:values.reason,clearance:+values.clearance_m,cars};
  });
  const closest=rows.reduce((min,s)=>s.clearance<min.clearance?s:min);
  const events={reservation:rows[0],closest,clear:rows.find(s=>s.reason==="PRIORITY_CLEAR"),
    "zero-cap":rows.find(s=>s.cars.some(c=>c.cap===0))};
  const cars=rows.flatMap(s=>s.cars),xx=cars.map(c=>c.x),yy=cars.map(c=>c.y);
  const bounds=[Math.min(...xx),Math.max(...xx),Math.min(...yy),Math.max(...yy)];
  const values=cars.flatMap(c=>[c.speed,c.cap]);
  const speedRange=[Math.floor(Math.min(0,...values)*4)/4,Math.ceil(Math.max(.25,...values)*4)/4];
  evidence.set(key,{run:mission.run_id,rows,events,bounds,speedRange});
}

// Capture the real 2D context at each carrier's yaw rotation. Coordinates are device pixels.
function observeMap() {
  const p=CanvasRenderingContext2D.prototype,rotate=p.rotate,paths=new WeakMap(),curves=new WeakMap();
  window.fleetPaintedBodies=[];
  p.rotate=function(angle){
    if(this.canvas.id==="trafficMap"){
      const {e,f}=this.getTransform();
      window.fleetPaintedBodies.push({x:e,y:f,angle});
      if(window.fleetPaintedBodies.length>2)window.fleetPaintedBodies.shift();
    }
    return rotate.apply(this,arguments);
  };
  // The four full series are cached on a detached canvas. Only retain paths
  // from the particular layer the visible fleet chart actually composites.
  for(const name of ["beginPath","moveTo","lineTo","stroke"]){
    const original=p[name];
    p[name]=function(x,y){
      if(!this.canvas.isConnected&&!this.canvas.id){
        if(name==="beginPath")paths.set(this,[]);
        else if(name==="stroke"){
          const points=paths.get(this);
          if(points?.length>=200){
            const keep=curves.get(this.canvas)||[];
            keep.push({points,dashed:this.getLineDash().length>0});
            curves.set(this.canvas,keep.slice(-4));
          }
        }else paths.get(this)?.push([x,y]);
      }
      return original.apply(this,arguments);
    };
  }
  const drawImage=p.drawImage,arc=p.arc;
  p.drawImage=function(layer){
    if(this.canvas.id==="fleetTimeline"){window.fleetCurve=curves.get(layer);window.fleetDots=[];}
    return drawImage.apply(this,arguments);
  };
  p.arc=function(x,y){
    if(this.canvas.id==="fleetTimeline")window.fleetDots.push([x,y]);
    return arc.apply(this,arguments);
  };
}

// Read the displayed values separately from the record exporter. Two small pixel digests
// confirm that the map and chart really repaint, even if an element's metadata is updated.
function inspect(){
  const by=id=>document.getElementById(id);
  const binding=id=>({...by(id).dataset});
  function pixels(id){
    const canvas=by(id), c=canvas.getContext("2d");
    const {data}=c.getImageData(0,0,canvas.width,canvas.height);
    let h=2166136261;
    for(let i=0;i<data.length;i+=4) h=Math.imul(h^((data[i]<<16)|(data[i+1]<<8)|data[i+2]),16777619);
    return {width:canvas.width,height:canvas.height,fingerprint:h>>>0};
  }
  const card=id=>{
    const node=by(id);
    const displayed=Object.fromEntries([...node.querySelectorAll("[data-field]")].map(e=>[e.dataset.field,e.textContent.trim()]));
    return {data:binding(id),displayed};
  };
  return {run:binding("fleetReadout"),map:binding("trafficMap"),plot:binding("fleetTimeline"),
    cards:[card("fleetA"),card("fleetB")],reason:binding("fleetReason").reason,
    receipt:JSON.parse(by("trafficProof").textContent),time:Number(by("trafficTime").value),stamp:by("trafficStamp").textContent,
    mapPixels:pixels("trafficMap"),plotPixels:pixels("fleetTimeline"),paintedBodies:window.fleetPaintedBodies,
    curveValues:window.fleetCurve?.map(s=>({point:s.points[Number(binding("fleetTimeline").seq)-1],dashed:s.dashed})),
    dots:window.fleetDots,
    overflow:document.documentElement.scrollWidth-innerWidth,
    events:Array.from(by("fleetEvent").options).map(o=>({value:o.value,disabled:o.disabled})),active:document.activeElement.id};
}

function verify(snapshot,row){
  for(const binding of [snapshot.run,snapshot.map,snapshot.plot]){
    assert.equal(binding.run,row.run);assert.equal(Number(binding.seq),row.seq);close(Number(binding.timeS),row.time);
  }
  assert.equal(snapshot.reason,row.reason);
  assert.equal(snapshot.receipt.run,row.run);assert.equal(snapshot.receipt.sample,row.seq);
  close(snapshot.receipt.measured_envelope_clearance_m,row.clearance);
  assert.equal(snapshot.receipt.carrier_a,row.cars[0].state);assert.equal(snapshot.receipt.carrier_b,row.cars[1].state);
  close(snapshot.time,row.time,.01001);close(parseFloat(snapshot.stamp),row.time,.0051);
  for(const [i,card] of snapshot.cards.entries()){
    const car=row.cars[i],data=card.data,text=card.displayed;
    assert.equal(data.lane,car.lane);assert.equal(data.hold,String(car.hold));
    close(+data.capMps,car.cap);close(+data.speedMps,car.speed);
    assert.match(text.lane,car.lane==="main"?/main lane/i:/passing bay/i);
    assert.match(text.permit,car.hold?/hold at line/i:/proceed/i);
    for(const [field,expected] of [["cap",car.cap],["speed",car.speed]]){
      assert.match(text[field],/m\/s/);
      close(parseFloat(text[field]),expected,.005001);
    }
  }
  for(const img of [snapshot.mapPixels,snapshot.plotPixels]){
    assert.ok(img.width>160&&img.height>40,"The plot or map collapsed.");
  }
  const trial=[...evidence.values()].find(t=>t.run===row.run);
  const [xmin,xmax,ymin,ymax]=trial.bounds;
  const {width,height}=snapshot.mapPixels,scale=Math.min((width-52)/(xmax-xmin+1.25),(height-18)/(ymax-ymin+1.35));
  assert.equal(snapshot.paintedBodies.length,2);
  for(const [i,c] of row.cars.entries()){
    const drawn=snapshot.paintedBodies[i];
    close(drawn.x,width*.5+(c.x-(xmin+xmax)*.5)*scale,.025);
    close(drawn.y,height*.5-(c.y-(ymin+ymax)*.5)*scale,.025);
    close(drawn.angle,-c.yaw,1e-8);
  }
  const [lo,hi]=trial.speedRange,plot=snapshot.plotPixels,laneHeight=(plot.height-44)/2;
  const px=43+(plot.width-56)*row.time/trial.rows.at(-1).time;
  assert.deepEqual(snapshot.curveValues.map(p=>p.dashed),[false,true,false,true]);
  for(const [i,car] of row.cars.entries()){
    const ordinate=v=>10+i*(laneHeight+14)+laneHeight*(hi-v)/(hi-lo);
    const [measured,cap]=snapshot.curveValues.slice(i*2,i*2+2).map(curve=>curve.point);
    close(measured[0],px,.01);close(measured[1],ordinate(car.speed),.01);
    close(cap[0],px,.01);close(cap[1],ordinate(car.cap),.01);
    close(snapshot.dots[i][0],px,.01);close(snapshot.dots[i][1],ordinate(car.speed),.01);
  }
  assert.ok(snapshot.overflow<=1,"Page overflows the viewport by "+snapshot.overflow);
}

await withBrowser(python,browser,async({cdp,evaluate,info,exceptions})=>{
  report.browser=info.product;
  // A mobile-style overlay scrollbar avoids repeating native window chrome in a scroll capture.
  await cdp("Emulation.setScrollbarsHidden",{hidden:true});
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:"("+observeMap.toString()+")()"});
  await cdp("Network.enable");
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  const url=pathToFileURL(path.resolve(html)).href;
  const read=()=>evaluate("("+inspect.toString()+")()");
  async function select(id,value){
    await evaluate(`(()=>{const el=document.getElementById(${JSON.stringify(id)}); el.value=${JSON.stringify(value)};
      if (el.value!==${JSON.stringify(value)}) throw Error("Missing selectable value");el.dispatchEvent(new Event("change",{bubbles:true}));})()`);
  }
  async function shot(name){
    // Keep the real 390x844 or desktop viewport fixed. A tall emulated capture
    // can relayout preceding viewport-relative sections and move a document-space crop.
    const region=await evaluate(`(()=>{const r=document.getElementById("traffic").getBoundingClientRect();
      const b=document.getElementById("fleetReadout").getBoundingClientRect();
      return {top:Math.floor(r.top+scrollY)-8,height:Math.ceil(b.bottom-r.top)+18,width:innerWidth};})()`);
    const tiles=[];
    for(let offset=0;offset<region.height;){
      const y=region.top+offset;
      const pos=await evaluate(`(async()=>{scrollTo({left:0,top:${y}-100,behavior:"instant"});
        await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
        return {top:scrollY,w:innerWidth,h:innerHeight};})()`);
      const from=y-pos.top,n=Math.min(region.height-offset,pos.h-from-8);
      assert.ok(from>=0&&n>0&&pos.w===region.width,"Invalid scroll capture");
      const capture=await cdp("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});
      tiles.push({source:capture.data,from,offset,n});offset+=n;
    }
    const jpeg=await evaluate(`(async()=>{const c=document.createElement("canvas"),tiles=${JSON.stringify(tiles)};
      c.width=${region.width};c.height=${region.height};const g=c.getContext("2d");
      for(const p of tiles){const im=new Image();im.src="data:image/png;base64,"+p.source;await im.decode();
        g.drawImage(im,0,p.from,c.width,p.n,0,p.offset,c.width,p.n);}
      return c.toDataURL("image/jpeg",.88).split(",")[1];})()`);
    const bytes=Buffer.from(jpeg,"base64");
    await writeFile(path.join(out,name),bytes);report.screenshots[name]=hash(bytes);
  }
  for(const [view,width,height] of [["desktop",1440,900],["mobile",390,844]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:url+"#control-room"});
    await until(()=>evaluate("document.getElementById('control-room')?.open && document.body.dataset.ready==='true'"),"offline control room");
    await evaluate("document.getElementById('roomTrafficLink').click()");
    await until(()=>evaluate("location.hash==='#traffic' && !document.getElementById('control-room').open && document.getElementById('fleetTimeline')?.width>100"),"fleet overview");
    const tests={};report.viewports[view]={width,height,cases:tests};
    for(const key of keys){
      const trial=evidence.get(key), rec={run_id:trial.run,samples:{}};
      tests[key]=rec;
      await select("trafficCase",key);
      if(key==="rolling-pass"){
        await evaluate("document.querySelector('[data-bay-shot=hall]').click(); document.getElementById('workingPlate').decode()");
        const initial=await read();
        verify(initial,trial.events.closest);
        assert.ok(await evaluate("!document.getElementById('bayMedia').hidden && !document.getElementById('workingPlate').hidden && document.getElementById('workingPlate').naturalWidth===3840"));
        assert.equal(initial.receipt.sample,273);
        await shot("fleet-hall-"+view+".jpg");
      }
      for(const [event,row] of Object.entries(trial.events)){
        if(!row)continue;
        await select("fleetEvent",event);
        const s=await read();
        try {verify(s,row);} catch(error){throw new Error(`${view}, ${key}, ${event}, source sample ${row.seq}: ${error.message}`,{cause:error});}
        rec.samples[event]={seq:row.seq,time_s:row.time,reason:row.reason,map:s.mapPixels.fingerprint,chart:s.plotPixels.fingerprint};
        if(event==="clear")assert.notEqual(row.reason,trial.rows[row.seq-2].reason);
        if(key==="blocked-bay"&&event==="zero-cap"){
          assert.ok(row.cars.some(c=>c.cap===0&&Math.abs(c.speed)>.1),"Missing continued physical motion after the zero permit");
          await shot("fleet-blocked-"+view+".jpg");
        }
        if(key==="rolling-pass"&&event==="closest")await shot("fleet-overview-"+view+".jpg");
      }
      assert.notEqual(rec.samples.reservation.chart,rec.samples.closest.chart,"The chart failed to redraw");
      assert.notEqual(rec.samples.reservation.map,rec.samples.closest.map,"The map failed to redraw");
      if(key==="blocked-bay"){
        const s=await read();assert.ok(!s.events.some(e=>e.value==="clear"&&!e.disabled),"Blocked encounter offers a fabricated priority-clear event");
      }
    }
    const blocked=evidence.get("blocked-bay");
    await select("fleetEvent","zero-cap");
    await evaluate("document.getElementById('trafficTime').focus()");
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"ArrowRight",code:"ArrowRight",windowsVirtualKeyCode:39});
    const moved=await read();verify(moved,blocked.rows[blocked.events["zero-cap"].seq]);
    assert.equal(moved.active,"trafficTime");
    report.viewports[view].keyboard_seq=Number(moved.run.seq);
    const pos=await evaluate(`(()=>{const c=document.getElementById("fleetTimeline");
      c.scrollIntoView({block:"center",behavior:"instant"});const r=c.getBoundingClientRect();
      return {x:r.left+r.width*.68,y:r.top+r.height*.45};})()`);
    await cdp("Input.dispatchMouseEvent",{type:"mousePressed",button:"left",clickCount:1,...pos});
    await cdp("Input.dispatchMouseEvent",{type:"mouseReleased",button:"left",clickCount:1,...pos});
    const scrubbed=await read();const row=blocked.rows[Number(scrubbed.run.seq)-1];
    verify(scrubbed,row);
    assert.ok(row.time>blocked.rows.at(-1).time*.50&&row.time<blocked.rows.at(-1).time*.85,"Clicking the chart did not seek in its middle region");
    report.viewports[view].chart_click_seq=row.seq;
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(out,"receipt.json"),JSON.stringify(report,null,2)+"\n");
console.log("PASS four two-carrier policies, matched native events and telemetry on desktop and 390 px offline.");
