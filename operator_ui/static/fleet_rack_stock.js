/* Shipping F cartons use the registered optical instances of the two north racks.
   A pick request identifies stock. A linked route can bring a vehicle to Shipping F. */
function installFleetRackStock({T,world,reg,shipping,camera,focusRack,project,render,floorLiftReferenceM,isActive,section,actor,openShipping,admitApproach,prepareApproach}){
  const $=id=>document.getElementById(id),map=$("map");
  const registry=registerShippingRackStock(T,reg,shipping);
  const items=registry.items,byId=new Map(items.map(row=>[row.id,row]));
  if(reg&&typeof applyFleetCartonFinish==="function")applyFleetCartonFinish(T,items,world,shipping.site.fixtures);
  const heightReference=floorLiftReferenceM;
  if(!Number.isFinite(heightReference)||heightReference<=0)throw Error("Missing measured E vehicle-lift reference");
  const panel=document.createElement("section");panel.id="fleetRackStock";panel.setAttribute("aria-label","Shipping F rack inventory");
  panel.innerHTML=`<header><h3>Shipping F stock</h3><small>Scenario inventory</small></header>
    <div class="stockFields"><label>Rack<select id="fleetStockRack"></select></label>
    <label>Shelf level<select id="fleetStockTier"></select></label>
    <label>Carton<select id="fleetStockItem"></select></label>
    <button type="button" id="fleetStockDetail" disabled>Inspect carton</button></div>
    <p id="fleetStockLocation"></p><p id="fleetStockReach"></p><div class="stockActions">
    <button type="button" id="fleetStockPick">Request pick</button>
    <button type="button" id="fleetStockApproach" hidden>Plan vehicle approach</button></div>
    <p id="fleetStockMessage" role="status"></p><ul id="fleetStockRequests" aria-label="Pick requests"></ul>`;
  $("fleetMapFocus").after(panel);
  const rack=$("fleetStockRack"),tier=$("fleetStockTier"),box=$("fleetStockItem"),
    zoom=$("fleetStockZoom"),pick=$("fleetStockPick"),approach=$("fleetStockApproach"),list=$("fleetStockRequests");
  for(const key of new Set(items.map(i=>i.rack_id)))rack.add(new Option(items.find(i=>i.rack_id===key).rack,key));
  for(const level of [...new Set(items.map(i=>i.level))].sort((a,b)=>a-b))tier.add(new Option(String(level),String(level)));
  let selected=null,source=null,serial=0,requests=[],activeView=false,lens="section";
  const tag=document.createElement("span");tag.id="fleetStockTag";tag.setAttribute("aria-hidden","true");tag.hidden=true;map.append(tag);
  function setLens(value){
    lens=value;
    if(value==="section"){delete document.body.dataset.fleetStockLens;tag.hidden=true;}
    else document.body.dataset.fleetStockLens=value;
  }
  const marker=new T.LineSegments(new T.EdgesGeometry(new T.BoxGeometry(1,1,1)),new T.LineBasicMaterial({color:0xffc16d,toneMapped:false}));
  marker.name="Selected Shipping F carton";marker.visible=false;world.add(marker);
  const ray=new T.Raycaster();
  function options(){
    box.replaceChildren(new Option("Choose carton",""),...items.filter(i=>i.rack_id===rack.value&&i.level===+tier.value)
      .map(i=>new Option("Bay "+i.bay,i.id)));
    box.value=selected||"";
  }
  function coords(i){
    return {id:i.id,rack:i.rack,rack_id:i.rack_id,level:i.level,bay:i.bay,center_xyz_m:[...i.center_xyz_m],
      size_m:[...i.size_m],bottom_m:i.bottom_m,native_pickup:false,above_reference:i.bottom_m>heightReference};
  }
  function select(id,method){
    selected=byId.has(id)?id:null;source=selected?method:null;
    const i=byId.get(selected);
    if(i){rack.value=i.rack_id;tier.value=String(i.level);marker.position.fromArray(i.center_xyz_m);
      marker.scale.fromArray(i.size_m).multiplyScalar(1.025);}
    options();sync();render();
  }
  function frameRack(){
    const rows=items.filter(i=>i.rack_id===rack.value),n=rows.length;
    if(n){setLens("rack");focusRack([0,1,2].map(k=>rows.reduce((sum,i)=>sum+i.center_xyz_m[k],0)/n),.14);}
  }
  zoom.onclick=frameRack;
  function inspectCarton(){const i=byId.get(selected);if(i){setLens("carton");focusRack(i.center_xyz_m.slice(),.042);}}
  $("fleetStockDetail").onclick=inspectCarton;
  rack.onchange=()=>{select(null,null);frameRack();};
  tier.onchange=()=>select(null,null);
  box.onchange=()=>{select(box.value,"list");if(lens==="carton"){if(selected)inspectCarton();else frameRack();}};
  const liveRequest=()=>requests.find(r=>r.carton_id===selected&&r.status!=="Cancelled");
  function reason(){
    if(!selected)return "Choose a carton on the rack or from the list.";
    if(liveRequest())return "A pick request already holds this carton.";
    return "";
  }
  function approachReason(r){
    const a=actor();
    if(!r||r.vehicle!==a.id)return "Select the assigned vehicle to prepare its approach.";
    if(r.status!=="Queued")return "";
    if(a.station==="shipping")return "Vehicle is already at Shipping F.";
    if(a.load)return "Unload this vehicle before an empty approach.";
    if(a.handling||a.plan||["Waiting","Requesting"].includes(a.state))return "Vehicle is busy.";
    if(!admitApproach())return "No approved approach to Shipping F for this vehicle and gate state.";
    return "";
  }
  function sync(history){
    if(history)for(const r of requests){
      const matches=history.filter(j=>j.manifest?.stock_pick?.request_id===r.id);
      const j=matches.at(-1);if(!j)continue;
      r.order=j.order;r.route_seq=j.seq;
      r.status=j.arrived_at!==undefined?"At Shipping F":j.cancelled_at!==undefined?"Route cancelled":
        j.decision==="ADMIT"?"Approaching Shipping F":"Route held";
    }
    activeView=isActive()&&section()==="F";
    if(!activeView&&lens!=="section")setLens("section");
    panel.hidden=zoom.hidden=!activeView;marker.visible=activeView&&!!selected&&$("diagram").hidden;
    if(!activeView)return;
    const i=byId.get(selected),a=actor(),r=liveRequest();$("fleetStockDetail").disabled=!i;
    $("fleetStockLocation").textContent=i?i.id+" · Shelf level "+i.level+" · Bay "+i.bay+" · Carton base "+i.bottom_m.toFixed(2)+" m":"";
    $("fleetStockReach").textContent=!i?"":i.bottom_m>heightReference?
      "Native pickup unavailable. This carton is above the "+heightReference.toFixed(2)+" m deck demonstrated at Outbound E.":
      "Native pickup unavailable. Shipping F has no verified loose-carton handling trial.";
    pick.disabled=!!reason();pick.textContent=r?"Pick requested":"Request pick";
    const allowed=r&&!approachReason(r)&&r.status==="Queued";
    approach.hidden=!allowed;
    $("fleetStockMessage").textContent=r?r.vehicle_name+" · "+r.status+". "+(allowed?"Plan an empty approach, then send the order.":approachReason(r)||"Carton collection is unconfirmed."):
      reason()||"Queue this carton for "+a.name+". Collection is a separate handling task.";
    list.replaceChildren(...requests.filter(q=>q.status!=="Cancelled").map(q=>{
      const li=document.createElement("li");li.dataset.request=q.id;
      const name=document.createElement("button");name.type="button";name.textContent=q.carton_id;
      name.setAttribute("aria-label","Inspect requested carton "+q.carton_id);
      name.onclick=()=>{select(q.carton_id,"list");frameRack();};
      const label=document.createElement("span");label.textContent=q.vehicle_name+" · "+q.status;li.append(name,label);
      if(q.status==="Queued"){
        const cancel=document.createElement("button");cancel.type="button";cancel.textContent="Cancel request";
        cancel.onclick=()=>{q.status="Cancelled";sync();};li.append(cancel);
      }return li;
    }));
  }
  pick.onclick=()=>{
    if(reason())return;
    const i=byId.get(selected),a=actor();requests.push({id:"P"+(++serial),carton_id:i.id,rack_id:i.rack_id,
      level:i.level,bay:i.bay,center_xyz_m:[...i.center_xyz_m],vehicle:a.id,vehicle_name:a.name,status:"Queued",
      pickup_confirmed:false,order:null,route_seq:null});
    sync();
  };
  approach.onclick=()=>{const r=liveRequest();if(r&&r.status==="Queued"&&!approachReason(r))prepareApproach(r.carton_id);};
  function attach(ticket){
    const r=requests.find(q=>q.vehicle===ticket.vehicle_id&&q.carton_id===ticket.reference&&q.status==="Queued");
    if(r&&ticket.station_id==="shipping"&&ticket.cargo_id==="travel")ticket.stock_pick={
      request_id:r.id,carton_id:r.carton_id,rack_id:r.rack_id,level:r.level,bay:r.bay,center_xyz_m:[...r.center_xyz_m],scope:"approach only"};
  }
  function planHit(x,y){
    const rows=items.filter(i=>i.level===+tier.value);
    return rows.find(i=>{
      const [cx,cy]=i.center_xyz_m,[w,d]=i.size_m,p=project(cx-w/2,cy+d/2),q=project(cx+w/2,cy-d/2);
      return p&&q&&x>=p[0]&&x<=q[0]&&y>=p[1]&&y<=q[1];
    });
  }
  function meshHit(x,y){
    if(!camera||!reg)return null;
    const view=camera();
    ray.setFromCamera(new T.Vector2(x/map.clientWidth*2-1,1-y/map.clientHeight*2),view);
    ray.near=view.isOrthographicCamera?view.near:0;
    ray.far=Infinity;
    const hit=ray.intersectObjects(registry.meshes,false).find(h=>registry.lookup(h.object,h.instanceId));
    if(!hit)return null;
    const item=registry.lookup(hit.object,hit.instanceId);
    // A tap lands on the first visible solid surface. This excludes cartons
    // behind shelves, the door frame, other stock or a passing vehicle.
    const solids=[];world.traverseVisible(o=>{if(o.isMesh&&o!==marker)solids.push(o);});
    ray.far=Math.max(0,hit.distance-.003);
    const covered=ray.intersectObjects(solids,false).some(h=>registry.lookup(h.object,h.instanceId)!==item);
    ray.far=Infinity;return covered?null:item;
  }
  let down=null;
  map.addEventListener("pointerdown",e=>{
    down=e.isPrimary&&e.button===0&&e.target.matches("canvas")?[e.clientX,e.clientY]:null;
  });
  map.addEventListener("pointercancel",()=>{down=null;});
  map.addEventListener("pointerup",e=>{
    const p=down;down=null;
    if(!isActive()||!p||!e.isPrimary||Math.hypot(e.clientX-p[0],e.clientY-p[1])>5)return;
    const r=map.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;
    const plan=!$("diagram").hidden;
    if(plan&&section()!=="F")return;
    const hit=plan?planHit(x,y):meshHit(x,y);
    if(!hit)return;
    if(section()!=="F")openShipping();
    select(hit.id,plan?"plan":"mesh");
  });
  function drawPlan(ctx,projection,scale){
    marker.visible=false;
    if(!activeView)return;
    ctx.save();
    for(const i of items.filter(v=>v.level===+tier.value)){
      const [x,y]=projection(...i.center_xyz_m),[w,h]=i.size_m.map(v=>v*scale);
      ctx.fillStyle=i.id===selected?"#f3bd75":"#aa8865";ctx.strokeStyle=i.id===selected?"#fff1c5":"#42392c";
      ctx.lineWidth=i.id===selected?2:1;ctx.fillRect(x-w/2,y-h/2,w,h);ctx.strokeRect(x-w/2,y-h/2,w,h);
    }ctx.restore();
  }
  function inspection(){
    const row=i=>({...coords(i),screen_xy:project(...i.center_xyz_m)});
    return {selected,source,lens,item:selected?row(byId.get(selected)):null,items:items.map(row),
      eligible:!!selected&&!reason(),requests:requests.map(q=>({...q,center_xyz_m:[...q.center_xyz_m]}))};
  }
  function positionTag(){
    const i=byId.get(selected);
    if(!activeView||!i){tag.hidden=true;return;}
    const [x,y,z]=i.center_xyz_m,[w,d,h]=i.size_m,p=project(x-w*.48,y-d*.50,z+h*.52);
    if(!p||p[0]<0||p[1]<20||p[0]>map.clientWidth||p[1]>map.clientHeight){tag.hidden=true;return;}
    if(tag.textContent!==i.id)tag.textContent=i.id;
    tag.hidden=false;tag.style.left=Math.max(3,Math.min(map.clientWidth-tag.offsetWidth-3,p[0]))+"px";tag.style.top=p[1]+"px";
  }
  function openItem(id){if(!byId.has(id))return;select(id,"link");inspectCarton();}
  for(const b of document.querySelectorAll("[data-mode]"))b.addEventListener("click",()=>{sync();render();});
  options();sync();
  return {attach,sync,drawPlan,inspection,positionTag,openItem,reset:()=>{requests=[];serial=0;select(null,null);}};
}
