// Only the secondary WebGL context needs this warm-up. The map and stop
// controls remain interactive while the driver compiles the camera lights.
// Never cache an actor, view, pose or frame here. The next dock refresh
// samples the current simulation, even if the user switched trucks.
const prepareFleetLens = (() => {
  const states = new WeakMap();
  // Glass triggers a second set of shaders. Three draws the opaque factory
  // into a linear buffer first. Match that pass on a tiny target without
  // rendering or changing the map, then restore the lens before we yield.
  function prepareGlass(T, renderer, world, lens) {
    const prior = renderer.getRenderTarget(), tone = renderer.toneMapping;
    const buffer = new T.WebGLRenderTarget(1, 1);
    try {
      renderer.setRenderTarget(buffer);
      renderer.toneMapping = T.NoToneMapping;
      return renderer.compileAsync(world, lens);
    } finally {
      renderer.toneMapping = tone;
      renderer.setRenderTarget(prior);
      buffer.dispose();
    }
  }
  return ({world, T}, renderer, lens, canvas) => {
    if (!canvas.closest("#fleetCameras") || !renderer.compileAsync) return false;
    let state = states.get(renderer);
    if (!state) {
      if (!renderer.extensions.has("KHR_parallel_shader_compile")) return false;
      state = {layers:new Set(), busy:false};
      states.set(renderer, state);
      renderer.domElement.addEventListener("webglcontextlost", () => {
        clearTimeout(state.timer);
        states.delete(renderer);
      }, {once:true});
    }
    if (!state.busy && !state.layers.has(lens.layers.mask)) {
      // Keep the pass on its own refresh. A switch while it runs must
      // compile the current lighting and use the current rig on completion.
      const mask = lens.layers.mask;
      // Layer 0 is the preview / touch pass. The expanded workbay lights
      // have a different mask and only need the existing screen warm-up.
      const linear = !state.glass && mask === 1 && !!T?.WebGLRenderTarget;
      if (linear) state.glass = true;
      else state.layers.add(mask);
      const done = (failed = false) => {
        if (state.busy !== done || states.get(renderer) !== state) return;
        if (failed) state.layers.add(mask);
        state.busy = false;
        clearTimeout(state.timer);
        document.dispatchEvent(new Event("loadwise:lens-ready"));
      };
      // Fall back to the ordinary draw if a driver fails to report completion.
      state.busy = done;
      const fallback = () => done(true);
      state.timer = setTimeout(fallback, 5000);
      try {
        const job = linear ? prepareGlass(T, renderer, world, lens) : renderer.compileAsync(world, lens);
        job.then(() => done(), fallback);
      } catch { fallback(); }
    }
    if (!state.busy) return false;
    delete canvas.dataset.cameraSample;
    canvas.dataset.cameraStatus = "preparing";
    return true;
  };
})();

