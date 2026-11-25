/* The cargo route and the Scout fixture have separate physical coordinate frames. */
function factoryFloor({T,scene,canvas,stations,redraw}){
  const survey=new T.OrthographicCamera(-9,9,7,-7,.05,90);survey.up.set(0,0,1);
  const aisle=new T.PerspectiveCamera(36,1,.035,80);aisle.up.set(0,0,1);
  let camera=survey,eye=false,cell=false;
  let yaw=-1.14,elevation=.86,zoom=1,focused=false,top=false,drag,lastRun,route;
  const look=new T.Vector3(),dir=new T.Vector3(),v=new T.Vector3();
  factoryHall(T,scene,data.scout,{inspection:false});
  const scoutLayer=new T.Group();scene.add(scoutLayer);
  const scout=factoryScout(T,scoutLayer,data.scout);
  const anchors=factoryStationAnchors(data.handoffs);
  const annex=data.floor_plan.expansion;
  const packingMesh=buildPackingAnnex(T,scene,annex);
  canvas.dataset.packingFixtures=JSON.stringify(packingMesh.userData.fixtureIds);
  canvas.dataset.packingInstances=packingMesh.userData.instanceCount;
  const hallBounds=packingFloorBounds(annex);
  let lastArea;
  const lineMaterial=new T.MeshBasicMaterial({color:0x04645c});
  function reset(focus,plan=false){focused=focus;top=plan;eye=false;cell=false;yaw=focus&&mapJob==="scout"?-.168:-1.14;elevation=plan?1.567:focus&&mapJob==="scout"?.21:.86;zoom=1;redraw();}
  $("mapHome").onclick=()=>reset(false);$("mapFocus").onclick=()=>reset(true);$("mapPlan").onclick=()=>reset(false,true);
  $("mapAisle").onclick=()=>{
    cell=false;eye=true;focused=false;top=false;zoom=1;
    if(mapJob==="packing"){yaw=-.24;elevation=.10;}
    else if(mapJob==="scout"){yaw=Math.PI;elevation=.20;}
    else{yaw=.988;elevation=.276;}
    redraw();
  };
  $("mapCell").onclick=()=>{
    select(data.runs.find(r=>r.run_id===data.handoffs.find(h=>h.key==="conveyor").arrival),true);time=run.event_s;
    cell=true;eye=true;focused=false;top=false;zoom=1;yaw=-1.981;elevation=.470;redraw();
  };
  canvas.addEventListener("pointerdown",e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);});
  canvas.addEventListener("pointermove",e=>{
    if(!drag)return;top=false;yaw-=(e.clientX-drag[0])*.009;elevation=Math.max(eye||focused&&mapJob==="scout"?.06:.26,Math.min(1.55,elevation+(e.clientY-drag[1])*.008));
    drag=[e.clientX,e.clientY];redraw();
  });
  for(const type of ["pointerup","pointercancel","lostpointercapture"])canvas.addEventListener(type,()=>{drag=null;});
  canvas.addEventListener("keydown",e=>{
    const keys={ArrowLeft:()=>yaw-=.14,ArrowRight:()=>yaw+=.14,ArrowUp:()=>zoom=Math.min(2.8,zoom+.15),ArrowDown:()=>zoom=Math.max(.70,zoom-.15),Home:()=>reset(false)};
    if(keys[e.key]){e.preventDefault();keys[e.key]();redraw();}
  });
  function marker(el,x,y,z){
    v.set(x,y,z).project(camera);el.style.left=(50+50*v.x)+"%";el.style.top=(50-50*v.y)+"%";
    el.style.visibility=Math.abs(v.x)>.94||Math.abs(v.y)>.94||Math.abs(v.z)>1?"hidden":"visible";
  }
  return (run,index,width,height)=>{
    const inspection=mapJob==="scout",planning=mapJob==="packing",s=stations[run.station];
    if(lastArea!==mapJob){
      if(planning){eye=false;focused=true;top=false;cell=false;yaw=-1.12;elevation=.76;zoom=1;}
      if(lastArea==="packing"&&!planning){eye=false;focused=false;top=false;cell=false;yaw=-1.14;elevation=.86;zoom=1;}
      lastArea=mapJob;
    }
    if(lastRun!==run.run_id){
      if(route){scene.remove(route);route.geometry.dispose();}
      const pts=run.samples.map(row=>new T.Vector3(row[fields.x],row[fields.y],.026)).filter((q,j,arr)=>!j||q.distanceToSquared(arr[j-1])>1e-12);
      if(pts.length>1){
        const path=new T.CurvePath();for(let j=1;j<pts.length;j++)path.add(new T.LineCurve3(pts[j-1],pts[j]));
        route=new T.Mesh(new T.TubeGeometry(path,Math.min(240,pts.length),.018,6,false),lineMaterial);scene.add(route);
      }
      lastRun=run.run_id;
    }
    if(route)route.visible=!inspection&&!planning;
    scoutLayer.visible=!planning;
    const sample=scout(scoutTime,inspection);
    const scoutDetail=focused&&inspection&&!top;
    const perspective=eye||scoutDetail;
    camera=perspective?aisle:survey;
    if(planning&&(focused||eye)){
      if(eye)look.set(...annex.entry_xy_m,annex.clear_height_m*.43);
      else look.set((annex.bounds_xy_m[0]+annex.bounds_xy_m[1])/2,(annex.bounds_xy_m[2]+annex.bounds_xy_m[3])/2,.74);
    }
    else if(cell)look.set(8.38,6.27,.68);
    else if(eye && inspection){const p=data.scout.frames[sample.index][1][0];look.set(-5+p[0],-1.23+p[1],p[2]+.085);}
    else if(eye){const base=run.poses[index][1][0];look.set(base[0]-.20,base[1],run.profile==="low_centered"?.27:.41);}
    else if(focused&&inspection){const p=data.scout.frames[sample.index][1][0];look.set(-5+p[0],-1.23+p[1],p[2]+.035);}
    else if(focused)look.set(s.stop_line_midpoint_xy_m[0]-.70,s.stop_line_midpoint_xy_m[1]-.55,.28);
    else look.set((hallBounds[0]+hallBounds[1])/2,(hallBounds[2]+hallBounds[3])/2,.65);
    dir.set(Math.cos(elevation)*Math.cos(yaw),Math.cos(elevation)*Math.sin(yaw),Math.sin(elevation));
    camera.position.copy(look).addScaledVector(dir,scoutDetail?.43/zoom:eye?(planning?5.1:cell?2.249:inspection?.98:2.45)/zoom:32);camera.lookAt(look);
    const aspect=width/height;
    camera.updateMatrixWorld();
    let extent=inspection?Math.max(.26,.55/aspect):Math.max(1.7,2.8/aspect);
    if(!eye&&(!focused||planning)){const [xmin,xmax,ymin,ymax]=focused?annex.bounds_xy_m:hallBounds;
      extent=0;for(const x of [xmin,xmax])for(const y of [ymin,ymax])for(const z of [0,focused?2.15:3.4]){
      v.set(x,y,z).applyMatrix4(camera.matrixWorldInverse);extent=Math.max(extent,Math.abs(v.y),Math.abs(v.x)/aspect);
    }extent*=1.04;}
    const half=extent/zoom;
    if(perspective){camera.aspect=aspect;camera.fov=cell?47:scoutDetail?33:36;}
    else{camera.left=-half*aspect;camera.right=half*aspect;camera.top=half;camera.bottom=-half;}
    camera.updateProjectionMatrix();camera.updateMatrixWorld();
    // The camera right vector is horizontal in the Z-up orthographic plan.
    const pxPerMetre=width/(survey.right-survey.left),scaleBar=$("floorScale");
    const scale=[.1,.2,.5,1,2,5,10].find(m=>m*pxPerMetre>=49) || 10;
    scaleBar.hidden=perspective;
    scaleBar.style.width=(pxPerMetre*scale)+"px";scaleBar.textContent=scale+" m";
    for(const key of Object.keys(stations))marker(document.querySelector('[data-pin="'+key+'"]'),...anchors[key]);
    marker($("scoutPin"),...anchors.service);
    marker($("packingPin"),...annex.anchor_xyz_m);
    if(perspective){
      for(const pin of document.querySelectorAll("#mapLabels button")){
        if((pin.dataset.pin||pin.dataset.area)!==(planning?"packing":inspection?"service":run.station))pin.style.visibility="hidden";
      }
    }
    $("mapHome").setAttribute("aria-pressed",String(!eye&&!focused&&!top));$("mapPlan").setAttribute("aria-pressed",String(top));$("mapFocus").setAttribute("aria-pressed",String(focused));
    $("mapAisle").setAttribute("aria-pressed",String(eye&&!cell));
    $("mapCell").setAttribute("aria-pressed",String(cell));
    canvas.dataset.projection=perspective?"perspective":"orthographic";
    canvas.dataset.area=planning?"packing":inspection?"service":run.station;
    canvas.dataset.mode=planning?"layout-only":"recorded";
    canvas.dataset.worldBounds=JSON.stringify(hallBounds);canvas.dataset.cameraMode=cell?"machining":top?"plan":eye?"aisle":focused?"workcell":"whole";
    if(planning){delete canvas.dataset.run;delete canvas.dataset.frame;}
    else{canvas.dataset.run=inspection?data.scout.mission:lastRun;canvas.dataset.frame=String(inspection?sample.index:index);}
    canvas.dataset.camera=yaw.toFixed(3);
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

// Both longitudinal-speed traces share one signed scale and the same simulation clock.
function speedTimeline(canvas,seekIndex){
  const left=43,right=13,top=10,bottom=20,between=14;
  let layer,layout;
  function prepare(record,w,h,dpr){
    layer=document.createElement("canvas");layer.width=Math.round(w*dpr);layer.height=Math.round(h*dpr);
    const c=layer.getContext("2d");c.scale(dpr,dpr);
    const last=record.rows.at(-1)[0],laneHeight=(h-top-bottom-between)/2;
    let min=0,max=.25;
    record.rows.forEach((s,i)=>{
      min=Math.min(min,s[4],s[9]);max=Math.max(max,s[4],s[9],record.permits[i].a_cap_mps,record.permits[i].b_cap_mps);
    });
    min=Math.floor(min*4)/4;max=Math.ceil(max*4)/4;
    const x=time=>left+(w-left-right)*time/last;
    const y=(v,lane)=>top+lane*(laneHeight+between)+laneHeight*(max-v)/(max-min);
    c.fillStyle="#1c2826";c.fillRect(0,0,w,h);c.font="11px Consolas, monospace";
    for(const lane of [0,1]){
      const color=lane?"#66d6c6":"#ffac70";
      c.fillStyle=color;c.font="bold 12px system-ui";c.fillText(lane?"B":"A",2,y((min+max)/2,lane)+4);
      c.fillStyle="#b3c4bd";c.textAlign="right";c.font="10px Consolas, monospace";
      for(const v of [max,0]){
        const py=y(v,lane);c.fillText(String(v),left-5,py+3);
        c.beginPath();c.moveTo(left,py);c.lineTo(w-right,py);c.strokeStyle="#56655f";c.lineWidth=.8;c.stroke();
      }
      c.textAlign="left";
      function trace(value,stroke,dash,width){
        c.beginPath();record.rows.forEach((s,i)=>{
          const px=x(s[0]),py=y(value(s,i),lane);
          if(i)c.lineTo(px,py);else c.moveTo(px,py);
        });
        c.strokeStyle=stroke;c.lineWidth=width;c.setLineDash(dash);c.stroke();c.setLineDash([]);
      }
      trace((s)=>s[lane?9:4],color,[],2);
      trace((_,i)=>record.permits[i][lane?"b_cap_mps":"a_cap_mps"],"#d2ddd7",[4,4],1.25);
    }
    c.fillStyle="#bfcdc6";c.textAlign="left";c.fillText("0 s",left,h-4);
    c.textAlign="right";c.fillText(secs(last),w-right,h-4);
    layout={record,w,h,dpr,last,x,y};
  }
  function draw(record,index){
    const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio,2);
    if(!w||!h)return;
    if(!layout||layout.record!==record||w!==layout.w||h!==layout.h||dpr!==layout.dpr){
      prepare(record,w,h,dpr);canvas.width=layer.width;canvas.height=layer.height;
    }
    const c=canvas.getContext("2d");c.setTransform(dpr,0,0,dpr,0,0);
    c.drawImage(layer,0,0,w,h);
    const row=record.rows[index],px=layout.x(row[0]);
    c.strokeStyle="#fff1c7";c.lineWidth=1;c.beginPath();c.moveTo(px,top);c.lineTo(px,h-bottom+2);c.stroke();
    for(const lane of [0,1]){
      c.beginPath();c.arc(px,layout.y(row[lane?9:4],lane),3,0,Math.PI*2);
      c.fillStyle=lane?"#66d6c6":"#ffac70";c.fill();c.strokeStyle="#17221e";c.stroke();
    }
    canvas.setAttribute("aria-valuemax",layout.last);
    canvas.setAttribute("aria-valuenow",row[0]);
    canvas.setAttribute("aria-valuetext",secs(row[0])+", measured A "+row[4].toFixed(2)+", B "+row[9].toFixed(2)+" metres per second");
  }
  function pick(event){
    if(!layout)return;
    const fraction=Math.max(0,Math.min(1,(event.clientX-canvas.getBoundingClientRect().left-left)/(layout.w-left-right)));
    const rows=layout.record.rows,target=fraction*layout.last,i=idx({samples:rows},target);
    seekIndex(i<rows.length-1&&target-rows[i][0]>rows[i+1][0]-target?i+1:i);
  }
  canvas.onpointerdown=e=>{if(e.button!==0)return;canvas.setPointerCapture(e.pointerId);pick(e);};
  canvas.onpointermove=e=>{if(canvas.hasPointerCapture(e.pointerId))pick(e);};
  canvas.onkeydown=e=>{
    if(!layout)return;
    const rows=layout.record.rows,index=idx({samples:rows},Number(canvas.getAttribute("aria-valuenow")));
    const keys={ArrowLeft:index-1,ArrowDown:index-1,ArrowRight:index+1,ArrowUp:index+1,PageUp:index+10,PageDown:index-10,Home:0,End:rows.length-1};
    if(e.key in keys){e.preventDefault();seekIndex(Math.max(0,Math.min(rows.length-1,keys[e.key])));}
  };
  return draw;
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
  const jump=$("fleetEvent"),events=new Map(),chart=$("fleetTimeline"),plot=speedTimeline(chart,seekIndex);
  const explanations={ROLLING_PASS:"Rolling pass",YIELD_AT_BAY:"Yield at the passing bay",PRIORITY_CLEAR:"Priority carrier clear",BAY_BLOCKED:"Passing bay blocked"};
  const carriers=["fleetA","fleetB"].map(id=>{
    const box=$(id);
    return {box,fields:Object.fromEntries([...box.querySelectorAll("[data-field]")].map(el=>[el.dataset.field,el]))};
  });
  function seekIndex(index){halt();t=record.rows[index][0];showView("");draw();}
  function listEvents(){
    const permits=record.permits;
    const choices=[["reservation","First permit",0],
      ["zero-cap","First zero speed cap",permits.findIndex(p=>Math.min(p.a_cap_mps,p.b_cap_mps)===0)],
      ["clear","Priority carrier clear",permits.findIndex(p=>p.reason==="PRIORITY_CLEAR")],
      ["closest","Closest approach",idx({samples:record.rows},record.closest_s)]];
    events.clear();jump.replaceChildren(new Option("Select an event",""));
    for(const [key,label,index] of choices.filter(c=>c[2]>=0).sort((a,b)=>a[2]-b[2])){
      events.set(key,index);jump.add(new Option(label+" · "+secs(record.rows[index][0]),key));
    }
  }
  function readFleet(index,row,permit){
    const binding={run:record.run_id,seq:permit.seq,timeS:row[0]};
    for(const element of [$("fleetReadout"),canvas,chart])Object.assign(element.dataset,binding);
    const reason=$("fleetReason");reason.dataset.reason=permit.reason;reason.textContent=explanations[permit.reason]||permit.reason;
    $("fleetSample").textContent="QNX permit "+permit.seq+" · "+secs(row[0]);
    for(const [laneIndex,{box,fields}] of carriers.entries()){
      const [lane,action]=row[laneIndex?10:5].split("-");
      const hold=action==="yield",cap=laneIndex?permit.b_cap_mps:permit.a_cap_mps,speed=row[laneIndex?9:4];
      Object.assign(box.dataset,{lane,hold,capMps:cap,speedMps:speed});
      fields.lane.textContent=lane==="bay"?"Passing bay":"Main lane";fields.permit.textContent=hold?"Hold at line":"Proceed";
      fields.cap.textContent=cap.toFixed(2)+" m/s";fields.speed.textContent=speed.toFixed(2)+" m/s";
    }
    if(events.get(jump.value)!==index)jump.value=[...events].find(([,i])=>i===index)?.[0]||"";
    plot(record,index);
  }
  const video=$("bayVideo");let videoClock=0;
  const cameras=data.working_hall,plate=$("workingPlate"),buttons=[...$("workingViews").querySelectorAll("[data-bay-shot]")];
  const descriptions={hall:"Two loaded factory carriers approach one another in the passing aisle",
                      carriers:"Machined wheel assemblies and equipment cases of the two passing carriers"};
  let camera="";
  $("bayStamp").textContent="Rolling pass / "+secs(rolling.closest_s);
  function halt(){video.pause();cancelAnimationFrame(videoClock);cancelAnimationFrame(raf);start=null;$("trafficPlay").textContent="▶ Play";}
  function showView(key){
    camera=key;
    const photo=cameras.views[key],isRolling=record.key==="rolling-pass";
    $("workingViews").hidden=!isRolling;$("bayMedia").hidden=!isRolling||!key;
    plate.hidden=!photo;video.hidden=key!=="film";$("workingFull").hidden=!photo;
    for(const button of buttons)button.setAttribute("aria-pressed",String(button.dataset.bayShot===key));
    $("bayClip").setAttribute("aria-pressed",String(key==="film"));
    $("workingPermit").hidden=!photo;
    if(!photo)return;
    const url="data:image/jpeg;base64,"+$("workingPhoto-"+key).textContent.trim();
    plate.alt=descriptions[key];plate.src=url;plate.dataset.shot=key;
    $("workingFull").href=url;$("workingFull").download="LoadWise-"+key+"-"+photo.seq+".jpg";
    $("bayStamp").textContent="Recorded photograph · "+secs(photo.time_s)+" · sample "+photo.seq;
    const cmd=photo.native_reply.split(" ");
    $("workingPermit").textContent="QNX permit "+photo.seq+" · A: "+cmd[4]+" lane · B: "+cmd[5]+" lane · "+Number(cmd[9]).toFixed(2)+" / "+Number(cmd[10]).toFixed(2)+" m/s caps";
  }
  function photograph(key){
    halt();t=cameras.views[key].time_s;showView(key);draw();
  }
  function draw(){
    if(!record)return;
    const i=idx({samples:record.rows},t),s=record.rows[i];
    const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio,2);if(!w||!h)return;
    canvas.width=w*dpr;canvas.height=h*dpr;const c=canvas.getContext("2d");c.scale(dpr,dpr);c.fillStyle="#e5e8e1";c.fillRect(0,0,w,h);
    const [minX,maxX,minY,maxY]=record.bounds;const scale=Math.min((w-52)/(maxX-minX+1.25),(h-18)/(maxY-minY+1.35));
    function pos(x,y){return [w*.5+(x-(maxX+minX)*.5)*scale,h*.5-(y-(maxY+minY)*.5)*scale];}
    for(const [offset,color] of [[1,"#ae451d"],[6,"#065d5c"]]){
      c.strokeStyle=color;c.lineWidth=2;c.beginPath();
      record.rows.forEach((p,j)=>{const pxy=pos(p[offset],p[offset+1]);if(j)c.lineTo(...pxy);else c.moveTo(...pxy);});c.stroke();
      const [px,py]=pos(s[offset],s[offset+1]);c.save();c.translate(px,py);c.rotate(-s[offset+2]);c.fillStyle=color;c.fillRect(-scale*.39,-scale*.24,scale*.78,scale*.48);c.fillStyle="white";c.fillRect(scale*.22,-scale*.17,scale*.06,scale*.34);c.restore();
      c.font="bold 12px system-ui";c.textAlign="center";c.fillStyle=color;
      c.fillText(offset===1?"A":"B",px,offset===1?py-scale*.25-4:py+scale*.25+13);
    }
    const permit=record.permits[i];readFleet(i,s,permit);
    const proof={run:record.run_id,receipt:record.receipt,sample:permit.seq,simulation_s:s[0],carrier_a:s[5],carrier_b:s[10],measured_envelope_clearance_m:s[11],permit};
    if(cameras.views[camera]){
      const shot=cameras.views[camera];
      proof.native_reply=shot.native_reply;proof.physical_pose_sha256=shot.pose_sha256;proof.camera_sha256=shot.sha256;
    }
    $("trafficProof").textContent=JSON.stringify(proof,null,2);
    slider.value=s[0];slider.setAttribute("aria-valuetext",secs(s[0]));$("trafficStamp").textContent=secs(s[0]);$("trafficStatus").textContent="Measured clearance "+s[11].toFixed(2)+" m. "+record.summary;
  }
  function choose(){halt();record=records.find(r=>r.key===picker.value);listEvents();t=record.closest_s;slider.max=record.rows.at(-1)[0];$("trafficMode").textContent=record.mode;
    if(record.key==="rolling-pass")photograph("hall");else{showView("");draw();}}
  function step(now){if(start===null)start=now-1000*t;t=Math.min(+slider.max,(now-start)/1000);draw();if(t>=+slider.max)halt();else raf=requestAnimationFrame(step);}
  for(const button of buttons)button.onclick=()=>photograph(button.dataset.bayShot);
  jump.onchange=()=>{if(events.has(jump.value))seekIndex(events.get(jump.value));};
  picker.onchange=choose;slider.oninput=()=>{halt();t=+slider.value;showView("");draw();};
  $("trafficPlay").onclick=()=>{if(start!==null){halt();return;}halt();showView("");if(t>=+slider.max)t=0;$("trafficPlay").textContent="Ⅱ Pause";raf=requestAnimationFrame(step);};
  $("bayClip").onclick=async()=>{
    if(!video.paused){halt();return;}halt();showView("film");if(!video.src)video.src="data:video/mp4;base64,"+$("baySource").textContent.trim();
    video.currentTime=0;await video.play();
  };
  function filmed(){const sequence=data.bay_camera.sequence;
    const frame=sequence[Math.min(sequence.length-1,Math.floor(video.currentTime*25+.000001))];
    t=frame.time_s;$("bayStamp").textContent="Rolling pass / "+secs(t);draw();if(!video.paused)videoClock=requestAnimationFrame(filmed);}
  video.onplay=()=>{videoClock=requestAnimationFrame(filmed);$("bayClip").textContent="Ⅱ Pause camera";};
  video.onpause=()=>{$("bayClip").textContent="▶ Replay the encounter";};
  document.addEventListener("visibilitychange",()=>{if(document.hidden)halt();});
  const resize=new ResizeObserver(draw);resize.observe(canvas);resize.observe(chart);choose();
}
