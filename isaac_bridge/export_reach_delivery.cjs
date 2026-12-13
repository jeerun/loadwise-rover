// Follow one registered stock ID until PT1 has backed away at West.
// The handoff take retains the floor and inventory. Rebind only the PT1
// meshes that were stationary there. Sample all transforms from the app.
const fs=require("node:fs"), path=require("node:path"), assert=require("node:assert/strict");
const {chromium}=require("playwright");
const {createHash}=require("node:crypto");
const {gunzipSync,gzipSync}=require("node:zlib");
const {pathToFileURL}=require("node:url");
const [bundle,take,out]=process.argv.slice(2);
const sha=file=>createHash("sha256").update(fs.readFileSync(file)).digest("hex");
const load=name=>JSON.parse(gunzipSync(fs.readFileSync(path.join(take,name+".json.gz"))));
const ticketFile="results/web-sweep/reach-balance/local/delivery.json";
const ticket=JSON.parse(fs.readFileSync(ticketFile,"utf8"));
const master=load("factory"),transfer=load("track");
assert.equal(transfer.scene,sha(path.join(take,"factory.json.gz")));
assert.equal(transfer.item,ticket.unit_id);
assert.equal(transfer.frames.length,780);
for(const [file,digest] of Object.entries(master.inputs)){
  assert.equal(sha(/^(submission|results)\//.test(file)?path.join(bundle,file):file),digest,file);
}
// Keep the label triangle partition and mesh selection identical to the
// original shoot. Fail if the pinned exporter or its draw loop changes.
const lens="isaac_bridge/export_reach_handoff.cjs";
assert.equal(sha(lens),master.exporter);
const script=fs.readFileSync(lens,"utf8");
const attach=script.slice(script.indexOf("function attach(){"),script.indexOf("async function main()"));
const stage=fs.readFileSync("isaac_bridge/export_square_factory_stage.mjs","utf8");
const stock=stage.slice(stage.indexOf("    root.updateWorldMatrix"),stage.indexOf("    const pathTest="));
const insert='instances.push(["hall",gi,mi,m.matrixWorld.clone().multiply(local).toArray()]);';
assert.equal(stock.split(insert).length,2);
const batch=stock.replace("if(o.isMesh&&",'if(o.name!=="Tire contact shade"&&o.isMesh&&')
  .replace("for(const m of meshes){","const emit=window.groupBatch(geometry,instances,encode);for(const m of meshes){")
  .replace(insert,"emit(m,j,gi,mi,m.matrixWorld.clone().multiply(local));");

function carrier(){
  const {world,T}=window.fleetVehicleCameraScene();
  const pt=world.getObjectByName("PT1 / ground feeder");
  const fork=pt.getObjectByName("Through-pocket forks");
  const arms=pt.children.filter(o=>o.name==="Roller carrier arm");
  const state=()=>window.factoryWorkcells.inspection().direct_delivery;
  const boards=pt.parent.children.filter(o=>o.isGroup&&o.visible&&
    o.position.distanceTo(new T.Vector3(...state().board_xyz_m))<1e-6);
  if(boards.length!==1||arms.length!==4||!fork)throw Error("Unexpected PT1 structure");
  const board=boards[0],parts={pt,forkPT:fork,freightBoard:board};
  arms.forEach((o,i)=>parts["strut"+i]=o);
  const tags=new Map();
  for(const [name,object] of Object.entries(parts))object.traverse(o=>tags.set(o,name));
  const check=(a,b)=>{
    if(!Number.isFinite(a+b)||Math.abs(a-b)>1e-8)throw Error("PT1 mesh mismatch "+a+" vs "+b);
  };
  window.captureCart=()=>{
    const f=window.shutter(),s=state(),v=s.feeder;
    const anchors={};
    for(const [k,obj] of Object.entries(parts)){
      if(!obj.visible||!obj.parent.visible||!(obj.matrixWorld.determinant()>0))throw Error("Hidden PT1 link "+k);
      // The four carrier arms change both angle and length. A quaternion
      // alone would detach a roller during the last part of the setdown.
      anchors[k]=obj.matrixWorld.toArray();
    }
    for(const [m,x,y,z,a] of [[anchors.pt,v.x_m,v.y_m,0,v.yaw_rad],
             [anchors.forkPT,v.x_m,v.y_m,v.fork_top_m,v.yaw_rad],
             [anchors.freightBoard,...s.board_xyz_m,s.board_yaw_rad]]){
      check(m[0],Math.cos(a));check(m[1],Math.sin(a));
      check(m[12],x);check(m[13],y);check(m[14],z);
    }
    return {...f,released:s.released,board_yaw:s.board_yaw_rad,anchors};
  };
  window.rebind=()=>{
    const old=window.groupBatch,bindings=[];
    window.groupBatch=(geometry,instances,encode)=>{
      const original=old(geometry,instances,encode);
      return (m,j,gi,mi,pose)=>{
        original(m,j,gi,mi,pose);
        const name=tags.get(m);
        if(!name)return;
        const i=instances.length-1,[group,g,mat]=instances[i];
        if(group!=="hall"||g!==gi||mi!==mat)throw Error("PT1 mesh already moving");
        const local=parts[name].matrixWorld.clone().invert().multiply(pose);
        bindings.push([i,name,local.toArray()]);
      };
    };
    return bindings;
  };
  return window.captureCart();
}
function near(a,b,tol=1e-8){
  assert.ok(Number.isFinite(a)&&Math.abs(a-b)<tol,a+" vs "+b);
}
function vector(a,b){
  assert.equal(a.length,b.length);
  a.forEach((x,i)=>near(x,b[i]));
}
function match(f,reference){
  for(const key of ["phase","owner","seated","clear"])assert.equal(f[key],reference[key]);
  near(f.clock,reference.clock);
  for(const [name,q] of Object.entries(reference.poses))vector(f.poses[name],q);
  assert.deepEqual(f.feeder,reference.feeder);
  assert.deepEqual(f.board,reference.board);
}

async function main(){
  if(fs.existsSync(out))throw Error("Use a new directory");
  const fps=30,speed=4,offset=458,gate=1318,last=2106;
  const time=i=>i===gate?ticket.ready_s:Math.min(ticket.delivery_s,Math.max(0,61+(i-offset)*speed/fps));
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH});
  try{
    const p=await browser.newPage({viewport:{width:1280,height:800},reducedMotion:"reduce"});
    const errors=[];
    p.on("pageerror",e=>errors.push(e.message));
    await p.goto(pathToFileURL(path.resolve(bundle,"submission/Fleet-Orders.html")).href+"?relay="+ticket.unit_id);
    await p.waitForSelector("#rackRelay[open]");
    await p.evaluate(()=>{
      const m=window.shippingRackMap;window.advanceRelayClock=m.step;m.step=()=>{};
    });
    const button=p.locator("#rackRelay [data-start]");
    await button.click();
    await p.waitForFunction(()=>{
      const {world}=window.fleetVehicleCameraScene();
      return world.getObjectByName("F-RT/fork")?.children.length>0&&world.getObjectByName("PT1 / ground feeder")?.visible;
    });
    // Let the initial zero-time pose replace the parked inventory proxy.
    await p.evaluate(async()=>{
      window.advanceRelayClock(0);
      await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())));
    });
    await p.evaluate("("+attach+")()");
    const frames=[await p.evaluate(carrier)];
    near(frames[0].clock,0);
    const step=dt=>p.evaluate(async dt=>{
      window.advanceRelayClock(dt);
      await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())));
      return window.captureCart();
    },dt);
    let bindings;
    for(let i=1;i<=last;i++){
      const before=frames.at(-1);
      if(i===gate+1){
        assert.ok(before.phase==="check"&&before.clear&&before.seated&&!before.released);
        assert.deepEqual(await step(10),before,"PT1 moved while waiting for confirmation");
        await button.click();
      }
      const f=await step(time(i)-before.clock);
      near(f.clock,time(i));assert.equal(f.released,i>gate);
      if(i===offset){
        // Confirm the draw index, geometry, material and matrix of every
        // previously static object before assigning any moving parent.
        await p.evaluate("("+attach+")()");
        const fresh=await p.evaluate("(()=>{const {T,world:root,reg}=window.fleetVehicleCameraScene(),"+
          "links=window.rebind();"+batch+"return {links,instances};})()");
        assert.equal(fresh.instances.length,master.instances.length);
        fresh.instances.forEach(([parent,g,m,v],n)=>{
          const from=master.instances[n];
          assert.equal(parent,from[0]);assert.equal(g,from[1]);assert.equal(m,from[2]);
          vector(v,from[3]);
        });
        bindings=fresh.links;
        assert.deepEqual(new Set(bindings.map(r=>r[1])),new Set(Object.keys(f.anchors)));
        console.log("Carrier instances",bindings.length);
      }
      if(i>=offset&&i<offset+780)match(f,transfer.frames[i-offset]);
      if(f.phase!==before.phase||i%150===0)console.log(i,f.clock,f.owner,f.phase,f.feeder.station_m);
      assert.deepEqual(errors,[]);
      frames.push(f);
    }
    assert.deepEqual(await p.evaluate(()=>window.factoryWorkcells.inspection().direct_delivery.owner),ticket.owner);
    assert.equal(frames[last].phase,"delivered");
    const proof={schema:"loadwise-reach-delivery/1",scene:transfer.scene,master:sha(path.join(take,"track.json.gz")),
      id:ticket.unit_id,ticket:sha(ticketFile),exporter:sha(__filename),fps,speed,offset,gate,bindings,frames};
    fs.mkdirSync(out);
    fs.writeFileSync(path.join(out,"delivery.json.gz"),gzipSync(JSON.stringify(proof),{level:8}),{flag:"wx"});
    console.log("PASS",frames.length,"poses including 780 matched exposures, operator hold and receipt");
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e.stack);process.exitCode=1;});
