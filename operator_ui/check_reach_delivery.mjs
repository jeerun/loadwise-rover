// Compare the delivery rendered from the full local source with a served
// judge build. This is a controlled-clock test. check_rack_carrier_running
// covers the ordinary wall clock without time inputs.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {createRequire} from "node:module";
import {readFile, writeFile} from "node:fs/promises";
import {gunzipSync} from "node:zlib";

const [url, out, engine="chromium", size="1440x900", verified] = process.argv.slice(2);
assert.ok(url?.endsWith("/") && out && ["webkit","chromium"].includes(engine));
const [width,height] = size.split("x").map(Number);
assert.ok(width>=320 && height>=480);
const digest = data => createHash("sha256").update(data).digest("hex");
const folder = "results/web-sweep/reach-balance/";
const source = await readFile(folder+"delivery/delivery.json.gz");
const receipt = JSON.parse(await readFile(verified ?? folder+"production.json","utf8"));
assert.equal(receipt.schema,"loadwise-pages-verification/1");
assert.equal(receipt.status,"PASS");
assert.deepEqual(receipt.mismatches,[]);
assert.equal(receipt.served_manifest_sha256,receipt.staged_manifest_sha256);
assert.match(receipt.served_manifest_sha256,/^[a-f0-9]{64}$/);
if(["localhost","127.0.0.1"].includes(new URL(url).hostname))
  assert.ok(receipt.url.startsWith("loopback/"));
