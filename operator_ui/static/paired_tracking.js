// An observer's lens in the same moving factory. Only the camera position is damped.
window.createForkliftTrackingCamera = function createForkliftTrackingCamera(w, surface, layout) {
  const scene = w.fleetVehicleCameraScene();
  const {T, world} = scene;
  const renderer = new T.WebGLRenderer({canvas:surface, antialias:true, powerPreference:"high-performance"});
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = .80;
  renderer.setClearColor(0x9daeb6);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false;
  const lens = new T.PerspectiveCamera(34,1,.045,135);
  lens.up.set(0,0,1);
  const target = new T.Vector3(), eye = new T.Vector3(), desired = new T.Vector3(), direction = new T.Vector3();
  const candidate = new T.Vector3(), cornerEye = new T.Vector3(), step = new T.Vector3();
  const candidates = [[-1.25,-2.15,.96],[-1.25,2.15,.96],[1.85,-1.75,1.02],[1.85,1.75,1.02],
                      [-2.55,-.46,1.2],[-2.55,.46,1.2],[2.55,.46,1.2]];
  const sightPoints = [new T.Vector3(),new T.Vector3(),new T.Vector3(),new T.Vector3()];
  const localChecks = [[-.36,0,.15],[.28,0,.16],[.68,0,.66],[0,0,1]];
  const walls = [], keys = new Set();
  for (const [x0,x1,y0,y1] of layout.banks) {
    for (const plane of [[0,x0,y0,y1],[0,x1,y0,y1],[1,y0,x0,x1],[1,y1,x0,x1]]) {
      if (!keys.has(plane.join())) { keys.add(plane.join()); walls.push(plane); }
    }
  }
  const portals = layout.portals.map(p=>({axis:p.axis==="x"?0:1, xy:p.xy_m, radius:p.width_m/2, height:p.height_m}));
  const props = layout.fixtures;
  function clearSight(a,b) {
    // Same site survey as the map. Keep the lens on the subject's side of a wall,
    // unless the sightline fits through the registered opening.
    for (const [axis,value,lo,hi] of walls) {
      const other = 1-axis;
      const delta = b.getComponent(axis)-a.getComponent(axis);
      if (Math.abs(delta)<1e-6) continue;
      const t = (value-a.getComponent(axis))/delta;
      if (t<0 || t>1.04) continue;
      const cross = T.MathUtils.lerp(a.getComponent(other),b.getComponent(other),t);
      if (cross<lo-.08 || cross>hi+.08) continue;
      if (!portals.some(p=>p.axis===axis && Math.abs(p.xy[axis]-value)<.02 &&
        Math.abs(p.xy[other]-cross)<p.radius-.12 && T.MathUtils.lerp(a.z,b.z,t)<p.height-.12)) return false;
    }
    for (const [cx,cy,sx,sy,sz] of props) {
      // Clip the segment against the survey box, including the observer's near plane.
      let first=0, last=1;
      for (const [start,end,min,max] of [[a.x,b.x,cx-sx/2-.12,cx+sx/2+.12],
        [a.y,b.y,cy-sy/2-.12,cy+sy/2+.12],[a.z,b.z,-.1,sz+.12]]) {
        const d=end-start;
        if (Math.abs(d)<1e-6) { if(start<min || start>max) { first=2; break; } }
        else { const s=(min-start)/d, e=(max-start)/d; first=Math.max(first,Math.min(s,e)); last=Math.min(last,Math.max(s,e)); }
      }
      if (first<=last) return false;
    }
    return true;
  }
  let previousId, lastTime, lastShadow = -Infinity, frame = 0, preference = 0, heldCorner;
  const daylight = world.children.find(light=>light.isDirectionalLight && light.castShadow);
  const key = daylight?.clone(false);
  if (key) {
    key.name="Tracking camera daylight";
    key.target=new T.Object3D();
    key.shadow=daylight.shadow.clone();
    const projection=key.shadow.camera;
    Object.assign(projection,{left:-6,right:6,top:6,bottom:-6,near:.2,far:29});
    projection.updateProjectionMatrix();
    key.shadow.mapSize.set(2048,2048); key.shadow.normalBias=.002; key.shadow.bias=-.00012;
    // Keep the original sun direction. Follow the observed vehicle with a higher-resolution shadow map.
    direction.copy(daylight.position).sub(daylight.target.position).normalize();
  }
  const sunOffset=direction.clone().multiplyScalar(15);
  function draw(id, now) {
    const rig = scene.rigs.get(id), actor = scene.actors.get(id);
    if (!rig || !actor || !scene.active() || !surface.clientWidth || !surface.clientHeight) return false;
    rig.updateWorldMatrix(true,false);
    target.set(.09,0,.51).applyMatrix4(rig.matrixWorld);
    for (let i=0;i<sightPoints.length;i++) sightPoints[i].fromArray(localChecks[i]).applyMatrix4(rig.matrixWorld);
    const visibleBody=position=>sightPoints.every(point=>clearSight(point,position));
    if (id !== previousId) {preference=0;heldCorner=null;}
    const corner = actor.turnState?.waypoint;
    // Hold the observer beside the corner when the floor and truck are both visible.
    // This lets the viewer see the pallet sweep across fixed floor markings.
    if (corner && corner!==heldCorner && previousId===id) cornerEye.copy(eye);
    heldCorner=corner;
    let clear=false;
    if (corner && previousId===id && cornerEye.distanceTo(target)>1.65 &&
        cornerEye.distanceTo(target)<3.9 && visibleBody(cornerEye)) {
      desired.copy(cornerEye);clear=true;
    } else {
      let nearest=Infinity, selected=preference;
      for (const i of candidates.keys()) {
        candidate.fromArray(candidates[i]).applyMatrix4(rig.matrixWorld);
        if(!visibleBody(candidate))continue;
        if(i===preference){desired.copy(candidate);selected=i;clear=true;break;}
        const distance=candidate.distanceToSquared(eye);
        if(distance<nearest){desired.copy(candidate);selected=i;nearest=distance;clear=true;}
      }
      preference=selected;
    }
    if (!clear) desired.set(target.x+.03,target.y+.04,target.z+2.7);
    const dt = (now-lastTime)/1000;
    if (previousId !== id || !Number.isFinite(dt) || dt>.45) eye.copy(desired);
    else {
      step.copy(desired).sub(eye).multiplyScalar(1-Math.exp(-Math.max(0,dt)*6)).clampLength(0,3.8*Math.max(0,dt));
      candidate.copy(eye).add(step);
      if(visibleBody(candidate))eye.copy(candidate);
      else if(!visibleBody(eye))eye.copy(desired);
    }
    previousId=id; lastTime=now;
    const width=Math.min(1600,Math.round(surface.clientWidth*Math.min(devicePixelRatio,1.4)));
    const height=Math.max(1,Math.round(width*surface.clientHeight/surface.clientWidth));
    if (surface.width!==width || surface.height!==height) renderer.setSize(width,height,false);
    lens.aspect=width/height;
    // Portrait layouts keep the entire chassis in frame at the same camera position.
    lens.fov=Math.max(33,2*Math.atan(Math.tan(31*Math.PI/180)/lens.aspect)*180/Math.PI);
    lens.position.copy(eye); lens.lookAt(target); lens.updateProjectionMatrix();
    const visibility = new Map();
    function visible(node, value) {
      if (!node || node.visible===value) return;
      visibility.set(node,node.visible); node.visible=value;
    }
    try {
      visible(scene.reg.aisleFinish?.ceiling,true); visible(scene.reg.packingCeiling,true);
      for (const trace of scene.trails.values()) visible(trace,false);
      if (key) {
        visible(daylight,false);
        key.position.copy(target).add(sunOffset); key.target.position.copy(target);
        world.add(key,key.target);
      }
      const time=scene.clock();
      if (time!==lastShadow || key?.userData.subject!==id) {
        renderer.shadowMap.needsUpdate=true; lastShadow=time; if(key)key.userData.subject=id;
      }
      renderer.render(world,lens);
      surface.dataset.cameraSample=JSON.stringify({vehicle:id,frame:++frame,elapsed_s:time,
        xy_m:[...actor.xy],heading_rad:actor.angle,eye_m:eye.toArray(),forward:lens.getWorldDirection(direction).toArray(),
        target_m:target.toArray(),fov_degrees:lens.fov});
      surface.dataset.cameraStatus="ready";
    } finally {
      if (key) world.remove(key,key.target);
      for (const [node,value] of visibility) node.visible=value;
    }
    return true;
  }
  return {draw,dispose(){
    key?.shadow.dispose();
    renderer.dispose(); renderer.forceContextLoss();
  }};
};