// Frame the existing front-camera shadow map around the part of the aisle the
// driver can inspect. The lens renderer already owns a separate shadow for
// each light; the overhead map uses the factory projection in another context.
const frameFleetLensShadow = (() => {
  const projections = new WeakMap();
  const halfWidthM = 12;
  const refreshSeconds = .10;

  // These are the actual diffuser apertures in the finished room. Keep the
  // lamp count fixed while the truck crosses from an aisle to a workbay.
  // A private layer leaves the map, mirrors and small camera tiles on their
  // existing light passes. No additional shadow map or geometry pass is needed.
  const lampLayer = 28;
  const desktopLens = matchMedia("(min-width: 1080px) and (any-hover: hover)");
  const lighting = new WeakMap();

  function collectLights(scene) {
    const {T, world} = scene;
    const sources = [], local = new T.Matrix4(), transform = new T.Matrix4();
    const bounds = new T.Box3(), extent = new T.Vector3();
    world.updateMatrixWorld(true);
    world.traverse(mesh => {
      const material = mesh.material;
      if (!mesh.isMesh || !/(?:opal diffuser|Workshop \/ work light)$/i.test(material?.name)) return;
      const geometry = mesh.geometry;
      if (!geometry.boundingBox) geometry.computeBoundingBox();
      for (let i=0; i<(mesh.isInstancedMesh ? mesh.count : 1); i++) {
        if (mesh.isInstancedMesh) mesh.getMatrixAt(i, local);
        else local.identity();
        transform.multiplyMatrices(mesh.matrixWorld, local);
        bounds.copy(geometry.boundingBox).applyMatrix4(transform);
        bounds.getSize(extent);
        if (bounds.min.z < 1.5 || Math.max(extent.x, extent.y) < .4) continue;
        const center = bounds.getCenter(new T.Vector3());
        center.z = bounds.min.z - .012;
        sources.push({center, color:material.emissive, area:extent.x*extent.y, score:0});
      }
    });
    const fixtures = new T.Group();
    fixtures.name = "Onboard workbay lighting";
    const lamps = [];
    for (let i=0; i<Math.min(3, sources.length); i++) {
      const lamp = new T.SpotLight(0xffffff, 0, 8, Math.PI * .37, .78, 2);
      lamp.layers.set(lampLayer);
      fixtures.add(lamp, lamp.target);
      lamps.push(lamp);
    }
    world.add(fixtures);
    window.addEventListener("pagehide", e => {
      if (!e.persisted) { world.remove(fixtures); lighting.delete(world); }
    }, {once:false});
    return {sources, lamps, aim:new T.Vector3()};
  }

  function lightWorkbay(scene, lens, canvas) {
    const expanded = canvas.id === "fleetCameraPicture" && desktopLens.matches && canvas.width >= 720;
    if (!expanded || !window.fleetEnvironmentInspection) {
      lens.layers.disable(lampLayer);
      return;
    }
    let state = lighting.get(scene.world);
    if (!state) { state = collectLights(scene); lighting.set(scene.world, state); }
    lens.layers.enable(lampLayer);
    const {aim, sources, lamps} = state;
    lens.getWorldDirection(aim).multiplyScalar(2.5).add(lens.position);
    for (const f of sources) f.score = f.area / (2 + f.center.distanceToSquared(aim));
    sources.sort((a,b) => b.score-a.score);
    // At the boundary between pools, the fourth aperture sets the fade
    // threshold. Equal-ranking fixtures cross with zero gain at the swap.
    const threshold = sources[lamps.length]?.score || 0;
    for (const [i, lamp] of lamps.entries()) {
      const f = sources[i];
      const blend = scene.T.MathUtils.smoothstep(f.score, threshold, threshold * 1.6 + 1e-6);
      lamp.position.copy(f.center);
      lamp.target.position.copy(f.center);
      lamp.target.position.z -= 1;
      lamp.color.copy(f.color);
      lamp.intensity = 38 * Math.sqrt(f.area) * blend;
    }
  }

  return (scene, renderer, lens, canvas, vehicle) => {
    // The mast casting lies within 5.3 cm of the forklift optic. Clip its near-field
    // glint from the image; the carried pallet and aisle are beyond this housing.
    const near = scene.actors.get(vehicle)?.kind === "forklift" ? .06 : .025;
    if (lens.near !== near) { lens.near = near; lens.updateProjectionMatrix(); }
    lightWorkbay(scene, lens, canvas);
    const light = scene.world.children.find(node => node.isDirectionalLight && node.castShadow);
    const shadow = light?.shadow;
    if (!shadow?.camera.isOrthographicCamera) return;
    const camera = shadow.camera;
    let state = projections.get(shadow);
    if (!state) {
      const {left, right, top, bottom} = camera;
      state = {factory: {left, right, top, bottom}, normalBias: shadow.normalBias,
        point: new scene.T.Vector3(), subject: null, time: -Infinity};
      projections.set(shadow, state);
    }

    const focus = canvas.id === "fleetCameraPicture";
    const preview = !focus && canvas.closest("#fleetCameraPreviews");
    const view = focus ? "vehicle" : preview ? "preview-group" : "factory";
    if (canvas.dataset.shadowView !== view) canvas.dataset.shadowView = view;
    if (!focus && !preview) {
      if (state.subject !== null) {
        Object.assign(camera, state.factory);
        camera.updateProjectionMatrix();
        shadow.normalBias = state.normalBias;
        renderer.shadowMap.needsUpdate = true;
        state.subject = null;
      }
      return;
    }
    const time = scene.clock();
    // The dock retains a stopped truck's lens until the operator resumes it.
    // Use the displayed cameras so a held and a moving truck share coverage.
    const active = preview ? Array.from(preview.children,
      button => scene.actors.get(button.dataset.cameraPreview)).filter(Boolean) : [];
    const subject = preview ? "previews/" + active.map(actor => actor.id).join("/") : vehicle;
    const interval = preview ? .25 : refreshSeconds;
    if (state.subject === subject && time >= state.time && time - state.time < interval) {
      if (preview) canvas.dataset.shadowSpanM = String(camera.right - camera.left);
      return;
    }

    // Use the original sun and depth range. Crop only the light-space XY
    // projection, snapping its centre to the existing shadow texture's texels.
    light.updateWorldMatrix(true, false);
    light.target.updateWorldMatrix(true, false);
    shadow.updateMatrices(light);
    const point = state.point;
    let crop = halfWidthM;
    if (preview && active.length) {
      // Changing the projection for each thumbnail would draw up to five full
      // shadow passes per tick. Bound *all* forward aisles in one light-space
      // square. Keep the caster height and light direction of the measured set.
      let left = Infinity, right = -Infinity, bottom = Infinity, top = -Infinity;
      for (const actor of active) {
        point.set(actor.xy[0] + 4 * Math.cos(actor.angle), actor.xy[1] + 4 * Math.sin(actor.angle), 0);
        point.applyMatrix4(camera.matrixWorldInverse);
        left = Math.min(left, point.x); right = Math.max(right, point.x);
        bottom = Math.min(bottom, point.y); top = Math.max(top, point.y);
      }
      // Round coverage outwards in metre increments. A few centimetres of
      // ordinary motion must not rescale every visible shadow edge.
      crop = 10 + Math.ceil(Math.max(right - left, top - bottom) / 2);
      point.set((left + right) / 2, (top + bottom) / 2, 0);
    } else {
      lens.getWorldDirection(point);
      point.z = 0;
      point.normalize().multiplyScalar(4).add(lens.position);
      point.z = 0;
      point.applyMatrix4(camera.matrixWorldInverse);
    }
    const texel = 2 * crop / shadow.mapSize.x;
    const x = Math.round(point.x / texel) * texel;
    const y = Math.round(point.y / texel) * texel;
    Object.assign(camera, {left: x - crop, right: x + crop, bottom: y - crop, top: y + crop});
    camera.updateProjectionMatrix();
    if (preview) canvas.dataset.shadowSpanM = String(2 * crop);
    shadow.normalBias = Math.min(state.normalBias, .0025);
    renderer.shadowMap.needsUpdate = true;
    state.subject = subject;
    state.time = time;
  };
})();

