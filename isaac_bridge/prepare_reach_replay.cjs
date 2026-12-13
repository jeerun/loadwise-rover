// Assemble the original offline lighting take from a clean browser export.
// The browser can vary its rasterization of subpixel scuffs on the floor.
// All other input bytes and every pose must match. No input file is writable here.
"use strict";
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const {readFileSync: read, mkdirSync, writeFileSync} = require("node:fs");
const {join} = require("node:path");
const {gzipSync, gunzipSync} = require("node:zlib");
const {createCanvas, loadImage} = require("@napi-rs/canvas");
const film = "results/web-sweep/reach-balance/film";
const factory = "factory.json.gz", track = "track.json.gz";
const sum = bytes => createHash("sha256").update(bytes).digest("hex");
const unpack = data => JSON.parse(gunzipSync(data));
const texture = read(join(film,"aisle.png"));
const archived = read(join(film,track));
const original = unpack(archived);
assert.equal(sum(texture),"9e3e83211b77e07da8574cdb7749658a3dc2aedd8054189a1484010b1b2d75d7");
assert.equal(sum(archived),"d13309597e559748ed80f4a6e84d46d8512f81ac7c9a89d9b15923a5e0059fd6");
assert.equal(original.frames.length,780);

async function pixels(bytes) {
  const image = await loadImage(bytes);
  assert.equal(image.width,3072);
  assert.equal(image.height,320);
  const c = createCanvas(image.width,image.height).getContext("2d");
  c.drawImage(image,0,0);
  return c.getImageData(0,0,image.width,image.height).data;
}

function difference(actual,reference) {
  assert.equal(actual.length,reference.length);
  let channels = 0, peak = 0;
  for (let i=0; i<reference.length; i++) {
    const d = Math.abs(actual[i]-reference[i]);
    if (!d) continue;
    assert.ok(i%4 !== 3 && d === 1,"Unexpected change in lane texture");
    channels++;
    peak = Math.max(d,peak);
  }
  // Report even a one-code-value difference. Use the archived PNG in all cases.
  assert.ok(channels<=100,"Review changes to the procedurally painted floor");
  return {different_rgb_channels:channels,peak_delta:peak};
}

function assemble(scene) {
  assert.equal(scene.exporter,sum(read("isaac_bridge/export_reach_handoff.cjs")));
  assert.equal(scene.materials[141].name,"Aisle / worn epoxy vehicle lane");
  const materials = scene.materials.slice();
  materials[141] = {...materials[141],map:texture.toString("base64")};
  const image = gzipSync(JSON.stringify({...scene,materials}),{level:4});
  assert.equal(sum(image),original.scene,"Nonidentical stage. Check the scene, Node and browser versions.");
  return image;
}

function verifyMotion(motion,blob) {
  assert.equal(motion.scene,sum(blob),"Unpaired fresh inputs");
  const keys = Object.keys(original).sort();
  assert.deepEqual(Object.keys(motion).sort(),keys,"Unexpected motion field");
  for (const key of keys) {
    if (key!=="scene") assert.deepEqual(motion[key],original[key],"Motion differs from the film");
  }
}

async function main() {
  const [src,out,flag] = process.argv.slice(2);
  assert.ok(src && out && (!flag || flag==="--test"),"Use RAW_DIRECTORY NEW_OUTPUT_DIRECTORY [--test]");
  const blob=read(join(src,factory)), timeline=read(join(src,track));
  const camera=unpack(timeline), scene=unpack(blob);
  verifyMotion(camera,blob);
  const png = Buffer.from(scene.materials[141].map,"base64");
  const reference = await pixels(texture), received = await pixels(png);
  const scan = difference(received,reference);
  const image = assemble(scene);
  if (flag) {
    assert.throws(()=>verifyMotion({...camera,scene:original.scene},""),/Unpaired fresh inputs/);
    assert.throws(()=>verifyMotion({...camera,frames:camera.frames.slice(1)},blob),/Motion differs/);
    assert.throws(()=>assemble({...scene,links:[]}),/Nonidentical stage/);
    const test = reference.slice();
    test[0] ^= 2;
    assert.throws(()=>difference(test,reference),/Unexpected change/);
    assert.equal(sum(read(join(src,track))),sum(timeline));
  }
  const provenance = {
    schema:"loadwise-frozen-floor/1", node:process.version,
    scope:"Optical source reconstruction. A new export is checked against the original scene and shutters.",
    preparation:sum(read(__filename)), exporter:scene.exporter, poses:camera.frames.length,
    raw:{scene:sum(blob),track:sum(timeline),png:sum(png)},
    lane:{material:scene.materials[141].name,width:3072,height:320,...scan},
    film:{scene:sum(image),track:sum(archived),png:sum(texture)}
  };
  mkdirSync(out);
  writeFileSync(join(out,factory),image,{flag:"wx"});
  writeFileSync(join(out,track),archived,{flag:"wx"});
  writeFileSync(join(out,"sources.json"),JSON.stringify(provenance,null,2)+"\n",{flag:"wx"});
  console.log("PASS",scan,"unchanged shutters",camera.frames.length,sum(image));
}
main().catch(err=>{console.error(err.message);process.exitCode=1;});
