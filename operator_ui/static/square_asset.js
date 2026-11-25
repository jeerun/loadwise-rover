function makeSquareAsset(T,model){
  const root=new T.Group(),staging=new T.Group();
  const binary=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0)).buffer;
  let groups,keep;
  if(model.kind==="arm"){
    groups=makeOutboundArm(T,staging,{link_order:model.link_order});keep=Object.keys(groups);
  }else if(model.kind==="battery"){
    groups=buildMobileBattery(T,staging,model.model,model.finish);keep=["carrier","outgoing"];
  }else{
    groups=Object.fromEntries(Object.entries(model.link_order).map(([k,names])=>[k,names.map(n=>{const g=new T.Group();g.name=k+"/"+n;return g;})]));
    const maps=new Map(),loader=new T.TextureLoader();
    function map(id,srgb){
      if(!id)return null;const k=id+"/"+srgb;
      if(!maps.has(k)){const tex=loader.load("data:image/jpeg;base64,"+model.images[id]);tex.name=id;
        tex.colorSpace=srgb?T.SRGBColorSpace:T.NoColorSpace;tex.wrapS=tex.wrapT=T.RepeatWrapping;tex.anisotropy=8;maps.set(k,tex);}
      return maps.get(k);
    }
    const materials={};for(const [id,m] of Object.entries(model.materials))materials[id]=new T.MeshStandardMaterial({name:id,color:new T.Color(...m.color),metalness:m.metal,
      roughness:m.rough,emissive:new T.Color(...m.emissive),map:map(m.albedo,true),normalMap:map(m.normal,false),normalScale:new T.Vector2(.24,.24),side:T.DoubleSide});
    for(const p of model.parts){
      const pos=new Uint16Array(binary(p.p)),xyz=Float32Array.from(pos,(v,i)=>p.origin[i%3]+v*p.step[i%3]);
      const g=new T.BufferGeometry();g.setAttribute("position",new T.BufferAttribute(xyz,3));g.setAttribute("normal",new T.BufferAttribute(new Int8Array(binary(p.n)),3,true));
      g.setAttribute("uv",new T.Float16BufferAttribute(new Uint16Array(binary(p.uv)),2));
      g.setIndex(new T.BufferAttribute(p.vertices>65535?new Uint32Array(binary(p.i)):new Uint16Array(binary(p.i)),1));
      const m=new T.Mesh(g,materials[p.material]);m.castShadow=m.receiveShadow=true;groups[p.actor][model.link_order[p.actor].indexOf(p.link)].add(m);
    }
    keep=Object.keys(groups);
  }
  for(const k of keep)groups[k].forEach((g,i)=>{const p=model.poses[k][i];root.add(g);g.visible=true;
    g.position.fromArray(p).sub(new T.Vector3(...model.origin));g.quaternion.fromArray(p,3);});
  root.userData.source=model.source;
  return root;
}