else assert.equal(receipt.url,url);
const {id,frames,gate} = JSON.parse(gunzipSync(source));
assert.equal(frames.length,2107);
const pw = createRequire(import.meta.url)("playwright");
const browser = await pw[engine].launch(engine==="chromium"?{executablePath:process.env.CHROME_PATH}:{});
const page = await browser.newPage({viewport:{width,height},hasTouch:width<800,reducedMotion:"reduce"});
const errors = [];
page.on("pageerror",e=>errors.push(e.message));
page.on("request",r=>{if(!["GET","HEAD"].includes(r.method()))errors.push(r.method());});
const visit = new URL("?relay="+id,url).href;
async function manifest(){
  const res=await page.request.get(new URL("manifest.json",url).href);
  assert.ok(res.ok());
  assert.equal(digest(await res.body()),receipt.served_manifest_sha256);
}
try{
  await manifest();
  await page.goto(visit);
  await page.waitForSelector("#rackRelay[open]");
  await page.evaluate(()=>{
    const map=window.shippingRackMap;window.applyInterval=map.step;map.step=()=>{};
  });
  const go=page.locator("#rackRelay [data-start]");
  const press=()=>width<800?go.tap():go.click();
  await press();
  await page.waitForFunction(()=>{
    const {world}=window.fleetVehicleCameraScene();
    return world.getObjectByName("F-RT/fork")?.children.length && world.getObjectByName("PT1 / ground feeder")?.visible;
  });
  await page.evaluate(id=>{
    const {world,T}=window.fleetVehicleCameraScene();
    const state=()=>window.factoryWorkcells.inspection().direct_delivery;
    const pt=world.getObjectByName("PT1 / ground feeder");
    const group=world.getObjectByName("Shipping F / working inventory");
    const selected=group.userData.inspection.byCargo.get(id);
    const board=pt.parent.children.filter(o=>o.isGroup && o.visible &&
      o.position.distanceTo(new T.Vector3(...state().board_xyz_m))<1e-7);
    if(board.length!==1)throw Error("Missing shipping board");
    const crane={pt,forkPT:pt.getObjectByName("Through-pocket forks"),freightBoard:board[0]};
    pt.children.filter(o=>o.name==="Roller carrier arm").forEach((arm,i)=>crane["strut"+i]=arm);
    const stats={shutters:0,rigid_links:0,affine_links:0,peak_world_error:0,peak_instance_error:0,
      commands:[],first_gate_time:null,delivery_time:null};
    function delta(a,b){
      if(a.length!==b.length)throw Error("Shape mismatch");
      const d=Math.max(...a.map((n,i)=>Math.abs(n-b[i])));
      if(!(d<1e-8))throw Error("Transform differs by "+d+" at "+state().elapsed_s);
      return d;
    }
    window.inspectBatch=async (expected,held)=>{
      for(const f of expected){
        window.applyInterval(held?10:Math.max(0,f.clock-state().elapsed_s));
        await new Promise(r=>requestAnimationFrame(r));
        world.updateWorldMatrix(true,true);
        const s=state();
        if(s.unit_id!==id || Math.abs(s.elapsed_s-f.clock)>1e-8 || s.phase!==f.phase ||
           s.owner!==f.owner || s.seated!==f.seated || s.clear!==f.clear || s.released!==f.released ||
           s.cart.on_forks!==f.cart.on_forks || s.feeder.carrying_id!==f.feeder.carrying_id)
          throw Error("Custody or time mismatch at "+f.clock);
        if(held && (s.released || s.phase!=="check" || s.feeder.station_m || s.feeder.speed_m_s))
          throw Error("Moved during release hold");
        if(s.phase==="check")stats.first_gate_time??=s.elapsed_s;
        if(s.phase==="delivered")stats.delivery_time=s.elapsed_s;
        if(stats.commands.at(-1)?.phase!==s.phase)
          stats.commands.push({clock:s.elapsed_s,phase:s.phase,owner:s.owner});
        delta([s.feeder.station_m,s.feeder.speed_m_s,s.cart.mast_m],
              [f.feeder.station_m,f.feeder.speed_m_s,f.cart.mast_m]);
        for(const [k,v] of Object.entries(f.anchors)){
          if(!crane[k]?.visible)throw Error("Missing link "+k);
          stats.peak_world_error=Math.max(stats.peak_world_error,delta(crane[k].matrixWorld.elements,v));
          if(!held)stats.affine_links++;
        }
        for(const [k,q] of Object.entries(f.poses)){
          const want=new T.Matrix4().makeRotationFromQuaternion(new T.Quaternion().fromArray(q,3)).setPosition(...q.slice(0,3));
          if(k==="package"){
            const h=selected.item.center_xyz_m;
            const ref=want.clone().multiply(new T.Matrix4().makeTranslation(-h[0],-h[1],-h[2]));
            for(const part of selected.parts){
              const m=new T.Matrix4();
              part.mesh.getMatrixAt(part.instance,m);
              const actual=part.mesh.matrixWorld.clone().multiply(m);
              const target=ref.clone().multiply(part.global);
              const diff=Math.max(...actual.elements.map((v,i)=>Math.abs(v-target.elements[i])));
              if(!(diff<1e-5))throw Error("Carton instance differs at "+f.clock);
              stats.peak_instance_error=Math.max(stats.peak_instance_error,diff);
            }
          }else{
            const actual=world.getObjectByName("F-RT/"+k);
            if(!actual?.visible)throw Error("Missing link "+k);
            stats.peak_world_error=Math.max(stats.peak_world_error,delta(actual.matrixWorld.elements,want.elements));
          }
          if(!held)stats.rigid_links++;
        }
        if(!held)stats.shutters++;
      }
      return stats;
    };
  },id);
  async function verify(a,b){
    let data;
    for(let i=a;i<b;i+=32){
      data=await page.evaluate(rows=>window.inspectBatch(rows,false),frames.slice(i,Math.min(b,i+32)));
      if(i%320===0)console.log(data.shutters,data.commands.at(-1));
    }
    return data;
  }
  await verify(0,gate+1);
  const held=await page.evaluate(row=>window.inspectBatch([row],true), frames[gate]);
  assert.equal(held.first_gate_time,frames[gate].clock);
  await press();
  const stats=await verify(gate+1,frames.length);
  assert.equal(stats.shutters,frames.length);
  assert.equal(stats.rigid_links,frames.length*12);
  assert.equal(stats.affine_links,frames.length*7);
  assert.equal(stats.delivery_time,frames.at(-1).clock);
  await manifest();
  assert.deepEqual(errors,[]);
  const report={schema:"loadwise-pt1-orbit-visit/1",url:visit,source:digest(source),
    scope:"Controlled browser clock. World draw transforms. No solver or live controller.",
    manifest:receipt.served_manifest_sha256,engine,width,height,version:browser.version(),
    held_sim_s:10,...stats,errors};
  await writeFile(out,JSON.stringify(report,null,2)+"\n",{flag:"wx"});
  console.log("PASS",size,engine,stats.shutters,stats.rigid_links,stats.affine_links,
              stats.peak_world_error,stats.peak_instance_error);
}finally{await browser.close();}