// Use the same direction as the surveyed floor's baked penumbra. Fill comes
// from the northlights and a warmer key keeps the traffic paint legible.
// Scope it to operating views, including their floor reflections. No change
// to the signed replays, the two-truck comparator or the practice yard.
window.renderFleetView = (() => {
  const lights=new WeakMap();
  return (gl,world,eye,canvas) => {
    if (!window.fleetEnvironmentInspection || world.userData.pairedFinishes ||
        !(canvas ? canvas.closest("#fleetCameras") : eye.isOrthographicCamera))
      return gl.render(world,eye);
    let rig=lights.get(world);
    if(!rig){
      const key=world.children.find(o=>o.isDirectionalLight && o.castShadow);
      const sky=world.children.find(o=>o.isHemisphereLight);
      if(!key||!sky)return gl.render(world,eye);
      rig={key,sky,k:key.color.clone(),s:sky.color.clone(),g:sky.groundColor.clone()};
      lights.set(world,rig);
    }
    const {key,sky,k,s,g}=rig;
    const bounce=world.environmentIntensity, exposure=gl.toneMappingExposure;
    const sun=key.intensity,fill=sky.intensity;
    k.copy(key.color);s.copy(sky.color);g.copy(sky.groundColor);
    try {
      // Fixed values across zone changes, camera switches and indicator lights.
      key.color.setHex(0xffe0bf);key.intensity=canvas ? 4.15 : 4.56;
      sky.color.setHex(0x79aaff);sky.groundColor.setHex(0x899ec3);
      sky.intensity=canvas ? .51 : .38;
      world.environmentIntensity=canvas ? .19 : .14;
      gl.toneMappingExposure=canvas ? .63 : .65;
      return gl.render(world,eye);
    }finally{
      key.color.copy(k);sky.color.copy(s);sky.groundColor.copy(g);
      key.intensity=sun;sky.intensity=fill;
      world.environmentIntensity=bounce;gl.toneMappingExposure=exposure;
    }
  };
})();

// The large front camera gets more samples than the corner tiles. On a
// low-density desktop panel downsample at display size to soften distant
// steelwork. Retain the original cost on touch devices and small CPUs.
// Wakeups, tab changes and lens switches are not render samples. Back off
// once per visit on slow sustained frames, without a resolution oscillation.
window.fleetLensScale = (() => {
  const desktop=matchMedia("(pointer:fine) and (min-width:1080px)");
  let slow=false,last=0,ms=0,count=0;
  return (rect,canvas,active,now) => {
    const w=Math.max(1,rect.width),h=Math.max(1,rect.height),d=devicePixelRatio||1;
    const normal=Math.min(d,1440/w,810/h);
    if(slow || !desktop.matches || !(navigator.hardwareConcurrency>=8))return normal;
    const interval=now-last;
    last=now;
    if(!active || canvas.dataset.cameraStatus!=="ready" || interval<=0 || interval>220){
      count=ms=0;
    }else{
      ms+=interval;
      if(++count===32){
        slow=ms/count>30;
        count=ms=0;
      }
    }
    return slow?normal:Math.min(Math.max(1.5,d),1920/w,1080/h);
  };
})();
