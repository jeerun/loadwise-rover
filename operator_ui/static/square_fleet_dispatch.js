/* Routes are the actual QNX journal. All timings and occupancy below belong to the browser. */
function squareFleetSchedule(site,cases,inventory,runId){
  const stations=new Map(site.stations.map(s=>[s.id,s])),nodes=new Map(site.nodes.map(n=>[n.id,n.xy_m]));
  const specs=[
    {id:"carrier",kind:"carrier",code:"CV1",name:"Endurance 01",origin:"dispatch",asset:"carrier_f",speed:1.15,color:"#f3ab5c"},
    {id:"forklift",kind:"forklift",code:"FL1",name:"Forklift 01",origin:"packing",asset:"forklift_d",speed:.93,color:"#6dd1bf"},
    {id:"scout",kind:"scout",code:"SC1",name:"Service Scout",origin:"service",asset:"scout_c",speed:1.05,color:"#97b7fa"},
    {id:"forklift-2",kind:"forklift",code:"FL2",name:"Forklift 02",origin:"storage",asset:"forklift_d",speed:.93,color:"#d8a5ef"},
    {id:"carrier-2",kind:"carrier",code:"CV2",name:"Endurance 02",origin:"conveyor",asset:"carrier_f",speed:1.15,color:"#efcf77"}
  ];
  const actors=new Map();let clock=0,serial=0,history=[];
  function reset(){
    clock=0;serial=0;history=[];actors.clear();
    for(const s of specs){
      const part=inventory.find(x=>x.id===s.asset),box=part.envelope_m;
      actors.set(s.id,{...s,station:s.origin,xy:nodes.get(stations.get(s.origin).node).slice(),angle:0,
        radius:Math.hypot(box[0],box[1])*.5+.06,state:"Ready",job:null,plan:null,waitFor:null});
    }
  }
  function record(id,destination,opened){
    const a=actors.get(id);
    return cases.find(c=>c.vehicle===a.kind&&c.origin_station===a.station&&c.destination===destination&&
      c.door_open===opened&&!c.closed_edges.length&&c.input_age_ms===0);
  }
  function position(s,t){
    const fraction=Math.max(0,Math.min(1,(t-s.t0)/(s.t1-s.t0)));
    return [s.a[0]+fraction*(s.b[0]-s.a[0]),s.a[1]+fraction*(s.b[1]-s.a[1])];
  }
  function itinerary(a,start){
    let t=start;const seg=[];
    for(let i=1;i<a.job.route.xy_m.length;i++){
      const p=a.job.route.xy_m[i-1],q=a.job.route.xy_m[i],length=Math.hypot(q[0]-p[0],q[1]-p[1]);
      seg.push({a:p,b:q,t0:t,t1:t+length/a.speed,edge:a.job.route.edge_ids[i-1],from:a.job.route.waypoints[i-1],to:a.job.route.waypoints[i]});
      t+=length/a.speed;
    }
    return seg;
  }
  function timeline(a,plan,end){
    if(!plan?.length)return [{a:a.xy,b:a.xy,t0:clock,t1:end}];
    const first=plan[0],last=plan.at(-1),out=plan.filter(s=>s.t1>clock);
    if(first.t0>clock)out.unshift({a:first.a,b:first.a,t0:clock,t1:first.t0});
    if(end>last.t1)out.push({a:last.b,b:last.b,t0:Math.max(last.t1,clock),t1:end});
    return out;
  }
  // The minimum relative distance of two linear centre trajectories is analytic
  // over their common interval. Discs circumscribe the complete surveyed footprints
  // at all yaw angles, including a turn in place at an aisle corner.
  function intersects(a,b,gap){
    const start=Math.max(clock,a.t0,b.t0),end=Math.min(a.t1,b.t1);
    if(start>end)return false;
    const p=position(a,start),q=position(b,start),p1=position(a,end),q1=position(b,end);
    const dx=p[0]-q[0],dy=p[1]-q[1],vx=p1[0]-q1[0]-dx,vy=p1[1]-q1[1]-dy;
    const len=vx*vx+vy*vy,frac=len?Math.max(0,Math.min(1,-(dx*vx+dy*vy)/len)):0;
    return Math.hypot(dx+frac*vx,dy+frac*vy)<gap;
  }
  function reserve(a){
    const others=[...actors.values()].filter(b=>b!==a);
    const destination=a.job.route.xy_m.at(-1);
    for(const b of others){
      const stop=b.plan?.at(-1).b||b.xy;
      if(Math.hypot(destination[0]-stop[0],destination[1]-stop[1])<a.radius+b.radius){
        a.waitFor=b.id;a.state="Waiting";return;
      }
    }
    const latest=Math.max(clock,...others.map(b=>b.plan?.at(-1).t1||clock));
    for(let start=clock;start<=latest+1;start+=.5){
      const plan=itinerary(a,start),end=Math.max(latest,plan.at(-1).t1)+1,own=timeline(a,plan,end);
      const blocker=others.find(b=>{
        const other=timeline(b,b.plan,end);
        return own.some(x=>other.some(y=>intersects(x,y,a.radius+b.radius)));
      });
      if(!blocker){a.plan=plan;a.state=start>clock?"Waiting":"Moving";if(start===clock)a.waitFor=null;return;}
      a.waitFor=blocker.id;
    }
    a.state="Waiting";
  }
  function dispatch(id,destination,opened=true,live=null,ticket=null){
    const a=actors.get(id);
    if(!a||!stations.has(destination)||a.plan||a.job&&a.state==="Waiting"||a.station===destination)return false;
    const archived=record(id,destination,opened);if(!live&&!archived)return false;
    const c=live||{...archived,run_id:runId,mode:"RECORDED_QNX"};
    if(live){
      if(c.mode!=="LIVE_QNX"||!Number.isInteger(c.seq)||!c.run_id||c.vehicle!==a.kind||c.origin_station!==a.station||
        c.destination!==destination||!["ADMIT","HOLD"].includes(c.decision))throw Error("Unmatched live route");
      if(c.decision==="ADMIT"&&(c.waypoints[0]!==stations.get(a.station).node||c.waypoints.at(-1)!==stations.get(destination).node||
        !c.waypoints.every((n,i)=>nodes.has(n)&&c.xy_m[i]?.every((v,j)=>v===nodes.get(n)[j]))||
        c.edge_ids.length!==c.waypoints.length-1||!c.edge_ids.every((edge,i)=>site.edges.some(e=>e.id===edge&&
          [e.a,e.b].includes(c.waypoints[i])&&[e.a,e.b].includes(c.waypoints[i+1])&&c.waypoints[i]!==c.waypoints[i+1]))))throw Error("Unregistered live waypoints");
    }
    a.job={ordinal:++serial,route:c,manifest:ticket};a.waitFor=null;
    history.push({order:serial,vehicle:id,from:a.station,to:destination,seq:c.seq,decision:c.decision,mode:live?"LIVE_QNX":"RECORDED_QNX",run_id:c.run_id||null,manifest:ticket,requested_at:clock});
    if(c.decision==="HOLD"){a.state="QNX hold";return true;}
    if(c.decision!=="ADMIT"||c.xy_m.length<2||c.xy_m.length!==c.waypoints.length)throw Error("Invalid recorded route");
    a.state="Waiting";reserve(a);return true;
  }
  function update(dt){
    if(!Number.isFinite(dt)||dt<0)throw Error("Invalid fleet clock");
    clock+=dt;
    for(const a of actors.values()){
      const plan=a.plan;if(!plan)continue;
      if(clock<plan[0].t0)continue;
      a.waitFor=null;
      const s=plan.find(segment=>clock<=segment.t1);
      if(s){a.state="Moving";a.xy=position(s,clock);a.angle=Math.atan2(s.b[1]-s.a[1],s.b[0]-s.a[0]);}
      else{
        a.xy=plan.at(-1).b.slice();a.station=a.job.route.destination;a.plan=null;a.state="Arrived";
        history.find(h=>h.order===a.job.ordinal).arrived_at=plan.at(-1).t1;
      }
    }
    for(const a of [...actors.values()].filter(b=>b.state==="Waiting"&&!b.plan).sort((a,b)=>a.job.ordinal-b.job.ordinal))reserve(a);
  }
  function cancel(id){
    const a=actors.get(id);
    if(!a||a.state!=="Waiting"||a.plan)return false;
    history.find(h=>h.order===a.job.ordinal).cancelled_at=clock;
    a.job=null;a.waitFor=null;a.state="Ready";return true;
  }
  function snapshot(){
    return {time_s:clock,vehicles:[...actors.values()].map(a=>({id:a.id,kind:a.kind,station:a.station,xy:a.xy.slice(),heading_rad:a.angle,
      state:a.state,target:a.job?.route.destination||null,seq:a.job?.route.seq||null,decision:a.job?.route.decision||null,
      reason:a.job?.route.reason||null,manifest:a.job?.manifest||null,authority:a.job?(a.job.route.mode||"RECORDED_QNX"):null,run_id:a.job?.route.run_id||null,wait_for:a.waitFor,radius_m:a.radius,
      start_s:a.plan?.[0].t0??null,end_s:a.plan?.at(-1).t1??null,waypoints:a.job?.route.waypoints||[]})),
      history:history.map(h=>({...h}))};
  }
  reset();return {actors,dispatch,update,record,reset,cancel,snapshot};
}

