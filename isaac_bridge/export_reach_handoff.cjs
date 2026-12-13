// Export the existing web camera's meshes and its actual joint transforms.
// F-RT works. PT1 waits at the pad for this entire shot. No live connection.
const {chromium}=require("playwright");
const {createHash}=require("node:crypto");
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const {gzipSync}=require("node:zlib");
const {pathToFileURL}=require("node:url");

const [bundle,output]=process.argv.slice(2);
const item="F-N2-L3-B5", page="submission/Fleet-Orders.html";
const sha=f=>createHash("sha256").update(fs.readFileSync(f)).digest("hex");
const required=[page,"submission/relay-rollers.js","submission/factory-relay.js","submission/relay-balance.js",
  "submission/relay-freight.js","results/endurance-review/pallet-rack/truck.js",
  "sim/shipping_f_cartons.json","sim/shipping_west_route.json","sim/factory_square.json",
  "isaac_bridge/export_square_factory_stage.mjs"];
const inputs=Object.fromEntries(required.map(f=>[f,sha(/^(submission|results)\//.test(f)?path.join(bundle,f):f)]));
const fps=30, speed=4, start=61, length=26*fps;
const write=(file,bytes)=>fs.writeFileSync(path.join(output,file),bytes,{flag:"wx"});
const dump=(file,obj)=>write(file,gzipSync(JSON.stringify(obj),{level:4}));

// Use exactly the stock exporter for the materials, textures and mesh
// primitives. Change the batching key for moving meshes, preserving their
// original points, texture coordinates and normals in each link's frame.
const stock=fs.readFileSync("isaac_bridge/export_square_factory_stage.mjs","utf8");
const code=stock.slice(stock.indexOf("    root.updateWorldMatrix"),stock.indexOf("    const pathTest="));
const insert='instances.push(["hall",gi,mi,m.matrixWorld.clone().multiply(local).toArray()]);';
assert.equal(code.split(insert).length,2);
const exportCode=code.replace('if(o.isMesh&&','if(o.name!=="Tire contact shade"&&o.isMesh&&')
  .replace(insert,"emit(m,j,gi,mi,m.matrixWorld.clone().multiply(local));");

function attach(){
  const {world,T}=window.fleetVehicleCameraScene();
  const rack=world.getObjectByName("Shipping F / working inventory"), studio=rack.userData.inspection;
  const key=window.factoryWorkcells.inspection().direct_delivery.unit_id;
  const selected=studio.byCargo.get(key);
  const wood=rack.children.filter(p=>p.isInstancedMesh&&p.material===studio.timber);
  if(wood.length!==1||wood[0].count!==4*studio.byCargo.size)throw Error("Check the rack pallet instances");
  const anchors=world.getObjectByName("F-RT / simulated reach truck").children.filter(o=>o.name.startsWith("F-RT/"));
  const parents=new Map();
  for(const a of anchors)a.traverse(o=>parents.set(o,a.name.slice(5)));
  const labelIndex=new Map(studio.prints.map(s=>[s.mesh,s]));
  function classify(o,i){
    if(parents.has(o))return parents.get(o);
    if(o===wood[0]&&Math.floor(i/4)===selected.index)return "package";
    if(selected.parts.some(p=>p.mesh===o&&p.instance===i))return "package";
    return null;
  }
  const near=(a,b,epsilon=1e-6)=>{if(Math.abs(a-b)>epsilon||!Number.isFinite(a+b))throw Error("Visual pose differs from sampled job "+a+" vs "+b);};
  function shutter(){
    world.updateWorldMatrix(true,true);
    const poses={},s=window.factoryWorkcells.inspection().direct_delivery;
    for(const a of anchors){
      const t=new T.Vector3(),q=new T.Quaternion(),d=new T.Vector3();
      a.matrixWorld.decompose(t,q,d);
      for(const v of d.toArray())near(v,1);
      poses[a.name.slice(5)]=t.toArray().concat(q.toArray());
    }
    const xyz=selected.last;
    const yaw=selected.yaw;
    const {vehicle_xy_m,cargo_center_xyz_m,mast_m,cargo_yaw_rad}=s.cart;
    xyz.forEach((n,i)=>near(n,cargo_center_xyz_m[i]));near(Math.cos(yaw),Math.cos(cargo_yaw_rad));
    vehicle_xy_m.forEach((n,i)=>near(n,poses.base[i]));
    near(poses.fork[2],mast_m);
    poses.package=xyz.concat([0,0,Math.sin(yaw/2),Math.cos(yaw/2)]);
    const transform=new T.Matrix4().makeRotationZ(yaw).setPosition(...xyz);
    const home=new T.Vector3(...selected.item.center_xyz_m);
    const part=selected.parts[0],M=new T.Matrix4();part.mesh.getMatrixAt(part.instance,M);
    const actual=part.mesh.matrixWorld.clone().multiply(M);
    const reference=transform.clone().multiply(new T.Matrix4().makeTranslation(-home.x,-home.y,-home.z)).multiply(part.global);
    actual.elements.forEach((e,i)=>near(e,reference.elements[i],.00001));
    wood[0].getMatrixAt(selected.index*4,M);
    near(M.elements[12],xyz[0],.00001);near(M.elements[13],xyz[1],.00001);
    const pt=world.getObjectByName("PT1 / ground feeder");
    near(pt.position.x,s.feeder.x_m);near(pt.position.y,s.feeder.y_m);
    return {clock:s.elapsed_s,phase:s.phase,owner:s.owner,cart:s.cart,
      seated:s.seated,clear:s.clear,feeder:s.feeder,board:s.board_xyz_m,poses};
  }
  const initial=shutter();
  // Each label sheet is one draw call containing thirty labels. Keep all
  // triangles, and bind only the selected label to the moving carton.
  function writer(geometry,instances,encode){
    const inverse={};
    for(const [key,v] of Object.entries(initial.poses))inverse[key]=new T.Matrix4().makeRotationFromQuaternion(
      new T.Quaternion().fromArray(v,3)).setPosition(...v.slice(0,3)).invert();
    return (m,j,gi,mi,worldPose)=>{
      function add(key,index){
        const mat=key?inverse[key].clone().multiply(worldPose):worldPose;
        instances.push([key?"reach/"+key:"hall",index,mi,mat.toArray()]);
      }
      if(!labelIndex.has(m))return add(classify(m,j),gi);
      const sheet=labelIndex.get(m), begin=selected.index*sheet.stride, end=begin+sheet.stride;
      const src=geometry[gi], ids=new Uint32Array(Uint8Array.from(atob(src.i),c=>c.charCodeAt(0)).buffer);
      const where=i=>i>=begin&&i<end;
      const parts=[[],[]];
      for(let n=0;n<ids.length;n+=3){
        const moving=where(ids[n]);
        if(where(ids[n+1])!==moving||where(ids[n+2])!==moving)throw Error("Mixed label triangle");
        parts[Number(moving)].push(...ids.slice(n,n+3));
      }
      parts.forEach((values,k)=>{
        if(!values.length)return;
        geometry.push({...src,i:encode(new Uint32Array(values))});add(k?"package":null,geometry.length-1);
      });
    };
  }
  window.shutter=shutter;window.groupBatch=writer;
  return initial;
}

async function main(){
  fs.mkdirSync(output);
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH});
  try{
    const tab=await browser.newPage({viewport:{width:1280,height:800},reducedMotion:"reduce"});
    const errors=[];
    tab.on("pageerror",e=>errors.push(e.message));
    await tab.goto(pathToFileURL(path.resolve(bundle,page)).href+"?relay="+item);
    await tab.waitForSelector("#rackRelay[open]");
    await tab.evaluate(()=>{
      const m=window.shippingRackMap;window.advanceRelayClock=m.step;m.step=()=>{};
    });
    await tab.locator("#rackRelay [data-start]").click();
    await tab.waitForFunction(()=>{
      const {world}=window.fleetVehicleCameraScene();
      let ready=world.getObjectByName("F-RT/fork")?.children.length>0;
      world.traverseVisible(o=>{
        if(o.isMesh)for(const m of [].concat(o.material))
          for(const t of [m.map,m.normalMap])if(t?.image instanceof HTMLImageElement&&!t.image.naturalWidth)ready=false;
      });
      return ready;
    });
    const step=dt=>tab.evaluate(dt=>{window.advanceRelayClock(dt);
      return new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())));
    },dt);
    await step(start);
    const initial=await tab.evaluate(attach);
    assert.equal(initial.clock,start);
    const schema="loadwise-reach-optics/1";
    const body=exportCode.replace("for(const m of meshes){","const emit=window.groupBatch(geometry,instances,encode);for(const m of meshes){");
    const model=await tab.evaluate("(()=>{const {T,world:root,reg}=window.fleetVehicleCameraScene();"+
      body+"return {geometry,materials,instances};})()");
    assert.ok(model.instances.length>5000);
    const links=Object.keys(initial.poses);
    assert.equal(links.length,12);
    assert.ok(model.instances.filter(([k])=>k==="reach/package").length>=8);
    dump("factory.json.gz",{schema,inputs,exporter:sha(__filename),links,initial,...model});
    console.log("Scene",model.instances.length,"meshes",links);
    const frames=[initial];
    for(let i=1;i<length;i++){
      const t=start+i*speed/fps;
      await step(t-frames.at(-1).clock);
      const frame=await tab.evaluate(()=>window.shutter());
      assert.ok(Math.abs(frame.clock-t)<1e-8);
      assert.deepEqual(frame.feeder,initial.feeder.carrying_id===frame.feeder.carrying_id?
        initial.feeder:{...initial.feeder,carrying_id:item});
      assert.deepEqual(frame.board,initial.board);
      assert.deepEqual(errors,[]);
      if(frame.phase!==frames.at(-1).phase)console.log("At",frame.clock,frame.phase,frame.owner);
      frames.push(frame);
    }
    assert.ok(frames.at(-1).clear&&frames.at(-1).owner==="PT1");
    const scene=sha(path.join(output,"factory.json.gz"));
    dump("track.json.gz",{schema,scene,item,fps,speed,start,frames});
    console.log("PASS",frames.length,"shutters",scene,sha(path.join(output,"track.json.gz")));
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
