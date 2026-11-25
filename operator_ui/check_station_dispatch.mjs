// Compare the exported receiving desk with its raw QNX and Gazebo journals.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,browser,html="submission/index.html",out="build/station-dispatch-browser"]=process.argv.slice(2);
if (!browser) throw Error("Pass a Python executable and an installed Chromium browser.");
const sha = value => createHash("sha256").update(value).digest("hex");
const htmlBytes = await readFile(html);
const embedded = htmlBytes.toString().match(/id="recordData">([^<]+)<\/script>/);
assert.ok(embedded,"Missing offline experiment records");
const data = JSON.parse(gunzipSync(Buffer.from(embedded[1],"base64")));
const root = fileURLToPath(new URL("../",import.meta.url));
const proof = {schema:"loadwise-station-dispatch-browser/1",html_sha256:sha(htmlBytes),viewports:{},screenshots:{}};
await mkdir(out,{recursive:true});

const journals = new Map();
for (const r of data.handoffs) {
  const folder = path.resolve(root,r.source);
  const raw = await readFile(path.join(folder,"receipt.json"));
  const receipt = JSON.parse(raw);
  assert.equal(receipt.execution,"LIVE QNX");
  assert.equal(receipt.run_id,r.run_id);
  assert.equal(receipt.arrival_run_id,r.arrival);
  assert.equal(sha(raw),r.receipt_sha256);
  const packetBytes = await readFile(path.join(folder,"exchange.ndjson.gz"));
  assert.equal(sha(packetBytes),receipt.exchange_sha256);
  const packets = gunzipSync(packetBytes).toString().trim().split("\n").map(JSON.parse);
  const poses = JSON.parse(gunzipSync(await readFile(path.join(folder,"poses.json.gz"))));
  assert.equal(poses.frames.length,r.samples.length);
  journals.set(r.key,{receipt,packets,poses});
}
assert.equal(journals.size,5);

