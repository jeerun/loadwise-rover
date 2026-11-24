/* Link-local render meshes follow archived Gazebo world poses, in metres. */
(async function () {
  "use strict";
  const $=id=>document.getElementById(id), cases=JSON.parse($("recordings").textContent);
  async function unpack(text) {
    const bytes=Uint8Array.from(atob(text.trim()),c=>c.charCodeAt(0));
    return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
  }
  try {
    const art=JSON.parse(new TextDecoder().decode(await unpack($("art").textContent)));
    /* OPTIONAL_RACK_CASSETTE */
    const T=THREE,V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z);
    T.Object3D.DEFAULT_UP.set(0,0,1);
    const renderer=new T.WebGLRenderer({canvas:$("viewport"),antialias:true,powerPreference:"high-performance"});
    renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
    renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=.91;
    const scene=new T.Scene(),camera=new T.PerspectiveCamera(40,1,.002,135);
    scene.background=new T.Color("#b2c3c8");scene.fog=new T.FogExp2(0xb2c3c8,.019);
    // An HDR lighting environment gives the machined metal and lenses a reflection at every orbit angle.
    const room=new T.Scene();room.background=new T.Color(.11,.14,.17);
    for(const [x,y,z,w,h,intensity] of [[3,-3,4,4,3,3],[-3,2,2,3,5,2],[0,1,6,5,3,2],[4,2,0,1,4,.8]]){
      const panel=new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({color:new T.Color(intensity,intensity*.97,intensity*.91),side:T.DoubleSide}));
      panel.position.set(x,y,z);panel.lookAt(0,0,0);room.add(panel);
    }
    const env=new T.PMREMGenerator(renderer);scene.environment=env.fromScene(room,.03,.1,20).texture;env.dispose();
    scene.add(new T.HemisphereLight(0xf4faff,0x92856d,.58));
    const sun=new T.DirectionalLight(0xffeed3,2.85);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);sun.shadow.bias=-.0002;scene.add(sun,sun.target);
    const materials=new Map(),geometryCache=new Map(),tex={};let dirty=true;
    const loader=new T.TextureLoader();
    for(const [name,uri] of Object.entries(art.textures)){
      const t=loader.load(uri,()=>{dirty=true;});t.anisotropy=Math.min(12,renderer.capabilities.getMaxAnisotropy());
      if(!/normal|roughness/.test(name))t.colorSpace=T.SRGBColorSpace;
      if(name.startsWith("epoxy"))t.wrapS=t.wrapT=T.RepeatWrapping;tex[name]=t;
    }
    function material(color,metalness=.2,roughness=.47){
      const key=JSON.stringify([color,metalness,roughness]);
      if(!materials.has(key))materials.set(key,new T.MeshStandardMaterial({color:Array.isArray(color)?new T.Color(...color.slice(0,3)):new T.Color(color),metalness,roughness}));
      return materials.get(key);
    }
    const steel=material("#63727b",.72,.34),silver=material("#bfc9cb",.82,.27),rubber=material("#252b2d",.04,.74),
      gold=material("#e3a433",.48,.32),trim=material("#24323a",.48,.38),optic=material("#11212c",.68,.14),
      lamp=material("#e0f6ff",.15,.22);lamp.emissive.setHex(0x657e80);
    // Contact shading follows the distance from each archived wheel to a recorded floor surface.
    const patchCanvas=document.createElement("canvas");patchCanvas.width=patchCanvas.height=96;
    const patchInk=patchCanvas.getContext("2d"),shade=patchInk.createRadialGradient(48,48,0,48,48,47);
    shade.addColorStop(0,"rgba(19,15,11,.62)");shade.addColorStop(.24,"rgba(24,20,16,.46)");
    shade.addColorStop(.61,"rgba(31,27,23,.16)");shade.addColorStop(1,"rgba(38,35,29,0)");
    patchInk.fillStyle=shade;patchInk.fillRect(0,0,96,96);
    const patchTexture=new T.CanvasTexture(patchCanvas),patchGeometry=new T.PlaneGeometry(1,1);
    const down=V(0,0,-1),contactRay=new T.Raycaster();
    const floorMat=new T.MeshStandardMaterial({map:tex["epoxy-srgb"],roughnessMap:tex["epoxy-roughness"],normalMap:tex["epoxy-normal"],normalScale:new T.Vector2(.16,.16),roughness:.79,metalness:.12});
    const unit=new T.BoxGeometry(1,1,1),ball=new T.SphereGeometry(1,36,24),cyl=new T.CylinderGeometry(1,1,1,48);
    function mesh(parent,geo,mat,pos,size){
      const m=new T.Mesh(geo,mat);if(pos)m.position.fromArray(pos);if(size)m.scale.fromArray(size);
      m.castShadow=m.receiveShadow=true;parent.add(m);return m;
    }
    const transforms=new T.Object3D(),hall=new T.Group();scene.add(hall);
    for(const [name,instances] of Object.entries(art.batches)){
      const m=new T.InstancedMesh(unit,material(...art.finishes[name]),instances.length);
      instances.forEach((row,i)=>{transforms.position.fromArray(row);transforms.scale.fromArray(row,3);transforms.quaternion.fromArray(row,6).normalize();transforms.updateMatrix();m.setMatrixAt(i,transforms.matrix);});
      m.castShadow=m.receiveShadow=true;hall.add(m);
    }
    const ground=mesh(scene,new T.PlaneGeometry(180,180),material("#75817d",.06,.87));ground.castShadow=false;
    function pm(p){return new T.Matrix4().compose(V().fromArray(p),new T.Quaternion().fromArray(p,3).normalize(),V(1,1,1));}
    function attached(parent,chain){
      const m=new T.Matrix4();for(const p of chain)m.multiply(p.inverse?pm(p.inverse).invert():pm(p));
      const g=new T.Group();m.decompose(g.position,g.quaternion,g.scale);parent.add(g);return g;
    }
    function rounded(parent,pos,size,mat){
      const [x,y,z]=size,r=Math.min(x,y,z)*.14,b=r*.45,key=size.join("/");
      if(!geometryCache.has(key)){
        const a=x/2-b,c=y/2-b,s=new T.Shape();s.moveTo(-a+r,-c);s.lineTo(a-r,-c);s.quadraticCurveTo(a,-c,a,-c+r);
        s.lineTo(a,c-r);s.quadraticCurveTo(a,c,a-r,c);s.lineTo(-a+r,c);s.quadraticCurveTo(-a,c,-a,c-r);
        s.lineTo(-a,-c+r);s.quadraticCurveTo(-a,-c,-a+r,-c);
        const g=new T.ExtrudeGeometry(s,{depth:z-2*b,bevelEnabled:true,bevelSegments:2,bevelSize:b,bevelThickness:b,curveSegments:4,steps:1});
        g.translate(0,0,-z/2+b);geometryCache.set(key,g);
      }return mesh(parent,geometryCache.get(key),mat,pos);
    }
    function bolt(g,x,y,z,r){mesh(g,cyl,silver,[x,y,z],[r,r*.45,r]).rotation.x=Math.PI/2;}
    function chassis(g,d){
      const [x,y,z]=d;
      rounded(g,[0,0,-z*.28],[x*.985,y,z*.44],rubber);rounded(g,[0,0,z*.14],[x,y*.986,z*.68],gold);
      rounded(g,[x*.491,0,.075*z],[.030*x,.76*y,.48*z],trim);
      for(const k of [-1,1]){
        mesh(g,cyl,optic,[x*.51,k*y*.16,z*.10],[z*.13,z*.057,z*.13]).rotation.z=Math.PI/2;
        rounded(g,[x*.508,k*y*.33,z*.11],[x*.011,y*.075,z*.075],lamp);
        for(const j of [-1,1])bolt(g,j*x*.40,k*y*.397,z*.473,Math.min(x,y)*.015);
        rounded(g,[-x*.04,k*y*.49,-z*.11],[x*.35,y*.026,z*.13],steel);
      }
    }
    const labelMat=new T.MeshStandardMaterial({map:tex.consignment,roughness:.74});
    function cargo(g,d){
      const [x,y,z]=d;rounded(g,[0,0,0],d,material("#be925c",.12,.63));
      for(const k of [-1,1]){rounded(g,[k*.32*x,0,0],[.026*x,y*1.007,z*1.008],trim);mesh(g,unit,steel,[0,k*y*.504,-z*.44],[x*.97,y*.013,z*.07]);}
      const label=mesh(g,unit,labelMat,[0,-y*.509,z*.065],[x*.36,y*.003,z*.37]);label.castShadow=false;
    }
    const vehicleG=new Map(),vehicleM=new Map(),baked=art.vehicle;
    function bakedPart(parent,id){
      if(!vehicleG.has(id)){
        const p=baked.geometry[id],g=new T.BufferGeometry();g.setAttribute("position",new T.Float32BufferAttribute(p.position,3));
        if(p.normal)g.setAttribute("normal",new T.Float32BufferAttribute(p.normal,3));
        if(p.uv)g.setAttribute("uv",new T.Float32BufferAttribute(p.uv,2));g.setIndex(p.index);if(!p.normal)g.computeVertexNormals();vehicleG.set(id,g);
      }
      const mid=baked.geometry[id].material;
      if(!vehicleM.has(mid)){
        const m=baked.materials[mid];vehicleM.set(mid,new T.MeshStandardMaterial({color:new T.Color(...m.color),
          emissive:new T.Color(...(m.emissive||[0,0,0])),metalness:m.metalness,roughness:m.roughness,map:m.map?tex[m.map]:null,side:m.doubleSided?T.DoubleSide:T.FrontSide}));
      }
      return mesh(parent,vehicleG.get(id),vehicleM.get(mid));
    }
    function wheel(parent,s){
      if(baked){const g=new T.Group();parent.add(g);g.scale.setScalar(s.radius/.08);
        const side=/right|_fr|_rr|_r$/.test(s.anchor+" "+s.name);
        for(const id of baked.profiles.low_centered[side?"wheel_fr":"wheel_fl"])bakedPart(g,id);
      }else mesh(parent,cyl,rubber,null,[s.radius,s.radius*.6,s.radius]);
    }
    let bounds=[],corners=[],contactSurfaces=[],patches=[],world,groups={},localGeos=[],blockers=[],record,index=-1,samples,stride,frame=0,size=[.64,.4,.14],scale=.64;
    let engineering=false,mode="follow",dist=1.5,az=-.85,el=.23,playing=false,ticket=0,startWall,startSim;
    const focus=V(),ray=new T.Raycaster();
    const artTools={T,mesh,rounded,material,unit,cyl};
    function drawShape(parent,s){
      const g=attached(parent,s.chain),name=s.name.toLowerCase(),d=s.size;
      const mat=material(s.color,.22,.51),floor=/^(ground|slab)$/.test(name);
      if(!engineering&&window.studioLeveling(g,s,artTools)){
        if(name==='contact_plate')g.traverse(o=>{if(o.isMesh)contactSurfaces.push(o);});
        return;
      }
      if(!engineering&&window.studioRoomHousing(g,s,artTools)){
        g.traverse(o=>{if(o.isMesh)blockers.push(o);});return;
      }
      if(!engineering&&window.buildStudioStation?.(g,s,artTools)){
        if(name==="post"||name==="bracket")g.traverse(o=>{if(o.isMesh)blockers.push(o);});
        return;
      }
      if(!engineering&&window.buildStudioScoutRig?.(g,s,artTools))return;
      if(s.type==="box"){
        if(floor){
          const geo=new T.BoxGeometry(...d),a=geo.attributes;for(let i=0;i<a.uv.count;i++)if(Math.abs(a.normal.getZ(i))>.9)a.uv.setXY(i,a.position.getX(i)/2.3,a.position.getY(i)/2.3);
          const surface=mesh(g,geo,engineering?mat:floorMat);surface.castShadow=false;contactSurfaces.push(surface);localGeos.push(geo);
        }else if(!engineering&&name==="shell"&&window.buildStudioScout)window.buildStudioScout(g,d,artTools);
        else if(!engineering&&(window.buildStudioArm?.(g,s,artTools)||window.studioMechanism(g,s,artTools)))return;
        else if(!engineering&&/^(shell|deck)$/.test(name)&&Math.max(...d)<1.5)chassis(g,d);
        else if(!engineering&&/cargo|secured_load|load_box|crate/.test(name))cargo(g,d);
        else{
          const detailed=!engineering&&s.anchor&&Math.min(...d)>.004&&Math.max(...d)<1.5;
          const m=detailed?rounded(g,[0,0,0],d,mat):mesh(g,unit,mat,null,d);
          if(/plateau|incline|descent|platform/.test(name))contactSurfaces.push(m);
          if((!s.anchor||/wall|mother|receiver|source|shelf/.test(s.anchor))&&Math.max(...d)>.1&&d[2]>.09)blockers.push(m);
          if(detailed&&/forearm|finger|lever|carriage|mast|pivot/.test(name)){
            for(const k of [-1,1])bolt(g,k*d[0]*.33,0,d[2]*.51,Math.min(d[0],d[1])*.15);
          }
        }
      }else if(s.type==="sphere"){
        if(!engineering&&/tire|wheel/.test(name))wheel(g,s);else mesh(g,ball,mat,null,[s.radius,s.radius,s.radius]);
      }else if(s.type==="cylinder")mesh(g,cyl,mat,null,[s.radius,s.length,s.radius]).rotation.x=Math.PI/2;
    }
    function canonical(){
      const covered=new Set();
      if(!baked||engineering)return covered;
      // Deck dimensions and visual origins determine compatibility, including forklift and scout carrier rigs.
      for(const anchor of ["base","mother"]){
        const deck=record.shapes.find(s=>s.anchor===anchor&&s.name==="deck");
        if(!deck || !groups[anchor] || deck.size.some((v,k)=>Math.abs(v-[.64,.4,.14][k])>1e-7)
            || Math.abs(deck.chain.at(-1)[2]-.19)>1e-7)continue;
        const load=record.shapes.find(s=>s.anchor===anchor&&s.name==="cargo"),center=load?.chain.at(-1);
        let profile="empty";
        if(center&&load.size.every((v,k)=>Math.abs(v-[.38,.25,.16][k])<1e-7)){
          for(const [key,y,z] of [["low_centered",0,.34],["raised_centered",0,.96],["raised_offset",-.13,.96]]){
            if(Math.abs(center[0])+Math.abs(center[1]-y)+Math.abs(center[2]-z)<1e-6)profile=key;
          }
        }
        for(const id of baked.profiles[profile].base)bakedPart(groups[anchor],id);
        covered.add(deck);if(profile!=="empty")covered.add(load);
        for(const name of record.links.filter(n=>n.startsWith("knuckle_")||n.startsWith("wheel_"))){
          if(!baked.profiles[profile][name])continue;
          for(const id of baked.profiles[profile][name])bakedPart(groups[name],id);
          for(const shape of record.shapes)if(shape.anchor===name)covered.add(shape);
        }
      }
      return covered;
    }
    function rebuild(){
      if(world)scene.remove(world);for(const p of patches)p.mesh.material.dispose();patches=[];contactSurfaces=[];for(const g of localGeos)g.dispose();localGeos=[];blockers=[];groups={};world=new T.Group();scene.add(world);
      for(const link of record.links){groups[link]=new T.Group();groups[link].userData.recordedLink=link;world.add(groups[link]);}
      const covered=canonical();for(const s of record.shapes)if(!covered.has(s))drawShape(groups[s.anchor]||world,s);
      ground.position.z=Math.min(-.12,...record.shapes.filter(s=>!s.anchor&&s.type==="box"&&s.size[0]>1).map(s=>s.chain.reduce((z,p)=>z+(p[2]||0),0)-s.size[2]/2-.012));
      hall.visible=ground.visible=!engineering;
      if(!engineering){
        const backdrop=window.studioRoom(world,record,artTools,ground.position.z);
        for(const group of backdrop.children.filter(o=>o.isGroup))
          group.traverse(o=>{if(o.isMesh)blockers.push(o);});
      }
      if(!engineering){
        for(const s of record.shapes.filter(s=>s.anchor&&s.type==="sphere"&&/tire|wheel/.test(s.name))){
          const center=attached(groups[s.anchor],s.chain),mat=new T.MeshBasicMaterial({map:patchTexture,transparent:true,depthWrite:false,toneMapped:false,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1});
          const patch=new T.Mesh(patchGeometry,mat);patch.userData.contactPatch=true;patch.renderOrder=1;world.add(patch);
          patches.push({center,mesh:patch,r:s.radius});
        }
      }
      const scout=record.anchor==="body"||record.anchor==="scout";
      bounds=record.shapes.filter(s=>s.anchor && (s.anchor===record.anchor ||
        (scout?/^(left|right|trim|forearm_|pad_|carriage_|left_lever|right_lever|specimen|wheel_[lr]$)/.test(s.anchor)
              :/^(knuckle_|wheel_|fork$|load$|front_axle|rear_axle)/.test(s.anchor)))).map(s=>{
        const m=new T.Matrix4();
        for(const p of s.chain)m.multiply(p.inverse?pm(p.inverse).invert():pm(p));
        const dim=s.size||[2*s.radius,2*s.radius,s.length||2*s.radius],points=[];
        for(const x of [-.5,.5])for(const y of [-.5,.5])for(const z of [-.5,.5])points.push(V(x*dim[0],y*dim[1],z*dim[2]).applyMatrix4(m));
        return {name:s.anchor,points};
      });
      seek(frame);
      if(!engineering&&record.anchor==="body")window.studioWheelMounts(world,groups.body,groups,artTools);
      dirty=true;
    }
    function draw(){
      if(!record||!samples||!dirty)return;dirty=false;
      const w=$("stage").clientWidth,h=$("stage").clientHeight;if(!w||!h)return;
      if(renderer.domElement.clientWidth!==w||renderer.domElement.width!==Math.floor(w*renderer.getPixelRatio())||camera.aspect!==w/h){
        renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();
      }
      const target=focus.clone(),offset=V(),right=V(),up=V(),direction=V();
      const heightTangent=Math.tan(camera.fov*Math.PI/360),widthTangent=heightTangent*camera.aspect;
      function fit(a,b){
        direction.set(Math.cos(a)*Math.cos(b),Math.sin(a)*Math.cos(b),Math.sin(b));right.set(-Math.sin(a),Math.cos(a),0);
        up.crossVectors(direction,right);
        let extent=0;
        for(const point of corners){offset.copy(point).sub(target);extent=Math.max(extent,offset.dot(direction)+
          Math.max(Math.abs(offset.dot(right))/widthTangent,Math.abs(offset.dot(up))/heightTangent));}
        return Math.max(dist,extent*(mode==="detail"?1.2:1.34));
      }
      let travel=fit(az,el);
      if(blockers.length){
        // Search nearby sightlines first. Zooming inside an obstacle can crop the working hands.
        let best=-1,chosen=null;
        for(const [da,de] of [[0,0],[.36,.12],[-.36,.12],[.7,.23],[-.7,.23],[1.25,.35],[-1.25,.35],[0,.75],[Math.PI,.4]]){
          const a=az+da,b=Math.min(1.49,el+de),wanted=fit(a,b);
          ray.set(target,direction);ray.far=wanted;const hit=ray.intersectObjects(blockers,false)[0];
          const free=hit?Math.max(.01,hit.distance-scale*.025):wanted;
          if(free/wanted>best){best=free/wanted;chosen=[a,b,free];}if(!hit)break;
        }
        fit(chosen[0],chosen[1]);travel=chosen[2];
      }
      camera.position.copy(target).addScaledVector(direction,travel);camera.position.z=Math.max(camera.position.z,ground.position.z+.006);camera.lookAt(target);
      sun.target.position.copy(target);sun.position.copy(target).add(V(2.6,-3.2,5.1));
      const range=mode==="overview"?4:Math.max(.34,scale*2.4),sc=sun.shadow.camera;
      sc.left=sc.bottom=-range;sc.right=sc.top=range;sc.near=.15;sc.far=13;sc.updateProjectionMatrix();sun.shadow.normalBias=scale*.0018;
      renderer.render(scene,camera);
    }
    function seek(i){
      if(!samples)return;frame=Math.min(record.count-1,Math.max(0,Math.round(i)));const base=frame*stride;
      record.links.forEach((link,k)=>{const g=groups[link];g.position.fromArray(samples,base+1+k*7);g.quaternion.fromArray(samples,base+4+k*7).normalize();});
      const body=groups[record.anchor];world.updateMatrixWorld(true);corners=[];
      for(const p of patches){
        const center=p.center.getWorldPosition(V());contactRay.set(center,down);contactRay.far=p.r*1.65;
        const hit=contactRay.intersectObjects(contactSurfaces,false)[0];p.mesh.visible=!!hit;
        if(hit){
          const normal=hit.face.normal.clone().transformDirection(hit.object.matrixWorld);
          p.mesh.position.copy(hit.point).addScaledVector(normal,p.r*.008);
          p.mesh.quaternion.setFromUnitVectors(V(0,0,1),normal);p.mesh.scale.set(p.r*2.5,p.r*2.5,1);
          p.mesh.material.opacity=Math.min(1,Math.max(0,(1.65-hit.distance/p.r)/.65));
        }
      }
      for(const part of bounds){
        const g=groups[part.name];
        if((part.name==="load"||part.name==="specimen")&&g.position.distanceTo(body.position)>Math.max(.24,4*scale))continue;
        for(const point of part.points)corners.push(point.clone().applyMatrix4(g.matrixWorld));
      }
      if(corners.length)new T.Box3().setFromPoints(corners).getCenter(focus);else focus.copy(body.position);
      $("frame").value=frame;$("time").textContent=samples[base].toFixed(3)+" s";$("stamp").textContent=samples[base].toFixed(2)+" / "+record.last.toFixed(2)+" s";
      $("position").textContent=body.position.toArray().map(n=>n.toFixed(3)).join("  ");dirty=true;draw();
    }
    function preset(k){
      mode=k;const scout=record.anchor==="scout"||record.anchor==="body";
      if(k==="overview"){az=-1.24;el=.86;dist=scout?1.1:Math.max(3.8,scale*5);}
      else if(k==="detail"){az=-.64;el=.195;dist=scale*(scout?2:1.78);}
      else {az=-.85;el=.31;dist=scale*(scout?2.55:2.8);}
      for(const name of ["follow","detail","overview"])$("camera-"+name).setAttribute("aria-pressed",String(k===name));dirty=true;draw();
    }
    function stop(){playing=false;$("play").textContent="▶ Play";$("play").setAttribute("aria-label","Play recording");}
    const option=(name,id)=>new Option(name,id);for(const f of new Set(cases.map(c=>c.family)))$("family").add(option(f,f));
    function list(){const menu=$("trial");menu.replaceChildren();cases.forEach((r,i)=>{if(r.family===$("family").value)menu.add(option(r.title,i));});}
    async function select(i){
      i=Number(i);if(!Number.isInteger(i)||!cases[i])throw Error("Unknown recording");const id=++ticket,next=cases[i];
      stop();$("notice").hidden=false;$("notice").textContent="Loading recorded geometry…";
      const bytes=await unpack(next.motion);if(ticket!==id)return;
      record=next;index=i;stride=1+7*record.links.length;samples=new Float32Array(bytes);
      if(samples.length!==record.count*stride)throw Error("Unexpected archive length");frame=0;
      const body=record.shapes.find(s=>s.anchor===record.anchor&&s.type==="box"&&/deck|shell|chassis/.test(s.name));
      size=body?.size||[.64,.4,.14];scale=Math.max(...size);
      $("family").value=record.family;list();$("trial").value=String(i);$("title").textContent=record.title;
      $("subtitle").textContent=record.family+"  /  Gazebo recording";$("links").textContent=String(record.links.length);
      $("source").textContent="results/"+record.directory;$("record-id").textContent=record.run;
      const src=Object.keys(record.inputs).find(n=>n.endsWith(".gz"));$("digest").textContent=src+" · SHA-256 "+record.inputs[src];
      $("analysis").href=record.analysis;$("frame").max=record.count-1;rebuild();preset("follow");$("notice").hidden=true;
      history.replaceState(null,"","#"+record.directory);return state();
    }
    function state(){return {index,family:record.family,title:record.title,frame,count:record.count,time:samples[frame*stride],
      position:groups[record.anchor].position.toArray(),links:record.links.length,triangles:renderer.info.render.triangles,
      drawCalls:renderer.info.render.calls,camera:mode,engineering,playing,renderWidth:renderer.domElement.width,renderHeight:renderer.domElement.height};}
    // The offline cinematic renderer consumes these same evaluated mesh transforms and lens.
    function capture(){
      dirty=true;draw();world.updateMatrixWorld(true);camera.updateMatrixWorld(true);
      const exportGeometry={},exportMaterials={},inlineTextures={},instances=[];
      world.traverse(obj=>{
        if(!obj.isMesh||!obj.visible||obj.userData.contactPatch)return;
        const g=obj.geometry,m=obj.material;if(Array.isArray(m))throw Error("Multi-material capture needs explicit groups");
        const gid="g"+g.id,mid="m"+m.id;
        if(!exportGeometry[gid]){
          const p=g.getAttribute("position"),n=g.getAttribute("normal"),uv=g.getAttribute("uv");
          exportGeometry[gid]={position:Array.from(p.array),normal:n?Array.from(n.array):null,uv:uv?Array.from(uv.array):null,
            index:g.index?Array.from(g.index.array):null};
        }
        let textureKey=Object.keys(tex).find(k=>m.map===tex[k])||null;
        if(!textureKey && m.map?.image instanceof HTMLCanvasElement){
          textureKey="local-"+m.map.id;if(!inlineTextures[textureKey])inlineTextures[textureKey]=m.map.image.toDataURL("image/png");
        }
        if(!exportMaterials[mid])exportMaterials[mid]={color:m.color.toArray(),metalness:m.metalness,roughness:m.roughness,
          emissive:m.emissive.toArray(),map:textureKey};
        let owner=obj.parent;while(owner&&!owner.userData.recordedLink)owner=owner.parent;
        instances.push({geometry:gid,material:mid,matrix:obj.matrixWorld.toArray(),link:owner?.userData.recordedLink||null});
      });
      const target=camera.position.clone().add(camera.getWorldDirection(V()));
      return {schema:"loadwise-studio-frame/1",caseIndex:index,directory:record.directory,run:record.run,frame,time:samples[frame*stride],
        inputs:record.inputs,eye:camera.position.toArray(),target:target.toArray(),verticalFov:camera.fov,aspect:camera.aspect,
        floorZ:ground.position.z,geometry:exportGeometry,materials:exportMaterials,inlineTextures,instances};
    }
    $("family").onchange=()=>{list();select($("trial").value);};$("trial").onchange=()=>select($("trial").value);
    $("engineering").onchange=e=>{engineering=e.target.checked;rebuild();};
    $("frame").oninput=e=>{stop();seek(+e.target.value);};
    for(const name of ["detail","follow","overview"])$("camera-"+name).onclick=()=>preset(name);
    $("play").onclick=()=>{if(playing){stop();return;}if(frame===record.count-1)seek(0);
      startWall=performance.now()/1000;startSim=samples[frame*stride];playing=true;$("play").textContent="Ⅱ Pause";$("play").setAttribute("aria-label","Pause recording");};
    let drag=null;const canvas=renderer.domElement;
    canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);};
    canvas.onpointermove=e=>{if(!drag)return;az-=.006*(e.clientX-drag[0]);el=Math.max(.04,Math.min(1.48,el+.006*(e.clientY-drag[1])));drag=[e.clientX,e.clientY];dirty=true;};
    canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;};
    canvas.addEventListener("wheel",e=>{e.preventDefault();dist=Math.max(scale*.64,Math.min(16,dist*Math.exp(Math.sign(e.deltaY)*.12)));dirty=true;},{passive:false});
    new ResizeObserver(()=>{dirty=true;draw();}).observe($("stage"));
    function tick(){
      if(playing){const t=startSim+performance.now()/1000-startWall;let i=frame;
        while(i+1<record.count&&samples[(i+1)*stride]<=t)i++;if(i!==frame)seek(i);if(i===record.count-1)stop();}
      draw();requestAnimationFrame(tick);
    }
    const initial=cases.findIndex(c=>c.directory===decodeURIComponent(location.hash.slice(1)));
    await select(Math.max(0,initial));window.studio={select,state,seek,camera:preset,capture,length:cases.length};tick();
  }catch(error){$("notice").hidden=false;$("notice").textContent="Vehicle view unavailable. "+error.message;console.error(error);}
})();
