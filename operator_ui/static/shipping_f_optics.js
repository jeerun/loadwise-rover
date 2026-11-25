/* Z-up surveyed E–F facility. Only the journal supplies transforms of moving equipment. */
function buildShippingDoor(T,world,data){
  const run=data.runs[0],spec=data.site,axes=run.poses.link_order;
  const binds=Object.fromEntries(Object.entries(axes).map(([model,names])=>[model,names.map(n=>{
    const root=new T.Group();root.name=model+"/"+n;world.add(root);return root;
  })]));
  const part=(m,l)=>binds[m][axes[m].indexOf(l)];
  const hall=new T.Group();hall.name="Shipping F";world.add(hall);
  const paint={},batches=new Map(),old=new Map(),o=new T.Object3D();
  const box=new T.BoxGeometry(1,1,1),rod=new T.CylinderGeometry(.5,.5,1,24),hex=new T.CylinderGeometry(.5,.5,1,6);
  const palette={wall:[0xa4aea7,.63,.30],frame:[0x425a5c,.44,.57],enamel:[0x5f7773,.45,.43],sill:[0x9ba6a4,.53,.55],
    steel:[0xb9c1bc,.29,.79],steel2:[0x687a7c,.35,.70],cream:[0xd2c9ac,.47,.32],door:[0xbac2be,.48,.42],
    amber:[0xe0a054,.46,.25],red:[0xc76c3d,.42,.30],oil:[0x263233,.53,.31],rubber:[0x232a29,.76,.02],
    kraft:[0xb3976e,.82,0],timber:[0xad8965,.76,0],label:[0xe7e2d3,.72,.01],glass:[0x45636d,.19,.68]};
  for(const [k,[color,roughness,metalness]] of Object.entries(palette))paint[k]=new T.MeshStandardMaterial({color,roughness,metalness,name:"Shipping / "+k});
  const work=(root,geo,mat,x,y,z,w,d,h,rotation)=>{
    let table=batches.get(root);if(!table){table=new Map();batches.set(root,table);}
    const k=geo.uuid+mat;if(!table.has(k))table.set(k,{geo,mat,poses:[]});
    o.position.set(x,y,z);o.scale.set(w,d,h);if(rotation)o.quaternion.copy(rotation);else o.quaternion.identity();
    o.updateMatrix();table.get(k).poses.push(o.matrix.clone());
  };
  const quat=(a,b,c)=>new T.Quaternion().setFromEuler(new T.Euler(a,b,c,"ZYX"));
  const plate=(g,m,x,y,z,w,d,h,q)=>work(g,box,m,x,y,z,w,d,h,q);
  const axisY=new T.Vector3(0,1,0);
  function beam(g,m,a,b,w,d,round=false){
    const start=new T.Vector3(...a),end=new T.Vector3(...b),line=end.sub(start),len=line.length(),mid=start.addScaledVector(line,.5);
    work(g,round?rod:box,m,mid.x,mid.y,mid.z,w,len,d,new T.Quaternion().setFromUnitVectors(axisY,line.divideScalar(len)));
  }
  function textplate(g,code,small,x,y,z,w,h,front){
    const key=code+" "+small;
    if(!paint[key]){
      const cv=document.createElement("canvas");cv.width=1024;cv.height=256;const c=cv.getContext("2d");
      c.fillStyle="#e3ddc9";c.fillRect(0,0,1024,256);c.fillStyle="#ce8d45";c.fillRect(0,0,24,256);
      c.fillStyle="#243f3e";c.font="bold 108px Arial";c.fillText(code,54,121);
      c.font="bold 49px Arial";c.fillText(small,57,202);
      const tex=new T.CanvasTexture(cv);tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=8;
      paint[key]=new T.MeshStandardMaterial({name:key,color:0xffffff,map:tex,roughness:.56,metalness:.05});
    }
    // Box +X / -X sawcut cannot preserve the lettering basis on both faces; mount one outward plane.
    const mesh=new T.Mesh(new T.PlaneGeometry(w,h),paint[key]);mesh.position.set(x,y,z);
    const right=new T.Vector3(0,front,0),up=new T.Vector3(0,0,1);
    mesh.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(right,up,new T.Vector3(front,0,0)));g.add(mesh);
  }
  function surveyView(){
    const geometries={},mats={},sets=new Map();
    for(const [k,g] of Object.entries(data.original.geometry)){
      const v=new T.BufferGeometry();v.setAttribute("position",new T.Float32BufferAttribute(g.positions,3));
      if(g.normals)v.setAttribute("normal",new T.Float32BufferAttribute(g.normals,3));v.setIndex(g.indices);
      if(!g.normals)v.computeVertexNormals();geometries[k]=v;
    }
    for(const [k,m] of Object.entries(data.original.materials)){
      const c=new T.Color().setRGB(...m.color_srgb,T.SRGBColorSpace);
      mats[k]=new T.MeshStandardMaterial({color:c,roughness:m.roughness,metalness:m.metalness,name:"Survey / "+m.name});
    }
    for(const item of data.original.instances){
      const id=item.geometry+"/"+item.material;
      if(!sets.has(id))sets.set(id,{g:geometries[item.geometry],m:mats[item.material],matrices:[]});
      sets.get(id).matrices.push(item.matrix);
    }
    for(const {g,m,matrices} of sets.values()){
      const mesh=new T.InstancedMesh(g,m,matrices.length);matrices.forEach((a,i)=>mesh.setMatrixAt(i,new T.Matrix4().fromArray(a)));
      mesh.castShadow=mesh.receiveShadow=true;world.add(mesh);
    }
    const shell=factoryInterior(T,world,data.packing);shell.visible=true;buildPackingAnnex(T,world,data.packing);
  }
  surveyView();
  const [seam,east,south,north]=spec.bounds_xy_m,[gx,gy]=spec.door.center_xy_m;
  const tex=new T.TextureLoader(),floorTex=id=>{const t=tex.load("data:image/jpeg;base64,"+document.getElementById(id).textContent);
    t.wrapS=t.wrapT=T.RepeatWrapping;t.anisotropy=8;return t;};
  const floorMap=floorTex("concrete");floorMap.colorSpace=T.SRGBColorSpace;
  const slab=new T.MeshStandardMaterial({name:"Sealed facility floor",map:floorMap,normalMap:floorTex("grain"),roughness:.73,normalScale:new T.Vector2(.13,.13)});
  slab.onBeforeCompile=s=>{s.fragmentShader=s.fragmentShader.replace("#include <map_fragment>","#include <map_fragment>\nfloat q=dot(diffuseColor.rgb,vec3(.2126,.7152,.0722));diffuseColor.rgb=mix(vec3(.25,.26,.24),vec3(q),.19);");};
  outboundHall(T,world,spec.upstream_bounds_xy_m,data.outbound,{"/World/GuardianFinish/Dispatch_068":slab});
  const geo=new T.PlaneGeometry(east-seam,north-south),uv=geo.getAttribute("uv"),pos=geo.getAttribute("position");
  for(let i=0;i<uv.count;i++)uv.setXY(i,(pos.getX(i)+(seam+east)/2)/2,(pos.getY(i)+(south+north)/2)/2);
  const floor=new T.Mesh(geo,slab);floor.position.set((seam+east)/2,(south+north)/2,.0001);floor.receiveShadow=true;hall.add(floor);
  plate(hall,"frame",(seam+east)/2,(south+north)/2,-.079,east-seam,north-south,.154);
  for(let y=south+3;y<north;y+=3)plate(hall,"steel2",(seam+east)/2,y,.0012,east-seam,.006,.002);
  for(let x=seam+3;x<east;x+=3)plate(hall,"steel2",x,(south+north)/2,.0012,.006,north-south,.002);
  for(const sy of [spec.aisle_bounds_xy_m[2],spec.aisle_bounds_xy_m[3]])for(let x=seam+.60;x<east-.35;x+=1.18)plate(hall,"amber",x,sy,.0025,.68,.044,.003);
  const height=spec.shell.height_m,half=spec.door.clear_width_m/2;
  // Inward skins keep the outer walls visible from the floor and let the overhead
  // operator camera see through a nearer wall from outside the survey envelope.
  function wallPanel(x,y,z,w,h,normal,mat){
    const face=new T.Mesh(new T.PlaneGeometry(w,h),paint[mat]);face.position.set(x,y,z);
    const up=new T.Vector3(0,0,1),n=new T.Vector3(...normal);
    face.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(up.clone().cross(n),up,n));
    face.receiveShadow=true;hall.add(face);
  }
  for(let x=seam+1.5;x<east;x+=3){
    wallPanel(x,south+.10,1.12,3,2.24,[0,1,0],"wall");
    wallPanel(x,south+.10,2.76,3,1.04,[0,1,0],"glass");
    wallPanel(x,south+.10,3.465,3,.37,[0,1,0],"wall");
    for(const z of [.42,2.24,3.28])wallPanel(x,south+.115,z,3,.065,[0,1,0],"steel2");
    for(const dx of [-1.46,-.74,0,.74])wallPanel(x+dx,south+.117,2.76,.043,1.05,[0,1,0],"sill");
    wallPanel(x-1.46,south+.12,1.82,.098,3.64,[0,1,0],"frame");
  }
  wallPanel(east-.10,(south+north)/2,height/2,north-south,height,[-1,0,0],"wall");
  for(let y=south+.12;y<north;y+=2.44)wallPanel(east-.115,y,height/2,.07,height,[-1,0,0],"steel2");
  wallPanel(east-.12,(south+north)/2,.22,north-south,.44,[-1,0,0],"steel2");
  // Full-height partition flanks leave the complete measured aperture and a vertical door pocket.
  for(const [lo,hi] of [[south,gy-half-.20],[gy+half+.20,north]]){
    const width=hi-lo;
    plate(hall,"wall",gx,(lo+hi)/2,height/2,spec.shell.wall_thickness_m,width,height);
    for(const sx of [-1,1]){
      for(let y=lo+.23;y<hi-.1;y+=.48)plate(hall,"sill",gx+sx*.101,y,height*.53,.009,.012,height*.87);
      plate(hall,"steel2",gx+sx*.105,(lo+hi)/2,.205,.013,width,.41);
      plate(hall,"frame",gx+sx*.115,(lo+hi)/2,.47,.027,width,.055);
    }
  }
  for(const sy of [-1,1])plate(hall,"frame",gx+.155,gy+sy*(half+.10),height/2,.090,.20,height);
  for(let x=seam+1.50;x<east;x+=3){
    plate(hall,"wall",x,north-.07,1.26,2.99,.12,2.52);
    plate(hall,"glass",x,north-.06,3.06,2.99,.09,1.06);
    plate(hall,"frame",x-1.43,north-.18,2.06,.13,.17,4.12);
    for(const dx of [-.69,0,.69])plate(hall,"sill",x+dx,north-.13,3.06,.032,.04,1.09);
    for(const z of [2.52,3.58,4.04])plate(hall,"steel2",x,north-.16,z,3,.085,.074);
  }
  for(const item of spec.fixtures){
    const [x,y]=item.center_xy_m,[w,d,h]=item.size_m;
    function carton(a,b,z,W,D,H){
      plate(hall,"kraft",a,b,z+H/2,W,D,H);plate(hall,"timber",a,b,z+H+.0005,.047,D,.001);
      plate(hall,"label",a+W*.17,b-D/2-.0005,z+H*.53,W*.2,.002,H*.19);
    }
    if(item.kind==="rack"){
      for(const dx of [-w/2+.06,w/2-.06])for(const dy of [-d/2+.04,d/2-.04]){
        plate(hall,"frame",x+dx,y+dy,h/2,.095,.08,h);plate(hall,"sill",x+dx,y+dy,.017,.18,.17,.034);
        for(let k=0;k<14;k++)plate(hall,"oil",x+dx,y+dy-.041,.26+k*.215,.018,.003,.048);
      }
      for(const z of [.24,1.41,2.61]){
        for(const sy of [-1,1])plate(hall,"red",x,y+sy*(d/2-.053),z,w,.085,.125);
        plate(hall,"timber",x,y,z+.076,w-.14,d-.11,.040);
        for(let k=0;k<5;k++){const xx=x+(k-2)*.81;carton(xx,y-.14,z+.101,.68,.79,.49+(k%2)*.10);}
      }
    }else if(item.kind==="pallet"){
      for(const sx of [-1,0,1])plate(hall,"timber",x+w*.37*sx,y,.05,.095,d,.10);
      for(let j=0;j<7;j++)plate(hall,"timber",x,y+(j-3)*d/7,.117,w,.108,.034);
      for(const xx of [-1,1])for(const yy of [-1,1])carton(x+xx*w*.235,y+yy*d*.235,.135,w*.455,d*.45,h-.135);
    }else{
      for(const dx of [-w/2+.10,w/2-.10])for(const dy of [-d/2+.08,d/2-.08]){
        plate(hall,"frame",x+dx,y+dy,h*.5,.077,.077,h-.06);plate(hall,"sill",x+dx,y+dy,.029,.14,.13,.058);
      }
      for(const sy of [-1,1])plate(hall,"enamel",x,y+sy*(d/2-.045),h-.076,w,.090,.14);
      if(item.kind==="bench")plate(hall,"timber",x,y,h-.025,w,d,.05);
      else{
        for(let j=0;j<33;j++){const xx=x-w/2+.074+j*(w-.148)/32;beam(hall,"steel",[xx,y-d/2+.09,h-.05],[xx,y+d/2-.09,h-.05],.062,.062,true);}
        plate(hall,"frame",x+w*.31,y+d*.45,h-.29,.38,.26,.26);
      }
    }
  }
  for(const [k,m] of Object.entries(data.vehicle.materials))old.set(k,new T.MeshStandardMaterial({
    color:new T.Color().fromArray(m.color),emissive:new T.Color().fromArray(m.emissive),roughness:m.roughness,metalness:m.metalness,side:T.DoubleSide,name:k}));
  const cache={};
  for(const [name,refs] of Object.entries(data.vehicle.groups))for(const id of refs){
    const v=data.vehicle.geometry[id];if(!cache[id]){const g=new T.BufferGeometry();g.setAttribute("position",new T.Float32BufferAttribute(v.position,3));
      g.setAttribute("normal",new T.Float32BufferAttribute(v.normal,3));g.setIndex(v.index);cache[id]=g;}
    const mesh=new T.Mesh(cache[id],old.get(v.material));mesh.castShadow=mesh.receiveShadow=true;part("rover",name).add(mesh);
  }
  // Every gate shape, including the locking pin and the obstruction, starts with actual SDF local geometry.
  for(const [name,shapes] of Object.entries(run.gate_shapes)){
    const group=part("gate",name);
    for(const s of shapes){
      const [x,y,z,a,b,c]=s.pose;
      const mat=name==="leaf"?"door":name==="jam_stop"?"red":name==="lock_pin"?"amber":"frame";
      if(s.kind==="cylinder")work(group,rod,mat,x,y,z,2*s.size[0],s.size[1],2*s.size[0],quat(a,b,c).multiply(quat(Math.PI/2,0,0)));
      else plate(group,mat,x,y,z,...s.size,quat(a,b,c));
    }
  }
  for(const [model,links] of Object.entries(run.aux_shapes||{}))for(const [name,shapes] of Object.entries(links)){
    const group=part(model,name);
    for(const s of shapes){const [x,y,z,a,b,c]=s.pose;plate(group,"amber",x,y,z,...s.size,quat(a,b,c));
      for(const sign of [-1,1])for(let j=0;j<2;j++)plate(group,"oil",x+sign*(s.size[0]/2+.0008),y,z+s.size[2]*(.21+j*.15),.003,s.size[1]*.98,.031);}
  }
  // First neutral pose supplies the true coordinate origin of the rigid door assembly.
  const first=run.poses.frames[0],idx=axes.gate.indexOf("leaf"),q=first.poses.gate[idx];
  const shape=run.gate_shapes.leaf,bottom=Math.min(...shape.map(v=>v.pose[2]-v.size[2]/2)),leaf=part("gate","leaf");
  const [depth,pw,ph]=spec.door.panel_size_m,px=gx-q[0],py=gy-q[1];
  for(const sx of [-1,1]){
    const face=px+sx*(depth/2+.0007);
    for(let section=0;section<5;section++){
      const z=bottom+(section+.5)*ph/5;
      for(const zoff of [-.10,.075])plate(leaf,"sill",face,py,z+zoff,.007,pw-.040,.012);
      if(section>0)plate(leaf,"rubber",face+sx*.003,py,z-ph/10,.006,pw-.015,.014);
      if(section===3)for(const side of [-1,1]){
        plate(leaf,"rubber",face+sx*.003,py+side*.57,z,.013,.43,.152);plate(leaf,"glass",face+sx*.011,py+side*.57,z,.009,.399,.124);
      }
      for(const yy of [-pw/2+.034,pw/2-.034])work(leaf,hex,"steel",face+sx*.004,py+yy,z,.015,.006,.015,quat(0,0,Math.PI/2));
    }
    plate(leaf,"rubber",face,py,bottom+.035,.020,pw,.055);
    textplate(leaf,"F / 01","POWER DOOR",face+sx*.011,py,bottom+ph*.51,.61,.153,sx);
    for(const sy of [-1,1]){
      const yy=gy+sy*(half+.101);
      plate(hall,"steel",gx+sx*.132,yy,1.69,.055,.131,3.38);
      plate(hall,"oil",gx+sx*.163,yy,1.69,.015,.054,3.37);
      for(const z of [.12,.66,1.33,1.99,2.65,3.25])work(hall,hex,"steel",gx+sx*.167,yy,z,.024,.012,.024,quat(0,0,Math.PI/2));
    }
  }
  for(const sy of [-1,1]){
    const yy=gy+sy*(half+.185);
    for(const sx of [-1,1]){
      const xx=gx+sx*.40;
      plate(hall,"oil",xx,yy,.013,.22,.19,.026);beam(hall,"amber",[xx,yy,.022],[xx,yy,.80],.11,.11,true);
      for(const z of [.59,.68])beam(hall,"oil",[xx,yy,z],[xx,yy,z+.035],.111,.111,true);
    }
  }
  const head=3.48;
  beam(hall,"steel",[gx,gy-half-.17,head],[gx,gy+half+.26,head],.104,.104,true);
  for(const dy of [-.81,.81])beam(hall,"oil",[gx,gy+dy-.091,head],[gx,gy+dy+.091,head],.172,.172,true);
  plate(hall,"enamel",gx,gy+half+.24,head,.268,.229,.29);
  for(let j=0;j<6;j++)plate(hall,"steel2",gx-.095+j*.037,gy+half+.36,head,.018,.015,.19);
  const cabinetY=gy+half+.72;
  plate(hall,"oil",gx+.105,cabinetY,.99,.035,.38,.55);plate(hall,"enamel",gx+.188,cabinetY,.99,.150,.354,.51);
  textplate(hall,"F / 01","DRIVE ISOLATOR",gx+.265,cabinetY,1.12,.24,.060,1);
  for(const sy of [-.10,.10])work(hall,rod,sy<0?"amber":"oil",gx+.273,cabinetY+sy,.94,.040,.020,.04,quat(0,0,Math.PI/2));
  beam(hall,"steel2",[gx+.13,cabinetY,1.25],[gx+.13,cabinetY,3.49],.021,.021,true);
  beam(hall,"steel2",[gx+.13,cabinetY,3.49],[gx+.13,gy+half+.31,3.49],.021,.021,true);
  for(const sx of [-1,1])textplate(hall,"SHIPPING F","DISPATCH FLOOR",gx+sx*.113,gy+half+1.67,2.09,1.11,.278,sx);
  for(const [g,table] of batches)for(const {geo,mat,poses} of table.values()){
    const m=new T.InstancedMesh(geo,paint[mat],poses.length);poses.forEach((v,i)=>m.setMatrixAt(i,v));m.castShadow=m.receiveShadow=true;g.add(m);
  }
  return binds;
}
