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
