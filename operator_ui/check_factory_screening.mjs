// Validate the extracted folder without making a single network request.
import {createRequire} from "node:module";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";

const [folder,out,screen="1440x900",mode="review",engine="chromium"]=process.argv.slice(2);
const [width,height]=screen.split("x").map(Number),touch=width<800;
assert.ok(folder&&out&&width>=320&&height>=480);
assert.ok(["review","layout"].includes(mode));
assert.ok(["chromium","webkit"].includes(engine));
const complete=mode==="review",proof="results/web-sweep/reach-balance/relay";
const html=resolve(folder,"Start-Here.html"),judge=join(folder,"Judge");
const base="LoadWise-Factory-Relay";
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const source=JSON.parse(await readFile(join(proof,"mix.json")));
const reference=complete?JSON.parse(await readFile(join(proof,"verified.json"))):null;
const browser=await createRequire(import.meta.url)("playwright")[engine].launch(engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
const report={schema:"loadwise-screening/1",mode,width,height,engine,browser:browser.version(),touch,
  scope:"On-device files in a desktop browser. Touch uses a desktop viewport.",player:sha(await readFile(html)),
  movie:reference?.sha256,visits:[],screens:{},errors:[]};
try{
  await mkdir(out);
  const page=await browser.newPage({viewport:{width,height},hasTouch:touch});
  page.setDefaultTimeout(15000);
  page.on("pageerror",error=>report.errors.push(error.message));
  page.on("request",req=>{
    // WebKit exposes native controls as in-memory image objects on a file page.
    if(engine==="webkit"&&req.resourceType()==="image"&&/^blob:null\/[a-f0-9-]{36}$/.test(req.url()))return;
    if(!req.url().startsWith("file:"))report.errors.push("Unexpected request "+req.resourceType()+" "+req.url().slice(0,120));
  });
  // Windows WebKit's offline flag also blocks top-level file: navigation.
  if(engine==="chromium")await page.context().setOffline(true);
  else await page.route(/^https?:/,route=>route.abort());
  const see=async(name,all=false)=>{
    const bytes=await page.screenshot({type:"jpeg",quality:89,fullPage:all,animations:"disabled"});
    await writeFile(join(out,name+".jpg"),bytes);
    report.screens[name]=sha(bytes);
  };
  await page.goto(pathToFileURL(html).href);
  await page.waitForFunction(()=>document.querySelectorAll("#scenes button").length===8);
  const first=await page.evaluate(()=>{
    const video=document.querySelector("video"),scenes=[...document.querySelectorAll("#scenes button")];
    return {horizontal:document.documentElement.scrollWidth,playing:!video.paused,
      buttons:scenes.map(b=>b.getBoundingClientRect().height),images:[...document.images].map(i=>i.naturalWidth),
      links:[...document.links].map(a=>a.getAttribute("href")),title:document.querySelector("h1").textContent,
      data:JSON.parse(document.getElementById("cut").textContent),height:video.getBoundingClientRect().bottom,
      poster:video.getAttribute("poster"),source:video.getAttribute("src")};
  });
  assert.equal(first.horizontal,width);
  assert.equal(first.playing,false);
  assert.ok(first.buttons.every(h=>h>=44));
  assert.ok(first.images.length===4&&first.images.every(w=>w>0));
  assert.ok(first.links.includes("https://loadwiserover.com/"));
  assert.ok(first.links.includes("https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare"));
  assert.deepEqual(first.data.chapters,source.chapters);
  assert.equal(first.data.cues.length,source.captions);
  assert.deepEqual(first.data.scenes.map(p=>p[0]),[0,670,1468,1885,2088,2236,3403,3911]);
  if(engine==="chromium")await page.waitForFunction(()=>document.querySelector("video").readyState>=1);
  await page.evaluate(async()=>{const cover=new Image();cover.src=document.querySelector("video").poster;await cover.decode()});
  await see("screening",true);
  if(complete){
    assert.equal(first.title,"Factory Relay");
    assert.equal(first.poster,"Judge/"+base+"-Cover.jpg");
    assert.equal(first.source,"Judge/"+base+".mp4");
    assert.equal(first.data.sha,reference.sha256);
    assert.equal(first.data.bytes,reference.bytes);
    assert.deepEqual(first.links.filter(s=>!s.startsWith("https:")),[
      "Open-Delivery.html","Open-Lift-Review.html","Open-Tire-Camera.html","LoadWise-Wheel-Loads.html",
      "Judge/"+base+".mp4","Judge/"+base+".srt","Judge/"+base+"-Cover.jpg","Judge/LoadWise-Rover.png"
    ]);
    await page.waitForFunction(()=>document.querySelector("video").readyState>=1);
    const media=await page.evaluate(()=>{
      const v=document.querySelector("video"),en=Array.from(v.textTracks).find(t=>t.kind==="captions");
      return {width:v.videoWidth,height:v.videoHeight,duration:v.duration,mode:en.mode,
        captions:Array.from(en.cues,c=>[Math.round(c.startTime*1000),Math.round(c.endTime*1000),c.text])};
    });
    assert.equal(media.width,1920);
    assert.equal(media.height,1080);
    assert.ok(Math.abs(media.duration-source.frames/source.fps)<.04);
    assert.equal(media.mode,"showing");
    assert.deepEqual(media.captions,first.data.cues);
    report.duration=media.duration;
    report.cues=media.captions.length;
    for(const [i,[frame,title]] of first.data.scenes.entries()){
      const button=page.locator("#scenes button").nth(i);
      const seconds=frame/source.fps;
      if(touch)await button.tap();
      else await button.press("Enter");
      await page.waitForFunction(t=>{
        const v=document.querySelector("video");
        return !v.paused&&!v.seeking&&v.readyState>=2&&v.currentTime>t+.08;
      },seconds);
      const visit=await page.evaluate(()=>{
        const film=document.querySelector("video");
        film.pause();
        const box=film.getBoundingClientRect();
        return {time:film.currentTime,chapter:document.getElementById("sequence").textContent,
          current:[...document.querySelectorAll("#scenes button")].findIndex(b=>b.matches("[aria-current]")),
          inView:box.bottom<=innerHeight+1&&box.top>=-1};
      });
      report.visits.push({frame,title,...visit});
      assert.equal(visit.current,i);
      assert.equal(visit.chapter,source.chapters.filter(c=>c[0]<=frame).at(-1)[1]);
      assert.ok(visit.time>=seconds&&visit.time<seconds+1.5);
      assert.ok(visit.inView);
      if(i===4||i===5)await see(i===4?"hold":"handoff");
    }
    const file=page.locator("#file");
    await page.locator("summary").click();
    await file.setInputFiles(join(judge,base+".srt"));
    await page.waitForFunction(()=>document.querySelector("#result").textContent.includes("differs"));
    report.reject=true;
    await file.setInputFiles(join(judge,base+".mp4"));
    await page.waitForFunction(()=>document.querySelector("#result").textContent==="Matches the verified cut.");
    report.accept=true;
    if(!touch){
      await file.evaluate(async input=>{
        const source=input.files[0],last=new Uint8Array(await source.slice(-1).arrayBuffer());
        last[0]^=1;
        const data=new DataTransfer();
        data.items.add(new File([source.slice(0,-1),last],source.name,{type:source.type}));
        input.files=data.files;
        input.dispatchEvent(new Event("change"));
      });
      await page.waitForFunction(()=>document.querySelector("#result").textContent.includes("differs"));
      report.rejectSameSize=true;
    }
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
    for(const href of first.links.slice(2,6)){
      const a=page.locator('a[href="'+href+'"]');
      await a.click();
      await page.waitForURL(pathToFileURL(resolve(folder,href)).href);
      assert.ok((await page.title()).includes("LoadWise"));
      await page.goBack();
      await page.waitForURL(pathToFileURL(html).href);
    }
    report.localVisits=3;
  }
  assert.deepEqual(report.errors,[]);
  report.pass=true;
  await writeFile(join(out,"check.json"),JSON.stringify(report,null,2)+"\n");
  console.log("PASS",engine,screen,mode,report.visits.length,"scene jumps",report.cues??0,"captions");
}finally{await browser.close()}
