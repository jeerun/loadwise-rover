/* Optical context only. No scene item here is a physics body, sensor or force source.
   The receiver, both racks, all inventory and the truck still come from the shared
   SDF orbit. The 13 moving transforms remain wholly owned by setFrame. */
function dressForceBay({T, renderer, scene, camera, sun, floor, wood, mats}) {
  const room = new T.Group();
  scene.add(room);
  scene.background = new T.Color(0x394952);
  scene.fog = new T.FogExp2(0x8497a2, .016);
  renderer.toneMappingExposure = .98;
  scene.children.find(obj=>obj.isHemisphereLight).intensity = 1.08;
  for (const material of mats.values()) material.envMapIntensity = 1.45;
  sun.color.set(0xffebcd);
  sun.intensity = 3.55;
  sun.shadow.bias = -.000055;
  sun.shadow.normalBias = .0012;
  const shadowSize = Math.min(window.innerWidth > 960 ? 3072 : 2048, renderer.capabilities.maxTextureSize);
  sun.shadow.mapSize.set(shadowSize,shadowSize);
  Object.assign(sun.shadow.camera,{left:-12,right:12,top:10,bottom:-10,near:.14,far:25});
  sun.shadow.camera.updateProjectionMatrix();
  const bounce = new T.DirectionalLight(0xd9f3ff, 1.28);
  bounce.position.set(4,-2,4);
  room.add(bounce);
  const metal = (c, r=.53, m=.34) => new T.MeshStandardMaterial({color:c,roughness:r,metalness:m});
  const wall = metal(0x87918e,.75,.06), steel = metal(0x264044), fixed = metal(0x475851),
    joint = metal(0x243033), amber = metal(0xf8b044,.49,.15), dark = metal(0x111d21,.74,.08),
    painted = metal(0x3e545a,.45,.42), zinc = metal(0xadb9b8,.42,.63), ramp = metal(0x77908d),
    safety = metal(0xc0692e,.39,.44), stripe = metal(0xc5cbbe,.75,.06);
  const lightMat = new T.MeshBasicMaterial({color:new T.Color(2.1,2.5,2.8)});
  const unit = new T.BoxGeometry(), flat = new T.PlaneGeometry();
  const pieces = new Map(), matrix = new T.Object3D();
  function part(x,y,z,w,d,h,material,rx=0,ry=0,rz=0) {
    matrix.position.set(x,y,z);
    matrix.scale.set(w,d,h);
    matrix.rotation.set(rx,ry,rz);
    matrix.updateMatrix();
    if (!pieces.has(material)) pieces.set(material,[]);
    pieces.get(material).push(matrix.matrix.clone());
  }
  function fromCanvas(w,h,paint,colour=true) {
    const c=document.createElement("canvas");
    c.width=w; c.height=h;
    paint(c.getContext("2d"),w,h);
    const t = new T.CanvasTexture(c);
    if (colour) t.colorSpace = T.SRGBColorSpace;
    t.anisotropy = Math.min(8,renderer.capabilities.getMaxAnisotropy());
    return t;
  }
  // Carton seams, adhesive tape and batch label. Dimensions are local UVs.
  const cardboard = fromCanvas(512,384,(g,w,h)=>{
    let s=43519;
    const random=()=>((s=(Math.imul(1664525,s)+1013904223)>>>0)/4294967296);
    g.fillStyle="#d4ae7c"; g.fillRect(0,0,w,h);
    for(let i=0;i<25000;i++){
      g.fillStyle=random()<.5?"#fff4cb22":"#5432091a";
      g.fillRect(random()*w,random()*h,random()*3+.25,1);
    }
    const shade=g.createLinearGradient(0,0,0,h);
    for (const [p,c] of [[0,"#37200013"],[.07,"#fff0c600"],[.7,"#533e2408"],[1,"#150f0465"]]) shade.addColorStop(p,c);
    g.fillStyle=shade;g.fillRect(0,0,w,h);
    g.lineWidth=2; g.strokeStyle="#64452555";g.strokeRect(1,1,w-2,h-2);
    g.fillStyle="#eed3979c";g.fillRect(226,0,60,72);g.fillRect(226,h-14,60,14);
    g.fillStyle="#624c36";g.font="600 29px Arial";g.fillText("↑↑",32,h-50);g.fillRect(33,h-44,30,3);
    for(let i=0;i<32;i++)g.fillRect(406+i*2.12,h-72,.6+random()*1.6,31);
  });
  const lid = fromCanvas(512,512,(g,w,h)=>{
    g.fillStyle="#d4b382";g.fillRect(0,0,w,h);
    g.fillStyle="#f7d8a9";g.fillRect(226,0,60,h);
    g.fillStyle="#987147";g.fillRect(255,0,2,h);
  });
  const face = new T.MeshStandardMaterial({map:cardboard,color:0xd9ccbd,roughness:.85});
  const top = new T.MeshStandardMaterial({map:lid,roughness:.78});
  const boxBand = fromCanvas(512,384,(g,w,h)=>{
    g.drawImage(cardboard.image,0,0);
    g.fillStyle="#204041";g.fillRect(0,58,w,65);
    g.fillStyle="#a3f6da";g.fillRect(0,54,w,4);
    g.font="600 32px Arial";g.fillText("LOADWISE    /    12 kg",58,103);
  });
  const selected = new T.MeshStandardMaterial({map:boxBand,roughness:.69});
  const board = new T.MeshStandardMaterial({color:0xb78354,map:wood,roughness:.76});
  const contact = fromCanvas(128,128,g=>{
    const grad=g.createRadialGradient(64,64,2,64,64,63);
    for(const [p,c] of [[0,"#090c10f5"],[.35,"#0a1115bd"],[.65,"#0c151932"],[1,"#12151600"]])grad.addColorStop(p,c);
    g.fillStyle=grad;g.fillRect(0,0,128,128);
  });
  function shadow(w,h,opacity) {
    const foot=new T.Mesh(flat,new T.MeshBasicMaterial({map:contact,transparent:true,opacity,depthWrite:false,
      polygonOffset:true,polygonOffsetFactor:-3,polygonOffsetUnits:-3}));
    foot.scale.set(w,h,1);room.add(foot);
    return foot;
  }
  const baseShade=shadow(1.3,1.85,.70);
  const tires = Array.from({length:4},()=>shadow(.24,.31,.92));
  const feet = Array.from({length:4},()=>shadow(.28,.28,.73));
  function placard(x,y,z,w,h,line,rack=false) {
    const map=fromCanvas(rack?320:560,rack?80:200,(g,width,height)=>{
      g.fillStyle=rack?"#efe9dd":"#15383e";g.fillRect(0,0,width,height);
      g.fillStyle="#f4a64a";g.fillRect(0,0,15,height);
      g.fillStyle=rack?"#162c38":"#e3ecea";g.font=rack?"700 48px Arial":"700 74px Arial";
      g.textBaseline="middle";g.fillText(line,30,rack?43:82);
      if(!rack){g.font="600 29px Arial";g.fillText("S H I P P I N G     /     F",34,157);}
    });
    const plane=new T.Mesh(flat,new T.MeshStandardMaterial({map,roughness:.8}));
    plane.scale.set(w,h,1);plane.position.set(x,y,z);plane.rotation.x=Math.PI/2;
    room.add(plane);
  }
  for (const [rack,X] of [["N1",46.05],["N2",51.47]]) {
    shadow(7.8,2.9,.69).position.set(X,7.5,.0014);
    for (const x of [X-2.24,X+2.24]) {
      for (const y of [6.84,8.12]) {
        part(x,y,.014,.172,.166,.028,steel);
        part(x,y,.23,.109,.092,.40,amber);
        for (let k=0;k<2;k++) part(x,y,.18+.13*k,.111,.094,.047,joint);
        for(let k=0;k<21;k++)part(x,y-.0415,.55+k*.144,.02,.004,.035,dark);
      }
      for (let k=0;k<3;k++) {
        part(x,7.48,.76+1.14*k,.051,1.56,.044,zinc,k%2?.703:-.703);
        part(x,7.48,1.27+1.14*k,.051,1.31,.044,steel);
      }
    }
    for (const [i,z] of [.24,1.41,2.61].entries()) {
      for (let k=-2;k<=2;k++) {
        const x=X+.81*k;
        placard(x,6.807,z,.27,.064,rack+" / "+(i+1)+"."+(k+3),true);
        shadow(1.26,1.3,.61).position.set(x,7.32,z+.0974);
      }
      for (const x of [X-2.24,X+2.24]) {
        part(x,6.788,z,.112,.029,.154,safety);
        for (let j=-1;j<=1;j+=2)part(x,6.771,z+j*.046,.015,.007,.015,zinc);
      }
    }
  }
  // Do not allow perspective from outside the optical walls to obscure a pick.
  const panel = metal(0x536667,.68,.12);
  const siding = fromCanvas(512,512,(g,w,h)=>{
    const gradient=g.createLinearGradient(0,0,0,h);
    for(const [p,c] of [[0,"#6d7c83"],[.08,"#f4f4ef"],[.21,"#ffffff"],[.4,"#f4f4e9"],[.68,"#b1bdbc"],[1,"#5f6767"]])gradient.addColorStop(p,c);
    g.fillStyle=gradient;g.fillRect(0,0,w,h);
    for(let x=0;x<w;x+=16){
      g.fillStyle="#26343a40";g.fillRect(x,0,1,h);
      g.fillStyle="#f5fff52e";g.fillRect(x+1,0,1,h);
    }
  });
  siding.wrapS=T.RepeatWrapping;siding.repeat.set(4,1);
  wall.map=siding;
  for (const y of [-13.2,14.6]) {
    part(49,y,3.65,33,.12,7.3,wall);
    part(49,y-.13,1,33,.1,2,painted);
    part(49,y-.21,2.02,33,.045,.075,amber);
    for(let x=33;x<65;x+=.27)part(x,y-.085,3.6,.032,.05,7.18,panel);
    for(let x=33;x<=65;x+=4){
      part(x,y-.26,3.6,.27,.24,7.2,steel);
      part(x+2,y-.21,5.81,3.6,.03,1.1,lightMat);
      for(let j=1;j<=3;j++)part(x+j,y-.25,5.81,.052,.08,1.15,steel);
    }
    for(const z of [5.23,6.39])part(49,y-.25,z,33,.13,.12,steel);
  }
  for (const X of [31,67]) {
    part(X,1,3.65,.12,28,7.3,wall);
    part(X+.11,1,1,.1,28,2,painted);
    for(let y=-13;y<=14;y+=3.5){
      part(X+.09,y,3.6,.29,.25,7.2,steel);
      part(X+.09,y+1.75,5.72,.18,3.29,1.3,lightMat);
    }
    for(const z of [2.05,4.95,6.5])part(X+.14,1,z,.08,28,.07,zinc);
  }
  for (const y of [3.5,9.6]) {
    part(31.24,y,2,.19,2.9,4.05,joint);
    part(31.36,y,1.9,.15,2.56,3.8,ramp);
    for(let j=1;j<23;j++)part(31.45,y,j*.16,.02,2.53,.02,steel);
    for(const dy of [-1.48,1.48]){
      part(31.87,y+dy,.47,.18,.16,.94,amber);
      for(const z of [.47,.74])part(31.87,y+dy,z,.19,.17,.095,dark);
    }
  }
  for (const X of [38,44,54,60]) {
    part(X,14.22,1.96,4.3,.2,3.92,dark);
    part(X,14.08,1.87,3.88,.09,3.74,ramp);
    for(let j=1;j<22;j++)part(X,14.027,j*.17,3.88,.013,.013,fixed);
    part(X,14.02,4.02,4.35,.41,.39,zinc);
    for(const x of [X-2.14,X+2.14]){
      part(x,13.6,.47,.18,.18,.94,amber);
      for(const z of [.43,.69])part(x,13.6,z,.19,.19,.095,joint);
    }
    placard(X,13.99,3.1,1.32,.48,"DOCK 0"+([38,44,54,60].indexOf(X)+1));
  }
  placard(48.75,14.12,2.86,3.85,1.35,"ZONE   F");
  part(49,.7,7.36,36,28,.19,panel);
  for(let x=33;x<65;x+=4) {
    part(x,.7,6.98,.18,28,.39,steel);
    for(let y=-12;y<14;y+=4){
      part(x+.82,y,6.36,.32,2.75,.08,lightMat);
      part(x+.82,y,6.49,.4,2.85,.18,steel);
    }
  }
  floor.material.color.set(0x8b959a);
  floor.material.roughness=.66;
  for(let x=30;x<68;x+=2.42)part(x,0,.0001,.007,30,.001,joint);
  for(let y=-14;y<15;y+=2.42)part(49,y,.0001,40,.007,.001,joint);
  for (const y of [6.60,3.39,1.28])part(48,y,.001,23,.045,.001,amber);
  for(let x=34;x<61;x+=1.4)part(x,2.34,.001,.61,.039,.001,stripe);
  for(const X of [42.85,48.76,54.52]) {
    part(X,5.15,.001,.037,2.86,.001,stripe);
    part(X,6.18,.0018,.15,.41,.001,amber);
    for (let j=0;j<=3;j++)part(X,6+j*.1,.0025,.151,.04,.001,joint,0,0,.42);
  }
  const upper = metal(0x3b4752);
  for(let y=-5;y<15;y+=3.33){
    part(48,y,5.95,23,.2,.19,upper);
    part(48,y+.4,5.99,23,.054,.12,upper);
  }
  for(let x=36;x<62;x+=3.5)part(x,6,5.76,.34,15,.24,upper);
  for(const [material,transforms] of pieces) {
    const group = new T.InstancedMesh(unit,material,transforms.length);
    transforms.forEach((v,i)=>group.setMatrixAt(i,v));
    group.receiveShadow=true;
    group.castShadow=material===upper;
    room.add(group);
  }
  let wheels=[], cargo, corners;
  const brackets = document.getElementById("tracking"), screen = new T.Vector3();
  function locate(width,height,close) {
    if (!cargo || close || !room.visible) { brackets.hidden=true; return; }
    let x1=width,y1=height,x2=0,y2=0;
    for (const p of corners) {
      screen.copy(p).applyMatrix4(cargo.matrixWorld).project(camera);
      const x=(1+screen.x)*width*.5, y=(1-screen.y)*height*.5;
      x1=Math.min(x,x1); x2=Math.max(x,x2); y1=Math.min(y,y1); y2=Math.max(y,y2);
    }
    brackets.hidden=x1<5||x2>width-5||y1<6||y2>height-5;
    Object.assign(brackets.style,{left:(x1-4)+"px",top:(y1-4)+"px",
      width:(x2-x1+8)+"px", height:(y2-y1+8)+"px"});
  }
  function address(r, actors) {
    wheels = ["fl","fr","rl","rr"].map(w=>actors[r.order.indexOf("rover/wheel_"+w)]);
    cargo = actors[r.order.indexOf("selected_carton/parcel")].children[0];
    corners=[];
    for(const x of [-.5,.5])for(const y of [-.5,.5])for(const z of [-.5,.5])corners.push(new T.Vector3(x,y,z));
    const receiver=r.models.find(m=>m[0]==="receiver")[1];
    feet.forEach((o,k)=>o.position.set(receiver[0]+(k%2?.392:-.392),receiver[1]+(k>1?.31:-.31),.0013));

    room.visible=true;
  }
  function finishPart(mesh,name,type) {
    if(type!=="box")return;
    if(name.startsWith("beam_"))mesh.material=safety;
    if(name.startsWith("post_"))mesh.material=steel;
    if(/^(board_|pallet_|runner_|deck$)/.test(name))mesh.material=board;
    if(name.startsWith("stock_"))mesh.material=[face,face,face,face,top,face];
    if(name==="box")mesh.material=[selected,selected,selected,selected,top,face];
  }
  function frame(focus, close, width,height, distance,elevation,b) {
    // Fix floor UVs, light and shadow texel coordinates while the truck moves.
    floor.position.set(49,0,0);
    sun.position.set(b.x-8.64,8.17,14.22);
    sun.target.position.set(b.x,6.1,0);
    wheels.forEach((w,i)=>tires[i].position.set(w.position.x,w.position.y,.0017));
    baseShade.position.set(b.x,b.y,.0011);
    const portrait=width/height<1.15;
    if(close){
      focus.set(b.x,b.y+.09,.255);
      return distance * (portrait?.46:.337);
    }
    focus.set(b.x,b.y+.50, portrait ? 1.80 : 1.63);
    return distance * (portrait?1.22:1.01) * Math.max(1,Math.min(1.4,.7*height/width));
  }
  return {address,finishPart,frame,locate,showRoom(value){room.visible=value}};
}
