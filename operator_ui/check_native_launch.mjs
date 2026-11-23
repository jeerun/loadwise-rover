// The target owner runs one real mission through the same browser controls as an operator.
import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import path from "node:path";
import {withBrowser, until} from "./chromium.mjs";

const [python,chrome,config,receipt,profile="raised_centered",policy="adaptive"] = process.argv.slice(2);
if (!receipt) throw Error("Pass Python, Chrome, owner config, new report path, then optional profile and policy.");
await withBrowser(python,chrome,async ({origin,cdp,evaluate,click,value,info,exceptions}) => {
  await cdp("Page.navigate",{url:origin});
  await until(() => evaluate("Number(document.getElementById('sample')?.max)>0"),"console ready");
  for (const [id,next] of [["engine","udp"],["profile",profile],["native-policy",policy]]) {
    await evaluate(`(async()=>{const el=document.getElementById(${JSON.stringify(id)});el.value=${JSON.stringify(next)};
      if (el.onchange) await el.onchange()})()`);
  }
  assert.equal(await evaluate("document.getElementById('native-owner').hidden"),false);
  await click("run-native");
  await until(async () => {
    if (await evaluate("document.getElementById('notice').className === 'error'")) {
      throw Error(await evaluate("document.getElementById('notice').textContent"));
    }
    return evaluate("document.getElementById('notice').textContent.startsWith('Saved experiment')");
  },"guest mission",135000);
  const key = await value("record"), row = await (await fetch(origin+"/api/record?"+new URLSearchParams({record:key}))).json();
  assert.equal(row.profile,profile); assert.deepEqual(Object.keys(row.members),[policy]);
  const native = row.native_members[policy];
  assert.equal(native.system,"QNX");
  assert.match(await evaluate("document.getElementById('record-type').textContent"),/LW2 \/ QNX/);
  assert.equal(await value("policy"),policy); assert.deepEqual(exceptions,[]);
  const result = {utc:new Date().toISOString(),browser:info.product,record:key,member:row.members[policy],
    profile,policy,run_id:native.run_id,proof:native.receipt,positive_target_samples:native.joined,
    trace_samples:Number(await evaluate("document.getElementById('sample').max"))+1,
    completed:row.metrics[profile][0].completed};
  await writeFile(receipt,JSON.stringify(result,null,2)+"\n",{flag:"wx"}); console.log(JSON.stringify(result));
},["--native-config",path.resolve(config)]);
