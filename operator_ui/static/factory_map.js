/* Orthographic dispatch view. Distances and link transforms are in the recorded world frame. */
function factoryFloor({T,scene,canvas,stations,block,material,redraw}){
  const camera=new T.OrthographicCamera(-5,5,3.4,-3.4,.05,60);
  camera.up.set(0,0,1);
  const target=new T.Vector3(2.75,1.8,.12), concrete=material(0x657574), zinc=material(0x81908e);
  const guard=material(0xc99c40), rubber=material(0x354343), floorPaint=material(0xe3d4ae);
  // Floor furniture is visual context. Only the recording supplies the vehicle frames and route.
  const bins=new Map(),box=new T.BoxGeometry(1,1,1),roller=new T.CylinderGeometry(.032,.032,1,12);
  const painted=material(0x344d58),wood=material(0x936d48),kraft=material(0xab885e),metal=material(0x607774);
  const white=material(0xe1ddcf),graphite=material(0x263942),orange=material(0xaf5a28);
  const dummy=new T.Object3D();
  function instance(geometry,mat,x,y,z,sx,sy,sz,angle=0){
    if(!bins.has(mat))bins.set(mat,new Map());
    const group=bins.get(mat);if(!group.has(geometry))group.set(geometry,[]);
    dummy.position.set(x,y,z);dummy.rotation.set(0,0,angle);dummy.scale.set(sx,sy,sz);dummy.updateMatrix();
    group.get(geometry).push(dummy.matrix.clone());
  }
  const plate=(m,x,y,z,a,b,c)=>instance(box,m,x,y,z,a,b,c);
  // Two rows behind the aisle leave a free line of sight from the standard isometric camera.
  for(let bay=0;bay<3;bay++){
    const x=-.95+bay*1.62,y=3.42;
    for(const dx of [-.77,.77])for(const dy of [-.43,.43]){
      plate(painted,x+dx,y+dy,.75,.050,.055,1.50);
      plate(guard,x+dx,y+dy,.085,.082,.086,.17);
    }
    for(let level=0;level<2;level++){
      const z=.17+level*.72;
      for(const dy of [-.43,.43])plate(orange,x,y+dy,z,1.58,.07,.085);
      plate(metal,x,y,z-.02,1.55,.84,.04);
      for(let n=0;n<2;n++){
        const cx=x-.36+n*.71, h=.28+.08*((bay+n+level)%3);
        for(const dx of [-.24,0,.24])plate(wood,cx+dx,y,z+.055,.065,.68,.08);
        plate(wood,cx,y,z+.109,.62,.74,.03);plate(kraft,cx,y,z+.125+h/2,.58,.62,h);
        plate(white,cx+.09,y-.312,z+.17,.12,.004,.055);
        plate(graphite,cx-.12,y,z+.127+h,.016,.61,.003);
      }
    }
  }
  // Compact roller tables beside each measured stop line.
  for(const s of Object.values(stations)){
    const [x,y]=s.stop_line_midpoint_xy_m;
    for(let i=0;i<9;i++)instance(roller,metal,x+.82+i*.08,y,.495,1,.87,1);
    for(const dy of [-.48,.48]){
      plate(painted,x+1.14,y+dy,.475,.76,.065,.11);
      plate(guard,x+1.13,y+dy,.534,.73,.028,.012);
    }
    for(const dx of [.84,1.42])for(const dy of [-.42,.42])plate(graphite,x+dx,y+dy,.18,.065,.07,.35);
    plate(orange,x+1.44,y-.44,.30,.14,.10,.16);
  }
  for(const [mat,geometries] of bins)for(const [geom,matrices] of geometries){
    const furniture=new T.InstancedMesh(geom,mat,matrices.length);matrices.forEach((matrix,i)=>furniture.setMatrixAt(i,matrix));
    furniture.castShadow=true;furniture.receiveShadow=true;scene.add(furniture);
  }
  for(const s of Object.values(stations)){
    const [x,y]=s.stop_line_midpoint_xy_m;
    block(scene,[x,y,.006],[1.12,.039,.009],floorPaint);
    block(scene,[x+1.05,y,.17],[.24,.44,.24],concrete);
    block(scene,[x+1.05,y,.423],[.62,.84,.05],zinc);
    for(const dy of [-.46,.46]){
      block(scene,[x+.74,y+dy,.22],[.09,.12,.44],rubber);
      block(scene,[x+1.31,y+dy,.23],[.08,.08,.46],guard);
    }
  }
  for(let n=0;n<4;n++)block(scene,[.05+n*.14,-.4,.007],[.065,.38,.008],floorPaint);
  let yaw=-1.05,elevation=.89,zoom=1,drag,lastRun,route,normalView=true;
  const lineMaterial=new T.LineBasicMaterial({color:0x074948,depthTest:true});
  function reset(plan){normalView=!plan;yaw=-1.05;elevation=plan?1.565:.89;zoom=1;redraw();}
  $("mapHome").onclick=()=>reset(false);$("mapPlan").onclick=()=>reset(true);
  canvas.addEventListener("pointerdown",event=>{drag=[event.clientX,event.clientY];canvas.setPointerCapture(event.pointerId);});
  canvas.addEventListener("pointermove",event=>{
    if(!drag)return;normalView=true;yaw-=(event.clientX-drag[0])*.009;elevation=Math.max(.36,Math.min(1.54,elevation+(event.clientY-drag[1])*.008));
    drag=[event.clientX,event.clientY];redraw();
  });
  for(const type of ["pointerup","pointercancel","lostpointercapture"])canvas.addEventListener(type,()=>{drag=null;});
  canvas.addEventListener("keydown",e=>{
    const keys={ArrowLeft:()=>yaw-=.14,ArrowRight:()=>yaw+=.14,ArrowUp:()=>zoom=Math.min(2,zoom+.1),ArrowDown:()=>zoom=Math.max(.65,zoom-.1),Home:()=>reset(false)};
    if(keys[e.key]){e.preventDefault();keys[e.key]();redraw();}
  });
  return (run,index,width,height)=>{
    if(lastRun!==run.run_id){
      if(route){scene.remove(route);route.geometry.dispose();}
      const points=run.samples.map(s=>new T.Vector3(s[fields.x],s[fields.y],.019));
      route=new T.Line(new T.BufferGeometry().setFromPoints(points),lineMaterial);scene.add(route);lastRun=run.run_id;
    }
    const dir=new T.Vector3(Math.cos(elevation)*Math.cos(yaw),Math.cos(elevation)*Math.sin(yaw),Math.sin(elevation));
    camera.position.copy(target).addScaledVector(dir,13);camera.lookAt(target);
    const aspect=width/height,half=Math.max(3.5,4.7/aspect)/zoom;
    camera.left=-half*aspect;camera.right=half*aspect;camera.top=half;camera.bottom=-half;
    camera.updateProjectionMatrix();camera.updateMatrixWorld();
    for(const [key,station] of Object.entries(stations)){
      const [x,y]=station.stop_line_midpoint_xy_m, p=new T.Vector3(x+1.08,y,.50).project(camera);
      const button=document.querySelector('[data-pin="'+key+'"]');button.style.left=(50+50*p.x)+"%";button.style.top=(50-50*p.y)+"%";
    }
    $("mapHome").setAttribute("aria-pressed",String(normalView));$("mapPlan").setAttribute("aria-pressed",String(!normalView));
    canvas.dataset.run=lastRun;canvas.dataset.frame=String(index);canvas.dataset.camera=yaw.toFixed(3);
    return camera;
  };
}

