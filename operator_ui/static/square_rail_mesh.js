/* Transfer Court optical equipment. All dimensions are in metres, with +Z up. */
function buildSquareRailMesh(T,world,survey,curveSurvey=null) {
  const group=name=>{const g=new T.Group();g.name=name;return g;};
  const root=group("Transfer Court rail installation");
  const track=group("Fixed rail and crossing fittings"),car=group("Transfer car"),cargo=group("Deck load");
  const straightStop=group("Original east terminal buffers"),extension=group("North packing branch");
  track.add(straightStop,extension);extension.visible=false;
  root.add(track,car);car.add(cargo);root.visible=false;world?.add(root);

  function enamel(color,metalness,roughness){
    return new T.MeshStandardMaterial({color,metalness,roughness});
  }
  const mats={
    paint:enamel(0x406a70,.34,.44),edge:enamel(0x93a8a2,.46,.38),
    dark:enamel(0x263333,.40,.46),recess:enamel(0x131e20,.13,.59),
    steel:enamel(0x697575,.70,.38),bright:enamel(0xb8bdaf,.79,.28),
    tyre:enamel(0x454b4b,.72,.32),rubber:enamel(0x252723,.03,.78),
    orange:enamel(0xd77232,.28,.45),ivory:enamel(0xcccabc,.27,.5),
    inset:enamel(0x3f4342,.09,.82),amber:enamel(0xedb25e,.13,.28),
    wood:enamel(0x9b794f,.02,.82),kraft:enamel(0xb19872,.02,.84),
    green:enamel(0x55706a,.28,.47),red:enamel(0x973a31,.12,.33)
  };
  for(const [key,m] of Object.entries(mats))m.name="Rail · "+key;
  const cuboid=new T.BoxGeometry(1,1,1);
  const drum=new T.CylinderGeometry(.5,.5,1,44);
  const hex=new T.CylinderGeometry(.5,.5,1,6);

  // Instances share a draw call for each finish and part profile. Even repeated
  // fastening clips on the entire track remain inexpensive on a phone.
  const pos=new T.Vector3(),scale=new T.Vector3(),rot=new T.Quaternion(),euler=new T.Euler(),matrix=new T.Matrix4();
  function batch(parent){
    const buckets=new Map();
    function put(geometry,material,x,y,z,w,d,h,rx=0,ry=0,rz=0){
      const key=geometry.uuid+":"+material;
      if(!buckets.has(key))buckets.set(key,{geometry,material,poses:[]});
      rot.setFromEuler(euler.set(rx,ry,rz));matrix.compose(pos.set(x,y,z),rot,scale.set(w,d,h));
      buckets.get(key).poses.push(matrix.clone());
    }
    function box(material,x,y,z,w,d,h,rx=0,ry=0,rz=0){put(cuboid,material,x,y,z,w,d,h,rx,ry,rz);}
    // Native cylinder axis Y. A diameter describes the registered outside tread.
    function axle(material,x,y,z,dia,length,shape=drum){put(shape,material,x,y,z,dia,length,dia);}
    function upright(material,x,y,z,dia,height,shape=drum){put(shape,material,x,y,z,dia,height,dia,Math.PI/2);}
    function member(material,a,b,width,depth){
      const delta=new T.Vector3(b[0]-a[0],b[1]-a[1],b[2]-a[2]),length=delta.length();
      if(!length)return;
      const orientation=new T.Quaternion().setFromUnitVectors(new T.Vector3(0,0,1),delta.divideScalar(length));
      const angles=new T.Euler().setFromQuaternion(orientation);
      box(material,(a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2,width,depth,length,angles.x,angles.y,angles.z);
    }
    function finish(){
      for(const {geometry,material,poses} of buckets.values()){
        const instances=new T.InstancedMesh(geometry,mats[material],poses.length);
        instances.name=mats[material].name;poses.forEach((m,i)=>instances.setMatrixAt(i,m));
        instances.computeBoundingSphere();instances.castShadow=instances.receiveShadow=true;parent.add(instances);
      }
    }
    return {box,axle,upright,member,finish};
  }
  function casting(parent,name,w,d,height,radius,z,material){
    const x=w/2,y=d/2,r=Math.min(radius,x*.45,y*.45);
    const outline=new T.Shape();
    outline.moveTo(-x+r,-y);outline.lineTo(x-r,-y);outline.quadraticCurveTo(x,-y,x,-y+r);
    outline.lineTo(x,y-r);outline.quadraticCurveTo(x,y,x-r,y);outline.lineTo(-x+r,y);
    outline.quadraticCurveTo(-x,y,-x,y-r);outline.lineTo(-x,-y+r);outline.quadraticCurveTo(-x,-y,-x+r,-y);
    const bevel=Math.min(height*.19,.011);
    const mesh=new T.Mesh(new T.ExtrudeGeometry(outline,{depth:height-2*bevel,bevelEnabled:true,bevelSegments:2,
      bevelSize:bevel,bevelThickness:bevel,curveSegments:5}),mats[material]);
    mesh.position.z=z+bevel;mesh.name=name;mesh.castShadow=mesh.receiveShadow=true;parent.add(mesh);return mesh;
  }
  function suspensionCheek(x,y0,z0,y1,z1){
    const h=z1-z0,thick=.035;
    const outline=new T.Shape();outline.moveTo(-.065,-.035);outline.quadraticCurveTo(-.125,0,-.115,.068);
    outline.lineTo(-.073,h*.39);outline.lineTo(-.082,h*.73);outline.lineTo(-.120,h-.055);
    outline.quadraticCurveTo(-.131,h+.051,-.060,h+.055);outline.lineTo(.060,h+.055);
    outline.quadraticCurveTo(.131,h+.051,.120,h-.055);outline.lineTo(.082,h*.73);outline.lineTo(.073,h*.39);
    outline.lineTo(.115,.068);outline.quadraticCurveTo(.125,0,.065,-.035);outline.closePath();
    const hole=new T.Path();hole.moveTo(-.026,h*.23);hole.quadraticCurveTo(0,h*.15,.026,h*.23);
    hole.lineTo(.026,h*.70);hole.quadraticCurveTo(0,h*.79,-.026,h*.70);hole.closePath();outline.holes.push(hole);
    const geo=new T.ExtrudeGeometry(outline,{depth:thick,bevelEnabled:true,bevelSize:.006,bevelThickness:.004,bevelSegments:2,curveSegments:8});
    geo.applyMatrix4(new T.Matrix4().set(1,0,0,x,0,(y1-y0)/h,-1,y0+thick/2,0,1,0,z0,0,0,0,1));
    const mesh=new T.Mesh(geo,mats.edge);mesh.name="Tapered cast suspension cheek";mesh.castShadow=mesh.receiveShadow=true;car.add(mesh);
  }
  function plate(parent,text,sub,x,y,z,width,height,side){
    if(typeof document==="undefined")return;
    const canvas=document.createElement("canvas");canvas.width=512;canvas.height=128;
    const pen=canvas.getContext("2d");pen.fillStyle="#e2e1d2";pen.fillRect(0,0,512,128);
    pen.fillStyle="#253c3c";pen.fillRect(0,0,14,128);pen.fillRect(467,13,26,9);
    pen.font="bold 58px Arial,sans-serif";pen.textBaseline="top";pen.fillText(text,28,10,431);
    pen.fillRect(28,76,461,2);pen.font="24px Arial,sans-serif";pen.fillText(sub,29,88,453);
    for(const xx of [19,501])for(const yy of [11,117]){
      pen.beginPath();pen.arc(xx,yy,3,0,2*Math.PI);pen.fill();
    }
    const texture=new T.CanvasTexture(canvas);texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=4;
    const m=new T.MeshStandardMaterial({map:texture,metalness:.19,roughness:.46});
    m.name=text+" · engraved plate";
    const label=new T.Mesh(new T.PlaneGeometry(width,height),m);label.name=m.name;label.position.set(x,y,z);
    label.rotation.set(Math.PI/2,0,side<0?0:Math.PI,"ZXY");parent.add(label);
  }

  const d=squareRailOpticalDimensions(survey);
  const fixed=batch(track),endBuffers=batch(straightStop),frame=batch(car);
  const span=d.end-d.start,mid=(d.end+d.start)*.5,flange=d.running-d.bottom;
  const wheels=[],bogieGroups=[],wheelMounts=[],wheelDatum=d.running+d.radius,innerSide=d.gauge*.5,outerSide=innerSide+d.treadOffset;
  const deckHalf=d.width*.5,halfLength=d.length*.5;
  const topBeam=d.beamTop,dia=d.radius*2;
  // Twin rolled sections with an uninterrupted, machined outside running lane.
  for(const side of [-1,1]){
    const y=d.y+side*innerSide;
    fixed.box("steel",mid,y,d.running-flange/2,span,d.beamWidth,flange);
    fixed.box("paint",mid,y,(d.running+topBeam)/2,span,d.webWidth,topBeam-d.running);
    fixed.box("paint",mid,y,topBeam-d.upperFlange/2,span,d.beamWidth,d.upperFlange);
    fixed.box("bright",mid,y+side*d.treadOffset,d.running-.001,span,.063,.002);
    for(const x of d.portalX){
      // Stiffener pairs at each surveyed reaction point carry the rail into the crosshead.
      const stiffenerWidth=(d.beamWidth-d.webWidth)*.49;
      for(const dx of [-.085,.085])fixed.box("paint",x+dx,y-side*(d.webWidth+stiffenerWidth)/2,
        (d.running+topBeam)/2,.014,stiffenerWidth,topBeam-d.running-.032);
      fixed.box("steel",x,y,(topBeam+d.crossBottom)/2,.29,.25,d.crossBottom-topBeam);
      for(const dx of [-.095,.095])for(const sy of [-1,1])fixed.upright("bright",x+dx,y+sy*.081,topBeam+.012,.023,.018,hex);
    }
    for(const dir of [-1,1]){
      const buffers=dir===1?endBuffers:fixed;
      const x=dir<0?d.start+.10:d.end-.10;
      buffers.box("orange",x,y,topBeam+.035,.13,d.beamWidth+.027,.11);
      buffers.box("steel",x,y+side*(d.beamWidth*.5+.010),wheelDatum+.01,.12,.035,.20);
      buffers.box("rubber",x-dir*.073,y+side*d.treadOffset,wheelDatum,.07,.065,.075);
    }
  }
  // Fixed portal frames use a rolled crosshead, broad base plates and knee
  // braces. The knees terminate outboard of the full travelling envelope.
  const south=d.postY[0],north=d.postY[1],crossSpan=north-south,cy=(south+north)/2;
  for(const [index,x] of d.portalX.entries()){
    const endFrame=index===0||index===d.portalX.length-1;
    for(const [i,y] of d.postY.entries()){
      const inward=i===0?1:-1,guardTop=.52;
      fixed.box("dark",x,y,.014,d.foot[0],d.foot[1],.028);
      const columnHeight=d.crossBottom-.028;
      fixed.box("paint",x,y,.028+columnHeight*.5,d.post[0],d.post[1],columnHeight);
      for(const dx of [-1,1])for(const dy of [-1,1])
        fixed.upright("bright",x+dx*(d.foot[0]*.5-.027),y+dy*(d.foot[1]*.5-.025),.044,.028,.031,hex);
      fixed.box("orange",x,y+d.post[1]*.5*inward,.30,d.post[0]*.82,.013,.42);
      fixed.box("dark",x,y+d.post[1]*.5*inward,guardTop+.04,d.post[0]*.82,.014,.035);
      fixed.member("paint",[x,y,d.crossBottom-.51],[x,y+inward*.63,d.crossBottom-.04],.11,.09);
      fixed.box("steel",x,y,d.crossBottom-.028,d.post[0]+.06,d.post[1]+.09,.055);
      if(endFrame)plate(track,i?"TRACK 02":"TRACK 01","TRANSFER COURT",x,y+(i?1:-1)*(d.post[1]*.5+.004),1.58,.18,.058,i?1:-1);
    }
    const h=d.crossTop-d.crossBottom;
    fixed.box("paint",x,cy,d.crossBottom+.018,d.crossWidth,crossSpan+d.post[1],.036);
    fixed.box("paint",x,cy,(d.crossBottom+d.crossTop)*.5,.037,crossSpan+d.post[1],h-.048);
    fixed.box("edge",x,cy,d.crossTop-.017,d.crossWidth,crossSpan+d.post[1],.034);
    if(endFrame){
      const wing=group("Berth identification");wing.position.set(x,cy-1.65,(d.crossBottom+d.crossTop)*.5);wing.rotation.z=Math.PI/2;track.add(wing);
      for(const side of [-1,1])plate(wing,index===0?"WEST RECEIVING":"EAST SHIPPING","TRANSFER COURT",0,side*(d.crossWidth*.5+.002),0,1.02,.192,side);
    }
  }
  fixed.finish();endBuffers.finish();

  // Deck centre is relieved underneath; two longitudinal channels and five
  // actual crossmembers read as a suspended load frame from the factory floor.
  const deckH=d.deckTop-d.deckBottom;
  casting(car,"Radiused deck rim",d.length-.022,d.width-.022,.032,.09,d.deckTop-.032,"steel");
  for(const sy of [-1,1]){
    const y=sy*(deckHalf-.038);
    frame.box("paint",0,y,d.deckBottom+deckH*.49,d.length-.15,.043,deckH*.80);
    frame.box("bright",0,y,d.deckBottom+.011,d.length-.15,.076,.022);
    for(const sx of [-1,1]){
      for(const dx of [-.13,-.06,.01,.08])frame.box("orange",sx*(halfLength-.30)+dx,y+sy*.03,d.deckBottom+deckH*.53,.034,.012,deckH*.53,0,-.40);
      frame.box("rubber",sx*(halfLength-.075),sy*(deckHalf-.051),d.deckBottom+.057,.13,.098,.095);
    }
  }
  for(const x of [-1,-.52,0,.52,1].map(n=>n*(halfLength-.094))){
    frame.box("dark",x,0,d.deckBottom+.056,.075,d.width-.125,.082);
    frame.box("steel",x,0,d.deckBottom+.017,.12,d.width-.125,.019);
  }
  for(const side of [-1,1]){
    frame.box("paint",side*(halfLength-.043),0,d.deckBottom+deckH*.49,.065,d.width-.14,deckH*.83);
    for(const sy of [-1,1])frame.box("amber",side*(halfLength-.010),sy*(deckHalf-.19),d.deckBottom+.056,.018,.082,.033);
  }
  for(const sy of [-1,1])plate(car,"COURT TRANSFER","RT–01   /   PALLET SHUTTLE",0,sy*(deckHalf-.012),d.deckBottom+deckH*.53,.64,.095,sy);

  // Each travelling bogie carries a two-sided crosshead. The four independent
  // hangers transfer deck load to these heads beside the cargo, through visible pins.
  for(const x of d.bogies){
    const pivot=group("Swivelling tandem bogie "+(bogieGroups.length+1)),hardware=group("Bogie running gear");
    pivot.position.x=x;hardware.position.x=-x;pivot.add(hardware);car.add(pivot);
    bogieGroups.push(pivot);const truck=batch(hardware);
    for(const side of [-1,1]){
      const edge=side*(deckHalf-.081),runningY=side*outerSide;
      const topPin=d.bottom-.116;
      const hangerX=x;
      truck.box("dark",x,side*(innerSide+.144),wheelDatum-.062,.55,.061,.051);
      truck.box("paint",x,side*(innerSide+.150),wheelDatum-.025,.208,.034,.105);
      truck.box("dark",x+.214,side*(innerSide+.143),(d.carTop+wheelDatum)/2,.034,.038,d.carTop-wheelDatum);
      for(const dx of [-.246,.246])truck.box("steel",x+dx,side*(innerSide+.161),wheelDatum-.047,.035,.090,.128);
      truck.box("paint",x,side*(innerSide+.128),d.bottom+.025,.155,.032,.148);
      truck.box("paint",x,runningY,d.bottom-.032,.145,.198,.044);
      suspensionCheek(hangerX,edge,d.deckTop+.106,runningY,topPin);
      frame.box("paint",hangerX,edge,d.deckTop+.061,.186,.104,.121);
      frame.axle("dark",x,edge,d.deckTop+.106,.109,.130);
      frame.axle("bright",x,edge+side*.071,d.deckTop+.106,.070,.016,hex);
      frame.axle("dark",x,runningY,topPin,.109,.17);
      frame.axle("bright",x,runningY+side*.099,topPin,.072,.023,hex);
      // Captive screw heads around the outboard inspection cover.
      for(const dx of [-.075,.075])for(const dz of [-.034,.034])truck.axle("bright",x+dx,side*(innerSide+.171),wheelDatum-.02+dz,.019,.011,hex);
      for(const offset of d.axles){
        const wx=x+offset,w=group("Flanged wheel "+(wheels.length+1));
        w.position.set(wx,runningY,wheelDatum);hardware.add(w);
        const roll=batch(w);roll.axle("tyre",0,0,0,dia-.001,d.wheelWidth);
        roll.axle("bright",0,side*.005,0,dia,d.wheelWidth*.58);
        // The flange runs outside the edge of the beam, away from the web.
        // Ten millimetres of guide play accommodates the angle of attack of
        // the tandem axles at 4.4 m radius, with the tread still on the flange.
        const lip=d.beamWidth*.5-d.treadOffset+.006+.010;
        roll.axle("tyre",0,side*(lip/2),0,dia-.003,lip);
        roll.axle("steel",0,side*lip,0,dia+.023,.012);
        roll.axle("dark",0,side*(lip+.013),0,dia*.65,.025);
        roll.axle("bright",0,side*(lip+.026),0,dia*.38,.012,hex);
        for(let j=0;j<5;j++){
          const a=j*2*Math.PI/5;
          roll.axle("steel",Math.sin(a)*dia*.235,side*(lip+.028),Math.cos(a)*dia*.235,.010,.007,hex);
        }
        roll.finish();wheels.push(w);wheelMounts.push({bogie:bogieGroups.length-1,lateral:runningY});
      }
    }
    // The lower crosshead remains square to the deck. A vertical kingpin and
    // thrust ring let the overhead running gear turn relative to its four hangers.
    frame.box("steel",x,0,d.bottom-.079,.13,d.gauge+.22,.037);
    frame.upright("dark",x,0,d.bottom-.054,.215,.025);
    truck.upright("bright",x,0,d.bottom-.044,.178,.025);
    truck.box("paint",x,0,d.bottom-.031,.135,d.gauge+.22,.041);
    truck.finish();
  }
  // Enclosed geared drive at one bogie, with a removable bolted end cover.
  const mx=d.bogies[0],my=-innerSide+.18,mz=d.bottom-.157;
  const drive=batch(bogieGroups[0].children[0]);
  drive.axle("dark",mx,my,mz,.173,.27);
  for(let i=0;i<8;i++)drive.axle("green",mx,my-.098+i*.026,mz,.201,.014);
  drive.axle("steel",mx,my+.149,mz,.185,.028);
  drive.box("dark",mx,-innerSide+.045,mz,.22,.18,.19);
  drive.box("orange",mx,-innerSide+.043,mz-.103,.158,.139,.019);drive.finish();
  for(const sy of [-1,1]){
    frame.box("orange",0,sy*(deckHalf-.076),d.deckTop+.032,.36,.102,.060);
    for(const dx of [-.135,.135])frame.upright("bright",dx,sy*(deckHalf-.076),d.deckTop+.068,.023,.015,hex);
  }
  frame.finish();

  const cargoUnits=[];
  for(const [i,pallet] of d.pallets.entries()){
    const [px,py]=pallet.offset_xy_m,[l,w]=pallet.size_xy_m,z=d.deckTop,woodTop=z+.115;
    const crate=group(pallet.id+" · captive pallet");crate.position.set(px,py,0);cargo.add(crate);cargoUnits.push(crate);
    const wood=batch(crate);
    // Block pallet with actual fork openings between its runners; its top planks
    // and the bin walls have separate visible thicknesses at the open edges.
    for(const sy of [-1,0,1]){
      wood.box("wood",0,sy*(w*.5-.059),z+.012,l-.012,.106,.024);
      for(const sx of [-1,0,1])wood.box("wood",sx*(l*.5-.095),sy*(w*.5-.059),z+.055,.162,.101,.064);
    }
    for(let j=0;j<8;j++)wood.box("wood",-l/2+(j+.5)*l/8,0,woodTop-.014,l/8-.015,w,.028);
    const L=l-.070,W=w-.080,capTop=pallet.top_m-.022,wallBase=woodTop+.026,wallH=capTop-wallBase;
    casting(crate,"Stacking foot ring",L,W,.025,.041,woodTop,"dark");
    casting(crate,"Returnable load case",L-.023,W-.021,wallH-.014,.045,wallBase,i===1?"orange":"ivory");
    casting(crate,"Lid gasket",L-.012,W-.009,.012,.040,capTop-.016,"rubber");
    casting(crate,"Pressed lid",L,W,.023,.040,capTop-.001,i===1?"orange":"ivory");
    for(const sy of [-1,1]){
      const face=sy*(W/2-.009);
      for(const sx of [-1,1]){
        wood.box("dark",sx*(L*.5-.072),face,wallBase+wallH*.49,.042,.024,wallH*.94);
        wood.box("steel",sx*(L*.5-.072),sy*(W/2+.006),wallBase+wallH*.68,.060,.023,.095);
        wood.axle("bright",sx*(L*.5-.072),sy*(W/2+.020),wallBase+wallH*.71,.025,.009,hex);
        wood.box("dark",sx*(l*.5-.065),sy*(w*.5+.028),z+.027,.105,.055,.051);
      }
      plate(crate,pallet.id+" / RETURN","CAPTIVE FREIGHT",0,sy*(W*.5+.003),wallBase+wallH*.62,.34,.084,sy);
    }
    for(const sx of [-1,1]){
      const ex=sx*(L*.5-.006),finish=i===1?"orange":"ivory";
      // Two pressed returns stiffen each end wall around a recessed carry handle.
      for(const sy of [-1,1]){
        wood.box(finish,ex,sy*W*.31,wallBase+wallH*.42,.015,.049,wallH*.53);
        wood.box("steel",ex+sx*.004,sy*W*.37,wallBase+wallH*.83,.017,.046,.069);
      }
      wood.box("steel",ex,0,wallBase+wallH*.70,.016,.185,.079);
      wood.box("recess",ex+sx*.009,0,wallBase+wallH*.704,.006,.132,.039);
      wood.box("bright",ex+sx*.012,0,wallBase+wallH*.739,.012,.149,.012);
    }
    for(const sx of [-1,1])for(const sy of [-1,1]){
      // Recessed lifting pockets are inset below the registered load top.
      wood.box("steel",sx*(L*.5-.072),sy*(W*.5-.045),pallet.top_m-.004,.100,.064,.006);
      wood.box("recess",sx*(L*.5-.072),sy*(W*.5-.045),pallet.top_m-.0007,.058,.032,.001);
    }
    wood.finish();
  }
  const alignment=curveSurvey?createSquareRailAlignment(curveSurvey,d.bogies[1]-d.bogies[0]):null;
  const startExtension=d.end-d.stations[0].x_m;
  const pathSamples=[];
  if(alignment){
    const end=alignment.length+curveSurvey.track_end_allowance_m;
    const breaks=[startExtension,...alignment.joins.filter(s=>s>startExtension&&s<end),end];
    pathSamples.push(alignment.at(breaks[0]));
    for(let i=1;i<breaks.length;i++){
      const a=breaks[i-1],b=breaks[i],steps=Math.max(1,Math.ceil((b-a)/.070));
      for(let k=1;k<=steps;k++)pathSamples.push(alignment.at(a+(b-a)*k/steps));
    }
    function sweep(name,finish,lat,width,z,height){
      const path=pathSamples,verts=[],indices=[];
      for(let edge=0;edge<4;edge++){
        const cross=[[lat-width/2,z],[lat+width/2,z],[lat+width/2,z+height],[lat-width/2,z+height]];
        const first=verts.length/3;
        for(const p of path)for(const [offset,level] of [cross[edge],cross[(edge+1)%4]]){
          verts.push(p.x-offset*Math.sin(p.yaw),p.y+offset*Math.cos(p.yaw),level);
        }
        for(let i=0;i<path.length-1;i++){
          const a=first+i*2;indices.push(a,a+1,a+3,a,a+3,a+2);
        }
      }
      const geo=new T.BufferGeometry();geo.setAttribute("position",new T.Float32BufferAttribute(verts,3));
      geo.setIndex(indices);geo.computeVertexNormals();geo.computeBoundingSphere();
      const m=new T.Mesh(geo,mats[finish]);m.name=name;m.castShadow=m.receiveShadow=true;extension.add(m);
    }
    const northEnd=alignment.at(end),buffer=batch(extension);
    for(const side of [-1,1]){
      const lat=side*innerSide;
      sweep("Continuous lower flange","steel",lat,d.beamWidth,d.bottom,flange);
      sweep("Rolled vertical web","paint",lat,d.webWidth,d.running,d.beamTop-d.running);
      sweep("Continuous top flange","paint",lat,d.beamWidth,d.beamTop-d.upperFlange,d.upperFlange);
      sweep("North wheel running strip","bright",lat+side*d.treadOffset,.063,d.running-.001,.001);
      const nx=northEnd.x-lat*Math.sin(northEnd.yaw),ny=northEnd.y+lat*Math.cos(northEnd.yaw);
      buffer.box("orange",nx,ny-.10,d.beamTop+.035,d.beamWidth+.027,.13,.11);
      buffer.box("steel",nx-side*(d.beamWidth*.5+.01),ny-.10,wheelDatum+.01,.035,.12,.20);
      buffer.box("rubber",nx-side*d.treadOffset,ny-.173,wheelDatum,.065,.07,.075);
    }
    const detail=curveSurvey.support_details;
    for(const post of curveSurvey.supports){
      const [cx,cy]=post.column_xy_m,face=alignment.at(post.s_m);
      const z0=detail.underface_m,z1=detail.top_m,nx=-Math.sin(face.yaw),ny=Math.cos(face.yaw);
      buffer.box("dark",cx,cy,.015,...detail.shoe_xy_m,.030);
      buffer.box("paint",cx,cy,(.03+z0)/2,...detail.column_xy_m,z0-.03);
      for(const dx of [-1,1])for(const dy of [-1,1])
        buffer.upright("bright",cx+dx*(detail.shoe_xy_m[0]/2-.022),cy+dy*(detail.shoe_xy_m[1]/2-.026),.042,.023,.023,hex);
      buffer.box("orange",cx-detail.column_xy_m[0]/2+.004,cy,.35,.012,detail.column_xy_m[1]*.80,.33);
      const arm=(ax,ay,bx,by)=>{
        const dx=bx-ax,dy=by-ay,l=Math.hypot(dx,dy),rz=Math.atan2(dy,dx),w=detail.member_width_m;
        for(const z of [z0+.012,z1-.012])buffer.box("edge",(ax+bx)/2,(ay+by)/2,z,l,w,.024,0,0,rz);
        buffer.box("paint",(ax+bx)/2,(ay+by)/2,(z0+z1)/2,l,.034,z1-z0-.048,0,0,rz);
      };
      arm(cx,cy,face.x,face.y);
      const k=detail.crosshead_half_span_m;
      arm(face.x-nx*k,face.y-ny*k,face.x+nx*k,face.y+ny*k);
      for(const side of [-1,1]){
        const bx=face.x+nx*innerSide*side,by=face.y+ny*innerSide*side;
        buffer.box("steel",bx,by,(z0+d.beamTop)/2,.23,.18,z0-d.beamTop,0,0,face.yaw);
      }
    }
    buffer.finish();
  }
  let x=d.stations[0].x_m,y=d.y,yaw=0,speed=0,s=0,curved=false,truckPoses=[];
  function setState(state){
    curved=!!alignment&&state.route_id===curveSurvey.id;
    extension.visible=curved;straightStop.visible=!curved;
    s=curved?state.path_s_m:state.x_m-d.stations[0].x_m;
    if(!Number.isFinite(s))throw Error("A registered rail position is required");
    const solved=curved?alignment.pose(s):null;
    const body=solved?.body||[state.x_m,d.y,0];
    [x,y,yaw]=state.car_pose||body;speed=Number.isFinite(state.v_mps)?state.v_mps:0;
    car.position.set(x,y,0);car.rotation.z=yaw;
    const override=state.bogie_poses;
    truckPoses=d.bogies.map((offset,i)=>{
      const p=solved?.bogies[i]||{x:x+offset,y:d.y,yaw:0,s:s+offset};
      const [bx,by,heading]=override?.[i]||[p.x,p.y,p.yaw];
      const dx=bx-x,dy=by-y;
      bogieGroups[i].position.set(dx*Math.cos(yaw)+dy*Math.sin(yaw),-dx*Math.sin(yaw)+dy*Math.cos(yaw),0);
      bogieGroups[i].rotation.z=heading-yaw;
      return {x:bx,y:by,yaw:heading,s:p.s};
    });
    for(const [i,wheel] of wheels.entries()){
      const m=wheelMounts[i],p=truckPoses[m.bogie];
      // Offset curves travel different distances. A northward left turn spins
      // the outside wheels farther than the inside wheels, including in reverse.
      wheel.rotation.y=(p.s-d.bogies[m.bogie]-m.lateral*p.yaw)/d.radius;
    }
  }
  function setVisible(visible){root.visible=!!visible;}
  function drawPlan(ctx,project,scalePx){
    if(!root.visible)return;
    const pixel=(metres,min)=>Math.max(min,metres*scalePx);
    function polygon(points,color,stroke){
      ctx.beginPath();points.forEach(([px,py],i)=>ctx[i?"lineTo":"moveTo"](...project(px,py)));
      ctx.closePath();ctx.fillStyle=color;ctx.fill();if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=1;ctx.stroke();}
    }
    function box(px,py,w,h,color,stroke){polygon([[px-w/2,py-h/2],[px+w/2,py-h/2],[px+w/2,py+h/2],[px-w/2,py+h/2]],color,stroke);}
    function line(a,b,color,width){ctx.beginPath();ctx.moveTo(...project(...a));ctx.lineTo(...project(...b));ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();}
    ctx.save();ctx.lineJoin="round";
    for(const sy of [-1,1]){
      const y=d.y+sy*innerSide;
      line([d.start,y],[d.end,y],"#273a39",pixel(.16,2.3));line([d.start,y],[d.end,y],"#a8bdb7",pixel(.055,.8));
      if(curved){
        for(const [color,width] of [["#273a39",pixel(.16,2.3)],["#a8bdb7",pixel(.055,.8)]]){
          ctx.beginPath();for(const [i,p] of pathSamples.entries())
            ctx[i?"lineTo":"moveTo"](...project(p.x-sy*innerSide*Math.sin(p.yaw),p.y+sy*innerSide*Math.cos(p.yaw)));
          ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();
        }
      }
    }
    for(const gx of d.portalX)for(const gy of d.postY)box(gx,gy,d.foot[0],d.foot[1],"#59716a","#34433f");
    if(curved)for(const post of curveSurvey.supports)
      box(...post.column_xy_m,...curveSurvey.support_details.shoe_xy_m,"#59716a","#34433f");
    const rotated=(ox,oy,w,h,pose,color,stroke)=>polygon([[-1,-1],[1,-1],[1,1],[-1,1]].map(([a,b])=>{
      const dx=ox+a*w/2,dy=oy+b*h/2;
      return [pose.x+dx*Math.cos(pose.yaw)-dy*Math.sin(pose.yaw),pose.y+dx*Math.sin(pose.yaw)+dy*Math.cos(pose.yaw)];
    }),color,stroke);
    const body={x,y,yaw};
    rotated(0,0,d.length,d.width,body,"#4a7678","#102d32");
    for(const p of d.pallets)rotated(...p.offset_xy_m,...p.size_xy_m,body,
      p===d.pallets[1]?"#d98a49":"#d6d0b6","#625d4f");
    for(const p of truckPoses)for(const sy of [-1,1])rotated(0,sy*outerSide,.49,.085,p,"#273d3d");
    ctx.restore();
  }
  function inspection(){
    const v=new T.Vector3();
    return {visible:root.visible,route_id:curved?curveSurvey.id:"straight",path_s_m:s,car_x_m:x,car_y_m:y,car_yaw_rad:yaw,
      bogie_poses:truckPoses.map(p=>[p.x,p.y,p.yaw]),v_mps:speed,deck_top_m:d.deckTop,car_bottom_m:d.deckBottom,
      wheel_centres_m:wheels.map(w=>w.getWorldPosition(v).toArray()),wheel_angles_rad:wheels.map(w=>w.rotation.y),wheel_radius_m:d.radius,
      wheel_contact_z_m:wheelDatum-d.radius,rail_surface_m:d.running,cargo_centres_xy_m:cargoUnits.map(g=>g.getWorldPosition(v).toArray().slice(0,2)),
      pallet_count:cargoUnits.length,gantry_count:d.portalX.length};
  }
  setState({x_m:x,v_mps:0});
  return {root,track,car,wheels,bogieGroups,cargo,cargoUnits,setState,setVisible,drawPlan,inspection};
}