function installSquareFleet({T,world,reg,site,shipping,cases,runId,render,project,fit,photo}){
  const $=id=>document.getElementById(id),btn=$("fleetMode"),panel=$("fleetPanel"),map=$("map");
  const inventory=shipping.squareFleet.inventory.equipment,model=squareFleetSchedule(site,cases,inventory,runId);
  const stations=new Map(site.stations.map(s=>[s.id,s])),nodes=new Map(site.nodes.map(n=>[n.id,n.xy_m]));
  const stage=new T.Group(),rigs=new Map(),buttons=new Map(),pins=new Map(),trails=new Map(),hiddenOriginals=new Map();
  stage.name="Dispatch session · browser trajectories";stage.visible=false;
  let active=false,selected="carrier",destination="shipping",paused=false,rate=1,last=0,raf=0,rendered="",generation=0;
  const requesting=new Set();
  const info=()=>({...model.snapshot(),active,paused,rate,selected,destination,physical_motion_source:"browser kinematics",
    route_source:runId,mode:$("diagram").hidden?"orbit":"plan",rendered_bodies:Object.fromEntries([...rigs].map(([id,body])=>[id,
      {visible:stage.visible&&body.visible,xy:body.position.toArray().slice(0,2),mesh_parts:body.userData.meshCount}]))});
  function side(text){const el=document.createElement("option");el.textContent=text;return el;}
  panel.innerHTML='<p class="eyebrow">Operations / traffic desk</p><h2>Fleet dispatch</h2><div id="fleetRoster" role="group" aria-label="Select vehicle"></div><div class="fleetOrders"><label>Vehicle<select id="fleetVehicle"></select></label><label>Destination<select id="fleetDestination"></select></label><label>Surveyed shipping gate<select id="fleetDoor"><option value="open">Open</option><option value="closed">Closed</option></select></label><button id="fleetAssign">Dispatch vehicle</button><button id="fleetCancel" hidden>Cancel waiting order</button></div><output id="fleetStatus" aria-live="polite"></output><div class="fleetTransport"><button id="fleetShift">Run three jobs</button><button id="fleetPause">Pause</button><label>Clock <select id="fleetRate"><option value="1">1×</option><option value="4">4×</option><option value="12">12×</option></select></label><button id="fleetReset">Reset</button></div><p class="fleetNote">Routes use recorded QNX decisions. The browser moves the vehicles and reserves aisle space.</p><details><summary>Order history</summary><ol id="fleetHistory"></ol></details>';
  const style=document.createElement("style");style.textContent=`
    #fleetPanel{color:#e4e9df;background:#192520;border-top:3px solid #efb069;padding:14px 16px;min-width:0}
    #fleetPanel h2{font-size:25px;color:#f3f0e7}#fleetPanel .eyebrow{color:#a9b5af}#fleetPanel[hidden],#fleetLayer[hidden]{display:none}
    #fleetRoster{display:grid;gap:5px;margin:9px 0 14px}#fleetRoster button{display:grid;grid-template-columns:29px 1fr auto;gap:7px;align-items:center;text-align:left;background:#22302a;color:#e1e7de;border:1px solid #506154;padding:8px}
    #fleetRoster button[aria-pressed=true]{border-color:#ffca84;background:#344438}#fleetRoster b,.fleetCarPin b{color:var(--fleetColor)}
    #fleetRoster small{font:10px ui-monospace,monospace;color:#e9cda1}#fleetPanel label{display:grid;gap:4px;font:11px system-ui;color:#c9d3c7}
    #fleetPanel select{width:100%;padding:5px;background:#1e2d25;color:#f1f0e7;border:1px solid #627366;border-radius:2px}
    .fleetOrders{display:grid;grid-template-columns:1fr 1fr;gap:8px}.fleetOrders #fleetAssign{align-self:end;color:#171d17;background:#f4ba75;font-weight:650}
    #fleetStatus{display:block;min-height:32px;padding:10px 0;font:12px/1.45 system-ui;color:#ecd2a9}
    .fleetTransport{display:flex;gap:4px;align-items:center;flex-wrap:wrap}.fleetTransport label{display:flex!important;align-items:center}
    .fleetNote,#fleetHistory{font:11px/1.5 system-ui;color:#bcc9bf}#fleetHistory{padding-left:20px}#fleetPanel details{background:transparent;border:0;padding:0}
    #fleetLayer{position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:3}
    #fleetLayer button{position:absolute;pointer-events:auto;font:700 10px/1 ui-monospace,monospace;box-shadow:0 1px 3px #0009;white-space:nowrap}
    .fleetCarPin{transform:translate(-50%,calc(-100% - 7px));background:#1b2924;color:#fff;border-color:var(--fleetColor);padding:4px}
    .fleetStationPin{transform:translate(5px,3px);border:1px solid #73847b;background:#e0e5d6;color:#21332a;border-radius:50%;min-width:19px;height:19px;padding:0}
    .fleetStationPin[aria-pressed=true]{background:#ffbe6b;color:#151d17}
    body[data-fleet=true] .routeDesk,body[data-fleet=true] .cellDesk,body[data-fleet=true] #departmentSelector,body[data-fleet=true] #pins{display:none}
    @media(max-width:700px){body[data-fleet=true] #map{height:48dvh;min-height:250px}#fleetPanel .fleetOrders{grid-template-columns:1fr 1fr}
      #fleetLayer .fleetStationPin::after{content:"";position:absolute;inset:-7px}#fleetLayer .fleetCarPin{min-height:26px;min-width:34px;transform:translate(-65%,calc(-100% - 10px))}
      #fleetRoster{grid-template-columns:repeat(2,minmax(0,1fr))}#fleetRoster button{grid-template-columns:26px 1fr;gap:3px 6px;padding:5px}#fleetRoster small{grid-column:2}}
  `;document.head.append(style);
  const layer=document.createElement("div");layer.id="fleetLayer";layer.hidden=true;map.append(layer);
  function makeRig(a){
    const root=new T.Group();root.name="Mobile "+a.name;const origin=reg.equipment[a.asset];
    if(a.kind==="carrier"){
      const base=reg.binds.rover[shipping.runs[0].poses.link_order.rover.indexOf("base")],inv=base.matrixWorld.clone().invert();
      for(const src of reg.binds.rover){const c=src.clone(true);inv.clone().multiply(src.matrixWorld).decompose(c.position,c.quaternion,c.scale);root.add(c);}
    }else{const c=origin.clone(true);c.position.set(0,0,0);c.rotation.set(0,0,0);root.add(c);}
    root.userData.fleetVehicle=a.id;root.userData.meshCount=0;root.traverse(o=>{if(o.isMesh)root.userData.meshCount++;});
    stage.add(root);rigs.set(a.id,root);
    const path=new T.Line(new T.BufferGeometry(),new T.LineBasicMaterial({color:a.color,transparent:true,opacity:.8,depthTest:false}));
    path.renderOrder=5;stage.add(path);trails.set(a.id,path);
  }
  for(const a of model.actors.values()){
    const b=document.createElement("button");b.type="button";b.dataset.fleetVehicle=a.id;b.style.setProperty("--fleetColor",a.color);
    b.innerHTML="<b></b><span></span><small></small>";b.firstChild.textContent=a.code;b.children[1].textContent=a.name;
    b.onclick=()=>choose(a.id);$("fleetRoster").append(b);buttons.set(a.id,b);
    const o=side(a.name);o.value=a.id;$("fleetVehicle").append(o);
    const pin=document.createElement("button");pin.type="button";pin.dataset.fleetActor=a.id;pin.className="fleetCarPin";pin.style.setProperty("--fleetColor",a.color);
    pin.innerHTML="<b></b>";pin.firstChild.textContent=a.code;pin.setAttribute("aria-label","Select "+a.name);pin.onclick=()=>choose(a.id);layer.append(pin);pins.set(a.id,pin);
  }
  for(const s of site.stations){
    const pin=document.createElement("button");pin.type="button";pin.className="fleetStationPin";pin.dataset.fleetStation=s.id;
    pin.textContent=s.department;pin.setAttribute("aria-label","Set destination "+s.name);pin.onclick=()=>{if(s.id!==model.actors.get(selected).station){destination=s.id;paint(true);}};
    layer.append(pin);pins.set(s.id,pin);
  }
  function choose(id){selected=id;const a=model.actors.get(id);if(a.station===destination)destination=site.stations.find(s=>s.id!==a.station).id;paint(true);}
  const orders=typeof installSquareFleetOrders==="function"?installSquareFleetOrders({panel,site,units:[...model.actors.values()],shipping,changed:()=>paint(true)}):null;
  function paint(force=false){
    const a=model.actors.get(selected),opened=$("fleetDoor").value==="open";
    if(a.station===destination)destination=site.stations.find(s=>s.id!==a.station).id;
    const c=model.record(selected,destination,opened);
    const sig=JSON.stringify([...model.actors.values()].map(v=>[v.state,v.station,v.waitFor,v.job?.ordinal]))+selected+destination+opened+paused;
    if(!force&&sig===rendered)return;rendered=sig;
    for(const v of model.actors.values()){
      const b=buttons.get(v.id);b.setAttribute("aria-pressed",String(v.id===selected));
      b.lastChild.textContent=v.state+(v.waitFor?" · "+model.actors.get(v.waitFor).code:"");
      const ticket=v.job?.manifest;
      const abbrev=ticket?stations.get(v.job.route.destination).department+(ticket.shelf_level==="raised"?"↑":ticket.shelf_level==="low"?"↓":""):"";
      pins.get(v.id).firstChild.textContent=v.code+(abbrev?" · "+abbrev:"");
      const desc=v.name+" · "+v.state+(ticket?" · "+ticket.cargo_label+" · "+ticket.target_label:"");
      b.setAttribute("aria-label",desc);pins.get(v.id).setAttribute("aria-label","Select "+desc);pins.get(v.id).title=desc;
      const path=trails.get(v.id);
      if(path){const line=v.job?.route.xy_m||[];path.visible=line.length>1&&!!v.plan;
        if(path.userData.order!==v.job?.ordinal&&line.length){path.geometry.dispose();path.geometry=new T.BufferGeometry().setFromPoints(line.map(([x,y])=>new T.Vector3(x,y,.055)));path.userData.order=v.job?.ordinal;}}
    }
    $("fleetVehicle").value=selected;$("fleetDestination").replaceChildren(...site.stations.filter(s=>s.id!==a.station).map(s=>{const o=side(s.department+" · "+s.name);o.value=s.id;return o;}));
    if(a.station===destination)destination=$("fleetDestination").value;$("fleetDestination").value=destination;
    const blocked=!!a.plan||a.state==="Waiting";
    orders?.sync(a,stations.get(destination),blocked||requesting.has(a.id));
    const proposed=orders?.manifest(a,stations.get(destination));
    $("fleetAssign").disabled=blocked||!c||requesting.has(a.id)||proposed?.ok===false;$("fleetCancel").hidden=!(a.state==="Waiting"&&!a.plan);
    const intent=a.job?.route;
    $("fleetStatus").textContent=(a.state==="Live hold"?"Live QNX unavailable. Vehicle held. ":a.state==="Requesting"?"Awaiting live QNX. ":
      a.state==="QNX hold"?"QNX held this order · "+intent.reason.replaceAll("_"," ").toLowerCase()+". ":
      a.state==="Waiting"?"Waiting for "+(a.waitFor?model.actors.get(a.waitFor).name:"the reserved aisle")+". ":
      a.state==="Moving"?"En route to "+stations.get(intent.destination).name+". ":
      a.state==="Arrived"?"Arrived at "+stations.get(a.station).name+". ":"At "+stations.get(a.station).name+". ")+
      (a.state==="Live hold"||a.state==="Requesting"?"":blocked||a.state==="QNX hold"?(intent.mode==="LIVE_QNX"?"Live QNX #":"Recorded QNX #")+intent.seq+" · "+intent.decision:
       c?"Selected route · QNX #"+c.seq+" "+c.decision:"Choose another destination.");
    for(const s of site.stations)pins.get(s.id).setAttribute("aria-pressed",String(s.id===destination));
    $("fleetPause").textContent=paused?"Resume":"Pause";
    const h=model.snapshot().history;$("fleetHistory").replaceChildren(...h.slice(-12).reverse().map(v=>{const item=document.createElement("li");item.textContent=model.actors.get(v.vehicle).code+" · "+stations.get(v.from).department+" → "+stations.get(v.to).department+" · QNX #"+v.seq+" "+v.decision+(v.arrived_at!==undefined?" · arrived":v.cancelled_at!==undefined?" · cancelled":"");return item;}));
    orders?.renderOrders(h,[...model.actors.values()]);
  }
  function sync(){
    for(const a of model.actors.values()){
      const g=rigs.get(a.id);if(g){g.position.set(...a.xy,0);g.rotation.z=a.angle;}
    }
  }
  function positionPins(){
    if(!active)return;
    for(const [id,pin] of pins){
      const a=model.actors.get(id),p=a?a.xy:nodes.get(stations.get(id).node),xy=project(...p,a ? .7 : 0);
      pin.hidden=!xy||xy[0]<3||xy[1]<3||xy[0]>map.clientWidth-4||xy[1]>map.clientHeight-4;
      if(xy){pin.style.left=xy[0]+"px";pin.style.top=xy[1]+"px";}
    }
  }
  function drawPlan(ctx,projection,scale){
    if(!active)return;
    for(const a of model.actors.values()){
      if(a.plan){ctx.beginPath();a.job.route.xy_m.forEach((v,i)=>ctx[i?"lineTo":"moveTo"](...projection(...v)));
        ctx.strokeStyle=a.color;ctx.lineWidth=2;ctx.setLineDash([4,3]);ctx.stroke();ctx.setLineDash([]);}
      const [x,y]=projection(...a.xy),r=Math.max(4,a.radius*scale*.75);ctx.save();ctx.translate(x,y);ctx.rotate(-a.angle);
      ctx.fillStyle=a.color;ctx.strokeStyle="#11221b";ctx.lineWidth=1.3;ctx.beginPath();ctx.moveTo(r+2,0);ctx.lineTo(-r,-r*.61);ctx.lineTo(-r,r*.61);ctx.closePath();ctx.fill();ctx.stroke();ctx.restore();
    }
  }
  function animate(now){
    if(!active)return;
    const dt=last?Math.min((now-last)/1000,.10)*rate:0;last=now;
    if(!paused&&!document.hidden&&!$("pilot")?.open)model.update(dt);
    sync();paint();render();raf=requestAnimationFrame(animate);
  }
  function open(){
    if(active||photo)return;
    if(reg&&!rigs.size){reg.root.updateWorldMatrix(true,true);for(const a of model.actors.values())makeRig(a);world.add(stage);}
    if(reg)for(const o of [...reg.binds.rover,reg.equipment.forklift_d,reg.equipment.scout_c]){hiddenOriginals.set(o,o.visible);o.visible=false;}
    active=true;stage.visible=true;panel.hidden=false;layer.hidden=false;document.body.dataset.fleet="true";btn.setAttribute("aria-pressed","true");
    fit();sync();paint(true);last=0;raf=requestAnimationFrame(animate);
  }
  function close(){
    if(!active)return;active=false;cancelAnimationFrame(raf);stage.visible=false;panel.hidden=true;layer.hidden=true;
    for(const [o,visible] of hiddenOriginals)o.visible=visible;hiddenOriginals.clear();delete document.body.dataset.fleet;btn.setAttribute("aria-pressed","false");render();
  }
  async function order(id,to,door,preset=false){
    const a=model.actors.get(id),row=model.record(id,to,door);
    if(!row||a.plan||a.state==="Waiting"||requesting.has(id))return;
    const ticket=orders?.manifest(a,stations.get(to),{preset})||null;
    if(ticket?.ok===false)return;
    if(typeof window.squarePresenterRoute==="function"){
      const token=generation;requesting.add(id);a.state="Requesting";a.job=null;paint(true);
      try{
        const reply=await window.squarePresenterRoute(row);
        if(token!==generation)return;
        if(!reply||reply.mode!=="LIVE_QNX")throw Error("Live permit missing");
        model.dispatch(id,to,door,reply,ticket);
      }catch(e){if(token===generation){a.state="Live hold";a.job=null;}}
      finally{if(token===generation)requesting.delete(id);}
    }else model.dispatch(id,to,door,null,ticket);
    paint(true);render();
  }
  function assign(){return order(selected,destination,$("fleetDoor").value==="open");}
  btn.onclick=()=>{if(active){history.replaceState(null,"",location.pathname+location.search);close();}else{history.replaceState(null,"","#fleet");open();}};
  $("takeControl").addEventListener("click",close,{capture:true});$("floorCamera").addEventListener("click",close,{capture:true});
  $("fleetVehicle").onchange=e=>choose(e.target.value);$("fleetDestination").onchange=e=>{destination=e.target.value;paint(true);};$("fleetDoor").onchange=()=>paint(true);
  $("fleetAssign").onclick=assign;$("fleetCancel").onclick=()=>{model.cancel(selected);paint(true);};
  $("fleetShift").textContent="Dispatch five jobs";
  $("fleetShift").onclick=async()=>{const epoch=generation;for(const [id,to] of [["carrier","shipping"],["forklift-2","dispatch"],["forklift","storage"],["scout","packing"],["carrier-2","shipping"]]){
    if(epoch!==generation)return;await order(id,to,$("fleetDoor").value==="open",true);
  }};
  $("fleetPause").onclick=()=>{paused=!paused;last=0;paint(true);};$("fleetRate").onchange=e=>{rate=Number(e.target.value);};
  $("fleetReset").onclick=()=>{generation++;requesting.clear();model.reset();selected="carrier";destination="shipping";paused=false;rate=1;$("fleetRate").value="1";last=0;
    $("fleetDoor").value="open";for(const t of trails.values())delete t.userData.order;sync();paint(true);render();};
  window.squareFleetInspection=info;
  return {get active(){return active;},open,close,drawPlan,positionPins};
}
