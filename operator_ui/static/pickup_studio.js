// Metres, world Z up. Only this scene's own graphics resources are disposed.
function pickupStudio(T, canvas, source) {
  const {world:{environment},reg}=source;
  const renderer = new T.WebGLRenderer({canvas, antialias:true, alpha:false, powerPreference:"high-performance"});
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = .78;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  const world = new T.Scene(), lens = new T.PerspectiveCamera(35, 16/9, .03, 38);
  lens.up.set(0,0,1);
  world.background = new T.Color(0x64717c);
  world.fog = new T.FogExp2(0x9aa5a9, .012);
  if (environment?.isDataTexture) {
    // The map owns its PMREM and renderer. Only share the read-only HDR pixels.
    world.environment = environment.clone();
    world.environment.needsUpdate = true;
  }
  const sky = new T.HemisphereLight(0xe0ecff, 0xb79f86, .6);
  sky.position.set(0,0,1);
  const sun = new T.DirectionalLight(0xffedd2, 3.65);
  sun.position.set(4.5,-2.05,7.5);
  sun.castShadow = true;
  sun.shadow.mapSize.setScalar(matchMedia("(pointer:coarse)").matches ? 1024 : 2048);
  Object.assign(sun.shadow.camera,{left:-5.6,right:5.6,top:5.6,bottom:-5.6,near:.3,far:18});
  sun.shadow.camera.updateProjectionMatrix();
  sun.shadow.bias = -.00012;
  sun.shadow.normalBias = .0018;
  const rim = new T.DirectionalLight(0xcfe7ff, .5);
  rim.position.set(-5,3,4);
  world.add(sky,sun,sun.target,rim);
  const cube = new T.BoxGeometry(), pin = new T.CylinderGeometry(1,1,1,24);
  // Reuse the map's calibrated concrete and wood scans without taking
  // ownership of any texture belonging to the running dispatch renderer.
  const finishes=new Map();
  reg?.south?.traverse(o=>{
    if(!o.isMesh)return;
    for(const m of Array.isArray(o.material)?o.material:[o.material]){
      if(m?.map?.image?.width)finishes.set(m.name,m);
    }
  });
  function scan(name,slot="map"){
    const original=finishes.get(name)?.[slot];
    if (!original?.image?.width)return;
    const copy=original.clone();
    copy.wrapS=copy.wrapT=T.RepeatWrapping;
    copy.anisotropy=Math.min(renderer.capabilities.getMaxAnisotropy(),8);
    copy.repeat.set(1,1);
    copy.needsUpdate=true;
    return copy;
  }
  const materials = new Map(), shells = new Map();
  const group = (owner=world) => { const g = new T.Group(); owner.add(g); return g; };
  function paint(color, roughness=.58, metalness=.18) {
    const key = [color, roughness, metalness].join("/");
    if (!materials.has(key)) materials.set(key, new T.MeshStandardMaterial({color, roughness, metalness,envMapIntensity:.29+metalness*.53}));
    return materials.get(key);
  }
  function draw(root, geo, material, p, rot) {
    const part = new T.Mesh(geo, typeof material === "number" ? paint(material) : material);
    part.position.fromArray(p);
    if (rot) part.rotation.set(...rot);
    part.castShadow = !part.material.transparent;
    part.receiveShadow = part.castShadow;
    root.add(part);
    return part;
  }
  // Radiused pressings with flat face normals and a constant radius in metres.
  function shell(d,r) {
    const key = d.join("/") + "/" + r;
    if (shells.has(key)) return shells.get(key);
    r=Math.min(r,Math.min(...d)/2);
    const g = new T.BoxGeometry(2,2,2,5,5,5);
    const {position,normal,uv} = g.attributes;
    const v = new T.Vector3(), centre = new T.Vector3();
    for (let i=0; i<position.count; i++) {
      v.fromBufferAttribute(position,i);
      const face = Math.floor(i/72);
      for (const [j,k] of ["x","y","z"].entries()) {
        const limit = d[j]/2 - r;
        centre[k] = Math.sign(v[k])*limit;
        v[k] = Math.sign(v[k])*Math.max(0,(Math.abs(v[k])-.2)*1.25);
      }
      v.normalize();
      if (!v.lengthSq()) v.fromBufferAttribute(normal,i);
      normal.setXYZ(i,v.x,v.y,v.z);
      centre.addScaledVector(v,r);
      position.setXYZ(i,centre.x,centre.y,centre.z);
      const a=face===0?2:0,b=face===2?1:2;
      uv.setXY(i,.5+centre.getComponent(a)/d[a],.5+centre.getComponent(b)/d[b]);
    }
    shells.set(key,g);
    return g;
  }
  function box(root,m,p,d,r=0,rot) {
    const mesh = draw(root,r ? shell(d,r) : cube,m,p,rot);
    if (!r) mesh.scale.fromArray(d);
    return mesh;
  }
  function cylinder(root,m,p,r,h,vertical=false) {
    const mesh = draw(root,pin,m,p,vertical?[Math.PI/2,0,0]:null);
    mesh.scale.set(r,h,r);
    return mesh;
  }
  function texture(w,h,fn) {
    const c = document.createElement("canvas");
    c.width=w; c.height=h;
    fn(c.getContext("2d"),w,h);
    const t = new T.CanvasTexture(c);
    t.colorSpace=T.SRGBColorSpace;
    t.anisotropy=Math.min(8, renderer.capabilities.getMaxAnisotropy());
    return t;
  }
  function label(root,p,d,rot,text,color,bg,code=false) {
    const map = texture(256,100,(ctx,w,h) => {
      if (bg) { ctx.fillStyle=bg; ctx.fillRect(0,0,w,h); }
      ctx.fillStyle=color; ctx.textAlign="center";
      ctx.font="700 " + (code?43:62) + "px Arial";
      ctx.fillText(text,w/2,code ? 47 : 72,230);
      if(code) for(let i=0;i<215;i+=4)ctx.fillRect(19+i,57,1+(i%11)%3,29);
    });
    const plate = draw(root,new T.PlaneGeometry(...d),
      new T.MeshStandardMaterial({map,transparent:!bg,depthWrite:!!bg,roughness:.6,envMapIntensity:.32}),p,rot);
    plate.castShadow=false;
    return plate;
  }
  const occlusion = texture(128,128,ctx=>{
    const fade=ctx.createRadialGradient(64,64,0,64,64,64);
    fade.addColorStop(0,"#090908");
    fade.addColorStop(.5,"#0e0a06a0");
    fade.addColorStop(1,"#0b0b0a00");
    ctx.fillStyle=fade; ctx.fillRect(0,0,128,128);
  });
  function shade(root,x,y,z,w,h,opacity) {
    return draw(root,new T.PlaneGeometry(w,h),
      new T.MeshBasicMaterial({map:occlusion,transparent:true,opacity,depthWrite:false}),[x,y,z]);
  }
  // Repeated treads, racking and stock share draws. Never batch across moving links.
  function batch(root) {
    const groups = new Map();
    for(const o of root.children) if(o.isMesh && !o.material.transparent && o.castShadow) {
      const key = o.geometry.uuid+o.material.uuid;
      if(!groups.has(key))groups.set(key,[]);
      groups.get(key).push(o);
    }
    for(const parts of groups.values()) if(parts.length>1) {
      const mesh = new T.InstancedMesh(parts[0].geometry, parts[0].material, parts.length);
      parts.forEach((p,i)=>{ p.updateMatrix(); mesh.setMatrixAt(i,p.matrix); root.remove(p); });
      mesh.castShadow=mesh.receiveShadow=true;
      root.add(mesh);
    }
  }
  function dispose() {
    const resources = new Set([world.environment, sun.shadow]);
    world.traverse(o=>{
      if(o.isInstancedMesh)resources.add(o);
      if(o.isMesh) {
        resources.add(o.geometry);
        resources.add(o.material);
        for (const item of Object.values(o.material)) if(item?.isTexture)resources.add(item);
      }
    });
    for(const r of resources)r?.dispose();
    renderer.dispose();
    if (!renderer.getContext().isContextLost()) renderer.forceContextLoss();
  }
  return {T, world, renderer, lens, draw, paint, box, cylinder, group, label, texture, shade, batch, dispose,scan};
}
