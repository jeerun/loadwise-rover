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
  const {survey,rigs}=window.fleetVehicleCameraScene();
  const wear=polishAisles(T,survey);
  function surface(material) {
    const curb = material?.name === "Court / curb";
    const floor = wear && /^(Sealed facility floor|concrete|Court \/ (asphalt|concrete)|Aisle \/ worn epoxy vehicle lane)$/.test(material?.name);
    if (!material || finished.has(material) || (!floor && !curb && !coated.has(material.name) && !zinc.has(material.name))) return;
    finished.add(material);
    if (curb) { material.color.setHex(0x888779); material.roughness = .88; material.metalness = .008; }
    else if (zinc.has(material.name)) { material.roughness = .48; material.metalness = .62; }
    const old = material.onBeforeCompile, key = material.customProgramCacheKey();
    material.onBeforeCompile = function(shader, renderer) {
      old.call(this, shader, renderer);
      shader.uniforms.dockFinishScan = {value:floor?wear.mask:stone};
      shader.vertexShader = "varying vec3 dockPoint;\n" + shader.vertexShader.replace("#include <project_vertex>", `
        #include <project_vertex>
        vec4 dockLocal = vec4(transformed, 1.);
        #ifdef USE_INSTANCING
          dockLocal = instanceMatrix * dockLocal;
        #endif
        dockPoint = (modelMatrix * dockLocal).xyz;`);
      shader.fragmentShader = "varying vec3 dockPoint; uniform sampler2D dockFinishScan;\n" + shader.fragmentShader;
      if(floor) {
        shader.uniforms.dockScale={value:wear.projection};
        shader.fragmentShader="uniform vec4 dockScale;\n"+shader.fragmentShader.replace("#include <metalnessmap_fragment>",`
          #include <metalnessmap_fragment>
          float worn=texture2D(dockFinishScan,(dockPoint.xy-dockScale.xy)*dockScale.zw).a
                     *(1.-smoothstep(.015,.06,abs(dockPoint.z)));
          diffuseColor.rgb*=1.-.44*worn;
          roughnessFactor=max(.26,roughnessFactor-.30*worn);`);
        return;
      }
      shader.fragmentShader = shader.fragmentShader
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
    material.customProgramCacheKey = () => key + "/dock-finish-2/" + (floor ? "floor" : curb ? "curb" : "coat");
    material.needsUpdate = true;
  }
  world.traverse(node => { if (node.material?.isMeshStandardMaterial) surface(node.material); });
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
  const seals=printPackingTape(T,rigs);
  world.userData.dockSurfaces={footprints:indices.length/6,anchors:anchors.length,seals,
    get materials(){return Array.from(finished,m=>m.name).sort();}};
}

// A single, fixed wear mask per floor. This is a material finish derived from
// aisle geometry, not a recording of wheel tracks or an active route overlay.
// Work in metres and let mipmaps filter the marks in the overhead view.
function polishAisles(T, site) {
  if (!site?.edges?.length) return 0;
  const [west,east,south,north]=site.bounds_xy_m;
  const points=new Map(site.nodes.map(n=>[n.id,n.xy_m]));
  const canvas=document.createElement("canvas");
  canvas.width=canvas.height=1024;
  const g=canvas.getContext("2d");
  g.scale(canvas.width/(east-west),canvas.height/(north-south));
  g.translate(-west,-south);
  g.lineCap="round";
  g.strokeStyle="white";
  let seed=1709;
  const next=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
  const turns=new Map();
  function approach(id,x,y) {
    if(!turns.has(id))turns.set(id,[]);
    turns.get(id).push([x,y]);
  }
  for(const {a,b} of site.edges) {
    const [x,y]=points.get(a), [u,v]=points.get(b);
    const length=Math.hypot(u-x,v-y);
    if (length<.01)continue;
    approach(a,(u-x)/length,(v-y)/length);
    approach(b,(x-u)/length,(y-v)/length);
    g.save();g.translate(x,y);g.rotate(Math.atan2(v-y,u-x));
    for(const side of [-1,1]) {
      for(let j=0;j<10;j++) {
        const y0=side*(.18+next()*.15), y1=side*(.18+next()*.15);
        g.lineWidth=.06+next()*.14;g.globalAlpha=.04+next()*.075;
        g.beginPath();g.moveTo(0,y0);g.lineTo(length,y1);g.stroke();
      }
      for(let j=0;j<length*1.7;j++) {
        const x0=next()*length,y0=side*(.10+next()*.35);
        g.lineWidth=.027+next()*.038;g.globalAlpha=.14+next()*.31;
        g.beginPath();g.moveTo(x0,y0);g.lineTo(Math.min(length,x0+.08+next()*.59),y0+next()*.06-.03);g.stroke();
      }
    }
    g.restore();
  }
  // Rubber scuffs follow only actual perpendicular connections.
  for(const [id,axes] of turns) {
    const [x,y]=points.get(id);
    for(const [i,[a,b]] of axes.entries())for(const [c,d] of axes.slice(i+1)){
      if(Math.abs(a*c+b*d)>.01)continue;
      g.save();g.transform(a,b,c,d,x,y);
      for(let j=0;j<7;j++)for(const side of [-1,1]){
        const off=side*(.19+next()*.13), r=.58+next()*.52;
        g.lineWidth=.04+next()*.07;g.globalAlpha=.08+next()*.19;
        g.beginPath();g.moveTo(r,off);g.quadraticCurveTo(off,off,off,r);g.stroke();
      }
      g.restore();
    }
  }
  const mask=new T.CanvasTexture(canvas);
  mask.flipY=false;
  mask.anisotropy=4;
  const projection=new T.Vector4(west,south,1/(east-west),1/(north-south));
  return {mask,projection};
}

// Reuse the two actual tape meshes. The stock sticker and its recorded mass
// remain untouched. Fine paper creasing follows the lid rather than the lens.
function printPackingTape(T,rigs){
  const sheet=document.createElement("canvas");
  sheet.width=1024;sheet.height=80;
  const g=sheet.getContext("2d");
  g.fillStyle="#d4a269";g.fillRect(0,0,1024,80);
  g.fillStyle="#6e492d";
  for(let i=0;i<1024;i+=160){
    for(let j=0;j<3;j++){
      g.save();g.translate(i+25+j*15,19);g.transform(1,0,-.42,1,0,0);
      g.fillRect(0,0,8,42);g.restore();
    }
  }
  const fold=g.createLinearGradient(0,0,0,80);
  for(const [offset,color] of [[0,"#3d241868"],[.04,"#ffe2ae4a"],[.12,"#fff0"],[.46,"#fff0"],
    [.5,"#301d1659"],[.53,"#ffeaaf38"],[.6,"#fff0"],[.95,"#fff0"],[1,"#3d24187c"]])
    fold.addColorStop(offset,color);
  g.fillStyle=fold;g.fillRect(0,0,1024,80);
  const stock=new T.CanvasTexture(sheet);
  stock.colorSpace=T.SRGBColorSpace;stock.anisotropy=8;
  let count=0;
  for(const rig of rigs.values()){
    const tape=rig.getObjectByName("Sealed lid centre seam");
    if(!tape)continue;
    tape.material.color.setHex(0xffffff);tape.material.map=stock;
    tape.material.needsUpdate=true;count++;
  }
  return count;
}
