// Finishes for the surveyed court hardware in the interactive drive edition.
function finishDockSurfaces(T, reg, world) {
  if (world.userData.dockSurfaces) return;
  let slab;
  reg.south.traverse(node => { if (node.material?.name === "Sealed facility floor") slab = node.material; });
  if (!slab?.map) return;
  const stone = slab.map.clone();
  stone.wrapS = stone.wrapT = T.RepeatWrapping;
  stone.anisotropy = 4;
  stone.needsUpdate = true;

  // Curbs are concrete; the separate feet on top are galvanized metal. All
  // dimensions and finish coordinates are in metres, across differently scaled instances.
  const coated = new Set(["Court / steel", "Court / green", "Court / paint",
    "Industrial powder coat", "Dock enamel and powder coat"]);
  const zinc = new Set(["Court / galv", "Weathered zinc", "Facade folded zinc and steel"]);
  const finished = new Set();
  function surface(material) {
    const curb = material?.name === "Court / curb";
    if (!material || finished.has(material) || (!curb && !coated.has(material.name) && !zinc.has(material.name))) return;
    finished.add(material);
    if (curb) { material.color.setHex(0x888779); material.roughness = .88; material.metalness = .008; }
    else if (zinc.has(material.name)) { material.roughness = .48; material.metalness = .62; }
    const old = material.onBeforeCompile, key = material.customProgramCacheKey();
    material.onBeforeCompile = function(shader, renderer) {
      old.call(this, shader, renderer);
      shader.uniforms.dockFinishScan = {value:stone};
      shader.vertexShader = "varying vec3 dockPoint;\n" + shader.vertexShader.replace("#include <project_vertex>", `
        #include <project_vertex>
        vec4 dockLocal = vec4(transformed, 1.);
        #ifdef USE_INSTANCING
          dockLocal = instanceMatrix * dockLocal;
        #endif
        dockPoint = (modelMatrix * dockLocal).xyz;`);
      shader.fragmentShader = "varying vec3 dockPoint; uniform sampler2D dockFinishScan;\n" + shader.fragmentShader
        .replace("#include <color_fragment>", `#include <color_fragment>
          vec2 dockUV = vec2(dockPoint.x + dockPoint.y*.57, dockPoint.z + dockPoint.y*.83);
          float dockPore = texture2D(dockFinishScan, dockUV * ${curb ? "1.4" : "3.8"}).g;
          float dockStain = texture2D(dockFinishScan, dockUV * vec2(.61,.36) + .27).r;
          float dockFoot = 1. - smoothstep(.025, .19 + .16*dockStain, dockPoint.z);
          diffuseColor.rgb *= ${curb
            ? "clamp(.66 + 1.35*dockPore + .48*dockStain, .68, 1.28) * (1.-.21*dockFoot)"
            : "clamp(.85 + .64*dockPore + .23*dockStain, .87, 1.12) * (1.-.15*dockFoot)"};`)
        .replace("#include <roughnessmap_fragment>", `#include <roughnessmap_fragment>
          roughnessFactor = clamp(roughnessFactor + .36*(dockPore-.18) + .14*dockFoot, .25, .99);`);
    };
    material.customProgramCacheKey = () => key + "/dock-finish-1/" + (curb ? "curb" : "coat");
    material.needsUpdate = true;
  }
  world.traverse(node => { if (node.isInstancedMesh) surface(node.material); });
  // The facade is attached just after the initial truck pass. Capture its two
  // material families as soon as the completed environment registers itself.
  function finishFacade() {
    world.getObjectByName("Factory envelope · northlights, service bridges and dock fittings")
      ?.traverse(node => { if (node.isInstancedMesh) surface(node.material); });
  }
  if (document.documentElement.dataset.factoryEnvironment) finishFacade();
  else {
    const observer = new MutationObserver(() => { observer.disconnect(); finishFacade(); });
    observer.observe(document.documentElement,{attributes:true,attributeFilter:["data-factory-environment"]});
  }

  // Near-field contact at the small mounting pads is finer than the map-wide
  // shadow atlas. Batch the individual analytic footprints in a single draw,
  // at the base of each real pad, including the raised feet on the plinths.
  const vertices=[], offsets=[], limits=[], indices=[];
  const local=new T.Matrix4(), matrix=new T.Matrix4(), bounds=new T.Box3();
  const anchors=[];
  function footprint(b,reach) {
    const x=(b.min.x+b.max.x)/2, y=(b.min.y+b.max.y)/2, hx=b.max.x-x, hy=b.max.y-y;
    const first=vertices.length/3,z=b.min.z+.0012;
    for (const [sx,sy] of [[-1,-1],[1,-1],[1,1],[-1,1]]) {
      const u=sx*(hx+reach),v=sy*(hy+reach);
      vertices.push(x+u,y+v,z);offsets.push(u,v);limits.push(hx,hy,reach);
    }
    indices.push(first,first+1,first+2,first,first+2,first+3);
  }
  reg.court.updateWorldMatrix(true,true);
  for (const mesh of reg.court.children) {
    const name=mesh.material?.name;
    if (!mesh.isInstancedMesh || mesh.geometry.type!=="BoxGeometry" ||
        !["Court / curb","Court / galv","Court / seal"].includes(name)) continue;
    const geometry=mesh.geometry;
    if (!geometry.boundingBox) geometry.computeBoundingBox();
    for (let i=0;i<mesh.count;i++) {
      mesh.getMatrixAt(i,local);matrix.multiplyMatrices(mesh.matrixWorld,local);
      bounds.copy(geometry.boundingBox).applyMatrix4(matrix);
      const sx=bounds.max.x-bounds.min.x,sy=bounds.max.y-bounds.min.y,sz=bounds.max.z-bounds.min.z;
      if (bounds.min.z<-.002 || bounds.min.z>.055 || sz<.018 || sz>.07) continue;
      const base=name==="Court / curb";
      if (!base && (sx>.21 || sy>.21 || sx<.06 || sy<.06)) continue;
      footprint(bounds, base ? .115 : .044);
      if (name==="Court / galv" && bounds.min.z>.045) {
        for(const sign of [-1,1])anchors.push([
          (bounds.min.x+bounds.max.x)/2+sign*(sx/2-.011),
          (bounds.min.y+bounds.max.y)/2+sign*(sy/2-.010),bounds.max.z+.003]);
      }
    }
  }
  if (vertices.length) {
    const g=new T.BufferGeometry();
    for (const [name,data,n] of [["position",vertices,3],["padOffset",offsets,2],["padLimit",limits,3]])
      g.setAttribute(name,new T.Float32BufferAttribute(data,n));
    g.setIndex(indices);
    const m=new T.ShaderMaterial({transparent:true,depthWrite:false,
      vertexShader:`attribute vec2 padOffset; attribute vec3 padLimit; varying vec2 offset; varying vec3 limit;
        void main(){offset=padOffset;limit=padLimit;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
      fragmentShader:`varying vec2 offset;varying vec3 limit;
        void main(){float d=length(max(abs(offset)-limit.xy,vec2(0.)))/limit.z;
          float occlusion=1.-smoothstep(0.,1.,d);
          gl_FragColor=vec4(.023,.026,.025,.48*occlusion*occlusion);
          #include <colorspace_fragment>
        }`});
    const shade=new T.Mesh(g,m);shade.name="Dock foot contact";shade.raycast=()=>{};shade.renderOrder=2;
    world.add(shade);
  }
  if (anchors.length) {
    const g=new T.CylinderGeometry(.010,.010,.006,6).rotateX(Math.PI/2);
    const material=new T.MeshStandardMaterial({name:"Galvanized dock anchors",color:0x727971,metalness:.64,roughness:.50});
    const caps=new T.InstancedMesh(g,material,anchors.length);
    anchors.forEach((p,i)=>caps.setMatrixAt(i,matrix.makeTranslation(...p)));
    caps.receiveShadow=true;caps.raycast=()=>{};caps.name="Bolted receiver feet";world.add(caps);
  }
  world.userData.dockSurfaces={footprints:indices.length/6,anchors:anchors.length,
    get materials(){return Array.from(finished,m=>m.name).sort();}};
}
