/* Square factory cutaway. Historical machinery keeps its original metre-scale geometry. */
function squarePortalCut(T, bank, doors, fill) {
  // Clip only triangles crossing an actual aperture. A window or long panel
  // spanning a portal keeps the geometry on both sides, including its UVs.
  const bounds=new T.Box3(),combined=new T.Matrix4(),local=new T.Matrix4();
  const position=new T.Vector3(),normal=new T.Vector3(),normalMatrix=new T.Matrix3();
  const added=new Map();let cutParts=0;
  function split(poly, axis, at, sign) {
    const inside=[],outside=[];
    for(let i=0;i<poly.length;i++){
      const p=poly[i],q=poly[(i+1)%poly.length],a=(p[axis]-at)*sign,b=(q[axis]-at)*sign;
      (a>=0?inside:outside).push(p);
      if((a>0&&b<0)||(a<0&&b>0)){
        const t=a/(a-b),cross=p.map((v,k)=>v+(q[k]-v)*t);
        inside.push(cross);outside.push(cross);
      }
    }
    return [inside,outside];
  }
  function cut(poly,box){
    const result=[];let remaining=poly;
    for(let i=0;i<3;i++)for(const [edge,sign] of [[box.min.getComponent(i),1],[box.max.getComponent(i),-1]]){
      if(remaining.length<3)return result;
      const [inside,outside]=split(remaining,i,edge,sign);
      if(outside.length>=3)result.push(outside);remaining=inside;
    }
    return result;
  }
  function remit(material,poly) {
    if(!added.has(material))added.set(material,{p:[],n:[],uv:[]});
    const batch=added.get(material);
    for(let i=1;i+1<poly.length;i++)for(const q of [poly[0],poly[i],poly[i+1]]){
      batch.p.push(q[0],q[1],q[2]);normal.set(q[3],q[4],q[5]).normalize();
      batch.n.push(normal.x,normal.y,normal.z);batch.uv.push(q[6],q[7]);
    }
  }
  function writeClipped(mesh,matrix,overlaps){
    const g=mesh.geometry,ps=g.getAttribute("position"),ns=g.getAttribute("normal"),uv=g.getAttribute("uv"),ix=g.index;
    normalMatrix.getNormalMatrix(matrix);
    const groups=Array.isArray(mesh.material)?g.groups:[{start:0,count:ix?ix.count:ps.count,materialIndex:0}];
    const transformed=new Map();
    function read(i){
      if(!transformed.has(i)){
        position.fromBufferAttribute(ps,i).applyMatrix4(matrix);
        if(ns)normal.fromBufferAttribute(ns,i).applyNormalMatrix(normalMatrix);else normal.set(0,0,1);
        transformed.set(i,[...position.toArray(),...normal.toArray(),uv?uv.getX(i):0,uv?uv.getY(i):0]);
      }
      return transformed.get(i);
    }
    for(const group of groups){
      const m=Array.isArray(mesh.material)?mesh.material[group.materialIndex]:mesh.material;
      for(let k=group.start;k+2<group.start+group.count;k+=3){
        let polygons=[[0,1,2].map(j=>read(ix?ix.getX(k+j):k+j))];
        for(const aperture of overlaps)polygons=polygons.flatMap(poly=>cut(poly,aperture));
        for(const poly of polygons)remit(m,poly);
      }
    }
  }
  bank.updateWorldMatrix(true,true);
  const meshes=[];bank.traverse(o=>{if(o.isMesh)meshes.push(o);});
  for(const mesh of meshes){
    const g=mesh.geometry;if(!g.boundingBox)g.computeBoundingBox();
    const count=mesh.isInstancedMesh?mesh.count:1;
    let kept=0;
    for(let i=0;i<count;i++){
      if(mesh.isInstancedMesh)mesh.getMatrixAt(i,local);else local.identity();
      combined.multiplyMatrices(mesh.matrixWorld,local);
      bounds.copy(g.boundingBox).applyMatrix4(combined);
      const overlaps=doors.filter(a=>a.intersectsBox(bounds));
      if(overlaps.length){
        writeClipped(mesh,combined,overlaps);cutParts++;
      }else{
        if(mesh.isInstancedMesh&&kept!==i)mesh.setMatrixAt(kept,local);
        kept++;
      }
    }
    if(mesh.isInstancedMesh&&kept!==count){
      mesh.count=kept;mesh.instanceMatrix.needsUpdate=true;mesh.computeBoundingBox();mesh.computeBoundingSphere();
    }else if(!mesh.isInstancedMesh&&!kept)mesh.visible=false;
  }
  for(const [material,source] of added){
    if(!source.p.length)continue;
    const g=new T.BufferGeometry();
    g.setAttribute("position",new T.Float32BufferAttribute(source.p,3));
    g.setAttribute("normal",new T.Float32BufferAttribute(source.n,3));
    g.setAttribute("uv",new T.Float32BufferAttribute(source.uv,2));
    const m=new T.Mesh(g,material);m.name="Reveals · "+(material.name||"finish");
    m.castShadow=m.receiveShadow=true;fill.add(m);
  }
  return cutParts;
}

function squareCourtGeometry(site){
  const nodes=Object.fromEntries(site.nodes.map(n=>[n.id,n.xy_m]));
  const bank=site.banks.find(b=>b.id==="receiving");
  const labels={north_a:["RECEIVING A","SHELF INTAKE"],north_b:["INFEED B","ASSEMBLY SUPPLY"],
    north_c:["SERVICE C","SCOUT CELL"],north_d:["PACKING D","PARTS HANDOFF"],
    south_e_court:["OUTBOUND E","DISPATCH ACCESS"]};
  const portals=site.portals.filter(p=>!["shipping_gate","packing_portal"].includes(p.id)).map(p=>{
    const bank=p.id.startsWith("north_")?"north":"south";
    const sign=p.axis==="y"?(bank==="north"?-1:1):(p.id.endsWith("_w")?-1:1);
    return {id:p.id,bank,center:p.xy_m,width:p.width_m,clear:p.height_m,
      normal:p.axis==="y"?[0,sign]:[sign,0],title:labels[p.id]?.[0],caption:labels[p.id]?.[1]};
  });
  return {bounds:site.bounds_xy_m,court:site.court_bounds_xy_m.slice(2),shift:bank.translation_xy_m,
    portals,anchors:Object.fromEntries(site.departments.map(d=>[d.id,d.anchor_xy_m])),
    spines:[nodes.lo_west[0],nodes.lo_east[0]],loopY:[nodes.lo_west[1],nodes.hi_west[1]]};
}