function scoutDiagram(scout){
  const cable=scout.fixtures.cable, ramp=scout.fixtures.ramp.top_vertices_xz_m;
  $("scoutNote").textContent="A separate two-wheel inspection trial crossed a "+Math.round(scout.gap_m*1000)+" mm gap, a "+Math.round(cable.radius_m*1000)+" mm cable jacket and a "+Math.round(ramp[1][1]*1000)+" mm ramp crest on the way to the "+scout.station_x_m.toFixed(2)+" m station and back. Both recorded timesteps completed the round trip.";
  const canvas=$("scoutMap");
  const draw=()=>{
    const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio,2);if(!w||!h)return;
    canvas.width=w*dpr;canvas.height=h*dpr;const c=canvas.getContext("2d");c.scale(dpr,dpr);c.fillStyle="#e6e8df";c.fillRect(0,0,w,h);
    const x=v=>24+(w-48)*v/scout.station_x_m,base=h*.62;c.strokeStyle="#637269";c.lineWidth=3;c.beginPath();c.moveTo(x(0),base);c.lineTo(x(cable.x_m)-4,base);
    c.arc(x(cable.x_m),base,4,Math.PI,2*Math.PI);for(const [pos,z] of ramp)c.lineTo(x(pos),base-z*1000);c.lineTo(x(scout.station_x_m),base);c.stroke();
    c.fillStyle="#26372f";c.font="12px Segoe UI, sans-serif";c.fillText("Dispatch",x(0),base+22);c.textAlign="center";c.fillText("Cable",x(cable.x_m),base-13);c.fillText("Ramp",x(ramp[1][0]),base-20);c.textAlign="right";c.fillText("Inspection",w-18,base+22);
  };new ResizeObserver(draw).observe(canvas);draw();
}

