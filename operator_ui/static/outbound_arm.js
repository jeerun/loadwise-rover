/* Optical castings for the fixed transfer arm in the outbound tooling bay.
   Each returned Group receives its own recorded world pose. No joint angles,
   workpiece attachment, gripping state or fixture motion are inferred here. */
function makeOutboundArm(T,world,data) {
  const journal=data.poses || data;
  const expected={arm:["base","upper","forearm","quill","tool","finger_l","finger_r"],part:["body"]};
  if(!journal.link_order||Object.keys(journal.link_order).length!==2)throw Error("Unexpected transfer-arm recording");
  const groups={},bins=new Map();
  const color={
    coat:[0xd9d6c9,.40,.25], underside:[0x3a494d,.43,.49], edge:[0x202c30,.53,.34],
    orange:[0xd57933,.37,.37], rubber:[0x232a29,.78,.02], tool:[0xb8b9ad,.28,.78],
    zinc:[0x777e7c,.31,.78], black:[0x303839,.29,.63], brass:[0x977547,.31,.62],
    stock:[0xbd743d,.48,.49], stockFace:[0xd69350,.41,.48], rail:[0x537476,.49,.32]
  };
  const finishes={};
  for(const [name,[c,roughness,metalness]] of Object.entries(color))
    finishes[name]=new T.MeshStandardMaterial({name:"Transfer tooling / "+name,color:c,roughness,metalness});
  for(const [model,names] of Object.entries(expected)){
    const order=journal.link_order[model];
    if(!order||order.length!==names.length||!names.every(v=>order.includes(v)))throw Error("Unknown transfer tooling link set: "+model);
    groups[model]=order.map(name=>{
      const g=new T.Group();g.name=model+"/"+name;g.visible=false;world.add(g);bins.set(g,new Map());return g;
    });
  }
  const link=(model,name)=>groups[model][journal.link_order[model].indexOf(name)];
  const ident=new T.Matrix4();
  // Batch optical meshes by their physical link and finish so small rings,
  // pressure fittings and counterbores do not add individual draw calls.
  function add(station,g,finish,x=0,y=0,z=0,rotation=null) {
    const m=rotation?new T.Matrix4().makeRotationFromEuler(rotation):ident.clone();
    m.setPosition(x,y,z);
    const normalMatrix=new T.Matrix3().getNormalMatrix(m),v=new T.Vector3();
    const bucket=bins.get(station);
    if(!bucket.has(finish))bucket.set(finish,{p:[],n:[],uv:[],i:[]});
    const out=bucket.get(finish),offset=out.p.length/3,attr=g.attributes;
    for(let k=0;k<attr.position.count;k++){
      v.fromBufferAttribute(attr.position,k).applyMatrix4(m);out.p.push(v.x,v.y,v.z);
      v.fromBufferAttribute(attr.normal,k).applyNormalMatrix(normalMatrix);out.n.push(v.x,v.y,v.z);
      out.uv.push(attr.uv?.getX(k)||0,attr.uv?.getY(k)||0);
    }
    if(g.index){for(const j of g.index.array)out.i.push(offset+j);}
    else for(let j=0;j<attr.position.count;j++)out.i.push(offset+j);
    g.dispose();
  }
  const box=(l,f,x,y,z,w,d,h)=>add(l,new T.BoxGeometry(w,d,h),f,x,y,z);
  function round(l,f,x,y,z,rBottom,rTop,h,segments=48){
    add(l,new T.CylinderGeometry(rTop,rBottom,h,segments),f,x,y,z,new T.Euler(Math.PI/2,0,0));
  }
  function fastener(l,x,y,z,size=.0037){
    round(l,"black",x,y,z+.0007,size*1.45,size*1.45,.0014,16);
    round(l,"tool",x,y,z+.0017,size,size,.0017,6);
  }
  function circleBolts(l,x,y,z,r,n,s){
    for(let i=0;i<n;i++){const a=2*Math.PI*(i+.5)/n;fastener(l,x+r*Math.cos(a),y+r*Math.sin(a),z,s);}
  }
  function extrude(l,finish,shape,x,y,z,h,bevel){
    const g=new T.ExtrudeGeometry(shape,{depth:h-2*bevel,bevelEnabled:bevel>0,bevelSegments:3,
      bevelSize:bevel,bevelThickness:bevel,curveSegments:12,steps:1});
    add(l,g,finish,x,y,z+bevel);
  }
  function plate(l,f,x,y,z,w,d,h,r,b=.0015){
    const s=new T.Shape(),a=w/2-b,c=d/2-b,rr=Math.min(r,a,c);
    s.moveTo(-a+rr,-c);s.lineTo(a-rr,-c);s.quadraticCurveTo(a,-c,a,-c+rr);
    s.lineTo(a,c-rr);s.quadraticCurveTo(a,c,a-rr,c);s.lineTo(-a+rr,c);
    s.quadraticCurveTo(-a,c,-a,c-rr);s.lineTo(-a,-c+rr);s.quadraticCurveTo(-a,-c,-a+rr,-c);
    extrude(l,f,s,x,y,z,h,b);
  }
  function boom(l,f,dx,near,far,z,h,b){
    const shape=new T.Shape();
    shape.moveTo(0,-near);
    shape.bezierCurveTo(dx*.30,-near,dx*.58,-far,dx,-far);
    shape.bezierCurveTo(dx+far*1.23,-far,dx+far*1.23,far,dx,far);
    shape.bezierCurveTo(dx*.65,far,dx*.29,near,0,near);
    shape.bezierCurveTo(-near*1.26,near,-near*1.26,-near,0,-near);
    extrude(l,f,shape,0,0,z,h,b);
  }
  function conduit(l,finish,points,r){
    const p=points.map(a=>new T.Vector3(...a));
    const g=new T.TubeGeometry(new T.CatmullRomCurve3(p),Math.max(12,points.length*6),r,9,false);
    add(l,g,finish);
  }

  // The bolted tooling deck tops the previous table at the source flange.
  // Nest top +.035 m relative to this base; the part stays independently posed.
  const base=link("arm","base");
  plate(base,"underside",0,-.230,-.220,1.58,.80,.185,.025,.005);
  plate(base,"black",0,-.230,-.042,1.59,.81,.010,.022,.0015);
  plate(base,"tool",0,-.230,-.032,1.60,.82,.032,.020,.003);
  for(const sx of [-1,1]){
    for(const y of [-.545,.085])fastener(base,sx*.733,y,0,.0055);
    const x=sx*.360,y=-.340;
    plate(base,"black",x,y,.0005,.14,.14,.008,.010);
    plate(base,"zinc",x,y,.0085,.137,.137,.0235,.008);
    plate(base,"underside",x,y,.032,.132,.132,.003,.006,.0005);
    for(const ix of [-1,1])for(const iy of [-1,1])fastener(base,x+.055*ix,y+.055*iy,.0332,.0025);
  }
  for(let col=-5;col<=5;col++)for(let row=0;row<4;row++){
    const x=col*.127,y=-.495+row*.15;
    if(Math.hypot(x,y)<.155||Math.min(Math.hypot(x-.36,y+.34),Math.hypot(x+.36,y+.34))<.125)continue;
    round(base,"black",x,y,.00055,.006,.006,.0011,12);
    round(base,"zinc",x,y,.00117,.0031,.0031,.00032,8);
  }
  plate(base,"rail",0,-.634,-.177,.50,.009,.10,.004,.001);
  for(const x of [-.18,-.12,.12,.18])box(base,"black",x,-.640,-.127,.033,.003,.047);
  round(base,"black",0,0,.009,.104,.104,.018);
  round(base,"tool",0,0,.023,.103,.098,.012);
  circleBolts(base,0,0,.029,.087,8,.0055);
  round(base,"underside",0,0,.052,.082,.080,.045);
  round(base,"coat",0,0,.171,.077,.071,.201);
  round(base,"underside",0,0,.276,.075,.078,.014);
  round(base,"coat",0,0,.302,.078,.087,.045);
  round(base,"black",0,0,.334,.086,.083,.022);
  round(base,"zinc",0,0,.346,.072,.070,.008);
  // Potted harness and bulkhead end at the stationary column.
  conduit(base,"rubber",[[-.055,.032,.178],[-.094,.033,.160],[-.100,.044,.096],[-.099,.064,.055],[-.128,.075,.018]],.0075);
  round(base,"zinc",-.127,.075,.010,.012,.012,.018,8);

  for(const [name,length,near,far] of [["upper",.320,.080,.060],["forearm",.280,.063,.046]]){
    const l=link("arm",name),lower=name==="upper";
    boom(l,"underside",length,near-.003,far-.003,-.018,.018,.003);
    boom(l,"coat",length,near,far,-.001,.035,.005);
    boom(l,"black",length*.78,near*.52,far*.52,.034,.004,.001);
    boom(l,lower?"orange":"underside",length*.78,near*.49,far*.49,.038,.006,.0018);
    for(const x of [length*.30,length*.71])for(const s of [-1,1])fastener(l,x,s*(near*.70),.034,.0028);
    round(l,"underside",0,0,.039,near*.80,near*.79,.011);
    round(l,lower?"tool":"black",0,0,.047,near*.62,near*.56,.009);
    circleBolts(l,0,0,.044,near*.67,8,.0028);
    if(lower){
      round(l,"zinc",length,0,.037,.045,.045,.008);
    }else{
      // This gearbox remains registered to the second arm when the spindle
      // translates. Only the inner quill and tool below it follow prismatic Z.
      round(l,"black",length,0,.040,.043,.043,.014);
      round(l,"coat",length,0,.072,.041,.036,.050);
      round(l,"underside",length,0,.103,.038,.036,.014);
      round(l,"zinc",length,0,.112,.026,.026,.006);
      round(l,"black",length,0,.116,.019,.019,.004);
      circleBolts(l,length,0,.108,.030,6,.0024);
    }
    conduit(l,"rubber",[[length*.16,near*.62,.012],[length*.25,near*.88,.014],
      [length*.65,far*.95,.014],[length*.83,far*.67,.006]],.004);
  }
  const quill=link("arm","quill"),tool=link("arm","tool");
  round(quill,"tool",0,0,.018,.0135,.0135,.252,40);
  round(quill,"brass",0,0,-.104,.0175,.0175,.010);
  round(quill,"black",0,0,-.117,.023,.021,.018);
  round(tool,"tool",0,0,.005,.026,.026,.014);
  plate(tool,"underside",0,0,-.024,.078,.108,.025,.009,.002);
  plate(tool,"coat",0,0,-.033,.077,.105,.010,.006);
  for(const s of [-1,1]){
    box(tool,"zinc",s*.029,0,-.035,.009,.091,.004);
    fastener(tool,s*.028,-.037,-.0009,.0024);
    fastener(tool,s*.028,.037,-.0009,.0024);
  }
  for(const [name,sign] of [["finger_l",1],["finger_r",-1]]){
    const l=link("arm",name);
    // The inward face coincides with the actual 12 mm pad thickness.
    plate(l,"tool",0,sign*.001,.008,.063,.010,.018,.0015,.0007);
    plate(l,"black",0,sign*.001,-.0255,.064,.010,.034,.002,.0007);
    box(l,"rubber",0,-sign*.0055,-.011,.065,.001,.030);
    for(const x of [-.021,.021])box(l,"zinc",x,sign*.0061,-.008,.007,.0008,.010);
  }
  const part=link("part","body");
  plate(part,"stock",0,0,-.030,.072,.076,.060,.007,.0014);
  plate(part,"stockFace",0,0,.028,.067,.071,.002,.006,.00045);
  for(const x of [-.017,.017]){
    round(part,"black",x,0,.03035,.0065,.0065,.0007,24);
    round(part,"brass",x,0,.03085,.0038,.0038,.0004,16);
  }
  for(const [group,byFinish] of bins)for(const [finish,p] of byFinish){
    const g=new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute(p.p,3));
    g.setAttribute("normal",new T.Float32BufferAttribute(p.n,3));
    g.setAttribute("uv",new T.Float32BufferAttribute(p.uv,2));
    g.setIndex(p.i);g.computeBoundingSphere();
    const mesh=new T.Mesh(g,finishes[finish]);
    mesh.name=group.name+" / "+finish;mesh.castShadow=mesh.receiveShadow=true;group.add(mesh);
  }
  return groups;
}