// Flush epoxy coats, wayfinding and service lighting all share the surveyed
// metre frame. Painted marks never add a lip to a driving surface.
function squareShopFinish(T,site,fleet,court,part,stripe,materials) {
  const panel=new T.PlaneGeometry(1,1), up=new T.Vector3(0,0,1);
  const textureLoader=new T.TextureLoader(),surfaceMap=id=>{
    const raw=document.getElementById(id).textContent;
    const tex=textureLoader.load("data:image/jpeg;base64,"+raw);tex.colorSpace=T.NoColorSpace;tex.anisotropy=8;
    return tex;
  };
  const sealedNormal=surfaceMap("grain"),sealedGloss=surfaceMap("concrete");
  function paint(width,height,draw) {
    const cv=document.createElement("canvas");cv.width=width;cv.height=height;
    const ctx=cv.getContext("2d");draw(ctx,width,height);
    const tex=new T.CanvasTexture(cv);tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=8;return tex;
  }
  function applied(name,map,x,y,z,w,h,normal,roughness=.78){
    const m=new T.MeshStandardMaterial({name:"Factory finish / "+name,map,color:0xffffff,roughness,metalness:.04});
    if(name.endsWith("sealed workbay")){
      m.normalMap=sealedNormal;m.normalScale.set(.29,.29);
      m.roughnessMap=sealedGloss;m.roughness=1;
    }
    const plate=new T.Mesh(panel,m);plate.name=name;plate.scale.set(w,h,1);plate.position.set(x,y,z);
    if(normal){const n=new T.Vector3(...normal);plate.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(up.clone().cross(n),up,n));}
    plate.receiveShadow=true;court.add(plate);return plate;
  }
  function coating(seed,tint){
    return paint(512,512,(ctx,w,h)=>{
      const data=ctx.createImageData(w,h);let rnd=seed;
      const random=()=>((rnd=(Math.imul(rnd,1664525)+1013904223)>>>0)/4294967296);
      for(let y=0;y<h;y++)for(let x=0;x<w;x++){
        const wave=Math.cos((x+17)*.032)*Math.sin(y*.019)+.5*Math.cos((x-y)*.043);
        const v=(random()-.5)*9+wave*3,k=4*(y*w+x);
        for(let c=0;c<3;c++)data.data[k+c]=tint[c]+v;
        data.data[k+3]=255;
      }
      ctx.putImageData(data,0,0);
      for(let i=0;i<80;i++){
        ctx.beginPath();const x=random()*w,y=random()*h;ctx.moveTo(x,y);
        ctx.lineTo(x+random()*16+2,y+(random()-.65)*3);ctx.strokeStyle="rgba(37,44,42,.11)";ctx.lineWidth=random()+.3;ctx.stroke();
      }
    });
  }
  function indexArt(code,name,number,base,ink,caption){
    return paint(768,256,(c,w,h)=>{
      c.fillStyle=base;c.fillRect(0,0,w,h);c.fillStyle=ink;c.fillRect(0,0,20,h);
      c.font="900 181px Arial";c.fillText(code,40,204);c.fillRect(206,31,3,192);
      c.font="bold 23px Arial";c.fillText(caption+"  /  "+number,235,72);
      c.font="bold 43px Arial";c.fillText(name,232,137,500);
      c.fillRect(235,172,454,2);for(let i=0;i<11;i++)c.fillRect(237+i*12,193,3,i%5===0?19:9);
    });
  }
  const area=[
    ["A","01","PARTS STORAGE","#2b5758","#f0dab3",33.8,15.39, [0,-1,0],34.4,19.5],
    ["B","02","LINE INFEED","#2b5758","#f0dab3",39.17,15.39,[0,-1,0],41.05,21.2],
    ["C","03","SERVICE CELL","#3d4d50","#efa458",25.81,15.39,[0,-1,0],27.45,17.37],
    ["D","04","PALLET HANDOFF","#205861","#f6cd73",47.24,15.38,[0,-1,0],47.03,18.71],
    ["E","05","OUTBOUND","#33545b","#d9e1ce",39.05,9.59,[0,1,0],32.6,1.89],
    ["F","06","SHIPPING","#31515c","#f2cc81",51.9,-5.43,[0,1,0],47.8,-.13]
  ];
  for(const [code,num,name,base,ink,x,y,n,fx,fy] of area){
    const art=indexArt(code,name,num,base,ink,"DEPARTMENT");
    // Registration plaques face the transfer court. The matching floor
    // panel remains readable through the roof cutaway in the opposite bank.
    applied(code+" facade",art,x,y,1.79,2.05,.683,n,.49);
    applied(code+" floor stencil",art,fx,fy,.009,2.42,.807,null,.83);
    for(const d of [-.79,.79]){
      part("steel",x+d,y-n[1]*.073,1.80,.056,.155,.48);
    }
  }
  const padCoats=[coating(43,[102,124,119]),coating(91,[96,123,128])];
  const plans=[
    ["forklift_d",4.26,2.42,0],["scout_c",2.19,1.79,1],
    ["carrier_e",2.65,1.93,1],["lift_e",2.88,2.08,0],["sorter_b",2.80,1.42,0]
  ];
  for(const [id,span,depth,palette] of plans){
    const item=fleet.inventory.equipment.find(e=>e.id===id),[x,y]=item.xy_m;
    applied(id+" sealed workbay",padCoats[palette],x,y,.00054,span,depth,null,.64);
    const lo=x-span/2,hi=x+span/2,bottom=y-depth/2,top=y+depth/2;
    for(const edge of [bottom,top])stripe(lo,edge,hi,edge,.033,"line",.0040);
    for(const edge of [lo,hi])stripe(edge,bottom,edge,top,.033,"line",.0040);
    for(let i=0;i<5;i++)stripe(lo+.12+i*.14,bottom+.03,lo+.25+i*.14,bottom+.17,.042,"paint",.0057);
    // Contrasting wear strips mark only the dock's two forward corners.
    for(const edge of [bottom,top])stripe(hi-.40,edge,hi,edge,.070,"paint",.0063);
  }
  // Stencilled seams are shallow flat ink. The original collider is the
  // unchanged archived slab and all four driving aisles stay unobstructed.
  for(const bank of site.banks){
    const [lo,hi,b,t]=bank.bounds_xy_m;
    for(let x=lo+3.12;x<hi-.2;x+=3.48)stripe(x,b+.15,x,t-.15,.008,"joint",.0025);
    for(let y=b+2.92;y<t-.2;y+=3.21)stripe(lo+.15,y,hi-.15,y,.008,"joint",.0025);
  }
  // Laminated route boards and red overhead fire mains follow solid wall
  // lines. Branches and clamps sit well above the 2.70 m transit clearance.
  const ring=new T.CylinderGeometry(.5,.5,1,16),east=new T.Quaternion().setFromAxisAngle(up,-Math.PI/2);
  for(const [y,sign] of [[15.61,1],[9.27,-1]]){
    const start=24.84,end=54.22,span=end-start,dy=sign*.20;
    part("pipe",(start+end)/2,y+dy,3.09,.085,span,.085,ring,east);
    part("steel",(start+end)/2,y+2*dy,3.31,span,.115,.055);
    for(let x=start+.34;x<end-.15;x+=1.37){
      part("galv",x,y+dy,3.09,.097,.035,.097,ring,east);
      part("steel",x,y+1.35*dy,3.18,.046,.395,.048);
    }
    for(let x=start+1.92;x<end-.8;x+=4.45){
      part("steel",x,y+dy,2.97,.91,.160,.066);
      part("lamp",x,y+dy,2.931,.85,.133,.015);
    }
  }
  // Wall-mounted cell identification and receiver tooling are visible from
  // the floor cameras, without placing props in the dock or its approach.
  applied("Packing transfer face",indexArt("D","PALLET HANDOFF","04","#225b62","#ecd197","PACKING"),
          43.98,20.45,1.92,2.45,.817,[1,0,0],.54);
  // Saw cuts and a service line run beside the central eastbound lane.
  const [lo,hi]=site.bounds_xy_m;
  for(const pos of [10.02,14.65]){
    for(let x=lo+1.4;x<hi-1.5;x+=2.9){
      if(site.portals.some(p=>Math.abs(p.xy_m[0]-x)<p.width_m*.65))continue;
      stripe(x,pos,x+1.53,pos,.088,"line",.0075);
      stripe(x,pos+.13,x+.55,pos+.13,.037,"paint",.0075);
    }
  }
  const header=indexArt("D","PALLET HANDOFF","04","#193f49","#edc881","PACKING");
  applied("Portal rear registration",header,49.5,15.70,2.83,1.14,.380,[0,1,0],.57);
}

