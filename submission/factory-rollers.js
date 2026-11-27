(() => {
'use strict';
function groundFreightWorkshop(T){
  const colors={
    paint:[0x315b5a,.39,.38],lower:[0x283436,.40,.53],steel:[0x91999b,.29,.78],
    bright:[0xb5b7a9,.28,.80],guard:[0x394342,.66,.17],rubber:[0x252a29,.88,.02],
    amber:[0xd48235,.40,.31],ivory:[0xd6d2bc,.49,.20],glass:[0x152b2d,.21,.31],
    white:[0xf1ead6,.29,.12],timber:[0xb4885e,.79,.00],timberEnd:[0xc6a178,.78,.00],board:[0xc6a579,.79,.01],
    fog:[0xbab8a6,.43,.39],container:[0x59686b,.51,.33],graphite:[0x394548,.45,.45],
    cinch:[0xa55025,.73,.07],burnt:[0xb96b37,.35,.37],bronze:[0x95784b,.35,.60],lens:[0x263e4a,.12,.57],
    carton:[0xb99c72,.78,.00],chalk:[0xd6cdae,.86,.00],floor:[0xc9cac0,.86,.01],
    strip:[0xccaa5d,.70,.03],bay:[0x465f56,.79,.02],char:[0x4d5852,.78,.03]
  };
  const mats=Object.fromEntries(Object.entries(colors).map(([k,[color,roughness,metalness]])=>
    [k,new T.MeshStandardMaterial({name:"GF / "+k,color,roughness,metalness})]));
  if(typeof document!=="undefined"){
    const loader=new T.TextureLoader();
    function surface(uri,color=false){
      const map=loader.load(uri);map.wrapS=map.wrapT=T.RepeatWrapping;map.anisotropy=4;
      if(color)map.colorSpace=T.SRGBColorSpace;
      return map;
    }
    const source=document.getElementById("groundFinish");
    if(source){
      const maps=JSON.parse(source.textContent);
      const groups={powder:["paint","fog","ivory","lower","container","graphite","burnt"],brushed:["bright","steel","bronze"],rubber:["rubber","guard"]};
      for(const [finish,keys] of Object.entries(groups)){
        const pair=maps[finish],normal=surface(pair.normal),roughness=surface(pair.roughness);
        for(const k of keys){mats[k].normalMap=normal;mats[k].normalScale.setScalar(finish==="brushed"?.16:.26);mats[k].roughnessMap=roughness;mats[k].roughness=.86;}
      }
    }
    const ply=document.getElementById("groundPlywood");
    if(ply){const wood=surface("data:image/jpeg;base64,"+ply.textContent.trim(),true);
      for(const [k,tint] of [["timber",0xac8c69],["timberEnd",0xd2b997],["board",0xe0c5a2]]){mats[k].map=wood;mats[k].color.setHex(tint);}
    }
  }
  const cube=new T.BoxGeometry(1,1,1),cylinder=new T.CylinderGeometry(.5,.5,1,42),hex=new T.CylinderGeometry(.5,.5,1,6);
  const batches=new Map(),tmp=new T.Object3D(),upright=new T.Euler(Math.PI/2,0,0);
  const group=(parent,name)=>{const g=new T.Group();g.name=name;parent.add(g);return g;};
  function put(parent,key,geo,x,y,z,w,d,h,e){
    if(!batches.has(parent))batches.set(parent,new Map());
    const buckets=batches.get(parent),id=key+geo.uuid;
    if(!buckets.has(id))buckets.set(id,{geometry:geo,mat:mats[key],matrices:[]});
    tmp.position.set(x,y,z);tmp.scale.set(w,d,h);if(e)tmp.rotation.copy(e);else tmp.rotation.set(0,0,0);tmp.updateMatrix();
    buckets.get(id).matrices.push(tmp.matrix.clone());
  }
  const box=(p,k,x,y,z,w,d,h,e)=>put(p,k,cube,x,y,z,w,d,h,e);
  const axle=(p,k,x,y,z,diam,w)=>put(p,k,cylinder,x,y,z,diam,w,diam);
  const post=(p,k,x,y,z,diam,h)=>put(p,k,cylinder,x,y,z,diam,h,diam,upright);
  const bolt=(p,x,y,z,diam,vertical=true)=>put(p,"bright",hex,x,y,z,diam,.007,diam,vertical?upright:null);
  function finish(){
    for(const [p,b] of batches)for(const {geometry,mat,matrices} of b.values()){
      const mesh=new T.InstancedMesh(geometry,mat,matrices.length);mesh.name=mat.name;
      matrices.forEach((m,i)=>mesh.setMatrixAt(i,m));mesh.computeBoundingSphere();mesh.castShadow=mesh.receiveShadow=true;p.add(mesh);
    }
    batches.clear();
  }
  function shell(p,name,key,x,y,z,w,d,h,r){
    const shape=new T.Shape(),a=w/2,b=d/2;
    r=Math.min(r,a*.40,b*.40);
    shape.moveTo(-a+r,-b);shape.lineTo(a-r,-b);shape.quadraticCurveTo(a,-b,a,-b+r);
    shape.lineTo(a,b-r);shape.quadraticCurveTo(a,b,a-r,b);shape.lineTo(-a+r,b);shape.quadraticCurveTo(-a,b,-a,b-r);
    shape.lineTo(-a,-b+r);shape.quadraticCurveTo(-a,-b,-a+r,-b);
    const bevel=Math.min(.008,h*.13);
    const g=new T.ExtrudeGeometry(shape,{depth:h-2*bevel,bevelEnabled:true,bevelSegments:2,bevelSize:bevel,bevelThickness:bevel,curveSegments:5});
    const mesh=new T.Mesh(g,mats[key]);mesh.name=name;mesh.position.set(x,y,z-h/2+bevel);mesh.castShadow=mesh.receiveShadow=true;p.add(mesh);
  }
  // Closed independently chamfered rings. The ring dimensions vary in both
  // horizontal directions, so shoulders, skid and glass have real depth.
  function casting(parent,name,key,levels){
    const verts=[],uvs=[];
    function triangle(a,b,c){verts.push(...a,...b,...c);for(const v of [a,b,c])uvs.push((v[0]+v[1])/.12,v[2]/.12);}
    const rings=levels.map(([z,back,front,width,cb,cf])=>{
      const y=width/2;
      return [[back,-y+cb],[back+cb,-y],[front-cf,-y],[front,-y+cf],[front,y-cf],[front-cf,y],[back+cb,y],[back,y-cb]].map(a=>[...a,z]);
    });
    for(let i=0;i<rings.length-1;i++)for(let j=0;j<8;j++){
      const k=(j+1)%8,A=rings[i],B=rings[i+1];
      triangle(A[j],A[k],B[k]);triangle(A[j],B[k],B[j]);
    }
    for(let j=1;j<7;j++){triangle(rings[0][0],rings[0][j+1],rings[0][j]);triangle(rings.at(-1)[0],rings.at(-1)[j],rings.at(-1)[j+1]);}
    const geo=new T.BufferGeometry();geo.setAttribute("position",new T.Float32BufferAttribute(verts,3));geo.setAttribute("uv",new T.Float32BufferAttribute(uvs,2));geo.computeVertexNormals();
    const mesh=new T.Mesh(geo,mats[key]);mesh.name=name;mesh.castShadow=mesh.receiveShadow=true;parent.add(mesh);return mesh;
  }
  function cheek(parent,name,finish,side,y,depth,shape){
    const geo=new T.ExtrudeGeometry(shape,{depth,bevelEnabled:true,bevelSize:.003,bevelThickness:.003,bevelSegments:2,curveSegments:8});
    geo.rotateX(Math.PI/2);geo.translate(0,side===-1?-y:y+depth,0);
    const mesh=new T.Mesh(geo,mats[finish]);mesh.name=name;mesh.castShadow=mesh.receiveShadow=true;parent.add(mesh);
  }
  function rod(parent,key,a,b,r){
    const v=new T.Vector3(...a),u=new T.Vector3(...b).sub(v),len=u.length();
    const mesh=new T.Mesh(new T.CylinderGeometry(r,r,len,14),mats[key]);mesh.position.copy(v).addScaledVector(u,.5);
    mesh.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),u.normalize());mesh.name="Mounted "+key+" line";mesh.castShadow=true;parent.add(mesh);
  }
  function sign(p,name,text,sub,x,y,z,w,h,facing="floor"){
    if(typeof document==="undefined")return;
    const canvas=document.createElement("canvas");canvas.width=768;canvas.height=160;
    const g=canvas.getContext("2d"),onFloor=facing==="floor";
    g.fillStyle=onFloor?"#546b5d":"#dcd8c5";g.fillRect(0,0,768,160);
    g.fillStyle=onFloor?"#e1d9ba":"#283632";g.textBaseline="top";g.font="bold 73px Arial";g.fillText(text,29,10,700);
    g.fillRect(30,99,696,2);g.font="32px Arial";g.fillText(sub,29,111,704);
    const tex=new T.CanvasTexture(canvas);tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=4;
    const mesh=new T.Mesh(new T.PlaneGeometry(w,h),new T.MeshStandardMaterial({map:tex,roughness:.73,metalness:.05}));
    mesh.name=name;mesh.position.set(x,y,z);if(!onFloor){mesh.rotation.set(Math.PI/2,0,facing==="east"?Math.PI/2:facing==="west"?-Math.PI/2:facing==="north"?Math.PI:0,"ZXY");}p.add(mesh);
  }
  function horizontal(p,name,mat,x0,x1,y0,y1,z){
    const g=new T.PlaneGeometry(x1-x0,y1-y0),position=g.attributes.position,uv=g.attributes.uv;
    for(let i=0;i<position.count;i++)uv.setXY(i,(position.getX(i)+(x0+x1)/2)/3,(position.getY(i)+(y0+y1)/2)/3);
    const mesh=new T.Mesh(g,mat);mesh.name=name;mesh.position.set((x0+x1)/2,(y0+y1)/2,z);mesh.receiveShadow=true;p.add(mesh);return mesh;
  }
  function floorTexture(){
    const floor=mats.floor;
    if(typeof document==="undefined")return floor;
    const load=(id,isColor)=>{const bytes=document.getElementById(id)?.textContent.trim();if(!bytes)return null;
      const t=new T.TextureLoader().load("data:image/jpeg;base64,"+bytes);t.wrapS=t.wrapT=T.RepeatWrapping;t.anisotropy=4;
      if(isColor)t.colorSpace=T.SRGBColorSpace;return t;};
    floor.map=load("groundAlbedo",true);floor.normalMap=load("groundNormal",false);floor.normalScale.set(.17,.17);
    // The photographed aggregate remains visible beneath a neutral sealed
    // shop-floor finish, much as the walkable coating softens the coarse grain.
    if(floor.map)floor.onBeforeCompile=shader=>{
      shader.fragmentShader=shader.fragmentShader.replace("#include <map_fragment>",
        "#include <map_fragment>\nfloat gfl=dot(diffuseColor.rgb,vec3(.2126,.7152,.0722));diffuseColor.rgb=vec3(.24,.258,.25)*.70+gfl*vec3(.29,.30,.29);");
    };
    return floor;
  }
  return {mats,group,box,axle,post,bolt,shell,casting,cheek,rod,finish,sign,horizontal,floorTexture};
}

