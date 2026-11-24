(() => {
  "use strict";
  const {Run, goals, terrain, obstacles, clamp,advance}=LoadWisePractice;
  const $=id=>document.getElementById(id);
  const run=new Run(), walker=LoadWiseTraffic.create(), keys=new Set();
  const camera={mode:"Chase",pan:0,tilt:0,distance:2.25,slide:0};
  const cameraOrder=["Chase","Cockpit","Orbit","Detail","Traffic"], input={KeyW:"forward",ArrowUp:"forward",KeyS:"reverse",ArrowDown:"reverse",KeyA:"left",ArrowLeft:"left",KeyD:"right",ArrowRight:"right",Space:"brake"};
  let running=false,auto=true,snapshot={carts:walker.carts,tracks:[],path:[],action:"clear"};
  let previous=0,acc=0,rendered=0,iterations=0,touchId=null,cartContacts=0,actionLog=new Set(),maxStroke=0,minStroke=0;
  let distanceToCarts=null,paintTime=0,uiNotice="",pointer=null,noticeUntil=0;
  let view="3d",fork=null,renderer=null;
  try{
    const canvas=$("yard");
    const context=canvas.getContext("webgl2",{antialias:true,alpha:false,powerPreference:"high-performance"});
    renderer=context?new LoadWiseProductRenderer(canvas,context):new LoadWiseYardRenderer(canvas);
  }
  catch(error){view="plan";$("view-3d").title=error.message;}
  function state(){
    return {x:run.x,y:run.y,yaw:run.yaw,speed:run.speed,steer:run.steer,elapsed:run.elapsed,
      checkpoint:run.checkpoint,delivered:run.delivered,contacts:run.contacts,cartContacts,lastContact:run.lastContact,
      frontStroke:run.stroke,rearStroke:-run.stroke,pitch:run.pitch,minStroke,maxStroke,minY:run.minY,maxY:run.maxY,
      auto,running,view,forkOpen:Boolean(fork),fork:fork?{source:fork.source,branch:fork.branch,time_s:fork.time,start_s:fork.data.start.time_s,
        assistContacts:fork.data.assisted.contacts.length,routeContacts:fork.data.route.contacts.length}:null,
      camera:{...camera,eye:renderer?.lastEye||null},action:snapshot.action,actionLog:[...actionLog],conflictId:snapshot.conflictId,
      carts:snapshot.carts.map(p=>({id:p.id,x:p.x,y:p.y,yaw:p.yaw,wheelAngle:p.wheelAngle,speedY:p.speedY,visible:p.visible})),
      visibleTracks:snapshot.tracks.length,minCartClearance:distanceToCarts,simulationSteps:iterations,
      renderedFrames:rendered,yardTriangles:renderer?renderer.yard.n/3:0,directionalShadows:renderer?.shadowOK||false,
      renderBuffer:renderer?[renderer.gl.drawingBufferWidth,renderer.gl.drawingBufferHeight]:null,
      guardTriangles:renderer?renderer.guard.n/3:0,
      graphicsPipeline:renderer?.pipeline||(renderer?"Directional WebGL 1":"2D plan"),
      vehicleArt:renderer?.rigStats||null,
      glVersion:renderer?renderer.gl.getParameter(renderer.gl.VERSION):null};
  }
  window.drive3d={state,probeScene:()=>renderer?.probeScene()||null};
  function setView(mode){
    view=mode==="3d"&&renderer?"3d":"plan";
    $("stage").classList.toggle("plan",view==="plan");$("plan-shell").hidden=view!=="plan";
    document.body.dataset.view=fork?"compare":view;
    $("view-plan").setAttribute("aria-pressed",String(view==="plan"));$("view-3d").setAttribute("aria-pressed",String(view==="3d"));
    $("view-3d").disabled=!renderer||Boolean(fork);$("view-plan").disabled=Boolean(fork);
    if(view==="plan")drawPlan();
  }
  function drawPlan(){LoadWisePlan.draw($("plan"),run,snapshot,auto,fork);}
  function refreshFork(){
    if(!fork)return;
    for(const button of document.querySelectorAll("[data-branch]")){
      const b=fork.data[button.dataset.branch],n=b.contacts.length;
      button.setAttribute("aria-pressed",String(fork.branch===button.dataset.branch));
      button.querySelector("strong").textContent=n?n+" contact"+(n===1?"":"s"):"Clear of contact";
      const finish=b.delivered?"Docked at "+b.duration_s.toFixed(1)+" s":"Undocked at "+fork.data.horizon_s+" s";
      button.querySelector("small").textContent=finish+" · min gap "+b.min_clearance_m.toFixed(2)+" m";
    }
    $("fork-time").textContent="+"+fork.time.toFixed(1)+" s";$("fork-slider").value=fork.time;
    $("plan-goal").textContent="Live drive paused · Branch starts at "+fork.data.start.time_s.toFixed(1)+" s · "+fork.data.horizon_s+" s preview";
    drawPlan();
  }
  function loadFork(source){
    fork.data=source==="live"?LoadWiseForks.compare(run,walker,{touchId}):LoadWiseForks.encounter(source);
    fork.source=source;fork.time=fork.data.horizon_s;fork.branch="assisted";
    $("fork-slider").max=fork.data.horizon_s;$("fork-source").value=source;refreshFork();
  }
  function compare(){
    if(fork)return;
    const prior={view,running};running=false;keys.clear();$("guide").hidden=true;$("help").setAttribute("aria-expanded","false");
    fork={prior,source:"live",data:null};loadFork("live");
    $("stage").classList.add("comparing");$("comparison").hidden=false;$("compare").disabled=true;
    $("plan-title").textContent="Compare decisions";
    $("resume-fork").textContent=prior.running?"Resume drive":"Return to drive";
    setView("plan");$("resume-fork").focus({preventScroll:true});
  }
  function closeFork(resume){
    if(!fork)return;
    const prior=fork.prior;fork=null;running=Boolean(resume&&prior.running&&!run.delivered);
    previous=0;$("stage").classList.remove("comparing");$("comparison").hidden=true;
    $("compare").disabled=false;$("plan-title").textContent="Route plan";setView(prior.view);
    $("compare").focus({preventScroll:true});paint();
  }
  function message(s,duration=1600){uiNotice=s;noticeUntil=performance.now()+duration;}
  function choose(mode){
    camera.mode=mode;camera.pan=0;camera.tilt=0;camera.distance=mode==="Detail"?1.88:mode==="Traffic"?1.16:2.25;camera.slide=0;
    for(const b of document.querySelectorAll("[data-camera]"))b.setAttribute("aria-pressed",String(b.dataset.camera===mode));
  }
  function takeControl(){
    if(auto){auto=false;keys.clear();message("Manual control",900);}
    if(!run.delivered)running=true;
  }
  function reset(){
    if(fork)closeFork(false);
    run.reset();walker.reset();keys.clear();running=false;auto=true;touchId=null;cartContacts=0;iterations=0;
    maxStroke=0;minStroke=0;actionLog=new Set();distanceToCarts=null;acc=0;noticeUntil=0;
    snapshot={carts:walker.carts,tracks:[],path:[],action:"clear"};choose("Chase");
    for(const b of document.querySelectorAll("[data-key]"))b.classList.remove("on");
    paint();
  }
  function update(dt){
    const result=advance(run,walker,{dt,mode:auto?"assist":"manual",keys,touchId});
    snapshot=result.snapshot;touchId=result.touchId;
    if(auto)actionLog.add(snapshot.action);
    if(result.cartContact){cartContacts++;message("Cart contact · vehicle stopped");}
    distanceToCarts=distanceToCarts===null?result.minClearance:Math.min(distanceToCarts,result.minClearance);
    iterations++;maxStroke=Math.max(maxStroke,run.stroke);minStroke=Math.min(minStroke,run.stroke);
    if(run.delivered){running=false;keys.clear();message("Load delivered · "+time(run.elapsed),8000);}
  }
  function time(s){return String(Math.floor(s/60)).padStart(2,"0")+":"+String(Math.floor(s)%60).padStart(2,"0")+"."+Math.floor(s*10)%10;}
  function mini(){
    const cv=$("map"),ctx=cv.getContext("2d"),w=cv.width,h=cv.height;
    ctx.clearRect(0,0,w,h);
    // x is horizontal on this fit-to-course plan. +y is up, same handedness as the vehicle frame.
    const pt=(x,y)=>[12+(x+1.35)/(13.8)*(w-24),h*.53-y/2.65*(h*.43)];
    const line=(points,color,size)=>{ctx.beginPath();points.forEach((p,i)=>{const xy=pt(...p);i?ctx.lineTo(...xy):ctx.moveTo(...xy);});ctx.strokeStyle=color;ctx.lineWidth=size;ctx.stroke();};
    const rect=(x,y,dx,dy,color)=>{const a=pt(x,y+dy),b=pt(x+dx,y);ctx.fillStyle=color;ctx.fillRect(...a,b[0]-a[0],b[1]-a[1]);};
    rect(-1.35,-2.10,13.8,4.2,"#405956");
    line([[-1.35,-2.1],[12.45,-2.1]],"#a2a990",2);line([[-1.35,2.1],[12.45,2.1]],"#a2a990",2);
    line([[0,0],[2.25,.92],[3.65,.92],[6.35,-.92],[7.65,-.92],[9.83,0],[11,0]],"#b1ba95",2);
    for(const b of obstacles)rect(b.x-b.length/2,b.y-b.width/2,b.length,b.width,"#e8b85b");
    rect(10.67,-.4,.65,.8,"#619788");
    if (run.trail.length>1)line(run.trail,"#9ac9bc",2.5);
    for(const p of snapshot.carts){ctx.beginPath();ctx.arc(...pt(p.x,p.y),4.2,0,Math.PI*2);ctx.fillStyle="#ecaa76";ctx.fill();}
    const [x,y]=pt(run.x,run.y);ctx.save();ctx.translate(x,y);ctx.rotate(-run.yaw);
    ctx.beginPath();ctx.moveTo(8,0);ctx.lineTo(-5,-5);ctx.lineTo(-2,0);ctx.lineTo(-5,5);ctx.closePath();ctx.fillStyle="#f5f1db";ctx.fill();ctx.restore();
  }
  function paint(){
    $("speed").textContent=Math.abs(run.speed).toFixed(2);$("front").textContent=Math.round(1000*run.stroke)+" mm";
    $("rear").textContent=Math.round(-1000*run.stroke)+" mm";
    const grade=Math.round((terrain(run.x+.12)-terrain(run.x-.12))/.24*100);
    $("grade").textContent=(grade>0?"+":"")+grade+"%";$("hits").textContent=run.contacts;
    $("pitch").textContent=(run.pitch*180/Math.PI).toFixed(1)+"°";
    $("goal").textContent=goals[run.checkpoint]?.label||"Load delivered";
    if(!fork)$("plan-goal").textContent=$("goal").textContent+(renderer?"":" · 2D graphics mode");
    $("count").textContent=String(Math.min(4,run.checkpoint+1)).padStart(2,"0")+" / 04";
    document.querySelectorAll(".steps i").forEach((e,i)=>{e.className=i<run.checkpoint?"done":i===run.checkpoint?"current":"";});
    $("mode-name").textContent=auto?"Auto delivery":"Manual drive";$("indicator").classList.toggle("running",running);
    $("clock").textContent=time(run.elapsed);
    $("start").textContent=run.delivered?"Run again":running?"Pause":run.elapsed>0?"Resume":auto?"Start delivery":"Drive";
    $("takeover").textContent=auto?"Take control":"Use auto";$("takeover").disabled=run.delivered;
    const names={clear:"Following the marked route.",left:"Passing on the left.",right:"Passing on the right.",brake:"Yielding to a transfer cart.",look:"Tracking the crossing."};
    $("mode-note").textContent=run.delivered?"Delivery complete · "+run.contacts+" contacts":auto?(running?names[snapshot.action]:"Steer or use a pedal to take control."):"You control speed and steering.";
    let note=performance.now()<noticeUntil?uiNotice:"";
    if(!note&&run.contactFlash>0)note="Contact · "+run.lastContact;
    if(!note&&auto&&running&&snapshot.action!=="clear"&&snapshot.conflictId)note=(names[snapshot.action]||"")+" "+snapshot.conflictId;
    $("notice").textContent=note;$("notice").hidden=!note;mini();
  }
  function frame(t){
    const dt=previous?Math.min(.24,(t-previous)/1000):0;previous=t;
    if(running&&!fork){acc+=dt;while(acc>=1/120&&running){update(1/120);acc-=1/120;}}
    else if(!fork)acc=0;
    if(view==="plan")drawPlan();else renderer.render(run,camera,snapshot,auto&&running);
    rendered++;
    if(t-paintTime>66){paint();paintTime=t;}
    requestAnimationFrame(frame);
  }
  const surface=()=>$(view==="plan"?"plan":"yard");
  $("start").onclick=()=>{if(fork)return;if(run.delivered)reset();running=!running;if(!running)keys.clear();surface().focus({preventScroll:true});paint();};
  $("takeover").onclick=()=>{if(fork)return;if(auto)takeControl();else{auto=true;running=true;keys.clear();}surface().focus({preventScroll:true});paint();};
  for(const mode of ["3d","plan"])$("view-"+mode).onclick=()=>{if(!fork){setView(mode);surface().focus({preventScroll:true});}};
  $("compare").onclick=compare;$("resume-fork").onclick=()=>closeFork(true);
  $("fork-source").onchange=e=>{if(fork)loadFork(e.target.value);};
  $("fork-slider").oninput=e=>{if(fork){fork.time=Number(e.target.value);refreshFork();}};
  for(const b of document.querySelectorAll("[data-branch]"))b.onclick=()=>{if(fork){fork.branch=b.dataset.branch;refreshFork();}};
  $("help").onclick=()=>{const g=$("guide");g.hidden=!g.hidden;$("help").setAttribute("aria-expanded",String(!g.hidden));};
  $("reset").onclick=reset;
  for(const b of document.querySelectorAll("[data-camera]"))b.onclick=()=>choose(b.dataset.camera);
  function press(e,on){
    if(fork){
      if(on&&e.key==="Escape"){e.preventDefault();closeFork(true);}
      return;
    }
    if(input[e.code]){
      if(/^(BUTTON|A)$/.test(e.target?.tagName)&&e.code==="Space")return;
      e.preventDefault();
      if(on&&!run.delivered){takeControl();keys.add(input[e.code]);}else keys.delete(input[e.code]); return;
    }
    if(!on||e.repeat)return;
    if(e.code==="KeyC"&&view==="3d")choose(cameraOrder[(cameraOrder.indexOf(camera.mode)+1)%cameraOrder.length]);
    if(e.code==="KeyR")reset();
    if(e.key==="?")$("help").click();
    if(e.key==="Escape"){$("guide").hidden=true;$("help").setAttribute("aria-expanded","false");}
  }
  addEventListener("keydown",e=>press(e,true));addEventListener("keyup",e=>press(e,false));
  addEventListener("blur",()=>{keys.clear();running=false;paint();});
  document.addEventListener("visibilitychange",()=>{if(document.hidden){running=false;keys.clear();}});
  const yard=$("yard");
  yard.addEventListener("pointerdown",e=>{yard.focus({preventScroll:true});yard.setPointerCapture(e.pointerId);pointer={x:e.clientX,y:e.clientY};});
  yard.addEventListener("pointermove",e=>{
    if(!pointer)return;
    if(e.shiftKey){
      const limit=camera.mode==="Cockpit"?.14:.9;
      camera.slide=clamp(camera.slide+(e.clientX-pointer.x)*.005,-limit,limit);
    }else{
      camera.pan-=(e.clientX-pointer.x)*.007;camera.tilt=clamp(camera.tilt+(pointer.y-e.clientY)*.005,-.75,.94);
    }
    pointer={x:e.clientX,y:e.clientY};
  });
  for(const event of ["pointerup","pointercancel","lostpointercapture"])yard.addEventListener(event,()=>pointer=null);
  yard.addEventListener("wheel",e=>{e.preventDefault();if(camera.mode!=="Cockpit")camera.distance=clamp(camera.distance*Math.exp(e.deltaY*.0015),.86,5.3);},{passive:false});
  for(const b of document.querySelectorAll("[data-key]")){
    b.addEventListener("pointerdown",e=>{e.preventDefault();b.setPointerCapture(e.pointerId);if(!run.delivered){takeControl();keys.add(b.dataset.key);b.classList.add("on");}});
    for(const name of ["pointerup","pointercancel","lostpointercapture"])b.addEventListener(name,()=>{keys.delete(b.dataset.key);b.classList.remove("on");});
  }
  choose("Chase");setView(view);paint();requestAnimationFrame(frame);
})();
