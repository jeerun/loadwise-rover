"use strict";
const $ = id => document.getElementById(id);
const labels={low_centered:"Low · centered",raised_centered:"Raised · centered",raised_offset:"Raised · offset right"};
const policies={adaptive:"Payload-aware",conservative:"Fixed conservative",nominal:"Nominal"};
const reasons={TURN:"QNX limited speed for the approaching turn.",CLEAR:"QNX admitted the motion request.",DOCK:"QNX limited approach speed for docking.",NOMINAL:"The native nominal policy passed the planned motion.",INFEASIBLE:"The requested motion lies outside the modeled limits.",HOST_EXPIRED:"The host command lease expired. The host applied finite braking.",HOST_REARM:"The host is holding motion pending a fresh rearm.",REARM:"The governor is waiting to rearm."};
async function bytes(id){const s=atob($(id).textContent.trim());const b=Uint8Array.from(s,c=>c.charCodeAt(0));return new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).text();}
let data, fields, run, time=0, playing=false, pairMode="policy", view="follow", raw=false, scene, opening=true, filming=false, clock=0, last=0;
let mapJob="cargo",scoutTime=0,scoutRaf=0,scoutStart=null;
let activeStation="cell-b", floorScene, sharedAssets, floorVisible=false;
let floorCameras,updateFloorTools,updateControlRoom;
const primary=(p,k,destination=activeStation)=>data.runs.find(r=>r.key===p+"-"+k&&r.station===destination);
function assets(){
  if(!sharedAssets)sharedAssets=(async()=>{
    const [model,engine,front]=await Promise.all([bytes("meshData").then(JSON.parse),bytes("threeSource"),bytes("carrierFront").then(JSON.parse)]);
    model.front=front;
    if(model.vehicle_id!==data.model||model.canonical_sha256!==data.model_sha256)throw Error("Mesh identity differs from trial.");
    const tag=document.createElement("script");tag.textContent=engine;document.head.append(tag);
    await prepareFactoryStock(window.THREE);
    return model;
  })();
  return sharedAssets;
}
function idx(r,t){let lo=0,hi=r.samples.length;while(lo+1<hi){const mid=(lo+hi)>>1;if(r.samples[mid][0]<=t+.000001)lo=mid;else hi=mid;}return lo;}
function other(){
  if(pairMode==="policy") return primary(run.profile,run.policy==="nominal"?"adaptive":"nominal");
  if(pairMode==="load") return primary(run.profile==="low_centered"?"raised_offset":"low_centered",run.policy);
  return null;
}
function panes(){const peer=other();return (peer&&peer!==run?[run,peer]:[run]).map(r=>({run:r,index:idx(r,time)}));}
function point(r,i){const s=r.samples[i];return Object.fromEntries(data.fields.map((k,j)=>[k,s[j]]));}
function secs(x){return x.toFixed(2)+" s";}
function decisionTime(r){const candidates=r.samples.filter(s=>s[fields.reason]==="TURN"&&s[fields.approved]!==null);
  if(candidates.length) return candidates.reduce((best,s)=>s[fields.requested]-s[fields.approved]>best[fields.requested]-best[fields.approved]?s:best)[0];
  return r.samples.reduce((best,s)=>Math.abs(s[fields.force])>Math.abs(best[fields.force])?s:best)[0];}