function createTruck(T,parent,v){
      const kit=groundFreightWorkshop(T),{group,box,axle,bolt,sign}=kit;
      const body=group(parent,"PT1 / ground feeder"),fork=group(body,"Through-pocket forks"),f=v.fork;
      const headBack=-v.length_m*.5,headFront=f.heel_x_m-.037,headLength=headFront-headBack;
  const cx=(headBack+headFront)/2,bodyW=v.width_m,gr=.085;
  const {casting,cheek,rod}=kit;
  const wheelX=cx-.106,head=group(body,"Cast service head / segmented body");
  // A graphite keel leaves the two drive wheels open from both sides.
  casting(head,"Subframe keel","lower",[[.106,-.827,-.144,.624,.060,.030],[.127,-.864,-.117,.687,.071,.032],
    [.245,-.866,-.101,.700,.089,.034],[.257,-.814,-.103,.663,.058,.030]]);
  casting(head,"Chamfered battery cradle","paint",[[.191,-.839,-.125,.717,.068,.049],[.220,-.892,-.094,.817,.091,.041],
    [.417,-.904,-.103,.857,.089,.043],[.469,-.854,-.125,.846,.071,.044],[.482,-.821,-.132,.781,.062,.044]]);
  casting(head,"Recessed wraparound scanner belt","glass",[[.451,-.854,-.152,.749,.057,.052],[.467,-.897,-.148,.848,.097,.048],
    [.516,-.907,-.137,.854,.097,.042],[.531,-.854,-.130,.821,.071,.048]]);
  casting(head,"Sloping pearl upper armature","ivory",[[.508,-.880,-.146,.848,.075,.044],[.523,-.916,-.135,.892,.110,.042],
    [.552,-.912,-.131,.911,.107,.046],[.614,-.843,-.154,.876,.100,.058],
    [.670,-.690,-.171,.750,.071,.080],[.675,-.659,-.190,.703,.068,.061]]);
  casting(head,"Floating graphite hatch seal","guard",[[.666,-.677,-.187,.649,.042,.052],[.681,-.673,-.181,.654,.045,.053]]);
  casting(head,"Cast satin equipment hatch","paint",[[.680,-.671,-.183,.650,.046,.052],[.697,-.669,-.184,.647,.054,.051],
    [.712,-.635,-.204,.604,.062,.066]]);
  for(const side of [-1,1]){
    // The profile is cut away over the true drive tyre and around a recessed
    // vertical cooling aperture. Separate ribs taper back to the cast shoulder.
    const profile=new T.Shape();
    profile.moveTo(-.875,.218);profile.lineTo(-.830,.164);profile.lineTo(wheelX-.102,.144);
    profile.quadraticCurveTo(wheelX-.088,.188,wheelX-.040,.195);profile.quadraticCurveTo(wheelX+.063,.214,wheelX+.105,.157);
    profile.lineTo(-.223,.166);profile.lineTo(-.115,.236);profile.lineTo(-.120,.420);profile.lineTo(-.189,.482);
    profile.lineTo(-.664,.473);profile.lineTo(-.860,.390);profile.closePath();
    const hole=new T.Path();hole.moveTo(-.558,.280);hole.lineTo(-.553,.332);hole.lineTo(-.348,.367);hole.lineTo(-.327,.352);hole.lineTo(-.345,.282);hole.closePath();profile.holes.push(hole);
    cheek(head,"Wheel-arch service cheek", "graphite",side,.426,.039,profile);
    const backing=new T.Shape();backing.moveTo(-.577,.266);backing.lineTo(-.571,.356);backing.lineTo(-.325,.389);backing.lineTo(-.302,.348);backing.lineTo(-.319,.270);backing.closePath();
    cheek(head,"Cooling plenum", "guard",side,.422,.005,backing);
    for(let j=0;j<6;j++)box(head,"steel",-.523+j*.031,side*.438,.310+j*.002,.010,.011,.052,new T.Euler(0,.30,0));
    for(const [x,z] of [[-.817,.287],[-.695,.424],[-.208,.432],[-.171,.244]])bolt(head,x,side*.465,z,.021,false);
    const lip=new T.Shape();lip.moveTo(-.859,.402);lip.lineTo(-.692,.477);lip.lineTo(-.189,.489);
    lip.lineTo(-.154,.515);lip.lineTo(-.660,.520);lip.lineTo(-.854,.439);lip.closePath();
    cheek(head,"Matching swept body reveal","burnt",side,.432,.021,lip);
    const bumper=new T.Shape();bumper.moveTo(-.914,.155);bumper.lineTo(-.900,.214);bumper.lineTo(-.800,.236);
    bumper.lineTo(-.747,.188);bumper.lineTo(-.764,.142);bumper.lineTo(-.866,.130);bumper.closePath();
    cheek(head,"Replaceable corner impact shoe","guard",side,.403,.048,bumper);
    box(head,"paint",-.822,side*.451,.175,.098,.013,.024,new T.Euler(0,-.13,0));
    const tower=new T.Shape();tower.moveTo(-.284,.295);tower.lineTo(-.119,.252);tower.lineTo(-.064,.302);tower.lineTo(-.058,.804);
    tower.quadraticCurveTo(-.059,.864,-.108,.897);tower.lineTo(-.156,.910);tower.lineTo(-.207,.880);tower.lineTo(-.192,.736);tower.closePath();
    const lightening=new T.Path();lightening.moveTo(-.175,.708);lightening.lineTo(-.153,.827);lightening.lineTo(-.109,.830);lightening.lineTo(-.094,.690);
    lightening.lineTo(-.104,.559);lightening.lineTo(-.141,.541);lightening.closePath();tower.holes.push(lightening);
    cheek(head,"Split lift guide / bearing opening","ivory",side,.244,.091,tower);
    box(head,"steel",-.081,side*.222,.588,.039,.037,.576);
    box(head,"lower",-.111,side*.216,.535,.021,.030,.492);
    rod(head,"bright",[-.208,side*.160,.494],[-.153,side*.164,.797],.015);
    rod(head,"graphite",[-.218,side*.160,.409],[-.186,side*.162,.617],.025);
    const axis=group(head,"Mounted trunnion hub");axis.position.set(-.143,side*.335,.823);
    axle(axis,"graphite",0,0,0,.104,.022);axle(axis,"steel",0,side*.014,0,.066,.013);bolt(axis,0,side*.021,0,.026,false);
    for(const y of [.145,.252])bolt(head,-.578,side*y,.713,.019);
    box(head,"graphite",-.325,side*.256,.718,.097,.035,.008);box(head,"steel",-.325,side*.256,.722,.071,.020,.007);
  }
  box(head,"lower",-.129,0,.836,.089,.515,.085);
  box(head,"graphite",-.118,0,.898,.093,.480,.057);
  sign(head,"Service asset registration","GF 01","E–F  /  MATERIAL HANDLING",-.308,-.470,.412,.216,.045,"south");
  // The crown overhang shades the band. Lenses have concentric recesses and
  // separate glass/metal surfaces; all components remain within the hull.
  const eye=group(head,"Inset duplex service cassette");eye.position.set(-.901,0,.485);eye.rotation.z=Math.PI/2;
  for(const y of [-.128,.128]){
    axle(eye,"guard",y,0,0,.097,.024);axle(eye,"steel",y,.007,0,.077,.019);
    axle(eye,"lower",y,.013,0,.064,.015);axle(eye,"lens",y,.018,0,.049,.008);axle(eye,"bright",y+.009,.020,.010,.009,.004);
  }
  for(const y of [-.265,.265]){
    box(head,"fog",-.904,y,.500,.012,.114,.030);box(head,"white",-.910,y,.503,.007,.095,.012);
  }
  rod(head,"guard",[-.15,.185,.782],[-.224,.178,.777],.012);
  rod(head,"guard",[-.224,.178,.777],[-.266,.165,.724],.012);
  rod(head,"guard",[-.266,.165,.724],[-.291,.128,.697],.012);
  const forkL=f.length_m,forkTop=f.lowered_top_m,datum=f.heel_x_m,fw=f.width_m,thick=f.thickness_m;
  const wheelAxes=[],links=[];
  function rolling(parent,name,x,y,r,width,side,driven){
    const h=group(parent,name);h.position.set(x,y,r);wheelAxes.push({group:h,x,y,r});
    axle(h,"rubber",0,0,0,r*2,width);
    axle(h,"lower",0,side*(width/2-.004),0,r*1.51,.010);
    axle(h,"steel",0,side*(width/2+.001),0,r*.86,.008);
    for(let j=0;j<4;j++)bolt(h,Math.sin(j*Math.PI/2)*r*.54,side*(width/2+.012),Math.cos(j*Math.PI/2)*r*.54,r*.14,false);
    if(driven){
      const wall=new T.Mesh(new T.TorusGeometry(r*.794,r*.138,8,44),kit.mats.rubber);wall.name="Moulded tyre bead";
      wall.position.y=side*(width*.5-.001);wall.rotation.x=Math.PI/2;wall.castShadow=true;h.add(wall);
      axle(h,"graphite",0,side*(width*.5+.005),0,r*1.29,.014);
      axle(h,"bronze",0,side*(width*.5+.012),0,r*.84,.013);
      axle(h,"steel",0,side*(width*.5+.016),0,r*.46,.011);
      for(let j=0;j<6;j++){const a=j*Math.PI/3;bolt(h,Math.sin(a)*r*.47,side*(width*.5+.018),Math.cos(a)*r*.47,.013,false);}
    }
    if(driven)for(let j=0;j<16;j++){
      const a=j*Math.PI/8;box(h,"guard",Math.sin(a)*(r-.0048),side*width*.07,Math.cos(a)*(r-.0048),.017,width*.78,.006,new T.Euler(0,a,0));
    }
  }
  for(const side of [-1,1])rolling(body,"Power wheel "+side,cx-.106,side*(bodyW*.5-.082),gr,.119,side,true);
  for(const cy of f.center_y_m){
    const signY=cy<0?-1:1,rollerX=datum+forkL*.777;
    const deckBegin=datum,wellBegin=rollerX-.074,tip=datum+forkL;
    box(fork,"amber",(deckBegin+wellBegin)/2,cy,-thick/2,wellBegin-deckBegin,fw,thick);
    for(const edge of [-1,1])box(fork,"amber",(wellBegin+tip)/2,cy+edge*(fw/2-.008),-thick/2,tip-wellBegin,.016,thick);
    box(fork,"steel",tip-.051,cy,-thick*.48,.102,fw-.024,thick*.87);
    box(fork,"lower",datum+.007,cy,.110,.067,fw-.011,.268);
    box(fork,"steel",datum+.012,cy,.239,.071,fw-.022,.022);
    axle(fork,"graphite",datum-.002,cy,.162,.087,fw+.014);
    axle(fork,"bright",datum-.002,cy+signY*(fw*.5+.006),.162,.051,.013);
    box(fork,"bright",datum+forkL*.35,cy+signY*(fw/2-.004),-.034,forkL*.44,.008,.012);
    for(const x of [datum+.087,tip-.075])bolt(fork,x,cy,-.003,.017);
    // Painted cartridge with an open wheel pocket. The roller stays at floor level.
    rolling(body,"Fork load roller "+signY,rollerX,cy,.0325,fw-.058,signY,false);
    for(const edge of [-1,1]){
      const linkage=new T.Mesh(new T.BoxGeometry(.018,.012,1),kit.mats.steel);linkage.name="Roller carrier arm";linkage.castShadow=true;body.add(linkage);
      links.push({object:linkage,x:rollerX,y:cy+edge*(fw*.5-.018)});
    }
  }
kit.finish();return {body,pose(state){
      body.position.set(state.x_m,state.y_m,0);body.rotation.z=state.yaw_rad;
      const tine=state.fork_top_m;fork.position.z=tine;
        const u=new T.Vector3(0,0,1);
    for(const a of links){
      const lo=new T.Vector3(a.x,a.y,.0325),hi=new T.Vector3(a.x+.040,a.y,tine-.021),delta=hi.clone().sub(lo);
      a.object.position.copy(lo).addScaledVector(delta,.5);a.object.scale.z=delta.length();a.object.quaternion.setFromUnitVectors(u,delta.normalize());
    }
}};}
/* Parked RT1, West receiving berth. Local, deterministic engineering study.
 * The feeder, station datum, and railcar use their respective source models.
 * The powered, flush roller zones and retractable restraints are a proposed
 * deck retrofit. Their motion here is kinematic, with no live command output. */
