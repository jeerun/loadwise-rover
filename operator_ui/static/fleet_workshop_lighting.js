/* Appearance of the operating fleet. The orbit and onboard renderers share this scene. */
function installFleetWorkshopLighting(T, world, rigs, site, shipping, reg) {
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
  const panels = new Set();
  world.traverse(node => {
    const mat = node.material;
    if (mat?.isMeshStandardMaterial && ["Shipping / wall", "Court / mist", "Hall panel"].includes(mat.name))
      panels.add(mat);
  });
  for (const mat of panels) profileWorkshopSheet(mat);
  reg.packingCeiling = buildPackingCeiling(T, site, shipping.packing.clear_height_m);
  world.add(reg.packingCeiling);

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

// Formed sheet reads through grazing reflections as well as its diffuse colour.
// The profile is in metres, including on instances scaled to different lengths.
function profileWorkshopSheet(material, roof = false) {
  const previous = material.onBeforeCompile, previousKey = material.customProgramCacheKey();
  material.onBeforeCompile = function(shader, renderer) {
    previous.call(this, shader, renderer);
    shader.vertexShader = "varying vec3 sheetWorld;\n" + shader.vertexShader.replace(
      "#include <project_vertex>", `#include <project_vertex>
      vec4 sheetPosition = vec4(transformed, 1.0);
      #ifdef USE_INSTANCING
        sheetPosition = instanceMatrix * sheetPosition;
      #endif
      sheetWorld = (modelMatrix * sheetPosition).xyz;`);
    shader.fragmentShader = "varying vec3 sheetWorld;\n" + shader.fragmentShader.replace(
      "#include <normal_fragment_maps>", `#include <normal_fragment_maps>
      vec3 sheetNormal = inverseTransformDirection(normal, viewMatrix);
      vec3 sheetAcross = ${roof ? "vec3(0.0, 1.0, 0.0)" :
        "(abs(sheetNormal.x) > abs(sheetNormal.y) ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0))"};
      float rib = dot(sheetWorld, sheetAcross) / ${roof ? "0.215" : "0.146"};
      float visibleRibs = 1.0 - smoothstep(0.10, 0.42, fwidth(rib));
      float flange = fract(rib);
      float upFold = smoothstep(0.60, 0.65, flange) - smoothstep(0.71, 0.76, flange);
      float downFold = smoothstep(0.80, 0.85, flange) - smoothstep(0.91, 0.96, flange);
      float amplitude = ${roof ? "0.68" : "0.42 * (1.0 - smoothstep(0.3, 0.8, abs(sheetNormal.z)))"} * visibleRibs;
      normal = normalize(normal + mat3(viewMatrix) * sheetAcross * (upFold - downFold) * amplitude);
      diffuseColor.rgb *= 1.0 - amplitude * (0.12 * downFold + 0.04 * upFold);`);
  };
  material.customProgramCacheKey = () => previousKey + (roof ? "/liner-1" : "/cladding-1");
  material.needsUpdate = true;
}

// D was represented as a cutaway. Close only the roofed packing footprint for
// onboard lenses. E/F already share the authored Shipping F architectural roof.
function buildPackingCeiling(T, site, clearHeight) {
  const bank = site.banks.find(b => b.id === "packing");
  const [x0, x1, y0, y1] = bank.bounds_xy_m;
  const w = x1 - x0, d = y1 - y0, xMid = (x0 + x1) / 2, yMid = (y0 + y1) / 2;
  const roof = new T.Group();
  roof.name = "Removable Packing D roof";
  roof.visible = false;
  const cube = new T.BoxGeometry(1, 1, 1), transform = new T.Object3D(), parts = new Map();
  const beam = new T.MeshStandardMaterial({name: "D / galvanized portal frame", color: 0x708184, roughness: .52, metalness: .52});
  const liner = new T.MeshStandardMaterial({name: "D / pressed roof liner", color: 0xaab4b0, roughness: .65, metalness: .27});
  profileWorkshopSheet(liner, true);
  const housing = new T.MeshStandardMaterial({name: "D / linear light housing", color: 0x3e5157, roughness: .56, metalness: .52});
  const lamp = new T.MeshStandardMaterial({name: "D / opal diffuser", color: 0xe8ecdf, emissive: 0xffedd3, emissiveIntensity: 1.75, roughness: .46});
  const glass = new T.MeshStandardMaterial({name: "D / wired clerestory glass", color: 0xb1cbd0, emissive: 0x70939a,
    emissiveIntensity: .38, roughness: .38, metalness: .12, transparent: true, opacity: .75, depthWrite: false});
  // Daylight glazing uses a fine embedded wire grid. Mipmapping fades it at a distance.
  const tile = document.createElement("canvas");
  tile.width = tile.height = 128;
  const ctx = tile.getContext("2d");
  const frost = ctx.createLinearGradient(0, 0, 0, 128);
  frost.addColorStop(0, "#eef4ef"); frost.addColorStop(.6, "#d8e1da"); frost.addColorStop(1, "#c3cfc8");
  ctx.fillStyle = frost; ctx.fillRect(0, 0, 128, 128);
  ctx.strokeStyle = "rgba(69,89,87,.26)"; ctx.lineWidth = .85;
  ctx.beginPath();
  for (let p = .5; p < 128; p += 8) { ctx.moveTo(p, 0); ctx.lineTo(p, 128); ctx.moveTo(0, p); ctx.lineTo(128, p); }
  ctx.stroke();
  glass.map = new T.CanvasTexture(tile);
  glass.map.colorSpace = T.SRGBColorSpace;
  glass.map.anisotropy = 4;
  function member(mat, x, y, z, width, depth, height, angle = 0) {
    if (!parts.has(mat)) parts.set(mat, []);
    transform.position.set(x, y, z);
    transform.scale.set(width, depth, height);
    transform.rotation.set(0, angle, 0);
    transform.updateMatrix();
    parts.get(mat).push(transform.matrix.clone());
  }
  // The 2.70 m route envelope stays clear below the fixtures. The top of the
  // annex survey's north wall is at 3.14 m and the court-side fire main at 3.09 m.
  const lower = clearHeight + .205, upper = clearHeight + .485, deck = upper + .10;
  member(liner, xMid, yMid, deck, w - .07, d - .07, .065);
  for (const y of [y0 + .078, y1 - .078]) member(beam, xMid, y, upper - .062, w - .09, .085, .28);
  for (const x of [x0 + .078, x1 - .078]) member(beam, x, yMid, upper - .062, .085, d - .09, .28);
  const columns = Math.ceil(w / 1.52), pitch = (w - .18) / columns;
  for (let i = 0; i < 5; i++) {
    const y = y0 + .68 + i * (d - 1.36) / 4;
    member(beam, xMid, y, upper, w - .13, .095, .105);
    member(beam, xMid, y, lower, w - .13, .078, .059);
    for (let n = 0; n < columns; n++) {
      const sign = n % 2 ? -1 : 1;
      member(beam, x0 + .09 + (n + .5) * pitch, y, (lower + upper) / 2,
        Math.hypot(pitch, upper - lower), .043, .042, -sign * Math.atan2(upper - lower, pitch));
    }
  }
  for (let i = 0; i < 6; i++) {
    const x = x0 + (i + .5) * w / 6;
    member(beam, x, yMid, upper + .06, .062, d - .12, .065);
  }
  for (const y of [y0 + 1.46, yMid, y1 - 1.46]) {
    for (const x of [x0 + 1.14, xMid, x1 - 1.14]) {
      const led = clearHeight + .15;
      for (const sign of [-1, 1]) member(beam, x + sign * .61, y, (led + upper) / 2, .016, .020, upper - led);
      member(housing, x, y, led, 1.49, .205, .069);
      member(lamp, x, y, led - .038, 1.42, .156, .014);
    }
  }
  // Fit panes into the existing east and south mullions. Shared portal widths
  // leave the actual gateway open, including its head and reveal.
  function paneRow(id, alongX, fixed, lo, hi) {
    const p = site.portals.find(portal => portal.id === id);
    const center = p.xy_m[alongX ? 0 : 1], half = p.width_m / 2 + .085;
    for (const [start, end] of [[lo, center - half], [center + half, hi]]) {
      const bays = Math.ceil((end - start) / 2.55), step = (end - start) / bays;
      for (let i = 0; i < bays; i++) {
        const s = start + (i + .5) * step;
        member(glass, alongX ? s : fixed, alongX ? fixed : s, 1.858,
          alongX ? step - .07 : .008, alongX ? .008 : step - .07, 1.48);
      }
    }
  }
  paneRow("north_d", true, y0 + .042, x0, x1);
  paneRow("north_e", false, x1 - .042, y0, y1);
  for (const [mat, matrices] of parts) {
    const mesh = new T.InstancedMesh(cube, mat, matrices.length);
    mesh.name = mat.name;
    matrices.forEach((matrix, i) => mesh.setMatrixAt(i, matrix));
    mesh.raycast = () => {};
    roof.add(mesh);
  }
  return roof;
}
window.dispatchEvent(new Event("loadwise:workshop-ready"));