// Small removable identification and cable hardware is attached to the same
// rigid link as the casting. The measured wheels, links and payload stay put.
function squareMachineFinish(T,unit,kind,finishes){
  if(kind!=="scout"&&kind!=="forklift")return;
  const hex=new T.CylinderGeometry(1,1,1,6),sleeve=new T.CylinderGeometry(1,1,1,24);
  const flat=new T.BoxGeometry(1,1,1),z=new T.Vector3(0,0,1);
  const coats=new Map();
  unit.traverse(o=>{
    if(!o.isMesh||Array.isArray(o.material))return;
    const m=o.material,bare=m.name.split("/").pop();
    if(!["MixedForkSaffron","MixedForkIron","GripFinish032","GripFinish001","GripFinish028","GripFinish025"].includes(bare))return;
    if(!coats.has(m)){
      const v=new T.MeshPhysicalMaterial();T.MeshStandardMaterial.prototype.copy.call(v,m);
      v.clearcoat=bare==="MixedForkSaffron"?.46:.29;v.clearcoatRoughness=.23;
      v.userData.paintedCast=true;coats.set(m,v);
    }o.material=coats.get(m);
  });
  function fitted(owner,name,shape,mat,xyz,scale,normal){
    const piece=new T.Mesh(shape,mat);piece.name=name;piece.position.fromArray(xyz);piece.scale.fromArray(scale);
    if(normal)piece.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),new T.Vector3(...normal));
    piece.castShadow=piece.receiveShadow=true;owner.add(piece);return piece;
  }
  function label(owner,title,detail,xyz,width,height,normal) {
    const cv=document.createElement("canvas");cv.width=768;cv.height=256;const g=cv.getContext("2d");
    g.fillStyle="#273638";g.fillRect(0,0,768,256);g.fillStyle="#e5a34a";g.fillRect(0,0,21,256);
    g.font="bold 75px Arial";g.fillStyle="#eeeee5";g.fillText(title,43,96,648);
    g.font="bold 33px Arial";g.fillText(detail,46,162,626);g.fillStyle="#c0c8c0";g.fillRect(46,182,664,3);
    for(let i=0;i<34;i++)g.fillRect(48+i*8,201,i%3===0?4:2,21);
    const t=new T.CanvasTexture(cv);t.colorSpace=T.SRGBColorSpace;t.anisotropy=8;
    const badge=new T.Mesh(new T.PlaneGeometry(width,height),new T.MeshStandardMaterial({name:"Engraved "+title,map:t,roughness:.46,metalness:.31}));
    const n=new T.Vector3(...normal),u=z.clone().cross(n);badge.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(u,z,n));
    badge.position.fromArray(xyz);badge.receiveShadow=true;owner.add(badge);
    for(const dx of [-1,1])for(const dz of [-1,1]){
      const at=badge.position.clone().addScaledVector(u,dx*(width*.5-.0034)).addScaledVector(z,dz*(height*.5-.0034)).addScaledVector(n,.0005);
      fitted(owner,"Captive screw",hex,finishes.galv,at.toArray(),[.0015,.0012,.0015],normal);
    }
  }
  if(kind==="scout"){
    const body=unit.getObjectByName("balance_scout/body");
    // The rear access face is on the original GripFinish025 enclosure.
    const plate=fitted(body,"Removable service plaque",flat,finishes.seal,[-.1905,0,.261],[.006,.210,.087]);
    label(body,"SCOUT","ARM SERVICE",[-.1938,0,.260],plate.scale.y-.012,plate.scale.z-.012,[-1,0,0]);
    for(const s of [-1,1]){
      const suffix=s===1?"l":"r",colour=finishes.galv,n=[0,s,0];
      for(const [link,outer,diam] of [["upper_",.0446,.0237],["lower_",.0367,.022]]){
        const owner=unit.getObjectByName("balance_scout/"+link+suffix);
        for(let i=0;i<6;i++){
          const angle=2*Math.PI*i/6,x=diam*Math.cos(angle),h=diam*Math.sin(angle);
          fitted(owner,"Pivot flange bolt",hex,colour,[x,s*outer,h],[.00245,.0027,.00245],n);
        }
      }
      const arm=unit.getObjectByName("balance_scout/upper_"+suffix);
      const wire=[[.007,s*.028,.024],[-.009,s*.031,.070],[-.023,s*.031,.122],[-.044,s*.030,.164],[-.058,s*.027,.195]]
          .map(a=>new T.Vector3(...a));
      const loom=new T.Mesh(new T.TubeGeometry(new T.CatmullRomCurve3(wire),24,.0036,8,false),finishes.seal);
      loom.name="Arm wiring sleeve";arm.add(loom);
      for(const i of [1,2,3]){
        const p=wire[i];fitted(arm,"Sleeve retaining clip",flat,finishes.galv,[p.x,s*.032,p.z],[.013,.010,.007]);
      }
    }
  }else{
    const mast=unit.getObjectByName("rover/mast_assembly");
    squarePalletSurfaces(T,unit.getObjectByName("pallet/load"),finishes);
    // A seam-held access cover sits on the rear counterweight, inside the
    // envelope of the existing casting. No additional axis is introduced.
    fitted(mast,"Counterweight access gasket",flat,finishes.seal,[-.205,0,.451],[.151,.151,.005]);
    fitted(mast,"Counterweight access door",flat,finishes.steel,[-.205,0,.454],[.145,.145,.004]);
    for(const dx of [-.062,.062])for(const dy of [-.062,.062])
      fitted(mast,"Quarter turn access fastener",hex,finishes.galv,[-.205+dx,dy,.458],[.0053,.0022,.0053],[0,0,1]);
    for(let i=0;i<10;i++)
      fitted(mast,"Pressed cooling slot",flat,finishes.seal,[-.240+i*.008,0,.4575],[.0037,.086,.0014]);
    for(const s of [-1,1]){
      // Short restrained loops follow the fixed inner mast posts.
      const p=[[.280,s*.164,.413],[.273,s*.164,.671],[.276,s*.165,.807],[.294,s*.165,.820],
               [.312,s*.166,.803],[.314,s*.166,.600],[.315,s*.166,.452]].map(a=>new T.Vector3(...a));
      const loom=new T.Mesh(new T.TubeGeometry(new T.CatmullRomCurve3(p),36,.0038,8,false),finishes.seal);
      loom.name="Mast cable loom";loom.castShadow=true;mast.add(loom);
      for(const h of [.465,.625]){
        fitted(mast,"Split loom guide",sleeve,finishes.galv,[.314,s*.166,h],[.0052,.008,.0052],[0,0,1]);
      }
      const side=[0,s,0],chainX=.288,chainY=s*.194;
      for(let i=0;i<31;i++){
        const height=.432+i*.0134;
        fitted(mast,"Mast roller link",flat,i%2?finishes.steel:finishes.seal,[chainX,chainY,height],[.014,.0044,.020]);
        fitted(mast,"Mast roller rivet",sleeve,finishes.galv,[chainX,chainY+s*.0029,height],[.0031,.0021,.0031],side);
      }
      const cv=document.createElement("canvas");cv.width=128;cv.height=1024;const c=cv.getContext("2d");
      c.fillStyle="#c6c6b9";c.fillRect(0,0,128,1024);c.fillStyle="#293332";c.font="bold 36px Arial";
      for(let k=0;k<=40;k++){
        const yy=1001-k*24;c.fillRect(3,yy,k%5===0?61:28,k%5===0?5:2);
        if(k%5===0)c.fillText(String(k*10),64,yy+2,59);
      }
      const t=new T.CanvasTexture(cv);t.colorSpace=T.SRGBColorSpace;t.anisotropy=12;
      const ruler=new T.Mesh(new T.PlaneGeometry(.019,.419),new T.MeshStandardMaterial({name:"Carriage reference scale",map:t,roughness:.47,metalness:.38}));
      const n=new T.Vector3(...side);ruler.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(z.clone().cross(n),z,n));
      ruler.position.set(.305,s*.201,.647);ruler.receiveShadow=true;mast.add(ruler);
    }
  }
}

