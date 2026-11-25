/* Optical finish registered to the shipping gate survey. All xyz dimensions are metres. */
function finishSquareShippingAisle(T,world,site,shipping,reg){
  const {door,aisle_bounds_xy_m:aisle,bounds_xy_m:bay,upstream_bounds_xy_m:upstream}=shipping.site;
  const [gx,gy]=door.center_xy_m,half=door.clear_width_m/2;
  const root=new T.Group(),ceiling=new T.Group();
  root.name="Shipping workshop finish";ceiling.name="Removable roof · shipping aisle";ceiling.visible=false;
  reg.south.add(root);root.add(ceiling);
  const coat=(name,color,roughness,metalness)=>new T.MeshStandardMaterial({name:"Aisle / "+name,color,roughness,metalness});
  const enamel=coat("midnight blue enamel",0x31424a,.56,.36),lip=coat("pressed steel edges",0x596b6b,.49,.46);
  const steel=coat("galvanized rail",0x9ca8a6,.37,.73),iron=coat("charcoal casting",0x2c3536,.54,.45);
  const oxide=coat("isolator housing",0xb65c31,.5,.31),rubber=coat("service hose",0x202823,.79,.06);
  const board=coat("roof liner",0x687572,.70,.28),rail=coat("roof channel",0x384748,.56,.51);
  const tube=coat("strip light diffuser",0xf0e8d4,.34,.10);tube.emissive.setHex(0xffecc6);tube.emissiveIntensity=1.65;
  const box=new T.BoxGeometry(1,1,1),cyl=new T.CylinderGeometry(.5,.5,1,16);
  const object=new T.Object3D(),batches=new Map(),Z=new T.Vector3(0,0,1),Y=new T.Vector3(0,1,0);
  function part(parent,mat,g,at,scale,q){
    const key=parent.uuid+mat.uuid+g.uuid;
    if(!batches.has(key))batches.set(key,{parent,mat,g,arr:[]});
    object.position.fromArray(at);object.scale.fromArray(scale);if(q)object.quaternion.copy(q);else object.quaternion.identity();
    object.updateMatrix();batches.get(key).arr.push(object.matrix.clone());
  }
  const plate=(p,m,x,y,z,dx,dy,dz)=>part(p,m,box,[x,y,z],[dx,dy,dz]);
  function rod(p,m,a,b,diam){
    const start=new T.Vector3(...a),d=new T.Vector3(...b).sub(start),len=d.length();
    part(p,m,cyl,start.addScaledVector(d,.5).toArray(),[diam,len,diam],new T.Quaternion().setFromUnitVectors(Y,d.normalize()));
  }
  function canvas(w,h,paint){
    const cv=document.createElement("canvas");cv.width=w;cv.height=h;paint(cv.getContext("2d"),w,h);
    const t=new T.CanvasTexture(cv);t.colorSpace=T.SRGBColorSpace;t.anisotropy=8;return t;
  }
  function face(p,mat,x,y,z,w,h,normal){
    const n=new T.Vector3(...normal),mesh=new T.Mesh(new T.PlaneGeometry(w,h),mat);
    mesh.position.set(x,y,z);mesh.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(Z.clone().cross(n),Z,n));
    mesh.receiveShadow=true;p.add(mesh);return mesh;
  }
  // Vary the original calibrated surface itself, retaining its metre-scale normal map and floor plane.
  const floors=new Set();reg.south.traverse(o=>{if(o.isMesh&&o.material?.name==="Sealed facility floor")floors.add(o.material);});
  for(const mat of floors){
    mat.roughness=.64;mat.normalScale.set(.34,.34);mat.color.setRGB(.81,.84,.84);
    mat.onBeforeCompile=shader=>{shader.fragmentShader=shader.fragmentShader.replace("#include <map_fragment>",
      "#include <map_fragment>\nfloat l=dot(diffuseColor.rgb,vec3(.2126,.7152,.0722));diffuseColor.rgb=mix(vec3(.245,.253,.248),mix(vec3(l),diffuseColor.rgb,.40)*vec3(.80,.86,.87),.72);");};
    mat.customProgramCacheKey=()=>"shipping-polished-concrete-v2";mat.needsUpdate=true;
  }
  let seed=7819341;const random=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
  // A narrow, sealed vehicle lane shows grey aggregate through wear in the blue-green coating.
  const laneStart=upstream[0]+.10,laneEnd=bay[1]-.13,laneLength=laneEnd-laneStart;
  const laneWidth=aisle[3]-aisle[2]-.09;
  const laneMap=canvas(3072,320,(c,w,h)=>{
    const image=c.createImageData(w,h),px=image.data;
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const yy=y/h,grain=(random()-.5)*20,large=4.5*Math.cos(x*.009+y*.03)+3*Math.cos(x*.025-y*.018);
      const polish=Math.exp(-Math.pow((yy-.39)/.065,2))+Math.exp(-Math.pow((yy-.61)/.065,2));
      const v=large+grain+polish*10,k=4*(y*w+x);
      px[k]=91+v;px[k+1]=101+v;px[k+2]=102+v;px[k+3]=255;
    }
    c.putImageData(image,0,0);
    // Fine forklift wheel rubs follow only the wheel paths: lightly interrupted by aggregate.
    c.lineCap="round";
    for(let i=0;i<500;i++){
      const x=random()*w,y=(random()>.5?.39:.61)*h+(random()-.5)*.18*h;
      c.beginPath();c.moveTo(x,y);c.bezierCurveTo(x+5,y+1,x+13,y-1,x+9+random()*67,y+(random()-.5)*5);
      c.strokeStyle="rgba(34,38,35,"+(.02+random()*.075)+")";c.lineWidth=.5+random()*2.3;c.stroke();
    }
    // The narrow seals fall at the registered 3 m slab cadence instead of arbitrary tile edges.
    for(let m=bay[0]-18;m<laneEnd;m+=3){
      const u=(m-laneStart)/laneLength*w;c.fillStyle="rgba(27,33,35,.63)";c.fillRect(u-1.1,0,2.2,h);
      c.fillStyle="rgba(189,192,183,.45)";c.fillRect(u+1.2,0,1,h);
    }
    for(let i=0;i<2700;i++){const a=random(),edge=a>.5?0:h;const y=edge+(edge===0?1:-1)*Math.pow(random(),2)*8;
      c.fillStyle="rgba(172,166,152,.48)";c.fillRect(random()*w,y,1+random()*4,.6+random()*1.2);}
  });
  const laneMat=coat("worn epoxy vehicle lane",0xe2e3e0,.59,.06);laneMat.map=laneMap;
  const lane=new T.Mesh(new T.PlaneGeometry(laneLength,laneWidth),laneMat);
  lane.name="Flush vehicle lane";lane.receiveShadow=true;lane.position.set((laneStart+laneEnd)/2,gy,.0014);root.add(lane);
  // The drain lies against the gate on the E side. Its lid is flush, with cast slots and countersunk bolts.
  const grateMap=canvas(1024,112,(c,w,h)=>{
    c.fillStyle="#717a79";c.fillRect(0,0,w,h);
    for(let i=0;i<3300;i++){const v=random()>.49?255:14;c.fillStyle="rgba("+v+","+v+","+v+",.14)";c.fillRect(random()*w,random()*h,1.6,.8);}
    c.fillStyle="#353e40";c.fillRect(0,7,w,3);c.fillRect(0,h-10,w,3);
    for(let i=13;i<w-12;i+=19){c.fillStyle="#b2b6ac";c.fillRect(i-1,24,9,67);c.fillStyle="#272e2f";c.fillRect(i,23,7,65);}
    for(let x=4;x<w;x+=128)for(const y of [15,96]){c.fillStyle="#a7aca4";c.beginPath();c.arc(x,y,3.3,0,Math.PI*2);c.fill();}
  });
  const grateMat=coat("galvanized channel cover",0xc2c6bf,.54,.44);grateMat.map=grateMap;
  const grate=new T.Mesh(new T.PlaneGeometry(2*half+.12,.165),grateMat);
  grate.name="Flush threshold drain";grate.position.set(gx-.60,gy,.0042);grate.rotation.z=Math.PI/2;grate.receiveShadow=true;root.add(grate);
  // West and east gate aprons get the same folded metal wainscot with distinct incoming destination plates.
  const ribs=canvas(512,512,(c,w,h)=>{
    const i=c.createImageData(w,h);for(let r=0;r<h;r++)for(let x=0;x<w;x++){const k=4*(r*w+x);
      const v=(random()-.5)*9 + 1.5*Math.sin(r*.11) + (x%55<3?-14:x%55<5?10:0);
      i.data[k]=110+v;i.data[k+1]=124+v;i.data[k+2]=125+v;i.data[k+3]=255;}
    c.putImageData(i,0,0);
  });
  const metal=coat("fine-ribbed steel cladding",0xa0adab,.52,.40);metal.map=ribs;
  // The wide partition has a real surveyed doorway. The two skins end outside its guide jambs.
  const endPairs=[[bay[2]+.10,gy-half-.22],[gy+half+.22,bay[3]-.10]];
  for(const sign of [-1,1]){
    const fx=gx+sign*.144;
    for(const [a,b] of endPairs){
      const strips=Math.ceil((b-a)/1.15);
      for(let k=0;k<strips;k++){
        const cell=(b-a)/strips,cy=a+cell*(k+.5);
        face(root,metal,fx,cy,1.30,cell-.011,1.58,[sign,0,0]);
        for(const z of [.515,2.085])plate(root,lip,fx+sign*.012,cy,z,.018,cell-.015,.026);
      }
      plate(root,enamel,fx+sign*.006,(a+b)/2,.255,.021,b-a,.50);
      plate(root,lip,fx+sign*.023,(a+b)/2,.071,.031,b-a,.072);
    }
    function signboard(y,w,h,major,minor){
      const m=coat("gate enamel sign "+major,0xf1ece2,.50,.14);
      m.map=canvas(768,272,(c,W,H)=>{
        c.fillStyle="#253937";c.fillRect(0,0,W,H);c.fillStyle="#c49c5e";c.fillRect(0,0,11,H);
        c.fillStyle="#eee8cc";c.font="bold 107px Arial";c.fillText(major,33,130);c.fillStyle="#cad4c8";c.font="bold 42px Arial";c.fillText(minor,36,207);
        for(const x of [19,W-16])for(const z of [13,H-13]){c.fillStyle="#94a099";c.beginPath();c.arc(x,z,3.4,0,Math.PI*2);c.fill();}
      });
      plate(root,iron,fx+sign*.026,y,1.45,.047,w+.034,h+.036);face(root,m,fx+sign*.052,y,1.45,w,h,[sign,0,0]);
    }
    signboard(gy-half-1.28,1.30,.46,sign===-1?"F   01":"E   01",sign===-1?"SHIPPING  /  DISPATCH":"OUTBOUND  /  TRANSFER");
  }
  // Wall-mounted manual chain-hoist and gear case give the actual door drive a service side.
  // Only exposed guards, sprocket housing and parked chain are styled; no optical part drives the leaf.
  const hx=gx-.258,hy=gy+half+.46;
  plate(root,iron,hx,hy,1.95,.14,.285,.32);
  rod(root,steel,[hx-.068,hy,1.96],[hx-.104,hy,1.96],.212);
  rod(root,enamel,[hx-.106,hy,1.96],[hx-.123,hy,1.96],.160);
  const linkGeo=new T.TorusGeometry(.0115,.0025,5,10);
  const sidePlane=new T.Quaternion().setFromEuler(new T.Euler(0,Math.PI/2,0)),edgePlane=new T.Quaternion().setFromEuler(new T.Euler(Math.PI/2,0,Math.PI/2));
  for(let i=0;i<115;i++){
    const a=2*Math.PI*i/115,y=hy+.082*Math.cos(a),z=1.23+.65*Math.sin(a);
    part(root,steel,linkGeo,[hx-.083,y,z],[1,.68,1],i%2===0?sidePlane:edgePlane);
  }
  for(const z of [.62,1.26,2.32,2.84]){
    plate(root,iron,gx-.195,hy+.27,z,.062,.087,.046);
  }
  rod(root,steel,[gx-.229,hy+.27,.61],[gx-.229,hy+.27,2.87],.031);
  const pbY=gy-half-.50;
  plate(root,iron,gx-.23,pbY,.97,.14,.203,.384);plate(root,oxide,gx-.31,pbY,.97,.045,.174,.349);
  for(const z of [.88,1.03]){
    rod(root,iron,[gx-.331,pbY,z],[gx-.355,pbY,z],.073);
    rod(root,z>1?oxide:steel,[gx-.355,pbY,z],[gx-.371,pbY,z],.048);
  }
  // The recorded travelling test gauge is a 170 × 150 mm slider. Its guard
  // and service tag follow that actual independent link, not the gate leaf.
  const gauge=reg.binds.obstruction[shipping.runs[0].poses.link_order.obstruction.indexOf("test_bar")];
  const witness=shipping.runs[0].poses.frames[0].poses.obstruction[0];
  const size=shipping.runs[0].aux_shapes.obstruction.test_bar[0].size;
  for(const side of [-1,1])plate(root,steel,witness[0]+.25,witness[1]+side*.064,.007,.668,.026,.012);
  plate(gauge,iron,0,0,-size[2]/2+.026,size[0]+.027,size[1]+.024,.048);
  plate(gauge,lip,0,0,size[2]/2+.005,size[0]+.006,size[1]+.005,.012);
  const marker=coat("factory-tested optical gauge",0xe9e6d4,.58,.18);
  marker.map=canvas(180,320,(c,w,h)=>{
    c.fillStyle="#303d39";c.fillRect(0,0,w,h);c.fillStyle="#dfc37c";c.fillRect(0,0,w,10);
    c.font="bold 42px Arial";c.fillText("T/01",20,67);c.fillStyle="#e1e8d7";c.font="bold 22px Arial";
    c.fillText("TEST BAR",19,105);c.fillRect(18,128,w-36,2);c.fillStyle="#bfc6b7";
    for(let i=0;i<18;i++)c.fillRect(18+i*8,228,2+(i%3),47);
  });
  face(gauge,marker,-size[0]/2-.001,0,.010,size[1]*.70,.175,[-1,0,0]);
  // Both service arcades end at the closed outer perimeter wall in the actual
  // square survey. Daylit glazing sits above the inspection openings at E and F.
  const windows=coat("wired high-bay daylight glass",0xd4dfe0,.43,.24);
  windows.emissive.setHex(0xadc4d1);windows.emissiveIntensity=.40;
  for(const [extent,sign] of [[site.bounds_xy_m[1]-.064,-1],[site.bounds_xy_m[0]+.064,1]]){
    const y0=bay[2]+.10,y1=bay[3]-.10,n=6,dx=(y1-y0)/n;
    for(let j=0;j<n;j++){
      const y=y0+(j+.5)*dx;
      face(root,metal,extent,y,1.26,dx-.010,2.50,[sign,0,0]);
      face(root,windows,extent,y,2.95,dx-.07,.82,[sign,0,0]);
      face(root,enamel,extent+sign*.006,y,.26,dx-.008,.50,[sign,0,0]);
      for(const z of [2.51,2.95,3.38])plate(root,lip,extent+sign*.023,y,z,.042,dx,.033);
      for(const sy of [-1,0])plate(root,iron,extent+sign*.034,y+dx*.5*sy,2.96,.062,.046,.88);
    }
  }
  // Removable architectural roof: the floor camera sees its underside, while the complete survey remains visible from above.
  const sx=gx-6.1,ex=bay[1]-.12,sy=bay[2]+.12,ey=bay[3]-.12,height=3.89;
  const roofMat=coat("standing-seam roof",0x72817d,.77,.22);
  const skin=new T.Mesh(new T.PlaneGeometry(ex-sx,ey-sy),roofMat);skin.rotation.x=Math.PI;skin.position.set((sx+ex)/2,(sy+ey)/2,height+.17);ceiling.add(skin);
  for(let x=sx+.16;x<ex;x+=2.7){
    plate(ceiling,rail,x,(sy+ey)/2,height,.083,ey-sy,.20);
    for(const z of [height-.113,height+.11])plate(ceiling,board,x,(sy+ey)/2,z,.185,ey-sy,.026);
    plate(ceiling,rail,x,(sy+ey)/2,height-.48,.077,ey-sy,.062);
    const segments=16,pitch=(ey-sy)/segments;
    for(let j=0;j<segments;j++){
      const z0=height-(j%2?.12:.48),z1=height-(j%2?.48:.12);
      rod(ceiling,rail,[x,sy+j*pitch,z0],[x,sy+(j+1)*pitch,z1],.032);
    }
  }
  for(const y of [gy-2.35,gy+2.35]){
    plate(ceiling,iron,(sx+ex)/2,y,height-.22,ex-sx,.060,.064);
    for(let x=sx+1.6;x<ex-.8;x+=3.8){
      for(const dx of [-.61,.61])rod(ceiling,steel,[x+dx,y,height-.22],[x+dx,y,height-.51],.014);
      plate(ceiling,rail,x,y,height-.52,1.62,.24,.083);
      plate(ceiling,tube,x,y,height-.565,1.49,.187,.014);
    }
  }
  for(const {parent,mat,g,arr} of batches.values()){
    const mesh=new T.InstancedMesh(g,mat,arr.length);arr.forEach((matrix,i)=>mesh.setMatrixAt(i,matrix));
    mesh.castShadow=parent!==ceiling||mat===rail;mesh.receiveShadow=true;parent.add(mesh);
  }
  return {root,ceiling};
}
