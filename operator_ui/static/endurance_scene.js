/* Browser rendering of the same link-local vehicle meshes used for the GPU shots. */
function recordedScene(canvas, asset, shapes, stations, redraw) {
  const T = window.THREE;
  const front=asset.front;
  if(front && (front.schema!=="loadwise-carrier-front/1" || front.model_sha256!==asset.canonical_sha256 ||
    front.links.length!==Object.keys(asset.bind).length || front.links.some(name=>!(name in asset.bind)))){
    throw Error("Carrier bodywork does not match the recorded vehicle.");
  }
  const geometryData={...asset.geometry,...front?.geometry};
  const materialData={...asset.materials,...front?.materials};
  const renderer = new T.WebGLRenderer({canvas, antialias:true, alpha:false, powerPreference:"high-performance"});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = stations ? .83 : 1.06;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  const scene = new T.Scene();
  scene.background = new T.Color(stations?0x192d33:0x9baba9);
  scene.fog = stations ? null : new T.FogExp2(0xabb6b2, .048);
  const camera = new T.PerspectiveCamera(39, 1, .025, 60);
  camera.up.set(0, 0, 1);
  const material = color => new T.MeshStandardMaterial({color, roughness:.72});
  const cube = new T.BoxGeometry(1,1,1);
  function block(parent, center, size, mat) {
    const m = new T.Mesh(cube, mat);
    m.position.set(...center); m.scale.set(...size);
    m.receiveShadow = true; m.castShadow = true; parent.add(m);
  }
  // Route and station views share the dispatch hall. Each station recording
  // supplies its own shelf, conveyor and pusher through its measured link poses.
  if(!stations)factoryHall(T,scene,data.scout,{receivers:canvas.id==="vehicleView",inspection:false});
  const interior=factoryInterior(T,scene,stations?data.floor_plan.expansion:null);
  const stripe=material(0xd8b358);
  for(let i=-3;i<13;i++)block(scene,[i*.8,-.95,.002],[.46,.035,.003],stripe);
  for(let i=0;i<3;i++)block(scene,[5.45,4.3+i*.13,.002],[1.42,.057,.003],stripe);
  scene.add(new T.HemisphereLight(0xedf5ff,0x60584d,stations?1.2:2.0));
  const sun=new T.DirectionalLight(0xffe4c3,3.7);
  sun.position.set(2.5,-5,8);sun.target.position.set(2,1,0);
  sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);
  Object.assign(sun.shadow.camera,stations?{left:-13,right:13,top:11,bottom:-11,near:.1,far:55}:{left:-7,right:7,top:6,bottom:-6,near:.1,far:24});
  if(stations)sun.position.set(-2,-7,16);
  sun.shadow.bias=-.00025; sun.shadow.normalBias=.006; scene.add(sun,sun.target);
  const side=new T.DirectionalLight(0xdcefff,1.4);side.position.set(-3,4,3);scene.add(side);
  // Convolve measured shop radiance for the materials; the background is the
  // actual navigable building. No photograph is placed behind the geometry.
  const generator=new T.PMREMGenerator(renderer);
  const source=factoryShopLight(T);
  const environment=generator.fromEquirectangular(source);
  scene.environment=environment.texture;generator.dispose();

  const mats={}, geometries={}, models={};
  for(const [id,data] of Object.entries(materialData)) {
    mats[id]=new T.MeshStandardMaterial({name:id,color:new T.Color(...data.color),metalness:data.metalness,
      roughness:data.roughness,emissive:new T.Color(...data.emissive),side:data.doubleSided?T.DoubleSide:T.FrontSide});
  }
  for(const [id,data] of Object.entries(geometryData)) {
    const g=new T.BufferGeometry();
    for(const field of ["position","normal","uv"]) if(data[field]) g.setAttribute(field,new T.Float32BufferAttribute(data[field],field==="uv"?2:3));
    g.setIndex(data.index);geometries[id]=g;
  }
  function model(run, raw) {
    const profile=run.profile, released=Boolean(run.fixture);
    const key=profile+raw+(released?run.run_id:""); if(models[key]) return models[key];
    const group=new T.Group(), links={};
    for(const name of Object.keys(asset.bind)){links[name]=new T.Group();group.add(links[name]);}
    if(!raw){
      let batches=asset.profiles[profile];
      if(released){
        const separated=asset.release.profiles[profile];
        links.case=new T.Group();group.add(links.case);
        const center=asset.payload_centers_m[profile], local=new T.Group();
        local.position.set(-center[0],-center[1],-center[2]);links.case.add(local);
        for(const id of separated.case){
          const m=new T.Mesh(geometries[id],mats[geometryData[id].material]);m.castShadow=true;local.add(m);
        }
        batches={...batches,base:separated.carrier};
        for(const part of run.fixture){
          if(!links[part.link]){links[part.link]=new T.Group();group.add(links[part.link]);}
          const g=part.shape==="box"?new T.BoxGeometry(...part.size):new T.CylinderGeometry(part.radius,part.radius,part.length,32);
          if(part.shape==="cylinder")g.rotateX(Math.PI/2);
          const tex=material(part.color);
          const mesh=new T.Mesh(g,tex);mesh.position.set(...part.pose.slice(0,3));
          mesh.rotation.set(...part.pose.slice(3),"ZYX");mesh.castShadow=true;mesh.receiveShadow=true;links[part.link].add(mesh);
          if(part.link==="shelf"&&part.pose.every(v=>v===0)&&part.shape==="box"){
            const tube=new T.CylinderGeometry(.5,.5,1,24), palette={
              graphite:0x273437,zinc:0x859699,steel:0x2d464f,beam:0xa45428,store:0x535f56,motor:0x47686e,line:0x475e64};
            const finishes={};
            const local=(g,name,x,y,z,a,b,c,q)=>{
              if(!finishes[name])finishes[name]=new T.MeshStandardMaterial({name,color:palette[name],
                roughness:name==="graphite"?.76:.48,metalness:["zinc","steel","beam"].includes(name)?.49:.12});
              const m=new T.Mesh(g,finishes[name]);m.position.set(x,y,z);m.scale.set(a,b,c);
              if(q)m.quaternion.copy(q);m.castShadow=true;m.receiveShadow=true;links.shelf.add(m);
            };
            const height=run.poses[0][1][run.links.indexOf("shelf")][2];
            receiverFittings(T,cube,tube,local,...part.size,height,run.key==="conveyor"||run.key==="occupied");

          }
        }
      }
      if(front) {
        const base=released?front.released_bases[profile]:front.bases[profile];
        batches=Object.fromEntries(Object.entries(batches).map(([link,ids])=>[
          link,[...(link==="base"?base:ids),...(front.trim[link]||[])]
        ]));
      }
      for(const [link,ids] of Object.entries(batches)) for(const id of ids){
        const m=new T.Mesh(geometries[id],mats[geometryData[id].material]);
        m.castShadow=true;m.receiveShadow=true;links[link].add(m);
      }
    } else {
      const mat=new T.MeshStandardMaterial({color:0x78a597,wireframe:true});
      for(const s of shapes[profile]){
        let g;
        if(s.shape==="box") g=new T.BoxGeometry(...s.size);
        if(s.shape==="sphere") g=new T.SphereGeometry(s.radius,18,12);
        if(s.shape==="cylinder"){g=new T.CylinderGeometry(s.radius,s.radius,s.length,24);g.rotateX(Math.PI/2);}
        const m=new T.Mesh(g,mat);m.position.set(...s.pose.slice(0,3));
        m.rotation.set(...s.pose.slice(3),"ZYX");links[s.link].add(m);
      }
    }
    if(!raw)surface.decorate(group);
    const corners=[];
    if(!released) for(const link of Object.values(links)) {
      // Each link is still in its authored local frame. Freeze the visual extent
      // before the first recorded pose sets the link translation and rotation.
      const box=new T.Box3().setFromObject(link);
      if(box.isEmpty())continue;
      for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])
        for(const z of [box.min.z,box.max.z])corners.push({link,point:new T.Vector3(x,y,z)});
    }
    group.visible=false; scene.add(group);return models[key]={group,links,corners};
  }
  function frameVehicle(body) {
    const points=body.corners.map(({link,point})=>point.clone().applyQuaternion(link.quaternion).add(link.position));
    const center=new T.Box3().setFromPoints(points).getCenter(new T.Vector3());
    const forward=new T.Vector3(1,0,0).applyQuaternion(body.links.base.quaternion);
    const bearing=Math.atan2(forward.y,forward.x)-.74;
    const back=new T.Vector3(Math.cos(bearing),Math.sin(bearing),.34).normalize();
    const right=new T.Vector3(-back.y,back.x,0).normalize(),up=new T.Vector3().crossVectors(back,right);
    const tanY=Math.tan(T.MathUtils.degToRad(camera.fov/2)),tanX=tanY*camera.aspect;
    const extents=points.map(point=>{
      const delta=point.sub(center);
      return [delta.dot(right)/tanX,delta.dot(up)/tanY,delta.dot(back)];
    });
    // All four measured wheel envelopes and the highest case corner must fit
    // even on two narrow comparison panes; reserve room for the camera strip.
    const distance=Math.max(.5,...extents.map(([x,y,z])=>z+Math.max(Math.abs(x)/.86,Math.abs(y)/.80)));
    camera.position.copy(center).addScaledVector(back,distance);
    camera.lookAt(center);
    const xs=extents.map(([x,,z])=>x/(distance-z)),ys=extents.map(([,y,z])=>y/(distance-z));
    canvas.dataset.detailFrame=[Math.min(...xs),Math.max(...xs),Math.min(...ys),Math.max(...ys)].map(v=>v.toFixed(4)).join(",");
  }
  const operations=stations && typeof factoryControlLighting==="function" ? factoryControlLighting(T,scene,renderer,sun,side) : null;
  const dispatch = stations ? factoryFloor({T,scene,canvas,stations,block,material,redraw}) : null;
  const surface=finishFactorySurface(T,scene,renderer,stations?"floor":"cargo");
  return (panes,view,raw) => {
    const width=canvas.clientWidth,height=canvas.clientHeight;if(!width||!height)return;
    renderer.setSize(width,height,false);renderer.setScissorTest(true);
    panes.forEach(({run,index},i)=>{
      const left=Math.round(i*width/panes.length), right=Math.round((i+1)*width/panes.length);
      const body=model(run,raw);
      canvas.dataset.carrierFinish=raw?"source-shapes":front?"workcell-body":"carrier";
      for(const item of Object.values(models))item.group.visible=item===body;
      const pose=run.poses[index][1];
      run.links.forEach((name,j)=>{const p=pose[j],link=body.links[name];if(!link)throw Error("No visual binding for recorded link "+name);link.position.fromArray(p);link.quaternion.fromArray(p,3);});
      const [x,y]=pose[0]; camera.aspect=(right-left)/height;
      if(run.fixture){
        const payload=pose[run.links.indexOf("case")];
        const center=run.camera_center;
        if(view==="overhead"){camera.position.set(center[0],center[1]-.025,center[2]+3.55);camera.lookAt(...center);}
        else if(view==="case"){camera.position.set(payload[0]+1.2,payload[1]-1.38,payload[2]+.83);camera.lookAt(...payload.slice(0,3));}
        else{camera.position.set(center[0]+1.75,center[1]-2.65,center[2]+1.60);camera.lookAt(...center);}
      }
      else if(view==="turn"){camera.position.set(7.95,-3.4,2.0);camera.lookAt(4.65,.38,.4);}
      else if(view==="overhead"){camera.position.set(2.85,1.55,10.6);camera.lookAt(2.8,1.55,0);}
      else if(view==="detail")frameVehicle(body);
      else{camera.position.set(x+1.85,y-2.32,1.24);camera.lookAt(x,y,.38);}
      camera.updateProjectionMatrix();renderer.setViewport(left,0,right-left,height);renderer.setScissor(left,0,right-left,height);
      if(dispatch){operations?.(run,index);if(mapJob==="scout"||mapJob==="packing")body.group.visible=false;const mapCamera=dispatch(run,index,width,height);interior.visible=true;renderer.render(scene,mapCamera);}
      else{interior.visible=view!=="overhead";renderer.render(scene,camera);}
    });renderer.setScissorTest(false);
  };
}