function finishTime(){return Math.max(run.event_s,other()?.event_s||0);}
function stop() {playing=false;cancelAnimationFrame(clock);$("cornerFilm").pause();$("mapReplay").textContent="▶ Route";$("play").textContent="▶ Play";}
function animate(now){if(!playing)return;$("mapReplay").textContent="Ⅱ Pause";if(last)time=Math.min(finishTime(),time+(now-last)/1000);last=now;update();if(time>=finishTime())stop();else clock=requestAnimationFrame(animate);}
let initializeScene;
async function inspect(){
  opening=false;filming=false;$("cornerFilm").hidden=true;$("cornerFilm").pause();$("vehicleView").hidden=false;$("angleBar").hidden=false;
  if(!initializeScene){initializeScene=(async()=>{const model=await assets();scene=recordedScene($("vehicleView"),model,data.shapes);$("heroImage").hidden=true;
  })().catch(e=>{$("vehicleView").hidden=true;$("viewNotice").hidden=false;$("viewNotice").textContent="3D view unavailable. The measured speed trace and trial controls are available below. "+e.message;});}
  await initializeScene;update();
}
function stopScout(){cancelAnimationFrame(scoutRaf);scoutStart=null;$("sendScout").textContent="▶ Dispatch Scout";}
function showJob(mode){
  mapJob=mode;
  const scout=mode==="scout", packing=mode==="packing";
  $("floor").dataset.job=mode;
  $("scoutForm").hidden=!scout;$("packingForm").hidden=!packing;$("cargoForm").hidden=mode!=="cargo";
  $("floorTrace").hidden=packing;$("mapReplay").hidden=packing;
  $("mapAisle").textContent=packing?"Connecting doorway":"Aisle level";
  document.querySelectorAll("[data-area=service]").forEach(b=>b.setAttribute("aria-pressed",String(scout)));
  document.querySelectorAll("[data-area=packing]").forEach(b=>b.setAttribute("aria-pressed",String(packing)));
  if(mode!=="cargo"){stop();document.querySelectorAll("[data-station],[data-pin]").forEach(b=>b.setAttribute("aria-pressed","false"));}
  if(!scout)stopScout();
}
function dispatchScout(){
  if(scoutStart!==null){stopScout();return;}showJob("scout");
  const frames=data.scout.frames,lastT=frames.at(-1)[0];
  if(scoutTime>=lastT)scoutTime=0;
  scoutStart=performance.now()-1000*scoutTime;
  function step(now){scoutTime=Math.min(lastT,(now-scoutStart)/1000);update();
    if(scoutTime>=lastT)stopScout();else scoutRaf=requestAnimationFrame(step);}
  $("sendScout").textContent="Ⅱ Pause Scout";scoutRaf=requestAnimationFrame(step);
}
function select(r,portrait=false){
  if(!r)return;stop();showJob("cargo");run=r;activeStation=r.station;time=decisionTime(r);
  $("deck").value=r.profile==="low_centered"?"low":"high";$("mount").value=r.profile==="raised_offset"?"offset":"centered";
  $("mount").disabled=$("deck").value==="low";
  document.querySelectorAll("[data-station],[data-pin]").forEach(b=>b.setAttribute("aria-pressed",String((b.dataset.station||b.dataset.pin)===activeStation)));
  $("zoneTitle").textContent=activeStation==="cell-a"?"Parts store / storage shelf":"Production line / receiving conveyor";
  $("handoffLink").textContent=activeStation==="cell-a"?"Choose storage level ↗":"Send to conveyor ↗";
  const station=data.stations[activeStation];$("stationTitle").textContent=station.title+" · "+station.end_s_m.toFixed(2)+" m route";
  $("qnxGuest").textContent="QNX "+r.guest.release+" / "+r.guest.processor;
  $("nativePeriod").textContent="A monotonic timer wakes the governor every 20 ms. Guest intervals p50 "+r.timing.governor_elapsed_period_ms.p50+" ms and p95 "+r.timing.governor_elapsed_period_ms.p95+" ms across "+r.timing.consecutive_pairs+" consecutive command pairs.";
  $("nativeCommands").textContent="Receiver PID "+r.receiver_pid+" passed observations to governor PID "+r.governor_pid+". The host captured "+r.timing.unique_commands+" distinct command IDs in this run.";
  $("qnxInspect").textContent=r.ready+"\n"+r.pidin+"\n"+JSON.stringify({timing:r.timing,source_observations:r.packet_audit.source_sequences,applied_positive_samples_joined:r.packet_audit.positive_target_samples_joined},null,2);$("profile").value=r.profile;$("policy").value=r.policy;
  $("trialName").textContent=labels[r.profile];$("loadNote").textContent=r.properties.payload_mass_kg+" kg case · "+r.properties.mass_kg.toFixed(2)+" kg gross · combined center of mass "+(1000*r.properties.com_m[2]).toFixed(0)+" mm above the floor.";
  $("scrub").max=finishTime();outcomes();update();if(!portrait)inspect();
}
function budget(){const b=$("budget").valueAsNumber;return Number.isFinite(b)&&$("budget").validity.valid?b:null;}
function rowLabel(r){return policies[r.policy]+(r.step_s!==data.primary_step_s?" · "+(r.step_s*1000)+" ms":"");}
function budgetState(r,b){return r.delivery_s===null?"Did not complete":b===null?"—":r.delivery_s<=b?"Within budget":"Over budget";}
function disposition(r,b){
  const same=comparisons().filter(x=>x.policy===r.policy);
  if(r.termination.length)return "Fault exercise. Delivery did not complete.";
  if(same.some(x=>x.native_status!=="passed"))return "Investigate the recorded control or transport failure before a site trial.";
  if(same.some(x=>x.delivery_s===null))return "A recorded trial failed to dock. Review its event before a site trial.";
  if(same.some(x=>x.max_gap>data.lift_threshold_m))return "Wheel lift exceeded the trial threshold. Review the contact trace.";
  if(b===null)return "Set the delivery budget to evaluate this configuration.";
  if(same.some(x=>x.delivery_s>b))return "At least one recorded delivery exceeded this budget.";
  return "Meets the budget in the recorded trials. Candidate for a supervised site test.";
}
function comparisons(){return data.runs.filter(r=>r.station===activeStation&&r.profile===run.profile&&!r.termination.length).sort((a,b)=>["nominal","conservative","adaptive"].indexOf(a.policy)-["nominal","conservative","adaptive"].indexOf(b.policy)||b.step_s-a.step_s);}
function eligible(b){
  if(b===null)return [];
  return Object.keys(policies).flatMap(policy=>{
    const rows=comparisons().filter(r=>r.policy===policy);
    if(!rows.length||rows.some(r=>r.delivery_s===null||r.native_status!=="passed"||r.max_gap>data.lift_threshold_m||r.delivery_s>b))return [];
    return [{policy,slowest_s:Math.max(...rows.map(r=>r.delivery_s)),trials:rows.length}];
  }).sort((a,b)=>a.slowest_s-b.slowest_s);
}
function outcomes(){
  const body=$("results"), b=budget();body.replaceChildren();
  for(const r of comparisons()){
    const tr=body.insertRow();tr.setAttribute("aria-current",String(r.key===run.key));
    [rowLabel(r),r.outcome+(r.delivery_s===null?" at "+secs(r.event_s):"")+(r.native_status==="failed"?" · integration check failed":""),r.delivery_s===null?"—":secs(r.delivery_s),budgetState(r,b)].forEach(v=>tr.insertCell().textContent=v);
    const btn=document.createElement("button");btn.textContent="Replay";btn.setAttribute("aria-label","Replay "+rowLabel(r)+" "+labels[r.profile]);btn.onclick=()=>{select(r);$("main").scrollIntoView();};tr.insertCell().append(btn);
  }
  const options=eligible(b),best=options.filter(v=>v.slowest_s===options[0]?.slowest_s);
  $("bestTitle").textContent=best.length?best.map(v=>policies[v.policy]).join(" / "):"No eligible policy";
  $("recommend").textContent=best.length?"Fastest qualifying time using the slowest recorded delivery per policy: "+secs(best[0].slowest_s)+". All included runs must dock within budget and meet the wheel-lift and native checks.":"No tested policy meets every recorded check and the delivery budget at this station.";
  $("useBest").disabled=!best.length;$("useBest").onclick=()=>{if(best.length)select(primary(run.profile,best[0].policy));};
  $("save").disabled=b===null;$("printSheet").disabled=b===null;$("budgetNote").textContent=policies[run.policy]+" · "+disposition(run,b);
  $("paperTrial").textContent=[$("order").value.trim(),data.stations[activeStation].title,labels[run.profile],policies[run.policy],run.run_id,data.model_sha256,
    b===null?"":"Delivery budget "+secs(b),"Native receipt "+run.source+"/native.json"].filter(Boolean).join(" · ");
}
function plot(){
  const c=$("speedChart"), w=c.clientWidth,h=c.clientHeight;if(!w||!h)return;const dpr=Math.min(devicePixelRatio||1,2);
  c.width=w*dpr;c.height=h*dpr;const ctx=c.getContext("2d");ctx.scale(dpr,dpr);
  const top=10,bottom=h-22,left=28,right=w-8;
  const maxY=Math.ceil(Math.max(1,...run.samples.map(s=>Math.max(s[fields.requested]||0,s[fields.measured]||0))));
  const x=t=>left+(right-left)*t/run.event_s, y=v=>bottom-(bottom-top)*v/maxY;
  ctx.font="10px Consolas, monospace";ctx.fillStyle="#485047";ctx.strokeStyle="#c6c9bd";
  for(let v=0;v<=maxY;v++){ctx.beginPath();ctx.moveTo(left,y(v));ctx.lineTo(right,y(v));ctx.stroke();ctx.fillText(v,8,y(v)+2);}
  for(const [field,color,dash] of [["requested","#636a67",[5,3]],["approved","#b7411c",[]],["measured","#20695d",[]]]){
    ctx.strokeStyle=color;ctx.setLineDash(dash);ctx.lineWidth=2;ctx.beginPath();let active=false;
    for(const s of run.samples){const v=s[fields[field]];if(v===null){active=false;continue;}if(active)ctx.lineTo(x(s[0]),y(v));else ctx.moveTo(x(s[0]),y(v));active=true;}ctx.stroke();
  }
  ctx.setLineDash([]);ctx.strokeStyle="#262c25";ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x(Math.min(run.event_s,time)),top);ctx.lineTo(x(Math.min(run.event_s,time)),bottom);ctx.stroke();
  ctx.fillText("0 s",left,bottom+17);ctx.textAlign="right";ctx.fillText(secs(run.event_s),right,bottom+17);
}
function speed(id,v){$(id).replaceChildren(document.createTextNode(v===null?"—":v.toFixed(3)));if(v!==null){const unit=document.createElement("small");unit.textContent=" m/s";$(id).append(unit);}}
function update(){
  if(!run)return;const s=point(run,idx(run,time));$("scrub").value=time;$("stamp").textContent=secs(time);
  floorCameras?.syncSelection();
  updateFloorTools?.();updateControlRoom?.();
  speed("request",s.requested);speed("approval",s.approved);speed("measured",s.measured);
  $("reason").textContent=(reasons[s.reason]||s.reason)+(time>run.event_s+.001?" Trial ended at "+secs(run.event_s)+".":"");
  $("proof").textContent=JSON.stringify({model:data.model,model_sha256:data.model_sha256,run_id:run.run_id,
    receipt:run.source+"/native.json",world:run.source+"/world.sdf",revision:run.revision,governor_sha256:run.binary,
    target:run.guest,physics_step_s:run.step_s,trace_time_s:s.time,source_tick:s.source_tick,source_sequence:s.source,
    applied_command:s.command,authority:s.authority,applied_target_mps:s.applied,applied_force_N:s.force,
    station:activeStation,measured_roll_deg:s.roll,measured_wheel_gap_m:s.gap,predicted_margin_m:s.margin,exit:run.exit_line,hashes:run.hashes},null,2);
  if(!opening&&!filming){const panels=panes();$("viewLabel").textContent=panels.map(({run:r})=>(pairMode==="policy"?policies[r.policy]:labels[r.profile])+(time>r.event_s+.001?" · ended":"")).join("   |   ")+" · recorded";if(scene)scene(panels,view,raw);}
  $("sourceShape").setAttribute("aria-pressed",String(raw));
  $("inspectNose").hidden=!opening||filming||run.run_id!==data.hero.run_id;
  if(floorVisible&&floorScene)floorScene([{run,index:idx(run,time)}],"floor",false);
  if(mapJob==="scout"){
    const sc=data.scout, f=sc.frames[idx({samples:sc.frames},scoutTime)];
    $("scoutNow").textContent="Position "+f[1][0][0].toFixed(3)+" m / "+secs(f[0])+" · host Gazebo recording.";
    $("mapStamp").textContent="Scout / "+secs(f[0]);
  }else $("mapStamp").textContent=mapJob==="packing"?"D · Packing annex / layout preview":data.stations[activeStation].title+" / "+secs(s.time);
  plot();
}
async function watchCorner(){
  stop();select(primary("raised_offset","adaptive","cell-b"),true);
  const movie=$("cornerFilm");filming=true;opening=false;pairMode="policy";$("pair").value=pairMode;
  $("vehicleView").hidden=true;$("heroImage").hidden=true;$("viewNotice").hidden=true;$("angleBar").hidden=true;
  if(!movie.src)movie.src="data:video/mp4;base64,"+$("filmSource").textContent.trim();
  movie.hidden=false;movie.currentTime=0;time=data.corner.start_s;$("scrub").max=finishTime();
  $("viewLabel").textContent="Payload-aware   |   Nominal · same raised case";update();
  try{await movie.play();playing=true;$("play").textContent="Ⅱ Pause";}
  catch{playing=false;$("play").textContent="▶ Play";}
}
function exportDecision(){
  const b=budget();if(b===null)return;
  const trials=comparisons().map(r=>({run_id:r.run_id,policy:r.policy,step_s:r.step_s,outcome:r.outcome,delivery_s:r.delivery_s,event_s:r.event_s,
    budget_result:budgetState(r,b),receipt:r.source+"/native.json",binary_sha256:r.binary,source_revision:r.revision,hashes:r.hashes}));
  const record={schema:"loadwise-endurance-decision/1",vehicle:data.model,model_sha256:data.model_sha256,selected_run:run.run_id,
    work_order:$("order").value.trim(),destination:data.stations[activeStation],deck_height_m:data.deck_top_m[run.profile],eligible_policies:eligible(b),payload:run.properties,policy:run.policy,budget_s:b,review:disposition(run,b),trials,plan:data.plan,plan_sha256:data.plan_sha256,
    scope:"Independent QNX guest / Gazebo recordings on one level route. A budget filters recorded outcomes. Event time is recorded separately from delivery time."};
  const url=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download="LoadWise-"+run.key+"-decision.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
(async()=>{
  data=JSON.parse(await bytes("recordData"));fields=Object.fromEntries(data.fields.map((x,i)=>[x,i]));
  const annex=data.floor_plan.expansion, [x0,x1,y0,y1]=annex.bounds_xy_m;
  const area=annex.floor_area_m2;
  for(const label of document.querySelectorAll("[data-packing-size]"))
    label.textContent=(x1-x0).toFixed(1)+" × "+(y1-y0).toFixed(1)+" m";
  for(const label of document.querySelectorAll("[data-packing-area]"))
    label.textContent=area.existing.toFixed(1)+" m² to "+area.combined.toFixed(1)+" m²";
  select(primary("raised_offset","adaptive"),true);
  time=data.hero.time_s;
  installCarrierPortrait(data.hero);
  $("viewLabel").textContent="Recorded simulation · "+labels[run.profile];update();
  $("profile").onchange=$("policy").onchange=()=>select(primary($("profile").value,$("policy").value));
  $("budget").oninput=$("order").oninput=outcomes;$("save").onclick=exportDecision;$("printSheet").onclick=()=>window.print();
  document.querySelectorAll("[data-station],[data-pin]").forEach(b=>b.onclick=()=>select(primary(run.profile,run.policy,b.dataset.station||b.dataset.pin)));
  $("deck").onchange=$("mount").onchange=()=>{const p=$("deck").value==="low"?"low_centered":$("mount").value==="offset"?"raised_offset":"raised_centered";select(primary(p,run.policy));};
  document.querySelectorAll("[data-area=service]").forEach(b=>b.onclick=()=>{
    showJob("scout");scoutTime=data.scout.frames.find(f=>f[1][0][0]>=1.38)?.[0]||0;
    $("mapFocus").click();update();});
  document.querySelectorAll("[data-area=packing]").forEach(b=>b.onclick=()=>{
    $("factoryOrbitMode").click();
    showJob("packing");$("mapFocus").click();update();
  });
  const sc=data.scout;$("fitNote").textContent="This "+(sc.gap_m*1000).toFixed(0)+" mm opening admits the "+(sc.scout_width_m*1000).toFixed(0)+" mm Scout. The four-wheel carrier spans "+(sc.carrier_width_m*1000).toFixed(0)+" mm across its tires. This inspection crosses a cable and a low ramp before returning.";
  $("sendScout").onclick=dispatchScout;
  $("handoffLink").onclick=()=>window.factoryHandoffSelect(activeStation==="cell-b"?"conveyor":$("deck").value==="low"?"low":"raised",true);
  for(const link of document.querySelectorAll("[data-watch-handoff]"))link.onclick=()=>{
    const station=data.handoffs.find(h=>h.key===link.dataset.watchHandoff);
    const arrival=data.runs.find(r=>r.run_id===station.arrival);
    select(arrival);time=arrival.event_s;update();
    window.factoryHandoffSelect(station.key,true);
    const movie=$("stationMovie");movie.pause();if(movie.getAttribute("src"))movie.currentTime=0;
    $("stationCamera").open=true;
    $("stationCamera").querySelector("summary").focus({preventScroll:true});
  };
  $("mapReplay").onclick=()=>{if(mapJob==="scout"){dispatchScout();return;}if(playing){stop();return;}stop();inspect();time=0;last=0;playing=true;$("play").textContent="Ⅱ Pause";clock=requestAnimationFrame(animate);};
  updateFloorTools=factoryFloorTools();updateFloorTools();
  floorCameras=factoryCameraDesk(data.factory_studio);
  let floorInit;
  new IntersectionObserver(async entries=>{
    floorVisible=entries[0].isIntersecting;
    if(floorVisible&&!floorInit){floorInit=assets().then(model=>{floorScene=recordedScene($("floorMap"),model,data.shapes,data.stations,update);update();})
      .catch(e=>{$("mapStamp").textContent="3D unavailable · "+e.message;});}
    else if(floorVisible)update();
  }).observe($("floorMap"));
  new ResizeObserver(()=>{if(floorVisible)update();}).observe($("floorMap"));
  scoutDiagram(data.scout);trafficDesk(data.traffic);stationCamera(data.handoffs,data.station_cameras);stationDesk(data.handoffs);
  $("film").onclick=watchCorner;
  const movie=$("cornerFilm");
  const filmTick=()=>{if(!filming)return;
    const i=Math.min(data.corner.frames-1,Math.max(0,Math.floor(movie.currentTime*data.corner.fps+.000001)));
    time=data.corner.start_s+i/data.corner.fps;update();
    if(!movie.paused&&!movie.ended)clock=requestAnimationFrame(filmTick);
  };
  movie.onplay=()=>{playing=true;$("play").textContent="Ⅱ Pause";clock=requestAnimationFrame(filmTick);};
  movie.onended=()=>{filmTick();stop();};
  $("play").onclick=async()=>{if(playing){stop();return;}if(opening){await watchCorner();return;}
    if(filming){if(movie.ended)movie.currentTime=0;await movie.play();return;}await inspect();
    if(time>=finishTime()-.001)time=0;last=0;playing=true;$("play").textContent="Ⅱ Pause";clock=requestAnimationFrame(animate);};
  $("scrub").oninput=()=>{stop();time=Number($("scrub").value);inspect();};
  $("pair").onchange=()=>{stop();pairMode=$("pair").value;time=Math.min(time,finishTime());$("scrub").max=finishTime();inspect();};
  $("intervention").onclick=()=>{stop();time=decisionTime(run);inspect();};
  document.querySelectorAll("[data-view]").forEach(btn=>btn.onclick=()=>{view=btn.dataset.view;inspect();});
  $("sourceShape").onclick=()=>{raw=!raw;inspect();};
  const loss=data.runs.find(r=>r.termination.length);
  $("faultText").textContent="The native producer was terminated during motion. The host logged command expiry "+loss.expiry_ms.toFixed(1)+" ms after it requested termination. "+loss.outcome+" at "+secs(loss.event_s)+" simulation time.";
  $("faultReplay").onclick=()=>{pairMode="single";$("pair").value=pairMode;select(loss);const kill=loss.termination[0];const s=loss.samples.find(s=>s[0]>=kill.active_sim_ms/1000&&s[fields.authority]==="Host");
    if(s)time=s[0];update();$("main").scrollIntoView();};
  document.addEventListener("visibilitychange",()=>{if(document.hidden){stop();stopScout();}});new ResizeObserver(update).observe($("vehicleView").parentElement);
  updateControlRoom=factoryControlRoom();
  function openPacking(){
    if(location.hash!=="#packing")return;
    $("packingPin").click();$("floor").scrollIntoView();
  }
  window.addEventListener("hashchange",openPacking);openPacking();
  document.body.dataset.ready="true";
})().catch(e=>{$("trialName").textContent="Evidence unavailable";$("reason").textContent=e.message;document.body.dataset.error=e.message;});
