// Original factory set and vehicle finish. Decorative geometry is outside the scout driving lane.
(() => {
 "use strict";
 const steel="#344b4b", galv="#788d89", paint="#34736a", cream="#dbd4ae", gold="#d7a34b", rubber="#233130", rust="#a55e40";
 function warehouse(m){
  const {box,beam,cyl,sign}=m;
  // True metre dimensions: 2.8 m fascia height, 1.2 m pallets and a 2.1 m pedestrian door.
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
  for(const x of [-2.35,-.20,2.00,4.2,6.4]){
   beam([x,-2.60,2.74],[x,2.6,2.74],.05,steel);
   for(let i=0;i<8;i++)beam([x,-2.6+i*.65,2.72],[x,-2.275+i*.65,2.98],.024,galv);
   beam([x,-2.60,2.98],[x,2.60,2.98],.036,steel);
   for(const y of [-1.3,1.3]){cyl([x,y,2.56],.012,.34,"z",steel);box([x,y,2.39],[.67,.12,.04],galv);box([x,y,2.365],[.62,.099,.008],"#fff0bc",3);}
  }
  for(const y of [-2.13,-1.4,-.68,.68,1.4,2.13]){box([2.0,y,3.01],[10.2,.57,.06],"#889b92");}
  // Loading bays. The open middle door frames the three-dimensional buildings beyond it.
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
  box([7.6,-.18,.34],[.77,1.56,.29],"#49665f");box([7.60,.27,.77],[.75,.55,.64],"#b8ac83");
  box([7.217,.27,.88],[.018,.48,.24],"#65868a");box([7.6,.27,1.11],[.84,.67,.055],steel);
  for(const y of [-.70,.34])for(const x of [7.19,8.01]){cyl([x,y,.19],.19,.14,"x",rubber);cyl([x+(x<7.6?-.071:.071),y,.19],.093,.018,"x",galv);}
  for(const x of [13.2,15.3,16.8]){box([x,.4,.93],[.85,3.6,1.86],"#9baaa6");box([x,.42,1.89],[1,3.74,.10],"#6f8986");}
  box([-2.86,0,1.35],[.16,5.5,2.7],"#96a698");box([-2.755,0,1.06],[.04,1.75,2.1],steel);
  for(let i=0;i<14;i++)box([-2.725,0,.09+i*.144],[.018,1.67,.127],"#84938b");
  sign([-2.713,0,1.29],[0,.54,0],[0,0,.13],0);
  // Storage pallets and wire against the wall; columns stay clear of the route.
  for(const y of [-1.8,1.79])for(let col=0;col<3;col++){
   const x=.35+col*1.28;
   for(const h of [.08,.74,1.40]){
    box([x,y,h],[1.11,.55,.048],"#ac704c");box([x,y,h+.035],[1.06,.52,.023],"#947b59");
    for(let i=0;i<2;i++){const bx=x+(i-.5)*.49;
     box([bx,y,h+.27],[.44,.44,.43],i?"#a3835d":"#c7ae84");
     for(const d of [-.12,.12])box([bx+d,y,h+.27],[.015,.443,.434],"#817558");
     box([bx,y-Math.sign(y)*.223,h+.28],[.12,.005,.087],"#ddd3ad");
    }
   }
   for(const dx of [-.57,.57])for(const dy of [-.30,.30])box([x+dx,y+dy,.89],[.032,.032,1.78],paint);
  }
  // Inspection station floor paint, drain, movement witness and machine-area boundary.
  for(const signY of [-1,1]){
   const y=signY*.49;
   for(let i=0;i<7;i++)box([-.45+i*.50,y,.00045],[.32,.011,.00055],"#ba9b57");
   for(const x of [2.35,2.64])box([x,signY*.135,.00053],[.018,.10,.00055],cream);
   for(let i=0;i<27;i++)box([-.45+i*.139,signY*1.09,.0005],[.061,.105,.0006],"#313e38");
  }
  for(const x of [2.35,2.64])box([x,0,.00045],[.014,.20,.00055],cream);
  sign([2.5,0,.001],[0,-.075,0],[.037,0,0],7);
  for(const x of [.58,.80,1.98,2.16])sign([x,0,.0008],[0,-.018,0],[.010,0,0],6);
  for(const y of [-.54,.54]){box([2.55,y,.15],[.036,.036,.30],paint);sign([2.526,y,.27],[0,-.092,0],[0,0,.047],3);}
 }
 function dress(m,link,shapes,armed){
  const {box,beam,cyl,sign}=m;
  if(link==="body"){
   // Plate finish is measured from the scout shell, 76 × 128 × 66 mm.
   const perimeter=(dx,dy,z,b)=>[[-dx+b,-dy], [dx-b,-dy],[dx,-dy+b],[dx,dy-b],[dx-b,dy],[-dx+b,dy],[-dx,dy-b],[-dx,-dy+b]].map(([x,y])=>[x,y,z]);
   const rings=[perimeter(.031,.053,.004,.008),perimeter(.038,.064,.015,.010),perimeter(.038,.064,.029,.009),
    perimeter(.036,.062,.033,.008),perimeter(.037,.063,.055,.009),perimeter(.030,.054,.069,.008)];
   for(let n=0;n<rings.length-1;n++)for(let j=0;j<8;j++){const k=(j+1)%8;
    m.quad(rings[n][j],rings[n][k],rings[n+1][k],rings[n+1][j],["#2c4142","#405253","#b16d33","#ca9241","#cc9a45"][n]);}
   for(let j=0;j<8;j++){const k=(j+1)%8;m.quad(rings[5][j],rings[5][k],[0,0,.069],[0,0,.069],"#d4a342");}
   box([-.0371,0,.042],[.0018,.105,.019],"#283c3b");box([.0371,0,.042],[.0018,.106,.019],"#314949");
   box([0,0,.0693],[.047,.080,.0011],"#a77d43");
   for(const y of [-.056,.056]){box([0,y,.061],[.065,.010,.008],rubber);box([0,y,.018],[.072,.010,.010],rubber);}
   for(let i=0;i<9;i++)box([-.0382,(-.026+i*.0065),.043],[.0009,.002,.013],"#77827a");
   for(const y of [-.047,.047]){box([-.0376,y,.044],[.0012,.019,.009],"#d66d43",3);box([.0376,y,.044],[.0012,.019,.009],"#f4dfa4",3);}
   for(const x of [-.026,.026])for(const y of [-.046,.046])cyl([x,y,.0698],.0025,.0014,"z",steel);
   box([.006,0,.0698],[.046,.063,.001],cream);sign([.006,0,.0705],[0,-.028,0],[.020,0,0],5);
   for(const side of [-1,1]){box([0,side*.0638,.042],[.058,.001,.021],steel);sign([0,side*.0644,.042],[side*.024,0,0],[0,0,.008],5);}
   for(const s of [-1,1]){box([0,s*.051,.010],[.024,.015,.027],steel);cyl([0,s*.064,0],.0055,.029,"y",galv);}
   if(armed)for(const s of [-1,1]){
    box([.025,s*.035,.067],[.016,.014,.010],"#335753");
    cyl([.025,s*.035,.0725],.0058,.002,"z","#b8c4b2");
   }
  }
  if(link.startsWith("carriage_")){
   box([0,0,.0035],[.014,.008,.0035],"#a5bab0");
   cyl([0,0,.006],.0027,.002,"z","#536866");
  }
  if(link.startsWith("forearm_")){box([-.008,0,.002],[.016,.0055,.0024],"#c5b48b");}
  if(link.startsWith("pad_")){
   const side=link.endsWith("_l")?1:-1;
   box([0,side*.0034,.002],[.034,.0007,.009],"#467d7b");
   for(const x of [-.011,.011]){cyl([x,side*.0038,.002],.0016,.0006,"y","#dce0c9");}
   box([0,side*.0035,.008],[.033,.0008,.0024],"#e4b965");
  }
  if(link==="specimen"){
   const sample=shapes.find(s=>s.name==="loose");
   if(sample?.type==="box"){const [x,y,z]=sample.size;
    box([0,0,z*.5+.00010],[x*.77,y*.73,.0002],"#e5d5a4");
    for(const [i,j] of [[-1,-1],[1,-1],[0,0],[-1,1]])box([i*x*.21,j*y*.19,z*.5+.00024],[x*.20,y*.18,.00012],"#314849");
   }
  }
  if(link==="source"||link==="receiver"){
   const post=shapes.find(s=>s.name==="post");
   if(post){const [x,y,z]=post.pose;
    box([x,y-post.size[1]*.5-.001,z+.042],[.031,.002,.031],steel);
    sign([x,y-post.size[1]*.5-.0021,z+.042],[.014,0,0],[0,0,.014],link==="source"?8:9);
   }
  }
  if(link==="trolley"){
   box([0,0,.046],[.10,.10,.008],"#b89860");
   for(const y of [-.031,.031])box([0,y,.0503],[.1,.007,.0015],steel);
   for(const side of [-1,1]){sign([side*.053,0,.011],[0,side*.045,0],[0,0,.012],4);box([side*.053,0,-.038],[.002,.096,.012],rubber);}
  }
  if(link==="left"||link==="right"){
   const s=link==="left"?1:-1;
   // The bands, fasteners and tread follow this wheel's measured quaternion alone.
   cyl([0,s*.0164,0],.016,.006,"y","#364747");
   cyl([0,s*.0200,0],.0128,.003,"y","#9baba0");cyl([0,s*.0217,0],.006,.002,"y","#3c5555");
   for(let i=0;i<6;i++){const a=i*Math.PI/3;cyl([.0089*Math.cos(a),s*.0212,.0089*Math.sin(a)],.00135,.0011,"y",i?"#354641":"#f0b851");}
  }
  if(["north_wall","south_wall"].includes(link)){
   const v=shapes.find(k=>k.name==="housing");if(!v)return;
   const [x,y,z]=v.pose,[dx,dy,dz]=v.size,front=x-dx*.5,inside=y-Math.sign(y)*dy*.5;
   // Recessed panels, hinges and warning marks follow the actual housing link.
   for(let i=0;i<3;i++){
    const xx=x-.193+i*.193,ys=inside+Math.sign(y)*.001;
    box([xx,ys,.155],[.174,.003,.206],"#294e50");box([xx,ys-Math.sign(y)*.0017,.155],[.158,.001,.187],"#547572");
    for(let n=0;n<5;n++)box([xx,ys-Math.sign(y)*.0023,.185+n*.012],[.110,.001,.003],"#2c4847");
    box([xx+.054,ys-Math.sign(y)*.0025,.125],[.008,.001,.024],cream);
   }
   box([x,y,z+dz/2],[dx,dy,.004],galv);
   for(const yp of [-.22,0,.22]){box([front-.001,y+yp,.19],[.002,.18,.13],"#b5b59d");}
   sign([front-.004,y,.19],[0,-.11,0],[0,0,.052],link==="north_wall"?1:2);
   sign([x,inside-Math.sign(y)*.0016,.053],[Math.sign(y)*.148,0,0],[0,0,.024],4);
  }
  if(link==="mother"){
   for(const x of [-.16,.16])for(const y of [-.098,.098]){box([x,y,.58],[.024,.024,.65],galv);}
   for(const y of [-.127,.127]){box([0,y,.96],[.385,.005,.138],"#ae7248");for(let i=0;i<7;i++)box([-.15+i*.05,y,.96],[.007,.008,.127],"#d39d69");}
   for(const s of [-1,1]){box([s*.321,0,.193],[.004,.367,.055],"#5a6e65");sign([s*.324,0,.193],[0,s*.114,0],[0,0,.024],4);}
  }
 }
 window.scoutFactoryArt={warehouse,dress};
})();
