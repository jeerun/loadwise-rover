/* The ground carrier and both sidings share the registered factory metre frame.
   All carriage motion is taken from the approved route journal. */
function groundFreightWorkshop(T){
  const colors={
    paint:[0x2d625d,.37,.38],lower:[0x283a39,.48,.40],steel:[0x929f97,.33,.71],
    bright:[0xb5b7a9,.28,.80],guard:[0x394342,.66,.17],rubber:[0x252a29,.88,.02],
    amber:[0xd48235,.40,.31],ivory:[0xd6d2bc,.49,.20],glass:[0x152b2d,.21,.31],
    white:[0xf1ead6,.38,.12],timber:[0xab8556,.81,.00],timberEnd:[0xb89c74,.81,.00],board:[0xbf9e6c,.81,.01],
    carton:[0xb99c72,.78,.00],chalk:[0xd6cdae,.86,.00],floor:[0xc9cac0,.86,.01],
    strip:[0xccaa5d,.70,.03],bay:[0x465f56,.79,.02],char:[0x4d5852,.78,.03]
  };
  const mats=Object.fromEntries(Object.entries(colors).map(([k,[color,roughness,metalness]])=>
    [k,new T.MeshStandardMaterial({name:"GF / "+k,color,roughness,metalness})]));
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
  function sign(p,name,text,sub,x,y,z,w,h,facing="floor"){
    if(typeof document==="undefined")return;
    const canvas=document.createElement("canvas");canvas.width=768;canvas.height=160;
    const g=canvas.getContext("2d"),onFloor=facing==="floor";
    g.fillStyle=onFloor?"#546b5d":"#dcd8c5";g.fillRect(0,0,768,160);
    g.fillStyle=onFloor?"#e1d9ba":"#283632";g.textBaseline="top";g.font="bold 73px Arial";g.fillText(text,29,10,700);
    g.fillRect(30,99,696,2);g.font="32px Arial";g.fillText(sub,29,111,704);
    const tex=new T.CanvasTexture(canvas);tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=4;
    const mesh=new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshStandardMaterial({map:tex,roughness:.73,metalness:.05}));
    mesh.name=name;mesh.position.set(x,y,z);if(!onFloor)mesh.rotation.x=Math.PI/2;p.add(mesh);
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
  return {mats,group,box,axle,post,bolt,shell,finish,sign,horizontal,floorTexture};
}

