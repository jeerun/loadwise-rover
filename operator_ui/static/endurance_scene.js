/* Browser rendering of the same link-local vehicle meshes used for the GPU shots. */
function recordedScene(canvas, asset, shapes, stations, redraw) {
  const T = window.THREE;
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
  const concrete=material(0x9b9d97), stripe=material(0xd8b358), steel=material(0x414c50);
  const rubberFoot=material(0x232b2d);
  const shelf=material(0xad592f), wood=material(0x927653);
  const cartons=[0xb49a73,0xb5a287,0xb19678].map(material);
  if(!stations)block(scene,[2,2,-.052],[38,27,.10], concrete);
  const seam=material(0x797f78);
  for(let i=-5;!stations&&i<=6;i++) {
    block(scene,[i*2,2,-.001],[.008,24,.002],seam);
    block(scene,[2,i*2,-.001],[33,.008,.002],seam);
  }
  for(let i=-3;i<13;i++) block(scene,[i*.8,-.95,.002],[.46,.035,.003],stripe);
  for(let i=0;i<3;i++) block(scene,[5.45,4.3+i*.13,.002],[1.42,.057,.003],stripe);
  for(let bay=0;!stations&&bay<7;bay++) {
    const x=-4.8+bay*2.15;
    for(const dx of [-1.02,1.02]) for(const y of [5.8,6.7]) {
      block(scene,[x+dx,y,1.58],[.060,.063,3.16],steel);
      block(scene,[x+dx,y,.15],[.11,.12,.30],stripe);
    }
    for(let row=0;row<3;row++) {
      const z=.22+row*1.12;
      block(scene,[x,6.25,z],[2.13,.98,.095],shelf);
      for(let i=0;i<3;i++) {
        const h=.38+((bay+row+i)%3)*.1;
        block(scene,[x+(i-1)*.61,6.24,z+.065],[.57,.66,.035],wood);
        block(scene,[x+(i-1)*.61,6.24,z+.085+h/2],[.54,.64,h],cartons[(bay+i+row)%3]);
      }
    }
  }
  scene.add(new T.HemisphereLight(0xedf5ff,0x60584d,stations?1.2:2.0));
  const sun=new T.DirectionalLight(0xffe4c3,3.7);
  sun.position.set(2.5,-5,8);sun.target.position.set(2,1,0);
  sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);
  Object.assign(sun.shadow.camera,stations?{left:-13,right:13,top:11,bottom:-11,near:.1,far:55}:{left:-7,right:7,top:6,bottom:-6,near:.1,far:24});
  if(stations)sun.position.set(-2,-7,16);
  sun.shadow.bias=-.00025; sun.shadow.normalBias=.006; scene.add(sun,sun.target);
  const side=new T.DirectionalLight(0xdcefff,1.4);side.position.set(-3,4,3);scene.add(side);
  // Studio light banks also produce shaped highlights on graphite and machined alloy.
  const lightRoom=new T.Scene();lightRoom.background=new T.Color(0x939995);
  const lightPanel=new T.MeshBasicMaterial({color:new T.Color(3.8,3.8,3.8),side:T.DoubleSide});
  block(lightRoom,[0,-3,4],[6,.4,1],lightPanel);block(lightRoom,[-3,1,2],[.3,4,1],lightPanel);
  const pmrem=new T.PMREMGenerator(renderer);const env=pmrem.fromScene(lightRoom,.08);scene.environment=env.texture;pmrem.dispose();

  const mats={}, geometries={}, models={};
  for(const [id,data] of Object.entries(asset.materials)) {
    mats[id]=new T.MeshStandardMaterial({color:new T.Color(...data.color),metalness:data.metalness,
      roughness:data.roughness,emissive:new T.Color(...data.emissive),side:data.doubleSided?T.DoubleSide:T.FrontSide});
  }
  for(const [id,data] of Object.entries(asset.geometry)) {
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
          const m=new T.Mesh(geometries[id],mats[asset.geometry[id].material]);m.castShadow=true;local.add(m);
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
            const support=links.shelf, [a,b,c]=part.size, h=run.height_m-c/2;
            for(const dx of [-a*.41,a*.41])for(const dy of [-b*.42,b*.42]){
              block(support,[dx,dy,-h/2],[.046,.052,h],steel);
              block(support,[dx,dy,-h+.017],[.10,.115,.035],rubberFoot);
            }
            for(const side of [-1,1])block(support,[side*a*.48,0,-.035],[.036,b,.065],shelf);
            if(run.key==="conveyor"||run.key==="occupied"){
              const belt=material(0x304c4d);
              block(support,[0,0,c/2+.0005],[a-.045,b-.015,.001],belt);
              for(const end of [-1,1])block(support,[0,end*b*.487,c/2+.001],[a-.04,.028,.002],steel);
              block(support,[a*.54,b*.33,-.06],[.13,.18,.13],steel);
            }
          }
        }
      }
      for(const [link,ids] of Object.entries(batches)) for(const id of ids){
        const m=new T.Mesh(geometries[id],mats[asset.geometry[id].material]);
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
    group.visible=false; scene.add(group);return models[key]={group,links};
  }
  const dispatch = stations ? factoryFloor({T,scene,canvas,stations,block,material,redraw}) : null;
  return (panes,view,raw) => {
    const width=canvas.clientWidth,height=canvas.clientHeight;if(!width||!height)return;
    renderer.setSize(width,height,false);renderer.setScissorTest(true);
    panes.forEach(({run,index},i)=>{
      const left=Math.round(i*width/panes.length), right=Math.round((i+1)*width/panes.length);
      const body=model(run,raw);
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
      else{camera.position.set(x+1.85,y-2.32,1.24);camera.lookAt(x,y,.38);}
      camera.updateProjectionMatrix();renderer.setViewport(left,0,right-left,height);renderer.setScissor(left,0,right-left,height);
      if(dispatch){if(mapJob==="scout")body.group.visible=false;const mapCamera=dispatch(run,index,width,height);renderer.render(scene,mapCamera);}
      else renderer.render(scene,camera);
    });renderer.setScissorTest(false);
  };
}
