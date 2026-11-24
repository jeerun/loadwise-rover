/* PBR presentation of the existing finite browser vehicle. Simulation coordinates remain metres, z-up. */
(() => {
  "use strict";
  const T=THREE,V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z),{terrain,clamp}=LoadWisePractice;
  function material(color,rough,metal=.05,options={}){return new T.MeshStandardMaterial({color,roughness:rough,metalness:metal,...options});}
  function canvasMap(size,paint){
    const c=document.createElement("canvas");c.width=c.height=size;paint(c.getContext("2d"),size);
    const t=new T.CanvasTexture(c);t.wrapS=t.wrapT=T.RepeatWrapping;t.colorSpace=T.SRGBColorSpace;t.anisotropy=8;return t;
  }
  function epoxy(){
    return canvasMap(512,(ctx,n)=>{
      let k=84861;const rnd=()=>((k=(Math.imul(k,1664525)+1013904223)>>>0)/4294967296);
      const img=ctx.createImageData(n,n);
      for(let y=0;y<n;y++)for(let x=0;x<n;x++){
        const i=(y*n+x)*4,shade=129+5*Math.sin(x*2*Math.PI/n)*Math.sin(y*4*Math.PI/n)+rnd()*13;
        img.data.set([shade,shade+4,shade+4,255],i);}
      ctx.putImageData(img,0,0);
      for(let i=0;i<100;i++){ctx.beginPath();const x=rnd()*n,y=rnd()*n;ctx.moveTo(x,y);ctx.lineTo(x+rnd()*12,y+rnd()*1.5);
        ctx.strokeStyle="rgba(57,63,62,.11)";ctx.lineWidth=.6;ctx.stroke();}
    });
  }
  function packingTexture(kind){
    return canvasMap(256,(ctx,n)=>{
      let seed=29011;const random=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
      ctx.fillStyle="#eeeae2";ctx.fillRect(0,0,n,n);
      for(let i=0;i<(kind==="wood"?1700:6500);i++){
        const v=random();ctx.fillStyle=v>.5?"rgba(90,70,49,.065)":"rgba(255,248,232,.20)";
        if(kind==="wood"){const x=random()*n,y=random()*n;ctx.fillRect(x,y,8+random()*100,.4+random());}
        else ctx.fillRect(random()*n,random()*n,.5+random()*2,.7+random());
      }
      if(kind==="wood")return;
      if(kind==="kraft"){
        const crease=ctx.createLinearGradient(0,0,0,n);crease.addColorStop(0,"rgba(110,88,63,.23)");
        crease.addColorStop(.025,"rgba(150,128,98,.05)");crease.addColorStop(.85,"rgba(109,92,64,.02)");
        crease.addColorStop(1,"rgba(100,81,58,.17)");ctx.fillStyle=crease;ctx.fillRect(0,0,n,n);
        ctx.strokeStyle="rgba(61,49,36,.45)";ctx.lineWidth=1;ctx.strokeRect(26,174,54,39);
        ctx.fillStyle="rgba(53,43,33,.68)";ctx.font="bold 24px Arial";ctx.fillText("↑ ↑",31,199);
        ctx.font="bold 8px monospace";ctx.fillText("THIS SIDE UP",28,208);return;
      }
      ctx.fillStyle="#373c3d";ctx.fillRect(15,18,220,7);ctx.font="bold 30px monospace";ctx.fillText("NF / 04",15,58);
      for(let i=0;i<4;i++)ctx.fillRect(17,73+i*13,138+(i*37)%76,3);
      let x=17;while(x<225){const width=1+Math.floor(random()*4);ctx.fillRect(x,137,width,63);x+=width+1+Math.floor(random()*3);}
      ctx.font="13px monospace";ctx.fillText("LOT  16  /  WH-4",18,223);
    });
  }
  function rawGeometry(data,first,count,matIndex=0,withGroups=false){
    const positions=[],normals=[],uv=[],colors=[],g=new T.BufferGeometry(),color=new T.Color();
    const bins=Array.from({length:5},()=>[]);
    for(let i=first;i<first+count;i+=3){
      const p=i*11,code=data[p+9],r=data[p+10];
      if(withGroups){
        const x=(data[p]+data[p+11]+data[p+22])/3,y=(data[p+1]+data[p+12]+data[p+23])/3;
        const top=Math.max(data[p+2],data[p+13],data[p+24]);
        const transferApron=Math.abs(y)<=3.13&&[4.9,8.85].some(station=>Math.abs(x-station)<.46);
        if(top>-.06 && (x< -2.5 || x<13.1&&Math.abs(y)>2.67&&!transferApron))continue;
      }
      const kind=code>=0?1:code===-2?2:code===-3?3:r<.43?4:0;
      bins[withGroups?kind:0].push(i,i+1,i+2);
    }
    for(let j=0;j<bins.length;j++){const from=positions.length/3;
      for(const i of bins[j]){
        const a=i*11;positions.push(data[a],data[a+1],data[a+2]);normals.push(data[a+3],data[a+4],data[a+5]);
        color.setRGB(data[a+6],data[a+7],data[a+8],T.SRGBColorSpace);
        if(j===2)color.setRGB(.67,.71,.72);colors.push(color.r,color.g,color.b);
        if(j===2)uv.push(data[a]/2.5,data[a+1]/2.5);else uv.push(data[a+9],data[a+10]);}
      if(withGroups&&bins[j].length)g.addGroup(from,bins[j].length,j);
    }
    g.setAttribute("position",new T.Float32BufferAttribute(positions,3));g.setAttribute("normal",new T.Float32BufferAttribute(normals,3));
    g.setAttribute("color",new T.Float32BufferAttribute(colors,3));g.setAttribute("uv",new T.Float32BufferAttribute(uv,2));return g;
  }
  function irradiance(renderer){
    const room=new T.Scene();room.background=new T.Color(.10,.13,.17);const center=V(0,0,0);
    for(const [x,y,z,w,h,intensity,hue] of [[-3,-3,4,5,2,4.7,[1,.95,.88]],[.8,4,1.4,5,1.8,3.2,[.77,.90,1]],
      [-4,1,2,.35,4,5,[.91,.96,1]],[3,-1,4,2.7,2.3,1.4,[1,.94,.82]],[0,0,5,4.5,.40,5,[1,1,1]]]){
      const light=new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({color:new T.Color(...hue).multiplyScalar(intensity),side:T.DoubleSide}));
      light.position.set(x,y,z);light.lookAt(center);room.add(light);}
    const gen=new T.PMREMGenerator(renderer),map=gen.fromScene(room,.04,.1,22);
    gen.dispose();room.traverse(m=>{if(m.isMesh){m.geometry.dispose();m.material.dispose();}});return map;
  }
  function contactMap(){
    const texture=canvasMap(128,(ctx,s)=>{
      ctx.clearRect(0,0,s,s);const g=ctx.createRadialGradient(s/2,s/2,2,s/2,s/2,s/2);
      g.addColorStop(0,"rgba(0,0,0,.63)");g.addColorStop(.38,"rgba(0,0,0,.37)");g.addColorStop(.73,"rgba(0,0,0,.12)");g.addColorStop(1,"rgba(0,0,0,0)");
      ctx.fillStyle=g;ctx.fillRect(0,0,s,s);});return texture;
  }
  // View-space obscurance adds local contact shade to wheel wells, fork rails and rack joints.
  // The daylight pass retains its directional shadow map. The display pass has no effect on physics.
  function ambientPass(renderer){
    if(!renderer.extensions.has("EXT_color_buffer_float"))return null;
    const target=new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType,depthBuffer:true,samples:2});
    target.depthTexture=new T.DepthTexture(1,1,T.UnsignedIntType);
    const uniforms={lit:{value:target.texture},depthScene:{value:target.depthTexture},invProjection:{value:new T.Matrix4()},
      projectionScale:{value:new T.Vector2()}};
    const mat=new T.ShaderMaterial({depthTest:false,depthWrite:false,uniforms,toneMapped:true,
      vertexShader:"varying vec2 coord; void main(){coord=uv;gl_Position=vec4(position.xy,0.,1.);}",
      fragmentShader:`varying vec2 coord;
      uniform sampler2D lit,depthScene;
      uniform mat4 invProjection;uniform vec2 projectionScale;
      vec3 viewPoint(vec2 uv,float d){
        vec4 p=invProjection*vec4(uv*2.-1.,d*2.-1.,1.);return p.xyz/p.w;
      }
      void main(){
        vec3 sceneColor=texture2D(lit,coord).rgb;
        float depth=texture2D(depthScene,coord).r;
        vec3 p=viewPoint(coord,depth);
        vec3 normal=normalize(cross(dFdx(p),dFdy(p)));
        float obscurance=0.;
        if(depth<.99995){
          const float radius=.12;
          vec2 texRadius=projectionScale*radius/max(.14,-p.z);
          float rotation=fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))*6.283185;
          for(int i=0;i<24;i++){
            float f=float(i)+.5,theta=f*2.3999632+rotation;
            vec2 uv=coord+texRadius*sqrt(f/24.)*vec2(cos(theta),sin(theta));
            vec3 delta=viewPoint(uv,texture2D(depthScene,uv).r)-p;
            float len=length(delta),weight=1.-smoothstep(.025,radius*1.8,len);
            obscurance+=max(0.,dot(normal,delta)-.003)*weight/max(len,.006);
          }
        }
        gl_FragColor=vec4(sceneColor*clamp(1.-obscurance*.10,.59,1.),1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`});
    const quad=new T.Mesh(new T.PlaneGeometry(2,2),mat);quad.frustumCulled=false;
    const scene=new T.Scene(),camera=new T.Camera();scene.add(quad);
    return {target,render(world,lens){
      if(target.width!==renderer.domElement.width||target.height!==renderer.domElement.height)
        target.setSize(renderer.domElement.width,renderer.domElement.height);
      uniforms.invProjection.value.copy(lens.projectionMatrixInverse);
      uniforms.projectionScale.value.set(lens.projectionMatrix.elements[0]*.5,lens.projectionMatrix.elements[5]*.5);
      renderer.setRenderTarget(target);renderer.render(world,lens);renderer.setRenderTarget(null);renderer.render(scene,camera);
    }};
  }
  class ProductRenderer{
    constructor(canvas,context){
      this.canvas=canvas;this.engine=new T.WebGLRenderer({canvas,context,alpha:false,antialias:true,powerPreference:"high-performance"});
      const r=this.engine;this.gl=r.getContext();this.pipeline="Three r160 / physical materials / filtered environment";
      r.outputColorSpace=T.SRGBColorSpace;r.toneMapping=T.ACESFilmicToneMapping;r.toneMappingExposure=1.00;
      r.shadowMap.enabled=true;r.shadowMap.type=T.PCFSoftShadowMap;
      this.scene=new T.Scene();this.scene.background=new T.Color(0xb5c8d1);this.scene.fog=new T.FogExp2(0xc3d1d6,.016);
      const rig=JSON.parse(document.getElementById("drive-rig").textContent);
      this.env=irradiance(r);this.scene.environment=this.env.texture;
      this.camera=new T.PerspectiveCamera(53,1,.018,95);this.camera.up.set(0,0,1);
      this.obscurance=ambientPass(r);
      this.scene.add(new T.HemisphereLight(0xf1f7ff,0x8e806c,1.01));
      const sun=new T.DirectionalLight(0xffedcf,2.75);sun.castShadow=true;sun.shadow.mapSize.set(2048,2048);
      Object.assign(sun.shadow.camera,{left:-5,right:5,bottom:-4,top:4,near:.35,far:28});sun.shadow.camera.updateProjectionMatrix();
      sun.shadow.normalBias=.004;sun.shadow.bias=-.00012;this.sun=sun;this.scene.add(sun,sun.target);
      const fill=new T.DirectionalLight(0xacc8ee,.40);fill.position.set(4,6,3);this.scene.add(fill);
      const yard=LoadWisePracticeGeometry.yard();this.yard={n:yard.data.length/11};this.features=yard.features;
      const atlas=new T.CanvasTexture(LoadWisePracticeGeometry.atlasCanvas());atlas.flipY=false;
      atlas.colorSpace=T.SRGBColorSpace;atlas.anisotropy=8;const floor=epoxy();
      const solids=material(0xffffff,.7,.13,{vertexColors:true,side:T.DoubleSide});
      const materials=[solids,material(0xffffff,.63,.05,{map:atlas,side:T.DoubleSide}),
        material(0xffffff,.67,.13,{vertexColors:true,map:floor,side:T.DoubleSide}),material(0xffffff,.91,.0,{vertexColors:true,side:T.DoubleSide}),
        material(0xffffff,.35,.64,{vertexColors:true,side:T.DoubleSide})];
      this.stage=new T.Mesh(rawGeometry(yard.data,0,this.yard.n,0,true),materials);
      this.stage.castShadow=this.stage.receiveShadow=true;this.scene.add(this.stage);
      this.yard.n=this.stage.geometry.attributes.position.count;
      const hall=new T.Group(),matrix=new T.Object3D(),unit=new T.BoxGeometry(1,1,1);hall.position.set(4,-1.53,-.061);
      const packaging={kraft:packingTexture("kraft"),wood:packingTexture("wood"),label:packingTexture("label")};
      for(const [name,instances] of Object.entries(rig.batches)){
        const [color,metalness,roughness]=rig.finishes[name];
        const finish=material(new T.Color(...color.slice(0,3)),roughness,metalness);
        const texture=name.startsWith("Kraft")?packaging.kraft:name.startsWith("Wood")?packaging.wood:name==="Label"?packaging.label:null;
        if(texture){finish.map=texture;finish.bumpMap=texture;finish.bumpScale=name==="Label"?.00008:.0004;}
        if(name==="LightFace"){finish.emissive.setHex(0xffefc9);finish.emissiveIntensity=.9;}
        const mesh=new T.InstancedMesh(unit,finish,instances.length);
        instances.forEach((row,index)=>{matrix.position.fromArray(row);matrix.scale.fromArray(row,3);
          matrix.quaternion.fromArray(row,6).normalize();matrix.updateMatrix();mesh.setMatrixAt(index,matrix.matrix);});
        mesh.castShadow=mesh.receiveShadow=true;hall.add(mesh);this.yard.n+=36*instances.length;
      }
      this.scene.add(hall);this.yard.n+=3*LoadWiseDriveDepot.build(this.scene);
      this.probes=new T.Group();this.probes.visible=false;this.scene.add(this.probes);
      for(const [i,f] of this.features.entries()){
        const color=new T.Color((i+1)/255,0,0);
        const m=new T.Mesh(rawGeometry(yard.data,f.first,f.count),new T.MeshBasicMaterial({color,toneMapped:false,
          side:T.DoubleSide,polygonOffset:true,polygonOffsetFactor:-.1,polygonOffsetUnits:-.1}));
        m.renderOrder=100;this.probes.add(m);}
      this.carrier=LoadWiseCarrierArt.vehicle(rig);this.scene.add(this.carrier.group);
      this.pipeline+=" / articulated USD chassis";
      if(this.obscurance)this.pipeline+=" / screen-space contact shade";
      this.rigStats={links:Object.keys(rig.links).length,meshBatches:Object.keys(rig.geometry).length,
        parts:Object.values(rig.parts).reduce((s,arr)=>s+arr.length,0),warehouseInstances:Object.values(rig.batches).reduce((s,arr)=>s+arr.length,0)};
      this.guard={n:this.carrier.hubs[0].hub.children.filter(m=>m.isMesh).reduce((c,m)=>c+(m.geometry.index?.count||0),0)};
      const texture=contactMap();this.contacts=[];const plane=new T.PlaneGeometry(1,1);this.contactTexture=texture;
      for(const [width,height] of [[.96,.57],[.19,.11],[.19,.11],[.19,.11],[.19,.11]]){
        const flat=new T.Mesh(plane,new T.MeshBasicMaterial({map:texture,transparent:true,depthWrite:false,toneMapped:false,color:0x35322b}));
        flat.scale.set(width,height,1);this.scene.add(flat);this.contacts.push(flat);}
      this.carts=new Map();this.cartMaterial=solids;this.shadowOK=true;
      this.suspensions=[];const shaft=material(0xa9b6b9,.25,.86),sleeve=material(0x353c42,.34,.67);
      for(let i=0;i<4;i++){
        const pair=[new T.Mesh(new T.CylinderGeometry(.009,.009,1,12),shaft),new T.Mesh(new T.CylinderGeometry(.015,.014,1,16),sleeve)];
        for(const m of pair){m.castShadow=m.receiveShadow=true;this.scene.add(m);}this.suspensions.push(pair);}
      this.feedback=new T.Group();const line=(c,w)=>new T.LineSegments(new T.BufferGeometry(),new T.LineBasicMaterial({color:c,linewidth:w}));
      this.path=line(0x53998b,1);this.trafficPath=line(0xf1a649,1);this.feedback.add(this.path,this.trafficPath);this.scene.add(this.feedback);
      this.keyBlack=new T.MeshBasicMaterial({color:0x000000,side:T.DoubleSide,toneMapped:false});
      this.actorGeometry=new Map();this.lastEye=null;
    }
    cameraPose(run,cam,carts){
      const detail=cam.mode==="Detail",orbit=cam.mode==="Orbit",angle=run.yaw+cam.pan,root=this.carrier.body;
      root.updateWorldMatrix(true,false);
      let eye,at,fov;
      if(cam.mode==="Cockpit"){
        // Mast camera is immediately forward of the upper crossbar, directly above the actual load.
        eye=root.localToWorld(V(.303,0,.574));const pitch=cam.tilt-.07;
        at=eye.clone().add(V(Math.cos(angle)*Math.cos(pitch),Math.sin(angle)*Math.cos(pitch),Math.sin(pitch)));fov=65;
      }else if(cam.mode==="Traffic"&&carts?.length){
        const view=LoadWiseTraffic.trafficCamera(carts,run,cam);eye=V(...view.eye);at=V(...view.at);fov=47;
      }else{
        const a=angle+(detail?2.30:orbit?.85:.43),d=cam.distance*(orbit?1.12:1),e=clamp(cam.tilt+(detail?.25:orbit?.49:.35),.10,1.42);
        // Detail targets the product in identical world framing to the prior comparison screenshot.
        const close=detail?clamp((1.88-d)/.55,0,1):0;
        at=V(run.x,run.y,run.bodyZ).add(V(detail?.083:orbit?.05:.38,0,detail?.17-.16*close:.13).applyAxisAngle(V(0,0,1),run.yaw));
        eye=at.clone().add(V(-d*Math.cos(e)*Math.cos(a),-d*Math.cos(e)*Math.sin(a),d*Math.sin(e)));fov=(detail?.83:1.05)*180/Math.PI;
        eye.z=Math.max(LoadWisePractice.terrain(eye.x)+.115,eye.z);
      }
      const side=at.clone().sub(eye).cross(V(0,0,1)).normalize().multiplyScalar(cam.slide);
      eye.add(side);at.add(side);this.camera.position.copy(eye);this.camera.lookAt(at);this.camera.fov=fov;
      this.camera.updateProjectionMatrix();this.camera.updateMatrixWorld();this.lastEye=eye.toArray();
    }
    actor(cart){
      if(!this.carts.has(cart.id)){
        const drawing=LoadWiseCarrierArt.shuttle(cart.id,LoadWiseTraffic.cartSpec);
        this.rigStats.trafficBumperRadiusM=LoadWiseTraffic.cartSpec.bumperRadius;
        this.rigStats.trafficMeshRadiusM=drawing.outsideRadius;
        drawing.patch=new T.Mesh(new T.PlaneGeometry(.47,.47),new T.MeshBasicMaterial({map:this.contactTexture,
          transparent:true,depthWrite:false,toneMapped:false,color:0x242925,polygonOffset:true,polygonOffsetFactor:-1}));
        this.scene.add(drawing.patch);this.contacts.push(drawing.patch);
        this.scene.add(drawing.group);this.carts.set(cart.id,drawing);
      }
      const {group,axles,patch}=this.carts.get(cart.id),floor=LoadWiseTraffic.floorPose(cart);
      group.visible=true;group.position.set(cart.x,cart.y,floor.z);group.rotation.order="ZYX";
      group.rotation.set(floor.roll,floor.pitch,cart.yaw);
      patch.position.copy(group.position);patch.position.z+=.004;patch.quaternion.copy(group.quaternion);
      for(const wheel of axles)wheel.rotation.y=cart.wheelAngle;
    }
    trajectory(line,paths){
      const coords=[];
      for(const points of paths)for(let i=1;i<points.length;i+=2)for(const pt of [points[i-1],points[i]])coords.push(pt[0],pt[1],terrain(pt[0])+.015);
      const geometry=new T.BufferGeometry();geometry.setAttribute("position",new T.Float32BufferAttribute(coords,3));line.geometry.dispose();line.geometry=geometry;
    }
    render(run,cam,carts,assist){
      const width=this.canvas.clientWidth,height=this.canvas.clientHeight,r=this.engine;if(!width||!height)return;
      const dpr=Math.min(Math.max(1.20,window.devicePixelRatio||1),2,Math.sqrt(3840*2160/(width*height)));
      if(this.canvas.width!==Math.floor(width*dpr)||this.canvas.height!==Math.floor(height*dpr)){
        r.setPixelRatio(dpr);r.setSize(width,height,false);this.camera.aspect=width/height;}
      const body=this.carrier.body;body.rotation.order="ZYX";body.rotation.set(0,-run.pitch,run.yaw);
      const up=V(0,0,-.30).applyQuaternion(body.quaternion);body.position.set(run.x,run.y,run.bodyZ).add(up);body.updateWorldMatrix(true,false);
      this.carrier.status.material.emissive.setHex(run.contactFlash>0?0xff3022:assist?0x78dc9c:0xdc7c14);
      this.contacts[0].rotation.z=run.yaw;this.contacts[0].position.set(run.x,run.y,terrain(run.x)+.004);
      for(const [i,{axle,side,hub,spin}] of this.carrier.hubs.entries()){
        const offset=V(axle*.34,side*.22,0).applyAxisAngle(V(0,0,1),run.yaw);
        hub.position.set(run.x+offset.x,run.y+offset.y,terrain(run.x+offset.x)+.080);hub.rotation.z=run.yaw+(axle>0?run.steer:0);
        spin.rotation.y=run.wheel;
        const patch=this.contacts[i+1];patch.position.set(hub.position.x,hub.position.y,terrain(hub.position.x)+.005);patch.rotation.z=hub.rotation.z;
        const mount=body.localToWorld(V(axle*.258,side*.158,.205)),end=hub.localToWorld(V(0,-side*.045,.015)),mid=mount.clone().lerp(end,.48);
        for(const [n,[a,b]] of [[mid,end],[mount,mid]].entries()){const m=this.suspensions[i][n],v=b.clone().sub(a);m.position.copy(a).lerp(b,.5);m.scale.y=v.length();m.quaternion.setFromUnitVectors(V(0,1,0),v.normalize());}
      }
      for(const drawing of this.carts.values())drawing.group.visible=false;
      for(const p of carts?.carts||[])if(Number.isFinite(p.x+p.y))this.actor(p);
      this.feedback.visible=assist;if(assist){this.trajectory(this.path,[carts?.path||[]]);this.trajectory(this.trafficPath,(carts?.tracks||[]).map(t=>t.forecast||[]));}
      this.sun.position.set(run.x-4.8,run.y-5.7,7.9);this.sun.target.position.set(run.x,run.y,.12);
      this.cameraPose(run,cam,carts?.carts);
      // Narrow phone layouts keep PBR and directional/contact shadows at a lower fill cost.
      if(this.obscurance&&width>=700)this.obscurance.render(this.scene,this.camera);else r.render(this.scene,this.camera);
    }
    probeScene(){
      const r=this.engine,w=384,h=Math.round(w*this.canvas.height/this.canvas.width),rt=new T.WebGLRenderTarget(w,h);
      const prior=this.scene.background,oldTone=r.toneMapping,oldShadow=r.shadowMap.enabled,saved=[];
      this.scene.background=new T.Color(0);r.toneMapping=T.NoToneMapping;r.shadowMap.enabled=false;
      this.scene.traverse(o=>{if(!(o.isMesh||o.isLine)||o.parent===this.probes)return;
        saved.push([o,o.material,o.visible]);if(o.isLine||this.contacts.includes(o))o.visible=false;else o.material=this.keyBlack;});
      r.setRenderTarget(rt);this.probes.visible=true;r.render(this.scene,this.camera);
      const bytes=new Uint8Array(w*h*4);r.readRenderTargetPixels(rt,0,0,w,h,bytes);
      this.probes.visible=false;r.setRenderTarget(null);rt.dispose();
      for(const [o,mat,vis] of saved){o.material=mat;o.visible=vis;}this.scene.background=prior;r.toneMapping=oldTone;r.shadowMap.enabled=oldShadow;
      const features=this.features.map(f=>({name:f.name,bounds_m:f.bounds,triangles:f.count/3,visible_pixels:0,u:0,v:0}));
      for(let i=0;i<w*h;i++){const f=features[bytes[i*4]-1];if(f){f.u+=i%w+.5;f.v+=h-Math.floor(i/w)-.5;f.visible_pixels++;}}
      for(const f of features){f.u=f.visible_pixels?f.u/f.visible_pixels:null;f.v=f.visible_pixels?f.v/f.visible_pixels:null;}
      return {size:[w,h],camera_m:this.lastEye,features};
    }
  }
  window.LoadWiseProductRenderer=ProductRenderer;
})();
