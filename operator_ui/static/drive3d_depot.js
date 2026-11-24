/* Two cart transfer stations and the dispatch threshold. World axes match the practice yard. */
(() => {
  "use strict";
  const T=THREE;
  function build(scene){
    const materials=new Map(),batches=new Map(),unit=new T.BoxGeometry(1,1,1),setter=new T.Object3D();
    const metal=(name,color,metalness,roughness,extra={})=>{
      if(!materials.has(name))materials.set(name,new T.MeshPhysicalMaterial({color,metalness,roughness,...extra}));
      return materials.get(name);
    };
    const zinc=metal("zinc",0x89969c,.80,.34),shadow=metal("rail",0x26343c,.71,.39),powder=metal("casing",0x53666a,.58,.39),
      slate=metal("machine blue",0x285763,.48,.40),ivory=metal("enamel",0xb5c1b8,.34,.48),pitch=metal("bumper",0x283032,.04,.87),
      security=metal("sulfur",0xd7a73b,.28,.46),lamp=metal("worklight",0xefebd8,.15,.20,{emissive:0xf7dca0,emissiveIntensity:1.6}),
      lens=metal("window",0x17323d,.62,.13,{clearcoat:.8}),lime=metal("ready",0x66ab88,.16,.2,{emissive:0x59b987,emissiveIntensity:.67});
    function put(g,m,xyz,scale=[1,1,1],rotation=[0,0,0]){
      const key=g.uuid+m.uuid;if(!batches.has(key))batches.set(key,{g,m,instances:[]});
      setter.position.fromArray(xyz);setter.rotation.set(...rotation);setter.scale.fromArray(scale);setter.updateMatrix();
      batches.get(key).instances.push(setter.matrix.clone());
    }
    const box=(x,y,z,l,w,h,m,rz=0)=>put(unit,m,[x,y,z],[l,w,h],[0,0,rz]);
    const cylinder=new T.CylinderGeometry(1,1,1,24);
    function pipe(a,b,r,m){
      const p=new T.Vector3(...a),q=new T.Vector3(...b),delta=q.clone().sub(p);
      const rotation=new T.Euler().setFromQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0,1,0),delta.clone().normalize()));
      put(cylinder,m,p.add(q).multiplyScalar(.5).toArray(),[r,delta.length(),r],[rotation.x,rotation.y,rotation.z]);
    }
    function signage(x,y,z,w,h,side,title,sub,color){
      const canvas=document.createElement("canvas");canvas.width=768;canvas.height=224;const c=canvas.getContext("2d");
      c.fillStyle="#142e35";c.fillRect(0,0,768,224);c.fillStyle=color;c.fillRect(0,0,18,224);
      c.fillStyle="#eef1dd";c.font="bold 69px Arial";c.fillText(title,34,104);
      c.fillStyle="#cad2c6";c.font="27px monospace";c.fillText(sub,39,168);
      c.fillStyle=color;c.fillRect(38,190,678,3);
      const tex=new T.CanvasTexture(canvas);tex.colorSpace=T.SRGBColorSpace;tex.anisotropy=8;
      const mat=new T.MeshStandardMaterial({map:tex,roughness:.48,metalness:.26});
      const label=new T.Mesh(new T.PlaneGeometry(w,h),mat);label.position.set(x,y,z);
      label.rotation.order="ZYX";label.rotation.x=Math.PI/2;label.rotation.z=side>0?Math.PI:0;
      label.receiveShadow=true;scene.add(label);
    }
    for(const [x,s] of [[4.9,-1],[8.85,1]]){
      const wall=3.71*s,face=3.37*s,accent=s<0?slate:powder;
      box(x,wall,.64,1.58,.60,1.42,accent);box(x,face,.62,1.41,.075,1.27,shadow);
      box(x,face-s*.04,.61,1.22,.032,1.15,zinc);
      for(let i=0;i<17;i++)box(x,face-s*.063,.085+i*.066,1.215,.024,.018,powder);
      for(const j of [-1,1]){
        box(x+j*.674,face-s*.04,.607,.068,.093,1.27,accent);
        box(x+j*.718,face-s*.044,.134,.095,.096,.26,pitch);
        for(const h of [.22,.66,1.08])pipe([x+j*.672,face-s*.078,h],[x+j*.672,face-s*.087,h],.009,zinc);
      }
      box(x,face-s*.06,1.28,1.58,.25,.11,shadow);box(x,face-s*.12,1.23,.87,.049,.019,lamp);
      box(x-.52,face-s*.08,.86,.18,.05,.15,powder);box(x-.52,face-s*.112,.87,.12,.012,.074,lens);
      pipe([x-.465,face-s*.113,.839],[x-.465,face-s*.120,.839],.011,lime);
      for(const j of [-.22,.22]){box(x+j,face-s*.086,.99,.325,.019,.113,pitch);box(x+j,face-s*.099,.99,.278,.008,.077,lens);}
      signage(x+.18,face-s*.089,.51,.55,.12,-s,s<0?"IN / 01":"RT / 02","LINE 4",s<0?"#e09257":"#8cd2c8");
      box(x,wall,1.475,1.60,.045,.385,shadow);
      signage(x,wall-s*.028,1.475,1.54,.337,-s,s<0?"01  /  INFEED":"02  /  RETURN","AUTOMATED TRANSFER",s<0?"#e09257":"#8cd2c8");
      // External service cabinet, vent blades, conduit and a protected machine-side beacon.
      const cabinet=x+.966;
      box(cabinet,face+s*.03,.379,.286,.25,.75,ivory);
      box(cabinet,face-s*.103,.388,.265,.010,.682,powder);
      for(let z=.24;z<.41;z+=.03)box(cabinet,face-s*.114,z,.175,.012,.010,shadow);
      box(cabinet+.079,face-s*.12,.54,.014,.028,.092,zinc);
      for(const j of [-.057,.057])pipe([cabinet+j,face+s*.10,.751],[cabinet+j,face+s*.10,1.06],.013,zinc);
      pipe([cabinet,face-s*.03,.75],[cabinet,face-s*.03,.80],.031,shadow);
      pipe([cabinet,face-s*.03,.80],[cabinet,face-s*.03,.85],.027,lime);
      if(s<0){
        // Empty tote magazine behind the infeed opening.
        const mx=x-1.17;
        for(const a of [-.28,.28])for(const b of [-.26,.26])box(mx+a,wall+b,.415,.045,.045,.91,zinc);
        for(const z of [.09,.25,.41,.57]){box(mx,wall,z,.57,.49,.115,slate);box(mx,wall,z+.057,.61,.53,.022,powder);}
        box(mx,wall,1.01,.72,.034,.22,shadow);signage(mx,wall+.024,1.01,.67,.19,1,"TOTES","BUFFER","#e09257");
      }else{
        // The return station has a guarded gravity roller bench and a cable coupler.
        const bx=x-1.34;
        for(const a of [-.42,.42])for(const b of [-.21,.21])box(bx+a,wall+b,.26,.047,.047,.63,powder);
        for(const b of [-.25,.25])box(bx,wall+b,.57,1.09,.047,.12,slate);
        for(let i=0;i<14;i++)pipe([bx-.48+i*.074,wall-.227,.606],[bx-.48+i*.074,wall+.227,.606],.027,zinc);
        box(bx-.54,wall,.64,.034,.54,.17,security);
        pipe([bx+.39,wall+.22,.09],[bx-.39,wall+.22,.44],.016,zinc);
      }
      for(const c of [-1,1]){
        const postX=x+c*.616,postY=2.81*s;
        box(postX,postY,-.045,.19,.19,.047,shadow);pipe([postX,postY,-.03],[postX,postY,.415],.036,security);
        pipe([postX,postY,.25],[postX,postY,.307],.037,pitch);
      }
      const glow=new T.PointLight(s<0?0xffdba1:0xb8e4e2,1.45,2.5,2);
      glow.position.set(x,face-s*.24,1.10);scene.add(glow);
    }
    // Dispatch end is a full-height dock portal, clear through its surveyed 6 m opening.
    for(const s of [-1,1]){
      const x=16.90,y=s*3.08;
      box(x,y,1.58,.27,.26,3.17,shadow);box(x-.142,y,1.67,.019,.072,2.83,zinc);
      for(let z=.31;z<2.96;z+=.42)pipe([x-.150,y-.087*s,z],[x-.169,y-.087*s,z],.014,zinc);
      box(x-.11,y+s*.35,.55,.21,.29,1.08,pitch);box(x-.24,y+s*.35,.55,.036,.19,.62,security);
      box(x+.04,y+s*.58,1.93,.26,.16,.43,shadow);
      for(const [z,mat] of [[1.83,lime],[2.01,security]])pipe([x-.113,y+s*.58,z],[x-.141,y+s*.58,z],.050,mat);
      for(let y0=3.55;y0<7.0;y0+=.38)box(16.994,s*y0,1.84,.031,.023,3.42,zinc);
    }
    box(17.02,0,3.72,.50,6.7,.14,shadow);box(16.789,0,3.625,.04,5.68,.05,lamp);
    let total=0;for(const {g,m,instances} of batches.values()){
      const out=new T.InstancedMesh(g,m,instances.length);instances.forEach((matrix,i)=>out.setMatrixAt(i,matrix));
      out.castShadow=out.receiveShadow=true;scene.add(out);total+=instances.length*(g.index?.count||g.attributes.position.count)/3;
    }
    return total+4;
  }
  window.LoadWiseDriveDepot={build};
})();
