import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import {withBrowser, until} from "./chromium.mjs";

const [python, chrome, receipt] = process.argv.slice(2);
if (!receipt) throw Error("Pass Python, Chrome, and a new JSON receipt filename.");
await withBrowser(python,chrome,async ({origin,cdp,evaluate,click,value,exceptions,info}) => {
  const records = (await (await fetch(origin+"/api/catalog")).json()).records;
  const comparison = records.find(r => r.engine === "udp" && r.scenario === "ordinary" &&
    r.execution === "Windows loopback" && Object.keys(r.members).length === 3);
  assert.ok(comparison, "A complete recorded local LW2 triplet is required.");
  await cdp("Page.navigate",{url:origin+"/?"+new URLSearchParams({record:comparison.id})});
  await until(() => evaluate("Number(document.getElementById('sample')?.max)>0"),"network trace");
  assert.equal(await value("engine"),"udp");
  assert.equal(await evaluate("document.getElementById('comparison').rows.length"),3);
  await evaluate("const s=document.getElementById('route-case');s.value='producer-loss';s.onchange()");
  await click("run-route");
  await until(async () => {
    if (await evaluate("document.getElementById('notice').className === 'error'")) {
      throw Error(await evaluate("document.getElementById('notice').textContent"));
    }
    return await evaluate("document.getElementById('notice').textContent.startsWith('Saved experiment')");
  },"real network producer-loss trial");
  const key = await value("record");
  const r = await (await fetch(origin+"/api/record?"+new URLSearchParams({record:key}))).json();
  assert.equal(r.scenario,"producer-loss"); assert.equal(r.execution,"Windows loopback");
  const row = r.metrics[r.profile][0];
  assert.ok(row.run_id && Number.isFinite(row.expiry_after_kill_ms));
  assert.match(await evaluate("document.getElementById('sample-values').textContent"),/state [0-9]+ \/ command [0-9]+/);
  assert.deepEqual(exceptions,[]);
  const result = {utc:new Date().toISOString(),browser:info.product,comparison:comparison.id,spawned_trial:key,
    run_id:row.run_id,expiry_after_kill_ms:row.expiry_after_kill_ms,checks:row.checks};
  await writeFile(receipt,JSON.stringify(result,null,2)+"\n",{flag:"wx"}); console.log(JSON.stringify(result));
});