"use strict";

function railLoadingLayout({rail, feeder, berth}) {
  const car = rail.car, west = rail.stations.find(station => station.id === "west");
  const [inletX, inletY, floor] = berth.initial_xyz_m;
  const [entryX, entryY, deck] = berth.landing_xyz_m;
  const fork = feeder.vehicle.fork, load = feeder.load;
  const near = (a, b) => Math.abs(a - b) < 1e-7;
  const slots = car.pallets.map(slot => ({
    ...slot, x_m:west.x_m + slot.offset_xy_m[0], y_m:west.y_m + slot.offset_xy_m[1]
  })).sort((a, b) => a.x_m - b.x_m);
  if (!near(floor, 0) || slots.length !== 3 || !near(slots[0].x_m, entryX) ||
      !near(deck, car.deck_top_m) || !near(inletY, entryY) || inletX >= entryX ||
      !slots.every(slot => near(slot.y_m, entryY) &&
        near(slot.size_xy_m[0], load.size_m[1]) && near(slot.size_xy_m[1], load.size_m[0])) ||
      !near(load.mass_kg, berth.gross_pallet_mass_kg))
    throw Error("West inlet, handling unit and deck geometry do not match the registered models.");
  // Defaults are dimensions of the archived freight-berth SDF, checked by the CPU gate.
  const fixture = berth.fixture_geometry ?? {
    lift_size_xy_m:[1.28, 1.06], pusher_center_offset_x_m:-0.645, pusher_length_m:0.06
  };
  const [plateLength, plateWidth] = fixture.lift_size_xy_m;
  const palletLength = load.size_m[1], palletWidth = load.size_m[0];
  const pusherTakeup = -palletLength/2 - fixture.pusher_center_offset_x_m - fixture.pusher_length_m/2;
  const deckGap = west.x_m - car.length_m/2 - (inletX + plateLength/2);
  const rollerPitch = 0.045; // Proposed close-pitch zones support the 105 mm-wide runners.
  if (deckGap < 0 || deckGap + rollerPitch >= load.runner_width_m || pusherTakeup < 0 ||
      palletLength > plateLength || palletWidth > plateWidth ||
      slots.some((slot, i) => i > 0 && slot.x_m - slots[i-1].x_m < palletLength - 1e-7))
    throw Error("West lift and roller deck cannot support the specified pallet geometry.");
  const dockY = inletY - load.offset_xy_m[0];
  // Clear the entire truck envelope south of the lift before raising the table.
  const homeY = inletY - plateWidth/2 - feeder.vehicle.length_m/2 - 0.30;
  if (fork.lowered_top_m >= load.entry_top_m || !near(fork.raised_top_m - load.entry_top_m, load.transport_bottom_m) ||
      !near(fork.heel_x_m + fork.length_m/2, load.offset_xy_m[0]) ||
      fork.center_y_m.some(tine => load.runner_center_y_m.some(runner =>
        2*Math.abs(tine - runner) <= fork.width_m + load.runner_width_m)))
    throw Error("The feeder forks do not fit the West pallet or its floor pickup height.");
  return {
    car, slots, fork, load, feeder_vehicle:feeder.vehicle, feeder_control:feeder.control,
    feeder_id:"PT1", berth_id:"west", shuttle_id:"RT1", source_run_id:berth.run_id,
    west_x_m:west.x_m, inlet_x_m:inletX, inlet_y_m:inletY, entry_x_m:entryX, deck_top_m:deck,
    home_y_m:homeY, dock_y_m:dockY, lift_size_xy_m:[plateLength, plateWidth],
    pusher_takeup_m:pusherTakeup, pusher_offset_x_m:fixture.pusher_center_offset_x_m,
    pusher_length_m:fixture.pusher_length_m, deck_gap_m:deckGap, roller_pitch_m:rollerPitch,
    roller_max_speed_mps:0.30, roller_acceleration_mps2:0.25
  };
}

