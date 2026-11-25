/* Calibrated static RTX set plus a live articulated carrier. Depth is camera-forward metres. */
function createSquareDriveCamera({T,renderer,world,rig,shipping,shoot,baseURL,marker}){
  const inactive={ready:false,render:()=>false,reset(){},dispose(){}};
  const ids=["start","gate","dock"];
  if(!shoot||!baseURL||!ids.every(id=>shoot.views?.[id])||
     !renderer.capabilities.isWebGL2&&!renderer.extensions.has("EXT_frag_depth"))return inactive;
  const dir=new URL(baseURL.endsWith("/")?baseURL:baseURL+"/",document.baseURI);
  const path=name=>new URL(name,dir).href;
  const frames=ids.map(id=>{
    const v=shoot.views[id],lens=new T.PerspectiveCamera(v.vertical_fov_deg,v.width/v.height,...v.clip_m);
    lens.up.fromArray(v.up||[0,0,1]);lens.position.fromArray(v.eye_m);lens.lookAt(...v.aim_m);lens.updateMatrixWorld(true);
    return {id,v,lens,center:v.station_x_m,color:null,depth:null,promise:null,error:null};
  });
  const actorScene=new T.Scene(),stillScene=new T.Scene(),screenCam=new T.Camera();
  const actor=rig.clone(true);actor.visible=true;actor.name="Photographic practice / live articulated carrier";actorScene.add(actor);
  const goal=marker?.clone(true);if(goal)actorScene.add(goal);
  const bounds=new T.Box3(),localBounds=new T.Box3(),matrix=new T.Matrix4(),local=new T.Matrix4();
  // The renderer follows the rigid link transforms already applied by the driving model.
  // The footprint shades are optical effects and do not enlarge the framing envelope.
  rig.updateWorldMatrix(true,true);const inverse=rig.matrixWorld.clone().invert();
  rig.traverse(obj=>{
    if(!obj.isMesh||obj.material.transparent||obj.geometry.type==="PlaneGeometry")return;
    const geom=obj.geometry;if(!geom.boundingBox)geom.computeBoundingBox();matrix.multiplyMatrices(inverse,obj.matrixWorld);
    if(obj.isInstancedMesh){
      for(let i=0;i<obj.count;i++){obj.getMatrixAt(i,local);bounds.union(localBounds.copy(geom.boundingBox).applyMatrix4(local).applyMatrix4(matrix));}
    }else bounds.union(localBounds.copy(geom.boundingBox).applyMatrix4(matrix));
  });
  if(bounds.isEmpty()){bounds.min.set(-.50,-.36,0);bounds.max.set(.50,.36,.86);}
  const corners=[];
  for(const x of [bounds.min.x,bounds.max.x])for(const y of [bounds.min.y,bounds.max.y])for(const z of [bounds.min.z,bounds.max.z])corners.push(new T.Vector3(x,y,z));
  const floor=new T.Mesh(new T.PlaneGeometry(24,12),new T.ShadowMaterial({color:0x252623,opacity:.35,depthWrite:false}));
  floor.receiveShadow=true;floor.position.set(frames[1].center,shoot.views.gate.aim_m[1],.003);actorScene.add(floor);
  actorScene.environment=world.environment;
  const sky=new T.HemisphereLight(0xe4ece9,0x706355,.42);actorScene.add(sky);
  const softbox=new T.DirectionalLight(0xffeed8,2.00),edge=new T.DirectionalLight(0xc3dbed,.74);
  softbox.castShadow=true;softbox.shadow.mapSize.set(1024,1024);
  Object.assign(softbox.shadow.camera,{left:-2.0,right:2.0,top:2.0,bottom:-2.0,near:.25,far:14});
  softbox.shadow.camera.updateProjectionMatrix();softbox.shadow.bias=-.00012;softbox.shadow.normalBias=.003;
  actorScene.add(softbox,softbox.target,edge,edge.target);
  // The JPEG stores the final display transform. Sampling it without a second ACES/sRGB pass
  // preserves the photographer's exposure and color exactly. Depth occludes subsequent live draws.
  const shader=new T.ShaderMaterial({
    uniforms:{image:{value:null},depthMM:{value:null},region:{value:new T.Vector4(0,0,1,1)},clip:{value:new T.Vector2(.045,350)}},
    extensions:{fragDepth:true},toneMapped:false,depthTest:true,depthWrite:true,depthFunc:T.AlwaysDepth,
    vertexShader:"varying vec2 uvFilm; void main(){uvFilm=uv;gl_Position=vec4(position.xy,0.0,1.0);}",
    fragmentShader:`varying vec2 uvFilm;uniform sampler2D image;uniform sampler2D depthMM;uniform vec4 region;uniform vec2 clip;
      void main(){vec2 uv=region.xy+uvFilm*region.zw;vec2 rg=floor(texture2D(depthMM,uv).rg*255.0+0.5);
        float d=256.0*rg.x+rg.y, nearZ=clip.x, farZ=clip.y;
        float z=d*.001+.00075;
        gl_FragDepthEXT=(d<1.0||d>=65535.0)?1.0:clamp(farZ/(farZ-nearZ)-farZ*nearZ/((farZ-nearZ)*z),0.0,1.0);
        gl_FragColor=vec4(texture2D(image,uv).rgb,1.0);
      }`
  });
  const plate=new T.Mesh(new T.PlaneGeometry(2,2),shader);plate.frustumCulled=false;stillScene.add(plate);
  let disposed=false,current=-1,requested=-1,environment=null,envPending=null,lastWindow=null,rendered=0,envError=null;
  let subjectPending=null,subjectReady=false,subjectError=null,subjectMix=1;
  const registrations=[],subjectTextures=[],subjectMaterials=[];
  const scripts=new Map();
  function fileAssets(id){
    if(window.squareDrivePlates?.[id])return Promise.resolve(window.squareDrivePlates[id]);
    if(!scripts.has(id))scripts.set(id,new Promise((resolve,reject)=>{
      const script=document.createElement("script");script.src=path(id+"-assets.js");
      script.onload=()=>{script.remove();const v=window.squareDrivePlates?.[id];if(v)resolve(v);else reject(Error("Incomplete photographic asset: "+id));};
      script.onerror=()=>{script.remove();reject(Error("Photographic asset unavailable: "+id));};document.head.append(script);
    }));
    return scripts.get(id);
  }
  function environmentMap(){
    if(envPending)return;
    envPending=(async()=>{
      let buf;
      if(location.protocol==="file:"){
        const {hdr}=await fileAssets("environment");
        const payload=hdr.slice(hdr.indexOf(",")+1);buf=Uint8Array.from(atob(payload),c=>c.charCodeAt(0)).buffer;
      }else{
        const response=await fetch(path(shoot.environment?.file||"square-drive.hdr"));
        if(!response.ok)throw Error("Environment unavailable");buf=await response.arrayBuffer();
      }
      const decoded=factoryHDRLoader().parse(buf);if(disposed)return;
      environment=new T.DataTexture(decoded.data,decoded.width,decoded.height,T.RGBAFormat,decoded.type);
      environment.mapping=T.EquirectangularReflectionMapping;environment.colorSpace=T.LinearSRGBColorSpace;
      environment.flipY=true;environment.minFilter=T.LinearFilter;environment.magFilter=T.LinearFilter;
      environment.generateMipmaps=false;environment.needsUpdate=true;actorScene.environment=environment;
    })().catch(e=>{envError=String(e);});
  }
  function load(index){
    const frame=frames[index];if(frame.promise)return frame.promise;
    frame.promise=(async()=>{
      const files=location.protocol==="file:"?await fileAssets(frame.id):{color:path(frame.v.file),depth:path(frame.v.depth_file)};
      const loader=new T.TextureLoader();const [color,depth]=await Promise.all([loader.loadAsync(files.color),loader.loadAsync(files.depth)]);
      if(disposed){color.dispose();depth.dispose();return;}
      if([color,depth].some(tex=>tex.image.naturalWidth!==frame.v.width||tex.image.naturalHeight!==frame.v.height)){
        color.dispose();depth.dispose();throw Error("Plate and camera dimensions differ");
      }
      color.colorSpace=T.NoColorSpace;depth.colorSpace=T.NoColorSpace;
      depth.minFilter=depth.magFilter=T.NearestFilter;depth.generateMipmaps=false;
      color.minFilter=T.LinearMipmapLinearFilter;color.magFilter=T.LinearFilter;
      frame.color=color;frame.depth=depth;
    })().catch(error=>{frame.error=String(error);});
    return frame.promise;
  }
  // Apply the measured reflected color only to mesh fragments proven visible in the
  // original carrier photograph. Every link has its own source and present rigid pose.
  function loadSubject(){
    if(subjectPending)return;
    const source=shoot.original_native_carrier||{};
    subjectPending=(async()=>{
      const files=location.protocol==="file:"?await fileAssets("subject"):{
        color:path("../isaac/carrier.jpg"),depth:path(shoot.reference_car.depth_file),mask:path(shoot.reference_car.mask_file)};
      const loader=new T.TextureLoader(),maps=await Promise.all([files.color,files.depth,files.mask].map(f=>loader.loadAsync(f)));
      if(disposed){maps.forEach(m=>m.dispose());return;}
      subjectTextures.push(...maps);const [color,depth,mask]=maps,gate=frames[1],s=gate.v;
      if(color.image.naturalWidth!==3840||color.image.naturalHeight!==2160||
         [depth,mask].some(m=>m.image.naturalWidth!==s.width||m.image.naturalHeight!==s.height))throw Error("Subject calibration image dimensions differ");
      for(const tex of maps)tex.colorSpace=T.NoColorSpace;
      for(const tex of [depth,mask]){tex.minFilter=tex.magFilter=T.NearestFilter;tex.generateMipmaps=false;}
      const records=shipping.runs[0].poses,shutter=records.frames.find(f=>f.tick===(source.tick??528));
      if(!shutter||shutter.poses.rover.length!==records.link_order.rover.length)throw Error("Missing carrier reference pose");
      const full=gate.lens.clone();full.clearViewOffset();full.aspect=s.width/s.height;full.updateProjectionMatrix();full.updateMatrixWorld(true);
      const viewProjection=new T.Matrix4().multiplyMatrices(full.projectionMatrix,full.matrixWorldInverse);
      const one=new T.Vector3(1,1,1);
      for(const [i,pose] of shutter.poses.rover.entries()){
        const link=actor.children[i];if(!link)throw Error("Missing live optical link");
        const ref=new T.Matrix4().compose(new T.Vector3(...pose.slice(0,3)),new T.Quaternion(...pose.slice(3)),one);
        const reg={link,refPV:new T.Matrix4().multiplyMatrices(viewProjection,ref),
          refEyeLocal:full.position.clone().applyMatrix4(ref.clone().invert()),matrix:{value:new T.Matrix4()},eye:{value:new T.Vector3()},
          mix:{value:subjectMix}};
        registrations.push(reg);
        const materialCache=new Map();
        function finish(original){
          if(!original.isMeshStandardMaterial||original.transparent)return original;
          if(materialCache.has(original))return materialCache.get(original);
          const m=original.clone(),previous=original.onBeforeCompile;
          m.name=original.name+" / registered finish";
          m.onBeforeCompile=(program,...rest)=>{
            previous.call(m,program,...rest);
            Object.assign(program.uniforms,{sqSourcePV:reg.matrix,sqReferenceEye:reg.eye,
              sqSourceColor:{value:color},sqSourceDepth:{value:depth},sqSourceMask:{value:mask},sqPhotometry:reg.mix});
            program.vertexShader="uniform mat4 sqSourcePV;varying vec4 sqUv;varying vec3 sqWorld;\n"+program.vertexShader;
            program.vertexShader=program.vertexShader.replace("#include <worldpos_vertex>",`#include <worldpos_vertex>
              vec4 sqLocal=vec4(transformed,1.0);
              #ifdef USE_INSTANCING
                sqLocal=instanceMatrix*sqLocal;
              #endif
              sqWorld=(modelMatrix*sqLocal).xyz;
              sqUv=sqSourcePV*vec4(sqWorld,1.0);`);
            program.fragmentShader=`uniform sampler2D sqSourceColor,sqSourceDepth,sqSourceMask;
              uniform vec3 sqReferenceEye;uniform float sqPhotometry;varying vec4 sqUv;varying vec3 sqWorld;
              float sqMetric(vec2 p){vec2 rg=floor(texture2D(sqSourceDepth,p).rg*255.0+0.5);return dot(rg,vec2(256.,1.))*.001;}
              \n`+program.fragmentShader;
            program.fragmentShader=program.fragmentShader.replace("#include <colorspace_fragment>",`#include <colorspace_fragment>
              vec2 sqCoord=sqUv.xy/sqUv.w*.5+.5;
              if(sqUv.w>0.0&&all(greaterThan(sqCoord,vec2(.001)))&&all(lessThan(sqCoord,vec2(.999)))){
                vec3 sqR=normalize(sqReferenceEye-sqWorld),sqV=normalize(cameraPosition-sqWorld);
                float sqAngle=smoothstep(.72,.965,dot(sqR,sqV));
                float sqFace=smoothstep(.07,.35,dot(normalize(mat3(viewMatrix)*sqR),normal));
                float sqSil=texture2D(sqSourceMask,sqCoord).r;
                vec2 sqStep=vec2(1.0/${s.width.toFixed(1)},1.0/${s.height.toFixed(1)});
                sqSil=min(sqSil,min(texture2D(sqSourceMask,sqCoord+sqStep).r,texture2D(sqSourceMask,sqCoord-sqStep).r));
                float sqDz=abs(sqMetric(sqCoord)-sqUv.w);
                float sqVisible=(1.0-smoothstep(.0045,.018,sqDz))*smoothstep(.90,.99,sqSil);
                gl_FragColor.rgb=mix(gl_FragColor.rgb,texture2D(sqSourceColor,sqCoord).rgb,.94*sqPhotometry*sqVisible*sqFace*sqAngle);
              }`);
          };
          const key=original.customProgramCacheKey();m.customProgramCacheKey=()=>key+"_surveyed_carrier_subject_v1";
          materialCache.set(original,m);subjectMaterials.push(m);return m;
        }
        link.traverse(o=>{if(o.isMesh)o.material=Array.isArray(o.material)?o.material.map(finish):finish(o.material);});
      }
      subjectReady=true;
    })().catch(e=>{subjectError=String(e);});
  }
  const tmp=new T.Vector3(),size=new T.Vector2(),vp=new T.Vector4(),scissor=new T.Vector4(),clear=new T.Color();
  function coverage(f){
    const lens=f.lens;lens.clearViewOffset();lens.aspect=f.v.width/f.v.height;lens.updateProjectionMatrix();
    let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity,behind=false;
    for(const p of corners){
      tmp.copy(p).applyMatrix4(rig.matrixWorld).applyMatrix4(lens.matrixWorldInverse);
      if(tmp.z>=-lens.near){behind=true;continue;}
      tmp.applyMatrix4(lens.projectionMatrix);
      const u=(tmp.x+1)*.5,v=(1-tmp.y)*.5;
      left=Math.min(left,u);right=Math.max(right,u);top=Math.min(top,v);bottom=Math.max(bottom,v);
    }
    const overflow=Math.max(0,.015-left,right-.985,.015-top,bottom-.985);
    return {left,right,top,bottom,height:bottom-top,width:right-left,overflow:behind?5:overflow};
  }
  function synchronized(){
    actor.position.copy(rig.position);actor.quaternion.copy(rig.quaternion);actor.scale.copy(rig.scale);
    // The nine link roots carry all steering and wheel spin. Their children are local, static optical fittings.
    for(let i=0;i<rig.children.length;i++){
      const src=rig.children[i],dst=actor.children[i];if(!dst)continue;
      dst.position.copy(src.position);dst.quaternion.copy(src.quaternion);dst.scale.copy(src.scale);dst.visible=src.visible;
    }
    if(goal){goal.position.copy(marker.position);goal.quaternion.copy(marker.quaternion);goal.visible=marker.visible;}
    actor.updateWorldMatrix(true,true);
    for(const reg of registrations){
      reg.matrix.value.copy(reg.link.matrixWorld).invert().premultiply(reg.refPV);
      reg.eye.value.copy(reg.refEyeLocal).applyMatrix4(reg.link.matrixWorld);
      reg.mix.value=subjectMix;
    }
  }
  function choose(x,boxes,travel){
    // Cut before passing a fixed camera, with a separate return threshold to avoid bouncing at a boundary.
    let n=requested>=0?requested:Math.abs(x-frames[0].center)<Math.abs(x-frames[2].center)?0:2;
    for(let i=0;i<2;i++){const cut=frames[i].center+Math.min(1.12,(frames[i+1].center-frames[i].center)*.31);
      if(n===i&&x>cut+.12)n++;else if(n===i+1&&x<cut-.12)n--;}
    if(boxes[n].overflow>.062){
      const order=[0,1,2].sort((a,b)=>(boxes[a].overflow*20+Math.abs(x-frames[a].center))-(boxes[b].overflow*20+Math.abs(x-frames[b].center)));
      if(boxes[order[0]].overflow+.03<boxes[n].overflow)n=order[0];
    }
    requested=n;load(n);
    if(frames[n].color){const next=n+(travel<0?-1:1);if(next>=0&&next<3)load(next);return n;}
    return current>=0&&boxes[current].overflow<.09?current:-1;
  }
  const clamp=(x,lo,hi)=>Math.max(lo,Math.min(hi,x));
  function render(x,y,yaw,travel=1){
    if(disposed)return false;environmentMap();loadSubject();renderer.getSize(size);
    if(size.x<2||size.y<2)return false;
    rig.updateWorldMatrix(true,false);
    const boxes=frames.map(coverage),index=choose(x,boxes,travel);
    if(index<0)return false;
    const f=frames[index],s=f.v,b=boxes[index];synchronized();
    const width=size.x,height=size.y,aspect=Math.max(.84,Math.min(s.width/s.height,b.width*(s.width/s.height)*1.13),Math.min(2.2,width/height));
    const vw=Math.min(width,height*aspect),vh=vw/aspect;
    const filmAspect=s.width/s.height;
    let cropH=clamp(Math.max(b.height/.80,b.width*filmAspect/(aspect*.88)),.56,1);
    let cropW=cropH*aspect/filmAspect;
    if(cropW>1){cropW=1;cropH=filmAspect/aspect;}
    const left=clamp((b.left+b.right)/2-cropW/2,0,1-cropW),top=clamp((b.top+b.bottom)/2-cropH/2,0,1-cropH);
    const view=[left,top,cropW,cropH];
    lastWindow=view;current=index;
    f.lens.setViewOffset(s.width,s.height,left*s.width,top*s.height,cropW*s.width,cropH*s.height);
    shader.uniforms.image.value=f.color;shader.uniforms.depthMM.value=f.depth;
    shader.uniforms.region.value.set(left,1-top-cropH,cropW,cropH);shader.uniforms.clip.value.fromArray(s.clip_m);
    softbox.position.set(x+1.7,y-2.3,4.1);softbox.target.position.set(x,y,.28);
    edge.position.set(x-2.4,y+2,2.6);edge.target.position.set(x,y,.3);
    const wasAuto=renderer.autoClear,wasScissor=renderer.getScissorTest(),alpha=renderer.getClearAlpha();
    renderer.getClearColor(clear);renderer.getViewport(vp);renderer.getScissor(scissor);
    try{
      renderer.autoClear=false;renderer.setScissorTest(false);renderer.setViewport(0,0,width,height);
      renderer.setClearColor(0x17211f,1);renderer.clear(true,true,true);
      renderer.setViewport(Math.round((width-vw)/2),Math.round((height-vh)/2),Math.round(vw),Math.round(vh));
      renderer.render(stillScene,screenCam);renderer.render(actorScene,f.lens);
    }finally{
      renderer.autoClear=wasAuto;renderer.setClearColor(clear,alpha);renderer.setViewport(vp);renderer.setScissor(scissor);renderer.setScissorTest(wasScissor);
    }
    rendered++;
    return true;
  }
  return {get ready(){return frames.some(f=>f.color!==null);},get cameraId(){return frames[current]?.id||null;},
    get rendered(){return rendered;},get error(){return frames[requested]?.error||envError||subjectError;},
    get probeReady(){return !!environment;},get depthOcclusion(){return current>=0&&!!frames[current]?.depth;},render,
    get subjectReady(){return subjectReady;},setSubjectTreatment(value){subjectMix=value?1:0;},
    get inspection(){return {active:frames[current]?.id||null,requested:frames[requested]?.id||null,
      errors:frames.map(f=>f.error),environment:!!environment,subject_ready:subjectReady,subject_mix:subjectMix,
      subject_links:registrations.length,film_crop_uv:lastWindow,links:shipping.runs[0].poses.link_order.rover.length};},
    reset(){current=-1;requested=-1;lastWindow=null;},
    dispose(){disposed=true;for(const f of frames){f.color?.dispose();f.depth?.dispose();}
      environment?.dispose();subjectTextures.forEach(t=>t.dispose());subjectMaterials.forEach(m=>m.dispose());
      floor.geometry.dispose();floor.material.dispose();plate.geometry.dispose();shader.dispose();softbox.shadow.dispose();}
  };
}
