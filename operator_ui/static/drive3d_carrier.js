/* Original LoadWise autonomous pallet carrier. Geometry is in metres, +x forward, +z up. */
(() => {
  "use strict";
  const T=THREE, V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z), TAU=Math.PI*2;
  const unit=new T.BoxGeometry(1,1,1);
  function surface(color,metalness,roughness,extra={}) {
    return new T.MeshPhysicalMaterial({color,metalness,roughness,...extra});
  }
  const coat=surface(0x293541,.62,.24,{clearcoat:.68,clearcoatRoughness:.24});
  const edge=surface(0x536371,.73,.29,{clearcoat:.33}), alloy=surface(0xb5c4c8,.90,.23);
  const dark=surface(0x111a22,.76,.29), tire=surface(0x191b1e,.025,.87);
  const tread=surface(0x2a2928,.025,.74), iron=surface(0x3c4346,.80,.43);
  const amber=surface(0xe19a1e,.40,.26,{clearcoat:.72}), polymer=surface(0x23292b,.03,.63);
  const lens=surface(0x071521,.60,.09,{clearcoat:1}), glass=surface(0x277689,.36,.12,{clearcoat:1});
  const bronze=surface(0xbd8543,.80,.27);
  const lamp=surface(0xffe7b4,.2,.16,{emissive:0xffbc56,emissiveIntensity:.47});
  const amberLens=surface(0xffab25,.13,.14,{emissive:0xee8915,emissiveIntensity:.85,clearcoat:1});
  const geometries=new Map();
  function cached(key,fn){if(!geometries.has(key))geometries.set(key,fn());return geometries.get(key);}
  function part(parent,geometry,material,xyz){
    const mesh=new T.Mesh(geometry,material);mesh.position.fromArray(xyz);mesh.castShadow=mesh.receiveShadow=true;
    parent.add(mesh);return mesh;
  }
  function box(p,x,y,z,l,w,h,m){const q=part(p,unit,m,[x,y,z]);q.scale.set(l,w,h);return q;}
  function profile(points,h,bevel){
    const s=new T.Shape();s.moveTo(...points[0]);for(const p of points.slice(1))s.lineTo(...p);s.closePath();
    const g=new T.ExtrudeGeometry(s,{depth:h-2*bevel,bevelEnabled:bevel>0,bevelSize:bevel,bevelThickness:bevel,
        bevelSegments:4,curveSegments:10,steps:1});
    g.translate(0,0,-h/2+bevel);return g;
  }
  function round(p,x,y,z,l,w,h,r,mat){
    r=Math.min(r,l*.48,w*.48,h*.48);
    const geo=cached(["round",l,w,h,r].join("/"),()=>{
      const pts=[],a=l/2-r,b=w/2-r;
      for(const [cx,cy,angle] of [[a,b,0],[-a,b,90],[-a,-b,180],[a,-b,270]])
        for(let i=0;i<=6;i++){const k=(angle+i*15)*Math.PI/180;pts.push([cx+r*Math.cos(k),cy+r*Math.sin(k)]);}
      return profile(pts,h,Math.min(r*.32,h*.16));
    });
    return part(p,geo,mat,[x,y,z]);
  }
  function rod(p,a,b,r,mat,sides=24,r2=r){
    const va=V(...a),vb=V(...b),diff=vb.clone().sub(va),l=diff.length();
    const g=cached(["cyl",r,r2,sides].join("/"),()=>new T.CylinderGeometry(r2,r,1,sides));
    const q=part(p,g,mat,va.add(vb).multiplyScalar(.5).toArray());
    q.scale.y=l;q.quaternion.setFromUnitVectors(V(0,1,0),diff.normalize());return q;
  }
  function tube(p,points,r,m){
    const curve=new T.CatmullRomCurve3(points.map(q=>V(...q)));
    return part(p,new T.TubeGeometry(curve,Math.max(12,points.length*4),r,8,false),m,[0,0,0]);
  }
  function canvasMat(w,h,paint,rough=.58){
    const c=document.createElement("canvas");c.width=w;c.height=h;paint(c.getContext("2d"));
    const texture=new T.CanvasTexture(c);texture.colorSpace=T.SRGBColorSpace;texture.anisotropy=8;
    return surface(0xffffff,.14,rough,{map:texture,side:T.DoubleSide,polygonOffset:true,polygonOffsetFactor:-1});
  }
  function decal(p,xyz,width,height,mat,axis,side){
    const q=part(p,new T.PlaneGeometry(width,height),mat,xyz);
    if(axis==="y"){q.rotation.x=Math.PI/2;q.rotation.y=side<0?0:Math.PI;}
    else{q.rotation.order="ZYX";q.rotation.x=Math.PI/2;q.rotation.z=side<0?-Math.PI/2:Math.PI/2;}
    q.castShadow=false;return q;
  }
  const nameplate=canvasMat(512,128,c=>{
    c.fillStyle="#29343c";c.fillRect(0,0,512,128);c.fillStyle="#e6a630";
    for(let i=0;i<3;i++){c.beginPath();c.moveTo(17+i*17,93);c.lineTo(28+i*17,93);c.lineTo(58+i*17,29);c.lineTo(47+i*17,29);c.fill();}
    c.fillStyle="#eef2ed";c.font="bold 48px Arial";c.fillText("LoadWise",108,72);
    c.fillStyle="#9daeb7";c.font="16px monospace";c.fillText("ELECTRIC  /  LW-04",111,101);
  });
  const waybill=canvasMat(512,256,c=>{
    c.fillStyle="#e6e1cd";c.fillRect(0,0,512,256);c.fillStyle="#1b282a";
    c.font="bold 32px monospace";c.fillText("NORTH FREIGHT",21,43);
    c.fillRect(20,56,466,3);c.font="bold 58px Arial";c.fillText("30 kg",19,122);
    c.font="19px monospace";c.fillText("TRANSFER   04 / A",23,149);
    let x=25;for(let i=0;i<72;i++){let w=(i*7%4+1)*2;c.fillRect(x,166,w,52);x+=w+3;if(x>483)break;}
    c.font="14px monospace";c.fillText("LW   0004   030",25,238);
  });
  // Merge rigid parts sharing a material. The four knuckles and four tires keep their own transforms.
  function bake(group){
    const byMat=new Map();
    for(const child of [...group.children]){
      if(!child.isMesh)continue;
      child.updateMatrix();const g=child.geometry,normalM=new T.Matrix3().getNormalMatrix(child.matrix);
      const out=byMat.get(child.material)||{pos:[],normal:[],uv:[],ix:[]};byMat.set(child.material,out);
      const off=out.pos.length/3,ps=g.attributes.position,ns=g.attributes.normal,uv=g.attributes.uv;
      const v=V();
      for(let i=0;i<ps.count;i++){v.fromBufferAttribute(ps,i).applyMatrix4(child.matrix);out.pos.push(v.x,v.y,v.z);
        v.fromBufferAttribute(ns,i).applyMatrix3(normalM).normalize();out.normal.push(v.x,v.y,v.z);
        out.uv.push(uv?uv.getX(i):0,uv?uv.getY(i):0);}
      for(let j=0;j<(g.index?g.index.count:ps.count);j++)out.ix.push(off+(g.index?g.index.getX(j):j));
      group.remove(child);
    }
    for(const [m,d] of byMat){
      const g=new T.BufferGeometry();g.setAttribute("position",new T.Float32BufferAttribute(d.pos,3));
      g.setAttribute("normal",new T.Float32BufferAttribute(d.normal,3));g.setAttribute("uv",new T.Float32BufferAttribute(d.uv,2));g.setIndex(d.ix);
      part(group,g,m,[0,0,0]);
    }return group;
  }
  function wheel(side){
    const group=new T.Group();
    const shoulder=[[-.034,.048],[-.034,.059],[-.033,.068],[-.029,.075],[-.023,.078],[-.014,.079],[0,.0794],[.014,.079],[.023,.078],[.029,.075],[.033,.068],[.034,.059],[.034,.048],[-.034,.048]];
    part(group,new T.LatheGeometry(shoulder.map(([y,r])=>new T.Vector2(r,y)),72),tire,[0,0,0]);
    for(let i=0;i<32;i++){
      const theta=i*TAU/32;
      for(const half of [-1,1]){
        const pts=[];for(const [angle,y,r] of [[-.046,.0008,.080],[.030,.0008,.080],[.095,.021,.0795],[.027,.025,.079],
            [-.046,.0008,.079],[.030,.0008,.079],[.095,.021,.078],[.027,.025,.078]])
          pts.push(Math.cos(theta+angle)*r,half*y,Math.sin(theta+angle)*r);
        const g=new T.BufferGeometry();g.setAttribute("position",new T.Float32BufferAttribute(pts,3));
        g.setIndex([0,1,2,0,2,3,0,3,7,0,7,4,1,5,6,1,6,2]);g.computeVertexNormals();
        part(group,g,tread,[0,0,0]);
      }
    }
    const collar=(r,y0,y1,m,n)=>rod(group,[0,side*y0,0],[0,side*y1,0],r,m,n||40);
    collar(.051,.013,.030,iron);collar(.047,.030,.032,alloy);collar(.042,.032,.0335,dark);
    collar(.030,.0335,.035,edge);collar(.015,.035,.037,alloy);
    for(let i=0;i<6;i++){const a=i*TAU/6,x=.0235*Math.cos(a),z=.0235*Math.sin(a);
      rod(group,[x,side*.033,z],[x,side*.038,z],.0046,alloy,6);
      const h=a+.32;rod(group,[.036*Math.cos(h),side*.032,.036*Math.sin(h)],[.036*Math.cos(h),side*.034,.036*Math.sin(h)],.0045,polymer,10);}
    return bake(group);
  }
  function carrier(side){
    const p=new T.Group();
    rod(p,[0,-side*.004,0],[0,-side*.079,0],.035,iron);
    rod(p,[0,-side*.050,-.014],[0,-side*.050,.067],.025,iron);
    round(p,0,-side*.053,.062,.102,.057,.042,.013,coat);
    tube(p,[[.005,-side*.047,.026],[.038,-side*.050,.041],[.050,-side*.057,.073],[.056,-side*.065,.088]],.004,polymer);
    return bake(p);
  }
  function articulated(rig){
    const geometry=new Map(),material=new Map();
    return (parent,link)=>{
      const result=new T.Group();parent.add(result);
      for(const id of rig.links[link]){
        const batch=rig.geometry[id],mid=batch.material;
        if(!geometry.has(id)){
          const g=new T.BufferGeometry();g.setAttribute("position",new T.Float32BufferAttribute(batch.position,3));
          if(batch.normal)g.setAttribute("normal",new T.Float32BufferAttribute(batch.normal,3));
          if(batch.uv)g.setAttribute("uv",new T.Float32BufferAttribute(batch.uv,2));g.setIndex(batch.index);
          if(!batch.normal)g.computeVertexNormals();geometry.set(id,g);
        }
        if(!material.has(mid)){
          const m=rig.materials[mid];material.set(mid,surface(new T.Color(...m.color),m.metalness,m.roughness,{
            emissive:new T.Color(...(m.emissive||[0,0,0])),clearcoat:/Ceramic|Paint|Lens|Optic/.test(mid)?.38:0,
            map:m.map?nameplate.map:null,side:m.doubleSided?T.DoubleSide:T.FrontSide}));
        }
        part(result,geometry.get(id),material.get(mid),[0,0,0]);
      }
      return result;
    };
  }
  function vehicle(rig){
    const group=new T.Group(),body=new T.Group();group.add(body);
    const attach=articulated(rig);
    const shellGroup=attach(body,"base");
    // The service panel faces away from the mast, clear of the load and visible from the aisle.
    shellGroup.rotation.z=Math.PI;
    // Nested roll-formed mast rails with actual wheels, pulley axles and paired leaf chain.
    const mastX=.226;
    for(const s of [-1,1]){
      const y=s*.148;
      round(body,mastX,y,.387,.048,.043,.50,.009,coat);
      box(body,mastX+.023,y,.393,.008,.036,.474,alloy);
      box(body,mastX+.016,y-s*.025,.401,.030,.009,.414,edge);
      rod(body,[.180,s*.106,.220],[.180,s*.106,.486],.019,iron,32);
      rod(body,[.180,s*.106,.484],[.180,s*.106,.555],.009,alloy,32);
      rod(body,[.183,y-.013,.595],[.183,y+.013,.595],.029,dark,32);
      rod(body,[.183,y-.015,.595],[.183,y+.015,.595],.008,alloy,20);
      for(const xx of [.159,.202])for(let k=0;k<23;k++){
        const zz=.270+k*.014;
        box(body,xx,y,.0+zz,.006,.010,.014,k%2?iron:alloy);
        if(k%2===0)rod(body,[xx,y-.006,zz],[xx,y+.006,zz],.0033,dark,10);}
      tube(body,[[.117,s*.121,.261],[.132,s*.131,.334],[.143,s*.128,.473],[.156,s*.134,.525],[.181,s*.116,.546]],.006,polymer);
      rod(body,[.117,s*.121,.264],[.128,s*.124,.301],.009,bronze,8);
      // Fork blades taper in height while the rear heel carries the vertical load.
      part(body,profile([[-.018,-.024],[.018,-.024],[.018,.024],[-.018,.024]],.155,.003),iron,[.283,s*.111,.162]);
      const blade=new T.Shape();blade.moveTo(.277,.095);blade.lineTo(.310,.075);blade.lineTo(.641,.075);
      blade.lineTo(.643,.084);blade.lineTo(.353,.103);blade.lineTo(.313,.114);blade.lineTo(.306,.198);blade.lineTo(.277,.198);blade.closePath();
      const geom=new T.ExtrudeGeometry(blade,{depth:.044,bevelEnabled:true,bevelSize:.0018,bevelThickness:.0018,bevelSegments:3});
      const t=part(body,geom,iron,[0,s*.111+.022,0]);t.rotation.x=Math.PI/2;
      round(body,.254,s*.162,.281,.047,.055,.083,.009,dark);
    }
    round(body,.219,0,.608,.053,.346,.056,.014,amber);
    round(body,.247,0,.596,.014,.286,.022,.006,polymer);
    round(body,.257,0,.590,.018,.082,.034,.006,dark);
    for(const s of [-1,1])rod(body,[.269,s*.020,.590],[.272,s*.020,.590],.008,glass,24);
    for(const z of [.182,.254])round(body,.268,0,z,.047,.350,.038,.009,edge);
    for(const s of [-1,1]){
      round(body,.225,s*.193,.276,.064,.038,.044,.008,coat);
      round(body,.259,s*.193,.276,.005,.025,.027,.002,lamp);}
    // A molded industrial transfer case on a hardwood pallet. Lid and latch geometry cast real shadows.
    const wood=surface(0xab8054,.01,.77),band=surface(0x343c3d,.15,.52);
    for(const s of [-1,0,1])round(body,.464,s*.113,.119,.313,.042,.035,.006,wood);
    for(let i=0;i<5;i++)round(body,.330+i*.066,0,.144,.058,.299,.019,.003,wood);
    round(body,.461,0,.247,.284,.266,.175,.021,amber);
    round(body,.461,0,.321,.287,.269,.009,.003,polymer);
    round(body,.461,0,.336,.292,.273,.024,.010,amber);
    for(const s of [-1,1]){
      for(const x of [.333,.590])round(body,x,s*.128,.240,.017,.015,.138,.005,edge);
      for(const x of [.368,.550]){
        round(body,x,s*.139,.315,.029,.007,.032,.003,alloy);
        round(body,x,s*.143,.315,.012,.003,.011,.001,polymer);}
      for(const x of [.370,.397,.425,.497,.525,.551])round(body,x,s*.132,.208,.010,.009,.068,.003,amber);
    }
    for(const x of [.364,.460,.556])round(body,x,0,.350,.016,.220,.008,.003,amber);
    for(const x of [.366,.552]){
      round(body,x,0,.357,.010,.267,.003,.001,band);
      for(const s of [-1,1]){
        round(body,x,s*.135,.254,.011,.003,.194,.001,band);
        round(body,x,s*.138,.255,.017,.004,.017,.001,alloy);
        box(body,x,s*.141,.255,.007,.001,.006,band);}}
    decal(body,[.461,-.142,.256],.112,.059,waybill,"y",-1);
    decal(body,[.613,0,.246],.153,.076,waybill,"x",1);
    bake(body);
    rod(body,[-.25,-.113,.244],[-.25,-.113,.275],.020,dark,28);
    const status=rod(body,[-.25,-.113,.275],[-.25,-.113,.294],.017,amberLens,32);
    const hubs=[];
    for(const axle of [-1,1])for(const side of [-1,1]){
      const suffix=(axle>0?"f":"r")+(side>0?"l":"r");
      const hub=carrier(side),spin=wheel(side);
      attach(hub,"knuckle_"+suffix);
      const machined=attach(spin,"wheel_"+suffix);machined.scale.y=1.56;
      hub.add(spin);group.add(hub);hubs.push({axle,side,hub,spin});}
    return {group,body,hubs,status};
  }
  // Circular two-way transfer cart. The outer bumper matches the predictor's wheel-inclusive footprint.
  function shuttle(id,spec){
    const group=new T.Group(),shell=new T.Group(),axles=[];
    const paint=surface(id==="shuttle"?0xb54933:0x236873,.42,.29,{clearcoat:.48});
    const ivory=surface(0xb9c5b9,.57,.32),liner=surface(0x414a4a,.12,.63);
    const led=surface(0x97e8d9,.18,.19,{emissive:0x38b398,emissiveIntensity:.9});
    const limit=spec.bumperRadius;
    function drum(x,y,low,high,r,m,n=72){return rod(shell,[x,y,low],[x,y,high],r,m,n);}
    drum(0,0,.065,.092,limit-.018,iron);
    drum(0,0,.088,.131,limit,polymer);
    drum(0,0,.127,.138,limit-.001,liner);
    drum(0,0,.136,.159,limit-.005,paint);
    drum(0,0,.159,.168,limit-.011,ivory);
    drum(0,0,.168,.173,limit-.019,coat);
    for(let i=0;i<12;i++){const a=i*TAU/12;drum(.170*Math.cos(a),.170*Math.sin(a),.173,.176,.004,alloy,6);}
    round(shell,0,0,.205,.252,.190,.063,.016,paint);
    round(shell,0,0,.239,.248,.185,.011,.004,polymer);
    round(shell,0,0,.262,.234,.166,.040,.013,ivory);
    round(shell,.040,0,.285,.102,.085,.007,.003,coat);
    for(const side of [-1,1]){
      round(shell,.020,side*.095,.210,.128,.009,.014,.003,edge);
      for(const x of [-.084,.084]){round(shell,x,side*.095,.209,.015,.009,.044,.003,alloy);}
      for(const x of [-.080,-.060,.060,.080])rod(shell,[x,side*.093,.261],[x,side*.097,.261],.0034,alloy,6);
      for(const ax of [-1,1]){
        rod(shell,[ax*.096,side*.094,.043],[ax*.096,side*.063,.043],.013,iron,20);
        round(shell,ax*.096,side*.064,.061,.037,.027,.051,.007,edge);
      }
      const x=side*.192;
      round(shell,x,0,.147,.015,.103,.019,.005,dark);
      for(const y of [-.028,0,.028])round(shell,x+side*.009,y,.147,.003,.018,.009,.001,side>0?led:amberLens);
      for(const ax of [-1,1]){
        const g=new T.Group();g.position.set(ax*.096,side*.109,spec.wheelRadius);
        rod(g,[0,-.020,0],[0,.020,0],spec.wheelRadius,tire,38);
        rod(g,[0,side*.019,0],[0,side*.022,0],.027,alloy,30);
        for(let i=0;i<6;i++){const a=i*TAU/6,x=.017*Math.cos(a),z=.017*Math.sin(a);
          rod(g,[x,side*.021,z],[x,side*.023,z],.0038,dark,8);}
        group.add(bake(g));axles.push(g);
      }
    }
    drum(-.066,0,.284,.293,.025,dark);drum(-.066,0,.293,.311,.022,lens);
    drum(-.066,0,.311,.316,.024,ivory);
    const tag=canvasMat(256,128,c=>{c.fillStyle="#152a30";c.fillRect(0,0,256,128);
      c.fillStyle="#e1e7d9";c.font="bold 53px Arial";c.fillText(id==="shuttle"?"T–01":"T–02",17,70);
      c.font="18px monospace";c.fillText("TRANSFER AMR",19,104);});
    const plaque=new T.Mesh(new T.PlaneGeometry(.100,.050),tag);plaque.position.set(.040,0,.290);shell.add(plaque);
    for(const sign of [-1,1])decal(shell,[.001,sign*.089,.262],.104,.034,tag,"y",sign);
    group.add(bake(shell));group.updateMatrixWorld(true);
    let outsideRadius=0;const v=V();
    group.traverse(m=>{if(!m.isMesh)return;const pos=m.geometry.attributes.position;
      for(let i=0;i<pos.count;i++){v.fromBufferAttribute(pos,i).applyMatrix4(m.matrixWorld);
        outsideRadius=Math.max(outsideRadius,Math.hypot(v.x,v.y));}});
    return {group,axles,outsideRadius};
  }
  window.LoadWiseCarrierArt={vehicle,shuttle};
})();