function trafficDesk(records){
  if(!records.length)return;
  $("traffic").hidden=false;$("trafficLink").hidden=false;
  const rolling=records.find(r=>r.key==="rolling-pass"),hold=records.find(r=>r.key==="hold-release");
  if(rolling?.makespan_s!=null&&hold?.makespan_s!=null){const diff=hold.makespan_s-rolling.makespan_s;
    $("trafficComparison").textContent="Both carriers delivered in "+secs(rolling.makespan_s)+" with the rolling pass and "+secs(hold.makespan_s)+" with a reserved stop. "+(diff>0?secs(diff)+" saved on this encounter.":"");}
  const canvas=$("trafficMap"),picker=$("trafficCase"),slider=$("trafficTime");
  for(const r of records){const o=new Option(r.title,r.key);picker.add(o);}
  let record,t=0,start=null,raf=0;
  const video=$("bayVideo");let videoClock=0;
  $("bayStamp").textContent="Rolling pass / "+secs(rolling.closest_s);
  function halt(){video.pause();cancelAnimationFrame(videoClock);cancelAnimationFrame(raf);start=null;$("trafficPlay").textContent="▶ Play";}
  function draw(){
    if(!record)return;
    const i=idx({samples:record.rows},t),s=record.rows[i];
    const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio,2);if(!w||!h)return;
    canvas.width=w*dpr;canvas.height=h*dpr;const c=canvas.getContext("2d");c.scale(dpr,dpr);c.fillStyle="#e5e8e1";c.fillRect(0,0,w,h);
    const [minX,maxX,minY,maxY]=record.bounds;const scale=Math.min((w-52)/(maxX-minX+1.25),(h-18)/(maxY-minY+1.35));
    function pos(x,y){return [w*.5+(x-(maxX+minX)*.5)*scale,h*.5-(y-(maxY+minY)*.5)*scale];}
    for(const [offset,color] of [[1,"#065d5c"],[6,"#ae451d"]]){
      c.strokeStyle=color;c.lineWidth=2;c.beginPath();
      record.rows.forEach((p,j)=>{const pxy=pos(p[offset],p[offset+1]);if(j)c.lineTo(...pxy);else c.moveTo(...pxy);});c.stroke();
      const [px,py]=pos(s[offset],s[offset+1]);c.save();c.translate(px,py);c.rotate(-s[offset+2]);c.fillStyle=color;c.fillRect(-scale*.39,-scale*.24,scale*.78,scale*.48);c.fillStyle="white";c.fillRect(scale*.22,-scale*.17,scale*.06,scale*.34);c.restore();
    }
    $("trafficProof").textContent=JSON.stringify({run:record.run_id,receipt:record.receipt,sample:i+1,simulation_s:s[0],carrier_a:s[5],carrier_b:s[10],measured_envelope_clearance_m:s[11]},null,2);
    slider.value=t;$("trafficStamp").textContent=secs(s[0]);$("trafficStatus").textContent="Carrier A · "+s[5]+" · "+s[4].toFixed(2)+" m/s     /     Carrier B · "+s[10]+" · "+s[9].toFixed(2)+" m/s     /     Clearance "+s[11].toFixed(2)+" m. "+record.summary;
  }
  function choose(){halt();record=records.find(r=>r.key===picker.value);t=record.closest_s;slider.max=record.rows.at(-1)[0];$("bayMedia").hidden=record.key!=="rolling-pass";$("trafficMode").textContent=record.mode;draw();}
  function step(now){if(start===null)start=now-1000*t;t=Math.min(+slider.max,(now-start)/1000);draw();if(t>=+slider.max)halt();else raf=requestAnimationFrame(step);}
  picker.onchange=choose;slider.oninput=()=>{halt();t=+slider.value;draw();};
  $("trafficPlay").onclick=()=>{if(start!==null){halt();return;}if(t>=+slider.max)t=0;$("trafficPlay").textContent="Ⅱ Pause";raf=requestAnimationFrame(step);};
  $("bayClip").onclick=async()=>{
    if(!video.paused){halt();return;}halt();if(!video.src)video.src="data:video/mp4;base64,"+$("baySource").textContent.trim();
    video.currentTime=0;await video.play();
  };
  function filmed(){const sequence=data.bay_camera.sequence;
    const frame=sequence[Math.min(sequence.length-1,Math.floor(video.currentTime*25+.000001))];
    t=frame.time_s;$("bayStamp").textContent="Rolling pass / "+secs(t);draw();if(!video.paused)videoClock=requestAnimationFrame(filmed);}
  video.onplay=()=>{videoClock=requestAnimationFrame(filmed);$("bayClip").textContent="Ⅱ Pause camera";};
  video.onpause=()=>{$("bayClip").textContent="▶ Replay the encounter";};
  document.addEventListener("visibilitychange",()=>{if(document.hidden)halt();});new ResizeObserver(draw).observe(canvas);choose();
}