function createSquareRailAlignment(curve,pivotLength){
  if(curve.schema!=="loadwise-square-rail-curve/1")throw Error("Unregistered rail curve schema");
  let length=0;
  const segments=curve.segments.map(v=>{
    const start=length;
    if(v.kind==="line"){
      const [x,y]=v.start_xy_m,dx=v.end_xy_m[0]-x,dy=v.end_xy_m[1]-y,h=Math.atan2(dy,dx);
      length+=Math.hypot(dx,dy);
      return {start,end:length,point:u=>({x:x+u*Math.cos(h),y:y+u*Math.sin(h),yaw:h})};
    }
    if(v.kind!=="arc"||!(v.radius_m>0))throw Error("Unknown rail segment");
    const [cx,cy]=v.center_xy_m,r=v.radius_m,sign=Math.sign(v.sweep_rad);
    length+=Math.abs(r*v.sweep_rad);
    return {start,end:length,point:u=>{const h=v.start_bearing_rad+sign*u/r;
      return {x:cx+r*Math.cos(h),y:cy+r*Math.sin(h),yaw:h+sign*Math.PI/2};}};
  });
  function at(s){
    const seg=segments.find(v=>s<=v.end)||segments.at(-1);
    return {...seg.point(s-seg.start),s};
  }
  function pose(s){
    // Solve the chord rather than assuming the arc length equals the fixed
    // bogie-pivot spacing. This also covers exactly one bogie inside the bend.
    let lo=pivotLength/2,hi=pivotLength;
    for(let i=0;i<35;i++){
      const u=(lo+hi)/2,rear=at(s-u),front=at(s+u);
      if(Math.hypot(front.x-rear.x,front.y-rear.y)<pivotLength)lo=u;else hi=u;
    }
    const u=(lo+hi)/2,rear=at(s-u),front=at(s+u);
    return {body:[(rear.x+front.x)/2,(rear.y+front.y)/2,Math.atan2(front.y-rear.y,front.x-rear.x)],bogies:[rear,front]};
  }
  return {at,pose,length,joins:segments.map(v=>v.end)};
}

function squareRailOpticalDimensions(survey){
  if(survey?.schema!=="loadwise-square-overhead-rail/1")throw Error("Unknown overhead rail survey");
  const {track:t,car:c,gantries:g,stations}=survey;
  return {start:t.x_m[0],end:t.x_m[1],y:t.center_y_m,gauge:t.gauge_m,beamWidth:t.beam_width_m,
    webWidth:t.beam_web_width_m,bottom:t.beam_bottom_m,running:t.running_surface_m,beamTop:t.beam_top_m,upperFlange:t.upper_flange_thickness_m,
    portalX:g.x_m,postY:g.column_y_m,post:g.column_xy_m,foot:g.shoe_xy_m,crossWidth:g.crossmember_width_m,
    crossBottom:g.crossmember_bottom_m,crossTop:g.crossmember_top_m,length:c.length_m,width:c.width_m,deckBottom:c.bottom_m,deckTop:c.deck_top_m,
    carTop:c.top_m,bogies:c.bogie_center_offsets_x_m,axles:c.axle_offsets_x_m,radius:c.wheel_radius_m,wheelWidth:c.wheel_width_m,
    treadOffset:c.wheel_offset_outboard_m,pallets:c.pallets,stations};
}
