// Optical finishes for the Shipping F relay. Dimensions in metres, Z up.
// These groups never enter rig telemetry, physical replay or pointer hits.
window.makeTransferBay = function(T,world,room,site) {
  const fittings=[], fixtures=new T.Group();
  fixtures.name="Shipping F / receiving light";
  world.add(fixtures);
  const cartonRoom=room.bounds_xy_m;
  const sky=world.children.find(s=>s.isHemisphereLight);
  let ambient;
  const graphite=0x26333b, alloy=0xa2b2b7, amber=0xf7a433, pale=0xeee4c8;
  function attach(parent,title){
    const g=new T.Group();
    g.name=title;
    g.visible=false;
    parent.add(g);
    fittings.push(g);
    return g;
  }
  const satin=new T.MeshStandardMaterial({roughness:.35,metalness:.48});
  const cube=new T.BoxGeometry(), plane=new T.PlaneGeometry(), marker=new T.Object3D();
  function batch(parent,pieces){
    const blocks=new T.InstancedMesh(cube,satin,pieces.length);
    pieces.forEach(([x,y,z,w,d,h,color],i)=>{
      marker.scale.set(w,d,h);marker.position.set(x,y,z);marker.updateMatrix();
      blocks.setMatrixAt(i,marker.matrix);blocks.setColorAt(i,new T.Color(color));
    });
    blocks.castShadow=blocks.receiveShadow=true;
    blocks.raycast=()=>{};
    parent.add(blocks);
  }
  function paint(w,h,draw) {
    const canvas=document.createElement("canvas");
    canvas.width=w;canvas.height=h;
    draw(canvas.getContext("2d"),w,h);
    const map=new T.CanvasTexture(canvas);
    map.colorSpace=T.SRGBColorSpace;map.anisotropy=4;
    return map;
  }
  // The plate names match the two distinct roles shown by the desk.
  function plaque(code,note) {
    const map=paint(1024,256,ctx=>{
      ctx.fillStyle="#13252b";ctx.fillRect(0,0,1024,256);
      if(code==="F") {
        ctx.fillStyle="#142b32";ctx.fillRect(0,0,1024,256);
        ctx.fillStyle="#e8ac4e";ctx.fillRect(0,0,232,256);
        ctx.fillStyle="#13262d";ctx.font="bold 211px Arial";ctx.fillText("F",50,203);
        ctx.fillStyle="#edf0ef";ctx.font="bold 120px Arial";ctx.fillText(note,280,166,675);
        return;
      }
      ctx.fillStyle="#e9ac4e";ctx.fillRect(24,21,14,214);
      ctx.fillStyle="#f0f3e8";ctx.font="bold 141px Arial";
      ctx.fillText(code,76,176,350);
      ctx.fillStyle="#acc1bf";ctx.font="bold 47px Arial";
      ctx.fillText("LOADWISE",472,92);
      ctx.fillStyle="#ffc16b";ctx.font="bold 36px Arial";
      ctx.fillText(note,474,155,475);
      ctx.fillRect(475,190,438,7);
      ctx.fillStyle="#848e8c";
      for(const x of [63,998])for(const y of [25,231]){ctx.beginPath();ctx.arc(x,y,7,0,7);ctx.fill()}
    });
    return new T.MeshStandardMaterial({map,metalness:.32,roughness:.47});
  }
  function label(g,m,x,y,z,w,angle) {
    const decal=new T.Mesh(plane,m);
    decal.scale.set(w,w/4,1);
    decal.position.set(x,y,z);
    decal.rotation.set(Math.PI/2,0,angle,"ZXY");
    decal.receiveShadow=true;
    decal.raycast=()=>{};
    g.add(decal);
  }
  const pool=paint(256,256,(ctx,w)=>{
    const fade=ctx.createRadialGradient(128,128,0,128,128,128);
    fade.addColorStop(0,"#000");fade.addColorStop(.38,"#000c");
    fade.addColorStop(.66,"#0004");fade.addColorStop(1,"#0000");
    ctx.fillStyle=fade;ctx.fillRect(0,0,w,w);
  });
  function shade(parent,x,y,w,d,opacity,z=.0018) {
    const mat=new T.MeshBasicMaterial({map:pool,transparent:true,depthWrite:false,opacity,toneMapped:false});
    const shadow=new T.Mesh(plane,mat);
    shadow.renderOrder=1;shadow.position.set(x,y,z);shadow.scale.set(w,d,1);
    shadow.raycast=()=>{};parent.add(shadow);
    return shadow;
  }
  // Both four-wheel bases remain on the floor. The pallet's independent
  // shadow spreads and fades according to its actual height above the floor.
  const cargoShade=shade(fixtures,0,0,1,1,0);
  // Both side labels follow the same unit throughout the transfer. The original
  // front ticket, tape, pallet runners and box keep their registered pose.
  const parcel=new T.Group();
  fixtures.add(parcel);
  const paper=new T.MeshStandardMaterial({roughness:.84,polygonOffset:true,polygonOffsetFactor:-1.4,polygonOffsetUnits:-3});
  const sticker=new T.Mesh(plane,paper);
  sticker.raycast=()=>{};
  sticker.rotation.set(Math.PI/2,0,-Math.PI/2,"ZXY");
  sticker.receiveShadow=true;
  const otherSide=sticker.clone();
  otherSide.rotation.z=Math.PI/2;
  otherSide.raycast=()=>{};
  parcel.add(sticker,otherSide);
  let previous;
  function ticket(pose,item) {
    parcel.visible=Boolean(pose&&pose.unit_id===item?.cargo_id);
    if(!parcel.visible)return;
    if(previous!==pose.unit_id) {
      previous=pose.unit_id;
      const [w,d,h]=item.cargo_size_m;
      sticker.position.set(-w/2-.0016,d*.17,h*.12);
      sticker.scale.set(d*.344,d*.172,1);
      otherSide.position.set(w/2+.0016,-d*.17,h*.12);
      otherSide.scale.copy(sticker.scale);
      paper.map?.dispose();
      paper.map=paint(640,320,ctx=>{
        ctx.fillStyle="#ede7d8";ctx.fillRect(0,0,640,320);
        ctx.fillStyle="#28322f";
        ctx.fillRect(14,15,612,51);ctx.fillStyle="#ede7d8";
        ctx.font="bold 32px Arial";ctx.fillText("LOADWISE    /    SHIPPING",34,54);
        ctx.fillStyle="#242727";
        ctx.font="bold 77px Arial";ctx.fillText(pose.unit_id,27,149,578);
        ctx.font="bold 38px Arial";ctx.fillText(pose.net_kg+" kg   NET",32,207);
        ctx.font="31px Arial";ctx.fillText(pose.contents,323,207,273);
        // Simulated stock print, never scanned to decide which parcel moves.
        for(let i=0;i<108;i++)ctx.fillRect(33+5.2*i,230,1+(i*17%7)%4,64);
      });
      paper.needsUpdate=true;
    }
    parcel.position.fromArray(pose.cart.cargo_center_xyz_m);
    parcel.rotation.z=pose.cart.cargo_yaw_rad;
  }
  function reach(truck){
    const g=attach(truck,"F-RT / cabinet finish"), parts=[];
    const name=plaque("F-RT","REACH TRUCK");
    shade(g,0,0,1.55,.83,.44);
    shade(g,-.1,0,1.09,.66,.66);
    for(const s of [-1,1]){
      // The cabinet is the fixed 0.32 × 0.39 × 0.26 counterweight.
      // Keep the name plate above tyre sweep and clear of the guide face.
      parts.push([-.17,s*.1936,.302,.204,.002,.066,graphite],
        [-.17,s*.194,.267,.211,.002,.006,amber],
        [-.331,s*.13,.259,.021,.052,.018,graphite],
        [-.347,s*.119,.352,.004,.071,.025,graphite],
        [-.3493,s*.119,.352,.001,.052,.007,0xf88749],
        [.286,s*.185,.5,.003,.014,.42,alloy],
        [.286,s*.185,1.90,.003,.014,2.37,alloy],
        [.307,s*.185,3.234,.045,.045,.033,amber]);
      label(g,name,-.17,s*.1949,.302,.199,s>0?Math.PI:0);
      for(const x of [-.34,.34])shade(g,x,s*.22,.26,.2,.7);
    }
    parts.push([-.192,0,.464,.153,.203,.01,graphite],
      [-.192,0,.469,.145,.195,.001,alloy],
      [-.192,0,.470,.139,.189,.001,graphite],
      [-.343,0,.282,.012,.33,.019,graphite]);
    for(let i=0;i<7;i++) parts.push([-.236+i*.0146,0,.471,.005,.139,.001,alloy]);
    batch(g,parts);
  }
  function feeder(truck){
    const g=attach(truck,"PT1 / service panels");
    const name=plaque("PT1","TRANSFER CARRIER"), parts=[];
    shade(g,-.40,0,1.64,1.55,.52);shade(g,-.46,0,1.07,1.07,.64);
    shade(g,.31,0,1.88,1.59,.52);
    for(const s of [-1,1]) {
      parts.push([-.324,s*.465,.217,.306,.009,.087,graphite],
        [-.324,s*.468,.167,.31,.004,.01,amber],
        [-.432,s*.451,.556,.315,.009,.009,alloy]);
      label(g,name,-.324,s*.4699,.217,.295,s>0?Math.PI:0);
      shade(g,-.61,s*.42,.31,.32,.74);shade(g,.572,s*.238,.24,.19,.75);
    }
    batch(g,parts);
  }
  // Wall-trunking is confined to the blank east liner behind the last bay.
  function services() {
    const [,east,,north]=cartonRoom, x=east-room.shell.wall_thickness_m/2, y=north-3.87;
    const pieces=[
      [x-.035,y,2.31,.04,1.96,.51,graphite],
      [x-.012,y,.092,.018,6.84,.18,graphite],
      [x-.014,y,.24,.021,6.84,.025,amber],
    ];
    label(fixtures,plaque("F","SHIPPING"),x-.056,y,2.31,1.93,-Math.PI/2);
    for(const v of [-1,1]){
      const rib=y+v*1.7;
      pieces.push([x-.04,rib,1.83,.074,.12,3.65,graphite],
        [x-.075,rib,1.83,.018,.18,3.65,0x456066],
        [x-.048,rib,.41,.084,.195,.82,amber]);
      for(let i=0;i<3;i++)pieces.push([x-.092,rib,.176+i*.219,.006,.186,.082,graphite]);
    }
    for(let i=0;i<3;i++)pieces.push([x-.018,y,2.87+i*.069,.021,6.8,.026,alloy]);
    for(let i=0;i<7;i++)pieces.push([x-.032,y-3+i,2.94,.017,.045,.253,graphite]);
    batch(fixtures,pieces);
  }
  services();
  // The court has reflective asphalt. Let the moving machinery cast into
  // the same key shadow as the static gantry. A transparent receiver spans
  // the registered bounds, above the asphalt and below the painted lines.
  const west=finishWestCourt(T,world,site);
  if(west)fixtures.add(west);
  const [x0,x1,y0,y1]=site.court_bounds_xy_m;
  const receiver=new T.Mesh(plane,new T.ShadowMaterial({opacity:.35,depthWrite:false}));
  receiver.position.set((x0+x1)/2,(y0+y1)/2,.001);
  receiver.scale.set(x1-x0,y1-y0,1);
  receiver.renderOrder=3;receiver.receiveShadow=true;receiver.raycast=()=>{};
  fixtures.add(receiver);
  const rim=new T.DirectionalLight(0xbee0ff,1.72);
  rim.position.set(4,8,4);fixtures.add(rim);
  const fill=new T.DirectionalLight(0xffe5be,.24);
  fill.position.set(-6,-2,3.7);fixtures.add(fill);
  let hasReach=false,hasFeeder=false;
  fixtures.visible=false;
  return (active,inside,pose,item)=>{
    if (active) {
      if (!hasReach) {
        const root=world.getObjectByName("F-RT / simulated reach truck");
        if (root) { reach(root); hasReach=true; }
      }
      if (!hasFeeder) {
        const root=world.getObjectByName("PT1 / ground feeder");
        if(root) {feeder(root);hasFeeder=true;}
      }
      receiver.visible=!inside;
      rim.intensity=inside?1.72:.72;
      if(sky){
        ambient=sky.intensity;
        if(inside)sky.intensity=.41;
      }
      ticket(pose,item);
      cargoShade.visible=Boolean(pose?.cart.picked);
      if (cargoShade.visible) {
        const [x,y,z]=pose.cart.cargo_center_xyz_m;
        cargoShade.position.set(x,y,.002);
        cargoShade.scale.setScalar(1.62+.5*z);
        cargoShade.material.opacity=.59/(1+z*z*1.4);
      }
    }
    if(!active && sky && ambient!==undefined)sky.intensity=ambient;
    fixtures.visible=active;
    for(const g of fittings)g.visible=active;
  };
};

