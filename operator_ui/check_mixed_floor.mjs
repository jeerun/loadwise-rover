// Exercise the shipped mixed-floor photographs, links, world-space outlines and controls without a network.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {withBrowser, until} from "./chromium.mjs";

const check=process.argv[2]==="--check";
const [python, chrome, html="submission/Mixed-Floor.html", out="results/endurance-review/mixed-floor/browser"]=
  check?[null,null,...process.argv.slice(3)]:process.argv.slice(2);
if(!check&&(!python||!chrome))throw Error("Supply the project Python and Chrome executables, or --check for saved evidence.");
const folder="results/endurance-v2/mixed-floor",studio="results/endurance-review/mixed-floor";
const hash=bytes=>createHash("sha256").update(bytes).digest("hex");
const json=async p=>JSON.parse(await readFile(p)),url=id=>pathToFileURL(path.resolve(id)).href;
const [motion, cameras, csv, page, main]=await Promise.all([
  readFile(folder+"/poses.json.gz").then(raw=>JSON.parse(gunzipSync(raw))),json(studio+"/camera.json"),
  readFile(folder+"/trace.csv","utf8"),readFile(html),readFile("submission/index.html")]);
const [head,...rows]=csv.trim().split(/\r?\n/),keys=head.split(",");
const trace=rows.map(line=>Object.fromEntries(line.split(",").map((v,i)=>[keys[i],v])));
const models={forklift:"rover",endurance:"carrier",scout:"balance_scout",pallet:"pallet"};
const links={forklift:"Forklift-Replay.html",endurance:"Packing-Fleet.html",scout:"Industrial-Scout.html"};
const receipt={schema:"loadwise-mixed-floor-browser/1",run_id:motion.run_id,page_sha256:hash(page),main_sha256:hash(main),
  camera_sha256:hash(await readFile(studio+"/camera.json")),offline:true,devices:{},images:{}};
