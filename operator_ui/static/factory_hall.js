/* Original cutaway furniture. All physical overlays use metres in their declared fixture frame. */
function factoryHall(T,scene,scout){
  const cache=new Map(), box=new T.BoxGeometry(1,1,1),tube=new T.CylinderGeometry(.5,.5,1,16);
  const matrix=new T.Object3D(),unitY=new T.Vector3(0,1,0);
  const materials={steel:0x2d464f,beam:0xa45428,ivory:0xb9beb4,store:0x535f56,line:0x475e64,
    yellow:0xc8a04a,wood:0x87603c,light:0xd1cfc2,kraft:0xb68c63,carton:0xa97c53,graphite:0x273437,
    zinc:0x859699,motor:0x47686e,paint:0x65807b,red:0xaf593d,glass:0x465f66,blue:0x4d6571};
  function instance(g,key,x,y,z,sx,sy,sz,rot){
    const bucket=key+(g===box?"b":"t");if(!cache.has(bucket))cache.set(bucket,{g,key,transforms:[]});
    matrix.position.set(x,y,z);matrix.scale.set(sx,sy,sz);matrix.quaternion.identity();
    if(rot)matrix.quaternion.copy(rot);
    matrix.updateMatrix();cache.get(bucket).transforms.push(matrix.matrix.clone());
  }
  const part=(key,x,y,z,a,b,c)=>instance(box,key,x,y,z,a,b,c);
  function rod(key,a,b,width,square=false){
    const start=new T.Vector3(...a),end=new T.Vector3(...b),d=end.sub(start);
    const pos=start.clone().addScaledVector(d,.5),len=d.length();
    const q=new T.Quaternion().setFromUnitVectors(unitY,d.normalize());
    instance(square?box:tube,key,pos.x,pos.y,pos.z,width,len,width,q);
  }
  function racks(x,y,count,tiers){
    const pitch=1.70;
    for(let i=0;i<=count;i++)for(const side of [-.41,.41]){
      part("steel",x+i*pitch,y+side,tiers*.40,.046,.054,tiers*.80);
      part("yellow",x+i*pitch,y+side,.10,.080,.09,.20);
    }
    for(let i=0;i<count;i++){
      const cx=x+(i+.5)*pitch;
      for(let j=0;j<tiers;j++){
        const z=.16+.79*j;
        for(const side of [-.41,.41])part("beam",cx,y+side,z,pitch,.057,.095);
        part("ivory",cx,y,z-.026,pitch-.04,.80,.03);
        for(let k=0;k<2;k++){
          if((i*5+j*3+k)%11===7)continue;
          const bx=cx+(k-.5)*.77,h=.32+((i+j+k)%3)*.077;
          for(const dx of [-.26,0,.26])part("wood",bx+dx,y,z+.078,.072,.68,.083);
          part("wood",bx,y,z+.136,.66,.70,.033);
          part((i+j)%4?"kraft":"blue",bx,y,z+.155+h/2,.61,.64,h);
          part("light",bx+.11,y-.322,z+.23,.14,.004,.063);
          part("graphite",bx-.17,y,z+.156+h,.019,.635,.003);
        }
      }
      rod("steel",[cx-.80,y+.41,.23],[cx+.80,y+.41,tiers*.76],.032,true);
    }
  }
  function conveyor(x,y,len){
    part("line",x,y,.42,len,.84,.12);
    for(const side of [-.44,.44]){part("steel",x,y+side,.49,len,.045,.13);part("yellow",x,y+side,.56,len,.022,.016);}
    for(let i=0;i<Math.floor(len/.15);i++){const xx=x-len/2+.075+i*.15;rod("zinc",[xx,y-.409,.493],[xx,y+.409,.493],.078);}
    for(let xx=x-len/2+.2;xx<x+len/2;xx+=1.4)for(const yy of [-.36,.36]){
      part("steel",xx,y+yy,.22,.07,.07,.44);part("graphite",xx,y+yy,.028,.15,.16,.052);
    }
    part("motor",x+len*.33,y+.51,.36,.28,.24,.22);
  }
  function machine(x,y,index){
    part("graphite",x,y,.12,1.15,1.01,.22);part("ivory",x,y,.75,1.23,1.08,1.18);
    part("glass",x,y-.55,.93,.79,.032,.50);part("steel",x,y-.58,.61,.94,.07,.09);
    part("line",x+.43,y-.60,.85,.16,.07,.19);part("yellow",x-.54,y-.55,.56,.055,.035,.65);
    part("zinc",x,y,1.38,1.13,.95,.065);part("motor",x-.18,y+.10,1.45,.45,.48,.14);
    for(const xx of [-.42,.42])part("zinc",x+xx,y+.35,1.55,.06,.06,.29);
    if(index%2===0)rod("yellow",[x+.38,y-.34,1.4],[x+.38,y-.34,1.64],.06);
  }
  // Retained walls and roof trusses on the far edge, with the observer's side cut away.
  part("steel",3,1.9,-.16,19.2,14.9,.28);
  part("ivory",3,1.9,-.040,19.1,14.8,.075);
  part("store",-.45,3.15,.002,7.0,4.80,.006);part("line",8.58,5.65,.002,5.6,5.8,.006);
  part("paint",-3.65,-1.45,.002,5.1,3.1,.006);
  for(const [x,y,w,h] of [[-.45,3.15,7,4.8],[8.58,5.65,5.6,5.8],[-3.65,-1.45,5.1,3.1]]){
    for(const sign of [-1,1]){part("yellow",x+sign*w/2,y,.010,.026,h,.009);part("yellow",x,y+sign*h/2,.010,w,.026,.009);}
  }
  for(let i=0;i<9;i++){
    const x=-5.7+i*2.12;
    part("ivory",x,9.03,1.24,2.11,.10,2.52);part("glass",x,8.97,2.08,1.93,.033,.51);
    part("steel",x-1.04,8.92,1.63,.082,.13,3.27);
    for(let j=0;j<3;j++)part("zinc",x-.65+j*.64,8.94,2.09,.021,.042,.52);
    for(const h of [2.87,3.31])part("steel",x,8.82,h,2.14,.065,.065);
    rod("steel",[x-1.03,8.82,2.87],[x,8.82,3.31],.040,true);
    rod("steel",[x,8.82,3.31],[x+1.03,8.82,2.87],.040,true);
    part("light",x,8.51,3.03,1.03,.14,.043);
  }
  for(let row=0;row<2;row++)racks(-5.45,3.0+row*2.03,4,3);
  racks(-5.4,7.49,5,3);
  for(let i=0;i<3;i++){machine(7.0+i*1.67,7.46,i);machine(7.0+i*1.67,3.7,i+1);}
  conveyor(8.73,5.57,4.25);
  for(let i=0;i<4;i++)part("blue",7.08+i*.92,5.56,.70,.42,.55,.32);
  // Service cabinets flank the separate scout fixture, leaving its measured throat clear.
  machine(-5.45,-2.56,1);machine(-2.0,-2.55,0);
  for(let i=0;i<6;i++){const x=5.9+i*.13;part("light",x,-2.75,.011,.065,1.12,.008);}
  for(let i=0;i<11;i++)part("yellow",-4.8+i*1.42,-3.46,.012,.68,.038,.008);
  for(const [x,y] of [[-4.9,-.40],[-2.0,-.40],[7.1,2.28],[9.9,2.28],[11.1,2.28]]){
    part("graphite",x,y,.036,.17,.17,.07);rod("yellow",[x,y,.05],[x,y,.64],.081);
    part("light",x,y,.55,.083,.083,.06);
  }
  // Receiving equipment faces the vehicle's left side at its two distinct registered stops.
  for(const [y,top,isBelt] of [[1.80,.26,false],[4.0,.26,true]]){
    const x=4.50,span=isBelt?1.32:.9;
    if(isBelt){conveyor(x,y-.07,span);}
    else{
      for(const z of [top,.68]){
        part("steel",x,y-.07,z-.024,span,.68,.048);
        part("beam",x,y-.41,z-.047,span,.044,.078);
      }
      for(const dx of [-.42,.42])for(const dy of [-.34,.34])part("paint",x+dx,y-.07+dy,.41,.046,.046,.82);
    }
  }
  for(const {g,key,transforms} of cache.values()){
    const m=new T.MeshStandardMaterial({color:materials[key],metalness:["zinc","steel","beam"].includes(key)?.48:.09,roughness:key==="glass"?.22:.67});
    const mesh=new T.InstancedMesh(g,m,transforms.length);transforms.forEach((v,i)=>mesh.setMatrixAt(i,v));mesh.castShadow=true;mesh.receiveShadow=true;scene.add(mesh);
  }
  return factoryScout(T,scene,scout);
}

