(async()=>{
  const el=id=>document.getElementById(id);
  async function unpack(id){
    const b=Uint8Array.from(atob(el(id).textContent.trim()),c=>c.charCodeAt(0));
    return new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
  }
  const records=JSON.parse(await unpack("records"));
  let trial,camera,mode="impact",i=0,playing=false,last=0,start=0,in3D=true,inCamera=false,original=false,stage;
  const selectors={impact:el("impactTab"),steps:el("stepsTab"),push:el("pushTab"),hop:el("hopTab")};
  const names={"active-1ms":"Closed cradle · active struts","active-0p5ms":"Closed cradle · finer timestep","off-1ms":"Closed cradle · struts held folded",
    "open-1ms":"Aft wall removed · active struts","native-10mm":"10 mm risers · QNX wheel control","10mm-1ms":"10 mm risers · host reference","20mm-1ms":"20 mm risers","contact-ablation":"Aft contact disabled · matched mass",
    "push-active-1ms":"Opposed powered struts","push-active-0p5ms":"Opposed struts · finer timestep","push-off-1ms":"Folded struts · control",
    "hop-active-1ms":"Linear feet · powered","hop-active-0p5ms":"Linear feet · finer timestep","hop-off-1ms":"Linear feet · launch disabled",
    "hop-qnx":"Linear feet · QNX wheel control"};
  const phases={armed:"Balance armed",trip:"Balance tripped",fallen:"Settled on floor",deploy:"Extend struts",catch:"Wheel catch",
    recovered:"Upright hold",retract:"Retract struts",hold:"Hold"};
  const nice=k=>k.replaceAll("_"," ").replace(/^./,v=>v.toUpperCase());
  const title=k=>names[k]||(k.includes("ablation")?"Cradle contact disabled":nice(k));
  const fixed=(v,d)=>(Math.abs(v)<.5*10**(-d)?0:v).toFixed(d);
  const units=(v,d,u)=>v==null?"—":fixed(v,d)+" "+u;
  const phasesOf=v=>phases[v]||nice(v);
  const row=(parent,k,v)=>{let div=document.createElement("div"),dt=document.createElement("dt"),dd=document.createElement("dd");
    dt.textContent=k;dd.textContent=v;div.append(dt,dd);parent.append(div);};
  function fitting(c){
    const box=c.getBoundingClientRect(),ratio=Math.min(devicePixelRatio||1,2);
    if(c.width!==Math.round(box.width*ratio)||c.height!==Math.round(box.height*ratio)){
      c.width=Math.round(box.width*ratio);c.height=Math.round(box.height*ratio);
    }
    const ctx=c.getContext("2d");ctx.setTransform(ratio,0,0,ratio,0,0);
    return [ctx,box.width,box.height];
  }
  function rotate(p,v){
    const [x,y,z]=v,[a,b,c,d]=p.slice(3);
    const ux=2*(b*z-c*y),uy=2*(c*x-a*z),uz=2*(a*y-b*x);
    return [p[0]+x+d*ux+b*uz-c*uy,p[1]+y+d*uy+c*ux-a*uz,p[2]+z+d*uz+a*uy-b*ux];
  }
  function section(f){
    if(el("section").hidden)return;
    const [ctx,w,h]=fitting(el("section"));
    const poses=f.at(-1),coords=Object.fromEntries(trial.links.map((k,j)=>[k,poses[j]]));
    const cx=coords.body[0]+(mode==="impact"?.08:.12),scale=Math.min(w/2.8,h/1.06),base=h*.83;
    const mx=x=>w*.5+(x-cx)*scale,my=z=>base-z*scale;
    ctx.fillStyle="#e2e5da";ctx.fillRect(0,0,w,h);
    ctx.fillStyle="#d1d6c8";ctx.fillRect(0,base,w,h-base);
    ctx.lineWidth=1;ctx.strokeStyle="#bec6b6";ctx.fillStyle="#536054";ctx.font="11px Consolas,monospace";
    for(let x=Math.floor((cx-w/(2*scale))*4)/4;x<cx+w/(2*scale);x+=.25){
      ctx.beginPath();ctx.moveTo(mx(x),12);ctx.lineTo(mx(x),base+5);ctx.stroke();
      if(Number.isInteger(x*2))ctx.fillText(x.toFixed(1)+" m",mx(x)+3,base+17);
    }
    ctx.strokeStyle="#63705f";ctx.beginPath();ctx.moveTo(0,base);ctx.lineTo(w,base);ctx.stroke();
    if(trial.profile){
      ctx.fillStyle="#89958b";ctx.beginPath();ctx.moveTo(mx(trial.profile[0][0]),base);
      trial.profile.forEach(p=>ctx.lineTo(mx(p[0]),my(p[1])));ctx.lineTo(mx(trial.profile.at(-1)[0]),base);ctx.fill();
    }
    const colors={body:"#44554e",specimen:"#e49a3c",bumper_cart:"#8c9790",left:"#202e29",left_lever:"#338477",
      upper_l:"#6b7d70",lower_l:"#697a70",wrist_l:"#55685c",pad_l:"#34483e",left_foot:"#467f70"};
    const ordered=["bumper_cart","upper_l","lower_l","wrist_l","pad_l","body","left","left_lever","left_foot","specimen"];
    for(const name of ordered){
      const mesh=trial.geometry.find(x=>x.name===name);if(!mesh)continue;
      for(const v of mesh.visuals){
        if(v.name.includes("keeper_left")||v.name.includes("keeper_right"))continue;
        ctx.strokeStyle="#20342d";ctx.fillStyle=v.name.startsWith("keeper")?"#839285":colors[name];ctx.lineWidth=1.2;
        if(v.type==="box"){
          let all=[];
          for(const x of [-.5,.5])for(const y of [-.5,.5])for(const z of [-.5,.5]){
            const p=rotate(coords[name],rotate(v.pose,[x*v.size[0],y*v.size[1],z*v.size[2]]));all.push([mx(p[0]),my(p[2])]);
          }
          all.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
          function half(points){const poly=[];for(const p of points){while(poly.length>=2){const a=poly.at(-2),b=poly.at(-1);
            if((b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])>1e-7)break;poly.pop();}poly.push(p);}return poly.slice(0,-1);}
          const hull=[...half(all),...half(all.reverse())];ctx.beginPath();hull.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.closePath();ctx.fill();ctx.stroke();
        }else{
          const p=rotate(coords[name],v.pose.slice(0,3));ctx.beginPath();ctx.arc(mx(p[0]),my(p[2]),v.radius*scale,0,Math.PI*2);ctx.fill();ctx.stroke();
          if(name==="left"){ctx.fillStyle="#a2aba0";ctx.beginPath();ctx.arc(mx(p[0]),my(p[2]),.045*scale,0,Math.PI*2);ctx.fill();}
        }
      }
    }
    if(mode==="hop"&&f[3]>.003){
      const x=mx(coords.body[0]+.24),low=my(0),high=my(f[3]);
      ctx.strokeStyle="#246450";ctx.fillStyle="#214e40";ctx.lineWidth=1.5;
      ctx.beginPath();ctx.moveTo(x,low);ctx.lineTo(x,high);
      for(const y of [low,high]){ctx.moveTo(x-4,y);ctx.lineTo(x+4,y);}ctx.stroke();
      ctx.font="bold 12px Consolas,monospace";ctx.fillText((f[3]*1000).toFixed(1)+" mm",x+7,(low+high)/2+3);
    }
    ctx.fillStyle="#425347";ctx.font="11px Consolas,monospace";ctx.fillText("X / Z   ·   metres",12,18);
  }
  function trend(){
    const [c,w,h]=fitting(el("trend"));c.clearRect(0,0,w,h);
    const hop=mode==="hop";
    const angles=hop?trial.signal.map(s=>s[1]*1000):trial.frames.map(f=>f[2]),max=Math.max(10,...angles.map(Math.abs));
    const mid=hop?h*.83:h*.5;
    const x=j=>36+(w-41)*j/Math.max(1,angles.length-1),y=a=>mid-a/max*(h*(hop?.68:.4));
    const index=hop?Math.round(trial.frames[i][0]/.002)-1:i;
    c.font="10px Consolas,monospace";c.fillStyle="#bdcabe";c.fillText(hop?"0 mm":"0°",0,mid+3);
    if(hop){c.fillStyle="#2f5549";for(const [a,b] of trial.summary.full_vehicle_airborne_intervals_s){
      const l=x(Math.round(a/.002)-1),r=x(Math.round(b/.002)-1);c.fillRect(l,0,r-l,h);}}
    c.strokeStyle="#56655a";c.beginPath();c.moveTo(28,mid);c.lineTo(w,mid);c.stroke();
    c.strokeStyle="#80c9b8";c.lineWidth=2;c.beginPath();angles.forEach((a,j)=>j?c.lineTo(x(j),y(a)):c.moveTo(x(j),y(a)));c.stroke();
    c.strokeStyle="#edb474";c.lineWidth=1;c.beginPath();c.moveTo(x(index),2);c.lineTo(x(index),h-2);c.stroke();
    c.fillStyle="#edb474";c.beginPath();c.arc(x(index),y(angles[index]),3.4,0,Math.PI*2);c.fill();
  }
  function paint(){
    if(!trial)return;
    const f=trial.frames[i],r=trial.route?.[i],s=trial.summary;
    el("time").value=i;el("clock").textContent=f[0].toFixed(2)+" s";el("stamp").textContent="S"+String(f[1]).padStart(3,"0");el("stamp").dataset.seq=f[1];
    const isUpright=s.continuous_qualified_upright_from_s!=null&&f[0]>=s.continuous_qualified_upright_from_s;
    el("phase").textContent=mode==="impact"?(isUpright?"Upright hold":phasesOf(f[4])):mode==="steps"?"Axle at "+r.x.toFixed(2)+" m":
      mode==="hop"?(s.full_vehicle_airborne_intervals_s.some(([a,b])=>a<=f[0]&&f[0]<=b)?"Airborne":nice(f[4])):"Measured strut effort";
    const dl=el("metrics");dl.replaceChildren();
    row(dl,"Body pitch",units(f[2],1,"°"));
    if(mode==="impact"){
      row(dl,"Case clearance · 10 ms min",units(f[3]*1000,1,"mm"));row(dl,"Struts L / R",f.slice(5,7).map(v=>fixed(v*180/Math.PI,1)+"°").join(" / "));
      row(dl,"Wheel torque",units(f[7],2,"Nm"));row(dl,"Cart speed",units(f[8],2,"m/s"));
    }else if(mode==="steps"){
      row(dl,"Axle height",units(r.z*1000,1,"mm"));row(dl,"Left / right tire gap",[r.left_surface_gap_m,r.right_surface_gap_m].map(v=>fixed(v*1000,2)).join(" / ")+" mm");
      row(dl,"Tire contacts",[(r.left||[]).join("+")||"none",(r.right||[]).join("+")||"none"].join(" / "));
      row(dl,"Flight ≥ 20 ms",s.airborne_20ms?"Observed":"None observed");
    }else if(mode==="push"){
      row(dl,"Lower tire gap",units(f[3]*1000,3,"mm"));row(dl,"Strut tip gap",units(f[4]*1000,2,"mm"));
      row(dl,"Peak strut torque",units(f[5],2,"Nm"));row(dl,"Peak shaft power",units(f[6],1,"W"));
      row(dl,"Whole-machine flight",s.whole_machine_airborne?"Observed":"None observed");
    }else{
      const mask=trial.signal[Math.round(f[0]/.002)-1][2];
      const contact=["L tire","R tire","L shoe","R shoe","Other"].filter((_,j)=>mask&(1<<j));
      row(dl,"Whole-machine gap",units(f[3]*1000,1,"mm"));row(dl,"Floor contact · 2 ms",contact.join(", ")||"None");
      row(dl,"Foot stroke · L / R",f[5].map(x=>fixed(x*1000,0)).join(" / ")+" mm");
      row(dl,"Foot force · L / R",f[6].map(x=>fixed(x,0)).join(" / ")+" N");
      row(dl,"Shaft power · L / R",f[7].map(x=>fixed(x,0)).join(" / ")+" W");
      if(trial.wheel){
        const [,torque,coast]=trial.wheel[Math.round(f[0]/.01)-1];
        row(dl,"QNX torque · each wheel",units(torque,2,"Nm")+(coast?" · coast":""));
      }
    }
    if(in3D&&stage)stage.position(trial,f);else section(f);trend();
  }
  function pause(){playing=false;el("play").textContent="Play";}
  const film=records.self_right_film,player=el("selfRightPlayer"),filmDialog=el("recoveryFilm");
  const filmStages=[
    ["Cart approach",0],["Cart impact",film.events_s.impact_s],["Fallen",film.events_s.first_settled_fall_s],
    ["Struts on floor",records.camera.time_s],["Wheel catch",film.events_s.first_wheel_catch_s],
    ["Upright hold",film.events_s.continuous_qualified_upright_from_s],
  ];
  const filmIndex=()=>Math.min(film.frame_count-1,Math.floor(player.currentTime*film.fps+1e-7));
  function reportFilm(){
    const stamp=(filmIndex()+1)/film.fps;
    const name=filmStages.filter(([,t])=>t<=stamp+1e-8).at(-1)[0];
    const mask=film.floor_contact_bits[filmIndex()], feet=((mask&1)?1:0)+((mask&2)?1:0);
    el("filmState").textContent=name+" · "+stamp.toFixed(2)+" s · "+feet+"/2 struts touching";
    el("filmState").dataset.seq=String(filmIndex()+1);
  }
  function showFilm(play){
    pause();
    if(!player.getAttribute("src")){
      const bytes=Uint8Array.from(atob(el("selfRightFile").textContent.trim()),v=>v.charCodeAt(0));
      player.src=URL.createObjectURL(new Blob([bytes],{type:"video/mp4"}));
      player.preload="auto";player.load();
    }
    if(!filmDialog.open)filmDialog.showModal();
    if(play)player.play().catch(()=>{});
  }
  for(const [label,t] of filmStages){
    const b=document.createElement("button");b.type="button";b.textContent=label;
    b.onclick=()=>{player.pause();player.currentTime=Math.max(0,Math.ceil(t*film.fps-1e-8)-1)/film.fps+.0001;};
    el("filmEvents").append(b);
  }
  player.ontimeupdate=reportFilm;player.onseeked=reportFilm;player.onloadedmetadata=reportFilm;
  el("closeFilm").onclick=()=>filmDialog.close();filmDialog.onclose=()=>player.pause();
  function go(index){i=Math.max(0,Math.min(trial.frames.length-1,index));paint();}
  function jump(t){
    pause();if(inCamera)view(!el("space").disabled);let j=trial.frames.findIndex(f=>f[0]>=t-1e-7);go(j<0?trial.frames.length-1:j);
  }
  function events(){
    const s=trial.summary,items=mode==="impact"?[["Cart impact",s.impact_s],["Fallen",s.first_settled_fall_s],["Wheel catch",s.first_wheel_catch_s],
      ["Upright hold",s.continuous_qualified_upright_from_s]]:mode==="steps"?[["First riser",s.first_surface_contact_s["left.up_1"]],
      ["Crest",s.first_surface_contact_s["left.top_3"]],["Descent",s.first_surface_contact_s["left.down_2"]]]:mode==="hop"?
      [["Push",s.first_drive_s],["Takeoff",s.full_vehicle_airborne_intervals_s[0]?.[0]],
       ["Peak clearance",s.apex_time_s],["Landing",s.full_vehicle_airborne_intervals_s.at(-1)?.[1]]]:
      [["Peak shaft power",trial.frames.reduce((p,f)=>f[6]>p[6]?f:p)[0]],
       ["Peak torque",trial.frames.reduce((p,f)=>f[5]>p[5]?f:p)[0]]];
    items.push(["End",trial.frames.at(-1)[0]]);
    el("events").replaceChildren();
    for(const [text,time] of items){if(time==null)continue;const b=document.createElement("button");b.type="button";b.textContent=text;b.onclick=()=>jump(time);el("events").append(b);}
    if(camera?.sequence){const b=document.createElement("button");b.type="button";b.textContent="Photo sequence ↗";b.onclick=()=>openPhoto(true);el("events").append(b);}
    if(mode==="impact"&&trial.run_id===film.run_id){
      const b=document.createElement("button");b.type="button";b.id="watchSelfRight";
      b.textContent="Watch self-righting";b.onclick=()=>showFilm(true);el("events").append(b);
    }
    if(mode==="hop"&&document.getElementById("finishReview")){
      const b=document.createElement("button");b.type="button";b.textContent="Finish inspection";
      b.onclick=()=>{const target=el("finishReview");if(target.tagName==="DETAILS")target.open=true;target.scrollIntoView({block:"start"});};el("events").append(b);
    }
    if(mode==="hop"&&!trial.native&&records.trials["hop-qnx"]){
      const b=document.createElement("button");b.type="button";b.textContent="QNX wheel trace";
      b.onclick=()=>select("hop-qnx");el("events").append(b);
    }
  }
  function select(k){
    pause();trial=records.trials[k];i=0;el("time").max=trial.frames.length-1;el("label").textContent=title(k);el("gates").replaceChildren();
    for(const [name,v] of Object.entries(trial.gates)){
      let tag=document.createElement("span");tag.className=v?"passed":"failed";
      tag.textContent=(v?"✓ ":"× ")+nice(name);tag.title=v?"Measured criterion met":"Measured criterion missed";el("gates").append(tag);
    }
    const s=trial.summary;
    el("interpret").textContent=mode==="impact"?(s.continuous_qualified_upright_from_s!=null?
      "Stable upright from "+s.continuous_qualified_upright_from_s.toFixed(2)+" s. Peak tilt "+s.max_abs_tilt_deg.toFixed(1)+"°.":
      "Peak tilt "+s.max_abs_tilt_deg.toFixed(1)+"°. Final pitch "+s.final_pitch_deg.toFixed(1)+"°."):
      mode==="steps"?"Highest tread "+(s.total_ascent_m*1000).toFixed(0)+" mm. Final axle position "+s.final_x_m.toFixed(3)+" m of the 4.50 m route.":
      mode==="push"?"Peak shaft power "+s.max_measured_strut_power_w.toFixed(1)+" W. Both wheels finished on the floor.":
      "Maximum whole-machine clearance "+(s.max_minimum_whole_machine_gap_m*1000).toFixed(1)+" mm. Qualified flight "+(s.longest_full_vehicle_airborne_s*1000).toFixed(0)+" ms.";
    if(mode==="impact"&&!trial.gates.contained)el("interpret").textContent+=" The case left the cradle and touched the floor.";
    el("method").textContent=mode==="impact"?"The cart contacts the vehicle under finite drive force. A free 1 kg case rides in the transport cradle. The two empty gripping arms remain open. Separate powered ground struts recover the machine. Each control changes the retainer or recovery actuator. Colored case and translucent panels aid inspection.":"The empty 70.164 kg vehicle crosses three steps up and three down under wheel torque. A flight requires both tires above 2 mm and zero contact of every link for 20 ms continuously. Floor geometry and motor limits are shared by both threshold trials.";
    if(mode==="push")el("method").textContent="Opposed powered struts attempt a push-off on the unloaded, balancing Scout. Each strut is limited to 145 Nm and 350 W. Flight requires all vehicle colliders above 2 mm and no positive floor contact for 20 ms. Peak values in the summary use the finer control stream; event buttons seek to the nearest recorded visual peaks.";
    if(mode==="hop")el("method").textContent="A separate 79.844 kg unloaded Scout has two vertical prismatic feet. Each has 185 mm stroke, a 1,100 N effort rating and an 850 W mechanical power ceiling. The tested drive request is 750 N per foot. The drop-line chart shows the nearest point on any collider to the floor at 500 Hz. Shading marks qualified contact-free intervals; the pose view uses the actual 25 Hz samples. The folded-strut and threshold trials use different mechanisms.";
    if(mode==="impact")el("method").textContent+=" Impact requires cart-to-body contact and at least 0.45 m/s approach speed. Fallen requires at least 75° tilt, floor contact and 0.16 s settled. Contained requires keeper contact, no floor impact, at least 5 mm ground clearance and at most 3 mm envelope excursion. Recovered requires strut contact and a stable final interval on both tires. The matched-mass diagnostic removes only the aft plate contact; the original mass, center of mass and inertia remain in that trial.";
    if(mode==="hop"&&trial.native)el("method").textContent+=" The QNX guest sets both wheel torques at 100 Hz of simulation time. It commands zero torque when the measured tire gap exceeds 2 mm. The host controls both linear feet and the launch schedule.";
    const proof=el("proof");proof.replaceChildren();row(proof,"Producer",trial.native?trial.native.owner+" · Gazebo / DART":"HOST REFERENCE · Gazebo / DART");row(proof,"Run",trial.run_id);row(proof,"Physics step",units(1000*trial.step_s,1,"ms"));row(proof,"Samples",String(trial.frames.length));row(proof,"Source",trial.source);row(proof,"Receipt SHA-256",trial.receipt_sha256);
    if(trial.native){row(proof,"Native replies applied to both wheels",String(trial.native.commands));row(proof,"Host round-trip median",units(trial.native.rtt_p50_ms,3,"ms"));}
    if(trial.wheel){row(proof,"QNX zero-torque orders above 2 mm",String(trial.native.coast));row(proof,"Linear feet","Host force control");row(proof,"Guest receipt SHA-256",trial.native.receipt_sha256);}
    el("sourceMode").textContent=trial.native?"Recorded QNX control":"Recorded host simulation";
    el("trial").value=k;camera=records.cameras[k];events();
    el("plotTitle").textContent=mode==="hop"?"Floor clearance":"Chassis pitch";
    el("trend").setAttribute("aria-label",mode==="hop"?"Lowest collider height above the floor at 500 Hz. Shaded intervals indicate qualified flight.":"Pitch angle over simulation time and current sample");
    const havePhoto=!!camera;el("cameraButton").hidden=!havePhoto;
    if(havePhoto)photo();else view(!el("space").disabled);
  }
  function switchMode(m){
    mode=m;Object.entries(selectors).forEach(([k,b])=>b.setAttribute("aria-pressed",k===mode));
    const keys=Object.keys(records.trials).filter(k=>records.trials[k].kind===mode);
    el("trial").replaceChildren(...keys.map(k=>new Option(title(k),k)));
    el("intro").textContent=m==="impact"?"A 32 kg cart strikes the two-wheel Scout. Follow the loose case and ground-contact struts through the fall.":"Three rising treads, three descending edges and a fixed 24 Nm wheel limit. Inspect which crossing completed and whether either trial left the ground.";
    if(m==="push")el("intro").textContent="Two powered struts press against the floor. Inspect measured tire clearance, shaft power and whole-vehicle contact during the attempted launch.";
    if(m==="hop")el("intro").textContent="Two vertical feet push the unloaded Scout off the floor. Follow takeoff, the recorded clearance peak and the two-wheel landing.";
    select(keys[0]);
  }
  function view(three){inCamera=false;in3D=three;el("space").setAttribute("aria-pressed",three);el("side").setAttribute("aria-pressed",!three);
    el("cameraButton").setAttribute("aria-pressed",false);el("cameraImage").hidden=el("fullPhoto").hidden=true;
    el("stage").hidden=!three;el("section").hidden=three;el("sourceShape").hidden=!three;paint();}
  function photo(){pause();inCamera=true;in3D=false;el("cameraImage").hidden=el("fullPhoto").hidden=false;
    el("stage").hidden=el("section").hidden=el("sourceShape").hidden=true;
    el("cameraButton").setAttribute("aria-pressed",true);el("space").setAttribute("aria-pressed",false);el("side").setAttribute("aria-pressed",false);
    const img=el("cameraImage");img.src="data:image/jpeg;base64,"+el(camera.id).textContent.trim();
    img.alt=mode==="hop"?"Measured Scout near the top of its powered flight":"The two recovery struts brace the recorded Scout against the factory floor";
    el("photoTitle").textContent=mode==="hop"?"Linear-foot flight · recorded trial":"Ground-contact struts · recorded trial";go(camera.seq-1);}
  function animate(now){if(!playing)return;const sec=start+(now-last)/1000;
    let j=i;while(j+1<trial.frames.length&&trial.frames[j+1][0]<=sec)j++;
    if(j!==i)go(j);if(j===trial.frames.length-1){pause();return;}requestAnimationFrame(animate);}
  Object.entries(selectors).forEach(([k,b])=>b.onclick=()=>switchMode(k));
  el("trial").onchange=e=>select(e.target.value);
  el("space").onclick=()=>view(true);el("side").onclick=()=>view(false);el("cameraButton").onclick=photo;
  function openPhoto(strip){
    pause();el("nativePhoto").src=strip?"data:image/jpeg;base64,"+el(camera.sequence.id).textContent.trim():el("cameraImage").src;
    el("photoTitle").textContent=strip?"Linear-foot launch sequence":mode==="hop"?"Linear-foot flight":"Recovery strut contact";
    el("nativePhoto").alt=strip?"Three matching source poses during push-off, flight and landing":"Full-resolution "+el("photoTitle").textContent.toLowerCase();
    el("nativePhoto").parentElement.classList.remove("native");el("photoScale").setAttribute("aria-pressed",false);
    const panel=el("stripFrames");panel.hidden=!strip;panel.replaceChildren();
    if(strip)camera.sequence.frames.forEach((f,index)=>{const b=document.createElement("button");b.type="button";
      b.textContent=["Push","Flight","Landing"][index]+" · "+f.time_s.toFixed(2)+" s";
      b.onclick=()=>{el("photoDialog").close();view(!el("space").disabled);go(f.seq-1);};panel.append(b);});
    el("photoDialog").showModal();
  }
  el("fullPhoto").onclick=()=>openPhoto(false);
  el("photoScale").onclick=()=>{const value=el("nativePhoto").parentElement.classList.toggle("native");el("photoScale").setAttribute("aria-pressed",value);};
  el("closePhoto").onclick=()=>el("photoDialog").close();
  el("sourceShape").onclick=()=>{original=!original;el("sourceShape").setAttribute("aria-pressed",original);stage?.original(original);};
  el("time").oninput=e=>{const j=Number(e.target.value);pause();if(inCamera)view(!el("space").disabled);go(j);};el("start").onclick=()=>{pause();if(inCamera)view(!el("space").disabled);go(0);};
  el("play").onclick=()=>{if(playing){pause();return;}if(inCamera){view(!el("space").disabled);go(0);}if(i===trial.frames.length-1)go(0);start=trial.frames[i][0];last=performance.now();playing=true;el("play").textContent="Pause";requestAnimationFrame(animate);};
  new ResizeObserver(()=>{if(trial)paint();}).observe(el("trend"));
  const initial=location.hash.slice(1);
  if(initial==="hop-qnx"&&records.trials[initial]){switchMode("hop");select(initial);}
  else if(initial==="finishReview")switchMode("hop");
  else switchMode(Object.hasOwn(selectors,initial)?initial:"impact");
  if(initial==="self-right")showFilm(false);
  window.addEventListener("hashchange",()=>{
    if(location.hash!=="#self-right"||filmDialog.open)return;
    switchMode("impact");showFilm(false);
  });
  try{stage=await recoveryStage(unpack,records);paint();}
  catch(err){el("space").disabled=true;el("space").title="3D unavailable on this browser";if(!inCamera)view(false);console.warn("Using the side elevation:",err.message);}
  document.body.dataset.ready="true";
})().catch(e=>{document.getElementById("error").hidden=false;document.getElementById("error").textContent=e.message;});
