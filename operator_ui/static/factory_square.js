(async function factorySquare(){
  "use strict";
  const $=id=>document.getElementById(id),T=THREE,area=$("map"),canvas=$("world"),plan=$("diagram");
  const raw=Uint8Array.from(atob($("records").textContent),b=>b.charCodeAt(0));
  const data=await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
  const site=data.site,shipping=data.shipping,cases=data.dispatch.cases,inventory=shipping.squareFleet.inventory.equipment;
  const depts=Object.fromEntries(site.departments.map(d=>[d.id,d])),stations=Object.fromEntries(site.stations.map(s=>[s.id,s]));
  const nodes=Object.fromEntries(site.nodes.map(n=>[n.id,n.xy_m])),edges=Object.fromEntries(site.edges.map(e=>[e.id,e]));
  const northShift=site.banks.find(b=>b.id==="receiving").translation_xy_m,geomBox={};
  for(const [key,g] of Object.entries(shipping.original.geometry)){
    const bb=new T.Box3(),point=new T.Vector3();
    for(let i=0;i<g.positions.length;i+=3)bb.expandByPoint(point.fromArray(g.positions,i));geomBox[key]=bb;
  }
  const northFootprints=[];
  for(const inst of shipping.original.instances){
    const b=geomBox[inst.geometry].clone().applyMatrix4(new T.Matrix4().fromArray(inst.matrix)),dim=b.getSize(new T.Vector3()),a=dim.x*dim.y;
    if(b.max.z<.07||b.min.z>3.3||a<.03||a>23||dim.z<.015)continue;
    northFootprints.push([b.min.x+northShift[0],b.max.x+northShift[0],b.min.y+northShift[1],b.max.y+northShift[1],b.max.z,
      /wood|kraft|carton/.test(shipping.original.materials[inst.material].name)]);
  }
  northFootprints.sort((a,b)=>a[4]-b[4]);
  const [xmin,xmax,ymin,ymax]=site.bounds_xy_m,mid=[(xmin+xmax)/2,(ymin+ymax)/2];
  const world=new T.Scene();
  const cam=new T.OrthographicCamera(-22,22,22,-22,.3,230);cam.up.set(0,0,1);
  const street=new T.PerspectiveCamera(40,1,.035,140);street.up.set(0,0,1);
  const railLens=new T.PerspectiveCamera(52,1,.035,140);railLens.up.set(0,0,1);
  const params=new URLSearchParams(location.search);
  let reg=null,gl=null,mode="orbit",active=null,selectedRecord=null,live=false,authority="RECORDED_QNX",dept=null,asset=null,focus=null,zoom=1,az=-.96,el=null,projection=null,lastState="";
  let streetView=false,drag=null,drawn=false,texturesReady=false,layoutPins={},routeGroup=new T.Group();
  const selectionHalo=new T.Group();
  let fleet=null,rail=null;
  const camera=()=>mode==="orbit"&&rail?.following?railLens:streetView&&mode==="orbit"?street:cam;
  T.DefaultLoadingManager.onLoad=()=>{texturesReady=true;render();};
  try{
    gl=new T.WebGLRenderer({canvas,alpha:true,antialias:true,powerPreference:"high-performance",preserveDrawingBuffer:true});
    gl.setClearColor(0x31453d,0);gl.outputColorSpace=T.SRGBColorSpace;gl.toneMapping=T.ACESFilmicToneMapping;gl.toneMappingExposure=.90;
    gl.setPixelRatio(Math.min(devicePixelRatio,2));gl.shadowMap.enabled=true;gl.shadowMap.type=T.PCFSoftShadowMap;
  }catch(e){mode="plan";texturesReady=true;document.querySelector("[data-mode=orbit]").disabled=true;}
  if(gl){
    world.environment=factoryShopLight(T);world.environmentIntensity=.52;world.add(new T.HemisphereLight(0xd2e9fa,0x6b6257,.72));
    const light=new T.DirectionalLight(0xffe8cc,2.82);light.position.set(mid[0]-17,mid[1]-30,33);light.target.position.set(...mid,0);
    light.shadow.mapSize.set(4096,4096);Object.assign(light.shadow.camera,{left:-33,right:33,top:33,bottom:-33,near:4,far:91});
    light.shadow.camera.updateProjectionMatrix();
    light.castShadow=true;light.shadow.normalBias=.007;light.shadow.bias=-.00010;world.add(light,light.target);
    reg=buildSquareFactory(T,world,site,shipping);routeGroup.visible=!params.has("photo");world.add(routeGroup,selectionHalo);
    applySquareCarrierFinish(T,reg.binds.rover,shipping.runs[0].poses.link_order.rover,shipping);
    reg.aisleFinish=finishSquareShippingAisle(T,world,site,shipping,reg);
    if(params.has("photo"))window.squarePhoto={scene:world,renderer:gl,camera:cam,bindings:reg};
  }
  function xyz(x,y,z=0){return new T.Vector3(x,y,z);}
  function selectOptions(id,rows,current){
    const element=$(id);element.replaceChildren(...rows.map(([value,label])=>{const o=document.createElement("option");o.value=value;o.textContent=label;return o;}));
    if(rows.some(v=>v[0]===current))element.value=current;return element.value;
  }
  function title(id){return String(id).replaceAll("_"," ").replaceAll("-"," ").replace(/^./,c=>c.toUpperCase());}
  function condition(c){
    const extra=c.closed_edges?.length?c.closed_edges.map(v=>title(v)).join(", ")+" closed":null;
    if(c.reason==="STALE_INPUT"||c.input_age_ms>1000)return "Expired survey · "+c.input_age_ms+" ms";
    if(c.input_age_ms>0)return "Survey age · "+c.input_age_ms+" ms";
    return (c.door_open?"Shipping door open":"Shipping door closed")+(extra?" · "+extra:"");
  }
  const routeDescriptors={ADMIT:"Route approved",HOLD:"Hold"};
  function updateRoutes(preserve){
    if(!cases.length){$("outcome").textContent="Commissioning layout";$("reason").textContent="Awaiting the registered QNX routing journal.";
      for(const id of ["vehicle","origin","destination","condition"])$(id).disabled=true;return;}
    const vehicles=Array.from(new Set(cases.map(c=>c.vehicle))).map(id=>[id,site.vehicles[id].name]);
    const v=selectOptions("vehicle",vehicles,preserve?.vehicle||$("vehicle").value);
    const vehicleCases=cases.filter(c=>c.vehicle===v);
    const origins=Array.from(new Set(vehicleCases.map(c=>c.origin_station))).map(k=>[k,stations[k].name]);
    const o=selectOptions("origin",origins,preserve?.origin_station||$("origin").value);
    const departing=vehicleCases.filter(c=>c.origin_station===o);
    const dests=Array.from(new Set(departing.map(c=>c.destination))).map(k=>[k,stations[k].name]);
    const d=selectOptions("destination",dests,preserve?.destination||$("destination").value);
    const choices=departing.filter(c=>c.destination===d).sort((a,b)=>Number(b.door_open)-Number(a.door_open)||a.closed_edges.length-b.closed_edges.length);
    const which=selectOptions("condition",choices.map(c=>[c.case,condition(c)]),preserve?.case||$("condition").value);
    selectedRecord=choices.find(c=>c.case===which);showDecision(selectedRecord);
  }
  function showDecision(record,isLive=false){
    active=record;live=isLive;authority=isLive?"LIVE_QNX":"RECORDED_QNX";
    const v=active.vehicle,o=active.origin_station,d=active.destination;
    $("decisionProvenance").textContent=(isLive?"Live QNX":"Recorded QNX")+" · command "+String(active.seq).padStart(3,"0");
    const granted=active.decision==="ADMIT",route=active.waypoints||[];$("verdict").dataset.held=String(!granted);
    $("permitGlyph").textContent=granted?"↗":"Ⅱ";$("outcome").textContent=routeDescriptors[active.decision]||title(active.decision);
    const reasons={INCOMPATIBLE:"This vehicle class is outside the station’s declared admission list.",
      INSUFFICIENT_WIDTH:"Available aisles cannot provide the requested side clearance.",AISLE_CLOSED:"Declared closures isolate the selected route.",
      DOOR_CLOSED:"The closed shipping door blocks the remaining route.",STALE_INPUT:"The survey exceeded the controller’s accepted age."};
    $("reason").textContent=granted?(!active.door_open&&o==="dispatch"&&d==="shipping"?"The closed gate sends this route via the east arcade.":"The route meets the aisle and vehicle clearance checks."):reasons[active.reason]||title(active.reason)+".";
    $("distance").textContent=granted?active.distance_m.toFixed(2)+" m":"—";$("clearance").textContent=granted?active.min_clearance_m.toFixed(2)+" m":"—";
    $("waypoints").textContent=granted?stations[o].name+" → "+stations[d].name+" · "+(route.length-1)+" aisle segments":
      "Requested journey · "+stations[o].name+" → "+stations[d].name;
    const vehicleWidth=site.vehicles[v].width_m,aisle=vehicleWidth+2*active.min_clearance_m;
    $("gauge").hidden=!granted;
    if(granted){$("clearTrack").children[1].style.width=(100*vehicleWidth/aisle)+"%";
      $("gaugeText").textContent=vehicleWidth.toFixed(2)+" / "+aisle.toFixed(2)+" m";}
    $("proof").textContent=[(isLive?active.run_id:data.dispatch.run_id)+" · QNX 8.0.0",authority+" · command "+active.seq,active.decision+" / "+active.reason,
      site.vehicles[v].name+" · "+vehicleWidth.toFixed(2)+" m width","Waypoints   "+(route.join(" → ")||"none"),
      isLive?"Guest decision   "+active.guest_decision_ns+" ns":"Native journal   "+data.dispatch.files["wire.json.gz"],
      isLive?"Acquisition   local QNX dispatch service":"Source   "+data.dispatch.source].join("\n");
    rebuildRoutes();render();
  }
  if(data.dispatch.raw_wire_b64){
    const b=Uint8Array.from(atob(data.dispatch.raw_wire_b64),c=>c.charCodeAt(0));
    $("wireDownload").href=URL.createObjectURL(new Blob([b],{type:"application/gzip"}));
  }else $("wireDownload").hidden=true;
  function clearRoute(){
    for(const m of routeGroup.children.slice()){m.geometry?.dispose();m.material?.dispose();routeGroup.remove(m);}
  }
  function closedLinks(){
    const gated=active&&!active.door_open?site.edges.filter(e=>e.gate).map(e=>e.id):[];
    return [...new Set([...(active?.closed_edges||[]),...gated])];
  }
  function rebuildRoutes(){
    if(!gl)return;clearRoute();
    const overlay=(a,b,w,color,z)=>{
      const dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy);if(len<.0001)return;
      const m=new T.Mesh(new T.PlaneGeometry(len,w),new T.MeshBasicMaterial({color,side:T.DoubleSide,depthTest:false,depthWrite:false,toneMapped:false}));
      m.position.set((a[0]+b[0])/2,(a[1]+b[1])/2,z);m.rotation.z=Math.atan2(dy,dx);m.renderOrder=7;routeGroup.add(m);
    };
    const route=active?.xy_m||[];
    for(let i=1;i<route.length;i++){
      const a=route[i-1],b=route[i],len=Math.hypot(b[0]-a[0],b[1]-a[1]);
      overlay(a,b,.31,0x2c3b31,.031);overlay(a,b,.17,0xffca75,.039);
      if(len>3){
        const ux=(b[0]-a[0])/len,uy=(b[1]-a[1])/len,px=(a[0]+b[0])*.5,py=(a[1]+b[1])*.5;
        for(const sign of [-1,1])overlay([px-.32*ux-.19*uy*sign,py-.32*uy+.19*ux*sign],[px+.12*ux,py+.12*uy],.095,0xffca75,.041);
      }
    }
    for(const key of closedLinks()){const e=edges[key];if(e){const a=nodes[e.a],b=nodes[e.b];for(let j=0;j<10;j+=2)overlay(a.map((n,i)=>n+(b[i]-n)*j/10),a.map((n,i)=>n+(b[i]-n)*(j+1)/10),.18,0xf09b7d,.044);}}
  }
  const shortName={A:"Storage",B:"Infeed",C:"Service",D:"Packing",E:"Outbound",F:"Shipping"};
  function setFocus(point,scale){focus=point;zoom=scale;az=-.96;el=asset?.65:point?.70:null;render();}
  function department(id,which=null,move=true){
    if(move)streetView=false;
    dept=id;asset=which?inventory.find(e=>e.id===which):null;
    const d=depts[dept],items=inventory.filter(v=>!id||v.department===id);
    selectOptions("equipment",[["",d?"Choose equipment":"Browse equipment"],...items.map(i=>[i.id,i.name])],asset?.id||"");
    $("cellCode").textContent=asset?asset.state+" · department "+asset.department:d?"Department "+id:"Workcells";
    $("cellTitle").textContent=asset?asset.name:d?d.name:"Equipment directory";
    $("cellText").textContent=asset?asset.purpose:d?"Inspect the registered machines or open the original workcell study.":"Choose a machine to locate it on the floor.";
    $("workcellLink").href=asset?asset.href:d?d.href:"Shipping-F.html";
    $("workcellLink").textContent=asset?"Open "+asset.name+" study ↗":d?"Open "+d.name+" study ↗":"Open the Shipping F door replay ↗";
    $("focusName").textContent=asset?asset.name:d?d.id+" · "+d.name:"Departments A–F";
    for(const b of document.querySelectorAll("[data-department]")){const on=b.dataset.department===id;b.setAttribute(b.classList.contains("pin")?"aria-current":"aria-pressed",String(on));}
    const scale=asset?Math.max(.060,Math.min(.22,Math.max(...asset.envelope_m)/25)):d?.49:1;
    outlineEquipment();
    if(move)setFocus(asset?asset.xy_m:d?d.anchor_xy_m:null,scale);else render();
  }
  function pinFor(d){
    const b=document.createElement("button");b.type="button";b.dataset.department=d.id;b.className="pin";b.setAttribute("aria-label","Inspect "+d.name);
    const key=document.createElement("b"),label=document.createElement("span");key.textContent=d.id;label.textContent=shortName[d.id]||d.name;b.append(key,label);
    b.onclick=()=>department(d.id);$("pins").append(b);layoutPins[d.id]=b;
    const nav=document.createElement("button");nav.dataset.department=d.id;nav.textContent=d.id+" · "+shortName[d.id];nav.onclick=()=>department(d.id);
    $("departmentSelector").append(nav);
  }
  for(const d of site.departments)pinFor(d);
  function project(x,y,z=0){
    if(!projection)return null;
    if(mode==="plan")return projection(x,y);
    const p=xyz(x,y,z).project(camera());return [(p.x+1)*area.clientWidth/2,(1-p.y)*area.clientHeight/2];
  }
  function positionPins(){
    const w=area.clientWidth,h=area.clientHeight;
    for(const d of site.departments){const b=layoutPins[d.id],pos=project(...d.anchor_xy_m,1.55);
      b.hidden=!pos||pos[0]<12||pos[0]>w-13||pos[1]<21||pos[1]>h-10||(asset&&d.id!==asset.department);
      if(pos){b.style.left=pos[0]+"px";b.style.top=pos[1]+"px";}}
    let badge=$("equipmentPin");
    if(!badge){badge=document.createElement("span");badge.id="equipmentPin";badge.className="pin";badge.dataset.equipment="true";badge.style.pointerEvents="none";$("pins").append(badge);}
    badge.hidden=!asset||streetView;if(asset){const xy=project(...asset.xy_m,Math.min(asset.envelope_m[2],2.5));badge.textContent=asset.name;badge.style.left=xy[0]+"px";badge.style.top=xy[1]+"px";
      layoutPins[asset.department].hidden=true;}
  }
  function fitCamera(){
    const w=area.clientWidth,h=area.clientHeight,aspect=w/h,aim=focus||mid;
    const elevation=el??overviewElevation(),dir=xyz(Math.cos(az)*Math.cos(elevation),Math.sin(az)*Math.cos(elevation),Math.sin(elevation)),point=xyz(...aim,.75);
    cam.position.copy(point).addScaledVector(dir,88);cam.lookAt(point);cam.updateMatrixWorld(true);
    const inv=cam.matrixWorldInverse,xyzs=[];
    for(const x of [xmin,xmax])for(const y of [ymin,ymax])for(const z of [0,4.15])xyzs.push(xyz(x,y,z).applyMatrix4(inv));
    const widthWorld=Math.max(...xyzs.map(p=>p.x))-Math.min(...xyzs.map(p=>p.x)),
      heightWorld=Math.max(...xyzs.map(p=>p.y))-Math.min(...xyzs.map(p=>p.y));
    const half=Math.max(widthWorld/aspect,heightWorld)*.515*zoom;
    const cx=focus?0:(Math.max(...xyzs.map(p=>p.x))+Math.min(...xyzs.map(p=>p.x)))/2,
      cy=focus?0:(Math.max(...xyzs.map(p=>p.y))+Math.min(...xyzs.map(p=>p.y)))/2;
    cam.top=cy+half;cam.bottom=cy-half;cam.left=cx-half*aspect;cam.right=cx+half*aspect;cam.updateProjectionMatrix();projection=()=>null;
  }
  function overviewElevation(){
    const aspect=area.clientWidth/area.clientHeight;
    return Math.max(.41,Math.min(1.17,Math.asin(Math.min(.96,1/aspect-.072))));
  }
  function outlineEquipment(){
    for(const child of [...selectionHalo.children]){selectionHalo.remove(child);child.geometry.dispose();child.material.dispose();}
    selectionHalo.visible=!!asset&&mode==="orbit"&&!params.has("photo")&&!streetView;
    if(!asset||!gl)return;
    const [l,w]=asset.envelope_m,pts=[],lx=l*.54,ly=w*.58,k=Math.min(l,w)*.23;
    for(const sx of [-1,1])for(const sy of [-1,1])pts.push(lx*sx,ly*sy,0,(lx-k)*sx,ly*sy,0,lx*sx,ly*sy,0,lx*sx,(ly-k)*sy,0);
    const geom=new T.BufferGeometry();geom.setAttribute("position",new T.Float32BufferAttribute(pts,3));
    const m=new T.LineSegments(geom,new T.LineBasicMaterial({color:0xffca75,depthTest:false,depthWrite:false,toneMapped:false}));
    m.renderOrder=10;selectionHalo.add(m);selectionHalo.position.set(...asset.xy_m,.02);selectionHalo.rotation.z=asset.yaw_deg*Math.PI/180;
  }
  function floorCamera(){
    if(!gl)return;setMode("orbit");streetView=true;
    const item=inventory.find(e=>e.id==="carrier_f");department(item.department,item.id,false);az=-.43;el=.14;zoom=1;render();
  }
  function fitStreet(){
    const vehicle=inventory.find(e=>e.id==="carrier_f"),point=xyz(vehicle.xy_m[0]-.24,vehicle.xy_m[1]+.16,.81);
    const a=area.clientWidth/area.clientHeight,r=Math.max(2.65,3.13/Math.max(.75,a))*zoom;
    street.aspect=a;street.fov=44;
    street.position.copy(point).addScaledVector(xyz(Math.cos(az)*Math.cos(el),Math.sin(az)*Math.cos(el),Math.sin(el)),r);
    street.lookAt(point);street.updateProjectionMatrix();street.updateMatrixWorld(true);projection=()=>null;
  }
  function fitRail(){
    const [x,y,heading]=rail.carPose;
    const aspect=area.clientWidth/area.clientHeight;
    const northApproach=rail.northBerth;
    const inboard=northApproach?Math.max(0,Math.min(1,(y-northApproach[1]+6)/3)):0;
    const eye=az+heading+2*Math.atan2(1.85,3.20)*inboard,r=Math.hypot(3.20,1.85)*(zoom/.18),aim=.25;
    railLens.aspect=aspect;
    railLens.fov=2*Math.atan(Math.tan(26*Math.PI/180)*Math.max(1,(16/9)/aspect))*180/Math.PI;
    if(rail.corner){
      const curve=rail.corner,[cx,cy]=curve.center_xy_m,radius=curve.radius_m;
      const tx=cx+.74*radius,ty=cy-.63*radius;
      const distance=Math.hypot(5.9,.8)*zoom/.18,bearing=Math.atan2(.8,5.9)+az-Math.atan2(-1.85,3.20);
      railLens.position.set(tx+distance*Math.cos(bearing),ty+distance*Math.sin(bearing),5.1+(el-.10)*distance);
      railLens.lookAt(tx,ty,rail.focusHeight);
    }else{
      railLens.position.set(x+r*Math.cos(eye),y+r*Math.sin(eye),rail.focusHeight+.36+(el-.10)*r);
      railLens.lookAt(x+aim*Math.cos(heading),y+aim*Math.sin(heading),rail.focusHeight);
    }
    railLens.updateProjectionMatrix();railLens.updateMatrixWorld(true);projection=()=>null;
  }
  function diagram(){
    const w=area.clientWidth,h=area.clientHeight,ratio=Math.min(2,devicePixelRatio);
    if(plan.width!==Math.round(w*ratio)||plan.height!==Math.round(h*ratio)){plan.width=Math.round(w*ratio);plan.height=Math.round(h*ratio);}
    const g=plan.getContext("2d");g.setTransform(ratio,0,0,ratio,0,0);g.fillStyle="#233c35";g.fillRect(0,0,w,h);
    const center=focus||mid,s=Math.min((w-30)/36,(h-38)/36)/zoom;
    projection=(x,y)=>[(x-center[0])*s+w/2,(center[1]-y)*s+h/2];
    const rect=(x0,x1,y0,y1,col,line)=>{const [x,y]=projection(x0,y1);g.fillStyle=col;g.fillRect(x,y,(x1-x0)*s,(y1-y0)*s);
      if(line){g.strokeStyle=line;g.lineWidth=1.2;g.strokeRect(x,y,(x1-x0)*s,(y1-y0)*s);}};
    const line=(a,b,c,l=1,dash=[])=>{g.lineWidth=l;g.strokeStyle=c;g.setLineDash(dash);g.beginPath();g.moveTo(...projection(...a));g.lineTo(...projection(...b));g.stroke();g.setLineDash([]);};
    rect(xmin,xmax,ymin,ymax,"#465e4d","#a8c1a4");for(const bank of site.banks)rect(...bank.bounds_xy_m,"#516559","#aac1ab");
    const court=site.court_bounds_xy_m;rect(...court,"#354f46");
    for(let x=xmin;x<=xmax;x+=2)line([x,ymin],[x,ymax],"#6c806d",.45);
    for(let y=ymin;y<=ymax;y+=2)line([xmin,y],[xmax,y],"#6c806d",.45);
    for(const [a,b,c,d,z,wood] of northFootprints)rect(a,b,c,d,wood?"#a9916a":"#8d9b8d");
    for(const e of site.edges)line(nodes[e.a],nodes[e.b],"#8b9e87",Math.max(.9,e.width_m*s*.045),[3,3]);
    const fixture=(x,y,l,d,k)=>rect(x-l/2,x+l/2,y-d/2,y+d/2,k==="rack"?"#ab9268":k==="pallet"?"#bc9d70":"#8a9d8e","#5f715e");
    const [sx,sy]=site.banks.find(b=>b.id==="packing").translation_xy_m;
    for(const f of shipping.packing.fixtures)fixture(f.center_xy_m[0]+sx,f.center_xy_m[1]+sy,...f.size_xy_m,f.kind);
    for(const [x,y] of shipping.outbound.racks)fixture(x,y,...shipping.outbound.rack_size_m.slice(0,2),"rack");
    for(const f of [...shipping.site.fixtures,...site.fixtures])fixture(...f.center_xy_m,...f.size_m.slice(0,2),f.kind);
    for(const e of inventory){
      if(fleet?.active&&["carrier_f","forklift_d","scout_c"].includes(e.id))continue;
      const [x,y]=projection(...e.xy_m);g.save();g.translate(x,y);g.rotate(-e.yaw_deg*Math.PI/180);g.fillStyle=e.id===asset?.id?"#ffcf7c":"#c4d4c2";
      g.strokeStyle="#334a3b";g.lineWidth=1;const l=e.envelope_m[0]*s,d=e.envelope_m[1]*s;g.fillRect(-l/2,-d/2,l,d);g.strokeRect(-l/2,-d/2,l,d);g.restore();}
    for(const key of (fleet?.active?[]:closedLinks())){const e=edges[key];if(e)line(nodes[e.a],nodes[e.b],"#f5a88c",2,[5,4]);}
    const xy=fleet?.active?[]:active?.xy_m||[];for(let i=1;i<xy.length;i++){line(xy[i-1],xy[i],"#354437",5);line(xy[i-1],xy[i],"#f6c97b",2.8);}
    for(const p of [xy[0],xy.at(-1)].filter(Boolean)){g.fillStyle="#f6c97b";g.beginPath();g.arc(...projection(...p),3.5,0,2*Math.PI);g.fill();}
    g.fillStyle="#dae8d5";g.font="600 11px ui-monospace,monospace";g.fillText("N ↑",w-38,21);
    fleet?.drawPlan(g,projection,s);
    rail?.drawPlan(g,projection,s);
  }
  function render(){
    if($("pilot")?.open||!area.clientWidth)return;
    rail?.sync(fleet?.active);
    if(reg?.aisleFinish)reg.aisleFinish.ceiling.visible=streetView&&mode==="orbit"&&!params.has("photo");
    if(mode==="plan"||!gl){diagram();}else{
      if(rail?.following)fitRail();else if(streetView)fitStreet();else fitCamera();
      routeGroup.visible=!params.has("photo")&&!streetView&&!fleet?.active&&!rail?.active;selectionHalo.visible=!!asset&&!streetView&&!params.has("photo")&&!fleet?.active&&!rail?.active;
      gl.setSize(area.clientWidth,area.clientHeight,false);gl.render(world,camera());drawn=true;
    }
    positionPins();
    fleet?.positionPins();
    rail?.positionPin();
    $("whole").setAttribute("aria-pressed",String(!focus&&!streetView));$("floorCamera").setAttribute("aria-pressed",String(streetView&&mode==="orbit"));
    const perspective=(streetView||rail?.following)&&mode==="orbit";$("scaleBar").hidden=perspective;
    if(perspective)$("scaleLabel").textContent=rail?.following?"Perspective · freight camera":"Perspective · floor camera";
    else{
      const a=project(...mid),b=project(mid[0]+1,mid[1]),px=Math.hypot(b[0]-a[0],b[1]-a[1]),length=[10,5,2,1,.5,.25].find(k=>k*px<=78)||.25;
      $("scaleBar").style.width=(length*px)+"px";$("scaleLabel").textContent=length+" m E–W";
    }
    const stamp=rail?.active?"Court freight rail · recorded QNX control":fleet?.active?"Fleet dispatch · browser motion":perspective?"F / 01 · carrier at 10.56 s":asset?asset.state+" · "+asset.name:dept?dept+" · "+depts[dept].name:"Transfer court · 36 m square";
    if(lastState!==stamp){$("mapCaption").textContent=stamp;lastState=stamp;}
  }
  function setMode(view){if(view==="plan"&&streetView){streetView=false;setFocus(null,1);}
    mode=view==="orbit"&&gl?"orbit":"plan";canvas.hidden=mode!=="orbit";plan.hidden=mode!=="plan";
    for(const b of document.querySelectorAll("[data-mode]"))b.setAttribute("aria-pressed",String(b.dataset.mode===mode));render();}
  function pick(x,y){
    if(fleet?.active||rail?.active)return;
    const bounds=area.getBoundingClientRect(),u=x-bounds.left,v=y-bounds.top;
    const best=inventory.map(e=>({e,p:project(...e.xy_m,mode==="orbit"?e.envelope_m[2]*.60:0)})).filter(o=>o.p)
      .map(o=>({e:o.e,d:Math.hypot(o.p[0]-u,o.p[1]-v)})).sort((a,b)=>a.d-b.d)[0];
    if(best&&best.d<(asset?36:15)){department(best.e.department,best.e.id);return;}
    let pos;
    if(mode==="orbit"){const ray=new T.Raycaster();ray.setFromCamera({x:u/area.clientWidth*2-1,y:1-v/area.clientHeight*2},camera());
      pos=ray.ray.intersectPlane(new T.Plane(xyz(0,0,1),0),new T.Vector3());pos=pos?[pos.x,pos.y]:null;
    }else{const a=projection(0,0),b=projection(1,1);pos=[(u-a[0])/(b[0]-a[0]),(v-a[1])/(b[1]-a[1])];}
    if(!pos||pos[0]<xmin||pos[0]>xmax||pos[1]<ymin||pos[1]>ymax)return;
    for(const d of site.departments.slice().sort((a,b)=>Math.hypot(a.anchor_xy_m[0]-pos[0],a.anchor_xy_m[1]-pos[1])-Math.hypot(b.anchor_xy_m[0]-pos[0],b.anchor_xy_m[1]-pos[1]))){
      if(Math.hypot(d.anchor_xy_m[0]-pos[0],d.anchor_xy_m[1]-pos[1])<6){department(d.id);break;}}
  }
  canvas.onpointerdown=e=>{drag={x:e.clientX,y:e.clientY,start:[e.clientX,e.clientY]};canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;drag.x=e.clientX;drag.y=e.clientY;
    if(Math.hypot(e.clientX-drag.start[0],e.clientY-drag.start[1])>3){az-=dx*.007;el=Math.max(streetView?.04:.25,Math.min(1.40,(el??overviewElevation())+dy*.006));render();}};
  canvas.onpointerup=e=>{if(drag&&Math.hypot(e.clientX-drag.start[0],e.clientY-drag.start[1])<4)pick(e.clientX,e.clientY);drag=null;};
  canvas.onpointercancel=()=>{drag=null;};plan.onclick=e=>pick(e.clientX,e.clientY);
  canvas.onkeydown=e=>{if(e.key==="Escape"){department(null);return;}if(!e.key.startsWith("Arrow"))return;e.preventDefault();
    az+=e.key==="ArrowLeft"?.13:e.key==="ArrowRight"?-.13:0;el=Math.max(streetView?.04:.25,Math.min(1.40,(el??overviewElevation())+(e.key==="ArrowUp"?.09:e.key==="ArrowDown"?-.09:0)));render();};
  canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.09,Math.min(1.7,zoom*Math.exp(e.deltaY*.0014)));render();};
  for(const el of document.querySelectorAll("[data-mode]"))el.onclick=()=>{
    if(rail?.active&&el.dataset.mode==="plan"){rail.releaseCamera();department(null);}
    setMode(el.dataset.mode);
  };
  $("floorCamera").onclick=floorCamera;if(!gl)$("floorCamera").disabled=true;
  $("whole").onclick=()=>{rail?.releaseCamera();department(null);};$("equipment").onchange=()=>{const item=inventory.find(e=>e.id===$("equipment").value);department(item?.department||dept,item?.id||null);};
  for(const key of ["vehicle","origin","destination","condition"])$(key).onchange=()=>{department(null);updateRoutes();};
  const init=()=>{const h=decodeURIComponent(location.hash.slice(1)),matched=cases.find(r=>r.case===h)||cases.find(r=>r.case==="carrier-dispatch-shipping-open")||cases[0];
    updateRoutes(matched);setMode(h==="plan"?"plan":"orbit");const selected=inventory.find(e=>e.id===h);
    department(selected?.department||(depts[h.toUpperCase()]?h.toUpperCase():null),selected?.id);if(h==="floor-camera")floorCamera();};
  fleet=installSquareFleet({T,world,reg,site,shipping,cases,runId:data.dispatch.run_id,render,project,
    fit:()=>department(null),photo:params.has("photo")});
  if(!params.has("photo"))rail=installCourtRail({T,world,has3D:!!gl,record:data.rail,render,project,
    focusCar:(x,y,reset)=>{streetView=false;focus=[x,y];if(reset){zoom=.18;az=Math.atan2(-1.85,3.20);el=.10;}},
    setMode,whole:()=>department(null)});
  const navigate=()=>{
    const requested=location.hash;
    if(requested!=="#fleet")fleet.close();
    const railRequested=requested==="#rail"||requested==="#rail-bend";
    if(!railRequested)rail?.close();
    init();
    if(requested==="#fleet")fleet.open();
    if(railRequested){rail?.open();if(requested==="#rail-bend")rail?.showBend();}
  };
  navigate();window.addEventListener("hashchange",navigate);
  if(params.has("photo")){$("pins").hidden=true;document.body.dataset.photo="true";}
  window.squareInspection=()=>({mode,department:dept,equipment:asset?.id||null,case:active?.case||null,decision:active?.decision||null,
    xy_m:active?.xy_m||[],closed_edges:active?.closed_edges||[],bounds:site.bounds_xy_m,world_corners:[[xmin,ymin],[xmax,ymin],[xmax,ymax],[xmin,ymax]].map(p=>({xy:p,screen:project(...p)})),
    register:reg?.root?.userData.square||null,asset_ids:reg?.equipment?Object.keys(reg.equipment):[],source_snapshot:shipping.runs[0].poses.run_id,
    draw:drawn,texturesReady,lens:streetView&&mode==="orbit"?"floor":"survey",authority,seq:active?.seq,reason:active?.reason,halo:selectionHalo.visible?selectionHalo.position.toArray():null,
    camera:camera().position.toArray(),cameraQuaternion:camera().quaternion.toArray(),orthographic:streetView?null:[cam.left,cam.right,cam.bottom,cam.top],
    centers:Object.fromEntries(site.departments.map(d=>[d.id,project(...d.anchor_xy_m,1.55)]))});
  installSquareLiveDesk({siteHash:data.dispatch.files["site.json"],selected:()=>selectedRecord,isLive:()=>live,
    accept:showDecision,restore:()=>{if(selectedRecord)showDecision(selectedRecord);}});
  if(gl)installSquarePilot({T,world,gl,canvas,site,shipping,dispatch:data.dispatch,reg,renderMap:render,home:()=>$("whole").click()});
  else $("takeControl").disabled=true;
  new ResizeObserver(render).observe(area);document.body.dataset.ready="yes";
})().catch(e=>{document.getElementById("outcome").textContent="Layout unavailable";document.getElementById("reason").textContent=e.message;console.error(e);});
