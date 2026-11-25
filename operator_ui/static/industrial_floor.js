"use strict";
(() => {
  const get = id => document.getElementById(id);
  const run = JSON.parse(get("record").textContent);
  const frames = run.frames, surface = run.profile_xz_m;
  const {cable, ramp} = run.features;
  const photo = get("photo"), slider = get("time"), plot = get("plot");
  let frame = run.photo.frame, view = "elevation", animation = 0;
  const last = frames.at(-1);
  let scenePromise, scene;
  const overview=photo.src;
  let picture=run.photo;
  get("detail").onclick=()=>{
    stop();const close=picture===run.photo;picture=close?run.cable_photo:run.photo;
    photo.src=close?"data:image/jpeg;base64,"+get("cablePhoto").textContent.trim():overview;
    photo.alt=close?"Recorded close view of the Scout tires at the cable protector":"The Scout at the raised service deck";
    get("cameraInfo").textContent="Fixed camera · "+fmt(frames[picture.frame].t,2)+" s";
    get("detail").setAttribute("aria-pressed",close);get("detail").textContent=close?"Whole crossing":"Wheel at cable";showFrame(picture.frame);
  };
  const orbitToggle=get("orbitToggle");
  orbitToggle.onclick=async()=>{
    const orbit=get("orbitPanel").hidden;
    get("orbitPanel").hidden=!orbit;get("stationImage").hidden=orbit;get("full").hidden=orbit;get("detail").hidden=orbit;
    orbitToggle.setAttribute("aria-pressed",orbit);orbitToggle.textContent=orbit?"Station photograph":"Inspect in 3D";
    get("cameraInfo").textContent=orbit?"Recorded links · orbit camera":"Fixed camera · "+fmt(frames[picture.frame].t,2)+" s";
    if(orbit){try{scenePromise??=industrialFloorOrbit();scene=await scenePromise;scene.pose(frame);}
      catch(error){scenePromise=null;get("error").hidden=false;get("error").textContent="3D view unavailable. "+error.message;}}
  };
  const fmt = (v, decimals) => Number(v).toFixed(decimals);
  function label(text) {
    return text.replaceAll("::", " · ").replaceAll("_"," ");
  }
  function showFrame(index) {
    frame = Math.max(0,Math.min(frames.length-1,index));
    const f = frames[frame];
    slider.value=frame; get("clock").textContent=fmt(f.t,2)+" s";
    get("distance").textContent=fmt(f.x,3)+" m";get("height").textContent=fmt(f.z,3)+" m";
    get("pitch").textContent=fmt(f.pitch_deg,2)+"°";
    for(const side of ["left","right"])get(side).textContent=f[side].length ? f[side].map(label).join(", ") : "No recorded contact";
    plot.dataset.frame=frame;draw();if(scene&&!get("orbitPanel").hidden)scene.pose(frame);
  }
  function draw() {
    const width=plot.clientWidth,height=plot.clientHeight;
    if(!width||!height)return;
    const scale=Math.min(2,devicePixelRatio||1);
    plot.width=Math.round(width*scale);plot.height=Math.round(height*scale);
    const ctx=plot.getContext("2d");ctx.scale(scale,scale);
    const margin=width<550?27:45,right=width-margin;
    const maxX=Math.max(run.goal_x_m,...frames.map(f=>f.x),...surface.map(p=>p[0]))+.12;
    const minX=Math.min(-.13,...frames.map(f=>f.x));
    const x=v=>margin+(right-margin)*(v-minX)/(maxX-minX);
    const maxZ=Math.max(...frames.map(f=>f.z),...surface.map(p=>p[1]),.05)*1.32;
    const base=height*.79, z=v=>base-v/maxZ*(base-height*.12);
    const halfY=run.width_m*.70;
    const y=v=>height*.48-v/halfY*(height*.31);
    const f=frames[frame], plan=view==="plan";
    function line(points,color,width,close=false){
      ctx.beginPath();points.forEach(([a,b],i)=>i?ctx.lineTo(a,b):ctx.moveTo(a,b));ctx.lineWidth=width;
      if(close){ctx.closePath();ctx.fillStyle=color;ctx.fill();}else{ctx.strokeStyle=color;ctx.stroke();}
    }
    ctx.lineJoin="round";ctx.font="12px Segoe UI, sans-serif";ctx.textAlign="center";
    for(let s=0;s<maxX;s+=1){
      line([[x(s),height*.08],[x(s),height*.86]],"#c5cbc1",1);
      ctx.fillStyle="#44544e";ctx.fillText(s+" m",x(s),height-9);
    }
    if(plan){
      const ranges=[[cable.start_m,cable.end_m,"#cbac66"],[ramp.start_m,ramp.top_start_m,"#aab4ab"],[ramp.top_start_m,ramp.top_end_m,"#c1cabe"],[ramp.top_end_m,ramp.end_m,"#aab4ab"]];
      for(const [a,b,color] of ranges){ctx.fillStyle=color;ctx.fillRect(x(a),y(run.width_m/2),x(b)-x(a),y(-run.width_m/2)-y(run.width_m/2));}
      line([[x(cable.center_m),y(halfY)],[x(cable.center_m),y(-halfY)]],"#594f42",2);
      for(const side of [-1,1])line([[x(minX),y(side*run.width_m/2)],[x(maxX),y(side*run.width_m/2)]],"#8a9287",1);
    }else{
      const outline=[[x(minX),base],...surface.map(([s,h])=>[x(s),z(h)]),[x(maxX),base]];
      line([...outline,[x(maxX),base+5],[x(minX),base+5]],"#a2afa4",1,true);
      line(outline,"#66786d",2);
      line(surface.filter(([a])=>a>=cable.start_m&&a<=cable.end_m).map(([a,b])=>[x(a),z(b)]),"#b28735",4);
    }
    const points=frames.map(f=>[x(f.x),plan?y(f.y):z(f.z)]);
    line(points,"#43877b",1.7);
    const [px,py]=points[frame];
    line([[px,py+5],[px,plan?y(-run.width_m/2):base]],"#b34b24",1);
    ctx.fillStyle="#b8471a";ctx.beginPath();ctx.arc(px,py,5.2,0,2*Math.PI);ctx.fill();
    for(const [name,pos] of [["Cable",cable.center_m],["Deck",(ramp.top_start_m+ramp.top_end_m)/2]]){
      ctx.fillStyle="#31493e";ctx.fillText(name,x(pos),height*.095);
    }
    get("axisNote").textContent=plan ? "Top view · lateral axis enlarged" : "Side view · vertical axis enlarged";
  }
  function stop(){cancelAnimationFrame(animation);animation=0;get("play").textContent="Play crossing";}
  get("play").onclick=()=>{
    if(animation){stop();return;}
    if(frame===frames.length-1)showFrame(0);
    const initial=frames[frame].t,wall=performance.now();get("play").textContent="Pause";
    function tick(now){
      const time=initial+(now-wall)/1000;let next=frame;
      while(next<frames.length-1&&frames[next+1].t<=time)next++;
      if(next!==frame)showFrame(next);
      if(time>=last.t){stop();return;}animation=requestAnimationFrame(tick);
    }
    animation=requestAnimationFrame(tick);
  };
  slider.max=frames.length-1;slider.oninput=()=>{stop();showFrame(Number(slider.value));};
  for(const b of document.querySelectorAll("[data-view]"))b.onclick=()=>{
    view=b.dataset.view;for(const item of document.querySelectorAll("[data-view]"))item.setAttribute("aria-pressed",item===b);
    draw();
  };
  for(const event of run.waypoints){
    const b=document.createElement("button");b.type="button";b.textContent=event.name;
    b.onclick=()=>{stop();showFrame(event.frame);};get("waypoints").append(b);
  }
  const dimensions=[
    ["Clear deck width",fmt(run.width_m,2)+" m"],["Cable protector",Math.round(cable.rise_m*1000)+" mm"],
    ["Deck rise",Math.round(ramp.rise_m*1000)+" mm"],["Uphill grade",fmt(100*ramp.rise_m/(ramp.top_start_m-ramp.start_m),1)+"%"],
    ["Downhill grade",fmt(-100*ramp.rise_m/(ramp.end_m-ramp.top_end_m),1)+"%"]
  ];
  for(const [k,v] of dimensions){
    const group=document.createElement("div"),dt=document.createElement("dt"),dd=document.createElement("dd");
    dt.textContent=k;dd.textContent=v;group.append(dt,dd);get("dimensions").append(group);
  }
  get("waypoints").title="First bilateral contact recorded in the preceding pose interval";
  get("mode").textContent=run.mode+" · Gazebo / DART";
  get("cameraInfo").textContent="Fixed camera · "+fmt(frames[run.photo.frame].t,2)+" s";
  get("full").onclick=()=>{stop();get("fullPhoto").src=photo.src;get("lightTitle").textContent=picture.width+" × "+picture.height+" · "+get("cameraInfo").textContent;get("lightbox").showModal();};
  get("close").onclick=()=>get("lightbox").close();
  get("verification").textContent=run.verification;
  get("source").textContent=JSON.stringify({model:run.model,run_id:run.run_id,step_s:run.step_s,gates:run.gates,archive:run.archive,photo_sha256:run.photo.sha256},null,2);
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
  const native=run.native_course,nrows=native.samples,nslider=get("nativeSeek"),nplot=get("nativePlot");
  const limit=Math.max(...nrows.map(r=>Math.abs(r[2])),.01);
  nslider.max=nrows.length-1;nslider.value=nrows.findIndex(r=>Math.abs(r[2])===limit);
  function nativeFrame(){
    const row=nrows[nslider.valueAsNumber],w=nplot.clientWidth,h=nplot.clientHeight,dpr=Math.min(2,devicePixelRatio||1);
    if(!w||!h)return;
    nplot.width=Math.round(w*dpr);nplot.height=Math.round(h*dpr);const c=nplot.getContext("2d");c.scale(dpr,dpr);
    const x=t=>38+(w-50)*t/nrows.at(-1)[0],y=v=>h/2-v/limit*(h*.36);
    c.font="11px Consolas,monospace";c.fillStyle="#536457";c.strokeStyle="#c9cec3";
    for(const value of [-limit,0,limit]){c.beginPath();c.moveTo(36,y(value));c.lineTo(w-9,y(value));c.stroke();c.fillText(value.toFixed(1),2,y(value)+3);}
    c.strokeStyle="#256b66";c.lineWidth=1.65;c.beginPath();for(const [i,s] of nrows.entries()){if(i)c.lineTo(x(s[0]),y(s[2]));else c.moveTo(x(s[0]),y(s[2]));}c.stroke();
    c.strokeStyle="#ad5026";c.beginPath();c.moveTo(x(row[0]),3);c.lineTo(x(row[0]),h-8);c.stroke();
    for(const [id,text] of Object.entries({nativeTick:"#"+row[1],nativeTime:fmt(row[0],2)+" s",nativeTorque:fmt(row[2],3)+" N·m",
       nativeX:fmt(row[3],3)+" m",nativePitch:fmt(row[4],2)+"°",nativeRTT:fmt(row[5],2)+" ms"}))get(id).textContent=text;
  }
  get("nativeMode").textContent=native.guest.system+" "+native.guest.release+" · "+nrows.length.toLocaleString("en-US")+" decisions";
  get("nativeSource").textContent=JSON.stringify({run:native.run_id,source:native.source,elf_sha256:native.sha256,guest_ipc_ns:native.ipc,gates:native.gates},null,2);
  nslider.oninput=nativeFrame;nplot.onclick=e=>{const rect=nplot.getBoundingClientRect();nslider.value=Math.max(0,Math.min(nrows.length-1,Math.round((e.clientX-rect.left-38)/(rect.width-50)*(nrows.length-1))));nativeFrame();};
  new ResizeObserver(nativeFrame).observe(nplot);nativeFrame();
  new ResizeObserver(draw).observe(plot);showFrame(frame);document.body.dataset.ready="true";
})();
