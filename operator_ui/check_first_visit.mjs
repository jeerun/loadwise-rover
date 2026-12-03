// Follow the public entrance with real keyboard and emulated touch input.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {until, withBrowser} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";
import {publishedReleases} from "./published_release.mjs";
import {cinema, inspectShutter, verifyShutter, acquireReplay, verifyReplay} from "./check_entry_motion.mjs";

const [python, chrome, entry, customOut] = process.argv.slice(2);
const check = python === "--check" || python === "--check-public";
const online = python === "--check-public" || /^https:\/\//.test(entry || "");
const suite = "results/endurance-review/twin-mobile-pick";
let out = resolve((check ? chrome : customOut) || join(suite, "first-visit", online ? "online" : "offline"));
const pairFile = "submission/Twin-Mobile-Pick.html";
const filmFile = "submission/Paired-Pickup.mp4";
const sizes = [["desktop", 1440, 900], ["phone", 390, 844], ["narrow", 320, 700]];
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const json = async path => JSON.parse(await readFile(path));
const camera = {aligned: await json(join(suite, "native/camera.json")), offset: await json(join(suite, "native-offset/camera.json"))};
const plan = await json("results/endurance-v2/twin-mobile-pick/plan.json");
const pairHash = sha(await readFile(pairFile));
// /4: the entrance (the site root) plays the LoadWise logo itself on every visit, also when the browser asks for
// reduced motion (the owner's decision of December 2), with a Skip button; Skip or any key, click, tap or wheel opens
// the map at once, and the map does not play the logo again. /2 receipts observed the earlier entrance, which marked
// the logo as seen and redirected at once, so none of their visits showed it; stored online /2 receipts keep that
// expectation against the release they observed. /5 keeps the original visits and adds frame-accurate crossing
// playback and its independent media/graph checks. /6 identifies the actual curved driving desk opened on all
// three visits by hashing the HTML consumed by the map document. /7 also records the independently loaded
// environment script and the scene version actually installed after the verified document write. (/3, recorded
// only at 134832c on December 2, left the logo to the map once per tab; no /3 receipt is kept.)
const schema = "loadwise-map-first-visit/7";
const drivingSchema = "loadwise-map-first-visit/6";
const shutterSchema = "loadwise-map-first-visit/5";
const drivingModel = "forklift-corner/1";
const driveBundle = "submission/forklift-drive.min.js";
const environmentBundle = "submission/factory-environment.min.js";
const logoSchema = "loadwise-map-first-visit/4";
const earlierSchema = "loadwise-map-first-visit/2";
// After the map is ready, how long a visit watches for the map's own logo, which must not play.
const mapLogoQuietMs = 4000;
// A page that replaces itself makes an evaluation fail while the next document loads; such a poll tries again.
const tolerant = fn => async () => {
  try { return await fn(); }
  catch (error) { if (/context|navigat/i.test(error.message)) return null; throw error; }
};

// These observations run inside the reviewed page and return only visible operator-facing copy.
function elementBox(id) {
  const el = id==="evidenceMenu" ? document.querySelector("#deliveryEvidence > summary") : document.getElementById(id);
  if (!el) return null;
  const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  return {text:el.innerText, href:el.getAttribute("href"), target:el.target, enabled:!el.disabled, x, y, height:r.height,
    visible:r.width > 0 && r.height > 0 && r.top >= 0 && r.left >= 0 &&
      r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1 && el.checkVisibility(),
    hit:el.contains(document.elementFromPoint(x, y))};
}

function verifySample(sample, key) {
  const c = camera[key];
  assert.equal(sample.run, c.run_id);
  assert.equal(sample.seq, c.seq);
  assert.equal(sample.time_s, c.time_s);
  assert.equal(sample.photo, c.web_view.sha256);
  assert.equal(sample.selection, key);
  assert.equal(sample.selected_button, key);
  assert.ok(sample.first_screen, key + " result and reason must fit without scrolling");
  assert.ok(sample.fits);
  for (const [i, bay] of ["a", "b"].entries()) {
    const card = sample.cards[i];
    assert.match(card.text, new RegExp("Truck " + bay.toUpperCase(), "i"));
    const holding = c.phases[bay] === "OFFSET_HOLD";
    assert.match(card.state, holding ? /hold/i : /carry/i);
    const distance = holding ? plan.second_pallet_offset_m : c.pallet_clearances_m[bay];
    assert.ok(card.detail.includes(Math.round(distance * 1000) + " mm"));
    assert.match(card.detail, holding ? /(?:off|misalign|displac)/i : /floor/i);
  }
}

