// Reuse the working map's own canvas, inventory and time controls. Moving the
// canvas into a modal keeps the rest of dispatch inert while inspecting a load.
window.installCarrierDesk=function({relay,rack,onRelease}) {
  const get=id=>document.getElementById(id);
  const map=get("map"), slot=document.createComment("Fleet map"), launch=get("deliveryRelay");
  const dialog=document.createElement("dialog"), chip=document.createElement("button");
  let selected="F-N2-L3-B5", expected=null, overview=false, lens=null, opener, chosen=null, last, priorRate;
  let priorSection=null, priorMode, displayChart, profile, autoRate="";
  const scene=window.fleetVehicleCameraScene();
  const {T}=scene;
  const rows=[
    ["F-RT","Pick from the rack","Back out straight. Lower the load before turning."],
    ["F-RT → PT1","Transfer the load","The truck places the pallet on PT1 and backs away."],
    ["PT1","Deliver to West","Carry the stack across the factory. Set it down and withdraw."]
  ];
  const names={
    return:"PT1 returning empty",align:"Lining up with the bay",reach:"Raising the empty forks",
    insert:"Entering the pallet",lift:"Lifting clear of the shelf",extract:"Backing out of the rack",
    lower:"Lowering to travel height",cross:"Crossing the aisle",turn:"Turning at travel height",
    approach:"Approaching PT1",seat:"Lowering onto PT1",release:"Weight on PT1",withdraw:"Withdrawing the forks",
    retire:"Clearing the lane",check:"Ready to leave",transit:"On the way to West",dock:"Aligning with the pad",
    setdown:"Lowering onto the pad",backout:"PT1 backing clear",delivered:"Delivered to West"
  };
  const family=p=>["turn","approach","seat","release","withdraw","retire","check"].includes(p)?1:
    ["transit","dock","setdown","backout","delivered"].includes(p)?2:0;
  const fmt=n=>Math.floor(Math.ceil(n)/60)+":"+String(Math.ceil(n)%60).padStart(2,"0");
  const write=(e,s)=>{if(e.textContent!==s)e.textContent=s;};
  const rate=get("fleetRate"), pause=get("fleetPause");
  chip.type="button";chip.hidden=true;chip.id="trackRackRelay";chip.onclick=()=>open();
  map.append(chip);
  dialog.id="rackRelay";dialog.setAttribute("aria-labelledby","relayTitle");
  dialog.innerHTML=`
    <div class="relayViewport">
      <div class="relayFrame"></div>
      <svg class="relayOverlay" aria-hidden="true">
        <path class="relayPickPath"/><path class="relayRoadPath"/>
        ${["rack","join","west"].map(k=>`<g class="relayPoint ${k}">
          <line/><circle r="5"/><g><rect x="-43" y="-13" width="86" height="26" rx="5"/>
            <text y="4" text-anchor="middle"></text></g></g>`).join("")}
        <g class="relayBeacon"><circle r="11"/><circle r="5"/></g>
      </svg>
      <div class="relayTarget" hidden aria-hidden="true"><span></span></div>
      <div class="relayTop"><button type="button" data-close>← Fleet</button>
        <span>Browser simulation</span><button type="button" data-lens>Whole map</button>
        <button type="button" data-magnify aria-pressed="false" title="Toggle close-up">
          <svg width="17" height="17" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
            <circle cx="8.5" cy="8.5" r="6.4"/><path d="M13 13l5 5M5 8.5h7"/><path d="M8.5 5v7"/>
          </svg><b>Close-up</b>
        </button></div>
      <div class="relayPlayback" hidden><div class="relayNow">
        <small data-owner></small><strong data-live></strong>
        <progress max="1" value="0" aria-label="Delivery progress"></progress></div>
        <div class="relayTime"><button type="button" data-pause>Pause</button>
        <select aria-label="Factory clock speed" data-rate></select></div>
      </div>
    </div>
    <section class="relaySide">
      <div class="relayBody">
        <div class="relayHead"><div><small>Shipping F <span>→</span> West receiving</small>
          <h2 id="relayTitle">Two-vehicle relay</h2></div>
          </div>
        <div class="relayStock">
          <div class="relayRack"><strong>Pick a box</strong><small>Net kg per bay</small>
            <div role="group" aria-label="Rack"><button type="button" data-rack="N1">N1</button><button type="button" data-rack="N2">N2</button></div></div>
          <div class="relayBins" role="group" aria-label="Tiers and bays"></div>
        </div>
        <div class="relayLoad">
          <strong data-content></strong><span data-bay></span>
          <dl><div><dt>Box</dt><dd data-net></dd></div><div><dt>F-RT lift</dt><dd data-stack></dd></div><div><dt>PT1 load</dt><dd data-gross></dd></div></dl>
        </div>
        <ol class="relayChain">${rows.map(([id,name,note],i)=>`<li><b>${i+1}</b><div><strong>${name}</strong><small>${note}</small></div><span>${id}</span></li>`).join("")}</ol>
        <section class="relayPlot" hidden aria-label="Handling plan">
          <div><strong data-plot-title></strong><span data-reading></span></div>
          <svg viewBox="0 0 310 86" aria-hidden="true">
            <path d="M9 20H301 M9 43H301 M9 66H301" stroke="#293b46" stroke-width="1"/>
            <path data-guide fill="none" stroke="#738999" stroke-width="2" stroke-linejoin="round"/>
            <path data-path fill="none" stroke="#84e6d3" stroke-width="3" pathLength="1" stroke-linejoin="round"/>
            <circle data-dot r="4.5" fill="#ffbe76" stroke="#162732" stroke-width="1.5"/>
          </svg>
          <div class="relayKey"><span data-left></span><span data-right></span></div>
          <p data-rule></p>
        </section>
        <details class="relayNotes relayEvidence">
          <summary>Why lower first? · QNX test</summary>
          <p>Separate recorded turn on an open pad. F-RT carried a ${turnExample.kg} kg box from F-N2-L3-B5. QNX held the turn until the forks came down.</p>
          <table aria-label="Recorded turn, speeds in metres per second">
            <thead><tr><th>Time</th><th>Mast</th><th>Asked</th><th>QNX</th><th>Actual</th></tr></thead>
            <tbody>${turnExample.rows.map(r=>`<tr><th scope="row">${r.time.toFixed(2)} s</th><td>${r.mast.toFixed(3)} m</td><td>${r.request.toFixed(2)}</td><td>${r.approved.toFixed(2)}</td><td>${r.measured.toFixed(2)}</td></tr>`).join("")}</tbody>
          </table>
          <p>Speeds in m/s. The last column is the Gazebo reading at each request.</p>
          <code>${turnExample.rows.map(r=>"#"+r.seq+"  "+r.reply).join("<br>")}</code>
          <p>Run ${turnExample.run}. The relay runs in the browser and applies its own limits.</p>
          <a href="../results/endurance-v2/shipping-loaded-turn/loaded-turn.png" target="_blank" rel="noopener">Turn study ↗</a>
           · <a href="../results/endurance-v2/shipping-loaded-turn/native-high/wire.json.gz" download>Command log ↓</a>
        </details>
        <details class="relayNotes"><summary>Why two vehicles?</summary>
          <p>F-RT reaches the upper tiers. PT1 takes the long route so the reach truck can stay in the rack aisle. The small pallet stays under the box on a larger transport pallet.</p>
          <p data-policy></p>
          <p>Here the browser moves both vehicles. It assumes level floors, ideal alignment, a secured stack and an empty aisle with the stands removed. The separate balance estimate cannot predict contact forces or a rollover.</p>
        </details>
      </div>
      <div class="relayActions"><p role="status" data-hint></p>
        <button type="button" data-start>Start relay</button>
        <button type="button" data-log hidden>Save delivery record ↓</button>
      </div>
    </section>`;
  document.body.append(dialog);
  const q=key=>dialog.querySelector("[data-"+key+"]:not(#map *)"), bins=dialog.querySelector(".relayBins");
  const frame=dialog.querySelector(".relayFrame"), chain=Array.from(dialog.querySelectorAll("li"));
  const stock=dialog.querySelector(".relayStock"), playback=dialog.querySelector(".relayPlayback");
  const body=dialog.querySelector(".relayBody");
  const balance=window.installReachLens({dialog,scene,pause,
    getStock:()=>chosen,getJob:()=>relay.state(),refresh:()=>{signature="";if(relay.busy())step();}});
  for(const note of body.querySelectorAll(".relayNotes"))note.addEventListener("toggle",()=>{
    if(note.open&&dialog.open)note.scrollIntoView({block:"nearest"});
  });
  const controls=dialog.querySelectorAll("[data-rack]"), cells=[];
  const start=q("start"), hint=q("hint"), plot=dialog.querySelector(".relayPlot");
  const autoOption=new Option("Auto","auto");autoOption.hidden=true;q("rate").add(autoOption);
  for(const option of rate.options) q("rate").append(option.cloneNode(true));
  for (let level=3;level>=1;level--) {
    const heading=document.createElement("span");
    heading.textContent="L"+level;bins.append(heading);
    for(let bay=1;bay<=5;bay++){
      const cell=document.createElement("button");cell.type="button";
      cell.onclick=()=>choose(cell.dataset.slot);
      cells.push({cell,level,bay});bins.append(cell);
    }
  }
  for(const c of controls)c.onclick=()=>{
    const prefix="F-"+c.dataset.rack+"-";
    const entries=rack.snapshot().slots.filter(p=>p.id.startsWith(prefix)&&p.cargo_id);
    choose(entries.find(p=>p.id.endsWith(selected.slice(4)))?.id??entries.at(-1)?.id??prefix+"L3-B5");
  };
  function display(v){
    write(q("content"),v.contents||"Empty bay");
    write(q("bay"),v.from+"  ·  "+v.height_m.toFixed(3)+" m"+(v.unit_id&&v.unit_id!==v.from?"  ·  "+v.unit_id:""));
    const kg=n=>Number.isFinite(n)?Number(n.toFixed(1))+" kg":"—";
    write(q("net"),kg(v.net_kg));write(q("stack"),kg(v.rack_kg));write(q("gross"),kg(v.transport_kg));
    write(q("policy"),v.ok?"The rack pallet adds "+kg(v.rack_kg-v.net_kg)+". The transport pallet adds "+kg(v.transport_kg-v.rack_kg)+
      ". PT1 follows a "+v.route_m.toFixed(1)+" m route with "+Math.round(v.carry_bottom_m*1000)+" mm under the pallet. "+
      "The small pallet has "+Math.round(v.deck_edge_margin_m*1000)+" mm to spare at each end. West receives the full stack at floor level.":"");
  }
  function choose(id) {
    if(relay.busy())return;
    const list=rack.snapshot().slots;
    chosen=list.find(p=>p.id===id)||list.filter(p=>p.cargo_id).at(-1)||list.at(-1);
    selected=chosen.id;expected=chosen.cargo_id;
    for(const c of controls)c.setAttribute("aria-pressed",String(c.dataset.rack===chosen.rack));
    for(const {level,bay,cell} of cells){
      const s=list.find(p=>p.rack===chosen.rack&&p.level===level&&p.bay===bay);
      cell.dataset.slot=s.id;
      cell.textContent=s.cargo_id?s.net_mass_kg.toFixed(1):"—";
      cell.setAttribute("aria-pressed",String(s.id===selected));
      cell.title=s.id+" · "+(s.cargo_id?s.contents+" · "+s.net_mass_kg+" kg":"Empty");
      cell.setAttribute("aria-label",cell.title);
      cell.disabled=!s.cargo_id||Boolean(s.reserved_by);
    }
    const p=relay.preview(selected,expected);
    display(p.ok?p:{from:chosen.id,height_m:chosen.height_m,net_kg:chosen.net_mass_kg,rack_kg:chosen.gross_mass_kg,contents:chosen.contents});
    dialog.dataset.phase="preview";
    write(hint,p.ok?"F-RT lifts the box. You release PT1 for delivery.":chosen.cargo_id?p.reason:"Choose an occupied bay.");
    write(start,"Start relay");start.disabled=!p.ok;
    stock.hidden=false;playback.hidden=true;q("log").hidden=true;
    chain.forEach(l=>l.removeAttribute("data-state"));
    plot.hidden=true;displayChart=null;last=null;
    profile=p.ok?relay.outline(selected,expected):null;
    balance.sync(null,p.ok,p.withdrawal);
    signature="";
    overlay.style.visibility=profile?"visible":"hidden";
  }
  function timeRate(value) {
    rate.value=value;rate.dispatchEvent(new Event("change",{bubbles:true}));
    autoRate=rate.value;
  }
  function instrument(s) {
    const road=s.released || s.phase==="return";
    if (!profile) profile=relay.outline();
    if (!displayChart || displayChart.road!==road) {
      const points=road?profile.road:profile.mast;
      const xs=points.map(a=>a[0]),ys=points.map(a=>a[1]);
      const loX=Math.min(...xs), hiX=Math.max(...xs);
      const loY=road?Math.min(...ys):0, hiY=Math.max(...ys);
      const sy=74/(hiY-loY), sx=292/(hiX-loX), scale=Math.min(sx,sy);
      const at=([x,y])=>[155+(x-(loX+hiX)/2)*(road?scale:sx),43-(y-(loY+hiY)/2)*(road?scale:sy)];
      const d=points.map((p,i)=>(i?"L":"M")+at(p).map(a=>a.toFixed(2)).join(" ")).join(" ");
      q("guide").setAttribute("d",d);q("path").setAttribute("d",d);
      write(q("plot-title"),road?"PT1 · Floor route":"F-RT · Mast position");
      const westFirst=points.at(-1)[0]<points[0][0];
      write(q("left"),road?(westFirst?"West":"Shipping F"):"0 s");
      write(q("right"),road?(westFirst?"Shipping F":"West"):fmt(hiX)+" to handoff");
      displayChart={at,road,hiX};
    }
    const reverse=s.phase==="return";
    const leg=s.elapsed_s-s.prep_s, f=s.feeder;
    const part=Math.min(1,Math.max(0,road?f.station_m/s.route_m:leg/displayChart.hiX));
    const [x,y]=displayChart.at(road?[f.x_m,f.y_m]:[leg,s.cart.mast_m]);
    // The last metre at the pad is a docking stroke off the floor route.
    const atWest=road && !reverse && s.phase!=="transit";
    const marker=atWest?displayChart.at(profile.road.at(-1)):[x,y];
    q("dot").setAttribute("cx",marker[0]);q("dot").setAttribute("cy",marker[1]);
    q("path").setAttribute("stroke-dasharray",reverse?"0 "+part+" 1 1":part+" 1");
    write(q("reading"),road?(reverse?s.route_m-f.station_m:f.station_m).toFixed(1)+" / "+s.route_m.toFixed(1)+" m":
      s.cart.mast_m.toFixed(3)+" m");
    const rule=s.phase==="delivered"?"Delivery complete. PT1 is clear of the load.":reverse?"Empty return for the next pallet.":atWest?"Floor route complete. PT1 must leave the pad clear.":
      road?"PT1 carries both pallets. F-RT stays in Shipping F.":
      s.phase==="check"?"Pallet seated  ·  Forks clear  ·  PT1 stopped":
      s.phase==="extract"?"Straight back · "+s.withdrawal.speed_cap_mps.toFixed(3)+" m/s limit. Lower before turning.":
      s.cart.mast_m>s.travel_mast_m+1e-6?"Above travel height. Only straight movement allowed.":
      s.seated?"PT1 stays still until the reach truck clears the aisle.":
      "Turn only at or below "+s.travel_mast_m.toFixed(3)+" m.";
    write(q("rule"),rule);
    plot.hidden=false;
  }
  function paint(s) {
    last=s;
    const hold=s.phase==="check", done=s.phase==="delivered", current=family(s.phase);
    const who=s.phase==="return"||current===2?"PT1":!s.seated||s.phase==="retire"||s.phase==="withdraw"?"F-RT":s.owner;
    const caption=names[s.phase];
    write(chip,(hold?"Release PT1":done?"Receive at West":who+" · "+caption)+" →");
    chip.hidden=dialog.open;
    if(!dialog.open)return;
    balance.sync(s,true);
    if(balance.open)return;
    const stopped=pause.textContent==="Resume";
    instrument(s);
    if (priorRate) {
      const desired=["lift","seat","release","setdown"].includes(s.phase)?"1":
        ["insert","approach","withdraw","backout"].includes(s.phase)?"4":"12";
      if(rate.value!==autoRate || [...scene.actors.values()].some(a=>a.plan||a.job))restoreRate();
      else if(desired!==autoRate)timeRate(desired);
    }
    if(dialog.dataset.phase!==s.phase) {
      dialog.dataset.phase=s.phase;
      display(s);stock.hidden=true;playback.hidden=false;
      chain.forEach((li,i)=>li.dataset.state=i<current||done?"done":i===current?"active":"pending");
      write(q("live"),caption);
      write(hint,hold?"Load seated. Forks clear. Confirm the handoff.":done?"The stack is on the West pad. Confirm collection to free the pad.":"");
      q("log").hidden=!done;
    }
    const step=s.cart.aligning_wheels?"F-RT · Setting the steering":s.phase==="return"?"PT1 · Empty return":who+(current===0?" · "+s.cart.mast_m.toFixed(2)+" m mast":
      current===2?" · "+Math.abs(s.feeder.speed_m_s).toFixed(2)+" m/s":"");
    write(q("owner"),step);
    dialog.querySelector(".relayPlayback progress").value=s.elapsed_s/s.delivery_s;
    write(q("pause"),stopped?"Resume":"Pause");
    const moveFocus=(hold||done)&&document.activeElement===q("pause");
    q("pause").disabled=done || hold;
    autoOption.hidden=!priorRate;
    if (priorRate)write(autoOption,"Auto "+autoRate+"×");
    const shown=priorRate?"auto":rate.value;
    if (q("rate").value!==shown)q("rate").value=shown;
    const label=hold?"Send PT1 to West →":done?"Confirm receipt":stopped?"Factory paused":
      s.released?"West in "+fmt(s.eta_s):"Handoff in "+fmt(s.ready_s-s.elapsed_s);
    write(start,label);start.disabled=!(hold||done);
    if(moveFocus)start.focus({preventScroll:true});
  }
  function step(){paint(relay.state());}
  function restoreRate(){
    if(priorRate && rate.value===autoRate)timeRate(priorRate);
    priorRate=null;
  }
  function submit(){
    const s=relay.state();
    let result;
    if (!s) {
      result=relay.start(selected,expected);
      if(result.ok){
        body.scrollTop=0;
        const actors=scene.actors;
        // Accelerate an idle factory for a short demonstration. Never change
        // the pace of a running fleet or override an operator's speed choice.
        if(rate.value==="1" && ![...actors.values()].some(a=>a.plan||a.job)){
          priorRate=rate.value;timeRate("12");
        }
        if(pause.textContent==="Resume")pause.click();
        for(const note of body.querySelectorAll(".relayNotes"))note.open=false;
        profile=relay.outline();displayChart=null;signature="";
        setView(false);step();q("pause").focus({preventScroll:true});
      }
    }else if(s.phase==="check"){
      result=relay.release(s.ticket);
      if(result.ok){
        if(pause.textContent==="Resume")pause.click();
        step();q("pause").focus({preventScroll:true});
      }
    }else if(s.phase==="delivered"){
      result=relay.receive(s.ticket);
      if(result.ok){
        restoreRate();onRelease();chip.hidden=true;
        const next=rack.snapshot().slots.filter(p=>p.cargo_id).at(-1);
        if(!next){close();return;}
        choose(next.id);setView(false);
        write(hint,s.unit_id+" received at West. Choose the next box.");
        start.focus({preventScroll:true});
      }
    }
    if(result && !result.ok)write(hint,result.reason);
  }
  // Project the same two trajectories as the controller. Draw them above the
  // cutaway so a load is still easy to track when it passes under a lintel.
  const overlay=dialog.querySelector(".relayOverlay");
  const pins=Array.from(overlay.querySelectorAll(".relayPoint"));
  const traces=Array.from(overlay.querySelectorAll("path"));
  // WebKit can keep a moved WebGL layer behind the dialog while the
  // drawing buffer itself is valid. Present that very frame, with no
  // second animation loop, no network and no readback to JS.
  const surface=window.WebKitPoint && CSS.supports("-webkit-hyphens","none")
    ?document.createElement("canvas"):null;
  const present=surface?.getContext("2d");
  if(present){
    surface.setAttribute("aria-hidden","true");
    surface.style.cssText="position:absolute;inset:0;z-index:1;width:100%;height:100%;pointer-events:none";
    frame.append(surface);
  }
  let signature="";
  function journey(project){
    if(!dialog.open)return;
    if(balance.open&&get("world").hidden)balance.tick();
    if(present){
      const src=get("world").hidden?get("diagram"):get("world");
      if(src.width&&src.height){
        if(surface.width!==src.width||surface.height!==src.height){
          surface.width=src.width;surface.height=src.height;
        }
        present.globalCompositeOperation="copy";present.drawImage(src,0,0);
      }
    }
    if(!overview||!profile||balance.open)return;
    const {boxRoute,truckRoute,west}=profile;
    const screen=xyz=>project(...xyz);
    const start=screen(boxRoute[0]), handover=screen(boxRoute.at(-1)), receiver=screen(west);
    if(!start||!handover||!receiver)return;
    const key=[...start,...handover,...receiver,frame.clientWidth,frame.clientHeight].join("/");
    if(signature!==key){
      signature=key;
      const path=a=>a.map((p,i)=>(i?"L":"M")+screen(p).map(n=>n.toFixed(1)).join(" ")).join("");
      traces[0].setAttribute("d",path(boxRoute));
      traces[1].setAttribute("d",path(truckRoute));
      const label=(i,xy,dx,dy,text)=>{
        const [x,y]=xy;
        pins[i].setAttribute("transform","translate("+x+" "+y+")");
        const g=pins[i].querySelector("g"),line=pins[i].querySelector("line");
        const a=Math.min(frame.clientWidth-55,Math.max(55,x+dx))-x;
        const b=Math.min(frame.clientHeight-16,Math.max(49,y+dy))-y;
        line.setAttribute("x2",a);line.setAttribute("y2",b);
        g.setAttribute("transform","translate("+a+" "+b+")");
        write(g.querySelector("text"),text);
      };
      const narrow=frame.clientWidth<680;
      label(0,start,narrow?47:78,-38,chosen.id.slice(2));
      label(1,handover,narrow?-51:-83,narrow?20:34,"Handoff");
      label(2,receiver,narrow?-38:-54,-42,"West");
    }
    const cargo=last?.cart.cargo_center_xyz_m??boxRoute[0];
    const where=screen(last?.phase==="return"?[last.feeder.x_m,last.feeder.y_m,.3]:cargo);
    overlay.querySelector(".relayBeacon").setAttribute("transform","translate("+where.join(" ")+")");
  }
  function setView(full){
    overview=full || get("world").hidden;
    if(overview){
      if(priorSection===null)priorSection=get("fleetSection").value;
      get("whole").click();
    }
    dialog.classList.toggle("relayOverview",overview);
    write(q("lens"),overview?"Follow box":"Whole map");
    q("lens").hidden=get("world").hidden;
    magnify.hidden=overview;
    if(!overview && !lens) {
      lens=new T.PerspectiveCamera(43,1,.035,150);lens.up.set(0,0,1);
    }
  }
  // Camera-only changes. The fork and pallet renderer always uses the actual
  // browser coordinates, including while the lens is exchanged for the map.
  const finder=dialog.querySelector(".relayTarget"),point=new T.Vector3();
  function locateBox(cam,w,h) {
    const high=chosen.height_m>1&&["extract","lower"].includes(last?.phase);
    finder.hidden=Boolean(!chosen.cargo_id || overview || (last&&!high&&!["align","reach","insert"].includes(last.phase)));
    if(finder.hidden)return;
    const [x,y,z]=high?last.cart.cargo_center_xyz_m:chosen.cargo_center_xyz_m,[a,b,c]=chosen.cargo_size_m;
    let l=w,r=0,t=h,u=0;
    for(const dx of [-1,1])for(const dz of [-1,1])for(const dy of high?[-1,1]:[-1]){
      point.set(x+dx*a/2,y+dy*b/2,z+dz*c/2).project(cam);
      if(point.z>1){finder.hidden=true;return;}
      const i=(1+point.x)*w/2,j=(1-point.y)*h/2;
      l=Math.min(l,i);r=Math.max(r,i);t=Math.min(t,j);u=Math.max(u,j);
    }
    if(l<9||r>w-9||t<30||u>h-8){finder.hidden=true;return;}
    Object.assign(finder.style,{left:(l-6)+"px",top:(t-6)+"px",width:(r-l+12)+"px",height:(u-t+12)+"px"});
    write(finder.firstElementChild,chosen.id);
    finder.firstElementChild.hidden=Boolean(last)||t<91;
  }
  // The close lens uses the current load and actuator pose. Switching a
  // lens is never a command and cannot advance or restart the job.
  const magnify=q("magnify");
  let closeUp=false;
  magnify.onclick=()=>{
    closeUp=!closeUp;
    magnify.setAttribute("aria-pressed",String(closeUp));
    write(magnify.querySelector("b"),closeUp?"Wide view":"Close-up");
  };
  function palletView(s,side,centre,offset) {
    if(!s)return [centre,offset.map(a=>a*.60)];
    const {phase,cart}=s;
    const [x,y,z]=cart.cargo_center_xyz_m;
    const [a,b]=cart.vehicle_xy_m;
    if(phase==="align"||phase==="reach")
      return [[a,b+.43,cart.mast_m+.12],[1.42*side,-2,.56]];
    if(["insert","lift","extract","lower"].includes(phase))
      return [[x,y-.04,z-.12],[1.05*side,-1.64,.29]];
    if(phase==="cross")return [[x,y,z-.13],[1.68*side,-2.08,.61]];
    if(family(phase)===1)return [[x,y,z-.16],[1.21,-1.72,.41]];
    if(phase==="transit"||phase==="return")return [centre,offset.map(a=>a*.72)];
    return [[x,y-(y-s.feeder.y_m)*.2,z-.11],[-2.13,1.24,.55]];
  }
  // Place the lens along the registered PT1 path. The station is the
  // distance from Shipping F even on the empty return. Interpolate the
  // azimuth and radius so neither turn crosses the camera's vertical axis.
  function laneView(m) {
    const arc=(a,b,p,r)=>{
      const f=T.MathUtils.smoothstep(m,a,b);
      const t=Math.atan2(p[1],p[0])*(1-f)+Math.atan2(r[1],r[0])*f;
      const d=Math.hypot(p[0],p[1])*(1-f)+Math.hypot(r[0],r[1])*f;
      return [Math.cos(t)*d,Math.sin(t)*d,p[2]*(1-f)+r[2]*f];
    };
    const start=[1.76,-2.79,3.58], bay=[3.32,-.68,1.27], door=[.87,-.28,4.32],
      gate=[1.12,.66,3.78], court=[-3.10,1.81,1.15];
    if(m<7)return arc(.4,5.7,start,bay);
    if(m<12)return arc(7.0,11.9,bay,door);
    if(m<18)return arc(14,17.95,door,gate);
    return arc(18.2,24.5,gate,court);
  }
  function camera(width,height) {
    if(balance.open){finder.hidden=true;return balance.camera(width,height);}
    if(!dialog.open||overview||!chosen){finder.hidden=true;return;}
    const s=last, phase=s?.phase, [x,y,z]=s?.cart.cargo_center_xyz_m??chosen.cargo_center_xyz_m??chosen.center_xyz_m;
    const aspect=width/Math.max(1,height), short=height<420;
    const xyz=chosen.cargo_center_xyz_m??chosen.center_xyz_m;
    const side=chosen.rack==="N2"?-1:1;
    let target,offset;
    if(!s){
      // Keep the selected ticket at the optical centre, even at the end bays.
      target=xyz;
      offset=[.86*side,-2.73,chosen.level===3?.21:.58];
    }else if(phase==="align"||phase==="reach") {
      const [a,b]=s.cart.vehicle_xy_m;
      target=[a,b+.42,1.29];offset=[3.36*side,-5.12,1.3];
    }else if(["extract","lower"].includes(phase)&&chosen.height_m>1){
      // Keep the top shelf, the mast crown and both axles in the same
      // frame as the pallet comes out and is lowered. No scale change.
      target=[x,xyz[1]-1.02,1.62];offset=[4.55*side,-3.46,.76];
    }else if(["insert","lift","extract"].includes(phase)){
      target=[x,y-.33,z-.03];offset=[1.74*side,-2.58,.23];
    }else if(phase==="lower"||phase==="cross"){
      target=[x,y-.44,Math.max(.83,z-.65)];
      offset=[side*2.9,-3.8,1.13];
    }else if(family(phase)===1){
      const centre=(s.feeder.x_m+s.cart.vehicle_xy_m[0])/2;
      // Keep both vehicles in view as F-RT approaches the stationary PT1.
      // Move only the camera. The same pose drives the map and both pallets.
      const gap=s.cart.vehicle_xy_m[1]-s.feeder.y_m;
      target=[centre-.12,s.feeder.y_m+gap*.32,.565];
      offset=[1.09,-2.96-.64*Math.abs(gap),.655+.84*Math.max(0,gap)];
    }else if(phase==="transit"||phase==="return"){
      target=[s.feeder.x_m,s.feeder.y_m,.55];
      offset=laneView(s.feeder.station_m);
    }else{
      const gap=y-s.feeder.y_m;
      target=[x,y-gap*.54,.55];offset=[-2.8,2.22,1.1];
    }
    if(closeUp)[target,offset]=palletView(s,side,target,offset);
    lens.aspect=aspect;
    lens.fov=2*Math.atan(Math.tan((short?49:44)*Math.PI/360)*Math.max(1,1.24/aspect))*180/Math.PI;
    lens.position.set(...target.map((v,i)=>v+offset[i]));
    lens.lookAt(...target);lens.updateProjectionMatrix();lens.updateMatrixWorld(true);
    if(closeUp)finder.hidden=true;
    else locateBox(lens,width,height);
    return lens;
  }
  function fitClerestory(roof) {
    const {bounds_xy_m:[,right,,back],shell}=relayRoom;
    const bounds=new T.Box3().setFromObject(roof);
    // Raised cutaway liners only in this lens. Fit the light strips to the
    // same registered north and east wall faces, above the door and racks.
    const edge=shell.wall_thickness_m/2, top=bounds.max.z+.92;
    const parts=[],line=new T.Object3D();
    function run(yAxis,start,end,fixed,h) {
      const add=(s,z,length,height,depth,inset,paint)=>{
        const c=fixed-inset;
        parts.push([yAxis?[c,s,z]:[s,c,z],yAxis?[depth,length,height]:[length,depth,height],paint]);
      };
      const width=end-start, n=Math.ceil(width/1.56), pitch=width/n;
      add((start+end)/2,(top+h)/2,width,top-h+.04,.08,-.04,0x889798);
      for(const z of [h+.04,top-.12])add((start+end)/2,z,width,.08,.09,.048,0x24393e);
      const glass=top-h-.38;
      for(let i=0;i<n;i++){
        const a=start+pitch*i;
        add(a+.025,(top+h)/2,.05,top-h,.06,.03,0x2b4246);
        add(a+pitch/2,h+.16+glass/2,pitch-.07,glass,.045,.035,0xc9d9df);
        add(a+pitch/2,h+.16+glass*.46,pitch-.05,.027,.04,.076,0x455e66);
      }
    }
    run(false,bounds.min.x,right-edge,back-edge,shell.height_m);
    run(true,bounds.min.y,back-edge,right-edge,shell.height_m);
    const panel=new T.InstancedMesh(new T.BoxGeometry(),new T.MeshStandardMaterial({roughness:.45,metalness:.17}),parts.length);
    parts.forEach(([xyz,scale,color],i)=>{
      line.position.set(...xyz);line.scale.set(...scale);line.updateMatrix();
      panel.setMatrixAt(i,line.matrix);panel.setColorAt(i,new T.Color(color));
    });
    panel.raycast=()=>{};panel.name="Shipping F · removable lens liner";
    panel.visible=false;
    scene.world.add(panel);
    return panel;
  }
  let liner,dashes,finish;
  // Temporary film lighting for this view only. Restore all shared settings
  // before an overhead or onboard camera uses the same world.
  const daylight=scene.world.children.find(o=>o.isDirectionalLight&&o.castShadow);
  const warm=new T.Color(0xffead1),sun=new T.Color(0xffe4c7);
  function render(renderer,cam) {
    if(balance.open)return balance.render(renderer,cam);
    const environment=scene.world,roof=scene.reg?.aisleFinish?.ceiling;
    const exposure=renderer.toneMappingExposure,light=daylight.intensity,sky=environment.environmentIntensity;
    dashes??=environment.getObjectByName("PT1 floor route");
    const showRoute=dashes?.visible;
    const z=roof?.position.z;
    const shadow=daylight.shadow.camera,zoom=shadow.zoom;
    const target=daylight.target.position.clone();
    const position=daylight.position.clone(),color=daylight.color.clone(), prior=roof?.visible;
    const inside=(!last || (family(last.phase)<2&&last.phase!=="return"));
    try {
      // The removable ceiling is optical dressing. Leave space for the
      // highest pallet and the trusses above the two inspection lenses.
      if(roof && inside){
        liner??=fitClerestory(roof);
        liner.visible=roof.visible=true;roof.position.z=z+.92;
        // One fixed light frustum for the entire aisle. A chase frustum
        // would make shadow texels swim while the forks move.
        const [x0,x1,y0,y1]=relayRoom.bounds_xy_m;
        daylight.target.position.set((x0+x1)/2,(y0+y1)/2,1.4);
        shadow.zoom=2.65;shadow.updateProjectionMatrix();
      }
      if(dashes)dashes.visible=false;
      finish??=window.makeTransferBay(T,environment,relayRoom,scene.site);
      finish(true,inside,last,chosen);
      renderer.toneMappingExposure=inside ? .76 : .83;
      daylight.intensity=inside?2.56:2.2;environment.environmentIntensity=inside ? .60 : .53;
      daylight.color.copy(inside?sun:warm);
      daylight.position.copy(daylight.target.position).add(inside?
        new T.Vector3(-21,-5,18):new T.Vector3(-16,-19,34));
      renderer.render(environment,cam);
    }finally{
      finish?.(false);
      if(liner)liner.visible=false;
      if(roof){roof.visible=prior;roof.position.z=z;}
      if(dashes)dashes.visible=showRoute;
      daylight.target.position.copy(target);
      if(shadow.zoom!==zoom){shadow.zoom=zoom;shadow.updateProjectionMatrix();}
      daylight.position.copy(position);daylight.color.copy(color);daylight.intensity=light;
      environment.environmentIntensity=sky;renderer.toneMappingExposure=exposure;
    }
  }
  function open(id) {
    if(dialog.open)return;
    opener=document.activeElement;
    if (!relay.busy()){
      const all=rack.snapshot().slots;
      const next=all.find(p=>p.id===id)||all.find(p=>p.id===selected&&p.cargo_id)||all.filter(p=>p.cargo_id).at(-1);
      choose(next?.id);
    }
    if(get("fleetCameras")?.dataset.view==="camera")get("fleetCameraBack")?.click();
    priorMode=get("world").hidden?"plan":"orbit";
    if(priorMode==="plan")document.querySelector('[data-mode="orbit"]:enabled')?.click();
    map.replaceWith(slot);frame.append(map);
    dialog.showModal();body.scrollTop=0;
    chip.hidden=true;setView(false);
    window.paintRackRoute=journey;
    window.rackRelayCamera=camera;window.renderRackRelay=render;
    if(relay.busy())step();
    window.dispatchEvent(new Event("resize"));
    (start.disabled?q("close"):start).focus({preventScroll:true});
    balance.linked(id);
  }
  function close(){
    if (!dialog.open)return;
    if(balance.open)balance.exit();
    window.paintRackRoute=null;
    window.rackRelayCamera=null;window.renderRackRelay=null;
    restoreRate();
    slot.replaceWith(map);dialog.close();chip.hidden=!relay.busy();
    // A breakpoint crossed inside the modal can move the ETA instrument
    // beside the borrowed map. Reattach it to the restored workspace.
    if(frame.contains(get("motionMonitor"))){
      const expanded=!!map.closest(".workspace.mapExpanded");
      document.dispatchEvent(new CustomEvent("loadwise:map-expanded",{detail:{expanded}}));
    }
    if(present)surface.width=surface.height=1;
    if(priorSection!==null) {
      const field=get("fleetSection");field.value=priorSection;
      field.dispatchEvent(new Event("change",{bubbles:true}));priorSection=null;
    }
    if(priorMode==="plan")document.querySelector('[data-mode="plan"]')?.click();
    window.dispatchEvent(new Event("resize"));
    if(opener?.isConnected && opener.offsetWidth)opener.focus({preventScroll:true});else launch.focus({preventScroll:true});
  }
  q("close").onclick=close;
  q("lens").onclick=()=>setView(!overview);
  dialog.oncancel=e=>{e.preventDefault();if(balance.open)balance.exit();else close();};
  q("pause").onclick=()=>{pause.click();step();};
  q("rate").onchange=e=>{
    if(e.target.value==="auto")return;
    priorRate=null;timeRate(e.target.value);step();
  };
  q("log").onclick=()=>{
    const s=relay.state();
    if(s?.phase!=="delivered")return;
    const a=document.createElement("a");
    const record={schema:"loadwise-browser-relay/1",...s,scope:"Browser kinematics. Active seconds exclude the operator hold. No QNX or contact validation."};
    a.href=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)+"\n"],{type:"application/json"}));
    a.download=s.ticket+"-"+s.unit_id+".json";a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  };
  start.onclick=submit;
  return {open,step,reset(){close();chip.hidden=true;priorRate=null;last=null;}};
};
