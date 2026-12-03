/* Appearance of the operating fleet. The orbit and onboard renderers share this scene. */
function installFleetWorkshopLighting(T, world, rigs) {
  const sky = world.children.find(light => light.isHemisphereLight);
  if (sky) {
    // THREE's default hemisphere points along +Y. The warehouse uses +Z for height.
    sky.position.set(0, 0, 1);
    sky.color.setHex(0xcbdff4);
    sky.groundColor.setHex(0x736a5f);
    sky.intensity = .88;
  }
  const daylight = world.children.find(light => light.isDirectionalLight && light.castShadow);
  if (daylight) {
    daylight.position.copy(daylight.target.position).add(new T.Vector3(-25, -28, 24));
    daylight.color.setHex(0xffe6c7);
    daylight.intensity = 2.55;
  }

  // One repeating data texture in floor metres. R is the variation in exposed
  // aggregate and G the slower variation in gloss from trowelling and traffic.
  const size = 128, pixels = new Uint8Array(size * size * 4);
  let seed = 62417;
  const random = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296);
  function tileNoise(count) {
    const grid = Float32Array.from({length: count * count}, random);
    const at = (x, y) => grid[(y % count) * count + (x % count)];
    return (u, v) => {
      const gx = u * count, gy = v * count, x = Math.floor(gx), y = Math.floor(gy);
      const fx = gx - x, fy = gy - y;
      const sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy);
      return (1 - sy) * ((1 - sx) * at(x, y) + sx * at(x + 1, y)) +
        sy * ((1 - sx) * at(x, y + 1) + sx * at(x + 1, y + 1));
    };
  }
  const mottling = tileNoise(8), polish = tileNoise(4);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    const i = 4 * (y * size + x), u = x / size, v = y / size;
    pixels[i] = 255 * (.58 * random() + .42 * mottling(u, v));
    pixels[i + 1] = 255 * polish(u, v);
    pixels[i + 3] = 255;
  }
  const aggregate = new T.DataTexture(pixels, size, size);
  aggregate.name = "Workshop aggregate and polish";
  aggregate.wrapS = aggregate.wrapT = T.RepeatWrapping;
  aggregate.generateMipmaps = true;
  aggregate.minFilter = T.LinearMipmapLinearFilter;
  aggregate.magFilter = T.LinearFilter;
  aggregate.anisotropy = 4;
  aggregate.needsUpdate = true;

  function finishFloor(mat) {
    // Preserve the source albedo, normal, roughness maps and the Shipping F grade.
    const previous = mat.onBeforeCompile, previousKey = mat.customProgramCacheKey();
    mat.onBeforeCompile = function(shader, renderer) {
      previous.call(this, shader, renderer);
      shader.uniforms.workshopAggregate = {value: aggregate};
      shader.vertexShader = "varying vec2 workshopFloorXY;\n" + shader.vertexShader.replace(
        "#include <project_vertex>", `#include <project_vertex>
        vec4 workshopFloorVertex = vec4(transformed, 1.0);
        #ifdef USE_INSTANCING
          workshopFloorVertex = instanceMatrix * workshopFloorVertex;
        #endif
        workshopFloorXY = (modelMatrix * workshopFloorVertex).xy;`);
      shader.fragmentShader = "varying vec2 workshopFloorXY;\nuniform sampler2D workshopAggregate;\n" +
        shader.fragmentShader.replace("#include <color_fragment>", `#include <color_fragment>
          vec2 grain = texture2D(workshopAggregate, workshopFloorXY * 0.39).rg;
          diffuseColor.rgb *= 0.91 + grain.r * 0.18;`).replace("#include <roughnessmap_fragment>",
          `#include <roughnessmap_fragment>
          roughnessFactor = clamp(roughnessFactor + (grain.g - 0.5) * 0.29, 0.23, 0.97);`);
    };
    mat.customProgramCacheKey = () => previousKey + "/workshop-floor-1";
    const isRoad = mat.name.endsWith("asphalt");
    if (!mat.roughnessMap) mat.roughness = isRoad ? .80 : .53;
    mat.needsUpdate = true;
  }
  const surfaces = new Set();
  world.traverse(node => {
    if (!node.isMesh) return;
    const mats = Array.isArray(node.material) ? node.material : [node.material];
    for (const mat of mats) {
      if (mat?.isMeshStandardMaterial && /^(Sealed facility floor|concrete|Court \/ (asphalt|concrete)|Factory finish \/ .+ sealed workbay|Aisle \/ worn epoxy vehicle lane)$/.test(mat.name))
        surfaces.add(mat);
    }
  });
  for (const mat of surfaces) finishFloor(mat);

  // A contact shade belongs to the rig, so it follows the exact same registered
  // transform (including in a second camera). Derive every lobe from a wheel
  // link's mesh extent rather than a generic circular vehicle shadow.
  const footprints = new Map();
  function footprint(rig) {
    rig.updateWorldMatrix(true, true);
    const inverse = rig.matrixWorld.clone().invert(), transform = new T.Matrix4();
    const wheels = [];
    rig.traverse(link => {
      if (!/^(?:rover\/wheel_(?:fl|fr|rl|rr)|balance_scout\/(?:left|right))$/.test(link.name)) return;
      const box = new T.Box3();
      link.traverse(mesh => {
        if (!mesh.isMesh) return;
        const geometry = mesh.isInstancedMesh ? mesh : mesh.geometry;
        if (!geometry.boundingBox) geometry.computeBoundingBox();
        transform.multiplyMatrices(inverse, mesh.matrixWorld);
        box.union(geometry.boundingBox.clone().applyMatrix4(transform));
      });
      if (!box.isEmpty()) wheels.push(box);
    });
    if (!wheels.length) return;
    const extent = new T.Box3();
    for (const box of wheels) extent.union(box);
    const span = extent.getSize(new T.Vector3()), center = extent.getCenter(new T.Vector3());
    const width = span.x * 1.26, height = span.y * 1.32;
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 128;
    const ctx = canvas.getContext("2d");
    function shade(x, y, rx, ry, strength) {
      ctx.save();
      ctx.translate(128 * (.5 + (x - center.x) / width), 128 * (.5 - (y - center.y) / height));
      ctx.scale(128 * rx / width, 128 * ry / height);
      const fade = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
      fade.addColorStop(0, "rgba(0,0,0," + strength + ")");
      fade.addColorStop(.46, "rgba(0,0,0," + strength * .62 + ")");
      fade.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = fade;
      ctx.fillRect(-1, -1, 2, 2);
      ctx.restore();
    }
    shade(center.x, center.y, span.x * .59, span.y * .60, .37);
    for (const box of wheels) {
      const wheel = box.getSize(new T.Vector3()), p = box.getCenter(new T.Vector3());
      shade(p.x, p.y, wheel.x * .53, wheel.y * .94, .60);
    }
    const tex = new T.CanvasTexture(canvas);
    const material = new T.MeshBasicMaterial({map: tex, transparent: true, depthWrite: false, toneMapped: false});
    const mesh = new T.Mesh(new T.PlaneGeometry(width, height), material);
    mesh.name = "Tire contact shade";
    mesh.position.set(center.x, center.y, .004);
    mesh.renderOrder = 1;
    return mesh;
  }
  for (const [id, rig] of rigs) {
    const kind = id.replace(/[-_]?\d+$/, "");
    if (!footprints.has(kind)) footprints.set(kind, footprint(rig));
    const shade = footprints.get(kind)?.clone();
    if (shade) {
      shade.raycast = () => {};
      rig.add(shade);
    }
    rig.traverse(node => {
      const mat = node.material;
      if (!mat?.isMeshStandardMaterial) return;
      if (mat.userData.paintedCast || /(?:CastEnamel|PressedGraphite|MixedForkIvory)$/.test(mat.name)) {
        mat.roughness = Math.min(mat.roughness, .36);
        mat.envMapIntensity = 1.18;
      }
    });
  }
}
window.dispatchEvent(new Event("loadwise:workshop-ready"));
