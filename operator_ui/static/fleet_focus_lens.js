// Frame the existing front-camera shadow map around the part of the aisle the
// driver can inspect. The lens renderer already owns a separate shadow for
// each light; the overhead map uses the factory projection in another context.
const frameFleetLensShadow = (() => {
  const projections = new WeakMap();
  const halfWidthM = 12;
  const refreshSeconds = .10;

  return (scene, renderer, lens, canvas, vehicle) => {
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
