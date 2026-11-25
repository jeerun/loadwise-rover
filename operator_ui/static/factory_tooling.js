/* Stationary fixtures and machined stock. Coordinates are shared with the dispatch floor. */
function factoryTooling(T,scene) {
  const shapes=new Map(), stock=new T.Shape();
  const a=.066,b=.054,r=.010;
  stock.moveTo(-a+r,-b);stock.lineTo(a-r,-b);stock.quadraticCurveTo(a,-b,a,-b+r);
  stock.lineTo(a,b-r);stock.quadraticCurveTo(a,b,a-r,b);stock.lineTo(-a+r,b);
  stock.quadraticCurveTo(-a,b,-a,b-r);stock.lineTo(-a,-b+r);stock.quadraticCurveTo(-a,-b,-a+r,-b);
  function bore(x,y,radius){const h=new T.Path();h.absarc(x,y,radius,0,Math.PI*2,true);stock.holes.push(h);}
  bore(0,0,.029);
  for(const x of [-.049,.049])for(const y of [-.038,.038])bore(x,y,.0045);
  const flange=new T.ExtrudeGeometry(stock,{depth:.020,bevelEnabled:true,bevelSize:.0009,bevelThickness:.0009,bevelSegments:2,curveSegments:16});
  function band(ro,ri,h){const s=new T.Shape(),p=new T.Path();s.absarc(0,0,ro,0,2*Math.PI,false);
    p.absarc(0,0,ri,0,2*Math.PI,true);s.holes.push(p);return new T.ExtrudeGeometry(s,{depth:h,bevelEnabled:false,curveSegments:20});}
  const face=band(.043,.029,.003),unit=new T.BoxGeometry(1,1,1),
    taper=new T.CylinderGeometry(.045,.021,.051,32),collet=new T.CylinderGeometry(.021,.016,.026,12),
    shank=new T.CylinderGeometry(.007,.007,.031,16);
  for(const g of [taper,collet,shank])g.rotateX(Math.PI/2);
  const die=new T.MeshStandardMaterial({name:"tooling cast aluminum",color:0x839195,metalness:.76,roughness:.37});
  const alloy=new T.MeshStandardMaterial({name:"machined alloy",color:0xa8afb2,metalness:.88,roughness:.28});
  const black=new T.MeshStandardMaterial({name:"fixture liner",color:0x30373a,metalness:.18,roughness:.64});
  const obj=new T.Object3D();
  function put(geometry,material,x,y,z,angle=0,scale=[1,1,1]){
    const key=geometry.uuid+material.uuid;
    if(!shapes.has(key))shapes.set(key,{geometry,material,matrices:[]});
    obj.position.set(x,y,z);obj.rotation.set(0,0,angle);obj.scale.fromArray(scale);obj.updateMatrix();shapes.get(key).matrices.push(obj.matrix.clone());
  }
  function cover(x,y,z,angle){put(flange,die,x,y,z,angle);put(face,alloy,x,y,z+.020,angle);}
  // The transport trays carry bored bearing covers. Open bores reveal the underlying stack.
  for(const i of [0,1,3]){
    const x=7.08+i*.92,y=5.56,z=.572;
    for(const side of [-1,1])put(unit,black,x+side*.144,y,z+.034,0,[.014,.492,.068]);
    for(const dx of [-.086,.086])for(const dy of [-.156,0,.156]){
      if(i===0&&dy>0)continue;
      // Each stack rests on the moulded tote bottom; heights vary by actual count.
      const count=i===1?4:(dx<0?2:3);
      for(let h=0;h<count;h++)cover(x+dx,y+dy,z+h*.024,dx>0?.025:0);
    }
  }
  for(const [x,y] of [[7,7.46],[8.67,7.46],[10.34,7.46],[7,3.70],[8.67,3.70],[10.34,3.70],[-5.45,-2.56],[-2,-2.55]]){
    put(taper,alloy,x-.038,y-.030,.979);put(collet,black,x-.038,y-.030,.944);put(shank,alloy,x-.038,y-.030,.920);
    cover(x-.05,y-.025,.791,0);
    // A short flushing nozzle on the spindle head points into the recess.
    for(let j=0;j<5;j++)put(unit,black,x+.026+j*.010,y-.047,1.041-j*.015,-.14,[.018,.019,.023]);
  }
  for(const {geometry,material,matrices} of shapes.values()){
    const batch=new T.InstancedMesh(geometry,material,matrices.length);
    matrices.forEach((m,i)=>batch.setMatrixAt(i,m));batch.castShadow=true;batch.receiveShadow=true;scene.add(batch);
  }
}
