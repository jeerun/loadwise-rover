// Launch two fresh Gazebo worlds from the same local web API the simulation desk uses.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {writeFile,mkdir} from "node:fs/promises";
import path from "node:path";
import {withBrowser,until} from "./chromium.mjs";

const [python,chrome,directory]=process.argv.slice(2);
if(!directory) throw Error("Pass Python, Chrome and an evidence directory.");
await mkdir(directory,{recursive:true});
await withBrowser(python,chrome,async({origin,cdp,evaluate,exceptions,info})=>{
  const {token,gazebo_ready}=await (await fetch(origin+"/api/catalog")).json();
  assert.equal(gazebo_ready,true);
  const reply=await fetch(origin+"/api/run",{method:"POST",headers:{"X-Console-Token":token,"Content-Type":"application/json"},body:JSON.stringify({action:"chicane_pair"})});
  const pair=await reply.json();assert.equal(reply.status,200,pair.error);
  const response=await fetch(origin+pair.replay_url);
  assert.equal(response.status,200);const html=await response.text();
  await cdp("Page.navigate",{url:origin+pair.replay_url});
  await until(()=>evaluate("document.readyState==='complete' && document.querySelector('canvas, svg')!==null"),"fresh Gazebo pair page");
  const result=await fetch(origin+pair.download_url);assert.equal(result.status,200);
  const zip=Buffer.from(await result.arrayBuffer());assert.equal(zip.subarray(0,2).toString(),"PK");
  const report={schema:"loadwise-factory-pair-check/1",utc:new Date().toISOString(),record:pair.record,
    browser:info.product,title:await evaluate("document.title"),html_sha256:createHash("sha256").update(html).digest("hex"),
    zip_sha256:createHash("sha256").update(zip).digest("hex"),zip_bytes:zip.length};
  assert.deepEqual(exceptions,[]);await writeFile(path.join(directory,"local-launch.json"),JSON.stringify(report,null,2)+"\n");
  console.log(JSON.stringify(report));
});