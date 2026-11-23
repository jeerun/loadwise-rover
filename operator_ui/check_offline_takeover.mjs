// Exercise the exact HTML delivered to judges with all HTTP(S) traffic disabled.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {withBrowser, until} from "./chromium.mjs";

const [python,chrome,document,receiptFile]=process.argv.slice(2);
if(!receiptFile)throw Error("Pass Python, Chromium, the offline HTML and a new receipt filename.");
const hash=data=>createHash("sha256").update(data).digest("hex");
const html=await readFile(document);
const pair=await readFile("results/takeover/pair.json");
await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions})=>{
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs",{urls:["http://*","https://*"]});
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:780,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(document)).href+"?paused=1"});
  await until(()=>evaluate("Boolean(window.takeoverReplay)"),"offline module startup",10000);
  await evaluate("window.takeoverReplay.ready.then(()=>true)");
  const start=await evaluate("window.takeoverReplay.state()");
  assert.equal(start.revealed,false);
  assert.equal(await evaluate("location.protocol"),"file:");
  await evaluate("document.querySelector('[data-pick=earlier]').click(); document.querySelector('#reveal').click(); window.takeoverReplay.pause(); true");
  const terminal=await evaluate("window.takeoverReplay.seek(window.takeoverReplay.state().max_s);window.takeoverReplay.state()");
  assert.equal(terminal.revealed,true);
  assert.equal(terminal.early.outcome,"docked");
  assert.equal(terminal.late.outcome,"rollover");
  assert.ok(terminal.late.time_s<terminal.early.time_s);
  await evaluate("window.takeoverReplay.compare('middle').then(()=>true)");
  const centre=await evaluate("window.takeoverReplay.seek(window.takeoverReplay.state().max_s);window.takeoverReplay.state().right");
  assert.equal(centre.outcome,"line_crossing");
  const loaded=await evaluate("performance.getEntriesByType('resource').map(x=>x.name).filter(x=>/^https?:/.test(x))");
  assert.deepEqual(loaded,[]);
  assert.ok(await evaluate("document.querySelector('#take-download').href.startsWith('blob:')"));
  assert.deepEqual(exceptions,[]);
  const receipt={schema:"loadwise-offline-judge-replay/1",browser:info.product,
    html_sha256:hash(html),bytes:html.length,pair_sha256:hash(pair),http_requests:loaded.length,
    transport:"local file; HTTP and HTTPS blocked",prediction_reveal:true,
    synchronized_end_s:terminal.time_s, early_end_s:terminal.early.time_s,late_end_s:terminal.late.time_s,
    early_outcome:terminal.early.outcome,middle_outcome:centre.outcome,late_outcome:terminal.late.outcome};
  await writeFile(receiptFile,JSON.stringify(receipt,null,2)+"\n",{flag:"wx"});
  console.log(JSON.stringify(receipt));
});
