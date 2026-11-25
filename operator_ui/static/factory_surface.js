/* Original metre-scaled material finishes for the recorded industrial models. */
const factoryStockMaps={};
async function prepareFactoryStock(T){
  await Promise.all(["floorGrain","floorRelief","palletGrain"].map(async key=>{
    const im=new Image();im.src="data:image/jpeg;base64,"+document.getElementById(key).textContent.trim();
    await im.decode();
    const map=new T.Texture(im);map.wrapS=map.wrapT=T.RepeatWrapping;
    map.minFilter=T.LinearMipmapLinearFilter;map.magFilter=T.LinearFilter;
    map.generateMipmaps=true;map.needsUpdate=true;factoryStockMaps[key]=map;
  }));
}

function finishFactorySurface(T, scene, renderer, kind) {
  const floorView = kind === "floor";
  const finished = new WeakSet();

  // Pack aggregate height, a trowel cloud, a machining grain and pores in one
  // repeatable tile. Mipmaps remove subpixel details at dispatch-map distances.
  const size = 256;
  const bytes = new Uint8Array(size * size * 4);
  function noiseAt(x, y, seed) {
    let n = Math.imul(x + 1013, 1597334677) ^ Math.imul(y + 5011, 3812015801) ^ seed;
    n = Math.imul(n ^ n >>> 16, 2246822507);
    return ((n ^ n >>> 13) >>> 0) / 4294967296;
  }
  function lattice(x, y, nx, ny, seed) {
    const u = x * nx / size, v = y * ny / size;
    const i = Math.floor(u), j = Math.floor(v);
    const fu = u-i, fv = v-j;
    const a = fu*fu*(3-2*fu), b = fv*fv*(3-2*fv);
    const ha = noiseAt(i, j, seed), hb = noiseAt((i+1)%nx, j, seed);
    const hc = noiseAt(i, (j+1)%ny, seed), hd = noiseAt((i+1)%nx, (j+1)%ny, seed);
    return (ha + (hb-ha)*a) * (1-b) + (hc + (hd-hc)*a) * b;
  }
  for (let y=0; y<size; y++) for (let x=0; x<size; x++) {
    const i = 4*(y*size+x), grit = noiseAt(x,y,281);
    const stone = .40*grit + .38*lattice(x,y,49,49,371) + .22*lattice(x,y,17,17,719);
    const cloud = .53*lattice(x,y,4,4,41) + .31*lattice(x,y,9,7,521) + .16*lattice(x,y,21,19,93);
    const grain = .65*lattice(x,y,8,116,971) + .20*lattice(x,y,3,51,681) + .15*grit;
    const pores = Math.max(0, (lattice(x,y,87,89,137)-.72)*3.57);
    bytes[i] = Math.round(255*stone);
    bytes[i+1] = Math.round(255*cloud);
    bytes[i+2] = Math.round(255*grain);
    bytes[i+3] = Math.min(255,Math.round(255*pores));
  }
  const finishMap = new T.DataTexture(bytes,size,size,T.RGBAFormat);
  finishMap.name = "LoadWise aggregate and machining grain";
  finishMap.wrapS = finishMap.wrapT = T.RepeatWrapping;
  finishMap.magFilter = T.LinearFilter;
  finishMap.minFilter = T.LinearMipmapLinearFilter;
  finishMap.generateMipmaps = true;
  finishMap.anisotropy = Math.min(4,renderer.capabilities.getMaxAnisotropy());
  finishMap.needsUpdate = true;

  const vertex = `
    varying vec3 lwMetric, lwProjectNormal, lwWorld, lwHalfSize;
    varying float lwFloor;
  `;
  const coordinate = `
    mat4 lwModel = modelMatrix;
    #ifdef USE_INSTANCING
      lwModel = modelMatrix * instanceMatrix;
    #endif
    vec3 lwScale = vec3(length(lwModel[0].xyz),length(lwModel[1].xyz),length(lwModel[2].xyz));
    lwHalfSize = .5*lwScale;
    lwMetric = position * lwScale;
    lwProjectNormal = normalize(objectNormal / max(lwScale, vec3(0.00001)));
    lwWorld = (lwModel * vec4(transformed,1.0)).xyz;
    // Plain and instanced unit boxes both use the physical size of the slab.
    // Only upward faces of horizontal, large slabs admit the floor finish.
    lwFloor = float(lwScale.x > 2.2 && lwScale.y > 1.4 && lwScale.z < .34 &&
                    objectNormal.z > .98 && abs(lwWorld.z) < .04);
  `;
  const fragment = `
    uniform sampler2D lwFinishMap;
    uniform sampler2D floorGrain, floorRelief, palletGrain;
    uniform vec4 lwSurface; // metres per tile, brushed blend, roughness excursion, relief in m
    uniform float lwStock; // 1 = kraft carton, 2 = untreated pallet wood
    varying vec3 lwMetric, lwProjectNormal, lwWorld, lwHalfSize;
    varying float lwFloor;
  `;
  const detail = `
    vec3 lwWeight = pow(abs(normalize(lwProjectNormal)),vec3(6.0));
    lwWeight /= max(dot(lwWeight,vec3(1.0)),0.00001);
    vec3 lwAt = lwMetric / lwSurface.x;
    vec4 lwTex = texture2D(lwFinishMap,lwAt.yz)*lwWeight.x +
                 texture2D(lwFinishMap,lwAt.xz)*lwWeight.y +
                 texture2D(lwFinishMap,lwAt.xy)*lwWeight.z;
    float lwDetail = mix(lwTex.r,lwTex.b,lwSurface.y);
    float lwHeight = (lwDetail-.5)*lwSurface.w;
    float lwRough = (lwDetail-.5)*lwSurface.z;
    if (lwFloor > .99) {
       vec4 aggregate = texture2D(lwFinishMap,lwWorld.xy/.73);
       vec2 oblique = mat2(.92,-.392,.392,.92)*lwWorld.xy;
       float trowel = .57*texture2D(lwFinishMap,oblique/4.7).g +
                      .43*texture2D(lwFinishMap,oblique*vec2(.28,.61)).g;
       // Polished aggregate catches light unevenly and small voids stay matte.
       diffuseColor.rgb *= vec3(.91,.96,1.055)*clamp(.58 + .49*(trowel-.5) +
                                 .12*(aggregate.r-.5) - .09*aggregate.a, .33, .83);
       vec2 floorUV=lwWorld.xy*.5;
       float measuredGrain=dot(texture2D(floorGrain,floorUV).rgb,vec3(.22,.70,.08));
       diffuseColor.rgb *= clamp(.71+.69*measuredGrain,.80,1.16);
       lwRough = -.19 + .30*(trowel-.5) + .16*aggregate.a;
       lwHeight = .00075*(aggregate.r-.5) - .00031*aggregate.a;
    } else if (lwStock > 1.5) {
       vec2 woodAt = vec2(lwMetric.x/.86,(lwMetric.y+lwMetric.z)/.14);
       vec4 fibres = texture2D(lwFinishMap,woodAt + .08*lwTex.gg);
       diffuseColor.rgb *= .89 + .38*(fibres.g-.5) + .23*(fibres.b-.5);
       vec3 py=texture2D(palletGrain,2.*lwMetric.xz).rgb,px=texture2D(palletGrain,2.*lwMetric.yz).rgb;
       vec3 ply=texture2D(palletGrain,2.*lwMetric.xy).rgb*lwWeight.z+py*lwWeight.y+px*lwWeight.x;
       diffuseColor.rgb*=clamp(.51+ply*.91,.60,1.23);
       lwRough = .06 + .20*(fibres.g-.5);
       lwHeight = .00054*(fibres.b-.5);
    } else if (lwStock > .5) {
       // A 48 mm strip covers the top seam and wraps onto each end panel.
       float strip = 1.-smoothstep(.022,.025,abs(lwMetric.x));
       float innerFold = 1.-smoothstep(.0006,.0019,abs(lwMetric.x));
       float wrap = 1.-smoothstep(.044,.048,lwHalfSize.z-lwMetric.z);
       float tape = strip*wrap*(lwWeight.y+max(lwProjectNormal.z,0.)*lwWeight.z);
       diffuseColor.rgb *= mix(vec3(.89 + .09*(lwTex.g-.5)),vec3(.84,.74,.59),tape);
       diffuseColor.rgb *= 1.-.19*innerFold*max(lwProjectNormal.z,0.);
       lwRough = mix(.09,-.18,tape) + .04*(lwTex.r-.5);
    }
  `;
  const relief = `
    // The mesh export intentionally carries metre-local vertex positions and
    // normals. Screen-space derivatives recover a surface gradient without UVs.
    vec3 lwDx = dFdx(-vViewPosition), lwDy = dFdy(-vViewPosition);
    vec3 lwR1 = cross(lwDy,normal), lwR2 = cross(normal,lwDx);
    float lwDet = dot(lwDx,lwR1);
    vec3 lwGrad = sign(lwDet)*(dFdx(lwHeight)*lwR1 + dFdy(lwHeight)*lwR2) /
                  max(abs(lwDet), 0.0000000001);
    if(lwFloor>.99){
      vec2 bump=texture2D(floorRelief,lwWorld.xy*.5).rg*2.-1.;
      normal=normalize(normal+mat3(viewMatrix)*vec3(.12*bump,0.));
    }
    normal = normalize(normal - lwGrad*min(1.,.19/max(length(lwGrad),.0001)));
  `;

  function finishMaterial(mat) {
    if (!mat || finished.has(mat) || !mat.isMeshStandardMaterial || mat.wireframe || mat.transparent ||
        mat.map || mat.emissive.getHex() || /glass|marker|label|lamp|decal/i.test(mat.name)) return;
    finished.add(mat);
    const rubber = /rubber|tread|seal/i.test(mat.name) || (mat.roughness >= .63 &&
                    mat.metalness < .10 && Math.max(mat.color.r,mat.color.g,mat.color.b)<.045);
    const metal = mat.metalness > .60 || /machined|titanium|zinc/i.test(mat.name);
    const settings = rubber ? [.096, .10, .28, .00034] :
                     metal  ? [.17, .88, .29, .00011] : [.18, .12, .20, .00015];
    const sRGB = mat.color.getHex();
    const stock = /^(carton|kraft)$/i.test(mat.name) || [0xb49a73,0xb5a287,0xb19678].includes(sRGB) ? 1 :
                  /^wood$/i.test(mat.name) || sRGB === 0x927653 ? 2 : 0;
    mat.envMapIntensity = metal ? .74 : rubber ? .60 : .72;
    const previous = mat.onBeforeCompile;
    const key = mat.customProgramCacheKey();
    mat.onBeforeCompile = function(shader, rendererArg) {
      previous.call(this,shader,rendererArg);
      for(const [key,map] of Object.entries(factoryStockMaps))shader.uniforms[key]={value:map};
      shader.uniforms.lwFinishMap = {value:finishMap};
      shader.uniforms.lwSurface = {value:new T.Vector4(...settings)};
      shader.uniforms.lwStock = {value:stock};
      shader.vertexShader = shader.vertexShader
        .replace("#include <common>", "#include <common>\n"+vertex)
        .replace("#include <begin_vertex>", "#include <begin_vertex>\n"+coordinate);
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", "#include <common>\n"+fragment)
        .replace("#include <color_fragment>", "#include <color_fragment>\n"+detail)
        .replace("#include <roughnessmap_fragment>",
                 "#include <roughnessmap_fragment>\nroughnessFactor=clamp(roughnessFactor+lwRough,.09,.97);")
        .replace("#include <normal_fragment_maps>", "#include <normal_fragment_maps>\n"+relief);
    };
    mat.customProgramCacheKey = () => key + "|loadwise-surface-3";
    mat.needsUpdate = true;
  }
  function decorate(group) {
    group.traverse(node=>{
      if (!node.isMesh) return;
      if (Array.isArray(node.material)) node.material.forEach(finishMaterial);
      else finishMaterial(node.material);
    });
  }

  scene.traverse(node=>{
    if (node.isHemisphereLight) node.intensity=floorView?1.05:.91;
    if (node.isDirectionalLight && node.castShadow) {
      node.intensity=floorView?2.70:2.92;
      node.color.setHex(0xffecda);
      node.shadow.normalBias=floorView?.003:.0018;
      node.shadow.bias=-.00008;
      node.shadow.radius=1.65;
    } else if (node.isDirectionalLight) {
      node.intensity=floorView?.66:.72;
    }
  });
  renderer.shadowMap.type = T.PCFShadowMap;
  renderer.toneMappingExposure = floorView ? .84 : .74;
  decorate(scene);
  return {decorate};
}
