/* A driving view in the surveyed metre frame. The carrier's +X axis points forward. */
function createSquareDriveFollow(T, camera, door) {
  const eye = new T.Vector3(), aim = new T.Vector3();
  const subject = new T.Vector3(), road = new T.Vector3();
  let heading = null, reverse = 0;
  const clamp = (n, low, high) => Math.min(high, Math.max(low, n));
  return {
    reset() { heading = null; reverse = 0; },
    get inspection() {
      if (heading === null) return null;
      camera.updateMatrixWorld(true);
      const screen = point => {
        const p = point.clone().project(camera);
        return [(1 + p.x) / 2, (1 - p.y) / 2];
      };
      return {eye_m:eye.toArray(), aim_m:aim.toArray(), heading_rad:heading, reverse_blend:reverse,
        subject_uv:screen(subject), road_uv:screen(road), road_m:road.toArray()};
    },
    update(x, y, yaw, speed, dt) {
      // Dampen steering independently from vehicle translation. Backing does not swap shoulders.
      if (heading === null) heading = yaw;
      const angle = Math.atan2(Math.sin(yaw - heading), Math.cos(yaw - heading));
      heading += angle * -Math.expm1(-7 * dt);
      const direction = speed < -.06 ? 1 : speed > .06 ? 0 : reverse;
      reverse += (direction - reverse) * -Math.expm1(-3 * dt);
      const portrait = clamp((1.25 - camera.aspect) / .85, 0, 1);
      const rear = 2.55 + .55 * portrait + .22 * reverse;
      const side = .50 - .18 * portrait, c = Math.cos(heading), s = Math.sin(heading);
      eye.set(x - rear*c + side*s, y - rear*s - side*c, 1.44 + .10 * reverse);
      // The lintel and jamb are solid. Keep the camera on the aisle side of the jamb
      // as its sightline passes through the portal, including a turn close to either jamb.
      const gateX = door.center_xy_m[0], gateY = door.center_xy_m[1];
      const gateDistance = Math.max(0, Math.min(x, eye.x) - gateX, gateX - Math.max(x, eye.x));
      const halfOpening = door.clear_width_m / 2 - .20 + Math.max(0, gateDistance - .18);
      eye.y = clamp(eye.y, gateY - halfOpening, gateY + halfOpening);
      const lead = .77 + .25 * clamp(speed / 1.65, 0, 1) - 1.50 * reverse;
      aim.set(x + lead*c, y + lead*s, .42 - .18 * reverse);
      camera.position.copy(eye);
      camera.lookAt(aim);
      subject.set(x, y, .48);
      const distance = reverse > .5 ? -.95 : 1.85;
      road.set(x + distance * Math.cos(yaw), y + distance * Math.sin(yaw), .02);
    }
  };
}

/* Virtual operator cameras on the moving base link. The exporter supplies registered SI parts. */
function createSquareDriveOnboard(T, camera, base) {
  const parts = /*@ONBOARD_PARTS@*/ null;
  const nose = parts.crash_nose, scanner = parts.front_scanner, tail = parts.rear_crush;
  // endurance_vehicle.body: +Y lens, 1 mm outside its outer glass surface.
  const frontX = nose.center_m[0] + nose.dimensions_m[0] / 2 - .042 + .0063 + .0005 + .001;
  // The rear virtual eye clears the marker lamps on the tail fascia (square_carrier_finish).
  const rearX = tail.center_m[0] - tail.dimensions_m[0] / 2 - .012;
  const mounts = {
    "onboard-front":new T.Vector3(frontX, scanner.center_m[1] + .016, scanner.center_m[2] + .005),
    "onboard-rear":new T.Vector3(rearX, tail.center_m[1], tail.center_m[2] + tail.dimensions_m[2] / 2 + .019)
  };
  // Pitch and field of view are viewing assumptions, not measured production camera intrinsics.
  const pitch = T.MathUtils.degToRad(4.5);
  const eye = new T.Vector3(), aim = new T.Vector3(), axis = new T.Vector3();
  const forward = new T.Vector3(), rotation = new T.Quaternion();
  let selected = null;
  return {
    update(mode) {
      selected = mode;
      const portraitFov = T.MathUtils.radToDeg(2 * Math.atan(Math.tan(T.MathUtils.degToRad(55) / 2) / camera.aspect));
      const fov = Math.min(99, Math.max(62, portraitFov));
      if (camera.fov !== fov) { camera.fov = fov; camera.updateProjectionMatrix(); }
      base.localToWorld(eye.copy(mounts[mode]));
      base.getWorldQuaternion(rotation);
      axis.set((mode === "onboard-front" ? 1 : -1) * Math.cos(pitch), 0, -Math.sin(pitch));
      forward.copy(axis).applyQuaternion(rotation);
      aim.copy(eye).add(forward);
      camera.up.set(0, 0, 1).applyQuaternion(rotation);
      camera.position.copy(eye);
      camera.lookAt(aim);
    },
    get inspection() {
      if (!selected) return null;
      return {link:"base", mount_local_m:mounts[selected].toArray(), optical_axis_local:axis.toArray(),
        eye_m:eye.toArray(), aim_m:aim.toArray(), forward_world:forward.toArray(), vertical_fov_deg:camera.fov};
    }
  };
}

// The survey is a roof-off cutaway west of the photographic aisle. Complete that
// ceiling for a driver looking back across Dispatch E using the existing steelwork.
function createSquarePracticeRoof(T, ceiling, west) {
  const roof = new T.Group();
  roof.name = "Practice ceiling / western dispatch bays";
  roof.visible = false;
  const skin = ceiling?.children.find(m => m.geometry?.type === "PlaneGeometry");
  if (!skin) return roof;
  const span = skin.geometry.parameters.width * skin.scale.x;
  const seam = skin.position.x - span / 2, length = seam - west;
  if (length <= 0) return roof;

  const sheet = skin.clone();
  sheet.scale.x *= length / span;
  sheet.position.x = (west + seam) / 2;
  roof.add(sheet);
  for (const batch of ceiling.children.filter(m => m.isInstancedMesh)) {
    const transforms = [], matrix = new T.Matrix4(), bounds = new T.Box3();
    if (!batch.geometry.boundingBox) batch.geometry.computeBoundingBox();
    for (let i = 0; i < batch.count; i++) {
      batch.getMatrixAt(i, matrix);
      bounds.copy(batch.geometry.boundingBox).applyMatrix4(matrix);
      if (bounds.max.x - bounds.min.x > span * .95) {
        // Cable tray along the roof. Size its run to the new wall.
        matrix.scale(new T.Vector3(length / span, 1, 1));
        matrix.elements[12] = sheet.position.x;
        transforms.push(matrix.clone());
      } else {
        // Repeat whole fixtures and trusses. Their profiles and light spacing stay full size.
        for (let offset = span; bounds.min.x - offset >= west; offset += span) {
          const instance = matrix.clone();
          instance.elements[12] -= offset;
          transforms.push(instance);
        }
      }
    }
    if (!transforms.length) continue;
    const extension = new T.InstancedMesh(batch.geometry, batch.material, transforms.length);
    transforms.forEach((pose, i) => extension.setMatrixAt(i, pose));
    extension.instanceMatrix.needsUpdate = true;
    extension.castShadow = batch.castShadow;
    extension.receiveShadow = batch.receiveShadow;
    roof.add(extension);
  }
  ceiling.parent.add(roof);
  return roof;
}
