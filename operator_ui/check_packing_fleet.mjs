// Independent offline browser joins to four-carrier poses, wheel efforts and guest packets.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {withBrowser,until} from "./chromium.mjs";

const [python,chrome,html="submission/Packing-Fleet.html",out="build/packing-fleet-browser"]=process.argv.slice(2);
if(!python||!chrome)throw Error("Supply the project Python and Chrome executables");
const folder="results/endurance-v2/portal-fleet",studio="results/endurance-review/packing-map/studio";
const file=pathToFileURL(path.resolve(html)).href,sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const json=async name=>JSON.parse(await readFile(name)),gz=async name=>JSON.parse(gunzipSync(await readFile(name)));
const [motion,wire,audit,page,trace]=await Promise.all([
  gz(folder+"/poses.json.gz"),gz(folder+"/wire.json.gz"),json(folder+"/report.json"),readFile(html),readFile(folder+"/trace.csv","utf8")]);
const [header,...lines]=trace.trim().split(/\r?\n/),keys=header.split(",");
const rows=lines.map(line=>Object.fromEntries(line.split(",").map((v,j)=>[keys[j],v])));
const replies=new Map(wire.filter(([dir,v])=>dir==="rx"&&v.startsWith("LW3 C ")).map(([,v])=>[v.split(" ")[3],v]));
const frameAt=t=>motion.frames.findIndex(f=>Math.abs(f.time_s-t)<1e-8);
const photo=await json(studio+"/fleet-camera.json").catch(e=>{if(e.code!=="ENOENT")throw e;return null});
const movie=await json(studio+"/passage-camera.json").catch(e=>{if(e.code!=="ENOENT")throw e;return null});
if(photo)assert.equal(sha(await readFile(studio+"/"+photo.file)),photo.sha256);
if(movie)assert.equal(sha(await readFile(studio+"/"+movie.file)),movie.sha256);
const report={schema:"loadwise-packing-fleet-browser/1",run_id:motion.run_id,page_sha256:sha(page),
  photo_sha256:photo?.sha256??null,movie_sha256:movie?.sha256??null,offline:true,viewports:{},images:{}};
