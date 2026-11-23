(() => {
  "use strict";
  const {Run, goals, terrain, obstacles, hit, clamp}=LoadWisePractice;
  const $=id=>document.getElementById(id);
  const run=new Run(), walker=LoadWisePedestrians.create(), keys=new Set(), autoKeys=new Set(["forward"]);
  const camera={mode:"Chase",pan:0,tilt:0,distance:2.25,slide:0};
  const cameraOrder=["Chase","Cockpit","Orbit"], input={KeyW:"forward",ArrowUp:"forward",KeyS:"reverse",ArrowDown:"reverse",KeyA:"left",ArrowLeft:"left",KeyD:"right",ArrowRight:"right",Space:"brake"};
  let running=false,auto=true,snapshot={people:walker.people,tracks:[],path:[],action:"clear"};
  let previous=0,acc=0,rendered=0,iterations=0,touchId=null,peopleContacts=0,actionLog=new Set(),maxStroke=0,minStroke=0;
  let distanceToPeople=null,paintTime=0,uiNotice="",pointer=null,noticeUntil=0;
  let renderer;
  try{renderer=new LoadWiseYardRenderer($("yard"));}
  catch(error){$("gl-error").hidden=false;$("gl-error").textContent=error.message;$("start").disabled=true;throw error;}
  function state(){
    return {x:run.x,y:run.y,yaw:run.yaw,speed:run.speed,steer:run.steer,elapsed:run.elapsed,
      checkpoint:run.checkpoint,delivered:run.delivered,contacts:run.contacts,peopleContacts,lastContact:run.lastContact,
      frontStroke:run.stroke,rearStroke:-run.stroke,pitch:run.pitch,minStroke,maxStroke,minY:run.minY,maxY:run.maxY,
      auto,running,camera:{...camera,eye:renderer.lastEye},action:snapshot.action,actionLog:[...actionLog],conflictId:snapshot.conflictId,
      people:snapshot.people.map(p=>({id:p.id,x:p.x,y:p.y,yaw:p.yaw,gait:p.gait,visible:p.visible})),
      visibleTracks:snapshot.tracks.length,minPedestrianClearance:distanceToPeople,simulationSteps:iterations,
      renderedFrames:rendered,yardTriangles:renderer.yard.n/3,directionalShadows:renderer.shadowOK,
      glVersion:renderer.gl.getParameter(renderer.gl.VERSION)};
  }
  window.drive3d={state,probeScene:()=>renderer.probeScene()};
  function message(s,duration=1600){uiNotice=s;noticeUntil=performance.now()+duration;}
  function choose(mode){
    camera.mode=mode;camera.pan=0;camera.tilt=0;camera.distance=2.25;camera.slide=0;
    for(const b of document.querySelectorAll("[data-camera]"))b.setAttribute("aria-pressed",String(b.dataset.camera===mode));
  }
  function takeControl(){
    if(auto){auto=false;keys.clear();message("Manual control",900);}
    if(!run.delivered)running=true;
  }
  function reset(){
    run.reset();walker.reset();keys.clear();running=false;auto=true;touchId=null;peopleContacts=0;iterations=0;
    maxStroke=0;minStroke=0;actionLog=new Set();distanceToPeople=null;acc=0;noticeUntil=0;
    snapshot={people:walker.people,tracks:[],path:[],action:"clear"};choose("Chase");
    for(const b of document.querySelectorAll("[data-key]"))b.classList.remove("on");
    paint();
  }
  function update(dt){
    const p=walker.pilot(run),intent=auto?p.steering:Number(keys.has("left"))-Number(keys.has("right"));
    snapshot=walker.step(dt,run,intent,hit,auto?p.speedCap:Math.max(.15,Math.abs(run.speed)));
    if(auto)actionLog.add(snapshot.action);
    const avoid=["left","right","brake"].includes(snapshot.action);
    const command=auto?{steering:avoid?snapshot.steering:p.steering,speedCap:avoid?Math.min(p.speedCap,snapshot.speedCap):p.speedCap}:null;
    const before=[run.x,run.y,run.yaw,run.checkpoint,run.distance,run.wheel,run.delivered];
    const previousClearance=walker.people.map(person=>LoadWisePedestrians.clearance(run,person.x,person.y));
    run.step(dt,auto?autoKeys:keys,command);
    const person=walker.touching(run);
    if(person){
      const i=walker.people.findIndex(p=>p.id===person),who=walker.people[i];
      const gap=LoadWisePedestrians.clearance(run,who.x,who.y);
      if(person!==touchId){peopleContacts++;run.contacts++;run.lastContact="Pedestrian";run.contactFlash=1.3;message("Pedestrian contact · vehicle stopped");}
      if(gap<=previousClearance[i]+1e-7){
        [run.x,run.y,run.yaw,run.checkpoint,run.distance,run.wheel,run.delivered]=before;
        run.speed=0;run.dockHold=0;
      }
    }
    touchId=person;
    for(const a of walker.people){
      const dist=LoadWisePedestrians.clearance(run,a.x,a.y);
      distanceToPeople=distanceToPeople===null?dist:Math.min(distanceToPeople,dist);
    }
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
    for(const p of snapshot.people){ctx.beginPath();ctx.arc(...pt(p.x,p.y),4.2,0,Math.PI*2);ctx.fillStyle="#ecaa76";ctx.fill();}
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
    $("count").textContent=String(Math.min(4,run.checkpoint+1)).padStart(2,"0")+" / 04";
    document.querySelectorAll(".steps i").forEach((e,i)=>{e.className=i<run.checkpoint?"done":i===run.checkpoint?"current":"";});
    $("mode-name").textContent=auto?"Auto delivery":"Manual drive";$("indicator").classList.toggle("running",running);
    $("clock").textContent=time(run.elapsed);
    $("start").textContent=run.delivered?"Run again":running?"Pause":run.elapsed>0?"Resume":auto?"Start delivery":"Drive";
    $("takeover").textContent=auto?"Take control":"Use auto";$("takeover").disabled=run.delivered;
    const names={clear:"Following the marked route.",left:"Passing on the left.",right:"Passing on the right.",brake:"Yielding to a pedestrian.",look:"Tracking the crossing."};
    $("mode-note").textContent=run.delivered?"Delivery complete · "+run.contacts+" contacts":auto?(running?names[snapshot.action]:"Steer or use a pedal to take control."):"You control speed and steering.";
    let note=performance.now()<noticeUntil?uiNotice:"";
    if(!note&&run.contactFlash>0)note="Contact · "+run.lastContact;
    if(!note&&auto&&running&&snapshot.action!=="clear"&&snapshot.conflictId)note=(names[snapshot.action]||"")+" "+snapshot.conflictId;
    $("notice").textContent=note;$("notice").hidden=!note;mini();
  }
  function frame(t){
    const dt=previous?Math.min(.24,(t-previous)/1000):0;previous=t;
    if(running){acc+=dt;while(acc>=1/120&&running){update(1/120);acc-=1/120;}}
    else acc=0;
    renderer.render(run,camera,snapshot,auto&&running);rendered++;
    if(t-paintTime>66){paint();paintTime=t;}
    requestAnimationFrame(frame);
  }
  $("start").onclick=()=>{if(run.delivered)reset();running=!running;if(!running)keys.clear();$("yard").focus({preventScroll:true});paint();};
  $("takeover").onclick=()=>{if(auto)takeControl();else{auto=true;running=true;keys.clear();}$("yard").focus({preventScroll:true});paint();};
  $("help").onclick=()=>{const g=$("guide");g.hidden=!g.hidden;$("help").setAttribute("aria-expanded",String(!g.hidden));};
  $("reset").onclick=reset;
  for(const b of document.querySelectorAll("[data-camera]"))b.onclick=()=>choose(b.dataset.camera);
  function press(e,on){
    if(input[e.code]){
      if(/^(BUTTON|A)$/.test(e.target?.tagName)&&e.code==="Space")return;
      e.preventDefault();
      if(on&&!run.delivered){takeControl();keys.add(input[e.code]);}else keys.delete(input[e.code]); return;
    }
    if(!on||e.repeat)return;
    if(e.code==="KeyC")choose(cameraOrder[(cameraOrder.indexOf(camera.mode)+1)%3]);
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
  choose("Chase");paint();requestAnimationFrame(frame);
})();
