/* The addressed workcell moves the original surveyed carton instances and their
   printed faces. QNX recordings remain independently accessible per address. */
function installShippingRackMap(T, registry, world, printed, focusRack) {
  const plan = JSON.parse(document.getElementById("rackSlotPlan").textContent);
  const manifest = JSON.parse(document.getElementById("rackCartonManifest").textContent);
  const rack = createRackSlotOrders(registry.items, plan, manifest);
  const items = new Map(registry.items.map(i => [i.id,i]));
  let locations = new Map(registry.items.map(i => [i.id,i.id]));
  let filled = new Set(items.keys()), enabled = false, draw = null, lastRevision = -1, lastRefresh = 0;
  const rackLabels = new Map();
  const map=document.getElementById("map"), group=document.getElementById("fleetLayer");
  const pin=document.createElement("button");
  pin.type="button"; pin.id="rackFloorPin"; pin.textContent="Rack map"; pin.hidden=true;
  pin.setAttribute("aria-label","Open Shipping F racks N1 and N2");
  pin.setAttribute("aria-haspopup","dialog"); pin.setAttribute("aria-controls","rackSlotDesk");
  group.append(pin);
  const targetPin=document.createElement("button");
  targetPin.type="button";targetPin.id="factoryShelfPin";targetPin.hidden=true;
  targetPin.setAttribute("aria-haspopup","dialog");targetPin.setAttribute("aria-controls","factoryShelfDesk");
  group.append(targetPin);
  let marked=null;
  const anchor=items.get("F-N1-L3-B5").center_xyz_m;
  pin.onclick=()=>api.open(null);
  const api = {
    rack,
    activate() {
      if (!enabled) {
        if (printed) draw = rackInventoryGeometry(T, world, registry, printed, plan);
        enabled = true;
        sync(rack.snapshot());
      }
    },
    step(dt) {
      const busy = rack.busy;
      rack.update(dt);
      if (enabled && (busy || lastRevision !== rack.revision)) {
        const changed = lastRevision !== rack.revision;
        sync(rack.snapshot());
        const now=performance.now();
        if (changed || now-lastRefresh>=160) {lastRefresh=now;api.onChange?.();}
      }
    },
    reset() { rack.reset(); if (enabled) sync(rack.snapshot()); },
    show(visible) { if (enabled && draw) draw(visible?rack.snapshot():null); },
    markLocation(location,reopen) {
      marked=location;
      targetPin.hidden=true;
      if(location){
        targetPin.textContent=location.id;
        targetPin.setAttribute("aria-label","Inspect selected bay "+location.id);
        targetPin.onclick=()=>reopen(location.id);
        focusRack(location.xyz_m,.17);
      }else targetPin.onclick=null;
    },
    pin(project,section) {
      const xy=project(anchor[0]+.48,anchor[1],anchor[2]+.55);
      pin.hidden=(section && section!=="F") || !xy || xy[0]<30 || xy[0]>map.clientWidth-30 || xy[1]<24 || xy[1]>map.clientHeight;
      if (!pin.hidden) {pin.style.left=xy[0]+"px";pin.style.top=xy[1]+"px";}
      const at=marked&&(!section||section===marked.zone)?project(...marked.xyz_m):null;
      targetPin.hidden=!at||at[0]<8||at[0]>map.clientWidth-8||at[1]<50||at[1]>map.clientHeight-4;
      if(!targetPin.hidden){
        if(!pin.hidden&&Math.abs(at[0]-xy[0])<92&&Math.abs(at[1]-xy[1])<46)pin.hidden=true;
        const left=Math.max(targetPin.offsetWidth/2+3,Math.min(map.clientWidth-targetPin.offsetWidth/2-3,at[0]));
        targetPin.style.left=left+"px";targetPin.style.top=at[1]+"px";
        targetPin.style.setProperty("--locator-offset",(at[0]-left)+"px");
      }
    },
    occupied: id => filled.has(id),
    label: id => rackLabels.get(id) || id,
    hitLocation(mesh, original) {
      const id = mesh.userData.rackVacancy || locations.get(original.id);
      return items.get(id) || null;
    },
    open(id) {
      window.dispatchEvent(new CustomEvent("loadwise:rack-address", {detail:id}));
    }
  };
  function sync(state) {
    lastRevision = state.revision;
    filled = new Set(state.slots.filter(slot => slot.cargo_id).map(slot => slot.id));
    locations = new Map(state.slots.filter(slot => slot.cargo_id).map(slot => [slot.cargo_id,slot.id]));
    for (const s of state.slots) rackLabels.set(s.id,s.id+" · "+(s.cargo_id?s.net_mass_kg+" kg net":"Empty"));
    draw?.(state);
  }
  window.shippingRackMap = api;
  sync(rack.snapshot());
  return api;
}

