// Loaded inside the on-demand study. The registered replay is the only clock.
// A missing asset, unsupported device or lost context leaves the native 2D plan usable.
function pickupDimension(canvas,overlay,meta,T) {
  const [,,deck]=meta.shapes.pallet_deck;
  const figure=document.createElement("div");
  figure.className="pickupDimension";
  figure.innerHTML='<svg><path stroke="#091117" stroke-width="4"/><path stroke="currentColor" stroke-width="2"/></svg><b></b>';
  const badge=figure.lastChild;
  overlay.append(figure);
  // Endpoints are projected with the active lens. Text comes from the unquantized
  // trial row shown in the decision card. Neither is an estimated lifting limit.
  return (angle,actors,lens)=>{
    figure.hidden=true;
    if(angle==="pair")return;
    const decision=document.getElementById(angle==="a"?"decisionA":"decisionB");
    const held=decision.dataset.hold==="true";
    const amount=decision.querySelector("[data-detail]").textContent.match(/(\d+) mm/)?.[1];
    if(!amount || Number(amount)<10)return;
    const pallet=actors.links.get("pallet_"+angle+"/load");
    const width=canvas.clientWidth, height=canvas.clientHeight;
    function project(point){
      const p=point.project(lens);
      return [(1+p.x)*width/2,(1-p.y)*height/2];
    }
    const edge=new T.Vector3(deck[0]/2,held?0:(angle==="a"?1:-1)*meta.shapes.runner_left[1][1],0)
      .applyMatrix4(pallet.matrixWorld);
    const anchor=project(edge.clone());
    edge.x+=held ? .12 : .045;
    const start=project(edge.clone());
    if(held)edge.y=meta.lanes[angle==="a"?0:1];
    else edge.z=0;
    const end=project(edge);
    const dx=end[0]-start[0],dy=end[1]-start[1],length=Math.hypot(dx,dy);
    if(length<8)return;
    const tx=-4*dy/length, ty=4*dx/length;
    const cap=([x,y])=>" M"+(x-tx)+","+(y-ty)+" l"+2*tx+","+2*ty;
    const path="M"+anchor+" L"+start+" L"+end+cap(start)+cap(end);
    for(const p of figure.querySelectorAll("path"))p.setAttribute("d",path);
    figure.style.color=held?"#ffc387":"#98f6ec";
    badge.textContent=amount+" mm "+(held?"offset":"lift");
    figure.hidden=false;
    const x=(start[0]+end[0])/2,y=(start[1]+end[1])/2;
    const w=badge.offsetWidth,h=badge.offsetHeight;
    const left=angle==="a"?x-w-10:x+10;
    const below=held || left<4 || left+w>width-4;
    badge.style.left=Math.max(4,Math.min(width-w-4,below?x-w/2:left))+"px";
    badge.style.top=Math.min(height-h-3,below?Math.max(start[1],end[1])+6:y-h/2)+"px";
  };
}

