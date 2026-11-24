/* Original Scout exterior. Every feature is defined in the local frame of the
   archived shell, rail, pad, carriage or lever visual. Units are metres. */
(() => {
  "use strict";
  const resources = new WeakMap();

  function palette(ctx) {
    const {T,material} = ctx;
    if (resources.has(material)) return resources.get(material);
    const paint = {
      graphite:material("#48565c",.53,.38), graphiteDark:material("#29383e",.48,.43),
      shoulder:material("#b98b3d",.45,.40), aluminum:material("#99a7a8",.76,.30),
      machined:material("#ced4cf",.85,.23), elastomer:material("#232a2b",.04,.72),
      well:material("#121a1f",.13,.51), grille:material("#667779",.62,.44),
      glass:new T.MeshPhysicalMaterial({color:0x151e25,metalness:.35,roughness:.14,
        clearcoat:1,clearcoatRoughness:.08}),
      coating:new T.MeshPhysicalMaterial({color:0x193945,metalness:.24,roughness:.105,
        clearcoat:1,clearcoatRoughness:.055}),
      ceramic:material("#80a4a3",.31,.24), vermilion:material("#a44936",.32,.48),
      solid:new T.CylinderGeometry(1,1,1,32), screw:new T.CylinderGeometry(1,1,1,8),
      lens:new T.SphereGeometry(1,24,12), plane:new T.PlaneGeometry(1,1), cast:new Map()
    };
    const canvas=document.createElement("canvas");
    canvas.width=640; canvas.height=160;
    const ink=canvas.getContext("2d");
    ink.fillStyle="#293237"; ink.fillRect(0,0,640,160);
    ink.fillStyle="#dfb25f";
    for(let i=0;i<3;i++){
      const x=21+i*17;
      ink.beginPath();ink.moveTo(x,80);ink.lineTo(x+13,40);ink.lineTo(x+22,40);
      ink.lineTo(x+9,80);ink.fill();
    }
    ink.fillStyle="#ecefe6";ink.font="600 65px Arial, sans-serif";
    ink.fillText("SCOUT",94,85);
    ink.fillStyle="#c7ceca";ink.font="bold 27px Arial, sans-serif";
    ink.fillText("LOADWISE  /  FIELD SYSTEMS",22,132);
    ink.strokeStyle="#92a09b";ink.lineWidth=2;
    ink.beginPath();ink.moveTo(20,103);ink.lineTo(617,103);ink.stroke();
    const mark=new T.CanvasTexture(canvas);
    mark.colorSpace=T.SRGBColorSpace;
    mark.anisotropy=4;
    paint.identification=new T.MeshStandardMaterial({map:mark,roughness:.51,metalness:.22});
    resources.set(material,paint);
    return paint;
  }

  // Cast perimeter in horizontal tool sections. A rounded corner has a real
  // radius at every tier, including the recessed belt and chamfered top edge.
  function section(dx,dy,height,radius) {
    const hx=dx/2,hy=dy/2,r=Math.min(radius,hx*.55,hy*.55);
    const corners=[[hx-r,hy-r,0],[-hx+r,hy-r,Math.PI/2],
      [-hx+r,-hy+r,Math.PI],[hx-r,-hy+r,3*Math.PI/2]];
    const ring=[];
    for(const [x,y,a] of corners) for(let i=0;i<=5;i++){
      const angle=a+i*Math.PI/10;
      ring.push([x+r*Math.cos(angle),y+r*Math.sin(angle),height]);
    }
    return ring;
  }

  function casting(g,d,ctx,p) {
    const [x,y,z]=d,{T,mesh}=ctx,key=d.join("/");
    if(!p.cast.has(key)){
      const layers=[
        [.85,.86,-.475,.097], [.957,.956,-.39,.116], [.981,.990,-.215,.111],
        [.966,.974,-.184,.107], [.966,.974,-.157,.107], [.981,.984,-.139,.109],
        [.976,.976,.243,.105], [.952,.961,.330,.101], [.868,.908,.443,.090],
        [.820,.872,.468,.087]
      ].map(([w,h,k,r])=>section(x*w,y*h,k*z,Math.min(x,y)*r));
      // Recess the casting under the optical cassette, keeping the complete
      // face and lens glass inside the original +X envelope on both machines.
      for(const ring of layers)for(const point of ring)
        point[0]-=.024*x*Math.max(0,(point[0]/x-.22)/.28);
      // The upper shell necks inward between two integrated fender shoulders.
      // Leave space for the actual telescoping mast on equipped models.
      for(let tier=6;tier<layers.length;tier++)
        for(const point of layers[tier])point[1]*=1-(tier-5)*.034;
      const finishes=[p.elastomer,p.graphiteDark,p.graphiteDark,p.elastomer,p.aluminum,
        p.graphite,p.graphite,p.graphite,p.grille];
      const ringGroups=new Map();
      function tri(mat,a,b,c){
        if(!ringGroups.has(mat))ringGroups.set(mat,[]);
        ringGroups.get(mat).push(...a,...b,...c);
      }
      for(let k=0;k<layers.length-1;k++){
        const low=layers[k],high=layers[k+1],mat=finishes[k];
        for(let i=0;i<low.length;i++){
          const j=(i+1)%low.length;
          tri(mat,low[i],low[j],high[j]);tri(mat,low[i],high[j],high[i]);
        }
      }
      for(const [k,mat,up] of [[0,p.elastomer,false],[layers.length-1,p.graphite,true]]){
        const ring=layers[k],center=[0,0,ring[0][2]];
        for(let i=0;i<ring.length;i++){
          const j=(i+1)%ring.length;
          tri(mat,center,ring[up?i:j],ring[up?j:i]);
        }
      }
      const sections=[];
      for(const [mat,positions] of ringGroups){
        const geo=new T.BufferGeometry();
        geo.setAttribute("position",new T.Float32BufferAttribute(positions,3));
        geo.computeVertexNormals();sections.push([geo,mat]);
      }
      p.cast.set(key,sections);
    }
    for(const [geo,mat] of p.cast.get(key))mesh(g,geo,mat);
  }

  function fastener(g,at,r,axis,ctx,p) {
    const {mesh,unit}=ctx;
    const screw=mesh(g,p.screw,p.machined,at,[r,.29*r,r]);
    const slot=at.slice();
    if(axis==="z"){
      screw.rotation.x=Math.PI/2;slot[2]+=.16*r;
      mesh(g,unit,p.well,slot,[1.03*r,.22*r,.04*r]);
    }else if(axis==="x"){
      screw.rotation.z=Math.PI/2;slot[0]+=.16*r;
      mesh(g,unit,p.well,slot,[.04*r,1.03*r,.22*r]);
    }
  }

  window.buildStudioScout=function(g,d,ctx) {
    const {mesh,rounded,unit}=ctx,p=palette(ctx),[x,y,z]=d;
    casting(g,d,ctx,p);
    const panel=(pos,size,mat)=>rounded(g,pos,size,mat);
    // The optics nest inside the front frame. A positive-X view sees separate
    // machined retaining rings, a black annulus and a curved coated lens.
    const r=Math.min(y*.065,z*.079),face=x*.5-.23*r;
    panel([face-.97*r,0,z*.080],[1.4*r,y*.756,z*.317],p.elastomer);
    panel([face-.51*r,0,z*.083],[.71*r,y*.705,z*.267],p.graphiteDark);
    panel([face-.17*r,0,z*.083],[.20*r,y*.635,z*.224],p.glass);
    function disk(dx,cy,cz,radius,depth,m){
      const part=mesh(g,p.solid,m,[dx,cy,cz],[radius,depth,radius]);
      part.rotation.z=-Math.PI/2;
      return part;
    }
    for(const [offset,k] of [[-.152,1.04],[.135,.83]]){
      const cy=offset*y,cz=z*.083,mr=r*k;
      disk(face,cy,cz,mr,.040*r,p.machined);
      disk(face+.030*r,cy,cz,.84*mr,.030*r,p.well);
      disk(face+.055*r,cy,cz,.69*mr,.035*r,p.grille);
      mesh(g,p.lens,p.coating,[face+.070*r,cy,cz],[.12*mr,.58*mr,.58*mr]);
    }
    // Ribbed protective bumper and end blocks. Their outer surface stays
    // within the recorded shell; the thin brass-coloured shoulders sit above.
    panel([x*.465,0,-z*.285],[x*.048,y*.850,z*.141],p.graphiteDark);
    panel([x*.484,0,-z*.301],[x*.027,y*.712,z*.087],p.elastomer);
    for(const side of [-1,1]){
      panel([x*.420,side*y*.383,-z*.257],[x*.132,y*.110,z*.172],p.elastomer);
      const flank=panel([-x*.015,side*y*.423,z*.279],[x*.777,y*.140,z*.227],p.graphiteDark);
      flank.name="Scout / integrated shoulder fairing";
      const hood=panel([-x*.038,side*y*.421,z*.374],[x*.683,y*.135,z*.109],p.graphite);
      hood.name="Scout / removable fender cover";
      panel([x*.215,side*y*.423,z*.435],[x*.172,y*.117,z*.023],p.shoulder);
      for(const xx of [-.237,.129])
        fastener(g,[x*xx,side*y*.429,z*.435],Math.min(x,y,z)*.017,"z",ctx,p);
      panel([x*.468,side*y*.387,z*.117],[x*.023,y*.085,z*.070],p.aluminum);
      for(let i=-1;i<=1;i++)
        mesh(g,unit,p.ceramic,[x*.482,side*y*.387+i*y*.019,z*.119],
          [x*.003,y*.009,z*.046]);
    }
    // Recessed gasket, removable top lid, counterbored screw locations.
    panel([-x*.030,0,z*.465],[x*.636,y*.671,z*.020],p.elastomer);
    panel([-x*.030,0,z*.481],[x*.607,y*.644,z*.021],p.grille);
    for(const xx of [-.281,.220])for(const yy of [-.262,.262])
      fastener(g,[x*xx,y*yy,z*.493],Math.min(x,y,z)*.024,"z",ctx,p);
    for(const yy of [-.287,.287])
      fastener(g,[x*.496,y*yy,z*.085],Math.min(x,y,z)*.020,"x",ctx,p);
    // Both sides are seen during a recorded fall. Keep the inspection plate legible when the chassis pitches over.
    const lidMark=mesh(g,p.plane,p.identification,[x*.028,0,z*.493],[x*.44,x*.11,1]);
    lidMark.rotation.z=Math.PI/2;lidMark.castShadow=false;
    for(const k of [-1,1]){
      for(let j=0;j<4;j++)panel([-.17*x+j*.083*x,k*.23*y,z*.495],[x*.046,y*.055,z*.006],p.well);
      panel([0,k*y*.315,-z*.484],[x*.65,y*.073,z*.026],p.elastomer);
    }
    panel([-.036*x,0,-z*.478],[x*.61,y*.41,z*.008],p.aluminum);
    const belly=mesh(g,p.plane,p.identification,[-x*.040,0,-z*.487],[x*.47,x*.1175,1]);
    belly.rotation.x=Math.PI;belly.castShadow=false;
    const sgn=[-1,1];
    for(const side of sgn){
      panel([-x*.015,side*y*.484,z*.056],[x*.535,y*.009,z*.198],p.graphiteDark);
      const plate=mesh(g,p.plane,p.identification,[-x*.015,side*y*.490,z*.058],
        [x*.490,z*.168,1]);
      plate.rotation.order="ZXY";plate.rotation.x=Math.PI/2;plate.rotation.z=side>0?Math.PI:0;
      const plateWidth=x*.490,plateHeight=z*.168;
      // Match the printed plate proportions without stretching lettering.
      plate.scale.x=Math.min(plateWidth,4*plateHeight);plate.scale.y=plate.scale.x/4;
      plate.castShadow=false;
      panel([-x*.352,side*y*.478,-z*.249],[x*.148,y*.030,z*.152],p.elastomer);
    }
    panel([-x*.486,0,z*.029],[x*.014,y*.688,z*.271],p.well);
    const grilleInset=x*.004+z*.092*Math.sin(.16)+.00002;
    for(let i=-4;i<=4;i++){
      const blade=mesh(g,unit,p.grille,[-x*.5+grilleInset,i*y*.057,z*.031],[x*.008,y*.018,z*.183]);
      blade.rotation.y=-.16;
    }
    for(const side of sgn)
      panel([-x*.480,side*y*.345,z*.090],[x*.010,y*.060,z*.055],p.vermilion);
    return true;
  };

  window.buildStudioArm=function(g,s,ctx) {
    const {mesh,rounded,unit}=ctx,{anchor="",name="",size:d}=s;
    if(!d||s.type!=="box")return false;
    const rail=/^forearm_[lr]$/.test(anchor)&&/^(rail|tail)$/.test(name);
    const carriage=/^carriage_[lr]$/.test(anchor)&&/^(slide|arm)$/.test(name);
    const pad=/^pad_[lr]$/.test(anchor)&&/^(face|ledge|cross)$/.test(name);
    const lever=/^(left|right)_lever$/.test(anchor)&&name==="beam";
    if(!rail&&!carriage&&!pad&&!lever)return false;
    const p=palette(ctx),[x,y,z]=d,side=anchor.endsWith("_l")||anchor.startsWith("left_")?1:-1;
    const center=[0,0,0],inner=-side*y;
    if(pad&&name==="face"){
      rounded(g,center,[x,y*.963,z],p.graphiteDark);
      // Tapered backing and replaceable friction strips face the real specimen.
      rounded(g,[0,inner*.485,0],[.93*x,.026*y,.86*z],p.elastomer);
      for(let i=-3;i<=3;i++)
        mesh(g,unit,p.grille,[i*.110*x,inner*.496,0],[.028*x,.008*y,.71*z]);
      for(let i=-1;i<=1;i+=2)
        rounded(g,[i*x*.345,side*y*.484,0],[x*.075,y*.025,z*.370],p.aluminum);
    }else if(pad&&name==="ledge"){
      rounded(g,[0,0,-.009*z],[x,y,.982*z],p.grille);
      rounded(g,[0,0,z*.490],[.905*x,.780*y,.018*z],p.elastomer);
    }else if(lever){
      rounded(g,center,[x,.944*y,z],p.graphiteDark);
      rounded(g,[0,side*.483*y,0],[.59*x,.026*y,.68*z],p.shoulder);
      for(const h of [-.34,.34])
        rounded(g,[0,0,z*h],[x*.995,y*.995,z*.049],p.aluminum);
    }else if(carriage&&name==="slide"){
      rounded(g,[0,0,-.009*z],[x,y,.982*z],p.graphiteDark);
      for(const a of [-1,1]){
        rounded(g,[a*x*.283,0,z*.484],[x*.087,.83*y,z*.026],p.machined);
        const radius=Math.min(x,y,z)*.075;
        fastener(g,[a*x*.286,0,z*.5-.20*radius],radius,"z",ctx,p);
      }
    }else{
      const longX=x>=y;
      rounded(g,[0,0,-.009*z],[x,y,.982*z],rail&&name==="rail"?p.aluminum:p.graphiteDark);
      const channelSize=longX?[x*.80,y*.34,z*.018]:[x*.32,y*.77,z*.018];
      rounded(g,[0,0,z*.49],channelSize,rail?p.graphiteDark:p.grille);
      for(const k of [-1,1])
        fastener(g,[longX?k*x*.37:0,longX?0:k*y*.37,z*.5-.02*Math.min(x,y,z)],Math.min(x,y,z)*.095,"z",ctx,p);
    }
    return true;
  };
})();
