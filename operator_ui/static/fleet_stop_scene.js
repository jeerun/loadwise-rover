/* Both perspectives use the same metres and animation sample as the diagram.
 * Share the floor's immutable geometry, never the active vehicle transforms. */
function stopComparisonCamera(source, motion) {
  if (!source?.reg) return null;
  const {T,world,reg}=source;
  const gl=new T.WebGLRenderer({antialias:true,alpha:false});
  gl.setClearColor(0xb1c0c6);
  gl.outputColorSpace=T.SRGBColorSpace;
  gl.toneMapping=T.ACESFilmicToneMapping;
  gl.toneMappingExposure=.66;
  gl.shadowMap.enabled=true;
  gl.shadowMap.type=T.PCFSoftShadowMap;
  const room=new T.Scene();
  room.environment=world.environment;
  room.environmentIntensity=.29;
  const sun=new T.DirectionalLight(0xffe3c6,3.5);
  sun.position.set(37,-1,18);
  sun.target.position.set(45,13,0);
  Object.assign(sun.shadow.camera,{left:-14,right:14,bottom:-9,top:9,near:1,far:46});
  sun.shadow.camera.updateProjectionMatrix();
  sun.castShadow=true;
  sun.shadow.normalBias=.006;
  sun.shadow.bias=-.00012;
  sun.shadow.mapSize.set(1536,1536);
  room.add(new T.HemisphereLight(0xb5daff,0x787270,.7),sun,sun.target);
  const lens=new T.PerspectiveCamera(27,2.4,.05,90);
  lens.up.set(0,0,1);
  const hall=reg.root.clone(true);
  hall.traverse(o=>{if (o.isMesh) o.receiveShadow=true});
  room.add(hall);
  for (const part of world.children) {
    if (/^(Transfer Court rail|Factory envelope|Surveyed floor|East transfer works|Service banks|Workshop equipment|Transfer alley|Dock foot|Bolted receiver)/.test(part.name) && part.visible)
      room.add(part.clone(true));
  }
  // The atlas cannot resolve the tyre patches at aisle scale. Blend a soft
  // contact layer from the two axles and the belly on the level court.
  const stamp=document.createElement("canvas");
  stamp.width=384;stamp.height=256;
  const pen=stamp.getContext("2d");
  pen.setTransform(128,0,0,-128,192,128);
  function shade(x,y,w,h,strength) {
    pen.save();
    pen.translate(x,y);pen.scale(w,h);
    const gradient=pen.createRadialGradient(0,0,0,0,0,1);
    for(const [r,a] of [[0,1],[.42,.64],[.76,.18],[1,0]])
      gradient.addColorStop(r,"rgba(7,12,15,"+a*strength+")");
    pen.fillStyle=gradient;pen.fillRect(-1,-1,2,2);pen.restore();
  }
  shade(-.04,0,.86,.55,.8);
  shade(.78,0,.7,.47,.34);
  const limits=window.fleetCornerMotion.limits;
  for (const i of [-1,1]) for(const j of [-1,1])
    shade(i*limits.half_length_m,j*limits.half_track_m,.135,.083,.96);
  const contact=new T.Mesh(new T.PlaneGeometry(3,2),new T.MeshBasicMaterial({
    map:new T.CanvasTexture(stamp),transparent:true,depthWrite:false
  }));
  contact.position.z=.022;
  contact.renderOrder=4;
  const trucks=["forklift","forklift-2"].map(id=>{
    // The fitted dispatch rigs have their own plate, lid print and keepers.
    // Restore the loaded travel pose, even if the map is parked and empty.
    const template=reg.equipment.forklift_d;
    const rig=(source.rigs?.get(id) || template).clone(true);
    for(const name of ["rover/fork","pallet/load"]) {
      rig.getObjectByName(name).position.copy(template.getObjectByName(name).position);
    }
    for(const tag of ["fl","fr","rl","rr"]) for(const kind of ["knuckle_","wheel_"]) {
      const name="rover/"+kind+tag;
      rig.getObjectByName(name).quaternion.copy(template.getObjectByName(name).quaternion);
    }
    rig.visible=true;
    rig.getObjectByName("pallet/load").visible=true;
    rig.traverse(o=>{if(o.isMesh){o.castShadow=true;o.receiveShadow=true}});
    rig.add(contact.clone());
    room.add(rig);
    return rig;
  });
  const cache=new WeakMap();
  let prepared=false;
  const render=(canvas,frame,view) => {
    if (gl.getContext().isContextLost()) throw Error("Tracking view unavailable");
    const actor=frame[view], [x,y]=actor.pos;
    const key=[canvas.width,canvas.height,view,actor.angle,...frame.one.pos,...frame.two.pos].join("/");
    if (cache.get(canvas)!==key) {
      ["one","two"].forEach((id,i)=>{
        const pose=frame[id], rig=trucks[i];
        rig.position.set(...pose.pos,0);
        rig.rotation.set(0,0,pose.angle);
        motion.wheels(T,rig,{turnState:pose.wheels});
      });
      lens.position.set(x-2.42,y-(view==="two"?1.99:.85),1.55);
      lens.lookAt(x+.36,y-.13,.43);
      lens.aspect=canvas.width/canvas.height;
      lens.updateProjectionMatrix();
      if(gl.domElement.width!==canvas.width || gl.domElement.height!==canvas.height)
        gl.setSize(canvas.width,canvas.height,false);
      // Queue the material programs together before the first draw requests
      // uniforms. The second view shares this renderer and shader cache.
      if(!prepared) {gl.compile(room,lens);prepared=true}
      gl.render(room,lens);
      canvas.getContext("2d",{alpha:false}).drawImage(gl.domElement,0,0);
      cache.set(canvas,key);
    }
    canvas.dataset.time=String(frame.clock);
    canvas.dataset.truck=view;
  };
  render.dispose=()=>{
    // The copied rooms share materials with the map. Only release the
    // comparison renderer, the private tyre stamp and its shadow target.
    contact.material.map.dispose();contact.material.dispose();contact.geometry.dispose();
    sun.shadow.dispose();
    gl.dispose();
    if(!gl.getContext().isContextLost())gl.forceContextLoss();
  };
  return render;
}
