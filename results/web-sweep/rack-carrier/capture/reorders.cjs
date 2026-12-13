const assert=require('node:assert/strict'),pw=require("playwright"),fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require("node:url");
const [root,out,engine="chromium",source="rack",widthString="320"]=process.argv.slice(2);
(async()=>{
 const {testClock}=await import(pathToFileURL(path.resolve("operator_ui/fleet_review_clock.mjs")).href);
 const width=Number(widthString), height=width<480?710:835;
 const browser=await pw[engine].launch(engine==='chromium'?{executablePath:process.env.CHROME_PATH}:{});
 fs.mkdirSync(out);
 const p=await browser.newPage({viewport:{width,height},hasTouch:width<480,isMobile:width<480,reducedMotion:"reduce"});
 const select=q=>p.locator('#rackRelay '+q);
 const store=()=>p.evaluate(()=>window.shippingRackMap.rack.snapshot());
 const state=()=>p.evaluate(()=>window.factoryWorkcells.inspection().direct_delivery);
 const api=()=>p.evaluate(()=>window.factoryWorkcells.inspection().west_receipts);
 const info={engine,width,height,root,source,errors:[],jobs:[]};
 p.on("pageerror",e=>info.errors.push(e.message));
 const capture=async k=>p.screenshot({path:path.join(out,k+'.jpg'),quality:94,type:'jpeg'});
 async function advance(t){
    const end=await p.evaluate(t=>window.opticsClock.target+=Math.ceil(1000*t),t);
    await p.waitForFunction(t=>window.opticsClock.stamp>=t,end,{timeout:150000});
 }
 async function phase(phase,limit){
    let s=await state();
    if(s.phase!==phase) await advance((limit-s.elapsed_s)/12+.3);
    s=await state();
    assert.equal(s.phase,phase);
    return s;
 }
 try{
   const first="F-N1-L2-B4", second="F-N2-L1-B3";
   await p.addInitScript(testClock);
   await p.goto(root+"?"+source+"="+first);
   if(source==="rack"){
    await p.waitForSelector("#rackDirect"); await capture("source");await p.locator("#rackDirect").click();
   }
   await p.waitForSelector("#rackRelay[open]");
   const selected=await select('[data-bay]').innerText();
   assert.ok(selected.includes(first));
   const slots=(await store()).slots;
   assert.equal(slots.length,30);
   for(const label of ['N1','N2']){
     await select('[data-rack="'+label+'"]').click();
     for(const row of slots.filter(x=>x.id.startsWith('F-'+label+'-'))){
       const a=select('[data-slot="'+row.id+'"]');
       assert.ok(await a.isVisible()&&await a.isEnabled());
       await a.click();
       assert.ok((await select('[data-bay]').innerText()).includes(row.id));
       assert.equal(parseFloat(await select('[data-net]').innerText()),row.net_mass_kg);
     }
   }
   info.selectable=30;
   for(const id of [first,second]){
     await select('[data-rack="'+id.slice(2,4)+'"]').click();
     await select('[data-slot="'+id+'"]').click();
     await capture(id+'-preview');await select('[data-start]').click();
     const expected=slots.find(s=>s.id===id);
     assert.equal((await state()).unit_id,id);
     const choose=async n=>select("[data-rate]").selectOption(String(n));
     await choose(4);await choose(12);
     assert.equal(await p.locator("#fleetRate").inputValue(),"12");
     if(id===second){
       assert.equal((await state()).phase,'return');await advance(1);assert.equal((await state()).feeder.carrying_id,null);
       await capture("return");
     }
     const a=await phase("check",(await state()).ready_s);
     assert.equal(a.released,false);assert.equal(a.owner,'PT1');assert.equal(a.clear,true);
     await advance(.5);assert.deepEqual(await state(),a);
     await capture(id+"-held");
     await select('[data-start]').click();await advance(2.55);
     const transit=await state();assert.equal(transit.phase,'transit');assert.equal(transit.owner,'PT1');
     await select('[data-lens]').click();await select('[data-pause]').click();
     await advance(.8);assert.deepEqual(await state(),transit);
     await capture(id+"-plan");await select('[data-close]').click();await advance(.4);
     assert.deepEqual(await state(),transit);
     await p.locator("#trackRackRelay").click();await select('[data-pause]').click();
     await advance(.5);assert.ok((await state()).feeder.station_m>transit.feeder.station_m);
     const d=await phase('delivered',transit.delivery_s);
     assert.equal(d.owner,"West receiving");assert.equal(d.unit_id,id);assert.equal(d.net_kg,expected.net_mass_kg);
     await capture(id+"-west");await select('[data-start]').click();assert.equal(await state(),null);
     info.jobs.push({ticket:d.ticket,unit_id:id,net_kg:d.net_kg,gross:d.transport_kg,preparation_s:d.prep_s,delivered_s:d.delivery_s});
     assert.equal((await store()).slots.filter(z=>z.cargo_id).length,30-info.jobs.length);
   }
   assert.deepEqual((await api()).map(j=>j.unit_id),[first,second]);
   assert.deepEqual(info.errors,[]);
   info.pass=true;console.log(JSON.stringify(info));
 }catch(e){console.log(info.errors.slice(0,2));await capture("failure");throw e}
 finally{fs.writeFileSync(path.join(out,'result.json'),JSON.stringify(info,null,2));await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
