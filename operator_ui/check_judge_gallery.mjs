// Inspect the public staging copy at portrait and landscape sizes. --check uses only released bytes.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createServer} from "node:http";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {gunzipSync} from "node:zlib";
import {withBrowser,until} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url)),args=process.argv.slice(2);
const arg=(k,d)=>args.includes(k)?args[args.indexOf(k)+1]:d;
const rel="results/endurance-review/factory-square/",rawDir=path.join(root,rel,"isaac"),gallery=path.join(root,rel,"gallery");
const driverDir=path.join(root,rel,"driver-gallery","workstation");
const out=path.resolve(arg("--out",args.includes("--driver-gallery")?driverDir:path.join(gallery,"browser"))),stage=path.resolve(arg("--stage",path.join(root,"build/judge-online/dist")));
const sourceDir=path.resolve(arg("--optics",rawDir)),variantDir=path.resolve(arg("--renditions",gallery));
const sha=b=>createHash("sha256").update(b).digest("hex"),json=async p=>JSON.parse(await readFile(p,"utf8"));
const photo=await json(path.join(sourceDir,"camera.json")), variants=await json(path.join(variantDir,"renditions.json"));
const lenses=["carrier","shift","court","scout","square"].filter(k=>photo.views[k]);
const standalone=await readFile(path.join(root,"submission/Factory-Photographs.html"));
const rackPage="submission/Shipping-Rack-Camera.html",rackOptics=rel+"shipping-stock-optics/";
const hasRackCamera=standalone.includes('href="Shipping-Rack-Camera.html"');
const mixedTrafficPage="submission/Mixed-Traffic.html";
function registeredMotionLinks(manifest){
  const links={"Run two forklifts":"submission/Run-Forklifts.html","Replay the crossing stop":"index.html?view=motion"};
  if(manifest.files[mixedTrafficPage])links["Delivery van at Packing D"]=mixedTrafficPage;
  return links;
}
const proof={schema:"loadwise-judge-gallery-browser/1",html_sha256:sha(standalone),
  camera_sha256:sha(await readFile(path.join(sourceDir,"camera.json"))),renditions_sha256:sha(await readFile(path.join(variantDir,"renditions.json"))),
  source_dimensions:photo.dimensions,lenses,views:{},registrations:{}};
assert.equal(variants.camera_sha256,proof.camera_sha256);
for(const k of lenses){assert.equal(variants.photos[k].source_sha256,photo.views[k].sha256);
  assert.equal(sha(await readFile(path.join(sourceDir,k+".jpg"))),photo.views[k].sha256);}
function jpegSize(b){assert.equal(b.readUInt16BE(0),0xffd8);for(let i=2;i<b.length-8;){
  assert.equal(b[i++],255);const m=b[i++],l=b.readUInt16BE(i);if([192,193,194].includes(m))return [b.readUInt16BE(i+5),b.readUInt16BE(i+3)];
  assert.ok(l>=2);i+=l;}throw Error("JPEG dimensions missing");}
