/* Optical registration in factory metres, +Z up. All stops and their approach widths
   come from the site passed to the running dispatcher. Floor paint has no collision. */
(() => {
  const installed=new WeakMap();
  globalThis.installFleetFloorAtlas=function installFleetFloorAtlas(w,site) {
    const scene=w.fleetVehicleCameraScene?.();
    if(!scene?.reg || !site?.stations)return {enabled:false};
    if(installed.has(scene.world))return installed.get(scene.world);
    const {T,reg}=scene,group=new T.Group(),geometries=[],materials=[],textures=[],restores=[];
    const result={enabled:true,zones:0,bays:0,markings:0,drawCalls:0};
    group.name="Surveyed floor graphics and works apron";scene.world.add(group);
    const [west,east,south,north]=site.bounds_xy_m, [,,low,high]=site.court_bounds_xy_m;
    const node=new Map(site.nodes.map(n=>[n.id,n.xy_m]));
    const palette={A:"#799e9a",B:"#819f99",C:"#8ea5b2",D:"#c69a55",E:"#9baaa2",F:"#d39b4f"};
    const bayName={A:"PARTS STORAGE",B:"LINE INFEED",C:"SERVICE CELL",D:"PACKING",E:"OUTBOUND",F:"SHIPPING"};
    const geometry=g=>(geometries.push(g),g);
    const standard=options=>{const m=new T.MeshStandardMaterial(options);materials.push(m);return m;};
    function canvas(width,height){
      const c=w.document.createElement("canvas");c.width=width;c.height=height;
      return c.getContext("2d");
    }
    function texture(g){
      const t=new T.CanvasTexture(g.canvas);t.colorSpace=T.SRGBColorSpace;t.anisotropy=8;
      textures.push(t);return t;
    }
    function mesh(name,g,m,z){
      const part=new T.Mesh(g,m);part.position.z=z;part.name=name;part.receiveShadow=true;
      group.add(part);result.drawCalls++;return part;
    }
    // The East transfer annex is an actual fixed object, outside the original route
    // bounds. Follow its physical footprint rather than terminating the lot at the map edge.
    const annex=scene.world.getObjectByName("East transfer works · optical fittings");
    const box=annex?new T.Box3().setFromObject(annex):null;
    const outer=box?Math.max(east,box.max.x):east;
    const front=box?Math.min(south,box.min.y):south;
    const dock=reg.portalCenters.south_e,apronX=outer+1.25,apronWest=west-1.02;
    const bounds=[[apronWest,south-1.12],[dock[0]-.6,south-1.12],[dock[0]-.6,front-.68],
      [east+1.35,front-.68],[east+1.35,low-7.2],[apronX,low-7.2],[apronX,high+7.2],
      [east+.98,high+7.2],[east+.98,north+.96],[apronWest,north+.96]];
    const shape=new T.Shape(bounds.map(p=>new T.Vector2(...p)));
    const bed=standard({name:"Precast lot edge",color:0x5c6561,roughness:.91});
    const sub=mesh("Bedded concrete edge",geometry(new T.ExtrudeGeometry(shape,{depth:.24,
      bevelEnabled:true,bevelSize:.045,bevelThickness:.035,bevelSegments:1})),bed,-.58);
    sub.castShadow=true;
    const wearing=standard({name:"Service yard surface",color:0x58615f,roughness:.89,metalness:.018});
    const pavement=mesh("Service perimeter apron",geometry(new T.ExtrudeGeometry(shape,{depth:.30,
      bevelEnabled:true,bevelSize:.021,bevelThickness:.018,bevelSegments:1})),wearing,-.34);
    pavement.castShadow=true;
    // Use the authored floor scan in world metres. Top and edge materials respond to
    // the same directional light as the cutaway. Fine concrete pores should not become stripes.
    let scan;
    reg.south.traverse(o=>{if(o.material?.name==="Sealed facility floor"&&o.material.map)scan=o.material.map;});
    if(scan){
      const tile=scan.clone();tile.wrapS=tile.wrapT=T.RepeatWrapping;tile.needsUpdate=true;tile.anisotropy=8;textures.push(tile);
      wearing.onBeforeCompile=shader=>{
        shader.uniforms.atlasAsphalt={value:tile};
        shader.vertexShader="varying vec2 atlasLot;\n"+shader.vertexShader.replace("#include <begin_vertex>","#include <begin_vertex>\natlasLot=position.xy;");
        shader.fragmentShader="varying vec2 atlasLot;uniform sampler2D atlasAsphalt;\n"+shader.fragmentShader.replace(
          "#include <color_fragment>","#include <color_fragment>\nfloat mineral=texture2D(atlasAsphalt,atlasLot*.58).r;diffuseColor.rgb*=.70+1.8*mineral;");
      };
      wearing.customProgramCacheKey=()=>"registered-yard-scan";
    }

    // A scratch-resistant floor-paint sheet carries all six loading marks, equipment
    // service clearances and the unloading apron. The old surfaces remain visible through it.
    const left=apronWest-1,right=apronX+1,bottom=front-1.6,top=north+1.8,W=right-left,H=top-bottom;
    const resolution=w.matchMedia("(max-width: 700px)").matches?1024:2048;
    const g=canvas(resolution,resolution), xScale=g.canvas.width/W,yScale=g.canvas.height/H;
    g.setTransform(xScale,0,0,-yScale,-left*xScale,top*yScale);
    function line(points,color,width){
      g.beginPath();for(const [i,p] of points.entries())i?g.lineTo(...p):g.moveTo(...p);
      g.lineWidth=width;g.strokeStyle=color;g.stroke();result.markings++;
    }
    function rect(x,y,a,b,color){g.fillStyle=color;g.fillRect(x,y,a,b);result.markings++;}
    function print(s,x,y,size,color,angle=0){
      g.save();g.translate(x,y);g.rotate(angle);g.scale(1,-1);g.font="700 "+size+"px Arial";
      g.textAlign="center";g.textBaseline="middle";g.fillStyle=color;g.fillText(s,0,0);g.restore();result.markings++;
    }
    // Bake a broad contact term for fixed stock and machine feet into this same
    // floor sheet. The bounds come from actual scene instances, including each
    // rack's lower shelf. The mobile rigs keep their own moving wheel shadows.
    const local=new T.Matrix4(),worldMatrix=new T.Matrix4(),foot=new T.Box3();
    const occluders=new Map(),mobile=new Set(scene.rigs.values());
    // Project the actual rigid box corners onto the floor in the direction of
    // the workshop sun. One blended sheet retains the broad silhouettes in
    // the overview where the live shadow map spends its precision on the rigs.
    const shade=canvas(resolution,resolution),sun=scene.world.children.find(o=>o.isDirectionalLight&&o.castShadow);
    const ray=sun?.position.clone().sub(sun.target.position);
    const cast=!!ray&&ray.z>0,corner=new T.Vector3(),facet=[];
    shade.setTransform(xScale,0,0,-yScale,-left*xScale,top*yScale);
    shade.fillStyle="#253637";shade.beginPath();result.shadowCasters=0;
    function silhouette(g,m){
      facet.length=0;
      for(const x of [g.min.x,g.max.x])for(const y of [g.min.y,g.max.y])for(const z of [g.min.z,g.max.z]){
        corner.set(x,y,z).applyMatrix4(m);
        facet.push([corner.x-corner.z*ray.x/ray.z,corner.y-corner.z*ray.y/ray.z]);
      }
      facet.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
      const hull=[];
      for(const step of [1,-1]){
        const start=hull.length;
        for(let j=0;j<facet.length;j++){
          const p=facet[step>0?j:facet.length-1-j];
          while(hull.length>=start+2){
            const a=hull.at(-2),b=hull.at(-1);
            if((b[0]-a[0])*(p[1]-a[1])>(b[1]-a[1])*(p[0]-a[0]))break;
            hull.pop();
          }
          hull.push(p);
        }
        hull.pop();
      }
      if(hull.length<3)return;
      shade.moveTo(...hull[0]);for(let i=1;i<hull.length;i++)shade.lineTo(...hull[i]);
      shade.closePath();result.shadowCasters++;
    }
    scene.world.updateMatrixWorld(true);
    const envelope=scene.world.getObjectByName("Factory envelope · northlights, service bridges and dock fittings");
    for(const bank of [reg.north,reg.south,reg.court,envelope].filter(Boolean)){
      bank.traverse(o=>{
        if(!o.isMesh||!o.castShadow||!o.visible)return;
        for(let p=o;p;p=p.parent)if(!p.visible||mobile.has(p)||/door|gate|lift platform/i.test(p.name))return;
        const geom=o.geometry;
        if(!geom.boundingBox)geom.computeBoundingBox();
        for(let i=0,n=o.isInstancedMesh?o.count:1;i<n;i++){
          if(o.isInstancedMesh)o.getMatrixAt(i,local);else local.identity();
          foot.copy(geom.boundingBox).applyMatrix4(worldMatrix.multiplyMatrices(o.matrixWorld,local));
          const {min,max}=foot,dx=max.x-min.x,dy=max.y-min.y;
          if(cast&&geom.type==="BoxGeometry"&&min.z>-.04&&max.z>.38&&
            dx<21&&dy<17&&Math.max(dx,dy)>.38&&dx*dy*(max.z-min.z)>.012)
            silhouette(geom.boundingBox,worldMatrix);
          if(min.z<-.03 || min.z>.62 || max.z<.10 || dx<.10 || dy<.08 || dx>5.2 || dy>4.6
            || min.x<west || max.x>east || min.y<south || max.y>north)continue;
          const x=(min.x+max.x)/2,y=(min.y+max.y)/2;
          const id=Math.round(x*7)+"/"+Math.round(y*7);
          if((occluders.get(id)?.area||0)>=dx*dy)continue;
          occluders.set(id,{x,y,dx,dy,area:dx*dy,lift:Math.max(0,min.z)});
        }
      });
    }
    shade.fill();
    g.save();g.setTransform(1,0,0,1,0,0);g.globalAlpha=.36;
    g.drawImage(shade.canvas,0,0);g.restore();
    // Patterned coats with no dark rim or transparent full-scene render target.
    // A single gradient is sampled for every blurred footprint, at map-appropriate scale.
    const contact=canvas(96,96),fade=contact.createRadialGradient(48,48,5,48,48,48);
    for(const [stop,a] of [[0,.40],[.49,.29],[.78,.12],[1,0]])
      fade.addColorStop(stop,"rgba(27,33,32,"+a+")");
    contact.fillStyle=fade;contact.fillRect(0,0,96,96);
    for(const {x,y,dx,dy,lift} of occluders.values()){
      const hx=dx*.72+.19+lift*.34,hy=dy*.72+.19+lift*.34;
      g.globalAlpha=.78-lift*.32;
      g.drawImage(contact.canvas,x-hx,y-hy,hx*2,hy*2);
    }
    result.fixedFootprints=occluders.size;g.globalAlpha=1;
    // Perimeter edge delineation, drainage joints and bollard foot markings end at
    // each physical service entrance. The live road lanes keep their original arrows.
    gsBorder();
    function gsBorder(){
      for(const [i,a] of bounds.entries()){
        const b=bounds[(i+1)%bounds.length],dx=b[0]-a[0],dy=b[1]-a[1],length=Math.hypot(dx,dy);
        const nx=-dy/length,ny=dx/length;
        const p=t=>[a[0]+dx*t+nx*.13,a[1]+dy*t+ny*.13];
        line([p(.01),p(.99)],"#a5a795",.065);
        for(let d=1.8;d<length-.5;d+=2.62){
          const c=p(d/length);line([c,[c[0]+nx*.28,c[1]+ny*.28]],"#353d3c",.025);
        }
      }
      // Keep the ends of the transfer court open where the two outside spines pass.
      for(const y of [low+.28,high-.28]){
        for(let x=west+2.1;x<east-2;x+=1.8){
          if(site.portals.some(p=>Math.abs(p.xy_m[1]-y)<.7 && Math.abs(p.xy_m[0]-x)<p.width_m/2+.72))continue;
          line([[x,y],[x+1.05,y]],"#c5a363",.060);
        }
      }
    }
    function hatch(x0,y0,x1,y1){
      g.save();g.beginPath();g.rect(x0,y0,x1-x0,y1-y0);g.clip();
      for(let x=x0-(y1-y0);x<x1;x+=.31)line([[x,y0],[x+y1-y0,y1]],"#dba960",.055);
      g.restore();
    }
    // Tint the working floors around the six registered department anchors. Their
    // cutaways read as separate work cells, while the common vehicle road stays neutral.
    // Keep the self-coloured finish under the existing racks, feet and machines.
    const spans={A:[5.35,4.35],B:[4.7,4.1],C:[4.2,4.25],D:[7.8,6.2],E:[9.5,4.2],F:[9.2,4.7]};
    const enamel={A:"#3f7168",B:"#436d77",C:"#456671",D:"#997a45",E:"#53675a",F:"#a67c43"};
    for(const dept of site.departments){
      const [x,y]=dept.anchor_xy_m,code=dept.id;
      const bank=site.banks.find(b=>{const [l,r,bottom,top]=b.bounds_xy_m;return x>=l&&x<=r&&y>=bottom&&y<=top;});
      if(!bank||!spans[code])continue;
      const [l,r,b,t]=bank.bounds_xy_m,[sw,sh]=spans[code];
      const x0=Math.max(l+.36,x-sw/2),x1=Math.min(r-.36,x+sw/2);
      const y0=Math.max(b+.36,y-sh/2),y1=Math.min(t-.36,y+sh/2);
      g.globalAlpha=.42;rect(x0,y0,x1-x0,y1-y0,enamel[code]);g.globalAlpha=.80;
      for(const sx of [-1,1])for(const sy of [-1,1]){
        const u=sx<0?x0:x1,v=sy<0?y0:y1;
        line([[u-sx*.67,v],[u,v],[u,v-sy*.45]],palette[code],.071);
      }
      g.globalAlpha=1;
    }
    for(const f of site.fixtures){
      const [cx,cy]=f.center_xy_m,[a,b]=f.size_m;
      // This central band is occupied by the conveyor/bench. Paint both *sides*
      // of the stationary machine, entirely inside its island between the through lanes.
      const x=cx-a/2-.18,y=cy-b/2-.16;
      rect(x,y,a+.36,b+.32,"rgba(42,64,65,.72)");
      for(const side of [x-.26,x+a+.36])hatch(side,y,side+.26,y+b+.32);
      for(const edge of [y,y+b+.32])line([[x,edge],[x+a+.36,edge]],"#d1b375",.065);
    }
    for(const station of site.stations){
      const xy=node.get(station.node),code=station.department;
      if(!xy || !palette[code])continue;
      const [x,y]=xy,wide=station.vehicles.includes("forklift")?site.vehicles.forklift.width_m:
        Math.max(...station.vehicles.map(v=>site.vehicles[v].width_m));
      const h=wide/2+.24,depth=1.28,side=code==="E"||code==="F",accent=palette[code];
      g.save();g.translate(x,y);if(side)g.rotate(Math.PI/2);
      // Four open corner marks leave the pallet centre, the route and the optical sensor sightline clear.
      rect(-h,-depth,2*h,2*depth,"rgba(55,82,82,.19)");
      for(const sx of [-1,1])for(const sy of [-1,1])
        line([[sx*(h-.37),sy*depth],[sx*h,sy*depth],[sx*h,sy*(depth-.42)]],accent,.105);
      // Station ID is printed on the inside of the work cell, clear of the through route.
      rect(-h,depth+.10,2*h,.39,"#405252");print(code,0,depth+.30,.32,"#f3e8d6");
      g.restore();result.bays++;
    }
    const faceMat=standard({name:"Registered factory floor markings",map:texture(g),transparent:true,alphaTest:.025,
      depthWrite:false,roughness:.76,metalness:.025,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1});
    const sheet=mesh("Station and fixture markings",geometry(new T.PlaneGeometry(W,H)),faceMat,.012);
    sheet.position.x=(left+right)/2;sheet.position.y=(bottom+top)/2;sheet.renderOrder=1;
    // The perimeter sits lower than the working slab. Print its edge on its own surface.
    const perimeterMat=faceMat.clone();materials.push(perimeterMat);
    const apron=mesh("Perimeter edge paint",geometry(new T.ShapeGeometry(shape)),perimeterMat,-.017);
    const uv=apron.geometry.attributes.uv,position=apron.geometry.attributes.position;
    for(let i=0;i<uv.count;i++)uv.setXY(i,(position.getX(i)-left)/W,(position.getY(i)-bottom)/H);
    // Clip the high sheet to the active slab; service-apron kerb paint belongs to the lower plane.
    const mainUV=sheet.geometry.attributes.uv,mainPos=sheet.geometry.attributes.position;
    for(let i=0;i<mainPos.count;i++){
      const x=mainPos.getX(i)<0?west:east,y=mainPos.getY(i)<0?south:north;
      mainPos.setXY(i,x-(left+right)/2,y-(bottom+top)/2);mainUV.setXY(i,(x-left)/W,(y-bottom)/H);
    }
    // Reface the mounted identifiers in their original positions. Large contrasting
    // registration letters remain distinguishable at map scale; names are legible on approach.
    for(const dept of site.departments){
      const code=dept.id,associated=[" facade"," floor stencil"].map(s=>reg.court.getObjectByName(code+s)).filter(Boolean);
      if(!associated.length||!palette[code])continue;
      const p=canvas(768,256),accent=palette[code];
      p.fillStyle="#263638";p.fillRect(0,0,768,256);p.fillStyle=accent;p.fillRect(0,0,201,256);
      p.fillStyle="#172b2a";p.font="800 190px Arial";p.textAlign="center";p.textBaseline="middle";p.fillText(code,100,138);
      p.textAlign="left";p.fillStyle="#f1efe1";p.font="bold 68px Arial";p.fillText(bayName[code]||dept.name,226,135,511);
      p.fillStyle=accent;p.fillRect(226,192,96,8);
      const art=texture(p);
      for(const part of associated){
        const original=part.material,sign=original.clone();
        sign.map=art;sign.color.setHex(0xffffff);materials.push(sign);part.material=sign;
        restores.push(()=>{part.material=original;});
      }
      result.zones++;
    }
    // Use the operator's existing destination buttons and accessible names. Enlarge
    // the code and expose the station name where there is space in the 3D overview.
    const style=w.document.createElement("style");
    style.textContent=`
      #map:has(#world:not([hidden])) #fleetLayer .fleetStationPin{font:750 11px/1 system-ui;border-radius:3px;border:1px solid #9baca7;
        background:#26393a;color:#fff3db;box-shadow:0 1px 3px #071a21a8;min-width:21px;height:20px}
      #map:has(#world:not([hidden])) #fleetLayer .fleetStationPin[aria-pressed=true]{background:#efbd76;color:#182226;border-color:#f7cf98}
      .atlasStopName{display:none}
      @media(min-width:980px){#map:has(#world:not([hidden])) #fleetLayer .fleetStationPin:not([data-trip-stop]) .atlasStopName{
        display:inline;margin-left:4px;padding-right:3px;font:600 10px/1 system-ui;color:inherit}}
    `;
    w.document.head.append(style);
    const names={storage:"Storage",packing:"Packing",dispatch:"Outbound",shipping:"Shipping",conveyor:"Infeed",service:"Service"};
    const added=[];
    for(const button of w.document.querySelectorAll("#fleetLayer [data-fleet-station]")){
      const text=names[button.dataset.fleetStation];if(!text)continue;
      const label=w.document.createElement("span");label.className="atlasStopName";label.setAttribute("aria-hidden","true");
      label.textContent=text;button.append(label);added.push(label);
    }
    result.dispose=()=>{
      if(!result.enabled)return;
      result.enabled=false;scene.world.remove(group);restores.forEach(f=>f());added.forEach(e=>e.remove());style.remove();
      geometries.forEach(o=>o.dispose());materials.forEach(o=>o.dispose());textures.forEach(o=>o.dispose());installed.delete(scene.world);
    };
    installed.set(scene.world,result);return result;
  };
})();
