// The operator can use the real map pins as soon as their survey is available.
// Let the two optional sets of fixtures share the first WebGL compilation.
if (window===top && !location.hash &&
    [...new URLSearchParams(location.search).keys()].every(k=>k==="drive" || k==="compare")) {
  let preview, watcher, deadline, cancelled, stamp;
  window.fleetOpeningPlan=(canvas,site,shipping,geomBox,project,w,h,render)=>{
    const state=document.documentElement.dataset;
    const ready=()=>state.serviceBanks || state.factoryEnvironment==="unavailable";
    function release() {
      clearTimeout(deadline);
      watcher?.disconnect();
      cancelled?.abort();
      if(preview){
        preview.remove();
        canvas.style.removeProperty("opacity");
      }
      delete window.fleetOpeningPlan;
    }
    if(ready()) {
      release();
      return false;
    }
    try {
      if(!preview) {
        const finish=()=>{release();render();};
        preview=document.createElement("canvas");
        preview.id="floorPreview";
        preview.setAttribute("aria-hidden","true");
        preview.style.cssText="position:absolute;inset:0;pointer-events:none";
        canvas.before(preview);
        canvas.style.opacity=0;
        cancelled=new AbortController();
        const watch={capture:true,passive:true,signal:cancelled.signal};
        for(const name of ["pointerdown","keydown","wheel"])
          canvas.addEventListener(name,finish,watch);
        // Gesture and lens changes take priority. The presets can preview their
        // numbered paths immediately. Setup also emits synthetic clicks.
        document.addEventListener("click",event=>{
          if(event.isTrusted && !event.target.closest("#dispatchStarts,#compareStops,#tourStart,[data-mode=plan]"))finish();
        },watch);
        watcher=new MutationObserver(()=>{
          if(canvas.hidden || ready())finish();
        });
        watcher.observe(document.documentElement,{attributes:true,attributeFilter:["data-service-banks","data-factory-environment"]});
        watcher.observe(canvas,{attributes:true,attributeFilter:["hidden"]});
        deadline=setTimeout(finish,1500);
      }
      const ratio=Math.min(2,devicePixelRatio);
      const signature=[w,h,ratio,...project(site.bounds_xy_m[0],site.bounds_xy_m[2],0,w,h)].join();
      if(stamp===signature)return true;
      stamp=signature;
      drawSurvey(preview,site,shipping,geomBox,project,w,h,ratio);
      return true;
    } catch (error) {
      release();
      console.warn("Opening the standard 3D view",error);
      return false;
    }
  };

  function drawSurvey(preview,site,shipping,geomBox,project,w,h,ratio) {
    preview.width=Math.round(w*ratio);
    preview.height=Math.round(h*ratio);
    const g=preview.getContext("2d");
    g.scale(ratio,ratio);
    const at=(x,y,z=0)=>project(x,y,z,w,h);
    const rect=([a,b,c,d],z=0)=>[at(a,c,z),at(b,c,z),at(b,d,z),at(a,d,z)];
    function path(points,stroke,width,fill) {
      g.beginPath();
      for(const p of points)g.lineTo(...p);
      if(fill){g.closePath();g.fillStyle=fill;g.fill()}
      if(stroke){g.strokeStyle=stroke;g.lineWidth=width;g.stroke()}
    }

    const [a,b,c,d]=site.bounds_xy_m;
    g.lineJoin="round";
    g.shadowColor="#020c18a6";g.shadowBlur=Math.min(24,w*.03);g.shadowOffsetY=6;
    path(rect(site.bounds_xy_m,-.28),"#488291",1,"#0e293c");
    g.shadowBlur=0;g.shadowOffsetY=0;
    path(rect(site.bounds_xy_m),"#6c9ca8",1,"#183247");
    for(const bank of site.banks)path(rect(bank.bounds_xy_m),"#628996",1,"#234358");
    path(rect(site.court_bounds_xy_m),"#81bdc2",1,"#12283c");
    for(let x=a;x<=b;x+=2)path([at(x,c),at(x,d)],"#82bac538",.55);
    for(let y=c;y<=d;y+=2)path([at(a,y),at(b,y)],"#82bac538",.55);

    const nodes=Object.fromEntries(site.nodes.map(n=>[n.id,at(...n.xy_m)]));
    for(const {a,b} of site.edges)path([nodes[a],nodes[b]],"#0c223478",Math.max(3,w*.006));
    g.setLineDash([4,4]);
    for(const {a,b} of site.edges)path([nodes[a],nodes[b]],"#8ae9d9",1);
    g.setLineDash([]);

    function fixture(x,y,[l,r,z],rack=false,bottom=0,boxColor=false) {
      const box=[x-l/2,x+l/2,y-r/2,y+r/2];
      const feet=rect(box,bottom),roof=rect(box,z+bottom);
      path([feet[0],feet[1],roof[1],roof[0]],"#7fbfc4",.55,boxColor?"#8e673e":"#22475b");
      path([feet[1],feet[2],roof[2],roof[1]],"#6aa9b8",.55,boxColor?"#684f39":"#18354c");
      path(roof,"#92cfce",.6,boxColor?"#efbb7b":rack?"#8d795e":"#497888");
      if(rack){
        for(const t of [0,.33,.66])path([at(box[0],box[2],z*t),at(box[1],box[2],z*t)],"#e8b276",.8);
        for(let i=1;i<5;i++)path([at(box[0]+i*l/5,box[2]),at(box[0]+i*l/5,box[2],z)],"#70a2b6",.7);
      }
    }

    // Keep the north hall registered to its archived boxes, down to each carton.
    const [tx,ty]=site.banks.find(b=>b.id==="receiving").translation_xy_m;
    const original=shipping.original, matrix=new THREE.Matrix4(), north=[];
    for(const {geometry,matrix:m,material} of original.instances){
      const {min:lo,max:hi}=geomBox[geometry].clone().applyMatrix4(matrix.fromArray(m));
      const dx=hi.x-lo.x, dy=hi.y-lo.y, dz=hi.z-lo.z;
      if(hi.z<.08 || hi.z>4.15 || dx*dy>20 || dz<.027 || dx*dy<.085 && dz<.9)continue;
      const carton=/kraft|carton|blue/.test(original.materials[material].name);
      north.push([(lo.x+hi.x)/2+tx,(lo.y+hi.y)/2+ty,[dx,dy,dz],false,lo.z,carton]);
    }
    north.sort((p,q)=>q[1]-p[1] || p[4]-q[4] || p[0]-q[0]);
    for(const item of north)fixture(...item);

    // Simplified artwork of the annex furniture in factory_annex.js.
    const [sx,sy]=site.banks.find(b=>b.id==="packing").translation_xy_m;
    const levels={outfeed:.532,bench:.88,pallet:.636,"supply-rack":1.93};
    for(const f of [...shipping.packing.fixtures].sort((a,b)=>b.center_xy_m[1]-a.center_xy_m[1])){
      const [x,y]=f.center_xy_m;
      fixture(x+sx,y+sy,[...f.size_xy_m,levels[f.kind]],f.kind==="supply-rack");
    }
    for(const f of site.fixtures)fixture(...f.center_xy_m,f.size_m,false);
    for(const [x,y] of shipping.outbound.racks)fixture(x,y,shipping.outbound.rack_size_m,true);
    const e=shipping.outbound, env=e.envelopes, [x0,x1,y0,y1]=env.belt_relative_xy_bounds_m;
    fixture(e.belt_xy_m[0]+(x0+x1)/2,e.belt_xy_m[1]+(y0+y1)/2,[x1-x0,y1-y0,env.belt_top_m]);
    for(const p of env.bench_centers_xy_m)fixture(...p,env.bench_size_m);
    for(const f of shipping.site.fixtures)fixture(...f.center_xy_m,f.size_m,f.kind==="rack");

    g.fillStyle="#d3e3e8";
    g.font="600 12px system-ui,sans-serif";g.textAlign="right";
    g.fillText("Preparing 3D…",w-16,h-15);
  }
}
