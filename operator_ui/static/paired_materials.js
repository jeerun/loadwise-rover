// Visual finishes for the operating factory. The dispatcher owns every transform.
window.installPairedMaterials = function installPairedMaterials(frameWindow) {
  const scene = frameWindow.fleetVehicleCameraScene?.();
  if (!scene?.reg || !scene.rigs.size) return false;
  const {T, world, rigs} = scene;
  if (world.userData.pairedFinishes) return world.userData.pairedFinishes;
  const materials = new Set();
  world.traverse(node => {
    if (!node.isMesh) return;
    const list = Array.isArray(node.material) ? node.material : [node.material];
    for (const material of list) if (material?.isMeshStandardMaterial) materials.add(material);
  });
  const find = name => [...materials].find(m => m.name === name);
  const slab = find("Sealed facility floor");
  if (!slab?.map || !slab.normalMap) return false;

  // Reuse the embedded CC0 two-metre concrete scan with its matching tangent normal.
  // Read it in factory metres. The court is one scaled instance, so an unscaled
  // BoxGeometry UV would stretch one specimen over the length of the entire building.
  function repeat(texture) {
    if (texture.wrapS === T.RepeatWrapping && texture.wrapT === T.RepeatWrapping) return texture;
    const clone = texture.clone();
    clone.wrapS = clone.wrapT = T.RepeatWrapping;
    clone.anisotropy = 8;
    clone.needsUpdate = true;
    return clone;
  }
  const surface = repeat(slab.map), microNormal = repeat(slab.normalMap);

  function worldFinish(mat, key, finish) {
    const original = mat.onBeforeCompile, program = mat.customProgramCacheKey();
    mat.onBeforeCompile = function(shader, renderer) {
      original.call(this, shader, renderer);
      shader.uniforms.pairScan = {value:surface};
      shader.uniforms.pairNormal = {value:microNormal};
      shader.vertexShader = "varying vec3 pairPosition;\n" + shader.vertexShader.replace(
        "#include <project_vertex>", `#include <project_vertex>
          vec4 localPoint = vec4(transformed, 1.0);
          #ifdef USE_INSTANCING
            localPoint = instanceMatrix * localPoint;
          #endif
          pairPosition = (modelMatrix * localPoint).xyz;`);
      shader.fragmentShader = "varying vec3 pairPosition;\nuniform sampler2D pairScan;\nuniform sampler2D pairNormal;\n" + shader.fragmentShader;
      for (const [chunk, code] of Object.entries(finish)) {
        const include = "#include <" + chunk + ">";
        shader.fragmentShader = shader.fragmentShader.replace(include, include + "\n" + code);
      }
    };
    mat.customProgramCacheKey = () => program + "/paired-finish-" + key;
    mat.needsUpdate = true;
  }

  const floorTint = {
    color_fragment: `
      vec2 scanUV = pairPosition.xy * .5;
      vec3 scanned = texture2D(pairScan, scanUV).rgb;
      float fleck = dot(scanned, vec3(.2126, .7152, .0722));
      float bloom = dot(texture2D(pairScan, vec2(scanUV.y, -scanUV.x) * .39 + .31).rgb, vec3(.2126, .7152, .0722));
      vec2 panel = pairPosition.xy / vec2(3.65, 4.25) + vec2(.19, .43);
      vec2 seamDist = abs(fract(panel + .5) - .5) * vec2(3.65, 4.25);
      float d = min(seamDist.x, seamDist.y);
      float edgeAA = clamp(fwidth(d), .0008, .04);
      float cut = 1.0 - smoothstep(.001, .006 + edgeAA, d);
      float nearFloor = 1.0 - smoothstep(.025, .13, max(fwidth(pairPosition.x), fwidth(pairPosition.y)));
      cut *= nearFloor;
      diffuseColor.rgb *= clamp(.61 + 1.52 * fleck + .74 * bloom, .56, 1.49) * (1.0 - .60 * cut);`,
    roughnessmap_fragment: `
      roughnessFactor = clamp(roughnessFactor + .36 * (bloom - .20) + .22 * (fleck - .18) + .18 * cut, .30, .94);`,
    normal_fragment_maps: `
      vec2 stoneRelief = texture2D(pairNormal, scanUV).rg * 2.0 - 1.0;
      normal = normalize(normal + mat3(viewMatrix) * vec3(.13 * stoneRelief, 0.0) * nearFloor);`
  };
  const floorNames = ["Court / asphalt", "Court / concrete", "concrete"];
  let floors = 0, walls = 0;
  for (const mat of materials) {
    if (floorNames.includes(mat.name)) {
      const road = mat.name === "Court / asphalt";
      mat.color.setHex(road ? 0x57636a : 0xb8b7a8);
      mat.roughness = road ? .76 : .63;
      mat.envMapIntensity = road ? .73 : .87;
      mat.metalness = .018;
      worldFinish(mat, "slab", floorTint);
      floors++;
    }
    if (["Court / mist","Court / plinth","Shipping / wall","Hall lower","Hall shutter","Hall panel"].includes(mat.name)) {
      worldFinish(mat,"coating", {
        color_fragment: `
          vec2 sheetUV = vec2(pairPosition.x + pairPosition.y, pairPosition.z);
          float uneven = dot(texture2D(pairScan, sheetUV * vec2(.37,.53)).rgb, vec3(.2126,.7152,.0722));
          float splash = 1.0 - smoothstep(.04,.40 + .42 * uneven, pairPosition.z);
          diffuseColor.rgb *= clamp(.91 + .40 * uneven, .90, 1.08) * (1.0-.22*splash);`,
        roughnessmap_fragment: "roughnessFactor = clamp(roughnessFactor + (uneven-.18)*.32 + .12*splash, .28, .91);"
      });
      walls++;
    }
  }

  // Recover the original workshop light probe and its broad ceiling reflections
  // in machined metal. The same direct emitter casts the map and front camera shadows.
  const skylight = world.children.find(node => node.isHemisphereLight);
  if (skylight) {
    skylight.color.setHex(0xdde8ee);
    skylight.groundColor.setHex(0xa79b86);
    skylight.intensity = .77;
  }
  const daylight = world.children.find(node => node.isDirectionalLight && node.castShadow);
  if (daylight) {
    daylight.color.setHex(0xffead6);
    daylight.intensity = 2.38;
    daylight.shadow.normalBias = .004;
  }

  for (const mat of materials) {
    const name = mat.name.split("/").at(-1);
    if (["MixedForkMachined","MixedForkWear"].includes(name)) {
      mat.color.setHex(name === "MixedForkMachined" ? 0xb1bab9 : 0x788386);
      mat.roughness = name === "MixedForkMachined" ? .28 : .39;
      mat.envMapIntensity = 1.32;
    }
    if (name === "MixedForkSaffron" || name === "MixedForkIron") {
      mat.color.setHex(name === "MixedForkSaffron" ? 0xc77b23 : 0x435258);
      mat.roughness = .34;
      mat.envMapIntensity = 1.16;
      if (mat.isMeshPhysicalMaterial) {
        mat.clearcoat = .48;
        mat.clearcoatRoughness = .28;
      }
    }
    if (name === "MixedForkGasket" || name === "GuardianFinish_EnduranceRubber") {
      mat.roughness = .76;
      mat.metalness = .012;
    }
    if (name === "Packing paper tape") {
      mat.color.setHex(0xb18753);
      mat.metalness = 0;
      mat.roughness = .38;
    }
    if (name === "Uncoated fibreboard") {
      mat.color.setHex(0xf6e4cc);
      mat.roughness = .91;
    }
  }

  // Printed mass is the existing 30 kg carton on its modeled 3 kg pallet.
  // A lid sticker follows the actual cargo link, including the dispatcher's
  // cloned receiving-station rig after set-down. No world-space HUD or new load.
  function grossMassLabel() {
    const sheet = frameWindow.document.createElement("canvas");
    sheet.width = 384;
    sheet.height = 256;
    const g = sheet.getContext("2d");
    g.fillStyle = "#e8e2d4"; g.fillRect(0,0,384,256);
    g.fillStyle = "#303735"; g.fillRect(0,0,384,34);
    g.fillStyle = "#f4f0e4"; g.font = "bold 20px Arial"; g.fillText("LOADWISE   /   MATERIAL HANDLING",13,24);
    g.fillStyle = "#202725"; g.font = "bold 59px Arial"; g.fillText("33 kg",13,99);
    g.font = "bold 18px Arial"; g.fillText("GROSS LOAD",205,96);
    g.fillRect(13,111,357,2);
    g.font = "19px Arial"; g.fillText("CARTON   30 kg",14,144); g.fillText("PALLET   3 kg",213,144);
    g.strokeStyle = "#202725"; g.lineWidth = 4;
    g.strokeRect(24,169,55,36);
    g.fillRect(17,210,69,5);
    for (const x of [20,47,76]) g.fillRect(x,215,7,9);
    g.font = "bold 29px Arial"; g.fillText("PALLETIZED",101,209);
    const texture = new T.CanvasTexture(sheet);
    texture.colorSpace = T.SRGBColorSpace;
    texture.anisotropy = 8;
    return new T.MeshStandardMaterial({name:"Pallet gross-mass print",map:texture,roughness:.85,metalness:0,
      polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1});
  }
  const label = grossMassLabel(), card = new T.PlaneGeometry(.098,.066);
  dressTrucks(T, frameWindow.document, rigs);
  let loads = 0;
  for (const id of ["forklift","forklift-2"]) {
    const cargo = rigs.get(id)?.getObjectByName("pallet/load");
    const tape = cargo?.getObjectByName("Sealed lid centre seam");
    if (!tape) continue;
    const sticker = new T.Mesh(card,label);
    sticker.name = "Gross mass / cargo lid";
    sticker.position.set(-.060,.075,tape.position.z+.00031);
    sticker.rotation.z = -Math.PI / 2;
    sticker.receiveShadow = true;
    sticker.raycast = () => {};
    cargo.add(sticker);
    loads++;
  }
  return world.userData.pairedFinishes = {floors,walls,loads};
};

