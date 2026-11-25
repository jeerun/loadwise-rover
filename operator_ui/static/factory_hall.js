/* Original cutaway furniture. All physical overlays use metres in their declared fixture frame. */
function factoryHall(T,scene,scout,{receivers=true,inspection=true}={}){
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
    const drive=x+len/2-.16;
    part("line",x,y+.479,.45,len-.14,.065,.17);
    for(let i=0;i<Math.floor(len/.15);i++){
      const xx=x-len/2+.075+i*.15;
      for(const yy of [-.46,.46])rod("graphite",[xx,y+yy-.012,.493],[xx,y+yy+.012,.493],.048);
    }
    for(const yy of [-.42,.42]){
      for(let i=0;i<3;i++){const xx=x-len/2+.20+i*(len-.40)/2;
        part("zinc",xx,y+yy,.64,.028,.012,.21);}
      rod("zinc",[x-len/2+.05,y+yy,.72],[x+len/2-.05,y+yy,.72],.021);
    }
    part("steel",drive,y+.50,.407,.17,.18,.157);
    rod("motor",[drive,y+.53,.413],[drive,y+.79,.413],.141);
    for(let i=0;i<7;i++)rod("zinc",[drive,y+.572+i*.028,.413],[drive,y+.579+i*.028,.413],.151);
    rod("graphite",[drive,y+.78,.413],[drive,y+.806,.413],.143);
    part("line",drive,y+.65,.49,.089,.089,.045);
    for(const end of [-1,1]){
      const xx=x+end*(len/2-.15);
      rod("steel",[xx,y-.36,.16],[xx,y+.36,.16],.046,true);
      for(const yy of [-.36,.36])rod("zinc",[xx,y+yy,.024],[xx,y+yy,.088],.041);
    }
  }
  function machine(x,y,index){
    // Stationary, doors parked. The spindle and clamping table occupy a real
    // recess behind two sliding door leaves. Exterior parts are optical only.
    part("graphite",x,y,.14,1.16,1.01,.24);
    part("ivory",x,y,.42,1.23,1.08,.42);
    part("steel",x,y+.42,.92,1.14,.075,.65);
    for(const sign of [-1,1]){
      part("ivory",x+sign*.573,y,1.00,.084,1.07,.77);
      part("ivory",x+sign*.462,y-.538,.97,.196,.072,.69);
      part("glass",x+sign*.455,y-.579,1.018,.143,.009,.351);
      part("graphite",x+sign*.350,y-.559,.963,.017,.041,.56);
      for(const z of [.80,1.04])rod("zinc",[x+sign*.390,y-.577,z],[x+sign*.390,y-.631,z],.016);
      rod("graphite",[x+sign*.390,y-.631,.80],[x+sign*.390,y-.631,1.04],.024);
    }
    part("ivory",x,y-.51,1.326,1.20,.11,.111);
    part("steel",x,y-.56,1.250,1.035,.035,.028);
    part("graphite",x,y-.544,.640,.995,.052,.045);
    part("zinc",x,y,1.387,1.23,1.08,.071);
    part("motor",x-.12,y+.102,1.475,.47,.48,.115);
    part("steel",x,y+.24,.921,.255,.25,.60);
    part("paint",x-.038,y+.04,1.12,.216,.29,.261);
    rod("zinc",[x-.038,y-.030,1.046],[x-.038,y-.030,.987],.114);
    part("graphite",x,y-.055,.675,.68,.40,.068);
    for(let j=0;j<6;j++)part("zinc",x,y-.231+j*.068,.721,.73,.054,.028);
    part("steel",x-.05,y-.025,.761,.254,.19,.060);
    for(const j of [-1,1])part("zinc",x-.05+j*.092,y-.025,.806,.052,.157,.031);
    // Control pendant hangs clear of the sliding leaves.
    rod("steel",[x+.55,y-.47,1.12],[x+.65,y-.65,1.12],.042);
    part("graphite",x+.62,y-.625,1.012,.217,.085,.344);
    part("zinc",x+.62,y-.674,1.013,.198,.014,.322);
    part("glass",x+.62,y-.684,1.072,.165,.011,.112);
    for(let row=0;row<3;row++)for(let col=0;col<4;col++)part("graphite",x+.554+col*.026,y-.685,.991-row*.023,.015,.010,.013);
    rod("red",[x+.682,y-.678,.93],[x+.682,y-.698,.93],.036);
    rod("zinc",[x+.34,y+.36,1.39],[x+.34,y+.36,1.60],.024);
    for(const [j,m] of ["paint","yellow","red"].entries())
      rod(m,[x+.34,y+.36,1.60+j*.043],[x+.34,y+.36,1.639+j*.043],.058);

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
  for(const [end,y,digit] of [[1.35,3.0,1],[1.35,5.03,2],[3.10,7.49,3]]){
    const x=end+.065,z=2.15;
    part("steel",x-.039,y,z,.070,.19,.065);
    part("light",x,y,z,.013,.32,.34);
    const strokes=["abcdef","bc","abdeg","abcdg"];
    function numeral(value,middle){
      const a=.083,b=.006,start=x+.009;
      for(const k of strokes[value]){
        const pos={a:[0,.078],b:[.037,.041],c:[.037,-.041],d:[0,-.079],e:[-.037,-.041],f:[-.037,.041],g:[0,0]}[k];
        const horizontal="adg".includes(k);part("graphite",start,middle+pos[0],z+pos[1],.004,horizontal?a:b,horizontal?b:a);
      }
    }
    numeral(0,y-.071);numeral(digit,y+.071);
  }
  for(let i=0;i<3;i++){machine(7.0+i*1.67,7.46,i);machine(7.0+i*1.67,3.7,i+1);}
  conveyor(8.73,5.57,4.25);
  for(const i of [0,1,3]){
    const x=7.08+i*.92,y=5.56,base=.532; // Roller radius and centre give the physical top.
    part("blue",x,y,base+.019,.42,.54,.038);
    for(const sign of [-1,1]){
      part("blue",x+sign*.201,y,base+.160,.018,.54,.284);
      part("blue",x,y+sign*.261,base+.160,.385,.018,.284);
      part("line",x+sign*.206,y,base+.303,.026,.55,.027);
      part("line",x,y+sign*.266,base+.303,.407,.025,.027);
      for(const u of [-.14,0,.14])part("blue",x+u,y+sign*.273,base+.117,.013,.012,.173);
      part("graphite",x,y+sign*.271,base+.25,.107,.004,.027);
    }
    part("light",x+.11,y-.272,base+.202,.081,.004,.045);
  }
  // Service cabinets flank the separate scout fixture, leaving its measured throat clear.
  machine(-5.45,-2.56,1);machine(-2.0,-2.55,0);
  for(let i=0;i<6;i++){const x=5.9+i*.13;part("light",x,-2.75,.011,.065,1.12,.008);}
  for(let i=0;i<11;i++)part("yellow",-4.8+i*1.42,-3.46,.012,.68,.038,.008);
  for(const [x,y] of [[-4.9,-.40],[-2.0,-.40],[7.1,2.28],[9.9,2.28],[11.1,2.28]]){
    part("graphite",x,y,.036,.17,.17,.07);rod("yellow",[x,y,.05],[x,y,.64],.081);
    part("light",x,y,.55,.083,.083,.06);
  }
  factoryEquipment(part,rod);
  factoryTooling(T,scene);
  if(receivers)installFactoryReceivers(T,data.handoffs,box,tube,instance);
  for(const {g,key,transforms} of cache.values()){
    const m=new T.MeshStandardMaterial({name:key,color:materials[key],metalness:["zinc","steel","beam"].includes(key)?.48:.09,roughness:key==="glass"?.22:.67});
    const mesh=new T.InstancedMesh(g,m,transforms.length);transforms.forEach((v,i)=>mesh.setMatrixAt(i,v));mesh.castShadow=true;mesh.receiveShadow=true;scene.add(mesh);
  }
  return inspection?factoryScout(T,scene,scout):null;
}

