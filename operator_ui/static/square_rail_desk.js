/* Playback of the host plant and native QNX command recorded on the same sample. */
function installCourtRail({T,world,has3D,record,render,project,focusCar,setMode,whole}){
  const get=id=>document.getElementById(id);
  const panel=get("railPanel"),button=get("railMode"),map=get("map");
  const spec=record.spec,curve=record.curve;
  const stations=Object.fromEntries([...spec.stations,...(curve?.spec.stations||[])].map(s=>[s.id,s]));
  const west=stations.west,east=stations.east;
  const allCases={};
  const sources=new Map();
  for(const source of [record,curve].filter(Boolean)){
    const index=Object.fromEntries(source.fields.map((name,i)=>[name,i]));
    for(const [name,item] of Object.entries(source.cases)){
      const id=Object.hasOwn(allCases,name)?"curve_"+name:name;
      allCases[id]=item;sources.set(id,{source,index});
    }
  }
  const situations={
    eastbound:"West to east",westbound:"East to west",obstruction:"Obstructed transfer",
    stale:"Stale observation",unsecured:"Unsecured load",emergency:"Emergency stop",
    overload:"Overweight load",bridge_loss:"Controller connection lost",
    corner_north:"Clear track · north curve",corner_west:"Return from north packing",
    overspeed:"Excess speed at the curve",obstructed:"Blocked curve",curve_stale:"Stale observation"
  };
  const layers=buildSquareRailMesh(T,world,spec,curve?.spec);
  let active=false,visible=false,following=false,atCorner=false,playing=false,seconds=0,animation=0,previous=null;
  let key="eastbound",sample=null,frameIndex=0,lastPinText="";
  const pin=document.createElement("button");
  pin.type="button";pin.id="railPin";pin.hidden=true;pin.setAttribute("aria-label","Inspect the overhead freight shuttle");map.append(pin);
  const leader=document.createElement("i");leader.className="railPinLeader";leader.hidden=true;leader.setAttribute("aria-hidden","true");map.append(leader);
  const offsets=[[0,0],[0,-28],[0,28],[52,-26],[-52,-26],[52,24],[-52,24],[0,-54],[0,54]];
  for(const radius of [76,100,126,154]){
    for(let i=0;i<12;i++){const a=i*Math.PI/6;offsets.push([Math.round(radius*Math.cos(a)),Math.round(radius*Math.sin(a))]);}
  }
  const berthPins=new Map();
  for(const station of Object.values(stations)){
    const b=document.createElement("button");b.type="button";b.className="railBerth";b.hidden=true;
    b.dataset.railStation=station.id;b.textContent=station.id[0].toUpperCase()+" · "+station.name.split(" ")[1];
    b.setAttribute("aria-label","Choose "+station.name);
    b.onclick=()=>{select.value=station.id;choices();};
    map.append(b);berthPins.set(station.id,b);
  }
  panel.innerHTML='<p class="eyebrow">Recorded QNX · Central court</p><h2>Court freight rail</h2>'+
    '<p class="railSpec"></p><p class="railLoading"><a href="Freight-Loading.html">How do pallets reach the deck? ↗</a></p><div class="railJob"><label>Deliver to<select id="railDestination"></select></label>'+
    '<label>Trial<select id="railCondition"></select></label></div>'+
    '<p id="railOrigin"></p><div class="railActions"><button type="button" id="railPlay">Send freight</button>'+
    '<button type="button" id="railInspect">Inspect car</button><button type="button" id="railBend" hidden>At the bend</button></div>'+
    '<div class="railTelemetry"><strong id="railReason" role="status"></strong><dl>'+
    '<div><dt>QNX command</dt><dd id="railCommand"></dd></div><div><dt>Plant speed</dt><dd id="railMeasured"></dd></div></dl>'+
    '<p id="railLoad"></p></div>'+
    '<canvas id="railChart" width="560" height="108" aria-label="Recorded QNX speed command and host plant speed against time"></canvas>'+
    '<div class="railKey"><span>QNX command</span><span>Plant speed</span></div>'+
    '<label class="railClock">Replay <output id="railClock"></output><input id="railSeek" type="range" step="0.02" min="0" value="0"></label>'+
    '<details class="railProof"><summary>Recorded QNX evidence</summary><p>QNX 8 approves each speed command. A one-dimensional host plant advances the loaded platform. Selecting a trial loads its recorded starting berth.</p><code id="railIdentity"></code></details>';
  const select=get("railDestination"),condition=get("railCondition"),seek=get("railSeek"),play=get("railPlay");
  const mass=spec.car.pallets.reduce((sum,p)=>sum+p.design_loaded_kg,0);
  panel.querySelector(".railSpec").textContent=spec.car.pallets.length+" captive pallet positions · "+mass+" kg design load";
  const option=(parent,value,label)=>parent.add(new Option(label,value));
  for(const st of [stations.north,east,west].filter(Boolean))option(select,st.id,st.name);
  const trial=()=>allCases[key];
  const isCurve=()=>!!curve&&sources.get(key)?.source===curve;
  const value=(row,field)=>row?.[sources.get(key)?.index[field]];
  const time=row=>value(row,"time_s");
  const end=()=>trial()?.frames.length?time(trial().frames.at(-1)):0;
  const currentX=()=>sample?value(sample,"x_m"):spec.stations[0].x_m;
  const height=spec.car.deck_top_m+.32;
  const carPose=()=>[currentX(),value(sample,"y_m")??spec.track.center_y_m,value(sample,"yaw_rad")??0];
  const speed=n=>Number.isFinite(n)?n.toFixed(2)+" m/s":"—";
  const pretty=s=>String(s||"No native command").replaceAll("_"," ").toLowerCase();
  function selectTime(position){
    seconds=Math.max(0,Math.min(end(),position));
    const rows=trial()?.frames;
    if(!rows?.length){sample=null;return;}
    let lo=0,hi=rows.length-1;
    while(lo<hi){const middle=Math.ceil((lo+hi)/2);if(time(rows[middle])<=seconds)lo=middle;else hi=middle-1;}
    frameIndex=lo;sample=rows[lo];
  }
  function chart(){
    const c=get("railChart"),g=c.getContext("2d"),w=c.width,h=c.height,rows=trial()?.frames||[];
    g.clearRect(0,0,w,h);const vmax=spec.control.max_speed_mps;
    const x=t=>4+t/Math.max(end(),1)*(w-8),y=v=>h*.5-v/vmax*(h*.42);
    g.strokeStyle="#526761";g.lineWidth=1;g.beginPath();g.moveTo(0,y(0));g.lineTo(w,y(0));g.stroke();
    for(const [field,color] of [["command_m_s","#ffc47f"],["v_m_s","#8bcdc4"]]){
      g.beginPath();g.strokeStyle=color;g.lineWidth=2.2;let from=false;
      for(const r of rows){const v=value(r,field);if(!Number.isFinite(v)){from=false;continue;}
        if(from)g.lineTo(x(time(r)),y(v));else g.moveTo(x(time(r)),y(v));from=true;}
      g.stroke();
    }
    g.strokeStyle="#f3f0dc";g.beginPath();g.moveTo(x(seconds),1);g.lineTo(x(seconds),h-1);g.stroke();
  }
  function paint(){
    const pose=carPose(),bogies=value(sample,"bogies");
    layers.setState({x_m:pose[0],v_mps:value(sample,"v_m_s")??0,route_id:isCurve()?curve.spec.id:"straight",
      path_s_m:value(sample,"s_m")??0,car_pose:pose,bogie_poses:bogies?.map(b=>[b.x_m,b.y_m,b.yaw_rad])});
    if(!active)return;
    if(following)focusCar(pose[0],pose[1],false);
    seek.value=String(seconds);get("railClock").textContent=seconds.toFixed(2)+" / "+end().toFixed(2)+" s";
    get("railCommand").textContent=speed(value(sample,"command_m_s"));
    get("railMeasured").textContent=speed(value(sample,"v_m_s"));
    const kg=value(sample,"payload_kg"),released=value(sample,"release_permit");
    get("railLoad").textContent=Number.isFinite(kg)?kg+" kg declared"+(typeof released==="boolean"?" · "+(released?"Release permitted at berth":"Load release inhibited"):""):"";
    const reason=sample?pretty(value(sample,"reason")):"Commissioning";
    const reasonText=reason.charAt(0).toUpperCase()+reason.slice(1);
    if(get("railReason").textContent!==reasonText)get("railReason").textContent=reasonText;
    const source=sources.get(key)?.source;
    get("railIdentity").textContent=source?source.run_id+" · "+key+" · reply "+(value(sample,"seq")??"—")+"\nTrack "+source.site_sha256+"\nTrial "+source.source_sha256:"";
    play.textContent=playing?"Pause":seconds>=end()&&end()>0?"Replay transfer":seconds>0?"Resume":"Send freight";
    chart();render();
  }
  function stop(){playing=false;cancelAnimationFrame(animation);previous=null;}
  function tick(now){
    if(!playing||!active)return;
    const dt=previous===null||document.hidden?0:Math.min(.12,(now-previous)/1000);previous=now;
    selectTime(seconds+dt);
    if(seconds>=end())stop();
    paint();if(playing)animation=requestAnimationFrame(tick);
  }
  function loadTrial(){
    stop();key=condition.value;selectTime(0);seek.max=String(end());seek.disabled=!sample;play.disabled=!sample;
    const origin=stations[trial()?.origin],destination=stations[trial()?.destination];
    get("railOrigin").textContent=origin&&destination?"From "+origin.name+" · "+Math.abs(destination.s_m-origin.s_m).toFixed(2)+" m":
      trial()?.origin==="curve_fixture"?"Overspeed test starts on the bend":"No recorded trial for this berth";
    get("railBend").hidden=!isCurve()||!["corner_north","corner_west"].includes(key);
    paint();
  }
  function choices(){
    condition.replaceChildren();
    for(const [name,item] of Object.entries(allCases))if(item.destination===select.value)
      option(condition,name,["eastbound","westbound"].includes(name)?"Clear track":situations[name]||pretty(name));
    const primary=select.value==="north"?"corner_north":select.value==="east"?"eastbound":isCurve()?"corner_west":"westbound";
    if(allCases[primary])condition.value=primary;loadTrial();
  }
  function setVisible(on){if(visible===on)return;visible=on;layers.setVisible(on);pin.hidden=!on;leader.hidden=true;
    if(!on)for(const b of berthPins.values())b.hidden=true;}
  function inspect(){atCorner=false;following=true;setMode(has3D?"orbit":"plan");const [x,y]=carPose();focusCar(x,y,true);render();}
  function showBend(){
    if(!isCurve()||!trial()?.frames.length)return;
    const rows=trial().frames;
    const apex=rows.reduce((best,row)=>Math.abs(value(row,"yaw_rad")-Math.PI/4)<Math.abs(value(best,"yaw_rad")-Math.PI/4)?row:best,rows[0]);
    stop();selectTime(time(apex));inspect();atCorner=true;paint();
  }
  function open(){
    if(active)return;active=true;panel.hidden=false;document.body.dataset.rail="true";
    button.setAttribute("aria-pressed","true");setVisible(true);choices();inspect();
  }
  function close(){
    if(!active)return;stop();active=false;following=false;atCorner=false;panel.hidden=true;delete document.body.dataset.rail;
    button.setAttribute("aria-pressed","false");select.value=stations.north?"north":"east";choices();setVisible(false);whole();
  }
  function route(){if(location.hash!=="#rail")location.hash="rail";else open();}
  button.onclick=route;pin.onclick=route;
  for(const id of ["fleetMode","takeControl","floorCamera"])get(id).addEventListener("click",()=>{
    if(active){close();if(["#rail","#rail-bend"].includes(location.hash))history.replaceState(null,"",location.pathname+location.search);}
  },{capture:true});
  select.onchange=()=>{atCorner=false;choices();};condition.onchange=()=>{atCorner=false;loadTrial();};get("railInspect").onclick=inspect;get("railBend").onclick=showBend;
  play.onclick=()=>{if(!sample)return;if(playing){stop();paint();return;}
    if(seconds>=end())selectTime(0);playing=true;previous=null;paint();animation=requestAnimationFrame(tick);};
  seek.oninput=()=>{stop();selectTime(Number(seek.value));paint();};
  function positionPin(){
    if(!visible)return;
    leader.hidden=true;
    for(const [id,b] of berthPins){
      const st=stations[id],xy=st.xy_m||[st.x_m,st.y_m];
      const s=project(...xy,spec.car.deck_top_m);
      b.hidden=!active||following||!s||s[0]<8||s[0]>map.clientWidth-8||s[1]<18||s[1]>map.clientHeight-10;
      if(!b.hidden){b.style.left=s[0]+"px";b.style.top=s[1]+"px";b.setAttribute("aria-pressed",String(select.value===id));}
    }
    const [x,y]=carPose(),p=project(x,y,spec.car.top_m+.15);
    pin.hidden=(active&&!following)||!p||p[0]<8||p[0]>map.clientWidth-8||p[1]<14||p[1]>map.clientHeight-9;
    if(!p)return;
    const text=active?"RT1 · "+(value(sample,"v_m_s")||0).toFixed(1)+" m/s":map.clientWidth<520?"RT1":"RT1 · Freight rail";
    if(text!==lastPinText){pin.textContent=text;lastPinText=text;}
    if(pin.hidden)return;
    let [px,py]=p;
    if(!active){
      const bounds=map.getBoundingClientRect(),w=pin.offsetWidth,h=pin.offsetHeight;
      const other=Array.from(map.querySelectorAll("[data-fleet-actor]:not([hidden]),[data-fleet-station]:not([hidden]),#fleetEditMapOrder"))
        .map(el=>el.getBoundingClientRect()).filter(b=>b.width&&b.height);
      const slot=offsets.find(([dx,dy])=>{
        const left=p[0]+dx-w/2,top=p[1]+dy-h*1.05;
        if(left<2||top<2||left+w>bounds.width-2||top+h>bounds.height-2)return false;
        return other.every(b=>left+w+4<b.left-bounds.left||left-4>b.right-bounds.left||
          top+h+4<b.top-bounds.top||top-4>b.bottom-bounds.top);
      });
      if(!slot){pin.hidden=true;return;}
      px+=slot[0];py+=slot[1];
      if(slot[0]||slot[1]){
        const dx=px-p[0],dy=py-h/2-p[1];
        leader.style.left=p[0]+"px";leader.style.top=p[1]+"px";leader.style.width=Math.hypot(dx,dy)+"px";
        leader.style.transform="rotate("+Math.atan2(dy,dx)+"rad)";leader.hidden=false;
      }
    }
    pin.style.left=px+"px";pin.style.top=py+"px";
  }
  window.squareRailInspection=()=>({active,visible,following,corner_camera:atCorner,playing,case:key,frame_index:frameIndex,
    origin:trial()?.origin,destination:trial()?.destination,x_m:currentX(),time_s:time(sample),speed_m_s:value(sample,"v_m_s"),
    command_m_s:value(sample,"command_m_s"),reason:value(sample,"reason"),seq:value(sample,"seq"),
    y_m:carPose()[1],yaw_rad:carPose()[2],s_m:value(sample,"s_m"),source_sha256:sources.get(key)?.source.source_sha256,
    site_sha256:sources.get(key)?.source.site_sha256,run_id:sources.get(key)?.source.run_id,mesh:layers.inspection()});
  choices();
  return {get active(){return active;},get following(){return active&&following;},get carPose(){return carPose();},
    get corner(){return atCorner?curve.spec.segments.find(s=>s.kind==="arc"):null;},northBerth:stations.north?.xy_m,
    focusHeight:height,open,close,showBend,
    releaseCamera:()=>{following=false;atCorner=false;},positionPin,sync:fleetActive=>setVisible(active||!!fleetActive),
    drawPlan:(ctx,project,scale)=>{if(visible)layers.drawPlan(ctx,project,scale);}};
}