// Link coordinates are the compact forklift casting's original metres. Flank returns
// join the pan between the steered tyres; above the axles they clear the 96 mm guards.
function dressTrucks(T, doc, rigs) {
  const metal = (name,color,roughness,metalness) => new T.MeshStandardMaterial({name,color,roughness,metalness});
  const graphite = metal("Graphite cast shoulder",0x344145,.39,.49);
  const ochre = metal("Safety ochre enamel",0xda852a,.32,.33);
  const rubber = metal("Moulded bumper rubber",0x242b2b,.75,.02);
  const steel = metal("Bright zinc hex",0xb8bfba,.31,.72);
  const amber = metal("Amber optical lens",0xffaf44,.18,.08);
  amber.emissive.setHex(0xffaa32); amber.emissiveIntensity=.28;
  const hex=new T.CylinderGeometry(1,1,1,6);
  const sideNormal=new T.Vector3(0,1,0), up=new T.Vector3(0,0,1);
  function mount(owner,name,geometry,mat,xyz,scale=[1,1,1]) {
    const part=new T.Mesh(geometry,mat);
    part.name=name; part.position.fromArray(xyz); part.scale.fromArray(scale);
    part.castShadow=part.receiveShadow=true; owner.add(part); return part;
  }
  function casting(points, depth, bevel) {
    const shape=new T.Shape(points.map(([x,z])=>new T.Vector2(x,z)));
    shape.closePath();
    return new T.ExtrudeGeometry(shape,{depth,bevelEnabled:true,bevelSize:bevel,
      bevelThickness:bevel,bevelSegments:3,curveSegments:1}).rotateX(Math.PI/2);
  }
  const cheek=casting([[-.344,.217],[-.332,.277],[-.294,.303],[-.251,.335],[-.188,.355],
    [-.107,.353],[-.054,.326],[.030,.285],[.157,.270],[.241,.275],[.292,.254],
    [.312,.221],[.285,.207],[.218,.207],[.179,.170],[-.174,.170],[-.223,.201],[-.313,.201]],.052,.006);
  const door=casting([[-.299,.281],[-.242,.322],[-.183,.338],[-.115,.337],[-.042,.304],
    [.020,.274],[-.065,.274],[-.110,.287],[-.218,.287],[-.268,.269]],.002,.0017);
  const rub=casting([[-.271,.211],[-.222,.216],[-.182,.190],[.178,.190],[.217,.216],
    [.269,.219],[.264,.210],[.221,.207],[.183,.178],[-.185,.178],[-.229,.203],[-.272,.203]],.003,.0015);
  const arc=[];
  for(const [radius,start,end] of [[.097,28,152],[.080,152,28]]) for(let j=0;j<=18;j++){
    const a=(start+(end-start)*j/18)*Math.PI/180;
    arc.push([radius*Math.cos(a),radius*Math.sin(a)]);
  }
  const guard=casting(arc,.003,.0015);
  // Soft ambient occlusion on the floor supplements the directional shadow. The wheel
  // contact points are taken from the steering links and follow the actual driving rig.
  const footprint=new T.PlaneGeometry(.99,.72), tile=doc.createElement("canvas");
  tile.width=198;tile.height=144;
  const ink=tile.getContext("2d");
  function shade(x,y,rx,ry,alpha) {
    ink.save();ink.translate(99+x*200,72-y*200);ink.scale(rx*200,ry*200);
    const grad=ink.createRadialGradient(0,0,0,0,0,1);
    grad.addColorStop(0,"rgba(0,0,0,"+alpha+")");grad.addColorStop(.55,"rgba(0,0,0,"+alpha*.65+")");
    grad.addColorStop(1,"transparent");ink.fillStyle=grad;ink.fillRect(-1,-1,2,2);ink.restore();
  }
  shade(0,0,.48,.32,.48);
  const sample=rigs.get("forklift");
  for(const tag of ["fl","fr","rl","rr"]) {
    const at=sample?.getObjectByName("rover/knuckle_"+tag)?.position;
    if(at) shade(at.x,at.y,.106,.066,.75);
  }
  const shadow=new T.MeshBasicMaterial({map:new T.CanvasTexture(tile),transparent:true,depthWrite:false,toneMapped:false});
  const idPlate=new T.PlaneGeometry(.192,.055), lens=new T.CylinderGeometry(1,1,1,20);
  const hydraulic=new T.TubeGeometry(new T.CatmullRomCurve3([[.286,.022,.558],[.276,.043,.558],
    [.261,.052,.530],[.261,.052,.311],[.249,.065,.283],[.208,.077,.262]].map(p=>new T.Vector3(...p))),24,.005,8,false);
  const suffix=(owner,name)=>owner.children.find(n=>n.material?.name?.endsWith("/"+name));
  function unitPlate(id) {
    const sheet=doc.createElement("canvas");sheet.width=512;sheet.height=144;
    const g=sheet.getContext("2d");g.fillStyle="#263133";g.fillRect(0,0,512,144);
    g.fillStyle="#e1a34d";g.fillRect(0,0,13,144);
    g.fillStyle="#f1ecdd";g.font="bold 99px Arial";g.fillText(id,28,104);
    g.fillStyle="#bdc4bf";g.font="bold 30px Arial";g.fillText("LOADWISE",274,67);
    g.font="23px Arial";g.fillText("ELECTRIC",275,99);
    const texture=new T.CanvasTexture(sheet);texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=8;
    return new T.MeshStandardMaterial({map:texture,roughness:.58,metalness:.12});
  }
  const paint=ochre.clone();
  paint.onBeforeCompile=shader=>{
    shader.vertexShader="varying vec3 castLocal;\n"+shader.vertexShader.replace("#include <begin_vertex>","#include <begin_vertex>\ncastLocal=position;");
    shader.fragmentShader="varying vec3 castLocal;\n"+shader.fragmentShader.replace("#include <color_fragment>",
      "#include <color_fragment>\nfloat shoulder=.343-.038*clamp((castLocal.x+.31)/.23,0.,1.); if(castLocal.x<0.) diffuseColor.rgb=mix(vec3(.039,.052,.058),diffuseColor.rgb,smoothstep(shoulder-.001,shoulder+.001,castLocal.z));");
  };
  const tyre=metal("Moulded industrial tyre",0x343736,.77,.01);
  tyre.onBeforeCompile=shader=>{
    shader.vertexShader="varying vec3 tyreLocal;\n"+shader.vertexShader.replace("#include <begin_vertex>","#include <begin_vertex>\ntyreLocal=position;");
    shader.fragmentShader="varying vec3 tyreLocal;\n"+shader.fragmentShader.replace("#include <color_fragment>",
      "#include <color_fragment>\nfloat r=length(tyreLocal.xz); float stripe=atan(tyreLocal.z,tyreLocal.x)*5.093+4.2*abs(tyreLocal.y)+6.0*r; float aa=min(.35,fwidth(stripe)); float land=smoothstep(.015,.14+aa,abs(fract(stripe)-.5)); diffuseColor.rgb*=1.-.48*(1.-land)*smoothstep(.055,.067,r);");
  };
  for(const [vehicle,code] of [["forklift","FL 01"],["forklift-2","FL 02"]]) {
    const rig=rigs.get(vehicle), link=name=>rig?.getObjectByName("rover/"+name);
    const base=link("base"), mast=link("mast_assembly"), fork=link("fork");
    if(!base || !mast || !fork) continue;
    const cast=suffix(mast,"MixedForkSaffron"), oldID=suffix(mast,"MixedForkIvory");
    if(cast) cast.material=paint;
    if(oldID) oldID.visible=false;
    const contact=mount(base,"Floor contact occlusion",footprint,shadow,[0,0,.010]);
    contact.castShadow=contact.receiveShadow=false;contact.raycast=()=>{};
    const plate=unitPlate(code);
    for(const side of [-1,1]) {
      for(const [name,geo,mat,y] of [["Cast pan return",cheek,graphite,.228],["Enamel inspection cover",door,ochre,.236],
        ["Replaceable rub strip",rub,rubber,.236]]) mount(base,name,geo,mat,[0,side*y,0],[1,side,1]);
      const n=sideNormal.clone().multiplyScalar(side);
      mount(base,code,idPlate,plate,[-.033,side*.235,.238]).quaternion.setFromRotationMatrix(
        new T.Matrix4().makeBasis(up.clone().cross(n),up,n));
      const eyepiece=mount(mast,"Rear optical insert",lens,side<0?amber:steel,[-.346,side*.025,.350],[.008,.002,.008]);
      eyepiece.rotation.z=Math.PI/2;
      mount(fork,"Tine pin collar",hex,steel,[.368,side*.149,.169],[.010,.004,.010]);
    }
    mount(mast,"Gland return hose",hydraulic,rubber,[0,0,0]);
    mount(mast,"Return gland union",hex,steel,[.286,.026,.558],[.008,.013,.008]);
    for(const tag of ["fl","fr","rl","rr"]) {
      const wheel=link("wheel_"+tag), side=tag.endsWith("l")?1:-1;
      mount(link("knuckle_"+tag),"Returned wheel-guard flange",guard,graphite,[0,side*.036,0],[1,side,1]);
      const tread=suffix(wheel,"Studio_m65"), keepers=suffix(wheel,"MixedForkMachined");
      if(tread) tread.material=tyre;
      if(!keepers) continue;
      keepers.visible=false;
      const bolts=new T.InstancedMesh(hex,steel,4);
      for(let i=0;i<4;i++){
        const a=(i+.5)*Math.PI/2;
        const matrix=new T.Matrix4().makeScale(.0037,.003,.0037);
        matrix.setPosition(.023*Math.cos(a),side*.0402,.023*Math.sin(a));bolts.setMatrixAt(i,matrix);
      }
      bolts.name="Machined wheel keepers";wheel.add(bolts);
    }
  }
}