// Dress only existing north-facing Outbound E panels. A single mesh shares
// one texture across panels. No new obstacles, pick targets or world bounds.
function finishWestCourt(T,world,site) {
  const bank=site.banks.find(o=>o.id==="outbound");
  const hall=world.getObjectByName("Outbound E · layout study");
  if(!bank||!hall)return;
  const [west,east,,north]=bank.bounds_xy_m;
  const panels=[],pose=new T.Matrix4(),aabb=new T.Box3();
  hall.updateWorldMatrix(true,true);
  hall.traverse(o=>{
    if(!o.isInstancedMesh)return;
    const g=o.geometry;
    if(!g.boundingBox)g.computeBoundingBox();
    for(let i=0;i<o.count;i++){
      o.getMatrixAt(i,pose);pose.premultiply(o.matrixWorld);
      aabb.copy(g.boundingBox).applyMatrix4(pose);
      const {min:a,max:b}=aabb;
      if(Math.abs(b.y-north)<.0001&&b.x-a.x>2&&b.x<east&&a.x>west&&a.z<.01&&b.z>2&&b.y-a.y<.11)
        panels.push(aabb.clone());
    }
  });
  panels.sort((a,b)=>a.min.x-b.min.x);
  if(panels.length<2)return;
  const sheet=document.createElement("canvas");
  // The second panel faces West receiving. Leave the first third clear
  // of lettering because the existing rail column stands in front of it.
  sheet.width=2048;sheet.height=832;
  const g=sheet.getContext("2d");
  for(let i=0;i<2;i++){
    g.save();g.translate(i*1024,0);
    const paint=g.createLinearGradient(0,0,0,832);
    for(const [u,c] of [[0,"#545e61"],[.08,"#a2adae"],[.4,"#b7bdbb"],[.69,"#9ca6a4"],[1,"#606d6c"]])
      paint.addColorStop(u,c);
    g.fillStyle=paint;g.fillRect(0,0,1024,832);
    g.fillStyle="#224146";g.fillRect(0,526,1024,303);
    g.fillStyle="#d4913c";g.fillRect(0,525,1024,11);
    for(let u=0;u<1024;u+=64) {
      const rib=g.createLinearGradient(u,0,u+18,0);
      for(const [x,c] of [[0,"#0a171a6b"],[.2,"#12212270"],[.35,"#25393933"],[.72,"#efffff66"],[1,"#fff0"]])
        rib.addColorStop(x,c);
      g.fillStyle=rib;g.fillRect(u,0,18,832);
      g.fillStyle="#1a252698";
      for(const z of [58,495,727])g.fillRect(u+13,z,6,6);
    }
    g.fillStyle="#0b181d99";g.fillRect(0,0,1024,12);g.fillRect(0,765,1024,67);
    g.fillRect(0,0,7,832);g.fillRect(1017,0,7,832);
    g.fillStyle="#84938c";g.fillRect(0,767,1024,8);
    if(i===0) {
      g.translate(265,29);g.scale(.75,.84);
      g.fillStyle="#0f1a1d69";g.fillRect(90,198,860,242);
      g.fillStyle="#112a32";g.fillRect(87,189,860,242);
      g.fillStyle="#eab259";g.fillRect(98,200,211,220);
      g.fillStyle="#152931";g.font="bold 178px Arial";g.fillText("E",146,374);
      g.fillStyle="#e7eeea";g.font="bold 48px Arial";g.fillText("OUTBOUND",359,272);
      g.font="bold 68px Arial";g.fillText("West receiving",353,368,555);
      g.fillStyle="#acb4b4";
      for(const x of [117,928])for(const y of [226,391]){g.beginPath();g.arc(x,y,5,0,7);g.fill();}
    }
    g.restore();
  }
  const positions=[],uv=[];
  panels.forEach(({min:a,max:b},i)=>{
    const y=b.y+.0009;
    for(const [u,v] of [[0,0],[1,0],[0,1],[1,0],[1,1],[0,1]]) {
      positions.push(u?a.x:b.x,y,v?b.z:a.z);
      uv.push(((i===1?0:1024)+1+u*1022)/2048,v);
    }
  });
  const map=new T.CanvasTexture(sheet);
  map.colorSpace=T.SRGBColorSpace;map.anisotropy=4;
  const geo=new T.BufferGeometry();
  geo.setAttribute("position",new T.Float32BufferAttribute(positions,3));
  geo.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
  geo.computeVertexNormals();
  const skin=new T.MeshStandardMaterial({map,metalness:.22,roughness:.64,
    polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-1});
  const liner=new T.Mesh(geo,skin);
  liner.name="Outbound E / court cladding";
  liner.receiveShadow=true;liner.raycast=()=>{};
  return liner;
}
