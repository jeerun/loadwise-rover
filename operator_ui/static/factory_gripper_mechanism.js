/* Attach the shared offline USD/Three optical model to measured Gazebo links.
   The scene owner applies world poses to those links. Each finish is baked
   into one draw per link, so repeated millimetre fasteners stay affordable. */
function factoryGripperMechanism(T, links, record) {
  const art = record.mechanism;
  if (art.schema !== "loadwise-scout-gripper-mechanism/1" || art.units !== "m") {
    throw new Error("Unsupported Scout tooling asset");
  }
  const geometry = new Map();
  for (const [id, row] of Object.entries(art.geometry)) {
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.Float32BufferAttribute(row.positions, 3));
    g.setAttribute("normal", new T.Float32BufferAttribute(row.normals, 3));
    g.setIndex(row.indices);
    geometry.set(id, g);
  }
  const finishes = new Map();
  for (const [id, row] of Object.entries(art.materials)) {
    const color = new T.Color().setRGB(...row.color_srgb, T.SRGBColorSpace);
    const emissive = new T.Color().fromArray(row.emissive || [0, 0, 0]);
    finishes.set(id, new T.MeshStandardMaterial({
      name: row.name, color, emissive, roughness: row.roughness, metalness: row.metalness
    }));
  }
  const mounts = new Map(), batches = new Map();
  for (const part of art.instances) {
    if (!links[part.link]) throw new Error("Missing recorded Scout link "+part.link);
    if (!mounts.has(part.link)) {
      const mount = new T.Group();
      mount.name = "Optical tooling / "+part.link;
      links[part.link].add(mount);
      mounts.set(part.link, mount);
    }
    const key = part.link+"/"+part.material;
    if (!batches.has(key)) batches.set(key, {part, positions: [], normals: [], indices: []});
    const batch = batches.get(key), source = geometry.get(part.geometry);
    const matrix = new T.Matrix4().fromArray(part.matrix);
    const normalMatrix = new T.Matrix3().getNormalMatrix(matrix);
    const at = batch.positions.length/3, v = new T.Vector3();
    for (let i = 0; i < source.attributes.position.count; i++) {
      v.fromBufferAttribute(source.attributes.position, i).applyMatrix4(matrix);
      batch.positions.push(v.x, v.y, v.z);
      v.fromBufferAttribute(source.attributes.normal, i).applyNormalMatrix(normalMatrix);
      batch.normals.push(v.x, v.y, v.z);
    }
    const index = source.index.array, reversed = matrix.determinant() < 0;
    for (let i=0; i<index.length; i+=3) {
      batch.indices.push(at+index[i], at+index[i+(reversed?2:1)], at+index[i+(reversed?1:2)]);
    }
  }
  for (const {part, positions, normals, indices} of batches.values()) {
    const g = new T.BufferGeometry();
    g.setIndex(indices);
    g.setAttribute("position", new T.Float32BufferAttribute(positions, 3));
    g.setAttribute("normal", new T.Float32BufferAttribute(normals, 3));
    g.computeBoundingSphere();
    const m = new T.Mesh(g, finishes.get(part.material));
    m.name = part.link+" / "+m.material.name;
    m.castShadow = m.receiveShadow = true;
    mounts.get(part.link).add(m);
  }
  return {roots: Array.from(mounts.values()), replacedLinks: Array.from(mounts.keys())};
}
