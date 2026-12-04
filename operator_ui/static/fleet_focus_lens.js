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
    canvas.dataset.shadowView = focus ? "vehicle" : "factory";
    if (!focus) {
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
    if (state.subject === vehicle && time >= state.time && time - state.time < refreshSeconds) return;

    // Use the original sun and depth range. Crop only the light-space XY
    // projection, snapping its centre to the existing shadow texture's texels.
    light.updateWorldMatrix(true, false);
    light.target.updateWorldMatrix(true, false);
    shadow.updateMatrices(light);
    const point = state.point;
    lens.getWorldDirection(point);
    point.z = 0;
    point.normalize().multiplyScalar(4).add(lens.position);
    point.z = 0;
    point.applyMatrix4(camera.matrixWorldInverse);
    const texel = 2 * halfWidthM / shadow.mapSize.x;
    const x = Math.round(point.x / texel) * texel;
    const y = Math.round(point.y / texel) * texel;
    Object.assign(camera, {left: x - halfWidthM, right: x + halfWidthM,
      bottom: y - halfWidthM, top: y + halfWidthM});
    camera.updateProjectionMatrix();
    shadow.normalBias = Math.min(state.normalBias, .0025);
    renderer.shadowMap.needsUpdate = true;
    state.subject = vehicle;
    state.time = time;
  };
})();
