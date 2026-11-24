// Original factory set and vehicle finish. Decorative geometry is outside the scout driving lane.
(() => {
 "use strict";
 const steel="#36444c", galv="#8d999e", paint="#475c66", cream="#dcd8c6", gold="#d79f48", rubber="#252a2d", rust="#b76c42";
 function panel(m,center,right,up,color){
  const points=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([a,b])=>center.map((v,i)=>v+a*right[i]+b*up[i]));
  m.quad(...points,color);
 }
 function warehouse(m){
  const {box,beam,cyl,sign}=m;
  // True metre dimensions: 2.8 m fascia height, 1.2 m pallets and a 2.1 m pedestrian door.
  m.section?.("warehouse wall");
  for(const y of [-2.62,2.62]){
   box([2.2,y,1.45],[10,.10,2.9],"#b2b6a5");
   box([2.2,y-Math.sign(y)*.07,.42],[10,.06,.84],"#7b8b80");
   box([2.2,y-Math.sign(y)*.104,.82],[10,.015,.06],paint);
   for(let x=-2.65;x<7.2;x+=.24)box([x,y-Math.sign(y)*.06,1.66],[.014,.024,1.55],"#a3ab9d");
   for(let x=-2.45;x<6.85;x+=1.86){
    box([x,y-Math.sign(y)*.10,1.43],[.073,.095,2.86],steel);
    box([x,y-Math.sign(y)*.15,.16],[.10,.032,.32],gold);
    const wy=y-Math.sign(y)*.084;
    box([x+.89,wy,2.19],[1.68,.025,.70],"#6e949b");
    for(const z of [1.83,2.2,2.55])box([x+.89,wy-Math.sign(y)*.025,z],[1.74,.032,.028],steel);
    for(const offset of [.02,.44,.87,1.30,1.75])box([x+offset,wy-Math.sign(y)*.028,2.19],[.025,.033,.72],steel);
   }
  }
  m.section?.("roof and lamps");
  for(const x of [-2.35,-.20,2.00,4.2,6.4]){
   beam([x,-2.60,2.74],[x,2.6,2.74],.05,steel);
   for(let i=0;i<8;i++)beam([x,-2.6+i*.65,2.72],[x,-2.275+i*.65,2.98],.024,galv);
   beam([x,-2.60,2.98],[x,2.60,2.98],.036,steel);
   for(const y of [-1.3,1.3]){cyl([x,y,2.56],.012,.34,"z",steel);box([x,y,2.39],[.67,.12,.04],galv);box([x,y,2.365],[.62,.099,.008],"#fff0bc",3);}
  }
  for(const y of [-2.13,-1.4,-.68,.68,1.4,2.13]){box([2.0,y,3.01],[10.2,.57,.06],"#889b92");}
  // Loading bays. The open middle door frames the three-dimensional buildings beyond it.
  m.section?.("loading bay");
  for(const y of [-2.08,2.08]){
   box([5.8,y,1.22],[.17,2.38,2.44],"#abb3a4");
   box([5.68,y,1.13],[.08,1.75,2.26],steel);
   box([5.62,y,1.06],[.035,1.61,2.03],"#758985");
   for(let n=0;n<15;n++)box([5.597,y,.13+n*.138],[.012,1.60,.015],"#516762");
   for(const yp of [-.53,0,.53])box([5.59,y+yp,1.39],[.018,.32,.12],"#3f5659");
   sign([5.57,y,2.22],[0,-.55,0],[0,0,.12],y<0?1:2);
  }
  box([5.8,0,2.61],[.21,6.5,.42],"#606f68");sign([5.67,0,2.61],[0,-.73,0],[0,0,.16],0);
  for(const x of [8.5,10.7]){box([x,-1.85,.83],[1.9,2.2,1.67],"#879c99");box([x,-1.85,1.70],[2.06,2.36,.09],"#5b7474");}
  for(const y of [1.68,2.81,3.96]){box([9.1,y,.62],[2.4,1.05,1.23],y===1.68?rust:paint);for(let i=0;i<11;i++)box([7.885,y-.47+i*.09,.62],[.025,.032,1.18],"#526f68");}
  // Parked tug across the far apron, clear of the two-wheel course.
  m.section?.("apron");
  box([7.6,-.18,.34],[.77,1.56,.29],"#49665f");box([7.60,.27,.77],[.75,.55,.64],"#b8ac83");
  box([7.217,.27,.88],[.018,.48,.24],"#65868a");box([7.6,.27,1.11],[.84,.67,.055],steel);
  for(const y of [-.70,.34])for(const x of [7.19,8.01]){cyl([x,y,.19],.19,.14,"x",rubber);cyl([x+(x<7.6?-.071:.071),y,.19],.093,.018,"x",galv);}
  for(const x of [13.2,15.3,16.8]){box([x,.4,.93],[.85,3.6,1.86],"#9baaa6");box([x,.42,1.89],[1,3.74,.10],"#6f8986");}
  box([-2.86,0,1.35],[.16,5.5,2.7],"#96a698");box([-2.755,0,1.06],[.04,1.75,2.1],steel);
  for(let i=0;i<14;i++)box([-2.725,0,.09+i*.144],[.018,1.67,.127],"#84938b");
  sign([-2.713,0,1.29],[0,.54,0],[0,0,.13],0);
  // Storage pallets and wire against the wall; columns stay clear of the route.
  m.section?.("storage rack");
  for(const y of [-1.8,2.12])for(let col=0;col<3;col++){
   const x=.35+col*1.28;
   for(const h of [.08,.74,1.40]){
    for(const dy of [-.27,.27])box([x,y+dy,h],[1.15,.047,.066],"#c97332");
    for(const dx of [-.43,0,.43])box([x+dx,y,h+.047],[.073,.49,.046],"#705b45");
    for(let slat=0;slat<6;slat++)box([x-.445+slat*.178,y,h+.081],[.15,.51,.021],slat%3===0?"#aa8a61":"#957a58");
    for(let i=0;i<2;i++){const bx=x+(i-.5)*.49;
     const boxHeight=.43-((col+i)%3)*.047,zc=h+.092+boxHeight/2;
     box([bx,y,zc],[.44,.44,boxHeight],i?"#a8855f":"#c0a177");
     for(const d of [-.12,.12])box([bx+d,y,zc],[.014,.442,boxHeight+.001],"#8b7156");
     box([bx,y-Math.sign(y)*.222,zc],[.12,.003,.087],"#e2dcc8");
    }
   }
   for(const dx of [-.57,.57]){
    for(const dy of [-.30,.30]){box([x+dx,y+dy,.89],[.036,.043,1.78],paint);box([x+dx,y+dy,.10],[.054,.052,.20],gold);}
    beam([x+dx,y-.28,.16],[x+dx,y+.28,.76],.018,galv);
    beam([x+dx,y+.28,.76],[x+dx,y-.28,1.37],.018,galv);
   }
  }
  // Inspection station floor paint, drain, movement witness and machine-area boundary.
  m.section?.("floor marking");
  const paintLine=(x,y,dx,dy,color)=>panel(m,[x,y,.00004],[dx/2,0,0],[0,dy/2,0],color);
  for(const signY of [-1,1]){
   const y=signY*.49;
   for(let i=0;i<7;i++)paintLine(-.45+i*.50,y,.32,.011,"#ba9b57");
   for(const x of [2.35,2.64])paintLine(x,signY*.135,.018,.10,cream);
   for(let i=0;i<27;i++)paintLine(-.45+i*.139,signY*1.09,.061,.105,"#313e38");
  }
  for(const x of [2.35,2.64])paintLine(x,0,.014,.20,cream);
  sign([2.5,0,.00006],[0,-.075,0],[.037,0,0],7);
  for(const x of [.58,.80,1.98,2.16])sign([x,0,.00006],[0,-.018,0],[.010,0,0],6);
  m.section?.("inspection sign");
  for(const y of [-.54,.54]){box([2.55,y,.15],[.036,.036,.30],paint);sign([2.526,y,.27],[0,-.092,0],[0,0,.047],3);}
 }
 // Positions below are in millimetres relative to the measured distal support.
 // Slice the web plate through its polygon and apertures so the openings also
 // appear from behind or at an oblique angle. Only the last 75 mm gains braces.
 function bracketWeb(m,origin,side){
  const at=(x,y,z)=>[origin[0]+x*.001,origin[1]+.110+y*.00072,origin[2]-.0026+z*.001];
  if(m.webBounds){m.webBounds(at(side*8.4,-52,-17.5),[.0028,.07488,.039]);return;}
  const outline=[[-104,0],[-101,2],[0,2],[0,-37],[-19,-34],[-68,-13],[-102,-4]];
  const loops=[outline,[[-83,-2],[-64,-2],[-64,-9]],[[-56,-4],[-34,-4],[-34,-18]],[[-26,-4],[-9,-4],[-9,-27]]];
  const edges=loops.flatMap(loop=>loop.map((a,i)=>[a,loop[(i+1)%loop.length]]));
  const cuts=[...new Set(loops.flat().map(p=>p[0]))].sort((a,b)=>a-b);
  const front=side*8.4-1.4,back=side*8.4+1.4;
  const height=([a,b],y)=>a[1]+(b[1]-a[1])*(y-a[0])/(b[0]-a[0]);
  for(let k=1;k<cuts.length;k++){
   const left=cuts[k-1],right=cuts[k],mid=(left+right)/2;
   const crossings=edges.filter(([a,b])=>(a[0]<mid)!==(b[0]<mid)).sort((a,b)=>height(a,mid)-height(b,mid));
   for(let i=0;i<crossings.length;i+=2){
    const lower=crossings[i],upper=crossings[i+1];
    const band=[[left,height(lower,left)],[right,height(lower,right)],[right,height(upper,right)],[left,height(upper,left)]];
    for(const x of [front,back]){
     const points=band.map(([y,z])=>at(x,y,z));
     m.quad(...(x===front?points.reverse():points),"#53676b",5);
    }
   }
  }
  for(const [a,b] of edges)m.quad(at(front,...a),at(back,...a),at(back,...b),at(front,...b),"#8b9998",5);
 }
 function transferNest(m,link,shapes){
  const post=shapes.find(v=>v.name==="post"),rail=shapes.find(v=>v.name==="bracket");
  if(!post)return;
  const [x,y,z]=post.pose,at=(dx,dy,dz)=>[x+.001*dx,y+.001*dy,z+.001*dz];
  if(Math.abs(post.size[2]-.104)>.00005){
   m.sign([x,y-post.size[1]*.5-.0021,z+.042],[.014,0,0],[0,0,.014],link==="source"?8:9);
   return;
  }
  const mm=d=>d.map(n=>n*.001),slab=(p,d,c)=>m.housing(at(...p),mm(d),c);
  slab([0,0,-49.25],[76,59,5.5],"#283539");
  slab([0,0,-44.8],[66,52,4],"#919e9c");
  slab([0,0,-39],[53,40,9],"#46595c");
  slab([0,0,1.8],[37,33,85],"#596e71");
  for(const side of [-1,1]){
   slab([side*16.8,0,2],[4,32,80],"#293639");
   slab([side*10,-16.5,3],[2,1.2,74],"#46595c");
   for(const end of [-1,1])m.cyl(at(side*29,19*end,-43.4),.0021,.0015,"z","#bcc4bc");
  }
  slab([0,0,44.5],[45,38,13],"#283539");
  slab([0,0,49.1],[38,33,5.4],"#596e71");
  slab([0,-17.2,-14],[28,1.7,13],"#253539");
  m.sign(at(0,-18.1,-14),[.0125,0,0],[0,0,.0047],link==="source"?8:9);
  slab([0,-17.1,29],[25,1.2,2.7],gold);
  if(!rail||Math.abs(rail.size[1]-.220)>.00005)return;
  const [rx,ry,rz]=rail.pose;
  for(const side of [-1,1]){
   bracketWeb(m,rail.pose,side);
   for(const [u,h] of [[95,-13],[63,-12],[19,-5]])
    m.cyl([rx+side*.010,ry+.110+(u-110)*.00072,rz+h*.001],.0016,.0013,"x","#bcc4bc");
  }
  m.housing([rx,ry+.090,rz-.0142],mm([22.5,13,14]),"#29373a");
 }
 function dress(m,link,shapes,armed){
  const {box,beam,cyl,sign}=m;
  if(link==="body"){
   // Plate finish is measured from the scout shell, 76 × 128 × 66 mm.
   const perimeter=(dx,dy,z,b)=>[[-dx+b,-dy], [dx-b,-dy],[dx,-dy+b],[dx,dy-b],[dx-b,dy],[-dx+b,dy],[-dx,dy-b],[-dx,-dy+b]].map(([x,y])=>[x,y,z]);
   const rings=[perimeter(.031,.053,.004,.008),perimeter(.038,.064,.015,.010),perimeter(.038,.064,.029,.009),
    perimeter(.036,.062,.033,.008),perimeter(.037,.063,.055,.009),perimeter(.030,.054,.069,.008)];
   for(let n=0;n<rings.length-1;n++)for(let j=0;j<8;j++){const k=(j+1)%8;
    m.quad(rings[n][j],rings[n][k],rings[n+1][k],rings[n+1][j],["#252d32","#4c565d","#d1953e","#56656b","#6d7a7e"][n]);}
   for(let j=0;j<8;j++){const k=(j+1)%8;m.quad(rings[5][j],rings[5][k],[0,0,.069],[0,0,.069],"#839094",5);}
   box([-.0371,0,.042],[.0018,.105,.019],"#273237");box([.0371,0,.042],[.0018,.106,.019],"#202b30");
   box([0,0,.0692],[.047,.080,.0009],"#414c52");
   box([0,0,.0697],[.044,.076,.0007],"#849095",5);
   for(const y of [-.056,.056]){box([0,y,.061],[.065,.010,.008],rubber);box([0,y,.018],[.072,.010,.010],rubber);}
   for(let i=0;i<9;i++)box([-.0382,(-.026+i*.0065),.043],[.0009,.002,.013],"#77827a");
   for(const y of [-.047,.047]){
    box([-.0376,y,.044],[.0012,.017,.006],"#903b32");
    for(let i=-2;i<=2;i++)box([.0378,y+i*.0028,.044],[.00065,.0019,.005],"#e8e6d5",3);
   }
   // Black optical glass, retaining rings and inset windows lie on the existing face.
   box([.0378,0,.044],[.00055,.056,.0105],"#101b24",5);
   for(const y of [-.016,.015]){
    cyl([.0380,y,.044],.0041,.0004,"x","#52636c");
    cyl([.03821,y,.044],.0030,.00025,"x","#12222d");
    cyl([.03833,y-.0006,.0447],.0011,.00014,"x","#5a829b");
   }
   for(const y of [-.039,.039])box([.025,y,.0653],[.003,.018,.004],gold);
   for(const x of [-.026,.026])for(const y of [-.046,.046])cyl([x,y,.0698],.0025,.0014,"z",steel);
   box([.005,0,.0701],[.031,.045,.0006],steel);sign([.005,0,.0705],[0,-.021,0],[.014,0,0],5);
   for(const side of [-1,1]){box([0,side*.0638,.042],[.058,.001,.021],steel);sign([0,side*.0644,.042],[side*.024,0,0],[0,0,.008],5);}
   for(const s of [-1,1]){box([0,s*.051,.010],[.024,.015,.027],steel);cyl([0,s*.064,0],.0055,.029,"y",galv);}
  }
  if(link==="specimen"){
   const sample=shapes.find(s=>s.name==="loose");
   if(sample?.type==="box"){const [x,y,z]=sample.size;
    box([0,0,z*.5+.00010],[x*.77,y*.73,.0002],"#e5d5a4");
    for(const [i,j] of [[-1,-1],[1,-1],[0,0],[-1,1]])box([i*x*.21,j*y*.19,z*.5+.00024],[x*.20,y*.18,.00012],"#314849");
   }
  }
  if(link==="source"||link==="receiver")transferNest(m,link,shapes);
  if(link==="trolley"){
   const tray=shapes.find(s=>s.name==="trolley_shell");if(!tray)return;
   const [dx,dy,dz]=tray.size,[x,y,z]=tray.pose;
   panel(m,[x,y,z+dz/2+.00002],[dx*.48,0,0],[0,dy*.48,0],"#b89860");
   for(const s of [-1,1]){
    panel(m,[x,y+s*.031,z+dz/2+.00004],[.050,0,0],[0,.0035,0],steel);
    const faceX=x+s*(dx/2+.00003);
    sign([faceX,y,z+.011],[0,s*.045,0],[0,0,.012],4);
    panel(m,[faceX,y,z-.038],[0,s*.048,0],[0,0,.006],rubber);
   }
  }
  if(link==="left"||link==="right"){
   const s=link==="left"?1:-1;
   // The bands, fasteners and tread follow this wheel's measured quaternion alone.
   cyl([0,s*.0164,0],.016,.006,"y","#354046");
   cyl([0,s*.01975,0],.0134,.0017,"y","#a0a9aa");cyl([0,s*.0207,0],.0118,.0010,"y","#39464e");
   for(let i=0;i<6;i++){
    const a=i*Math.PI/3,dx=Math.cos(a),dz=Math.sin(a);
    beam([.0040*dx,s*.02115,.0040*dz],[.0108*dx,s*.02115,.0108*dz],.00175,"#77848a");
    cyl([.0092*dx,s*.02191,.0092*dz],.00128,.0007,"y",i?"#c2c7c5":"#dcad59");
    cyl([.0092*dx,s*.02230,.0092*dz],.00052,.00017,"y","#303a3d");
   }
   cyl([0,s*.02175,0],.00485,.002,"y","#9aa5a8");
   cyl([0,s*.02285,0],.00245,.00055,"y","#37424a");
  }
  if(["north_wall","south_wall"].includes(link)){
   const v=shapes.find(k=>k.name==="housing");if(!v)return;
   const [x,y,z]=v.pose,[dx,dy,dz]=v.size,front=x-dx*.5,inside=y-Math.sign(y)*dy*.5;
   // Painted doors and fasteners lie on the solver housing face. Layers are
   // separated by micrometres to preserve depth order without narrowing the gate.
   const s=Math.sign(y);
   const sidePanel=(xx,zz,hx,hz,tone,offset)=>panel(m,[xx,inside-s*offset,zz],[s*hx,0,0],[0,0,hz],tone);
   for(let i=0;i<3;i++){
    const xx=x-.193+i*.193;
    sidePanel(xx,.155,.087,.103,"#294e50",.00002);sidePanel(xx,.155,.079,.0935,"#547572",.00004);
    for(let n=0;n<5;n++)sidePanel(xx,.185+n*.012,.055,.0015,"#2c4847",.00006);
    sidePanel(xx+.054,.125,.004,.012,cream,.00006);
   }
   panel(m,[x,y,z+dz/2+.00002],[dx/2,0,0],[0,dy/2,0],galv);
   for(const yp of [-.22,0,.22])panel(m,[front-.00002,y+yp,.19],[0,-.09,0],[0,0,.065],"#b5b59d");
   sign([front-.00004,y,.19],[0,-.11,0],[0,0,.052],link==="north_wall"?1:2);
   sign([x,inside-s*.00006,.053],[s*.148,0,0],[0,0,.024],4);
  }
  if(link==="mother"){
   for(const x of [-.16,.16])for(const y of [-.098,.098]){box([x,y,.58],[.024,.024,.65],galv);}
   for(const y of [-.127,.127]){box([0,y,.96],[.385,.005,.138],"#ae7248");for(let i=0;i<7;i++)box([-.15+i*.05,y,.96],[.007,.008,.127],"#d39d69");}
   for(const s of [-1,1]){box([s*.321,0,.193],[.004,.367,.055],"#5a6e65");sign([s*.324,0,.193],[0,s*.114,0],[0,0,.024],4);}
  }
 }
 // Capture the same primitives the GPU receives. Warehouse bounds are in world metres;
 // attached finish remains in its measured link frame until the camera transforms it.
 function geometryBounds(draw){
  const bounds=[];let section="finish",serial=0;
  const corners=(type,pts)=>bounds.push({name:section+"/"+type+"-"+(++serial),section,
   min:[0,1,2].map(i=>Math.min(...pts.map(p=>p[i]))),max:[0,1,2].map(i=>Math.max(...pts.map(p=>p[i])))});
  const extent=(type,c,h)=>corners(type,[c.map((v,i)=>v-h[i]),c.map((v,i)=>v+h[i])]);
  const unit=a=>{const n=Math.hypot(...a);return a.map(x=>x/n);};
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  draw({
   section:s=>{section=s;},
   box:(c,d)=>extent("box",c,d.map(v=>v/2)),
   housing:(c,d)=>extent("housing",c,d.map(v=>v/2)),
   webBounds:(c,d)=>extent("bracket web",c,d.map(v=>v/2)),
   cyl:(c,r,len,axis)=>extent("cylinder",c,["x","y","z"].map(k=>k===axis?len/2:r)),
   quad:(a,b,c,d)=>corners("quad",[a,b,c,d]),
   sign:(c,right,up)=>extent("sign",c,right.map((v,i)=>Math.abs(v)+Math.abs(up[i]))),
   beam:(a,b,width)=>{
    const axis=unit(b.map((v,i)=>v-a[i])),side=unit(cross(axis,Math.abs(axis[2])>.9?[0,1,0]:[0,0,1])),up=cross(axis,side);
    const points=[a,b].flatMap(p=>[-1,1].flatMap(s=>[-1,1].map(t=>p.map((v,i)=>v+.5*width*(s*side[i]+t*up[i])))));
    corners("beam",points);
   }
  });
  return bounds;
 }
 const cameraProps=()=>geometryBounds(warehouse).filter(b=>b.section!=="floor marking");
 const cameraTrim=(link,shapes,armed)=>{
  if(!["north_wall","south_wall","mother","trolley","source","receiver"].includes(link))return [];
  return geometryBounds(m=>dress(m,link,shapes,armed));
 };
 window.scoutFactoryArt={warehouse,dress,geometryBounds,cameraProps,cameraTrim};
})();
