import assert from "node:assert/strict";
import {mkdir, writeFile} from "node:fs/promises";
import path from "node:path";
import {withBrowser, until} from "./chromium.mjs";

const [python, chrome, out] = process.argv.slice(2);
if (!out) throw Error("Pass Python, Chrome, and a new receipt directory.");
await mkdir(out);
await withBrowser(python,chrome,async ({origin,cdp,evaluate,click,info,exceptions}) => {
  const size = (width,height) => cdp("Emulation.setDeviceMetricsOverride",{width,height,mobile:false,deviceScaleFactor:1});
  const shot = async name => {
    const {data} = await cdp("Page.captureScreenshot",{format:"png"});
    await writeFile(path.join(out,name),Buffer.from(data,"base64"),{flag:"wx"});
  };
  const read = () => evaluate("takeoverReplay.state()");
  const open = async url => {
    await cdp("Page.navigate",{url:origin+url});
    await until(() => evaluate("!!window.takeoverReplay?.state().ready"),"verified takeover recordings",16000);
  };
  await size(1280,720);
  await cdp("Page.navigate",{url:origin});
  await until(() => evaluate("!!document.querySelector('nav a[href=\"/takeover\"]')"),"mission navigation");
  await evaluate("document.querySelector('nav a[href=\"/takeover\"]').click()");
  await until(() => evaluate("!!window.takeoverReplay?.state().ready"),"native pair load",16000);
  const initial = await read();
  assert.equal(initial.revealed,false);assert.equal(initial.source,"qnx-lockstep");
  assert.deepEqual(initial.early.base_pose,initial.late.base_pose);
  assert.ok(initial.before_s < initial.early.switch_s);
  assert.equal(initial.time_s,initial.before_s);
  assert.ok(await evaluate("document.getElementById('tested-sweep').hidden"));
  const hashes = await evaluate(`(async () => {
    const digest = async path => {
      const bytes = await (await fetch(path)).arrayBuffer();
      return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)), x=>x.toString(16).padStart(2,'0')).join('');
    };
    return [await digest('/api/takeover-pair'),await digest('/api/takeover-sensitivity')];
  })()`);
  assert.equal(hashes[0],initial.pair_sha256);
  assert.equal(hashes[1],await evaluate("document.getElementById('sensitivity-file').title.split(' ')[1]"));
  await evaluate("document.querySelector('[data-pick=earlier]').click()");
  await click("reveal");
  await until(() => evaluate("takeoverReplay.state().time_s > takeoverReplay.state().late.switch_s"),"synchronized playing");
  await evaluate("takeoverReplay.pause()");
  assert.equal(await evaluate("document.getElementById('answer-label').textContent"),"Prediction matched");
  await click("take-reset");assert.equal((await read()).time_s,initial.before_s);
  await open("/takeover?present=1&paused=1");
  await shot("before.png");
  await evaluate("takeoverReplay.reveal(true)");
  const roll = await evaluate("takeoverReplay.seek(takeoverReplay.state().late.end_s)");
  assert.ok(roll.late.roll_deg>=60);assert.equal(roll.early.time_s,roll.late.time_s);
  assert.deepEqual(roll.tested.map(row=>row.outcome),["docked","line_crossing","rollover"]);
  assert.ok(roll.tested.every(row=>row.producer==="native"));
  await shot("rollover.png");
  await evaluate("document.querySelectorAll('#tested-strip button')[1].click()");
  await until(()=>evaluate("takeoverReplay.state().comparing==='middle'"),"real intervening pose");
  const middle = await evaluate("takeoverReplay.seek(takeoverReplay.state().middle.end_s)");
  assert.equal(middle.right.outcome,"line_crossing");assert.ok(middle.right.speed_mps > .1);
  assert.ok(await evaluate("document.getElementById('sweep-selected').textContent.includes('0.458 mm')"));
  assert.ok(await evaluate("document.getElementById('sensitivity-text').textContent.includes('rolled')"));
  assert.ok(await evaluate("document.getElementById('sensitivity-note').getBoundingClientRect().bottom <= innerHeight"));
  await shot("middle.png");
  await evaluate("takeoverReplay.compare('late')");
  const final = await evaluate("takeoverReplay.seek(100)");
  assert.ok(final.late.held);assert.equal(final.late.time_s,roll.late.end_s);
  assert.equal(final.early.outcome,"docked");assert.equal(final.early.time_s,final.max_s);
  await size(390,844);await open("/takeover?reveal=1");
  await evaluate("takeoverReplay.seek(3.34)");
  assert.ok(await evaluate("document.documentElement.scrollWidth<=innerWidth+1"));
  await shot("mobile.png");
  assert.deepEqual(exceptions,[]);
  const result = {utc:new Date().toISOString(),browser:info.product,pair_sha256:hashes[0],sensitivity_sha256:hashes[1],
    checks:["normal mission link","matched pre-switch pose","prediction and reveal","synchronized playback",
      "hash-verified raw downloads","three classified switch ticks","load actual middle poses","terminal hold",
      "1 ms sensitivity visible in presentation","mobile width"],
    tested:roll.tested,early_end_s:final.early.end_s,late_end_s:roll.late.end_s,middle_end_s:middle.right.end_s};
  await writeFile(path.join(out,"browser.json"),JSON.stringify(result,null,2)+"\n",{flag:"wx"});
  console.log("PASS native paired replay, prediction, three measured switches, held final poses, 1 ms sensitivity and 390 px viewport.");
});
