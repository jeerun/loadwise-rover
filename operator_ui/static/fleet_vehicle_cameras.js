/* Browser shift cameras. Each lens rides the corresponding moving scene node. */
(() => {
  "use strict";

  // Rig axes in metres: +X forward, +Y left and +Z up. The carrier uses
  // the registered front optical centre from capture_onboard_optics.py.
  // The two virtual inspection mounts clear the forklift's 0.900 m mast
  // and the Scout's 0.470 m enclosure in their registered mesh poses.
  const mounts = {
    carrier: {position: [.5308, .016, .152], pitch: -4.5, horizontalFov: 115},
    forklift: {position: [.28, 0, .916], pitch: -12, horizontalFov: 100},
    scout: {position: [.05, 0, .498], pitch: -7, horizontalFov: 104}
  };
  let renderer, lens, eye, forward, target, rotation;
  let contextUnavailable = false;
  const frames = new WeakMap();
  const localShadows = new Map();
  let lastShadowClock = -Infinity;
  let mapSurface;
  let mapFrame = 0;

  // The ordinary map renderer owns the orbit and plan canvases. Orbit
  // preserves its framebuffer. Keep a reference after a finished map draw
  // and copy pixels only when a visible camera switcher requests them.
  window.observeFleetMapCanvas = source => {
    mapSurface = source;
    mapFrame++;
  };

  window.renderFleetMapThumbnail = canvas => {
    if (document.hidden) return false;
    const plan = document.getElementById("diagram");
    const source = mapSurface && !mapSurface.hidden ? mapSurface :
      (plan && !plan.hidden ? plan : document.getElementById("world"));
    const ctx = canvas.getContext("2d", {alpha: false});
    if (!ctx || !source?.width || !source.height || !canvas.width || !canvas.height) {
      canvas.dataset.mapStatus = canvas.dataset.cameraStatus = "unavailable";
      delete canvas.dataset.mapSource;
      delete canvas.dataset.mapSample;
      return false;
    }
    const scale = Math.min(canvas.width / source.width, canvas.height / source.height);
    const w = Math.round(source.width * scale), h = Math.round(source.height * scale);
    const x = Math.floor((canvas.width - w) / 2), y = Math.floor((canvas.height - h) / 2);
    ctx.fillStyle = "#31453d";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(source, x, y, w, h);
    canvas.dataset.mapSource = source.id;
    canvas.dataset.mapSample = JSON.stringify({source: source.id, width: source.width, height: source.height,
      dest: [x, y, w, h], frame: mapFrame});
    canvas.dataset.mapStatus = canvas.dataset.cameraStatus = "ready";
    return true;
  };

  function start(T) {
    if (renderer || contextUnavailable) return;
    try {
      renderer = new T.WebGLRenderer({alpha: false, antialias: true, powerPreference: "high-performance"});
    } catch {
      contextUnavailable = true;
      return;
    }
    renderer.setPixelRatio(1);
    renderer.setClearColor(0xa8b5b6, 1);
    renderer.outputColorSpace = T.SRGBColorSpace;
    renderer.toneMapping = T.ACESFilmicToneMapping;
    renderer.toneMappingExposure = .90;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = T.PCFSoftShadowMap;
    renderer.shadowMap.autoUpdate = false;
    renderer.domElement.addEventListener("webglcontextlost", () => { contextUnavailable = true; });
    renderer.domElement.addEventListener("webglcontextrestored", () => { contextUnavailable = false; });
    lens = new T.PerspectiveCamera(60, 16 / 9, .025, 100);
    lens.up.set(0, 0, 1);
    eye = new T.Vector3();
    forward = new T.Vector3();
    target = new T.Vector3();
    rotation = new T.Quaternion();
  }

  function unavailable(canvas) {
    canvas.dataset.cameraStatus = "unavailable";
    delete canvas.dataset.cameraSample;
    if (frames.has(canvas)) canvas.getContext("2d")?.clearRect(0, 0, canvas.width, canvas.height);
    frames.delete(canvas);
  }

  function photograph(scene, {vehicle, canvas}) {
    const actor = scene.actors.get(vehicle), rig = scene.rigs.get(vehicle);
    const mount = actor && mounts[actor.kind];
    const context = canvas.getContext("2d", {alpha: false});
    if (!rig || !mount || !context) {
      unavailable(canvas);
      return false;
    }
    const width = canvas.width, height = canvas.height;
    const pitch = mount.pitch * Math.PI / 180;
    rig.updateWorldMatrix(true, false);
    eye.fromArray(mount.position).applyMatrix4(rig.matrixWorld);
    rig.getWorldQuaternion(rotation);
    forward.set(Math.cos(pitch), 0, Math.sin(pitch)).applyQuaternion(rotation).normalize();
    lens.position.copy(eye);
    lens.lookAt(target.copy(eye).add(forward));
    lens.aspect = width / height;
    lens.fov = 2 * Math.atan(Math.tan(mount.horizontalFov * Math.PI / 360) / lens.aspect) * 180 / Math.PI;
    lens.updateProjectionMatrix();
    renderer.setViewport(0, 0, width, height);
    renderer.setScissor(0, 0, width, height);
    renderer.render(scene.world, lens);
    const surface = renderer.domElement;
    // WebGL's viewport starts at the bottom left. CanvasImageSource starts
    // at the top left. Copy while this context's framebuffer is still valid.
    context.drawImage(surface, 0, surface.height - height, width, height, 0, 0, width, height);
    const frame = (frames.get(canvas) || 0) + 1;
    frames.set(canvas, frame);
    canvas.dataset.cameraSample = JSON.stringify({
      vehicle, kind: actor.kind, xy_m: [...actor.xy], heading_rad: actor.angle,
      eye_m: eye.toArray(), forward: forward.toArray(), local_mount_m: mount.position,
      pitch_rad: pitch, elapsed_s: scene.clock(), frame
    });
    canvas.dataset.cameraStatus = "ready";
    return true;
  }

  window.renderFleetVehicleCameras = function (views) {
    if (document.hidden || !views.length) return 0;
    const scene = window.fleetVehicleCameraScene?.();
    if (!scene?.active() || !scene.reg) {
      views.forEach(({canvas}) => unavailable(canvas));
      return 0;
    }
    start(scene.T);
    if (!renderer || contextUnavailable) {
      views.forEach(({canvas}) => unavailable(canvas));
      return 0;
    }
    const sized = views.filter(({canvas}) => canvas.width > 0 && canvas.height > 0);
    if (!sized.length) return 0;
    const width = Math.max(...sized.map(({canvas}) => canvas.width));
    const height = Math.max(...sized.map(({canvas}) => canvas.height));
    if (renderer.domElement.width !== width || renderer.domElement.height !== height) {
      renderer.setSize(width, height, false);
    }
    renderer.setScissorTest(true);
    const visibility = [];
    const setVisible = (object, visible) => {
      if (object && object.visible !== visible) {
        visibility.push([object, object.visible]);
        object.visible = visible;
      }
    };
    let count = 0;
    const originalShadows = [];
    try {
      // The roof is removable for the overhead map. Route traces are
      // screen annotations. Restore both before returning to its draw loop.
      setVisible(scene.reg.aisleFinish?.ceiling, true);
      setVisible(scene.reg.packingCeiling, true);
      for (const trail of scene.trails.values()) setVisible(trail, false);
      // Three stores shadow textures on lights. Separate contexts cannot
      // share the overhead map's texture. Give this pass its own shadow
      // resources and refresh them at most once across a batch of cameras.
      for (const light of scene.world.children) {
        if (!light.isLight || !light.castShadow || !light.shadow) continue;
        if (!localShadows.has(light)) {
          const shadow = light.shadow.clone();
          shadow.mapSize.set(2048, 2048);
          localShadows.set(light, shadow);
        }
        originalShadows.push([light, light.shadow]);
        light.shadow = localShadows.get(light);
      }
      const clock = scene.clock();
      if (clock < lastShadowClock || clock - lastShadowClock >= .25) {
        renderer.shadowMap.needsUpdate = true;
        lastShadowClock = clock;
      }
      for (const view of sized) {
        if (photograph(scene, view)) count++;
      }
    } finally {
      for (const [light, shadow] of originalShadows) light.shadow = shadow;
      for (const [object, visible] of visibility) object.visible = visible;
    }
    return count;
  };

  window.addEventListener("pagehide", event => {
    if (!event.persisted && renderer) {
      for (const shadow of localShadows.values()) shadow.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
    }
  });
})();
