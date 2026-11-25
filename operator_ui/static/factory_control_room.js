function factoryControlRoom(){
  const dialog=$("control-room"),panel=$("factoryOrbitPanel"),holder=$("roomViewport");
  const origin=document.createComment("Dispatch orbit viewport");panel.before(origin);
  const plan=$("roomPlan"),chart=$("roomChart"),slider=$("roomClock");
  let is3d=true,previousMode,buttonFocus,chartData,chartId,scoutSeries;
  const annex=data.floor_plan.expansion,world=packingFloorBounds(annex);
  const labelsByCell={"cell-a":"A / Parts store","cell-b":"B / Production line",service:"C / Machine service",packing:"D / "+annex.label};
  const palette=["#939eb0","#ffae70","#70dddb"];
  function state(){
    if(mapJob==="packing")return {planning:true,cell:"packing"};
    const scout=mapJob==="scout",rows=scout?data.scout.frames:run.samples;
    const index=idx({samples:rows},scout?scoutTime:time);
    return {scout,rows,index,row:rows[index],cell:scout?"service":activeStation,end:rows.at(-1)[0]};
  }
  function clockAt(t){
    stop();stopScout();if(mapJob==="scout")scoutTime=t;else time=t;update();
  }
  function canvasSize(target){
    const w=target.clientWidth,h=target.clientHeight,dpr=Math.min(devicePixelRatio||1,2);
    if(!w||!h)return;
    if(target.width!==Math.round(dpr*w)||target.height!==Math.round(dpr*h)){target.width=Math.round(dpr*w);target.height=Math.round(dpr*h);}
    const c=target.getContext("2d");c.setTransform(dpr,0,0,dpr,0,0);c.clearRect(0,0,w,h);return {c,w,h};
  }
  function drawPlan(s){
    const size=canvasSize(plan);if(!size)return;const {c,w,h}=size;
    // All drawing and hit testing use this same metre-to-pixel transform.
    const bounds=world,viewScale=Math.min((w-28)/(bounds[1]-bounds[0]),(h-30)/(bounds[3]-bounds[2]));
    const x=v=>w/2+(v-(bounds[0]+bounds[1])/2)*viewScale,y=v=>h/2-(v-(bounds[2]+bounds[3])/2)*viewScale;
    c.fillStyle="#101d2b";c.fillRect(0,0,w,h);c.strokeStyle="#253547";c.lineWidth=1;
    c.beginPath();for(let i=Math.ceil(bounds[0]);i<=bounds[1];i++){c.moveTo(x(i),y(bounds[2]));c.lineTo(x(i),y(bounds[3]));}
    for(let j=Math.ceil(bounds[2]);j<=bounds[3];j++){c.moveTo(x(bounds[0]),y(j));c.lineTo(x(bounds[1]),y(j));}c.stroke();
    for(const [a,b,dx,dy,z] of data.floor_plan.footprints){
      c.fillStyle=z>1.3?"#33465b":z>.5?"#2c4354":"#253d4f";
      c.fillRect(x(a),y(b+dy),dx*viewScale,dy*viewScale);
    }
    drawPackingPlan(c,annex,x,y,viewScale,s.planning);
    let path,px,py;
    if(s.scout){
      const offset=data.floor_plan.scout_origin_xy_m;
      path=s.rows.map(f=>[offset[0]+f[1][0][0],offset[1]+f[1][0][1]]);
    }else if(!s.planning)path=s.rows.map(f=>[f[fields.x],f[fields.y]]);
    if(path){
      [px,py]=path[s.index];
      c.strokeStyle="#65d5e8";c.lineWidth=2.4;c.beginPath();path.forEach(([a,b],i)=>i?c.lineTo(x(a),y(b)):c.moveTo(x(a),y(b)));c.stroke();
      const [ox,oy]=path[0];c.fillStyle="#a6d8ea";c.fillRect(x(ox)-2.5,y(oy)-2.5,5,5);
    }
    c.font="600 12px Segoe UI";c.textAlign="center";
    const locator={};
    for(const [key,[a,b]] of Object.entries({...data.floor_plan.anchors,packing:annex.anchor_xyz_m})){
      const ax=x(a),ay=y(b);locator[key]=[ax,ay];
      c.fillStyle=key===s.cell?"#426c84":"#1b2d3e";c.strokeStyle=key===s.cell?"#91e6f1":"#738799";c.lineWidth=1.4;
      c.fillRect(ax-9,ay-9,18,18);c.strokeRect(ax-9,ay-9,18,18);c.fillStyle="#e3edf0";c.fillText(labelsByCell[key][0],ax,ay+4);
    }
    plan.onclick=event=>{const b=plan.getBoundingClientRect(),cx=event.clientX-b.left,cy=event.clientY-b.top;
      for(const [key,[a,b]]of Object.entries(locator))if(Math.hypot(cx-a,cy-b)<16){choose(key);return;}
      const [x0,x1,y0,y1]=annex.bounds_xy_m;
      if(cx>=x(x0)&&cx<=x(x1)&&cy>=y(y1)&&cy<=y(y0))choose("packing");
    };
    plan.dataset.mode=s.planning?"layout-only":"recorded";plan.dataset.area=s.cell;
    plan.dataset.worldBounds=JSON.stringify(bounds);
    if(path){
      c.beginPath();c.arc(x(px),y(py),5.3,0,2*Math.PI);c.fillStyle="#ffa661";c.fill();c.strokeStyle="#222635";c.stroke();
      plan.dataset.frame=s.index;plan.dataset.x=px;plan.dataset.y=py;
    }else{delete plan.dataset.frame;delete plan.dataset.x;delete plan.dataset.y;}
  }
  function drawChart(s){
    const size=canvasSize(chart);if(!size)return;const {c,w,h}=size;
    const id=s.scout?data.scout.mission:run.run_id;
    if(chartId!==id){
      chartId=id;
      if(s.scout){scoutSeries??=s.rows.map(f=>[f[0],f[1][0][0]]);chartData=scoutSeries;}
      else chartData=run.samples.map(f=>[f[0],f[fields.requested],f[fields.approved],f[fields.measured]]);
    }
    const max=Math.max(.25,...chartData.map(row=>Math.max(...row.slice(1).filter(Number.isFinite))));
    const min=Math.min(0,...chartData.map(row=>Math.min(...row.slice(1).filter(Number.isFinite))));
    const lo=28,hi=w-8,top=10,bottom=h-19;
    const x=t=>lo+(hi-lo)*t/s.end,y=v=>bottom-(bottom-top)*(v-min)/(max-min);
    c.font="10px Consolas,monospace";c.fillStyle="#a7b9cb";c.strokeStyle="#34475a";c.lineWidth=1;
    for(const v of [min,(min+max)/2,max]){
      c.beginPath();c.moveTo(lo,y(v));c.lineTo(hi,y(v));c.stroke();c.fillText(v.toFixed(1),0,y(v)+4);
    }
    const cols=s.scout?[1]:[1,2,3];
    for(const col of cols){c.lineWidth=col===3||s.scout?2.2:1.6;c.strokeStyle=s.scout?palette[2]:palette[col-1];c.setLineDash(!s.scout&&col===1?[4,3]:[]);
      c.beginPath();let open=false;for(const f of chartData){if(f[col]==null){open=false;continue;}if(open)c.lineTo(x(f[0]),y(f[col]));else c.moveTo(x(f[0]),y(f[col]));open=true;}c.stroke();}
    c.setLineDash([]);c.strokeStyle="#f3f4f6";c.lineWidth=1;c.beginPath();c.moveTo(x(s.row[0]),top);c.lineTo(x(s.row[0]),bottom);c.stroke();
    c.fillText("0 s",lo,h-3);c.textAlign="right";c.fillText(secs(s.end),hi,h-3);c.textAlign="left";chart.dataset.sample=s.index;
    chart.onclick=e=>{const r=chart.getBoundingClientRect();clockAt(Math.min(s.end,Math.max(0,(e.clientX-r.left-lo)*s.end/(hi-lo))));};
  }
  function metrics(entries){
    const dl=$("roomSample");if(dl.children.length!==entries.length)dl.replaceChildren(...entries.map(()=>{const div=document.createElement("div");div.append(document.createElement("dt"),document.createElement("dd"));return div;}));
    entries.forEach(([k,v],i)=>{const d=dl.children[i];d.firstChild.textContent=k;d.lastChild.textContent=v;});
  }
  function sync(){
    if(!dialog.open)return;
    const s=state();dialog.dataset.job=mapJob;
    const planning=Boolean(s.planning),note=$("roomPackingNote");
    note.hidden=!planning;
    dialog.querySelector(".controlTransport").hidden=planning;dialog.querySelector(".controlChart").hidden=planning;
    $("roomTarget").closest(".controlGroup").hidden=planning;$("roomRun").closest(".controlGroup").hidden=planning;
    $("roomPlanPanel").querySelector("p").hidden=planning;
    const modeLabel=dialog.querySelector(".controlState");
    if(modeLabel.dataset.mode!==mapJob){
      modeLabel.dataset.mode=mapJob;modeLabel.replaceChildren(document.createElement("i"),document.createTextNode(planning?" Layout preview":" Recorded replay"));
    }
    if(planning){
      $("roomStation").textContent=labelsByCell.packing;$("roomVehicle").textContent="Packing annex";
      $("roomPayload").textContent="Equipment layout · world metres";
      $("roomPolicy").hidden=true;$("roomPolicyLabel").hidden=true;
      for(const b of dialog.querySelectorAll("[data-room-cell]"))b.setAttribute("aria-pressed",String(b.dataset.roomCell==="packing"));
      $("roomAuthority").textContent="Planning layout";$("roomReason").textContent="This layout view shows equipment only.";
      const [lo,hi,bottom,top]=annex.bounds_xy_m;
      metrics([["Floor area",((hi-lo)*(top-bottom)).toFixed(1)+" m²"],["Aisle entry",annex.entry_xy_m.map(v=>v.toFixed(2)).join(", ")+" m"]]);
      for(const id of ["roomPacket","roomRun","roomStamp","roomTarget"])$(id).textContent="";
      delete chart.dataset.sample;
      if(!is3d)drawPlan(s);return;
    }
    const r=s.row,stamp=secs(r[0]),station=labelsByCell[s.cell];
    $("roomStation").textContent=station;$("roomVehicle").textContent=s.scout?"Two-wheel Scout":"Four-wheel carrier";
    $("roomPayload").textContent=s.scout?Math.round(data.scout.scout_width_m*1000)+" mm wide · inspection":labels[run.profile]+" · "+policies[run.policy];
    for(const key of ["roomPolicy","roomPolicyLabel"])$(key).hidden=s.scout;$("roomPolicy").value=run.policy;
    for(const b of dialog.querySelectorAll("[data-room-cell]"))b.setAttribute("aria-pressed",b.dataset.roomCell===s.cell);
    $("roomAuthority").textContent=s.scout?"Host reference":r[fields.authority]==="QNX"?"QNX motion governor":"Host actuator";
    $("roomReason").textContent=s.scout?"The host controlled the narrow-aisle inspection.":(reasons[r[fields.reason]]||r[fields.reason]);
    const speed=v=>v==null?"—":v.toFixed(2)+" m/s";
    if(s.scout){
      metrics([["Local station",r[1][0][0].toFixed(3)+" m"],["Passage",Math.round(data.scout.gap_m*1000)+" mm"]]);
      $("roomTarget").textContent="Gazebo / DART · host-controlled recording";$("roomPacket").textContent=data.scout.source+"\n"+data.scout.sha256;
    }else{
      metrics([["Requested",speed(r[fields.requested])],["QNX approved",speed(r[fields.approved])],["Actuator target",speed(r[fields.applied])],["Measured",speed(r[fields.measured])],["Applied effort",r[fields.force].toFixed(1)+" N"]]);
      $("roomTarget").textContent=[run.guest.system,run.guest.release,run.guest.processor].join(" · ");
      $("roomPacket").textContent=["Governor PID  "+run.governor_pid,"Receiver PID  "+run.receiver_pid,"State sample  "+(r[fields.source_tick]??"—"),"Command  "+(r[fields.command]??"—"),"Authority  "+r[fields.authority],"Reason  "+r[fields.reason],"Binary  "+run.binary,"Archive  "+run.source].join("\n");
    }
    $("roomPlotTitle").textContent=s.scout?"Inspection station · m":"Motion trace · m/s";const legend=s.scout?["Measured station"]:["Requested","QNX approved","Measured"];
    if($("roomLegend").childElementCount!==legend.length){$("roomLegend").replaceChildren(...legend.map((name,i)=>{const s=document.createElement("span");s.textContent=name;s.style.setProperty("--series",palette[legend.length===1?2:i]);return s;}));}
    $("roomLegend").className=s.scout?"scoutLegend":"cargoLegend";$("roomRun").textContent=s.scout?data.scout.mission:run.run_id;
    $("roomPlay").textContent=(s.scout?scoutStart!==null:playing)?"Pause":"Play";slider.max=s.end;slider.value=r[0];$("roomStamp").textContent=stamp;
    if(!is3d)drawPlan(s);drawChart(s);
  }
  function choose(cell){
    if(cell==="packing"){stop();stopScout();showJob("packing");$("mapFocus").click();}
    else if(cell==="service"){stop();stopScout();showJob("scout");scoutTime=data.scout.frames.find(f=>f[1][0][0]>=1.38)[0];}
    else select(primary(run.profile,run.policy,cell),true);
    update();
  }
  function projection(three){
    is3d=three;holder.hidden=!three;$("roomPlanPanel").hidden=three;$("room3d").setAttribute("aria-pressed",three);$("room2d").setAttribute("aria-pressed",!three);update();
  }
  function open(button){
    if(dialog.open)return;buttonFocus=button;previousMode=$("floor").dataset.display;
    dialog.showModal();$("factoryOrbitMode").click();holder.append(panel);$("mapHome").click();projection(true);
    if(location.hash!=="#control-room")history.pushState(null,"","#control-room");
    $("roomClose").focus();
  }
  $("roomClose").onclick=()=>dialog.close();dialog.onclose=()=>{
    stop();stopScout();origin.after(panel);if(previousMode==="studio"&&mapJob!=="packing")$("factoryStudioMode").click();if(location.hash==="#control-room")history.replaceState(null,"","#floor");
    if(location.hash==="#traffic"){
      const target=$("workingViews").hidden?$("trafficCase"):document.querySelector("#workingViews [data-bay-shot]");
      target?.focus({preventScroll:true});$("traffic").scrollIntoView();
    }else if(location.hash==="#conveyor"){
      $("beltDecision")?.focus({preventScroll:true});$("shelftransfer").scrollIntoView();
    }else buttonFocus?.focus({preventScroll:true});
    update();};
  document.querySelectorAll("[data-open-room]").forEach(b=>b.onclick=e=>{e.preventDefault();open(b);});
  for(const b of dialog.querySelectorAll("[data-room-cell]"))b.onclick=()=>choose(b.dataset.roomCell);
  $("roomPolicy").onchange=()=>select(primary(run.profile,$("roomPolicy").value));
  $("room3d").onclick=()=>projection(true);$("room2d").onclick=()=>projection(false);
  slider.oninput=()=>clockAt(slider.valueAsNumber);$("roomResult").onclick=()=>clockAt(state().end);
  $("roomPlay").onclick=()=>{if(mapJob==="scout"){dispatchScout();}else if(playing){stop();}else{if(time>=run.event_s-.01)time=0;playing=true;last=0;clock=requestAnimationFrame(animate);}sync();};
  $("roomLoss").onclick=()=>{const loss=data.runs.find(t=>t.termination.length);select(loss,true);const f=loss.samples.find(r=>r[fields.authority]==="Host"&&r[fields.reason]==="HOST_EXPIRED");if(f)clockAt(f[0]);$("roomProof").open=true;sync();};
  new ResizeObserver(sync).observe(chart);
  window.addEventListener("hashchange",()=>{if(location.hash==="#control-room")open($("roomEntry"));else if(dialog.open)dialog.close();});
  if(location.hash==="#control-room")open($("roomEntry"));
  return sync;
}

