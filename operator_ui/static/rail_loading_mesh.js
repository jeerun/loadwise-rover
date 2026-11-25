/* A local study of the west loading berth. Each moving root uses an independent
   Gazebo pose; the motor, guides and service covers are optical finish only. */
function buildRailLoadingMesh(T,world,{rail,station={},shapes=station.shapes}){
  const group=(parent,name)=>{const g=new T.Group();g.name=name;parent.add(g);return g;};
  const root=group(world,"West receiving / loading cell"),fixture=group(root,"Station structure");
  const west=rail.stations.find(s=>s.id==="west"),top=rail.car.deck_top_m;
  const links={lift:["base","deck","pusher"],train:["deck"],freight:["pallet"]};
  const binds=Object.fromEntries(Object.entries(links).map(([m,order])=>[m,order.map(l=>group(root,m+"/"+l))]));
  const [base,platform,pusher]=binds.lift,[receiver]=binds.train,[pallet]=binds.freight;
  if(!shapes?.freight?.pallet?.length)throw Error("Loading cell needs registered link-local SDF shapes");

  const palette={
    green:[0x385853,.44,.35],petrol:[0x29423f,.42,.49],ink:[0x273130,.47,.42],
    edge:[0x9da9a0,.38,.69],bright:[0xc5c8be,.29,.76],zinc:[0x78847d,.48,.64],
    gasket:[0x282c2a,.88,.02],amber:[0xda913d,.43,.29],bone:[0xd8d4bd,.47,.20],
    case:[0xb76439,.48,.28],wood:[0xac8b62,.83,.0],board:[0xc0a377,.79,.0],
    concrete:[0x889087,.91,.0],floor:[0x879083,.92,.0],well:[0x414b48,.88,.02]
  };
  const materials=Object.fromEntries(Object.entries(palette).map(([k,[color,roughness,metalness]])=>
    [k,new T.MeshStandardMaterial({name:"Berth / "+k,color,roughness,metalness})]));
  // Authored finish sampled in physical metres across the instanced apron and
  // sawn timber. Surface patterns keep their scale on the shortest runner too.
  function surfaceGrain(material,timber){
    material.onBeforeCompile=shader=>{
      shader.vertexShader="varying vec3 vLoadingPoint;\n"+shader.vertexShader;
      shader.vertexShader=shader.vertexShader.replace("#include <project_vertex>",
        "vLoadingPoint = (instanceMatrix * vec4(transformed,1.)).xyz;\n#include <project_vertex>");
      const variation=timber?
        "float grain=.5+.5*sin(1540.*p.x+2.7*sin(p.y*9.+p.x*23.)+5.*sin(p.z*20.)); float bump=.037*(grain-.5)+.027*(grit-.5);":
        "float cloud=sin(p.x*2.7+sin(p.y*4.1))*sin(p.y*2.2); float bump=.020*cloud+.065*(grit-.5);";
      shader.fragmentShader="varying vec3 vLoadingPoint;\n"+shader.fragmentShader;
      shader.fragmentShader=shader.fragmentShader.replace("#include <color_fragment>",
        "#include <color_fragment>\n{vec3 p=vLoadingPoint; vec3 cell=floor(p*277.); float grit=fract(sin(dot(cell,vec3(17.13,93.7,76.1)))*43758.5);"+
        variation+" diffuseColor.rgb*=1.+bump;}");
    };
    material.customProgramCacheKey=()=>timber?"LoadingTimberMetres1":"LoadingApronMetres1";
  }
  surfaceGrain(materials.floor,false);surfaceGrain(materials.wood,true);surfaceGrain(materials.board,true);
  const cube=new T.BoxGeometry(1,1,1),round=new T.CylinderGeometry(.5,.5,1,32),hex=new T.CylinderGeometry(.5,.5,1,6);
  const m=new T.Object3D(),parts=new Map(),up=new T.Euler(Math.PI/2,0,0);
  function instance(parent,geometry,finish,x,y,z,w,d,h,rotation){
    if(!parts.has(parent))parts.set(parent,new Map());
    const bucket=parts.get(parent),key=geometry.uuid+finish;
    if(!bucket.has(key))bucket.set(key,{geometry,material:materials[finish],poses:[]});
    m.position.set(x,y,z);m.scale.set(w,d,h);if(rotation)m.rotation.copy(rotation);else m.rotation.set(0,0,0);
    m.updateMatrix();bucket.get(key).poses.push(m.matrix.clone());
  }
  const box=(parent,finish,x,y,z,w,d,h,rot)=>instance(parent,cube,finish,x,y,z,w,d,h,rot);
  const bolt=(parent,x,y,z,diam=.021)=>instance(parent,hex,"bright",x,y,z,diam,.011,diam,up);
  const drum=(parent,finish,x,y,z,diam,h)=>instance(parent,round,finish,x,y,z,diam,h,diam,up);
  const frontBolt=(parent,x,y,z)=>instance(parent,hex,"bright",x,y,z,.018,.009,.018);
  function rounded(parent,name,finish,x,y,z,w,d,h,r){
    const l=w/2,b=d/2,shape=new T.Shape();
    shape.moveTo(-l+r,-b);shape.lineTo(l-r,-b);shape.quadraticCurveTo(l,-b,l,-b+r);
    shape.lineTo(l,b-r);shape.quadraticCurveTo(l,b,l-r,b);shape.lineTo(-l+r,b);
    shape.quadraticCurveTo(-l,b,-l,b-r);shape.lineTo(-l,-b+r);shape.quadraticCurveTo(-l,-b,-l+r,-b);
    const bevel=Math.min(.005,h*.14);
    const mesh=new T.Mesh(new T.ExtrudeGeometry(shape,{depth:h-2*bevel,bevelEnabled:true,
      bevelSize:bevel,bevelThickness:bevel,bevelSegments:2,curveSegments:4}),materials[finish]);
    mesh.name=name;mesh.position.set(x,y,z-h/2+bevel);mesh.castShadow=mesh.receiveShadow=true;parent.add(mesh);return mesh;
  }
  function label(parent,text,sub,x,y,z,width,height){
    if(typeof document==="undefined")return;
    const c=document.createElement("canvas");c.width=512;c.height=128;const g=c.getContext("2d");
    g.fillStyle="#e4ded0";g.fillRect(0,0,512,128);g.fillStyle="#ba7339";g.fillRect(0,0,19,128);
    g.fillStyle="#263732";g.textBaseline="top";g.font="bold 57px Arial";g.fillText(text,33,8,450);
    g.fillRect(34,76,430,2);g.font="26px Arial";g.fillText(sub,34,87,432);
    const t=new T.CanvasTexture(c);t.colorSpace=T.SRGBColorSpace;t.anisotropy=4;
    const mesh=new T.Mesh(new T.PlaneGeometry(width,height),new T.MeshStandardMaterial({map:t,roughness:.57,metalness:.12}));
    mesh.name=text;mesh.position.set(x,y,z);mesh.rotation.x=Math.PI/2;parent.add(mesh);
  }
  function row(model,link,name){
    const a=shapes[model]?.[link],v=name?a?.find(q=>q.name===name):a?.[0];
    if(!v?.size||v.size.some(n=>!Number.isFinite(n)||n<=0))throw Error("Missing loading geometry "+[model,link,name||""].join("/"));
    return {size:v.size,at:v.pose?.slice(0,3)||[0,0,0]};
  }
  const bs=row("lift","base"),ds=row("lift","deck"),ps=row("lift","pusher"),ts=row("train","deck");
  const [dw,dd,dh]=ds.size,[pw,pd,ph]=ps.size;
  box(base,"ink",...bs.at,...bs.size);
  rounded(platform,"Machined transfer table","green",...ds.at,dw-.008,dd-.008,dh,.023);
  for(const side of [-1,1]){
    // Recessed in the deck outline. Nothing protrudes between the 3 wooden runners.
    box(platform,"zinc",0,side*(dd*.5-.077),dh*.5-.0010,dw-.037,.115,.0025);
    box(platform,"amber",0,side*(dd*.5-.014),dh*.5-.0005,dw-.045,.017,.002);
    box(platform,"petrol",0,side*(dd*.5+.001),-.004,dw-.063,.003,dh*.55);
    for(const x of [-1,1])bolt(platform,x*(dw*.5-.054),side*(dd*.5-.064),dh*.5+.001,.020);
  }
  // Bearing shoes move with precisely the one measured platform transform.
  for(const x of [-.46,.46]){
    box(platform,"green",x,dd*.5+.065,-.075,.135,.106,.22);
    box(platform,"edge",x,dd*.5+.039,-.08,.072,.016,.16);
  }
  box(pusher,"ink",...ps.at,pw-.002,pd-.003,ph-.004);
  rounded(pusher,"Replaceable feed shoe","amber",0,0,.002,pw-.008,pd-.013,ph-.014,.013);
  for(let i=0;i<5;i++){
    const fy=(i-2)*pd*.18;
    box(pusher,"gasket",pw*.5+.0004,fy,0,.0012,pd*.135,ph*.68);
    bolt(pusher,0,fy,ph*.5,.015);
  }
  label(pusher,"01","FEED",0,-pd*.5-.001,.006,.056,.026);
  const chainOrigin=-dw/2-.058,feedChains=[];
  for(const cy of [-pd*.31,pd*.31]){
    // Only the exposed chain length changes, from the drive outlet to the
    // independently measured shoe. The two covers and their sprockets stay
    // attached to the moving table; they have no autonomous actuator state.
    rounded(platform,"Rigid-chain magazine","petrol",chainOrigin-.051,cy,.132,.196,.133,.216,.027);
    box(platform,"ink",chainOrigin+.055,cy,.183,.063,.09,.072);
    box(platform,"zinc",chainOrigin+.076,cy,.183,.022,.078,.053);
    const railMesh=new T.InstancedMesh(cube,materials.zinc,42);railMesh.name="Exposed feed chain";
    railMesh.count=0;railMesh.castShadow=railMesh.receiveShadow=true;railMesh.frustumCulled=false;
    platform.add(railMesh);feedChains.push({mesh:railMesh,cy});
  }

  for(const leg of ["left_runner","middle_runner","right_runner"]){
    const r=row("freight","pallet",leg);
    box(pallet,"wood",...r.at,...r.size);
  }
  const board=row("freight","pallet","top_board"),bin=row("freight","pallet","secured_parts_bin");
  const [bl,bw,bh]=bin.size,[centerX,centerY,cz]=bin.at,zBottom=cz-bh/2;
  box(pallet,"board",...board.at,...board.size);
  for(let i=1;i<7;i++)box(pallet,"wood",board.at[0]+(i/7-.5)*board.size[0],board.at[1],board.at[2]+board.size[2]*.5,.003,bw,.0005);
  rounded(pallet,"Pressed steel tote","bone",centerX,centerY,cz,bl-.013,bw-.013,bh-.010,.034);
  rounded(pallet,"Bottom return","ink",centerX,centerY,zBottom+.020,bl-.010,bw-.009,.039,.034);
  rounded(pallet,"Lid seal","gasket",centerX,centerY,cz+bh*.5-.032,bl-.013,bw-.013,.016,.027);
  rounded(pallet,"Removable cover","bone",centerX,centerY,cz+bh*.5-.014,bl-.007,bw-.007,.025,.029);
  for(const side of [-1,1]){
    for(const end of [-1,1]){
      const sx=centerX+end*(bl*.5-.095),sy=centerY+side*(bw*.5-.001);
      box(pallet,"petrol",sx,sy,cz,.033,.006,bh*.82);
      box(pallet,"zinc",sx,sy+side*.002,cz+bh*.19,.061,.009,.087);
      frontBolt(pallet,sx,sy+side*.007,cz+bh*.215);
    }
    const faceX=centerX+side*(bl*.5-.002);
    box(pallet,"ink",faceX,0,cz+.038,.009,.21,.074);
    box(pallet,"edge",faceX,0,cz+.051,.012,.15,.018);
  }
  label(pallet,"P1 / WEST","120 KG GROSS",centerX,centerY-bw*.5-.005,cz+.015,.35,.089);

  // The actual solver models a parked receiver deck. The supported, empty
  // commissioning rail body provides nominal visual context only.
  const railRig=buildSquareRailMesh(T,root,rail);
  railRig.setState({route_id:"straight",x_m:west.x_m,v_mps:0});railRig.cargo.visible=false;railRig.setVisible(false);
  box(receiver,"green",...ts.at,...ts.size);
  for(const ysign of [-1,1]){
    box(receiver,"edge",0,ysign*(ts.size[1]*.5-.032),ts.size[2]/2-.001,ts.size[0]-.04,.039,.002);
    box(receiver,"amber",0,ysign*(ts.size[1]*.5-.010),ts.size[2]/2-.001,ts.size[0]-.05,.012,.002);
  }

  // A side-mounted fixed guide and chain mast leaves the south apron and
  // the load's horizontal sweep unobstructed. The compound shape never
  // advances the recorded table or the pusher.
  const cell=group(fixture,"Pit and chain guides");
  const pitW=dw+.14,pitD=dd+.14;
  const columnY=dd/2+.120,zFloor=0;
  const mastH=top+.37;
  for(const x of [-.46,.46]){
    box(cell,"petrol",x,columnY,mastH/2-.12,.115,.105,mastH+.24);
    for(const sx of [-1,1])box(cell,"green",x+sx*.067,columnY-.027,mastH/2-.11,.021,.102,mastH+.22);
    box(cell,"bright",x,columnY-.060,mastH/2-.08,.061,.016,mastH+.16);
    box(cell,"ink",x+.046,columnY-.064,mastH/2-.09,.015,.010,mastH+.14);
    box(cell,"edge",x,columnY,-.014,.210,.189,.032);
    for(const sx of [-1,1])for(const sy of [-1,1])bolt(cell,x+sx*.085,columnY+sy*.073,.007,.022);
  }
  // Rear cabinet joins the two rolled mast channels into one serviceable unit.
  // It sits north of the working surface and the pallet transfer opening.
  box(cell,"petrol",0,columnY+.077,mastH*.50,.835,.059,mastH-.19);
  for(let i=0;i<3;i++){
    const z=.11+(i+.5)*(mastH-.29)/3;
    rounded(cell,"Rear drive cover "+(i+1),"green",0,columnY+.035,z,.778,.045,(mastH-.32)/3,.020);
    for(const dx of [-.348,.348])for(const dz of [-.405,.405])frontBolt(cell,dx,columnY+.012,z+dz);
    for(const dx of [-.23,.23])box(cell,"petrol",dx,columnY+.010,z,.017,.010,.61);
  }
  box(cell,"ink",0,columnY+.002,.52,.124,.021,.257);
  box(cell,"amber",0,columnY-.012,.54,.068,.012,.078);
  label(cell,"H1","LIFT DRIVE",0,columnY+.007,.815,.213,.069);
  box(cell,"green",0,columnY,mastH-.059,1.067,.145,.125);
  rounded(cell,"Protected reduction housing","petrol",0,columnY+.043,mastH+.027,.31,.23,.15,.037);
  for(let i=-3;i<=3;i++)box(cell,"zinc",i*.034,columnY+.038,mastH+.108,.012,.151,.008);
  for(const x of [-.46,.46])instance(cell,round,"edge",x,columnY-.008,mastH-.055,.156,.16,.156);
  label(cell,"WEST / 01","TRANSFER TABLE",0,columnY-.077,mastH-.056,.34,.087);
  for(let i=0;i<15;i++){
    const h=.10+i*.19;
    box(cell,i%5===0?"amber":"edge",-.46+.073,columnY-.039,h,.009,.057,.006);
  }
  // Four apron sheets leave an actual open pit in the floor instead of
  // drawing an opaque plane across the mechanism.
  const floorHalfY=11.0,westSide=9.5,eastSide=rail.track.x_m[1]-rail.track.x_m[0]+3;
  const cutX=pitW/2,cutY=pitD/2;
  const slab=(x,y,w,d)=>box(cell,"floor",x,y,-.069,w,d,.136);
  slab((-westSide-cutX)/2,0,westSide-cutX,2*floorHalfY);
  slab((eastSide+cutX)/2,0,eastSide-cutX,2*floorHalfY);
  for(const sy of [-1,1]){
    slab(0,sy*(floorHalfY+cutY)/2,pitW,floorHalfY-cutY);
    box(cell,"well",0,sy*(cutY+.011),-.185,pitW,.022,.38);
    box(cell,"zinc",0,sy*(cutY+.008),zFloor-.002,pitW+.028,.035,.007);
  }
  for(const sx of [-1,1]){
    box(cell,"well",sx*(cutX+.011),0,-.185,.022,pitD,.38);
    box(cell,"zinc",sx*(cutX+.008),0,zFloor-.002,.035,pitD,.007);
  }
  box(cell,"well",0,0,-.414,pitW,pitD,.08);
  for(let x=-8.44;x<eastSide;x+=2.48)if(Math.abs(x)>cutX+.07)
    box(cell,"well",x,0,-.001,.006,2*floorHalfY,.0025);
  for(let y=-9.83;y<floorHalfY;y+=2.47)if(Math.abs(y)>cutY+.07)
    box(cell,"well",(eastSide-westSide)/2,y,-.001,eastSide+westSide,.006,.0025);
  for(const sy of [-1,1]){
    box(cell,"amber",0,sy*(cutY+.10),-.0005,pitW+.24,.034,.002);
    for(let i=0;i<7;i++)box(cell,"ink",-.55+i*.18,sy*(cutY+.10),.001,.062,.037,.001,new T.Euler(0,0,.39));
  }
  for(const [parent,list] of parts)for(const {geometry,material,poses} of list.values()){
    const mesh=new T.InstancedMesh(geometry,material,poses.length);mesh.name=material.name;
    poses.forEach((a,i)=>mesh.setMatrixAt(i,a));mesh.computeBoundingSphere();mesh.castShadow=mesh.receiveShadow=true;parent.add(mesh);
  }
  const withLights=[];world.traverse(o=>{if(o.isLight)withLights.push(o);});
  if(!withLights.length){
    const hemi=new T.HemisphereLight(0xf4f1df,0x586359,1.2),key=new T.DirectionalLight(0xffe6c4,2.6);
    key.position.set(west.x_m-4,west.y_m-6,10);key.target.position.set(west.x_m-1,west.y_m,1.2);
    key.castShadow=true;key.shadow.mapSize.set(2048,2048);
    Object.assign(key.shadow.camera,{left:-7,right:7,bottom:-6,top:6,near:.1,far:23});key.shadow.camera.updateProjectionMatrix();
    key.shadow.normalBias=.003;key.shadow.bias=-.00015;root.add(hemi,key,key.target);
  }
  if(!world.environment&&typeof factoryShopLight==="function"&&typeof factoryHDRLoader==="function"&&
      typeof document!=="undefined"&&document.getElementById("factoryHDR"))world.environment=factoryShopLight(T);
  if(!world.environment){
    const w=96,h=48,pixels=new Float32Array(w*h*4);
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const u=x/w,v=y/h,i=(y*w+x)*4;
      const warm=u>.1&&u<.33&&v>.55&&v<.67?3.9:0;
      const cool=u>.55&&u<.82&&v>.62&&v<.72?2.4:0;
      const fill=.17+.35*Math.sin(Math.PI*v);
      pixels.set([fill+warm+cool*.79,fill*1.05+warm*.92+cool*.91,fill+warm*.77+cool,1],i);
    }
    const env=new T.DataTexture(pixels,w,h,T.RGBAFormat,T.FloatType);
    env.name="Loading berth studio / two softbox reflections";env.mapping=T.EquirectangularReflectionMapping;
    env.colorSpace=T.LinearSRGBColorSpace;env.needsUpdate=true;world.environment=env;
  }
  root.visible=false;let last=null,nominal=false;
  function setFrame(frame){
    if(!frame?.poses)throw Error("A recorded lift frame with five independent poses is required");
    for(const [model,names] of Object.entries(links))for(const [i,name] of names.entries()){
      const p=frame.poses[model]?.[i],b=binds[model][i];
      if(!Array.isArray(p)||p.length!==7||p.some(n=>!Number.isFinite(n)))throw Error("Missing measured "+model+"/"+name);
      b.position.set(...p.slice(0,3));b.quaternion.set(...p.slice(3));b.updateMatrixWorld();
    }
    const train=frame.poses.train[0],basePose=frame.poses.lift[0];
    cell.position.set(basePose[0],basePose[1],0);
    const local=platform.worldToLocal(pusher.getWorldPosition(new T.Vector3()));
    const start=chainOrigin+.068,end=local.x-pw/2,span=Math.max(0,end-start),pitch=.041;
    for(const {mesh,cy} of feedChains){
      const count=Math.min(42,Math.ceil(span/pitch));mesh.count=count;
      for(let i=0;i<count;i++){
        const length=Math.min(pitch,span-i*pitch);
        m.position.set(start+i*pitch+length/2,cy,local.z-.06);m.rotation.set(0,0,0);
        m.scale.set(length*.95,.046,i%2?.037:.047);m.updateMatrix();mesh.setMatrixAt(i,m.matrix);
      }
      mesh.instanceMatrix.needsUpdate=true;
    }
    nominal=Math.hypot(train[0]-west.x_m,train[1]-west.y_m)<.002;
    receiver.visible=!nominal;railRig.setVisible(nominal);
    root.visible=true;last=frame;world.updateMatrixWorld(true);
  }
  function inspection(){
    const poses={};for(const [model,names] of Object.entries(links))poses[model]=names.map((name,i)=>{
      const b=binds[model][i];return [...b.position.toArray(),...b.quaternion.toArray()];
    });
    return {visible:root.visible,tick:last?.tick??null,time_s:last?.time_s??null,poses,
      source_pallets:last?1:0,nominal_parked_hardware:nominal,physical_deck_top_m:platform.position.z+ds.at[2]+dh/2,
      physical_receiver_top_m:receiver.position.z+ts.at[2]+ts.size[2]/2,free_pallet_origin_z_m:pallet.position.z};
  }
  return {root,binds,railRig,setFrame,inspection};
}
