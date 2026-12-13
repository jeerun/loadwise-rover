// Open the offline inspector with networking disabled. Compare the displayed
// controller data and applied Three.js objects with the independent archives.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";

const [engine, file, out, size="1440x900", mode="sample"] = process.argv.slice(2);
assert.ok(["chromium","webkit"].includes(engine) && file && out && ["all","sample"].includes(mode));
const [width, height] = size.split("x").map(Number);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const raw = file => readFile(new URL("../results/"+file,import.meta.url));
const cart = "F-N2-L3-B5";
const archive = JSON.parse(await raw("web-sweep/reach-balance/reactions.json"));
const input = sha(await readFile(file));
const selections = mode === "all" ? archive.trials : archive.trials.filter(
  r => [cart,"F-N1-L1-B1","F-N1-L2-B2","F-N2-L3-B1"].includes(r.slot));
assert.equal(selections.length, mode==="all" ? 30 : 4);
const receipt = {schema:"loadwise-inspector-check/1", html_sha256:input, engine, width, height, mode,
  scope:"Offline replay of recorded QNX rack picks. Desktop browser and emulated layouts.",
  samples:[], images:{}, external:[], errors:[]};
await mkdir(out);
const runner = createRequire(import.meta.url)("playwright")[engine];
const browser = await runner.launch(engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
const desktop = width>960;
// Windows WebKit rejects file:/// navigation in offline mode. Block remote
// schemes before loading and switch its network context off after local load.
const page = await browser.newPage({viewport:{width,height},offline:engine==="chromium",hasTouch:!desktop});
await page.route(/^https?:/i,route=>route.abort("internetdisconnected"));
receipt.version = browser.version();
page.setDefaultTimeout(11000);
const by = selector => page.locator(selector);
const click = selector => desktop ? by(selector).click() : by(selector).tap();
const read = () => page.evaluate(()=>{
  const value = id => document.getElementById(id).textContent;
  const fields = ["address","number","phase","height","speed","clock","raw","drive","lift","torque","minimum",
    "rear","front","fl","fr","rl","rr","explain","play","problem"];
  return {screen:Object.fromEntries(fields.map(k=>[k,value(k)])), snap:window.reachForceInspection()};
});
async function ready(slot) {
  await page.waitForFunction(slot=>window.reachForceInspection?.()?.slot===slot ||
    !document.getElementById("problem").hidden, slot);
  const {snap,screen} = await read();
  assert.equal(screen.problem,"");
  assert.equal(screen.address,slot);
  assert.equal(snap.current.slot,slot);
  assert.deepEqual(await page.evaluate(()=>[...document.querySelectorAll("button,header,body,aside,dialog[open]")]
    .filter(e=>e.offsetWidth && e.scrollWidth>e.clientWidth+1).map(e=>[e.id || e.tagName,e.scrollWidth,e.clientWidth])),[]);
}
async function picture(name) {
  const bytes = await page.screenshot({type:"jpeg", quality:91, fullPage:true});
  assert.ok(bytes.length>16000);
  await writeFile(join(out,name+".jpg"), bytes);
  receipt.images[name]=sha(bytes);
}
async function select(slot) {
  await click("#choose");
  assert.equal(await by("#stock button").count(),30);
  await click('[data-slot="'+slot+'"]');
  await ready(slot);
}
async function reference(item) {
  const dir = "endurance-v2/shipping-pallet-matrix/"+item.slot+"/";
  async function record(name,signature) {
    const bytes = await raw(dir+name);
    assert.equal(sha(bytes), signature, name);
    return JSON.parse(name.endsWith("gz")?gunzipSync(bytes):bytes);
  }
  const trial = await record("trial.json",item.trial_sha256);
  const doc = name => record(name,trial.files[name]);
  const track = await doc("poses.json.gz"), wire = await doc("wire.json.gz");
  const native = await doc("native.json");
  assert.equal(native.run_id,track.run_id);
  assert.equal(item.run,track.run_id);
  assert.equal(native.status,"complete");
  return {track,wire,item};
}

async function match(ref,phase,min=false) {
  const {snap:s,screen:u} = await read();
  const {track,wire,item} = ref;
  assert.equal(u.problem,"");
  assert.equal(s.run,item.run);
  assert.equal(s.slot,item.slot);
  const frame = track.frames[s.seq-1], reply = wire[s.seq-1];
  assert.equal(s.seq,frame.seq);
  assert.equal(u.raw,reply.command);
  assert.equal(u.number,"#"+s.seq);
  assert.equal(u.phase,phase);
  const cmd = reply.command.split(" "), obs = reply.request.split(" ");
  assert.deepEqual(cmd.slice(0,5), ["LWPM1","C",s.run,String(s.seq),phase]);
  assert.equal(u.clock,frame.time_s.toFixed(2)+" s");
  assert.equal(u.height, Number(obs[11]).toFixed(3)+" m");
  const fmt=(v,d=2)=> (Math.abs(v)<.5*10**-d?0:v).toFixed(d);
  assert.equal(u.speed,fmt(+obs[9],3)+" m/s");
  assert.equal(u.drive,fmt(+cmd[7])+" N");
  assert.equal(u.lift,fmt(+cmd[8])+" N");
  assert.equal(u.torque,fmt(+cmd[7]*.08/4)+" N·m");
  assert.equal(s.force[0],s.seq*20_000_000);
  const [,fl,fr,rl,rr]=s.force;
  for(const [name,val] of Object.entries({fl,fr,rl,rr,rear:rl+rr,front:fl+fr})){
    assert.ok(Number.isFinite(val));
    assert.equal(u[name],fmt(val)+" N");
  }
  assert.equal(Object.keys(s.current.links).length,13);
  for(const [model,links] of Object.entries(track.link_order)){
    links.forEach((name,k)=>{
      const applied = s.current.links[model+"/"+name];
      const target = frame.poses[model][k];
      assert.equal(applied.length,7);
      assert.ok(applied.every((v,j)=>Math.abs(v-target[j])<1e-10),model+"/"+name);
    });
  }
  if(min){
    const mark = item.phases[phase];
    assert.equal(s.marker.ns,mark.min_rear_time_ns);
    assert.equal(s.marker.n,mark.min_rear_n);
    assert.equal(u.minimum,fmt(s.marker.n)+" N");
    assert.equal(s.seq,Math.floor(s.marker.ns/20_000_000));
    assert.ok(Math.abs(s.interval[1]-s.interval[0]-.6)<1e-8);
    assert.ok(u.explain.includes((s.marker.ns/1e9).toFixed(2)+" s"));
    if(s.marker.ns%20_000_000){
      assert.match(u.explain,/Between poses/);
      assert.notEqual(s.force[0],s.marker.ns);
    }else{
      assert.ok(Math.abs(rl+rr-s.marker.n)<.000001);
    }
  }
  receipt.samples.push({slot:s.slot,run:s.run,seq:s.seq,phase,force_n:s.force.slice(1),
    solver_ns:s.force[0],marker_ns:min?s.marker.ns:null,links:13,reply:u.raw});
}

try {
  page.on("pageerror",e=>receipt.errors.push(e.stack || e.message));
  page.on("request",req=>{if (!/^(file:|blob:|data:)/.test(req.url()))receipt.external.push(req.url());});
  await page.goto(pathToFileURL(file).href);
  await page.context().setOffline(true);
  await ready(cart);
  const ref = await reference(archive.trials.find(r=>r.slot===cart));
  await match(ref,"RETRACT");
  const initial = (await read()).snap;
  await picture("pickup");
  await click("#choose");
  await picture("bays");
  await page.keyboard.press("Escape");
  await click("#play");
  await page.waitForFunction(i=>window.reachForceInspection()?.playing &&
    window.reachForceInspection().seq<i,initial.seq);
  await click("#play");
  const stopped=(await read()).snap;
  assert.equal(stopped.playing,false);
  await page.waitForTimeout(160);
  assert.deepEqual((await read()).snap,stopped);
  await click("#next");
  assert.equal((await read()).snap.seq,stopped.seq+1);
  await click("#back");
  assert.equal((await read()).snap.seq,stopped.seq);
  await by("#rate").selectOption(".1");
  await click('[data-id="RETRACT"]');
  await click("#low");
  await match(ref,"RETRACT",true);
  const graph = () => by("#plot").evaluate(canvas=>canvas.toDataURL());
  const atMinimum = await graph();
  await click("#next");
  await match(ref,"RETRACT");
  assert.notEqual(sha(await graph()),sha(atMinimum));
  await by("#seek").press("ArrowLeft");
  await match(ref,"RETRACT",true);
  assert.equal(sha(await graph()),sha(atMinimum),"Cursor left a trail after returning to a pose");
  receipt.clean_cursor = true;
  await click("#wheels");
  assert.notDeepEqual((await read()).snap.current.camera,initial.current.camera);
  await click("#packet summary");
  await picture("minimum");
  await click("#packet summary");
  await click("#home");
  await click("#side");
  const rotated=(await read()).snap.current.camera;
  await click("#in");
  assert.notDeepEqual((await read()).snap.current.camera,rotated);
  await click("#out");
  await click("#read");
  assert.ok((await by("#details").textContent()).includes(ref.item.contacts_sha256));
  await click("#source");
  assert.equal((await read()).snap.current.sourceShapes,true);
  await click("#home");
  assert.equal((await read()).snap.current.sourceShapes,false);
  await match(ref,"RETRACT",true);
  for (const item of selections) {
    const source=await reference(item);
    await select(item.slot);
    await match(source,"RETRACT");
    for (const phase of ["RETRACT","TRAVEL_HEIGHT","CARRY"]) {
      await click('[data-id="'+phase+'"]');
      await click("#low");
      await match(source,phase,true);
    }
    await click('[data-id="WITHDRAW"]');
    await by("#seek").press("End");
    await match(source,"WITHDRAW");
    assert.equal((await read()).screen.play,"Replay");
    if (item.slot === "F-N1-L1-B1") {
      await click('[data-id="LIFT"]');
      await match(source,"LIFT");
      assert.match((await read()).screen.explain,/Incomplete readings at 13.063 s/);
    }
  }
  // Modify only this tab's in-memory copy. A wrong archive must not play.
  await page.evaluate(()=>{
    const el=document.getElementById("case-F-N1-L1-B3");
    el.textContent=(el.textContent[0]==="A"?"B":"A")+el.textContent.slice(1);
  });
  await click("#choose");
  await click('[data-slot="F-N1-L1-B3"]');
  await by("#problem").waitFor({state:"visible"});
  assert.match((await read()).screen.problem,/Digest mismatch/);
  assert.equal((await read()).snap,null);
  assert.equal(await page.evaluate(()=>document.getElementById("app").inert),true);
  receipt.corrupt_rejected=true;
  assert.deepEqual(receipt.external,[]);
  assert.deepEqual(receipt.errors,[]);
  receipt.pass=true;
  await writeFile(join(out,"check.json"),JSON.stringify(receipt,null,2)+"\n");
  console.log("PASS",engine,size,selections.length,"bays",receipt.samples.length,"poses and commands, offline");
} finally { await browser.close(); }
