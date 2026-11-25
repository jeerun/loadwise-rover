// Draw directly from the same five sampled Gazebo link poses in both views.
(async function start() {
  const $ = id => document.getElementById(id);
  const packed = Uint8Array.from(atob($("record").textContent.trim()), ch => ch.charCodeAt(0));
  const stream = new Blob([packed]).stream().pipeThrough(new DecompressionStream("gzip"));
  const data = await new Response(stream).json();
  const diagram = $("diagram"), sceneCanvas = $("scene"), ctx = diagram.getContext("2d");
  const colors = {paper:"#e6e7da", ink:"#293c38", grid:"#b6c4b6", dark:"#283d37", green:"#466d5f",
    light:"#a1b8a5", wood:"#bb976d", freight:"#e9a956", metal:"#839b90", orange:"#ad5e28"};
  const descriptions = {RAISE:"Lift raising", HOLD_HOIST:"Lift held", FEED:"Pusher advancing",
    RETRACT:"Pusher returning", LOWER:"Empty lift lowering", COMPLETE:"Transfer complete", HOLD:"Motion held"};
  let trial, index, view = "section", running = false, startTime, startSim, raf;
  let renderer, scene, camera, rig, drawnTrial;
  const duration = () => trial.frames.at(-1).time_s;
  const cover = mask => [1,2,4].filter(bit => mask & bit).length;

  function side(frame, w, h) {
    const deck = data.rail.car.deck_top_m, inlet = trial.inlet[0], target = trial.target[0];
    const west = data.rail.stations.find(s => s.id === "west").x_m;
    const minX = inlet - 1.40, maxX = west + data.rail.car.length_m / 2 + .24;
    const scale = Math.min((w - 34) / (maxX - minX), (h - 80) / 4.75);
    const x = value => (w - (maxX - minX)*scale)/2 + (value - minX)*scale;
    const y = value => (h + 4.28*scale)/2 - value*scale;
    const line = (x1,z1,x2,z2,color,weight=1,dashes=[]) => {
      ctx.beginPath();ctx.setLineDash(dashes);ctx.strokeStyle=color;ctx.lineWidth=weight;
      ctx.moveTo(x(x1),y(z1));ctx.lineTo(x(x2),y(z2));ctx.stroke();ctx.setLineDash([]);
    };
    const rect = (xx,z,width,height,color) => {
      ctx.fillStyle=color;ctx.fillRect(x(xx),y(z+height),width*scale,height*scale);
    };
    const label = (text,xx,z,color,align="left") => {
      ctx.fillStyle=color;ctx.textAlign=align;ctx.font="600 "+(w<500?10:12)+"px ui-monospace, monospace";
      ctx.fillText(text,x(xx),y(z));ctx.textAlign="left";
    };
    ctx.fillStyle=colors.paper;ctx.fillRect(0,0,w,h);
    for(let z=0;z<=4;z+=.5) line(minX,z,maxX,z,colors.grid,.65,[2,5]);
    // A side projection of the original, link-local SDF boxes.
    function shape(pose, box, fill) {
      const center = box.pose.slice(0,3), [a,b,c] = box.size.map(v=>v/2);
      const [qx,qy,qz,qw] = pose.slice(3);
      const pts=[];
      for (const i of [-a,a]) for(const j of [-b,b]) for(const k of [-c,c]) {
        const vx=center[0]+i, vy=center[1]+j, vz=center[2]+k;
        const tx=2*(qy*vz-qz*vy),ty=2*(qz*vx-qx*vz),tz=2*(qx*vy-qy*vx);
        pts.push([x(pose[0]+vx+qw*tx+qy*tz-qz*ty),y(pose[2]+vz+qw*tz+qx*ty-qy*tx)]);
      }
      pts.sort((p,q)=>p[0]-q[0]||p[1]-q[1]);
      const cross = (p,q,r)=>(q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]);
      function half(sorted) {
        const edge=[];
        for(const p of sorted) {while(edge.length>=2 && cross(edge.at(-2),edge.at(-1),p)<=0)edge.pop();edge.push(p);}
        return edge.slice(0,-1);
      }
      const hull=half(pts).concat(half(pts.reverse()));
      ctx.beginPath();hull.forEach(([u,v],i)=>i?ctx.lineTo(u,v):ctx.moveTo(u,v));ctx.closePath();
      ctx.fillStyle=fill;ctx.fill();ctx.strokeStyle=colors.ink;ctx.lineWidth=1.1;ctx.stroke();
    }
    const pit=.72, floor=0;
    rect(minX,-.16,inlet-pit-minX,.16,colors.metal);
    rect(inlet+pit,-.16,maxX-inlet-pit,.16,colors.metal);
    line(minX,floor,inlet-pit,floor,colors.ink,2);
    line(inlet+pit,floor,maxX,floor,colors.ink,2);
    for(const dx of [-.46,.46]){
      rect(inlet+dx-.035,-.26,.07,deck+.53,colors.metal);
      line(inlet+dx,0,inlet+dx,deck+.24,colors.dark,1);
    }
    line(inlet-.53,deck+.27,inlet+.53,deck+.27,colors.dark,4);
    const bodyStart = west-data.rail.car.length_m/2, track = data.rail.track.running_surface_m;
    line(bodyStart-.23,track,maxX,track,colors.metal,5);
    if(trial.offset_m===0) {
      for(const offset of data.rail.car.bogie_center_offsets_x_m) {
        line(west+offset,deck,west+offset,track,colors.metal,3);
        for(const axle of data.rail.car.axle_offsets_x_m) {
          ctx.beginPath();ctx.arc(x(west+offset+axle),y(track+data.rail.car.wheel_radius_m),
               scale*data.rail.car.wheel_radius_m,0,2*Math.PI);ctx.fillStyle=colors.dark;ctx.fill();
        }
      }
    }
    const objects = [["train","deck",0,colors.green],["lift","base",0,colors.ink],
      ["lift","deck",1,colors.green],["lift","pusher",2,colors.orange],["freight","pallet",0,colors.freight]];
    for(const [model,key,idx,fill] of objects) for(const box of trial.shapes[model][key])
      shape(frame.poses[model][idx],box,box.name.includes("runner")||box.name==="top_board"?colors.wood:fill);
    const dim=inlet-1.10;
    line(dim,0,dim,deck,colors.green,1);
    for(const level of [0,deck])line(dim-.07,level,dim+.08,level,colors.green,2);
    ctx.save();ctx.translate(x(dim)-5,y(deck/2));ctx.rotate(-Math.PI/2);
    ctx.fillStyle=colors.ink;ctx.font="bold 12px ui-monospace, monospace";ctx.textAlign="center";
    ctx.fillText(deck.toFixed(2)+" m",0,0);ctx.restore();
    label("FLOOR INLET",inlet,-.43,colors.ink,"center");
    label("P1",target,deck-.34,colors.ink,"center");
    label("PARKED RECEIVER",west+.24,track+.31,colors.ink,"center");
    if(trial.offset_m)label("180 mm out of plane",west+.22,deck-.54,colors.orange,"center");
  }

  function prepareScene() {
    if(!renderer){
      renderer = new THREE.WebGLRenderer({canvas:sceneCanvas,antialias:true,alpha:false});
      renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;
      renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure=1.18;
      camera=new THREE.PerspectiveCamera(43,1,.05,120);camera.up.set(0,0,1);
    }
    if(!scene){
      scene=new THREE.Scene(); scene.background=new THREE.Color(0xa8b5af);
      rig=buildRailLoadingMesh(THREE,scene,{rail:data.rail,shapes:trial.shapes});drawnTrial=trial;
    } else if(drawnTrial!==trial){
      // Both cells use identical local shapes. The displaced receiver comes from its own poses.
      if(JSON.stringify(drawnTrial.shapes)!==JSON.stringify(trial.shapes))throw Error("Cell geometry changed");
      drawnTrial=trial;
    }
  }
  function paint() {
    const frame=trial.frames[index], rect=diagram.parentElement.getBoundingClientRect();
    const w=Math.max(1,rect.width),h=Math.max(1,rect.height),dpr=Math.min(devicePixelRatio||1,2);
    if(view==="studio"){
      prepareScene();rig.setFrame(frame);renderer.setPixelRatio(dpr);renderer.setSize(w,h,false);
      const target=new THREE.Vector3(28.75,12.34,1.73);
      const eye=new THREE.Vector3(24.65,6.0,4.60);
      camera.aspect=w/h;camera.position.copy(target).add(eye.sub(target).multiplyScalar(Math.max(1,1.24/camera.aspect)));
      camera.lookAt(target);camera.updateProjectionMatrix();renderer.render(scene,camera);
    }else{
      if(diagram.width!==Math.round(w*dpr)||diagram.height!==Math.round(h*dpr)){
        diagram.width=Math.round(w*dpr);diagram.height=Math.round(h*dpr);
      }
      ctx.setTransform(dpr,0,0,dpr,0,0);side(frame,w,h);
    }
    $("scrub").value=frame.time_s;$("clock").textContent=frame.time_s.toFixed(2)+" s";
    $("phase").textContent="QNX · "+descriptions[frame.action]+" / "+frame.reason.toLowerCase().replaceAll("_"," ");
    $("support").textContent="Runner contacts · lift "+cover(frame.support[0])+"/3   ·   receiver "+cover(frame.support[1])+"/3";
    for(const key of ["ground","aligned","received"]){$(key).disabled=trial.marks[key]===null;$(key).setAttribute("aria-pressed",trial.marks[key]===index);}
  }
  function seek(time){
    // Frames are measured at fixed 20 ms intervals and begin at the first recorded sample.
    index=Math.max(0,Math.min(trial.frames.length-1,Math.round((time-trial.frames[0].time_s)/trial.period_s)));
    paint();
  }
  function pause(){running=false;cancelAnimationFrame(raf);$("play").textContent="Play transfer";}
  function advance(now){
    if(!running)return;
    const t=startSim+(now-startTime)/1000;
    if(t>=duration()){pause();seek(duration());return;}
    seek(t);raf=requestAnimationFrame(advance);
  }
  function select(){
    pause();trial=data.trials[$("trial").value];index=0;
    $("mode").textContent="Recorded QNX · Gazebo";
    $("mass").textContent=trial.mass_kg+" kg";$("height").textContent=trial.target[2].toFixed(2)+" m";
    $("scrub").min=trial.frames[0].time_s;$("scrub").max=duration();$("scrub").step=trial.period_s;
    $("scope").textContent="QNX 8.0.0 on an x86-64 guest issued "+trial.samples.toLocaleString("en-US")+
      " decisions. Gazebo Harmonic / DART measured a free pallet and a fixed, locked receiver. The guide mast and parked running gear provide visual context. The train's journey is a separate trial.";
    $("identity").textContent=[trial.run_id,"Archive: results/endurance-v2/freight-berth/"+$("trial").value,
      "Guest ELF: "+trial.elf_sha256,"World: "+trial.hashes["world.sdf"],"Wire: "+trial.hashes["wire.jsonl.gz"]].join("\n");
    paint();
  }
  $("trial").onchange=select;
  for(const key of ["ground","aligned","received"]) $(key).onclick=()=>{pause();index=trial.marks[key];paint();};
  $("scrub").oninput=e=>{pause();seek(Number(e.target.value));};
  for(const key of ["section","studio"])$(key).onclick=()=>{
    if(key==="studio"){
      try{prepareScene();}catch(error){$("studio").disabled=true;$("phase").textContent="3D unavailable · "+error.message;return;}
    }
    view=key;diagram.hidden=view!=="section";sceneCanvas.hidden=view!=="studio";
    for(const choice of ["section","studio"])$(choice).setAttribute("aria-pressed",view===choice);
    paint();
  };
  $("play").onclick=()=>{
    if(running){pause();return;}
    if(index===trial.frames.length-1)index=0;
    running=true;startSim=trial.frames[index].time_s;startTime=performance.now();$("play").textContent="Pause";
    raf=requestAnimationFrame(advance);
  };
  window.freightLoadingInspection=()=>{
    const f=trial.frames[index];return {view,frame_index:index,time_s:f.time_s,action:f.action,reason:f.reason,
      run_id:trial.run_id,pallet_xyz:f.poses.freight[0].slice(0,3),lift_contacts:f.support[0],train_contacts:f.support[1],
      mesh:view==="studio"?rig.inspection():null};
  };
  select();new ResizeObserver(()=>paint()).observe(diagram.parentElement);
})().catch(error=>{document.getElementById("phase").textContent="Could not load this recording · "+error.message;console.error(error);});
