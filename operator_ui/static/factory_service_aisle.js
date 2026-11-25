/* Original service-side machinery fits around the two archived fixture blocks.
 * Inner cheeks stay on their original contact planes; all fasteners face away
 * from the clear envelope or sit in oversized recesses inside it. */
function factoryServiceHousing(T,parent,spec) {
  const [x,y,z]=spec.pose,[w,depth,h]=spec.size,side=Math.sign(y),edge=y-side*depth*.5;
  const geometries={box:new T.BoxGeometry(1,1,1),round:new T.CylinderGeometry(.5,.5,1,36),
    bolt:new T.CylinderGeometry(.5,.5,1,6)};
  const palette={body:[0x62757b,.40,.48],plate:[0x344750,.53,.35],rail:[0xb6bfc2,.81,.30],
    rubber:[0x262b2c,.04,.72],resin:[0xd9a948,.14,.54],label:[0xe5e2d5,.02,.58]};
  const materials=Object.fromEntries(Object.entries(palette).map(([name,[color,metalness,roughness]])=>
    [name,new T.MeshStandardMaterial({name:"machine "+name,color,metalness,roughness})]));
  const batches=new Map(),pose=new T.Object3D();
  function part(shape,mat,xx,inside,zz,a,b,c,ax=0,ay=0,az=0){
    const key=shape+"_"+mat;
    if(!batches.has(key))batches.set(key,{g:geometries[shape],m:materials[mat],transforms:[]});
    pose.position.set(x+xx,edge+side*inside,zz);pose.rotation.set(ax,ay,az);pose.scale.set(a,b,c);pose.updateMatrix();
    batches.get(key).transforms.push(pose.matrix.clone());
  }
  const box=(...args)=>part("box",...args);
  // Plinth and folded access panels. The upper lip defines the measured clearance.
  box("rubber",0,depth*.5,.024,w-.018,depth-.022,.048);
  box("body",0,depth*.5+.005,z+.016,w-.003,depth-.010,h-.037);
  box("plate",0,.006,.155,w-.040,.010,.184);
  box("rail",0,.003,.268,w,.006,.017);
  box("plate",0,depth*.5,h+.003,w-.018,depth-.025,.006);
  for(const xx of [-.235,.235])for(const zz of [.090,.219]){
    part("round","rubber",xx,.0028,zz,.012,.0024,.012);
    part("bolt","rail",xx,.0016,zz,.007,.0020,.007,0,.15,0);
  }
  // Louvered motor-service door, recessed latch and signed maintenance plate.
  for(let j=0;j<7;j++)box("rubber",-.13,.0009,.109+j*.012,.141,.0016,.004);
  box("rubber",.199,.0010,.160,.021,.0016,.046);
  box("rail",.199,.0006,.161,.008,.0009,.027);
  box("label",.082,.0010,.195,.094,.0014,.038);
  for(let i=0;i<13;i++)box("rubber",.044+i*.0034,.00028,.194,.0009+(i%3)*.0003,.0004,.017);
  for(const xx of [-.18,.19]){
    part("round","rail",xx,.18,h+.029,.119,.051,.119,Math.PI/2);
    part("bolt","plate",xx,.18,h+.060,.042,.013,.042,Math.PI/2);
  }
  if(side<0){
    // Machined return rollers over the outer half of the neighboring transfer table.
    for(const inset of [.35,.71])box("plate",0,inset,h+.099,w-.015,.024,.112);
    for(let i=0;i<9;i++)part("round","rail",-.255+i*.063,.529,h+.131,.049,.34,.049);
    for(const xx of [-.24,.24])for(const inset of [.35,.71])box("body",xx,inset,h+.057,.065,.058,.11);
    box("resin",0,.337,h+.139,w-.028,.006,.012);
  }else{
    // A sealed motor on isolation feet, with cast cooling fins and a short shaft guard.
    for(const xx of [-.12,.12])box("plate",xx,.48,h+.035,.067,.22,.065);
    part("round","body",0,.48,h+.117,.160,.336,.160,0,0,Math.PI/2);
    for(let j=0;j<9;j++)part("round","rail",-.13+j*.030,.48,h+.117,.168,.006,.168,0,0,Math.PI/2);
    part("round","plate",.178,.48,h+.117,.175,.033,.175,0,0,Math.PI/2);
    box("body",.012,.48,h+.209,.091,.096,.042);
    box("resin",-.219,.48,h+.104,.085,.133,.117);
  }
  for(const {g,m,transforms} of batches.values()){
    const mesh=new T.InstancedMesh(g,m,transforms.length);transforms.forEach((t,i)=>mesh.setMatrixAt(i,t));
    mesh.castShadow=true;mesh.receiveShadow=true;parent.add(mesh);
  }
}