function rackInventoryGeometry(T,world,registry,printed,plan) {
  const box = new T.BoxGeometry(1,1,1), origin = new T.Matrix4(), moved = new T.Matrix4();
  const tmp = new T.Vector3(), start = new T.Vector3();
  const group = new T.Group();
  group.name = "Shipping F / working inventory";
  world.add(group);
  const steel = new T.MeshStandardMaterial({color:0x4a6468,metalness:.68,roughness:.4});
  const timber = new T.MeshStandardMaterial({color:0xa47f54,roughness:.84});
  const pocket = new T.MeshBasicMaterial({color:0x91c5bf,transparent:true,opacity:.22,depthWrite:false});
  const wood = new T.InstancedMesh(box,timber,registry.items.length*plan.pallet_parts.length);
  wood.frustumCulled = false; group.add(wood);
  function steelPart(x,y,z,w,d,h) {
    const part = new T.Mesh(box,steel);
    part.position.set(x,y,z); part.scale.set(w,d,h); group.add(part);
  }
  const prints = ["Stock tickets and directional handling marks","Sealed carton lids","Folded carton sidewalls"].map(name => {
    const mesh = printed.getObjectByName(name);
    const pos = mesh.geometry.attributes.position;
    mesh.frustumCulled = false;
    return {pos, original:pos.array.slice(), stride:pos.count/registry.items.length};
  });
  const byCargo = new Map();
  const ghosts = new Map();
  for (const [index,item] of registry.items.entries()) {
    const parts = item.parts.map(part => {
      const mesh = part.mesh;
      mesh.getMatrixAt(part.instanceId,origin);
      return {mesh,instance:part.instanceId,matrix:origin.clone(),inverse:mesh.matrixWorld.clone().invert()};
    });
    byCargo.set(item.id,{index,item,parts,last:null});
    const ghost = new T.Mesh(box,pocket);
    ghost.name = "Vacant " + item.id;
    ghost.userData.rackCartonId = ghost.userData.rackVacancy = item.id;
    ghost.position.fromArray(item.center_xyz_m);
    ghost.scale.fromArray(item.size_m).multiplyScalar(.85);
    ghost.visible = false;
    // Raycaster also tests explicitly supplied hidden objects.
    const raycast = ghost.raycast;
    ghost.raycast = function(ray,hits) { if (this.visible) raycast.call(this,ray,hits); };
    group.add(ghost); registry.meshes.push(ghost); ghosts.set(item.id,ghost);
  }
  const seenStands = new Set();
  const stroke = new T.Object3D();
  const truck = shippingRackTruck(T,group,plan);
  const fixtures=Object.entries(plan.relocated_fixtures_xy_m).map(([id,xy])=>[world.getObjectByName("Rack workcell / "+id),xy]);
  function placeCargo(id,xyz,changed) {
    const cargo = byCargo.get(id);
    if (!cargo || !xyz || cargo.last?.every((n,i) => n === xyz[i])) return;
    cargo.last = xyz.slice();
    const delta = xyz.map((n,i) => n-cargo.item.center_xyz_m[i]);
    for (const p of cargo.parts) {
      start.set(0,0,0).applyMatrix4(p.inverse);
      tmp.fromArray(delta).applyMatrix4(p.inverse).sub(start);
      moved.copy(p.matrix);
      moved.elements[12]+=tmp.x; moved.elements[13]+=tmp.y; moved.elements[14]+=tmp.z;
      p.mesh.setMatrixAt(p.instance,moved);
      p.mesh.instanceMatrix.needsUpdate = true;
      changed.add(p.mesh);
    }
    for (const sheet of prints) {
      const first = cargo.index*sheet.stride*3, end = first+sheet.stride*3;
      for (let k=first;k<end;k+=3) {
        for (let axis=0;axis<3;axis++) sheet.pos.array[k+axis]=sheet.original[k+axis]+delta[axis];
      }
      sheet.pos.needsUpdate = true;
    }
    const bottom = xyz[2]-cargo.item.size_m[2]/2-plan.deck_thickness_m-plan.runner_height_m;
    for (const [i,part] of plan.pallet_parts.entries()) {
      const [x,y,z,rx,ry,rz]=part.pose;
      stroke.position.set(xyz[0]+x,xyz[1]+y,bottom+z);
      stroke.rotation.set(rx,ry,rz,"ZYX"); stroke.scale.fromArray(part.size); stroke.updateMatrix();
      wood.setMatrixAt(cargo.index*plan.pallet_parts.length+i,stroke.matrix);
    }
    wood.instanceMatrix.needsUpdate = true;
  }
  return state => {
    const changed = new Set();
    group.visible=Boolean(state);
    for (const [fixture,xy] of fixtures) {
      if (fixture) fixture.position.set(state?xy[0]-fixture.userData.surveyXY[0]:0,state?xy[1]-fixture.userData.surveyXY[1]:0,0);
    }
    if (!state) {
      for (const item of registry.items) placeCargo(item.id,item.center_xyz_m,changed);
      for (const mesh of changed) mesh.computeBoundingSphere();
      return;
    }
    for (const slot of state.slots) {
      ghosts.get(slot.id).visible = !slot.cargo_id;
      if (slot.cargo_id) placeCargo(slot.cargo_id,slot.cargo_center_xyz_m,changed);
    }
    for (const stand of state.stands) {
      if (!seenStands.has(stand.id)) {
        const [x,y,z] = stand.surface_xyz_m, e=plan.receiver_edges;
        for (const side of [-1,1]) {
          const edgeX = x+side*e.half_width_m;
          steelPart(edgeX,y,z-e.height_m/2,e.width_m,e.length_m,e.height_m);
          for(const end of [-1,1]) steelPart(edgeX,y+end*(e.length_m/2-.045),(z-e.height_m)/2,e.width_m,.045,z-e.height_m);
        }
        seenStands.add(stand.id);
      }
      if (stand.cargo_id) placeCargo(stand.cargo_id,stand.cargo_center_xyz_m,changed);
    }
    // Original instanced cartons are batched with the hall. Move handed-off
    // instances below the slab while the freight workcell owns their display.
    for (const id of state.freight_handoffs || []) {
      const [x,y]=byCargo.get(id).item.center_xyz_m;
      placeCargo(id,[x,y,-5],changed);
    }
    const job = state.active;
    if (job?.picked_s != null) placeCargo(job.cargo_id,job.cargo_center_xyz_m,changed);
    for (const mesh of changed) mesh.computeBoundingSphere();
    truck(state);
  };
}

