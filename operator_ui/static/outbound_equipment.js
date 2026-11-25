/* Link-local optical geometry for two different recorded E installations.
   The host page applies world poses. None of the draw calls move machinery. */
function buildOutboundEquipment(T,world,kind,data,carrierLinks) {
  const journal=data.poses||data, order=journal.link_order, poses=journal.frames[0].poses;
  if(!["lift","battery"].includes(kind)||!data.shapes||!order)throw Error("Missing recorded E equipment");
  const material={},cache=new Map(),instances=new Map();
  const palette={steel:[0x85918d,.32,.75], alloy:[0xbdc0b5,.31,.77],oil:[0x2a3638,.45,.52],
    teal:[0x45686b,.43,.48],graphite:[0x3c4544,.49,.40], orange:[0xcc7835,.43,.39],
    amber:[0xd7a047,.50,.31], rubber:[0x242c2c,.78,.02], brown:[0x927448,.35,.62], cream:[0xccc8b6,.58,.22]};
  for(const [key,[color,roughness,metalness]] of Object.entries(palette))
    material[key]=new T.MeshStandardMaterial({name:"Workcell finish / "+key,color,roughness,metalness});
  const fixture=new T.Group(),binds={};fixture.name="Installed hardware / "+kind;fixture.visible=false;world.add(fixture);
  const byLink=new Map();
  if(carrierLinks){
    if(Array.isArray(carrierLinks))for(const g of carrierLinks)byLink.set(g.name.split("/").at(-1),g);
    else for(const [name,g] of Object.entries(carrierLinks))byLink.set(name,g);
  }
  for(const [model,links] of Object.entries(order)){
    binds[model]=links.map(name=>{
      const donor=model==="rover"?byLink.get(name):null;
      if(model==="rover"&&!donor)throw Error("Missing optical registered Endurance link "+name);
      const g=donor?donor.clone(true):new T.Group();
      g.name=model+"/"+name;g.position.set(0,0,0);g.quaternion.identity();g.visible=false;
      world.add(g);return g;
    });
  }
  const link=(model,name)=>binds[model][order[model].indexOf(name)];
  const block=new T.BoxGeometry(1,1,1),cyl=new T.CylinderGeometry(.5,.5,1,32);
  const bolt=new T.CylinderGeometry(.5,.5,1,6),zAxis=new T.Quaternion().setFromEuler(new T.Euler(Math.PI/2,0,0));
  const transforms=new T.Object3D();
  function add(group,geometry,finish,x,y,z,w,d,h,orientation){
    let list=instances.get(group);if(!list){list=new Map();instances.set(group,list);}
    const key=geometry.uuid+finish;
    if(!list.has(key))list.set(key,{geometry,finish,matrices:[]});
    transforms.position.set(x,y,z);transforms.scale.set(w,d,h);
    if(orientation)transforms.quaternion.copy(orientation);else transforms.quaternion.identity();
    transforms.updateMatrix();list.get(key).matrices.push(transforms.matrix.clone());
  }
  const rect=(g,m,x,y,z,w,d,h,q)=>add(g,block,m,x,y,z,w,d,h,q);
  const tube=(g,m,x,y,z,diam,h)=>add(g,cyl,m,x,y,z,diam,h,diam,zAxis);
  const hex=(g,x,y,z,sz)=>add(g,bolt,"steel",x,y,z,sz,.004,sz,zAxis);
  function rounded(g,finish,x,y,z,w,d,h,r){
    const key=[w,d,h,r].join(":");
    if(!cache.has(key)){
      const bevel=Math.min(.002,h/5,r/3),a=w/2-bevel,b=d/2-bevel,s=new T.Shape();
      s.moveTo(-a+r,-b);s.lineTo(a-r,-b);s.quadraticCurveTo(a,-b,a,-b+r);
      s.lineTo(a,b-r);s.quadraticCurveTo(a,b,a-r,b);s.lineTo(-a+r,b);
      s.quadraticCurveTo(-a,b,-a,b-r);s.lineTo(-a,-b+r);s.quadraticCurveTo(-a,-b,-a+r,-b);
      const geo=new T.ExtrudeGeometry(s,{depth:h-2*bevel,bevelEnabled:true,bevelSize:bevel,bevelThickness:bevel,bevelSegments:2,curveSegments:8});
      geo.translate(0,0,-h/2+bevel);cache.set(key,geo);
    }
    add(g,cache.get(key),finish,x,y,z,1,1,1);
  }
  function stripe(g,x,y,z,m,w,d,h,rad=0) {
    const q=new T.Quaternion().setFromEuler(new T.Euler(0,0,rad));
    rect(g,m,x,y,z,w,d,h,q);
  }
  function dataPlate(g,x,y,z,w,d,code,caption) {
    const key=code+"/"+caption;
    if(!material[key]){
      if(typeof document==="undefined"){material[key]=material.cream;}
      else{
        const c=document.createElement("canvas");c.width=512;c.height=196;const ctx=c.getContext("2d");
        ctx.fillStyle="#dedbd0";ctx.fillRect(0,0,c.width,c.height);ctx.fillStyle="#bd712e";ctx.fillRect(0,0,18,196);
        ctx.fillStyle="#263a3e";ctx.font="bold 75px Arial";ctx.fillText(code,32,85);
        ctx.font="bold 30px Arial";ctx.fillText(caption,34,156);
        for(let i=0;i<19;i++)if(i%4!==2)ctx.fillRect(365+i*6,24,2+i%3,75);
        const t=new T.CanvasTexture(c);t.colorSpace=T.SRGBColorSpace;t.anisotropy=4;
        material[key]=new T.MeshStandardMaterial({name:code,map:t,roughness:.60,metalness:.10});
      }
    }
    rect(g,key,x,y,z,w,d,.0006);
  }
  function exactShape(group,row,finish){
    const [x,y,z,roll=0,pitch=0,yaw=0]=row.pose||[0,0,0];
    const q=new T.Quaternion().setFromEuler(new T.Euler(roll,pitch,yaw,"ZYX"));
    rect(group,finish,x,y,z,...row.size,q);
  }
  function rows(model,name){
    const r=data.shapes[model]?.[name];
    if(!Array.isArray(r)||r.length===0)throw Error("Missing SDF box geometry "+model+"/"+name);
    return r;
  }
  if(kind==="lift"){
    const deck=link("lift","deck"),ramp=link("boarding_ramp","surface"),shelf=link("shelf","surface");
    const groundPoint=poses.lift[order.lift.indexOf("deck")];
    fixture.position.set(groundPoint[0],groundPoint[1],0);
    const ds=rows("lift","deck")[0],rs=rows("boarding_ramp","surface")[0];
    const [w,d,h]=ds.size;
    exactShape(deck,ds,"graphite");exactShape(ramp,rs,"steel");
    for(const side of [-1,1]){
      // Traction inlays at the measured tyre track, within 0.7 mm of the supporting plane.
      rect(deck,"oil",0,side*.265,.0001,w-.08,.184,.00055);
      for(let j=0;j<35;j++)for(const s of [-1,1])
        stripe(deck,-w/2+.061+j*(w-.122)/34,side*.265+s*.033,.00054,"steel",.0055,.068,.00035,s*.36);
      rect(deck,"amber",0,side*(d/2-.032),.00035,w-.026,.034,.0007);
      rect(deck,"oil",0,side*(d/2+.001),-h/2,w-.03,.004,h*.69);
      for(let j=0;j<16;j++)rect(deck,"orange",-w/2+.075+j*(w-.15)/15,side*(d/2+.003),-h/2,.044,.003,h*.60);
      for(const s of [-1,1]){
        const px=s*(w/2-.15),py=side*(d/2-.13);
        // Rods follow the prismatic deck. Their fixed barrels are recessed
        // in the floor, leaving all four tyres and the boarding lip unobstructed.
        tube(deck,"alloy",px,py,-.371,.046,.643);
        tube(deck,"oil",px,py,-.065,.077,.042);
        tube(fixture,"teal",px,py,-.284,.087,.594);
        tube(fixture,"oil",px,py,.012,.091,.015);
        tube(fixture,"brown",px,py,.020,.065,.006);
        rect(fixture,"steel",px,py,.003,.15,.139,.006);
        for(const dx of [-.054,.054])hex(fixture,px+dx,py,.008,.017);
      }
      for(let n=0;n<14;n++)rect(ramp,"graphite",-.315+n*.048,side*.265,.00035,.009,.180,.0006);
      rect(ramp,"amber",0,side*(rs.size[1]/2-.035),.00038,rs.size[0]-.025,.039,.0007);
    }
    rect(deck,"teal",0,0,-h-.027,w-.128,.28,.053);
    // The actuator and the four slide rods all share the one measured vertical
    // coordinate. Their fixed receding sleeves sit below the boarding surface.
    tube(fixture,"teal",0,0,-.278,.189,.55);
    tube(fixture,"oil",0,0,-.006,.192,.019);
    tube(fixture,"brown",0,0,.005,.126,.007);
    tube(deck,"alloy",0,0,-.373,.107,.655);
    tube(deck,"teal",0,0,-.094,.173,.096);
    tube(deck,"steel",0,0,-.112,.176,.019);
    for(const wx of [-(w/2-.15),w/2-.15]){
      rect(deck,"teal",wx,0,-h-.061,.082,.87,.113);
      rect(deck,"oil",wx,0,-h-.119,.124,.90,.013);
      rect(deck,"steel",wx,0,-h-.013,.113,.91,.013);
      for(const sy of [-1,1]){
        const yy=sy*(d/2-.13);
        tube(deck,"teal",wx,yy,-.202,.086,.211);
        tube(deck,"oil",wx,yy,-.306,.091,.021);
      }
    }
    for(const sy of [-1,1]){
      rect(deck,"teal",0,sy*.404,-h-.045,1.36,.058,.089);
      rect(deck,"oil",0,sy*.404,-h-.088,1.36,.088,.010);
      rect(fixture,"graphite",0,sy*(d/2+.017),.002,w+.052,.035,.004);
      for(const x of [-.66,-.32,.32,.66])hex(fixture,x,sy*(d/2+.017),.006,.016);
    }
    rect(fixture,"graphite",w/2+.015,0,.002,.031,d+.034,.004);
    dataPlate(deck,.49,0,.00068,.24,.092,"E / 04","GUIDED DECK");
    for(const row of rows("shelf","surface")){
      const top=row.name==="rack_top"||row.size[0]>.8;
      exactShape(shelf,row,top?"cream":"teal");
      if(!top){
        const [x,y,z]=row.pose;rect(shelf,"oil",x,y,z-row.size[2]/2+.009,.118,.114,.018);
        for(const xx of [-.041,.041])hex(shelf,x+xx,y,z-row.size[2]/2+.019,.013);
        for(let k=0;k<6;k++)rect(shelf,"graphite",x,y-.0258,-.16-k*.12,.014,.002,.022);
      }else{
        const [sw,sd,sh]=row.size;
        rect(shelf,"orange",0,-sd/2-.001,-sh/2,sw,.004,sh*.74);
        rect(shelf,"oil",0,-sd/2-.002,-sh*.80,sw,.004,.006);
        for(const side of [-1,1])rect(shelf,"teal",0,side*(sd/2-.07),-sh-.022,sw-.05,.043,.045);
        dataPlate(shelf,sw/2-.14,0,.00045,.21,.08,"E / 04","RACK PLANE");
      }
    }
  }else{
    // This recording contains the two removable packs and a dock buck. No mobile chassis is present.
    const base=link("station","base"),shuttle=link("station","shuttle");
    const basePoint=poses.station[order.station.indexOf("base")];
    fixture.position.fromArray(basePoint);fixture.quaternion.fromArray(basePoint,3);
    for(const row of rows("station","base"))exactShape(base,row,"oil");
    for(const row of rows("station","shuttle"))exactShape(shuttle,row,"steel");
    for(const sy of [-1,1]){
      rect(base,"teal",0,-.46+sy*.141,.030,1.68,.044,.028);
      rect(base,"alloy",0,-.46+sy*.141,.047,1.64,.020,.007);
      for(let i=0;i<8;i++)hex(base,-.755+i*.213,-.46+sy*.154,.045,.013);
      rect(shuttle,"oil",.27,sy*.094,.021,.96,.017,.009);
      for(const x of [-.17,.17,.37,.71])rect(shuttle,"teal",x,sy*.080,-.013,.065,.038,.029);
    }
    for(const [name,finish,code] of [["outgoing","graphite","01 / A"],["replacement","orange","02 / B"]]){
      const g=link("station",name),r=rows("station",name)[0],[w,d,h]=r.size;
      const [x,y,z]=r.pose||[0,0,0];
      rounded(g,"rubber",x,y,z-h*.32,w,d,h*.36,.012);
      rounded(g,finish,x,y,z+h*.14,w-.001,d-.001,h*.72,.012);
      rounded(g,"oil",x,y,z+h*.465,w-.025,d-.025,.003,.009);
      rounded(g,finish,x,y,z+h*.485,w-.033,d-.033,.002,.008);
      for(const s of [-1,1]){
        rounded(g,"rubber",x+s*(w/2-.045),y,z+h/2+.0005,.028,.104,.0015,.005);
        rect(g,"steel",x+s*(w/2-.045),y,z+h/2+.0015,.007,.077,.0015);
        for(const t of [-1,1])hex(g,x+s*(w/2-.020),y+t*(d/2-.020),z+h/2,.005);
      }
      dataPlate(g,x,y,z+h/2+.0012,.122,.046,code,"6 kg MODULE");
      rect(g,"oil",x,y+d/2,z,.095,.003,.021);
      for(let i=0;i<5;i++)rect(g,"brown",x-.028+i*.014,y+d/2+.0015,z,.006,.001,.012);
    }
    for(const name of order.dock_lock)for(const r of rows("dock_lock",name))exactShape(link("dock_lock",name),r,name==="bolt"?"orange":"teal");
    const post=link("dock_lock","post"),pin=link("dock_lock","bolt");
    rounded(post,"graphite",.237,-.137,.006,.087,.090,.012,.008);
    for(const s of [-1,1]){
      rect(post,"oil",.224,-.137+s*.023,.098,.037,.013,.168);
      rect(post,"alloy",.208,-.137+s*.023,.098,.007,.014,.153);
      hex(post,.251,-.137+s*.033,.015,.008);
    }
    rect(post,"teal",.229,-.137,.18,.045,.056,.020);
    rect(pin,"steel",.039,0,.006,.057,.018,.019);
    rect(pin,"oil",.057,0,.009,.016,.038,.027);
    // Static seat contact is present in the SDF and absent from the moving pose register.
    const fixed=rows("dock_seat","backstop")[0];
    const [sw,sd,sh]=fixed.size;
    rounded(fixture,"graphite",0,.108,.010,.457,.090,.020,.009);
    for(const x of [-.151,.151]){
      rect(fixture,"teal",x,.125,.042,.035,.040,.064);
      hex(fixture,x,.092,.023,.009);
    }
    rect(fixture,"steel",0,.130,.081,sw,sd,sh);
    for(const sx of [-1,1]){
      rect(fixture,"teal",sx*.210,.05,.031,.036,.191,.055);
      rect(fixture,"oil",sx*.210,.05,.061,.028,.186,.007);
      rect(fixture,"orange",sx*.210,.118,.045,.037,.025,.018);
      for(const yy of [-.022,.123])hex(fixture,sx*.210,yy,.066,.008);
    }
    dataPlate(base,-.665,-.461,.027,.126,.048,"E / 05","PACK EXCHANGE");
  }
  for(const [root,batches] of instances)for(const b of batches.values()){
    const mesh=new T.InstancedMesh(b.geometry,material[b.finish],b.matrices.length);
    b.matrices.forEach((m,i)=>mesh.setMatrixAt(i,m));mesh.name=b.finish+" / "+root.name;
    mesh.castShadow=mesh.receiveShadow=true;root.add(mesh);
  }
  return {binds,fixtures:fixture};
}
