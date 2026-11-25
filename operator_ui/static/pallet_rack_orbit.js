/* Render the source rack and apply the recorded Gazebo poses, in world metres. */
function makeRackOrbit(canvas,skin){
  const T=THREE;
  T.Object3D.DEFAULT_UP.set(0,0,1);
  const renderer=new T.WebGLRenderer({canvas,antialias:true,powerPreference:"high-performance"});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  renderer.outputColorSpace=T.SRGBColorSpace;
  renderer.toneMapping=T.ACESFilmicToneMapping;
  renderer.toneMappingExposure=1.12;
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(39,1,.035,120),focus=new T.Vector3();
  scene.background=new T.Color(0xc2cbc4);
  const lights=new T.Scene();
  lights.background=new T.Color(.32,.35,.38);
  for(const [x,y,z,a,b,v] of [[-4,-3,5,5,3,4],[4,1,5,3,6,3],[1,-4,1,2,4,1.7]]){
    const panel=new T.Mesh(new T.PlaneGeometry(a,b),new T.MeshBasicMaterial({color:new T.Color(v,v*.97,v*.89),side:T.DoubleSide}));
    panel.position.set(x,y,z);panel.lookAt(0,0,0);lights.add(panel);
  }
  const pmrem=new T.PMREMGenerator(renderer);
  scene.environment=pmrem.fromScene(lights,.04).texture;
  pmrem.dispose();
  scene.add(new T.HemisphereLight(0xeaf3ff,0x956c43,1.5));
  const sun=new T.DirectionalLight(0xffefda,2.3);
  sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);
  Object.assign(sun.shadow.camera,{left:-6,right:6,top:5,bottom:-5,near:.1,far:18});sun.shadow.bias=-.0002;
  scene.add(sun,sun.target);
  const box=new T.BoxGeometry(1,1,1),sphere=new T.SphereGeometry(1,30,22),paper=new T.PlaneGeometry(.60,.47);
  const stock=new Map(),mats=new Map(),truckPieces=new Map();
  const textureLoader=new T.TextureLoader();
  const refresh=()=>{if(!canvas.hidden&&canvas.clientWidth)draw()};
  function imageTexture(url,srgb=true){
    const texture=textureLoader.load(url,refresh);
    if(srgb)texture.colorSpace=T.SRGBColorSpace;
    texture.anisotropy=Math.min(12,renderer.capabilities.getMaxAnisotropy());
    return texture;
  }
  const wood=imageTexture(skin.surfaces.timber),floorColor=imageTexture(skin.surfaces.floor),
        roughness=imageTexture(skin.surfaces.floor_rough,false);
  for(const t of [floorColor,roughness]){t.wrapS=t.wrapT=T.RepeatWrapping;t.repeat.set(19,19)}
  const floor=new T.Mesh(new T.PlaneGeometry(55,55),new T.MeshStandardMaterial({map:floorColor,roughnessMap:roughness,roughness:.85}));
  floor.receiveShadow=true;scene.add(floor);
  for(const [key,mat] of Object.entries(skin.materials)){
    const props={color:new T.Color(...mat.color),roughness:mat.rough,metalness:mat.metal,
                 emissive:new T.Color(...mat.emit),side:T.DoubleSide};
    if(mat.texture)props.map=imageTexture("data:image/png;base64,"+skin.textures[mat.texture]);
    mats.set(key,new T.MeshStandardMaterial(props));
  }
  for(const [link,material,encoded] of skin.batches){
    const array=new Float32Array(rackBytes(encoded).buffer),interleaved=new T.InterleavedBuffer(array,8);
    const geometry=new T.BufferGeometry();
    for(const [key,size,offset] of [["position",3,0],["normal",3,3],["uv",2,6]])
      geometry.setAttribute(key,new T.InterleavedBufferAttribute(interleaved,size,offset));
    geometry.computeBoundingSphere();
    const node=new T.Mesh(geometry,mats.get(material));node.castShadow=node.receiveShadow=true;
    if(!truckPieces.has(link))truckPieces.set(link,[]);
    truckPieces.get(link).push(node);
  }
  function label(id){
    if(stock.has(id))return stock.get(id);
    const sheet=document.createElement("canvas");sheet.width=512;sheet.height=256;
    const ctx=sheet.getContext("2d");ctx.fillStyle="#eceae0";ctx.fillRect(0,0,512,256);
    ctx.fillStyle="#263631";ctx.font="600 26px sans-serif";ctx.fillText("SHIPPING / F",22,44);
    ctx.fillRect(22,56,466,2);ctx.font="bold 58px sans-serif";ctx.fillText(id,18,145);
    ctx.font="22px monospace";ctx.fillText("TIER "+id.split("-")[2].slice(1)+"   BAY "+id.split("-")[3].slice(1),22,200);
    ctx.fillStyle="#c87931";ctx.fillRect(22,219,65,7);
    const t=new T.CanvasTexture(sheet);t.colorSpace=T.SRGBColorSpace;t.anisotropy=8;
    const mat=new T.MeshStandardMaterial({map:t,roughness:.86,side:T.DoubleSide});
    stock.set(id,mat);return mat;
  }
  function material(name,color){
    const key="source "+name.split("_")[0]+"/"+color.join(",");
    if(!mats.has(key)){
      const timber=/^(board_|pallet_|runner_|deck$)/.test(name),metal=/^(post|beam|mast|edge|foot|carriage|tine)/.test(name);
      mats.set(key,new T.MeshStandardMaterial({color:new T.Color(...color).convertSRGBToLinear(),map:timber?wood:null,
        metalness:metal?.45:0,roughness:metal?.43:timber?.78:.89}));
    }
    return mats.get(key);
  }
  let batch=null,run=null,body,actor=[],angle=-2.25,elevation=.27,distance=6.3,orbitX=0,orbitY=0,indexShown=0,sourceShapes=false;
  function setLocal(o,p){
    o.position.fromArray(p);o.rotation.set(p[3],p[4],p[5],"ZYX");
  }
  function mesh(parent,geo,mat){
    const m=new T.Mesh(geo,mat);m.castShadow=m.receiveShadow=true;parent.add(m);return m;
  }
  function stage(r){
    if(batch)scene.remove(batch);
    batch=new T.Group();scene.add(batch);run=r;sourceShapes=false;
    const dynamic=new Map(),optical=new Map();
    for(const [name,p,links] of r.models){
      const model=new T.Group();
      batch.add(model);setLocal(model,p);
      for(const [link,q,parts] of links){
        const key=name+"/"+link,recorded=r.order.includes(key),group=new T.Group();
        if(recorded){batch.add(group);dynamic.set(key,group)}else{model.add(group);setLocal(group,q)}
        if(name==="rover"){
          const skinGroup=new T.Group(),sourceGroup=new T.Group();group.add(skinGroup,sourceGroup);
          for(const m of truckPieces.get(link)||[])skinGroup.add(m);
          sourceGroup.visible=false;optical.set(link,[skinGroup,sourceGroup]);
        }
        const target=name==="rover"?optical.get(link)[1]:group;
        for(const [part,type,size,shape,color] of parts){
          const m=mesh(target,type==="box"?box:sphere,material(part,color));
          setLocal(m,shape);if(type==="box")m.scale.fromArray(size);else m.scale.setScalar(size[0]);
          const stockId=part.startsWith("stock_F_")?part.slice(6).replaceAll("_","-"):name==="selected_carton"?r.slot:null;
          if(stockId){
            const face=mesh(m,paper,label(stockId));face.position.set(0,-.501,-.035);face.rotation.x=Math.PI/2;
          }
        }
      }
    }
    actor=r.order.map(k=>dynamic.get(k));body=r.order.indexOf("rover/base");run.optical=optical;
    const row=r.poseValues;floor.position.set(row[body*7],6,0);
    angle=-2.25;elevation=.28;distance=6.3;orbitX=orbitY=0;
  }
  function setFrame(index){
    if(!run)return;
    indexShown=index;
    let offset=index*actor.length*7;
    for(const obj of actor){
      obj.position.fromArray(run.poseValues,offset);obj.quaternion.fromArray(run.poseValues,offset+3);offset+=7;
    }
    const b=actor[body].position,parcel=actor[run.order.indexOf("selected_carton/parcel")].position;
    focus.set(b.x+orbitX,b.y+.62+orbitY,Math.max(1.05,Math.min(2.,.65+parcel.z*.34)));
    sun.position.set(b.x-4,b.y-3,7);sun.target.position.set(b.x,b.y,0);
    draw();
  }
  let width=0,height=0;
  function draw(){
    if(canvas.hidden||!canvas.clientWidth||!canvas.clientHeight)return;
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(w!==width||h!==height){width=w;height=h;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix()}
    const d=distance*Math.cos(elevation);
    camera.position.set(focus.x+d*Math.cos(angle),focus.y+d*Math.sin(angle),focus.z+distance*Math.sin(elevation));
    camera.lookAt(focus);renderer.render(scene,camera);
  }
  let drag=null;
  canvas.addEventListener("pointerdown",event=>{drag=[event.clientX,event.clientY];canvas.setPointerCapture(event.pointerId)});
  canvas.addEventListener("pointermove",event=>{
    if(!drag)return;
    angle-=(event.clientX-drag[0])*.009;elevation=Math.max(.07,Math.min(1.38,elevation+(event.clientY-drag[1])*.009));
    drag=[event.clientX,event.clientY];draw();
  });
  canvas.addEventListener("pointerup",()=>{drag=null});canvas.addEventListener("pointercancel",()=>{drag=null});
  function zoom(factor){distance=Math.max(2.,Math.min(13,distance*factor));draw()}
  canvas.addEventListener("wheel",event=>{event.preventDefault();zoom(Math.exp(event.deltaY*.001))},{passive:false});
  new ResizeObserver(draw).observe(canvas);
  function inspect(){
    if(!run)return null;
    const links=Object.fromEntries(run.order.map((name,i)=>[name,[...actor[i].position.toArray(),...actor[i].quaternion.toArray()]]));
    return {slot:run.slot,index:indexShown,links,camera:[...camera.position.toArray(),...focus.toArray()],sourceShapes};
  }
  return {stage,setFrame,zoom,inspect,rotate(delta){angle+=delta;draw()},source(on){sourceShapes=on;for(const [art,physics] of run.optical.values()){art.visible=!on;physics.visible=on}draw()}};
}
