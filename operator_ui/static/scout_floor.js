(() => {
 "use strict";
 const $=id=>document.getElementById(id),params=new URLSearchParams(location.search),auto=params.get("start")==="1";
 const archive=window.scoutFloorRecording,courseParam=params.get("course");
 let source=archive,remoteRecording,sceneInfo,recordKey,inset;
 const phase={recovery:"Balancing",recover:"Balancing",outbound:"Outbound",station:"Inspection stop",return:"Return to carrier",stop:"Docking",settle:"Settling",raise:"Raise wrists",reach:"Reach for specimen",grasp:"Close fingers",lift:"Lift specimen",transfer:"Carry to receiver",lower:"Lower wrists",release:"Open fingers",withdraw:"Withdraw wrists"};
 Object.assign(phase,{fall:"Induced fall",deploy:"Levers deploying",wheel_only:"Wheel-only response",wheel_catch:"Wheel catch",recovered:"Upright dwell"});
 let visual,latest,hash,token,busy=false,consumed=false,inflight=0,lastMode,pollFaultSince=0;
 const selected=()=>$("floorCourse").value;
 const referenceMass=()=>Number($("sampleMass").value);
 const policy=()=>$("recoveryPolicy").value,step=()=>Number($("recoveryStep").value);
 const recoveryKey=()=>"recovery-"+policy()+"-"+step()+"ms";
 const changed=()=>Boolean(latest?.mode&&(latest.mode!==selected()||selected()==="handling"&&referenceMass()!==(latest.payload_g??2)||selected()==="recovery"&&latest.record_key!==recoveryKey()));
 async function api(name,method="GET",body){if(source?.request)return source.request(name,method,body);
  const options={method,cache:"no-store"};
  if(method==="POST"){options.headers={"X-LoadWise-Token":token,"Content-Type":"application/json"};options.body=JSON.stringify(body??{});}
  const res=await fetch("/api/floor-"+name,options);const data=await res.json();
  if(!res.ok)throw Error(data.error||data.message||("HTTP "+res.status));return data;}
 async function selectSource(){
  if(archive)return;
  const desired=selected()==="recovery";
  if(desired&&!remoteRecording){
   const response=await fetch("/api/floor-recovery-recordings",{cache:"no-store"});
   if(!response.ok)throw Error("The recovery recording is unavailable ("+response.status+").");
   remoteRecording=window.makeScoutRecording(await response.json(),recoveryKey());
  }
  const next=desired?remoteRecording:undefined;
  if(source!==next){
   if(!source&&next){
    const state=latest??await api("state");
    if(state.status==="running"){if(!token)token=(await api("scene")).token;await api("pause","POST",{});}
   }
   source=next;lastMode=undefined;hash=undefined;recordKey=undefined;await model();
  }
 }
 function problem(s){$("warning").hidden=!s;$("warning").textContent=s??"";}
 function controls(){const st=latest?.status??"starting";
  $("recoveryPolicyField").hidden=$("recoveryStepField").hidden=selected()!=="recovery";
  $("massField").hidden=selected()!=="handling";$("handlingShortcut").hidden=latest?.mode==="handling"||$("floorCourse").querySelector("[value=handling]").disabled;
  $("run").disabled=!token||busy||st==="starting";$("again").disabled=$("run").disabled;
  $("run").textContent=changed()?(archive||selected()==="recovery"?"Play selection":"Run selection"):st==="running"?"Pause":st==="paused"&&latest.time_s>.04?"Resume":st==="paused"?(source?"Play recording":"Start run"):(source?"Play again":"Run again");
  $("status").textContent=({starting:source?"Loading recording":"Starting world",running:source?"Playing":"Live",paused:"Paused",complete:"Complete",stopped:"Stopped",error:"Error"})[st]||st;
  document.querySelector(".host").textContent=source?"Recorded Gazebo run":"Gazebo Sim 8 / DART";$("again").textContent=source?"Restart replay":"New run";
  document.body.dataset.status=st;}
 async function model(){const data=await api("scene");if(!data.token||!Array.isArray(data.links))throw Error("No live scene received.");
  token=data.token;hash=data.world_sha256;sceneInfo=data;if(visual)visual.setModel(data.links);inset?.setScene(data);
  $("phaseMarkers").replaceChildren();
  for(const event of data.phase_markers??[]){const button=document.createElement("button");button.type="button";button.textContent=event.label;button.dataset.time=String(event.time_s);button.onclick=()=>seek(event.time_s);$("phaseMarkers").append(button);}
  // A development host can expose a subset of courses while its physics modules install.
  if(Array.isArray(data.scenarios)&&data.scenarios.length){
   const available=new Set(data.scenarios);if(data.links.some(l=>l.name==="pad_l"))available.add("handling");
   if(data.available_recordings?.some(k=>k.startsWith("recovery-")))available.add("recovery");
   for(const opt of $("floorCourse").options)opt.disabled=!available.has(opt.value);
   if(!available.has(selected()))$("floorCourse").value=[...available][0];
  }}
 function fmt(v,n,signed=false){if(!Number.isFinite(v))return "—";const t=v.toFixed(n);return Number(t)===0?(0).toFixed(n):signed&&v>0?"+"+t:t;}
 function paint(s){latest=s;controls();if(s.message&&s.status==="error")problem(s.message);
  if(!s.poses?.body)return;
  const recovery=s.mode==="recovery",handling=Boolean(s.poses.pad_l&&s.poses.pad_r),handsButton=document.querySelector("[data-camera=hands]");
  if(handling!==visual.hasHands||recovery!==visual.hasLevers){visual.hasHands=handling;visual.hasLevers=recovery;handsButton.hidden=!handling;
   document.querySelector("[data-camera=mechanism]").hidden=!recovery;visual.setCamera(recovery?"mechanism":handling?"hands":"chase");}
  document.body.dataset.handling=handling;$("handlingReadings").hidden=!handling;$("recoveryInfo").hidden=!recovery;
  $("balanceInset").hidden=$("watchActions").hidden=!recovery;
  $("recordTransport").hidden=!source;
  if(source){$("recordSeek").max=s.horizon_s;if(document.activeElement!==$("recordSeek")||!scrubbing)$("recordSeek").value=s.time_s;$("seekClock").textContent=fmt(s.time_s,2)+" s";}
  $("sceneTitle").textContent=recovery?"Loaded scout · drop test":handling?"Pick, carry & place":"Machine aisle";
  $("configuration").textContent=recovery?"4 g specimen · twin lifting wrists · folding levers":handling?"Twin lifting wrists · two-wheel chassis":"Wheel-only chassis";
  visual?.update(s);$("clock").textContent=fmt(s.time_s,2)+" s";$("phase").textContent=phase[s.phase]||s.phase||"Measured frame";
  $("courseProgress").hidden=recovery;$("tiltGauge").hidden=!recovery;
  if(recovery){$("recoveryPitch").textContent=fmt(s.pitch_deg,1,true)+"°";if(s.phase==="transfer")$("phase").textContent="Carry command";}
  $("velocity").textContent=fmt(s.axle_vx_mps,2,true);$("pitch").textContent=fmt(s.pitch_deg,1,true)+"°";$("left").textContent=fmt(s.left_omega_radps,2,true)+" rad/s";$("right").textContent=fmt(s.right_omega_radps,2,true)+" rad/s";
  const [qx,qy,qz,qw]=s.poses.body.slice(3);
  $("heading").textContent=fmt(s.yaw_deg??Math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz))*180/Math.PI,1,true)+"°";
  const traffic=["crossing","straight"].includes(s.mode),actual=s.mode??"dispatch";
  $("traffic").hidden=!traffic;
  if(traffic && Number.isFinite(s.cart_gap_m))$("traffic").textContent="Trolley envelope gap "+fmt(s.cart_gap_m*1000,1,true)+" mm · "+
    (Number.isFinite(s.min_cart_gap_m)?"Closest "+fmt(s.min_cart_gap_m*1000,1,true)+" mm · ":"")+
    (s.cart_contact?"Solver contact at "+fmt(s.first_cart_contact_s,3)+" s":"No trolley contact recorded");
  else $("traffic").textContent="";
  $("description").textContent=recovery?"The scout picks up a free specimen. A disturbance interrupts the carry. Watch the wheels, grippers, folding levers and specimen through the fall in one continuous Gazebo run.":
    handling?"The scout closes its fingers around a loose specimen at A, lifts and drives through the machine gap toward receiver B. The pickup table records the load before contact with the hands.":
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
  if(recovery){
   const angle=v=>Number.isFinite(v)?fmt(v*180/Math.PI,1,true)+"°":"—";
   $("leverLeft").textContent=angle(s.left_hinge_rad);$("leverRight").textContent=angle(s.right_hinge_rad);
   $("recoveryCargo").textContent=fmt(s.poses.specimen[2]*1000,1)+" mm above floor";
   $("recoveryOutcome").textContent=sceneInfo?.result?.summary??"";
  }
  $("distance").textContent=fmt(progress,2)+" / "+fmt(span,2)+" m";$("position").style.left=(100*Math.max(0,Math.min(1,progress/span)))+"%";
  $("proof").textContent=[s.run_id,s.world_sha256,(s.sim_step_s*1000).toFixed(1)+" ms step"].filter(Boolean).join(" · ");
 }
 let scrubbing=false;
 async function seek(time_s){
  if(!source||!Number.isFinite(time_s))return;
  inflight++;await api("seek","POST",{time_s});paint(await api("state"));
 }
 async function watch(focus,play=true){
  if(changed())await command("run");
  if(!source||selected()!=="recovery")return;
  inflight++;await api("focus","POST",{focus,play});const s=await api("state");
  if(recordKey!==s.record_key){await model();recordKey=s.record_key;}
  paint(s);
 }
 async function command(action){if(busy||!token)return;busy=true;inflight++;controls();
  try{if(action==="run")await selectSource();
   const body=selected()==="handling"?{mode:"handling",mass_g:referenceMass()}:selected()==="recovery"?{mode:"recovery",policy:policy(),step_ms:step()}:{mode:selected()};
   await api(action,"POST",action==="run"?body:{});problem("");}
  catch(e){problem(e.message);}finally{busy=false;controls();}}
 async function tick(){try{if(!busy){const seq=inflight,s=await api("state");if(seq===inflight&&!busy){
   if(s.poses?.body && (hash&&s.world_sha256&&hash!==s.world_sha256 || lastMode&&s.mode&&s.mode!==lastMode || s.record_key&&recordKey!==s.record_key))await model();
   if(s.poses?.body&&s.world_sha256&&hash&&s.world_sha256!==hash)return;
   if(s.poses?.body&&s.mode){lastMode=s.mode;recordKey=s.record_key;}
   if(pollFaultSince){pollFaultSince=0;problem("");}
   paint(s);
   if(!consumed&&s.status!=="starting"){
    consumed=true;const focus=params.get("focus");
    if(selected()==="recovery"&&["balance","fall"].includes(focus))await watch(focus==="balance"?"pickup":"fall",auto);
    else if(auto){if(changed())await command("run");else if(s.status==="paused"&&s.time_s<.05)await command("resume");else if(["complete","stopped"].includes(s.status))await command("run");}
   }
  }}}
  catch(e){if(!pollFaultSince)pollFaultSince=performance.now();if(performance.now()-pollFaultSince>750)problem("Waiting for a fresh simulation sample. "+e.message);}finally{setTimeout(tick,document.hidden?340:42);}}
 async function start(){try{
  if([...$("floorCourse").options].some(o=>o.value===courseParam))$("floorCourse").value=courseParam;
  else if(!archive)$("floorCourse").value="handling";
  if(["1","2"].includes(params.get("step")))$("recoveryStep").value=params.get("step");
  if(["lever","wheels"].includes(params.get("policy")))$("recoveryPolicy").value=params.get("policy");
  if(["2","4","8"].includes(params.get("mass")))$("sampleMass").value=params.get("mass");
  if(archive){document.querySelector(".host").textContent="Recorded Gazebo run";$("again").textContent="Restart replay";}
  visual=new ScoutFloorScene($("floorView"));visual.drawAxes=$("jointAxes").checked;
  inset=new ScoutGroundBalanceView($("balanceDrawing"));visual.onBalance=s=>{
   const m=inset.draw(s);if(!m)return null;
   $("insetMotion").textContent=m.motion;$("insetDelta").textContent=fmt(m.delta_mm,1,true)+" mm";
   $("insetDatum").textContent=({pickup:"Axle from start",carry:"Axle from carry start",fall:"Axle from fall marker"})[m.window];
   $("insetRate").textContent=(s.playback_rate===.5?"0.5× replay":"1× replay");return m;
  };
  visual.onCamera=m=>{for(const b of document.querySelectorAll("[data-camera]"))b.setAttribute("aria-pressed",b.dataset.camera===m);$("jointSwitch").hidden=m!=="mechanism";};
  visual.onAxes=(path,w,h)=>{const svg=$("jointDiagram");svg.toggleAttribute("hidden",!path);$("jointLegend").hidden=!path;
   if(path){svg.setAttribute("viewBox","0 0 "+w+" "+h);for(const e of svg.querySelectorAll("path"))e.setAttribute("d",path);}};
  $("jointAxes").onchange=e=>{visual.drawAxes=e.target.checked;visual.request();};
  $("watchBalance").onclick=()=>watch("pickup");$("watchFall").onclick=()=>watch("fall");
  Object.defineProperty(window,"scoutFloor",{value:Object.freeze({state:()=>visual.rendered?structuredClone(visual.rendered):null})});
  for(const b of document.querySelectorAll("[data-camera]"))b.onclick=()=>visual.setCamera(b.dataset.camera);
  for(const id of ["floorCourse","sampleMass","recoveryStep","recoveryPolicy"])$(id).onchange=controls;$("again").onclick=()=>command("run");
  $("recordSeek").oninput=e=>{scrubbing=true;seek(Number(e.target.value));};$("recordSeek").onchange=e=>{scrubbing=false;seek(Number(e.target.value));};
  $("handlingShortcut").onclick=()=>{$("floorCourse").value="handling";controls();command("run");};
  $("run").onclick=()=>command(changed()?"run":latest?.status==="running"?"pause":latest?.status==="paused"?"resume":"run");
  if(courseParam==="recovery"&&!archive)await selectSource();else await model();await tick();
 }catch(e){problem(e.message);$("status").textContent="Unavailable";}}
 start();
})();
