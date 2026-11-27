// Join every address to the registered factory layout and exercise inventory decisions.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {gunzipSync} from "node:zlib";
import vm from "node:vm";

const page=await readFile(process.argv[2] || "submission/Fleet-Orders.html","utf8");
const json = async path => JSON.parse(await readFile(path,"utf8"));
const records=JSON.parse(gunzipSync(Buffer.from(page.match(/<script id="records" type="text\/plain">([^<]+)/)[1],"base64")));
const catalog=process.argv[3] ? await json(process.argv[3]) : JSON.parse(page.match(/<script id="deliveryCatalog" type="application\/json">([^<]+)/)[1]).shelves;
const {shipping,site}=records;
const registered=catalog.slots.filter(s=>s.category==="stock"), byZone=z=>registered.filter(s=>s.zone===z);
const near=(a,b)=>Math.abs(a-b)<.00003;
const shift=zone=>site.banks.find(b=>b.id===zone).translation_xy_m;
const four=async name=>readFile("operator_ui/static/"+name,"utf8");
const authored=(source,start,end)=>{const a=source.indexOf(start),b=source.indexOf(end,a+start.length);assert.ok(a>=0&&b>a);return source.slice(a,b);};
const original=shipping.original;
const physical=original.instances.map(i=>({material:original.materials[i.material].name,m:i.matrix}));
const cartons=physical.filter(({material,m})=>["kraft","blue"].includes(material)&&near(m[0],.61)&&near(m[5],.64));
const boards=physical.filter(({material,m})=>material==="ivory"&&near(m[0],1.66)&&near(m[5],.80)&&near(m[10],.03));
const [ax,ay]=shift("receiving");
for(const {m} of boards){
  const slots=byZone("A").filter(s=>Math.abs(s.xyz_m[0]-ax-m[12])<m[0]/2&&near(s.xyz_m[1],ay+m[13])&&near(s.xyz_m[2],m[14]+m[10]/2));
  assert.equal(slots.length,2,"Both real pallet positions on each A board");
}
const actualA=new Set();
for(const {m} of cartons){
  const slot=byZone("A").find(s=>near(s.xyz_m[0],m[12]+ax)&&near(s.xyz_m[1],m[13]+ay)&&near(s.xyz_m[2]+.166,m[14]-m[10]/2));
  assert.ok(slot?.contents,"Every optical carton has an occupied address above the correct support");
  assert.ok(!actualA.has(slot.id));actualA.add(slot.id);
}
assert.equal(actualA.size,72);assert.equal(byZone("A").filter(s=>!s.contents).length,6);

