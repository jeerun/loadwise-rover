/* Human-driven practice in the shipping aisle. The QNX evidence owns its own poses. */
function installSquarePilot({T,world,gl,canvas,site,shipping,dispatch,reg,renderMap,home}) {
  const startButton=document.getElementById("takeControl");
  if(!gl || !reg){startButton.disabled=true;startButton.title="3D driving requires WebGL. The factory plan is available.";return;}
  const dialog=document.createElement("dialog");
  dialog.id="pilot";dialog.setAttribute("aria-labelledby","pilotTitle");
  dialog.innerHTML='<div class="pilot-view"></div><header class="pilot-head"><div><small>LoadWise Rover · Browser driving practice</small><h2 id="pilotTitle">Shipping aisle</h2></div><button type="button" id="leavePilot">Factory map ↗</button></header><div class="pilot-order"><label>Deliver to <select id="pilotDestination"><option value="shipping">Shipping F</option><option value="dispatch">Dispatch E</option></select></label><button type="button" id="pilotCamera">Overhead view</button></div><footer class="pilot-console"><div class="pilot-instruments"><div><small>Ground speed</small><b id="pilotSpeed"></b></div><div><small>To bay</small><b id="pilotDistance"></b></div><button type="button" id="resetPilot">Restart</button></div><p id="pilotHint" role="status"></p><div class="pilot-touch" aria-label="Driving controls"><button data-drive="left" aria-label="Steer left">◀</button><button data-drive="right" aria-label="Steer right">▶</button><button data-drive="reverse">Reverse</button><button data-drive="brake">Brake</button><button data-drive="forward">Drive</button></div><small class="pilot-keys">W / S drive or reverse · A / D steer · Space brake</small></footer>';
  const style=document.createElement("style");
  style.textContent=`
    #pilot{position:fixed;inset:0;margin:auto;width:100vw;height:100dvh;max-width:none;max-height:none;border:0;padding:0;background:#9eaeb4;color:#f2f3ed;overflow:hidden;font:500 15px/1.35 system-ui,sans-serif}
    #pilot::backdrop{background:#20292c}#pilot .pilot-view,#pilot #world{position:absolute;inset:0;width:100%;height:100%;display:block}
    #pilot button,#pilot select{font:inherit;min-height:42px;padding:7px 14px;cursor:pointer;border:1px solid #6a7978;border-radius:3px;background:#202b2b;color:#fff}
    #pilot button:focus-visible,#pilot select:focus-visible{outline:3px solid #ffbf71;outline-offset:2px}
    #pilot header,#pilot footer,#pilot .pilot-order{position:absolute;z-index:1;left:max(16px,env(safe-area-inset-left));right:max(16px,env(safe-area-inset-right))}
    #pilot header{top:max(15px,env(safe-area-inset-top));display:flex;align-items:start;justify-content:space-between;gap:8px;pointer-events:none;height:auto;min-height:0;padding:0;border:0;background:transparent}
    #pilot header div{background:#172425ed;padding:9px 16px;border-left:3px solid #ef9953}#pilot h2{margin:2px 0 0;font:bold clamp(24px,3vw,42px)/1.04 system-ui}#pilot header button{pointer-events:auto}
    #pilot small{font:600 11px/1.25 ui-monospace,monospace;letter-spacing:.035em;color:#d8dfdb}#pilot .pilot-order{top:106px;right:auto;display:flex;align-items:center;gap:8px}
    #pilot label{display:flex;align-items:center;gap:7px;padding-left:12px;background:#172425eb;border-radius:3px}
    #pilot .pilot-console{bottom:max(12px,env(safe-area-inset-bottom));right:auto;max-width:calc(100% - 32px);padding:12px 15px;background:#142122f2;border-left:3px solid #eb9859}
    #pilot .pilot-instruments{display:flex;gap:23px;align-items:center}#pilot .pilot-instruments b{display:block;color:#fff;font:650 18px ui-monospace,monospace;white-space:nowrap}
    #pilot p{margin:8px 0;color:#fff;font-size:14px}#pilot .pilot-touch{display:flex;gap:5px;margin-bottom:6px}#pilot .pilot-touch button{touch-action:none;user-select:none;padding:7px 12px}
    #pilot [data-drive=forward]{background:#edac67;color:#172425;border-color:#edac67;font-weight:700}#pilot [data-drive][aria-pressed=true]{background:#e7efed;color:#152122}
    @media(max-width:600px){#pilot header{left:8px;right:8px;top:8px}#pilot header div{padding:7px 10px}#pilot header button{font-size:13px;padding:8px}#pilot header small{font-size:9px}#pilot .pilot-order{left:8px;top:76px;font-size:13px}#pilot .pilot-console{left:8px;right:8px;max-width:none}#pilot .pilot-touch button{flex:1;padding:5px}.pilot-keys{display:none}}
    @media(max-height:470px){#pilot .pilot-order{top:78px}#pilot .pilot-console{left:auto;right:8px}#pilot .pilot-keys{display:none}}
  `;
  document.head.append(style);document.body.append(dialog);
  const $=id=>dialog.querySelector("#"+id),view=dialog.querySelector(".pilot-view"),parent=canvas.parentNode,next=canvas.nextSibling;
  dialog.querySelector(".pilot-head small").textContent="LoadWise Rover · Browser simulation";
  const send=document.createElement("button");
  send.type="button";send.id="pilotDispatch";send.textContent="Send carrier";
  $("pilotCamera").before(send);
  const status=document.createElement("output");status.id="pilotMission";status.setAttribute("aria-live","polite");
  dialog.querySelector(".pilot-head div").append(status);
  style.textContent+=`
    #pilotDispatch{background:#edac67!important;color:#172425!important;border-color:#edac67!important;font-weight:700!important}
    #pilotMission{display:block;color:#ffe5bf;font:600 12px/1.3 system-ui}
    @media(max-width:600px){#pilot .pilot-order{top:91px;gap:4px;font-size:12px}#pilot .pilot-order button,#pilot .pilot-order select{padding:6px}}
    @media(max-height:470px){#pilot .pilot-order{top:8px;left:42%;right:auto}}
  `;
  const links=reg.binds.rover,names=shipping.runs[0].poses.link_order.rover;
  const camera=new T.PerspectiveCamera(44,1,.045,115);camera.up.set(0,0,1);
  const rig=new T.Group(),marker=new T.Group(),zAxis=new T.Vector3(0,0,1),yAxis=new T.Vector3(0,1,0);
  rig.name="Practice carrier";
  const base=links[names.indexOf("base")];world.updateMatrixWorld(true);
  const origin=base.getWorldPosition(new T.Vector3()),pose=base.getWorldQuaternion(new T.Quaternion());
  const front=new T.Vector3(1,0,0).applyQuaternion(pose);
  const undoHeading=new T.Quaternion().setFromAxisAngle(zAxis,-Math.atan2(front.y,front.x));origin.z=0;
  const wheels=links.map((obj,i)=>{
    const part=obj.clone(true);
    // Fleet mode hides its recorded link roots. The independently driven carrier owns its visibility.
    part.visible=true;
    part.position.copy(obj.getWorldPosition(new T.Vector3()).sub(origin).applyQuaternion(undoHeading));
    part.quaternion.copy(obj.getWorldQuaternion(new T.Quaternion()).premultiply(undoHeading));rig.add(part);
    return {part,name:names[i],rest:part.quaternion.clone()};
  });
  // A short-range contact wash keeps the four tyre patches legible in the browser's direct-light renderer.
  // It lies on the practice surface. Its dimensions come from the registered wheel centres and radius.
  const occlusionCanvas=document.createElement("canvas");occlusionCanvas.width=occlusionCanvas.height=128;
  const paint=occlusionCanvas.getContext("2d"),falloff=paint.createRadialGradient(64,64,2,64,64,64);
  for(const [stop,alpha] of [[0,.79],[.34,.68],[.62,.34],[.84,.095],[1,0]])falloff.addColorStop(stop,"rgba(25,27,24,"+alpha+")");
  paint.fillStyle=falloff;paint.fillRect(0,0,128,128);
  const wash=new T.CanvasTexture(occlusionCanvas);wash.colorSpace=T.SRGBColorSpace;
  const quad=new T.PlaneGeometry(1,1);
  function contact(px,py,w,h,opacity){
    const ink=new T.MeshBasicMaterial({map:wash,transparent:true,opacity,depthWrite:false,polygonOffset:true,polygonOffsetFactor:-1});
    const m=new T.Mesh(quad,ink);m.position.set(px,py,.016);m.scale.set(w,h,1);m.renderOrder=1;rig.add(m);
  }
  contact(0,0,shipping.pilotVehicle.contact_half_length_m*3.1,site.vehicles.carrier.width_m*1.32,.67);
  for(const {part,name} of wheels.filter(w=>w.name.startsWith("wheel_"))){
    const radius=shipping.pilotVehicle.wheel_radius_m;contact(part.position.x,part.position.y,radius*2.9,radius*1.7,.86);
  }
  const corners=new T.BufferGeometry().setFromPoints([[-.64,-.43],[.64,-.43],[.64,.43],[-.64,.43]].map(([x,y])=>new T.Vector3(x,y,.023)));
  marker.add(new T.LineLoop(corners,new T.LineBasicMaterial({color:0xffbb54})));
  const mark=new T.Mesh(new T.RingGeometry(.19,.23,48),new T.MeshBasicMaterial({color:0xffae42,side:T.DoubleSide}));
  mark.position.z=.024;marker.add(mark);rig.visible=marker.visible=false;world.add(rig,marker);
  const door=shipping.site.door,centerY=door.center_xy_m[1],aisle=shipping.site.aisle_bounds_xy_m;
  const lane=[door.start_x_m-1.6,door.exit_x_m+1.6,aisle[2],aisle[3]];
  const obstacles=shipping.pilotSolids.filter(([,c,s])=>c[2]-s[2]/2<.8&&c[2]+s[2]/2>.06);
  const keys=new Set(),touch=new Map(),bindings={KeyW:"forward",ArrowUp:"forward",KeyS:"reverse",ArrowDown:"reverse",KeyA:"left",ArrowLeft:"left",KeyD:"right",ArrowRight:"right",Space:"brake"};
  let driveAxis=0,turnAxis=0;
  const stick=createSquareDriveStick({dialog,onChange:({x,y})=>{driveAxis=y;turnAxis=-x;if(x||y)manualInput();}});
  const model=shipping.pilotVehicle,wb=2*model.contact_half_length_m,halfL=model.contact_half_length_m+model.wheel_radius_m,halfW=site.vehicles.carrier.width_m/2;
  const sun=world.children.find(o=>o.isDirectionalLight&&o.castShadow);
  const framing=sun?{position:sun.position.clone(),target:sun.target.position.clone(),camera:sun.shadow.camera.clone(),bias:sun.shadow.normalBias}:null;
  const aim=new T.Vector3(),eye=new T.Vector3();
  const hasCameras=!!shipping.drivePhotography,shot=document.createElement("output");
  const follow=createSquareDriveFollow(T,camera,door),viewer=document.createElement("select");
  const onboard=createSquareDriveOnboard(T,camera,wheels[names.indexOf("base")].part);
  const practiceRoof=createSquarePracticeRoof(T,reg.aisleFinish?.ceiling,site.bounds_xy_m[0]+.12);
  viewer.setAttribute("aria-label","Driving camera");
  viewer.add(new Option("Follow rover","follow"));
  viewer.add(new Option("Onboard front","onboard-front"));
  viewer.add(new Option("Onboard rear","onboard-rear"));
  if(hasCameras)viewer.add(new Option("Floor cameras","floor"));
  viewer.add(new Option("Overhead","overhead"));
  viewer.add(new Option("Front detail","front"));
  const requestedCamera=new URLSearchParams(location.search).get("camera");
  if(Array.from(viewer.options).some(option=>option.value===requestedCamera))viewer.value=requestedCamera;
  $("pilotCamera").replaceWith(viewer);viewer.id="pilotCamera";
  style.textContent+=`
    @media(min-width:601px) and (min-height:471px){#pilot .pilot-order{top:136px}}
    @media(max-width:370px){#pilot[data-stick-present] .pilot-order label:first-child{font-size:0;gap:0;padding-left:0}}
  `;
  shot.id="pilotShot";shot.setAttribute("aria-label","Current camera");
  Object.assign(shot.style,{display:"block",color:"#eadbc6",font:"600 11px/1.4 ui-monospace, monospace",marginTop:"3px"});
  dialog.querySelector(".pilot-head div").append(shot);
  let photo=null,x,y,yaw,speed,steer,spin,goal,arrived,blocked,raf=0,last=0,previous=[],oldRatio,canvasWasHidden,inertRoute=[],live=false;
  let mode="ready",route=null,routeIndex=0,requestNumber=0;
  function manualInput(){if(!arrived){if(mode==="requesting")requestNumber++;mode="manual";}}
  function destinationChanged(){
    requestNumber++;clearControls();route=null;routeIndex=0;blocked=false;
    goal=$("pilotDestination").value==="dispatch"?door.start_x_m:door.exit_x_m;
    arrived=Math.hypot(x-goal,y-centerY)<.08&&Math.abs(speed)<.05;
    mode=arrived?"docked":"ready";marker.position.set(goal,centerY,0);sync();
  }
  async function dispatchMission(){
    if(mode==="auto"||mode==="requesting"){requestNumber++;mode="paused";clearControls();sync();return;}
    const dest=$("pilotDestination").value,origin=dest==="shipping"?"dispatch":"shipping";
    const row=dispatch.cases.find(c=>c.case==="carrier-"+origin+"-"+dest+"-open");
    const ticket=++requestNumber;
    route=row;
    if(row&&window.squarePresenterRoute){
      clearControls();mode="requesting";sync();
      try{
        const reply=await window.squarePresenterRoute(row);if(ticket!==requestNumber)return;route=reply;
      }catch{if(ticket!==requestNumber)return;mode="held";route=null;sync();return;}
    }
    const points=route?.xy_m;
    if(route?.decision!=="ADMIT"||!Array.isArray(points)||points.length<2||
      points.some(p=>Math.abs(p[1]-centerY)>.01)||Math.abs(points.at(-1)[0]-goal)>.01){
      clearControls();mode="held";route=null;sync();return;
    }
    clearControls();blocked=false;routeIndex=1;
    const dir=Math.sign(goal-points[0][0]);
    while(routeIndex<points.length-1&&dir*(points[routeIndex][0]-x)<.18)routeIndex++;
    mode="auto";sync();
  }
  function reset(){
    x=door.start_x_m;y=centerY;yaw=0;speed=steer=spin=0;arrived=blocked=false;
    $("pilotDestination").value="shipping";follow.reset();photo?.reset();destinationChanged();
  }
  function clearControls(){
    keys.clear();touch.clear();stick.reset();
    for(const b of dialog.querySelectorAll("[data-drive]"))b.setAttribute("aria-pressed","false");
  }
  function pressed(key){return [...keys].some(code=>bindings[code]===key)||[...touch.values()].includes(key);}
  function approach(v,target,max){return v+Math.max(-max,Math.min(max,target-v));}
  function fits(px,py,a){
    const c=Math.abs(Math.cos(a)),s=Math.abs(Math.sin(a)),rx=halfL*c+halfW*s,ry=halfL*s+halfW*c;
    if(px-rx<lane[0]||px+rx>lane[1]||py-ry<lane[2]||py+ry>lane[3])return false;
    return !obstacles.some(([,p,b])=>Math.abs(px-p[0])<rx+b[0]/2&&Math.abs(py-p[1])<ry+b[1]/2);
  }
  function step(dt){
    const forward=pressed("forward"),reverse=pressed("reverse"),left=pressed("left"),right=pressed("right");
    const dir=forward||reverse?Number(forward)-Number(reverse):driveAxis;
    const steering=left||right?Number(left)-Number(right):turnAxis;
    const steerMax=Math.min(.56,model.steer_limit_rad);
    let steeringRequest=steering*steerMax,speedRequest=dir*(dir>0?1.65:.85);
    if(mode==="auto"){
      const pts=route.xy_m,sign=Math.sign(goal-pts[0][0]);
      while(routeIndex<pts.length-1&&sign*(pts[routeIndex][0]-x)<.30)routeIndex++;
      const target=pts[routeIndex],dx=target[0]-x,dy=target[1]-y;
      const desiredYaw=Math.atan2(dy,dx),forward=Math.cos(desiredYaw-yaw)>=0?1:-1;
      const look=desiredYaw-yaw-(forward<0?Math.PI:0);
      steeringRequest=Math.max(-steerMax,Math.min(steerMax,forward*Math.atan2(2*wb*Math.sin(look),Math.max(.48,Math.min(1.4,Math.hypot(dx,dy))))));
      const remaining=Math.hypot(x-goal,y-centerY);
      speedRequest=forward*Math.min(forward>0?1.20:.80,Math.sqrt(2*.78*Math.max(0,remaining-.035)),1.1*remaining);
    }
    const stopping=pressed("brake")||arrived||["paused","ready","held","requesting"].includes(mode);
    steer=approach(steer,steeringRequest,Math.min(2,model.steer_rate_rad_s)*dt);
    speed=approach(speed,stopping?0:speedRequest,(stopping?2.8:speedRequest===0?.9:1.25)*dt);
    const turn=speed*Math.tan(steer)/wb*dt,mid=yaw+turn/2;
    const nx=x+speed*Math.cos(mid)*dt,ny=y+speed*Math.sin(mid)*dt;
    if(fits(nx,ny,yaw+turn)){if(Math.abs(speed)>.015)blocked=false;x=nx;y=ny;yaw+=turn;spin+=speed*dt/model.wheel_radius_m;}
    else{blocked=true;speed=0;if(mode==="auto")mode="paused";}
    if((mode==="auto"||mode==="manual")&&!arrived&&Math.hypot(x-goal,y-centerY)<(mode==="auto"?.09:.42)&&Math.abs(speed)<.05){
      arrived=true;mode="docked";speed=0;clearControls();
    }
  }
  const steerQ=new T.Quaternion(),spinQ=new T.Quaternion();
  function sync(dt=0){
    rig.position.set(x,y,0);rig.rotation.z=yaw;steerQ.setFromAxisAngle(zAxis,steer);spinQ.setFromAxisAngle(yAxis,spin);
    for(const {part,name,rest} of wheels){
      part.quaternion.copy(rest);if(name.startsWith("wheel"))part.quaternion.premultiply(spinQ);
      if(name.endsWith("_fl")||name.endsWith("_fr"))part.quaternion.premultiply(steerQ);
    }
    // At portrait aspect retain both rims and the top of the load between the operator controls.
    const portrait=Math.max(1,Math.min(1.75,.88/camera.aspect)),c=Math.cos(yaw),s=Math.sin(yaw);
    const lens=viewer.value,overhead=lens==="overhead",mounted=lens.startsWith("onboard-");
    if(reg.aisleFinish)reg.aisleFinish.ceiling.visible=!overhead;
    practiceRoof.visible=live&&!overhead&&lens!=="floor";
    const fov=lens==="follow"||lens==="floor"?52:44;
    if(!mounted){camera.up.set(0,0,1);if(camera.fov!==fov){camera.fov=fov;camera.updateProjectionMatrix();}}
    if(mounted){onboard.update(lens);}
    else if(lens==="follow"||lens==="floor"){follow.update(x,y,yaw,speed,dt);}
    else{
      if(overhead){eye.set(x-1.75*c,y-1.75*s,4.8*portrait);aim.set(x,y,.05);}
      else{
        eye.set(x+portrait*(1.34*c+.95*s),y+portrait*(1.34*s-.95*c),.82+.19*(portrait-1));
        aim.set(x,y,.40);
      }
      camera.position.copy(eye);camera.lookAt(aim);
    }
    if(sun){sun.target.position.set(x,y,.35);sun.position.copy(framing.position).sub(framing.target).add(sun.target.position);}
    const dist=Math.hypot(x-goal,y-centerY);
    $("pilotSpeed").textContent=Math.abs(speed).toFixed(2)+" m/s";$("pilotDistance").textContent=dist.toFixed(2)+" m";
    const hint=arrived?"Docked. Select the other bay for a return delivery.":blocked?"Aisle boundary. Use the joystick to move back into the lane.":
      mode==="requesting"?"Waiting for the QNX presenter.":mode==="auto"?(route.mode==="LIVE_QNX"?"Route granted by the local QNX guest.":"Following the recorded QNX route.")+" Steer to take over.":mode==="held"?"No admitted aisle route for this destination.":
      mode==="paused"?"Carrier paused. Send it again or take control.":mode==="ready"?"Choose a bay and send the carrier.":"Use the joystick or keys to drive. Brake at the marked bay.";
    if($("pilotHint").textContent!==hint)$("pilotHint").textContent=hint;
    const labels={ready:"Ready for dispatch",requesting:"Requesting route",auto:"Autonomous delivery",manual:"Manual control",paused:"Paused",docked:"Docked",held:"Route held"};
    if(status.textContent!==labels[mode])status.textContent=labels[mode];
    const action=mode==="auto"?"Pause delivery":mode==="requesting"?"Cancel request":"Send carrier";
    if(send.textContent!==action)send.textContent=action;
    send.disabled=arrived;
    Object.assign(dialog.dataset,{x:x.toFixed(3),y:y.toFixed(3),speed:speed.toFixed(3),steering:steer.toFixed(4),
      heading:yaw.toFixed(4),complete:String(arrived),blocked:String(blocked),mission:mode,route:route?.case||"",routeSeq:String(route?.seq||0),
      routeAuthority:route?(route.mode||"RECORDED_QNX"):"",routeRun:route?(route.run_id||dispatch.run_id):""});
  }
  function frame(now){
    if(!live)return;
    const dt=Math.min(.12,(now-last)/1000);last=now;
    for(let left=dt;left>1e-6;left-=1/60)step(Math.min(left,1/60));
    const w=view.clientWidth,h=view.clientHeight;if(w&&h){if(canvas.width!==Math.floor(w*gl.getPixelRatio())||canvas.height!==Math.floor(h*gl.getPixelRatio()))gl.setSize(w,h,false);
      if(camera.aspect!==w/h){camera.aspect=w/h;camera.updateProjectionMatrix();}sync(dt);
      const travel=Math.sign(speed*Math.cos(yaw))||Math.sign(goal-x)||1;
      const plate=viewer.value==="floor"&&photo?.render(x,y,yaw,travel);
      if(!plate)gl.render(world,camera);
      const id=plate?photo.cameraId:viewer.value==="floor"?"loading":viewer.value;
      const note={start:"Dispatch camera",gate:"Gate camera",dock:"Dock camera",follow:speed<-.06?"Follow camera · reversing":"Follow camera",front:"Front detail camera",overhead:"Overhead camera",
        "onboard-front":"Onboard · facing forward","onboard-rear":"Onboard · facing rearward",
        loading:photo?.error?"Follow camera · floor cameras unavailable":"Preparing floor cameras…"}[id];
      if(shot.textContent!==note)shot.textContent=note||"Floor camera";
      Object.assign(dialog.dataset,{camera:id,cinemaFrames:String(photo?.rendered||0),
        sceneDepth:String(!!plate&&photo.depthOcclusion),shopLighting:String(!!plate&&photo.probeReady),
        subjectSurface:String(!!plate&&photo.subjectReady)});
    }
    raf=requestAnimationFrame(frame);
  }
  function open(){
    if(live)return;home();live=true;previous=links.map(g=>g.visible);links.forEach(g=>g.visible=false);
    inertRoute=world.children.filter(o=>o.isGroup&&o!==rig&&o!==marker&&o!==reg.root).map(o=>[o,o.visible]);inertRoute.forEach(([o])=>o.visible=false);
    canvasWasHidden=canvas.hidden;canvas.hidden=false;oldRatio=gl.getPixelRatio();gl.setPixelRatio(Math.min(devicePixelRatio,1.5));
    if(sun){Object.assign(sun.shadow.camera,{left:-5.2,right:5.2,top:5.2,bottom:-5.2});sun.shadow.camera.updateProjectionMatrix();sun.shadow.normalBias=.004;}
    if(hasCameras&&!photo)photo=createSquareDriveCamera({T,renderer:gl,world,rig,shipping,marker,shoot:shipping.drivePhotography,
      baseURL:new URL("../results/endurance-review/factory-square/drive-plates/",location.href).href});
    view.append(canvas);dialog.showModal();rig.visible=marker.visible=true;reset();last=performance.now();raf=requestAnimationFrame(frame);$("leavePilot").focus({preventScroll:true});
  }
  // The fleet closes during the button's capture phase. Remember the workspace that launched practice.
  let returnToFleet=location.hash==="#drive"&&document.body.classList.contains("fleetEdition");
  document.addEventListener("click",event=>{
    if(startButton.contains(event.target))returnToFleet=document.body.dataset.fleet==="true";
  },true);
  function close(restoreWorkspace=true){
    if(!live)return;live=false;requestNumber++;cancelAnimationFrame(raf);clearControls();rig.visible=marker.visible=practiceRoof.visible=false;
    links.forEach((l,i)=>l.visible=previous[i]);inertRoute.forEach(([o,v])=>o.visible=v);
    if(sun){sun.position.copy(framing.position);sun.target.position.copy(framing.target);sun.shadow.camera.copy(framing.camera);sun.shadow.normalBias=framing.bias;}
    parent.insertBefore(canvas,next);canvas.hidden=canvasWasHidden;gl.setPixelRatio(oldRatio);if(dialog.open)dialog.close();renderMap();
    if(restoreWorkspace){
      if(location.hash==="#drive")history.replaceState(null,"",location.pathname+location.search);
      if(returnToFleet&&document.body.dataset.fleet!=="true")document.getElementById("fleetMode").click();
      const menu=startButton.closest("details");
      (menu&&!menu.open?menu.querySelector("summary"):startButton).focus({preventScroll:true});
    }
  }
  document.addEventListener("keydown",e=>{if(!live||e.altKey||e.ctrlKey||e.metaKey)return;
    if(e.code==="Escape"){e.preventDefault();close();return;}
    if(e.target.tagName==="SELECT"&&!(e.target===viewer&&["KeyW","KeyA","KeyS","KeyD"].includes(e.code)))return;
    if(e.code==="KeyR"){e.preventDefault();reset();return;}if(bindings[e.code]){e.preventDefault();e.stopPropagation();manualInput();keys.add(e.code);if(e.code==="Space"&&e.target.tagName==="BUTTON")e.target.blur();}
  },true);
  document.addEventListener("keyup",e=>{if(live&&bindings[e.code]){keys.delete(e.code);e.preventDefault();}},true);
  const suspend=()=>{if(live){clearControls();if(mode==="auto"||mode==="requesting"){requestNumber++;mode="paused";}speed=0;sync();last=performance.now();}};
  window.addEventListener("blur",suspend);document.addEventListener("visibilitychange",()=>{if(document.hidden)suspend();});
  for(const b of dialog.querySelectorAll("[data-drive]")){
    b.onpointerdown=e=>{e.preventDefault();manualInput();b.setPointerCapture(e.pointerId);touch.set(e.pointerId,b.dataset.drive);b.setAttribute("aria-pressed","true");};
    b.onlostpointercapture=b.onpointercancel=b.onpointerup=e=>{touch.delete(e.pointerId);b.setAttribute("aria-pressed",String(pressed(b.dataset.drive)));};
  }
  send.onclick=dispatchMission;$("pilotDestination").onchange=destinationChanged;$("resetPilot").onclick=reset;$("leavePilot").onclick=close;dialog.oncancel=e=>{e.preventDefault();close();};
  viewer.onchange=()=>{follow.reset();sync();};
  window.squareDriveView=()=>({mode:viewer.value,...(viewer.value==="follow"?follow.inspection:
    viewer.value.startsWith("onboard-")?onboard.inspection:{})});
  startButton.onclick=open;window.addEventListener("hashchange",()=>{if(location.hash==="#drive")open();else if(live)close(false);});
  if(location.hash==="#drive")open();
}
