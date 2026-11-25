/* Metric data textures for the recorded linear-foot mechanical surfaces. */
async function fitRecoveryFinishes(T, materialSpec, model, installed, renderer) {
  const byName = new Map(Object.entries(model.materials).map(([id,m])=>[m.name,id]));
  const loader = new T.TextureLoader();
  const surfaces = new Map();
  await Promise.all(Object.entries(materialSpec.finishes).map(async ([kind,profile])=>{
    const maps = await Promise.all(["roughness","normal"].map(async role=>{
      const buffer = document.getElementById("finish-"+kind+"-"+role);
      const texture = await loader.loadAsync("data:image/png;base64,"+buffer.textContent.trim());
      texture.colorSpace=T.NoColorSpace;
      texture.wrapS=texture.wrapT=T.RepeatWrapping;
      texture.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
      return texture;
    }));
    surfaces.set(kind,{roughness:maps[0],normal:maps[1],tile:profile.tile_m});
  }));

  const treated=new Set();
  for(const mount of installed.roots){
    const link=mount.name.slice("Optical tooling / ".length);
    for(const mesh of mount.children){
      const material=mesh.material;
      const name=byName.get(material.name), kind=materialSpec.bindings[name];
      if(!kind)continue;
      const surface=surfaces.get(kind);
      const indexed=mesh.geometry, geometry=indexed.toNonIndexed();
      const pos=geometry.attributes.position,norm=geometry.attributes.normal,uv=new Float32Array(pos.count*2);
      const wheel=link==="left"||link==="right";
      for(let j=0;j<pos.count;j+=3){
        const axial=Math.abs((norm.getY(j)+norm.getY(j+1)+norm.getY(j+2))/3);
        const radii=[j,j+1,j+2].map(k=>Math.hypot(pos.getX(k),pos.getZ(k)));
        const crown=wheel&&kind==="rubber"&&axial<.75;
        const hub=wheel&&kind==="brushed"&&axial>.75&&Math.min(...radii)>.012;
        const angle=Math.atan2(pos.getZ(j),pos.getX(j));
        for(let i=j;i<j+3;i++){
          const x=pos.getX(i),y=pos.getY(i),z=pos.getZ(i);
          const ax=Math.abs(norm.getX(i)),ay=Math.abs(norm.getY(i)),az=Math.abs(norm.getZ(i));
          let u,v;
          if(crown||hub){
            // Both renderer paths unwrap each triangle at the +/-pi seam.
            // Crown U measures arc length. Hub V follows the turning tool.
            let theta=Math.atan2(z,x);
            if(theta-angle>Math.PI)theta-=2*Math.PI;
            if(theta-angle< -Math.PI)theta+=2*Math.PI;
            if(crown){u=theta*.120;v=y;}
            else{u=radii[i-j];v=theta*(radii[0]+radii[1]+radii[2])/3;}
          }else if(ax>=ay&&ax>=az){u=y;v=z;}
          else if(ay>=az){u=x;v=z;}
          else{u=x;v=y;}
          uv[2*i]=u/surface.tile;uv[2*i+1]=v/surface.tile;
        }
      }
      geometry.setAttribute("uv",new T.BufferAttribute(uv,2));
      mesh.geometry=geometry;indexed.dispose();
      material.roughness=1;material.roughnessMap=surface.roughness;
      material.normalMap=surface.normal;material.normalScale.set(1,1);material.needsUpdate=true;
      treated.add(name);
    }
  }
  if(treated.size!==Object.keys(materialSpec.bindings).length)throw Error("A registered Scout surface failed to mount");
  return treated.size;
}
