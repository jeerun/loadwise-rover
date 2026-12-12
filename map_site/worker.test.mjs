import assert from "node:assert/strict";
import {test} from "node:test";
import worker from "./worker.mjs";

const site = "https://loadwiserover.com";
async function serve(path, init) {
  let asset;
  const result = await worker.fetch(new Request(site + path, init), {
    ASSETS: {fetch(request) {
      asset = request;
      return new Response(null);
    }}
  });
  return asset || result;
}

test("preserves the verified root, simulation paths and tour parameters", async () => {
  for (const path of ["/", "/submission/"]) {
    assert.equal((await serve(path + "?tour=1")).url, site + path + "index.html?tour=1");
  }
  for (const path of ["/index.html?pickup=offset", "/submission/Traffic-Stop.html", "/results/a.gz", "/missing.bin"]) {
    assert.equal((await serve(path)).url, site + path);
  }
  assert.equal((await serve("/", {method:"HEAD"})).method, "HEAD");
  assert.equal((await serve("/run.mp4", {headers:{Range:"bytes=10-49"}})).headers.get("Range"), "bytes=10-49");
});

test("canonical HTTPS redirects retain deep links and cannot change destination", async () => {
  for (const host of ["http://loadwiserover.com", "http://www.loadwiserover.com", "https://www.loadwiserover.com"]) {
    for (const path of ["/?pickup=offset", "/submission/Traffic-Stop.html", "//elsewhere.invalid/"]) {
      const result = await worker.fetch(new Request(host + path));
      assert.equal(result.status, 308);
      assert.equal(result.headers.get("Location"), site + path);
    }
  }
  assert.equal((await worker.fetch(new Request("https://elsewhere.invalid/"))).status, 404);
  assert.equal((await serve("/interpret", {method:"POST"})).status, 405);
});

test("HTML remains byte identical and opts out of automatic rewriting", async () => {
  const html = "<html><body>Map</body></html>";
  const response = await worker.fetch(new Request(site), {ASSETS:{fetch:()=>new Response(html, {
    headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"public, max-age=0"}
  })}});
  assert.equal(response.headers.get("Cache-Control"), "public, max-age=0, no-transform");
  assert.equal(await response.text(), html);
});

test("a streamed film without Content-Length gets its length from this release", async () => {
  const response = await worker.fetch(new Request(site + "/movie.mp4", {headers:{Range:"bytes=-2"}}), {
    ASSETS:{fetch:request => request === site + "/manifest.json" ?
      Response.json({files:{"movie.mp4":{bytes:6}}}) :
      new Response("sample", {headers:{"Content-Type":"video/mp4"}})}
  });
  assert.equal(response.status,206);
  assert.equal(response.headers.get("Content-Range"),"bytes 4-5/6");
  assert.equal(await response.text(),"le");
});

test("MP4 ranges include both ends, support seeks across chunks and reject out-of-file offsets", async () => {
  const video = (Range, extra={}) => worker.fetch(new Request(site + "/movie.mp4", {headers:{Range,...extra}}), {
    ASSETS:{fetch:()=>new Response(new ReadableStream({
      start(stream) {
        for (const chunk of ["012","3456","789"]) stream.enqueue(new TextEncoder().encode(chunk));
        stream.close();
      }
    }), {headers:{"Content-Type":"video/mp4","Content-Length":"10",ETag:'"film"'}})}
  });
  for (const [range, data, span] of [["0-1","01","0-1"],["2-7","234567","2-7"],
      ["6-","6789","6-9"],["-3","789","7-9"],["7-20","789","7-9"]]) {
    const response = await video("bytes=" + range);
    assert.equal(response.status,206);
    assert.equal(response.headers.get("Content-Range"),"bytes " + span + "/10");
    assert.equal(Number(response.headers.get("Content-Length")),data.length);
    assert.equal(await response.text(),data);
  }
  assert.equal((await video("bytes=10-")).status,416);
  assert.equal((await video("bytes=-0")).status,416);
  assert.equal((await video("bytes=1-3,6-8")).status,200);
  assert.equal((await video("bytes=0-1",{"If-Range":'"older"'})).status,200);
});
