/* The ground carrier and both sidings share the registered factory metre frame.
   All carriage motion is taken from the approved route journal. */
function groundFreightWorkshop(T){
  const colors={
    paint:[0x315b5a,.39,.38],lower:[0x283436,.40,.53],steel:[0x91999b,.29,.78],
    bright:[0xb5b7a9,.28,.80],guard:[0x394342,.66,.17],rubber:[0x252a29,.88,.02],
    amber:[0xd48235,.40,.31],ivory:[0xd6d2bc,.49,.20],glass:[0x152b2d,.21,.31],
    white:[0xf1ead6,.29,.12],timber:[0xb4885e,.79,.00],timberEnd:[0xc6a178,.78,.00],board:[0xc6a579,.79,.01],
    fog:[0xbab8a6,.43,.39],container:[0x59686b,.51,.33],graphite:[0x394548,.45,.45],
    cinch:[0xa55025,.73,.07],burnt:[0xb96b37,.35,.37],bronze:[0x95784b,.35,.60],lens:[0x263e4a,.12,.57],
    carton:[0xb99c72,.78,.00],chalk:[0xd6cdae,.86,.00],floor:[0xc9cac0,.86,.01],
    strip:[0xccaa5d,.70,.03],bay:[0x465f56,.79,.02],char:[0x4d5852,.78,.03]
  };
  const mats=Object.fromEntries(Object.entries(colors).map(([k,[color,roughness,metalness]])=>
    [k,new T.MeshStandardMaterial({name:"GF / "+k,color,roughness,metalness})]));
  if(typeof document!=="undefined"){
    const loader=new T.TextureLoader();
    function surface(uri,color=false){
      const map=loader.load(uri);map.wrapS=map.wrapT=T.RepeatWrapping;map.anisotropy=4;
      if(color)map.colorSpace=T.SRGBColorSpace;
      return map;
    }
    const source=document.getElementById("groundFinish");
    if(source){
      const maps=JSON.parse(source.textContent);
      const groups={powder:["paint","fog","ivory","lower","container","graphite","burnt"],brushed:["bright","steel","bronze"],rubber:["rubber","guard"]};
      for(const [finish,keys] of Object.entries(groups)){
        const pair=maps[finish],normal=surface(pair.normal),roughness=surface(pair.roughness);
        for(const k of keys){mats[k].normalMap=normal;mats[k].normalScale.setScalar(finish==="brushed"?.16:.26);mats[k].roughnessMap=roughness;mats[k].roughness=.86;}
      }
    }
    const ply=document.getElementById("groundPlywood");
    if(ply){const wood=surface("data:image/jpeg;base64,"+ply.textContent.trim(),true);
      for(const [k,tint] of [["timber",0xac8c69],["timberEnd",0xd2b997],["board",0xe0c5a2]]){mats[k].map=wood;mats[k].color.setHex(tint);}
    }
  }
  const cube=new T.BoxGeometry(1,1,1),cylinder=new T.CylinderGeometry(.5,.5,1,42),hex=new T.CylinderGeometry(.5,.5,1,6);
  const batches=new Map(),tmp=new T.Object3D(),upright=new T.Euler(Math.PI/2,0,0);
  const group=(parent,name)=>{const g=new T.Group();g.name=name;parent.add(g);return g;};
  function put(parent,key,geo,x,y,z,w,d,h,e){
    if(!batches.has(parent))batches.set(parent,new Map());
    const buckets=batches.get(parent),id=key+geo.uuid;
    if(!buckets.has(id))buckets.set(id,{geometry:geo,mat:mats[key],matrices:[]});
    tmp.position.set(x,y,z);tmp.scale.set(w,d,h);if(e)tmp.rotation.copy(e);else tmp.rotation.set(0,0,0);tmp.updateMatrix();
    buckets.get(id).matrices.push(tmp.matrix.clone());
  }
  const box=(p,k,x,y,z,w,d,h,e)=>put(p,k,cube,x,y,z,w,d,h,e);
  const axle=(p,k,x,y,z,diam,w)=>put(p,k,cylinder,x,y,z,diam,w,diam);
  const post=(p,k,x,y,z,diam,h)=>put(p,k,cylinder,x,y,z,diam,h,diam,upright);
  const bolt=(p,x,y,z,diam,vertical=true)=>put(p,"bright",hex,x,y,z,diam,.007,diam,vertical?upright:null);
  function finish(){
    for(const [p,b] of batches)for(const {geometry,mat,matrices} of b.values()){
      const mesh=new T.InstancedMesh(geometry,mat,matrices.length);mesh.name=mat.name;
      matrices.forEach((m,i)=>mesh.setMatrixAt(i,m));mesh.computeBoundingSphere();mesh.castShadow=mesh.receiveShadow=true;p.add(mesh);
    }
    batches.clear();
  }
  function shell(p,name,key,x,y,z,w,d,h,r){
    const shape=new T.Shape(),a=w/2,b=d/2;
    r=Math.min(r,a*.40,b*.40);
    shape.moveTo(-a+r,-b);shape.lineTo(a-r,-b);shape.quadraticCurveTo(a,-b,a,-b+r);
    shape.lineTo(a,b-r);shape.quadraticCurveTo(a,b,a-r,b);shape.lineTo(-a+r,b);shape.quadraticCurveTo(-a,b,-a,b-r);
    shape.lineTo(-a,-b+r);shape.quadraticCurveTo(-a,-b,-a+r,-b);
    const bevel=Math.min(.008,h*.13);
    const g=new T.ExtrudeGeometry(shape,{depth:h-2*bevel,bevelEnabled:true,bevelSegments:2,bevelSize:bevel,bevelThickness:bevel,curveSegments:5});
    const mesh=new T.Mesh(g,mats[key]);mesh.name=name;mesh.position.set(x,y,z-h/2+bevel);mesh.castShadow=mesh.receiveShadow=true;p.add(mesh);
  }
  // Closed independently chamfered rings. The ring dimensions vary in both
  // horizontal directions, so shoulders, skid and glass have real depth.
  function casting(parent,name,key,levels){
    const verts=[],uvs=[];
    function triangle(a,b,c){verts.push(...a,...b,...c);for(const v of [a,b,c])uvs.push((v[0]+v[1])/.12,v[2]/.12);}
    const rings=levels.map(([z,back,front,width,cb,cf])=>{
      const y=width/2;
      return [[back,-y+cb],[back+cb,-y],[front-cf,-y],[front,-y+cf],[front,y-cf],[front-cf,y],[back+cb,y],[back,y-cb]].map(a=>[...a,z]);
    });
    for(let i=0;i<rings.length-1;i++)for(let j=0;j<8;j++){
      const k=(j+1)%8,A=rings[i],B=rings[i+1];
      triangle(A[j],A[k],B[k]);triangle(A[j],B[k],B[j]);
    }
    for(let j=1;j<7;j++){triangle(rings[0][0],rings[0][j+1],rings[0][j]);triangle(rings.at(-1)[0],rings.at(-1)[j],rings.at(-1)[j+1]);}
    const geo=new T.BufferGeometry();geo.setAttribute("position",new T.Float32BufferAttribute(verts,3));geo.setAttribute("uv",new T.Float32BufferAttribute(uvs,2));geo.computeVertexNormals();
    const mesh=new T.Mesh(geo,mats[key]);mesh.name=name;mesh.castShadow=mesh.receiveShadow=true;parent.add(mesh);return mesh;
  }
  function cheek(parent,name,finish,side,y,depth,shape){
    const geo=new T.ExtrudeGeometry(shape,{depth,bevelEnabled:true,bevelSize:.003,bevelThickness:.003,bevelSegments:2,curveSegments:8});
    geo.rotateX(Math.PI/2);geo.translate(0,side===-1?-y:y+depth,0);
    const mesh=new T.Mesh(geo,mats[finish]);mesh.name=name;mesh.castShadow=mesh.receiveShadow=true;parent.add(mesh);
  }
  function rod(parent,key,a,b,r){
    const v=new T.Vector3(...a),u=new T.Vector3(...b).sub(v),len=u.length();
    const mesh=new T.Mesh(new T.CylinderGeometry(r,r,len,14),mats[key]);mesh.position.copy(v).addScaledVector(u,.5);
    mesh.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),u.normalize());mesh.name="Mounted "+key+" line";mesh.castShadow=true;parent.add(mesh);
  }
  function sign(p,name,text,sub,x,y,z,w,h,facing="floor"){
    if(typeof document==="undefined")return;
    const canvas=document.createElement("canvas");canvas.width=768;canvas.height=160;
    const g=canvas.getContext("2d"),onFloor=facing==="floor";
    g.fillStyle=onFloor?"#546b5d":"#dcd8c5";g.fillRect(0,0,768,160);
    g.fillStyle=onFloor?"#e1d9ba":"#283632";g.textBaseline="top";g.font="bold 73px Arial";g.fillText(text,29,10,700);
    g.fillRect(30,99,696,2);g.font="32px Arial";g.fillText(sub,29,111,704);
    const tex=new T.CanvasTexture(canvas);tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=4;
    const mesh=new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshStandardMaterial({map:tex,roughness:.73,metalness:.05}));
    mesh.name=name;mesh.position.set(x,y,z);if(!onFloor){mesh.rotation.set(Math.PI/2,0,facing==="east"?Math.PI/2:facing==="west"?-Math.PI/2:facing==="north"?Math.PI:0,"ZXY");}p.add(mesh);
  }
  function horizontal(p,name,mat,x0,x1,y0,y1,z){
    const g=new T.PlaneGeometry(x1-x0,y1-y0),position=g.attributes.position,uv=g.attributes.uv;
    for(let i=0;i<position.count;i++)uv.setXY(i,(position.getX(i)+(x0+x1)/2)/3,(position.getY(i)+(y0+y1)/2)/3);
    const mesh=new T.Mesh(g,mat);mesh.name=name;mesh.position.set((x0+x1)/2,(y0+y1)/2,z);mesh.receiveShadow=true;p.add(mesh);return mesh;
  }
  function floorTexture(){
    const floor=mats.floor;
    if(typeof document==="undefined")return floor;
    const load=(id,isColor)=>{const bytes=document.getElementById(id)?.textContent.trim();if(!bytes)return null;
      const t=new T.TextureLoader().load("data:image/jpeg;base64,"+bytes);t.wrapS=t.wrapT=T.RepeatWrapping;t.anisotropy=4;
      if(isColor)t.colorSpace=T.SRGBColorSpace;return t;};
    floor.map=load("groundAlbedo",true);floor.normalMap=load("groundNormal",false);floor.normalScale.set(.17,.17);
    // The photographed aggregate remains visible beneath a neutral sealed
    // shop-floor finish, much as the walkable coating softens the coarse grain.
    if(floor.map)floor.onBeforeCompile=shader=>{
      shader.fragmentShader=shader.fragmentShader.replace("#include <map_fragment>",
        "#include <map_fragment>\nfloat gfl=dot(diffuseColor.rgb,vec3(.2126,.7152,.0722));diffuseColor.rgb=vec3(.24,.258,.25)*.70+gfl*vec3(.29,.30,.29);");
    };
    return floor;
  }
  return {mats,group,box,axle,post,bolt,shell,casting,cheek,rod,finish,sign,horizontal,floorTexture};
}

