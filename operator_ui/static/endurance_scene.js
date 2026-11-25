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
  scene.background = new T.Color(0x9baba9);
  scene.fog = new T.FogExp2(0xabb6b2, .048);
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
  const shelf=material(0xad592f), wood=material(0x927653);
  const cartons=[0xb49a73,0xb5a287,0xb19678].map(material);
  block(scene,[2,2,-.052],[38,27,.10], concrete);
  const seam=material(0x797f78);
  for(let i=-5;i<=6;i++) {
    block(scene,[i*2,2,-.001],[.008,24,.002],seam);
    block(scene,[2,i*2,-.001],[33,.008,.002],seam);
  }
  for(let i=-3;i<13;i++) block(scene,[i*.8,-.95,.002],[.46,.035,.003],stripe);
  for(let i=0;i<3;i++) block(scene,[5.45,4.3+i*.13,.002],[1.42,.057,.003],stripe);
  for(let bay=0;bay<7;bay++) {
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
  Object.assign(sun.shadow.camera,{left:-7,right:7,top:6,bottom:-6,near:.1,far:24});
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
  function model(profile, raw) {
    const key=profile+raw; if(models[key]) return models[key];
    const group=new T.Group(), links={};
    for(const name of Object.keys(asset.bind)){links[name]=new T.Group();group.add(links[name]);}
    if(!raw){
      for(const [link,ids] of Object.entries(asset.profiles[profile])) for(const id of ids){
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
      const body=model(run.profile,raw);
      for(const item of Object.values(models))item.group.visible=item===body;
      const pose=run.poses[index][1];
      run.links.forEach((name,j)=>{const p=pose[j],link=body.links[name];link.position.fromArray(p);link.quaternion.fromArray(p,3);});
      const [x,y]=pose[0]; camera.aspect=(right-left)/height;
      if(view==="turn"){camera.position.set(7.95,-3.4,2.0);camera.lookAt(4.65,.38,.4);}
      else if(view==="overhead"){camera.position.set(2.85,1.55,10.6);camera.lookAt(2.8,1.55,0);}
      else{camera.position.set(x+1.85,y-2.32,1.24);camera.lookAt(x,y,.38);}
      camera.updateProjectionMatrix();renderer.setViewport(left,0,right-left,height);renderer.setScissor(left,0,right-left,height);
      if(dispatch){const mapCamera=dispatch(run,index,width,height);renderer.render(scene,mapCamera);}
      else renderer.render(scene,camera);
    });renderer.setScissorTest(false);
  };
}
