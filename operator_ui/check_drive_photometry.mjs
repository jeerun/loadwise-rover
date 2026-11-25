// Compare the live mesh at the registered native carrier pose, then steer it through the same camera.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {resolve,join} from "node:path";
import {pathToFileURL} from "node:url";
import {inflateSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";
const [python,chrome]=process.argv.slice(2);
const square=resolve("results/endurance-review/factory-square"),plates=join(square,"drive-plates");
const out=join(square,"driving-photometry"),page=resolve("submission/Factory-Square.html"),camera=JSON.parse(await readFile(join(plates,"plates.json")));
const sha=b=>createHash("sha256").update(b).digest("hex");
const json=async p=>JSON.parse(await readFile(p,"utf8"));
const files={page_sha256:sha(await readFile(page)),camera_sha256:sha(await readFile(join(plates,"plates.json"))),
  photograph_sha256:sha(await readFile(join(square,"isaac/carrier.jpg"))),depth_sha256:sha(await readFile(join(plates,camera.reference_car.depth_file))),
  mask_sha256:sha(await readFile(join(plates,camera.reference_car.mask_file)))};
const file=join(out,"check.json");

// Decode the native 8-bit grayscale optical mask without Chromium. This independently
// checks the browser's 5-by-5 foreground selection when verifying a saved acquisition.
function foregroundCounts(png) {
  assert.deepEqual([...png.subarray(0,8)],[137,80,78,71,13,10,26,10]);
  const width=png.readUInt32BE(16),height=png.readUInt32BE(20);
  assert.deepEqual([width,height,...png.subarray(24,29)],[1920,1080,8,0,0,0,0]);
  const chunks=[];
  for(let offset=8;offset<png.length;) {
    const length=png.readUInt32BE(offset),end=offset+8+length;
    assert.ok(end+4<=png.length);
    if(png.toString("ascii",offset+4,offset+8)==="IDAT")chunks.push(png.subarray(offset+8,end));
    offset=end+4;
  }
  const data=inflateSync(Buffer.concat(chunks));
  assert.equal(data.length,(width+1)*height);
  const mask=Buffer.alloc(width*height);
  let foreground=0;
  for(let y=0;y<height;y++) {
    const start=y*(width+1),filter=data[start];
    assert.ok(filter<=4);
    for(let x=0;x<width;x++) {
      const i=y*width+x,left=x?mask[i-1]:0,up=y?mask[i-width]:0,diagonal=x&&y?mask[i-width-1]:0;
      let predicted=0;
      if(filter===1)predicted=left;
      if(filter===2)predicted=up;
      if(filter===3)predicted=Math.floor((left+up)/2);
      if(filter===4) {
        const target=left+up-diagonal;
        const a=Math.abs(target-left),b=Math.abs(target-up),c=Math.abs(target-diagonal);
        predicted=a<=b&&a<=c?left:b<=c?up:diagonal;
      }
      mask[i]=data[start+x+1]+predicted;
      if(mask[i]>=254)foreground++;
    }
  }
  // Count horizontal 5-pixel runs first, then vertical 5-row intersections.
  const strip=Buffer.alloc(mask.length);
  for(let y=0;y<height;y++)for(let x=2;x<width-2;x++) {
    const i=y*width+x;
    if(mask[i-2]>=254&&mask[i-1]>=254&&mask[i]>=254&&mask[i+1]>=254&&mask[i+2]>=254)strip[i]=1;
  }
  let interior=0;
  for(let y=2;y<height-2;y++)for(let x=2;x<width-2;x++) {
    const i=y*width+x;
    if(strip[i-2*width]&&strip[i-width]&&strip[i]&&strip[i+width]&&strip[i+2*width])interior++;
  }
  return {foreground,interior};
}
async function verify(r){
  assert.equal(r.schema,"loadwise-live-carrier-photometry/1");assert.deepEqual(r.inputs,files);
  assert.equal(camera.reference_car.native_rgb_sha256,files.photograph_sha256);assert.equal(camera.reference_car.mask_sha256,files.mask_sha256);
  assert.deepEqual(r.source,camera.original_native_carrier);assert.equal(r.source.tick,528);
  const q=r.calibration;assert.deepEqual(q.film_crop_uv,[0,0,1,1]);assert.equal(q.links,9);assert.deepEqual(q.pixels,[1920,1080]);
  const counts=foregroundCounts(await readFile(join(plates,camera.reference_car.mask_file)));
  assert.equal(counts.foreground,camera.reference_car.mask_pixel_count);
  assert.equal(q.mask_erosion_px,2);assert.equal(q.mask_pixels,counts.interior);
  assert.ok(q.mask_pixels>200000&&q.mask_pixels<counts.foreground);
  assert.ok(Number.isFinite(q.registered_mae_8bit)&&q.registered_mae_8bit>=0);
  assert.ok(Number.isFinite(q.ordinary_pbr_mae_8bit)&&q.ordinary_pbr_mae_8bit<=255);
  assert.ok(q.registered_mae_8bit<q.ordinary_pbr_mae_8bit*.6&&q.registered_mae_8bit<18);
  assert.equal(r.steering.camera,"gate");assert.ok(Math.abs(r.steering.heading_rad)>.12);assert.equal(r.steering.registered,true);
  assert.ok(r.start.frames>10&&r.start.probe&&r.start.depth&&r.phone.probe&&r.phone.depth);
  assert.equal(r.start.camera,"start");assert.equal(r.phone.camera,"start");assert.deepEqual(r.phone.viewport,[390,844]);
  for(const [n,hash] of Object.entries(r.images))assert.equal(sha(await readFile(join(out,n))),hash);
  assert.deepEqual(r.errors,[]);
}
if(python==="--check"){await verify(await json(file));console.log("PASS linked 3D carrier photometry, 1:1 film registration, steering and 390px viewport.");process.exit(0);}
if(!chrome)throw Error("Supply Python and a Chromium binary, or --check.");
await mkdir(out,{recursive:true});
const result={schema:"loadwise-live-carrier-photometry/1",source:camera.original_native_carrier,inputs:files,images:{}};
await withBrowser(python,chrome,async({cdp,evaluate,click,exceptions,logs,info})=>{
  result.browser=info.product;await cdp("Log.enable");
  const size=(width,height,mobile)=>cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile});
  await size(1440,900,false);await cdp("Page.navigate",{url:pathToFileURL(page).href+"?photo=1"});
  await until(()=>evaluate("document.body?.dataset.ready==='yes'"),"factory map");
  // Observe the existing instance. Its draw routine, data and shaders stay unchanged.
  await evaluate("window.originalCamera=createSquareDriveCamera;window.createSquareDriveCamera=a=>{window.registeredArgs=a;window.registeredCamera=originalCamera(a);return registeredCamera;};document.getElementById('takeControl').click()");
  await until(()=>evaluate("window.registeredCamera?.subjectReady&&registeredCamera.probeReady&&registeredCamera.rendered>15"),"measured depth, HDR and visible-surface photometry");
  const status=async()=>evaluate("({frames:registeredCamera.rendered,probe:registeredCamera.probeReady,depth:registeredCamera.depthOcclusion,camera:registeredCamera.cameraId})");
  result.start=await status();
  async function save(name,base64){const b=Buffer.from(base64,"base64");result.images[name]=sha(b);await writeFile(join(out,name),b);}
  const snap=async name=>save(name,(await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data);
  const key=(down,code)=>cdp("Input.dispatchKeyEvent",{type:down?"keyDown":"keyUp",code,key:code==="Space"?" ":code.slice(-1).toLowerCase(),windowsVirtualKeyCode:code==="Space"?32:code.charCodeAt(3)});
  await key(true,"KeyW");await until(()=>evaluate("Number(document.getElementById('pilot').dataset.x)>41.92"),"enter photographic gate view");
  await key(false,"KeyW");await key(true,"Space");await until(()=>evaluate("Number(document.getElementById('pilot').dataset.speed)<.005"),"stop near source gate");await key(false,"Space");
  // The following two diagnostic shutters use the original source poses from the square's native
  // scene, at full film aperture. Driver state is restored immediately afterwards.
  const audit=await evaluate(`(async()=>{
    const p=registeredCamera,a=registeredArgs,g=squarePhoto.bindings.binds.rover,rig=a.rig,T=THREE,gl=a.renderer;
    const load=async src=>{const im=new Image();im.src=src;await im.decode();return im;};
    const [im,mask]=await Promise.all([load(squareDrivePlates.subject.color),load(squareDrivePlates.subject.mask)]);
    const cv=document.createElement("canvas");cv.width=1920;cv.height=1080;
    const ctx=cv.getContext("2d",{willReadFrequently:true});ctx.imageSmoothingQuality="high";
    const pixels=source=>{ctx.drawImage(source,0,0,1920,1080);return ctx.getImageData(0,0,1920,1080).data;};
    const source=pixels(im),m=pixels(mask),saved=rig.children.slice(0,9).map(v=>[v.position.clone(),v.quaternion.clone()]);
    const pos=rig.position.clone(),orientation=rig.quaternion.clone(),oldSize=gl.getSize(new T.Vector2());
    const base=g[0].getWorldPosition(new T.Vector3());
    rig.position.set(base.x,base.y,0);rig.quaternion.identity();
    for(let i=0;i<9;i++){rig.children[i].position.copy(g[i].getWorldPosition(new T.Vector3()).sub(rig.position));rig.children[i].quaternion.copy(g[i].getWorldQuaternion(new T.Quaternion()));}
    gl.setSize(1920,1080,false);p.setSubjectTreatment(true);p.render(base.x,base.y,0,1);
    const enhanced=pixels(gl.domElement),image=gl.domElement.toDataURL("image/jpeg",.94),crop=p.inspection.film_crop_uv.slice();
    p.setSubjectTreatment(false);p.render(base.x,base.y,0,1);const ordinary=pixels(gl.domElement);
    let count=0,enh=0,raw=0;
    for(let y=2;y<1078;y++)for(let x=2;x<1918;x++){
      const k=(y*1920+x)*4;if(m[k]<254)continue;
      let valid=true;for(let j=-2;j<=2&&valid;j++)for(let i=-2;i<=2;i++)if(m[k+4*(j*1920+i)]<254){valid=false;break;}
      if(!valid)continue;count++;
      for(let c=0;c<3;c++){enh+=Math.abs(enhanced[k+c]-source[k+c]);raw+=Math.abs(ordinary[k+c]-source[k+c]);}
    }
    rig.position.copy(pos);rig.quaternion.copy(orientation);saved.forEach((pair,i)=>{rig.children[i].position.copy(pair[0]);rig.children[i].quaternion.copy(pair[1]);});
    gl.setSize(oldSize.x,oldSize.y,false);p.setSubjectTreatment(true);
    return {image,calibration:{pixels:[1920,1080],film_crop_uv:crop,links:g.length,mask_pixels:count,mask_erosion_px:2,
      error_unit:"mean absolute RGB error in 8-bit display values",ordinary_pbr_mae_8bit:raw/(3*count),registered_mae_8bit:enh/(3*count)}};
  })()`);
  result.calibration=audit.calibration;await save("registered.jpg",audit.image.split(",")[1]);
  await key(true,"KeyW");await key(true,"KeyD");await until(()=>evaluate("Math.abs(+document.getElementById('pilot').dataset.heading)>.15"),"real steering input");
  await key(false,"KeyD");await key(false,"KeyW");await key(true,"Space");await until(()=>evaluate("Number(document.getElementById('pilot').dataset.speed)<.005"),"braking");await key(false,"Space");
  result.steering=await evaluate("({camera:registeredCamera.cameraId,registered:registeredCamera.subjectReady,x_m:+pilot.dataset.x,y_m:+pilot.dataset.y,heading_rad:+pilot.dataset.heading})");
  await snap("steered.jpg");await size(390,844,true);await click("resetPilot");
  await until(()=>evaluate("registeredCamera.cameraId==='start'&&window.innerWidth===390"),"emulated portrait framing");
  result.phone={...await status(),viewport:[390,844]};await snap("phone.jpg");
  result.errors=[...exceptions,...logs.filter(l=>l.level==="error").map(l=>l.text)];
});
await verify(result);await writeFile(file,JSON.stringify(result,null,2)+"\n");
console.log("PASS",result.calibration.mask_pixels,"registered pixels, PBR vs native-color MAE",result.calibration.ordinary_pbr_mae_8bit.toFixed(2),result.calibration.registered_mae_8bit.toFixed(2));
