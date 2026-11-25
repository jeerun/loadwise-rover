"use strict";
(async function gripStudy(){
  const el=id=>document.getElementById(id), film=el("film"), canvas=el("orbit");
  const bytes=id=>Uint8Array.from(atob(el(id).textContent.trim()),ch=>ch.charCodeAt(0));
  const unpack=id=>new Response(new Blob([bytes(id)]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
  const record=JSON.parse(await unpack("records"));
  const {frames,events,summary,media}=record;
  const industrial=record.kind==="industrial", pivot=industrial||record.kind==="pivot";
  const lengthScale=industrial?5:1;
  const massLabel=industrial?(record.mass_g/1000)+" kg":record.mass_g+" g";
  if(pivot){
    set("title",industrial?"Lifting a parts case":"Two arms, one loose part");
    if(industrial){
      el("studyScale").textContent="Floor-standing two-wheel machine. The separate service crossing tests the unloaded vehicle.";
      const showHinge=el("hingePhoto");showHinge.hidden=false;showHinge.onclick=()=>{
        stop();const camera=media.hinge_photo,uri="data:image/jpeg;base64,"+el("hingeImage").textContent.trim();
        el("fullPhoto").src=uri;el("savePhoto").href=uri;el("savePhoto").download="LoadWise-deck-hinges.jpg";
        set("photoFrame","Above-deck pivots · "+camera.width+" × "+camera.height+" · "+camera.time_s.toFixed(2)+" s · frame "+camera.seq);
        el("photograph").showModal();
      };
      el("payloadReview").hidden=false;
      for(const t of record.payload_trials){
        const tr=document.createElement("tr");
        for(const cell of [t.kg+" kg",(100*t.minimum_hold_clearance_m).toFixed(1)+" cm",t.peak_pitch_deg.toFixed(2)+"°",
          t.passed?"Placed back":"Incomplete · "+t.failed_gates.join(", ").replaceAll("_"," "),
          t.native?"Host + QNX 8.0":"Host reference"]){const td=document.createElement("td");td.textContent=cell;tr.append(td);}
        el("weights").append(tr);
      }
      el("otherStudy").href="Floor-Course.html";set("otherStudy","Inspect the cable and service ramp ↗");
      const fixture=record.geometry.links.find(link=>link.name==="source").visuals.find(v=>v.name==="support");
      const index=record.links.indexOf("source"),fixturePose=frames[0][2][index];
      const top=fixturePose[2]+fixture.pose[2]+fixture.size[2]/2;
      const title=document.querySelector(".title>p");
      title.textContent="A "+massLabel+" loose case starts on a "+Math.round(1000*top)+" mm work surface. Inspect how the opposed jaws lift it while the wheels balance the moving arms.";
    }
    const mechanisms=industrial?"lower shoulders, above-deck pivots, elbows, wrists and closing jaws":"shoulders, elbows, wrists and closing jaws";
    set("authority","QNX 8.0 issued the wheel torque at 100 Hz as the load moved relative to the axle. The host drove the "+mechanisms+" through finite torque and force limits.");
  }else{
    set("title","Transfer with guided hands");
    el("otherStudy").href="Scout-Grip.html";set("otherStudy","Watch the rotary arms pick up the part ↗");
  }
  if(media.editorial){
    const photo=el("detailPhoto");photo.hidden=false;photo.onclick=()=>{
      stop();const uri=industrial?film.poster:"data:image/jpeg;base64,"+el("editorial").textContent.trim();
      el("fullPhoto").src=uri;el("savePhoto").href=uri;el("savePhoto").download="LoadWise-Scout-pickup-4K.jpg";
      set("photoFrame",media.editorial.width+" × "+media.editorial.height+" · "+media.editorial.time_s.toFixed(2)+" s · frame "+media.editorial.seq);
      el("photograph").showModal();
    };
    el("closePhoto").onclick=()=>el("photograph").close();
  }
  const first=frames.findIndex(f=>f[1]===media.movie.first_seq), last=frames.findIndex(f=>f[1]===media.movie.last_seq);
  let frame=frames.findIndex(f=>f[1]===media.photo.seq), mode="film", playing=false, model, playStart=0, initialTime=0;
  let videoLoaded=false, cinemaUrl, scenePromise;
  const seek=el("time"), play=el("play");
  const trace=el("liftTrace"),ctx=trace.getContext("2d");
  const min=Math.min(0,...frames.map(f=>f[3])), max=Math.max(1,...frames.map(f=>f[3]));
  const bottom=Math.floor(min/5)*5,top=Math.ceil(max/5)*5;
  function plot(index){
    const width=Math.max(80,Math.round(trace.getBoundingClientRect().width)),height=80,scale=Math.min(devicePixelRatio||1,2);
    if(trace.width!==Math.round(width*scale)||trace.height!==Math.round(height*scale)){
      trace.width=Math.round(width*scale);trace.height=Math.round(height*scale);
    }
    ctx.setTransform(scale,0,0,scale,0,0);ctx.clearRect(0,0,width,height);
    const x=t=>34+(width-67)*(t-frames[0][0])/(frames.at(-1)[0]-frames[0][0]);
    const y=v=>8+(height-28)*(top-v)/(top-bottom);
    ctx.font="11px Arial";ctx.fillStyle="#485756";ctx.strokeStyle="#c9cbc1";ctx.lineWidth=1;
    for(const v of new Set([0,top])){ctx.beginPath();ctx.moveTo(32,y(v));ctx.lineTo(width-32,y(v));ctx.stroke();ctx.fillText(String(v),5,y(v)+3);}
    ctx.strokeStyle="#237969";ctx.lineWidth=2;ctx.beginPath();
    frames.forEach((f,i)=>i?ctx.lineTo(x(f[0]),y(f[3])):ctx.moveTo(x(f[0]),y(f[3])));ctx.stroke();
    const p=frames[index];ctx.fillStyle="#a84020";ctx.beginPath();ctx.arc(x(p[0]),y(p[3]),4,0,2*Math.PI);ctx.fill();
    ctx.fillStyle="#485756";ctx.fillText("0 s",32,height-2);ctx.textAlign="right";ctx.fillText(frames.at(-1)[0].toFixed(1)+" s",width-32,height-2);ctx.textAlign="left";
  }
  function set(id,value){el(id).textContent=value;}
  function atOrAfter(s){let a=0,b=frames.length-1;while(a<b){const m=(a+b)>>1;if(frames[m][0]+1e-8<s)a=m+1;else b=m;}return a;}
  function stamp(index){
    frame=Math.max(0,Math.min(frames.length-1,index)); const [s,seq,poses,gap,pitch,bits,tl,tr]=frames[frame];
    seek.value=frame;plot(frame);
    if(pivot){
      el("jointSheet").hidden=false;
      const rows=el("jointRows");rows.replaceChildren();
      const joints=industrial?["Lower shoulder","Above-deck pivot","Elbow","Wrist"]:["Shoulder","Elbow","Wrist"];
      joints.forEach((name,i)=>{
        const row=document.createElement("tr");
        for(const value of [name,frames[frame][8][i].toFixed(1)+"°",frames[frame][8][i+joints.length].toFixed(1)+"°"]){
          const cell=document.createElement("td");cell.textContent=value;row.append(cell);
        }
        rows.append(row);
      });
    }
    set("stamp",s.toFixed(2)+" s");set("clear",gap.toFixed(2)+" mm");set("pitch",pitch.toFixed(2)+"°");
    set("torque",industrial?tl.toFixed(2)+" / "+tr.toFixed(2)+" N·m":(1000*tl).toFixed(2)+" / "+(1000*tr).toFixed(2)+" mN·m");
    set("phase",(bits&8)?"Receiving shelf":(bits&4)?"Pickup support":(bits&3)===3?"Held in both hands":"Transfer");
    const ul=el("contacts");ul.replaceChildren();
    const channels=[[1,"Left hand"],[2,"Right hand"],[4,"Pickup support"]];
    if(!pivot)channels.push([8,"Receiving shelf"]);
    for(const [bit,name] of channels){
      const item=document.createElement("li");item.className=bits&bit?"engaged":"";item.textContent=(bits&bit?"● ":"○ ")+name;ul.appendChild(item);
    }
    el("stamp").dataset.seq=seq;el("stamp").dataset.bits=bits;
    if(mode==="orbit"&&model)model.pose(poses);
  }
  function stop(){playing=false;film.pause();play.textContent=mode==="film"?"Play pickup":"Play trial";}
  function loadFilm(){
    if(videoLoaded)return;
    cinemaUrl=URL.createObjectURL(new Blob([bytes("movie")],{type:"video/mp4"}));
    film.src=cinemaUrl;videoLoaded=true;
  }
  function seekFilm(index){
    loadFilm(); const seconds=(index-first)/media.movie.fps;
    if(film.readyState>=1)film.currentTime=seconds;
    else film.addEventListener("loadedmetadata",()=>{if(mode==="film")film.currentTime=(frame-first)/media.movie.fps;},{once:true});
  }
  function syncFilm(t){if(mode==="film")stamp(Math.min(last,first+Math.floor(t*media.movie.fps+1e-5)));}
  function videoTick(now,meta){if(playing&&mode==="film"){syncFilm(meta.mediaTime);film.requestVideoFrameCallback(videoTick);}}
  film.addEventListener("timeupdate",()=>{if(playing&&!film.requestVideoFrameCallback)syncFilm(film.currentTime);});
  film.addEventListener("ended",()=>{if(mode==="film"){stamp(last);stop();}});
  const problem=message=>{el("error").hidden=false;set("error",message);};
  film.addEventListener("error",()=>{stop();problem("This browser could not decode the film. Inspect in 3D to replay the recorded motion.");});
  function advance(now){
    if(!playing||mode!=="orbit")return;
    const t=initialTime+(now-playStart)/1000;
    if(t>=frames.at(-1)[0]){stamp(frames.length-1);stop();return;}
    const index=atOrAfter(t);
    stamp(frames[index][0]>t&&index>0?index-1:index);requestAnimationFrame(advance);
  }
  async function select(next,index){
    stop();mode=next;el("error").hidden=true;
    const orbit=next==="orbit";
    el("orbitTools").hidden=canvas.hidden=!orbit;film.hidden=orbit;
    el("filmMode").setAttribute("aria-pressed",String(!orbit));el("orbitMode").setAttribute("aria-pressed",String(orbit));
    seek.min=orbit?0:first;seek.max=orbit?frames.length-1:last;
    frame=Math.max(Number(seek.min),Math.min(Number(seek.max),index));
    stamp(frame);play.textContent=orbit?"Play trial":"Play pickup";
    if(orbit){
      try{scenePromise??=createInspection();model=await scenePromise;if(mode==="orbit")stamp(frame);}
      catch(error){scenePromise=null;problem("3D inspection unavailable. "+error.message);}
    }else if(videoLoaded||frame!==media.photo.seq-1){seekFilm(frame);}
  }
  play.onclick=async()=>{
    if(playing){stop();return;}
    if(mode==="film"){
      if(!videoLoaded||frame===last){stamp(first);seekFilm(first);}
      playing=true;play.textContent="Pause";
      try{await film.play();if(film.requestVideoFrameCallback)film.requestVideoFrameCallback(videoTick);}
      catch(error){stop();problem("Playback could not start. "+error.message);}
    }else{
      if(!model)return;
      if(frame===frames.length-1)stamp(0);
      playing=true;play.textContent="Pause";initialTime=frames[frame][0];playStart=performance.now();requestAnimationFrame(advance);
    }
  };
  seek.oninput=()=>{stop();stamp(+seek.value);if(mode==="film")seekFilm(frame);};
  el("filmMode").onclick=()=>select("film",Math.max(first,Math.min(last,frame)));
  el("orbitMode").onclick=()=>select("orbit",frame);
  const milestones=[["Both faces grip",events.first_grip],["Last pickup contact",events.last_source],["Raised part",media.photo.time_s],
    pivot?["Returned to support",events.returned]:["First shelf contact",events.first_receiver],["Final pose",frames.at(-1)[0]]];
  for(const [label,s] of milestones){
    const button=document.createElement("button"), timeTag=document.createElement("span");timeTag.className="evtTime";
    timeTag.textContent=s.toFixed(3)+" s";button.append(timeTag,label);
    button.title="Show first recorded pose at or after this instant";button.onclick=()=>select("orbit",atOrAfter(s));el("events").append(button);
  }
  if(pivot){
    const mm=1000*summary.minimum_hold_clearance_m;
    set("outcome","Both jaws held the loose "+massLabel+" part throughout the "+summary.hold_window_s.join("–")+" s hold. Its lowest point cleared the support by at least "+mm.toFixed(2)+" mm. The Scout reached "+summary.peak_pitch_deg.toFixed(2)+"° peak pitch and returned the part to the same support.");
  }else set("outcome","The "+record.mass_g+" g part cleared its pickup surface by at least "+(summary.minimum_lift_clearance_m*1000).toFixed(2)+" mm in the registered lift window. It travelled "+summary.net_specimen_transfer_m.toFixed(3)+" m and settled on the receiving shelf. The final withdrawal and rest criterion failed.");
  set("proof",[record.run_id,record.source,"Physics engine: Gazebo Sim 8 / DART","Solver step: "+(1000*record.step_s)+" ms","Guest: "+JSON.stringify(record.native.guest),"Native binary SHA-256: "+record.native.binary_sha256,"Native replies: "+record.native.commands,"Poses: "+frames.length+" frames, "+record.links.length+" links","Model: "+(pivot?"Rotary shoulders, elbows, wrists and opposed pads":"Guided hands with load-supporting ledges"),"Event buttons select the first available pose at or after the contact tick.","Source file SHA-256",...Object.entries(record.source_sha256).map(([p,h])=>p+"  "+h)].join("\n"));
  new ResizeObserver(()=>plot(frame)).observe(trace);
  await select("film",frame);play.disabled=seek.disabled=false;document.body.dataset.ready="true";
  window.addEventListener("pagehide",()=>{if(cinemaUrl)URL.revokeObjectURL(cinemaUrl);},{once:true});
  async function createInspection(){
    const source=await unpack("threeSource");
    const tag=document.createElement("script");tag.text=source;document.head.appendChild(tag);
    record.mechanism=JSON.parse(await unpack("mesh"));
    const T=window.THREE, renderer=new T.WebGLRenderer({canvas,antialias:true,powerPreference:"high-performance"});
    renderer.setPixelRatio(Math.min(devicePixelRatio||1,2));renderer.outputColorSpace=T.SRGBColorSpace;
    renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.1;renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
    const scene=new T.Scene();scene.background=new T.Color(0xabb2ae);scene.fog=new T.Fog(0xabb2ae,1.5*lengthScale,5*lengthScale);
    const light=new T.HemisphereLight(0xf1f5fe,0xa38d6c,1.65);scene.add(light);
    const sun=new T.DirectionalLight(0xffead5,3.3);sun.position.set(.45,-.52,1.2);
    sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);Object.assign(sun.shadow.camera,{left:-.3*lengthScale,right:.3*lengthScale,top:.3*lengthScale,bottom:-.3*lengthScale,near:.05,far:3*lengthScale});sun.shadow.normalBias=.0003;scene.add(sun,sun.target);
    const generator=new T.PMREMGenerator(renderer),env=generator.fromEquirectangular(factoryShopLight(T));generator.dispose();scene.environment=env.texture;
    const camera=new T.PerspectiveCamera(35,1,.002*lengthScale,7*lengthScale);camera.up.set(0,0,1);
    const cube=new T.BoxGeometry(1,1,1), sphere=new T.SphereGeometry(1,40,24), cylinder=new T.CylinderGeometry(1,1,1,64).rotateX(Math.PI/2),links={},sources={};
    for(const link of record.geometry.links){
      const group=new T.Group();group.name=link.name;links[link.name]=group;scene.add(group);
      const raw=new T.Group();sources[link.name]=raw;group.add(raw);
      for(const entry of link.visuals){
        const material=new T.MeshStandardMaterial({color:new T.Color(...entry.color.slice(0,3)),roughness:.68,metalness:.13});
        const threeMesh=new T.Mesh(entry.type==="sphere"?sphere:entry.type==="cylinder"?cylinder:cube,material);
        if(entry.type==="sphere")threeMesh.scale.setScalar(entry.radius);
        else if(entry.type==="cylinder")threeMesh.scale.set(entry.radius,entry.radius,entry.length);
        else threeMesh.scale.fromArray(entry.size);
        threeMesh.position.fromArray(entry.pose);threeMesh.quaternion.fromArray(entry.pose,3);threeMesh.castShadow=link.name!=="floor";threeMesh.receiveShadow=true;raw.add(threeMesh);
      }
    }
    const art=factoryGripperMechanism(T,links,record);
    const aim=new T.Vector3(), itemP=new T.Vector3();let azimuth=-1.07,elevation=.27,range=.44*lengthScale;
    const replaced=new Set(art.replacedLinks);let renderedWidth=0,renderedHeight=0;
    function draw(){
      if(!canvas.clientWidth||!canvas.clientHeight)return;
      if(renderedWidth!==canvas.clientWidth||renderedHeight!==canvas.clientHeight){
        renderedWidth=canvas.clientWidth;renderedHeight=canvas.clientHeight;
        renderer.setSize(renderedWidth,renderedHeight,false);
      }
      camera.aspect=canvas.clientWidth/canvas.clientHeight;camera.updateProjectionMatrix();
      const d=range*(camera.aspect<1.45?1.45/camera.aspect:1);
      camera.position.set(aim.x+d*Math.cos(azimuth)*Math.cos(elevation),aim.y+d*Math.sin(azimuth)*Math.cos(elevation),aim.z+d*Math.sin(elevation));
      camera.lookAt(aim);sun.position.set(aim.x+.45*lengthScale,aim.y-.52*lengthScale,1.2*lengthScale);sun.target.position.copy(aim);renderer.render(scene,camera);
    }
    function sourcesMode(){for(const root of art.roots)root.visible=!el("raw").checked;for(const [name,raw] of Object.entries(sources))raw.visible=el("raw").checked||!replaced.has(name);draw();}
    el("raw").onchange=sourcesMode;sourcesMode();el("resetView").onclick=()=>{azimuth=-1.07;elevation=.27;range=.44*lengthScale;draw();};
    let drag=null;canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY];};
    canvas.onpointermove=e=>{if(drag){azimuth-=(e.clientX-drag[0])*.009;elevation=Math.max(.08,Math.min(1.4,elevation+(e.clientY-drag[1])*.009));drag=[e.clientX,e.clientY];draw();}};
    canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;};canvas.addEventListener("wheel",e=>{e.preventDefault();range=Math.min(.9*lengthScale,Math.max(.24*lengthScale,range*Math.exp(e.deltaY*.001)));draw();},{passive:false});
    canvas.onkeydown=e=>{if(!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key))return;e.preventDefault();if(e.key==="ArrowLeft"||e.key==="ArrowRight")azimuth+=e.key==="ArrowLeft"?.12:-.12;else elevation=Math.min(1.4,Math.max(.08,elevation+(e.key==="ArrowUp"?.08:-.08)));draw();};
    new ResizeObserver(draw).observe(canvas);
    return {pose(poses){
      record.links.forEach((key,i)=>{links[key].position.fromArray(poses[i]);links[key].quaternion.fromArray(poses[i],3);});
      aim.copy(links.body.position);itemP.copy(links.specimen.position);aim.lerp(itemP,.45);aim.z=Math.max(.084*lengthScale,aim.z);draw();
    }};
  }
})().catch(error=>{const out=document.getElementById("error");out.hidden=false;out.textContent="The recording could not be opened. "+error.message;});
