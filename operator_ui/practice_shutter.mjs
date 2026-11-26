// Inject before the factory page loads to inspect its real WebGL draw calls.
export function observePracticeFrame() {
  // Observe the finished, composited framebuffer. A diagnostic shutter disables only
  // the color writes of solid car parts: the floor, cast shadows, decals, ring,
  // contact planes and calibrated depth all keep rendering normally.
  const ctx=HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext=function(kind,...args){
    const result=ctx.call(this,kind,...args);
    if(!result||this.id!=="world"||!kind.startsWith("webgl")||window.practiceShutter||!window.THREE)return result;
    const T=THREE, proto=T.Scene.prototype, savedBefore=proto.onBeforeRender,savedAfter=proto.onAfterRender;
    let plate=null,plateCamera=null,actor=null,group=null,camera=null,renderer=null,busy=false,photo=false;
    function shutter(checkOcclusion=false){
      if(!group||!actor||!camera||!renderer||(photo&&!plate))throw Error("No composited driving frame");
      const solid=[];
      const links=group.children.slice(0,9);
      for(const link of links)link.traverse(o=>{
        if(!o.isMesh||o.geometry.type==="PlaneGeometry")return;
        if((Array.isArray(o.material)?o.material:[o.material]).some(m=>!m.transparent&&m.colorWrite))solid.push(o);
      });
      const gl=renderer.getContext(),canvas=renderer.domElement;
      const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
      const crop=renderer.getViewport(new T.Vector4()),scissor=renderer.getScissor(new T.Vector4()),clear=new T.Color();
      const color=renderer.getClearColor(clear).clone(),alpha=renderer.getClearAlpha(),auto=renderer.autoClear,oldScissor=renderer.getScissorTest();
      const shot=window.__practiceLastViewport, panel=document.getElementById("pilot");
      const dpi=renderer.getPixelRatio(),screen=canvas.getBoundingClientRect();
      const rgb=()=>{const pixels=new Uint8Array(w*h*4);gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);return pixels;};
      function draw(){renderer.clear(true,true,true);if(photo)renderer.render(plate,plateCamera);renderer.render(actor,camera);}
      function projectedBounds(){
        const box=new T.Box3(),v=new T.Vector3();for(const o of solid)box.expandByObject(o);
        let x0=w,y0=h,x1=0,y1=0;
        for(const x of [box.min.x,box.max.x])for(const y of [box.min.y,box.max.y])for(const z of [box.min.z,box.max.z]){
          v.set(x,y,z).applyMatrix4(camera.matrixWorldInverse);
          if(v.z>=-camera.near)return [0,0,w,h]; // The onboard eye is on the body envelope.
          v.applyMatrix4(camera.projectionMatrix);
          const px=(shot[0]+(v.x+1)*.5*shot[2])*dpi,py=(shot[1]+(v.y+1)*.5*shot[3])*dpi;
          x0=Math.min(x0,px);x1=Math.max(x1,px);y0=Math.min(y0,py);y1=Math.max(y1,py);
        }
        return [Math.floor(x0)-2,Math.floor(y0)-2,Math.ceil(x1)+2,Math.ceil(y1)+2];
      }
      function measure(){
        const envelope=projectedBounds();
        draw();const visible=rgb();
        const sceneColors=new Set();for(let y=0;y<h;y+=12)for(let x=0;x<w;x+=12){const i=(y*w+x)*4;
          sceneColors.add((visible[i]>>4)*256+(visible[i+1]>>4)*16+(visible[i+2]>>4));}
        // Restrict the color mask to the individual meshes even when the main factory scene shares their materials.
        const originals=solid.map(o=>[o,o.onBeforeRender,o.onAfterRender]);
        for(const [o,prev,next] of originals){
          o.onBeforeRender=function(...args){prev.apply(this,args);const m=args[4];if(!m.transparent)m.colorWrite=false;};
          o.onAfterRender=function(...args){const m=args[4];if(!m.transparent)m.colorWrite=true;next.apply(this,args);};
        }
        let hidden;
        try{draw();hidden=rgb();}finally{for(const [o,prev,next] of originals){o.onBeforeRender=prev;o.onAfterRender=next;}}
        draw();const restored=rgb(); // Same pose and camera, including the GPU's first lighting/shader warm-up.
        let count=0,central=0,unstable=0,outside=0,visibleSamples=0,xmin=w,ymin=h,xmax=-1,ymax=-1;
        for(let y=0;y<h;y++)for(let x=0;x<w;x++){
          const i=(y*w+x)*4;
          if(Math.max(Math.abs(visible[i]-restored[i]),Math.abs(visible[i+1]-restored[i+1]),Math.abs(visible[i+2]-restored[i+2]))>1){unstable++;continue;}
          if(Math.max(Math.abs(visible[i]-hidden[i]),Math.abs(visible[i+1]-hidden[i+1]),Math.abs(visible[i+2]-hidden[i+2]))<12)continue;
          if(x<envelope[0]||y<envelope[1]||x>envelope[2]||y>envelope[3]){outside++;continue;}
          count++;xmin=Math.min(xmin,x);xmax=Math.max(xmax,x);ymin=Math.min(ymin,y);ymax=Math.max(ymax,y);
          if(x>w*.3&&x<w*.7&&y>h*.3&&y<h*.7)central++;
          if((x&7)===0&&(y&7)===0&&document.elementFromPoint(screen.left+(x+.5)/w*screen.width,screen.top+(h-y-.5)/h*screen.height)===canvas)visibleSamples++;
        }
        return {body_pixels:count,unstable_pixels:unstable,outside_mesh_pixels:outside,central_body_pixels:central,scene_color_bins:sceneColors.size,unobstructed_samples:visibleSamples,bbox:count?[xmin,h-ymax-1,xmax,h-ymin-1]:null};
      }
      const depth=photo?plate.children[0].material:null,oldDepth=depth?.depthWrite;
      const position=group.position.clone();
      let normal,occlusion;
      busy=true;
      try{
        renderer.autoClear=false;renderer.setScissorTest(false);renderer.setClearColor(0x17211f,1);
        renderer.setViewport(...shot);
        // A slow first shader compilation must not turn a whole-viewport transition into measured car pixels.
        for(let pass=0;pass<3;pass++){
          normal=measure();normal.redraw_attempts=pass+1;
          if(normal.unstable_pixels<32&&normal.outside_mesh_pixels<32)break;
        }
        const surfaces=actor.getObjectByName("Onboard / registered aisle surfaces");
        if(surfaces?.visible){
          const layers=[surfaces,actor.getObjectByName("Onboard / optical edge fill")].filter(o=>o?.visible);
          const illuminated=rgb();
          for(const layer of layers)layer.visible=false;
          let fallback;
          try{draw();fallback=rgb();}finally{for(const layer of layers)layer.visible=true;}
          let changed=0,total=0;
          for(let y=2;y<h;y+=4)for(let x=2;x<w;x+=4){
            const i=(y*w+x)*4;
            if(Math.max(Math.abs(illuminated[i]-fallback[i]),Math.abs(illuminated[i+1]-fallback[i+1]),
                Math.abs(illuminated[i+2]-fallback[i+2]))>=10)changed++;
            total++;
          }
          normal.optical_pixel_delta_fraction=changed/total;
        }
        if(checkOcclusion){
          // A diagnostic below-floor pose establishes that real plate depth still rejects car fragments.
          // This fixture is restored before returning. It is not an operating pose or a route outcome.
          group.position.z-=1.1;group.updateWorldMatrix(true,true);
          const occluded=measure();depth.depthWrite=false;
          const exposed=measure();occlusion={buried_body_pixels:occluded.body_pixels,without_floor_depth:exposed.body_pixels};
        }
      }finally{
        if(depth)depth.depthWrite=oldDepth;group.position.copy(position);group.updateWorldMatrix(true,true);draw();
        renderer.autoClear=auto;renderer.setClearColor(color,alpha);renderer.setViewport(crop);renderer.setScissor(scissor);renderer.setScissorTest(oldScissor);busy=false;
      }
      const gpu=gl.getExtension("WEBGL_debug_renderer_info");
      return {...normal,...(occlusion?{occlusion}:{}),visible_links:links.filter(o=>o.visible).length,link_count:links.length,
        width:w,height:h,dpr:dpi,gpu:gpu?gl.getParameter(gpu.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),
        depth_writes:oldDepth,pose:{...panel.dataset},follow:window.squareDriveView?.(),camera:{eye:camera.getWorldPosition(new T.Vector3()).toArray(),
          axis:camera.getWorldDirection(new T.Vector3()).toArray(),vertical_fov_deg:camera.fov,base_world:links[0].matrixWorld.toArray()}};
    }
    window.practiceShutter=shutter;
    proto.onBeforeRender=function(r,s,c,...rest){
      if(!busy&&this.children.some(o=>o.material?.uniforms?.depthMM)){plate=this;plateCamera=c;}
      return savedBefore.call(this,r,s,c,...rest);
    };
    proto.onAfterRender=function(r,s,c,...rest){
      if(!busy){const machine=this.children.find(o=>o.visible&&(o.name==="Practice carrier"||o.name==="Photographic practice / live articulated carrier"||
          o.children[0]?.name==="rover/base"&&o.children[8]?.name?.startsWith("rover/")));
        if(machine){actor=this;group=machine;camera=c;renderer=r;photo=machine.name==="Photographic practice / live articulated carrier";
          window.__practiceLastViewport=r.getViewport(new T.Vector4()).toArray();}
      }
      return savedAfter.call(this,r,s,c,...rest);
    };
    return result;
  };
}