// Source geometry contains the pallet boards and the strapped case in one
// atlas. Assign the two real surfaces in the pallet's own measured frame.
function squarePalletSurfaces(T,load,finishes){
  const original=load.children.find(o=>o.material?.name.endsWith("/Studio_m109"));
  if(!original)return;
  const cv=document.createElement("canvas");cv.width=cv.height=768;
  const c=cv.getContext("2d"),pixels=c.createImageData(768,768);let seed=10383;
  const next=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
  for(let y=0;y<768;y++)for(let x=0;x<768;x++){
    const v=(next()-.5)*17+3*Math.sin(x*.032)*Math.cos(y*.019)+1.8*Math.sin(y*.37+.2*Math.sin(x*.02));
    const k=4*(768*y+x);pixels.data[k]=158+v;pixels.data[k+1]=118+v*.9;pixels.data[k+2]=73+v*.75;pixels.data[k+3]=255;
  }
  c.putImageData(pixels,0,0);
  for(let i=0;i<8700;i++){
    const x=next()*768,y=next()*768;c.strokeStyle=next()>.44?"rgba(75,47,27,.19)":"rgba(240,220,170,.26)";
    c.lineWidth=.3+next()*.8;c.beginPath();c.moveTo(x,y);c.lineTo(x+next()*4.8-1,y+next()*1.7-.6);c.stroke();
  }
  const paperMap=new T.CanvasTexture(cv);paperMap.colorSpace=T.SRGBColorSpace;
  const plywood=document.getElementById("squarePlywood")?.textContent;
  const wood=plywood?new T.TextureLoader().load("data:image/jpeg;base64,"+plywood):original.material.map;
  for(const t of [paperMap,wood]){t.colorSpace=T.SRGBColorSpace;t.wrapS=t.wrapT=T.RepeatWrapping;t.anisotropy=12;}
  const lumber=new T.MeshStandardMaterial({name:"Kiln dried pallet boards",map:wood,roughness:.79,metalness:0});
  const casePaper=new T.MeshStandardMaterial({name:"Uncoated fibreboard",map:paperMap,roughness:.94,metalness:0});
  lumber.userData.workshopSurface="timber";casePaper.userData.workshopSurface="fibre";
  const g=original.geometry.toNonIndexed(),p=g.attributes.position,n=g.attributes.normal,oldUV=g.attributes.uv,
    tex=new Float32Array(p.count*2),ids=[[],[],[]];
  for(let i=0;i<p.count;i+=3){
    const cargo=Math.max(p.getZ(i),p.getZ(i+1),p.getZ(i+2))>.103;
    // Shaded bottom faces keep the exact donor atlas and its original UVs.
    const underside=!cargo&&n.getZ(i)<-.94&&n.getZ(i+1)<-.94&&n.getZ(i+2)<-.94;
    for(let j=i;j<i+3;j++){
      ids[underside?2:+cargo].push(j);
      if(underside){tex[j*2]=oldUV.getX(j);tex[j*2+1]=oldUV.getY(j);continue;}
      const x=p.getX(j),y=p.getY(j),z=p.getZ(j),nx=Math.abs(n.getX(j)),ny=Math.abs(n.getY(j)),nz=Math.abs(n.getZ(j));
      const u=nz>nx&&nz>ny?x:nx>ny?y:x,v=nz>nx&&nz>ny?y:z;
      tex[j*2]=u/(cargo?.235:.71)+.14;tex[j*2+1]=v/(cargo?.235:.71)+.53;
    }
  }
  g.setAttribute("uv",new T.BufferAttribute(tex,2));g.setIndex(ids.flat());
  g.clearGroups();let offset=0;ids.forEach((indices,id)=>{if(indices.length)g.addGroup(offset,indices.length,id);offset+=indices.length;});
  original.geometry=g;original.material=[lumber,casePaper,original.material];
  function piece(name,geometry,material,x,y,z){const m=new T.Mesh(geometry,material);
    m.position.set(x,y,z);m.name=name;m.castShadow=m.receiveShadow=true;load.add(m);return m;}
  const tape=new T.MeshStandardMaterial({name:"Packing paper tape",color:0xb78e54,roughness:.47,metalness:.04});
  piece("Sealed lid centre seam",new T.BoxGeometry(.370,.028,.0005),tape,0,0,.2624);
  const nc=document.createElement("canvas");nc.width=320;nc.height=192;const d=nc.getContext("2d");
  d.fillStyle="#bb8f52";d.fillRect(0,0,320,192);d.fillStyle="#35342d";d.font="bold 54px Arial";d.fillText("30 kg",119,98);
  d.font="bold 19px Arial";d.fillText("PACKING  /  D",119,139);
  for(const xx of [32,70]){d.fillRect(xx,69,13,65);d.beginPath();d.moveTo(xx-10,77);d.lineTo(xx+7,49);d.lineTo(xx+24,77);d.fill();}
  d.fillRect(27,142,72,6);
  const stamp=new T.CanvasTexture(nc);stamp.colorSpace=T.SRGBColorSpace;
  const tag=piece("Handling mark",new T.PlaneGeometry(.083,.048),new T.MeshStandardMaterial({name:"Cargo stencil",map:stamp,roughness:.88}),.1905,0,.177);
  tag.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(new T.Vector3(0,1,0),new T.Vector3(0,0,1),new T.Vector3(1,0,0)));
  const nail=new T.CylinderGeometry(.0023,.0019,.0008,10);
  for(const xx of [-.183,0,.183])for(const yy of [-.211,.211]){
    const m=piece("Countersunk pallet nail",nail,finishes.seal,xx,yy,.1022);m.rotation.x=Math.PI/2;
  }
}