const packingScript=await four("factory_annex.js"), packed=[];
const [dx,dy]=shift("packing");
const rackFn=vm.runInNewContext("("+authored(packingScript,"function supplyRack(","  const [x0,x1,y0,y1]").trim()+")",{
  carton:(x,y,z)=>packed.push({kind:"Supply carton",x:x+dx,y:y+dy,z}),
  box:(mat,x,y,z,w,d,h)=>{if(near(w,.66)&&near(h,.025))packed.push({kind:"Flat carton stock",x:x+dx,y:y+dy,z:z-.014});},
  shaft:(mat,a,b,diameter)=>{if(mat==="kraft"&&near(diameter,.264))packed.push({kind:"Kraft rolls",x:a[0]+dx,y:(a[1]+b[1])/2+dy,z:a[2]-.147});}
});
for(const f of shipping.packing.fixtures.filter(f=>f.kind==="supply-rack"))rackFn(...f.center_xy_m,...f.size_xy_m,f.id==="packing-materials");
for(const s of byZone("D")){
  const [x,y,z]=s.xyz_m;
  const at=packed.filter(p=>Math.abs(p.x-x)<.17&&near(p.y,y)&&near(p.z,z));
  assert.ok(at.length>0&&at.every(p=>p.kind===s.contents),s.id+" must match the actual packed goods");
}
const outboundScript=await four("outbound_hall.js"), pallets=[], bins=[];
vm.runInNewContext(authored(outboundScript,"for(const [rackNumber,[x,y]]","  const [bx,by]=ext.belt_xy_m"),{
  ext:shipping.outbound,hex:0, strut(){},carton(){},identification(){},
  pallet:(x,y,z)=>pallets.push([x,y,z]),
  rect:(mat,x,y,z,w,d)=>{if(mat==="teal"&&near(w,1.04)&&near(d,.78))bins.push([x,y,z]);}
});
for(const s of byZone("E")){
  const [x,y,z]=s.xyz_m;
  assert.equal(pallets.filter(p=>p.every((n,i)=>near(n,s.xyz_m[i]))).length,1,s.id);
  const bin=bins.some(p=>near(p[0],x)&&near(p[1],y)&&near(p[2],z-.066+.53));
  assert.equal(s.contents,bin?"Pallet with bin":"Pallet of cartons");
}
assert.deepEqual([byZone("A").length,byZone("D").length,byZone("E").length],[78,24,27]);
for(const loc of catalog.slots.filter(s=>s.category==="intake")){
  const ref=shipping.fleetCargo.surfaces[loc.tier];assert.equal(loc.run_id,ref.run_id);assert.equal(loc.xyz_m[2],ref.height_m);
}
const plan=await json("results/endurance-v2/shipping-pallet-matrix/plan.json"), survey=await json(plan.stock_record);
const manifest=await json("sim/shipping_f_cartons.json");
const createRack=vm.runInNewContext(await four("rack_slot_orders.js")+"\ncreateRackSlotOrders",{structuredClone});
const rack=createRack(survey.slots,plan,manifest);
const createDirectory=vm.runInNewContext(await four("factory_shelf_directory.js")+"\ncreateFactoryShelfDirectory",{structuredClone});
const model=createDirectory(catalog,rack), locations=model.locations();
assert.equal(locations.length,163);assert.equal(new Set(locations.map(s=>s.id)).size,163);
const sample="D-D02-L3-B4", empty="A-R03-L3-B2", occupied="E-E03-L3-B3";
assert.equal(model.issue(sample,occupied).ok,false);assert.equal(model.issue(empty,sample).ok,false);
const wanted=model.issue(sample,empty);assert.equal(wanted.mode,"request");assert.equal(wanted.ticket.gross_mass_kg,null);
assert.equal(wanted.ticket.dispatch_authority,null);assert.equal(rack.snapshot().jobs.length,0);
assert.equal(model.issue(sample,empty).ok,false);model.remove(wanted.ticket.id);assert.equal(model.requests().length,0);
const high="F-N2-L3-B5", lower="F-N1-L1-B1", stand="F-STAND-1";
const at=id=>model.locations().find(loc=>loc.id===id);
const shiftCargo=at(sample).cargo_id, firstLotCount=model.locations().filter(l=>l.occupied).length;
assert.equal(model.reserveInventory(sample,stand).ok,false);assert.equal(model.reserveInventory(lower,empty).ok,false);
assert.equal(model.reserveInventory(sample,"A-INTAKE-L2-B1").ok,false);
const booked=model.reserveInventory(sample,empty);assert.ok(booked.ok);
const moveId=booked.move.id;assert.equal(at(sample).reserved,moveId);assert.equal(at(empty).reserved,moveId);
assert.equal(model.issue(sample,empty).ok,false);assert.equal(model.changeMove(moveId,"place").ok,false);
assert.equal(model.changeMove(moveId,"pickup").ok,true);assert.equal(at(sample).occupied,false);
assert.equal(model.reserveInventory(occupied,empty).ok,false);assert.equal(model.changeMove(moveId,"cancel").ok,false);
assert.equal(model.changeMove(moveId,"place").move.status,"received");
assert.equal(at(empty).cargo_id,shiftCargo);assert.equal(at(empty).mass_kg,null);assert.equal(at(sample).reserved,null);
assert.equal(model.changeMove(moveId,"place").ok,false);assert.equal(model.moves()[0].dispatch_authority,null);
const second=model.reserveInventory(empty,sample).move.id;assert.equal(model.changeMove(second,"cancel").ok,true);
assert.match(model.reserveInventory(occupied,sample).reason,/exceeds/);
const otherA=model.locations().find(l=>l.zone==="A"&&l.category==="stock"&&!l.occupied);
assert.match(model.reserveInventory(occupied,otherA.id).reason,/exceeds/);
assert.match(model.reserveInventory("D-D02-L3-B3",otherA.id).reason,/chocks/);
assert.deepEqual(at(occupied).unit_size_m.slice(0,2),[1.14,.90]);
assert.ok(otherA.support_size_m[0]<.84 && otherA.support_size_m[1]===.8);
const rollback=model.reserveInventory(empty,sample).move.id;const labelled=at(empty).cargo_id;
assert.ok(model.changeMove(rollback,"pickup").ok);assert.ok(model.changeMove(rollback,"return").ok);
assert.equal(at(empty).cargo_id,labelled);assert.equal(at(sample).occupied,false);
assert.equal(model.locations().filter(l=>l.occupied).length,firstLotCount);
assert.equal(rack.snapshot().jobs.length,0);
model.reset();assert.equal(model.moves().length,0);assert.equal(at(empty).occupied,false);assert.equal(at(sample).cargo_id,shiftCargo);
const pick=model.issue(high,stand);assert.ok(pick.ok);rack.update(pick.duration_s+.1);
const reSlot=model.issue(lower,high);assert.ok(reSlot.ok,reSlot.reason);assert.equal(reSlot.operation,"relocate");
rack.update(reSlot.duration_s+.1);assert.equal(model.locations().find(l=>l.id===high).cargo_id,lower);
assert.equal(model.locations().find(l=>l.id===lower).occupied,false);assert.equal(model.requests().length,0);
console.log("PASS 159 shelf bays, 2 receiving levels, 2 stands; optical stock joins, six actual vacancies, A/D/E inventory custody, planning requests and live Shipping F");