function factoryScout(T,scene,scout){
  const group=new T.Group();group.position.set(-5,-1.23,0);scene.add(group);
  const links={};for(const name of scout.links){links[name]=new T.Group();group.add(links[name]);}
  for(const p of scout.meshes){
    const g=p.shape==="box"?new T.BoxGeometry(...p.size):p.shape==="sphere"?new T.SphereGeometry(p.radius,22,14):new T.CylinderGeometry(p.radius,p.radius,p.length,18);
    if(p.shape==="cylinder")g.rotateX(Math.PI/2);
    const mesh=new T.Mesh(g,new T.MeshStandardMaterial({color:p.color,metalness:.24,roughness:.6}));
    mesh.position.fromArray(p.pose);mesh.rotation.set(...p.pose.slice(3),"ZYX");mesh.castShadow=true;mesh.receiveShadow=true;(links[p.link]||group).add(mesh);
  }
  const vertices=scout.frames.map(f=>new T.Vector3(f[1][0][0],f[1][0][1],.008));
  group.add(new T.Line(new T.BufferGeometry().setFromPoints(vertices),new T.LineBasicMaterial({color:0xc17c24})));
  return (t,visible)=>{const i=idx({samples:scout.frames},t),frame=scout.frames[i];for(let j=0;j<scout.links.length;j++){
    const link=links[scout.links[j]];link.visible=visible;link.position.fromArray(frame[1][j]);link.quaternion.fromArray(frame[1][j],3);}
    return {time:frame[0],index:i};
  };
}
