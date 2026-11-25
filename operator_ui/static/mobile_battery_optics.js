/* Original service tray, two free modules and dock. Link poses are set only from the journal. */
function buildMobileBattery(T,world,run,optical){
  const M={},groups={},cache=new Map(),batches=new Map(),obj=new T.Object3D();
  const palette={oil:[0x263131,.47,.48],graphite:[0x49504b,.42,.34],steel:[0x9ba8a6,.36,.70],al:[0xc7c9bd,.30,.68],
    enamel:[0x6f837d,.43,.39],clamp:[0xb3ae93,.44,.50],rubber:[0x242b29,.8,.04],amber:[0xde853c,.35,.38],
    teal:[0x3b5d5c,.41,.52],brass:[0xad8850,.41,.62]};
  for(const [k,[color,roughness,metalness]] of Object.entries(palette))M[k]=new T.MeshStandardMaterial({color,roughness,metalness,name:k});
  for(const [model,names] of Object.entries(run.poses.link_order)){
    groups[model]=names.map(name=>{const root=new T.Group();root.name=model+"/"+name;world.add(root);return root;});
  }
  const link=(key,n)=>groups[key][run.poses.link_order[key].indexOf(n)];
  const box=new T.BoxGeometry(1,1,1),cyl=new T.CylinderGeometry(.5,.5,1,20),hex=new T.CylinderGeometry(.5,.5,1,6);
  const R=(x,y,z)=>new T.Euler(x,y,z,"ZYX"),zc=R(Math.PI/2,0,0);
  function item(g,geom,mat,x,y,z,sx,sy,sz,r){
    let list=batches.get(g);if(!list){list=new Map();batches.set(g,list);}
    const code=geom.uuid+mat;if(!list.has(code))list.set(code,{geom,mat,matrices:[]});
    obj.position.set(x,y,z);obj.scale.set(sx,sy,sz);obj.rotation.copy(r||R(0,0,0));obj.updateMatrix();
    list.get(code).matrices.push(obj.matrix.clone());
  }
  const rect=(g,mat,x,y,z,w,d,h,r)=>item(g,box,mat,x,y,z,w,d,h,r);
  const bolt=(g,x,y,z,dia=.008)=>item(g,hex,"al",x,y,z,dia,.003,dia,zc);
  function cast(g,mat,x,y,z,w,d,h,r){
    const key=[w,d,h,r].join("/");
    if(!cache.has(key)){
      const bevel=Math.min(.002,r*.23,h*.18),a=w/2-bevel,b=d/2-bevel,sh=new T.Shape();
      sh.moveTo(-a+r,-b);sh.lineTo(a-r,-b);sh.quadraticCurveTo(a,-b,a,-b+r);sh.lineTo(a,b-r);sh.quadraticCurveTo(a,b,a-r,b);
      sh.lineTo(-a+r,b);sh.quadraticCurveTo(-a,b,-a,b-r);sh.lineTo(-a,-b+r);sh.quadraticCurveTo(-a,-b,-a+r,-b);
      const geo=new T.ExtrudeGeometry(sh,{depth:h-2*bevel,bevelSize:bevel,bevelThickness:bevel,bevelSegments:2,curveSegments:7});
      geo.translate(0,0,-h/2+bevel);cache.set(key,geo);
    }
    item(g,cache.get(key),mat,x,y,z,1,1,1);
  }
  function plate(g,code,description,x,y,z,w,d) {
    const cv=document.createElement("canvas");cv.width=768;cv.height=240;
    const ctx=cv.getContext("2d");
    ctx.fillStyle="#e4dec9";ctx.fillRect(0,0,768,240);ctx.fillStyle="#d88035";ctx.fillRect(0,0,22,240);
    ctx.fillStyle="#273c3b";ctx.font="bold 83px Arial";ctx.fillText(code,42,105);ctx.font="bold 48px Arial";ctx.fillText(description,42,184);
    for(let i=0;i<30;i++)if(i%4!==2)ctx.fillRect(602+i*4,30,2+i%3,79);
    const tex=new T.CanvasTexture(cv);tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=8;
    M[code]=new T.MeshStandardMaterial({map:tex,color:0xffffff,roughness:.54,metalness:.08});
    rect(g,code,x,y,z,w,d,.00055);
  }
  for(const [model,links] of Object.entries(run.shape))for(const [name,rows] of Object.entries(links)){
    if(model==="outgoing"||model==="replacement"||(model==="carrier"&&name!=="base"&&name!=="lock_bolt"))continue;
    const g=link(model,name);
    for(const s of rows){
      const [x,y,z,a,b,c]=s.pose;
      const mat=model==="dock"?(name==="base"?"teal":s.name==="solid"?"steel":"oil"):
        name==="lock_bolt"?"amber":s.name==="tray"?"steel":s.name.startsWith("bay_")?"clamp":"graphite";
      if(s.kind==="box")rect(g,mat,x,y,z,...s.size,R(a,b,c));
    }
  }
  const materials={},geom={};
  for(const [k,m] of Object.entries(optical.materials)){
    materials[k]=new T.MeshStandardMaterial({color:new T.Color().fromArray(m.color),roughness:m.roughness,
      metalness:m.metalness,emissive:new T.Color().fromArray(m.emissive),side:T.DoubleSide,name:k});
  }
  for(const [name,refs] of Object.entries(optical.groups)){
    const g=link("carrier",name);
    for(const key of refs){
      const s=optical.geometry[key];if(!geom[key]){
        const v=new T.BufferGeometry();v.setAttribute("position",new T.Float32BufferAttribute(s.position,3));
        v.setAttribute("normal",new T.Float32BufferAttribute(s.normal,3));v.setIndex(s.index);geom[key]=v;
      }
      const m=new T.Mesh(geom[key],materials[s.material]);m.name=name+" / "+s.material;
      m.castShadow=m.receiveShadow=true;g.add(m);
    }
  }
  const car=link("carrier","base"),shuttle=link("dock","shuttle"),dock=link("dock","base");
  const deck=run.plan.service_deck_z_m,slot=run.plan.seat_x_local_m;
  cast(car,"oil",-.397,0,.147,.201,.325,.074,.026);
  cast(car,"enamel",-.397,0,.188,.198,.321,.022,.025);
  for(const y of [-.165,.165]){
    cast(car,"rubber",-.449,y,.140,.144,.031,.032,.012);
    for(let j=0;j<6;j++)rect(car,"oil",-.464+j*.023,y*.73,.200,.011,.031,.002);
    for(const x of [-.466,-.331])bolt(car,x,y*.86,.202);
  }
  plate(car,"LW / E","MOBILE POWER",-.397,0,.2004,.139,.078);
  for(const x of [slot-.210,slot+.210]){
    for(const y of [-.197,-.065,.065,.197])bolt(car,x,y,deck+.036,.009);
    rect(car,"amber",x,-.188,deck+.036,.012,.039,.001);
  }
  // Recessed roller tracks are visual only. The free batteries are individual measured bodies.
  for(const y of [-.207,-.172,-.138,-.103,-.069,-.034,0,.034,.069,.104]){
    for(const x of [slot-.121,slot+.121])item(car,cyl,"al",x,y,deck-.002,.007,.075,.007,R(0,0,Math.PI/2));
  }
  for(const name of ["outgoing","replacement"]){
    const g=link(name,"body"),[w,d,h]=run.shape[name].body[0].size;
    const mat=name==="outgoing"?"graphite":"amber";
    cast(g,"rubber",0,0,-h*.29,w,d,h*.42,.013);cast(g,mat,0,0,h*.18,w-.001,d-.001,h*.64,.015);
    cast(g,"oil",0,0,h*.497,w-.026,d-.027,.0018,.011);
    cast(g,mat,0,0,h*.506,w-.032,d-.033,.0014,.008);
    for(const sign of [-1,1]){
      const x=sign*(w/2-.052);cast(g,"oil",x,0,h*.515,.034,.107,.003,.009);
      cast(g,"steel",x,0,h*.556,.009,.077,.003,.004);
      for(const y of [-d/2+.022,d/2-.022])bolt(g,sign*(w/2-.021),y,h/2,.007);
      for(let j=0;j<7;j++)rect(g,"rubber",sign*.095,-.073+j*.024,h*.527,.035,.002,.002);
    }
    plate(g,name==="outgoing"?"PACK 01":"PACK 02",name==="outgoing"?"RETURN / 6 kg":"SUPPLY / 6 kg",0,0,h*.535,.139,.064);
    rect(g,"oil",0,d/2-.0001,0,.112,.002,.022);
    for(let j=0;j<5;j++)rect(g,"brass",-.039+j*.0195,d/2+.0003,0,.007,.001,.011);
  }
  const solid=run.shape.dock.base[0],[cx,cy,cz]=solid.pose,[w,d,h]=solid.size;
  for(const sign of [-1,1]){
    const y=cy+sign*(d/2-.029),z=cz+h/2;
    rect(dock,"oil",cx,y,z+.003,w-.046,.032,.006);rect(dock,"steel",cx,y,z+.011,w-.073,.018,.012);
    for(let j=0;j<13;j++)bolt(dock,cx-w/2+.065+j*(w-.13)/12,y,z+.006,.012);
    for(const x of [-.72,.72])cast(dock,"oil",x,cy+sign*(d/2+.013),.009,.189,.075,.018,.01);
  }
  for(let j=0;j<23;j++)rect(dock,j%6===0?"amber":"oil",cx-.83+j*.075,cy-d/2-.0002,h*.53,.029,.002,.072);
  for(const panelX of [-.53,.05,.61]){
    const py=cy-d/2-.002;
    rect(dock,"oil",cx+panelX,py,h*.52,.37,.002,h*.67);
    rect(dock,"enamel",cx+panelX,py-.0014,h*.52,.355,.0014,h*.61);
    for(const offset of [-.13,.13]){rect(dock,"steel",cx+panelX+offset,py-.0026,h*.61,.012,.0016,.018);}
    for(let j=0;j<6;j++)rect(dock,"graphite",cx+panelX-.074+j*.026,py-.0023,h*.48,.014,.0018,.027);
  }
  plate(dock,"E / 05","PACK EXCHANGE",cx-.635,cy,cz+h/2+.001,.249,.091);
  for(const x of [0,.54])for(const y of [-.184,.184]){
    rect(shuttle,"teal",x,y,-.011,.381,.019,.032);for(let k=0;k<5;k++)bolt(shuttle,x-.165+k*.082,y,.018,.007);
  }
  for(const x of [0,.54]){
    for(let j=0;j<9;j++)for(const sx of [-1,1]){
      const y=-.103+j*.031;
      rect(shuttle,"oil",x+sx*.118,y,.0160,.092,.016,.001);
      item(shuttle,cyl,"steel",x+sx*.118,y,.0145,.0062,.084,.0062,R(0,0,Math.PI/2));
    }
    for(const y of [-.168,.157])for(const sx of [-1,1]){
      rect(shuttle,"amber",x+sx*.177,y,.017,.019,.036,.0015);
      bolt(shuttle,x+sx*.186,y-.026,.018,.007);
    }
  }
  for(const [g,set] of batches)for(const {geom,mat,matrices} of set.values()){
    const mesh=new T.InstancedMesh(geom,M[mat],matrices.length);matrices.forEach((v,i)=>mesh.setMatrixAt(i,v));
    mesh.castShadow=mesh.receiveShadow=true;g.add(mesh);
  }
  return groups;
}
