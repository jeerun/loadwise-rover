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
  const world=new T.Scene();world.background=new T.Color(0x344b44);
  const cam=new T.OrthographicCamera(-22,22,22,-22,.3,230);cam.up.set(0,0,1);
  const params=new URLSearchParams(location.search);
  let reg=null,gl=null,mode="orbit",active=null,dept=null,asset=null,focus=null,zoom=1,az=-.96,el=.89,projection=null,lastState="";
  let drag=null,drawn=false,texturesReady=false,equipmentPins={},layoutPins={},routeGroup=new T.Group();
  T.DefaultLoadingManager.onLoad=()=>{texturesReady=true;render();};
  try{
    gl=new T.WebGLRenderer({canvas,antialias:true,powerPreference:"high-performance",preserveDrawingBuffer:true});
    gl.outputColorSpace=T.SRGBColorSpace;gl.toneMapping=T.ACESFilmicToneMapping;gl.toneMappingExposure=.96;
    gl.setPixelRatio(Math.min(devicePixelRatio,2));gl.shadowMap.enabled=true;gl.shadowMap.type=T.PCFSoftShadowMap;
  }catch(e){mode="plan";texturesReady=true;document.querySelector("[data-mode=orbit]").disabled=true;}
  if(gl){
    world.environment=factoryShopLight(T);world.environmentIntensity=.50;world.add(new T.HemisphereLight(0xfff4df,0xb2b9a8,1.03));
    const light=new T.DirectionalLight(0xffebc4,2.92);light.position.set(mid[0]-23,mid[1]-26,36);light.target.position.set(...mid,0);
    light.shadow.mapSize.set(4096,4096);Object.assign(light.shadow.camera,{left:-33,right:33,top:33,bottom:-33,near:4,far:91});
    light.castShadow=true;light.shadow.normalBias=.013;light.shadow.bias=-.00011;world.add(light,light.target);
    reg=buildSquareFactory(T,world,site,shipping);routeGroup.visible=!params.has("photo");world.add(routeGroup);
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
    active=choices.find(c=>c.case===which);
    const granted=active.decision==="ADMIT",route=active.waypoints||[];$("verdict").dataset.held=String(!granted);
    $("permitGlyph").textContent=granted?"↗":"Ⅱ";$("outcome").textContent=routeDescriptors[active.decision]||title(active.decision);
    const reasons={INCOMPATIBLE:"This vehicle class is outside the station’s declared admission list.",
      INSUFFICIENT_WIDTH:"Available aisles cannot provide the requested side clearance.",AISLE_CLOSED:"Declared closures isolate the selected route.",
      DOOR_CLOSED:"The closed shipping door blocks the remaining route.",STALE_INPUT:"The survey exceeded the controller’s accepted age."};
    $("reason").textContent=granted?(!active.door_open&&o==="dispatch"&&d==="shipping"?"The closed gate sends this route via the east arcade.":"The route meets the aisle and vehicle clearance checks."):reasons[active.reason]||title(active.reason)+".";
    $("distance").textContent=granted?active.distance_m.toFixed(2)+" m":"—";$("clearance").textContent=granted?active.min_clearance_m.toFixed(2)+" m":"—";
    $("waypoints").textContent=granted?stations[o].name+" → "+stations[d].name+" · "+(route.length-1)+" aisle segments":
      "Requested journey · "+stations[o].name+" → "+stations[d].name;
    $("proof").textContent=[data.dispatch.run_id+" · QNX 8.0.0",active.case+" · command "+active.seq,active.decision+" / "+active.reason,site.vehicles[v].name+" · "+site.vehicles[v].width_m.toFixed(2)+" m width",
      "Waypoints   "+(route.join(" → ")||"none"),"Native journal   "+data.dispatch.files["wire.json.gz"],"Source   "+data.dispatch.source].join("\n");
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
    const route=active?.xy_m||[];for(let i=1;i<route.length;i++){overlay(route[i-1],route[i],.25,0x273a33,.031);overlay(route[i-1],route[i],.14,0xfdce81,.039);}
    for(const key of closedLinks()){const e=edges[key];if(e){const a=nodes[e.a],b=nodes[e.b];for(let j=0;j<10;j+=2)overlay(a.map((n,i)=>n+(b[i]-n)*j/10),a.map((n,i)=>n+(b[i]-n)*(j+1)/10),.18,0xf09b7d,.044);}}
  }
  const shortName={A:"Storage",B:"Infeed",C:"Service",D:"Packing",E:"Outbound",F:"Shipping"};
  function setFocus(point,scale){focus=point;zoom=scale;az=-.96;el=asset?.76:.89;render();}
  function department(id,which=null,move=true){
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
    const p=xyz(x,y,z).project(cam);return [(p.x+1)*area.clientWidth/2,(1-p.y)*area.clientHeight/2];
  }
  function positionPins(){
    const w=area.clientWidth,h=area.clientHeight;
    for(const d of site.departments){const b=layoutPins[d.id],pos=project(...d.anchor_xy_m,1.55);
      b.hidden=!pos||pos[0]<12||pos[0]>w-13||pos[1]<21||pos[1]>h-10||(asset&&d.id!==asset.department);
      if(pos){b.style.left=pos[0]+"px";b.style.top=pos[1]+"px";}}
    let badge=$("equipmentPin");
    if(!badge){badge=document.createElement("span");badge.id="equipmentPin";badge.className="pin";badge.dataset.equipment="true";badge.style.pointerEvents="none";$("pins").append(badge);}
    badge.hidden=!asset;if(asset){const xy=project(...asset.xy_m,Math.min(asset.envelope_m[2],2.5));badge.textContent=asset.name;badge.style.left=xy[0]+"px";badge.style.top=xy[1]+"px";
      layoutPins[asset.department].hidden=true;}
  }
  function fitCamera(){
    const w=area.clientWidth,h=area.clientHeight,aspect=w/h,aim=focus||mid;
    const dir=xyz(Math.cos(az)*Math.cos(el),Math.sin(az)*Math.cos(el),Math.sin(el)),point=xyz(...aim,.75);
    cam.position.copy(point).addScaledVector(dir,88);cam.lookAt(point);cam.updateMatrixWorld(true);
    const inv=cam.matrixWorldInverse,xyzs=[];
    for(const x of [xmin,xmax])for(const y of [ymin,ymax])for(const z of [0,4.15])xyzs.push(xyz(x,y,z).applyMatrix4(inv));
    const widthWorld=Math.max(...xyzs.map(p=>p.x))-Math.min(...xyzs.map(p=>p.x)),
      heightWorld=Math.max(...xyzs.map(p=>p.y))-Math.min(...xyzs.map(p=>p.y));
    const half=Math.max(widthWorld/aspect,heightWorld)*.536*zoom;
    cam.top=half;cam.bottom=-half;cam.left=-half*aspect;cam.right=half*aspect;cam.updateProjectionMatrix();projection=()=>null;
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
      const [x,y]=projection(...e.xy_m);g.save();g.translate(x,y);g.rotate(-e.yaw_deg*Math.PI/180);g.fillStyle=e.id===asset?.id?"#ffcf7c":"#c4d4c2";
      g.strokeStyle="#334a3b";g.lineWidth=1;const l=e.envelope_m[0]*s,d=e.envelope_m[1]*s;g.fillRect(-l/2,-d/2,l,d);g.strokeRect(-l/2,-d/2,l,d);g.restore();}
    for(const key of closedLinks()){const e=edges[key];if(e)line(nodes[e.a],nodes[e.b],"#f5a88c",2,[5,4]);}
    const xy=active?.xy_m||[];for(let i=1;i<xy.length;i++){line(xy[i-1],xy[i],"#354437",5);line(xy[i-1],xy[i],"#f6c97b",2.8);}
    for(const p of [xy[0],xy.at(-1)].filter(Boolean)){g.fillStyle="#f6c97b";g.beginPath();g.arc(...projection(...p),3.5,0,2*Math.PI);g.fill();}
    g.fillStyle="#dae8d5";g.font="600 11px ui-monospace,monospace";g.fillText("N ↑",w-38,21);
  }
  function render(){
    if(!area.clientWidth)return;
    if(mode==="plan"||!gl){diagram();}else{fitCamera();gl.setSize(area.clientWidth,area.clientHeight,false);gl.render(world,cam);drawn=true;}
    positionPins();
    const stamp=asset?asset.state+" · "+asset.name:dept?dept+" · "+depts[dept].name:"Transfer court · 36 m square";
    if(lastState!==stamp){$("mapCaption").textContent=stamp;lastState=stamp;}
  }
  function setMode(view){mode=view==="orbit"&&gl?"orbit":"plan";canvas.hidden=mode!=="orbit";plan.hidden=mode!=="plan";
    for(const b of document.querySelectorAll("[data-mode]"))b.setAttribute("aria-pressed",String(b.dataset.mode===mode));render();}
  function pick(x,y){
    const bounds=area.getBoundingClientRect(),u=x-bounds.left,v=y-bounds.top;
    const best=inventory.map(e=>({e,p:project(...e.xy_m,mode==="orbit"?e.envelope_m[2]*.60:0)})).filter(o=>o.p)
      .map(o=>({e:o.e,d:Math.hypot(o.p[0]-u,o.p[1]-v)})).sort((a,b)=>a.d-b.d)[0];
    if(best&&best.d<(asset?36:15)){department(best.e.department,best.e.id);return;}
    let pos;
    if(mode==="orbit"){const ray=new T.Raycaster();ray.setFromCamera({x:u/area.clientWidth*2-1,y:1-v/area.clientHeight*2},cam);
      pos=ray.ray.intersectPlane(new T.Plane(xyz(0,0,1),0),new T.Vector3());pos=pos?[pos.x,pos.y]:null;
    }else{const a=projection(0,0),b=projection(1,1);pos=[(u-a[0])/(b[0]-a[0]),(v-a[1])/(b[1]-a[1])];}
    if(!pos||pos[0]<xmin||pos[0]>xmax||pos[1]<ymin||pos[1]>ymax)return;
    for(const d of site.departments.slice().sort((a,b)=>Math.hypot(a.anchor_xy_m[0]-pos[0],a.anchor_xy_m[1]-pos[1])-Math.hypot(b.anchor_xy_m[0]-pos[0],b.anchor_xy_m[1]-pos[1]))){
      if(Math.hypot(d.anchor_xy_m[0]-pos[0],d.anchor_xy_m[1]-pos[1])<6){department(d.id);break;}}
  }
  canvas.onpointerdown=e=>{drag={x:e.clientX,y:e.clientY,start:[e.clientX,e.clientY]};canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;drag.x=e.clientX;drag.y=e.clientY;
    if(Math.hypot(e.clientX-drag.start[0],e.clientY-drag.start[1])>3){az-=dx*.007;el=Math.max(.25,Math.min(1.40,el+dy*.006));render();}};
  canvas.onpointerup=e=>{if(drag&&Math.hypot(e.clientX-drag.start[0],e.clientY-drag.start[1])<4)pick(e.clientX,e.clientY);drag=null;};
  canvas.onpointercancel=()=>{drag=null;};plan.onclick=e=>pick(e.clientX,e.clientY);
  canvas.onkeydown=e=>{if(e.key==="Escape"){department(null);return;}if(!e.key.startsWith("Arrow"))return;e.preventDefault();
    az+=e.key==="ArrowLeft"?.13:e.key==="ArrowRight"?-.13:0;el=Math.max(.25,Math.min(1.40,el+(e.key==="ArrowUp"?.09:e.key==="ArrowDown"?-.09:0)));render();};
  canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.09,Math.min(1.7,zoom*Math.exp(e.deltaY*.0014)));render();};
  for(const el of document.querySelectorAll("[data-mode]"))el.onclick=()=>setMode(el.dataset.mode);
  $("whole").onclick=()=>department(null);$("equipment").onchange=()=>{const item=inventory.find(e=>e.id===$("equipment").value);department(item?.department||dept,item?.id||null);};
  for(const key of ["vehicle","origin","destination","condition"])$(key).onchange=()=>{department(null);updateRoutes();};
  const init=()=>{const h=decodeURIComponent(location.hash.slice(1)),matched=cases.find(r=>r.case===h)||cases.find(r=>r.case==="carrier-dispatch-shipping-open")||cases[0];
    updateRoutes(matched);setMode(h==="plan"?"plan":"orbit");const selected=inventory.find(e=>e.id===h);
    department(selected?.department||(depts[h.toUpperCase()]?h.toUpperCase():null),selected?.id);};
  init();window.addEventListener("hashchange",init);
  if(params.has("photo")){$("pins").hidden=true;document.body.dataset.photo="true";}
  window.squareInspection=()=>({mode,department:dept,equipment:asset?.id||null,case:active?.case||null,decision:active?.decision||null,
    xy_m:active?.xy_m||[],closed_edges:active?.closed_edges||[],bounds:site.bounds_xy_m,world_corners:[[xmin,ymin],[xmax,ymin],[xmax,ymax],[xmin,ymax]].map(p=>({xy:p,screen:project(...p)})),
    register:reg?.root?.userData.square||null,asset_ids:reg?.equipment?Object.keys(reg.equipment):[],source_snapshot:shipping.runs[0].poses.run_id,
    draw:drawn,texturesReady,camera:cam.position.toArray(),cameraQuaternion:cam.quaternion.toArray(),orthographic:[cam.left,cam.right,cam.bottom,cam.top],
    centers:Object.fromEntries(site.departments.map(d=>[d.id,project(...d.anchor_xy_m,1.55)]))});
  new ResizeObserver(render).observe(area);document.body.dataset.ready="yes";
})().catch(e=>{document.getElementById("outcome").textContent="Layout unavailable";document.getElementById("reason").textContent=e.message;console.error(e);});
