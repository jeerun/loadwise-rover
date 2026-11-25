/* Fleet edition only. Coordinates are metres in the Shipping F world frame. */
function registerShippingRackStock(T,reg,shipping) {
  const items=[];
  for (const item of shipping.site.fixtures.filter(f=>f.kind==="rack")) {
    const [x,y]=item.center_xy_m,[w,d,h]=item.size_m;
    const match=/^f_rack_(n[1-9][0-9]*)$/.exec(item.id);
    if (!match) throw Error("Unregistered Shipping F rack: "+item.id);
    const rack=match[1].toUpperCase(),stock=[],hall=null;
    // The same authored loop also draws the uprights and beams. Only its
    // individual cartons belong in the stock register.
    const plate=()=>{};
    function carton(a,b,z,W,D,H) {
      const parts=[];
      const plate=(_group,material,x,y,z,w,d,h)=>{
        parts.push({material,center_xyz_m:[x,y,z],size_m:[w,d,h],mesh:null,instanceId:null});
      };
      /* REGISTERED CARTON PLATES */
      stock.push({rack,rack_id:item.id,bottom_m:z,center_xyz_m:[a,b,z+H/2],
                  size_m:[W,D,H],parts,mesh:null,instanceId:null,provenance:"display-stock"});
    }
    /* REGISTERED RACK FIXTURE */
    const tiers=[...new Set(stock.map(s=>s.bottom_m))].sort((a,b)=>a-b);
    for (const [l,bottom] of tiers.entries()) {
      const bays=stock.filter(s=>s.bottom_m===bottom).sort((a,b)=>a.center_xyz_m[0]-b.center_xyz_m[0]);
      for (const [b,slot] of bays.entries()) {
        slot.level=l+1;slot.bay=b+1;
        slot.id="F-"+rack+"-L"+slot.level+"-B"+slot.bay;
        items.push(slot);
      }
    }
  }
  const byId=new Map(items.map(s=>[s.id,s])),bindings=new Map();
  if (items.length!==30||byId.size!==items.length) throw Error("Expected 30 distinct Shipping F stock slots");
  if (reg) {
    const hall=reg.south.getObjectByName("Shipping F");
    if (!hall) throw Error("Missing Shipping F geometry");
    hall.updateWorldMatrix(true,true);
    const local=new T.Matrix4(),world=new T.Matrix4(),bounds=new T.Box3(),center=new T.Vector3(),size=new T.Vector3();
    // The renderer stores instance matrices as float32. The join tolerance
    // is 20 micrometres, smaller than the thinnest original carton detail.
    const agrees=(a,b)=>a.every((v,i)=>Math.abs(v-b[i])<.00002);
    const expected=items.flatMap(slot=>slot.parts.map(part=>({slot,part})));
    hall.traverse(mesh=>{
      if (!mesh.isInstancedMesh) return;
      const comparisons=expected.filter(({part})=>mesh.material.name==="Shipping / "+part.material);
      if (!comparisons.length) return;
      if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
      for (let i=0;i<mesh.count;i++) {
        mesh.getMatrixAt(i,local);
        world.multiplyMatrices(mesh.matrixWorld,local);
        bounds.copy(mesh.geometry.boundingBox).applyMatrix4(world);
        const xyz=bounds.getCenter(center).toArray(),dimensions=bounds.getSize(size).toArray();
        const found=comparisons.find(({part})=>agrees(part.center_xyz_m,xyz)&&agrees(part.size_m,dimensions));
        if (!found) continue;
        const {slot,part}=found;
        if (part.mesh) throw Error("Ambiguous carton geometry: "+slot.id);
        part.mesh=mesh;part.instanceId=i;
        if (part.material==="kraft") {slot.mesh=mesh;slot.instanceId=i;}
        if (!bindings.has(mesh)) bindings.set(mesh,new Map());
        bindings.get(mesh).set(i,slot);
      }
    });
    if (items.some(s=>!s.mesh||s.parts.some(p=>!p.mesh))) throw Error("Shipping F stock differs from the displayed scene");
  }
  function lookup(mesh,instanceId) {
    return bindings.get(mesh)?.get(instanceId)||byId.get(mesh?.userData?.rackCartonId)||null;
  }
  return {items,meshes:[...bindings.keys()],lookup};
}