// Symmetric, bounded acceleration, cruise and braking. Every leg starts and ends at rest.
function railLoadingStroke(distance, maxSpeed, acceleration) {
  const length = Math.abs(distance), sign = Math.sign(distance);
  const speed = Math.min(maxSpeed, Math.sqrt(length * acceleration));
  if (!speed) throw Error("A handling stroke must have positive length, speed and acceleration.");
  const rampTime = speed/acceleration, duration = length/speed + rampTime;
  function sample(time) {
    const t = Math.min(duration, Math.max(0, time));
    if (t === duration) return {position:distance, speed:0};
    if (t <= rampTime) return {position:sign*acceleration*t*t/2, speed:sign*acceleration*t};
    if (t <= duration - rampTime) return {position:sign*speed*(t-rampTime/2), speed:sign*speed};
    const remaining = duration-t;
    return {position:sign*(length-acceleration*remaining*remaining/2), speed:sign*acceleration*remaining};
  }
  return {duration, sample};
}

function createRailLoadingSequence(inputs) {
  const g = railLoadingLayout(inputs), epsilon = 1e-7;
  const {fork, load} = g;
  const liftTop = g.deck_top_m, landingStroke = g.entry_x_m - g.inlet_x_m;
  const fullStroke = landingStroke + g.pusher_takeup_m;
  let manifest = [], legs = [], elapsed = 0, duration = 0, status = "idle";

  function plan(orders) {
    if (!Array.isArray(orders) || !orders.length || orders.length > g.slots.length)
      throw Error("Assign one to three distinct pallet units before starting.");
    const ids = new Set(), bays = new Set();
    const ordered = orders.map(item => {
      const bay = g.slots.find(slot => slot.id === item.slot_id);
      if (!bay || bays.has(bay.id) || typeof item.unit_id !== "string" ||
          !item.unit_id.trim() || ids.has(item.unit_id))
        throw Error("Each handling unit and registered bay must be assigned exactly once.");
      const mass = item.mass_kg;
      if (!Number.isFinite(mass) || mass <= 0 || mass > Math.min(load.mass_kg, bay.design_loaded_kg))
        throw Error("Gross mass exceeds a bay or feeder allowance, or is missing.");
      const size = item.size_xy_m ?? bay.size_xy_m;
      const height = item.height_m ?? load.size_m[2];
      if (!Array.isArray(size) || size.length !== 2 ||
          !size.every((n, i) => Number.isFinite(n) && Math.abs(n - bay.size_xy_m[i]) <= epsilon) ||
          !Number.isFinite(height) || height <= load.entry_top_m || height > bay.top_m-liftTop+epsilon ||
          (item.pallet_interface != null && item.pallet_interface !== "west-through-pockets"))
        throw Error("A compatible pallet footprint, pocket interface and load height are required.");
      const cargo = item.cargo_size_m;
      if (cargo != null && (!Array.isArray(cargo) || cargo.length!==3 ||
          !cargo.every(n=>Number.isFinite(n) && n>0) || cargo[0]>size[0]+epsilon || cargo[1]>size[1]+epsilon ||
          !Number.isFinite(inputs.board_top_m) || Math.abs(inputs.board_top_m+cargo[2]-height)>epsilon))
        throw Error("Carton dimensions must fit the pallet and measured board-to-load-height relationship.");
      ids.add(item.unit_id); bays.add(bay.id);
      return {slot_id:bay.id, unit_id:item.unit_id, mass_kg:mass, size_xy_m:[...size],
        cargo_size_m:cargo ? [...cargo] : null, height_m:height, destination_x_m:bay.x_m};
    }).sort((a, b) => b.destination_x_m - a.destination_x_m);
    if (ordered.reduce((sum, item) => sum+item.mass_kg, 0) > g.car.design_payload_limit_kg)
      throw Error("Gross payload exceeds the shuttle design allowance.");
    return ordered;
  }

  function start(orders, guards = {}) {
    if (status !== "idle") throw Error("Reset this handling sequence before replacing its manifest.");
    if ((guards.at_berth ?? "west") !== "west" || guards.parked === false ||
        guards.deck_locked === false || guards.empty_deck === false)
      throw Error("Loading requires an empty, stationary, locked shuttle at West.");
    const ordered = plan(orders), timeline = [];
    const alreadySecured = guards.secured_pallets ?? [];
    if (alreadySecured.length) {
      const combined = plan([...alreadySecured, ...orders]);
      if (!alreadySecured.every((row, i) => combined[i].unit_id === row.unit_id))
        throw Error("Load the furthest empty position first; the path to this position is occupied.");
    }
    if (guards.feeder_arrives_loaded && ordered.length !== 1)
      throw Error("PT1 can arrive with exactly one pallet.");
    let end = 0;
    function leg(i, phase, stroke) {
      const startTime = end;
      end += stroke.duration;
      timeline.push({i, phase, start:startTime, end, stroke});
    }
    for (const [i, item] of ordered.entries()) {
      const stroke = (phase, distance, speed, acceleration) =>
        leg(i, phase, railLoadingStroke(distance, speed, acceleration));
      // The low feeder retrieves one externally staged unit at the local workcell boundary.
      if (!guards.feeder_arrives_loaded) stroke("pick_up", fork.raised_top_m-fork.lowered_top_m, 0.10, 0.15);
      const drive = Math.min(0.55, g.feeder_control.max_speed_mps);
      const accel = Math.min(0.40, g.feeder_control.acceleration_mps2, g.feeder_control.service_brake_mps2);
      stroke("approach", g.dock_y_m-g.home_y_m, drive, accel);
      stroke("set_down", fork.lowered_top_m-fork.raised_top_m, 0.10, 0.15);
      stroke("withdraw", g.home_y_m-g.dock_y_m, drive, accel);
      stroke("raise_lift", liftTop, 0.40, 0.30);
      stroke("feed", fullStroke, 0.35, 0.30);
      stroke("retract_pusher", -fullStroke, 0.35, 0.30);
      const indexTravel = item.destination_x_m-g.entry_x_m;
      if (indexTravel > epsilon) stroke("index_deck", indexTravel, g.roller_max_speed_mps, g.roller_acceleration_mps2);
      // Model restraint engagement as an explicit dwell after the roller has stopped.
      leg(i, "capture", {duration:0.75, sample:() => ({position:0, speed:0})});
      stroke("lower_lift", -liftTop, 0.40, 0.30);
    }
    manifest = ordered; legs = timeline; duration = end; elapsed = 0; status = "running";
    return snapshot();
  }

  function snapshot() {
    const leg = legs.find(step => elapsed < step.end);
    const phase = leg?.phase ?? (manifest.length ? "complete" : "idle");
    const i = leg?.i ?? manifest.length;
    const active = manifest[i];
    const motion = leg?.stroke.sample(elapsed - leg.start) ?? {position:0, speed:0};
    let truckY=g.home_y_m, forkTop=fork.lowered_top_m, top=0, push=0, rollerSpeed=0;
    let x=g.inlet_x_m, y=g.home_y_m+load.offset_xy_m[0], bottom=0, support="inbound";
    switch (phase) {
      case "pick_up":
        forkTop += motion.position;
        bottom = Math.max(0, forkTop-load.entry_top_m);
        support = bottom > 0 ? "feeder" : "inbound"; break;
      case "approach":
        truckY += motion.position; forkTop = fork.raised_top_m;
        y = truckY + load.offset_xy_m[0]; bottom = load.transport_bottom_m; support = "feeder"; break;
      case "set_down":
        truckY = g.dock_y_m; forkTop = fork.raised_top_m+motion.position;
        y = g.inlet_y_m; bottom = Math.max(0, forkTop-load.entry_top_m);
        support = bottom > 0 ? "feeder" : "lift"; break;
      case "withdraw":
        truckY = g.dock_y_m+motion.position; y=g.inlet_y_m; support="lift"; break;
      case "raise_lift":
        top=motion.position; y=g.inlet_y_m; bottom=top; support="lift"; break;
      case "feed":
        top=liftTop; push=motion.position; y=g.inlet_y_m; bottom=top;
        x += Math.max(0,push-g.pusher_takeup_m);
        if (x+active.size_xy_m[0]/2 <= g.west_x_m-g.car.length_m/2) support="lift";
        else if (x-active.size_xy_m[0]/2 < g.inlet_x_m+g.lift_size_xy_m[0]/2) support="transfer";
        else support="deck";
        break;
      case "retract_pusher":
        top=liftTop; push=fullStroke+motion.position; y=g.inlet_y_m; x=g.entry_x_m; bottom=liftTop; support="deck"; break;
      case "index_deck":
        top=liftTop; x=g.entry_x_m+motion.position; y=g.inlet_y_m;
        bottom=liftTop; support="rollers"; rollerSpeed=motion.speed; break;
      case "capture":
      case "lower_lift":
        top=phase === "capture" ? liftTop : liftTop+motion.position;
        x=active.destination_x_m; y=g.inlet_y_m; bottom=liftTop; support="deck"; break;
    }
    let securedMass = 0, securedCount = 0;
    const pallets = manifest.map((item, index) => {
      const secured = index < i || (index === i && phase === "lower_lift");
      if (secured) {securedCount++; securedMass += item.mass_kg;}
      const position = secured ? [item.destination_x_m,g.inlet_y_m,liftTop,"deck"] :
        index === i ? [x,y,bottom,support] : [null,null,null,"upstream"];
      return {...item, size_xy_m:[...item.size_xy_m], cargo_size_m:item.cargo_size_m?.slice() ?? null,
        secured, x_m:position[0], y_m:position[1],
        bottom_m:position[2], support:position[3]};
    });
    return {status, phase, elapsed_s:elapsed, duration_s:duration, phase_elapsed_s:leg ? elapsed-leg.start : 0,
      phase_duration_s:leg ? leg.end-leg.start : 0, active_unit_id:active?.unit_id ?? null,
      active_slot_id:active?.slot_id ?? null, secured_count:securedCount, secured_mass_kg:securedMass,
      planned_mass_kg:manifest.reduce((mass, item) => mass+item.mass_kg, 0),
      remaining_capacity_kg:g.car.design_payload_limit_kg-securedMass,
      feeder:{id:g.feeder_id,x_m:g.inlet_x_m,y_m:truckY,yaw_rad:Math.PI/2,fork_top_m:forkTop},
      lift:{x_m:g.inlet_x_m,y_m:g.inlet_y_m,top_m:top},pusher:{stroke_m:push},
      roller_speed_mps:rollerSpeed, shuttle:{id:g.shuttle_id,x_m:g.west_x_m,y_m:g.inlet_y_m,yaw_rad:0},
      pallets};
  }

  function advance(seconds) {
    if (!Number.isFinite(seconds) || seconds < 0) throw RangeError("Use a finite, nonnegative time step.");
    if (status === "running") {
      elapsed = Math.min(duration, elapsed+seconds);
      if (elapsed === duration) status = "complete";
    }
    return snapshot();
  }
  function reset() {
    manifest=[]; legs=[]; elapsed=0; duration=0; status="idle"; return snapshot();
  }
  function pause() {if (status === "running") status="paused"; return snapshot();}
  function resume() {if (status === "paused") status="running"; return snapshot();}
  return {start, advance, pause, resume, reset, snapshot};
}

