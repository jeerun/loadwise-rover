/* Static optical finish of the operating map. All dimensions and samples are in factory metres. */
(() => {
  "use strict";
  const installations = new WeakMap();

  // Orthographic desk only. Keep this below the cutaway, including its lower
  // apron. Bake the soft contact and relief once from the footprint that the
  // operator is actually looking at, so they stay registered during orbit.
  function surveyDesk(scene) {
    const {T,world,actors}=scene;
    const apron=world.getObjectByName("Bedded concrete edge");
    const boundary=apron?.geometry.parameters.shapes;
    if(!boundary?.getPoints || !actors)return;
    const outline=boundary.getPoints(),bounds=new T.Box2().setFromPoints(outline);
    const center=bounds.getCenter(new T.Vector2()),size=bounds.getSize(new T.Vector2());
    const span=Math.ceil(Math.max(size.x,size.y)+36);
    const canvas=document.createElement("canvas");
    canvas.width=canvas.height=matchMedia("(max-width: 760px)").matches?1024:2048;
    const g=canvas.getContext("2d"),h=canvas.width/2,scale=canvas.width/span;
    const glow=g.createRadialGradient(h,h,0,h,h,h);
    glow.addColorStop(0,"#46708a");glow.addColorStop(.58,"#23435b");glow.addColorStop(1,"#0d1b2a");
    g.fillStyle=glow;g.fillRect(0,0,2*h,2*h);
    g.translate(h,h);g.scale(scale,-scale);g.translate(-center.x,-center.y);
    // A metre grid, with larger survey crosses every five metres.
    const left=Math.floor(center.x-span/2),bottom=Math.floor(center.y-span/2);
    g.fillStyle="#88d2e552";
    for(let x=left;x<left+span;x++)for(let y=bottom;y<bottom+span;y++){
      if(x%5===0 && y%5===0){
        g.fillRect(x-.17,y-.025,.34,.05);g.fillRect(x-.025,y-.17,.05,.34);
      }else g.fillRect(x-.036,y-.036,.072,.072);
    }
    const fade=g.createRadialGradient(center.x,center.y,span*.34,center.x,center.y,span*.49);
    fade.addColorStop(0,"#0d1b2a00");fade.addColorStop(1,"#0d1b2a");
    g.fillStyle=fade;g.fillRect(left,bottom,span+2,span+2);
    g.beginPath();
    for(const p of outline)g.lineTo(p.x,p.y);
    g.closePath();
    g.lineJoin="round";
    g.save();
    g.fillStyle="#061421";g.shadowColor="#020911";
    for(const radius of [2.7,.58]){
      g.shadowBlur=radius*scale;g.shadowOffsetY=radius*.5*scale;g.fill();
    }
    g.restore();
    g.lineWidth=.08;g.strokeStyle="#79d6f28c";g.stroke();
    const texture=new T.CanvasTexture(canvas);texture.colorSpace=T.SRGBColorSpace;
    const board=new T.Mesh(new T.PlaneGeometry(span,span),new T.MeshBasicMaterial({
      map:texture,toneMapped:false,fog:false,depthWrite:false
    }));
    board.name="Survey cutaway · contact plane";
    board.position.set(center.x,center.y,apron.position.z-.05);
    board.renderOrder=-999;board.raycast=()=>{};
    const view=document.getElementById("world"),background=view.style.background;
    view.style.background="#0d1b2a";

    // Keep held vehicles visible when the controller releases their plan.
    // Both map cues use the dispatcher coordinates without a second clock.
    const pen=document.createElement("canvas");
    pen.width=pen.height=256;
    const p=pen.getContext("2d");
    p.translate(128,128);
    p.strokeStyle="white";p.shadowColor="white";p.shadowBlur=9;p.lineWidth=11;
    for(let i=0;i<4;i++){
      const a=i*Math.PI/2;
      p.beginPath();p.arc(0,0,94,a-.6,a+.6);p.stroke();
    }
    p.lineWidth=3;p.beginPath();p.arc(0,0,112,0,Math.PI*2);p.stroke();
    function overlay(label,canvas,capacity,order) {
      const layer=new T.InstancedMesh(new T.PlaneGeometry(1,1),new T.MeshBasicMaterial({
        map:new T.CanvasTexture(canvas),transparent:true,depthTest:false,depthWrite:false,toneMapped:false,fog:false
      }),capacity);
      layer.name="Survey cutaway · "+label;layer.raycast=()=>{};
      layer.frustumCulled=false;layer.renderOrder=order;
      layer.instanceMatrix.setUsage(T.DynamicDrawUsage);
      return layer;
    }
    const rings=overlay("dispatched vehicles",pen,actors.size,1000);
    // Static arrows show the direction of the admitted graph edges, including
    // the stretches obscured by shelves in the cutaway. They never stand in
    // for the truck's curved path or its actual heading.
    const arrow=document.createElement("canvas");arrow.width=arrow.height=64;
    const a=arrow.getContext("2d");
    a.beginPath();a.moveTo(13,10);a.lineTo(49,32);a.lineTo(13,54);
    a.lineJoin="round";a.lineCap="round";
    a.strokeStyle="#06141f";a.lineWidth=16;a.stroke();
    a.strokeStyle="white";a.lineWidth=10;a.stroke();
    const budget=32,marks=overlay("admitted routes",arrow,budget*actors.size,999);
    const matrix=new T.Matrix4(),color=new T.Color(),scaleMark=new T.Vector3(.55,.55,1);
    const courses=new WeakMap();
    function course(route){
      if(courses.has(route))return courses.get(route);
      const steps=[],points=route.xy_m;
      for(let i=1;i<points.length;i++){
        const [x,y]=points[i-1],dx=points[i][0]-x,dy=points[i][1]-y;
        const n=Math.floor(Math.hypot(dx,dy)/2.6);
        for(let k=1;k<=n;k++){
          const u=k/(n+1);
          steps.push([x+dx*u,y+dy*u,Math.atan2(dy,dx)]);
        }
      }
      courses.set(route,steps);return steps;
    }
    function finish(layer,count){
      layer.count=count;layer.visible=count>0;
      if(count){layer.instanceMatrix.needsUpdate=true;layer.instanceColor.needsUpdate=true;}
    }
    const previous=world.onBeforeRender;
    function select(renderer,world,camera,target){
      board.visible=rings.visible=marks.visible=false;
      previous.call(this,renderer,world,camera,target);
      board.visible=camera.isOrthographicCamera && renderer.domElement===view && !target;
      if(!board.visible || !scene.active())return;
      let count=0,directions=0;
      for(const actor of actors.values()){
        if(!actor.job || !(actor.plan || actor.operatorStop))continue;
        const width=actor.radius*2.58;
        matrix.makeScale(width,width,1).setPosition(...actor.xy,.04);
        rings.setMatrixAt(count,matrix);
        rings.setColorAt(count++,color.set(actor.operatorStop?"#ffaf69":actor.color));
        if(!actor.plan || actor.operatorStop)continue;
        const steps=course(actor.job.route);
        for(let i=0;i<steps.length;i+=Math.ceil(steps.length/budget)){
          const [x,y,yaw]=steps[i];
          if(Math.hypot(actor.xy[0]-x,actor.xy[1]-y)<actor.radius+.42)continue;
          matrix.makeRotationZ(yaw).scale(scaleMark).setPosition(x,y,.035);
          marks.setMatrixAt(directions,matrix);marks.setColorAt(directions++,color);
        }
      }
      finish(rings,count);finish(marks,directions);
    }
    world.add(board,rings,marks);world.onBeforeRender=select;
    return ()=>{
      if(world.onBeforeRender===select)world.onBeforeRender=previous;
      view.style.background=background;world.remove(board,rings,marks);
      for(const item of [board,rings,marks]){
        item.geometry.dispose();item.material.map.dispose();item.material.dispose();
      }
      rings.dispose();marks.dispose();
    };
  }

  // A coarse visibility volume for indirect light under shelves and along steelwork.
  // Bake it once from the existing opaque fixed structure. Pallets, doors and
  // vehicles are deliberately excluded because they can leave their initial poses.
  function rackLight(T, reg, site) {
    const [west,east,south,north] = site.bounds_xy_m;
    const nx=88, ny=88, nz=14, zStep=.36, xStep=(east-west)/nx, yStep=(north-south)/ny;
    const floor=nx*ny, solid=new Uint8Array(floor*nz);
    const local=new T.Matrix4(), world=new T.Matrix4();
    let casters=0;
    const finishes=new Set();
    const stock=/kraft|stock tickets|sealed carton lids|folded carton sidewalls|Dispatch_053|bay address|chipboard/i;
    const structure=/^(?:Shipping \/ )?(?:wall|wood|frame|steel2?|beam|rail|skirt|sill|deck|concrete)$|^Court \/ (?:steel|mist|galv)$|Hall panel/i;
    for(const bank of [reg.north,reg.south,reg.court]) {
      bank.updateWorldMatrix(true,true);
      bank.traverse(object=>{
        const material=object.material;
        if(!object.isMesh || !material?.isMeshStandardMaterial || material.transparent) return;
        for(let p=object;p;p=p.parent) if(!p.visible || p.userData.squareEquipmentId ||
          /^(?:gate\/|pallet\/|rover\/|Mobile |Simulated placement)/.test(p.name)) return;
        const fixed=structure.test(material.name);
        if(fixed || stock.test(material.name)) finishes.add(material);
        if(!fixed || !object.isInstancedMesh || object.geometry.type!=="BoxGeometry") return;
        const params=object.geometry.parameters;
        for(let i=0;i<object.count;i++){
          object.getMatrixAt(i,local);world.multiplyMatrices(object.matrixWorld,local);
          const e=world.elements, half=k=>(Math.abs(e[k])*params.width+Math.abs(e[k+4])*params.height+Math.abs(e[k+8])*params.depth)/2;
          const dx=half(0),dy=half(1),dz=half(2),x=e[12],y=e[13],z=e[14];
          if(z+dz<.28 || z-dz>nz*zStep || Math.max(dx,dy)<.47 || Math.min(dx,dy)<.018) continue;
          const x0=Math.max(0,Math.floor((x-dx-west)/xStep)),x1=Math.min(nx-1,Math.floor((x+dx-west)/xStep));
          const y0=Math.max(0,Math.floor((y-dy-south)/yStep)),y1=Math.min(ny-1,Math.floor((y+dy-south)/yStep));
          const z0=Math.max(0,Math.floor((z-dz)/zStep)),z1=Math.min(nz-1,Math.floor((z+dz)/zStep));
          if(x0>x1 || y0>y1 || z0>z1) continue;
          for(let k=z0;k<=z1;k++)for(let j=y0;j<=y1;j++)solid.fill(1,k*floor+j*nx+x0,k*floor+j*nx+x1+1);
          casters++;
        }
      });
    }
    // Each cell samples nine directions into the sky. Nearer obstructions
    // subtend more solid angle. Leave direct solar illumination to the shadow map.
    const baked=new Uint8Array(floor*nz),directions=[[0,0],[-1,0],[1,0],[0,-1],[0,1],[-1,-1],[1,-1],[-1,1],[1,1]];
    for(let k=0;k<nz;k++)for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){
      let blocked=0;
      for(const [dx,dy] of directions)for(let r=1;r<=4 && k+r<nz;r++){
        const u=i+dx*r,v=j+dy*r;
        if(u<0 || u>=nx || v<0 || v>=ny)break;
        if(solid[(k+r)*floor+v*nx+u]){blocked+=1/(.75+.25*r);break;}
      }
      baked[k*floor+j*nx+i]=Math.round(255*(1-.70*blocked/directions.length));
    }
    // A slice atlas also works on WebGL 1. Texels are linear irradiance, not sRGB.
    const pixels=new Uint8Array(baked.length*4);
    for(let i=0;i<baked.length;i++){pixels[i*4]=baked[i];pixels[i*4+3]=255;}
    const volume=new T.DataTexture(pixels,nx,ny*nz,T.RGBAFormat);
    volume.name="Fixed structure · diffuse sky visibility";
    volume.magFilter=volume.minFilter=T.LinearFilter;volume.needsUpdate=true;
    const bounds=new T.Vector4(west,south,east-west,north-south),restore=[];
    for(const m of finishes) {
      const prev=m.onBeforeCompile,cache=m.customProgramCacheKey,key=cache.call(m);
      m.onBeforeCompile=function(shader,renderer){
        prev.call(this,shader,renderer);
        shader.uniforms.worksSkyVis={value:volume};shader.uniforms.worksArea={value:bounds};
        shader.vertexShader="varying vec3 worksSkyPoint;\n"+shader.vertexShader.replace("#include <project_vertex>",
          `#include <project_vertex>
          vec4 worksSK = vec4(transformed,1.);
          #ifdef USE_INSTANCING
            worksSK=instanceMatrix*worksSK;
          #endif
          worksSkyPoint=(modelMatrix*worksSK).xyz;`);
        shader.fragmentShader="varying vec3 worksSkyPoint; uniform sampler2D worksSkyVis; uniform vec4 worksArea;\n"+
          shader.fragmentShader.replace("#include <aomap_fragment>",`#include <aomap_fragment>
          vec3 sp=worksSkyPoint+.23*inverseTransformDirection(normal,viewMatrix);
          vec2 xy=clamp((sp.xy-worksArea.xy)/worksArea.zw,vec2(.5/${nx}.),vec2(1.-.5/${nx}.));
          float level=clamp(sp.z/${zStep}-.5,0.,${nz-1}.),lower=floor(level);
          float skySeen=mix(texture2D(worksSkyVis,vec2(xy.x,(xy.y+lower)/${nz}.)).r,
            texture2D(worksSkyVis,vec2(xy.x,(xy.y+min(lower+1.,${nz-1}.))/${nz}.)).r,level-lower);
          reflectedLight.indirectDiffuse*=skySeen;
          reflectedLight.indirectSpecular*=mix(1.,skySeen,.36);`);
      };
      m.customProgramCacheKey=()=>key+"/workcell-sky-1";m.needsUpdate=true;
      restore.push(()=>{m.onBeforeCompile=prev;m.customProgramCacheKey=cache;m.needsUpdate=true;});
    }
    return {casters,finishes:finishes.size,dispose(){for(const undo of restore)undo();volume.dispose();}};
  }

  globalThis.installFleetFactoryFinish=function(w,site){
    const scene=w.fleetVehicleCameraScene?.();
    if(!scene?.reg || !site?.fixtures)return {enabled:false};
    const {T,world,reg}=scene;
    if(installations.has(world))return installations.get(world);
    const illumination=rackLight(T,reg,site);
    const removeDesk=surveyDesk(scene);
    const root=new T.Group();root.name="Workshop equipment · fixed service fittings";
    const box=new T.BoxGeometry(1,1,1),cylinder=new T.CylinderGeometry(.5,.5,1,24);
    const ring=new T.TorusGeometry(1,.038,6,32);
    const enamel=new T.MeshStandardMaterial({name:"Workshop castings and enamel",roughness:.49,metalness:.29});
    const zinc=new T.MeshStandardMaterial({name:"Workshop galvanized sheet",roughness:.39,metalness:.64});
    const iron=0x354347,steel=0x83969c,fold=0xc0c8c5,ochre=0xd69741;
    const batches=new Map(),part=new T.Object3D(),yAxis=new T.Vector3(0,1,0);
    function shape(g,m,t,p,s,q) {
      const id=g.uuid+m.uuid;
      if(!batches.has(id))batches.set(id,{g,m,parts:[]});
      part.position.fromArray(p);part.scale.fromArray(s);part.quaternion.identity();
      if(q)part.quaternion.copy(q);
      part.updateMatrix();batches.get(id).parts.push([part.matrix.clone(),t]);
    }
    function plate(m,t,x,y,z,w,d,h){shape(box,m,t,[x,y,z],[w,d,h]);}
    function bar(m,t,a,b,size,height=size,round=false){
      const p=new T.Vector3(...a),dir=new T.Vector3(...b).sub(p),length=dir.length();
      shape(round?cylinder:box,m,t,p.addScaledVector(dir,.5).toArray(),[size,length,height],
        new T.Quaternion().setFromUnitVectors(yAxis,dir.normalize()));
    }
    // Locate the built roof and two existing cowl lids in world coordinates.
    // This only dresses the permanently closed annex east of all driving aisles.
    const annex=world.getObjectByName("East transfer works · optical fittings");
    let roof,cowls=[],instances=0,rackPosts=0;
    if(annex){
      annex.updateWorldMatrix(true,true);
      const local=new T.Matrix4(),matrix=new T.Matrix4(),bounds=new T.Box3(),size=new T.Vector3();
      annex.traverse(mesh=>{
        if(!mesh.isInstancedMesh || mesh.geometry.type!=="BoxGeometry")return;
        if(!mesh.geometry.boundingBox)mesh.geometry.computeBoundingBox();
        for(let i=0;i<mesh.count;i++){
          mesh.getMatrixAt(i,local);matrix.multiplyMatrices(mesh.matrixWorld,local);
          bounds.copy(mesh.geometry.boundingBox).applyMatrix4(matrix);bounds.getSize(size);
          if(bounds.min.x<site.bounds_xy_m[1] || bounds.min.z<4)continue;
          if(size.y>16 && size.x>2.8 && size.x<3.3 && size.z<.17)roof=bounds.clone();
          if(size.y>1.48 && size.y<1.62 && size.x>1 && size.x<1.16 && size.z<.09) cowls.push(bounds.clone());
        }
      });
    }
    if(roof){
      const {min,max}=roof,z=max.z;
      for(let y=min.y+.14;y<max.y-.05;y+=.51)plate(zinc,0x879994,(min.x+max.x)/2,y,z+.019,max.x-min.x,.031,.038);
      for(const x of [min.x+.10,max.x-.08])plate(zinc,fold,x,(min.y+max.y)/2,z+.057,.10,max.y-min.y,.096);
      const cowlCenters=cowls.map(c=>c.getCenter(new T.Vector3())).sort((a,b)=>a.y-b.y);
      for(const c of cowlCenters){
        const h=c.z+.04;
        for(const y of [c.y-.37,c.y+.37]) {
          bar(enamel,iron,[c.x,y,h],[c.x,y,h+.19],.63,.63,true);
          for(const r of [.11,.18,.25,.30])shape(ring,zinc,fold,[c.x,y,h+.206],[r,r,r]);
          for(let k=0;k<5;k++){const a=k*2*Math.PI/5;
            bar(enamel,0x6c8082,[c.x+.045*Math.cos(a),y+.045*Math.sin(a),h+.18],
              [c.x+.248*Math.cos(a+.45),y+.248*Math.sin(a+.45),h+.18],.064,.025);}
        }
      }
      if(cowlCenters.length===2){
        const [a,b]=cowlCenters,lo=a.y+.78,hi=b.y-.78,cy=(lo+hi)/2;
        // Flanged rectangular trunk on saddles between the two existing cabinets.
        for(let y=lo+.30;y<hi;y+=1.35){
          plate(enamel,iron,a.x,y,z+.092,.57,.11,.184);
          plate(zinc,fold,a.x,y,z+.36,.51,.048,.40);
        }
        plate(zinc,0xa4b3b3,a.x,cy,z+.36,.46,hi-lo,.34);
        plate(enamel,0x667879,min.x+.52,cy,z+.065,.58,hi-lo+1.85,.10);
        for(let y=lo-.89;y<hi+.90;y+=.18)plate(zinc,steel,min.x+.52,y,z+.124,.54,.033,.021);
        for(const side of [-1,1])plate(zinc,fold,min.x+.52+side*.26,cy,z+.142,.04,hi-lo+1.85,.045);
      }
      // The reverse elevation used to end at a single green panel. All pressed
      // sheets, weather hoods and the water run attach to that existing wall.
      const skinX=max.x+.054,length=max.y-min.y,bays=Math.round(length/2.0);
      for(let i=0;i<bays;i++){
        const span=length/bays,y=min.y+(i+.5)*span;
        plate(enamel,i%3===1?0x76847c:0x8c9a91,skinX,y,1.65,.041,span-.04,3.19);
        for(let r=0;r<6;r++)plate(zinc,0x83928b,skinX+.032,y+span*((r+.5)/6-.5),1.66,.040,.036,3.09);
        plate(zinc,0xa2aaa3,skinX+.04,y,3.41,.087,span-.02,.20);
        plate(enamel,iron,skinX+.03,y,.233,.079,span-.02,.385);
        if(i%3===1){
          plate(enamel,iron,skinX+.10,y,2.22,.14,span*.76,1.00);
          for(let n=0;n<8;n++)plate(zinc,n%2?steel:fold,skinX+.182,y,1.84+n*.107,.080,span*.72,.045);
          plate(zinc,fold,skinX+.17,y,2.77,.27,span*.80,.062);
        }
      }
      const drainZ=z-.02;
      plate(zinc,steel,skinX+.087,(min.y+max.y)/2,drainZ,.156,length,.171);
      for(const y of [min.y+.21,max.y-.21]){
        bar(zinc,steel,[skinX+.105,y,.27],[skinX+.105,y,drainZ],.115,.115,true);
        for(const h of [.54,2.16,3.78])plate(enamel,iron,skinX+.10,y,h,.166,.17,.049);
        bar(zinc,fold,[skinX+.105,y,.27],[skinX+.22,y,.13],.116,.116,true);
      }
    }
    // Reuse the eight actual Shipping F rack uprights and their shelf depths.
    // The end braces tie only posts in the same end frame; all front pick faces
    // and the cartons' original triangle hit targets stay fully exposed.
    const shipping=reg.south.getObjectByName("Shipping F"),ends=new Map(),local=new T.Matrix4(),m=new T.Matrix4();
    shipping?.updateWorldMatrix(true,true);
    shipping?.traverse(mesh=>{
      if(!mesh.isInstancedMesh || mesh.material?.name!=="Shipping / frame" || mesh.geometry.type!=="BoxGeometry")return;
      for(let i=0;i<mesh.count;i++){
        mesh.getMatrixAt(i,local);m.multiplyMatrices(mesh.matrixWorld,local);
        const e=m.elements,w=Math.abs(e[0]),d=Math.abs(e[5]),h=Math.abs(e[10]);
        if(w<.08 || w>.13 || d<.06 || d>.11 || h<3.3 || h>4 || Math.abs(e[14]-h/2)>.02)continue;
        const x=e[12],y=e[13],key=x.toFixed(3);
        if(!ends.has(key))ends.set(key,[]);
        ends.get(key).push({x,y,h});
      }
    });
    for(const posts of ends.values()){
      if(posts.length!==2)continue;
      posts.sort((a,b)=>a.y-b.y);
      const [front,rear]=posts,depth=rear.y-front.y;
      if(depth<.7 || depth>2)continue;
      for(const p of posts){
        plate(enamel,ochre,p.x,p.y,.27,.145,.127,.48);
        for(const h of [.214,.372])plate(enamel,iron,p.x,p.y,h,.147,.13,.043);
      }
      for(let i=0;i<4;i++){
        const bottom=.58+i*.71;
        bar(zinc,steel,[front.x,i%2?rear.y:front.y,bottom],[rear.x,i%2?front.y:rear.y,bottom+.70],.048,.067);
      }
      rackPosts+=2;
    }
    // Guards and inspection drives lie beneath the roller surface, inside the
    // surveyed equipment footprint, clear of both cross-court driving lanes.
    for(const f of site.fixtures.filter(f=>f.kind==="roller")){
      const [x,y]=f.center_xy_m,[w,d,h]=f.size_m;
      const drive=x-w*.33;
      plate(enamel,iron,drive,y,h*.47,.44,d*.88,.23);
      bar(enamel,0x568185,[drive-.36,y,h*.48],[drive-.14,y,h*.48],.21,.21,true);
      for(let k=0;k<6;k++)bar(zinc,steel,[drive-.33+k*.031,y,h*.48],[drive-.319+k*.031,y,h*.48],.221,.221,true);
      for(const sy of [-1,1]){
        const edge=y+sy*(d/2-.022);
        plate(enamel,ochre,drive,edge,h*.56,.49,.024,.21);
        for(const sx of [-1,1]) bar(zinc,iron,[drive+sx*.183,edge-sy*.008,h*.55],[drive+sx*.183,edge+sy*.018,h*.55],.031,.031,true);
        for(const sx of [-1,1])plate(zinc,fold,x+sx*(w/2-.07),edge,h-.035,.094,.044,.076);
      }
    }
    for(const {g,m,parts} of batches.values()){
      const mesh=new T.InstancedMesh(g,m,parts.length),tint=new T.Color();
      parts.forEach(([matrix,color],i)=>{mesh.setMatrixAt(i,matrix);mesh.setColorAt(i,tint.setHex(color));});
      mesh.castShadow=mesh.receiveShadow=true;mesh.raycast=()=>{};root.add(mesh);instances+=parts.length;
    }
    world.add(root);
    const result={enabled:true,instances,drawCalls:root.children.length,roof:!!roof,cowls:cowls.length,rackPosts,
      skyCasters:illumination.casters,shadedFinishes:illumination.finishes,dispose(){
        removeDesk?.();illumination.dispose();world.remove(root);root.children.forEach(mesh=>mesh.dispose());
        for(const resource of [box,cylinder,ring,zinc,enamel])resource.dispose();
        installations.delete(world);
      }};
    installations.set(world,result);return result;
  };
})();
