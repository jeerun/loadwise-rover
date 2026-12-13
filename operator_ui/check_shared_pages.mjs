// Open each transported application in Chrome and observe the actual HTML handed to the parser.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createReadStream} from "node:fs";
import {readFile, stat, writeFile} from "node:fs/promises";
import {createServer} from "node:http";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {gunzipSync, gzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";

const args = process.argv.slice(2);
if (args[0] === "--port") {
  const root = path.resolve(args[2]);
  const mime = {".html":"text/html; charset=utf-8", ".json":"application/json", ".js":"text/javascript",
    ".webp":"image/webp", ".jpg":"image/jpeg", ".png":"image/png", ".mp4":"video/mp4"};
  const server = createServer(async (req, res) => {
    try {
      const relative = decodeURIComponent(new URL(req.url, "http://localhost").pathname).slice(1);
      const file = path.resolve(root, relative);
      if (!file.startsWith(root + path.sep) || !(await stat(file)).isFile()) throw Error();
      res.writeHead(200, {"Content-Type":mime[path.extname(file)] || "application/octet-stream", "Cache-Control":"no-store"});
      const stream = createReadStream(file);
      res.on("close", () => stream.destroy());
      stream.pipe(res);
    } catch { res.writeHead(404).end(); }
  });
  server.listen(0, "127.0.0.1", () => console.log("http://127.0.0.1:" + server.address().port));
} else {
  const [chrome, canonicalDir, stage, receipt, publicRoot] = args;
  assert.ok(receipt, "Usage: node operator_ui/check_shared_pages.mjs CHROME UNWRAPPED_STAGE COMPACT_STAGE RECEIPT [HTTPS_ROOT]");
  if (publicRoot) assert.equal(new URL(publicRoot).protocol, "https:");
  const names = {
    "Factory-Square":"typeof squareInspection === 'function'",
    "Mixed-Floor-3D":"typeof floorInspection === 'function'",
    "Shipping-F":"typeof shippingDoorInspection === 'function'",
    "Freight-Loading":"!!document.querySelector('#scrub[type=range]') && !!document.querySelector('#record')",
    "Ground-Freight":"typeof groundFreightInspection === 'function'",
    "Shipping-Forklift":"!!document.querySelector('#desk[data-index]')",
    "Shipping-Turn-Evidence":"document.querySelector('#plot .axisTitle')?.textContent==='Inside pair (N)'"
  };
  const result = {schema:"loadwise-shared-page-browser/1", captured_utc:new Date().toISOString(),
    source:publicRoot ? new URL(publicRoot).href.replace(/\/$/,"") : "local HTTP", pages:{}};
  await withBrowser(process.execPath, chrome, async ({origin, cdp, evaluate, info, onEvent, exceptions}) => {
    result.browser = info.product;
    await cdp("Network.enable");
    await cdp("Network.setCacheDisabled", {cacheDisabled:true});
    await cdp("Page.addScriptToEvaluateOnNewDocument", {source:`
      const write = Document.prototype.write;
      Document.prototype.write = function (...parts) {
        const source = parts.join("");
        if (source.length > 300000) {
          const bytes = new TextEncoder().encode(source);
          window.__logicalSize = bytes.length;
          window.__logicalSha = crypto.subtle.digest("SHA-256", bytes).then(hash =>
            Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, "0")).join(""));
        }
        return write.apply(this, parts);
      };
    `});
    for (const [name, ready] of Object.entries(names)) {
      const file = "submission/" + name + ".html";
      const original = await readFile(path.join(canonicalDir,file));
      const expected = createHash("sha256").update(original).digest("hex");
      const suffix = name === "Factory-Square" ? "?check=transport#drive" : "?check=transport";
      const url = (publicRoot ? result.source : origin) + "/" + file + suffix;
      await cdp("Page.navigate", {url});
      const permitted = publicRoot ? [url,url.replace(".html?", "?")] : [url];
      await until(() => evaluate(JSON.stringify(permitted) + ".includes(location.href) && !!window.__logicalSha"), name + " parser", publicRoot ? 90000 : 30000);
      assert.equal(await evaluate("window.__logicalSha"), expected, name + " full HTML checksum");
      assert.equal(await evaluate("window.__logicalSize"), original.length);
      await until(() => evaluate(ready), name + " initialization", 30000);
      assert.equal(await evaluate("document.documentElement.hasAttribute('data-offline-sha256')"), false);
      result.pages[file] = {bytes:original.length, sha256:expected, title:await evaluate("document.title"),
        navigation:await evaluate("location.pathname + location.search + location.hash")};
      if (name === "Factory-Square") {
        await until(() => evaluate("location.hash === '#drive' && document.getElementById('pilot')?.open"), "drive shortcut");
        result.pages[file].opened_drive = true;
      }
      console.log(name, original.length, expected);
    }
    if (publicRoot) {
      const manifest = await evaluate(`(async () => {
        const response = await fetch("../manifest.json", {cache:"no-store"});
        if (!response.ok) throw Error("Public release manifest unavailable");
        const bytes = await response.arrayBuffer();
        const data = JSON.parse(new TextDecoder().decode(bytes));
        const digest = await crypto.subtle.digest("SHA-256", bytes);
        return {schema:data.schema, sha256:Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join(""),
          logical:data.shared_page_application_sha256};
      })()`);
      assert.deepEqual(manifest.logical, Object.fromEntries(Object.entries(result.pages).map(([file,p]) => [file,p.sha256])));
      const staged = await readFile(path.join(stage,"manifest.json"));
      assert.equal(manifest.sha256, createHash("sha256").update(staged).digest("hex"), "Published stage identity");
      result.public_manifest = {schema:manifest.schema, sha256:manifest.sha256, verified_applications:Object.keys(result.pages).length};
    }
    // Supply the right length with one changed literal byte. A checksum mismatch must stop execution.
    const file = "submission/Shipping-Forklift.html";
    const wrapper = (await readFile(path.join(stage, file))).toString();
    const payload = wrapper.match(/(?:data-src=|read\()"(page-data\/[0-9a-f]{64}\.bin)"/)[1];
    const member = await readFile(path.join(stage,"submission",payload));
    assert.equal(payload, "page-data/"+createHash("sha256").update(member).digest("hex")+".bin");
    const broken = gunzipSync(member);
    broken[0] ^= 1;
    const body = gzipSync(broken).toString("base64");
    const unsubscribe = onEvent("Fetch.requestPaused", ({requestId}) => {
      cdp("Fetch.fulfillRequest", {requestId, responseCode:200, body}).catch(error => console.error(error));
    });
    await cdp("Fetch.enable", {patterns:[{urlPattern:"*/" + payload}]});
    await cdp("Page.navigate", {url:origin + "/" + file + "?corrupt=1"});
    await until(() => evaluate("document.querySelector('#loading')?.textContent.includes('could not open')"), "integrity rejection", 30000);
    assert.equal(await evaluate("!!window.__logicalSha || !!document.querySelector('#desk[data-index]')"), false);
    result.same_length_corruption_rejected = true;
    result.corruption_fixture = "local HTTP, one changed decompressed byte";
    await cdp("Fetch.disable");
    unsubscribe();
    assert.deepEqual(exceptions, []);
  }, [path.resolve(stage)], fileURLToPath(import.meta.url));
  await writeFile(receipt, JSON.stringify(result, null, 2) + "\n");
}
