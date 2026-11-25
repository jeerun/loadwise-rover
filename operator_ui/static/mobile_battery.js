(async()=>{
  "use strict";
  const $=id=>document.getElementById(id),T=THREE,clip=$("time"),surface=$("scene");
  const compressed=Uint8Array.from(atob($("dataset").textContent),c=>c.charCodeAt(0));
  const data=await new Response(new Blob([compressed]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
  const fields=Object.fromEntries(data.fields.map((v,i)=>[v,i])),params=new URLSearchParams(location.search);
  if(params.has("photo"))document.body.dataset.photo="true";
  const oldCanvas=$("machine"),plan=document.createElement("canvas");plan.hidden=true;
  plan.setAttribute("aria-label","Measured top-down view of the carrier and both battery packs");surface.prepend(plan);
  const world=new T.Scene();world.background=new T.Color(0xbfc6c0);world.fog=new T.FogExp2(0xd6d9cf,.031);
  const cam=new T.PerspectiveCamera(36,1,.022,90);cam.up.set(0,0,1);
  let gl=null,sceneDraw=false,texturesReady=false;
  const contactShadows=[];
  T.DefaultLoadingManager.onLoad=()=>{texturesReady=true;draw();};
  try{gl=new T.WebGLRenderer({canvas:oldCanvas,antialias:true,powerPreference:"high-performance",preserveDrawingBuffer:true});
    gl.setPixelRatio(Math.min(devicePixelRatio,2));gl.outputColorSpace=T.SRGBColorSpace;gl.toneMapping=T.ACESFilmicToneMapping;
    gl.toneMappingExposure=1.03;gl.shadowMap.enabled=true;gl.shadowMap.type=T.PCFSoftShadowMap;
  }catch(e){oldCanvas.hidden=true;}
  if(gl){
    world.environment=factoryShopLight(T);world.environmentIntensity=.62;
    world.add(new T.HemisphereLight(0xe8f0fc,0xb0a48a,1.25));
    const key=new T.DirectionalLight(0xffedcd,3.1);key.position.set(33.5,-6.4,6.2);key.target.position.set(30.65,-2.9,.1);
    key.castShadow=true;key.shadow.mapSize.set(2048,2048);Object.assign(key.shadow.camera,{left:-3.6,right:3.6,top:3.6,bottom:-3.6,near:.5,far:16});
    key.shadow.normalBias=.001;key.shadow.bias=-.00015;world.add(key,key.target);
    const textures=new T.TextureLoader(),floorTex=id=>{const tx=textures.load("data:image/jpeg;base64,"+$(id).textContent);tx.wrapS=tx.wrapT=T.RepeatWrapping;tx.anisotropy=8;return tx;};
    const concrete=floorTex("concrete");concrete.colorSpace=T.SRGBColorSpace;
    const mat=new T.MeshStandardMaterial({color:0xa0a6a4,map:concrete,normalMap:floorTex("grain"),normalScale:new T.Vector2(.12,.12),roughness:.72});
    // Keep the surveyed grain scale, presenting it as a sealed indoor service slab.
    mat.onBeforeCompile=shader=>{shader.fragmentShader=shader.fragmentShader.replace("#include <map_fragment>",
      "#include <map_fragment>\nfloat slabGrain=dot(diffuseColor.rgb,vec3(.2126,.7152,.0722));diffuseColor.rgb=mix(vec3(.231,.244,.229),vec3(slabGrain),.21);");};
    outboundHall(T,world,data.bounds,data.extension,{"/World/GuardianFinish/Dispatch_068":mat});
    world.traverse(m=>{if(m.isMesh)m.receiveShadow=true;});
    const cv=document.createElement("canvas");cv.width=cv.height=128;const cx=cv.getContext("2d"),r=cx.createRadialGradient(64,64,0,64,64,64);
    r.addColorStop(0,"rgba(22,30,26,.73)");r.addColorStop(.52,"rgba(25,30,26,.35)");r.addColorStop(1,"rgba(30,32,29,0)");
    cx.fillStyle=r;cx.fillRect(0,0,128,128);const tex=new T.CanvasTexture(cv);
    for(const name of ["base","wheel_fl","wheel_fr","wheel_rl","wheel_rr"]){
      const base=name==="base",shadow=new T.Mesh(new T.PlaneGeometry(base?1.08:.19,base?.63:.12),
        new T.MeshBasicMaterial({map:tex,transparent:true,opacity:base?.60:.82,depthWrite:false,toneMapped:false}));
      shadow.renderOrder=1;world.add(shadow);contactShadows.push([name,shadow]);
    }
  }
  const binds=gl?buildMobileBattery(T,world,data.runs[0],data.optical):{};
  const explanations={ISOLATE:"The stationary machine has reached its dock. Traction is held while service power is isolated.",
    UNLOCK:"The station commands the carrier latch to open.",EXTRACT:"The rollers move the outgoing pack from the carrier onto the dock.",
    INDEX:"The shuttle aligns its replacement pocket with the carrier tray.",INSERT:"The replacement pack travels across the interface onto the carrier.",
    LATCH:"The replacement is seated at the physical stop. The station commands the latch to close.",
    ENERGIZE:"The controller requests power after the latch closes.",DEPART:"The station releases the carrier for its outbound drive."};
  let run=null,which=0,ix=0,playing=false,mode="station",az=0,elev=0,dist=1,drag=null,last=0,startT=0,startWall=0;
  const bank={station:[1.48,-1.75,.94],pack:[.61,-1.04,.81]};
  const nameOf={station:"Workcell camera",pack:"Side-loading tray",plan:"Measured floor plan"};
  const pretty=s=>s.toLowerCase().replaceAll("_"," ").replace(/^./,x=>x.toUpperCase());
  function setCamera(id){
    mode=gl?id:"plan";az=elev=0;dist=1;
    plan.hidden=mode!=="plan";plan.style.display=mode==="plan"?"block":"none";
    oldCanvas.style.display=mode==="plan"?"none":"block";
    $("viewName").textContent=nameOf[mode];
    for(const b of document.querySelectorAll("[data-view]")){b.setAttribute("aria-pressed",String(b.dataset.view===mode));b.disabled=!gl&&b.dataset.view!=="plan";}
    draw();
  }
  function apply(i){
    ix=Math.max(0,Math.min(i,run.poses.frames.length-1));clip.value=ix;
    const f=run.poses.frames[ix],t=f.time_s,v=run.samples[ix],s=k=>v[fields[k]];
    for(const [k,groups] of Object.entries(binds))groups.forEach((g,j)=>{const p=f.poses[k][j];g.position.fromArray(p);g.quaternion.fromArray(p,3);});
    for(const [name,decal] of contactShadows){
      const p=f.poses.carrier[run.poses.link_order.carrier.indexOf(name)];
      decal.position.set(p[0],p[1],.0013);
      decal.visible=name==="base"||p[2]-.1<.002;
    }
    $("now").textContent=t.toFixed(2)+" / "+run.poses.frames.at(-1).time_s.toFixed(2)+" s";
    const idFail=run.wrong_id&&String(s("reason")).includes("ID");
    $("action").textContent=idFail?"Pack ID refused":s("action")==="HOLD"?pretty(s("reason")):pretty(s("action"));
    $("explain").textContent=idFail?"The received pack ID differs from the registered ID. Departure remains inhibited.":
      explanations[s("action")]||("The station reports “"+pretty(s("reason"))+"”. Drive approval is shown below.");
    const speed=x=>Math.abs(x)<.0005?"0.000":x.toFixed(3);
    $("approved").textContent=speed(s("approved_mps"));$("observed").textContent=speed(s("speed_mps"));
    $("position").textContent=s("x_m").toFixed(3);$("index").textContent=(s("index_m")*1000).toFixed(1);
    $("support").replaceChildren();const supportTitle=document.createElement("strong");supportTitle.textContent="Measured pack support";$("support").append(supportTitle);
    $("support").append("Outgoing · "+(s("old_surface")||"no fresh contact")+"  /  Replacement · "+(s("new_surface")||"no fresh contact"));
    const timeline=[...$("events").children].sort((a,b)=>+a.dataset.ix-+b.dataset.ix),current=timeline.filter(b=>+b.dataset.ix<=ix).at(-1);
    for(const b of timeline)b.setAttribute("aria-current",String(b===current));
    draw();plot();
  }
  function choose(index){
    which=index;run=data.runs[index];stop();clip.max=run.poses.frames.length-1;
    for(const [j,b] of [...$("conditions").children].entries())b.setAttribute("aria-pressed",String(j===index));
    $("mode").textContent=run.mode==="QNX"?"Recorded QNX 8.0 · Gazebo":"Host reference · Gazebo";
    $("ownership").textContent=run.mode==="QNX"?"QNX station decision":"Host station decision";
    const final=run.poses.frames.at(-1).poses,delta=final.carrier[0][0]-run.plan.dock_x_m;
    $("outcome").textContent=run.released?
      "The released carrier ended "+delta.toFixed(3)+" m beyond the dock. The replacement ended on "+(run.samples.at(-1)[fields.new_surface]||"an unobserved support")+".":
      (run.wrong_id?"The ID differs from the registered value. ":"")+"The recording ended without a departure permit.";
    if(run.audit){
      const a=run.audit;
      $("outcome").textContent=run.released?"After release at "+a.first_release.time_s.toFixed(2)+" s, the carrier travelled "+
        a.departure_travel_m.toFixed(3)+" m. "+a.new_tray_contact_moving_samples+" of "+a.postrelease_moving_samples+
        " moving samples confirmed tray contact.":a.id_refusal_samples+" ID refusals were recorded. The carrier stayed at the exchange station.";
    }
    const lines=["Run  "+run.poses.run_id,"Model  Mobile side-loading Endurance","Control  "+run.mode+
      " · "+run.sequence_count+" station and drive cycles","World  "+run.files["world.sdf"],"Source  "+run.source];
    for(const [k,record] of Object.entries(run.native)){const hash=Object.entries(record).find(([a,b])=>a.includes("sha256")&&typeof b==="string");
      lines.push(pretty(k)+" guest  "+Object.values(record.guest_identity).filter(v=>typeof v==="string").join(" / "));
      if(hash)lines.push(pretty(k)+" executable  "+hash[1]);}
    if(run.audit)lines.push("Independent verification  "+run.audit.outcome+" · "+run.audit.native_replies+" QNX replies","Audit SHA-256  "+run.audit_sha256);
    $("proof").textContent=lines.join("\n");$("events").replaceChildren();
    const events=[["Start",0],["Dock",run.events.DOCK],["Extract",run.events.EXTRACT],["Index",run.events.INDEX],
      ["Insert",run.events.INSERT],["ID refusal",run.events.ID_REFUSAL],["Release",run.events.DEPART],["End",run.poses.frames.length-1]];
    for(const [text,index] of events)if(Number.isInteger(index)){const b=document.createElement("button");b.textContent=text;b.dataset.ix=index;
      b.onclick=()=>{stop();apply(index);};$("events").append(b);}
    $("play").textContent="Play";
    const start=params.has("tick")?run.poses.frames.findIndex(f=>f.tick===Number(params.get("tick"))):-1;
    apply(start>=0?start:run.wrong_id?(run.events.ID_REFUSAL??0):(run.events.INSERT??run.events.INDEX??0));
  }
  function draw(){
    if(!run)return;
    if(mode==="plan"||!gl){drawPlan();return;}
    const f=run.poses.frames[ix],c=f.poses.carrier[0],dk=f.poses.dock[0],sh=f.poses.dock[1];
    const detail=mode==="pack",p=new T.Vector3(detail?.63*c[0]+.37*sh[0]:.52*c[0]+.48*dk[0],
      detail?.64*c[1]+.36*sh[1]:.52*c[1]+.48*sh[1],detail?.23:.21);
    const d=bank[mode],view=new T.Vector3(...d),r=view.length();
    const radius=dist*r*Math.max(1,1.45/Math.max(.45,surface.clientWidth/surface.clientHeight));
    const yaw=Math.atan2(view.y,view.x)+az,el=Math.max(.13,Math.min(1.47,Math.asin(view.z/r)+elev));
    cam.position.copy(p).add(new T.Vector3(Math.cos(el)*Math.cos(yaw),Math.cos(el)*Math.sin(yaw),Math.sin(el)).multiplyScalar(radius));
    cam.aspect=surface.clientWidth/surface.clientHeight;cam.lookAt(p);cam.updateProjectionMatrix();
    gl.setSize(surface.clientWidth,surface.clientHeight,false);gl.render(world,cam);sceneDraw=true;
  }
  function canvas2d(el){
    const bounds=el.getBoundingClientRect(),dpr=Math.min(2,devicePixelRatio);
    const w=Math.max(1,Math.round(bounds.width*dpr)),h=Math.max(1,Math.round(bounds.height*dpr));
    if(el.width!==w||el.height!==h){el.width=w;el.height=h;}
    const g=el.getContext("2d");g.setTransform(dpr,0,0,dpr,0,0);return [g,bounds.width,bounds.height];
  }
  function drawPlan(){
    const [g,w,h]=canvas2d(plan);g.fillStyle="#223a34";g.fillRect(0,0,w,h);
    const f=run.poses.frames[ix],car=f.poses.carrier[0],dock=f.poses.dock[0],sh=f.poses.dock[1];
    const mx=(run.plan.exit_x_m+run.plan.start_x_m)/2,my=dock[1]-.24,scale=Math.min(w/3.96,h/1.80);
    const xy=(x,y)=>[w/2+(x-mx)*scale,h/2-(y-my)*scale];
    g.strokeStyle="#385248";g.lineWidth=1;
    for(let x=Math.floor(mx-4);x<mx+4;x+=.25){const [px]=xy(x,0);g.beginPath();g.moveTo(px,0);g.lineTo(px,h);g.stroke();}
    for(let y=Math.floor(my-2);y<my+2;y+=.25){const [,py]=xy(0,y);g.beginPath();g.moveTo(0,py);g.lineTo(w,py);g.stroke();}
    function shape(p,offset,size,color){
      const [u,v]=xy(p[0],p[1]);const yaw=Math.atan2(2*(p[6]*p[5]+p[3]*p[4]),1-2*(p[4]**2+p[5]**2));
      g.save();g.translate(u,v);g.rotate(-yaw);g.fillStyle=color;
      g.fillRect((offset[0]-size[0]/2)*scale,(-offset[1]-size[1]/2)*scale,size[0]*scale,size[1]*scale);g.restore();
    }
    const colors={carrier:"#a6b9ae",dock:"#73827d",outgoing:"#56625c",replacement:"#e2a159"};
    for(const id of ["dock","carrier","outgoing","replacement"]){
      const order=run.poses.link_order[id];order.forEach((link,j)=>{for(const v of run.shape[id][link]){
        let sz=v.size;if(v.kind==="cylinder")sz=[2*v.size[0],v.size[1]];
        shape(f.poses[id][j],v.pose,sz,link.startsWith("wheel")?"#141f1c":colors[id]);
      }});
    }
    g.fillStyle="#eff1df";g.font="bold 13px system-ui";g.fillText("Carrier",...xy(car[0]-.30,car[1]+.43));g.fillText("Dock shuttle",...xy(sh[0]-.4,dock[1]-.86));
  }
  function plot(){
    const [g,w,h]=canvas2d($("plot")),ymax=.36,base=h-10,amp=h-18;
    g.clearRect(0,0,w,h);g.strokeStyle="#cbd3c6";g.setLineDash([]);g.beginPath();g.moveTo(0,base);g.lineTo(w,base);g.stroke();
    const every=Math.max(1,Math.floor(run.samples.length/(w*1.4)));
    for(const [name,clr,dash] of [["speed_mps","#237767",[]],["approved_mps","#a65e23",[4,3]]]){
      g.strokeStyle=clr;g.lineWidth=1.6;g.setLineDash(dash);g.beginPath();
      for(let i=0;i<run.samples.length;i+=every){const x=i*w/(run.samples.length-1),y=base-run.samples[i][fields[name]]/ymax*amp;
        if(i===0)g.moveTo(x,y);else g.lineTo(x,y);}g.stroke();
    }
    const x=w*ix/(run.samples.length-1);g.setLineDash([]);g.strokeStyle="#243b30";g.beginPath();g.moveTo(x,0);g.lineTo(x,h);g.stroke();
  }
  function stop(){playing=false;$("play").textContent="Play";}
  function toggle(){if(playing){stop();return;}if(ix===run.poses.frames.length-1)apply(0);
    playing=true;startWall=performance.now();startT=run.poses.frames[ix].time_s;$("play").textContent="Pause";requestAnimationFrame(animate);}
  function animate(t){if(!playing)return;const end=run.poses.frames.at(-1).time_s,desired=Math.min(end,startT+(t-startWall)/1000);
    let next=ix;while(next+1<run.poses.frames.length&&run.poses.frames[next+1].time_s<=desired+1e-8)next++;
    if(next!==ix)apply(next);if(desired>=end)stop();else requestAnimationFrame(animate);}
  for(const b of document.querySelectorAll("[data-view]"))b.onclick=()=>setCamera(b.dataset.view);
  for(const [index,r] of data.runs.entries()){const b=document.createElement("button");b.textContent=r.wrong_id?"Wrong pack ID":"Registered pack";b.onclick=()=>choose(index);$("conditions").append(b);}
  clip.oninput=()=>{stop();apply(+clip.value);};$("play").onclick=toggle;
  oldCanvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];oldCanvas.setPointerCapture(e.pointerId);};
  oldCanvas.onpointermove=e=>{if(drag){az-=(e.clientX-drag[0])*.007;elev+=(e.clientY-drag[1])*.006;drag=[e.clientX,e.clientY];draw();}};
  oldCanvas.onpointerup=oldCanvas.onpointercancel=()=>{drag=null;};oldCanvas.onwheel=e=>{e.preventDefault();dist=Math.max(.48,Math.min(2.4,dist*Math.exp(e.deltaY*.0013)));draw();};
  oldCanvas.onkeydown=e=>{if(["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key)){e.preventDefault();az+=e.key==="ArrowLeft"?.13:e.key==="ArrowRight"?-.13:0;
    elev+=e.key==="ArrowUp"?.09:e.key==="ArrowDown"?-.09:0;draw();}};
  setCamera(params.get("view")==="pack"?"pack":params.get("view")==="plan"?"plan":"station");choose(location.hash==="#wrong-id"&&data.runs.length>1?1:0);
  addEventListener("hashchange",()=>{if(data.runs.length>1)choose(location.hash==="#wrong-id"?1:0);});
  window.addEventListener("resize",()=>{draw();plot();});
  window.mobileBatteryInspection=()=>({which,run_id:run.poses.run_id,tick:run.poses.frames[ix].tick,time_s:run.poses.frames[ix].time_s,
    sceneDraw,texturesReady,mode,scope:run.mode,playing,binds:Object.fromEntries(Object.entries(binds).map(([k,g])=>[k,g.map(n=>[...n.position.toArray(),...n.quaternion.toArray()])])),
    camera:cam.position.toArray(),cameraQuaternion:cam.quaternion.toArray(),fov:cam.fov,source:run.source});
  document.body.dataset.ready="yes";
  if(gl&&document.fonts?.ready)document.fonts.ready.then(draw);
})().catch(e=>{document.getElementById("action").textContent="Recording unavailable";document.getElementById("explain").textContent=e.message;console.error(e);});
