/* Reconstruct the stationary aisle from its registered optical-Z and radiance captures.
   The live vehicle's base transform remains the sole authority for the moving camera. */
function createSquareOnboardOptics(T, world, renderer, rig, marker, bank, recordedCarrier) {
  const views = /*@ONBOARD_OPTICS@*/ [];
  const ground = /*@ONBOARD_GROUND@*/ null;
  const directory = new URL("../results/endurance-review/factory-square/onboard-optics/", document.baseURI);
  const opticalSet=new T.Group();
  opticalSet.name="Onboard / registered aisle surfaces";
  opticalSet.visible=false;world.add(opticalSet);
  const layer = new T.Group();
  layer.name = "Onboard / sampled geometry";
  layer.renderOrder = 500;
  opticalSet.add(layer);
  const backdrop = new T.Group();
  backdrop.name = "Onboard / optical edge fill";
  backdrop.renderOrder = layer.renderOrder - 1;
  opticalSet.add(backdrop);
  const detail = new T.Group();
  detail.name = "Onboard / registered fixture edges";
  detail.renderOrder = layer.renderOrder + .5;
  opticalSet.add(detail);

  const foreground = [];
  for (const root of [rig, marker]) root.traverse(object => {
    if (object.isGroup) foreground.push([object, object.renderOrder]);
  });
  // One metre-frame surface pass after the ordinary set, then draw the live actor
  // and destination against the measured aisle depth. Unseen surfaces retain the 3D set.
  function clearLayerDepth() {
    let lastFrame = -1;
    return () => {
      if (renderer.info.render.frame === lastFrame) return;
      lastFrame = renderer.info.render.frame;
      renderer.state.buffers.depth.setMask(true);
      renderer.clearDepth();
    };
  }
  const beginSurfaces=clearLayerDepth();

  const slots = [0, 1, 2];
  const bounds = ground?.bounds_xy_m || [0,1,0,1];
  const uniforms = {groundPhoto:{value:null}, groundReady:{value:0}, groundBounds:{
    value:new T.Vector4(bounds[0],bounds[2],bounds[1]-bounds[0],bounds[3]-bounds[2])}};
  for (const i of slots) {
    for (const key of ["rgb", "depth", "projection", "eye"]) uniforms[key + i] = {value: null};
    uniforms["weight" + i] = {value: 0};
  }
  const material = new T.ShaderMaterial({
    uniforms, side: T.DoubleSide, toneMapped: false,
    vertexShader: `
      varying vec3 surface;
      void main() {
        vec4 local=vec4(position,1.0);
        #ifdef USE_INSTANCING
          local=instanceMatrix*local;
        #endif
        vec4 point = modelMatrix * local;
        surface = point.xyz;
        gl_Position = projectionMatrix * viewMatrix * point;
      }`,
    fragmentShader: `
      varying vec3 surface;
      uniform sampler2D groundPhoto;uniform float groundReady;uniform vec4 groundBounds;
      ${slots.map(i => `uniform sampler2D rgb${i}, depth${i};
        uniform mat4 projection${i}; uniform vec3 eye${i}; uniform float weight${i};`).join("\n")}
      void accumulate(sampler2D rgb, sampler2D depth, mat4 p, vec3 srcEye, float weight,
                      inout vec3 sum, inout float total) {
        if (weight <= 0.0) return;
        vec4 projected = p * vec4(surface, 1.0);
        if (projected.w <= 0.0) return;
        vec2 uv = projected.xy / projected.w * 0.5 + 0.5;
        float border = min(min(uv.x, uv.y), min(1.0-uv.x, 1.0-uv.y));
        if (border <= 0.001) return;
        vec2 rg = floor(texture2D(depth, uv).rg * 255.0 + 0.5);
        float z = dot(rg, vec2(256.0, 1.0)) * 0.001;
        if (z <= 0.0 || z >= 65.5345) return;
        // At grazing incidence adjacent depth texels may be several centimetres
        // apart on the same slab. Correct for that sampling footprint; reject a
        // foreground box, post or door covering the photographed surface.
        float agreement = 1.0-smoothstep(0.012+0.010*z, 0.04+0.073*z, abs(z-projected.w));
        vec3 a = normalize(surface-srcEye), b = normalize(surface-cameraPosition);
        float contribution = weight * agreement * smoothstep(0.02,0.80,dot(a,b)) *
                             smoothstep(0.001,0.035,border);
        sum += texture2D(rgb,uv).rgb * contribution;
        total += contribution;
      }
      void main() {
        vec2 groundUv=(surface.xy-groundBounds.xy)/groundBounds.zw;
        bool onGround=groundReady>0.5 && abs(surface.z-0.0015)<0.014 &&
          all(greaterThan(groundUv,vec2(0.0))) && all(lessThan(groundUv,vec2(1.0)));
        vec4 primary = projection0 * vec4(surface,1.0);
        vec2 primaryUv = primary.xy / primary.w * 0.5 + 0.5;
        bool inPrimary = primary.w > 0.0 && all(greaterThan(primaryUv,vec2(0.003))) &&
                         all(lessThan(primaryUv,vec2(0.997)));
        // At a captured optical centre, all points on the same ray have exactly
        // the same photographic UV, including silhouettes finer than a depth
        // cell. Preserve their original colour rather than averaging neighbours.
        float baseline = distance(cameraPosition,eye0);
        if (inPrimary && baseline < 0.006) {
          gl_FragColor=vec4(texture2D(rgb0,primaryUv).rgb,1.0);
          return;
        }
        if (!onGround && inPrimary) {
          vec2 primaryRG=floor(texture2D(depth0,primaryUv).rg*255.0+0.5);
          float measured=dot(primaryRG,vec2(256.0,1.0))*.001;
          // A neighbour's reconstructed edge can project in front of clear
          // space observed by the closest lens. Keep that ghost off the image.
          if (measured<65.5345 && measured-primary.w > .06+.09*primary.w) discard;
        }
        vec3 sum = vec3(0.0);
        float total = 0.0;
        ${slots.map(i => `accumulate(rgb${i},depth${i},projection${i},eye${i},weight${i},sum,total);`).join("\n")}
        if (onGround) {
          // Orthographic radiance covers the slab directly under the vehicle
          // between pinholes. Retain local gloss from grazing observations
          // where a pinhole also saw this point, fading at the frame edge.
          vec3 base=texture2D(groundPhoto,groundUv).rgb;
          float nearLens=1.0-smoothstep(0.006,0.45,baseline);
          float grazing=0.30*smoothstep(0.85,2.50,distance(surface,cameraPosition));
          float gloss=mix(grazing,1.0,nearLens)*smoothstep(0.015,0.60,total);
          gl_FragColor=vec4(mix(base,sum/max(total,0.00002),gloss),1.0);
          return;
        }
        if (total < 0.00002) discard;
        // The radiance plates are already display-referred. Another ACES or sRGB
        // pass would change the appearance of the photographed factory.
        gl_FragColor = vec4(sum/total, 1.0);
      }`
  });
  const floor = new T.Mesh(new T.PlaneGeometry(100, 64), material);
  floor.name = "Survey floor / depth-tested optical projection";
  floor.position.set(24, 2, 0);
  floor.onBeforeRender = beginSurfaces;
  layer.add(floor);

  // Thin shelf uprights, carton corners and the doorway have editable geometry
  // from the same factory survey as the RGB-D capture. Reuse their exact edges
  // between optical stations, where a low-resolution depth texel spans both
  // the nearer piece of steel and the distant wall behind it.
  function fixtureEdges() {
    const batches = new Map(), excluded = new Set(recordedCarrier);
    const matrix=new T.Matrix4(), bounds=new T.Box3();
    function keep(geometry,pose) {
      bounds.copy(geometry.boundingBox).applyMatrix4(pose);
      if (bounds.max.z<.035 || bounds.max.x<20 || bounds.min.x>55 ||
          bounds.max.y< -5.7 || bounds.min.y>9.5) return;
      if (!batches.has(geometry)) batches.set(geometry,[]);
      batches.get(geometry).push(pose.clone());
    }
    function visit(node) {
      if (!node.visible || excluded.has(node)) return;
      if (node.isMesh && node.geometry && !Array.isArray(node.material) && !node.material.transparent) {
        const g=node.geometry;if (!g.boundingBox) g.computeBoundingBox();
        if (node.isInstancedMesh) {
          for (let i=0;i<node.count;i++) {node.getMatrixAt(i,matrix);keep(g,matrix.premultiply(node.matrixWorld));}
        } else keep(g,node.matrixWorld);
      }
      for (const child of node.children) visit(child);
    }
    bank.updateWorldMatrix(true,true);visit(bank);
    const begin=clearLayerDepth();
    for (const [geometry,poses] of batches) {
      const mesh=new T.InstancedMesh(geometry,material,poses.length);
      poses.forEach((pose,i)=>mesh.setMatrixAt(i,pose));
      mesh.onBeforeRender=begin;detail.add(mesh);
    }
  }

  function surfaceGeometry(view, image, tanH, tanV) {
    const w = view.depth_width, h = view.depth_height;
    const canvas = document.createElement("canvas");
    canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext("2d", {willReadFrequently: true});
    ctx.drawImage(image, 0, 0);
    const pixels = ctx.getImageData(0, 0, w, h).data;
    const vertices = new Float32Array(w * h * 3), depths = new Float32Array(w * h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const i = y*w+x, mm = 256*pixels[4*i]+pixels[4*i+1];
      const valid = mm>0 && mm<65535;
      const z = valid ? mm*.001 : 65.535;
      depths[i] = valid ? z : 0;
      vertices[3*i] = ((x+.5)/w*2-1)*tanH*z;
      vertices[3*i+1] = (1-(y+.5)/h*2)*tanV*z;
      vertices[3*i+2] = -z;
    }
    const maxSize = (w-1)*(h-1)*6;
    const IndexArray = w*h <= 65536 ? Uint16Array : Uint32Array;
    const indices = new IndexArray(maxSize), connected = new IndexArray(maxSize);
    let count = 0, filled = 0;
    function triangle(a,b,c) {
      connected[filled++] = a; connected[filled++] = b; connected[filled++] = c;
      const near = Math.min(depths[a],depths[b],depths[c]);
      if (!near || Math.max(depths[a],depths[b],depths[c])-near > .024+.085*near) return;
      indices[count++] = a; indices[count++] = b; indices[count++] = c;
    }
    for (let y = 0; y < h-1; y++) for (let x = 0; x < w-1; x++) {
      const a=y*w+x, b=a+1, c=a+w, d=c+1;
      if (Math.abs(depths[a]-depths[d]) < Math.abs(depths[b]-depths[c])) {
        triangle(a,c,d); triangle(a,d,b);
      } else { triangle(a,c,b); triangle(b,c,d); }
    }
    const geometry = new T.BufferGeometry();
    geometry.setAttribute("position", new T.BufferAttribute(vertices, 3));
    geometry.setIndex(new T.BufferAttribute(indices.slice(0,count), 1));
    const skirt = new T.BufferGeometry();
    skirt.setAttribute("position",geometry.getAttribute("position"));
    skirt.setIndex(new T.BufferAttribute(connected,1));
    return {geometry,skirt};
  }

  function edgeMaterial(color,tanH,tanV) {
    // The depth grid samples fewer pixels than the colour photograph. At a thin
    // edge, keep the full-resolution source colours on a continuous background
    // before drawing the independently depth-checked surfaces in front of it.
    return new T.ShaderMaterial({
      uniforms:{radiance:{value:color}, scale:{value:new T.Vector2(.5/tanH,.5/tanV)}},
      side:T.DoubleSide,toneMapped:false,
      vertexShader:`varying vec3 sourcePoint;
        void main(){sourcePoint=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0);}`,
      fragmentShader:`uniform sampler2D radiance; uniform vec2 scale; varying vec3 sourcePoint;
        void main(){vec2 uv=sourcePoint.xy/(-sourcePoint.z)*scale+0.5;
                    gl_FragColor=vec4(texture2D(radiance,uv).rgb,1.0);}`
    });
  }

  const stations = views.map(view => {
    const tanH = Math.tan(T.MathUtils.degToRad(view.hfov_deg) / 2);
    const tanV = tanH * view.height / view.width;
    const camera = new T.PerspectiveCamera(T.MathUtils.radToDeg(2*Math.atan(tanV)), view.width/view.height, .02, 100);
    camera.position.fromArray(view.eye_m);
    camera.up.fromArray(view.up);
    camera.lookAt(...view.aim_m);
    camera.updateMatrixWorld(true);
    return {view, camera, tanH, tanV, direction:camera.getWorldDirection(new T.Vector3()),
      projection:new T.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse),
      mesh:null, color:null, depth:null, pending:false, lastUsed:0, error:null, failures:0, retryAt:0, score:0};
  });
  const loader = new T.TextureLoader();
  function workingSize(texture, limit) {
    limit=Math.min(renderer.capabilities.maxTextureSize,limit);
    if (texture.image.width<=limit) return;
    const canvas=document.createElement("canvas");
    canvas.width=limit;canvas.height=Math.round(limit*texture.image.height/texture.image.width);
    const paint=canvas.getContext("2d");paint.imageSmoothingQuality="high";
    paint.drawImage(texture.image,0,0,canvas.width,canvas.height);
    texture.image=canvas;texture.needsUpdate=true;
  }
  function smallTouchScreen() {return renderer.domElement.width<1200 && matchMedia("(pointer: coarse)").matches;}
  const packets = new Map();
  window.loadwiseOnboardPacket = (id,files) => {
    const receive = packets.get(id);
    if (receive) receive(files);
  };
  function localAssets(id) {
    return new Promise((resolve,reject) => {
      const script = document.createElement("script");
      let files;
      packets.set(id,value => {files=value;});
      script.src = new URL(id+".packet.js",directory).href;
      script.onload = () => {
        script.remove();packets.delete(id);
        if (files) resolve(files); else reject(Error("Empty onboard capture "+id));
      };
      script.onerror = () => {script.remove();packets.delete(id);reject(Error("Unavailable onboard capture "+id));};
      document.head.append(script);
    });
  }
  // A brief loss of a photograph must not strand a driver in the geometric
  // fallback. Bound automatic retries per view and retry only while it is wanted.
  function failed(target, message) {
    target.error=message;
    target.failures++;
    target.retryAt=target.failures<3 ? performance.now() + 1000 * target.failures ** 2 : Infinity;
  }
  const groundLoad={pending:false, error:null, failures:0, retryAt:0};
  function retryUnavailable() {
    for (const target of [groundLoad,...stations]) if (target.error) {
      target.failures=0;target.retryAt=0;
    }
    dirty=true;
  }
  window.addEventListener("online", retryUnavailable);
  async function loadGround() {
    groundLoad.pending=true;
    let texture=null;
    try {
      const url=location.protocol==="file:" ? (await localAssets("floor")).color : new URL(ground.color,directory).href;
      texture=await loader.loadAsync(url);
      if (texture.image.naturalWidth!==ground.width || texture.image.naturalHeight!==ground.height)
        throw Error("Floor registration dimensions differ");
      workingSize(texture,smallTouchScreen()?3072:ground.width);
      texture.colorSpace=T.NoColorSpace;
      texture.anisotropy=Math.min(16,renderer.capabilities.getMaxAnisotropy());
      uniforms.groundPhoto.value=texture;uniforms.groundReady.value=1;groundLoad.error=null;
    } catch (error) {
      texture?.dispose();failed(groundLoad,error instanceof Error ? error.message : "Unavailable onboard floor");
    } finally {groundLoad.pending=false;}
  }
  async function load(station) {
    station.pending = true;
    let color = null, depth = null;
    try {
      const {view,camera,tanH,tanV} = station;
      const urls = location.protocol === "file:" ? await localAssets(view.id) : {
        color:new URL(view.color,directory).href, depth:new URL(view.depth,directory).href
      };
      const images = await Promise.allSettled([loader.loadAsync(urls.color),loader.loadAsync(urls.depth)]);
      [color,depth] = images.map(image => image.value);
      if (!color || !depth) throw Error("Incomplete onboard capture "+view.id);
      if (color.image.naturalWidth !== view.width || color.image.naturalHeight !== view.height ||
          depth.image.naturalWidth !== view.depth_width || depth.image.naturalHeight !== view.depth_height)
        throw Error("Capture registration dimensions differ for "+view.id);
      // Match a small display's angular resolution without allocating three full
      // 32 MiB-plus-mipmap textures for directions outside its narrower field.
      workingSize(color,smallTouchScreen()?2048:view.width);
      color.colorSpace = depth.colorSpace = T.NoColorSpace;
      color.anisotropy = Math.min(4,renderer.capabilities.getMaxAnisotropy());
      depth.minFilter = depth.magFilter = T.NearestFilter; depth.generateMipmaps = false;
      const {geometry,skirt} = surfaceGeometry(view,depth.image,tanH,tanV);
      const mesh = new T.Mesh(geometry,material);
      mesh.name = "Optical surface / "+view.id;
      mesh.matrixAutoUpdate = false; mesh.matrix.copy(camera.matrixWorld);
      mesh.onBeforeRender = beginSurfaces;
      mesh.visible = false; layer.add(mesh);
      const fill = new T.Mesh(skirt,edgeMaterial(color,tanH,tanV));
      fill.matrixAutoUpdate=false;fill.matrix.copy(camera.matrixWorld);
      // Inside each view use Z for self-occlusion. Overlapping views are
      // painted from weakest to strongest; a remote sample cannot steal
      // a foreground pixel from the local pinhole.
      fill.onBeforeRender=clearLayerDepth();fill.visible=false;backdrop.add(fill);
      Object.assign(station, {color,depth,mesh,fill,error:null,failures:0,retryAt:0});
    } catch (error) {
      color?.dispose(); depth?.dispose(); failed(station,String(error));
    } finally {station.pending=false;dirty=true;}
  }
  function release(station) {
    layer.remove(station.mesh);
    backdrop.remove(station.fill);station.fill.geometry.dispose();station.fill.material.dispose();
    station.mesh.geometry.dispose();station.color.dispose();station.depth.dispose();
    Object.assign(station, {mesh:null,fill:null,color:null,depth:null});
  }

  const direction = new T.Vector3();
  const lastEye = new T.Vector3(Infinity,Infinity,Infinity), lastAxis = new T.Vector3();
  let dirty = true, nextRetryAt=Infinity;
  let ids = "", weights = [], wanted = [], frameCount = 0, use = 0;
  function select(active) {
    if (opticalSet.visible === active) return;
    if (active && !detail.children.length) fixtureEdges();
    opticalSet.visible = active;
    for (const [node,order] of foreground) node.renderOrder = active ? layer.renderOrder+1 : order;
  }
  return {
    retryUnavailable,
    warmStart(isOpen) {
      if (navigator.connection?.saveData) return;
      function idle() {
        if (!isOpen()) return;
        const startingPair=stations.filter(s=>s.view.id==="start-front" || s.view.id==="start-rear");
        let available=2-stations.filter(s=>s.pending).length;
        for (const s of startingPair) if (available>0 && !s.pending && !s.mesh && !s.error) {
          load(s);available--;
        }
      }
      if (window.requestIdleCallback) window.requestIdleCallback(idle,{timeout:900}); else setTimeout(idle,180);
    },
    update(camera, enabled) {
      if (!enabled) {select(false);dirty=true;return;}
      const now=performance.now();
      if (ground && !uniforms.groundReady.value && !groundLoad.pending && now>=groundLoad.retryAt) loadGround();
      camera.getWorldDirection(direction);
      if (!dirty && now<nextRetryAt && camera.position.distanceToSquared(lastEye)<1e-12 &&
          direction.distanceToSquared(lastAxis)<1e-12) {if(opticalSet.visible)frameCount++;return;}
      dirty=false;lastEye.copy(camera.position);lastAxis.copy(direction);
      use++;
      for (const station of stations) {
        const facing = station.direction.dot(direction);
        const angle = T.MathUtils.smoothstep(facing,-.10,.92);
        station.score = angle*angle / (.20+station.camera.position.distanceToSquared(camera.position));
      }
      const ordered = stations.slice().sort((a,b)=>b.score-a.score);
      const choices = ordered.filter(s=>s.score>.0003);
      wanted = choices.slice(0,slots.length);
      nextRetryAt=Infinity;
      let loading = stations.filter(s=>s.pending).length;
      for (const station of wanted) {
        station.lastUsed = use;
        if (station.mesh || station.pending) continue;
        if (station.retryAt>now) nextRetryAt=Math.min(nextRetryAt,station.retryAt);
        else if (loading<2) {load(station);loading++;}
      }
      const ready = choices.filter(s=>s.mesh && s.score>=choices[0].score*0.001).slice(0,slots.length);
      select(!!ready.length);
      if (!ready.length) {ids=""; weights=[]; return;}
      for (const station of stations) if (station.mesh) station.mesh.visible=station.fill.visible=false;
      for (const [i,station] of ready.entries()) {
        station.mesh.visible=true; station.lastUsed=use;
        station.fill.visible=true;
        station.fill.renderOrder=slots.length-i;
        uniforms["weight"+i].value = station.score/ready[0].score;
      }
      for (const i of slots) {
        // Bind complete textures/matrices even before all neighbouring sources have arrived.
        const station = ready[i] || ready[0];
        if (!ready[i]) uniforms["weight"+i].value=0;
        uniforms["rgb"+i].value=station.color; uniforms["depth"+i].value=station.depth;
        uniforms["eye"+i].value=station.camera.position; uniforms["projection"+i].value=station.projection;
      }
      const stored = stations.filter(s=>s.mesh).sort((a,b)=>b.lastUsed-a.lastUsed);
      for (const station of stored.slice(4)) release(station);
      ids=ready.map(s=>s.view.id).join(",");
      const totalWeight = ready.reduce((sum,s)=>sum+s.score,0);
      weights=ready.map(s=>s.score/totalWeight); frameCount++;
    },
    hide() {select(false);ids="";dirty=true;},
    get inspection() {
      const errors=wanted.filter(s=>s.error).map(s=>s.error);
      if (groundLoad.error) errors.push(groundLoad.error);
      return {active:opticalSet.visible, stations:opticalSet.visible?ids:"", weights:opticalSet.visible?weights:[], frames:frameCount,
        ground:uniforms.groundReady.value===1, errors};
    }
  };
}