const expectedPhotos={};
for(const [name,shot] of Object.entries(cameras.views)){
  expectedPhotos[name]=hash(await readFile(studio+"/"+shot.file));assert.equal(expectedPhotos[name],shot.sha256);
}
if(check){
  const saved=await json(path.join(out,"browser.json")),text=page.toString();
  for(const key of ["schema","run_id","page_sha256","main_sha256","camera_sha256","offline"])assert.equal(saved[key],receipt[key],key);
  for(const [name,shot] of Object.entries(cameras.views)){
    const match=text.match(new RegExp('<script type="application/octet-stream" id="'+name+'Image">([^<]+)</script>'));
    assert.ok(match);assert.equal(hash(Buffer.from(match[1],"base64")),shot.sha256);
    for(const device of Object.values(saved.devices))assert.equal(device.stamps[name],shot.tick);
  }
  assert.deepEqual(Object.keys(saved.devices).sort(),["desktop","phone"]);
  for(const [label,width] of [["desktop",1440],["phone",390]]){
    const device=saved.devices[label];assert.equal(device.width,width);assert.ok(device.keyboard);assert.equal(device.overflow_px,0);
    assert.deepEqual(device.actors,Object.keys(links));
    for(const kind of ["floor","plan"])assert.ok(saved.images[label+"-"+kind+".jpg"]);
  }
  assert.ok(saved.images["desktop-fork.jpg"]);
  for(const [file,digest] of Object.entries(saved.images))assert.equal(hash(await readFile(path.join(out,file))),digest);
  console.log("PASS frozen mixed-floor photos and browser evidence",saved.run_id,saved.page_sha256);
  process.exit(0);
}
await mkdir(out,{recursive:true});
await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
  receipt.browser=info.product;await cdp("Network.enable");await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  const go=async file=>{await cdp("Page.navigate",{url:file});await until(()=>evaluate("location.href==="+JSON.stringify(file)),"document navigation")};
  const press=selector=>evaluate("document.querySelector("+JSON.stringify(selector)+").click()");
  for(const [label,width,height] of [["desktop",1440,900],["phone",390,844]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:label==="phone"});
    await go(url("submission/index.html")+"#floor");
    await until(()=>evaluate("!!document.getElementById('mixedFloorLink')"),"main floor entry");
    await click("mixedFloorLink");await until(()=>evaluate("location.href==="+JSON.stringify(url(html))+" && document.body?.dataset.ready==='true'"),"mixed floor ready");
    const read=()=>evaluate(`(()=>{const g=id=>document.getElementById(id),p=g("plan");
      return {view:document.body.dataset.view,actor:document.body.dataset.actor,tick:+document.body.dataset.tick,time:g("time").textContent,
        x:parseFloat(g("x").textContent),y:parseFloat(g("y").textContent),metric:g("metric").textContent,control:g("controlMetric").textContent,
        study:g("study").getAttribute("href"),destination:g("send").getAttribute("href"),orbit:g("orbitLink").getAttribute("href"),role:g("role").textContent,
        overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth),scale:+p.dataset.scale,
        offsets:[+p.dataset.originX,+p.dataset.originY],planVisible:p.getBoundingClientRect().height>100,
        shapes:[...p.querySelectorAll("[data-collision]")].length,source:g("source").textContent};
    })()`);
    const snap=async name=>{await evaluate("window.scrollTo(0,0)");const pic=await cdp("Page.captureScreenshot",{format:"jpeg",quality:88});
      const image=Buffer.from(pic.data,"base64"),file=label+"-"+name+".jpg";await writeFile(path.join(out,file),image);receipt.images[file]=hash(image)};
    async function verify(actor,time,mode){
      const service=await evaluate("({hidden:document.getElementById('mobileService').hidden,href:document.getElementById('mobileService').getAttribute('href')})");
      assert.equal(service.hidden,actor!=="endurance");assert.equal(service.href,"Mobile-Battery.html");
      const v=await read(),index=motion.frames.findIndex(f=>Math.abs(f.time_s-time)<1e-7);
      assert.ok(index>=0);const f=motion.frames[index],p=f.poses[models[actor]][0],row=trace[index];
      assert.equal(v.tick,f.tick);assert.equal(v.view,mode);assert.equal(v.actor,actor);assert.equal(v.overflow,0);
      assert.equal(v.time,f.time_s.toFixed(2)+" s");assert.ok(Math.abs(v.x-p[0])<=.000501&&Math.abs(v.y-p[1])<=.000501);
      assert.equal(v.study,links[actor]);assert.equal(v.destination,"Mixed-Floor-3D.html#"+actor);assert.equal(v.orbit,v.destination);
      assert.ok(v.source.includes(motion.run_id));assert.ok(v.role.length>12);
      if(actor==="forklift"){const z=f.poses.pallet[0][2]-motion.frames[0].poses.pallet[0][2];assert.equal(v.metric,(1000*z).toFixed(1)+" mm");
        assert.equal(v.control,+row.drive_source_tick<0?"Settling":Number(row.approved_mps).toFixed(3)+" m/s")}
      else assert.equal(v.control,Number(actor==="scout"?row.scout_per_wheel_nm:row.carrier_drive_nm).toFixed(3)+" N·m");
      if(mode==="plan"){
        assert.ok(v.planVisible&&v.shapes>=50,`Plan geometry at ${v.tick}: visible=${v.planVisible}, shapes=${v.shapes}`);const shape={forklift:"deck",endurance:"backbone",scout:"shell"}[actor];
        const b=await evaluate(`(()=>{const e=document.querySelector('[data-plan-actor="${actor}"] [data-collision="${shape}"]');const b=e.getBBox();
          return [b.x+b.width/2,b.y+b.height/2]})()`);
        const observed=[(b[0]-v.offsets[0])/v.scale,(v.offsets[1]-b[1])/v.scale];
        // Centers of the selected physical SDF chassis boxes, projected with the original measured quaternion.
        const [x,y,,qx,qy,qz,qw]=p,[lx,lz]={forklift:[0,.19],endurance:[.01,.105],scout:[0,.185]}[actor];
        const cx=x+(1-2*(qy*qy+qz*qz))*lx+2*(qx*qz+qw*qy)*lz;
        const cy=y+2*(qx*qy+qw*qz)*lx+2*(qy*qz-qw*qx)*lz;
        assert.ok(Math.hypot(cx-observed[0],cy-observed[1])<.00035,"Physical chassis projection");
      }
      return f.tick;
    }
    const stamps={};
    for(const name of ["floor","fork","fork-before"]){
      await press('button[data-view="'+name+'"]');
      await until(()=>evaluate("document.getElementById('photo').naturalWidth===3840"),"UHD decode");
      const img=await evaluate("document.getElementById('photo').src.split(',')[1]");
      assert.equal(hash(Buffer.from(img,"base64")),expectedPhotos[name]);
      stamps[name]=await verify("forklift",cameras.views[name].time_s,name);
      if((label==="desktop"&&name!=="fork-before")||(label==="phone"&&name==="floor"))await snap(name);
    }
    await click("loupeOpen");await click("pixels");assert.equal(await evaluate("document.getElementById('full').getBoundingClientRect().width"),3840);
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
    await until(()=>evaluate("!document.getElementById('loupe').open && document.activeElement.id==='loupeOpen'"),"loupe escape");
    for(const actor of ["endurance","scout","forklift"]){
      await press('button[data-actor="'+actor+'"]');
      const i=actor==="forklift"?Math.floor(motion.frames.length/3):motion.frames.length-1;
      await evaluate("(()=>{const e=document.getElementById('clock');e.value="+i+";e.dispatchEvent(new Event('input'))})()");
      await verify(actor,motion.frames[i].time_s,"plan");if(actor==="scout")await snap("plan");
    }
    await evaluate("document.querySelector('[data-plan-actor=scout]').focus()");
    await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Enter",code:"Enter",windowsVirtualKeyCode:13});
    await until(()=>evaluate("document.body.dataset.actor==='scout'"),"keyboard vehicle selection");
    const prior=await read();await click("play");await until(()=>evaluate("Number(document.body.dataset.tick)>"+prior.tick),"physical replay advance");await click("play");
    assert.deepEqual(exceptions,[]);receipt.devices[label]={width,height,stamps,keyboard:true,actors:Object.keys(links),overflow_px:0,
      main_entry:"index.html#floor",destination_entry:"Mixed-Floor-3D.html#scout"};
  }
});
await writeFile(path.join(out,"browser.json"),JSON.stringify(receipt,null,2)+"\n");
console.log("PASS",receipt.run_id,receipt.page_sha256,"on desktop and phone");