/* West receiving berth. A metre-scale engineering cutaway drawn from the load-plan
   snapshot. The near rail and near hangers are sectioned away to reveal the freight. */
function mountRailLoadingVisual(container, spec) {
  const rail = spec.rail || spec;
  const car = rail.car;
  const station = rail.stations.find(item => item.id === "west");
  const vehicle = (spec.ground || spec.feeder)?.vehicle;
  const fork = vehicle?.fork;
  const fixture = spec.berth?.fixture_geometry;
  const [plateLength, plateWidth] = fixture?.lift_size_xy_m || [1.28, 1.06];
  const figure = document.createElement("figure");
  figure.className = "rail-cut";
  figure.innerHTML = `<div class="rail-cut-bar"><b>West loading berth</b>
    <span role="group" aria-label="Loading diagram view"><button type="button" aria-pressed="true">Cutaway</button><button type="button" aria-pressed="false">Plan</button></span></div>
    <canvas role="img" aria-label="Feeder, loading table and shuttle"></canvas>
    <figcaption><span class="rail-cut-feed"></span><span class="rail-cut-support"></span></figcaption>`;
  container.append(figure);
  const canvas = figure.querySelector("canvas");
  const ctx = canvas.getContext("2d");
  const buttons = [...figure.querySelectorAll("button")];
  const feedText = figure.querySelector(".rail-cut-feed"), supportText = figure.querySelector(".rail-cut-support");
  let state, plan = false, frame = 0, disposed = false;
  const shades = new Map();
  function tint(hex, gain) {
    const key = hex + gain;
    if (!shades.has(key)) {
      const color = parseInt(hex.slice(1), 16);
      const rgb = [16, 8, 0].map(s => Math.min(255, Math.round(((color >> s) & 255) * gain)));
      shades.set(key, "rgb(" + rgb.join(",") + ")");
    }
    return shades.get(key);
  }
  function render() {
    frame = 0;
    if (!state || !ctx || disposed) return;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(w*dpr) || canvas.height !== Math.round(h*dpr)) {
      canvas.width = Math.round(w*dpr); canvas.height = Math.round(h*dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const baseX = state.lift.x_m, baseY = state.lift.y_m;
    const vehicleX = state.feeder.x_m - baseX, vehicleY = state.feeder.y_m - baseY;
    const deckX = state.shuttle.x_m - baseX, deckY = state.shuttle.y_m - baseY;
    const top = car.deck_top_m, halfL = car.length_m / 2, halfW = car.width_m / 2;
    const westX = station.x_m - baseX;
    const railMin = rail.track.x_m[0] - baseX, railMax = westX + halfL + .33;
    const heading = state.feeder.yaw_rad, cs = Math.cos(heading), sn = Math.sin(heading);
    const scene = [], labels = [];
    const unscaled = ([x,y,z]) => plan ? [x,-y] : [.943*x-.332*y,-.16*x-.455*y-.876*z];
    const depth = ([x,y,z]) => plan ? z : -.291*x-.826*y+.484*z;
    // Fixed framing preserves the visual scale while the AGV moves and the lift rises.
    const yStart = -(plateWidth/2 + (vehicle?.length_m || 1.85)/2 + .30);
    const bounds = [[-1.1,1.2,3.5], [railMax,1.1,4.05], [railMax,-1.1,0], [-.8,yStart-1,0], [railMin,1.1,4.05]];
    const coords = bounds.map(unscaled);
    const left = Math.min(...coords.map(p=>p[0])), right = Math.max(...coords.map(p=>p[0]));
    const north = Math.min(...coords.map(p=>p[1])), south = Math.max(...coords.map(p=>p[1]));
    const mx = w < 400 ? 15 : 25, my = w < 400 ? 12 : 16;
    const scale = Math.min((w-mx*2)/(right-left),(h-my*2)/(south-north));
    const ox = (w-scale*(left+right))/2, oy = (h-scale*(north+south))/2;
    const project = p => { const a=unscaled(p); return [ox+scale*a[0],oy+scale*a[1]]; };
    function path(points) {
      ctx.beginPath();
      for (let i=0;i<points.length;i++) {
        const p=project(points[i]); if(i) ctx.lineTo(...p); else ctx.moveTo(...p);
      }
    }
    function line(points, color, width=1, dash=[]) {
      path(points); ctx.strokeStyle=color; ctx.lineWidth=width; ctx.setLineDash(dash);ctx.stroke();ctx.setLineDash([]);
    }
    function flat(points, color) {path(points);ctx.closePath();ctx.fillStyle=color;ctx.fill();}
    function face(points, color) {
      scene.push({points,color,d:points.reduce((sum,p)=>sum+depth(p),0)/points.length});
    }
    function box(x,y,z,dx,dy,dz,color,yaw=0) {
      const c=Math.cos(yaw), s=Math.sin(yaw);
      const points=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([a,b])=>[x+(a*dx*c-b*dy*s)/2,y+(a*dx*s+b*dy*c)/2,z]);
      const up=points.map(([a,b])=>[a,b,z+dz]);
      face(up,tint(color,1.08));
      if (plan) return;
      for(let i=0;i<4;i++) {
        const j=(i+1)%4, ex=points[j][0]-points[i][0], ey=points[j][1]-points[i][1];
        if(-ey*.332+ex*.943>1e-6) face([points[i],points[j],up[j],up[i]],tint(color,.81-.13*ey/Math.hypot(ex,ey)));
      }
    }
    function label(p,text,color,dy=0,dx=0) {labels.push({p,text,color,dy,dx});}
    const background=ctx.createLinearGradient(0,0,w,h);
    background.addColorStop(0,"#15272c"); background.addColorStop(.52,"#223a40");background.addColorStop(1,"#13262b");
    ctx.fillStyle=background;ctx.fillRect(0,0,w,h);
    const floor=(a,b,c,d,color)=>flat([[a,b,0],[c,b,0],[c,d,0],[a,d,0]],color);
    floor(-1.08,yStart-.95,1.04,.62,"#31474a");
    floor(.84,-.97,railMax,.97,"#293e42");
    for(let x=-4;x<12;x++) line([[x,-9,0],[x,7,0]],"rgba(148,183,183,.12)",.8);
    for(let y=-8;y<8;y++) line([[-4,y,0],[12,y,0]],"rgba(148,183,183,.12)",.8);
    for(const side of [-1,1]) line([[side*.76,yStart-.45,0],[side*.76,-.82,0]],"#81948b",1,[5,5]);
    const shadow=(x,y,dx,dy)=>floor(x-dx/2,y-dy/2,x+dx/2,y+dy/2,"rgba(6,16,19,.29)");
    shadow(deckX+.06,deckY+.09,car.length_m,car.width_m);
    shadow(vehicleX,vehicleY-.22,vehicle?.width_m || .98,1.5);
    floor(-.72,-.59,.72,.60,"#0f2529");
    for(const x of [-.46,.46]){
      box(x,.65,0,.20,.18,.035,"#6d8986");
      box(x,.65,.035,.115,.105,top+.22,"#558784");
      box(x,.59,.035,.045,.019,top+.17,"#b1c6ba");
    }
    box(0,.67,top+.16,1.06,.14,.14,"#528583");
    const platform = state.lift.top_m;
    box(0,0,platform-.10,plateLength,plateWidth,.10,"#91b2a4");
    box((fixture?.pusher_center_offset_x_m ?? -.645)+state.pusher.stroke_m,0,platform+.065,
      fixture?.pusher_length_m || .06,.71,.25,"#e39a51");
    // Slice away the near beam/hangers in the cutaway; both rails are shown in plan.
    for(const side of plan ? [-1,1] : [1]) {
      const gy=side*rail.track.gauge_m/2;
      for(let x=railMin;x<railMax;x+=.66){
        const len=Math.min(.66,railMax-x), mid=x+len/2;
        box(mid,gy,rail.track.beam_bottom_m,len,.20,.035,"#76928f");
        box(mid,gy,rail.track.running_surface_m,len,.03,.165,"#607f7e");
        box(mid,gy,rail.track.beam_top_m-.024,len,.20,.024,"#91aaa1");
      }
    }
    for(const offset of car.bogie_center_offsets_x_m) {
      for(const side of plan ? [-1,1] : [1]){
        const y=deckY+side*.76, x=deckX+offset;
        box(x,y,car.bottom_m,.10,.065,.95,"#62837f");
        box(x,y,rail.track.running_surface_m,.51,.16,.14,"#789593");
      }
    }
    for(const side of [-1,1]){
      box(deckX,deckY+side*(halfW-.035),car.bottom_m,car.length_m,.07,top-car.bottom_m,"#588780");
    }
    for(const bay of car.pallets){
      const x=deckX+bay.offset_xy_m[0], y=deckY+bay.offset_xy_m[1];
      const bayLength=car.length_m/3, centerWidth=1.05;
      // Outer ledges frame the rollers. Keeping the opening clear in the drawn
      // deck also avoids a single long top face hiding a pallet runner in projection.
      for(const side of [-1,1]) {
        const edge=(car.width_m-centerWidth)/2;
        box(x,y+side*(centerWidth+edge)/2,car.bottom_m,bayLength-.004,edge,top-car.bottom_m-.023,"#697e78");
      }
      for(let i=-14;i<=14;i++){
        box(x+i*.045,y,top-.035,.041,centerWidth,.035,i%2?"#b2c6bf":"#92aaa7");
      }
      for(const side of [-1,1]) box(x,y+side*.66,top-.021,1.16,.034,.021,"#b28e64");
      const anchor=plan ? [x,y+.82,top] : [x,y-halfW,car.bottom_m];
      const secured=state.pallets.some(unit=>unit.slot_id===bay.id && unit.secured);
      label(anchor,bay.id+(secured?" ✓":""),secured?"#9fe2ce":state.active_slot_id===bay.id?"#ffba71":"#c2d2cd",plan?-10:10);
    }
    function truckBox(lateralX, lateralY, z, dx,dy,dz,color) {
      box(vehicleX+cs*lateralX-sn*lateralY,vehicleY+sn*lateralX+cs*lateralY,z,dx,dy,dz,color,heading);
    }
    function truckPoint(u,v,z) { return [vehicleX+cs*u-sn*v,vehicleY+sn*u+cs*v,z]; }
    function truckShell(u,z,length,width,height,chamfer,color) {
      const a=length/2,b=width/2,r=chamfer;
      const outline=[[-a,-b+r],[-a+r,-b],[a-r,-b],[a,-b+r],[a,b-r],[a-r,b],[-a+r,b],[-a,b-r]];
      const low=outline.map(([x,y])=>truckPoint(u+x,y,z));
      const high=outline.map(([x,y])=>truckPoint(u+.96*x,.94*y,z+height));
      face(high,tint(color,1.08));
      if(plan) return;
      for(let i=0;i<low.length;i++){
        const j=(i+1)%low.length,ex=low[j][0]-low[i][0],ey=low[j][1]-low[i][1];
        if(-ey*.332+ex*.943>0) face([low[i],low[j],high[j],high[i]],tint(color,.82-.15*ey/Math.hypot(ex,ey)));
      }
    }
    function wheel(u,v,r,width) {
      const faces=[-1,1].map(side=>Array.from({length:12},(_,i)=>{
        const a=i*Math.PI/6;return truckPoint(u+r*Math.cos(a),v+side*width/2,r+r*Math.sin(a));
      }));
      face(faces[0],"#334044");face(faces[1],"#334044");
      for(let i=0;i<12;i++){
        const j=(i+1)%12;face([faces[0][i],faces[0][j],faces[1][j],faces[1][i]],i<6?"#485557":"#1c2b2e");
      }
    }
    const bodyWidth=vehicle?.width_m || .98, heel=fork?.heel_x_m ?? -.05, tineLength=fork?.length_m || .80;
    for (const side of [-1,1]) {
      wheel(-.59,side*(bodyWidth*.5-.07),.085,.115);
      wheel(.54,side*.38,.055,.096);
      truckBox(.28,side*.38,.112,.91,.092,.069,"#546969");
    }
    truckBox(-.51,0,.105,.76,.75,.12,"#273d40");
    truckShell(-.51,.217,.80,bodyWidth*.86,.26,.09,"#45827e");
    truckShell(-.52,.477,.77,bodyWidth*.88,.057,.08,"#233a3d");
    truckShell(-.53,.534,.74,bodyWidth*.85,.12,.09,"#c9d4bf");
    truckShell(-.57,.654,.58,.69,.042,.07,"#a7b2a4");
    for(const side of [-1,1]) truckBox(-.898,side*.25,.52,.023,.13,.035,"#ffdc99");
    truckBox(-.62,0,.696,.22,.20,.13,"#334749");
    truckBox(-.62,0,.826,.17,.15,.097,"#dec089");
    truckBox(-.118,0,.15,.104,.65,.25,"#70918a");
    for(const offset of fork?.center_y_m || [-.23,.23]){
      const dz=fork?.thickness_m || .05;
      truckBox(heel+tineLength/2,offset,state.feeder.fork_top_m-dz,tineLength,fork?.width_m || .15,dz,"#c2d0c4");
    }
    for(const unit of state.pallets){
      if(!Number.isFinite(unit.x_m)||!Number.isFinite(unit.bottom_m)) continue;
      const x=unit.x_m-baseX,y=unit.y_m-baseY,z=unit.bottom_m;
      const active=unit.unit_id===state.active_unit_id, height=unit.height_m ?? .66;
      const [length,width]=unit.size_xy_m || [1.20,.80];
      const boardTop=Math.min(.14,height), binHeight=height-boardTop;
      for(const d of [-.46,0,.46]) box(x+d,y,z,.105,width,.105,"#b48f67");
      box(x,y,z+.105,length,width,boardTop-.105,"#ceb48b");
      if(unit.cargo_size_m) {
        const [cx,cy,cz]=unit.cargo_size_m;
        box(x,y,z+boardTop,cx,cy,cz,"#c29d70");
        box(x,y,z+boardTop+cz-.003,cx,Math.min(.047,cy*.12),.003,"#ddbd8a");
        box(x+.10*cx,y-cy/2-.002,z+boardTop+.25*cz,Math.min(.24,cx*.46),.004,Math.min(.11,cz*.4),"#e4dec9");
      } else if(binHeight>.001){
        const lid=Math.min(.018,binHeight);
        box(x,y,z+boardTop,length-.07,width-.06,binHeight,"#d29a63");
        box(x,y,z+height-lid,length-.064,width-.053,lid,"#e6b780");
        for(const d of [-.35,.35]) {
          box(x+d,y,z+height-.004,.035,width-.056,.004,"#596361");
          box(x+d,y-width/2+.029,z+boardTop,.035,.007,binHeight,"#596361");
        }
        box(x+.04,y-width/2+.024,z+boardTop+binHeight*.30,.28,.008,binHeight*.27,"#e1dfc9");
      }
      if(active) label([x,y,z+height],String(unit.unit_id),"#ffbf7c",-12);
    }
    scene.sort((a,b)=>a.d-b.d);
    for(const item of scene) flat(item.points,item.color);
    const truckLabel=state.feeder.id;
    label([vehicleX-.50*cs,vehicleY-.50*sn,.52],truckLabel,"#9fe2ce",13,-40);
    if(!plan) {
      const dimX=westX+halfL+.20, dimY=-halfW;
      line([[dimX,dimY,.04],[dimX,dimY,top]],"rgba(181,211,201,.58)",1,[3,4]);
      for(const z of [0,top]) line([[dimX-.09,dimY,z],[dimX+.09,dimY,z]],"#a9c3b8");
      label([dimX,dimY,top*.50],top.toFixed(2)+" m","#bbd2c5",0,27);
    }
    for(const {p,text,color,dy,dx} of labels){
      const q=project(p), font=w<420?10:12;
      ctx.font="600 "+font+"px ui-monospace, Consolas, monospace";
      const tw=ctx.measureText(text).width+9, th=font+6;
      const lx=Math.max(tw/2+2,Math.min(w-tw/2-2,q[0]+dx)),ly=Math.max(th/2+2,Math.min(h-th/2-2,q[1]+dy));
      if(dx) {
        ctx.strokeStyle=color;ctx.lineWidth=.8;ctx.beginPath();ctx.moveTo(...q);ctx.lineTo(lx,ly);ctx.stroke();
      }
      ctx.fillStyle="#19292c";ctx.fillRect(lx-tw/2,ly-th/2,tw,th);
      ctx.textAlign="center";ctx.textBaseline="middle";ctx.fillStyle=color;ctx.fillText(text,lx,ly);
    }
  }
  function requestDraw() {
    if (frame || disposed) return;
    frame = window.requestAnimationFrame(render);
  }
  function choosePlan(next) {
    plan=next;
    buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===Number(plan))));
    requestDraw();
  }
  const chooseCut=()=>choosePlan(false), chooseTop=()=>choosePlan(true);
  buttons[0].addEventListener("click",chooseCut);buttons[1].addEventListener("click",chooseTop);
  const observer=typeof ResizeObserver!=="undefined" ? new ResizeObserver(requestDraw) : null;
  observer?.observe(canvas);
  window.addEventListener("resize",requestDraw);
  return {
    update(snapshot) {
      state=snapshot;
      const active=state.pallets.find(p=>p.unit_id===state.active_unit_id);
      const feeder=state.feeder.id+" · Low-lift pallet AGV";
      const support=active ? active.unit_id+" → "+active.slot_id+" · "+String(active.support).replaceAll("_"," ") : state.secured_count+" / "+car.pallets.length+" secured";
      if(feedText.textContent!==feeder) feedText.textContent=feeder;
      if(supportText.textContent!==support) {
        supportText.textContent=support;canvas.setAttribute("aria-label",feeder+". "+support);
      }
      requestDraw();
    },
    destroy() {
      disposed=true;observer?.disconnect();window.removeEventListener("resize",requestDraw);
      if(frame) window.cancelAnimationFrame(frame);
      buttons[0].removeEventListener("click",chooseCut);buttons[1].removeEventListener("click",chooseTop);
      figure.remove();
    }
  };
}

