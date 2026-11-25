/* Original stationary 5.7 m urban delivery truck. Metre-scale optical scenery in the south bay. */
function addParkedShippingVan(T,world,site) {
  const truck=new T.Group();
  truck.name="Shipping F · parked van";
  const [west,east,south]=site.bounds_xy_m;
  truck.position.set((west+east)/2+1.65,south+1.15,0);
  truck.userData.role="Parked optical scenery";
  world.add(truck);
  const finish=(name,color,roughness,metalness=0,emissive=0)=>{
    const m=new T.MeshStandardMaterial({color,roughness,metalness,emissive});
    m.name="Fleet van · "+name;return m;
  };
  const cab=finish("deep petrol enamel",0x2e5860,.32,.30);
  const body=finish("pale ribbed aluminium",0xd4d5cd,.43,.44);
  const skin=finish("satin aluminium",0xaeb7b6,.32,.76);
  const lock=finish("stainless latch",0xc2c9ca,.25,.80);
  const black=finish("rubber gasket",0x232c2d,.72,.03);
  const tire=finish("road tyre",0x242729,.82);
  const iron=finish("frame powder coat",0x344044,.46,.40);
  const glass=finish("laminated glass",0x355058,.19,.47);
  const lens=finish("headlamp optic",0xc3d2c8,.22,.21);
  const amber=finish("amber reflector",0xd98a3b,.38,.14);
  const red=finish("red reflector",0xc94b37,.36,.16);
  const wheelMetal=finish("wheel steel",0x9da5a5,.42,.70);
  const panelMat=finish("rear door",0xe1dfd3,.48,.31);
  const livery=finish("depot consignment marking",0xffffff,.50,.09);
  if(typeof document!=="undefined"){
    const cv=document.createElement("canvas");cv.width=1024;cv.height=320;
    const c=cv.getContext("2d");
    c.fillStyle="#234c50";c.fillRect(0,0,1024,320);
    c.fillStyle="#e69e48";c.fillRect(0,0,25,320);c.fillRect(44,38,7,245);
    c.fillStyle="#f1ead9";c.font="bold 121px Arial";c.fillText("DISPATCH",78,148);
    c.font="bold 44px Arial";c.fillText("PARTS SERVICE",83,238);
    c.fillStyle="#e69e48";c.fillRect(729,46,4,225);
    c.fillStyle="#f1ead9";c.font="bold 48px Arial";c.fillText("DEPOT",767,115);
    c.font="bold 105px Arial";c.fillText("04",765,229);
    livery.map=new T.CanvasTexture(cv);livery.map.colorSpace=T.SRGBColorSpace;
    livery.map.anisotropy=8;
  }
  const unitBox=new T.BoxGeometry(1,1,1);
  function mesh(name,geometry,mat,x=0,y=0,z=0) {
    const item=new T.Mesh(geometry,mat);item.name="Van · "+name;item.position.set(x,y,z);
    item.castShadow=true;item.receiveShadow=true;truck.add(item);return item;
  }
  function box(n,m,x,y,z,w,d,h) {const v=mesh(n,unitBox,m,x,y,z);v.scale.set(w,d,h);return v;}
  function tube(n,m,a,b,r,segments=16) {
    const start=new T.Vector3(...a),delta=new T.Vector3(...b).sub(start);
    const v=mesh(n,new T.CylinderGeometry(r,r,delta.length(),segments),m);
    v.position.copy(start).addScaledVector(delta,.5);v.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),delta.normalize());return v;
  }
  function face(n,m,points) {
    const g=new T.BufferGeometry(),ind=[];
    for(let j=1;j<points.length-1;j++)ind.push(0,j,j+1);
    g.setAttribute("position",new T.Float32BufferAttribute(points.flat(),3));g.setIndex(ind);g.computeVertexNormals();
    const double=m.clone();double.name=m.name;double.side=T.DoubleSide;return mesh(n,g,double);
  }
  // Road chassis, differential, spring packs and underrun protection sit behind the visible bodies.
  for(const side of [-1,1]) {
    box("Ladder rail",iron,-.07,side*.46,.57,5.20,.11,.17);
    box("Side underrun rail",skin,-.60,side*.81,.36,1.56,.060,.072);
    for(const x of [-1.18,-.05])box("Underrun bracket",iron,x,side*.73,.48,.057,.18,.27);
    for(const axle of [-1.72,1.62]){
      for(let j=0;j<3;j++)box("Leaf spring",iron,axle,side*.45,.45+j*.014,.75-j*.14,.064,.016);
    }
  }
  for(const x of [-2.39,-1.72,-.64,.38,1.62,2.34])box("Cross member",iron,x,0,.57,.084,1.02,.10);
  for(const x of [-1.72,1.62]){
    tube("Axle",iron,[x,-.75,.355],[x,.75,.355],.081,20);
    for(const sign of [-1,1]){
      const y=sign*.755,centerZ=.366;
      const profile=[[.185,-.117],[.305,-.119],[.347,-.099],[.365,-.069],[.366,.056],[.36,.087],[.335,.107],[.29,.118],[.185,.110]];
      const tyre=mesh("Contoured sidewall",new T.LatheGeometry(profile.map(([r,ax])=>new T.Vector2(r,ax)),72),tire,x,y,centerZ);
      tyre.updateMatrix();
      const arch=new T.Shape();
      arch.absarc(0,0,.415,.06,Math.PI-.06,false);
      arch.absarc(0,0,.388,Math.PI-.06,.06,true);arch.closePath();
      const archGeometry=new T.ExtrudeGeometry(arch,{depth:.071,steps:1,curveSegments:28,
        bevelEnabled:true,bevelSize:.005,bevelThickness:.005,bevelSegments:2});
      archGeometry.rotateX(Math.PI/2);
      mesh("Formed wheel guard",archGeometry,x>0?cab:skin,x,y+sign*.091+.036,centerZ);
      box("Spray flap",black,x-.397,y,.259,.026,.209,.286);
      for(const offset of [-.044,.018,.066]){
        const groove=mesh("Circumferential tread",new T.TorusGeometry(.3632,.0028,6,72),black,x,y+offset,centerZ);
        groove.rotation.x=Math.PI/2;
      }
      const fy=y+sign*.110;
      tube("Pressed rim",wheelMetal,[x,fy-sign*.055,centerZ],[x,fy,centerZ],.218,48);
      tube("Wheel centre",skin,[x,fy,centerZ],[x,fy+sign*.023,centerZ],.104,32);
      for(let i=0;i<8;i++){
        const t=i*Math.PI*.25;
        const point=(r,delta)=>[x+Math.cos(t)*r,fy+sign*delta,centerZ+Math.sin(t)*r];
        tube("Rim vent",iron,point(.159,.0003),point(.159,.0025),.025,12);
        tube("Hex wheel nut",lock,point(.079,.021),point(.079,.033),.012,6);
      }
    }
  }
  // Two welded freight doors with seals, locking rods, hinges and flush lever catches.
  box("Freight box floor",iron,-.97,0,.79,3.67,1.79,.114);
  box("Aluminium freight case",body,-.97,0,1.68,3.68,1.77,1.79);
  box("Roof cap",skin,-.97,0,2.603,3.75,1.81,.068);
  for(const sign of [-1,1]){
    for(const z of [.835,2.564])box("Side rub rail",skin,-.97,sign*.898,z,3.73,.032,.063);
    for(let j=0;j<29;j++)box("Formed skin rib",body,-2.728+j*.125,sign*.889,1.70,.019,.016,1.61);
    for(const x of [-2.80,.856])box("Corner extrusion",skin,x,sign*.882,1.70,.068,.068,1.77);
    for(const x of [-2.55,-1.73,-.91,-.09,.58])box("Side conspicuity",amber,x,sign*.923,.87,.15,.009,.026);
    const decal=mesh("Depot marking",new T.PlaneGeometry(1.32,.413),livery,-.60,sign*.902,1.95);
    decal.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(
      new T.Vector3(-sign,0,0),new T.Vector3(0,0,1),new T.Vector3(0,sign,0)));
    const center=sign*.447;
    box("Rear hanging door gasket",black,-2.823,center,1.70,.033,.88,1.73);
    box("Rear door centre",panelMat,-2.845,center,1.70,.019,.83,1.68);
    tube("Vertical lock rod",lock,[-2.870,sign*.34,.913],[-2.870,sign*.34,2.48],.013,18);
    for(const z of [.951,1.59,2.46]){
      box("Rod guide",skin,-2.879,sign*.34,z,.042,.077,.047);
      box("Door hinge strap",skin,-2.864,sign*.739,z,.032,.246,.056);
    }
    tube("Door lever",iron,[-2.901,sign*.34,1.27],[-2.901,sign*.55,1.261],.014);
    box("Rear combination light",iron,-2.78,sign*.72,.66,.087,.25,.095);
    box("Rear stop lens",red,-2.827,sign*.693,.662,.014,.13,.059);
    box("Rear direction lens",amber,-2.827,sign*.797,.662,.014,.063,.059);
  }
  box("Rear impact beam",skin,-2.77,0,.41,.093,1.80,.105);
  // Forward-control cab. A swept three-dimensional casting produces the sloping screen, roof and rounded nose.
  const outline=[[.96,.72],[2.62,.72],[2.80,.84],[2.82,1.39],[2.75,1.65],[2.38,2.19],[2.21,2.31],[1.10,2.31],[.95,2.16]];
  const shape=new T.Shape();outline.forEach(([x,z],i)=>i?shape.lineTo(x,z):shape.moveTo(x,z));shape.closePath();
  const cabin=new T.ExtrudeGeometry(shape,{depth:1.52,bevelEnabled:true,bevelThickness:.043,bevelSize:.043,bevelSegments:3,steps:1});
  cabin.rotateX(Math.PI/2);mesh("Stamped forward control cab",cabin,cab,0,.76,0);
  function screen(n,m,lo,hi,y) {
    return face(n,m,[[lo[0],-y,lo[1]],[lo[0],y,lo[1]],[hi[0],y*.96,hi[1]],[hi[0],-y*.96,hi[1]]]);
  }
  screen("Windscreen lip",black,[2.802,1.645],[2.427,2.207],.728);
  screen("Bonded windscreen",glass,[2.797,1.672],[2.449,2.184],.690);
  for(const side of [-1,1]){
    const y=side*.808;
    face("Side glazing gasket",black,[[1.072,y,1.54],[2.62,y,1.56],[2.30,y,2.192],[1.11,y,2.196]]);
    face("Door window",glass,[[1.142,y+side*.001,1.58],[2.507,y+side*.001,1.598],[2.267,y+side*.001,2.146],[1.161,y+side*.001,2.146]]);
    box("Sliding window post",black,1.551,y+side*.003,1.863,.031,.011,.56);
    box("Grab handle",black,1.252,y+side*.011,1.403,.135,.03,.028);
    for(const [a,b] of [
      [[1.076,y,1.515],[1.076,y,.897]],[[1.076,y,.897],[1.245,y,.846]],
      [[1.245,y,.846],[2.200,y,.846]],[[2.200,y,.846],[2.486,y,1.082]],
      [[2.486,y,1.082],[2.61,y,1.525]]
    ])tube("Pressed door seam",iron,a,b,.005,8);
    tube("Mirror support",iron,[2.36,y,1.69],[2.36,y+side*.136,1.80],.012);
    box("Mirror casing",black,2.32,y+side*.139,1.859,.119,.063,.189);
    box("Mirror face",skin,2.255,y+side*.137,1.865,.008,.053,.149);
    box("Step flange",iron,1.09,y,.66,.4,.106,.052);
    box("Front lamp surround",iron,2.823,side*.563,1.106,.065,.37,.148);
    box("Headlamp lens",lens,2.861,side*.535,1.108,.012,.255,.107);
    box("Signal lens",amber,2.861,side*.721,1.106,.010,.059,.103);
    tube("Wiper",black,[2.798,side*.05,1.69],[2.627,side*.50,1.95],.008,10);
  }
  box("Front impact fascia",iron,2.84,0,.785,.12,1.70,.17);
  for(let j=0;j<6;j++)box("Radiator louvre",black,2.868,0,.97+j*.053,.015,.75,.023);
  box("Front plate",panelMat,2.899,0,.785,.009,.324,.076);
  return truck;
}
