/* Original transfer-cell finish. Recorded bodies keep their original coordinate frames.
   Signs, painted lines and outboard service equipment are visual inspection aids. */
(() => {
  "use strict";
  const cache = new WeakMap();
  function finishes(t) {
    if (cache.has(t.material)) return cache.get(t.material);
    const f = {
      base:t.material("#253137",.43,.47), face:t.material("#54676b",.45,.43),
      seam:t.material("#222f32",.28,.62), lip:t.material("#99a5a2",.73,.37),
      signal:t.material("#c7994f",.30,.55), paper:t.material("#babeb0",.06,.76),
      paint:t.material("#ae965d",.06,.77), light:t.material("#d9dfc9",.16,.32),
      rubber:t.material("#343d3d",.03,.83), signs:new Map(),
      quad:new t.T.PlaneGeometry(1,1)
    };
    cache.set(t.material,f); return f;
  }
  function stencil(t, code, text, dark) {
    const f=finishes(t), key=code+text+dark;
    if(f.signs.has(key))return f.signs.get(key);
    const c=document.createElement("canvas");c.width=512;c.height=128;
    const p=c.getContext("2d");
    p.fillStyle=dark?"#243338":"#a79871";p.fillRect(0,0,512,128);
    p.fillStyle=dark?"#dfbb73":"#332f2a";p.fillRect(10,12,6,102);
    p.font="bold 62px Arial";p.fillText(code,27,82);
    p.fillStyle=dark?"#d9dfd6":"#332f2a";p.font="bold 24px Arial";
    p.fillText(text,154,69,344);
    p.fillRect(154,85,331,2);
    for(let i=0;i<30;i++)p.fillRect(154+i*5,93,i%3+1,12);
    const tex=new t.T.CanvasTexture(c);tex.colorSpace=t.T.SRGBColorSpace;tex.anisotropy=8;
    const mat=new t.T.MeshStandardMaterial({map:tex,metalness:.15,roughness:.65});
    f.signs.set(key,mat);return mat;
  }
  function box(g,t,x,y,z,w,d,h,m) {return t.mesh(g,t.unit,m,[x,y,z],[w,d,h]);}
  function label(g,t,x,y,z,w,h,code,text,side) {
    const f=finishes(t),p=t.mesh(g,f.quad,stencil(t,code,text,true),[x,y,z],[w,h,1]);
    p.rotation.set(Math.PI/2,0,side>0?Math.PI:0,"ZXY");p.castShadow=false;
  }
  // Recess the doors and louvers inside the measured housing surface. The front
  // of the bearing strip is coincident with the archived collision-box face.
  function cabinet(g,t,d,side,code,title) {
    const f=finishes(t),[w,depth,h]=d,front=side*depth*.5;
    const bx=(x,dy,z,a,b,c,m)=>box(g,t,x,front-side*dy,z,a,b,c,m);
    box(g,t,0,-side*depth*.013,.006*h,w,depth*.974,h*.951,f.face);
    box(g,t,0,0,-h*.463,w*.98,depth*.997,h*.074,f.base);
    box(g,t,0,0,h*.479,w,depth,h*.042,f.lip);
    bx(0,.019*depth,.004*h,w*.985,.018*depth,.839*h,f.base);
    for(const s of [-1,1]){
      bx(s*.243*w,.012*depth,-.004*h,.472*w,.017*depth,.774*h,f.face);
      bx(s*.243*w,.006*depth,-.305*h,.447*w,.010*depth,.040*h,f.seam);
      bx(s*.040*w,.0017*depth,-.043*h,.015*w,.003*depth,.122*h,f.seam);
      for(let i=0;i<7;i++)
        bx(s*.243*w,.0009*depth,.041*h+i*.039*h,.315*w,.0015*depth,.012*h,f.base);
    }
    label(g,t,-.290*w,front+side*.000026,-.164*h,w*.26,h*.105,code,title,side);
  }
  window.studioRoomHousing=(g,s,t)=>{
    if(s.type!=="box"||s.name!=="housing"||s.size.length!==3)return false;
    const y=s.chain[s.chain.length-1][1],side=y>=0?-1:1;
    cabinet(g,t,s.size,side,side<0?"C2":"C3","SERVICE CELL");
    return true;
  };
  function serviceBay(parent,t,x,y,scale,code,name) {
    const f=finishes(t),g=new t.T.Group();
    g.position.set(x,y,0);g.scale.setScalar(scale);parent.add(g);
    const b=(x,y,z,w,d,h,m)=>box(g,t,x,y,z,w,d,h,m);
    const cabinets=new t.T.Group();cabinets.position.set(0,0,.49);g.add(cabinets);
    cabinet(cabinets,t,[1.34,.54,.88],-1,code,name);
    for(const x of [-.54,.54]){
      b(x,0,.044,.17,.43,.088,f.seam);
      b(x,.23,1.26,.043,.043,.73,f.lip);
    }
    b(0,.23,1.61,1.35,.061,.049,f.base);
    b(0,.205,1.585,1.16,.032,.022,f.light);
    b(0,-.014,.949,1.43,.61,.042,f.base);
    b(0,-.015,.974,1.40,.59,.012,f.lip);
    // Totes on a real worktop have stacking lips, corner ribs and a pick opening.
    for(let i=0;i<3;i++){
      const a=-.44+.435*i;
      b(a,-.008,1.079,.38,.31,.196,f.face);
      b(a,-.008,1.179,.393,.326,.035,f.base);
      b(a,-.008,1.199,.352,.287,.008,f.rubber);
      b(a,-.165,1.10,.131,.012,.037,f.seam);
      for(const dx of [-.15,.15])b(a+dx,-.168,1.075,.014,.013,.123,f.lip);
    }
    label(g,t,.38,-.308,.944,.32,.050,code,name,-1);
    return g;
  }
  function groundMarks(g,t,scout,z,kind) {
    const f=finishes(t),r=scout?.18:1;
    const p=(x,y,w,d,m,rot=0)=>{
      const o=t.mesh(g,f.quad,m,[x,y,z+(scout?.000055:.00021)],[w,d,1]);
      o.rotation.z=rot;o.castShadow=false;return o;
    };
    // Longitudinal lines have deliberate breaks at the loading opening.
    const side=scout?.19:1.24,step=scout?.32:1.65;
    for(const sign of [-1,1]){
      for(let j=0;j<(scout?8:10);j++){
        const x=(j-2)*step;
        p(x,sign*side,step*.84,.018*r,f.paint);
        p(x+step*.36,sign*(side+.042*r),.041*r,.052*r,f.paper);
      }
    }
    const ax=scout?.08:.48, ay=scout?.093:.65;
    for(const x of [-1,1])for(const y of [-1,1]){
      p(ax+x*.43*r,ay+y*.19*r,.108*r,.017*r,f.paper);
      p(ax+x*.475*r,ay+y*.153*r,.017*r,.083*r,f.paper);
    }
    // Access plates and expansion joints remain flush with the driving surface.
    for(let j=0;j<(scout?2:3);j++){
      const x=scout?.26+j*.74:1.82+j*3.14,y=scout?-.142:-1.04;
      p(x,y,.36*r,.17*r,f.seam);p(x,y,.344*r,.152*r,f.lip).position.z+=.000013;
      for(let n=-5;n<=5;n++)p(x+n*.025*r,y,.008*r,.117*r,f.seam).position.z+=.000028;
    }
    const text=scout?"TRANSFER CELL":kind==="Suspension"||kind==="Grade"?"TEST FLOOR":"MATERIAL FLOW";
    const wh=scout?[.124,.031]:[.63,.158];
    const origin=scout?[.17,.143]:[.98,1.07];
    p(...origin,...wh,stencil(t,scout?"S2":"D4",text,false));
  }
  window.studioRoom=(parent,record,t,groundZ)=>{
    const scout=record.anchor==="body"||record.anchor==="scout";
    // Positions of the service furniture are outside the narrow transfer route.
    // Wider vehicle routes share a workbench behind the northern storage row.
    const z=record.shapes.some(s=>s.name==="ground"||s.name==="slab")?0:groundZ;
    const set=new t.T.Group();parent.add(set);set.name="TransferCellFinish";
    const bench=record.family==="Suspension";
    groundMarks(set,t,scout,bench?0:z,record.family);
    if(scout){
      serviceBay(set,t,.22,.42,.234,"S2","TRANSFER");
      serviceBay(set,t,1.96,.86,.28,"QC","INSPECTION");
    }else{
      serviceBay(set,t,-1.55,1.72,1.0,"D4","DISPATCH");
      serviceBay(set,t,3.15,5.68,1.0,"QA","RECEIVING");
      if(record.family==="Suspension"||record.family==="Grade")
        serviceBay(set,t,.63,1.79,.87,"M1","METROLOGY");
    }
    if(!bench&&z!==0){
      for(const bay of set.children.filter(node=>node.isGroup))bay.position.z=z;
    }
    if(bench){
      const f=finishes(t),slab=t.material("#8a9291",.065,.78);
      // The test tables descend inside one recessed pit. The service floor
      // around it supports all the stationary machinery at its surveyed datum.
      const rimX=.599,rimY=.468,limit=36,thickness=-z;
      for(const side of [-1,1]){
        box(set,t,side*(limit+rimX)/2,0,z/2,limit-rimX,2*limit,thickness,slab);
        box(set,t,0,side*(limit+rimY)/2,z/2,2*rimX,limit-rimY,thickness,slab);
        box(set,t,side*(rimX+.016),0,.0001,.028,2*rimY+.060,.0002,f.lip);
        box(set,t,0,side*(rimY+.016),.0001,2*rimX,.028,.0002,f.lip);
      }
      // Two recessed test stands on the studio floor. The stanchions end
      // under the highest moving plates. Their polished rods follow each measured pad.
      for(const x of [-.34,.34]){
        box(set,t,x,0,z+.011,.42,.84,.022,f.base);
        box(set,t,x,0,z+.032,.36,.77,.023,f.face);
        for(const y of [-.236,.236]){
          box(set,t,x,y,z+.045,.21,.18,.021,f.rubber);
          for(const dx of [-.048,.048]){
            const p=t.mesh(set,t.cyl,f.face,[x+dx,y,z+.085],[.026,.105,.026]);p.rotation.x=Math.PI/2;
          }
        }
      }
    }
    return set;
  };
})();
