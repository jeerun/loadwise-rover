// Isometric cutaway of the optical warehouse with the measured cargo-rover trajectory.
window.loadwiseFloorMonitor = function (platform) {
  const dialog = document.createElement("dialog");
  dialog.className = "floor-monitor";
  dialog.setAttribute("aria-labelledby","floor-title");
  dialog.innerHTML = `<header class="fm-head"><button type="button" data-close aria-label="Back to warehouse">‹ <span>Warehouse</span></button>
    <h2 id="floor-title">Transfer aisle</h2><span class="fm-status">Recorded replay</span></header>
    <div class="fm-body"><section class="fm-stage" aria-label="Recorded mission viewer">
      <div class="fm-lens"><nav class="fm-angles" aria-label="View"><button data-angle="film">Camera</button><button data-angle="top">Floor plan</button><button data-angle="iso">Orbit</button><button data-angle="follow">Follow</button></nav></div>
      <div class="fm-window"><video class="fm-camera" muted playsinline preload="metadata" aria-label="Recorded warehouse camera"></video>
        <canvas class="fm-plan" aria-label="Floor plan with recorded path, dock and rover position" role="img" hidden></canvas>
        <div class="fm-scene" hidden></div><span class="fm-pin" hidden>Cargo rover</span></div>
      <div class="fm-transport"><button data-play>Play</button><input type="range" step="0.02" aria-label="Replay time"><output></output></div>
      <div class="fm-events" aria-label="Jump to a recorded event"></div>
      <small class="fm-run"></small></section>
    <aside><div class="fm-title"><h3>Drive log</h3><span class="fm-source">QNX 8.0 / Gazebo</span></div>
      <fieldset class="fm-heights"><legend>Platform</legend><button data-height="low">Low deck</button><button data-height="high">High deck</button></fieldset>
      <dl><div class="fm-primary"><dt>Approved by QNX</dt><dd class="fm-approved"></dd></div>
        <div class="fm-primary"><dt>Measured speed</dt><dd class="fm-measured"></dd></div>
        <div><dt>Deck height</dt><dd class="fm-deck"></dd></div><div><dt>Distance along route</dt><dd class="fm-distance"></dd></div></dl>
      <figure class="fm-trend"><figcaption>Speed <span>m/s</span></figcaption>
        <canvas aria-label="Measured speed and QNX approval over simulation time" role="img"></canvas>
        <div class="fm-legend"><i></i>Measured <i></i>QNX approved</div></figure></aside></div>`;
  document.body.append(dialog);
  const get = selector => dialog.querySelector(selector);
  const space = get(".fm-scene"), slider = get("input");
  let key = "high", at = 0, angle = "film", heading = -.78, frame = 0, start = 0, startAt = 0;
  let engine, scene, camera, rover, route, trackPart, tray, cargo, scissors, rearShelf, observer, warning;
  const trial = () => platform.trials[key];
  const video = get(".fm-camera"), plan = get(".fm-plan");
  let shownFilm = "", filmReady = false;
  function setFilm() {
    if (shownFilm === key) return;
    filmReady = false; shownFilm = key;
    video.poster = trial().media.poster;
    video.src = trial().media.src;
  }
  function alignFilm() {
    if (!filmReady || angle !== "film") return;
    const media = trial().media;
    const target = Math.max(0, Math.min(video.duration - .5 / media.fps,
      Math.round((at - media.first_sim_time_s) * media.fps) / media.fps));
    if (Math.abs(video.currentTime - target) > (frame ? .12 : .001)) video.currentTime = target;
  }
  video.addEventListener("loadedmetadata", () => { filmReady = true; alignFilm(); });
  video.addEventListener("error",()=>{if (dialog.open && angle==="film") { angle="top"; draw(); }});
  const beam = new THREE.BoxGeometry(1,1,1);
  const matrix = new THREE.Matrix4(), orientation = new THREE.Quaternion();
  const position = new THREE.Vector3(), size = new THREE.Vector3();
  const color = hex => new THREE.MeshStandardMaterial({color:hex,roughness:.70,metalness:.22});
  const palette = {RackSteel:0x39708b,BeamOrange:0xa85c33,BeamLip:0x79503c,Zinc:0x72899a,
    Hazard:0xc3894d,Tote:0x405d73,ToteRim:0x516e7f,WoodA:0x7c7369,WoodB:0x958676,WoodC:0x69665e,
    KraftA:0x9c8a75,KraftB:0xac9781,KraftC:0x807263,Label:0xbbc7c6,Tape:0xb4a68c};

  function box(parent, xyz, dims, tint) {
    const mesh = new THREE.Mesh(beam,color(tint));
    mesh.position.set(...xyz); mesh.scale.set(...dims); parent.add(mesh);
    return mesh;
  }
  function line(points, tint, opacity=1) {
    const coords = points.map(p=>new THREE.Vector3(...p));
    return new THREE.Line(new THREE.BufferGeometry().setFromPoints(coords),
      new THREE.LineBasicMaterial({color:tint,transparent:opacity<1,opacity}));
  }
  function setup() {
    try { engine = new THREE.WebGLRenderer({antialias:true,alpha:false}); }
    catch {
      warning=document.createElement("p"); warning.textContent="3D requires WebGL. The recorded instrument panel and mission events remain available.";
      space.append(warning); return;
    }
    engine.setClearColor(0x101d28);
    engine.setPixelRatio(Math.min(window.devicePixelRatio||1,2));
    space.append(engine.domElement);
    scene = new THREE.Scene();
    camera = new THREE.OrthographicCamera(-12,12,8,-8,.01,130);
    camera.up.set(0,0,1);
    scene.add(new THREE.AmbientLight(0xbbd4e7,1.35));
    const sunlight = new THREE.DirectionalLight(0xffe9cf,2.3);
    sunlight.position.set(-6,-9,15);scene.add(sunlight);
    box(scene,[-3.1,1.52,-.09],[33,13.8,.18],0x253744);
    for(let x=-19;x<=13;x++) scene.add(line([[x,-5.35,.006],[x,8.4,.006]],0x668296,.25));
    for(let y=-5;y<=8;y++) scene.add(line([[-19.6,y,.006],[13.4,y,.006]],0x668296,.25));
    rearShelf=new THREE.Group();scene.add(rearShelf);
    for(const [name,batches] of Object.entries(platform.hall.groups)) {
      for(const [finish,transforms] of Object.entries(batches)) {
        // The near row is cut at its bottom tier to keep the turn visible.
        const shown=name==="SouthRow"?transforms.filter(p=>p[2]<950):transforms;
        if(!shown.length) continue;
        const mesh=new THREE.InstancedMesh(beam,color(palette[finish]??0x667d89),shown.length);
        shown.forEach((p,i)=>{
          position.set(p[0]/1000,p[1]/1000,p[2]/1000);
          size.set(p[3]/1000,p[4]/1000,p[5]/1000);
          if(p.length>6) orientation.set(...p.slice(6)).normalize(); else orientation.identity();
          matrix.compose(position,orientation,size);mesh.setMatrixAt(i,matrix);
        });
        (name==="SouthRow"?rearShelf:scene).add(mesh);
      }
    }
    rover=new THREE.Group();scene.add(rover);
    box(rover,[0,0,.19],[.64,.4,.14],0x486578);
    for(const x of [-.34,.34]) for(const y of [-.22,.22]) {
      const tire=new THREE.Mesh(new THREE.CylinderGeometry(.08,.08,.052,16),color(0x17232d));
      tire.position.set(x,y,.08);rover.add(tire);
    }
    scissors=[];
    for(const y of [-.19,.065]) for(const sign of [-1,1]) for(const tier of [0,1]) {
      scissors.push({part:box(rover,[0,y,.3],[.32,.016,.023],0xa5b7b8),sign,tier});
    }
    tray=box(rover,[0,-.06,.364],[.48,.37,.032],0x428493);
    cargo=box(rover,[0,-.13,.46],[.38,.25,.16],0xeea74c);
    const ring=new THREE.Mesh(new THREE.RingGeometry(.52,.545,64),new THREE.MeshBasicMaterial({color:0xf9ba70,side:THREE.DoubleSide}));
    ring.position.z=.017;rover.add(ring);
    let down=null;
    const canvas=engine.domElement;
    canvas.addEventListener("pointerdown",e=>{if(angle!=="top"){down=[e.clientX,heading];canvas.setPointerCapture(e.pointerId);}});
    canvas.addEventListener("pointermove",e=>{if(down){heading=down[1]+(e.clientX-down[0])*.006;draw();}});
    canvas.addEventListener("lostpointercapture",()=>{down=null;});

  }
  function path() {
    if(!scene)return;
    for(const old of [route,trackPart])if(old){scene.remove(old);old.geometry.dispose();old.material.dispose();}
    const pts=trial().track.map(r=>[r[5],r[6],.045]);
    route=line(pts,0x6f8da0);trackPart=line(pts,0x68eeee);
    scene.add(route,trackPart);
  }
  function plotPlan(track, tick) {
    const width = plan.clientWidth, height = plan.clientHeight;
    if (!width || !height) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    if (plan.width !== Math.round(width*ratio) || plan.height !== Math.round(height*ratio)) {
      plan.width = Math.round(width*ratio); plan.height = Math.round(height*ratio);
    }
    const c = plan.getContext("2d");
    c.setTransform(ratio,0,0,ratio,0,0);
    const start = track[0], end = track.at(-1);
    const scale = Math.min((width-90)/(end[5]-start[5]+1.6),(height-80)/(end[6]-start[6]+1.5));
    const x = v => width/2+(v-(end[5]+start[5])/2)*scale;
    const y = v => height/2-(v-(end[6]+start[6])/2)*scale;
    c.fillStyle="#e9e8df"; c.fillRect(0,0,width,height);
    // Draw upright and beam footprints from the same warehouse as the orbit view.
    for (const group of ["NorthRow","SouthRow"]) {
      for (const m of ["BeamOrange","RackSteel"]) {
        c.fillStyle = m==="RackSteel" ? "#979d95" : "#c5c8be";
        for (const [a,b,,dx,dy] of platform.hall.groups[group][m]) {
          c.fillRect(x((a-dx/2)/1000),y((b+dy/2)/1000),dx*scale/1000,Math.max(1,dy*scale/1000));
        }
      }
    }
    function pathTo(last,color,dash) {
      c.beginPath(); c.moveTo(x(start[5]),y(start[6]));
      for (let i=1;i<=last;i++) c.lineTo(x(track[i][5]),y(track[i][6]));
      c.strokeStyle=color; c.lineWidth=2; c.setLineDash(dash); c.stroke(); c.setLineDash([]);
    }
    pathTo(track.length-1,"#697973",[5,4]); pathTo(tick,"#124c44",[]);
    c.font="600 13px 'Segoe UI',sans-serif";c.textBaseline="middle";c.fillStyle="#28342e";
    c.fillText("Dispatch",x(start[5]) - 12,y(start[6]) + 22);
    c.fillRect(x(start[5])-3,y(start[6])-3,6,6);
    c.save();c.translate(x(end[5]),y(end[6]));c.strokeStyle="#485448";c.lineWidth=1.5;
    c.strokeRect(-.42*scale,-.47*scale,.84*scale,.94*scale);c.restore();
    c.textAlign="right";c.fillText("Dock",x(end[5])-.49*scale-6,y(end[6]));c.textAlign="left";
    const turn = track.find(r=>Math.abs(r[0]-trial().turn.time_s)<.001);
    if (turn) {
      const tx=x(turn[5]),ty=y(turn[6]);
      c.beginPath();c.moveTo(tx-3,ty-6);c.lineTo(tx-18,ty-25);c.lineTo(tx-38,ty-25);
      c.strokeStyle="#8d542f";c.lineWidth=1;c.stroke();
      c.textAlign="right";c.font="12px 'Segoe UI',sans-serif";c.fillStyle="#744320";
      c.fillText("Turn entry",tx-42,ty-25);c.textAlign="left";
    }
    const row=track[tick];c.save();c.translate(x(row[5]),y(row[6]));c.rotate(-row[7]);
    const length=Math.max(21,.76*scale), breadth=length*.62;
    c.fillStyle="#262d2b";
    for (const px of [-.37,.24]) for (const py of [-.51,.31]) c.fillRect(px*length,py*breadth,.2*length,.2*breadth);
    c.fillStyle="#474c46";c.fillRect(-length/2,-breadth*.38,length,breadth*.76);
    c.fillStyle="#db8b39";c.fillRect(-length*.28,-breadth*.30,length*.56,breadth*.6);
    c.fillStyle="#f7f3dd";c.fillRect(length*.37,-breadth*.31,2,breadth*.62);c.restore();
    c.fillStyle="#41534c";c.font="11px 'Segoe UI',sans-serif";c.fillRect(14,height-18,scale,2);
    c.fillRect(14,height-22,1,6);c.fillRect(14+scale,height-22,1,6);c.fillText("1 m",14,height-32);
  }
  function trend(track,now) {
    const canvas=get(".fm-trend canvas"), ctx=canvas.getContext("2d");
    const w = Math.max(210,canvas.clientWidth), h = Math.max(50,canvas.clientHeight);
    const ratio = Math.min(window.devicePixelRatio || 1,2);
    if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){
      canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);
    }
    ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,w,h);
    const end=track.at(-1)[0],xs=t=>17+t/end*(w-19),ys=v=>h-14-v*(h-22)/3.2;
    ctx.font="10px 'Segoe UI',sans-serif";ctx.fillStyle="#4b554e";ctx.lineWidth=1;
    for(const v of [0,1,2,3]){
      ctx.strokeStyle="#c6c8c0";ctx.beginPath();ctx.moveTo(16,ys(v));ctx.lineTo(w,ys(v));ctx.stroke();
      if(v===0||v===3)ctx.fillText(String(v),2,ys(v)+2);
    }
    for(const [column,ink] of [[2,"#a84d18"],[1,"#336259"]]) {
      ctx.beginPath();ctx.strokeStyle=ink;ctx.lineWidth=1.6;
      track.forEach((r,i)=>{if(i===0)ctx.moveTo(xs(r[0]),ys(r[column]));else ctx.lineTo(xs(r[0]),ys(r[column]));});ctx.stroke();
    }
    ctx.strokeStyle="#33463f";ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(xs(now),2);ctx.lineTo(xs(now),h-14);ctx.stroke();
    ctx.fillText("0 s",16,h-2);ctx.textAlign="right";ctx.fillText(end.toFixed(2)+" s",w-1,h-2);ctx.textAlign="left";
  }
  function draw() {
    const t=trial(), n=Math.min(t.track.length-1,Math.max(0,Math.round((at-t.track[0][0])/.02)));
    const row=t.track[n], lift=t.samples[n];
    dialog.dataset.tick=n;dialog.dataset.run=t.run;
    slider.value=row[0];get("output").textContent=row[0].toFixed(2)+" s";
    get(".fm-approved").textContent=row[2].toFixed(3)+" m/s";
    get(".fm-measured").textContent=row[1].toFixed(3)+" m/s";
    get(".fm-deck").textContent=lift[2].toFixed(3)+" m";
    get(".fm-distance").textContent=row[4].toFixed(2)+" m";
    trend(t.track,row[0]);
    for(const b of get(".fm-events").children) {
      const chosen = Math.abs(Number(b.dataset.time)-row[0]) < .011;
      if(chosen) b.setAttribute("aria-current","step"); else b.removeAttribute("aria-current");
    }
    for(const b of dialog.querySelectorAll("[data-angle]"))b.setAttribute("aria-pressed",b.dataset.angle===angle);
    for(const b of dialog.querySelectorAll("[data-height]"))b.setAttribute("aria-pressed",b.dataset.height===key);
    const spatial = angle === "iso" || angle === "follow";
    space.hidden = !spatial; plan.hidden = angle !== "top"; video.hidden = angle !== "film";
    get(".fm-pin").hidden = !spatial || !scene;
    if (angle === "film") { alignFilm(); return; }
    if (angle === "top") { plotPlan(t.track,n); return; }
    if(!scene)return;
    const w=space.clientWidth,h=space.clientHeight;if(!w||!h)return;
    engine.setSize(w,h,false);
    const follow=angle==="follow", bound=follow?Math.max(.9,1.35*h/w):Math.max(6.15,9.5*h/w);
    camera.top=bound;camera.bottom=-bound;camera.right=bound*w/h;camera.left=-camera.right;
    const cx=follow?row[5]:2.4,cy=follow?row[6]:1.35;
    if(angle!=="top")camera.position.set(cx+20*Math.cos(heading),cy+20*Math.sin(heading),15.5);
    else camera.position.set(cx,cy-.001,38);
    camera.lookAt(cx,cy,.65);camera.updateProjectionMatrix();
    rover.position.set(row[5],row[6],0);rover.rotation.z=row[7];
    const q=lift[1], dh=(.069+q)/2;
    for(const {part,tier,sign} of scissors){part.position.z=.279+dh*(tier+.5);part.rotation.y=sign*Math.asin(Math.min(1,dh/.32));}
    tray.position.z=.364+q;cargo.position.z=.460+q;
    trackPart.geometry.setDrawRange(0,n+1);
    engine.render(scene,camera);
    position.set(row[5],row[6],lift[3]+.19).project(camera);
    const pin=get(".fm-pin");pin.style.left=(position.x*.5+.5)*100+"%";pin.style.top=(.5-position.y*.5)*100+"%";
  }
  function pause() {video.pause();cancelAnimationFrame(frame);frame=0;get("[data-play]").textContent="Play";get("[data-play]").dataset.playing="false";}
  function seek(t) {pause();at=t;draw();}
  function switchTrial(k) {
    key=k;const t=trial();setFilm();
    slider.min=t.track[0][0];slider.max=t.track.at(-1)[0];get(".fm-run").textContent=t.run;
    const list=get(".fm-events");list.replaceChildren();
    for(const [label,time] of [["Depart",t.events.carry],["Turn entry",t.turn.time_s],["Dock",t.events.dock],["Lower deck",t.events.lower]]) {
      const b=document.createElement("button");b.type="button";b.textContent=label;
      const clock=document.createElement("span");b.dataset.time=time;clock.textContent=time.toFixed(2)+" s";b.append(clock);
      b.onclick=()=>seek(time);list.append(b);
    }
    path();seek(t.turn.time_s);
  }
  function advance(now) {
    at=Math.min(+slider.max,startAt+(now-start)/1000);draw();
    if(at>=+slider.max)pause();else frame=requestAnimationFrame(advance);
  }
  get("[data-play]").onclick=()=>{
    if(frame){pause();return;} if(at>=+slider.max)at=+slider.min;
    if(angle==="film") video.play().catch(()=>{}); start=performance.now();startAt=at;get("[data-play]").textContent="Pause";get("[data-play]").dataset.playing="true";frame=requestAnimationFrame(advance);
  };
  for(const b of dialog.querySelectorAll("[data-angle]"))b.onclick=()=>{pause();angle=b.dataset.angle;if((angle==="iso"||angle==="follow")&&!engine&&!warning){setup();path();}draw();};
  for(const b of dialog.querySelectorAll("[data-height]"))b.onclick=()=>switchTrial(b.dataset.height);
  slider.oninput=()=>seek(+slider.value);
  get("[data-close]").onclick=()=>dialog.close();dialog.addEventListener("close",pause);
  document.addEventListener("visibilitychange",()=>{if(document.hidden)pause();});
  observer=new ResizeObserver(()=>{if(dialog.open) draw();});observer.observe(get(".fm-window"));
  return {open(){if(dialog.open)return;dialog.showModal();angle="film";heading=-.78;switchTrial(key);},
    close(){if(dialog.open)dialog.close();}};
};
