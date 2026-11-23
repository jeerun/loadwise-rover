import {RobotScene} from "/robot_scene.js";

const el=id=>document.getElementById(id);
const query=new URLSearchParams(location.search),renderer=new RobotScene(el("robot-scene"));
document.body.classList.toggle("presentation",query.get("present")==="1");
const names={low_centered:"Low / centered",raised_centered:"Raised / centered",raised_offset:"Raised / offset"};
const policies={adaptive:"Adaptive",conservative:"Fixed conservative",nominal:"Nominal ablation"};
let records=[],data=null,poses=null,trace=null,index=0,playing=false,speed=1,version=0,started=0,simStart=0,animation=0;
const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
async function api(path,key){
  const resp=await fetch(path+(key?"?"+new URLSearchParams({record:key}):""));
  if(!resp.ok)throw Error("Could not load the verified motion record.");
  return resp.json();
}
function state(){
  if(!poses)return {playing,ready:false};
  const f=poses.frames[index],r=trace.get(f.tick);
  return {ready:true,id:data.id,profile:data.profile,policy:data.policy,frame:index,time_s:f.time_s,step:f.step,tick:f.tick,
    speed_mps:r.speed,roll_deg:r.roll,reason:r.reason,source_seq:r.source_seq,command_seq:r.command_seq,
    run_id:data.run_id,seconds:data.seconds,playing,rate:speed,camera:renderer.camera,azimuth:renderer.azimuth,
    elevation:renderer.elevation,zoom:renderer.zoom,base_pose:[...f.poses[renderer.base]],link_count:f.poses.length,frames:poses.frames.length,
    outcome:data.terminal.rollover?"Rollover":data.terminal.complete?"Docked":data.terminal.line_crossing?"Crossed line":"Incomplete"};
}
function mini(s){
  const canvas=el("mini-map"),c=canvas.getContext("2d"),route=renderer.route;
  const end=route.at(-1),sx=27,sy=126,endX=185,endY=16;
  const pt=(x,y)=>[sx+(endX-sx)*x/end[0],sy-(sy-endY)*y/end[1]];
  c.clearRect(0,0,220,130);
  c.lineCap="round";c.strokeStyle="#b3c2b4";c.lineWidth=8;c.beginPath();
  route.forEach(([x,y],i)=>i?c.lineTo(...pt(x,y)):c.moveTo(...pt(x,y)));c.stroke();
  c.lineWidth=2.5;c.strokeStyle="#a07221";c.beginPath();c.moveTo(endX-13,endY);c.lineTo(endX+13,endY);c.stroke();
  c.fillStyle="#0b695c";c.strokeStyle="white";c.lineWidth=3;c.beginPath();c.arc(...pt(s.base_pose[0],s.base_pose[1]),8,0,2*Math.PI);c.fill();c.stroke();
}
function draw(){
  if(!poses)return;
  const s=state();renderer.draw(poses.frames[index]);mini(s);
  el("robot-clock").textContent=s.time_s.toFixed(3)+" s";el("scrub").value=index;
  el("velocity").textContent=s.speed_mps.toFixed(2)+" m/s";el("roll").textContent=s.roll_deg.toFixed(1)+"°";
  el("reason").textContent=s.reason;el("verdict").textContent=s.outcome;
  el("film-clock").textContent=s.time_s.toFixed(3)+" s   ·   Tick "+s.tick;
}
function pause(){
  playing=false;cancelAnimationFrame(animation);el("play").textContent="▶";el("play").setAttribute("aria-label","Play");
}
function showTime(seconds){
  // Select an actual logged sample at or immediately before the requested simulation time.
  let lo=0,hi=poses.frames.length-1;
  while(lo<hi){const mid=Math.ceil((lo+hi)/2);if(poses.frames[mid].time_s<=seconds+1e-10)lo=mid;else hi=mid-1;}
  index=lo;draw();
}
function seek(seconds){
  if(!poses||!Number.isFinite(Number(seconds)))throw Error("Expected recorded simulation seconds.");
  pause();showTime(clamp(Number(seconds),0,data.seconds));return state();
}
function play(){
  if(!poses||playing)return;
  if(index===poses.frames.length-1)index=0;
  simStart=poses.frames[index].time_s;started=performance.now();playing=true;
  el("play").textContent="Ⅱ";el("play").setAttribute("aria-label","Pause");
  function step(now){
    if(!playing)return;
    const t=simStart+(now-started)*.001*speed;
    if(t>=data.seconds){showTime(data.seconds);pause();return;}
    showTime(t);animation=requestAnimationFrame(step);
  }
  animation=requestAnimationFrame(step);
}
function setCamera(mode){
  if(!["follow","route"].includes(mode))throw Error("Choose follow or route.");
  renderer.camera=mode;renderer.azimuth=mode==="follow"?-53:-72;renderer.elevation=mode==="follow"?29:54;renderer.zoom=1;
  el("follow").setAttribute("aria-pressed",mode==="follow");el("route").setAttribute("aria-pressed",mode==="route");
  draw();return state();
}
function setOrbit(opts={}){
  for(const key of ["azimuth","elevation","zoom"]){
    if(opts[key]!==undefined){const v=Number(opts[key]);if(!Number.isFinite(v))throw Error("Invalid camera coordinate.");
      renderer[key]=key==="elevation"?clamp(v,12,82):key==="zoom"?clamp(v,.6,1.65):v;}
  }
  draw();return state();
}
async function load(id,{autoplay=false}={}){
  if(!records.some(r=>r.id===id))throw Error("Unknown captured run.");
  pause();const req=++version;el("robot-notice").hidden=false;el("robot-notice").textContent="Loading measured robot motion…";
  const [scene,pack]=await Promise.all([api("/api/robot-scene",id),api("/api/robot-poses",id)]);
  if(req!==version)return;
  if(pack.schema!=="loadwise-gazebo-world-poses/1"||pack.run_id!==scene.run_id||pack.world_sha256!==scene.world_sha256||
    pack.profile!==scene.profile||pack.policy!==scene.policy||pack.physics_step_s!==scene.step_s||
    pack.frame!=="world"||pack.units!=="m"||pack.pose_components.join()!=="x,y,z,qx,qy,qz,qw"||
    new Set(pack.link_order).size!==pack.link_order.length||
    !pack.link_order.includes("base")||pack.frames.length<2||Math.abs(pack.frames.at(-1).time_s-scene.seconds)>1e-7)
    throw Error("Motion evidence and SDF do not agree.");
  const ticks=new Map(scene.trace.map(r=>[r.tick,r]));
  if(pack.frames.some((f,i)=>f.step!==i||Math.abs(f.time_s-i*pack.physics_step_s)>1e-7||!ticks.has(f.tick)||
    f.poses.length!==pack.link_order.length||f.poses.some(v=>v.length!==7||!v.every(Number.isFinite)||Math.abs(Math.hypot(...v.slice(3))-1)>.0001)))
    throw Error("Motion capture contains an incomplete frame.");
  data=scene;poses=pack;trace=ticks;index=0;renderer.model(scene,pack);
  el("robot-run").value=id;el("robot-notice").hidden=true;el("scrub").max=pack.frames.length-1;
  el("scrub").disabled=el("play").disabled=false;
  el("duration").textContent="/ "+scene.seconds.toFixed(2)+" s simulation";
  el("stage-producer").textContent="QNX "+scene.release+"  ·  Gazebo / DART";
  el("film-run").textContent=names[scene.profile]+"   /   "+policies[scene.policy];
  el("motion-source").textContent=pack.link_order.length+" measured world link poses every "+(1000*scene.step_s)+" ms · "+scene.payload_kg+" kg rigid payload"+
    (scene.profile==="raised_offset"?" · Dashed guides show the rigid attachment.":".");
  setCamera("follow");draw();if(autoplay)play();return state();
}
async function init(){
  records=await api("/api/robot-records");
  if(!records.length)throw Error("No verified 3-D motion captures are available in this checkout.");
  el("robot-run").replaceChildren(...records.map(r=>new Option(names[r.profile]+" · "+policies[r.policy],r.id)));
  el("robot-run").disabled=false;
  const requested=query.get("run"),initial=records.some(r=>r.id===requested)?requested:records.find(r=>r.id==="low_centered_adaptive")?.id||records[0].id;
  return load(initial,{autoplay:query.get("paused")!=="1"});
}
function fail(e){pause();el("robot-notice").hidden=false;el("robot-notice").textContent=e.message;}
el("robot-run").onchange=()=>load(el("robot-run").value,{autoplay:true}).catch(fail);
el("play").onclick=()=>playing?pause():play();
el("scrub").oninput=()=>{pause();index=Number(el("scrub").value);draw();};
el("rate").onchange=()=>{const resume=playing;pause();speed=Number(el("rate").value);if(resume)play();};
el("follow").onclick=()=>setCamera("follow");el("route").onclick=()=>setCamera("route");
const surface=el("robot-scene");
let drag=null;
surface.onpointerdown=e=>{drag=[e.clientX,e.clientY];surface.setPointerCapture(e.pointerId);};
surface.onpointermove=e=>{if(drag){setOrbit({azimuth:renderer.azimuth-(e.clientX-drag[0])*.38,
  elevation:renderer.elevation+(e.clientY-drag[1])*.28});drag=[e.clientX,e.clientY];}};
surface.onpointerup=surface.onpointercancel=()=>{drag=null;};
surface.addEventListener("wheel",e=>{e.preventDefault();setOrbit({zoom:renderer.zoom*Math.exp(-e.deltaY*.0015)});},{passive:false});
surface.onkeydown=e=>{const delta={ArrowLeft:[-8,0],ArrowRight:[8,0],ArrowUp:[0,5],ArrowDown:[0,-5]}[e.key];
  if(delta){e.preventDefault();setOrbit({azimuth:renderer.azimuth+delta[0],elevation:renderer.elevation+delta[1]});}
  if(e.code==="Space"){e.preventDefault();playing?pause():play();}};
new ResizeObserver(draw).observe(surface);
const ready=init();ready.catch(fail);
window.loadwiseReplay={ready,load,seek,pause,play,setCamera,setOrbit,state,records:()=>records.map(r=>({...r}))};