function verifyEntrance(e, name) {
  assert.ok(e, name + ": no record of the entrance logo");
  assert.equal(e.reduced_motion, name === "phone");
  assert.ok(e.running_animations > 0, name + ": the entrance logo must animate, also with reduced motion");
  assert.ok(e.photo_ms >= 2500 && e.photo_ms < 3000, name + ": the logo photograph must show the drawn lockup");
  assert.ok(e.skip.visible && e.skip.hit && e.skip.enabled && /skip/i.test(e.skip.text), name + ": a visible Skip button");
  assert.equal(e.skipped, name === "narrow");
  if (e.skipped) assert.ok(e.left_ms >= e.skip_input_ms && e.left_ms - e.skip_input_ms < 1000 && e.left_ms < 3800,
    name + ": Skip must open the map at once (" + e.left_ms + " ms)");
  if(e.skipped && !published) assert.ok(e.skip_click_ms >= e.skip_input_ms && e.skip_click_ms <= e.left_ms, name + ": completed touch before navigation");
  if(!e.skipped) assert.ok(e.left_ms >= 3800 && e.left_ms <= 6000, name + ": the logo must play to its end (" + e.left_ms + " ms)");
}

const entryHash = sha((await readFile("operator_ui/static/factory_entry.html","utf8")).replaceAll("\r\n","\n"));
const mapHash = sha(await readFile("submission/Fleet-Orders.html"));
// A stored online receipt describes the published release it observed: check it against that release's
// record. The pages in this checkout are covered by the offline and loopback-staged receipts.
const published = python === "--check-public" ? await publishedReleases() : null;
let release = null, expected = {entry:entryHash, pair:pairHash, map:mapHash, landing:entryHash, film:null};
function observe(observed) {
  release = observed;
  expected = {entry:release.application("index.html"), pair:release.application("submission/Twin-Mobile-Pick.html"),
    map:release.application("submission/Fleet-Orders.html"), landing:release.manifestFile("index.html"),
    film:release.application(filmFile)};
}
async function verify(r) {
  assert.ok(r.schema === schema || (published && [earlierSchema,logoSchema,shutterSchema,drivingSchema].includes(r.schema)), "Unexpected first-visit schema " + r.schema);
  const entrance = r.schema !== earlierSchema;
  const environment = r.schema === schema;
  const driving = environment || r.schema === drivingSchema;
  const cinematic = driving || r.schema === shutterSchema;
  assert.equal(r.scope.includes("touch emulation"),true);
  assert.equal(r.source.startsWith("https://"), online);
  if (release) assert.ok(release.contains(r.source), "Online receipt from another site than release " + release.id);
  assert.equal(r.landing_application_sha256, expected.entry);
  assert.equal(r.paired_application_sha256, expected.pair);
  assert.equal(r.map_application_sha256, expected.map);
  if(driving){
    assert.match(r.driving_application_sha256,/^[0-9a-f]{64}$/);
    assert.notEqual(r.driving_application_sha256,r.map_application_sha256);
    if(release)assert.equal(r.driving_application_sha256,release.manifest_observed.forklift_driving_application_sha256);
    const bundleHash=release?release.manifestFile(driveBundle):sha(await readFile("operator_ui/static/forklift-drive.min.js"));
    assert.equal(r.drive_bundle_sha256,bundleHash);
  }
  if(environment)assert.equal(r.environment_sha256,release?release.manifestFile(environmentBundle):sha(await readFile("operator_ui/static/factory-environment.min.js")));
  assert.equal(r.manifest_landing_sha256, expected.landing);
  assert.equal(r.public_pair_identity.application_html_sha256,expected.pair);
  assert.equal(r.tour_bookmark.request,"?tour=1");
  assert.ok(r.tour_bookmark.visible);
  if(entrance)assert.ok(r.tour_bookmark.entrance?.skipped_by==="Escape" && r.tour_bookmark.entrance.left_ms<3800,
    "A key must skip the entrance logo");
  assert.match(r.tour_bookmark.destination,/\/submission\/Fleet-Orders(?:\.html)?\/?$/i);
  assert.match(r.showroom_url,/\/showroom(?:\.html)?#shipping$/);
  assert.equal(r.film.file, filmFile);
  assert.equal(r.film.sha256, expected.film ?? sha(await readFile(filmFile)));
  assert.ok(r.film.duration_s > 0 && r.film.played_s > 0 && r.film.paused);
  assert.equal(r.film.poster, suite + "/native-offset/review.jpg");
  assert.ok(r.film.plays_inline && r.film.controls && r.film.name.trim());
  assert.equal(r.film.preload, "none");
  assert.equal(r.film.autoplay, false);
  assert.deepEqual(r.exceptions, []);
  for (const [name, w, h] of sizes) {
    const v=r.views[name];
    assert.deepEqual(v.viewport,[w,h]);
    assert.equal(v.input,name==="desktop"?"keyboard":"emulated touch");
    assert.equal(v.reduced_motion,name==="phone");
    assert.equal(v.saw_first_visit_logo,false,name+": the map must not play the logo"+(entrance?" again":""));
    if(entrance)verifyEntrance(v.entrance,name);
    if(cinematic){
      verifyShutter(v.entrance.shutter,false);
      assert.equal(v.entrance.shutter.mode,"entrance");
      assert.equal(v.entrance.shutter.presented,name==="phone"?"poster":"clip");
      assert.ok(v.entrance.screenshot_through_frame>=v.entrance.shutter.frame && v.entrance.screenshot_through_frame<=v.entrance.shutter.last);
      assert.deepEqual(v.entrance.preview_media,name==="phone"?[]:[cinema.clip]);
    }
    assert.equal(v.saw_opening_hero,false);
    assert.ok(v.home_fits && v.send.visible && v.send.hit && v.send.enabled);
    assert.equal(v.before_orders,0);
    if(driving){
      assert.deepEqual(v.drive,{requested:"curves",model:drivingModel,document_sha256:r.driving_application_sha256,
        driver_integrity:"sha256-"+Buffer.from(r.drive_bundle_sha256,"hex").toString("base64")});
    }
    if(environment)assert.deepEqual(v.environment,{model:"industrial-floor/1",
      integrity:"sha256-"+Buffer.from(r.environment_sha256,"hex").toString("base64")});
    assert.ok(v.map.height>=220 && v.map.visible_height>=55,"Map must occupy part of the first viewport");
    assert.ok(v.map.width>200 && v.map.drawn,"Rendered map should be visible");
    assert.match(v.operator_path,/\/submission\/Fleet-Orders(?:\.html)?\/?$/i);
    assert.deepEqual(v.optional_media_requests_before_action,[]);
    assert.deepEqual(v.optional_media_requests_after_dispatch,[]);
    assert.equal(v.order.order,1);
    assert.equal(v.order.manifest.cargo_id,"loaded-pallet");
    assert.equal(v.order.to,"shipping");
    assert.equal(v.order.manifest.vehicle_kind,"forklift");
    assert.ok(v.order_preserved);
    assert.equal(v.entry.href,"Twin-Mobile-Pick.html?case=offset");
    assert.ok(v.entry.visible && v.entry.hit);
    assert.equal(v.entry.target,"_blank");
    assert.ok(v.inputs.some(e=>e.id==="deliverySend" && e.type==="click" && e.trusted));
    assert.ok(v.inputs.some(e=>e.id==="mapPickupReplay" && e.type==="click" && e.trusted));
    assert.ok(v.home_to_entry_ms>=0 && v.activation_to_answer_ms>=0);
    if(name==="desktop"){
      assert.ok(v.entry_keyboard.includes("mapPickupReplay") && v.case_keyboard.includes("aligned"));
      assert.ok(v.entry_focus_visible && v.case_focus_visible);
    }
    verifySample(v.offset,"offset");
    verifySample(v.aligned,"aligned");
    for(const state of [...(entrance?["logo"]:[]),"home","dispatched","offset","aligned"]){
      const file=name+"-"+state+".jpg";
      assert.equal(sha(await readFile(join(out,file))),r.screenshots[file]);
    }
  }
  if(cinematic)await verifyReplay(r.motion,r.screenshots,out,release);
}
if(check){
  if(!published){
    await verify(await json(join(out,"browser.json")));
    console.log("PASS saved map-first dispatch, optional replay, film and screenshots");
    process.exit(0);
  }
  // Every registered online receipt of this check, each against its own release, or only the one given.
  const receipts=chrome?[{receipt:join(out,"browser.json"),release:published.releaseOf(join(out,"browser.json"))}]
    :published.observations("check_first_visit.mjs");
  for(const observation of receipts){
    out=resolve(observation.receipt,"..");observe(observation.release);
    for(const page of ["index.html","submission/Fleet-Orders.html","submission/Twin-Mobile-Pick.html"])await release.drift(page);
    await verify(await json(observation.receipt));
    console.log("PASS saved map-first dispatch, optional replay, film and screenshots (release "+release.id+", revision "+release.repository_revision.slice(0,12)+")");
  }
  process.exit(0);
}
assert.ok(python && chrome && /^https?:\/\//.test(entry),"PYTHON CHROME STAGED_LOOPBACK_OR_PUBLIC_ORIGIN [OUT], or --check[-public] [OUT]");
const homepage=new URL(entry);
if(!online)assert.ok(["localhost","127.0.0.1","[::1]"].includes(homepage.hostname),"Local stage must be served on loopback");
else (await publishedReleases()).guardOutput(join(out,"browser.json"));
// The site's own entry, at the server root or under a project path such as /loadwise-rover/.
const entryPath=new URL(".",homepage).pathname;
const report={schema,scope:"Scripted visits to the factory dispatch map and its recorded ground-freight introduction. Chrome uses desktop input or touch emulation on a workstation. Shutters and QNX replies are checked against the archived camera and native journal. Timings use the browser clock.", source:online?homepage.href:"loopback staged release",map_application_sha256:mapHash,paired_application_sha256:pairHash,views:{},screenshots:{}};
await mkdir(out,{recursive:true});
await withBrowser(python, chrome, async ({cdp:mainCDP,evaluate:mainEvaluate,info,exceptions,onEvent})=>{
  report.browser=info.product;
  let cdp=mainCDP, evaluate=mainEvaluate;
  const box=id=>evaluate("("+elementBox+")("+JSON.stringify(id)+")");
  async function key(name,code,reverse=false){
    const common={key:name,code:code===32?"Space":name,windowsVirtualKeyCode:code,modifiers:reverse?8:0};
    await cdp("Input.dispatchKeyEvent",name==="Enter"?{type:"keyDown",text:"\r",...common}:{type:"rawKeyDown",...common});
    await cdp("Input.dispatchKeyEvent",{type:"keyUp",...common});
  }
  async function tabTo(id,reverse=false){
    const order=[];
    for(let i=0;i<100;i++){
      await key("Tab",9,reverse);
      const focused=await evaluate("document.activeElement.id || (document.activeElement.matches('#deliveryEvidence > summary') ? 'evidenceMenu' : document.activeElement.tagName)");
      order.push(focused);
      if(focused===id)return order;
    }
    assert.fail("Could not tab to "+id+" via "+order.join(", "));
  }
  async function activate(id,touch){
    const point=await box(id);
    assert.ok(point?.visible && point.hit,id+" must be in view and unobstructed");
    if(touch){
      await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x:point.x,y:point.y}]});
      await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    }else await key("Enter",13);
  }
  async function screenshot(name) {
    const image = Buffer.from((await cdp("Page.captureScreenshot", {format:"jpeg", quality:86})).data, "base64");
    await writeFile(join(out, name), image);
    report.screenshots[name] = sha(image);
  }
  async function snapshot() {
    return evaluate("(" + (async function (observe) {
      const i = window.twinMobileInspection(), img = document.getElementById("still");
      await img.decode();
      const bytes = await (await fetch(img.currentSrc)).arrayBuffer();
      const digest = await crypto.subtle.digest("SHA-256", bytes);
      const ids = ["decisionA", "decisionB"];
      return {run:i.run, seq:i.seq, time_s:i.t, selection:i.key, selected_button:document.querySelector(".switch button[aria-pressed=true]").id,
        photo:Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2, "0")).join(""),
        first_screen:scrollY === 0 && ids.every(id => observe(id)?.visible),
        fits:document.documentElement.scrollWidth <= innerWidth + 1,
        cards:ids.map(id => {
          const card = document.getElementById(id);
          return {text:card.innerText, state:card.querySelector("[data-state]").innerText, detail:card.querySelector("[data-detail]").innerText};
        })};
    }).toString() + ")(" + elementBox.toString() + ")");
  }
  await cdp("Network.enable");
  await cdp("Network.setCacheDisabled", {cacheDisabled:true});
  // Clear the logo's once-per-tab history only at the original entry, so each view is a first visit. The entrance
  // notes on its own clock when it hands over to the map; the map reads that note from the tab's session storage.
  await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`
    if(location.pathname.includes('/submission/Fleet-Orders') && new URLSearchParams(location.search).get('drive')==='curves'){
      // Hash the exact UTF-8 application the staged loader writes. document.write still consumes the same strings.
      const write=document.write;
      document.write=function(...args){
        delete document.write;
        const bytes=new TextEncoder().encode(args.join(''));
        window.firstVisitDriveDigest=crypto.subtle.digest('SHA-256',bytes).then(hash=>
          [...new Uint8Array(hash)].map(byte=>byte.toString(16).padStart(2,'0')).join(''));
        return Reflect.apply(write,this,args);
      };
    }
    if(location.pathname===${JSON.stringify(entryPath)} || location.pathname===${JSON.stringify(entryPath+"index.html")}){
      const watchFrames=new MutationObserver(()=>{
        const video=document.getElementById('motionVideo');
        if(!video?.requestVideoFrameCallback)return;
        watchFrames.disconnect();
        function presented(now,metadata){
          video.dataset.observedMediaTime=String(metadata.mediaTime);
          video.requestVideoFrameCallback(presented);
        }
        video.requestVideoFrameCallback(presented);
      });
      watchFrames.observe(document,{subtree:true,childList:true});
      try{sessionStorage.clear()}catch{}
      addEventListener('pointerdown',event=>{
        if(event.isTrusted && event.pointerType==='touch' && event.target.closest?.('#skipIntro')){
          try{sessionStorage.setItem('firstVisitSkipTouch',String(Math.round(performance.now())))}catch{}
        }
      },{capture:true,passive:true});
      addEventListener('click',event=>{
        if(event.isTrusted && event.target.closest?.('#skipIntro')){
          try{sessionStorage.setItem('firstVisitSkipClick',String(Math.round(performance.now())))}catch{}
        }
      },{capture:true,passive:true});
      addEventListener('pagehide',()=>{try{sessionStorage.setItem('firstVisitEntrance',JSON.stringify({left_ms:Math.round(performance.now())}))}catch{}},{capture:true});
    }
    window.firstVisitLogoSeen=false;
    window.firstVisitHeroSeen=false;
    new MutationObserver(()=>{
      if(document.querySelector('[data-loadwise-intro]'))window.firstVisitLogoSeen=true;
      if(document.getElementById('pairedOpening'))window.firstVisitHeroSeen=true;
    }).observe(document,{subtree:true,childList:true});
  `});
  const entranceNote=()=>evaluate("JSON.parse(sessionStorage.getItem('firstVisitEntrance')||'null')");
  // Use the same point in the entrance as historical first visits. At 2.5 s the film has
  // reached the braking interval and the logo remains visible. On the narrow view, then press Skip.
  async function entranceVisit(name,touch){
    const shown=await until(tolerant(()=>evaluate(`(()=>{const logo=document.querySelector('[data-loadwise-intro][data-entrance]');
      return logo?{path:location.pathname,reduced_motion:matchMedia('(prefers-reduced-motion:reduce)').matches}:null})()`)),"entrance logo",15000);
    await evaluate("new Promise(r=>setTimeout(r,Math.max(0,2500-performance.now())))");
    const state=await evaluate(`(()=>{const logo=document.querySelector('[data-loadwise-intro][data-entrance]');
      return {photo_ms:Math.round(performance.now()),running_animations:logo.getAnimations({subtree:true}).filter(a=>a.playState==='running').length}})()`);
    const shutter=await inspectShutter(evaluate);
    await screenshot(name+"-logo.jpg");
    // A still captured during normal playback can include the next shutter. Save the
    // bounds of the photograph; the separately sampled HUD row has its own exact frame.
    const screenshot_through_frame=await evaluate("Number(motionGraph.dataset.frame)");
    const e={...shown,...state,shutter,screenshot_through_frame,preview_media:[...previewMedia],skip:await box("skipIntro"),skipped:false};
    if(name==="narrow"){
      assert.ok(touch && e.skip.visible && e.skip.hit && e.skip.enabled,"Reachable Skip button for the narrow touch visit");
      // Navigation can replace the renderer before CDP acknowledges touchEnd. The entrance
      // records the browser's trusted click on release, which the destination can then verify.
      const completed=until(tolerant(()=>evaluate(`(()=>{
        if(!location.pathname.includes('/submission/Fleet-Orders'))return null;
        const press=sessionStorage.getItem('firstVisitSkipTouch'),click=sessionStorage.getItem('firstVisitSkipClick');
        return press && click ? [Number(press),Number(click)] : null;
      })()`)),"completed touch on Skip and navigation to the dispatch map",15000);
      await Promise.race([activate("skipIntro",true),completed]);
      [e.skip_input_ms,e.skip_click_ms]=await completed;
      e.skipped=true;
    }
    return e;
  }
  const optional=new Set(), previewMedia=new Set();
  onEvent("Network.requestWillBeSent",({request})=>{
    const url=new URL(request.url);
    if(!/^https?:$/.test(url.protocol))return;
    const relative=url.pathname.slice(entryPath.length);
    if(relative===cinema.clip)previewMedia.add(relative);
    else if(/Paired-Pickup|Twin-Mobile-Pick|showroom(?:\.html)?$|\.(?:mp4|xz|zip)$/i.test(url.pathname)||relative===cinema.fullData)optional.add(url.pathname);
  });
  const motion=(reduced)=>cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:reduced?"reduce":"no-preference"}]});
  async function viewport(w,h,touch){
    await cdp("Emulation.setDeviceMetricsOverride",{width:w,height:h,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch,maxTouchPoints:2});
  }
  async function evidenceTab(url,visit){
    const target=await until(async()=>(await mainCDP("Target.getTargets")).targetInfos.find(t=>t.type==="page" &&
      t.url.replace(/\.html(?=\?|$)/,"")===url.replace(/\.html(?=\?|$)/,"")),"separate paired study tab",20000);
    const {sessionId}=await mainCDP("Target.attachToTarget",{targetId:target.targetId,flatten:false});
    let id=0;const pending=new Map();
    const off=onEvent("Target.receivedMessageFromTarget",e=>{
      if(e.sessionId!==sessionId)return;
      const msg=JSON.parse(e.message);
      if(msg.method==="Runtime.exceptionThrown")exceptions.push(msg.params.exceptionDetails.text);
      const cb=pending.get(msg.id);
      if(cb){pending.delete(msg.id);if(msg.error)cb.reject(Error(msg.error.message));else cb.resolve(msg.result);}
    });
    try{
      cdp=(method,params={})=>new Promise((resolve,reject)=>{
        const request=++id;pending.set(request,{resolve,reject});
        mainCDP("Target.sendMessageToTarget",{sessionId,message:JSON.stringify({id:request,method,params})}).catch(reject);
      });
      evaluate=async expression=>{
        const result=await cdp("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true});
        if(result.exceptionDetails)throw Error(result.result.description);
        return result.result.value;
      };
      await cdp("Runtime.enable");await cdp("Page.enable");
      await visit();
    }finally{
      cdp=mainCDP;evaluate=mainEvaluate;
      off();await mainCDP("Target.closeTarget",{targetId:target.targetId});
    }
  }
  for(const [name,width,height] of sizes){
    const touch=name!=="desktop", v={viewport:[width,height],input:touch?"emulated touch":"keyboard"};
    report.views[name]=v;
    await cdp("Page.navigate",{url:"about:blank"});
    await viewport(width,height,touch);
    await motion(name==="phone");
    optional.clear();
    previewMedia.clear();
    const start=performance.now();
    await cdp("Page.navigate",{url:homepage.href});
    v.entrance=await entranceVisit(name,touch);
    await until(tolerant(()=>evaluate("!!window.squareFleetInspection && !!document.getElementById('mapPickupReplay') && !document.getElementById('deliverySend').disabled")),"ready factory map",30000);
    v.home_to_entry_ms=Math.round(performance.now()-start);
    Object.assign(v.entrance,await entranceNote());
    // The map must not play the logo again: watch for it for a while after the map is ready.
    const quiet=performance.now()+mapLogoQuietMs;
    while(!await evaluate("firstVisitLogoSeen") && performance.now()<quiet)await new Promise(r=>setTimeout(r,100));
    const initial=await evaluate(`(async()=>{
      const map=document.getElementById("map"),r=map.getBoundingClientRect();
      const drawn=[...map.querySelectorAll("canvas,img")].some(c=>c.getBoundingClientRect().width>100 && c.width>0 && c.height>0);
      const url=new URL(location.href);
      return {map:{width:r.width,height:r.height,visible_height:Math.max(0,Math.min(innerHeight,r.bottom)-Math.max(0,r.top)),drawn},
        operator_path:url.pathname, before_orders:squareFleetInspection().history.length,
        drive:{requested:url.searchParams.get("drive"),model:document.documentElement.dataset.driveEdition,
          document_sha256:await window.firstVisitDriveDigest,
          driver_integrity:document.querySelector('script[src="forklift-drive.min.js"]')?.integrity},
        environment:{model:window.fleetEnvironmentInspection?.()?.version,integrity:document.querySelector('script[src="factory-environment.min.js"]')?.integrity},
        reduced_motion:matchMedia("(prefers-reduced-motion:reduce)").matches,home_fits:document.documentElement.scrollWidth<=innerWidth+1,
        saw_first_visit_logo:firstVisitLogoSeen,saw_opening_hero:firstVisitHeroSeen};})()`);
    Object.assign(v,initial);
    assert.match(v.operator_path,/\/submission\/Fleet-Orders(?:\.html)?\/?$/i);
    v.send=await box("deliverySend");
    assert.ok(v.send.visible && v.send.hit && v.send.enabled,"Visible enabled dispatch on "+name);
    await screenshot(name+"-home.jpg");
    v.optional_media_requests_before_action=[...optional];
    await evaluate(`window.visitInputs=[];for(const type of ["click","keydown","touchstart"])document.addEventListener(type,e=>{
      const id=e.target.closest("a,button")?.id;if(id==="mapPickupReplay"||id==="deliverySend")window.visitInputs.push({id,type,trusted:e.isTrusted})},{capture:true,passive:true});`);
    if(!touch)await tabTo("deliverySend");
    await activate("deliverySend",touch);
    v.order=await until(()=>evaluate("squareFleetInspection().history[0]"),"first assigned order",20000);
    v.optional_media_requests_after_dispatch=[...optional];
    await screenshot(name+"-dispatched.jpg");
    if(!touch){
      const m=await evaluate("fetch('../manifest.json',{cache:'reload'}).then(r=>r.json())");
      report.map_application_sha256=m.fleet_orders_application_sha256;
      report.driving_application_sha256=m.forklift_driving_application_sha256;
      report.drive_bundle_sha256=m.files["submission/forklift-drive.min.js"].sha256;
      report.environment_sha256=m.factory_environment_sha256;
      assert.equal(report.environment_sha256,m.files[environmentBundle].sha256);
      assert.equal(v.drive.document_sha256,report.driving_application_sha256,"Bytes consumed by the map document");
      report.manifest_landing_sha256=m.files["index.html"].sha256;
      // The entrance is the site's own index (../ from submission/), so a project path such as /loadwise-rover/ works too.
  const identity=await evaluate("(async()=>{const b=await(await fetch('../',{cache:'reload'})).arrayBuffer();return await ("+publicSquareIdentity+")(b)})()");
      report.landing_application_sha256=identity.application_html_sha256;
      await tabTo("evidenceMenu",true);
    }
    await activate("evidenceMenu",touch);
    await until(()=>evaluate("document.getElementById('deliveryEvidence').open"),"open map evidence");
    if(!touch){
      v.entry_keyboard=await tabTo("mapPickupReplay");
      v.entry_focus_visible=await evaluate("document.activeElement.matches(':focus-visible')");
    }
    v.entry=await box("mapPickupReplay");
    const studyURL=await evaluate("document.getElementById('mapPickupReplay').href");
    const action=performance.now();
    await activate("mapPickupReplay",touch);
    await evidenceTab(studyURL,async()=>{
      await viewport(width,height,touch);await motion(name==="phone");
      await until(()=>evaluate("!!window.twinMobileInspection && twinMobileInspection().key==='offset' && document.getElementById('still').naturalWidth>0"),"registered offset shutter",20000);
      v.activation_to_answer_ms=Math.round(performance.now()-action);
      if(!touch)report.public_pair_identity=await evaluate("("+publicSquareIdentity+")()");
      v.offset=await snapshot();verifySample(v.offset,"offset");
      await screenshot(name+"-offset.jpg");
      if(!touch){v.case_keyboard=await tabTo("aligned");v.case_focus_visible=await evaluate("document.activeElement.matches(':focus-visible')");}
      await activate("aligned",touch);
      await until(()=>evaluate("twinMobileInspection().key==='aligned'"),"aligned shutter",5000);
      v.aligned=await snapshot();verifySample(v.aligned,"aligned");
      await screenshot(name+"-aligned.jpg");
    });
    v.inputs=await evaluate("visitInputs");
    v.order_preserved=await evaluate("squareFleetInspection().history[0]?.order === 1 && document.getElementById('deliveryEvidence').open");
  }
  await viewport(1440,900,false);
  await cdp("Page.navigate",{url:new URL("?tour=1",homepage).href});
  // Any key skips the entrance logo: press Escape as soon as it shows.
  await until(tolerant(()=>evaluate("!!document.querySelector('[data-loadwise-intro][data-entrance]')")),"entrance logo before the tour",15000);
  await key("Escape",27);
  await until(tolerant(()=>evaluate("!!window.squareFleetInspection && document.getElementById('deliveryTour') && !document.getElementById('deliveryTour').hidden")),"bookmarked tour opens",30000);
  report.tour_bookmark=await evaluate("({destination:location.pathname,visible:document.getElementById('deliveryTour').getBoundingClientRect().height>0})");
  report.tour_bookmark.request="?tour=1";
  report.tour_bookmark.entrance={skipped_by:"Escape",...await entranceNote()};
  await cdp("Page.navigate",{url:new URL("#shipping",homepage).href});
  await until(tolerant(()=>evaluate("!!document.getElementById('pairedFilm') && !!document.getElementById('shipping')")),"legacy gallery bookmark",30000);
  report.showroom_url=await evaluate("location.pathname+location.hash");
  await until(()=>evaluate("!document.querySelector('[data-loadwise-intro]')"),"optional gallery is interactive",12000);
  await evaluate("scrollTo(0,0)");
  await tabTo("pairedFilm");
  await key(" ", 32);
  await until(() => evaluate("pairedFilm.currentTime > 0.1 && !pairedFilm.paused"), "keyboard film play", 15000);
  await key(" ", 32);
  await until(() => evaluate("pairedFilm.paused"), "keyboard film pause", 5000);
  report.film = await evaluate("({file:pairedFilm.getAttribute('src'), duration_s:pairedFilm.duration, played_s:pairedFilm.currentTime, paused:pairedFilm.paused, controls:pairedFilm.controls, plays_inline:pairedFilm.playsInline, name:pairedFilm.getAttribute('aria-label'), preload:pairedFilm.preload, autoplay:pairedFilm.autoplay, poster:pairedFilm.getAttribute('poster')})");
  report.film.sha256=await evaluate("(async()=>{const r=await fetch(pairedFilm.currentSrc);if(!r.ok)throw Error('Film unavailable');return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await r.arrayBuffer())),n=>n.toString(16).padStart(2,'0')).join('')})()");
  report.motion=await acquireReplay({cdp,evaluate,onEvent,homepage,screenshot,viewport,motion,key,box});
  report.exceptions = [...exceptions];
});
await verify(report);
await writeFile(join(out, "browser.json"), JSON.stringify(report, null, 2) + "\n");
console.log("PASS three scripted first visits with visible actions, registered camera evidence and aligned comparison");
