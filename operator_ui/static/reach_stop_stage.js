"use strict";

// One renderer, two viewports. The cameras share their orbit, never their truck poses.
// Only the level floor and SDF shapes represent the test. The hangar and lights are scenery.
function makeBrakeStage({ canvas, screens, T, skin, bytes, onReady }) {
  const view = new T.WebGLRenderer({ canvas, alpha:true, antialias:true, powerPreference:"high-performance" });
  view.autoClear = false;
  view.shadowMap.enabled = true;
  view.shadowMap.type = T.PCFSoftShadowMap;
  view.outputColorSpace = T.SRGBColorSpace;
  view.toneMapping = T.ACESFilmicToneMapping;
  view.toneMappingExposure = 1.05;

  const scene = new T.Scene(), camera = new T.PerspectiveCamera(36,1,.014,65);
  camera.up.set(0,0,1);
  scene.background = new T.Color(0x40545f);
  scene.fog = new T.FogExp2(0x85929e,.038);
  const sky = new T.Scene();
  sky.background = new T.Color(.19,.23,.27);
  for(const [x,y,z,w,h,v] of [[-4,3,4,5,4,4],[2,5,2,1,4,3],[1,-5,5,3,5,4],[-4,-4,2,3,.7,2],[0,0,6,5,5,2]]) {
    const reflector = new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({
      side:T.DoubleSide,color:new T.Color(v,.98*v,.9*v)}));
    reflector.position.set(x,y,z);
    reflector.lookAt(0,0,0);
    sky.add(reflector);
  }
  const ibl = new T.PMREMGenerator(view);
  scene.environment = ibl.fromScene(sky,.035).texture;
  ibl.dispose();
  const hemi = new T.HemisphereLight(0xd6e9fa,0x847865,.86);
  hemi.position.set(0,0,6);
  const key = new T.DirectionalLight(0xffe6c1,4.25);
  key.castShadow = true;
  key.target.position.set(-.8,1,1.1);
  key.position.set(-5.4,-2.5,7);
  key.shadow.mapSize.setScalar(Math.min(2048,view.capabilities.maxTextureSize));
  Object.assign(key.shadow.camera,{left:-3.4,right:3.4,top:3.5,bottom:-3.5,near:.8,far:16});
  key.shadow.camera.updateProjectionMatrix();
  key.shadow.bias = -.00006;
  key.shadow.normalBias = .0014;
  const rim = new T.DirectionalLight(0xb1d8f7,1.08);
  rim.position.set(4,5,4);
  scene.add(key,hemi,key.target,rim);
  const loader = new T.TextureLoader();
  const box = new T.BoxGeometry(1,1,1), sphere = new T.SphereGeometry(1,64,40);
  const mat = (color, roughness=.55, metalness=.2) => new T.MeshStandardMaterial({color,roughness,metalness});
  const texture = (url,color=true,repeat=0) => {
    const t = loader.load(url,onReady);
    if(color)t.colorSpace=T.SRGBColorSpace;
    if(repeat){t.wrapS=t.wrapT=T.RepeatWrapping;t.repeat.set(repeat,repeat)}
    t.anisotropy=Math.min(8,view.capabilities.getMaxAnisotropy());
    return t;
  };
  const floor = new T.Mesh(new T.PlaneGeometry(31,31),new T.MeshStandardMaterial({
    color:0xc6c8c6,map:texture(skin.surfaces.floor,true,11),envMapIntensity:.18,
    roughnessMap:texture(skin.surfaces.floor_rough,false,11),roughness:.92,metalness:.036}));
  // Approximate the fraction of the sky blocked by the four source spheres
  // and underbody. Uses unmodified world Z, never contact flags or force samples.
  const wheels = Array.from({length:4},()=>new T.Vector4());
  const frame = new T.Vector3();
  floor.material.onBeforeCompile=shader=>{
    shader.uniforms.wheelXYZR={value:wheels};
    shader.uniforms.chassis={value:frame};
    shader.vertexShader="varying vec2 pad;\n"+shader.vertexShader.replace(
      "#include <begin_vertex>","#include <begin_vertex>\npad=position.xy;");
    shader.fragmentShader="varying vec2 pad; uniform vec4 wheelXYZR[4]; uniform vec3 chassis;\n"+
      shader.fragmentShader.replace("#include <opaque_fragment>",`
      vec2 delta=pad-chassis.xy;
      vec2 local=mat2(cos(chassis.z),-sin(chassis.z),sin(chassis.z),cos(chassis.z))*delta;
      vec2 edge=max(abs(local)-vec2(0.293,0.111),vec2(0.0));
      float factor=1.0-0.5*exp(-27.0*dot(edge,edge));
      for (int i=0; i<4; ++i) {
        vec3 v=wheelXYZR[i].xyz-vec3(pad,0.0);
        float d=max(length(v),0.00001);
        float r=wheelXYZR[i].w/d;
        factor*=1.0-0.8*min(1.0,r*r*max(v.z,0.0)/d);
      }
      outgoingLight*=factor;
      #include <opaque_fragment>`);
  };
  floor.receiveShadow=true;
  scene.add(floor);
  const boxSets = new Map(), place = new T.Object3D();
  function part(m,x,y,z,w,d,h,angle=0) {
    place.position.set(x,y,z);
    place.rotation.z=angle;
    place.scale.set(w,d,h);
    place.updateMatrix();
    if(!boxSets.has(m))boxSets.set(m,[]);
    boxSets.get(m).push(place.matrix.clone());
  }
  const strut = mat(0x354850), joint = mat(0x23333c), fascia = mat(0x536972), amber = mat(0xe08935),
    panel = mat(0x94a5ac), guard=mat(0x17242a), rubber=mat(0x1c272c,.84,.05),
    paint=mat(0xdb9343,.68,.04), tape=mat(0xbfcaca,.69,.09);
  const lamp = new T.MeshBasicMaterial({color:new T.Color(3.4,4.7,6.1)});
  const glass = new T.MeshBasicMaterial({color:new T.Color(.84,1.17,1.33)});
  for(let k=0;k<4;k++) {
    const a=k*Math.PI/2, c=Math.cos(a), s=Math.sin(a);
    const side=(m,x,y,z,w,d,h)=>part(m,x*c-y*s,x*s+y*c,z,w,d,h,a);
    side(joint,0,10.11,4.25,20.5,.18,8.5);
    side(strut,0,9.95,.65,20,.18,1.3);
    side(amber,0,9.85,1.12,20,.02,.045);
    side(fascia,0,9.96,3.12,20,.16,3.62);
    side(panel,0,9.96,6.69,20,.16,3.5);
    side(rubber,0,9.81,.115,20,.11,.23);
    for(let i=-10;i<10;i+=.25)side(strut,i,9.85,3.07,.015,.045,3.5);
    for(let u=-8;u<=8;u+=4) {
      side(guard,u,9.7,4.2,.22,.44,8.4);
      side(guard,u,9.37,.68,.43,.5,1.36);
      for(const z of [.48,1.07])side(amber,u,9.36,z,.44,.54,.14);
      side(glass,u+2,9.77,5.52,3.69,.1,1.22);
      for(let n=1;n<4;n++)side(strut,u+n,9.68,5.5,.04,.06,1.3);
      side(lamp,u+2,9.66,4.36,2.6,.08,.055);
      side(strut,u,0,8.1,.19,20,.33);
      side(lamp,u,6.1,7.87,.14,3.1,.055);
    }
    // Painted pad registration marks remain fixed as the truck rounds the corner.
    side(tape,0,3.92,.0002,7.85,.029,.0003);
    side(paint,0,4.04,.0002,8.1,.061,.0003);
    for(let i=-3.5;i<4;i+=.5)side(tape,i,3.82,.0002,.021,.12,.0003);
  }
  part(strut,0,0,8.67,21,21,.1);
  for(let u=-9;u<=9;u+=1.5) {
    part(joint,u,0,.00015,.004,20,.0002);
    part(joint,0,u,.00015,20,.004,.0002);
  }
  for(const [material,items] of boxSets) {
    const mesh = new T.InstancedMesh(box,material,items.length);
    items.forEach((v,i)=>mesh.setMatrixAt(i,v));scene.add(mesh);
  }

  const stock = new Map(), batches = new Map();
  for(const [id,entry] of Object.entries(skin.materials)) {
    const m = new T.MeshStandardMaterial({
      color:new T.Color(...entry.color),roughness:entry.rough,metalness:entry.metal,
      emissive:new T.Color(...entry.emit),side:T.DoubleSide,envMapIntensity:1.19});
    if(entry.texture)m.map=texture("data:image/png;base64,"+skin.textures[entry.texture]);
    stock.set(id,m);
  }
  for(const [link,id,data] of skin.batches) {
    const array = new Float32Array(bytes(data).buffer);
    const packed = new T.InterleavedBuffer(array,8);
    const g = new T.BufferGeometry();
    for(const [k,size,n] of [["position",3,0],["normal",3,3],["uv",2,6]])
      g.setAttribute(k,new T.InterleavedBufferAttribute(packed,size,n));
    g.computeBoundingSphere();
    const m = new T.Mesh(g,stock.get(id));
    m.castShadow=m.receiveShadow=true;
    const name="rover/"+link;
    if(!batches.has(name))batches.set(name,new T.Group());
    batches.get(name).add(m);
  }
  const plywood = new T.MeshStandardMaterial({map:texture(skin.surfaces.timber),color:0xc9a682,roughness:.79});
  const label = document.createElement("canvas");
  label.width=640;label.height=420;
  const ctx = label.getContext("2d");
  ctx.fillStyle="#c89861";ctx.fillRect(0,0,640,420);
  let seed=388;
  const random=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
  for(let i=0;i<26000;i++){
    ctx.fillStyle=random()<.5?"#37200b23":"#fffdea23";
    ctx.fillRect(random()*640,random()*420,random()*3+.5,random()*1.2);
  }
  ctx.fillStyle="#e8c486aa";ctx.fillRect(292,0,56,91);ctx.fillRect(292,345,56,75);
  ctx.strokeStyle="#875527";ctx.lineWidth=2;ctx.strokeRect(4,4,632,412);
  ctx.fillStyle="#ede9d6";ctx.fillRect(57,130,260,159);
  ctx.fillStyle="#202d32";ctx.font="600 22px Arial";
  ctx.fillText("SHIPPING F",75,163);ctx.fillRect(75,175,227,2);
  ctx.font="600 33px Arial";ctx.fillText("F-N2-L3-B5",74,218);
  for(let i=0;i<107;i++)ctx.fillRect(76+2.1*i,238,random()*2,31);
  ctx.fillStyle="#39332d";ctx.fillText("↑↑",510,354);
  const paper = new T.CanvasTexture(label);paper.colorSpace=T.SRGBColorSpace;
  const carton = mat(0xffffff,.81,.01);carton.map=paper;
  const core = mat(0x7da4ac), sole = mat(0x506c79), source = mat(0xb9cdda);
  const actors=new Map(), shells=[];
  function build(meta) {
    for(const name of meta.order){
      const obj=new T.Group(), raw=new T.Group(), shell=batches.get(name);
      obj.name=name;
      actors.set(name,obj);scene.add(obj);
      if(shell){obj.add(shell,raw);shells.push([shell,raw])}
      for(const [part,type,size,pose] of meta.shapes[name]) {
        const m = new T.Mesh(type==="box"?box:sphere,
          name.startsWith("pallet")?plywood:name.startsWith("selected")?carton:
          type==="sphere"?sole:part.startsWith("mast")?source:core);
        m.position.fromArray(pose);
        m.rotation.set(pose[3],pose[4],pose[5],"ZYX");
        if(type==="box")m.scale.fromArray(size);else m.scale.setScalar(size[0]);
        m.castShadow=m.receiveShadow=true;
        (shell?raw:obj).add(m);
      }
    }
  }
  const overview = {yaw:5.15,pitch:.098}, close = {yaw:0,pitch:.20};
  let zoomed=false, simple=false, drag;
  const angles=()=>zoomed?close:overview;
  const reset=()=>{
    Object.assign(overview,{yaw:5.15,pitch:.098});
    Object.assign(close,{yaw:0,pitch:.20});
    zoomed=false;simple=false;
  };
  for(const el of screens){
    el.addEventListener("pointerdown",e=>{
      if(!e.isPrimary||e.button!==0)return;
      el.setPointerCapture(e.pointerId);
      drag={x:e.clientX,y:e.clientY,id:e.pointerId};
    });
    el.addEventListener("pointermove",e=>{
      if(!drag||drag.id!==e.pointerId||!el.hasPointerCapture(e.pointerId))return;
      const a=angles();
      a.yaw-=(e.clientX-drag.x)*.01;
      a.pitch=Math.max(.01,Math.min(.9,a.pitch+(e.clientY-drag.y)*.006));
      drag.x=e.clientX;drag.y=e.clientY;
      onReady();
    });
    el.addEventListener("lostpointercapture",()=>{drag=null});
  }
  const center = new T.Vector3();
  const dir = new T.Vector3();
  const inks = [0xffa055,0x56ddc0];
  const trace = new T.Mesh(new T.RingGeometry(.095,.102,56),
    new T.MeshBasicMaterial({side:T.DoubleSide,transparent:true,opacity:.87}));
  scene.add(trace);
  const tireNames=["fl","fr","rl","rr"];
  function draw(runs, frames, wheel) {
    if(!actors.size)build(runs[0].meta);
    for(const [surface,collision] of shells){
      surface.visible=!simple;collision.visible=simple;
    }
    const bounds=canvas.getBoundingClientRect(), scale=Math.min(devicePixelRatio||1,2);
    const w=Math.round(bounds.width*scale),h=Math.round(bounds.height*scale);
    if(!w||!h)return;
    if(canvas.width!==w||canvas.height!==h)view.setSize(w,h,false);
    view.setScissorTest(false);view.setClearColor(0x0,0);view.clear();
    view.setScissorTest(true);
    const published=[];
    screens.forEach((el,i)=>{
      const rect=el.getBoundingClientRect();
      const x=Math.round((rect.left-bounds.left)*scale), y=Math.round((bounds.bottom-rect.bottom)*scale);
      const u=Math.round(rect.width*scale), v=Math.round(rect.height*scale);
      view.setScissor(x,y,u,v);
      view.setViewport(x,y,u,v);
      const {meta}=runs[i],f=frames[i];
      meta.order.forEach((name,j)=>{
        const node=actors.get(name);
        node.position.fromArray(f.pose[j]);node.quaternion.fromArray(f.pose[j],3);
      });
      const body=actors.get("rover/base");
      const tire=actors.get("rover/wheel_"+tireNames[wheel]);
      dir.set(1,0,0).applyQuaternion(body.quaternion);
      const forward=Math.atan2(dir.y,dir.x);
      frame.set(body.position.x,body.position.y,forward);
      tireNames.forEach((name,k)=>{
        const p=actors.get("rover/wheel_"+name).position;
        wheels[k].set(p.x,p.y,p.z,meta.radii[name]);
      });
      trace.position.set(tire.position.x,tire.position.y,.00088);
      trace.material.color.setHex(inks[i]);
      camera.aspect=u/v;
      const compact=u<310*scale;
      const az=zoomed?close.yaw+forward+(wheel%2?-1:1)*(wheel>=2?2.18:.99):overview.yaw;
      const tilt=angles().pitch;
      const distance=zoomed?Math.max(.93,.51/camera.aspect):Math.max(compact?7.72:6.46,3.1/camera.aspect);
      center.copy(zoomed?tire.position:body.position);
      if(!zoomed){
        center.x+=.41*dir.x; center.y+=.41*dir.y;
        center.z=1.71;
        if(!compact&&camera.aspect>1.45){
          center.x+=Math.sin(az)*.38;
          center.y-=Math.cos(az)*.38;
        }
      }else center.z+=.102;
      camera.position.set(center.x+distance*Math.cos(tilt)*Math.cos(az),
                          center.y+distance*Math.cos(tilt)*Math.sin(az),
                          center.z+distance*Math.sin(tilt));
      camera.lookAt(center);
      camera.updateProjectionMatrix();
      view.clear();
      view.render(scene,camera);
      published.push({seq:f.seq,run:meta.run,eye:camera.position.toArray(),target:center.toArray()});
    });
    view.setScissorTest(false);
    canvas.dataset.poses=JSON.stringify(published);
  }
  return {draw,reset,setZoom:v=>{zoomed=v},setSource:v=>{simple=v}};
}