// Fixed optical tooling lives alongside the existing north-bank workstations.
// It occupies a wall strip behind the packing station or lies above the doors.
function squareNorthWorkshop(T,court) {
  const metal=(name,color,r,m=0,light=0)=>new T.MeshStandardMaterial({name:"Workshop / "+name,color,roughness:r,metalness:m,emissive:light});
  const enamel=metal("navy folded steel",0x29474f,.36,.62),alloy=metal("satin zinc",0xadbbc1,.28,.80);
  const dark=metal("black oxide steel",0x283339,.39,.61),lamp=metal("work light",0xf0e8d7,.27,.07,0xffdfaa);
  const amber=metal("ochre polymer",0xe6a241,.52,.12),rubber=metal("blue air hose",0x386878,.56,.06);
  const bench=new T.Group();bench.name="Packing tool board and inspection bench";bench.position.set(43.96,24.89,0);court.add(bench);
  const box=new T.BoxGeometry(1,1,1),pipe=new T.CylinderGeometry(1,1,1,16);
  function object(g,name,geometry,m,x,y,z,s){
    const o=new T.Mesh(geometry,m);o.name=name;o.position.set(x,y,z);if(s)o.scale.fromArray(s);
    o.castShadow=o.receiveShadow=true;g.add(o);return o;
  }
  const block=(g,n,m,x,y,z,l,w,h)=>object(g,n,box,m,x,y,z,[l,w,h]);
  function round(g,n,m,a,b,r,geometry=pipe){
    const v=new T.Vector3(...a),end=new T.Vector3(...b),delta=end.clone().sub(v);
    const o=object(g,n,geometry,m,...v.lerp(end,.5).toArray(),[r,delta.length(),r]);
    o.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),delta.normalize());return o;
  }
  const width=1.47;
  block(bench,"Rear folded panel",enamel,.04,0,1.38,.073,width,1.36);
  block(bench,"Folded work surface",alloy,.18,0,.88,.39,width,.040);
  for(const y of [-.68,.68]){
    block(bench,"Bench end return",dark,.18,y,.85,.39,.028,.061);
    for(const x of [.05,.32]){
      block(bench,"Floor bracket",alloy,x,y,.010,.082,.080,.018);
      block(bench,"Square section leg",enamel,x,y,.43,.04,.04,.84);
    }
  }
  for(let i=0;i<5;i++)block(bench,"Tool rail",alloy,.083,-.001,1.08+i*.16,.012,1.37,.015);
  for(let i=0;i<6;i++){
    const s=.052+i*.005,y=-.57+i*.129,z=1.55-i*.013;
    round(bench,"Combination spanner",alloy,[.11,y,z-.13],[.11,y,z+.052],s*.105);
    const ring=object(bench,"Ring spanner head",new T.TorusGeometry(s*.29,.0055,8,16),alloy,.11,y,z-.135);ring.rotation.y=Math.PI/2;
    for(const sign of [-1,1])round(bench,"Open jaw",alloy,[.11,y,z+.054],[.11,y+sign*s*.27,z+.074],.0054);
    round(bench,"Peg",dark,[.084,y,z-.115],[.121,y,z-.115],.005);
  }
  for(let i=0;i<6;i++){
    const r=.113+i*.006;const coil=object(bench,"Hose reel",new T.TorusGeometry(r,.0067,8,40),rubber,.112+i*.009,.41,1.47);
    coil.rotation.y=Math.PI/2;
  }
  const cord=new T.CatmullRomCurve3([[.157,.54,1.49],[.163,.60,1.28],[.151,.62,1.13],[.124,.58,1.07]]
      .map(p=>new T.Vector3(...p)));
  object(bench,"Air tail",new T.TubeGeometry(cord,18,.0067,8,false),rubber,0,0,0);
  round(bench,"Hose coupling",alloy,[.124,.58,1.05],[.124,.58,1.09],.012);
  block(bench,"Work light shade",enamel,.14,0,2.01,.23,1.49,.065);
  block(bench,"Task diffuser",lamp,.15,0,1.971,.181,1.38,.013);
  const reel=object(bench,"Packing tape dispenser",new T.TorusGeometry(.054,.020,10,30),amber,.22,-.37,.972);
  reel.rotation.y=Math.PI/2;block(bench,"Tape dispenser foot",dark,.24,-.37,.913,.087,.16,.038);
  for(const y of [-.25,.27]){
    block(bench,"Parts bin",enamel,.23,y,.71,.24,.31,.10);
    block(bench,"Bin lip",alloy,.351,y,.749,.012,.31,.033);
  }
  // A shallow steel canopy provides visible kickers over both active cells.
  // Its supports are attached to the side wall and above head clearance.
  for(const [name,x,y,w] of [["Packing",46.45,21.70,3.70],["Scout",27.52,20.45,2.42]]){
    const rack=new T.Group();rack.name=name+" inspection lights";rack.position.set(x,y,0);court.add(rack);
    for(const side of [-1,1]){
      block(rack,"Overhead box beam",enamel,0,side*.36,3.06,w,.057,.080);
      for(const x0 of [-w*.35,0,w*.35]){
        block(rack,"Inspection-light channel",alloy,x0,side*.360,3.006,.61,.099,.040);
        block(rack,"Linear work light",lamp,x0,side*.360,2.982,.56,.072,.014);
      }
    }
    for(const x0 of [-w*.49,w*.49]){
      block(rack,"Header cross tie",enamel,x0,0,3.06,.055,.75,.080);
      round(rack,"Hanger",dark,[x0,0,3.11],[x0,0,4.68],.011);
    }
  }
}

