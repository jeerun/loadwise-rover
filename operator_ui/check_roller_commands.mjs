// Check the finished offline page against the original QNX request/reply journals.
import assert from "node:assert/strict";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";

const [python, chromium, output] = process.argv.slice(2);
if (!python || !chromium) throw Error("Usage: node operator_ui/check_roller_commands.mjs <python> <chromium> [capture-dir]");
const archive = resolve("results/endurance-v2/freight-berth/roller-zones");
const native = JSON.parse(await readFile(join(archive, "native.json")));
const page = pathToFileURL(resolve("submission/Roller-Commands.html")).href;
const cases = Object.values(native.cases);
const readWire = async record => gunzipSync(await readFile(join(archive,record.journal))).toString().trim().split("\n").map(line=>JSON.parse(line));

await withBrowser(python,chromium,async ({cdp,evaluate,click,exceptions})=>{
  await cdp("Emulation.setDeviceMetricsOverride",{width:1440,height:900,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:page});
  await until(()=>evaluate("document.querySelector('#reply')?.textContent.startsWith('LWZONE1')"),"offline evidence");
  async function pair(){
    return evaluate("['request','reply'].map(id=>document.getElementById(id).textContent)");
  }
  const screen=async name=>{
    if (!output) return;
    await mkdir(output,{recursive:true});
    const {data}=await cdp("Page.captureScreenshot",{format:"png",captureBeyondViewport:false});
    await writeFile(join(output,name),Buffer.from(data,"base64"));
  };
  await screen("roller-commands-desktop.png");
  for(const [n,record] of cases.entries()){
    const wire=await readWire(record);
    await evaluate("document.getElementById('case').value="+n+";document.getElementById('case').dispatchEvent(new Event('change'))");
    assert.equal(await evaluate("document.getElementById('journal').textContent"),record.sha256);
    for(const bay of [3,2,1]){
      await evaluate("document.querySelector('#moves button[data-bay=\""+bay+"\"]').click()");
      const actual=await pair(),expected=wire.find(([q,a])=>+q.split(" ")[2]===bay&&a.split(" ")[2]==="SECURED");
      assert.deepEqual(actual,expected);assert.equal(await evaluate("document.getElementById('measured').textContent"),"0.000 m/s");
      assert.match(await evaluate("document.getElementById('locks').textContent"),new RegExp("^"+(4-bay)+" / 3"));
    }
    for(const reason of Object.keys((JSON.parse(await readFile(join(archive,"audit.json"))))[Object.keys(native.cases)[n]].refusals)){
      await evaluate("document.getElementById('fault').value="+JSON.stringify(reason));await click("showFault");
      assert.deepEqual(await pair(),wire.find(([,a])=>a.split(" ")[2]===reason));
    }
    await evaluate("{const s=document.getElementById('scrub');s.value=200;s.dispatchEvent(new Event('input'));}");
    assert.deepEqual(await pair(),wire[199]);
    await click("play");
    await until(()=>evaluate("Number(document.getElementById('scrub').value)>200"),"playback advancement");
    await click("play");
  }
  await cdp("Emulation.setDeviceMetricsOverride",{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await evaluate("document.getElementById('case').dispatchEvent(new Event('change'));document.activeElement.blur()");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth"));
  await screen("roller-commands-phone-layout.png");
  await click("home");
  await until(()=>evaluate("location.pathname.endsWith('/Fleet-Orders.html') && new URLSearchParams(location.search).get('workcell')==='receiving' && !!document.querySelector('.freight-intro')"),"return to west receiving controls");
  assert.deepEqual(exceptions,[]);
});
console.log("Both manifests, six secured outcomes, fourteen fault selections, play, seek and 390px layout passed.");
