/* Local floor reflections for the browser factory. The optical pass reads the same scene
   matrices as the vehicle cameras. Heights, rack contents and moving loads stay with their owners. */
(() => {
  "use strict";
  const installations = new WeakMap();
  window.installFleetBayLight = function installFleetBayLight(frameWindow) {
    const scene = frameWindow.fleetVehicleCameraScene?.();
    if (!scene?.reg || !scene.rigs?.size) return {enabled:false};
    const {T, world, rigs} = scene;
    if (installations.has(world)) return installations.get(world);
    const state = {enabled:true, mode:"local-planar", renderers:0, captures:0, surfaces:0, contributors:0, practicals:0};
    const owners = new Set(rigs.values()), context = new Map(), changedLayers = [], restores = [];
    const uniforms = {bayColour:{value:null}, bayProjection:{value:new T.Matrix4()}, bayActive:{value:0}};
    const layer = 29;
    const isFloor = m => /^(?:Sealed facility floor|concrete|Court \/ (?:asphalt|concrete)|Factory finish \/ .+ sealed workbay|Aisle \/ worn epoxy vehicle lane)$/.test(m.name);
    const architectural = /(?:cladding|clerestory|glass|beam|mist|plinth|wall|metal|panels?|shutter|brick|facade|opal|diffuser|roof|steel|enamel|zinc|powder coat|rail|pallet|carton|crate|door|posts?|shelv|rack|fibreboard)/i;

    // Retain real silhouettes, including wheels and cargo. Small hardware, floor decals and
    // see-through HUD paths have no discernible footprint in a softly filtered reflection.
    const floors = new Set(), rigFinishes = new Set(), practicals=[];
    const local=new T.Matrix4(),complete=new T.Matrix4(),bounds=new T.Box3(),middle=new T.Vector3(),extent=new T.Vector3();
    world.updateMatrixWorld(true);
    function collectPracticals(node, material) {
      if (!/(?:opal|diffuser|clerestory glass|wired high-bay daylight glass)/i.test(material.name)) return;
      const g=node.geometry;
      if(!g.boundingBox)g.computeBoundingBox();
      for(let i=0;i<(node.isInstancedMesh?node.count:1);i++){
        if(node.isInstancedMesh)node.getMatrixAt(i,local);else local.identity();
        complete.multiplyMatrices(node.matrixWorld,local);
        bounds.copy(g.boundingBox).applyMatrix4(complete);bounds.getSize(extent);bounds.getCenter(middle);
        // The surveyed light and glazing rectangles are axis-aligned. Tiny pilot
        // lamps are too small to yield a measurable highlight on this material.
        const axis=extent.x<extent.y && extent.x<extent.z?0:extent.y<extent.z?1:2;
        const a=(axis+1)%3,b=(axis+2)%3;
        if(extent.getComponent(a)*extent.getComponent(b)<.075)continue;
        const area=new T.Vector4(extent.getComponent(a)*.5,extent.getComponent(b)*.5,axis,
          /glass/i.test(material.name)?1.6:2.8);
        practicals.push({node,center:middle.clone(),area});
      }
    }
    world.traverse(node => {
      if (node.isLight) { enableReflection(node); return; }
      if (!node.isMesh) return;
      const materials = Array.isArray(node.material) ? node.material : [node.material];
      let mobile = node;
      while (mobile && !owners.has(mobile)) mobile=mobile.parent;
      for (const material of materials) {
        if (!material?.isMeshStandardMaterial) continue;
        collectPracticals(node,material);
        if (isFloor(material)) { floors.add(material); continue; }
        if (mobile) rigFinishes.add(material);
        if (material.transparent && material.opacity<.45) continue;
        if ((mobile && /ForkIron|ForkSaffron|ForkShoe|ForkIvory|cast shoulder|enamel|industrial tyre|pallet|timber|fibreboard|wood|tape|plate|rubber|m65/i.test(material.name))
            || (node.isInstancedMesh && architectural.test(material.name))) enableReflection(node);
      }
    });
    state.practicals=practicals.length;
    const emitterCount=4;
    const emitterPositions={value:Array.from({length:emitterCount},()=>new T.Vector3())};
    const emitterAreas={value:Array.from({length:emitterCount},()=>new T.Vector4())};
    const emitterEnabled={value:0};
    const byDistance=practicals.slice();
    const selectEmitters=eye=>{
      for(const p of byDistance)p.distance=p.center.distanceToSquared(eye);
      byDistance.sort((a,b)=>a.distance-b.distance);
      let n=0;
      for(const p of byDistance){
        if(p.distance>260 || n===emitterCount)break;
        let parent=p.node;while(parent && parent.visible)parent=parent.parent;
        if(parent)continue;
        emitterPositions.value[n].copy(p.center);emitterAreas.value[n++].copy(p.area);
      }
      while(n<emitterCount)emitterAreas.value[n++].w=0;
    };
    function enableReflection(node) {
      if (!node.layers.isEnabled(layer)) {
        node.layers.enable(layer); changedLayers.push(node);
        if (node.isMesh) state.contributors++;
      }
    }
    // The original warehouse probe still provides distant metal and enamel reflections.
    // Restrict the extra clear finish to the two original machine-coating families.
    for (const m of rigFinishes) {
      const paint=/MixedForkSaffron|Safety ochre enamel|Graphite cast shoulder/.test(m.name);
      const machined=/MixedForkMachined|Exposed brushed alloy/.test(m.name);
      if (!paint && !machined) continue;
      const properties={roughness:m.roughness,envMapIntensity:m.envMapIntensity};
      if (m.isMeshPhysicalMaterial && paint) Object.assign(properties,{clearcoat:m.clearcoat,clearcoatRoughness:m.clearcoatRoughness});
      m.roughness=machined ? .24 : .27;
      m.envMapIntensity=machined ? 1.40 : 1.27;
      if ("clearcoat" in properties) {m.clearcoat=.62;m.clearcoatRoughness=.23;}
      m.needsUpdate=true;
      restores.push(()=>{Object.assign(m,properties);m.needsUpdate=true;});
      // Finite visible luminaire apertures produce a local reflection on bent metal.
      // The broad background illumination is already supplied by the original IBL.
      const prior=m.onBeforeCompile, priorKey=m.customProgramCacheKey, key=priorKey.call(m);
      m.onBeforeCompile=function(shader,renderer){
        prior.call(this,shader,renderer);
        Object.assign(shader.uniforms,{bayEmitterPos:emitterPositions,bayEmitterRect:emitterAreas,bayEmitterEnabled:emitterEnabled});
        shader.vertexShader="varying vec3 coatedPoint;\n"+shader.vertexShader.replace("#include <project_vertex>",`#include <project_vertex>
          vec4 coatLocal=vec4(transformed,1.);
          #ifdef USE_INSTANCING
          coatLocal=instanceMatrix*coatLocal;
          #endif
          coatedPoint=(modelMatrix*coatLocal).xyz;`);
        shader.fragmentShader="varying vec3 coatedPoint; uniform vec3 bayEmitterPos[4]; uniform vec4 bayEmitterRect[4]; uniform float bayEmitterEnabled;\n"+shader.fragmentShader.replace("#include <opaque_fragment>",`
          if (bayEmitterEnabled>.5) {
            vec3 n=inverseTransformDirection(normal,viewMatrix),v=normalize(cameraPosition-coatedPoint);
            vec3 r=reflect(-v,n);
            for(int j=0;j<4;j++){
              vec4 box=bayEmitterRect[j];vec3 c=bayEmitterPos[j]-coatedPoint;
              vec3 o=box.z<.5?c.yzx:box.z<1.5?c.zxy:c.xyz;
              vec3 ray=box.z<.5?r.yzx:box.z<1.5?r.zxy:r.xyz;
              if(box.w<.1 || abs(ray.z)<.025 || o.z*ray.z<=0.) continue;
              float path=o.z/ray.z,width=.015+path*(.023+.10*roughnessFactor);
              vec2 miss=max(abs(ray.xy*path-o.xy)-box.xy,vec2(0.));
              float profile=exp(-dot(miss,miss)/(width*width));
              float footprint=box.x*box.y/((box.x+width*.48)*(box.y+width*.48));
              float fresnel=.039+.36*pow(1.-max(0.,dot(n,v)),4.);
              vec3 tint=box.w>2.?vec3(1.,.865,.67):vec3(.77,.90,1.);
              outgoingLight+=tint*box.w*profile*footprint*fresnel;
            }
          }
          #include <opaque_fragment>`);
      };
      m.customProgramCacheKey=()=>key+"/surveyed-luminaires";
      restores.push(()=>{m.onBeforeCompile=prior;m.customProgramCacheKey=priorKey;m.needsUpdate=true;});
    }
    for (const material of floors) {
      const oldHook=material.onBeforeCompile, oldKey=material.customProgramCacheKey;
      const cacheKey=oldKey.call(material),road=material.name==="Court / asphalt";
      material.onBeforeCompile=function(shader,renderer){
        oldHook.call(this,shader,renderer);
        Object.assign(shader.uniforms,uniforms);
        shader.vertexShader="varying vec3 bayPoint;\n"+shader.vertexShader.replace("#include <project_vertex>",
          `#include <project_vertex>
          vec4 bayLocal=vec4(transformed,1.);
          #ifdef USE_INSTANCING
          bayLocal=instanceMatrix*bayLocal;
          #endif
          bayPoint=(modelMatrix*bayLocal).xyz;`);
        shader.fragmentShader="varying vec3 bayPoint; uniform sampler2D bayColour; uniform mat4 bayProjection; uniform float bayActive;\n"+shader.fragmentShader.replace(
          "#include <opaque_fragment>",`
          if (bayActive>0.5) {
            vec3 bayNormal=inverseTransformDirection(normal,viewMatrix);
            vec4 bayClip=bayProjection*vec4(bayPoint,1.);
            vec2 bayUV=bayClip.xy/max(.001,bayClip.w);
            float bayEdge=min(min(bayUV.x,bayUV.y),min(1.-bayUV.x,1.-bayUV.y));
            if (bayNormal.z>.80 && bayClip.w>0. && bayEdge>0.) {
              vec3 bayView=normalize(cameraPosition-bayPoint);
              float grazing=1.-clamp(dot(bayView,bayNormal),0.,1.);
              float finish=clamp(1.-roughnessFactor,0.,1.);
              vec2 uv=bayUV+clamp(bayNormal.xy,vec2(-.09),vec2(.09))*.013;
              float blur=${road?"1.05":".50"}+1.8*roughnessFactor+min(1.5,length(cameraPosition-bayPoint)*.045);
              vec4 bounce=textureLod(bayColour,uv,blur);
              float spec=(${road?".055":".075"}+grazing*grazing*${road?".37":".51"})*(.75+.48*finish);
              spec*=smoothstep(0.,.065,bayEdge);
              outgoingLight=outgoingLight*(1.-spec*bounce.a)+spec*bounce.rgb;
            }
          }
          #include <opaque_fragment>`);
      };
      material.customProgramCacheKey=()=>cacheKey+"/registered-bay-bounce/"+Number(road);
      material.needsUpdate=true; state.surfaces++;
      restores.push(()=>{material.onBeforeCompile=oldHook;material.customProgramCacheKey=oldKey;material.needsUpdate=true;});
    }

    // One low-resolution, mip-filtered buffer per active lens. An atlas shared between
    // the two front eyes would expose the last forklift's floor on the following draw.
    const reflection=new T.PerspectiveCamera(),up=new T.Vector3(0,0,1),heading=new T.Vector3();
    reflection.layers.set(layer);
    // Plane transforms its normal in place. Its scratch normal must never alias the fixed factory Z axis.
    const plane=new T.Plane(),clip=new T.Vector4(),q=new T.Vector4();
    const uvBias=new T.Matrix4().set(.5,0,0,.5, 0,.5,0,.5, 0,0,.5,.5, 0,0,0,1);
    const viewport=new T.Vector4(),scissor=new T.Vector4(),clear=new T.Color();
    function slotFor(renderer,camera) {
      if (!context.has(renderer)) {context.set(renderer,new Map());state.renderers=context.size;}
      const slots=context.get(renderer);
      let nearest=null,best=Infinity;
      for (const [id,actor] of scene.actors) {
        const xy=actor.xy;if (!xy) continue;
        const d=(camera.position.x-xy[0])**2+(camera.position.y-xy[1])**2;
        if(d<best){best=d;nearest=id;}
      }
      const key=renderer.domElement.id==="trackingCanvas"?"observer":nearest;
      if(!slots.has(key)){
        const slot={last:-Infinity,projection:new T.Matrix4(),previousEye:new T.Vector3(Infinity,0,0),
          previousHeading:new T.Vector3(),period:65,target:null};
        slots.set(key,slot);
      }
      return slots.get(key);
    }
    let reflecting=false;
    const previous=world.onBeforeRender;
    function before(renderer,drawScene,camera,renderTarget) {
      previous.call(this,renderer,drawScene,camera,renderTarget);
      if (reflecting) return;
      uniforms.bayActive.value=0;emitterEnabled.value=0;
      if (!state.enabled || !camera.isPerspectiveCamera || camera.position.z>5 || camera.position.z<.08 ||
          !renderer.capabilities.isWebGL2 || renderer.getRenderTarget() || !state.surfaces) return;
      if(renderer.getViewport(viewport).z<280)return;
      selectEmitters(camera.position);
      const slot=slotFor(renderer,camera),now=performance.now();
      camera.getWorldDirection(heading);
      const viewportSize=renderer.getViewport(viewport);
      const w=viewportSize.z>1050?512:viewportSize.z>520?320:192;
      const h=Math.max(80,Math.round(w/camera.aspect));
      if(!slot.target){
        slot.target=new T.WebGLRenderTarget(w,h,{minFilter:T.LinearMipmapLinearFilter,magFilter:T.LinearFilter,
          generateMipmaps:true,colorSpace:T.LinearSRGBColorSpace});
        slot.target.texture.name="Bay floor radiance";
      }
      const moved=slot.previousEye.distanceToSquared(camera.position)>.000006 || slot.previousHeading.dot(heading)<.99999;
      const sceneTime=scene.clock(),reshape=slot.target.width!==w || slot.target.height!==h;
      if (reshape || ((moved || slot.time!==sceneTime) && (now-slot.last>=slot.period || slot.previousHeading.dot(heading)<.94))) {
        if(reshape)slot.target.setSize(w,h);
        reflection.position.copy(camera.position);reflection.position.z*=-1;
        reflection.up.set(0,1,0).applyQuaternion(camera.quaternion).reflect(up);
        reflection.lookAt(heading.reflect(up).add(reflection.position));
        reflection.updateMatrixWorld();
        reflection.projectionMatrix.copy(camera.projectionMatrix);
        // Move the mirror camera's near plane onto the floor. Its virtual optical centre
        // is under the slab, while its photographed subjects must all lie above z=0.
        plane.set(up,0).applyMatrix4(reflection.matrixWorldInverse);
        clip.set(plane.normal.x,plane.normal.y,plane.normal.z,plane.constant);
        const p=reflection.projectionMatrix.elements;
        q.set((Math.sign(clip.x)+p[8])/p[0],(Math.sign(clip.y)+p[9])/p[5],-1,(1+p[10])/p[14]);
        clip.multiplyScalar(2/clip.dot(q));
        p[2]=clip.x;p[6]=clip.y;p[10]=clip.z+1-.001;p[14]=clip.w;
        reflection.projectionMatrixInverse.copy(reflection.projectionMatrix).invert();
        slot.projection.copy(uvBias).multiply(reflection.projectionMatrix).multiply(reflection.matrixWorldInverse);
        const originalScissor=renderer.getScissorTest(),originalAlpha=renderer.getClearAlpha();
        renderer.getScissor(scissor);renderer.getClearColor(clear);
        const background=world.background,shadows=renderer.shadowMap.needsUpdate,auto=renderer.shadowMap.autoUpdate;
        reflecting=true;
        try {
          world.background=null;renderer.shadowMap.autoUpdate=false;renderer.shadowMap.needsUpdate=false;
          renderer.setRenderTarget(slot.target);renderer.setScissorTest(false);renderer.setClearColor(0,0);
          renderer.clear();renderer.render(world,reflection);
          state.captures++;
        } finally {
          renderer.setRenderTarget(null);renderer.setViewport(viewport);renderer.setScissor(scissor);
          renderer.setScissorTest(originalScissor);renderer.setClearColor(clear,originalAlpha);
          renderer.shadowMap.needsUpdate=shadows;renderer.shadowMap.autoUpdate=auto;world.background=background;reflecting=false;
        }
        slot.previousEye.copy(camera.position);camera.getWorldDirection(slot.previousHeading);slot.last=now;slot.time=sceneTime;
        slot.period=Math.min(165,Math.max(65,(performance.now()-now)*5));
      }
      uniforms.bayColour.value=slot.target.texture;uniforms.bayProjection.value=slot.projection;uniforms.bayActive.value=1;emitterEnabled.value=1;
    }
    world.onBeforeRender=before;
    state.refresh=()=>{for(const slots of context.values())for(const slot of slots.values())slot.time=undefined;};
    state.dispose=()=>{
      if(!state.enabled)return;
      state.enabled=false;
      if(world.onBeforeRender===before)world.onBeforeRender=previous;
      for(const remove of restores)remove();
      for(const node of changedLayers)node.layers.disable(layer);
      for(const slots of context.values())for(const slot of slots.values())slot.target?.dispose();
      context.clear();installations.delete(world);
    };
    frameWindow.addEventListener("pagehide",event=>{if(!event.persisted)state.dispose();},{once:true});
    installations.set(world,state);
    return state;
  };
})();
