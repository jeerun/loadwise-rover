async function recoveryStage(unpack, records) {
  const [library, rawArt] = await Promise.all([unpack("threeSource"), unpack("mesh")]);
  const script = document.createElement("script");
  script.text = library;
  document.head.appendChild(script);
  const T = window.THREE, art = JSON.parse(rawArt);
  const canvas = document.getElementById("stage");
  const renderer = new T.WebGLRenderer({canvas, antialias:true});
  renderer.setPixelRatio(Math.min(devicePixelRatio,1.75));
  renderer.outputColorSpace=T.SRGBColorSpace;
  renderer.toneMapping=T.ACESFilmicToneMapping;
  renderer.toneMappingExposure=1.08;
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  const scene=new T.Scene();
  scene.background=new T.Color(0xc1c8c0);
  scene.fog=new T.Fog(0xc1c8c0,6,17);
  const generator=new T.PMREMGenerator(renderer);
  scene.environment=generator.fromEquirectangular(factoryShopLight(T)).texture;
  generator.dispose();
  scene.add(new T.HemisphereLight(0xeaf3fd,0x776b55,1.2));
  const sun=new T.DirectionalLight(0xffedcf,3.2);
  sun.position.set(-2.2,-3.5,5);
  sun.castShadow=true;
  sun.shadow.mapSize.set(2048,2048);
  Object.assign(sun.shadow.camera,{left:-4,right:4,top:2.5,bottom:-2.5,near:.1,far:14});
  sun.shadow.normalBias=.0015;scene.add(sun,sun.target);
  const camera=new T.PerspectiveCamera(34,1,.02,50);
  camera.up.set(0,0,1);
  const marker=document.createElement("span");marker.id="caseMarker";marker.textContent="Free case";
  marker.hidden=true;canvas.parentElement.append(marker);
  const cube=new T.BoxGeometry(),ball=new T.SphereGeometry(1,32,18),tube=new T.CylinderGeometry(1,1,1,48).rotateX(Math.PI/2);
  const links={}, keepers=[], sourceArt=[];
  for(const run of Object.values(records.trials))for(const name of run.links){
    if(links[name])continue;
    links[name]=new T.Group();scene.add(links[name]);
  }
  const attached=factoryGripperMechanism(T,links,{mechanism:art});
  let active, rawPieces=[], raw=false, w=0,h=0, distance=2.25,yaw=-1.23,elevation=.29;
  const aim=new T.Vector3(),temp=new T.Vector3();
  // Marks are painted on the ground for scale, outside the wheel footprint.
  const tape=new T.MeshStandardMaterial({color:0xb89856,roughness:.78});
  for(let i=-15;i<=15;i++){
    const mark=new T.Mesh(cube,tape);mark.scale.set(.19,.017,.0008);
    mark.position.set(i*.32,.9,.0004);mark.receiveShadow=true;scene.add(mark);
  }
  // The solver constrains the incoming carriage to a horizontal prismatic
  // joint. These optical guide rails expose that constraint in the studio.
  const rail=new T.Group(),sled=new T.Group();scene.add(rail);links.bumper_cart.add(sled);
  const steel=new T.MeshStandardMaterial({color:0x929c9b,metalness:.79,roughness:.31});
  const frameMat=new T.MeshStandardMaterial({color:0x354644,metalness:.55,roughness:.44});
  const amber=new T.MeshStandardMaterial({color:0xdc9a42,metalness:.39,roughness:.37});
  function cut(group,x,y,z,width,depth,height,mat){
    const piece=new T.Mesh(cube,mat);piece.position.set(x,y,z);piece.scale.set(width,depth,height);
    piece.castShadow=piece.receiveShadow=true;group.add(piece);
  }
  for(const x of [-.36,.4,1.25]){
    cut(rail,x,.68,.012,.145,.19,.024,frameMat);cut(rail,x,.68,.169,.062,.085,.314,frameMat);
    for(const y of [.614,.746])for(const dx of [-.047,.047])cut(rail,x+dx,y,.027,.012,.012,.009,steel);
  }
  cut(rail,.445,.68,.344,1.82,.093,.075,frameMat);
  for(const y of [.658,.702])cut(rail,.445,y,.391,1.79,.015,.018,steel);
  cut(sled,0,.67,.037,.148,.1,.045,frameMat);cut(sled,0,.42,.018,.085,.5,.035,steel);
  cut(sled,0,.18,.032,.17,.032,.054,frameMat);
  cut(sled,.018,0,.071,.149,.26,.013,frameMat);
  for(let k=0;k<3;k++)cut(sled,-.112+k*.055,-.193,.017,.025,.005,.057,amber);
  function switchTrial(trial) {
    if(trial===active)return;
    active=trial;
    for(const p of rawPieces){p.removeFromParent();p.material.dispose();}
    rawPieces=[];sourceArt.length=0;keepers.length=0;
    Object.values(links).forEach(g=>g.visible=false);
    for(const link of trial.geometry){
      const node=links[link.name];node.visible=true;
      for(const shape of link.visuals){
        const shared=records.optical_surfaces[link.name]?.includes(shape.name);
        const metal=link.name.includes("lever")||shape.name.startsWith("keeper_");
        let color=shape.color.slice(0,3);
        if(link.name==="specimen")color=[.93,.52,.11];
        if(shape.name==="nose")color=[.16,.18,.18];
        if(link.name==="floor")color=[.43,.46,.42];
        const mat=new T.MeshStandardMaterial({color:new T.Color().setRGB(...color,T.SRGBColorSpace),
          metalness:metal?.42:.12,roughness:metal?.35:.65});
        const mesh=new T.Mesh(shape.type==="box"?cube:shape.type==="sphere"?ball:tube,mat);
        mesh.position.fromArray(shape.pose);mesh.quaternion.fromArray(shape.pose,3);
        if(shape.type==="box")mesh.scale.fromArray(shape.size);
        else if(shape.type==="sphere")mesh.scale.setScalar(shape.radius);
        else mesh.scale.set(shape.radius,shape.radius,shape.length);
        mesh.receiveShadow=true;mesh.castShadow=link.name!=="floor";node.add(mesh);
        rawPieces.push(mesh);if(shared)sourceArt.push(mesh);
        if(["keeper_left","keeper_right","keeper_front","keeper_aft"].includes(shape.name))keepers.push(mesh);
      }
    }
    syncRaw();
    distance=trial.kind==="steps"?2.7:2.25;
  }
  function syncRaw(){
    rail.visible=sled.visible=!raw&&active?.kind==="impact";
    sourceArt.forEach(p=>p.visible=raw);
    attached.roots.forEach(p=>p.visible=!raw);
    for(const p of keepers){
      p.material.transparent=!raw;p.material.opacity=raw?1:.35;p.material.depthWrite=raw;
    }
  }
  function render(){
    if(canvas.hidden||!canvas.clientWidth||!active)return;
    if(w!==canvas.clientWidth||h!==canvas.clientHeight){w=canvas.clientWidth;h=canvas.clientHeight;renderer.setSize(w,h,false);}
    camera.aspect=w/h;camera.updateProjectionMatrix();
    const d=distance*Math.max(1,1.7/camera.aspect);
    camera.position.set(aim.x+d*Math.cos(elevation)*Math.cos(yaw),aim.y+d*Math.cos(elevation)*Math.sin(yaw),aim.z+d*Math.sin(elevation));
    camera.lookAt(aim);renderer.render(scene,camera);
    marker.hidden=active.kind!=="impact";
    if(!marker.hidden){
      const projected=links.specimen.position.clone().project(camera);
      marker.style.left=((projected.x+1)*50)+"%";marker.style.top=((1-projected.y)*50)+"%";
      marker.hidden=projected.z>1||projected.z<0||Math.abs(projected.x)>.97||Math.abs(projected.y)>.97;
    }
  }
  const position=(trial,frame)=>{
    switchTrial(trial);
    trial.links.forEach((name,i)=>{const p=frame.at(-1)[i];links[name].position.fromArray(p);links[name].quaternion.fromArray(p,3);});
    temp.copy(links.body.position);
    if(trial.kind==="impact")temp.x+=Math.max(-.28,Math.min(.28,.25*(links.bumper_cart.position.x-temp.x)));
    aim.set(temp.x,0,.32);sun.target.position.set(temp.x,0,0);sun.position.set(temp.x-2.2,-3.5,5);render();
  };
  let drag=null;
  canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{if(drag){yaw-=(e.clientX-drag[0])*.007;elevation=Math.max(.04,Math.min(1.42,elevation+(e.clientY-drag[1])*.007));drag=[e.clientX,e.clientY];render();}};
  canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;};
  canvas.onwheel=e=>{e.preventDefault();distance=Math.max(1.35,Math.min(7,distance*Math.exp(.001*e.deltaY)));render();};
  canvas.onkeydown=e=>{
    if(!["Home","ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key))return;
    e.preventDefault();
    if(e.key==="Home"){yaw=-1.23;elevation=.29;distance=active?.kind==="steps"?2.7:2.25;}
    else if(e.key==="ArrowLeft"||e.key==="ArrowRight")yaw+=e.key==="ArrowLeft"?.1:-.1;
    else distance=Math.min(7,Math.max(1.35,distance+(e.key==="ArrowUp"?-.17:.17)));
    render();
  };
  new ResizeObserver(render).observe(canvas);
  return {position,original(v){raw=v;syncRaw();render();}};
}