// A reduced optical view of the very same surveyed E/F shipping hall. Only
// export-authored fixture coordinates are used; none of these props are actors.
function groundFreightShippingContext(T,kit,parent,hall){
  if(!hall)return;
  const {box,axle,bolt,sign,mats,horizontal}=kit;
  const [xmin,xmax,ymin,ymax]=hall.bounds_xy_m,fullMin=hall.upstream_bounds_xy_m[0];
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
function buildGroundFreightMesh(T,world,{site,shippingF,roads}){
  if(site?.schema!=="loadwise-ground-freight/1"||!site.stations?.length)throw Error("Registered ground freight survey required");
  const kit=groundFreightWorkshop(T),{group,box,axle,post,bolt,shell,finish,sign,horizontal}=kit;
  const root=group(world,"E–F shared aisle"),fixed=group(root,"Registered ground freight floor");
  const body=group(root,"Low-lift pallet AGV"),fork=group(body,"Source-height fork carriage"),load=group(root,"Single 120 kg gross pallet");
  const {vehicle:v,load:ld}=site,f=v.fork;
  const stations=site.stations,dep=stations[0],arr=stations[1];
  const headBack=-v.length_m*.5,headFront=f.heel_x_m-.037,headLength=headFront-headBack;
  const cx=(headBack+headFront)/2,bodyW=v.width_m,gr=.085;
  shell(body,"Replaceable wraparound impact rail","guard",cx,0,.159,headLength-.017,bodyW-.017,.103,.126);
  shell(body,"Cast counterweight / lower pan","lower",cx+.010,0,.230,headLength-.045,bodyW-.028,.119,.111);
  shell(body,"Formed power compartment","paint",cx+.008,0,.422,headLength-.073,bodyW-.050,.318,.104);
  shell(body,"Lid perimeter seal","glass",cx+.013,0,.593,headLength-.083,bodyW-.055,.033,.088);
  shell(body,"Sloped service shoulders","ivory",cx-.016,0,.648,headLength-.145,bodyW-.077,.090,.078);
  shell(body,"Battery access cover","paint",cx+.020,0,.707,headLength-.205,bodyW-.152,.042,.061);
  for(const side of [-1,1]){
    const cy=side*(bodyW*.5-.029),front=headFront-.023;
    box(body,"lower",cx,cy,.421,headLength*.68,.013,.180);
    box(body,"steel",cx+.025,cy+side*.007,.483,headLength*.46,.010,.016);
    for(let i=0;i<7;i++)box(body,"guard",cx-.174+i*.035,cy+side*.009,.393,.017,.010,.051,new T.Euler(0,.23,0));
    box(body,"amber",cx+.237,cy+side*.009,.357,.099,.012,.064);
    for(const j of [-1,1])bolt(body,cx+j*.243,cy+side*.007,.494,.019,false);
    box(body,"steel",front-.029,side*.309,.558,.083,.059,.596);
    box(body,"lower",front-.041,side*.309,.548,.044,.081,.626);
    for(const p of [-1,1])bolt(body,cx+p*(headLength*.34),side*bodyW*.359,.732,.023);
  }
  shell(body,"Short headstock / enclosed lift guides","paint",headFront-.059,0,.688,.149,.704,.478,.048);
  shell(body,"Headstock crown","ivory",headFront-.059,0,v.top_m-.024,.155,.721,.038,.043);
  box(body,"glass",headBack+.037,0,.435,.038,.622,.114);
  for(const cy of [-.19,.19]){
    box(body,"steel",headBack+.012,cy,.451,.013,.169,.038);
    box(body,"white",headBack+.005,cy,.454,.007,.129,.018);
  }
  // Twin inset service optics and raking bump corners on the enclosed
  // power head. These original details never enlarge the survey envelope.
  const cassette=group(body,"Inset duplex service cassette");cassette.position.set(headBack+.021,0,.445);cassette.rotation.z=Math.PI/2;
  for(const y of [-.075,.075]){
    axle(cassette,"steel",y,0,0,.083,.011);axle(cassette,"guard",y,.006,0,.068,.008);
    axle(cassette,"glass",y,.010,0,.047,.005);axle(cassette,"steel",y+.012,.013,.009,.009,.004);
  }
  for(const side of [-1,1]){
    const px=headBack+.088,py=side*(bodyW*.5-.112),yaw=side*.24;
    box(body,"guard",px,py,.202,.082,.169,.059,new T.Euler(0,0,yaw));
    box(body,"amber",px+.005,py,.236,.073,.150,.014,new T.Euler(0,0,yaw));
    const sy=side*(bodyW*.5-.023);
    box(body,"steel",cx-.157,sy,.397,.142,.009,.054);box(body,"guard",cx-.157,sy+side*.007,.403,.117,.009,.031);
    for(const ex of [-1,1])bolt(body,cx-.157+ex*.079,sy+side*.007,.398,.012,false);
    box(body,"guard",cx+.09,side*.284,.736,.128,.041,.008);
    box(body,"steel",cx+.09,side*.284,.744,.089,.025,.007);
    bolt(body,cx+.206,side*.235,.733,.021);
  }
  sign(body,"Equipment ID","GF / 01","LOW-LIFT",cx+.11,-bodyW*.5+.018,.563,.215,.049,"south");
  const forkL=f.length_m,forkTop=f.lowered_top_m,datum=f.heel_x_m,fw=f.width_m,thick=f.thickness_m;
  const wheelAxes=[],links=[];
  function rolling(parent,name,x,y,r,width,side,driven){
    const h=group(parent,name);h.position.set(x,y,r);wheelAxes.push({group:h,x,y,r});
    axle(h,"rubber",0,0,0,r*2,width);
    axle(h,"lower",0,side*(width/2-.004),0,r*1.51,.010);
    axle(h,"steel",0,side*(width/2+.001),0,r*.86,.008);
    for(let j=0;j<4;j++)bolt(h,Math.sin(j*Math.PI/2)*r*.54,side*(width/2+.012),Math.cos(j*Math.PI/2)*r*.54,r*.14,false);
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
    // Painted cartridge with an open wheel pocket. The roller stays at floor level.
    rolling(body,"Fork load roller "+signY,rollerX,cy,.0325,fw-.058,signY,false);
    for(const edge of [-1,1]){
      const linkage=new T.Mesh(new T.BoxGeometry(.018,.012,1),kit.mats.steel);linkage.name="Roller carrier arm";linkage.castShadow=true;body.add(linkage);
      links.push({object:linkage,x:rollerX,y:cy+edge*(fw*.5-.018)});
    }
  }
  const [l,w,h]=ld.size_m,runnerH=ld.entry_top_m,runnerW=ld.runner_width_m,boardH=.035;
  for(const y of ld.runner_center_y_m)box(load,"timber",0,y,runnerH/2,l,runnerW,runnerH);
  box(load,"timberEnd",0,0,runnerH+boardH*.5,l,w,boardH);
  const cz=runnerH+boardH+(h-runnerH-boardH)/2,binL=l-.059,binW=w-.075,binH=h-runnerH-boardH;
  shell(load,"Closed metal parts bin","ivory",0,0,cz,binL,binW,binH-.009,.039);
  shell(load,"Crimped lower edge","lower",0,0,runnerH+boardH+.018,binL-.004,binW-.003,.034,.035);
  shell(load,"Compression seal","guard",0,0,h-.037,binL+.001,binW+.001,.013,.035);
  shell(load,"Stackable cover","ivory",0,0,h-.022,binL+.003,binW+.003,.030,.033);
  for(const side of [-1,1]){
    const y=side*(binW/2-.001);
    for(const ex of [-1,1]){
      box(load,"paint",ex*(binL/2-.084),y,cz,.032,.008,binH*.85);
      box(load,"steel",ex*(binL/2-.084),y+side*.003,cz+binH*.18,.053,.010,.079);
    }
  }
  sign(load,"Freight bay plaque","E → F","120 KG GROSS",0,-binW/2-.005,cz+.021,.277,.062,"south");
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
  groundFreightShippingContext(T,kit,fixed,shippingF);finish();

  if(!world.environment){
    const pixels=new Float32Array(96*48*4);
    for(let yy=0;yy<48;yy++)for(let xx=0;xx<96;xx++){
      const u=xx/96,v=yy/48,i=(yy*96+xx)*4;
      const direct=u>.16&&u<.36&&v>.54&&v<.72?4.2:0,cool=u>.56&&u<.89&&v>.63&&v<.73?2.1:0,fill=.19+.29*Math.sin(Math.PI*v);
      pixels.set([fill+direct+cool*.84,fill+direct*.94+cool*.94,fill+direct*.82+cool,1],i);
    }
    const env=new T.DataTexture(pixels,96,48,T.RGBAFormat,T.FloatType);env.mapping=T.EquirectangularReflectionMapping;env.colorSpace=T.LinearSRGBColorSpace;env.needsUpdate=true;world.environment=env;
  }
  let hasLight=false;world.traverse(o=>{if(o.isLight)hasLight=true;});
  if(!hasLight){
    const hemi=new T.HemisphereLight(0xeaf2f3,0x536057,1.18),key=new T.DirectionalLight(0xffe6c3,2.5);
    key.position.set(34,-5,10);key.target.position.set(40,1,0);key.castShadow=true;key.shadow.mapSize.set(2048,2048);key.shadow.bias=-.00017;key.shadow.normalBias=.006;
    Object.assign(key.shadow.camera,{left:-18,right:18,top:13,bottom:-13,near:.1,far:40});key.shadow.camera.updateProjectionMatrix();root.add(hemi,key,key.target);
  }
  let frame=null;
  const xy=(x,y,yaw,lx,ly)=>[x+lx*Math.cos(yaw)-ly*Math.sin(yaw),y+lx*Math.sin(yaw)+ly*Math.cos(yaw)];
  const footprint=(x,y,yaw,l,w)=>[[-1,-1],[1,-1],[1,1],[-1,1]].map(([a,b])=>xy(x,y,yaw,a*l/2,b*w/2));
  function setFrame(state){
    if(![state?.x_m,state.y_m,state.yaw_rad,state.s_m].every(Number.isFinite))throw Error("Missing measured ground-carrier pose");
    frame=state;body.position.set(state.x_m,state.y_m,0);body.rotation.z=state.yaw_rad;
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
