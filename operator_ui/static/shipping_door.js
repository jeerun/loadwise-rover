(async function shippingDesk(){
  "use strict";
  const $=id=>document.getElementById(id),T=THREE,scene=$("scene"),canvas=$("floor3d"),plan=$("floorplan"),time=$("time");
  const bytes=Uint8Array.from(atob($("records").textContent),c=>c.charCodeAt(0));
  const data=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
  const site=data.site,door=site.door,[gx,gy]=door.center_xy_m,params=new URLSearchParams(location.search);
  document.body.dataset.photo=String(params.has("photo"));
  const world=new T.Scene(),cam=new T.PerspectiveCamera(40,1,.04,230);
  world.background=new T.Color(0xd3dad2);cam.up.set(0,0,1);
  const names={nominal:"Normal passage",jammed:"Mechanical jam",obstruction:"Curtain obstruction"};
  const labels={APPROACH:"Approach",OPEN:"Raise door",LOCK:"Engage pin",CROSS:"Passage granted",ENTERED:"Front enters",CLEARED:"Rear clears",
    UNLOCK:"Withdraw pin",CLOSE:"Lower door",SECURED:"Gate secured",JAM_HOLD:"Jam hold",REOPEN:"Reverse door",CURTAIN_HOLD:"Curtain hold",OBSTRUCTION:"Beam interrupted",END:"End"};
  const descriptions={APPROACH:"The loaded carrier approaches the waiting line in Outbound E.",
    OPEN:"Traction is held at the waiting line while the door rises.",LOCK:"The controller requests the locking pin before admitting the carrier.",
    CROSS:"The raised door and its engaged pin permit the carrier to pass.",
    UNLOCK:"The carrier has cleared the opening. The controller requests pin withdrawal.",
    CLOSE:"The controller requests a closed door after the carrier clears the opening.",
    SECURED:"The door has settled at its closed position.",JAM_HOLD:"The door stopped making progress. The controller holds both travel and lift.",
    REOPEN:"The light curtain was interrupted during closing. The controller reverses the leaf.",
    CURTAIN_HOLD:"The controller keeps the leaf raised while the light curtain is occupied."};
  const shots={gate:"Shipping F · powered gate",approach:"Outbound E · waiting line",site:"Survey · departments A–F"};
  const directory={"cell-a":"index.html#shelftransfer","cell-b":"index.html#conveyor",service:"Scout-Factory.html",packing:"index.html#packing"};
  const localBounds={};
  for(const [id,g] of Object.entries(data.original.geometry)){
    const b=new T.Box3(),point=new T.Vector3();
    for(let i=0;i<g.positions.length;i+=3)b.expandByPoint(point.fromArray(g.positions,i));
    localBounds[id]=b;
  }
  const footprints=[];
  for(const inst of data.original.instances){
    const b=localBounds[inst.geometry].clone().applyMatrix4(new T.Matrix4().fromArray(inst.matrix));
    const span=b.getSize(new T.Vector3()),area=span.x*span.y;
    if(b.max.z<.07||b.min.z>3.3||area<.025||area>23||span.z<.012)continue;
    footprints.push({b,height:b.max.z,wood:["kraft","carton","wood"].includes(data.original.materials[inst.material].name)});
  }
  footprints.sort((a,b)=>a.height-b.height);
  let gl,run,index=0,mode="orbit",place="gate",zoom=1,yaw=0,pitch=0,drag=null,playing=false,wall=0,begin=0;
  let drawn=false,texturesReady=false,planHits=[];
  T.DefaultLoadingManager.onLoad=()=>{texturesReady=true;draw();};
  try{
    gl=new T.WebGLRenderer({canvas,antialias:true,powerPreference:"high-performance",preserveDrawingBuffer:true});
    gl.outputColorSpace=T.SRGBColorSpace;gl.toneMapping=T.ACESFilmicToneMapping;gl.toneMappingExposure=.98;
    gl.setPixelRatio(Math.min(2,devicePixelRatio));gl.shadowMap.enabled=true;gl.shadowMap.type=T.PCFSoftShadowMap;
  }catch(e){mode="plan";texturesReady=true;document.querySelector("[data-view=orbit]").disabled=true;}
  let binds={};
  if(gl){
    world.environment=factoryShopLight(T);world.environmentIntensity=.59;
    world.add(new T.HemisphereLight(0xe5edf0,0xa39d87,1.18));
    const sun=new T.DirectionalLight(0xffedce,2.8);sun.position.set(48.1,-3.15,8.3);sun.target.position.set(gx,gy,0.1);
    sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);Object.assign(sun.shadow.camera,{left:-7,right:7,top:7,bottom:-7,near:.3,far:22});
    sun.shadow.normalBias=.003;sun.shadow.bias=-.00015;world.add(sun,sun.target);
    binds=buildShippingDoor(T,world,data);addParkedShippingVan(T,world,site);
  }
  function rectCanvas(el){
    const bounds=el.getBoundingClientRect(),ratio=Math.min(devicePixelRatio,2),w=Math.max(1,bounds.width),h=Math.max(1,bounds.height);
    if(el.width!==Math.round(w*ratio)||el.height!==Math.round(h*ratio)){el.width=Math.round(w*ratio);el.height=Math.round(h*ratio);}
    const ctx=el.getContext("2d");ctx.setTransform(ratio,0,0,ratio,0,0);return [ctx,w,h];
  }
  function drawPlan(){
    const [g,w,h]=rectCanvas(plan),wide=place==="site",area=wide?site.site_bounds_xy_m:
      place==="approach"?[34,47,-3.6,7.4]:[38.3,48.7,-2.7,5.7];
    const [lo,hi,bot,top]=area,pad=wide?16:18,s=Math.min((w-pad*2)/(hi-lo),(h-65)/(top-bot));
    const cx=(lo+hi)/2,cy=(bot+top)/2,xy=(x,y)=>[w/2+(x-cx)*s,h/2-(y-cy)*s];
    const box=(x1,x2,y1,y2,color,stroke)=>{const [a,b]=xy(x1,y2);g.fillStyle=color;g.fillRect(a,b,(x2-x1)*s,(y2-y1)*s);
      if(stroke){g.strokeStyle=stroke;g.strokeRect(a,b,(x2-x1)*s,(y2-y1)*s);}};
    function path(points,color,width=1,dash=[]){g.strokeStyle=color;g.lineWidth=width;g.setLineDash(dash);g.beginPath();
      points.forEach(([x,y],i)=>i?g.lineTo(...xy(x,y)):g.moveTo(...xy(x,y)));g.stroke();g.setLineDash([]);}
    g.fillStyle="#203a32";g.fillRect(0,0,w,h);g.lineWidth=1;
    const room=(a,b,c,d,color)=>box(a,b,c,d,color,"#90a89a");
    room(-6.6,12.6,-5.55,9.35,"#385347");room(12.6,24.6,-5.55,9.35,"#3f584a");room(24.6,42.6,-5.55,9.35,"#425f53");
    room(...site.bounds_xy_m,"#4b6859");
    for(let i=-5;i<55;i+=2)path([[i,-5.55],[i,9.35]],"#718578",.4);
    for(let i=-4;i<10;i+=2)path([[-6.6,i],[54.6,i]],"#718578",.4);
    box(12.6,54.55,.50,2.5,"#496d5f");path([[12.6,.5],[54.55,.5]],"#c5af76",1,[5,6]);path([[12.6,2.5],[54.55,2.5]],"#c5af76",1,[5,6]);
    const fixture=(x,y,a,b,k)=>box(x-a/2,x+a/2,y-b/2,y+b/2,k==="rack"?"#a18b67":k==="pallet"?"#b39b73":"#8f9d8b","#506155");
    if(wide)for(const {b,wood} of footprints)box(b.min.x,b.max.x,b.min.y,b.max.y,wood?"#a58a66":"#839689");
    for(const q of site.fixtures)fixture(...q.center_xy_m,...q.size_m.slice(0,2),q.kind);
    for(const q of data.packing.fixtures)fixture(...q.center_xy_m,...q.size_xy_m,q.kind);
    for(const [x,y] of data.outbound.racks)fixture(x,y,...data.outbound.rack_size_m.slice(0,2),"rack");
    path([[gx,-5.5],[gx,gy-door.clear_width_m/2]],"#e1dec3",3);path([[gx,gy+door.clear_width_m/2],[gx,9.35]],"#e1dec3",3);
    const f=run.poses.frames[index],sample=run.samples[index],car=f.poses.rover[0];
    path(run.poses.frames.slice(0,index+1).filter((p,i)=>i%4===0||p===f).map(k=>k.poses.rover[0].slice(0,2)),"#ffce7c",2);
    path([[gx,gy-door.clear_width_m/2],[gx,gy+door.clear_width_m/2]],sample[7]>=sample[8]?"#8be5b8":"#f3a15a",3,[3,2]);
    box(car[0]-.515,car[0]+.565,car[1]-.298,car[1]+.298,"#d59a50","#17291d");
    const [ux,uy]=xy(car[0],car[1]);g.fillStyle="#f7e2ae";g.beginPath();g.arc(ux,uy,Math.max(2.2,s*.09),0,Math.PI*2);g.fill();
    if(!wide){const [lx,ly]=xy(gx,gy+1.48);g.fillStyle="#fff2d7";g.font="600 12px system-ui";g.fillText("F / 01",lx+6,ly);}
    const stations=wide?[[5.4,-3.4,"A","cell-a"],[5.4,8.15,"B","cell-b"],[-3.8,3.55,"C","service"],[18.6,7.8,"D","packing"],[32.6,7.8,"E","approach"],[48.7,7.8,"F","gate"]]:
      [[40.0,gy-1.5,"E · wait","approach"],[45.4,gy-1.5,"F · ship","gate"]];
    planHits=[];g.textAlign="center";g.font="600 12px system-ui";
    for(const [x,y,label,route] of stations){const [px,py]=xy(x,y),a=g.measureText(label).width+13;
      const anchor=data.original.anchors[route];
      if(wide&&anchor){path([[x,y],anchor],"#ddcaa0",1);g.fillStyle="#ffe2a9";g.beginPath();g.arc(...xy(anchor[0],anchor[1]),2.3,0,Math.PI*2);g.fill();}
      g.fillStyle="#254739";g.fillRect(px-a/2,py-10,a,20);g.fillStyle="#f4efd8";g.fillText(label,px,py+4);
      planHits.push({x:px,y:py,w:a,route});}
    g.textAlign="left";g.fillStyle="#e1eadc";g.font="11px ui-monospace,monospace";
    g.fillText(wide?"61.2 m × 14.9 m   ·   NORTH ↑":"Measured wheelbase path   ·   NORTH ↑",14,h-12);
  }
  function draw(){
    if(!run)return;
    if(mode==="plan"||!gl){drawPlan();return;}
    const aspect=scene.clientWidth/scene.clientHeight;
    const jam=run.kind==="jammed";
    const aim=place==="site"?[24,1.9,.3]:place==="approach"?[40.9,1.50,1.02]:jam?[42.08,1.51,1.40]:[42.44,1.58,1.46];
    const delta=place==="site"?[6,-34,36]:place==="approach"?[-5.65,-6.9,4.1]:jam?[-4.7,-2.85,1.7]:[4.3,-3.15,1.65];
    const d=new T.Vector3(...delta),r=d.length(),scale=place==="site"?Math.max(.89,1.73/aspect):Math.max(.87,1.18/aspect);
    const az=Math.atan2(d.y,d.x)+yaw,el=Math.max(.035,Math.min(1.52,Math.asin(d.z/r)+pitch));
    cam.fov=place==="site"?43:40;cam.aspect=aspect;cam.position.set(...aim).add(new T.Vector3(Math.cos(az)*Math.cos(el),Math.sin(az)*Math.cos(el),Math.sin(el)).multiplyScalar(r*zoom*scale));
    cam.lookAt(...aim);cam.updateProjectionMatrix();gl.setSize(scene.clientWidth,scene.clientHeight,false);gl.render(world,cam);drawn=true;
  }
  function graph(){
    const [g,w,h]=rectCanvas($("plot")),base=h-5,amp=(h-12)/1.8;g.clearRect(0,0,w,h);
    for(const [col,color,dash] of [[7,"#276e5d",[]],[8,"#936b32",[5,3]]]){
      g.strokeStyle=color;g.lineWidth=1.7;g.setLineDash(dash);g.beginPath();const stride=Math.max(1,Math.floor(run.samples.length/(w*2)));
      for(let i=0;i<run.samples.length;i+=stride){const x=i*w/(run.samples.length-1),y=base-run.samples[i][col]*amp;if(i)g.lineTo(x,y);else g.moveTo(x,y);}g.stroke();}
    g.setLineDash([]);g.strokeStyle="#30473a";const x=w*index/(run.samples.length-1);g.beginPath();g.moveTo(x,0);g.lineTo(x,h);g.stroke();
  }
  function buttons(selector,key,current){
    for(const b of document.querySelectorAll(selector))b.setAttribute("aria-pressed",String(b.dataset[key]===current));
  }
  function setView(v){mode=v==="orbit"&&gl?"orbit":"plan";canvas.hidden=mode!=="orbit";plan.hidden=mode!=="plan";buttons("[data-view]","view",mode);draw();}
  function setPlace(p){place=p;zoom=1;yaw=pitch=0;buttons("[data-place]","place",p);$("shutter").textContent=shots[p];draw();}
  function apply(i){
    index=Math.max(0,Math.min(run.samples.length-1,i));const f=run.poses.frames[index],s=run.samples[index];time.value=index;
    for(const [model,groups] of Object.entries(binds))groups.forEach((group,j)=>{const q=f.poses[model][j];group.position.fromArray(q);group.quaternion.fromArray(q,3);});
    $("phase").textContent=labels[s[1]]||s[1];$("explain").textContent=descriptions[s[1]]||"Measured controller state.";
    $("now").textContent=f.time_s.toFixed(2)+" s";time.setAttribute("aria-valuetext",f.time_s.toFixed(2)+" seconds");
    for(const [id,val] of [["approved",s[2]],["speed",s[6]],["edge",s[7]],["top",s[8]]])$(id).value=val.toFixed(3);
    $("pin").textContent="Pin "+(s[14]?"engaged":"disengaged");$("occupied").textContent=s[10]?"Test bar in curtain":s[11]?"Carrier in opening":"Opening clear";
    $("owner").textContent=(run.mode==="QNX"?"QNX decision":"Host reference")+" · "+s[0];
    for(const b of $("events").children)b.setAttribute("aria-current",String(+b.dataset.ix===index));
    graph();draw();
  }
  function stop(){playing=false;$("play").textContent="Play";}
  function choose(key,initial=false){
    const next=data.runs.find(r=>r.kind===key)||data.runs[0];run=next;stop();time.max=run.samples.length-1;
    buttons("[data-case]","case",run.kind);$("mode").textContent=run.mode==="QNX"?"Recorded QNX · Gazebo":"Recorded host reference";
    const last=run.samples.at(-1);$("result").textContent=names[run.kind]+" · "+labels[last[1]]+" at recording end ("+run.seconds.toFixed(2)+" s).";
    $("proof").textContent=[run.poses.run_id,run.mode+" / "+run.protocol+" / "+run.samples.length+" decisions",
      "Physical source   "+run.source,"World   "+run.files["world.sdf"],"Pose journal   "+run.files["poses.json.gz"],
      "Command journal   "+run.files["wire.json.gz"],run.verified_elf?"Guest executable   "+run.verified_elf:""].filter(Boolean).join("\n");
    $("events").replaceChildren();const visible=["APPROACH","OPEN","LOCK","CROSS","ENTERED","CLEARED","JAM_HOLD","OBSTRUCTION","REOPEN","CURTAIN_HOLD","SECURED","END"];
    const list=visible.map(k=>[k,k==="END"?run.samples.length-1:run.events[k]]).filter(([,i])=>Number.isInteger(i));
    list.sort((a,b)=>a[1]-b[1]);for(const [event,i] of list){
      const b=document.createElement("button");b.textContent=labels[event];b.dataset.event=event;b.dataset.ix=i;
      b.onclick=()=>{stop();apply(i);};$("events").append(b);}
    const exact=initial&&params.has("tick")?run.poses.frames.findIndex(f=>f.tick===+params.get("tick")):-1;
    let start=run.events.JAM_HOLD??run.events.REOPEN??run.events.ENTERED??0;
    if(run.kind==="nominal"&&"ENTERED" in run.events&&"CLEARED" in run.events)start=Math.floor((run.events.ENTERED+run.events.CLEARED)/2);
    apply(exact>=0?exact:start);
  }
  function play(){if(playing){stop();return;}if(index===run.samples.length-1)apply(0);
    playing=true;wall=performance.now();begin=run.poses.frames[index].time_s;$("play").textContent="Pause";
    function step(now){if(!playing)return;const t=begin+(now-wall)/1000;let i=index;while(i+1<run.samples.length&&run.poses.frames[i+1].time_s<=t)i++;
      if(i!==index)apply(i);if(i===run.samples.length-1)stop();else requestAnimationFrame(step);}
    requestAnimationFrame(step);}
  for(const r of data.runs){const b=document.createElement("button");b.textContent=names[r.kind]||r.kind;b.dataset.case=r.kind;b.onclick=()=>choose(r.kind);$("cases").append(b);}
  for(const b of document.querySelectorAll("[data-view]"))b.onclick=()=>setView(b.dataset.view);
  for(const b of document.querySelectorAll("[data-place]"))b.onclick=()=>setPlace(b.dataset.place);
  $("directoryF").onclick=()=>{setPlace("gate");scene.scrollIntoView({block:"center"});};
  $("resetCamera").onclick=()=>setPlace(place);$("play").onclick=play;time.oninput=()=>{stop();apply(+time.value);};
  canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{if(drag){yaw-=(e.clientX-drag[0])*.007;pitch+=(e.clientY-drag[1])*.006;drag=[e.clientX,e.clientY];draw();}};
  canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;};canvas.onwheel=e=>{e.preventDefault();zoom=Math.max(.45,Math.min(2.5,zoom*Math.exp(e.deltaY*.0012)));draw();};
  canvas.onkeydown=e=>{if(["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key)){e.preventDefault();
    yaw+=e.key==="ArrowLeft"?.13:e.key==="ArrowRight"?-.13:0;pitch+=e.key==="ArrowUp"?.09:e.key==="ArrowDown"?-.09:0;draw();}};
  plan.onclick=e=>{const r=plan.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top,k=planHits.find(a=>Math.abs(a.x-x)<a.w/2+3&&Math.abs(a.y-y)<14);
    if(k){if(directory[k.route])location.href=directory[k.route];else setPlace(k.route);}};
  const navigate=initial=>{const fragment=location.hash.slice(1),p=params.get("view");
    setPlace(shots[fragment]?fragment:shots[p]?p:"gate");setView(fragment==="plan"||p==="plan"?"plan":"orbit");choose(names[fragment]?fragment:params.get("case")||"nominal",initial);};
  navigate(true);addEventListener("hashchange",()=>navigate(false));new ResizeObserver(()=>{if(run){draw();graph();}}).observe(scene);
  window.shippingDoorInspection=()=>({run_id:run.poses.run_id,tick:run.poses.frames[index].tick,time_s:run.poses.frames[index].time_s,condition:run.kind,
    phase:run.samples[index][1],seq:run.samples[index][0],place,mode,scope:run.mode,source:run.source,sceneDraw:drawn,texturesReady,playing,
    binds:Object.fromEntries(Object.entries(binds).map(([key,groups])=>[key,groups.map(g=>[...g.position.toArray(),...g.quaternion.toArray()])])),
    camera:cam.position.toArray(),cameraQuaternion:cam.quaternion.toArray(),fov:cam.fov});
  document.body.dataset.ready="yes";
})().catch(error=>{document.getElementById("phase").textContent="Recording unavailable";document.getElementById("explain").textContent=error.message;console.error(error);});