function factoryScout(T,scene,scout){
  const group=new T.Group();group.position.set(-5,-1.23,0);scene.add(group);
  const links={};for(const name of scout.links){links[name]=new T.Group();group.add(links[name]);}
  for(const p of scout.meshes){
    if(p.link)continue;
    if(p.shape==="box" && p.size[2]>.20){factoryServiceHousing(T,group,p);continue;}
    const g=p.shape==="box"?new T.BoxGeometry(...p.size):p.shape==="sphere"?new T.SphereGeometry(p.radius,22,14):new T.CylinderGeometry(p.radius,p.radius,p.length,18);
    if(p.shape==="cylinder")g.rotateX(Math.PI/2);
    const mesh=new T.Mesh(g,new T.MeshStandardMaterial({color:p.color,metalness:.24,roughness:.6}));
    mesh.position.fromArray(p.pose);mesh.rotation.set(...p.pose.slice(3),"ZYX");mesh.castShadow=true;mesh.receiveShadow=true;(links[p.link]||group).add(mesh);
  }
  factoryScoutMechanism(T,links,scout);
  const vertices=scout.frames.map(f=>new T.Vector3(f[1][0][0],f[1][0][1],.008));
  group.add(new T.Line(new T.BufferGeometry().setFromPoints(vertices),new T.LineBasicMaterial({color:0xc17c24})));
  return (t,visible)=>{const i=idx({samples:scout.frames},t),frame=scout.frames[i];for(let j=0;j<scout.links.length;j++){
    const link=links[scout.links[j]];link.visible=visible;link.position.fromArray(frame[1][j]);link.quaternion.fromArray(frame[1][j],3);}
    return {time:frame[0],index:i};
  };
}
