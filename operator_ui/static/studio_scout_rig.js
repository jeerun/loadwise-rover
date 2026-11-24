/* Presentation tooling for the two-wheel Scout. Each housing attaches to one
   recorded visual. Dimensions below are millimetres in that visual's frame.
   Only the source visual records contact and loads. */
(() => {
  "use strict";
  const palettes=new WeakMap();
  function tools(ctx){
    if(palettes.has(ctx.material))return palettes.get(ctx.material);
    const {T,material}=ctx;
    const p={
      casting:material("#51666b",.54,.36), dark:material("#293b40",.52,.38),
      machined:material("#a7b6b7",.83,.24), flange:material("#718486",.70,.34),
      graphite:material("#36484d",.58,.39), shoulder:material("#c59c51",.45,.39),
      polymer:material("#1d292d",.05,.69), sole:material("#2b3434",.04,.83),
      black:material("#172024",.38,.44), pin:new T.CylinderGeometry(1,1,1,40),
      screw:new T.CylinderGeometry(1,1,1,8), dome:new T.SphereGeometry(1,40,24),
      profiles:new Map()
    };
    palettes.set(ctx.material,p);
    return p;
  }
  const mm=v=>v*.001;
  const metres=values=>values.map(mm);

  // Rounded corners and through-apertures are real contours in an extruded
  // casting. XZ profiles face outward across the axle; XY profiles form covers.
  function contour(T,points){
    const shape=new T.Shape(),starts=[],ends=[];
    for(let i=0;i<points.length;i++){
      const a=points[(i+points.length-1)%points.length],b=points[i],c=points[(i+1)%points.length];
      const ab=Math.hypot(a[0]-b[0],a[1]-b[1]),bc=Math.hypot(c[0]-b[0],c[1]-b[1]);
      const rad=Math.min(1.8,ab*.22,bc*.22);
      starts.push([mm(b[0]+(a[0]-b[0])*rad/ab),mm(b[1]+(a[1]-b[1])*rad/ab)]);
      ends.push([mm(b[0]+(c[0]-b[0])*rad/bc),mm(b[1]+(c[1]-b[1])*rad/bc)]);
    }
    shape.moveTo(...starts[0]);
    for(let i=0;i<points.length;i++){
      shape.lineTo(...starts[i]);
      shape.quadraticCurveTo(mm(points[i][0]),mm(points[i][1]),...ends[i]);
    }
    shape.closePath();
    return shape;
  }

  function prism(ctx,p,g,label,plane,position,outline,thick,finish,apertures=[]){
    const {T,mesh}=ctx;
    const key=JSON.stringify([plane,outline,thick,apertures]);
    let geo=p.profiles.get(key);
    if(!geo){
      const shape=contour(T,outline);
      for(const cut of apertures)shape.holes.push(contour(T,cut));
      const b=mm(Math.min(.35,thick*.12));
      geo=new T.ExtrudeGeometry(shape,{depth:mm(thick)-2*b,bevelEnabled:true,bevelThickness:b,
        bevelSize:b,bevelSegments:2,curveSegments:5,steps:1});
      geo.translate(0,0,-mm(thick)/2+b);
      if(plane==="xz")geo.rotateX(Math.PI/2);
      p.profiles.set(key,geo);
    }
    const obj=mesh(g,geo,finish,metres(position));obj.name=label;return obj;
  }
  function block(ctx,g,label,pos,d,mat){
    const obj=ctx.rounded(g,metres(pos),metres(d),mat);obj.name=label;return obj;
  }
  function disc(ctx,p,g,label,pos,r,thick,axis,m,head=false){
    const obj=ctx.mesh(g,head?p.screw:p.pin,m,metres(pos),metres([r,thick,r]));
    if(axis==="z")obj.rotation.x=Math.PI/2;
    if(axis==="x")obj.rotation.z=-Math.PI/2;
    obj.name=label;return obj;
  }
  function ear(ctx,p,g,pos,side,r){
    disc(ctx,p,g,"Pivot bearing cap",pos,r,1.4,"y",p.graphite);
    disc(ctx,p,g,"Turned bearing rim",[pos[0],pos[1]+side*.77,pos[2]],r*.77,.51,"y",p.machined);
    disc(ctx,p,g,"Recessed hollow pin",[pos[0],pos[1]+side*1.08,pos[2]],r*.48,.20,"y",p.black);
    disc(ctx,p,g,"Retaining bolt",[pos[0],pos[1]+side*1.24,pos[2]],r*.24,.22,"y",p.flange,true);
  }

  function mast(ctx,p,g){
    // A single right-hand structural spine. The front slot at +X remains open
    // along the measured carriage travel. The inclined rear wall and top cap
    // taper near the two extreme fall contact configurations.
    const wall=[[-16,-61],[5,-61],[6,-48],[4,-38],[3.4,49],[1.25,61.6],
      [-1.15,62.3],[-5.8,55],[-10.5,41],[-13,20],[-14.2,-17]];
    const windows=[[[-10.4,1],[-3.7,4],[-3.65,26],[-8.5,24]],
      [[-11.8,-33],[-4,-29],[-3.8,-6],[-10.4,-9]]];
    prism(ctx,p,g,"Boxed mast / inner cast web","xz",[0,0,0],wall,9.5,p.graphite,windows);
    for(const side of [-1,1]){
      prism(ctx,p,g,"Stiffened guide cheek","xz",[0,side*6.05,0],wall,3.8,p.casting,windows);
      prism(ctx,p,g,"Raised rear load rib","xz",[0,side*8.04,0],
        [[-15.3,-56],[-12.8,-54],[-10.5,-10],[-8.9,20],[-5.1,46],[-6.6,44],[-11.6,19]],.85,p.flange);
      prism(ctx,p,g,"Dust seal at head","xz",[0,side*6,0],
        [[-5.2,49],[2.6,49],[1.15,61.6],[-1.0,62.0],[-4.8,55]],4.3,p.polymer);
    }
    block(ctx,g,"Guideway shadow",[3.1,0,0],[2.2,8.3,97],p.black);
    for(const side of [-1,1])
      block(ctx,g,"Captured carriage gib",[4.32,side*3.13,.4],[1.27,1.45,95],p.machined);
    prism(ctx,p,g,"Mast root fairing","xz",[-1.8,0,-37],
      [[-16,-13],[7,-13],[8,-4],[3.5,9],[-8.5,6],[-15,0]],18,p.graphite);
    prism(ctx,p,g,"Service identifier insert","xz",[0,-8.28,-17],
      [[-10.5,-7],[-5,-5.1],[-5,3.4],[-10.1,1.6]],.6,p.shoulder);
    for(const z of [-40,36])disc(ctx,p,g,"Mast retainer",[-5.8,-8.18,z],1.55,.56,"y",p.machined,true);
  }

  function mount(ctx,p,g,name,side){
    if(name==="shoulder"){
      // Cast bridge above the measured wheel crown, from shell to lever pivot.
      const rim=[[-24,-23],[20,-23],[24,-14],[22,-5],[14,14],[10,24],
        [-10,24],[-17,13],[-24,-9]];
      const coordinates=rim.map(([x,y])=>[x,y*side]);
      prism(ctx,p,g,"Arched shoulder over wheel","xy",[0,0,1.8],coordinates,5.8,p.casting);
      const top=[[-18,-19],[15,-19],[18,-12],[12,7],[7,16],[-6,16],[-13,4]];
      prism(ctx,p,g,"Molded shoulder armor","xy",[0,0,5.4],top.map(([x,y])=>[x,y*side]),2.2,p.graphite);
      prism(ctx,p,g,"Mustard edge insert","xy",[0,0,6.65],
        [[-13,-15],[12,-15],[14,-10],[-15,-10]].map(([x,y])=>[x,y*side]),.65,p.shoulder);
      for(const xx of [-6.0,6.0])disc(ctx,p,g,"Hood screw",[xx,side*9,6.68],1.25,.62,"z",p.machined,true);
    }else if(name==="cheek"){
      prism(ctx,p,g,"Outboard bearing carrier","xz",[0,0,0],
        [[-13,14],[13,14],[12,9],[7,-6],[5,-12],[-4.8,-12],[-7.2,-5],[-11,5]],4.5,p.graphite,
        [[[-4,6],[4,6],[2,-1],[-2,-1]]]);
    }else ear(ctx,p,g,[0,side*.25,0],side,5.5);
  }

  function flipper(ctx,p,g,s,side){
    if(s.name==="pad"){
      // Only the axle-parallel dimension grows. Every XZ radius stays within
      // the original 4 mm contact sphere so the rolling toe has the same reach.
      const r=1000*s.radius;
      const toe=ctx.mesh(g,p.dome,p.sole,[0,0,0],metres([r,r*2.05,r]));
      toe.name="Broad resilient toe";
      for(const direction of [-1,1])
        disc(ctx,p,g,"Inset toe retainer",[0,direction*r*1.73,0],r*.43,.44,"y",p.flange);
      return;
    }
    const half=s.size[2]*500;
    const core=[[-3.6,-half+1],[3.6,-half+1],[5.1,-half+9],
      [3.4,half-12],[2.3,half-.65],[-2.3,half-.65],[-3.7,half-10],[-6.3,-half+10]];
    const opening=[[[-2.9,-half+12],[2.0,-half+12],[1.0,half-11],[-1.4,half-12]]];
    prism(ctx,p,g,"Boxed recovery flipper","xz",[0,0,0],core,7.2,p.casting,opening);
    for(const sign of [-1,1]){
      prism(ctx,p,g,"Flipper flange","xz",[0,sign*4.03,0],core,1.4,p.graphite,opening);
      prism(ctx,p,g,"Molded toe lead-in","xz",[0,sign*1.9,0],
        [[-3.3,half-13],[3.0,half-13],[2.7,half],[-2.7,half]],4.0,p.sole);
    }
    ear(ctx,p,g,[0,side*4.35,-half+1],side,5.5);
    prism(ctx,p,g,"Flipper wear indicator","xz",[0,side*4.86,0],
      [[-3.7,-half+8],[1.9,-half+8],[1.0,-half+11],[-3.5,-half+11]],.36,p.shoulder);
  }

  function forearm(ctx,p,g,s,side){
    const half=s.size[0]*500;
    if(s.name==="tail"){
      block(ctx,g,"Telescopic return tongue",[0,side*.50,.2],[half*2,5.9,4.4],p.machined);
      block(ctx,g,"Top carriage wipe strip",[1,side*.85,2.52],[half*1.38,2.0,.45],p.polymer);
      return;
    }
    const outline=[[-half,-1.95],[half,-1.95],[half,2.8],[half-4,5.9],
      [-half+8,8.8],[-half+2,7.0],[-half,4.3]];
    const cut=[[[-half+7,2.4],[half-7,1.5],[half-6,3.0],[-half+8,5.6]]];
    prism(ctx,p,g,"Cambered forearm spar","xz",[0,side*1.25,0],outline,5.6,p.casting,cut);
    prism(ctx,p,g,"Outer palm cheek","xz",[0,side*4.55,0],outline,1.7,p.graphite,cut);
    block(ctx,g,"Wrist guide wiper",[half-3,side*1.5,1.6],[4.7,6.1,6.2],p.polymer);
    for(const near of [-1,1])disc(ctx,p,g,"Forearm pin",[near*(half-4.6),side*5.62,1.65],1.45,.55,"y",p.machined,true);
  }

  function jaw(ctx,p,g,s,side){
    const [x,y,z]=s.size.map(v=>v*1000),hx=x/2,hz=z/2;
    if(s.name==="ledge"){
      block(ctx,g,"Original lower support shelf",[0,0,0],[x,y,z],p.flange);
      block(ctx,g,"Grip insert",[0,0,z*.40],[.89*x,.79*y,.19*z],p.sole);
      // Two short return cheeks join the jaw backing to its projecting shelf.
      // They rise from the outer lip, behind the flat specimen contact surface.
      for(const end of [-1,1])
        prism(ctx,p,g,"Lower shoe / return web","xz",[end*x*.27,side*(y*.5-.91),0],
          [[-2.3,.4],[2.3,.4],[2.0,8.9],[.20,10.0],[-1.65,8.1]],1.50,p.graphite);
      return;
    }
    if(s.name==="cross"){
      block(ctx,g,"Guided palm runner",[0,0,1.05],[x+2.8,y,z+2.1],p.flange);
      block(ctx,g,"Slide dust cap",[0,side*(y*.5-2.7),1.3],[x+4.6,4.8,z+2.7],p.polymer);
      return;
    }
    const pad=[[-hx+.8,-hz],[hx-1.4,-hz],[hx,-hz+2],[hx,hz-2],
      [hx-2,hz],[-hx+1,hz],[-hx,hz-1],[-hx,-hz+1]];
    // Contact-side rubber lies on the original face. Clamshell buildup extends
    // only away from the specimen; the lower ledge's height remains independent.
    prism(ctx,p,g,"Compliant sample pad","xz",[0,-side*(y/2-.85),0],pad,1.64,p.sole);
    const skin=[[-hx+2,-hz+.9],[hx-4,-hz+.9],[hx-1,-hz+4],[hx-1,hz-2],
      [hx-4,hz+1],[-hx+7,hz+2.2],[-hx+1,hz-2]];
    prism(ctx,p,g,"Guided jaw palm","xz",[0,side*1.7,0],skin,6.6,p.casting);
    const relief=[[[-hx+8,-1],[-hx+13,-4],[hx-7,-2],[hx-6,2],[-hx+9,4]]];
    prism(ctx,p,g,"Jaw outer flange","xz",[0,side*5.9,0],skin,2.4,p.graphite,relief);
    for(const pos of [-1,1])disc(ctx,p,g,"Captive palm screw",[pos*(hx-5.5),side*7.31,4.4],
      1.43,.48,"y",p.machined,true);
  }

  function carriage(ctx,p,g,s,side){
    const [x,y,z]=s.size.map(v=>v*1000);
    if(s.name==="arm"){
      // Keep the specimen-facing surface behind the physical +2 mm edge. The
      // released sample passes this crossmember in the wheel-only backward fall.
      const outline=[[-6.2,-y/2],[1.20,-y/2],[1.55,-y*.34],[1.55,y*.32],[1.20,y/2],[-6.2,y/2],[-9.0,y*.31],[-9.0,-y*.34]];
      prism(ctx,p,g,"Stamped carriage crossmember","xy",[0,0,1.25],outline,6.3,p.casting);
      block(ctx,g,"Carriage crossmember crest",[-4.0,0,4.57],[5.1,y*.86,.7],p.graphite);
    }else{
      const plate=[[-x*.57,-z*.50],[x*.54,-z*.50],[x*.61,z*.31],[x*.28,z*.87],
        [-x*.39,z*.87],[-x*.66,z*.42]];
      prism(ctx,p,g,"Guided slide carriage","xz",[0,side*1.5,0],plate,y+3,p.graphite);
      prism(ctx,p,g,"Carriage keeper","xz",[0,side*(y*.5+3.0),0],plate,1.45,p.shoulder);
      for(const xx of [-x*.32,x*.32])
        disc(ctx,p,g,"Gib adjustment plug",[xx,side*(y*.5+3.76),z*.17],1.0,.43,"y",p.machined,true);
    }
  }

  window.buildStudioScoutRig=function(g,s,ctx) {
    const a=s.anchor||"",n=s.name||"",side=a.startsWith("left")||a.endsWith("_l")?1:-1;
    const mountLink=/^(left|right)_mount$/.test(a),leverLink=/^(left|right)_lever$/.test(a);
    const kind=a==="right_mount"&&n==="column"?"mast":
      mountLink&&["shoulder","cheek","bearing"].includes(n)?"mount":
      leverLink&&["beam","pad"].includes(n)?"flipper":
      /^forearm_[lr]$/.test(a)&&["rail","tail"].includes(n)?"forearm":
      /^pad_[lr]$/.test(a)&&["face","ledge","cross"].includes(n)?"jaw":
      /^carriage_[lr]$/.test(a)&&["slide","arm"].includes(n)?"carriage":null;
    if(!kind)return false;
    const p=tools(ctx);
    g.userData.studioSkin={role:kind,sourceLink:a,sourceVisual:n,frame:"recorded visual center",variant:"display housing"};
    if(kind==="mast")mast(ctx,p,g);
    if(kind==="mount")mount(ctx,p,g,n,side);
    if(kind==="flipper")flipper(ctx,p,g,s,side);
    if(kind==="forearm")forearm(ctx,p,g,s,side);
    if(kind==="jaw")jaw(ctx,p,g,s,side);
    if(kind==="carriage")carriage(ctx,p,g,s,side);
    return true;
  };
})();
