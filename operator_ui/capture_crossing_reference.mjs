// Reproduce the console's reference photograph from the original measured stop.
import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,output] = process.argv.slice(2);
if (!output) throw Error("Pass Python, Chrome and an output PNG path.");
await withBrowser(python,chrome,async({cdp,evaluate})=>{
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:800,deviceScaleFactor:2,mobile:false});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve("submission/Aisle-Crossing.html")).href});
  await until(()=>evaluate("Boolean(window.crossingReplay)"),"crossing replay");
  await evaluate("crossingReplay.ready");
  const state = await evaluate("crossingReplay.select('yield');crossingReplay.camera('crossing');crossingReplay.jump('stop')");
  assert.equal(state.time_s,10.94);
  assert.equal(state.run_id,"cross-c91090d5364a3158");
  await evaluate(`{const canvas=document.querySelector('#scene');
    canvas.style.width='440px';canvas.style.height='174px';
    } new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))`);
  const data=await evaluate("document.querySelector('#scene').toDataURL('image/png').split(',')[1]");
  await writeFile(output,Buffer.from(data,"base64"));
});
