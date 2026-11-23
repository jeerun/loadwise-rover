(() => {
  "use strict";
  const $=id=>document.getElementById(id);
  const names={starting:"Starting world",paused:"Paused",running:"Running",complete:"Complete",stopped:"Stopped",error:"Error"};
  const phases={recover:"Balance",raise:"Raise hands",reach:"Reach",grasp:"Grasp",lift:"Lift sample",transfer:"Carry to receiver",
    lower:"Lower hands",release:"Release",withdraw:"Withdraw",settle:"Settle"};
  let scene,token,latest=null,generation=0,busy=false,errorMessage="",autoAttempted=false;
  const auto=new URLSearchParams(location.search).get("start")==="1";
  function mode(){return document.querySelector("input[name=hands]:checked").value;}
  function signed(value,precision,scale=1){
    if(!Number.isFinite(value))return "—";
    const n=value*scale,s=n.toFixed(precision);return Number(s)===0?(0).toFixed(precision):n>0?"+"+s:s;
  }
  async function api(route,method="GET",payload){
    const opts={method,cache:"no-store"};
    if(method==="POST"){opts.headers={"X-LoadWise-Token":token,"Content-Type":"application/json"};opts.body=JSON.stringify(payload??{});}
    const response=await fetch("/api/"+route,opts);
    if(!response.ok){const info=await response.text();let reason;
      try{const body=JSON.parse(info);reason=body.error??body.message;}catch{}
      throw Error(reason||("Request failed ("+response.status+")"));}
    return response.status===204?null:response.json();
  }
  function controls(){
    const status=latest?.status??"starting",changed=latest?.mode&&mode()!==latest.mode;
    const ready=token&&!busy&&status!=="starting";
    $("action").disabled=!ready;
    $("restart").disabled=!ready;
    $("stop").disabled=!ready||!["running","paused"].includes(status);
    const label=changed?"Start selected trial":status==="running"?"Pause simulation":status==="paused"&&latest.time_s>.05?"Resume simulation":
      status==="paused"?"Start simulation":"Run again";
    $("action").textContent=label;
    let note=status==="starting"?"Waiting for a measured frame from the new world.":status==="running"?"Simulation running. Pause to inspect the current pose.":
      status==="paused"?"The physics clock is paused. You can still orbit the rig.":status==="complete"?"The final measured pose is held for inspection.":
      status==="stopped"?"The simulation stopped. Start a new trial to repeat the test.":"The physics service reported an error.";
    if(changed)note="Start the selected trial to create a new Gazebo world.";
    $("note").textContent=errorMessage||latest?.message||latest?.error||note;
    $("status").textContent=names[status]??status;document.querySelector(".scene").dataset.status=status;
  }
  function paint(state){
    latest=state;controls();
    if(!state.poses||!Object.keys(state.poses).length)return;
    scene?.update(state);
    $("timer").textContent=Number.isFinite(state.time_s)?state.time_s.toFixed(2)+" s":"— s";
    $("phase").textContent=phases[state.phase]||state.phase||"Initial frame";
    $("left").textContent=signed(state.left_omega_radps,2);$("right").textContent=signed(state.right_omega_radps,2);
    $("speed").textContent=signed(state.axle_vx_mps,1,1000);$("pitch").textContent=signed(state.pitch_deg,2);
    const clearance=Number.isFinite(state.obj_low_m)&&Number.isFinite(state.source_top_m)?state.obj_low_m-state.source_top_m:scene?.sampleClearance(state.poses);
    $("height").textContent=signed(clearance,1,1000);
    for(const id of ["left","right"])$(id+"Torque").textContent="Torque "+signed(state[id+"_torque_nm"],2,1000)+" mN·m";
    $("request").textContent="Request "+signed(state.target_vx_mps,1,1000)+" mm/s";
    const dt=Number.isFinite(state.sim_step_s)?(1000*state.sim_step_s).toFixed(1)+" ms step":"";
    $("provenance").textContent=[state.run_id,dt].filter(Boolean).join(" · ");
  }
  async function command(type){
    if(busy||!token)return;busy=true;generation++;errorMessage="";controls();
    try{await api(type,"POST",type==="run"?{mode:mode()}:{});paint(await api("state"));}
    catch(err){errorMessage=err.message;}
    finally{busy=false;controls();}
  }
  async function poll(){
    try{
      if(!busy){const g=generation,state=await api("state");
        if(g===generation&&!busy){
          errorMessage="";paint(state);
          if(auto&&!autoAttempted&&state.status!=="starting"){
            autoAttempted=true;
            if(state.status==="paused"&&state.time_s<.05)await command("resume");
          }
        }
      }
    }catch(err){errorMessage=err.message;controls();}
    finally{setTimeout(poll,document.hidden?450:70);}
  }
  async function init(){
    try{scene=new ScoutLiveScene($("view"),$("sampleLabel"));}
    catch(e){$("canvasError").textContent=e.message;$("canvasError").hidden=false;}
    Object.defineProperty(window,"scoutLive",{value:Object.freeze({state:()=>scene?.rendered?structuredClone(scene.rendered):null})});
    $("home").onclick=()=>scene?.reset();$("zoomOut").onclick=()=>scene?.magnify(1/1.22);$("zoomIn").onclick=()=>scene?.magnify(1.22);
    $("conditions").onchange=controls;
    $("action").onclick=()=>command(latest?.mode!==mode()?"run":latest.status==="paused"?"resume":latest.status==="running"?"pause":"run");
    $("restart").onclick=()=>command("run");$("stop").onclick=()=>command("stop");
    try{const config=await api("scene");token=config.token;
      if(!token||!Array.isArray(config.links))throw Error("The live scene description is incomplete.");
      scene?.setModel(config.links);
      for(const r of document.querySelectorAll("input[name=hands]"))r.disabled=!config.scenarios.includes(r.value);
      await poll();
    }catch(err){$("status").textContent="Unavailable";$("note").textContent=err.message;}
  }
  init();
})();