function buildSquareFactory(T,world,site,data){
  const group=name=>{const g=new T.Group();g.name=name;return g;};
  const root=group("Square factory"),north=group("North bank A–D"),south=group("South bank E–F"),court=group("Transfer court");
  root.add(north,south,court);world.add(root);
  const borrowed=group("Editable component store"),binds=buildShippingDoor(T,borrowed,data);
  addParkedShippingVan(T,borrowed,data.site);
  for(const node of [...borrowed.children]){
    const northBank=node.isInstancedMesh||node.name==="Assembly hall interior"||node.name.startsWith("D · packing");
    (northBank?north:south).add(node);
  }
  const frame=data.runs[0].poses.frames.find(f=>f.tick===528);
  if(!frame)throw Error("The square floor needs its registered Shipping F shutter.");
  for(const [model,links] of Object.entries(binds))links.forEach((g,i)=>{
    const p=frame.poses[model][i];g.position.fromArray(p);g.quaternion.fromArray(p,3);
  });
  const matrix=new T.Object3D(),batches=new Map(),box=new T.BoxGeometry(1,1,1),cyl=new T.CylinderGeometry(.5,.5,1,16);
  const materials={},mat=(name,color,roughness,metalness)=>{
    materials[name]=new T.MeshStandardMaterial({name:"Court / "+name,color,roughness,metalness});
  };
  mat("plinth",0x2f4448,.59,.34);mat("asphalt",0x626e70,.94,0);mat("concrete",0xabaaa1,.83,.03);
  mat("curb",0xc1beb1,.73,.05);mat("line",0xe6d4ad,.76,.03);mat("paint",0xd19b50,.60,.15);
  mat("steel",0x486367,.42,.50);mat("galv",0xb7c0bb,.35,.71);mat("seal",0x344449,.77,.05);
  mat("green",0x607d72,.68,.12);mat("mist",0xd0d2c6,.68,.15);
  mat("joint",0x555d5a,.97,.01);mat("pipe",0x98523a,.47,.35);mat("lamp",0xd9dfda,.35,.04);
  materials.lamp.emissive.setRGB(1.8,1.95,1.90);
  const identity=new T.Quaternion(),upright=new T.Quaternion().setFromEuler(new T.Euler(Math.PI/2,0,0));
  function part(key,x,y,z,l,w,h,shape=box,q=identity){
    const code=key+shape.uuid;
    if(!batches.has(code))batches.set(code,{shape,mat:materials[key],poses:[]});
    matrix.position.set(x,y,z);matrix.scale.set(l,w,h);matrix.quaternion.copy(q);matrix.updateMatrix();
    batches.get(code).poses.push(matrix.matrix.clone());
  }
  function stripe(x0,y0,x1,y1,width,finish="line",z=.005){
    const dx=x1-x0,dy=y1-y0;
    part(finish,(x0+x1)/2,(y0+y1)/2,z,Math.hypot(dx,dy),width,.002,box,
         new T.Quaternion().setFromAxisAngle(new T.Vector3(0,0,1),Math.atan2(dy,dx)));
  }
  function stencil(x,y,alpha){
    const dir=[Math.cos(alpha),Math.sin(alpha)],n=[-dir[1],dir[0]];
    const tip=[x+.45*dir[0],y+.45*dir[1]];
    stripe(x-.46*dir[0],y-.46*dir[1],tip[0],tip[1],.072);
    for(const s of [-1,1])stripe(tip[0],tip[1],tip[0]-.26*dir[0]+s*.15*n[0],tip[1]-.26*dir[1]+s*.15*n[1],.067);
  }
  function plate(text,sub,x,y,z,w,h,normal){
    const cv=document.createElement("canvas");cv.width=768;cv.height=224;const c=cv.getContext("2d");
    c.fillStyle="#e5decb";c.fillRect(0,0,768,224);c.fillStyle="#d29b4c";c.fillRect(0,0,22,224);
    c.fillStyle="#244446";c.font="bold 91px Arial";c.fillText(text,44,107);
    c.font="bold 38px Arial";c.fillText(sub,48,179);
    const map=new T.CanvasTexture(cv);map.colorSpace=T.SRGBColorSpace;map.anisotropy=8;
    const material=new T.MeshStandardMaterial({name:"Court / "+text,map,roughness:.49,metalness:.16});
    const mesh=new T.Mesh(new T.PlaneGeometry(w,h),material);
    const v=new T.Vector3(...normal),up=new T.Vector3(0,0,1);
    mesh.quaternion.setFromRotationMatrix(new T.Matrix4().makeBasis(up.clone().cross(v),up,v));
    mesh.position.set(x,y,z);court.add(mesh);
  }
  // Layout fields are registered in metres before constructing new optical objects.
  const layout=squareCourtGeometry(site);
  north.position.set(...layout.shift,0);
  const [x0,x1,y0,y1]=layout.bounds,[cy0,cy1]=layout.court;
  part("plinth",(x0+x1)/2,(y0+y1)/2,-.275,x1-x0,y1-y0,.51);
  part("concrete",(x0+x1)/2,(y0+y1)/2,-.068,x1-x0-.055,y1-y0-.055,.122);
  part("asphalt",(x0+x1)/2,(cy0+cy1)/2,-.040,x1-x0-.090,cy1-cy0,.079);
  const portalCenters=Object.fromEntries(site.portals.map(p=>[p.id,[...p.xy_m,0]])),holes={north:[],south:[]};
  for(const p of layout.portals){
    const [px,py]=p.center,w=p.width,clear=p.clear,alongX=p.normal[1]!==0,half=w/2;
    const d=.64,volume=new T.Box3(new T.Vector3(px-(alongX?half:d),py-(alongX?d:half),.018),
                                    new T.Vector3(px+(alongX?half:d),py+(alongX?d:half),clear));
    holes[p.bank].push(volume);portalCenters[p.id]=[px,py,0];
    for(const side of [-1,1]){
      const bx=px+(alongX?side*(half+.063):0),by=py+(alongX?0:side*(half+.063));
      part("steel",bx,by,clear/2,.105,.105,clear);
      part("galv",bx,by,.015,.17,.17,.030);
      part("paint",bx,by,.43,.109,.109,.53);
    }
    part("steel",px,py,clear+.10,alongX?w+.23:.15,alongX?.15:w+.23,.16);
    const [nx,ny]=p.normal;
    if(p.title)plate(p.title,p.caption,px+nx*.099,py+ny*.099,clear+.12,Math.min(1.10,w*.81),.24,[nx,ny,0]);
    for(const s of [-1,1]){
      const qx=px+(alongX?s*(half+.20):nx*.27),qy=py+(alongX?ny*.27:s*(half+.20));
      part("seal",qx,qy,.016,.16,.16,.030);
      part("paint",qx,qy,.29,.088,.55,.088,cyl,upright);
      part("seal",qx,qy,.41,.092,.057,.092,cyl,upright);
    }
  }
  const reveals=group("Registered doorway reveals");root.add(reveals);
  const clipped={north:squarePortalCut(T,north,holes.north,reveals),south:squarePortalCut(T,south,holes.south,reveals)};
  // Packing was an open-sided annex in the original survey. The square plan
  // gives its court and east arcade real wall returns on both sides of each
  // registered opening. Clerestory strips leave the cells legible overhead.
  function bayWall(axis,fixed,start,end,opening,side){
    const ends=opening?[[start,opening.center[axis==="x"?0:1]-opening.width/2-.085],
                        [opening.center[axis==="x"?0:1]+opening.width/2+.085,end]]:[[start,end]];
    for(const [a,b] of ends){
      if(b-a<.05)continue;
      const bays=Math.ceil((b-a)/2.55),pitch=(b-a)/bays;
      function panel(key,s,inset,z,w,depth,h){
        if(axis==="x")part(key,s,fixed+inset*side,z,w,depth,h);
        else part(key,fixed+inset*side,s,z,depth,w,h);
      }
      panel("plinth",(a+b)/2,0,.12,b-a,.17,.24);
      for(let i=0;i<bays;i++){
        const s=a+(i+.5)*pitch;
        panel("mist",s,0,.64,pitch-.021,.083,.83);
        // The open ribbon runs between plate and eave; a thin opaque frame
        // reads in cutaway views without obstructing the antenna/survey rays.
        panel("steel",s,0,2.78,pitch,.096,.16);
        panel("galv",s,0,1.09,pitch,.083,.066);
        panel("galv",s,0,2.03,pitch,.041,.035);
        for(const j of [-.245,.245])panel("galv",s+j*pitch,0,1.86,.030,.040,1.60);
        for(const j of [-.34,0,.34])panel("galv",s+j*pitch,.049,.68,.016,.012,.71);
        panel("green",s,0,2.67,pitch,.064,.075);
        panel("steel",a+i*pitch+.025,0,1.42,.067,.114,2.82);
      }
      panel("steel",b-.028,0,1.42,.065,.114,2.82);
    }
  }
  const dBank=site.banks.find(b=>b.id==="packing").bounds_xy_m;
  const eBank=site.banks.find(b=>b.id==="outbound").bounds_xy_m;
  const doorById=Object.fromEntries(layout.portals.map(p=>[p.id,p]));
  bayWall("x",dBank[2]+.04,dBank[0],dBank[1],doorById.north_d,1);
  bayWall("y",dBank[1]-.04,dBank[2],dBank[3],doorById.north_e,-1);
  bayWall("x",eBank[2]+.045,eBank[0],eBank[1],null,1);
  for(const y of layout.loopY){
    const d=y===layout.loopY[0]?-1:1;
    for(let x=x0+1.2;x<x1-.90;x+=1.8)stripe(x,y+d*.95,x+.88,y+d*.95,.047);
    for(let x=x0+3;x<x1-2;x+=7.2)stencil(x,y,d<0?0:Math.PI);
  }
  for(const x of layout.spines){
    for(let y=y0+.9;y<y1-.60;y+=1.26)stripe(x-.68,y,x-.68,y+.58,.047,"paint");
    for(const y of [0.5,6.5,18.8,26.4]){
      if(y>y0&&y<y1)stencil(x,y,x<((x0+x1)/2)?Math.PI/2:-Math.PI/2);
    }
  }
  for(const fixture of site.fixtures){
    const [x,y]=fixture.center_xy_m,[w,d,h]=fixture.size_m;
    part("curb",x,y,.026,w,d,.052);
    for(const sx of [-1,1])for(const sy of [-1,1]){
      part("galv",x+sx*(w*.5-.13),y+sy*(d*.5-.058),.065,.09,.08,.026);
      part("steel",x+sx*(w*.5-.13),y+sy*(d*.5-.058),h*.51,.052,.047,h-.115);
    }
    if(fixture.kind==="roller"){
      const count=Math.floor(w/.085);
      for(let k=0;k<count;k++){
        const xx=x+((k+.5)/count-.5)*(w-.035);
        part("galv",xx,y,h-.027,.054,d-.070,.054,cyl);
        part("seal",xx,y+d*.5-.036,h-.027,.037,.020,.037,cyl);
      }
      for(const side of [-1,1])part("green",x,y+side*(d*.5-.016),h-.045,w,.029,.085);
      part("steel",x+w*.30,y,h*.52,.25,d*.65,.21);
    }else{
      part("galv",x,y,h-.027,w,d,.054);
      part("green",x,y,h*.50,w-.20,d-.09,.045);
      for(const sx of [-1,0,1])part("seal",x+sx*.47,y,h+.015,.31,.25,.03);
    }
  }
  // Flush trench gratings at the court edge; open across both service spines.
  for(const y of [cy0+.16,cy1-.16]){
    for(let x=x0+1.6;x<x1-1.6;x+=.72){
      if(layout.portals.some(p=>Math.abs(p.center[1]-y)<.5&&Math.abs(p.center[0]-x)<p.width/2+.5))continue;
      part("seal",x,y,.002,.66,.082,.004);
      for(let k=-3;k<=3;k++)part("galv",x+k*.084,y,.004,.014,.074,.003);
    }
  }
  if(data.squareFleet){squareShopFinish(T,site,data.squareFleet,court,part,stripe,materials);squareNorthWorkshop(T,court);}
  for(const {shape,mat,poses} of batches.values()){
    const mesh=new T.InstancedMesh(shape,mat,poses.length);
    poses.forEach((m,i)=>mesh.setMatrixAt(i,m));mesh.castShadow=mesh.receiveShadow=true;court.add(mesh);
  }
  const equipment={},fleet=data.squareFleet;
  function deckFixture(record){
    const rack=group(record.name),[w,d,h]=record.envelope_m;
    function solid(name,key,x,y,z,a,b,c,geometry=box,q=identity){
      const m=new T.Mesh(geometry,materials[key]);m.name=name;m.position.set(x,y,z);
      m.scale.set(a,b,c);m.quaternion.copy(q);m.castShadow=m.receiveShadow=true;rack.add(m);return m;
    }
    if(record.kind==="roller"){
      const dx=w-.04,dy=d-.04;
      for(const sx of [-1,1])for(const sy of [-1,1]){
        const x=sx*(dx/2-.12),y=sy*(dy/2-.06);
        solid("Anchor shoe","galv",x,y,.015,.105,.1,.03);
        solid("Trestle","steel",x,y,h*.48,.052,.052,h-.08);
      }
      for(const side of [-1,1]){
        solid("Chain casing","green",0,side*(dy/2-.025),h-.063,dx,.045,.115);
        solid("Lower beam","galv",0,side*(dy/2-.065),h*.27,dx-.18,.035,.043);
      }
      const count=Math.floor(dx/.08);
      for(let i=0;i<count;i++){
        const x=(i/(count-1)-.5)*(dx-.10);
        solid("Conveyor roller","galv",x,0,h-.030,.06,dy-.092,.06,cyl);
        solid("Bearing ring","seal",x,dy/2-.04,h-.031,.042,.022,.042,cyl);
      }
      solid("Geared drive","steel",dx*.28,dy*.28,h*.70,.20,.21,.16);
    }else{
      const platform=[1.52,1.06],deckZ=.56,cap=platform[1];
      solid("Lift base","steel",.12,0,.052,1.63,1.19,.10);
      for(const sx of [-1,1])for(const sy of [-1,1]){
        const x=.12+sx*.58,y=sy*.40;
        solid("Guide sleeve","green",x,y,.19,.115,.115,.25);
        solid("Sliding column","galv",x,y,.382,.071,.071,.24);
        solid("Rod collar","seal",x,y,.303,.118,.118,.035);
      }
      solid("Raised deck","galv",.12,0,deckZ-.023,platform[0],cap,.045);
      for(const sy of [-1,1])solid("Toe plate","paint",.12,sy*(cap/2-.025),deckZ-.073,platform[0],.052,.072);
      for(const sx of [-1,1])for(const sy of [-1,1]){
        solid("Deck pin","seal",.12+sx*.66,sy*.46,deckZ+.001,.022,.003,.022,cyl,upright);
      }
      const nose=-w*.45;
      solid("Boarding lip","galv",nose+.21,0,.034,.46,cap,.032,box,new T.Quaternion().setFromAxisAngle(new T.Vector3(0,1,0),-.075));
      solid("Service cabinet","green",.68,d*.407,.24,.259,.176,.43);
    }
    return rack;
  }
  if(fleet)for(const r of fleet.inventory.equipment){
    let item;
    if(r.kind==="carrier"){item=binds.rover[data.runs[0].poses.link_order.rover.indexOf("base")];}
    else if(r.kind==="van"){item=south.getObjectByName("Shipping F · parked van");}
    else{
      const model=fleet.models[r.kind];
      if(!model&&r.kind!=="lift"&&r.kind!=="roller")throw Error("Unknown square equipment type "+r.kind);
      item=model?makeSquareAsset(T,model):deckFixture(r);
      if(model)squareMachineFinish(T,item,r.kind,materials);
      const z=r.kind==="arm"?model.origin[2]:0;
      item.position.set(...r.xy_m,z);item.rotation.z=r.yaw_deg*Math.PI/180;
      item.name=r.name+" · "+r.id;root.add(item);
      if(r.kind==="arm"&&z>.842){
        const top=new T.Mesh(new T.BoxGeometry(.55,.48,z-.84),materials.steel);
        top.position.set(r.xy_m[0],r.xy_m[1],(.84+z)/2);top.castShadow=top.receiveShadow=true;root.add(top);
      }
    }
    if(!item)throw new Error("Missing square inventory geometry for "+r.id);
    item.userData.squareEquipmentId=r.id;item.userData.squareState=r.state;equipment[r.id]=item;
  }
  root.updateWorldMatrix(true,true);
  root.userData.square={bounds:layout.bounds,registration:layout.shift,portals:portalCenters,clipped};
  return {root,north,south,court,binds,equipment,anchors:layout.anchors,portalCenters};
}
