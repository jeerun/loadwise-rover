async function industrialFloorOrbit(){
  const el=id=>document.getElementById(id);
  async function unpack(id){
    const raw=Uint8Array.from(atob(el(id).textContent.trim()),c=>c.charCodeAt(0));
    return new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
  }
  const [lib,encoded,encodedArt]=await Promise.all(["threeSource","links","mesh"].map(unpack));
  const script=document.createElement("script");script.text=lib;document.head.appendChild(script);
  const T=window.THREE, record=JSON.parse(encoded),mechanism=JSON.parse(encodedArt);
  const canvas=el("orbit"), renderer=new T.WebGLRenderer({canvas,antialias:true});
  renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;
  renderer.toneMappingExposure=1.15;renderer.setPixelRatio(Math.min(2,devicePixelRatio||1));
  renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
  const scene=new T.Scene();scene.background=new T.Color(0xc6cdc6);scene.fog=new T.Fog(0xc6cdc6,8,25);
  const env=new T.PMREMGenerator(renderer);scene.environment=env.fromEquirectangular(factoryShopLight(T)).texture;env.dispose();
  scene.add(new T.HemisphereLight(0xeaf4ff,0x9a8e70,1.4));
  const sun=new T.DirectionalLight(0xffeee1,3);sun.position.set(3,-4,6);sun.target.position.set(2,0,0);scene.add(sun,sun.target);sun.castShadow=true;
  sun.shadow.mapSize.set(2048,2048);Object.assign(sun.shadow.camera,{left:-4,right:4,bottom:-3,top:3,far:16});sun.shadow.normalBias=.0015;
  const camera=new T.PerspectiveCamera(35,1,.025,35);camera.up.set(0,0,1);
  const links={},sources={},cube=new T.BoxGeometry(),round=new T.CylinderGeometry(1,1,1,56).rotateX(Math.PI/2),ball=new T.SphereGeometry(1,36,24);
  for(const link of record.geometry.links){
    const group=new T.Group(),raw=new T.Group();links[link.name]=group;sources[link.name]=raw;group.add(raw);scene.add(group);
    for(const v of link.visuals){
      const course=link.name==="course",color=new T.Color(...v.color.slice(0,3));
      const metal=course&&(v.name.includes("ramp")||v.name==="crown");
      const mesh=new T.Mesh(v.type==="box"?cube:v.type==="sphere"?ball:round,new T.MeshStandardMaterial({color,metalness:metal?.55:.09,roughness:metal?.42:.76}));
      mesh.position.fromArray(v.pose);mesh.quaternion.fromArray(v.pose,3);
      if(v.type==="sphere")mesh.scale.setScalar(v.radius);
      else if(v.type==="cylinder")mesh.scale.set(v.radius,v.radius,v.length);
      else mesh.scale.fromArray(v.size);
      mesh.receiveShadow=true;mesh.castShadow=link.name!=="floor";raw.add(mesh);
    }
  }
  const art=factoryGripperMechanism(T,links,{mechanism}),replaced=new Set(art.replacedLinks);
  const aim=new T.Vector3(2.1,0,.26);
  let yaw=-1.9,elevation=.43,distance=5.95,w=0,h=0;
  function render(){
    if(!canvas.clientWidth||!canvas.clientHeight)return;
    if(w!==canvas.clientWidth||h!==canvas.clientHeight){w=canvas.clientWidth;h=canvas.clientHeight;renderer.setSize(w,h,false);}
    camera.aspect=w/h;camera.updateProjectionMatrix();
    const d=distance*Math.max(1,1.65/camera.aspect);
    camera.position.set(aim.x+d*Math.cos(elevation)*Math.cos(yaw),aim.y+d*Math.cos(elevation)*Math.sin(yaw),aim.z+d*Math.sin(elevation));
    camera.lookAt(aim);renderer.render(scene,camera);
  }
  function original(){for(const node of art.roots)node.visible=!el("raw").checked;
    for(const [name,node] of Object.entries(sources))node.visible=el("raw").checked||!replaced.has(name);render();}
  el("raw").onchange=original;original();
  let drag=null;canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{if(drag){yaw-=(e.clientX-drag[0])*.008;elevation=Math.min(1.48,Math.max(.12,elevation+(e.clientY-drag[1])*.008));drag=[e.clientX,e.clientY];render();}};
  canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;};
  canvas.onwheel=e=>{e.preventDefault();distance=Math.max(2,Math.min(9,distance*Math.exp(e.deltaY*.001)));render();};
  canvas.onkeydown=e=>{if(!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","Home"].includes(e.key))return;e.preventDefault();
    if(e.key==="Home"){yaw=-1.9;elevation=.43;distance=5.95;}else if(e.key==="ArrowLeft"||e.key==="ArrowRight")yaw+=e.key==="ArrowLeft"?.12:-.12;
    else distance=Math.max(2,Math.min(9,distance+(e.key==="ArrowUp"?-.35:.35)));render();};
  new ResizeObserver(render).observe(canvas);
  return {pose(i){for(const [j,pose] of record.poses[i].entries()){
    const obj=links[record.names[j]];obj.position.fromArray(pose);obj.quaternion.fromArray(pose,3);}
    canvas.dataset.frame=i;render();}};
}
