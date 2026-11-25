"use strict";
(async function factoryMap(){
  const $=id=>document.getElementById(id), meta=JSON.parse($("catalogue").textContent), spec=meta.spec;
  const roleSelect=$("vehicle"),stationSelect=$("station"), panel=$("viewport"), pins=$("pins");
  const T=window.THREE, roleNames=Object.keys(spec.roles),jobNames=Object.keys(spec.stations);
  const roles=spec.roles,jobs=spec.stations,points=spec.nodes, midZ=new T.Vector3(0,0,1);
  const [west,east,south,north]=spec.bounds;
  const h=location.hash.slice(1);
  let actor=roleNames.includes(h)?h:"forklift",job=roles[actor].default;
  let mode="orbit", scope="site", play=false, frame=0, journal=null, binds={}, render3=null, labels=[], poses={}, changed=true;
  let zoom=1, yaw=-1.19, elevation=.84, distance=47, target=new T.Vector3((west+east)/2,(south+north)/2,0);
  let liftJournal=null,liftBinds={},fleetBinds={},arrivals={},activeRecord=null,activeTrace=meta.trace;
  let selectedFamily=null, freshShutter=true, observedLine=null;
  let cellRuns={},cellOptics={},cellKind=null,toolingProps=null;
  const stationLayouts={};
  const cellInfo={
    arm:{name:"Transfer arm",center:[39.60,4.99,1.30],focus:2.65,subject:["part","body"],values:["Part elevation","Lift clearance"],scope:"A loose 180 g billet moves between two tooling nests. QNX authorizes traverse and jaw release."},
    lift:{name:"Vehicle lift",center:[27.12,-2.52,.55],focus:5.3,subject:["rover","base"],values:["Requested shelf","Cargo deck"],scope:"The loaded carrier boards a powered platform. QNX checks settling and tire support. The case stays locked during height alignment."},
    battery:{name:"Battery exchange",center:[30.65,-3.0,.09],focus:2.5,subject:["station","replacement"],values:["Outgoing travel","Replacement travel"],scope:"Two physical 6 kg cassettes share a guided station fixture. Pack ID and power status are commissioning inputs."}
  };
  const heightJob=id=>id==="receiving"||id==="lift-station";
  const jobCell={"lift-station":"lift","battery-exchange":"battery"};
  function showStationLayouts(){
    const overview=scope==="site"||scope==="outbound";
    for(const [kind,group] of Object.entries(stationLayouts))group.visible=overview&&kind!==cellKind;
    if(toolingProps)toolingProps.visible=!overview&&cellKind!=="arm";
    $("layoutNote").hidden=!overview;
  }
  function cellGeometry(kind){
    for(const [key,assets] of Object.entries(cellOptics)){
      if(assets.fixtures)assets.fixtures.visible=key===kind;
      for(const links of Object.values(assets.binds))for(const g of links)g.visible=key===kind;
    }
    if(toolingProps)toolingProps.visible=kind!=="arm";
  }
  function openCell(kind,index=0){
    const records=cellRuns[kind];if(!records)return;
    playing(false);cellKind=kind;selectedFamily=null;activeRecord=records[index];
    journal=activeRecord.poses;activeTrace=activeRecord.trace;freshShutter=true;
    for(const bank of [liftBinds,fleetBinds])for(const links of Object.values(bank))for(const g of links)g.visible=false;
    cellGeometry(kind);binds=cellOptics[kind]?.binds||{};
    if(observedLine)observedLine.visible=false;
    $("attempt").replaceChildren(...records.map((r,i)=>new Option(r.title,i)));
    $("attempt").value=index;$("attempt").hidden=records.length<2;
    $("clock").max=journal.frames.length-1;$("backLift").hidden=false;
    $("recordTitle").textContent=cellInfo[kind].name+" · "+activeRecord.title;
    $("legendRecord").textContent="Recorded Gazebo poses · "+cellInfo[kind].name;
    $("play").textContent="Play station";$("cellEvidence").hidden=false;
    $("cellEvidence").textContent=cellInfo[kind].scope+" QNX "+activeRecord.guest+" · "+activeRecord.commands+" decisions · intake PID "+activeRecord.processes[0]+" / decision PID "+activeRecord.processes[1]+".";
    $("source").textContent=journal.run_id+" · "+activeRecord.source+" · ELF SHA-256 "+activeRecord.elf+" · world SHA-256 "+activeRecord.world;
    applyFrame(0);setScope("cell");
  }
  function currentBase(){
    if(selectedFamily==="service")return poses.balance_scout[journal.link_order.balance_scout.indexOf("body")];
    return poses.transfer[journal.link_order.indexOf("base")];
  }
  function observedPositions(){
    const m=selectedFamily==="service"?"balance_scout":selectedFamily?"transfer":"rover";
    const order=Array.isArray(journal.link_order)?journal.link_order:journal.link_order[m];
    const id=order.indexOf(m==="balance_scout"?"body":"base");
    return journal.frames.map(f=>f.poses[m][id]);
  }
  function buildTrail(){
    if(observedLine){world.remove(observedLine);observedLine.geometry.dispose();observedLine.material.dispose();}
    const pts=observedPositions().map(p=>new T.Vector3(p[0],p[1],.105));
    observedLine=new T.Line(new T.BufferGeometry().setFromPoints(pts),new T.LineBasicMaterial({color:0x8bbcc2,depthTest:false,toneMapped:false}));
    observedLine.renderOrder=5;world.add(observedLine);observedLine.geometry.setDrawRange(0,frame+1);
  }
  function switchRecord(family,attempt){
    cellKind=null;cellGeometry(null);$("cellEvidence").hidden=true;
    playing(false);freshShutter=true;activeRecord=null;selectedFamily=family;
    if(family){
      activeRecord=arrivals[family][attempt];journal=activeRecord.poses;activeTrace=activeRecord.trace;
      binds=family==="service"?(liftBinds.balance_scout?{balance_scout:liftBinds.balance_scout}:{}):fleetBinds;
    }else{journal=liftJournal;activeTrace=meta.trace;binds=liftBinds;}
    for(const [name,links] of Object.entries(liftBinds))for(const link of links)
      link.visible=!family||(family==="service"&&name==="balance_scout");
    for(const links of Object.values(fleetBinds))for(const link of links)link.visible=Boolean(family&&family!=="service");
    $("attempt").replaceChildren();$("attempt").hidden=!family||arrivals[family].length<2;
    if(family)arrivals[family].forEach((r,i)=>$("attempt").add(new Option("Attempt "+(i+1)+(r.arrived?" · arrived":" · stopped short"),i)));
    if(family)$("attempt").value=attempt;
    $("clock").max=journal.frames.length-1;$("backLift").hidden=!family;
    $("play").textContent=family?"Play arrival":"Play workcell";
    $("legendRecord").textContent=family==="service"?"Recorded Scout · E service opening":family?"Recorded carriers · D to E":"Recorded machines in D";
    $("recordTitle").textContent=family==="service"?"Scout · machine-service approach · "+(activeRecord.arrived?"arrived":"incomplete"):family?"Endurance · "+(family==="outfeed"?"belt approach":"shipping approach")+" · "+(activeRecord.arrived?"arrived":"stopped short"):"Packing D · recorded pallet lift";
    $("source").textContent=journal.run_id+" · "+(activeRecord?activeRecord.sha256:meta.poses_sha256).slice(0,16);
    buildTrail();applyFrame(family?0:journal.frames.findIndex(f=>f.tick===meta.tick));
    setScope(family?"arrival":"workcell");
  }
  $("backLift").onclick=()=>switchRecord(null,0);
  $("arrival").onclick=()=>{const family=jobs[job].record;
    if(jobCell[job])openCell(jobCell[job]);
    else if(family&&((actor==="endurance"&&family!=="service")||(actor==="scout"&&family==="service")))switchRecord(family,arrivals[family].length-1);
    else if(job==="receiving"&&level!=="custom")openShelf();
    else if(jobs[job].evidence)location.href=jobs[job].evidence;};
  $("attempt").onchange=()=>cellKind?openCell(cellKind,Number($("attempt").value)):switchRecord(selectedFamily,Number($("attempt").value));
  const routeGroup=new T.Group(), world=new T.Scene(), orbitCam=new T.PerspectiveCamera(39,1,.035,240);
  orbitCam.up.set(0,0,1);
  const planCanvas=document.createElement("canvas");
  panel.prepend(planCanvas);
  const map2=planCanvas.getContext("2d");
  const bytes=id=>Uint8Array.from(atob($(id).textContent.trim()),c=>c.charCodeAt(0));
  const buffer=s=>Uint8Array.from(atob(s), c=>c.charCodeAt(0)).buffer;
  async function unpack(id){
    return JSON.parse(await new Response(new Blob([bytes(id)]).stream().pipeThrough(new DecompressionStream("gzip"))).text());
  }
  const storeKey="loadwise.dispatch/1/"+meta.run+"/"+spec.layout_sha256+"/"+meta.dispatch_sha256;
  let sheet={},directions={},levels={},routing="main",level="low",height=.259;
  function permitted(vehicle,id){
    const r=roles[vehicle],s=jobs[id];
    if(!r||!s||!r.station_types.includes(s.kind))return false;
    return id!=="maintenance" || spec.widths[vehicle]+.06<=spec.extension.clear_service_width_m;
  }
  try{
    const saved=JSON.parse(sessionStorage.getItem(storeKey)||"{}");
    for(const a of roleNames){
      const row=saved[a];
      if(row&&permitted(a,row.destination)&&!Object.values(sheet).includes(row.destination)&&spec.routes[a][row.destination][row.routing]){
        sheet[a]=row.destination;directions[a]=row.routing;
        if(heightJob(row.destination))levels[a]={level:row.shelf_level,height:row.height_m};
      }
    }
  }catch{}
  function route(vehicle,id,via=(vehicle===actor?routing:directions[vehicle])||"main"){
    const options=spec.routes[vehicle][id];return options[via]||options.main;
  }
  function exportData(){
    return {schema:"loadwise-dispatch-sheet/1",status:"planned",frame:"factory metres, +X east, +Y north",
      layout_sha256:spec.layout_sha256,dispatch_sha256:meta.dispatch_sha256,workcell_run:meta.run,
      assignments:Object.entries(sheet).map(([machine,destination])=>({machine,destination,routing:directions[machine],...route(machine,destination,directions[machine]),...(heightJob(destination)?{shelf_level:levels[machine].level,height_m:levels[machine].height}:{})})),
      recorded_arrivals:Object.fromEntries(Object.entries(arrivals).map(([name,samples])=>[name,samples.map(r=>({run_id:r.poses.run_id,
        reached_gate:r.arrived,elapsed_s:r.poses.frames.at(-1).time_s,source:r.source,poses_sha256:r.sha256,native_sha256:r.native_sha256}))])),
      scope:"Aisle-centre distances from designated departure gates. Dynamic traffic, swept turning clearance and docking require separate simulation."};
  }
  function save(){try{sessionStorage.setItem(storeKey,JSON.stringify(Object.fromEntries(exportData().assignments.map(r=>[r.machine,r]))));}catch{}}
  function sheetRows(){
    $("sheet").replaceChildren();
    for(const a of roleNames){
      const li=document.createElement("li"),name=document.createElement("span"),small=document.createElement("small");
      name.textContent=roles[a].name;small.textContent=sheet[a]?jobs[sheet[a]].name+" · "+(directions[a]==="south"?"South aisle":"Main aisle")+(heightJob(sheet[a])?" · "+Math.round(levels[a].height*1000)+" mm":""):"Unassigned";name.append(small);li.append(name);
      if(sheet[a]){
        const x=document.createElement("button");x.className="rowRemove";x.textContent="Clear";
        x.setAttribute("aria-label","Clear assignment for "+roles[a].name);
        x.onclick=()=>{delete sheet[a];save();update();};li.append(x);
      }$("sheet").append(li);
    }$("download").disabled=!Object.keys(sheet).length;
  }
  for(const a of roleNames){
    roleSelect.add(new Option(roles[a].name,a));
    const b=document.createElement("button"),img=document.createElement("img");
    b.dataset.machine=a;b.setAttribute("aria-label","Select "+roles[a].name);img.alt="";
    img.src="data:image/jpeg;base64,"+meta.portraits[a];b.append(img,{"forklift":"Forklift","endurance":"Carrier","scout":"Scout"}[a]);
    b.onclick=()=>pickMachine(a);$("roster").append(b);
  }
  for(const s of jobNames)stationSelect.add(new Option(jobs[s].name,s));
  function pickMachine(a){if(activeRecord&&a!==(selectedFamily==="service"?"scout":"endurance"))switchRecord(null,0);
    actor=a;job=sheet[a]||roles[a].default;routing=directions[a]||"main";level=levels[a]?.level||"low";height=levels[a]?.height??spec.shelves.low.height_m;update();}
  function pickJob(s){
    job=s;routing=sheet[actor]===job?directions[actor]:"main";
    if(heightJob(s)){
      const saved=sheet[actor]===s?levels[actor]:null;
      level=saved?.level||(s==="lift-station"?"lift":"low");height=saved?.height??(s==="lift-station"?.950:spec.shelves.low.height_m);
    }
    update();
  }
  $("routing").onchange=()=>{routing=$("routing").value;update();};
  $("shelfLevel").onchange=()=>{level=$("shelfLevel").value;if(level!=="custom")height=level==="lift"?.950:spec.shelves[level].height_m;update();};
  $("customHeight").oninput=()=>{height=$("customHeight").valueAsNumber/1000;update();};
  roleSelect.onchange=()=>pickMachine(roleSelect.value);stationSelect.onchange=()=>pickJob(stationSelect.value);
  function showLines(){
    for(const child of [...routeGroup.children]){routeGroup.remove(child);child.geometry.dispose();child.material.dispose();}
    const shown=Object.entries({...sheet,[actor]:job}).filter(([a,s])=>permitted(a,s));
    for(const [a,s] of shown){
      const data=route(a,s),active=a===actor;
      const z=.11+.018*roleNames.indexOf(a);
      const pts=data.xy_m.map(([x,y])=>new T.Vector3(x,y,z));
      if(pts.length>1){
        const material=new T.LineDashedMaterial({color:active?0xffbd64:0x96d2c8,dashSize:.32,gapSize:.12,depthTest:false,toneMapped:false});
        const line=new T.Line(new T.BufferGeometry().setFromPoints(pts),material);
        line.computeLineDistances();line.renderOrder=4;routeGroup.add(line);
      }
      const ring=new T.Mesh(new T.RingGeometry(.17,.215,36),new T.MeshBasicMaterial({color:active?0xffb460:0x87cec1,depthTest:false,side:T.DoubleSide,toneMapped:false}));
      ring.position.copy(pts.at(-1));ring.renderOrder=5;routeGroup.add(ring);
    }
  }
  function update(){
    roleSelect.value=actor;stationSelect.value=job;
    for(const b of $("roster").children)b.setAttribute("aria-pressed",String(b.dataset.machine===actor));
    const routes=spec.routes[actor][job];
    if(!routes[routing])routing="main";
    $("routing").replaceChildren(...Object.keys(routes).map(key=>new Option((key==="south"?"South aisle":"Main aisle")+" · "+routes[key].metres.toFixed(1)+" m",key)));
    $("routing").value=routing;$("routing").disabled=!routes.south;
    $("heightField").hidden=!heightJob(job);
    const vehicleLift=job==="lift-station";
    for(const option of $("shelfLevel").options)option.hidden=option.value!=="custom"&&(vehicleLift?option.value!=="lift":option.value==="lift");
    $("shelfLevel").value=level;
    $("customHeight").hidden=level!=="custom";if(document.activeElement!==$("customHeight"))$("customHeight").value=Number.isFinite(height)?Math.round(height*1000):"";
    const heightOK=!heightJob(job)||(Number.isFinite(height)&&height>=(vehicleLift?.315:.001)&&height<=(vehicleLift?1.015:4)&&Number.isInteger(Math.round(height*1e6)/1000));
    $("useLift").hidden=!(job==="receiving"&&level==="custom"&&height>=.315&&height<=1.015);
    $("role").textContent=roles[actor].role;
    const valid=permitted(actor,job),reserved=Object.entries(sheet).find(([a,s])=>a!==actor&&s===job);
    const r=valid?route(actor,job):null;
    let note;
    if(!valid)note=roles[actor].name+" cannot perform this "+jobs[job].kind+" job. Choose "+roles[actor].station_types.join(", ")+" work.";
    else if(reserved)note="Reserved for "+roles[reserved[0]].name+". Clear that assignment to release it.";
    else note=(r.metres<.001?"At the designated work gate":r.metres.toFixed(1)+" m from the departure gate")+" · "+(job==="maintenance"?spec.extension.clear_service_width_m.toFixed(2)+" m clear / "+spec.widths[actor].toFixed(2)+" m machine":"planned aisle route");
    if(job==="receiving"&&valid){
      if(!heightOK)note="Enter a requested shelf height from 1 to 4,000 mm.";
      else if(level==="custom")note="Custom shelf · "+Math.round(height*1000)+" mm. A new fixture and physical run are required.";
      else note="Level "+(level==="low"?"1":"2")+" · shelf top "+Math.round(height*1000)+" mm. Recorded 30 kg handoff completed in "+spec.shelves[level].completed_s.toFixed(2)+" s.";
    }
    if(routing==="south")note+=" · South aisle layout study.";
    if(vehicleLift&&valid)note=!heightOK?"Outside lift travel. Select a shelf from 315 to 1,015 mm.":level==="lift"?"950 mm shelf · recorded whole-vehicle alignment with a locked 30 kg load.":"Requested shelf "+Math.round(height*1000)+" mm · planning only. A fresh physical run is required.";
    $("decision").textContent=note;
    const family=jobs[job].record,launch=Boolean(family)&&((actor==="endurance"&&family!=="service")||(actor==="scout"&&family==="service"));
    $("arrival").hidden=!(valid&&routing==="main"&&(launch||jobs[job].evidence||cellRuns[jobCell[job]])&&!(heightJob(job)&&level==="custom"));
    $("arrival").textContent=jobCell[job]?"Inspect "+cellInfo[jobCell[job]].name.toLowerCase()+" trial ↗":job==="receiving"?"Inspect level "+(level==="low"?"1":"2")+" handoff ↗":launch?(family==="service"?"Replay final 2.20 m approach ↗":"Replay recorded arrival ↗"):"Inspect source workcell ↗";
    const same=sheet[actor]===job&&directions[actor]===routing&&(!heightJob(job)||(levels[actor]?.level===level&&levels[actor]?.height===height));
    $("assign").disabled=!valid||!heightOK||Boolean(reserved)||same;
    $("assign").textContent=same?"Assigned":sheet[actor]?"Replace assignment":"Assign to machine";
    for(const opt of stationSelect.options)opt.textContent=jobs[opt.value].name+(permitted(actor,opt.value)?"":" · incompatible");
    sheetRows();showLines();refreshLabels();changed=true;
  }
  $("assign").onclick=()=>{if(!$("assign").disabled){sheet[actor]=job;directions[actor]=routing;if(heightJob(job))levels[actor]={level,height};else delete levels[actor];save();update();}};
  $("useLift").onclick=()=>{const requested=height;pickJob("lift-station");level=requested===.950?"lift":"custom";height=requested;update();};
  $("download").onclick=()=>{
    const u=URL.createObjectURL(new Blob([JSON.stringify(exportData(),null,2)+"\n"],{type:"application/json"}));
    const a=document.createElement("a");a.href=u;a.download="LoadWise-dispatch-sheet.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);
  };
  function openShelf(){
    const rec=spec.shelves[level];if(!rec)return;
    $("shelfTitle").textContent="Receiving A · "+Math.round(rec.height_m*1000)+" mm shelf";
    $("shelfRun").textContent=rec.run+" · 30 kg case · recorded simulation";
    const control=$("shelfClock");
    control.min=0;control.max=rec.samples.length-1;control.value=rec.samples.findIndex(r=>r[0]>=rec.completed_s);
    function paint(){
      const [t,p,z,shelf,reason,contact,retained]=rec.samples[Number(control.value)];
      const c=$("shelfDrawing").getContext("2d"),fx=x=>100+420*x,fy=y=>239-y*210;
      c.fillStyle="#24382f";c.fillRect(0,0,640,270);c.fillStyle="#718076";c.fillRect(25,239,590,3);
      c.fillStyle="#b8c6b8";c.fillRect(fx(.44),fy(shelf),225,10);
      c.fillStyle="#dca25a";c.fillRect(fx(p)-50,fy(z+rec.case_height_m/2),100,rec.case_height_m*210);
      c.fillStyle="#f0ecde";c.font="15px Segoe UI";c.fillText("Shelf top "+Math.round(shelf*1000)+" mm",fx(.44),fy(shelf)+32);
      c.fillText("Recorded side elevation",16,24);
      $("shelfReadout").textContent=t.toFixed(2)+" s · "+reason.replaceAll("_"," ").toLowerCase()+" · "+(retained?"Case retained on shelf":contact?"Receiver contact":"Awaiting receiver contact");
    }
    control.oninput=paint;paint();$("shelfInspect").showModal();
  }
  $("closeShelf").onclick=()=>$("shelfInspect").close();
  function setScope(s){
    scope=s;zoom=1;
    showStationLayouts();
    if(s==="site"){target.set((west+east)/2,(south+north)/2,0);yaw=-1.42;elevation=.99;distance=1;}
    else if(s==="outbound"){target.set(33.3,1.9,.3);yaw=-1.35;elevation=.95;distance=23;}
    else if(s==="cell"){const c=cellInfo[cellKind];target.fromArray(c.center);yaw=cellKind==="lift"?-2.02:-1.13;elevation=cellKind==="battery"?.57:.46;distance=c.focus;}
    else if(s==="arrival"&&selectedFamily==="service"){target.set(35.7,-1,.36);yaw=-.96;elevation=.92;distance=4.95;}
    else if(s==="arrival"){const end=points[selectedFamily==="outfeed"?"e-belt-lane":"e-ship-lane"][0];
      target.set((23.35+end)/2,1.5,.3);yaw=-1.38;elevation=.78;distance=Math.max(9,(end-23.35)*1.62);}
    else if(s==="workcell"){target.set(15.88,-.94,.45);yaw=-.29;elevation=.57;distance=5.8;}
    else{
      const p=basePosition(s);
      target.set(p[0],p[1],p[2]+(s==="forklift"?.39:.24));
      yaw=s==="scout"?-1.02:-.79;elevation=.42;distance=s==="scout"?2.30:3.55;
    }
    refreshLabels();changed=true;
  }
  function basePosition(a){
    if(!journal)return [15.6,-.8,.2];
    if(activeRecord)return currentBase();
    const record=roles[a];return poses[record.model][journal.link_order[record.model].indexOf(record.base)];
  }
  function modeTo(m){
    mode=m==="orbit"&&render3?"orbit":"plan";
    $("orbit").setAttribute("aria-pressed",String(mode==="orbit"));$("plan").setAttribute("aria-pressed",String(mode==="plan"));
    if(render3)render3.domElement.hidden=mode!=="orbit";
    planCanvas.hidden=mode!=="plan";changed=true;
  }
  $("whole").onclick=()=>setScope("site");$("workcell").onclick=()=>{if(activeRecord)switchRecord(null,0);else setScope("workcell");};
  $("inspect").onclick=()=>{if(activeRecord)switchRecord(null,0);setScope(actor);};$("orbit").onclick=()=>modeTo("orbit");$("plan").onclick=()=>modeTo("plan");
  function scaleZoom(f){zoom=T.MathUtils.clamp(zoom*f,.35,12);changed=true;}
  $("closer").onclick=()=>scaleZoom(1.28);$("farther").onclick=()=>scaleZoom(1/1.28);
  const fingers=new Map();let pinch=0;
  function separation(){const [a,b]=[...fingers.values()];return Math.hypot(a[0]-b[0],a[1]-b[1]);}
  function pan(dx,dy){
    if(mode==="plan"){const s=planScale();target.x-=dx/s;target.y+=dy/s;}
    else{const step=orbitCam.position.distanceTo(target)*.00125;
      target.x+=step*(Math.sin(yaw)*dx+Math.cos(yaw)*dy);
      target.y+=step*(-Math.cos(yaw)*dx+Math.sin(yaw)*dy);}
  }
  panel.addEventListener("pointerdown",e=>{if(e.target.closest("button"))return;panel.setPointerCapture(e.pointerId);
    fingers.set(e.pointerId,[e.clientX,e.clientY]);if(fingers.size===2)pinch=separation();});
  panel.addEventListener("pointermove",e=>{
    const last=fingers.get(e.pointerId);if(!last)return;
    const dx=e.clientX-last[0],dy=e.clientY-last[1];fingers.set(e.pointerId,[e.clientX,e.clientY]);
    if(fingers.size===2){const d=separation();if(pinch>1&&d>1)scaleZoom(d/pinch);pinch=d;}
    else if(mode==="plan"||e.shiftKey||e.buttons===2)pan(dx,dy);
    else{yaw-=dx*.006;elevation=T.MathUtils.clamp(elevation+dy*.004,.10,1.52);}
    changed=true;
  });
  for(const ev of ["pointerup","pointercancel","lostpointercapture"])panel.addEventListener(ev,e=>fingers.delete(e.pointerId));
  panel.addEventListener("contextmenu",e=>e.preventDefault());
  panel.addEventListener("wheel",e=>{e.preventDefault();scaleZoom(Math.exp(-T.MathUtils.clamp(e.deltaY,-180,180)*.0015));},{passive:false});
  panel.addEventListener("keydown",e=>{
    if(e.target!==panel)return;
    if(e.key==="+"||e.key==="=")scaleZoom(1.16);else if(e.key==="-")scaleZoom(1/1.16);
    else if(e.key.toLowerCase()==="h")setScope("site");
    else if(["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key)){
      if(mode==="plan")pan(e.key==="ArrowLeft"?18:e.key==="ArrowRight"?-18:0,e.key==="ArrowUp"?18:e.key==="ArrowDown"?-18:0);
      else if(e.key==="ArrowLeft"||e.key==="ArrowRight")yaw+=e.key==="ArrowLeft"?.12:-.12;
      else elevation=T.MathUtils.clamp(elevation+(e.key==="ArrowUp"?.09:-.09),.10,1.52);
      changed=true;
    }else return;e.preventDefault();
  });
  function refreshLabels(){
    labels=[];pins.replaceChildren();
    function pin(key,title,coord,action,tint){
      const b=document.createElement("button");b.className="pin";b.textContent=title;b.setAttribute("aria-label",title);
      b.setAttribute("aria-pressed",String(tint));b.onclick=action;
      pins.append(b);labels.push({b,coord});
    }
    if(scope==="site"){
      const byZone=[["A · Shelf","receiving"],["B · Infeed","conveyor"],["D · Workcell","pickup"]];
      for(const [name,s] of byZone){pin(s,name,()=>jobs[s].pin,()=>pickJob(s),s===job);}
      pin("outbound","E · Outbound",()=>[33.2,4.1,2],()=>setScope("outbound"),scope==="outbound");
      pin("service","C · Machine service",()=>[-3.52,-1.23,1.8],()=>{location.href="index.html#control-room";},false);
    }else if(scope==="arrival"){
      pin("active",selectedFamily==="service"?roles.scout.name:roles.endurance.name,()=>{const p=currentBase();return [p[0],p[1],p[2]+(selectedFamily==="service"?1.20:.64)];},()=>setScope("arrival"),true);
    }else if(scope==="outbound"){
      for(const kind of Object.keys(cellRuns)){
        const cell=cellInfo[kind];pin(kind,cell.name,()=>cell.center,()=>{
          const destination=kind==="lift"?"lift-station":kind==="battery"?"battery-exchange":null;
          if(destination&&permitted(actor,destination))pickJob(destination);openCell(kind);
        },false);
      }
      for(const id of jobNames.filter(k=>jobs[k].name.startsWith("Outbound")&&permitted(actor,k))){
        if(jobCell[id])continue;
        const title=jobs[id].name.split(" · ")[1],p=points[jobs[id].from];
        pin(id,title,()=>[...p,.62],()=>pickJob(id),id===job);
      }
    }else if(scope!=="cell"){
      for(const a of roleNames)if(scope==="workcell"||a===scope)
        pin(a,roles[a].name,()=>{const p=basePosition(a);return [p[0],p[1],p[2]+(a==="forklift"?1.52:a==="scout"?1.36:.58)];},()=>{pickMachine(a);setScope(a);},a===actor);
    }
  }
  function applyFrame(i){
    frame=Math.min(journal.frames.length-1,Math.max(0,i));const f=journal.frames[frame];poses=f.poses;
    if(observedLine)observedLine.geometry.setDrawRange(0,frame+1);
    for(const [model,links] of Object.entries(binds))links.forEach((g,j)=>{
      const p=poses[model][j];g.position.fromArray(p);g.quaternion.fromArray(p,3);
    });
    $("time").textContent=f.time_s.toFixed(2)+" s";$("clock").value=frame;changed=true;
  }
  $("clock").oninput=()=>{freshShutter=false;playing(false);applyFrame(+$("clock").value);};
  let startClock=0,baseTime=0;
  function playing(value){
    play=value;$("play").textContent=play?"Pause":cellKind?"Play station":activeRecord?"Play arrival":"Play workcell";
    if(value){if(freshShutter||frame===journal.frames.length-1)applyFrame(0);freshShutter=false;
      if(scope==="site")setScope(cellKind?"cell":activeRecord?"arrival":"workcell");
      startClock=performance.now();baseTime=journal.frames[frame].time_s;}
  }
  $("play").onclick=()=>playing(!play);
  function placeCamera(w,h){
    const dir=new T.Vector3(Math.cos(elevation)*Math.cos(yaw),Math.cos(elevation)*Math.sin(yaw),Math.sin(elevation));
    const right=midZ.clone().cross(dir).normalize(),up=dir.clone().cross(right);
    const tan=Math.tan(T.MathUtils.degToRad(orbitCam.fov/2));
    let d=distance;
    if(scope==="site"){
      d=0;const centre=new T.Vector3((west+east)/2,(south+north)/2,0);
      for(const x of [west,east])for(const y of [south,north])for(const z of [0,4.45]){
        const v=new T.Vector3(x,y,z).sub(centre);
        d=Math.max(d,v.dot(dir)+Math.max(Math.abs(v.dot(right))/(tan*w/h*.92),Math.abs(v.dot(up))/(tan*.86)));
      }
    }
    orbitCam.aspect=w/h;orbitCam.position.copy(target).addScaledVector(dir,d/zoom);orbitCam.lookAt(target);
    orbitCam.updateProjectionMatrix();orbitCam.updateMatrixWorld();
  }
  function planScale(){
    const w=panel.clientWidth,h=panel.clientHeight;
    if(scope==="cell")return zoom*Math.min(w/cellInfo[cellKind].focus,h/(cellInfo[cellKind].focus*.70));
    if(scope==="arrival"&&selectedFamily==="service")return zoom*Math.min(w/4.5,h/4.5);
    if(scope==="outbound"||scope==="arrival")return zoom*Math.min(w/(scope==="outbound"?20:Math.max(9,(selectedFamily==="outfeed"?5.85:16.25)*1.25)),h/16);
    return zoom*(scope==="site"?Math.min(w/(east-west+3),h/(north-south+3)):Math.min(w/(scope==="workcell"?5:3),h/(scope==="workcell"?4:2)));
  }
  function project2(x,y){const s=planScale();return [panel.clientWidth/2+(x-target.x)*s,panel.clientHeight/2-(y-target.y)*s];}
  function drawPlan(w,h){
    const ctx=map2,s=planScale();ctx.clearRect(0,0,w,h);ctx.fillStyle="#23312c";ctx.fillRect(0,0,w,h);
    function rect(x,y,dx,dy,color){const [X,Y]=project2(x,y+dy);ctx.fillStyle=color;ctx.fillRect(X,Y,s*dx,s*dy);}
    function line(a,b,color,size){const p=project2(...a),q=project2(...b);ctx.beginPath();ctx.moveTo(...p);ctx.lineTo(...q);ctx.strokeStyle=color;ctx.lineWidth=size;ctx.stroke();}
    rect(west,south,east-west,north-south,"#646e65");rect(spec.extension.bounds[0],south,spec.extension.length_m,north-south,"#5a6862");
    for(let x=Math.ceil(west);x<east;x++)line([x,south],[x,north],"#728076",.5);
    for(let y=Math.ceil(south);y<north;y++)line([west,y],[east,y],"#728076",.5);
    for(const [x,y,w,d] of spec.footprints)rect(x,y,w,d,"#334642");
    for(const [x,y] of spec.extension.racks){rect(x-2.3,y-.68,4.6,1.36,"#414e45");for(let i=0;i<3;i++)rect(x-2.12+i*1.45,y-.52,1.26,1.04,"#a98860");}
    const e=spec.extension;rect(e.belt_xy_m[0]-2.25,e.belt_xy_m[1]-.44,4.5,.88,"#9fa8a0");
    if(scope==="site"||scope==="outbound"||scope==="cell"){
      const d=cellRuns.lift?.[0].plan;
      if(d){
        const [px,py]=d.platform_center_xy_m,[w,h]=d.platform_size_m;
        rect(px-w/2,py-h/2,w,h,"#c59c60");
        rect(d.ramp_top_xz_m[0][0],py-h/2,px-w/2-d.ramp_top_xz_m[0][0],h,"#848f86");
      }
      const b=cellRuns.battery?.[0].plan;
      if(b)rect(b.origin_xyz_m[0]-.70,b.origin_xyz_m[1]-b.stroke_m-.15,1.55,.37,"#77918b");
      const a=cellRuns.arm?.[0].plan;if(a)rect(a.bench_xy_m[0]-.8,a.bench_xy_m[1]-.41,1.6,.82,"#839087");
    }
    for(const t of [-1,1])rect(e.service_xy_m[0]+t*(e.service_gap_m/2+.41)-.41,e.service_xy_m[1]-.85,.82,1.70,"#89a293");
    for(let i=0;i<2;i++)rect(e.dock_xy_m[0]+i*1.34-.57,e.dock_xy_m[1]-.45,1.14,.90,"#b39773");
    for(const [a,b] of spec.edges)line(points[a],points[b],"#9ca797",1);
    for(const path of Object.values(spec.south_via))for(let i=1;i<path.length;i++)line(points[path[i-1]],points[path[i]],"#829387",.7);
    ctx.setLineDash([6,3]);
    for(const [a,j] of Object.entries({...sheet,[actor]:job})){
      if(!permitted(a,j))continue;const path=route(a,j).xy_m;
      for(let i=1;i<path.length;i++)line(path[i-1],path[i],a===actor?"#ffc781":"#adf1dc",2.5);
      const [x,y]=project2(...path.at(-1));ctx.strokeStyle="#ffcb83";ctx.lineWidth=2;ctx.beginPath();ctx.arc(x,y,5,0,2*Math.PI);ctx.stroke();
    }ctx.setLineDash([]);
    if(cellKind){
      const [model,link]=cellInfo[cellKind].subject,index=journal.link_order[model].indexOf(link);
      for(let i=1;i<=frame;i++)line(journal.frames[i-1].poses[model][index],journal.frames[i].poses[model][index],"#a6d8ce",2);
      for(const [m,links] of Object.entries(poses))for(const p of links){
        const [x,y]=project2(p[0],p[1]);ctx.fillStyle=m===model?"#ffbe72":"#d2d8bd";ctx.beginPath();ctx.arc(x,y,m===model?5:3,0,2*Math.PI);ctx.fill();
      }
    }else if(journal){
      const pos=observedPositions();for(let i=1;i<=frame;i++)line(pos[i-1],pos[i],"#9fdbda",2);
      for(const a of (activeRecord?[selectedFamily==="service"?"scout":"endurance"]:roleNames)){
        const p=basePosition(a),[x,y]=project2(...p);ctx.beginPath();ctx.arc(x,y,Math.max(2.8,Math.min(s*.21,10)),0,Math.PI*2);
        ctx.fillStyle=a===actor?"#ffbb69":"#e9efdc";ctx.fill();ctx.strokeStyle="#244138";ctx.stroke();
      }
    }
  }
  function drawChart(){
    if(!journal)return;
    const plot=$("speedPlot"),c=plot.getContext("2d"),w=plot.clientWidth,h=plot.clientHeight;
    if(plot.width!==w*2||plot.height!==h*2){plot.width=w*2;plot.height=h*2;}
    c.setTransform(2,0,0,2,0,0);c.clearRect(0,0,w,h);
    const channels=cellKind?[0,1]:[1,2];
    const top=Math.max(.08,...activeTrace.map(p=>Math.max(...channels.map(i=>Math.abs(p[i])))));
    const times=journal.frames,last=times.at(-1).time_s,fx=t=>2+(w-4)*t/last,fy=y=>h-3-(h-7)*Math.min(1,Math.abs(y)/top);
    channels.forEach((which,n)=>{const color=n?"#a8dad1":"#e6b472";
      c.beginPath();c.strokeStyle=color;c.lineWidth=1.5;
      activeTrace.forEach((p,i)=>{const x=fx(times[i].time_s),y=fy(p[which]);if(i)c.lineTo(x,y);else c.moveTo(x,y);});c.stroke();});
    c.fillStyle="#edf2e3";c.fillRect(fx(times[frame].time_s),1,1,h-2);
    if(cellKind){
      const rec=activeTrace[frame],names=cellInfo[cellKind].values;
      $("motionValue").textContent=names[0]+" "+rec[0].toFixed(3)+" / "+names[1]+" "+rec[1].toFixed(3)+" m";
      $("motionSource").textContent="QNX · "+rec[2]+" · "+rec[3];
      plot.setAttribute("aria-label",names.join(" and ")+" in metres");return;
    }
    if(selectedFamily==="service"){
      const sample=activeTrace[frame];
      $("motionValue").textContent="Reference "+sample[1].toFixed(2)+" / axle travel "+sample[2].toFixed(2)+" m";
      $("motionSource").textContent="QNX wheel torque · L "+sample[3].toFixed(2)+" / R "+sample[4].toFixed(2)+" N·m";
      plot.setAttribute("aria-label","Scout position reference and measured axle travel in metres");
      return;
    }
    plot.setAttribute("aria-label","Effective target speed and measured ground speed in metres per second");
    const [,approved,speed,reason]=activeTrace[frame];
    $("motionValue").textContent="Target "+approved.toFixed(2)+"  /  measured "+speed.toFixed(2)+" m/s";
    $("motionSource").textContent=(reason.startsWith("HOST")?"Host brake":reason==="SETTLE"?"Settling":"QNX command")+" · "+reason.replaceAll("_"," ").toLowerCase();
  }
  function draw(){
    const w=panel.clientWidth,h=panel.clientHeight;if(w<=0||h<=0)return;
    drawChart();
    if(mode==="orbit"&&render3){placeCamera(w,h);render3.render(world,orbitCam);}
    else drawPlan(w,h);
    for(const {b,coord} of labels){
      const q=coord(),p=mode==="plan"?project2(...q):null,v=p?null:new T.Vector3(...q).project(orbitCam);
      const x=p?p[0]:(v.x+1)*w/2,y=p?p[1]:(1-v.y)*h/2;
      b.hidden=(!p&&(v.z>1||v.z<-1))||x<12||x>w-12||y<14||y>h-2;
      b.style.left=x+"px";b.style.top=(y-4)+"px";
    }
  }
  const resize=new ResizeObserver(()=>{
    const w=panel.clientWidth,h=panel.clientHeight,dpr=Math.min(devicePixelRatio||1,2);
    planCanvas.width=Math.round(w*dpr);planCanvas.height=Math.round(h*dpr);map2.setTransform(dpr,0,0,dpr,0,0);
    render3?.setSize(w,h,false);changed=true;
  });resize.observe(panel);
  function loop(now){
    if(play){const t=baseTime+(now-startClock)/1000;let next=frame;
      while(next+1<journal.frames.length&&journal.frames[next+1].time_s<=t)next++;
      if(next!==frame)applyFrame(next);if(next===journal.frames.length-1)playing(false);}
    if(changed){draw();changed=false;}requestAnimationFrame(loop);
  }
  function modelScene(geo){
    const renderer=new T.WebGLRenderer({antialias:true,powerPreference:"high-performance",alpha:false});
    render3=renderer;renderer.setPixelRatio(Math.min(devicePixelRatio||1,1.8));renderer.setSize(panel.clientWidth,panel.clientHeight,false);
    renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.14;
    renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;panel.prepend(renderer.domElement);
    renderer.domElement.addEventListener("webglcontextlost",e=>{e.preventDefault();modeTo("plan");$("orbit").disabled=true;
      $("loading").textContent="Graphics context lost · 2D plan available";$("loading").hidden=false;});
    world.background=new T.Color(0x414e48);
    const decoded=factoryHDRLoader().parse(bytes("hdrData").buffer);
    const env=new T.DataTexture(decoded.data,decoded.width,decoded.height,T.RGBAFormat,decoded.type);
    env.mapping=T.EquirectangularReflectionMapping;env.colorSpace=T.LinearSRGBColorSpace;env.needsUpdate=true;
    const pmrem=new T.PMREMGenerator(renderer);world.environment=pmrem.fromEquirectangular(env).texture;env.dispose();pmrem.dispose();
    world.add(new T.HemisphereLight(0xf9f3de,0x788275,.74));
    const sun=new T.DirectionalLight(0xfff1da,2.35);sun.position.set(1,-12,24);sun.target.position.set(12,1,0);
    sun.castShadow=true;sun.shadow.mapSize.set(3072,3072);Object.assign(sun.shadow.camera,{left:-32,right:32,top:22,bottom:-22,near:.1,far:80});
    sun.shadow.bias=-.00018;sun.shadow.normalBias=.004;world.add(sun,sun.target);
    const loader=new T.TextureLoader(),textures={};
    function tex(id,srgb){if(!id)return null;const key=id+srgb;
      if(!textures[key]){const t=loader.load("data:image/jpeg;base64,"+geo.images[id],()=>{changed=true;});
        t.colorSpace=srgb?T.SRGBColorSpace:T.NoColorSpace;t.wrapS=t.wrapT=T.RepeatWrapping;t.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());textures[key]=t;}
      return textures[key];
    }
    const materials={};
    for(const [name,m] of Object.entries(geo.materials))
      materials[name]=new T.MeshStandardMaterial({color:new T.Color(...m.color),metalness:m.metal,roughness:m.rough,
        emissive:new T.Color(...m.emissive),map:tex(m.albedo,true),normalMap:tex(m.normal,false),
        normalScale:new T.Vector2(.24,.24),side:T.DoubleSide});
    for(const [model,order] of Object.entries(journal.link_order)){
      binds[model]=order.map(name=>{const node=new T.Group();node.name=model+"/"+name;world.add(node);return node;});
    }
    for(const g of geo.meshes){
      const packed=new Uint16Array(buffer(g.p)),xyz=new Float32Array(packed.length);
      for(let n=0;n<xyz.length;n++)xyz[n]=g.origin[n%3]+g.step[n%3]*packed[n];
      const geom=new T.BufferGeometry();geom.setAttribute("position",new T.BufferAttribute(xyz,3));
      geom.setAttribute("normal",new T.BufferAttribute(new Int8Array(buffer(g.n)),3,true));
      geom.setAttribute("uv",new T.Float16BufferAttribute(new Uint16Array(buffer(g.uv)),2));
      geom.setIndex(new T.BufferAttribute(g.vertices>65535?new Uint32Array(buffer(g.i)):new Uint16Array(buffer(g.i)),1));
      const m=new T.Mesh(geom,materials[g.material]);m.castShadow=true;m.receiveShadow=true;
      (g.actor==="architecture"?world:binds[g.actor][journal.link_order[g.actor].indexOf(g.link)]).add(m);
    }
    liftBinds=binds;
    const fleetOrder=arrivals.outfeed[0].poses.link_order;
    if(fleetOrder.join()!==journal.link_order.carrier.join())throw Error("Endurance link order differs between recordings");
    for(const model of Object.keys(arrivals.outfeed[0].poses.vehicles)){
      fleetBinds[model]=binds.carrier.map(original=>{
        const copy=original.clone();copy.visible=false;world.add(copy);return copy;
      });
    }
    const hall=outboundHall(T,world,spec.extension.bounds,spec.extension,materials);
    toolingProps=hall.userData.toolingTableAccessories;world.add(routeGroup);
    for(const [kind,records] of Object.entries(cellRuns)){
      if(kind==="arm"){
        const assets=makeOutboundArm(T,world,records[0]);
        const fixture=new T.Group(),p=records[0].plan;
        const plate=(x,y,z,w,d,h,color)=>{
          const m=new T.Mesh(new T.BoxGeometry(w,d,h),new T.MeshStandardMaterial({color,roughness:.36,metalness:.50}));
          m.position.set(x,y,z);m.castShadow=m.receiveShadow=true;fixture.add(m);
        };
        for(const [x,y] of Object.values(p.nest_xy_m))plate(x,y,p.seat_z_m-.0175,.14,.14,.035,0x485760);
        plate(...p.bench_xy_m,p.base_xyz_m[2]-.022,1.60,.82,.044,0x697d7e);
        for(const x of [-.68,.68])for(const y of [-.30,.30])plate(p.bench_xy_m[0]+x,p.bench_xy_m[1]+y,.986,.057,.057,.16,0x566062);
        world.add(fixture);fixture.visible=false;cellOptics.arm={binds:assets,fixtures:fixture};
      }else cellOptics[kind]=buildOutboundEquipment(T,world,kind,records[0],liftBinds.carrier);
      // The facility overview layers fixtures from separate commissioning records.
      // The replay view shows only the equipment recorded in the active session.
      const layout=new T.Group(),sample=records[0].poses.frames[0];
      const base=cellOptics[kind].fixtures.clone();base.visible=true;layout.add(base);
      for(const [model,links] of Object.entries(cellOptics[kind].binds)){
        if(model==="rover"||model==="part")continue;
        links.forEach((g,i)=>{const copy=g.clone(),p=sample.poses[model][i];
          copy.position.fromArray(p);copy.quaternion.fromArray(p,3);copy.visible=true;layout.add(copy);});
      }
      stationLayouts[kind]=layout;world.add(layout);
    }
  }
  try{
    update();setScope("site");modeTo("plan");requestAnimationFrame(loop);
    $("extent").textContent=(east-west).toFixed(1)+" × "+(north-south).toFixed(1)+" m · "+spec.area_m2.toFixed(0)+" m²";
    $("source").textContent=meta.run+" · "+meta.poses_sha256.slice(0,16);
    [liftJournal,arrivals,cellRuns]=await Promise.all([unpack("poseData"),unpack("arrivalsData"),unpack("cellsData")]);
    journal=liftJournal;
    for(const kind of Object.keys(cellRuns)){
      const button=document.createElement("button");button.id="cell-"+kind;button.textContent=cellInfo[kind].name+" ↗";
      button.onclick=()=>openCell(kind);$("cellList").append(button);
    }
    const idx=journal.frames.findIndex(f=>f.tick===meta.tick);
    if(idx<0||journal.run_id!==meta.run)throw Error("Recording identity changed");
    applyFrame(idx);$("clock").max=journal.frames.length-1;$("clock").value=frame;$("clock").disabled=false;$("play").disabled=false;
    const geo=await unpack("meshData");if(geo.run!==meta.run||geo.poses_sha256!==meta.poses_sha256)throw Error("Mismatched vehicle geometry");
    try{modelScene(geo);buildTrail();applyFrame(idx);modeTo("orbit");$("loading").hidden=true;}
    catch(e){console.warn("3D renderer unavailable",e);$("orbit").disabled=true;modeTo("plan");$("loading").textContent="3D unavailable · 2D floor plan";}
    setScope(roleNames.includes(h)?h:"site");update();changed=true;
    if(Object.hasOwn(cellRuns,h))openCell(h);
    window.floorInspection=()=>({mode,scope,actor,job,frame,record:journal.run_id,selectedFamily,cellKind,tick:journal.frames[frame].tick,
      binds:Object.fromEntries(Object.entries(binds).map(([k,v])=>[k,v.map(g=>[...g.position.toArray(),...g.quaternion.toArray()])])),
      triangles:meta.geometry_triangles,assignments:exportData(),graphics:!!render3});
    document.body.dataset.ready="yes";
  }catch(e){$("loading").textContent="Factory could not open · "+e.message;console.error(e);}
})();