function groundOptics(page){
  const record=page.toString("utf8").match(/<script id="record" type="application\/octet-stream">([A-Za-z0-9+/=]+)<\/script>/);
  assert.ok(record,"Missing ground freight records");
  return JSON.parse(gunzipSync(Buffer.from(record[1],"base64"))).optics;
}
function groundMedia(optics){
  return Object.fromEntries([...Object.values(optics.views),optics.movie].map(row=>[row.file,row.sha256]));
}
async function checkRackCamera(record){
  assert.equal(record.href,rackPage);assert.deepEqual(record.opened,["desktop","phone"]);
  const frame=(await json(path.join(root,rackOptics,"camera.json"))).views.rack;
  assert.equal(record.photo_path,rackOptics+frame.file);assert.equal(record.photo_sha256,frame.sha256);
  assert.equal(record.page_sha256,sha(await readFile(path.join(root,rackPage))));
  const bytes=await readFile(path.join(root,record.photo_path));
  assert.equal(sha(bytes),record.photo_sha256);assert.deepEqual(jpegSize(bytes),record.dimensions);
  assert.deepEqual(record.dimensions,[3840,2160]);
}
async function checkSaved(){
  const r=await json(path.join(out,"browser.json"));
  if(args.includes("--driver-gallery")||out===driverDir)assert.equal(r.fleet_entry,"orders","Expected the current driver gallery receipt");
  for(const k of ["schema","html_sha256","camera_sha256","renditions_sha256","source_dimensions","lenses"])assert.deepEqual(r[k],proof[k]);
  assert.match(r.staged_index_sha256,/^[a-f0-9]{64}$/);assert.match(r.staged_manifest_sha256,/^[a-f0-9]{64}$/);
  const manifestBytes=r.fleet_entry==="orders"?await readFile(path.join(out,"manifest.json")):null;
  const manifest=manifestBytes?JSON.parse(manifestBytes):null;
  if(lenses.length===5){
    let entry=standalone.toString("utf8").replaceAll("../results/","results/");
    if(r.fleet_entry==="orders"){
      const sourceText=async name=>(await readFile(path.join(root,"operator_ui/static",name),"utf8")).replaceAll("\r\n","\n");
      const intro=(await sourceText("fleet_orders_intro.html")).trimEnd();
      const ident=(await sourceText("loadwise_ident.html")).trim();
      const brand=await sourceText("fleet_brand.css");
      const showroomCss=await sourceText("driver_showroom.css"),showroom=(await sourceText("driver_showroom.html")).trim();
      entry=entry.replace("</head>",()=>'<style id="fleetBrand">'+brand+'</style><style id="driverShowroom">'+showroomCss+"</style></head>")
        .replace("<body>",()=>"<body>"+ident)
        .replace("<footer><span>LoadWise Rover</span>",'<footer><span>LoadWise Rover</span><a href="?intro=replay">Replay logo animation</a>');
      const controls=entry.match(/<figure class="photo">([\s\S]*?)<p class="drivePreview">/);
      assert.ok(controls);
      const header=entry.indexOf('<header><a class="wordmark"'), gate=entry.indexOf('<section class="replay" id="shipping"');
      assert.ok(header>0&&gate>header);
      entry=entry.slice(0,header)+intro.replace("<!-- registered camera controls -->",()=>controls[1])+"\n"+showroom+"\n"+entry.slice(gate);
      if (intro.includes('id="pairedFilm"')||showroom.includes("pairedStudyTitle")) entry=entry.replace('<section class="replay railStory"', '<details class="railOption"><summary>Explore the fixed-route rail study</summary><section class="replay railStory"')
        .replace('</figure></section></main>','</figure></section></details></main>');
    }
    entry=entry.replace(/href="([A-Za-z-]+\.html(?:#[A-Za-z-]+)?)"/g,'href="submission/$1"');
    if(manifest?.files["entry-motion.js"]){
      const motionLinks=registeredMotionLinks(manifest);
      const anchor='<a href="submission/First-Delivery.html">Watch a delivery</a>';
      assert.equal(entry.split(anchor).length,2,"One showroom replay navigation");
      const links=Object.entries(motionLinks).map(([name,href])=>'<a href="'+href+'">'+name+'</a>');
      entry=entry.replace(anchor,[anchor,...links].join("\n    "));
      assert.deepEqual(r.landing_actions.motion_links,motionLinks);
      for(const href of Object.values(motionLinks))assert.ok(manifest.files[href.split("?")[0]],"Registered showroom destination");
    }
    assert.equal(r.staged_gallery_sha256 || r.staged_index_sha256,sha(entry),"Staged gallery differs from the registered source");
  }
  for(const k of lenses){const a=r.registrations[k];assert.equal(a.source_sha256,photo.views[k].sha256);assert.deepEqual(a.original,photo.dimensions);
    assert.ok(a.zoom_error_device_px<1);assert.ok(a.fit_error_px<=1);assert.ok(a.no_page_overflow);}
  if(r.fleet_entry==="orders"){
    const catalogue=await json(path.join(root,rel,"driver-gallery/photographs.json"));
    assert.equal(sha(manifestBytes),r.staged_manifest_sha256);
    if(args.includes("--check")&&args.includes("--stage")){
      assert.equal(sha(await readFile(path.join(stage,"manifest.json"))),r.staged_manifest_sha256,
        "Rebuilt stage differs from the observed release. Check the staged files. For an intentional change, " +
        "recapture both galleries using Python and Chrome as described in docs/TEAM_ONBOARDING.md.");
      // The kit also joins the first visit to the driving application, which can
      // change when the archived, non-driving Fleet-Orders page stays identical.
      if(args.includes("--driver-gallery")){
        const first=await json(path.join(root,"results/endurance-review/twin-mobile-pick/first-visit/offline/browser.json"));
        assert.deepEqual(
          [first.source,first.landing_application_sha256,first.manifest_landing_sha256,
           first.map_application_sha256,first.driving_application_sha256],
          ["loopback staged release",manifest.files["index.html"].sha256,manifest.files["index.html"].sha256,
           manifest.fleet_orders_application_sha256,manifest.forklift_driving_application_sha256],
          "First visit and driver gallery do not describe the same map. Check the stage and recapture the " +
          "loopback visit with check_first_visit.mjs as described in docs/TEAM_ONBOARDING.md.");
      }
    }
    assert.equal(manifest.files["index.html"].sha256,r.staged_index_sha256);
    assert.equal(manifest.files["showroom.html"].sha256,r.staged_gallery_sha256);
    const entrance=(await readFile(path.join(root,"operator_ui/static/factory_entry.html"),"utf8")).replaceAll("\r\n","\n");
    assert.equal(r.staged_index_sha256,sha(entrance));
    if(manifest.shared_page_application_sha256?.[r.ground_href]){
      assert.equal(r.ground_transport_sha256,manifest.files[r.ground_href].sha256);
      assert.equal(r.ground_page_sha256,manifest.shared_page_application_sha256[r.ground_href]);
    }
    assert.equal(r.landing_actions.home,"./index.html");
    assert.deepEqual(r.landing_actions.keyboard,["skipControls","pairedOpening","dispatchFleet"]);
    assert.equal(r.landing_actions.clip,rel+"driver-gallery/onboard-drive.mp4");
    assert.equal(r.landing_actions.clip_sha256,manifest.files[r.landing_actions.clip].sha256);
    assert.equal(r.landing_actions.all_phone_nav_visible,true);
    if (manifest.files["submission/Twin-Mobile-Pick.html"]) {
      assert.equal(r.landing_actions.tour,"submission/Fleet-Orders.html?tour=1");
      assert.equal(r.landing_actions.pair,"submission/Twin-Mobile-Pick.html?case=offset");
      assert.equal(r.landing_actions.pair_preview_sha256,manifest.files["results/endurance-review/twin-mobile-pick/native-offset/review.jpg"].sha256);
      assert.equal(r.landing_actions.rail_optional,true);
    }
    assert.equal(manifest.fleet_orders_application_sha256,r.fleet_operations_sha256);
    assert.deepEqual(Object.keys(r.driver_photos).sort(),["exterior","front","rear"]);
    for(const [name,row] of Object.entries(r.driver_photos)){
      assert.equal(row.full_sha256,catalogue.photos[name].full_sha256);
      assert.equal(row.preview_sha256,catalogue.photos[name].preview_sha256);
      assert.equal(row.href,name==="exterior"?rel+"driver-gallery/exterior.jpg":"submission/Factory-Square.html?camera=onboard-"+name+"#drive");
      const file=rel+"driver-gallery/"+name;
      assert.equal(manifest.files[file+".jpg"].sha256,row.full_sha256);
      assert.equal(manifest.files[file+"-preview.jpg"].sha256,row.preview_sha256);
    }
  }
  const screens={"desktop.jpg":[1440,900],"phone.jpg":[780,1688],"detail.jpg":[1440,900]};
  if(r.driver_photos)screens["driver-gallery.jpg"]=[1440,900];
  assert.deepEqual(Object.keys(r.views).sort(),Object.keys(screens).sort(),"Unexpected gallery screenshot set");
  for(const [name,dim] of Object.entries(screens)){
    const b=await readFile(path.join(out,name));assert.equal(r.views[name].sha256,sha(b));
    assert.deepEqual(r.views[name].dimensions,dim);assert.deepEqual(jpegSize(b),dim);}
  assert.ok(Math.abs(r.touch_scroll_css_px)>15);
  assert.equal(r.drive_href,r.fleet_entry==="orders" ? "submission/Factory-Square.html?camera=onboard-front#drive" : "submission/Factory-Square.html#drive");
  if(hasRackCamera)await checkRackCamera(r.rack_camera);
  if(standalone.includes('id="pickTransfer"')){
    assert.equal(r.pick_href,standalone.includes('id="pickTransfer" href="Pallet-Rack.html"')?"submission/Pallet-Rack.html":"submission/Shipping-Forklift.html");
    assert.equal(r.pick_page_sha256,sha(await readFile(path.join(root,r.pick_href))));
  }
  if(standalone.includes('href="QNX-Coverage.html"')){
    assert.equal(r.coverage_href,"submission/QNX-Coverage.html");
    assert.equal(r.coverage_sha256,sha(await readFile(path.join(root,r.coverage_href))));
  }
  if(standalone.includes('id="dispatchFleet"')){
    const fleet=await json(path.join(root,rel,"fleet","browser.json"));
    const integrated=standalone.includes('id="dispatchFleet" href="Pallet-Fleet.html"');
    const separate=integrated||standalone.includes('id="dispatchFleet" href="Fleet-Dispatch.html"');
    const palletDesk=r.fleet_entry==="orders"?"submission/Fleet-Orders.html":"submission/Pallet-Fleet.html";
    assert.equal(r.fleet_href,integrated?palletDesk:separate?"submission/Fleet-Dispatch.html":"submission/Factory-Square.html#fleet");
    if(separate)assert.equal(r.fleet_operations_sha256,sha(await readFile(path.join(root,r.fleet_href))));
    if(r.fleet_entry==="orders")assert.match(r.fleet_transport_sha256,/^[a-f0-9]{64}$/);
    assert.deepEqual(r.fleet_snapshots,Object.fromEntries(["desktop.jpg","desktop-plan.jpg"].map(name=>[name,fleet.images[name]])));
    assert.equal(r.phone_fleet_links,2);
  }
  if(standalone.includes('id="railTitle"')){
    const film=await json(path.join(root,rel,"rail-film","camera.json"));
    assert.equal(r.rail_href,"submission/Factory-Square.html#rail-bend");
    assert.deepEqual(r.rail_film,{movie_sha256:film.movie.sha256,poster_sha256:film.poster.sha256,
      dimensions:film.dimensions,seconds:film.seconds,source_frame_count:film.frame_count});
  }
  if(standalone.includes('id="groundFreight"')){
    assert.equal(r.ground_href,"submission/Ground-Freight.html");
    const page=await readFile(path.join(root,r.ground_href));
    assert.equal(r.ground_page_sha256,sha(page));
    const optics=groundOptics(page);
    if(optics){
      assert.equal(r.ground_camera_sha256,sha(await readFile(path.join(root,rel,"ground-optics/camera.json"))));
      assert.equal(optics.camera_sha256,r.ground_camera_sha256);
      assert.deepEqual(r.ground_media,groundMedia(optics));
    }
    assert.ok(r.ground_before_rail);
  }
  assert.ok(r.first_mobile_photo_bytes>1000 && r.first_mobile_photo_bytes<=variants.photos[lenses[0]].variants["1280"].bytes);
  assert.ok(r.caption_registered);console.log("PASS judge gallery",lenses.length,"real lenses, 1:1 pixel scale, touch panning, desktop + phone, direct stage source checksums");
}
if(!args.includes("--check")){
  const [python,chrome]=args;assert.ok(python&&chrome,"Provide Python and Chrome or --check.");await mkdir(out,{recursive:true});
  const manifest=await json(path.join(stage,"manifest.json")),members=new Set(Object.keys(manifest.files));
  if(members.has("submission/Fleet-Orders.html"))proof.fleet_entry="orders";
  const galleryPage=members.has("showroom.html")?"showroom.html":"index.html";
  proof.staged_gallery_sha256=sha(await readFile(path.join(stage,galleryPage)));
  const rackResponses=new Map();
  assert.equal(manifest.camera_sha256,proof.camera_sha256);assert.equal(manifest.renditions_sha256,proof.renditions_sha256);
  proof.staged_index_sha256=sha(await readFile(path.join(stage,"index.html")));proof.staged_manifest_sha256=sha(await readFile(path.join(stage,"manifest.json")));
  const http=createServer(async(req,res)=>{try{const u=new URL(req.url,"http://127.0.0.1"),k=u.pathname.substring(1)||"index.html";
    if(!members.has(k)){res.writeHead(404).end();return}
    const b=await readFile(path.join(stage,k));const mime=k.endsWith(".html")?"text/html; charset=utf-8":k.endsWith(".jpg")?"image/jpeg":k.endsWith(".mp4")?"video/mp4":"application/octet-stream";
    if(k===rackPage||k.startsWith(rackOptics)){
      res.once("finish",()=>rackResponses.set(k,{hash:sha(b),destination:req.headers["sec-fetch-dest"]}));
    }
    res.writeHead(200,{"Content-Type":mime,"Content-Length":b.length,"Cache-Control":"no-store"});res.end(b);
  }catch{res.writeHead(404).end()}});
  await new Promise(r=>http.listen(0,"127.0.0.1",r));const origin="http://127.0.0.1:"+http.address().port;
  try{await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,info})=>{
    proof.browser=info.product;
    const dist=(width,height,deviceScaleFactor,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor,mobile});
    async function screenshot(name) {
      const capture = async () => Buffer.from((await cdp("Page.captureScreenshot",
        {format:"jpeg", quality:93, fromSurface:true})).data, "base64");
      await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
      let b = await capture();
      if (proof.landing_actions?.pair && ["desktop.jpg", "phone.jpg"].includes(name)) {
        // A decoded poster can still have Chrome's transient loading ring over it.
        // Wait for three identical, unmodified captures of the paused gallery.
        let repeated = 0;
        await until(async () => {
          const next = await capture();
          repeated = next.equals(b) ? repeated + 1 : 0;
          b = next;
          return repeated >= 2;
        }, "stable gallery poster on " + name, 8000);
      }
      await writeFile(path.join(out, name), b);
      proof.views[name] = {sha256:sha(b), dimensions:jpegSize(b)};
    }
    const nav=async()=>{await cdp("Page.navigate",{url:origin+"/"+galleryPage});await until(()=>evaluate("document.getElementById('plate')?.complete && document.getElementById('plate').naturalWidth>0"),"staged gallery");
      await evaluate("Promise.all([...document.querySelectorAll('.strip img')].map(i=>i.decode()))");};
    async function openRackCamera(device){
      rackResponses.clear();
      const link=await evaluate(`(()=>{const a=document.querySelector('header a[href$="Shipping-Rack-Camera.html"]');
        if(!a)return null;const r=a.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;
        return a.contains(document.elementFromPoint(x,y))?{href:a.getAttribute('href'),x,y}:null;})()`);
      assert.equal(link?.href,rackPage,"Rack camera must be reachable in the landing header");
      const {x,y}=link;
      if(device==="phone"){
        await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x,y}]});
        await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      }else for(const type of ["mousePressed","mouseReleased"]){
        await cdp("Input.dispatchMouseEvent",{type,x,y,button:"left",clickCount:1});
      }
      await until(()=>evaluate("document.getElementById('photo')?.complete && document.getElementById('photo')?.naturalWidth===3840"),"loaded native rack photograph");
      const frame=(await cdp("Page.getResourceTree")).frameTree.frame;
      assert.equal(frame.url,origin+"/"+rackPage);
      const img=await evaluate("({url:photo.currentSrc,dimensions:[photo.naturalWidth,photo.naturalHeight]})");
      const photoURL=new URL(img.url);assert.equal(photoURL.origin,origin);
      const photoPath=photoURL.pathname.slice(1);
      function served(name,destination){
        const response=rackResponses.get(name);
        assert.equal(response?.destination,destination,"Missing browser "+destination+" request for "+name);
        assert.equal(response.hash,manifest.files[name].sha256,"Different bytes served for "+name);
        return response.hash;
      }
      const record={href:link.href,page_sha256:served(rackPage,"document"),
        photo_path:photoPath,photo_sha256:served(photoPath,"image"),dimensions:img.dimensions};
      if(proof.rack_camera){
        const {opened,...first}=proof.rack_camera;assert.deepEqual(record,first);opened.push(device);
      }else proof.rack_camera={...record,opened:[device]};
      await nav();
    }
    await dist(1440,900,1,false);await nav();
    if(proof.fleet_entry==="orders"){
      const key=async(name,n)=>{for(const type of ["keyDown","keyUp"])await cdp("Input.dispatchKeyEvent",{type,key:name,code:name,windowsVirtualKeyCode:n});};
      const keyboard=[];
      for(const [name,n] of [["Tab",9],["Enter",13],["Tab",9]]){
        await key(name,n);keyboard.push(await evaluate("document.activeElement.id"));
      }
      assert.deepEqual(keyboard,["skipControls","pairedOpening","dispatchFleet"],"Recorded comparison and map must precede the gallery");
      const {home,clip}=await evaluate("({home:document.querySelector('.wordmark').getAttribute('href'),clip:document.getElementById('watchOnboard').getAttribute('href')})");
      const movie=await fetch(origin+"/"+clip);assert.equal(movie.status,200);
      proof.landing_actions={home,clip,keyboard,clip_sha256:sha(Buffer.from(await movie.arrayBuffer()))};
      if(members.has("entry-motion.js")){
        const motionLinks=registeredMotionLinks(manifest);
        proof.landing_actions.motion_links=await evaluate(`Object.fromEntries(${JSON.stringify(Object.keys(motionLinks))}.map(name=>{
          const a=[...document.querySelectorAll('a')].filter(a=>a.textContent.trim()===name);
          return [name,a.length===1?a[0].getAttribute('href'):null];
        }))`);
        assert.deepEqual(proof.landing_actions.motion_links,motionLinks);
        if(members.has(mixedTrafficPage)){
          const response=await fetch(new URL(proof.landing_actions.motion_links["Delivery van at Packing D"],origin));
          assert.equal(response.status,200,"Showroom navigation serves the mixed-traffic scenario");
          assert.equal(sha(Buffer.from(await response.arrayBuffer())),manifest.files[mixedTrafficPage].sha256);
        }
      }
      if(members.has("submission/Twin-Mobile-Pick.html")){
        const {tour,pair,preview}=await evaluate("({tour:factoryTour.getAttribute('href'),pair:pairedOpening.getAttribute('href'),preview:pairedFilm.getAttribute('poster')})");
        assert.equal(tour,"submission/Fleet-Orders.html?tour=1");assert.equal(pair,"submission/Twin-Mobile-Pick.html?case=offset");
        const previewBytes=Buffer.from(await (await fetch(origin+"/"+preview)).arrayBuffer());
        assert.deepEqual(jpegSize(previewBytes),[1440,810]);
        assert.equal(await evaluate("document.querySelector('.railOption').open"),false);
        await evaluate("document.querySelector('.railOption summary').click()");
        assert.equal(await evaluate("document.querySelector('.railOption').open && !!document.querySelector('.railStory video').getClientRects().length"),true);
        await evaluate("document.querySelector('.railOption summary').click()");
        Object.assign(proof.landing_actions,{tour,pair,pair_preview_sha256:sha(previewBytes),rail_optional:true});
      }
      await dist(320,568,2,true);
      proof.landing_actions.all_phone_nav_visible=await evaluate("[...document.querySelectorAll('.topnav a')].every(a=>{const r=a.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.height>=24})");
      assert.equal(proof.landing_actions.all_phone_nav_visible,true);
      await dist(1440,900,1,false);await nav();
    }
    if(hasRackCamera)await openRackCamera("desktop");
    if(standalone.includes('id="pickTransfer"')){
      proof.pick_href=await evaluate("document.getElementById('pickTransfer').getAttribute('href')");
      assert.equal(proof.pick_href,standalone.includes('id="pickTransfer" href="Pallet-Rack.html"')?"submission/Pallet-Rack.html":"submission/Shipping-Forklift.html");
      const response=await fetch(origin+"/"+proof.pick_href);
      assert.equal(response.status,200);
      proof.pick_page_sha256=sha(Buffer.from(await response.arrayBuffer()));
      assert.equal(proof.pick_page_sha256,manifest.files[proof.pick_href].sha256);
    }
    if(standalone.includes('href="QNX-Coverage.html"')){
      proof.coverage_href=await evaluate("document.querySelector('header a[href$=\"QNX-Coverage.html\"]').getAttribute('href')");
      assert.equal(proof.coverage_href,"submission/QNX-Coverage.html");
      const response=await fetch(origin+"/"+proof.coverage_href);
      assert.equal(response.status,200);proof.coverage_sha256=sha(Buffer.from(await response.arrayBuffer()));
      assert.equal(proof.coverage_sha256,manifest.files[proof.coverage_href].sha256);
    }
    assert.deepEqual(await evaluate("[...document.querySelectorAll('[data-lens]')].map(b=>b.dataset.lens)"),lenses);
    proof.drive_href=await evaluate("document.querySelector('#sendCarrier,.actions a[href$=\"#drive\"]').getAttribute('href')");
    if(standalone.includes('id="groundFreight"')){
      proof.ground_href=await evaluate("groundFreight.getAttribute('href')");
      const served=await fetch(origin+"/"+proof.ground_href);
      assert.equal(served.status,200);
      let page=Buffer.from(await served.arrayBuffer());
      if(manifest.shared_page_application_sha256?.[proof.ground_href]){
        proof.ground_transport_sha256=sha(page);
        assert.equal(proof.ground_transport_sha256,manifest.files[proof.ground_href].sha256);
        const observed=await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`
          if(location.pathname==='/submission/Ground-Freight.html' && parent!==window){
            const original=Document.prototype.write;
            Document.prototype.write=function(...pieces){
              parent.postMessage({groundReview:pieces.join('')},location.origin);
              return original.apply(this,pieces);
            };
          }`});
        try{
          const original=await evaluate(`new Promise((resolve,reject)=>{
            const frame=document.createElement('iframe');frame.hidden=true;
            function finish(){clearTimeout(timer);window.removeEventListener('message',receive);frame.remove()}
            function receive(event){
              if(event.origin!==location.origin || event.source!==frame.contentWindow || typeof event.data?.groundReview!=='string')return;
              finish();resolve(event.data.groundReview);
            }
            const timer=setTimeout(()=>{finish();reject(Error('No reconstructed ground application'))},20000);
            window.addEventListener('message',receive);frame.src='/submission/Ground-Freight.html';document.body.append(frame);
          })`);
          page=Buffer.from(original);
          assert.equal(sha(page),manifest.shared_page_application_sha256[proof.ground_href]);
        }finally{await cdp("Page.removeScriptToEvaluateOnNewDocument",{identifier:observed.identifier})}
      }
      const optics=groundOptics(page);
      proof.ground_page_sha256=sha(page);
      if(optics){
        assert.equal(optics.camera_sha256,manifest.ground_camera_sha256);
        proof.ground_camera_sha256=optics.camera_sha256;
        proof.ground_media={};
        for(const [name,expected] of Object.entries(groundMedia(optics))){
          const url=new URL(optics.base+name,served.url);
          assert.equal(url.origin,origin);
          assert.equal(manifest.files[url.pathname.slice(1)].sha256,expected);
          const response=await fetch(url);
          assert.equal(response.status,200);
          const media=Buffer.from(await response.arrayBuffer());
          assert.equal(sha(media),expected);
          if(name.endsWith(".jpg"))assert.deepEqual(jpegSize(media),[3840,2160]);
          proof.ground_media[name]=expected;
        }
      }
      proof.ground_before_rail=await evaluate("Boolean(groundFreight.compareDocumentPosition(document.querySelector('.railStory'))&Node.DOCUMENT_POSITION_FOLLOWING)");
    }
    if(standalone.includes('id="railTitle"')){
      const film=await json(path.join(root,rel,"rail-film","camera.json"));
      assert.equal(manifest.rail_camera_sha256,sha(await readFile(path.join(root,rel,"rail-film/camera.json"))));
      proof.rail_href=await evaluate("document.querySelector('a[href$=\"#rail-bend\"]').getAttribute('href')");
      const selection=await evaluate("(()=>{const v=document.querySelector('.railStory video');return {movie:v.querySelector('source').getAttribute('src'),poster:v.getAttribute('poster')}})()");
      const movie=Buffer.from(await (await fetch(origin+"/"+selection.movie)).arrayBuffer());
      const poster=Buffer.from(await (await fetch(origin+"/"+selection.poster)).arrayBuffer());
      const meta=await evaluate("new Promise((resolve,reject)=>{const v=document.querySelector('.railStory video');v.onloadedmetadata=()=>resolve({dimensions:[v.videoWidth,v.videoHeight],seconds:v.duration});v.onerror=()=>reject(Error('Cannot decode staged freight H.264'));v.load()})");
      assert.equal(sha(movie),film.movie.sha256);assert.deepEqual(jpegSize(poster),film.dimensions);
      proof.rail_film={movie_sha256:sha(movie),poster_sha256:sha(poster),...meta,source_frame_count:film.frame_count};
    }
    if(standalone.includes('id="dispatchFleet"')){
      proof.fleet_href=await evaluate("document.querySelector('#dispatchFleet').getAttribute('href')");
      if(proof.fleet_entry==="orders"){
        assert.equal(proof.fleet_href,"submission/Fleet-Orders.html");
        assert.equal(await evaluate("document.querySelector('h1').textContent"),"One pallet is off center.");
        assert.match(await evaluate("document.getElementById('dispatchFleet').innerText"),/^Open factory map/);
      }
      if(["submission/Fleet-Dispatch.html","submission/Pallet-Fleet.html","submission/Fleet-Orders.html"].includes(proof.fleet_href)){
        const response=await fetch(origin+"/"+proof.fleet_href);
        assert.equal(response.status,200);
        const received=sha(Buffer.from(await response.arrayBuffer()));
        if(proof.fleet_entry==="orders"){
          proof.fleet_transport_sha256=received;
          assert.equal(received,manifest.files[proof.fleet_href].sha256);
          proof.fleet_operations_sha256=sha(await readFile(path.join(root,proof.fleet_href)));
          assert.equal(proof.fleet_operations_sha256,manifest.fleet_orders_application_sha256);
        }else{
          proof.fleet_operations_sha256=received;
          assert.equal(received,proof.fleet_href==="submission/Pallet-Fleet.html"?manifest.pallet_fleet_sha256:manifest.fleet_operations_sha256);
        }
      }
      proof.fleet_snapshots={};
      for(const name of ["desktop.jpg","desktop-plan.jpg"]){
        const selector=JSON.stringify('a[href$="/fleet/'+name+'"]');
        const href=await evaluate("document.querySelector("+selector+").getAttribute('href')");
        assert.equal(href,rel+"fleet/"+name);
        const response=await fetch(origin+"/"+href);assert.equal(response.status,200);
        const bytes=Buffer.from(await response.arrayBuffer());assert.ok(jpegSize(bytes)[0]>700);
        proof.fleet_snapshots[name]=sha(bytes);
      }
    }
    proof.caption_registered=await evaluate("caption.textContent.includes('10.56')||photoTitle.textContent==='Loading bay'");
    assert.ok(await evaluate("getComputedStyle(plate).objectFit==='contain' && Math.abs(plate.clientWidth/plate.clientHeight-16/9)<.01"));
    await screenshot("desktop.jpg");
    if(proof.fleet_entry==="orders"){
      proof.driver_photos={};
      const items=await evaluate(`[...document.querySelectorAll('.camera-spread figure')].map(f=>({
        href:f.querySelector('a').getAttribute('href'),preview:f.querySelector('img').getAttribute('src'),
        full:f.querySelector('figcaption a[href$=".jpg"]').getAttribute('href')}))`);
      assert.equal(items.length,3);
      for(const item of items){
        const name=path.basename(item.full,".jpg"),row={href:item.href};
        for(const [file,field] of [[item.full,"full_sha256"],[item.preview,"preview_sha256"]]){
          const response=await fetch(origin+"/"+file);assert.equal(response.status,200);
          const bytes=Buffer.from(await response.arrayBuffer());
          assert.deepEqual(jpegSize(bytes),field==="full_sha256"?[3840,2160]:name==="exterior"?[1440,810]:[960,540]);
          row[field]=sha(bytes);assert.equal(row[field],manifest.files[file].sha256);
        }
        proof.driver_photos[name]=row;
      }
      await evaluate("document.getElementById('driverGalleryTitle').scrollIntoView();Promise.all([...document.querySelectorAll('.camera-spread img')].map(i=>i.decode()))");
      await screenshot("driver-gallery.jpg");
      await evaluate("window.scrollTo(0,0)");
    }
    for(const k of lenses){
      await evaluate("document.querySelector('[data-lens="+JSON.stringify(k)+"]').click()");
      await evaluate("plate.decode()");assert.ok(await evaluate("original.href.endsWith('/"+k+".jpg')"));
      // Verify the exact bytes served from the real public deployment directory.
      const b=Buffer.from(await (await fetch(origin+"/"+rel+"isaac/"+k+".jpg")).arrayBuffer());assert.equal(sha(b),photo.views[k].sha256);
      await click("zoom");await until(()=>evaluate("viewer.open && large.complete && pan.dataset.pixel==='true'"),"native pixel view");
      const pic=await evaluate("({w:large.naturalWidth,h:large.naturalHeight,error:Math.abs(large.getBoundingClientRect().width*devicePixelRatio-large.naturalWidth),nw:document.documentElement.scrollWidth<=innerWidth+1})");
      if(k===lenses[0])await screenshot("detail.jpg");
      await click("fit");const fit=await evaluate("Math.max(0,large.clientWidth-pan.clientWidth,large.clientHeight-pan.clientHeight)");
      proof.registrations[k]={original:[pic.w,pic.h],source_sha256:sha(b),zoom_error_device_px:pic.error,fit_error_px:fit,no_page_overflow:pic.nw};
      await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
      await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Escape",code:"Escape",windowsVirtualKeyCode:27});
      await until(()=>evaluate("!viewer.open"),"Escape closes photo");
    }
    await dist(390,844,2,true);await cdp("Emulation.setTouchEmulationEnabled",{enabled:true,maxTouchPoints:5});await nav();
    if(hasRackCamera)await openRackCamera("phone");
    const first=await evaluate("plate.currentSrc");assert.ok(first.endsWith(lenses[0]+"-1280.jpg"));
    if(proof.fleet_snapshots)proof.phone_fleet_links=await evaluate("[...document.querySelectorAll('a[href*=\"/fleet/\"]')].filter(a=>a.getClientRects().length>0).length");
    proof.first_mobile_photo_bytes=(await (await fetch(first)).arrayBuffer()).byteLength;
    assert.ok(await evaluate("innerWidth===390 && document.documentElement.scrollWidth<=391 && plate.getBoundingClientRect().width>=385 && document.querySelector('.primary').getBoundingClientRect().bottom<innerHeight"));
    await screenshot("phone.jpg");await click("openPhoto");await until(()=>evaluate("large.complete && pan.dataset.pixel==='true'"),"mobile native photo");
    const touch=await evaluate("(()=>{const r=pan.getBoundingClientRect();return {x:r.left+r.width*.68,y:r.top+r.height*.5,l:pan.scrollLeft,scale:Math.abs(large.getBoundingClientRect().width*devicePixelRatio-large.naturalWidth)}})()");
    assert.ok(touch.scale<1);await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[{x:touch.x,y:touch.y}]});
    for(const dx of [22,55,88,125])await cdp("Input.dispatchTouchEvent",{type:"touchMove",touchPoints:[{x:touch.x-dx,y:touch.y}]});
    await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    await until(()=>evaluate("Math.abs(pan.scrollLeft-"+touch.l+")>15"),"touch moved the actual native-resolution photograph");
    proof.touch_scroll_css_px=await evaluate("pan.scrollLeft-"+touch.l);await click("close");assert.deepEqual(exceptions,[]);
  });}finally{http.closeAllConnections();http.close();}
  if(proof.driver_photos){
    const saved=await readFile(path.join(stage,"manifest.json"));
    assert.equal(sha(saved),proof.staged_manifest_sha256,"Staging changed during the browser visit");
    await writeFile(path.join(out,"manifest.json"),saved);
  }
  await writeFile(path.join(out,"browser.json"),JSON.stringify(proof,null,2)+"\n");
}
await checkSaved();
