(async function main() {
  const $=id=>document.getElementById(id), drawing=$("drawing"), ctx=drawing.getContext("2d");
  const binary=Uint8Array.from(atob($("record").textContent.trim()),c=>c.charCodeAt(0));
  const data=await new Response(new Blob([binary]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
  const {site,shippingF}=data, stations=site.stations, roadY=shippingF.door.center_xy_m[1];
  const gateX=site.shared.portal_x_m, bounds=shippingF.upstream_bounds_xy_m;
  const route=site.segments.flatMap(seg=>{
    if(seg.kind==="line")return [seg.start_xy_m,seg.end_xy_m];
    return Array.from({length:49},(_,i)=>{
      const a=seg.start_bearing_rad+seg.sweep_rad*i/48;
      return [seg.center_xy_m[0]+seg.radius_m*Math.cos(a),seg.center_xy_m[1]+seg.radius_m*Math.sin(a)];
    });
  });
  let trial,index=0,view="plan",follow=false,renderer,scene,camera,rig,playing=false,raf,wall0,sim0;
  let optical;
  let marks={};
  const guide=[];let guided=false;
  if(data.optics){
    const v=data.optics.guide.views;
    guide.push(["See why it brakes",v.brake.tick,"QNX calls for a stop. The vehicle is still moving.","brake"],
      ["See it stop",v.stop.tick,"The vehicle is stationary. The pallet stays aboard.","stop"],
      ["See the restart",v.restart.tick,"The doorway is clear. QNX allows the vehicle to move.","restart"],
      ["See the delivery",v.delivery.tick,"The vehicle is in the shipping bay. QNX permits the handoff.","delivery"]);
  }
  function nextEvent(){return guide.find(event=>event[1]>index);}
  function drawPlan(f,w,h) {
    const xmin=bounds[0],xmax=shippingF.bounds_xy_m[1],ymin=bounds[2],ymax=bounds[3];
    const margin=w<500?10:25,unit=Math.min((w-2*margin)/(xmax-xmin),(h-54)/(ymax-ymin));
    const X=v=>(w-(xmax-xmin)*unit)/2+(v-xmin)*unit;
    const Y=v=>(h-(ymax-ymin)*unit)/2+(ymax-v)*unit;
    const rect=(x,y,a,b,fill,stroke)=>{
      if(fill){ctx.fillStyle=fill;ctx.fillRect(X(x),Y(y+b),a*unit,b*unit);}
      if(stroke){ctx.lineWidth=1;ctx.strokeStyle=stroke;ctx.strokeRect(X(x),Y(y+b),a*unit,b*unit);}
    };
    const line=(pts,color,width=1,dash=[])=>{
      ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.beginPath();
      pts.forEach(([x,y],i)=>i?ctx.lineTo(X(x),Y(y)):ctx.moveTo(X(x),Y(y)));ctx.stroke();ctx.setLineDash([]);
    };
    const label=(s,x,y,color,align="left",size=12)=>{
      ctx.fillStyle=color;ctx.textAlign=align;ctx.font="600 "+(w<500?Math.max(9,size-2):size)+"px ui-monospace, monospace";
      ctx.fillText(s,X(x),Y(y));ctx.textAlign="left";
    };
    ctx.fillStyle="#1a3035";ctx.fillRect(0,0,w,h);
    rect(xmin,ymin,xmax-xmin,ymax-ymin,"#284146","#69807d");
    for(let xx=Math.ceil(xmin);xx<xmax;xx++)line([[xx,ymin],[xx,ymax]],"#324b4e");
    for(let yy=Math.ceil(ymin);yy<ymax;yy++)line([[xmin,yy],[xmax,yy]],"#324b4e");
    for(const road of data.roads){
      const xs=road.ends.map(p=>p[0]),lo=Math.max(xmin,Math.min(...xs)),hi=Math.min(xmax,Math.max(...xs));
      rect(lo,roadY-road.width_m/2,hi-lo,road.width_m,"#49605f");
      for(const side of [-1,1])line([[lo,roadY+side*road.width_m/2],[hi,roadY+side*road.width_m/2]],"#82988d",1);
    }
    for(const m of shippingF.fixtures){
      const [px,py]=m.center_xy_m,[a,b]=m.size_m;
      rect(px-a/2,py-b/2,a,b,m.kind==="pallet"?"#705e49":"#526b66","#819284");
      if(m.kind==="rack"||m.kind==="roller")for(let dx=-a/2+.28;dx<a/2;dx+=.42)
        line([[px+dx,py-b/2],[px+dx,py+b/2]],"#344c49",1);
    }
    const halfGate=shippingF.door.clear_width_m/2;
    line([[gateX,ymin],[gateX,roadY-halfGate]],"#b5bca8",3);line([[gateX,roadY+halfGate],[gateX,ymax]],"#b5bca8",3);
    if(f.occupied)line([[gateX,roadY-halfGate],[gateX,roadY+halfGate]],"#ef9a62",5);
    label("OUTBOUND  /  E",xmin+.7,ymax-1.15,"#d7e3d1","left",15);
    label("SHIPPING  /  F",gateX+.68,ymax-1.15,"#d7e3d1","left",15);
    const [pw,ph]=site.pockets.size_xy_m;
    for(const [i,s] of stations.entries()){
      const [px,py]=s.xy_m;rect(px-pw/2,py-ph/2,pw,ph,"#255249","#9bc8ad");
      label(i?"Drop bay":"Pickup bay",px,py-ph/2-.55,"#c4e2c7","center",11);
    }
    line(route,"#a2dbc2",2.4,[4,3]);
    line([[site.shared.stop_x_m,roadY-.78],[site.shared.stop_x_m,roadY+.78]],"#f5c687",2);
    label(f.occupied?"Occupied":"Gate F",gateX-.3,roadY+2.25,f.occupied?"#ffc38d":"#e7dcbb","right",11);
    ctx.save();ctx.translate(X(f.x_m),Y(f.y_m));ctx.rotate(-f.yaw_rad);ctx.scale(unit,-unit);
    const veh=site.vehicle;ctx.fillStyle="#d6e4d6";ctx.strokeStyle="#132b32";ctx.lineWidth=1.6/unit;
    ctx.fillRect(-veh.length_m/2,-veh.width_m/2,veh.length_m,veh.width_m);
    ctx.strokeRect(-veh.length_m/2,-veh.width_m/2,veh.length_m,veh.width_m);
    ctx.restore();ctx.save();ctx.translate(X(f.pallet_xyz_m[0]),Y(f.pallet_xyz_m[1]));ctx.rotate(-f.pallet_yaw_rad);
    ctx.scale(unit,-unit);const [a,b]=site.load.size_m;ctx.fillStyle="#f4b16e";ctx.strokeStyle="#243631";ctx.lineWidth=1/unit;
    ctx.fillRect(-a/2,-b/2,a,b);ctx.strokeRect(-a/2,-b/2,a,b);ctx.restore();
    line([[xmin+.7,ymin+.65],[xmin+2.7,ymin+.65]],"#c2cec1",2);
    label("2 m",xmin+3,ymin+.53,"#c2cec1","left",10);
  }
  function initStudio(){
    if(renderer)return;
    renderer=new THREE.WebGLRenderer({canvas:$("scene"),antialias:true});
    renderer.shadowMap.enabled=true;renderer.shadowMap.type=THREE.PCFSoftShadowMap;
    renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure=1.18;
    camera=new THREE.PerspectiveCamera(41,1,.04,135);camera.up.set(0,0,1);
    scene=new THREE.Scene();scene.background=new THREE.Color(0xa9b6b4);
    rig=buildGroundFreightMesh(THREE,scene,{site,shippingF,roads:data.roads,outbound:data.outbound});
  }
  function plot(){
    const fs=trial.frames,end=fs.at(-1).time_s-first(), max=site.control.max_speed_mps;
    $("chartMax").textContent=max.toFixed(1)+" m/s";
    $("chartFirst").textContent=first()+" s";$("chartLast").textContent=fs.at(-1).time_s.toFixed(2)+" s";
    for(const [id,k] of [["cmdline","command_m_s"],["speedline","v_m_s"]]){
      $(id).setAttribute("d",fs.map((f,i)=>(i?"L":"M")+(1000*(f.time_s-first())/Math.max(.001,end)).toFixed(1)+
        " "+(54-48*Math.abs(f[k])/max).toFixed(2)).join(" "));
    }
  }
  function first(){return trial.frames[0].time_s;}
  function paint(){
    const f=trial.frames[index],box=drawing.parentElement.getBoundingClientRect(),w=box.width,h=box.height,dpr=Math.min(devicePixelRatio||1,2);
    if(view==="studio"){
      rig.setFrame(f);renderer.setPixelRatio(dpr);renderer.setSize(w,h,false);camera.aspect=w/h;
      const cos=Math.cos(f.yaw_rad),sin=Math.sin(f.yaw_rad);
      const target=follow?new THREE.Vector3(f.x_m+.03*cos+.04*sin,f.y_m+.03*sin-.04*cos,.47):new THREE.Vector3(39.25,.38,.2);
      const offset=follow?new THREE.Vector3(1.28*cos+2.52*sin,1.28*sin-2.52*cos,.88):new THREE.Vector3(0,-13.8,16.8);
      camera.fov=follow?38:41;
      const fit=follow?Math.max(1,1.22/camera.aspect):Math.max(1,1.96/camera.aspect);
      camera.position.copy(target).add(offset.multiplyScalar(fit));camera.lookAt(target);camera.updateProjectionMatrix();
      renderer.render(scene,camera);
    }else if(view==="plan"){
      if(drawing.width!==Math.round(w*dpr)||drawing.height!==Math.round(h*dpr)){
        drawing.width=Math.round(w*dpr);drawing.height=Math.round(h*dpr);
      }
      ctx.setTransform(dpr,0,0,dpr,0,0);drawPlan(f,w,h);
    }
    $("clock").textContent=f.time_s.toFixed(2)+" s";$("scrub").value=f.time_s;
    $("decision").textContent="QNX · "+f.reason.replaceAll("_"," ").toLowerCase();
    const faults={closed_door:"The controller requires an open-door observation before the vehicle can pass.",
      unreserved:"The vehicle must have permission to use the shared aisle before it can depart.",
      stale:"The observation is older than the admitted interval. The native guest withholds motion.",
      unsecured:"A declared secure load is required for this journey."};
    $("explain").textContent=f.release_permit?"Stopped in the destination bay. The guest permits the handoff.":
      f.occupied?(f.v_m_s>0?"Traffic at the doorway. QNX has withdrawn the speed command and the vehicle is braking.":
        "The vehicle has stopped short of the doorway. QNX is holding the load until the crossing clears."):
      $("trial").value==="off_berth_load"?"Load acceptance requires the vehicle to be stopped inside the pickup bay.":
      faults[$("trial").value] || (f.reason==="TRAVEL"?(f.v_m_s===0?"The crossing is clear. QNX permits the vehicle to move again.":"The vehicle is carrying the pallet to Shipping F."):
        f.load_accepted?"QNX accepted the load in the pickup bay.":f.reason==="AWAIT_LOAD"?"The vehicle is waiting for its pallet.":"The vehicle is slowing for the delivery bay.");
    $("command").textContent=trial.replies[index];
    $("guide").hidden=!guide.length||$("trial").value!==data.optics?.case;
    if(!$("guide").hidden)$("guide").textContent=nextEvent()?.[0]||"Review the stop again";
    const step=guided&&guide.find(event=>event[1]===index);
    $("guideNote").hidden=!step;
    if(step)$("guideNote").textContent=step[2];
    $("approved").textContent=f.command_m_s.toFixed(2)+" m/s";$("speed").textContent=f.v_m_s.toFixed(2)+" m/s";
    $("mass").textContent=f.payload_kg.toFixed(0)+" kg";$("dist").textContent=f.s_m.toFixed(2)+" m";
    const t=1000*(f.time_s-first())/Math.max(.001,trial.frames.at(-1).time_s-first());
    $("cursor").setAttribute("d","M"+t+" 2V58");
    for(const k of ["pickup","crossing","delivery"]){$(k).disabled=marks[k]<0;$(k).setAttribute("aria-pressed",marks[k]===index);}
  }
  function pause(){playing=false;cancelAnimationFrame(raf);if(view==="capture")optical?.stop();$("play").textContent="Play run";}
  function seek(time){
    index=Math.min(trial.frames.length-1,Math.max(0,Math.round((time-first())/data.period)));paint();
  }
  function advance(wall){
    if(!playing)return;const t=sim0+(wall-wall0)/1000, end=trial.frames.at(-1).time_s;
    if(t>=end){pause();seek(end);return;}seek(t);raf=requestAnimationFrame(advance);
  }
  function select(){
    pause();guided=false;trial=data.cases[$("trial").value];index=0;marks=trial.marks;
    const eligible=!!data.optics && $("trial").value===data.optics.case;
    $("capture").disabled=!eligible;
    $("capture").title=eligible?"Isaac Sim rendering of this recorded trial":"Available for Traffic at the doorway";
    if(view==="capture"&&!eligible){showView("studio");}
    $("scrub").min=first();$("scrub").max=trial.frames.at(-1).time_s;$("scrub").step=data.period;
    $("road").textContent="Clear road when parked. The painted pickup bay clears the through lane by "+
      data.pocket_gaps_m[0].toFixed(2)+" m and the drop bay by "+data.pocket_gaps_m[1].toFixed(2)+
      " m. The vehicle reserves the shared route while travelling.";
    $("scope").textContent="A native QNX 8.0 guest made the recorded decisions. A finite host motion model followed the surveyed route on the level floor. The occupancy trial uses a scripted sensor input and an open-door input. Pickup and release are registered handoff events. The route study does not measure fork forces, tyre grip or movement of a second vehicle.";
    $("identity").textContent=[data.run_id+" / "+$("trial").value,"Archive: results/endurance-v2/ground-freight/",
      data.guest.system+" "+data.guest.release+" / "+data.guest.processor,"Guest executable: "+data.binary,
      "Site: "+data.hashes.site,"Report: "+data.hashes.report,"Native journal: "+data.hashes.wire].join("\n");plot();paint();
  }
  $("trial").onchange=()=>{select();if(view==="capture")optical.still("approach");};
  for(const k of ["pickup","crossing","delivery"])$(k).onclick=()=>{
    pause();if(view==="capture"){optical.still(k==="crossing"?"hold":k);return;}index=marks[k];paint();
  };
  $("scrub").oninput=e=>{
    pause();if(view==="capture"){optical.film(Math.round((+e.target.value-first())/data.period),false);return;}seek(+e.target.value);
  };
  $("guide").onclick=()=>{
    pause();guided=true;
    const event=nextEvent()||guide[0];
    if(view==="capture")optical.guide(event[3]);else{index=event[1];paint();}
  };
  $("play").onclick=()=>{if(playing){pause();return;}if(view==="capture"){optical.film(index,true);return;}if(index===trial.frames.length-1)index=0;
    playing=true;sim0=trial.frames[index].time_s;wall0=performance.now();$("play").textContent="Pause";raf=requestAnimationFrame(advance);};
  function showView(k,photo){
    pause();
    if(k==="studio"){try{initStudio();}catch(e){$("studio").disabled=true;$("studio").title=e.message;k="plan";}}
    view=k;drawing.hidden=view!=="plan";$("scene").hidden=$("lens").hidden=view!=="studio";
    optical?.enable(k==="capture");
    for(const id of ["plan","studio","capture"])$(id).setAttribute("aria-pressed",id===k);
    if(k==="capture"){
      const at=photo||Object.keys(data.optics.views).find(name=>data.optics.views[name].tick===index);
      const step=guide.find(event=>event[1]===index);
      if(at)optical.still(at);else if(step)optical.guide(step[3]);else optical.film(index,false);
    }else paint();
  }
  for(const k of ["plan","studio","capture"])$(k).onclick=()=>showView(k);
  $("lens").onclick=()=>{follow=!follow;$("lens").textContent=follow?"Show both bays":"Follow vehicle";paint();};
  window.groundFreightInspection=()=>({view,case_id:$("trial").value,frame_index:index,run_id:data.run_id,frame:trial.frames[index],
    mesh:view==="studio"?rig.inspection():null,optics:view==="capture"?optical.inspect():null});
  optical=createGroundFreightCamera(data.optics,tick=>{index=tick;paint();},
    active=>{playing=active;$("play").textContent=active?"Pause":"Play run";},
    msg=>{showView("studio");$("explain").textContent=msg+" · showing the recorded 3D floor.";});
  $("capture").hidden=!optical;
  if(optical)$("trial").value=data.optics.case;
  select();if(optical)showView("capture","approach");
  new ResizeObserver(()=>paint()).observe(drawing.parentElement);
})().catch(e=>{document.getElementById("decision").textContent="Could not open this record · "+e.message;console.error(e);});