/* A single factory metre frame. Stock on the rack and captured rail loads
   already have meshes; only their custody labels are shared here. */
function createTransferMap({T,world,map,project},equipment,freightRouteMotion){
  const root=new T.Group();
  root.name="Shipping F / West transfer";root.visible=false;world.add(root);
  const truck=createTruck(T,root,equipment.feeder.vehicle);
  const steel=new T.MeshStandardMaterial({color:0x496461,roughness:.56,metalness:.45});
  const board=new T.MeshStandardMaterial({color:0xae8963,roughness:.88});
  const carton=new T.MeshStandardMaterial({color:0xc8a47d,roughness:.85});
  const tape=new T.MeshStandardMaterial({color:0xe4ce98,roughness:.62});
  const geo=new T.BoxGeometry(1,1,1);
  function box(parent,material,x,y,z,w,d,h){
    const m=new T.Mesh(geo,material);m.position.set(x,y,z);m.scale.set(w,d,h);
    m.castShadow=m.receiveShadow=true;parent.add(m);return m;
  }
  const layout=railLoadingLayout(equipment),lift=new T.Group();root.add(lift);
  const [width,depth]=layout.lift_size_xy_m;
  const table=box(lift,steel,0,0,-.025,width,depth,.05);
  table.name="West lift / receiving surface";
  const rams=[-.32,.32].map(y=>box(root,steel,layout.inlet_x_m,layout.inlet_y_m+y,0,.11,.11,.001));
  const load=equipment.feeder.load;
  const goods=new Map(),pins=new Map();
  const trace=document.createElement("button"),address=document.createElement("strong"),nextEvent=document.createElement("span");
  trace.type="button";trace.className="freightTrace";trace.hidden=true;trace.setAttribute("aria-haspopup","dialog");
  trace.append(address,nextEvent);map.append(trace);
  trace.onclick=()=>{if(state?.active_unit_id)window.factoryWorkcells.focusCargo(state.active_unit_id);};
  function makeGoods(){
    const group=new T.Group(),pallet=new T.Group();group.add(pallet);root.add(group);
    const palletTop=equipment.board_top_m;
    for(const x of load.runner_center_y_m)box(pallet,board,x,0,load.entry_top_m/2,
      load.runner_width_m,load.size_m[0],load.entry_top_m);
    box(pallet,board,0,0,(palletTop+load.entry_top_m)/2,load.size_m[1],load.size_m[0],palletTop-load.entry_top_m);
    return {group,pallet,body:box(group,carton,0,0,0,1,1,1),band:box(group,tape,0,0,0,1,.035,.003)};
  }
  // A phase might not include a transfer unit yet; the rack renderer owns
  // the original stock until F-RT releases it onto the workcell.
  function moveGoods(item,secured){
    const {unit_id:id,position_xyz_m:xyz,size_m:size,pallet_bottom_m:bottom}=item;
    let g=goods.get(id);
    const inWorkcell=xyz?.every(Number.isFinite)&&size?.every(n=>n>0)&&!secured&&
      (Number.isFinite(bottom)||item.owner==="F packing station");
    if(!inWorkcell){if(g)g.group.visible=false;return;}
    if(!g){g=makeGoods();goods.set(id,g);}
    g.group.visible=true;g.group.position.set(xyz[0],xyz[1],0);g.group.rotation.z=item.yaw_rad??0;
    g.pallet.visible=Number.isFinite(bottom);g.pallet.position.z=bottom??0;
    g.body.scale.fromArray(size);g.body.position.z=xyz[2];
    g.band.scale.x=size[0];g.band.position.z=xyz[2]+size[2]/2+.002;
  }
  let state=null;
  const routePoints=[];
  const motion=freightRouteMotion(equipment.transferRoute,equipment.feeder.control);
  for(const seg of equipment.transferRoute.segments){
    const n=Math.max(1,Math.ceil(seg.length_m/.45));
    for(let i=0;i<n;i++)routePoints.push(motion.pose(seg.s_m+i*seg.length_m/n).slice(0,2));
    routePoints.push(seg.end_pose.slice(0,2));
  }
  const path=new T.Line(new T.BufferGeometry().setFromPoints(routePoints.map(([x,y])=>new T.Vector3(x,y,.021))),
    new T.LineDashedMaterial({color:0xfecea0,dashSize:.29,gapSize:.23,transparent:true,opacity:.83}));
  path.computeLineDistances();root.add(path);
  function update(next){
    state=next;
    const rows=state?.custody??[],ids=new Set(rows.map(r=>r.unit_id));
    const followed=rows.find(item=>item.unit_id===state.active_unit_id);
    if(followed){
      const title=followed.unit_id+" · "+followed.slot_id,eta=Number.isFinite(followed.eta_s)?" in "+Math.ceil(followed.eta_s)+" s":"";
      const status=followed.owner+" · "+followed.eta_label+eta;
      if(address.textContent!==title)address.textContent=title;
      if(nextEvent.textContent!==status)nextEvent.textContent=status;
    }
    for(const [id,b] of pins)if(!ids.has(id)){b.remove();pins.delete(id);}
    for(const [id,g] of goods)if(!ids.has(id)){g.group.removeFromParent();goods.delete(id);}
    path.visible=Boolean(rows.length);
    root.visible=Boolean((rows.length || window.loadWiseFreightRoad?.mode==="parked") && document.body.dataset.fleet==="true");
    if(!rows.length)return;
    const feeder=state.feeder;
    truck.body.visible=Boolean(feeder&&[feeder.x_m,feeder.y_m,feeder.yaw_rad,feeder.fork_top_m].every(Number.isFinite));
    if(truck.body.visible)truck.pose(feeder);
    const top=state.lift?.top_m??0;lift.position.set(layout.inlet_x_m,layout.inlet_y_m,top);
    for(const ram of rams){ram.visible=top>.05;ram.position.z=top/2;ram.scale.z=top;}
    const secured=new Set(state.slots.filter(p=>p.loaded).map(p=>p.unit_id));
    for(const item of rows){
      moveGoods(item,secured.has(item.unit_id));
      let button=pins.get(item.unit_id);
      if(!button){
        button=document.createElement("button");button.type="button";button.className="freightCargoPin";
        button.dataset.cargo=item.unit_id;button.setAttribute("aria-haspopup","dialog");
        button.hidden=true;button.onclick=()=>window.factoryWorkcells.focusCargo(item.unit_id);
        pins.set(item.unit_id,button);map.append(button);
      }
      const selected=item.unit_id===state.active_unit_id;
      button.classList.toggle("selected",selected);
      const label=selected?item.slot_id+" · "+item.owner:item.slot_id;
      if(button.textContent!==label)button.textContent=label;
      const title=item.unit_id+" · "+item.owner+" · "+(item.eta_label??item.stage);
      if(button.title!==title){button.title=title;button.setAttribute("aria-label","Track "+title);}
    }
  }
  function pin(visible){
    const rows=state?.custody??[];
    root.visible=Boolean((rows.length || window.loadWiseFreightRoad?.mode==="parked")&&visible);
    trace.hidden=!(rows.length&&visible);map.classList.toggle("hasFreightTrace",!trace.hidden);
    const placed=[];
    for(const item of [...rows].sort((a,b)=>Number(b.unit_id===state.active_unit_id)-Number(a.unit_id===state.active_unit_id))){
      const button=pins.get(item.unit_id),xyz=item.position_xyz_m;
      const pos=visible&&xyz?.every(Number.isFinite)?project(xyz[0],xyz[1],xyz[2]+.22):null;
      button.hidden=!pos||pos[0]<0||pos[1]<0||pos[0]>map.clientWidth||pos[1]>map.clientHeight;
      if(button.hidden)continue;
      const w=button.offsetWidth,h=button.offsetHeight,left=Math.min(map.clientWidth-w-3,Math.max(3,pos[0]-w/2));
      let top=Math.min(map.clientHeight-h-2,Math.max(2,pos[1]-h-8));
      for(const r of placed)if(left<r.x+r.w+3&&left+w+3>r.x&&top<r.y+r.h+2&&top+h+2>r.y)
        top=r.y-h-3>=2?r.y-h-3:r.y+r.h+3;
      button.style.left=left+"px";button.style.top=top+"px";placed.push({x:left,y:top,w,h});
    }
  }
  function plan(ctx,xy,scale){
    const parked=window.loadWiseFreightRoad?.mode==="parked";
    if(!state?.custody?.length&&!parked)return;
    ctx.save();
    if(state?.custody?.length){
      ctx.beginPath();for(const [i,p] of routePoints.entries())ctx[i?"lineTo":"moveTo"](...xy(...p));
      ctx.setLineDash([5,4]);ctx.lineWidth=1.5;ctx.strokeStyle="#9b6338";ctx.stroke();ctx.setLineDash([]);
    }
    function plate(x,y,a,u,v,w,d,fill){
      ctx.beginPath();
      for(const [i,[fx,fy]] of [[-1,-1],[1,-1],[1,1],[-1,1]].entries()){
        const dx=u+fx*w/2,dy=v+fy*d/2;
        ctx[i?"lineTo":"moveTo"](...xy(x+dx*Math.cos(a)-dy*Math.sin(a),y+dx*Math.sin(a)+dy*Math.cos(a)));
      }
      ctx.closePath();ctx.fillStyle=fill;ctx.fill();ctx.lineWidth=.75;ctx.strokeStyle="#263b37";ctx.stroke();
    }
    const [x_m,y_m,yaw_rad]=equipment.transferRoute.west_pose;
    const f=state?.feeder??(parked?{x_m,y_m,yaw_rad}:null);
    if(f&&truck.body.visible){
      const v=equipment.feeder.vehicle,heel=v.fork.heel_x_m,bodyLength=v.length_m/2+heel;
      plate(f.x_m,f.y_m,f.yaw_rad,-v.length_m/2+bodyLength/2,0,bodyLength,v.width_m,"#e9e0cc");
      for(const cy of v.fork.center_y_m)plate(f.x_m,f.y_m,f.yaw_rad,heel+v.fork.length_m/2,cy,v.fork.length_m,v.fork.width_m,"#c28646");
    }
    for(const item of state?.custody??[])if(goods.get(item.unit_id)?.group.visible)
      plate(...item.position_xyz_m.slice(0,2),item.yaw_rad??0,0,0,item.size_m[0],item.size_m[1],"#c8a47d");
    ctx.restore();
  }
  return {update,pin,plan};
};

window.LoadWiseRailLoading={railLoadingLayout,railLoadingStroke,createRailLoadingSequence,mountRailLoadingVisual,createTransferMap};})();