// Survey lighting and station footprints are confined to the operations view.
function factoryControlLighting(T,scene,renderer,key,fill){
  const hemi=scene.children.find(n=>n.isHemisphereLight), original={bg:scene.background.clone(),exposure:renderer.toneMappingExposure,key:key.color.clone(),power:key.intensity,fill:fill.color.clone(),fillPower:fill.intensity,sky:hemi.color.clone(),bounce:hemi.groundColor.clone(),ambient:hemi.intensity};
  const overlay=new T.Group();scene.add(overlay);overlay.visible=false;
  const edge=new T.LineBasicMaterial({color:0x5685a2,transparent:true,opacity:.82});
  const regions=[[-6.58,-5.52,12.45,9.24],[-5.66,-2.8,-1.9,-.65],[6.53,5.00,11.48,8.47],[-4.74,2.7,3.21,8.35]];
  for(const [a,b,c,d] of regions){const v=[[a,b],[c,b],[c,d],[a,d]].map(([x,y])=>new T.Vector3(x,y,.022));overlay.add(new T.LineLoop(new T.BufferGeometry().setFromPoints(v),edge));}
  const marker=new T.Mesh(new T.RingGeometry(.22,.249,56),new T.MeshBasicMaterial({color:0xffac68,transparent:true,opacity:.98,side:T.DoubleSide}));overlay.add(marker);
  let active=false;
  return (trial,i)=>{
    const on=Boolean(document.getElementById("control-room")?.open);
    if(on!==active){active=on;overlay.visible=active;
      if(on){scene.background.set(0x101c2b);key.color.set(0xa9c9ed);key.intensity=2.1;fill.color.set(0x6fbcfa);fill.intensity=1.35;
        hemi.color.set(0xa5c6e4);hemi.groundColor.set(0x384a65);hemi.intensity=1.1;renderer.toneMappingExposure=.71;}
      else{scene.background.copy(original.bg);key.color.copy(original.key);key.intensity=original.power;fill.color.copy(original.fill);fill.intensity=original.fillPower;hemi.color.copy(original.sky);hemi.groundColor.copy(original.bounce);hemi.intensity=original.ambient;renderer.toneMappingExposure=original.exposure;}}
    if(!active)return;
    marker.visible=mapJob!=="packing";if(!marker.visible)return;
    if(mapJob==="scout"){const f=data.scout.frames[idx({samples:data.scout.frames},scoutTime)],o=data.floor_plan.scout_origin_xy_m;marker.position.set(o[0]+f[1][0][0],o[1]+f[1][0][1],.029);marker.scale.setScalar(.70);}
    else {const f=trial.samples[i];marker.position.set(f[fields.x],f[fields.y],.028);marker.scale.setScalar(1.65);}
  };
}

