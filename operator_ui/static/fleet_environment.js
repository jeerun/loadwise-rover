// Shared workshop finishes. Keep all material changes reversible and local to
// the original visuals; the registered rigs, carton envelopes and IDs are untouched.
function installWorksFinish({T,world,reg,rigs}) {
  const restore=[],seen=new Set(),materials=new Set(),tints=new Map();
  const set=(obj,key,v)=>{const old=obj[key];obj[key]=v;restore.push(()=>obj[key]=old);};
  const colour=(obj,hex)=>{const old=obj.clone();obj.setHex(hex);restore.push(()=>obj.copy(old));};
  const sky=world.children.find(o=>o.isHemisphereLight),sun=world.children.find(o=>o.isDirectionalLight&&o.castShadow);
  if(sky){colour(sky.color,0xcbdde6);colour(sky.groundColor,0x807363);set(sky,"intensity",.68);}
  if(sun){colour(sun.color,0xffe2bd);set(sun,"intensity",2.80);}
  // A warmer low-angle key and blue diffuse return separate the high steel,
  // book-matched cladding, dusty paper and satin rubber across every camera.
  // Instance colours provide mill-lot and recycled-paper variation on existing
  // stock; each box keeps its original labels, footprint and support height.
  const boxStock=/(?:^|\/\s*)(?:kraft|carton|Dispatch_053)$/i;
  const matrix=new T.Matrix4(),base=new T.Color(),tint=new T.Color();
  const paper=[0xcab697,0xa58f74,0xd1b486,0xd7c6a4,0xc1a37d,0xebd5b3];
  for(const bank of [reg.north,reg.south])bank.traverse(o=>{
    const m=o.material;
    if(!o.isInstancedMesh||!m?.isMeshStandardMaterial||!boxStock.test(m.name))return;
    const previous=o.instanceColor;
    if(previous)o.instanceColor=previous.clone();
    for(let i=0;i<o.count;i++){
      o.getMatrixAt(i,matrix);const p=matrix.elements;
      const seed=Math.abs(Math.round(p[12]*967+p[13]*349+p[14]*587));
      if(previous)base.fromArray(previous.array,i*3);else base.setRGB(1,1,1);
      tint.setHex(paper[seed%paper.length]);base.lerp(base.clone().multiply(tint),.60);
      o.setColorAt(i,base);
    }
    o.instanceColor.needsUpdate=true;tints.set(o,previous);
  });
  // The receiving hall's ivory finish is shared by a 19.1 m slab and machine
  // bodies. Select upward faces at the surveyed floor elevation inside the
  // shader. Stock, sensor housings and machine covers retain their own finish.
  let scan;
  reg.south.traverse(o=>{if(o.material?.name==="Sealed facility floor")scan=o.material;});
  const tiled=t=>{
    if(t.wrapS===T.RepeatWrapping && t.wrapT===T.RepeatWrapping)return t;
    const tile=t.clone();tile.wrapS=tile.wrapT=T.RepeatWrapping;tile.anisotropy=8;tile.needsUpdate=true;
    restore.push(()=>tile.dispose());return tile;
  };
  const slabs=new Set();
  if(scan?.map&&scan.normalMap){
    const diffuse=tiled(scan.map),grain=tiled(scan.normalMap);
    reg.north.traverse(o=>{
      const m=o.material;
      if(m?.isMeshStandardMaterial && !m.map &&
        (/^Survey \/ (?:ivory|store|line|paint)$/.test(m.name) || (m.name==="concrete"&&!world.userData.pairedFinishes)))slabs.add(m);
    });
    for(const m of slabs){
      const previous=m.onBeforeCompile,cache=m.customProgramCacheKey,base=cache.call(m);
      m.onBeforeCompile=function(shader,renderer){
        previous.call(this,shader,renderer);
        shader.uniforms.worksAlbedo={value:diffuse};shader.uniforms.worksGrain={value:grain};
        shader.vertexShader="varying vec3 worksPoint; varying float worksUp;\n"+shader.vertexShader.replace("#include <project_vertex>",`
          #include <project_vertex>
          mat4 worksModel=modelMatrix;
          #ifdef USE_INSTANCING
            worksModel=worksModel*instanceMatrix;
          #endif
          worksPoint=(worksModel*vec4(transformed,1.)).xyz;
          worksUp=normalize(mat3(worksModel)*normal).z;`);
        shader.fragmentShader="varying vec3 worksPoint; varying float worksUp; uniform sampler2D worksAlbedo; uniform sampler2D worksGrain;\n"+
          shader.fragmentShader.replace("#include <color_fragment>",`
          #include <color_fragment>
          bool worksSlab=worksUp>.96 && abs(worksPoint.z)<.012;
          vec2 worksUV=worksPoint.xy*.50;
          float worksGrit=texture2D(worksAlbedo,worksUV).r;
          float worksWear=texture2D(worksAlbedo,vec2(-worksUV.y,worksUV.x)*.27+.41).g;
          if(worksSlab)diffuseColor.rgb*=clamp(.35+1.23*worksGrit+.57*worksWear,.32,1.12);`)
          .replace("#include <roughnessmap_fragment>",`
          #include <roughnessmap_fragment>
          if(worksSlab)roughnessFactor=clamp(.53+.48*worksWear+.18*worksGrit,.47,.83);`)
          .replace("#include <normal_fragment_maps>",`
          #include <normal_fragment_maps>
          if(worksSlab){vec2 relief=texture2D(worksGrain,worksUV).xy*2.-1.;
            normal=normalize(normal+mat3(viewMatrix)*vec3(relief*.23,0.));}`);
      };
      m.customProgramCacheKey=()=>base+"/receiving-slab";
      m.needsUpdate=true;restore.push(()=>{m.onBeforeCompile=previous;m.customProgramCacheKey=cache;m.needsUpdate=true;});
    }
  }
  for(const rig of rigs.values())rig.traverse(o=>{
    const m=o.material;if(!m?.isMeshStandardMaterial||seen.has(m))return;
    seen.add(m);
    // Preserve physical clearcoat, textures and pre-finished livery. Only set
    // the optical response for recognizable metal, casing and grip finishes.
    if(/rubber|tread|gasket|caseSeal/i.test(m.name)){
      set(m,"roughness",Math.max(.75,m.roughness));set(m,"metalness",Math.min(.055,m.metalness));
    }else if(/machined|beadblast|titanium|lift bearing|machined hub/i.test(m.name)){
      set(m,"roughness",Math.min(.33,Math.max(.23,m.roughness)));set(m,"envMapIntensity",Math.max(1.34,m.envMapIntensity));
    }else if(/enamel|pressedGraphite|mixedForkSaffron|mixedForkIvory|painted cast|gunmetal blue/i.test(m.name)){
      set(m,"roughness",Math.min(.37,m.roughness));set(m,"envMapIntensity",Math.max(1.22,m.envMapIntensity));
    }else return;
    materials.add(m);
  });
  return {vehicleFinishes:materials.size,stockMeshes:tints.size,stockInstances:[...tints.keys()].reduce((n,m)=>n+m.count,0),texturedSlabFinishes:slabs.size,
    dispose(){for(const [mesh,original] of tints)mesh.instanceColor=original;for(const undo of restore.reverse())undo();}};
}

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
  const finish = new T.MeshStandardMaterial({roughness:.83,metalness:.10});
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

function startFactoryEnvironment() {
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
    const {site}=scene;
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
      const finishes=installWorksFinish(scene);
      const architecture=window.installFleetFactoryArchitecture(window,site);
      const atlas=window.installFleetFloorAtlas(window,site);
      if(!architecture.enabled || !atlas.enabled)throw Error("Factory scenery unavailable");
      // Recollect the finished room apertures for the existing optical pass once.
      // Its camera-specific reflections are also used by a standalone map.
      const oldLighting=window.installFleetBayLight?.(window);
      oldLighting?.dispose?.();
      window.installFleetBayLight?.(window);
      const setting=installYardSetting(scene,site);
      components={architecture,atlas,setting,finishes};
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
    if(components)for(const part of [components.setting,components.atlas,components.architecture,components.finishes])part.dispose?.();
  },{once:true});
  attach();
}
startFactoryEnvironment();