// Load the same registered reach-truck skin used in the orbit viewer only after
// the operator opens this workcell. Its pose here is the browser scenario pose.
function shippingRackTruck(T,group,plan) {
  const root = new T.Group(), anchors = new Map();
  root.rotation.z = Math.PI/2; root.name = "F-RT / simulated reach truck"; group.add(root);
  for (const [name,pose] of Object.entries(plan.truck_link_poses)) {
    const joint = new T.Group(); joint.position.fromArray(pose);
    joint.rotation.set(...pose.slice(3),"ZYX"); root.add(joint); anchors.set(name,joint);
  }
  function bytes(s) { return Uint8Array.from(atob(s),c => c.charCodeAt(0)); }
  window.LoadWiseRackTruck = async encoded => {
    const stream = new Blob([bytes(encoded)]).stream().pipeThrough(new DecompressionStream("gzip"));
    const skin = await new Response(stream).json();
    const mats = new Map();
    for (const [id,m] of Object.entries(skin.materials)) {
      const mat = new T.MeshStandardMaterial({color:new T.Color(...m.color),emissive:new T.Color(...m.emit),metalness:m.metal,roughness:m.rough,side:T.DoubleSide});
      if (m.texture) {
        mat.map = new T.TextureLoader().load("data:image/png;base64,"+skin.textures[m.texture]);
        mat.map.colorSpace=T.SRGBColorSpace;
      }
      mats.set(id,mat);
    }
    for (const [link,material,data] of skin.batches) {
      const anchor=anchors.get(link); if (!anchor) continue;
      const buffer=new T.InterleavedBuffer(new Float32Array(bytes(data).buffer),8), g=new T.BufferGeometry();
      for(const [k,size,offset] of [["position",3,0],["normal",3,3],["uv",2,6]]) g.setAttribute(k,new T.InterleavedBufferAttribute(buffer,size,offset));
      const mesh=new T.Mesh(g,mats.get(material)); mesh.castShadow=mesh.receiveShadow=true; anchor.add(mesh);
    }
  };
  const loader=document.createElement("script");
  loader.src="../results/endurance-review/pallet-rack/truck.js"; document.head.append(loader);
  return state => {
    if (!state.vehicle_xy_m) {root.visible=false;return;}
    root.visible=true;
    root.position.set(...state.vehicle_xy_m,.005);
    anchors.get("fork").position.z=state.mast_m;
  };
}
