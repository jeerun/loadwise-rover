// The operating floor stays in the surveyed coordinate frame. These distant service
// buildings are optical context, outside the dispatch perimeter and the 2D plan.
function installYardSetting({T, world}, site) {
  const [west,east,south,north] = site.bounds_xy_m;
  const x = (west+east)/2, y = (south+north)/2;
  const horizon = new T.Group();
  horizon.name = "Outside the works · perspective backdrop";
  const parts = [];
  function panel(cx,cy,cz,w,d,h,colour,pitch=0) {
    parts.push({cx,cy,cz,w,d,h,colour,pitch});
  }
  function annex(cx,cy,w,d,h) {
    panel(cx,cy,h/2-.2,w,d,h,0x829097);
    panel(cx,cy,h-.16,w+.14,d+.14,.24,0x5e717a);
    const bays = Math.max(3,Math.floor(w/3));
    for(let i=0;i<bays;i++) {
      const bx = cx-w/2+(i+.5)*w/bays;
      panel(bx,cy,h+.28,w/bays-.06,d*.73,.58,0xa8b7b9);
      panel(bx,cy-d*.365-.025,h+.27,w/bays-.22,.05,.36,0x6c8c98);
      panel(bx,cy,h+.63,w/bays,d*.77,.11,0x788c96,.06);
    }
  }
  annex(west-18,north+14,19,8,3.9);
  annex(east+13,north+17,25,12,4.8);
  annex(west-21,south-16,21,14,4.4);
  annex(east+18,south-18,24,12,4.1);
  // The road and verge terminate below the foreground apron.
  panel(x,y,-.91,east-west+125,north-south+125,.24,0x8b9491);
  const geo = new T.BoxGeometry(1,1,1);
  const finish = new T.MeshBasicMaterial();
  const buildings = new T.InstancedMesh(geo,finish,parts.length);
  const transform = new T.Object3D(), tint = new T.Color();
  for(const [i,p] of parts.entries()){
    transform.position.set(p.cx,p.cy,p.cz);transform.scale.set(p.w,p.d,p.h);
    transform.rotation.x=p.pitch;transform.updateMatrix();
    buildings.setMatrixAt(i,transform.matrix);buildings.setColorAt(i,tint.setHex(p.colour));
  }
  buildings.computeBoundingSphere();
  horizon.add(buildings);
  const skyGeometry = new T.SphereGeometry(72,32,12);
  const key = world.children.find(o=>o.isDirectionalLight);
  const direction = key ? key.position.clone().sub(key.target.position).normalize() : new T.Vector3(-.4,-.65,.65).normalize();
  const skyMaterial = new T.ShaderMaterial({
    side:T.BackSide,depthWrite:false,toneMapped:false,
    uniforms:{sun:{value:direction}},
    vertexShader:`varying vec3 viewRay;
      void main(){vec4 point=modelMatrix*vec4(position,1.);viewRay=point.xyz-cameraPosition;
      gl_Position=projectionMatrix*viewMatrix*point;}`,
    fragmentShader:`uniform vec3 sun;varying vec3 viewRay;
      void main(){vec3 v=normalize(viewRay);
      vec3 sky=mix(vec3(.78,.83,.82),vec3(.26,.42,.56),smoothstep(-.04,.81,v.z));
      sky+=vec3(.16,.105,.047)*pow(max(dot(v,sun),0.),12.);
      gl_FragColor=vec4(sky,1.);
      #include <colorspace_fragment>
      }`
  });
  const sky = new T.Mesh(skyGeometry,skyMaterial);
  sky.position.set(x,y,0);sky.renderOrder=-1000;
  horizon.add(sky);world.add(horizon);
  // The original map frames the surveyed route only. Use the perimeter outline
  // to fit the visible lot, keeping map pins and pointer rays on the same lens.
  const apron=world.getObjectByName("Bedded concrete edge");
  const outline=[], survey=[];
  for(const X of [west,east])for(const Y of [south,north])for(const Z of [0,4.15])survey.push(new T.Vector3(X,Y,Z));
  if(apron){
    apron.updateWorldMatrix(true,false);
    const vertices=apron.geometry.getAttribute("position");
    for(let i=0;i<vertices.count;i++)outline.push(new T.Vector3().fromBufferAttribute(vertices,i).applyMatrix4(apron.matrixWorld));
  }
  let lastCamera="",fit=1;
  const axes=[new T.Vector3(),new T.Vector3()];
  function fitMap(camera){
    const aspect=(camera.right-camera.left)/(camera.top-camera.bottom);
    axes.forEach((axis,i)=>axis.setFromMatrixColumn(camera.matrixWorld,i));
    const key=[aspect,...axes[0].toArray(),...axes[1].toArray()].map(v=>v.toFixed(4)).join();
    if(key!==lastCamera){
      const spans=axes.map(axis=>{
        const old=survey.map(p=>p.dot(axis)),lo=Math.min(...old),hi=Math.max(...old);
        const center=(lo+hi)/2;
        const reach=outline.reduce((max,p)=>Math.max(max,Math.abs(p.dot(axis)-center)),(hi-lo)/2);
        return {size:hi-lo,reach};
      });
      const original=Math.max(spans[0].size/aspect,spans[1].size)*.515;
      fit=Math.min(1,original/Math.max(spans[0].reach/aspect,spans[1].reach)/1.045);
      lastCamera=key;
    }
    if(camera.zoom!==fit){camera.zoom=fit;camera.updateProjectionMatrix();}
  }
  const before = world.onBeforeRender;
  function selectView(renderer,scene,camera,target) {
    before.call(this,renderer,scene,camera,target);
    if(camera.isOrthographicCamera && renderer.domElement.id==="world")fitMap(camera);
    horizon.visible=!!camera.isPerspectiveCamera && !renderer.getRenderTarget();
  }
  horizon.visible=false;world.onBeforeRender=selectView;
  const canvas=document.getElementById("world");
  const old=canvas.style.background;
  canvas.style.background="radial-gradient(ellipse at 49% 36%,#465956 0%,#263a3c 49%,#14252b 87%)";
  return {buildings:4,meshes:2,dispose(){
    if(world.onBeforeRender===selectView)world.onBeforeRender=before;
    canvas.style.background=old;world.remove(horizon);
    geo.dispose();finish.dispose();buildings.dispose();skyGeometry.dispose();skyMaterial.dispose();
  }};
}

