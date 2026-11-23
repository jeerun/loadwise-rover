import assert from "node:assert/strict";
import {mkdir, writeFile} from "node:fs/promises";
import path from "node:path";
import {withBrowser, until} from "./chromium.mjs";

const [python,chrome,destination] = process.argv.slice(2);
if (!destination) throw Error("Pass Python, Chrome and a new output directory.");
await mkdir(destination);
await withBrowser(python,chrome,async ({origin,cdp,evaluate,value,exceptions,info}) => {
  await cdp("Emulation.setDeviceMetricsOverride",{width:1280,height:820,deviceScaleFactor:1,mobile:false});
  const sessions = await (await fetch(origin+"/api/target-sessions")).json();
  const library = (await (await fetch(origin+"/api/catalog")).json()).records;
  const passed = sessions.find(s => library.some(r => r.target_proof?.receipt === s.id));
  const observed = passed || sessions.find(s => s.outputs.some(o => o.step === "hello" && o.observations_match));
  assert.ok(observed,"A real native Hello receipt is required to capture this check.");
  const receipt = {utc:new Date().toISOString(), browser:info.product, session:observed.id,
    session_sha256:observed.sha256,session_status:observed.status,screens:[],dock:null,physical:null};
  async function screenshot(name) {
    const png = await cdp("Page.captureScreenshot",{format:"png"});
    await writeFile(path.join(destination,name),Buffer.from(png.data,"base64"),{flag:"wx"});
    receipt.screens.push(name);
  }
  const q = new URLSearchParams({receipt:observed.id,check:"hello"});
  await cdp("Page.navigate",{url:origin+"/target?"+q});
  await until(() => evaluate("document.getElementById('stdout')?.textContent.includes('Hello QNX')"),"real native Hello");
  assert.equal(await value("session"),observed.id);
  await screenshot("hello.png");
  if (passed) {
    await evaluate("const p=document.getElementById('program');p.value='reply_after_receive';p.onchange()");
    assert.match(await evaluate("document.getElementById('stdout').textContent"),/received_before_stall=1/);
    await screenshot("reply-timeout.png");
    const dock = library.find(r => r.target_proof?.receipt === passed.id && r.target_proof.trial === "dock");
    await cdp("Page.navigate",{url:origin+"/?"+new URLSearchParams({record:dock.id})});
    await until(() => evaluate("Number(document.getElementById('sample')?.max)>0"),"real correlated native dock");
    assert.match(await evaluate("document.getElementById('record-type').textContent"),/LW1 \/ QNX 8/);
    assert.match(await evaluate("document.getElementById('case-name').textContent"),/Docking mission/);
    assert.equal(await evaluate("document.getElementById('target-panel').hidden"),false);
    await screenshot("native-dock.png");
    receipt.dock=dock.id;
    const physical = library.find(r => Object.values(r.native_members || {}).some(m => m.receipt === passed.id));
    if (physical) {
      await cdp("Page.navigate",{url:origin+"/?"+new URLSearchParams({record:physical.id})});
      await until(() => evaluate("Number(document.getElementById('sample')?.max)>0"),"real native LW2 route");
      assert.match(await evaluate("document.getElementById('record-type').textContent"),/LW2 \/ QNX 8/);
      await evaluate("document.getElementById('path-view').click()");
      await screenshot("native-gazebo.png");
      receipt.physical=physical.id;
    }
  }
  const control = library.find(r => Object.values(r.members || {}).includes("gazebo_network/external_loopback"));
  await cdp("Page.navigate",{url:origin+"/?"+new URLSearchParams({record:control.id})});
  await until(() => evaluate("Number(document.getElementById('sample')?.max)>0"),"manually attached Windows control");
  assert.match(await evaluate("document.getElementById('record-type').textContent"),/External Windows \/ host-poll/);
  assert.match(await evaluate("document.getElementById('run-route').textContent"),/host policies/);
  assert.deepEqual(exceptions,[]);
  receipt.external_windows_control=control.id;
  await writeFile(path.join(destination,"browser.json"),JSON.stringify(receipt,null,2)+"\n",{flag:"wx"});
  console.log(JSON.stringify(receipt));
});
