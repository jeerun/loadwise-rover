// Public smoke check. No API credentials, valid inference requests or vehicle commands.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import service from "../operator_ui/static/fleet_dispatch_service.json" with {type:"json"};

const site = "https://loadwiserover.com";
const pages = "https://jeerun.github.io/loadwise-rover/";
const stage = process.argv[2] || "build/loadwise-map/site";
const read = path => readFile(join(stage, path));
const get = (url, options) => fetch(url, {redirect:"manual",signal:AbortSignal.timeout(30000),...options});
const sameBytes = async (url, file) => {
  const response = await get(url);
  assert.equal(response.status, 200, url);
  assert.ok(Buffer.from(await response.arrayBuffer()).equals(await read(file)), file);
};

for (const root of [site + "/",pages]) {
  await sameBytes(root,"index.html");
  await sameBytes(root + "manifest.json","manifest.json");
}
await sameBytes(site + "/submission/","submission/index.html");
for (const origin of ["https://www.loadwiserover.com","http://loadwiserover.com"]) {
  for (const path of ["/?tour=1","/submission/Traffic-Stop.html"]) {
    const response = await get(origin + path);
    assert.equal(response.status,308);
    assert.equal(response.headers.get("Location"),site + path);
  }
}
console.log("PASS map, Pages QR target, both manifests, HTTPS and www deep links");

const {files} = JSON.parse(await read("manifest.json"));
const films = Object.keys(files).filter(path=>path.endsWith(".mp4"));
assert.ok(films.length);
for (const path of films) {
  const movie = await read(path);
  const mid = Math.floor(movie.length / 2);
  for (const [first,last] of [[0,1],[mid,mid + 63],[movie.length - 32,movie.length - 1]]) {
    const response = await get(site + "/" + path,{headers:{Range:`bytes=${first}-${last}`}});
    assert.equal(response.status,206,path);
    assert.equal(response.headers.get("Content-Range"),`bytes ${first}-${last}/${movie.length}`,path);
    assert.equal(Number(response.headers.get("Content-Length")),last - first + 1,path);
    assert.ok(Buffer.from(await response.arrayBuffer()).equals(movie.subarray(first,last + 1)),path);
  }
}
console.log("PASS first, middle and last ranges of",films.length,"films");

const allowed = [site,new URL(pages).origin];
for (const Origin of [...allowed,"https://www.loadwiserover.com","http://loadwiserover.com",site + ".invalid","null"]) {
  const ok = allowed.includes(Origin);
  const response = await get(service.endpoint,{method:"OPTIONS",headers:{
    Origin,"Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"content-type,authorization"
  }});
  assert.equal(response.status,ok ? 204 : 403,Origin);
  assert.equal(response.headers.get("Access-Control-Allow-Origin"),ok ? Origin : null);
  if (ok) {
    const bad = await get(service.endpoint,{method:"POST",headers:{Origin,"Content-Type":"application/json"},body:"{}"});
    assert.equal(bad.status,400);
    assert.equal(bad.headers.get("Access-Control-Allow-Origin"),Origin);
    assert.equal((await bad.json()).ok,false);
  }
}
console.log("PASS dispatch preflight for two map origins, four refusals and two invalid drafts");
