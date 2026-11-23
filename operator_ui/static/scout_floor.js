(() => {
 "use strict";
 const $=id=>document.getElementById(id),params=new URLSearchParams(location.search),auto=params.get("start")==="1";
 const archive=window.scoutFloorRecording,courseParam=params.get("course");
 const phase={recovery:"Balancing",recover:"Balancing",outbound:"Outbound",station:"Inspection stop",return:"Return to carrier",stop:"Docking",settle:"Settling"};
 let visual,latest,hash,token,busy=false,consumed=false,inflight=0,lastMode;
 const selected=()=>$("floorCourse").value;
 async function api(name,method="GET",body){if(archive?.request)return archive.request(name,method,body);
  const options={method,cache:"no-store"};
  if(method==="POST"){options.headers={"X-LoadWise-Token":token,"Content-Type":"application/json"};options.body=JSON.stringify(body??{});}
  const res=await fetch("/api/floor-"+name,options);const data=await res.json();
  if(!res.ok)throw Error(data.error||data.message||("HTTP "+res.status));return data;}
 function problem(s){$("warning").hidden=!s;$("warning").textContent=s??"";}
 function controls(){const st=latest?.status??"starting",changed=Boolean(latest?.mode&&latest.mode!==selected());
  $("run").disabled=!token||busy||st==="starting";$("again").disabled=$("run").disabled;
  $("run").textContent=changed?(archive?"Play this course":"Run this course"):st==="running"?"Pause":st==="paused"&&latest.time_s>.04?"Resume":st==="paused"?(archive?"Play recording":"Dispatch scout"):(archive?"Play again":"Run again");
  $("status").textContent=({starting:archive?"Loading recording":"Starting world",running:archive?"Playing":"Live",paused:"Paused",complete:"Complete",stopped:"Stopped",error:"Error"})[st]||st;
  document.body.dataset.status=st;}
 async function model(){const data=await api("scene");if(!data.token||!Array.isArray(data.links))throw Error("No live scene received.");
  token=data.token;hash=data.world_sha256;if(visual)visual.setModel(data.links);
  // A development host can expose a subset of courses while its physics modules install.
  if(Array.isArray(data.scenarios)&&data.scenarios.length>1)for(const opt of $("floorCourse").options)opt.disabled=!data.scenarios.includes(opt.value);}
 function fmt(v,n,signed=false){if(!Number.isFinite(v))return "—";const t=v.toFixed(n);return Number(t)===0?(0).toFixed(n):signed&&v>0?"+"+t:t;}
 function paint(s){latest=s;controls();if(s.message&&s.status==="error")problem(s.message);
  if(!s.poses?.body)return;
  visual?.update(s);$("clock").textContent=fmt(s.time_s,2)+" s";$("phase").textContent=phase[s.phase]||s.phase||"Measured frame";
  $("velocity").textContent=fmt(s.axle_vx_mps,2,true);$("pitch").textContent=fmt(s.pitch_deg,1,true)+"°";$("left").textContent=fmt(s.left_omega_radps,2,true)+" rad/s";$("right").textContent=fmt(s.right_omega_radps,2,true)+" rad/s";
  const [qx,qy,qz,qw]=s.poses.body.slice(3);
  $("heading").textContent=fmt(s.yaw_deg??Math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz))*180/Math.PI,1,true)+"°";
  const traffic=["crossing","straight"].includes(s.mode),actual=s.mode??"dispatch";
  $("traffic").hidden=!traffic;
  if(traffic && Number.isFinite(s.cart_gap_m))$("traffic").textContent="Trolley envelope gap "+fmt(s.cart_gap_m*1000,1,true)+" mm · "+
    (Number.isFinite(s.min_cart_gap_m)?"Closest "+fmt(s.min_cart_gap_m*1000,1,true)+" mm · ":"")+
    (s.cart_contact?"Solver contact at "+fmt(s.first_cart_contact_s,3)+" s":"No trolley contact recorded");
  else $("traffic").textContent="";
  $("description").textContent=actual==="terrain"?"Two driven wheels cross a cable and a low ramp on the inspection route.":
    actual==="crossing"?"A guided trolley crosses the route beyond the machines. The scout can steer away using independent wheel torques.":
    actual==="straight"?"The same guided trolley crosses the route while the scout holds its straight-line command.":
    "The scout passes between two machine housings, stops at the inspection mark and reverses to its carrier.";
  const x=s.axle_x_m??s.poses.body[0];$("distance").textContent=fmt(x,2)+" / 2.50 m";$("position").style.left=(100*Math.max(0,Math.min(1,x/2.5)))+"%";
  $("proof").textContent=[s.run_id,s.world_sha256,(s.sim_step_s*1000).toFixed(1)+" ms step"].filter(Boolean).join(" · ");
 }
 async function command(action){if(busy||!token)return;busy=true;inflight++;controls();
  try{await api(action,"POST",action==="run"?{mode:selected()}:{});problem("");}
  catch(e){problem(e.message);}finally{busy=false;controls();}}
 async function tick(){try{if(!busy){const seq=inflight,s=await api("state");if(seq===inflight&&!busy){
   if(s.poses?.body && (hash&&s.world_sha256&&hash!==s.world_sha256 || lastMode&&s.mode&&s.mode!==lastMode))await model();
   if(s.poses?.body&&s.world_sha256&&hash&&s.world_sha256!==hash)return;
   if(s.poses?.body&&s.mode)lastMode=s.mode;
   paint(s);
   if(auto&&!consumed&&s.status!=="starting"){consumed=true;if(s.mode&&s.mode!==selected())await command("run");else if(s.status==="paused"&&s.time_s<.05)await command("resume");else if(["complete","stopped"].includes(s.status))await command("run");}
  }}}
  catch(e){problem(e.message);}finally{setTimeout(tick,document.hidden?340:42);}}
 async function start(){try{
  if([...$("floorCourse").options].some(o=>o.value===courseParam))$("floorCourse").value=courseParam;
  if(archive){document.querySelector(".host").textContent="Recorded Gazebo run";$("again").textContent="Restart replay";}
  visual=new ScoutFloorScene($("floorView"));visual.onCamera=m=>{for(const b of document.querySelectorAll("[data-camera]"))b.setAttribute("aria-pressed",b.dataset.camera===m);};
  Object.defineProperty(window,"scoutFloor",{value:Object.freeze({state:()=>visual.rendered?structuredClone(visual.rendered):null})});
  for(const b of document.querySelectorAll("[data-camera]"))b.onclick=()=>visual.setCamera(b.dataset.camera);
  $("floorCourse").onchange=controls;$("again").onclick=()=>command("run");
  $("run").onclick=()=>command(latest?.mode&&latest.mode!==selected()?"run":latest?.status==="running"?"pause":latest?.status==="paused"?"resume":"run");
  await model();await tick();
 }catch(e){problem(e.message);$("status").textContent="Unavailable";}}
 start();
})();