await withBrowser(python,browser,async ({cdp,evaluate,click,info,exceptions}) => {
  proof.browser = info.product;
  const select = (id,v) => evaluate(`{const e=document.getElementById(${JSON.stringify(id)});e.value=${JSON.stringify(v)}; e.dispatchEvent(new Event("change"));}`);
  const choose = area => evaluate(`document.querySelector('[data-handoff-dest="${area}"]').click()`);
  const scrub = t => evaluate(`{const el=document.getElementById("handoffTime");el.value=${t};el.dispatchEvent(new Event("input"));}`);
  async function screenshot(name) {
    const shot = await cdp("Page.captureScreenshot",{format:"jpeg",quality:87});
    const image = Buffer.from(shot.data,"base64");
    assert.ok(image.length>12000,"Missing station camera image");
    await writeFile(path.join(out,name+".jpg"),image);
    proof.screenshots[name]=sha(image);
  }
  async function checkBeltSample(key) {
    const {receipt,packets,poses}=journals.get(key);
    const first=packets.find(packet=>{
      const c=packet.reply.split(" ");
      return key==="conveyor" ? c[6]==="CONVEY" && c[9]==="OUTFEED_DRIVE" && c[10]==="1" && Number(c[11])>0
        : ["SHELF_OCCUPIED","OUTFEED_OCCUPIED"].includes(c[9]) && c[7]==="0" && c[10]==="0" && Number(c[8])===0 && Number(c[11])===0;
    });
    assert.ok(first,"No matching native belt decision in "+key);
    const qnx=first.reply.split(" "),frame=poses.frames[first.seq-1];
    await until(()=>evaluate("document.getElementById('handoffMap').dataset.run==="+JSON.stringify(receipt.run_id)+
      " && document.getElementById('handoffMap').dataset.seq==="+JSON.stringify(String(first.seq))),"recorded belt pose");
    const reading=await evaluate(`({
      info:JSON.parse(document.querySelector("#handoffProof").textContent),
      time:document.querySelector("#handoffTime").valueAsNumber,
      condition:document.querySelector("#handoffCondition").value,
      paused:document.querySelector("#stationMovie").paused&&document.querySelector("#shelftransfer").dataset.playing==="false",
      terminal:document.querySelector("#receiverTicket").disabled===false,
      shown:!document.querySelector("#beltDecision").hidden
    })`);
    assert.ok(reading.shown && reading.paused && !reading.terminal,"Decision must be inspectable while the recording is paused");
    assert.equal(reading.condition,key==="conveyor"?"clear":"fault");
    assert.equal(reading.info.run_id,receipt.run_id);
    assert.equal(reading.info.source_seq,first.seq);
    assert.equal(reading.info.native_decision,qnx[9]);
    assert.equal(reading.info.belt_command_mps,Number(qnx[11]));
    assert.equal(reading.info.pusher_command_mps,Number(qnx[8]));
    assert.equal(reading.time,frame.time_s);
    assert.equal(reading.info.simulation_time_s,frame.time_s);
    return {run:receipt.run_id,seq:first.seq,simulation_s:frame.time_s,native_reply:first.reply};
  }
  for (const [size,width,height] of [["desktop",1440,900],["phone",390,844]]) {
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href+"#shelftransfer"});
    await until(()=>evaluate("document.body?.dataset.ready==='true'"),"factory page decoded");
    await evaluate('document.getElementById("shelftransfer").scrollIntoView()');
    const seen = {};
    const beltSelections = {};
    for (const [key,type] of [["low","shelf"],["raised","shelf"],["misaligned","shelf"],["conveyor","conveyor"],["occupied","conveyor"]]) {
      await choose(type);
      await select("handoffCondition",["misaligned","occupied"].includes(key)?"fault":"clear");
      if (["low","raised"].includes(key)) await select("handoffLevel",key==="low"?"low":"high");
      const rec = data.handoffs.find(r=>r.key===key);
      const {receipt,packets,poses} = journals.get(key);
      assert.equal(await evaluate('document.getElementById("handoffCase").value'),key);
      assert.equal(await evaluate('document.getElementById("beltDecision").hidden'),type!=="conveyor");
      assert.equal(await evaluate('document.getElementById("handoffLevel").disabled'),!["low","raised"].includes(key));
      assert.equal(await evaluate(`document.querySelector('[data-handoff-dest="${type}"]').getAttribute("aria-pressed")`),"true");
      const sample = rec.samples.find(s=>s[1]===(key==="conveyor"?"CONVEY":rec.complete?"TRANSFER":"WAIT"));
      await scrub(sample[0]);
      await until(()=>evaluate(`document.getElementById("handoffMap").dataset.run===${JSON.stringify(rec.run_id)} && document.getElementById("handoffMap").dataset.seq==="${sample[8]}"`),"station vehicle and free case in WebGL");
      const state = await evaluate(`({
        info:JSON.parse(document.getElementById("handoffProof").textContent),
        pusher:document.getElementById("handoffTarget").textContent,belt:document.getElementById("beltTarget").textContent,
        contact:document.getElementById("handoffContact").textContent,feedback:document.getElementById("handoffNext").textContent,
        join:document.getElementById("shelftransfer").dataset.received,
        canvas:[document.getElementById("handoffMap").width,document.getElementById("handoffMap").height]
      })`);
      const seq = state.info.source_seq, qnx = packets[seq-1].reply.split(" ");
      assert.equal(state.info.mode,"RECORDED REPLAY");
      assert.equal(state.info.run_id,receipt.run_id);
      assert.equal(state.info.arrival_run_id,qnx[5]);
      assert.equal(state.info.native_decision,qnx[9]);
      assert.equal(state.pusher,Number(qnx[8]).toFixed(2)+" m/s");
      assert.equal(state.belt,Number(qnx[11]).toFixed(2)+" m/s");
      assert.equal(state.contact,sample[5]?"Contact measured":"No contact");
      assert.equal(state.join,"false");
      assert.ok(state.canvas[0]>175 && state.canvas[1]>175);
      assert.equal(poses.frames[seq-1].seq,seq);
      const carton = poses.frames[seq-1].poses[9];
      assert.ok(carton.every((v,j)=>Math.abs(v-rec.poses[seq-1][1][9][j])<6e-8));
      if (key==="conveyor") {
        await select("handoffCamera","case");
        assert.equal(await evaluate('document.getElementById("handoffMap").dataset.camera'),"case");
        await screenshot(size+"-conveyor-case");
      }
      const camera = key==="raised"?"overhead":"station";
      await select("handoffCamera",camera);
      if (key==="raised" || key==="occupied") await screenshot(size+"-"+key);
      await scrub(rec.samples.at(-1)[0]);
      assert.equal(await evaluate('document.getElementById("shelftransfer").dataset.received'),String(rec.complete));
      const result = await evaluate('document.getElementById("handoffNext").textContent');
      assert.match(result,rec.complete ? (type==="conveyor"?/pickup/i:/stored/i) : /inhibited/i);
      const last = JSON.parse(await evaluate('document.getElementById("handoffProof").textContent'));
      assert.equal(last.source_seq,packets.length);
      seen[key]={station:rec.station,run:receipt.run_id,source_arrival:receipt.arrival_run_id,probed_seq:seq,
        final_seq:last.source_seq,terminal_feedback:result};
      if(type==="conveyor"){
        await click("beltDecision");
        beltSelections[key]=await checkBeltSample(key);
      }
    }
    await select("handoffCase","raised");
    await click("handoffPlay");
    await until(()=>evaluate('Number(document.getElementById("shelftransfer").dataset.seq)>2'),"moving 3-D recording");
    await click("handoffPlay");
    assert.equal(await evaluate('document.getElementById("shelftransfer").dataset.playing'),"false");
    for (const [cell,deck,want] of [["cell-a","high","raised"],["cell-b","low","conveyor"]]) {
      await evaluate(`document.querySelector('[data-station="${cell}"]').click()`);
      await select("deck",deck);
      await click("handoffLink");
      assert.equal(await evaluate('document.getElementById("handoffCase").value'),want);
      assert.equal(await evaluate('document.getElementById("shelftransfer").dataset.station'),cell);
    }
    assert.equal(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'),true,"horizontal overflow");
    assert.equal(await evaluate('!document.getElementById("handoffMap").dataset.error'),true);
    assert.equal(await evaluate('window.factoryHandoffSelect("invalid-archive-key")'),false);
    // Cross-document-style open, then return using the working link from the control room.
    const base=pathToFileURL(path.resolve(html)).href;
    await cdp("Page.navigate",{url:"about:blank"});
    await cdp("Page.navigate",{url:base+"#conveyor"});
    await until(()=>evaluate("document.body?.dataset.ready==='true' && document.activeElement?.id==='beltDecision'"),"direct conveyor link");
    assert.deepEqual(await checkBeltSample("conveyor"),beltSelections.conveyor);
    await evaluate('location.hash="control-room"');
    await until(()=>evaluate('Boolean(document.querySelector(\'dialog[open] a[href="#conveyor"]\'))'),"control-room conveyor link");
    await evaluate('document.querySelector(\'dialog[open] a[href="#conveyor"]\').click()');
    await until(()=>evaluate('location.hash==="#conveyor" && !document.querySelector("dialog[open]") && document.activeElement?.id==="beltDecision"'),"conveyor destination focus");
    assert.deepEqual(await checkBeltSample("conveyor"),beltSelections.conveyor);
    proof.viewports[size]={width,height,trials:seen,belt_decisions:beltSelections};
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(out,"receipt.json"),JSON.stringify(proof,null,2)+"\n");
console.log("PASS 5 station recordings on desktop and phone, QNX permits, case poses, selectors, cameras, playback and terminal ownership.");