// A reduced optical view of the very same surveyed E/F shipping hall. Only
// export-authored fixture coordinates are used; none of these props are actors.
function groundFreightShippingContext(T,kit,parent,hall,originalE){
  if(!hall)return;
  const {box,axle,bolt,sign,mats,horizontal}=kit;
  const [xmin,xmax,ymin,ymax]=hall.bounds_xy_m,fullMin=originalE?xmin:hall.upstream_bounds_xy_m[0];
  const wallH=hall.shell.north_height_m,wallT=hall.shell.wall_thickness_m;
  box(parent,"ivory",(xmax+fullMin)/2,ymax,wallH/2,xmax-fullMin,wallT,wallH);
  for(let x=fullMin+.30;x<xmax;x+=2.66){
    box(parent,"lower",x,ymax-.116,wallH/2,.086,.091,wallH);
    for(let z=.23;z<wallH-.2;z+=.35)box(parent,"steel",x+1.30,ymax-.11,z,2.50,.024,.016);
  }
  const [dx,dy]=hall.door.center_xy_m,w=hall.door.clear_width_m,z=hall.door.frame_height_m;
  // The fixed east/west wall has an open aperture. Its door motor/curtain
  // trial is a separate experiment; this route draws no moving shutter.
  for(const [a,b] of [[ymin,dy-w/2],[dy+w/2,ymax]]){
    const h=a===ymin?.31:hall.shell.height_m;
    box(parent,"ivory",dx,(a+b)/2,h/2,.13,b-a,h);
    box(parent,"steel",dx,(a+b)/2,h-.027,.155,b-a,.054);
  }
  for(const side of [-1,1]){
    const cy=dy+side*(w/2+.074);
    box(parent,"lower",dx,cy,z/2,.16,.132,z);
    box(parent,"steel",dx-.091,cy,z/2,.023,.084,z-.073);
    box(parent,"amber",dx-.105,cy,.45,.014,.103,.54);
    box(parent,"lower",dx,cy,.038,.285,.20,.076);
  }
  box(parent,"steel",dx,dy,z-.08,.185,w+.32,.156);
  for(const f of hall.fixtures){
    const [x,y]=f.center_xy_m,[l,d,h]=f.size_m;
    if(f.kind==="rack"){
      for(const sx of [-1,0,1])for(const sy of [-1,1]){
        const px=x+sx*(l/2-.05),py=y+sy*(d/2-.045);
        box(parent,"paint",px,py,h/2,.073,.078,h);box(parent,"amber",px,py,.23,.091,.097,.45);
      }
      for(const level of [.20,.49,.76]){
        const z=level*h;
        box(parent,"steel",x,y,z,l-.07,d-.10,.048);
        for(const sy of [-1,1])box(parent,"amber",x,y+sy*(d/2-.067),z+.006,l-.09,.068,.097);
        for(const sx of [-1,0,1]){
          const px=x+sx*l*.305,bh=.33+((level*5.2+sx+1)%1)*.22;
          box(parent,"carton",px,y,z+.055+bh/2,l*.24,d*.70,bh);
          box(parent,"board",px,y,z+.056+bh,l*.032,d*.70,.002);
        }
      }
    }else if(f.kind==="roller"||f.kind==="bench"){
      for(const sx of [-1,1])for(const sy of [-1,1]){
        const px=x+sx*(l/2-.094),py=y+sy*(d/2-.089);
        box(parent,"lower",px,py,h*.46,.074,.076,h*.92);box(parent,"steel",px,py,.026,.116,.126,.052);
      }
      if(f.kind==="roller"){
        for(const side of [-1,1])box(parent,"paint",x,y+side*(d/2-.034),h-.084,l,.067,.158);
        for(let i=.10;i<l-.06;i+=.124)axle(parent,"steel",x-l/2+i,y,h-.037,.071,d-.11);
      }else box(parent,"board",x,y,h-.035,l,d,.07);
    }else if(f.kind==="pallet"){
      for(const sy of [-1,0,1])box(parent,"timber",x,y+sy*d*.37,.070,l,.115,.14);
      box(parent,"board",x,y,.147,l,d,.034);
      box(parent,"carton",x,y,(h+.164)/2,l-.092,d-.083,h-.164);
      for(const sx of [-1,1])box(parent,"chalk",x+sx*l*.28,y,h+.001,.029,d-.09,.002);
    }
  }
  sign(parent,"Surveyed shipping department","SHIPPING / F","DISPATCH HALL",xmax-3.15,ymax-.137,wallH-.64,2.3,.50,"south");
}

