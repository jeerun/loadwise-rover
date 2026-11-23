// Exercise the installed Gazebo search fixture through the same controls as an operator.
import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import {withBrowser, until} from "./chromium.mjs";

const [python, chromium, destination] = process.argv.slice(2);
if (!destination) throw Error("Pass Python, Chromium, and a new JSON receipt filename.");
await withBrowser(python, chromium, async ({origin, cdp, evaluate, click, value, exceptions, info}) => {
  await cdp("Page.navigate",{url:origin+"/rollover"});
  const ready = () => evaluate("!!document.getElementById('rows')?.rows.length && !document.getElementById('search').disabled");
  await until(ready,"physical search controls",10000);
  async function run(action) {
    await click(action);
    await until(async () => {
      const error = await evaluate("document.getElementById('notice').className === 'error'");
      if (error) throw Error(await evaluate("document.getElementById('notice').textContent"));
      return await ready() && await evaluate("document.getElementById('notice').textContent.startsWith('Saved experiment')");
    }, action);
    return value("record");
  }
  const search = await run("search");
  assert.equal(await evaluate("document.getElementById('rows').rows.length"),12);
  assert.equal(await evaluate("document.getElementById('steps').children.length"),6);
  const replay = await run("replay");
  assert.equal(await evaluate("document.getElementById('rows').rows.length"),1);
  const read = async key => (await fetch(origin+"/api/rollover?"+new URLSearchParams({record:key}))).json();
  const original = await read(search), again = await read(replay);
  const retained = original.records.filter(r => r.phase === "reduce" && r.failed).at(-1);
  assert.equal(again.records[0].speed_mps,retained.speed_mps);
  assert.ok(again.records[0].failed);
  const archive = await fetch(origin+"/api/export_rollover?"+new URLSearchParams({record:search}));
  assert.equal(archive.status,200);
  const bytes = Buffer.from(await archive.arrayBuffer());
  assert.ok(bytes.includes(Buffer.from("reduced_case.json")) && bytes.includes(Buffer.from("evaluation.json")));
  assert.deepEqual(exceptions,[]);
  const report = {utc:new Date().toISOString(),browser:info.product,search,replay,grid:6,reductions:6,
    retained_speed_mps:retained.speed_mps,replay_first_failure_s:again.records[0].first_failure_s,
    capture_sha256_equal:retained.trace_sha256===again.records[0].trace_sha256,export_zip_bytes:bytes.length};
  await writeFile(destination, JSON.stringify(report,null,2)+"\n", {flag:"wx"});
  console.log(JSON.stringify(report,null,2));
});