function startFactoryEnvironment(site) {
  const version="industrial-floor/1";
  let timer,components,pending=false,closed=false;
  const fittings=document.currentScript?.dataset.fittings;
  const paired=window.frameElement?.id==="pairFloor";
  async function attach(){
    if(document.hidden || closed || pending || components)return;
    const scene=window.fleetVehicleCameraScene?.();
    if(!scene?.reg || !scene.rigs?.size || (paired && parent.document.body.dataset.pair!=="ready")) {
      timer=setTimeout(attach,180);
      return;
    }
    pending=true;
    try {
      // Use the same dock buildings in an ordinary shift and the two-truck camera desk.
      // The latter has already fitted the scene before releasing its dispatch controls.
      if(!paired && fittings){
        if(!window.installPairedScene)await new Promise(resolve=>{
          const script=document.createElement("script");
          script.src="paired-optics.min.js";script.integrity=fittings;script.crossOrigin="anonymous";
          script.onload=script.onerror=resolve;document.head.appendChild(script);
        });
        if(closed)return;
        window.installPairedScene?.(window);
      }
      const architecture=window.installFleetFactoryArchitecture(window,site);
      const atlas=window.installFleetFloorAtlas(window,site);
      if(!architecture.enabled || !atlas.enabled)throw Error("Factory scenery unavailable");
      // Recollect the finished room apertures for the existing optical pass once.
      // Its camera-specific reflections are also used by a standalone map.
      const oldLighting=window.installFleetBayLight?.(window);
      oldLighting?.dispose?.();
      window.installFleetBayLight?.(window);
      const setting=installYardSetting(scene,site);
      components={architecture,atlas,setting};
      window.fleetEnvironmentInspection=()=>({version,...components});
      document.documentElement.dataset.factoryEnvironment=version;
    } catch(error) {
      document.documentElement.dataset.factoryEnvironment="unavailable";
      console.warn("Factory environment:",error);
    }
  }
  function resume(){if(!document.hidden && !components){clearTimeout(timer);attach();}}
  document.addEventListener("visibilitychange",resume);
  window.addEventListener("pagehide",e=>{
    if(e.persisted)return;
    closed=true;
    clearTimeout(timer);document.removeEventListener("visibilitychange",resume);
    if(components)for(const part of [components.setting,components.atlas,components.architecture])part.dispose?.();
  },{once:true});
  attach();
}