// Only the chassis SE(2) state and declared lift/handling states come from the
// route model. Wheel rotation is a display conversion of travelled distance.
function buildGroundFreightMesh(T,world,{site,shippingF,roads,outbound}){
  if(site?.schema!=="loadwise-ground-freight/1"||!site.stations?.length)throw Error("Registered ground freight survey required");
  const kit=groundFreightWorkshop(T),{group,box,axle,post,bolt,shell,finish,sign,horizontal}=kit;
  const root=group(world,"E–F shared aisle"),fixed=group(root,"Registered ground freight floor");
  const body=group(root,"Low-lift pallet AGV"),fork=group(body,"Source-height fork carriage"),load=group(root,"Single 120 kg gross pallet");
  const {vehicle:v,load:ld}=site,f=v.fork;
  const stations=site.stations,dep=stations[0],arr=stations[1];
  const headBack=-v.length_m*.5,headFront=f.heel_x_m-.037,headLength=headFront-headBack;
  const cx=(headBack+headFront)/2,bodyW=v.width_m,gr=.085;
  const {casting,cheek,rod}=kit;
  const wheelX=cx-.106,head=group(body,"Cast service head / segmented body");
  // A graphite keel leaves the two drive wheels open from both sides.
  casting(head,"Subframe keel","lower",[[.106,-.827,-.144,.624,.060,.030],[.127,-.864,-.117,.687,.071,.032],
    [.245,-.866,-.101,.700,.089,.034],[.257,-.814,-.103,.663,.058,.030]]);
  casting(head,"Chamfered battery cradle","paint",[[.191,-.839,-.125,.717,.068,.049],[.220,-.892,-.094,.817,.091,.041],
    [.417,-.904,-.103,.857,.089,.043],[.469,-.854,-.125,.846,.071,.044],[.482,-.821,-.132,.781,.062,.044]]);
  casting(head,"Recessed wraparound scanner belt","glass",[[.451,-.854,-.152,.749,.057,.052],[.467,-.897,-.148,.848,.097,.048],
    [.516,-.907,-.137,.854,.097,.042],[.531,-.854,-.130,.821,.071,.048]]);
  casting(head,"Sloping pearl upper armature","ivory",[[.508,-.880,-.146,.848,.075,.044],[.523,-.916,-.135,.892,.110,.042],
    [.552,-.912,-.131,.911,.107,.046],[.614,-.843,-.154,.876,.100,.058],
    [.670,-.690,-.171,.750,.071,.080],[.675,-.659,-.190,.703,.068,.061]]);
  casting(head,"Floating graphite hatch seal","guard",[[.666,-.677,-.187,.649,.042,.052],[.681,-.673,-.181,.654,.045,.053]]);
  casting(head,"Cast satin equipment hatch","paint",[[.680,-.671,-.183,.650,.046,.052],[.697,-.669,-.184,.647,.054,.051],
    [.712,-.635,-.204,.604,.062,.066]]);
  for(const side of [-1,1]){
    // The profile is cut away over the true drive tyre and around a recessed
    // vertical cooling aperture. Separate ribs taper back to the cast shoulder.
    const profile=new T.Shape();
    profile.moveTo(-.875,.218);profile.lineTo(-.830,.164);profile.lineTo(wheelX-.102,.144);
    profile.quadraticCurveTo(wheelX-.088,.188,wheelX-.040,.195);profile.quadraticCurveTo(wheelX+.063,.214,wheelX+.105,.157);
    profile.lineTo(-.223,.166);profile.lineTo(-.115,.236);profile.lineTo(-.120,.420);profile.lineTo(-.189,.482);
    profile.lineTo(-.664,.473);profile.lineTo(-.860,.390);profile.closePath();
    const hole=new T.Path();hole.moveTo(-.558,.280);hole.lineTo(-.553,.332);hole.lineTo(-.348,.367);hole.lineTo(-.327,.352);hole.lineTo(-.345,.282);hole.closePath();profile.holes.push(hole);
    cheek(head,"Wheel-arch service cheek", "graphite",side,.426,.039,profile);
    const backing=new T.Shape();backing.moveTo(-.577,.266);backing.lineTo(-.571,.356);backing.lineTo(-.325,.389);backing.lineTo(-.302,.348);backing.lineTo(-.319,.270);backing.closePath();
    cheek(head,"Cooling plenum", "guard",side,.422,.005,backing);
    for(let j=0;j<6;j++)box(head,"steel",-.523+j*.031,side*.438,.310+j*.002,.010,.011,.052,new T.Euler(0,.30,0));
    for(const [x,z] of [[-.817,.287],[-.695,.424],[-.208,.432],[-.171,.244]])bolt(head,x,side*.465,z,.021,false);
    const lip=new T.Shape();lip.moveTo(-.859,.402);lip.lineTo(-.692,.477);lip.lineTo(-.189,.489);
    lip.lineTo(-.154,.515);lip.lineTo(-.660,.520);lip.lineTo(-.854,.439);lip.closePath();
    cheek(head,"Matching swept body reveal","burnt",side,.432,.021,lip);
    const bumper=new T.Shape();bumper.moveTo(-.914,.155);bumper.lineTo(-.900,.214);bumper.lineTo(-.800,.236);
    bumper.lineTo(-.747,.188);bumper.lineTo(-.764,.142);bumper.lineTo(-.866,.130);bumper.closePath();
    cheek(head,"Replaceable corner impact shoe","guard",side,.403,.048,bumper);
    box(head,"paint",-.822,side*.451,.175,.098,.013,.024,new T.Euler(0,-.13,0));
    const tower=new T.Shape();tower.moveTo(-.284,.295);tower.lineTo(-.119,.252);tower.lineTo(-.064,.302);tower.lineTo(-.058,.804);
    tower.quadraticCurveTo(-.059,.864,-.108,.897);tower.lineTo(-.156,.910);tower.lineTo(-.207,.880);tower.lineTo(-.192,.736);tower.closePath();
    const lightening=new T.Path();lightening.moveTo(-.175,.708);lightening.lineTo(-.153,.827);lightening.lineTo(-.109,.830);lightening.lineTo(-.094,.690);
    lightening.lineTo(-.104,.559);lightening.lineTo(-.141,.541);lightening.closePath();tower.holes.push(lightening);
    cheek(head,"Split lift guide / bearing opening","ivory",side,.244,.091,tower);
    box(head,"steel",-.081,side*.222,.588,.039,.037,.576);
    box(head,"lower",-.111,side*.216,.535,.021,.030,.492);
    rod(head,"bright",[-.208,side*.160,.494],[-.153,side*.164,.797],.015);
    rod(head,"graphite",[-.218,side*.160,.409],[-.186,side*.162,.617],.025);
    const axis=group(head,"Mounted trunnion hub");axis.position.set(-.143,side*.335,.823);
    axle(axis,"graphite",0,0,0,.104,.022);axle(axis,"steel",0,side*.014,0,.066,.013);bolt(axis,0,side*.021,0,.026,false);
    for(const y of [.145,.252])bolt(head,-.578,side*y,.713,.019);
    box(head,"graphite",-.325,side*.256,.718,.097,.035,.008);box(head,"steel",-.325,side*.256,.722,.071,.020,.007);
  }
  box(head,"lower",-.129,0,.836,.089,.515,.085);
  box(head,"graphite",-.118,0,.898,.093,.480,.057);
  sign(head,"Service asset registration","GF 01","E–F  /  MATERIAL HANDLING",-.308,-.470,.412,.216,.045,"south");
  // The crown overhang shades the band. Lenses have concentric recesses and
  // separate glass/metal surfaces; all components remain within the hull.
  const eye=group(head,"Inset duplex service cassette");eye.position.set(-.901,0,.485);eye.rotation.z=Math.PI/2;
  for(const y of [-.128,.128]){
    axle(eye,"guard",y,0,0,.097,.024);axle(eye,"steel",y,.007,0,.077,.019);
    axle(eye,"lower",y,.013,0,.064,.015);axle(eye,"lens",y,.018,0,.049,.008);axle(eye,"bright",y+.009,.020,.010,.009,.004);
  }
  for(const y of [-.265,.265]){
    box(head,"fog",-.904,y,.500,.012,.114,.030);box(head,"white",-.910,y,.503,.007,.095,.012);
  }
  rod(head,"guard",[-.15,.185,.782],[-.224,.178,.777],.012);
  rod(head,"guard",[-.224,.178,.777],[-.266,.165,.724],.012);
  rod(head,"guard",[-.266,.165,.724],[-.291,.128,.697],.012);
  const forkL=f.length_m,forkTop=f.lowered_top_m,datum=f.heel_x_m,fw=f.width_m,thick=f.thickness_m;
  const wheelAxes=[],links=[];
  function rolling(parent,name,x,y,r,width,side,driven){
    const h=group(parent,name);h.position.set(x,y,r);wheelAxes.push({group:h,x,y,r});
    axle(h,"rubber",0,0,0,r*2,width);
    axle(h,"lower",0,side*(width/2-.004),0,r*1.51,.010);
    axle(h,"steel",0,side*(width/2+.001),0,r*.86,.008);
    for(let j=0;j<4;j++)bolt(h,Math.sin(j*Math.PI/2)*r*.54,side*(width/2+.012),Math.cos(j*Math.PI/2)*r*.54,r*.14,false);
    if(driven){
      const wall=new T.Mesh(new T.TorusGeometry(r*.794,r*.138,8,44),kit.mats.rubber);wall.name="Moulded tyre bead";
      wall.position.y=side*(width*.5-.001);wall.rotation.x=Math.PI/2;wall.castShadow=true;h.add(wall);
      axle(h,"graphite",0,side*(width*.5+.005),0,r*1.29,.014);
      axle(h,"bronze",0,side*(width*.5+.012),0,r*.84,.013);
      axle(h,"steel",0,side*(width*.5+.016),0,r*.46,.011);
      for(let j=0;j<6;j++){const a=j*Math.PI/3;bolt(h,Math.sin(a)*r*.47,side*(width*.5+.018),Math.cos(a)*r*.47,.013,false);}
    }
    if(driven)for(let j=0;j<16;j++){
      const a=j*Math.PI/8;box(h,"guard",Math.sin(a)*(r-.0048),side*width*.07,Math.cos(a)*(r-.0048),.017,width*.78,.006,new T.Euler(0,a,0));
    }
  }
  for(const side of [-1,1])rolling(body,"Power wheel "+side,cx-.106,side*(bodyW*.5-.082),gr,.119,side,true);
  for(const cy of f.center_y_m){
    const signY=cy<0?-1:1,rollerX=datum+forkL*.777;
    const deckBegin=datum,wellBegin=rollerX-.074,tip=datum+forkL;
    box(fork,"amber",(deckBegin+wellBegin)/2,cy,-thick/2,wellBegin-deckBegin,fw,thick);
    for(const edge of [-1,1])box(fork,"amber",(wellBegin+tip)/2,cy+edge*(fw/2-.008),-thick/2,tip-wellBegin,.016,thick);
    box(fork,"steel",tip-.051,cy,-thick*.48,.102,fw-.024,thick*.87);
    box(fork,"lower",datum+.007,cy,.110,.067,fw-.011,.268);
    box(fork,"steel",datum+.012,cy,.239,.071,fw-.022,.022);
    axle(fork,"graphite",datum-.002,cy,.162,.087,fw+.014);
    axle(fork,"bright",datum-.002,cy+signY*(fw*.5+.006),.162,.051,.013);
    box(fork,"bright",datum+forkL*.35,cy+signY*(fw/2-.004),-.034,forkL*.44,.008,.012);
    for(const x of [datum+.087,tip-.075])bolt(fork,x,cy,-.003,.017);
    // Painted cartridge with an open wheel pocket. The roller stays at floor level.
    rolling(body,"Fork load roller "+signY,rollerX,cy,.0325,fw-.058,signY,false);
    for(const edge of [-1,1]){
      const linkage=new T.Mesh(new T.BoxGeometry(.018,.012,1),kit.mats.steel);linkage.name="Roller carrier arm";linkage.castShadow=true;body.add(linkage);
      links.push({object:linkage,x:rollerX,y:cy+edge*(fw*.5-.018)});
    }
  }
  const [l,w,h]=ld.size_m,runnerH=ld.entry_top_m,runnerW=ld.runner_width_m,boardH=.035;
  // Each runner is a single piece of timber. The slatted top, corner
  // extrusions and closed case preserve the registered width and the shared
  // openings for the two actual forks.
  for(const y of ld.runner_center_y_m){
    box(load,"timber",0,y,runnerH/2,l,runnerW,runnerH);
    for(const end of [-1,1])for(const offset of [-.025,.025])
      box(load,"bronze",end*(l/2-.017),y+offset,runnerH*.94,.007,.006,.004);
  }
  for(let i=0;i<8;i++){
    const y=-w/2+(i+.5)*w/8;
    box(load,i%3===0?"timberEnd":"board",0,y,runnerH+boardH/2,l,w/8-.0026,boardH);
    for(const x of [-.341,.341])post(load,"graphite",x,y,runnerH+boardH-.0008,.006,.002);
  }
  const z0=runnerH+boardH,z1=h,cz=(z0+z1)/2,binL=l-.095,binW=w-.077,binH=z1-z0;
  const xFace=binL/2,yFace=binW/2;
  // Folded steel chassis, panels set back from the corner extrusions.
  shell(load,"Pallet box / rolled base frame","lower",0,0,z0+.026,binL+.014,binW+.013,.044,.031);
  shell(load,"Pallet box / recessed side wall","container",0,0,cz,binL-.025,binW-.034,binH-.058,.027);
  shell(load,"Pallet box / dark lid gasket","guard",0,0,z1-.060,binL+.009,binW+.012,.014,.032);
  shell(load,"Brushed lid rim","steel",0,0,z1-.039,binL+.017,binW+.019,.032,.031);
  shell(load,"Pressed lid centre","fog",0,0,z1-.021,binL-.028,binW-.022,.022,.032);
  for(const ex of [-1,1])for(const ey of [-1,1]){
    const x=ex*(xFace-.019),y=ey*(yFace-.018);
    box(load,"steel",x,y,cz,.044,.043,binH-.064);
    box(load,"graphite",x+ex*.014,y-ey*.018,cz,.013,.063,binH-.108);
    box(load,"graphite",x-ex*.023,y+ey*.014,cz,.063,.014,binH-.108);
    shell(load,"Impact corner / stacking socket","burnt",x-ex*.015,y-ey*.014,z1-.044,.094,.091,.067,.012);
    shell(load,"Lower corner shoe","graphite",x-ex*.007,y-ey*.007,z0+.052,.080,.078,.073,.012);
    bolt(load,x-ex*.012,y-ey*.015,z1-.011,.018);
  }
  // The sides and ends are separate pressings. Ridged channels and recessed tie
  // handles are readable even viewed from fork-forward, beside the cargo.
  for(const side of [-1,1]){
    const y=side*(yFace-.011),x=side*(xFace-.008);
    for(const p of [-.27,-.16,.16,.27]){
      box(load,"graphite",p,y,cz-.010,.045,.030,binH*.64);
      box(load,"container",p,y+side*.016,cz-.008,.021,.010,binH*.58);
    }
    for(const p of [-.43,-.21,0,.21,.43]){
      box(load,"graphite",x,p,cz-.016,.034,.051,binH*.62);
      box(load,"container",x+side*.018,p,cz-.014,.010,.026,binH*.56);
    }
    box(load,"guard",0,side*(yFace+.006),cz+.116,.217,.022,.060);
    box(load,"steel",0,side*(yFace+.021),cz+.126,.154,.011,.016);
    const yGrab=side*.335;
    box(load,"lower",side*(xFace+.016),yGrab,cz+.106,.020,.145,.069);
    box(load,"steel",side*(xFace+.027),yGrab,cz+.125,.010,.104,.013);
    // Woven securing bands run continuously over the actual lid and meet
    // their mechanical over-centre catches on the two end plates.
    const lane=side*.312;
    box(load,"cinch",0,lane,z1-.004,binL+.058,.039,.006);
    for(const end of [-1,1]){
      const bx=end*(xFace+.026);
      box(load,"cinch",bx,lane,cz,.007,.039,binH-.017);
      box(load,"lower",bx+end*.004,lane,cz-.033,.016,.055,.094);
      box(load,"steel",bx+end*.012,lane,cz-.033,.011,.041,.073);
      box(load,"burnt",bx+end*.017,lane,cz-.022,.006,.028,.041);
    }
  }
  for(const x of [-.173,.173])box(load,"graphite",x,0,z1-.008,.017,binW-.13,.006);
  sign(load,"Stamped dispatch note / side","E   /   F","120 KG     ·     WEST 04",-.034,-yFace-.022,cz-.014,.257,.068,"south");
  sign(load,"Stamped dispatch note / end","E—F  04","120 KG GROSS    |    STOW LEVEL",xFace+.031,.087,cz+.013,.286,.075,"east");
  sign(load,"Back plate","120 kg","RETURNABLE  /  GF01", -xFace-.029,-.065,cz+.016,.223,.069,"west");
  // Set-down pockets are paint, with no mast, pits or permanent equipment in the travel aisle.
  const xmin=dep.xy_m[0]-3.8,xmax=arr.xy_m[0]+3.8;
  const y0=shippingF?.upstream_bounds_xy_m[2]??-5.55,y1=shippingF?.upstream_bounds_xy_m[3]??9.35;
  horizontal(fixed,"Level floor",kit.floorTexture(),xmin,xmax,y0,y1,0);
  const gateY=shippingF.door.center_xy_m[1],yLow=gateY-shippingF.door.clear_width_m/2;
  for(const r of roads||[]){
    const [[ax,ay],[bx,by]]=r.ends;
    if(Math.abs(ay-by)>.0001)throw Error("Non-transverse lane in the E–F through-aisle register");
    for(const side of [-1,1]){
      const y=ay+side*r.width_m/2;
      horizontal(fixed,"Surveyed through lane edge",kit.mats.strip,Math.min(ax,bx),Math.max(ax,bx),y-.022,y+.022,.001);
    }
  }
  for(let x=xmin+.16;x<xmax;x+=2.3)horizontal(fixed,"Road centre dash",kit.mats.chalk,x,x+.37,gateY-.019,gateY+.019,.0009);
  const [pocketL,pocketW]=site.pockets.size_xy_m;
  for(const [i,st] of stations.entries()){
    const [x,y]=st.xy_m;
    const outerX=x-pocketL/2,outerY=y-pocketW/2,edge=.048;
    horizontal(fixed,"Pocket epoxy "+st.id,kit.mats.bay,outerX,outerX+pocketL,outerY,outerY+pocketW,.0007);
    for(const side of [-1,1]){
      horizontal(fixed,"Pocket edge",kit.mats.chalk,outerX,outerX+pocketL,y+side*pocketW/2-edge/2,y+side*pocketW/2+edge/2,.0014);
      horizontal(fixed,"Pocket end",kit.mats.chalk,x+side*pocketL/2-edge/2,x+side*pocketL/2+edge/2,outerY,outerY+pocketW,.0015);
    }
    sign(fixed,st.name,i?"F / 02":"E / 01",i?"RECEIVING POCKET":"PICKUP POCKET",x,y-pocketW/2-.34,.001,1.24,.28);
  }
  const stop=site.shared.stop_x_m;
  for(let k=0;k<7;k++)horizontal(fixed,"Crossing stop stripe",kit.mats.chalk,stop-.077,stop+.005,yLow+.11+k*.325,yLow+.11+k*.325+.21,.0015);
  for(let x=xmin+.1;x<xmax;x+=3.8)horizontal(fixed,"Control joint",kit.mats.char,x,x+.007,y0,y1,.0005);
  if(outbound){
    const index="/World/GuardianFinish/Dispatch_",slab=new T.MeshStandardMaterial();
    const donor=outboundHall(T,fixed,outbound.bounds_xy_m,outbound.extension,{
      [index+"068"]:slab,[index+"052"]:kit.mats.timber,[index+"053"]:kit.mats.carton,[index+"011"]:kit.mats.steel});
    donor.traverse(o=>{if(o.isMesh&&o.material===slab)o.visible=false;});
  }
  groundFreightShippingContext(T,kit,fixed,shippingF,!!outbound);finish();

  if(!world.environment){
    const pixels=new Float32Array(96*48*4);
    for(let yy=0;yy<48;yy++)for(let xx=0;xx<96;xx++){
      const u=xx/96,v=yy/48,i=(yy*96+xx)*4;
      const direct=u>.16&&u<.36&&v>.54&&v<.72?4.2:0,cool=u>.56&&u<.89&&v>.63&&v<.73?2.1:0,fill=.19+.29*Math.sin(Math.PI*v);
      pixels.set([fill+direct+cool*.84,fill+direct*.94+cool*.94,fill+direct*.82+cool,1],i);
    }
    const env=new T.DataTexture(pixels,96,48,T.RGBAFormat,T.FloatType);env.mapping=T.EquirectangularReflectionMapping;env.colorSpace=T.LinearSRGBColorSpace;env.needsUpdate=true;world.environment=env;
  }
  let key=null,hasLight=false;world.traverse(o=>{if(o.isLight)hasLight=true;});
  if(!hasLight){
    const hemi=new T.HemisphereLight(0xe1efff,0x655a4d,.75),fill=new T.DirectionalLight(0xcadff7,.60);
    key=new T.DirectionalLight(0xffe1b7,2.25);key.castShadow=true;key.shadow.mapSize.set(2048,2048);key.shadow.bias=-.00007;key.shadow.normalBias=.0016;
    Object.assign(key.shadow.camera,{left:-5.25,right:5.25,top:5.25,bottom:-5.25,near:.1,far:26});key.shadow.camera.updateProjectionMatrix();
    fill.position.set(31,7,5);fill.target.position.set(29,0,0);root.add(hemi,fill,fill.target,key,key.target);
  }
  let frame=null;
  const xy=(x,y,yaw,lx,ly)=>[x+lx*Math.cos(yaw)-ly*Math.sin(yaw),y+lx*Math.sin(yaw)+ly*Math.cos(yaw)];
  const footprint=(x,y,yaw,l,w)=>[[-1,-1],[1,-1],[1,1],[-1,1]].map(([a,b])=>xy(x,y,yaw,a*l/2,b*w/2));
  function setFrame(state){
    if(![state?.x_m,state.y_m,state.yaw_rad,state.s_m].every(Number.isFinite))throw Error("Missing measured ground-carrier pose");
    frame=state;body.position.set(state.x_m,state.y_m,0);body.rotation.z=state.yaw_rad;
    if(key){key.position.set(state.x_m-4.2,state.y_m-4.6,8.6);key.target.position.set(state.x_m,state.y_m,.25);}
    if(!Array.isArray(state.pallet_xyz_m)||state.pallet_xyz_m.length!==3||
        ![...state.pallet_xyz_m,state.pallet_yaw_rad,state.fork_top_m].every(Number.isFinite))throw Error("Missing recorded pallet and fork configuration");
    const tine=state.fork_top_m;
    fork.position.z=tine;
    load.position.set(...state.pallet_xyz_m);load.rotation.z=state.pallet_yaw_rad;
    for(const wheel of wheelAxes)wheel.group.rotation.y=(state.s_m-wheel.y*state.yaw_rad)/wheel.r;
    const u=new T.Vector3(0,0,1);
    for(const a of links){
      const lo=new T.Vector3(a.x,a.y,.0325),hi=new T.Vector3(a.x+.040,a.y,tine-.021),delta=hi.clone().sub(lo);
      a.object.position.copy(lo).addScaledVector(delta,.5);a.object.scale.z=delta.length();a.object.quaternion.setFromUnitVectors(u,delta.normalize());
    }
    root.updateMatrixWorld(true);
  }
  function inspection(){
    if(!frame)return null;
    return {x_m:body.position.x,y_m:body.position.y,yaw_rad:body.rotation.z,load_accepted:frame.load_accepted,
      footprint_xy_m:footprint(body.position.x,body.position.y,body.rotation.z,v.length_m,v.width_m),
      loaded_footprint_xy_m:footprint(load.position.x,load.position.y,load.rotation.z,l,w),
      pallet_xyz_m:load.position.toArray(),fork_top_m:fork.position.z,
      wheel_centres_m:wheelAxes.map(q=>q.group.getWorldPosition(new T.Vector3()).toArray()),wheels_contact_z_m:wheelAxes.map(q=>q.group.getWorldPosition(new T.Vector3()).z-q.r),
      fixed_pocket_installations:site.pockets.fixed_installations.length,rendered_pallets:1};
  }
  return {root,setFrame,inspection};
}
