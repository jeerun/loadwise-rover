(() => {
 "use strict";
 const $=id=>document.getElementById(id),params=new URLSearchParams(location.search),auto=params.get("start")==="1";
 const archive=window.scoutFloorRecording,courseParam=params.get("course");
 const phase={recovery:"Balancing",recover:"Balancing",outbound:"Outbound",station:"Inspection stop",return:"Return to carrier",stop:"Docking",settle:"Settling",raise:"Raise wrists",reach:"Reach for specimen",grasp:"Close fingers",lift:"Lift specimen",transfer:"Carry to receiver",lower:"Lower wrists",release:"Open fingers",withdraw:"Withdraw wrists"};
 let visual,latest,hash,token,busy=false,consumed=false,inflight=0,lastMode,pollFaultSince=0;
 const selected=()=>$("floorCourse").value;
 const referenceMass=()=>Number($("sampleMass").value);
 const changed=()=>Boolean(latest?.mode&&(latest.mode!==selected()||selected()==="handling"&&referenceMass()!==(latest.payload_g??2)));
 async function api(name,method="GET",body){if(archive?.request)return archive.request(name,method,body);
  const options={method,cache:"no-store"};
  if(method==="POST"){options.headers={"X-LoadWise-Token":token,"Content-Type":"application/json"};options.body=JSON.stringify(body??{});}
  const res=await fetch("/api/floor-"+name,options);const data=await res.json();
  if(!res.ok)throw Error(data.error||data.message||("HTTP "+res.status));return data;}
 function problem(s){$("warning").hidden=!s;$("warning").textContent=s??"";}
 function controls(){const st=latest?.status??"starting";
  $("massField").hidden=selected()!=="handling";$("handlingShortcut").hidden=latest?.mode==="handling"||$("floorCourse").querySelector("[value=handling]").disabled;
  $("run").disabled=!token||busy||st==="starting";$("again").disabled=$("run").disabled;
  $("run").textContent=changed()?(archive?"Play selection":"Run selection"):st==="running"?"Pause":st==="paused"&&latest.time_s>.04?"Resume":st==="paused"?(archive?"Play recording":"Start run"):(archive?"Play again":"Run again");
  $("status").textContent=({starting:archive?"Loading recording":"Starting world",running:archive?"Playing":"Live",paused:"Paused",complete:"Complete",stopped:"Stopped",error:"Error"})[st]||st;
  document.body.dataset.status=st;}
 async function model(){const data=await api("scene");if(!data.token||!Array.isArray(data.links))throw Error("No live scene received.");
  token=data.token;hash=data.world_sha256;if(visual)visual.setModel(data.links);
  // A development host can expose a subset of courses while its physics modules install.
  if(Array.isArray(data.scenarios)&&data.scenarios.length){
   const available=new Set(data.scenarios);if(data.links.some(l=>l.name==="pad_l"))available.add("handling");
   for(const opt of $("floorCourse").options)opt.disabled=!available.has(opt.value);
   if(!available.has(selected()))$("floorCourse").value=[...available][0];
  }}
 function fmt(v,n,signed=false){if(!Number.isFinite(v))return "—";const t=v.toFixed(n);return Number(t)===0?(0).toFixed(n):signed&&v>0?"+"+t:t;}
 function paint(s){latest=s;controls();if(s.message&&s.status==="error")problem(s.message);
  if(!s.poses?.body)return;
  const handling=s.mode==="handling"&&Boolean(s.poses.pad_l&&s.poses.pad_r),handsButton=document.querySelector("[data-camera=hands]");
  if(handling!==visual.hasHands){visual.hasHands=handling;handsButton.hidden=!handling;visual.setCamera(handling?"hands":"chase");}
  document.body.dataset.handling=handling;$("handlingReadings").hidden=!handling;
  $("sceneTitle").textContent=handling?"Pick, carry & place":"Machine aisle";
  $("configuration").textContent=handling?"Twin lifting wrists · two-wheel chassis":"Wheel-only chassis";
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
  $("description").textContent=handling?"The scout closes its fingers around a loose specimen at A, lifts and drives through the machine gap toward receiver B. The pickup table records the load before contact with the hands.":
    actual==="terrain"?"Two driven wheels cross a cable and a low ramp on the inspection route.":
    actual==="crossing"?"A guided trolley crosses the route beyond the machines. The scout can steer away using independent wheel torques.":
    actual==="straight"?"The same guided trolley crosses the route while the scout holds its straight-line command.":
    "The scout passes between two machine housings, stops at the inspection mark and reverses to its carrier.";
  let progress=s.axle_x_m??s.poses.body[0],span=2.50;$("routeStart").textContent=handling?"Pickup A":"Carrier";$("routeEnd").textContent=handling?"Receiver B":"Inspection";
  if(handling){
   const a=s.poses.source[0],b=s.poses.receiver[0];span=b-a;progress=s.poses.specimen[0]-a;
   const paired=(l,r,unit)=>fmt(l*1000,1)+" / "+fmt(r*1000,1)+" "+unit;
   $("lift").textContent=paired(s.lift_l_m,s.lift_r_m,"mm");$("closure").textContent=paired(s.closure_l_m,s.closure_r_m,"mm");
   $("effort").textContent=paired(s.left_torque_nm,s.right_torque_nm,"mN·m");$("sampleHeight").textContent=fmt(s.obj_low_m*1000,1)+" mm";
   const weighed=s.scale_status==="weighed"&&Number.isFinite(s.scale_mass_g);
   $("scaleReading").textContent=weighed?fmt(s.scale_mass_g,2)+" g":"—";
   $("scaleStatus").textContent=weighed?fmt(s.scale_force_n*1000,2)+" mN · pre-lift":s.scale_status==="settling"?"Settling at pickup":"No scale reading";
  }
  $("distance").textContent=fmt(progress,2)+" / "+fmt(span,2)+" m";$("position").style.left=(100*Math.max(0,Math.min(1,progress/span)))+"%";
  $("proof").textContent=[s.run_id,s.world_sha256,(s.sim_step_s*1000).toFixed(1)+" ms step"].filter(Boolean).join(" · ");
 }
 async function command(action){if(busy||!token)return;busy=true;inflight++;controls();
  try{await api(action,"POST",action==="run"?(selected()==="handling"?{mode:"handling",mass_g:referenceMass()}:{mode:selected()}):{});problem("");}
  catch(e){problem(e.message);}finally{busy=false;controls();}}
 async function tick(){try{if(!busy){const seq=inflight,s=await api("state");if(seq===inflight&&!busy){
   if(s.poses?.body && (hash&&s.world_sha256&&hash!==s.world_sha256 || lastMode&&s.mode&&s.mode!==lastMode))await model();
   if(s.poses?.body&&s.world_sha256&&hash&&s.world_sha256!==hash)return;
   if(s.poses?.body&&s.mode)lastMode=s.mode;
   if(pollFaultSince){pollFaultSince=0;problem("");}
   paint(s);
   if(auto&&!consumed&&s.status!=="starting"){consumed=true;if(changed())await command("run");else if(s.status==="paused"&&s.time_s<.05)await command("resume");else if(["complete","stopped"].includes(s.status))await command("run");}
  }}}
  catch(e){if(!pollFaultSince)pollFaultSince=performance.now();if(performance.now()-pollFaultSince>750)problem("Waiting for a fresh simulation sample. "+e.message);}finally{setTimeout(tick,document.hidden?340:42);}}
 async function start(){try{
  if([...$("floorCourse").options].some(o=>o.value===courseParam))$("floorCourse").value=courseParam;
  if(["2","4","8"].includes(params.get("mass")))$("sampleMass").value=params.get("mass");
  if(archive){document.querySelector(".host").textContent="Recorded Gazebo run";$("again").textContent="Restart replay";}
  visual=new ScoutFloorScene($("floorView"));visual.onCamera=m=>{for(const b of document.querySelectorAll("[data-camera]"))b.setAttribute("aria-pressed",b.dataset.camera===m);};
  Object.defineProperty(window,"scoutFloor",{value:Object.freeze({state:()=>visual.rendered?structuredClone(visual.rendered):null})});
  for(const b of document.querySelectorAll("[data-camera]"))b.onclick=()=>visual.setCamera(b.dataset.camera);
  $("floorCourse").onchange=controls;$("sampleMass").onchange=controls;$("again").onclick=()=>command("run");
  $("handlingShortcut").onclick=()=>{$("floorCourse").value="handling";controls();command("run");};
  $("run").onclick=()=>command(changed()?"run":latest?.status==="running"?"pause":latest?.status==="paused"?"resume":"run");
  await model();await tick();
 }catch(e){problem(e.message);$("status").textContent="Unavailable";}}
 start();
})();
