/* Optical trim on the surveyed carrier links. SI metres in each owning link's frame. */
function applySquareCarrierFinish(T,links,names,shipping){
  const base=links[names.indexOf("base")],parts=shipping.carrierFinishParts;
  // Original material tiles at a physical repeat of eight centimetres. Preserve imported geometry and normals.
  function surface(kind){
    const size=128,cv=document.createElement("canvas"),nc=document.createElement("canvas");
    cv.width=cv.height=nc.width=nc.height=size;
    const a=cv.getContext("2d"),b=nc.getContext("2d"),color=a.createImageData(size,size),normal=b.createImageData(size,size);
    let seed=2747636419;const noise=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
    const height=new Float32Array(size*size);
    for(let y=0;y<size;y++)for(let x=0;x<size;x++){
      const i=y*size+x;
      height[i]=kind==="brushed"?.50*Math.sin(y*.91)+.20*Math.sin(y*2.9+x*.016)+noise()*.16:noise()*.72+.12*Math.cos(x*.36)*Math.cos(y*.25);
    }
    const h=(x,y)=>height[((y+size)%size)*size+(x+size)%size];
    for(let y=0;y<size;y++)for(let x=0;x<size;x++){
      const i=4*(y*size+x),val=kind==="rubber"?225+height[i/4]*23:239+height[i/4]*9;
      color.data.set([val,val,val,255],i);
      normal.data.set([128+(h(x-1,y)-h(x+1,y))*42,128+(h(x,y-1)-h(x,y+1))*42,252,255],i);
    }
    a.putImageData(color,0,0);b.putImageData(normal,0,0);
    const map=new T.CanvasTexture(cv),normalMap=new T.CanvasTexture(nc);map.colorSpace=T.SRGBColorSpace;
    for(const t of [map,normalMap]){t.wrapS=t.wrapT=T.RepeatWrapping;t.anisotropy=8;}
    return {map,normalMap};
  }
  const tiles=new Map();
  for(const link of links)link.traverse(obj=>{
    if(!obj.isMesh)return;const m=obj.material,k=m.name;
    const kind=/Rubber|Tread|CaseSeal/.test(k)?"rubber":/Titanium|Machined|BeadBlast/.test(k)?"brushed":/Case$|Graphite|Flank|CastEnamel/.test(k)?"enamel":null;
    if(!kind)return;
    if(!tiles.has(kind))tiles.set(kind,surface(kind));
    Object.assign(m,tiles.get(kind));m.normalScale.setScalar(kind==="rubber"?.52:.27);m.needsUpdate=true;
    const geom=obj.geometry;if(geom.hasAttribute("uv"))return;
    const pts=geom.getAttribute("position"),norm=geom.getAttribute("normal"),uv=new Float32Array(2*pts.count);
    for(let i=0;i<pts.count;i++){
      const nx=Math.abs(norm.getX(i)),ny=Math.abs(norm.getY(i)),nz=Math.abs(norm.getZ(i));
      const x=pts.getX(i),y=pts.getY(i),z=pts.getZ(i);
      uv[2*i]=(nx>=ny&&nx>=nz?y:x)/.08;uv[2*i+1]=(nz>=nx&&nz>=ny?y:z)/.08;
    }
    geom.setAttribute("uv",new T.BufferAttribute(uv,2));
  });
  const make=(name,color,metalness,roughness)=>new T.MeshStandardMaterial({name:"Endurance / "+name,color,metalness,roughness});
  const graphite=make("cast graphite",0x303944,.53,.32),lid=make("ceramic enamel",0xd5d2c0,.40,.31);
  const metal=make("machined hub",0xb5b5a9,.76,.28),rubber=make("black gasket",0x151a1b,.02,.81);
  const anodized=make("lift bearing",0xa87947,.69,.34),blue=make("gunmetal blue",0x3d5860,.54,.40);
  const amber=make("amber reflector",0xf49c37,.35,.29),lamp=make("rear lamp lens",0xa72d1a,.22,.22);
  lamp.emissive.setHex(0xfc5532);lamp.emissiveIntensity=1.8;
  const dummy=new T.Object3D(),batches=new Map(),box=new T.BoxGeometry(1,1,1);
  const puck=new T.CylinderGeometry(.5,.5,1,40),hex=new T.CylinderGeometry(.5,.5,1,6);
  function instance(parent,geometry,material,p,s,q){
    if(!batches.has(parent))batches.set(parent,new Map());
    const group=batches.get(parent),key=geometry.uuid+material.uuid;
    if(!group.has(key))group.set(key,{geometry,material,poses:[]});
    dummy.position.fromArray(p);dummy.scale.fromArray(s);dummy.quaternion.identity();if(q)dummy.quaternion.copy(q);
    dummy.updateMatrix();group.get(key).poses.push(dummy.matrix.clone());
  }
  function mesh(parent,geometry,material,p){
    const m=new T.Mesh(geometry,material);m.position.fromArray(p);m.castShadow=m.receiveShadow=true;parent.add(m);return m;
  }
  function outline(points){
    const s=new T.Shape();s.moveTo(...points[0]);for(const p of points.slice(1))s.lineTo(...p);s.closePath();return s;
  }
  function stamp(shape,depth,bevel=.002){
    const g=new T.ExtrudeGeometry(shape,{depth,bevelEnabled:true,bevelSize:bevel,bevelThickness:bevel,bevelSegments:3,curveSegments:18});
    g.translate(0,0,-depth/2);g.rotateX(Math.PI/2);return g;
  }
  function pin(parent,x,y,z,r,d,mat=metal,g=puck){instance(parent,g,mat,[x,y,z],[2*r,d,2*r]);}
  for(const sign of [-1,1]){
    // These side cheeks stay between the steering sweeps. Service fasteners sit on their outer faces.
    const side=outline([[-.204,.115],[-.197,.17],[-.156,.202],[.124,.202],[.188,.173],[.206,.133],[.170,.119],[-.166,.111]]);
    mesh(base,stamp(side,.022),graphite,[0,sign*.194,0]);
    const panel=outline([[-.177,.145],[-.142,.187],[.116,.187],[.157,.167],[.168,.143],[.121,.131],[-.131,.131]]);
    mesh(base,stamp(panel,.008),lid,[0,sign*.208,0]);
    for(const x of [-.14,.124])pin(base,x,sign*.214,.158,.006,.004,graphite,hex);
    for(let i=0;i<3;i++)instance(base,box,amber,[-.14+i*.027,sign*.208,.124],[.017,.005,.005]);
  }
  // Thin stamped side covers follow the physical X members, including their real pitch and pivot positions.
  for(const arm of Object.values(parts).filter(p=>p.name.startsWith("arm_"))){
    const [cx,cy,cz]=arm.center_m,sg=Math.sign(cy),angle=arm.rpy_rad[1],half=arm.dimensions_m[0]/2;
    const bearing=.021,cover=new T.Shape();
    cover.moveTo(-half,-bearing);cover.quadraticCurveTo(-half-bearing,-bearing,-half-bearing,0);
    cover.quadraticCurveTo(-half-bearing,bearing,-half,bearing);cover.lineTo(-half+.044,.023);
    cover.lineTo(-.067,.017);cover.lineTo(-.024,.022);cover.lineTo(.030,.022);cover.lineTo(.091,.015);
    cover.lineTo(half-.039,.022);cover.lineTo(half,.020);cover.quadraticCurveTo(half+bearing,.020,half+bearing,0);
    cover.quadraticCurveTo(half+bearing,-bearing,half,-bearing);cover.lineTo(half-.04,-.022);
    cover.lineTo(.078,-.014);cover.lineTo(.025,-.022);cover.lineTo(-.026,-.022);cover.lineTo(-.10,-.014);cover.closePath();
    const face=mesh(base,stamp(cover,.006,.0014),arm.name.endsWith("aft")?blue:metal,[cx,cy+sg*.008,cz]);
    face.rotation.y=angle;
    // Shallow pressed channel between the bearings reads at floor-camera distance.
    for(const u of [-.125,.125]){
      const channel=mesh(face,stamp(outline([[-.074,-.003],[-.065,.003],[.063,.003],[.074,-.003]]),.001,.0006),graphite,[u,sg*.0044,0]);
      channel.name="Stamped bearing web";
    }
    for(const u of [-half,0,half]){
      const x=cx+Math.cos(angle)*u,z=cz-Math.sin(angle)*u,y=cy+sg*.014;
      pin(base,x,y,z,u===0?.021:.018,.007,graphite);pin(base,x,y+sg*.004,z,.013,.004,anodized);
      pin(base,x,y+sg*.007,z,.007,.003,metal,hex);
    }
  }
  const tray=parts.tray;
  if(tray){
    const [cx,cy,cz]=tray.center_m,[l,w]=tray.dimensions_m;
    const seal=outline([[-l/2+.018,-.012],[-l/2,-.001],[-l/2+.008,.009],[l/2-.012,.009],[l/2,.002],[l/2-.017,-.012]]);
    for(const sign of [-1,1]){
      mesh(base,stamp(seal,.006,.0012),blue,[cx,cy+sign*(w/2),cz]);
      for(let i=-1;i<=1;i++)pin(base,cx+i*l*.34,cy+sign*(w/2+.004),cz,.004,.003,metal,hex);
    }
  }
  // Rear moulding and two protected red marker lenses across the crash member.
  const tail=outline([[-.136,-.025],[-.158,-.012],[-.145,.020],[-.125,.026],[.125,.026],[.145,.020],[.158,-.012],[.136,-.025]]);
  const fascia=mesh(base,stamp(tail,.010),graphite,[-.51,0,.126]);fascia.rotation.z=Math.PI/2;
  for(const s of [-1,1]){
    instance(base,box,rubber,[-.518,s*.097,.134],[.009,.061,.019]);
    for(let j=0;j<4;j++)instance(base,box,lamp,[-.524,s*(.076+j*.0135),.135],[.004,.010,.008]);
  }
  // Paired shield plates let a technician lift the rear cover without removing the cassette.
  const access=outline([[-.103,-.067],[.083,-.067],[.101,-.047],[.101,.055],[.087,.067],[-.094,.067],[-.105,.055]]);
  const cover=mesh(base,stamp(access,.003,.0015),blue,[-.372,0,.153]);cover.rotation.x=-Math.PI/2;
  for(const x of [-.445,-.298])for(const y of [-.048,.048]){
    const q=new T.Quaternion().setFromAxisAngle(new T.Vector3(1,0,0),Math.PI/2);
    instance(base,hex,metal,[x,y,.158],[.010,.004,.010],q);
  }
  for(let i=0;i<6;i++)instance(base,box,rubber,[-.397+i*.011,0,.157],[.005,.072,.002]);
  // A formed guard follows each steering carrier. The wheel face fasteners rotate with the wheel.
  const r=shipping.pilotVehicle.wheel_radius_m,guard=new T.Shape(),r0=r+.010,r1=r+.016,a0=.57,a1=2.55;
  guard.absarc(0,0,r1,a0,a1,false);guard.absarc(0,0,r0,a1,a0,true);guard.closePath();
  const guardMesh=stamp(guard,.058,.0012);
  for(const tag of ["fl","fr","rl","rr"]){
    const s=tag.endsWith("l")?1:-1,wheel=links[names.indexOf("wheel_"+tag)],knuckle=links[names.indexOf("knuckle_"+tag)];
    mesh(knuckle,guardMesh,blue,[0,0,0]);pin(wheel,0,s*.034,0,.052,.004,graphite);
    pin(wheel,0,s*.037,0,.031,.004,metal);pin(wheel,0,s*.040,0,.019,.004,graphite);
    for(let j=0;j<6;j++){
      const angle=j*Math.PI/3;pin(wheel,.039*Math.cos(angle),s*.037,.039*Math.sin(angle),.004,.005,metal,hex);
    }
  }
  // Original equipment plate, authored as type so the raised case can be identified in tight views.
  function plate(label,sub,p,w,h,normal){
    const c=document.createElement("canvas");c.width=768;c.height=160;const ctx=c.getContext("2d");
    ctx.fillStyle="#202a2c";ctx.fillRect(0,0,c.width,c.height);ctx.fillStyle="#eda456";ctx.fillRect(0,0,14,c.height);
    ctx.fillStyle="#edefdf";ctx.font="bold 75px Arial";ctx.fillText(label,30,78);ctx.font="34px monospace";ctx.fillText(sub,32,132);
    const texture=new T.CanvasTexture(c);texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=8;
    const m=mesh(base,new T.PlaneGeometry(w,h),new T.MeshStandardMaterial({name:"Etched equipment plate",map:texture,roughness:.49,metalness:.22}),p);
    const up=new T.Vector3(0,0,1),n=new T.Vector3(...normal),side=new T.Vector3().crossVectors(up,n);
    m.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(side,up,n));
  }
  for(const s of [-1,1])plate("LOADWISE","E/F   ·   CARRIER 01",[0,s*.214,.161],.19,.040,[0,s,0]);
  for(const [parent,groups] of batches)for(const d of groups.values()){
    const group=new T.InstancedMesh(d.geometry,d.material,d.poses.length);
    d.poses.forEach((m,i)=>group.setMatrixAt(i,m));group.instanceMatrix.needsUpdate=true;
    group.castShadow=group.receiveShadow=true;parent.add(group);
  }
}
