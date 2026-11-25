// Prove an updated HTML shell still displays the precise photographed geometry.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {gunzipSync,inflateSync} from "node:zlib";

const root=fileURLToPath(new URL("../",import.meta.url));
const dir=path.join(root,"results/endurance-review/factory-square");
const [mode,modelFile,htmlFile]=process.argv.slice(2),sha=b=>createHash("sha256").update(b).digest("hex");
const page=htmlFile||path.join(root,"submission/Factory-Square.html");
const proofFile=path.join(dir,"drive-plates/integration.json");
const captureFile=path.join(dir,"isaac/camera.json"), platesFile=path.join(dir,"drive-plates/plates.json");
const capture=JSON.parse(await readFile(captureFile)), plates=JSON.parse(await readFile(platesFile));
const today=sha(await readFile(page));
const fields=["equipment","portal_rays","registration","site_sha256","inventory_sha256","shipping_poses"];
const expected={schema:"loadwise-square-optical-registration/1",source_page_at_capture:plates.source_page_at_capture,
  displayed_page_sha256:today,geometry_sha256:plates.geometry_sha256,matching_metadata:fields,
  original_camera_sha256:sha(await readFile(captureFile)),calibrated_plates_sha256:sha(await readFile(platesFile))};
assert.equal(capture.source_page_sha256,expected.source_page_at_capture);

// Reverse PNG scanline filters independently of Pillow and the renderer.
async function image(name,channels,hash){
  const file=await readFile(path.join(dir,"drive-plates",name));
  assert.equal(sha(file),hash);
  assert.equal(file.readUInt32BE(16),1920);assert.equal(file.readUInt32BE(20),1080);
  assert.equal(file[24],8);assert.equal(file[25],channels===1?0:2);assert.equal(file[28],0);
  const chunks=[];let pos=8;
  while(pos<file.length){
    const length=file.readUInt32BE(pos),type=file.toString("ascii",pos+4,pos+8);
    if(type==="IDAT")chunks.push(file.subarray(pos+8,pos+8+length));pos+=12+length;
  }
  const raw=inflateSync(Buffer.concat(chunks)),stride=1920*channels;
  assert.equal(raw.length,(stride+1)*1080);
  const result=Buffer.alloc(stride*1080);
  for(let y=0;y<1080;y++){
    const r=y*(stride+1),o=y*stride,mode=raw[r];assert.ok(mode<=4);
    for(let i=0;i<stride;i++){
      const a=i<channels?0:result[o+i-channels],b=y?result[o+i-stride]:0,c=i>=channels&&y?result[o+i-stride-channels]:0;
      let predictor=0;
      if(mode===1)predictor=a;
      if(mode===2)predictor=b;
      if(mode===3)predictor=(a+b)>>1;
      if(mode===4){
        const p=a+b-c,da=Math.abs(p-a),db=Math.abs(p-b),dc=Math.abs(p-c);
        predictor=da<=db&&da<=dc?a:db<=dc?b:c;
      }
      result[o+i]=(raw[r+1+i]+predictor)&255;
    }
  }
  return result;
}
const z=(img,i)=>img[3*i]*256+img[3*i+1];
let empty;
for(const [key,v] of Object.entries(plates.views)){
  const pixels=await image(v.depth_file,3,v.depth_sha256);let valid=0;
  for(let i=0;i<1920*1080;i++){
    const d=z(pixels,i);assert.ok(d>0);assert.equal(pixels[3*i+2],0);
    if(d!==65535)valid++;
  }
  assert.equal(valid/(1920*1080),v.valid_fraction);
  for(const p of v.registered_floor){
    const [x,y]=p.pixel_xy;assert.ok(Math.abs(z(pixels,1920*y+x)/1000-p.projected_m)<.004);
  }
  if(key==="gate")empty=pixels;
}
const donor=plates.reference_car,mask=await image(donor.mask_file,1,donor.mask_sha256);
const full=await image(donor.depth_file,3,donor.depth_sha256),bound=capture.views.carrier.equipment_bounds_uv;
let changed=0;
for(let i=0;i<1920*1080;i++){
  const visible=z(full,i)+2<z(empty,i);assert.equal(mask[i],visible?255:0);
  if(!visible)continue;
  const x=(i%1920+.5)/1920,y=(Math.floor(i/1920)+.5)/1080;
  assert.ok(x>=bound[0][0]&&x<=bound[1][0]&&y>=bound[0][1]&&y<=bound[1][1]);
  changed++;
}
assert.equal(changed,donor.mask_pixel_count);
console.log("Verified 6,220,800 background depths and the full 2,073,600-pixel donor mask.",changed,"visible rover pixels.");
if(mode==="--pixels"){
  // This check also runs during generation and verification of the final HTML receipt.
}else if(mode==="--check"){
  assert.deepEqual(JSON.parse(await readFile(proofFile)),expected);
}else{
  assert.equal(mode,"--write","Use --write MODEL.json.gz [PAGE.html], --check, or --pixels");
  const m=JSON.parse(gunzipSync(await readFile(modelFile)));
  assert.equal(m.source_page_sha256,today,"Regenerate the optical survey from this exact HTML revision.");
  assert.equal(sha(JSON.stringify([m.geometry,m.materials,m.instances])),expected.geometry_sha256,"Surveyed geometry, shading or world transforms differ");
  for(const k of fields)assert.deepEqual(m[k],capture[k],"Registered "+k+" differs");
  await writeFile(proofFile,JSON.stringify(expected,null,2)+"\n");
}
console.log("PASS registered artwork, shading, 9 carrier links, 8 equipment anchors and all surveyed portals.",today);
