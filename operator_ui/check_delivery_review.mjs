// Drive local playback through real controls. No network, clock override, or simulator.
import assert from "node:assert/strict";
import {createReadStream} from "node:fs";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {createHash} from "node:crypto";
import {join,dirname} from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
const [source,out,screen="1440x900",test="complete",engine="chromium"]=process.argv.slice(2);
const [width,height]=screen.split("x").map(Number),touch=width<800;
assert.ok(source&&out&&width>=320&&height>=480);
assert.ok(["complete","portable","layout"].includes(test));
assert.ok(["chromium","webkit"].includes(engine));
const full=test==="complete", production=test!=="layout", proof="results/web-sweep/reach-balance/delivery";
async function digest(file){
  const h=createHash("sha256");
  for await(const chunk of createReadStream(file))h.update(chunk);
  return h.digest("hex");
}
const file=join(proof,"delivery.json.gz");
const {frames,gate}=JSON.parse(gunzipSync(await readFile(file)));
const browser=await createRequire(import.meta.url)("playwright")[engine].launch(engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
const result={schema:"loadwise-delivery-review/1",width,height,engine,browser:browser.version(),test,
  scope:"Desktop browser playback. Touch is viewport emulation.",source:await digest(source),track:await digest(file),
  movies:[],observations:[],errors:[],screens:{}};
try{
  await mkdir(out);
  const page=await browser.newPage({viewport:{width,height},hasTouch:touch});
  page.setDefaultTimeout(12000);
  page.on("pageerror",e=>result.errors.push(e.message));
  page.on("request",r=>{if(!r.url().startsWith("file:"))result.errors.push("Unexpected request "+r.url().slice(0,120))});
  await page.context().setOffline(true);
  const state=key=>page.waitForFunction(k=>document.body.dataset.state===k,key);
  const press=sel=>touch?page.tap(sel):page.click(sel);
  const waitForPose=n=>page.waitForFunction(frame=>{
    const film=document.querySelector("video");
    return !film.seeking&&film.readyState>=2&&Number(document.querySelector("#bar").value)===frame&&
      Math.abs(film.currentTime-frame/30)<.036;
  },n);
  const see=async(label,n)=>{
    if(n!==null)await waitForPose(n);
    const info=await page.evaluate(label=>{
      const $=s=>document.querySelector(s);
      const map=k=>$(k).getAttribute("transform");
      const bbox=key=>{const {x,y,width,height}=$(key).getBoundingClientRect();return [x,y,width,height]};
      return {label,phase:document.body.dataset.state,n:Number($("#bar").value),media:$("video").currentTime,
        width:$("video").videoWidth,paused:$("video").paused,display:$("#clock").textContent,
        value:$("#value").textContent,owner:$("#custody").textContent,weight:$("#mass").textContent,
        pt:map("#large"),truck:map("#small"),carton:map("#parcel"),
        controls:bbox("#controls"),bounds:bbox("#player"),body:document.documentElement.scrollWidth};
    },label);
    const f=frames[info.n];
    assert.equal(info.body,width,label+" horizontal overflow");
    assert.equal(info.display,f.clock.toFixed(2)+" s");
    assert.equal(info.value,info.n<=gate?f.cart.mast_m.toFixed(3)+" m":f.feeder.speed_m_s.toFixed(2)+" m/s");
    assert.equal(info.owner,({"F-N2-L3-B5":"On the shelf","F-RT":"On F-RT","PT1":"On PT1","West receiving":"At West"})[f.owner]);
    assert.equal(info.weight,(f.seated?"36":"16")+" kg");
    assert.equal(await page.locator("#weights").evaluate(el=>el.classList.contains("joined")),f.seated);
    const point=(tag,x,y,angle)=>{
      const [X,Y,yaw]=tag.match(/-?\d*\.?\d+(e[+-]?\d+)?/g).map(Number);
      assert.ok(Math.abs(X-x)<1e-7&&Math.abs(Y+y)<1e-7&&Math.abs(yaw*Math.PI/180+angle)<1e-7);
    };
    point(info.pt,f.feeder.x_m,f.feeder.y_m,f.feeder.yaw_rad);
    point(info.truck,...f.cart.vehicle_xy_m,f.cart.vehicle_heading_rad);
    point(info.carton,...f.cart.cargo_center_xyz_m.slice(0,2),0);
    assert.ok(info.controls[0]>=info.bounds[0]&&info.controls[0]+info.controls[2]<=width);
    assert.ok(info.bounds[0]>=0&&info.bounds[0]+info.bounds[2]<=width+.5);
    result.observations.push(info);
    const name=label+".jpg",dest=join(out,name);
    await page.screenshot({path:dest,quality:89,fullPage:true});
    result.screens[name]=await digest(dest);
    return info;
  };
  const event=k=>press('[data-event="'+k+'"]');
  await page.goto(pathToFileURL(source).href);
  await state("ready");
  const assets=await page.evaluate(()=>JSON.parse(document.getElementById("data").textContent));
  assert.equal(assets.job_sha,result.track);
  assert.equal(assets.positions.length,frames.length);
  if(production){
    for(const name of assets.videos){
      const hash=await digest(join(dirname(source),name));
      const receipt=JSON.parse(await readFile(join(proof,name.includes("-4K")?"4k.json":"1080.json"),"utf8"));
      assert.equal(receipt.sha256,hash);
      result.movies.push(hash);
    }
  }
  const home=await see("opened",0);
  assert.equal(home.width,1920);
  // The drawing never moves the player until the original frame is requested.
  result.balance={cases:[],screens:{}};
  await press("#seeSupport");
  await page.waitForSelector("#support[open]");
  const original=n=>assets.support.cases[n];
  assert.deepEqual(assets.support.cases.map(r=>r.index),[501,735,1111,1112]);
  const probe=async(k,actual)=>{
    const s=await page.evaluate(()=>{
      const $=id=>document.getElementById(id),dia=$("support");
      const coords=svg=>["cx","cy"].map(key=>Number(svg.getAttribute(key)));
      return {key:Array.from($("stages").children).findIndex(el=>el.getAttribute("aria-pressed")==="true"),
        abscissa:coords(dia.querySelector("[data-foot]")),marker:coords(dia.querySelector("[data-cg]")),
        stage:$("balanceLabel").textContent,stamp:$("poseTime").textContent,ballast:$("withBallast").checked,
        dist:$("distance").textContent,direction:$("relative").textContent,total:$("assembly").textContent,
        opening:dia.open,overflow:dia.scrollWidth-dia.clientWidth,video:Number($("bar").value),
        note:$("balanceNote").textContent,warning:dia.dataset.projection};
    });
    assert.ok(s.opening&&s.overflow===0&&!s.video);
    const row=original(k),q=actual?row.model:row.excluded;
    assert.equal(s.stamp,frames[row.index].clock.toFixed(2)+" s");
    assert.equal(s.key,k);
    assert.equal(s.ballast,actual);
    assert.equal(s.dist,Math.abs(q.gap).toFixed(1)+" mm");
    assert.equal(s.direction,(q.gap<0?"past":"behind")+" the front axle");
    assert.equal(s.total,"F-RT total "+q.kg+" kg");
    assert.equal(s.warning,q.gap<0?"past":"within");
    assert.ok(Math.abs(s.marker[0]-(255-q.x/8))<.00001&&Math.abs(s.marker[1]-(438-q.z/8))<.00001);
    assert.deepEqual(s.abscissa,[s.marker[0],440]);
    if(k===1)assert.ok(s.note.includes(actual?"0.521 m":"1.003 m"));
    result.balance.cases.push(s);
    const file=actual?["raised","low","above","seated"][k]:k===0?"excluded":"";
    if(file){
      const dest=join(out,"support-"+file+".jpg");
      await page.locator("#support").screenshot({path:dest,quality:92,animations:"disabled"});
      result.balance.screens[file]=await digest(dest);
    }
  };
  for(const k of [0,1,2,3]){
    await press("#stages button:nth-child("+(k+1)+")");
    await probe(k,true);
    await press("#withBallast");await probe(k,false);
    await press("#withBallast");
  }
  await page.keyboard.press("Period");
  await waitForPose(0);
  await page.keyboard.press("Escape");
  await page.waitForSelector("#support[open]",{state:"detached"});
  await press("#seeSupport");
  await press("#stages button:nth-child(3)");
  await press("#withBallast");
  await press("#goToFrame");
  await waitForPose(1111);
  assert.equal(await page.textContent("#mass"),"16 kg");
  assert.equal(await page.textContent("#custody"),"On F-RT");
  await page.keyboard.press("Period");
  await waitForPose(1112);
  assert.equal(await page.textContent("#mass"),"36 kg");
  assert.equal(await page.textContent("#custody"),"On PT1");
  await press("#seeSupport");
  assert.ok(await page.isChecked("#withBallast"));
  assert.equal(await page.textContent("#poseTime"),frames[1112].clock.toFixed(2)+" s");
  await press("#closeSupport");
  await page.locator("#bar").evaluate(el=>{el.value="0";el.dispatchEvent(new Event("input"))});
  await waitForPose(0);await state("ready");
  await press("#sound");await press("#cc");await press("#over");
  await page.waitForFunction(()=>Number(document.getElementById("bar").value)>=12);
  assert.ok(await page.locator("#film").evaluate(video=>video.muted));
  await page.waitForFunction(()=>!document.querySelector("#sub").hidden);
  await press("#play");await state("pause");
  const paused=await see("pause",null);
  await page.waitForTimeout(230);
  assert.equal(Number(await page.inputValue("#bar")),paused.n);
  assert.ok(paused.paused);
  await event(1);
  await see("pickup",492);
  assert.match(await page.textContent("#purpose"),/1\.075 m high.*0\.055 m\/s/);
  await page.locator("#bar").evaluate(el=>{
    el.value="681";
    el.dispatchEvent(new Event("input",{bubbles:true}));
  });
  await waitForPose(681);
  assert.match(await page.textContent("#purpose"),/1\.075 m to 0\.553 m/);
  await event(2);
  assert.match(await page.textContent("#purpose"),/0\.455 m/);
  await event(1);
  await waitForPose(492);
  await page.keyboard.press("Comma");
  await waitForPose(491);
  await page.keyboard.press("Period");
  await waitForPose(492);
  await press("#fit");
  await event(3);
  await see("on-board",1112);
  assert.match(await page.textContent("#purpose"),/20 kg base.*7\.92 s/);
  await press("#fit");
  await event(4);
  await see("clear",1171);
  await event(8);
  await state("gate");
  await see("guard",gate);
  assert.ok(await page.isVisible("#letGo"));
  await page.keyboard.press("Period");
  await waitForPose(gate);
  assert.ok(await page.isVisible("#letGo"));
  await event(4);
  await press("#zoom");
  await see("expanded",1171);
  await page.keyboard.press("Escape");
  assert.equal(await page.getAttribute("#zoom","aria-pressed"),"false");
  await page.selectOption("#rate",".5");
  await press("#play");
  await state("gate");
  await waitForPose(gate);
  const held=await see("gate",gate);
  await press("#seeSupport");
  await press("#stages button:first-child");
  await press("#withBallast");
  await press("#closeSupport");
  await waitForPose(gate);await state("gate");
  result.balance.held=true;
  // A tolerance sketch can never grant departure or alter the recorded order.
  await press("#tolerance");
  await page.waitForSelector("#alignment[open]");
  const holds=async()=>await page.evaluate(()=>[
    document.body.dataset.state,document.querySelector("#bar").value,
    document.querySelector("#film").currentTime,document.querySelector("#large").getAttribute("transform"),
    document.querySelector("#parcel").getAttribute("transform")]);
  const before=await holds();
  result.fit={samples:assets.registration.samples,states:[]};
  assert.equal(result.fit.samples,995);
  async function footprint(label,offset,angle){
    const state=await page.evaluate(()=>{
      const dia=document.getElementById("alignment"),p=id=>document.getElementById(id);
      return {open:dia.open,overflow:dia.scrollWidth-dia.clientWidth,
        edge:dia.dataset.edge,word:p("clearance").textContent,board:p("boards").getAttribute("transform"),
        x:+p("point").getAttribute("cx"),y:+p("point").getAttribute("cy"),
        inset:p("cornerDetail").getAttribute("viewBox").split(" ").map(Number)};
    });
    // The two outside runners have a combined 685 mm span. The analytical
    // extreme also holds for a negative yaw, independent of the corner code.
    const t=Math.abs(angle)*Math.PI/180;
    const end=400-Math.abs(offset)-395*Math.cos(t)-342.5*Math.sin(t);
    assert.ok(state.open&&state.overflow===0);
    assert.equal(state.edge,end<0?"out":end>0?"in":"flush");
    assert.equal(state.word,end?Math.abs(end).toFixed(2)+" mm "+(end<0?"past end":"inside"):"Flush with edge");
    assert.equal(state.board,"translate(0 "+offset+") rotate("+angle+")");
    assert.ok(Math.abs(400-Math.abs(state.y)-end)<1e-8);
    assert.ok(Math.abs(state.inset[0]+state.inset[2]/2-state.x)<1e-8);
    assert.equal(state.inset[2]*8,1320);
    assert.ok(Math.abs(state.y-state.inset[1]-state.inset[3]/2)<state.inset[3]/2);
    assert.deepEqual(await holds(),before);
    result.fit.states.push({label,offset,angle,edge:state.edge,caption:state.word,x:state.x,y:state.y});
    if(label==="yaw"){
      const dest=join(out,"offset.jpg");
      await page.screenshot({path:dest,quality:89,type:"jpeg",animations:"disabled"});
      result.fit.image=await digest(dest);
    }
  }
  await footprint("center",0,0);
  await press('[data-placement="8,0"]');
  await footprint("shift",8,0);
  await press('[data-placement="0,1"]');
  await footprint("yaw",0,1);
  await page.keyboard.press("Period");
  await page.keyboard.press("Comma");
  await footprint("keys",0,1);
  const range=async(id,value)=>page.locator(id).evaluate((node,v)=>{
    node.value=String(v);node.dispatchEvent(new Event("input"));
  },value);
  await range("#skew",-.8);
  await footprint("inside",0,-.8);
  await range("#skew",-.9);
  await footprint("outside",0,-.9);
  await range("#shift",-12);
  await range("#skew",-2);
  await footprint("reverse",-12,-2);
  await range("#shift",-5);
  await range("#skew",0);
  await footprint("flush",-5,0);
  await press("#returnFit");
  await page.waitForSelector("#alignment[open]",{state:"detached"});
  assert.deepEqual(await holds(),before);
  await press("#tolerance");
  await footprint("return",0,0);
  await page.keyboard.press("Escape");
  await page.waitForSelector("#alignment[open]",{state:"detached"});
  assert.deepEqual(await holds(),before);
  await page.waitForTimeout(400);
  assert.ok(held.paused);
  assert.equal(Number(await page.inputValue("#bar")),gate);
  await page.selectOption("#rate","1");
  await press("#letGo");
  await page.waitForFunction(()=>Number(document.getElementById("bar").value)>1334);
  await press("#play");await state("pause");
  await see("moving",null);
  if(full){
    const at=Number(await page.inputValue("#bar"));
    await page.selectOption("#quality","1");
    await page.waitForFunction(()=>document.querySelector("video").videoWidth===3840);
    await state("pause");
    assert.equal((await see("uhd",at)).width,3840);
    await page.selectOption("#quality","0");
    await page.waitForFunction(()=>document.querySelector("video").videoWidth===1920);
    await state("pause");await waitForPose(at);
    await press("#play");
    await page.waitForFunction(()=>document.body.dataset.state==="done",null,{timeout:46000});
    await see("arrived",2106);
  }else{
    await event(8);
    await see("set-down",2068);
    await press("#play");
    await state("done");
    await waitForPose(2106);
  }
  await press("#play");await state("run");
  await page.waitForFunction(()=>Number(document.querySelector("#bar").value)>=5);
  await press("#play");await state("pause");
  assert.ok(Number(await page.inputValue("#bar"))<gate);
  await event(9);
  await state("gate");await waitForPose(gate);
  assert.ok(await page.isVisible("#letGo"));
  assert.deepEqual(result.errors,[]);
  await writeFile(join(out,"review.json"),JSON.stringify(result,null,2)+"\n",{flag:"wx"});
  console.log("PASS",screen,test,result.observations.length,"matched states",result.movies.length,"verified files");
}finally{await browser.close();}
