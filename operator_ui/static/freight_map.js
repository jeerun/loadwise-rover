/* A single factory metre frame. Stock on the rack and captured rail loads
   already have meshes; only their custody labels are shared here. */
function createTransferMap({T,world,map,project},equipment,freightRouteMotion){
  const root=new T.Group();
  root.name="Shipping F / West transfer";root.visible=false;world.add(root);
  const truck=createTruck(T,root,equipment.feeder.vehicle);
  const steel=new T.MeshStandardMaterial({color:0x496461,roughness:.56,metalness:.45});
  const board=new T.MeshStandardMaterial({color:0xae8963,roughness:.88});
  const carton=new T.MeshStandardMaterial({color:0xc8a47d,roughness:.85});
  const tape=new T.MeshStandardMaterial({color:0xe4ce98,roughness:.62});
  const geo=new T.BoxGeometry(1,1,1);
  function box(parent,material,x,y,z,w,d,h){
    const m=new T.Mesh(geo,material);m.position.set(x,y,z);m.scale.set(w,d,h);
    m.castShadow=m.receiveShadow=true;parent.add(m);return m;
  }
  const layout=railLoadingLayout(equipment),lift=new T.Group();root.add(lift);
  const [width,depth]=layout.lift_size_xy_m;
  const table=box(lift,steel,0,0,-.025,width,depth,.05);
  table.name="West lift / receiving surface";
  const rams=[-.32,.32].map(y=>box(root,steel,layout.inlet_x_m,layout.inlet_y_m+y,0,.11,.11,.001));
  const load=equipment.feeder.load;
  const goods=new Map(),pins=new Map();
  const trace=document.createElement("button"),address=document.createElement("strong"),nextEvent=document.createElement("span");
  trace.type="button";trace.className="freightTrace";trace.hidden=true;trace.setAttribute("aria-haspopup","dialog");
  trace.append(address,nextEvent);map.append(trace);
  trace.onclick=()=>{if(state?.active_unit_id)window.factoryWorkcells.focusCargo(state.active_unit_id);};
  function makeGoods(){
    const group=new T.Group(),pallet=new T.Group();group.add(pallet);root.add(group);
    const palletTop=equipment.board_top_m;
    for(const x of load.runner_center_y_m)box(pallet,board,x,0,load.entry_top_m/2,
      load.runner_width_m,load.size_m[0],load.entry_top_m);
    box(pallet,board,0,0,(palletTop+load.entry_top_m)/2,load.size_m[1],load.size_m[0],palletTop-load.entry_top_m);
    return {group,pallet,body:box(group,carton,0,0,0,1,1,1),band:box(group,tape,0,0,0,1,.035,.003)};
  }
  // A phase might not include a transfer unit yet; the rack renderer owns
  // the original stock until F-RT releases it onto the workcell.
  function moveGoods(item,secured){
    const {unit_id:id,position_xyz_m:xyz,size_m:size,pallet_bottom_m:bottom}=item;
    let g=goods.get(id);
    const inWorkcell=xyz?.every(Number.isFinite)&&size?.every(n=>n>0)&&!secured&&
      (Number.isFinite(bottom)||item.owner==="F packing station");
    if(!inWorkcell){if(g)g.group.visible=false;return;}
    if(!g){g=makeGoods();goods.set(id,g);}
    g.group.visible=true;g.group.position.set(xyz[0],xyz[1],0);g.group.rotation.z=item.yaw_rad??0;
    g.pallet.visible=Number.isFinite(bottom);g.pallet.position.z=bottom??0;
    g.body.scale.fromArray(size);g.body.position.z=xyz[2];
    g.band.scale.x=size[0];g.band.position.z=xyz[2]+size[2]/2+.002;
  }
  let state=null;
  const routePoints=[];
  const motion=freightRouteMotion(equipment.transferRoute,equipment.feeder.control);
  for(const seg of equipment.transferRoute.segments){
    const n=Math.max(1,Math.ceil(seg.length_m/.45));
    for(let i=0;i<n;i++)routePoints.push(motion.pose(seg.s_m+i*seg.length_m/n).slice(0,2));
    routePoints.push(seg.end_pose.slice(0,2));
  }
  const path=new T.Line(new T.BufferGeometry().setFromPoints(routePoints.map(([x,y])=>new T.Vector3(x,y,.021))),
    new T.LineDashedMaterial({color:0xfecea0,dashSize:.29,gapSize:.23,transparent:true,opacity:.83}));
  path.computeLineDistances();root.add(path);
  function update(next){
    state=next;
    const rows=state?.custody??[],ids=new Set(rows.map(r=>r.unit_id));
    const followed=rows.find(item=>item.unit_id===state.active_unit_id);
    if(followed){
      const title=followed.unit_id+" · "+followed.slot_id,eta=Number.isFinite(followed.eta_s)?" in "+Math.ceil(followed.eta_s)+" s":"";
      const status=followed.owner+" · "+followed.eta_label+eta;
      if(address.textContent!==title)address.textContent=title;
      if(nextEvent.textContent!==status)nextEvent.textContent=status;
    }
    for(const [id,b] of pins)if(!ids.has(id)){b.remove();pins.delete(id);}
    for(const [id,g] of goods)if(!ids.has(id)){g.group.removeFromParent();goods.delete(id);}
    path.visible=Boolean(rows.length);
    root.visible=Boolean((rows.length || window.loadWiseFreightRoad?.mode==="parked") && document.body.dataset.fleet==="true");
    if(!rows.length)return;
    const feeder=state.feeder;
    truck.body.visible=Boolean(feeder&&[feeder.x_m,feeder.y_m,feeder.yaw_rad,feeder.fork_top_m].every(Number.isFinite));
    if(truck.body.visible)truck.pose(feeder);
    const top=state.lift?.top_m??0;lift.position.set(layout.inlet_x_m,layout.inlet_y_m,top);
    for(const ram of rams){ram.visible=top>.05;ram.position.z=top/2;ram.scale.z=top;}
    const secured=new Set(state.slots.filter(p=>p.loaded).map(p=>p.unit_id));
    for(const item of rows){
      moveGoods(item,secured.has(item.unit_id));
      let button=pins.get(item.unit_id);
      if(!button){
        button=document.createElement("button");button.type="button";button.className="freightCargoPin";
        button.dataset.cargo=item.unit_id;button.setAttribute("aria-haspopup","dialog");
        button.hidden=true;button.onclick=()=>window.factoryWorkcells.focusCargo(item.unit_id);
        pins.set(item.unit_id,button);map.append(button);
      }
      const selected=item.unit_id===state.active_unit_id;
      button.classList.toggle("selected",selected);
      const label=selected?item.slot_id+" · "+item.owner:item.slot_id;
      if(button.textContent!==label)button.textContent=label;
      const title=item.unit_id+" · "+item.owner+" · "+(item.eta_label??item.stage);
      if(button.title!==title){button.title=title;button.setAttribute("aria-label","Track "+title);}
    }
  }
  function pin(visible){
    const rows=state?.custody??[];
    root.visible=Boolean((rows.length || window.loadWiseFreightRoad?.mode==="parked")&&visible);
    trace.hidden=!(rows.length&&visible);map.classList.toggle("hasFreightTrace",!trace.hidden);
    const placed=[];
    for(const item of [...rows].sort((a,b)=>Number(b.unit_id===state.active_unit_id)-Number(a.unit_id===state.active_unit_id))){
      const button=pins.get(item.unit_id),xyz=item.position_xyz_m;
      const pos=visible&&xyz?.every(Number.isFinite)?project(xyz[0],xyz[1],xyz[2]+.22):null;
      button.hidden=!pos||pos[0]<0||pos[1]<0||pos[0]>map.clientWidth||pos[1]>map.clientHeight;
      if(button.hidden)continue;
      const w=button.offsetWidth,h=button.offsetHeight,left=Math.min(map.clientWidth-w-3,Math.max(3,pos[0]-w/2));
      let top=Math.min(map.clientHeight-h-2,Math.max(2,pos[1]-h-8));
      for(const r of placed)if(left<r.x+r.w+3&&left+w+3>r.x&&top<r.y+r.h+2&&top+h+2>r.y)
        top=r.y-h-3>=2?r.y-h-3:r.y+r.h+3;
      button.style.left=left+"px";button.style.top=top+"px";placed.push({x:left,y:top,w,h});
    }
  }
  function plan(ctx,xy,scale){
    const parked=window.loadWiseFreightRoad?.mode==="parked";
    if(!state?.custody?.length&&!parked)return;
    ctx.save();
    if(state?.custody?.length){
      ctx.beginPath();for(const [i,p] of routePoints.entries())ctx[i?"lineTo":"moveTo"](...xy(...p));
      ctx.setLineDash([5,4]);ctx.lineWidth=1.5;ctx.strokeStyle="#9b6338";ctx.stroke();ctx.setLineDash([]);
    }
    function plate(x,y,a,u,v,w,d,fill){
      ctx.beginPath();
      for(const [i,[fx,fy]] of [[-1,-1],[1,-1],[1,1],[-1,1]].entries()){
        const dx=u+fx*w/2,dy=v+fy*d/2;
        ctx[i?"lineTo":"moveTo"](...xy(x+dx*Math.cos(a)-dy*Math.sin(a),y+dx*Math.sin(a)+dy*Math.cos(a)));
      }
      ctx.closePath();ctx.fillStyle=fill;ctx.fill();ctx.lineWidth=.75;ctx.strokeStyle="#263b37";ctx.stroke();
    }
    const [x_m,y_m,yaw_rad]=equipment.transferRoute.west_pose;
    const f=state?.feeder??(parked?{x_m,y_m,yaw_rad}:null);
    if(f&&truck.body.visible){
      const v=equipment.feeder.vehicle,heel=v.fork.heel_x_m,bodyLength=v.length_m/2+heel;
      plate(f.x_m,f.y_m,f.yaw_rad,-v.length_m/2+bodyLength/2,0,bodyLength,v.width_m,"#e9e0cc");
      for(const cy of v.fork.center_y_m)plate(f.x_m,f.y_m,f.yaw_rad,heel+v.fork.length_m/2,cy,v.fork.length_m,v.fork.width_m,"#c28646");
    }
    for(const item of state?.custody??[])if(goods.get(item.unit_id)?.group.visible)
      plate(...item.position_xyz_m.slice(0,2),item.yaw_rad??0,0,0,item.size_m[0],item.size_m[1],"#c8a47d");
    ctx.restore();
  }
  return {update,pin,plan};
};