const names=["transfer","standby_1","standby_2","standby_3"];
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
  report.browser=info.product;
  await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  for(const [name,width,height] of [["desktop",1440,900],["phone",390,844]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:name==="phone"});
    await cdp("Page.navigate",{url:"about:blank"});await until(()=>evaluate("location.href==='about:blank'"),"fresh document");
    await cdp("Page.navigate",{url:file});await until(()=>evaluate("document.body?.dataset.ready==='true'"),"recorded page");
    const read=()=>evaluate(`(()=>{
      const q=id=>document.getElementById(id), cells=id=>Array.from(q(id).rows,r=>Array.from(r.cells,c=>c.textContent));
      return {tick:+document.body.dataset.tick,sample:+document.body.dataset.sample,mode:document.body.dataset.mode,time:q("time").textContent,
        packet:q("packet").textContent,requested:q("requested").textContent,approved:q("approved").textContent,speed:q("measured").textContent,
        positions:cells("vehicles"),torques:cells("efforts"),overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth),
        shown:["plate","plan","film"].filter(id=>q(id).getBoundingClientRect().height>0),
        features:Array.from(q("plan").querySelectorAll("[data-feature]"),e=>e.dataset.feature),
        profilePoints:q("profile").querySelector("polyline")?.points.numberOfItems,
        natural:q("plate").naturalWidth,run:q("source").textContent,rise:q("rise").textContent};
    })()`);
    function verify(view,index,mode){
      const frame=motion.frames[index],row=rows[index],reply=replies.get(row.command_seq);
      assert.equal(view.sample,index);assert.equal(view.tick,frame.tick);assert.equal(view.mode,mode);
      assert.deepEqual(view.shown,[mode==="photo"?"plate":mode],"one visible inspection surface");
      assert.equal(view.time,frame.time_s.toFixed(2)+" s");assert.ok(view.run.includes(motion.run_id));
      assert.equal(view.approved,reply?Number(reply.split(" ")[8]).toFixed(3)+" m/s":"—");
      assert.equal(view.requested,Number(row.nominal_mps).toFixed(3)+" m/s");
      assert.equal(view.speed,Number(row.speed_mps).toFixed(3)+" m/s");
      if(reply)assert.equal(view.packet,reply);
      assert.deepEqual(view.features,["cable-protector","receiving-deck"]);assert.equal(view.profilePoints,motion.frames.length);
      assert.equal(view.overflow,0);assert.equal(view.positions.length,4);
      for(const [k,vehicle] of names.entries()){
        const [x,y]=frame.poses[vehicle][motion.link_order.indexOf("base")];
        assert.ok(Math.abs(Number(view.positions[k][2])-x)<=.0005001);assert.ok(Math.abs(Number(view.positions[k][3])-y)<=.0005001);
        assert.equal(view.positions[k][1],k?"Host parking brake":"QNX governor");
        assert.deepEqual(view.torques[k].slice(1).map(Number),frame.wheel_torque_nm[vehicle].map(n=>Number(n.toFixed(3))));
      }
      const z=frame.poses.transfer[0][2]-motion.frames[0].poses.transfer[0][2];
      assert.ok(Math.abs(Number(view.rise.match(/(-?[\d.]+) mm/)[1])-1000*z)<=.051);
    }
    const snap=async label=>{await evaluate("window.scrollTo(0,0)");
      const {data}=await cdp("Page.captureScreenshot",{format:"jpeg",quality:88});
      const bytes=Buffer.from(data,"base64"),filename=name+"-"+label+".jpg";
      await writeFile(path.join(out,filename),bytes);report.images[filename]=sha(bytes)};
    const crossed=frameAt(audit.crossing_front_s);
    if(photo){
      await until(()=>evaluate("document.getElementById('plate').naturalWidth===3840"),"full-resolution plate");
      const initial=await read();verify(initial,frameAt(photo.time_s),"photo");
      const embedded=await evaluate("document.getElementById('plateData').textContent.trim()");
      assert.equal(sha(Buffer.from(embedded,"base64")),photo.sha256);
      if(name==="desktop")await snap("photograph");
    }else verify(await read(),crossed,"plan");
    const selected={};
    for(const [button,t] of [["entry",audit.crossing_front_s],["cable",audit.wheel_first_surface_sample_s.fl["cable-protector"]],
      ["ramp",audit.wheel_first_surface_sample_s.fl["receiving-deck"]],["end",audit.duration_s]]){
      await click(button);const v=await read();verify(v,frameAt(t),"plan");selected[button]=v.tick;
      if(button==="ramp")await snap("floor-plan");
    }
    const downloaded=await evaluate(`(async()=>{
      let content,file;
      const create=URL.createObjectURL, click=HTMLAnchorElement.prototype.click;
      URL.createObjectURL=function(blob){content=blob.text();return create.call(this,blob)};
      HTMLAnchorElement.prototype.click=function(){file=this.download};
      try{document.getElementById("export").click();return {file,payload:JSON.parse(await content)}}
      finally{URL.createObjectURL=create;HTMLAnchorElement.prototype.click=click}
    })()`);
    const last=motion.frames.at(-1),sample=downloaded.payload;
    assert.equal(downloaded.file,motion.run_id+"-"+last.tick+".json");assert.equal(sample.tick,last.tick);
    assert.equal(sample.run_id,motion.run_id);assert.equal(sample.qnx_command,replies.get(rows.at(-1).command_seq));
    assert.equal(sample.requested_mps,Number(rows.at(-1).nominal_mps));
    for(const id of names){
      assert.ok(Math.abs(sample.vehicles[id].z_m-last.poses[id][0][2])<1e-7);
      assert.deepEqual(Object.values(sample.vehicles[id].wheel_torque_nm),last.wheel_torque_nm[id]);
    }
    await evaluate("const clock=document.getElementById('clock');clock.value=3;clock.dispatchEvent(new Event('input'))");
    verify(await read(),3,"plan");await click("play");
    await until(()=>evaluate("Number(document.body.dataset.sample)>6"),"moving timeline");await click("play");
    if(photo){
      await click("inspect");verify(await read(),frameAt(photo.time_s),"photo");
      await until(()=>evaluate("document.getElementById('fullImage').naturalWidth===3840"),"native image decode");
      await click("pixels");assert.equal(await evaluate("document.getElementById('fullImage').getBoundingClientRect().width"),3840);
      await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
      await until(()=>evaluate("!document.getElementById('lightbox').open && document.activeElement.id==='inspect'"),
        "keyboard close and focus restoration");
    }
    if(movie){
      const embedded=await evaluate("document.getElementById('filmData').textContent.trim()");
      assert.equal(sha(Buffer.from(embedded,"base64")),movie.sha256);
      await click("filmMode");
      await until(()=>evaluate("document.getElementById('film').currentTime>.15"),"real camera decode");
      const dimensions=await evaluate("[film.videoWidth,film.videoHeight]");
      assert.deepEqual(dimensions,[movie.width,movie.height]);
      await click("filmMode");
      await evaluate("clock.value="+frameAt(2)+";clock.dispatchEvent(new Event('input'))");
      await until(()=>evaluate("document.getElementById('time').textContent==='2.00 s'"),"film seek with sample join");
      const v=await read(),stamp=movie.frames[2*movie.fps];verify(v,frameAt(stamp.time_s),"film");assert.equal(v.tick,stamp.tick);
    }
    const shared={};
    await cdp("Page.navigate",{url:"about:blank"});await until(()=>evaluate("location.href==='about:blank'"),"fresh shared replay");
    for(const [event,surface] of [["cable","cable-protector"],["ramp","receiving-deck"]]){
      const time=audit.wheel_first_surface_sample_s.fl[surface],index=frameAt(time);
      await cdp("Page.navigate",{url:file+"#"+event});
      await until(()=>evaluate(`document.body?.dataset.ready==='true' && document.body.dataset.sample==='${index}'`),"registered "+event+" link");
      verify(await read(),index,"plan");shared[event]={sample:index,time_s:time};
      if(movie){
        const shutter=await evaluate(`new Promise(resolve=>{
          const video=document.getElementById('film');
          video.requestVideoFrameCallback((_,m)=>{video.pause();resolve(m.mediaTime)});
          document.getElementById('filmMode').click();
        })`);
        const expected=Math.floor(time*movie.fps+1e-7);
        assert.equal(Math.round(shutter*movie.fps),expected,event+" first presented camera frame");
        const stamp=movie.frames[expected];verify(await read(),frameAt(stamp.time_s),"film");
        shared[event].camera_time_s=stamp.time_s;
        if(event==="ramp")await snap("ramp-camera");
      }
    }
    assert.deepEqual(exceptions,[]);report.viewports[name]={width,height,events:selected,deep_links:shared,photo:!!photo,movie:!!movie,overflow_px:0};
  }
});
await writeFile(path.join(out,"browser.json"),JSON.stringify(report,null,2)+"\n");
console.log("PASS",report.run_id,report.page_sha256,report.browser);
