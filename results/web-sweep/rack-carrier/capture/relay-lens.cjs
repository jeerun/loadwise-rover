// Reconstruct a browser relay pose in the optical stage. No dynamics, no live target.
const {chromium}=require("playwright");
const fs=require("node:fs"),path=require("node:path"),{pathToFileURL}=require("node:url");
const {createHash}=require("node:crypto"),zlib=require("node:zlib"),assert=require("node:assert/strict");
const [out,bundle,box="F-N2-L3-B5"]=process.argv.slice(2);
const write=(name,bytes)=>fs.writeFileSync(path.join(out,name),bytes,{flag:"wx"});
const digest=file=>createHash("sha256").update(fs.readFileSync(file)).digest("hex");
const program=fs.readFileSync("isaac_bridge/export_square_factory_stage.mjs","utf8");
const body=program.slice(program.indexOf("    root.updateWorldMatrix"),program.indexOf("    const pathTest="))
  .replace("if(o.isMesh&&",'if(o.name!=="Tire contact shade"&&o.isMesh&&');
assert.ok(body.includes("Tire contact shade"));
assert.ok(body.length>2350&&body.includes('instances.push(["hall"'));
const html="submission/Fleet-Orders.html";
const files=Object.fromEntries([html,"submission/relay-freight.js","submission/relay-rollers.js","submission/factory-relay.js",
  "results/endurance-review/pallet-rack/truck.js","sim/shipping_west_route.json","sim/factory_square.json",
  "sim/shipping_f_cartons.json","isaac_bridge/export_square_factory_stage.mjs"].map(f=>[f,digest(path.join(f.startsWith("submission/")||f.startsWith("results/")?bundle:".",f))]));
(async()=>{
 fs.mkdirSync(out);
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH});
 try{
 const p=await b.newPage({viewport:{width:1590,height:960}});
 const errors=[];p.on("pageerror",e=>errors.push(e.message));
 await p.addInitScript(()=>{try{sessionStorage.setItem("loadwise.ident.seen","1")}catch{}});
 await p.goto(pathToFileURL(path.resolve(bundle,html)).href+"?relay="+encodeURIComponent(box));
 await p.waitForSelector("#rackRelay[open]");
 await p.evaluate(()=>{
   const m=window.shippingRackMap;window.advanceRelayClock=m.step;m.step=()=>{};
 });
 await p.locator("#rackRelay [data-start]").click();
 await p.waitForFunction(()=>{
   const {world}=window.fleetVehicleCameraScene(),f=world.getObjectByName("F-RT / simulated reach truck");
   let count=0,ok=true;world.traverseVisible(o=>{if(!o.isMesh)return;
     for(const mat of [].concat(o.material))for(const tex of [mat.map,mat.normalMap]){
       if(tex?.image instanceof HTMLImageElement && !tex.image.naturalWidth)ok=false;
     }
   });
   f?.traverseVisible(o=>{if(o.isMesh)count++;});
   return ok&&count>12;
 });
 const meta={schema:"loadwise-browser-relay-optics/1",source_page_sha256:files[html],site_sha256:files["sim/factory_square.json"],
    inputs:files,extractor_sha256:digest(__filename),agent:await p.evaluate(()=>navigator.userAgent),equipment:{}};
 let t=0;
 for (const [id,seconds,phase] of [["pick",73,"extract"],["lower",91.78,"lower"],["handoff",148.20,"release"],["clear",175.66728383620023,"check"],["run",223,"transit"],["west",275,"setdown"]]){
   if(id==="run"){
      await p.evaluate(()=>window.advanceRelayClock(50));
      t=await p.evaluate(()=>window.factoryWorkcells.inspection().direct_delivery.elapsed_s);
      await p.locator("#rackRelay [data-start]").click();
   }
   await p.evaluate(dt=>window.advanceRelayClock(dt),seconds-t);t=seconds;
   await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r()))));
   const state=await p.evaluate(()=>window.factoryWorkcells.inspection().direct_delivery);
   assert.equal(state.phase,phase);assert.equal(state.unit_id,box);assert.ok(Math.abs(state.elapsed_s-seconds)<1e-7);
   assert.equal(errors.length,0,errors.join("\n"));
   console.log(id,state.phase,state.cart.cargo_center_xyz_m,state.cart.vehicle_xy_m,state.cart.mast_m);
   await p.screenshot({path:path.join(out,id+".jpg"),quality:95});
   const data=await p.evaluate("(()=>{const {T,world:root,reg}=window.fleetVehicleCameraScene();"+
     body+"return {geometry,materials,instances};})()");
   assert.ok(data.instances.length>5000);
   const raw=JSON.stringify({...meta,id,expected_phase:phase,relay:state,...data});
   write(id+".json.gz",zlib.gzipSync(raw,{level:3}));
   console.log(id,"geometry",data.geometry.length,"meshes",data.instances.length,"materials",data.materials.length);
 }
 }finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