(async () => {
  const $ = id => document.getElementById(id);
  const expected = document.currentScript.dataset.poses;
  const stop = new AbortController();
  let studio, observer, resize, actors, compiling=false, disposed=false;
  const canvas = document.createElement("canvas");
  canvas.id = "pickup3D";
  canvas.setAttribute("aria-label","3D replay of recorded Gazebo link positions");
  const toolbar = document.createElement("div"), angles = document.createElement("div");
  const watch=document.createElement("button");
  watch.id="watchPickup";
  watch.type="button";
  watch.textContent="▶  Play from start";
  const play=$("play");
  let ready=false, pending;
  function cancelStart(){
    if(!pending)return;
    pending=null;
    watch.textContent="▶  Play from start";
    play.textContent="Play";
  }
  const pins=document.createElement("div");
  pins.className="photo-labels pickupPins";
  pins.setAttribute("aria-hidden","true");
  pins.innerHTML='<span class="photo-pin">A</span><span class="photo-pin">B</span>';
  function dispose() {
    if (disposed) return;
    disposed=true;
    cancelStart();
    stop.abort();
    observer?.disconnect();
    resize?.disconnect();
    // Three lives in the map document. Its compiler may still be polling
    // material programs there after this child frame has been closed.
    if(!compiling)studio?.dispose();
    delete window.pickupSceneInspection;
    delete document.body.dataset.pickupView;
    toolbar.remove();
    angles.remove();
    watch.remove();
    pins.remove();
    canvas.remove();
  }
  function fallback() {
    if(disposed)return;
    dispose();
    const note=document.createElement("p");
    note.className="source";
    note.textContent="3D unavailable. Use the recorded still and measured floor plan.";
    $("events").after(note);
  }
  window.addEventListener("pagehide",dispose,{once:true});
  try {
    const response=await fetch("pickup-poses.bin",{mode:"same-origin",signal:stop.signal});
    if(!response.ok)throw Error("Motion unavailable");
    const bytes=await response.arrayBuffer();
    const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
    if(Array.from(digest,b=>b.toString(16).padStart(2,"0")).join("")!==expected)throw Error("Pose digest");
    const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    const data=new Uint8Array(await new Response(stream).arrayBuffer());
    const end=data.indexOf(10);
    const meta=JSON.parse(new TextDecoder().decode(data.subarray(0,end)));
    const {count,scale,links,runs,period}=meta;
    const stride=links.reduce((n,[,names])=>n+names.length*7,0);
    const view=new DataView(data.buffer,end+1);
    if(meta.version!==1 || view.byteLength!==runs.length*stride*count*2)throw Error("Pose layout");
    // The member is link-major and delta-coded. Transpose once for constant-time scrubbing.
    let cursor=0;
    for(const run of runs) {
      run.data=new Int16Array(stride*count);
      for(let c=0;c<stride;c++) {
        let value=0;
        for(let j=0;j<count;j++){
          value+=view.getInt16(cursor,true);
          cursor+=2;
          run.data[j*stride+c]=value;
        }
      }
    }
    if(disposed)return;
    const source=parent.fleetVehicleCameraScene(), {T}=source;
    const gauge=pickupDimension(canvas,pins,meta,T);
    let angle="pair", choice="3d", frame;
    const style=document.createElement("style");
    style.textContent=
      "[data-pickup-view] :is(#sourceLens,#lens),[data-pickup-view='3d'] #plan{display:none!important}"+
      ".pickupProof #pickup3D{width:100%;height:100%;position:absolute;inset:0}"+
      ".pickupProof .screen{position:relative}.pickupPins{background:radial-gradient(ellipse at 58% 53%,transparent 50%,#06142129)}"+
      ".pickupDimension{position:absolute;inset:0;overflow:hidden}.pickupDimension svg{fill:none}"+
      ".pickupDimension b{position:absolute;border-radius:4px;background:#0a171ef2;font:600 clamp(11px,1vw,15px) var(--mono);white-space:nowrap;padding:4px 7px}"+
      ".pickupProof #watchPickup{position:absolute;bottom:9px;right:9px;background:#0a171ef0;color:white;border:1px solid #c9d8de;font:600 14px system-ui;padding:6px 14px;border-radius:4px}"+
      ".pickupProof #watchPickup:hover{background:#192c36;border-color:var(--amber)}"+
      ".pickupProof .viewbar{padding:6px 10px;gap:0}"+
      ".pickupView,.pickupAngles{display:flex;gap:3px;font:600 14px system-ui}"+
      ".pickupView{flex:1}"+
      ".pickupAngles{position:absolute;top:8px;left:8px;z-index:1;background:#0b141dee;padding:3px;border-radius:5px;max-width:calc(100% - 16px)}"+
      ".pickupProof :is(.pickupView,.pickupAngles) button{flex:1;padding:0 11px;min-width:44px;min-height:38px;white-space:nowrap;border-radius:3px;border:1px solid #526869;color:#ecf4fc;text-decoration:none;background:#15242d;font:inherit}"+
      ".pickupProof :is(.pickupView,.pickupAngles) button[aria-pressed=true]{background:var(--teal);color:#10222b;border-color:transparent}"+
      ".pickupProof .pickupView button{padding-inline:3px}"+
      ".pickupProof .pickupView button:hover,.pickupAngles button:hover{border-color:var(--amber)}"+
      "@media(pointer:coarse){.pickupProof :is(.pickupView,.pickupAngles) button{min-height:44px}}"+
      "@media(max-width:1060px){.pickupAngles{position:static;max-width:none;font-size:13px}}"+
      "@media(max-width:540px){.pickupView{font-size:12px}}";
    document.head.append(style);
    toolbar.className="pickupView";
    angles.className="pickupAngles";
    function buttons(holder,name,options,select) {
      holder.setAttribute("role","group");
      holder.setAttribute("aria-label",name);
      for(const [id,text] of Object.entries(options)){
        const b=document.createElement("button");
        b.type="button"; b.dataset.pickup=id; b.textContent=text;
        b.addEventListener("click",()=>select(id));
        holder.append(b);
      }
    }
    function mark(holder,id){
      for(const b of holder.children)b.setAttribute("aria-pressed",String(b.dataset.pickup===id));
    }
    function camera(){
      const {lens}=studio;
      if(angle==="pair"){
        lens.position.fromArray(meta.lens.eye_m);
        lens.lookAt(...meta.lens.aim_m);
        lens.fov=360/Math.PI*Math.atan(meta.lens.aperture_mm[1]/(2*meta.lens.focal_mm));
      }else{
        const a=angle==="a";
        lens.position.set(2.2,a ? .9 : -1,1.09);
        lens.lookAt(.52,a?meta.lanes[0]:meta.lanes[1]+.21,.33);
        lens.fov=34;
      }
      lens.updateProjectionMatrix();
    }
    function render(sample){
      const run=runs.find(r=>r.id===sample.run && r.key===sample.key);
      if(!run || sample.index!==sample.seq-1 || sample.seq>count || sample.seq<1 ||
          Math.abs(sample.seq*period-sample.t)>1e-8) throw Error("Mismatched study");
      const {renderer}=studio;
      const width=Math.min(1856,Math.round(canvas.parentElement.clientWidth*Math.min(devicePixelRatio,2)));
      const height=Math.round(width*9/16);
      if(!width || !height)return;
      if(canvas.width!==width || canvas.height!==height)renderer.setSize(width,height,false);
      camera();
      let i=sample.index*stride;
      const d=run.data;
      for(const node of actors.links.values()) {
        node.position.set(d[i]/scale,d[i+1]/scale,d[i+2]/scale);
        node.quaternion.set(d[i+3],d[i+4],d[i+5],d[i+6]).normalize();
        i+=7;
      }
      actors.shadows();
      renderer.render(studio.world,studio.lens);
      for(const [j,model] of ["forklift_a","forklift_b"].entries()){
        const pin=pins.children[j];
        pin.hidden=angle!=="pair";
        if(pin.hidden)continue;
        const mast=actors.links.get(model+"/mast_assembly");
        const top=new T.Vector3(.307,0,.93).applyMatrix4(mast.matrixWorld).project(studio.lens);
        pin.style.left=(50+50*top.x)+"%";
        pin.style.top=(50-50*top.y)+"%";
      }
      gauge(angle,actors,studio.lens);
      frame={angle,seq:sample.seq,time_s:sample.t,run:run.id,poses:run.sha256};
    }
    function sync(){
      const sample=window.twinMobileInspection?.();
      if(!sample || disposed)return;
      const mode=sample.view==="still"?"still":ready?choice:"plan";
      try {
        if(document.body.dataset.pickupView!==mode){
          document.body.dataset.pickupView=mode;
          canvas.hidden=angles.hidden=pins.hidden=mode!=="3d";
          watch.hidden=mode!=="still";
          mark(toolbar,mode);
        }
        if(mode==="3d")render(sample);
      } catch { fallback(); }
    }
    canvas.addEventListener("webglcontextlost",fallback);
    $("plan").parentElement.before(angles);
    $("plan").after(canvas,pins,watch);
    // Compile behind the stable Isaac frame. Starting the study clock during a
    // cold shader compile skips the initial approach on some graphics drivers.
    const options={capture:true,signal:stop.signal};
    document.addEventListener("click",event=>{
      if(ready)return;
      const button=event.target;
      const launch=button===watch || (button===play && choice==="3d" && !twinMobileInspection().playing);
      const cancelling=!!pending;
      cancelStart();
      if(!launch)return;
      event.preventDefault();
      event.stopImmediatePropagation();
      if(cancelling)return;
      pending=button;
      watch.textContent="Preparing 3D…";
      play.textContent="Cancel";
    },options);
    document.addEventListener("input",cancelStart,options);
    document.addEventListener("visibilitychange",cancelStart,options);
    watch.addEventListener("click",()=>{
      choice="3d";
      const start=$("seek");
      start.value=0;
      start.dispatchEvent(new Event("input"));
      $("play").click();
      $("play").focus({preventScroll:true});
    });
    $("lens").after(toolbar);
    buttons(toolbar,"Replay view",{still:"Isaac still","3d":"3D replay",plan:"2D plan"},id=>{
      choice=id==="plan"?"plan":"3d";
      if((id==="still")!==(twinMobileInspection().view==="still"))$("lens").click();
      sync();
    });
    buttons(angles,"3D camera",{pair:"Both",a:"Truck A",b:"Truck B"},id=>{
      angle=id;
      mark(angles,id);
      sync();
    });
    mark(angles,angle);
    window.pickupSceneInspection=()=>canvas.hidden || !frame ? null : {...frame,
      transforms:Object.fromEntries([...actors.links].map(([k,n])=>[k,[...n.position.toArray(),...n.quaternion.toArray()]])),
      camera:studio.lens.position.toArray(), draws:studio.renderer.info.render.calls};
    observer=new MutationObserver(sync);
    observer.observe($("recorded"),{childList:true});
    resize=new ResizeObserver(sync);
    resize.observe(canvas.parentElement);
    sync();
    const paint=()=>new Promise(resolve=>requestAnimationFrame(resolve));
    const sceneButton=toolbar.querySelector('[data-pickup="3d"]');
    sceneButton.textContent="Loading 3D…";
    await paint();
    if(disposed)return;
    studio=pickupStudio(T,canvas,source);
    actors=pickupTruck(studio,meta);
    pickupWarehouse(studio,meta.lanes);
    camera();
    compiling=true;
    try {
      await studio.renderer.compileAsync(studio.world,studio.lens);
    } finally {
      compiling=false;
      if(disposed)studio.dispose();
    }
    if(disposed)return;
    render(twinMobileInspection());
    await paint();
    await paint();
    if(disposed)return;
    ready=true;
    sceneButton.textContent="3D replay";
    const requested=pending;
    cancelStart();
    sync();
    if(!disposed && !document.hidden)requested?.click();
  } catch { fallback(); }
})();
