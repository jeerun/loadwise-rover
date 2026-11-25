/* Optical mechanism for the measured two-wheel Scout. Local modelling units below are mm. */
function factoryScoutMechanism(T,links,scout) {
  const caseProxy=scout.meshes.find(p=>p.link==="body"&&p.shape==="box");
  const wheelProxy=scout.meshes.find(p=>p.link==="left"&&p.shape==="sphere");
  if(!caseProxy||!wheelProxy||!["body","left","right"].every(k=>links[k]))throw Error("Scout link geometry missing");
  const targetSize=caseProxy.size, wheelScale=wheelProxy.radius/.024;
  const styles={
    belly:[0x263134,.49,.35],frame:[0x47575a,.39,.47], edge:[0x586969,.35,.51],
    amber:[0xd99324,.36,.29],ink:[0x202a2d,.73,.12],tread:[0x272e2e,.83,.015],
    bead:[0x343d3c,.66,.05],alloy:[0xa8b6b7,.29,.81],blackAlloy:[0x445355,.32,.64],
    bronze:[0x927653,.38,.62],window:[0x335a61,.15,.52],lens:[0x1c505b,.10,.46],
    etched:[0xd2d7c8,.51,.21],cable:[0x282e2d,.67,.08],witness:[0xacc6ba,.32,.24,0x19372b]
  };
  const materials=Object.fromEntries(Object.entries(styles).map(([key,[color,roughness,metalness,emissive=0]])=>
    [key,new T.MeshStandardMaterial({name:"Scout "+key,color,roughness,metalness,emissive})]));
  const core=new T.Group(),left=new T.Group(),right=new T.Group();
  core.name="Scout instrument enclosure";left.name="Scout left drive wheel";right.name="Scout right drive wheel";
  core.scale.set(targetSize[0]/76,targetSize[1]/128,targetSize[2]/66);
  core.position.z=caseProxy.pose[2]-.037*(targetSize[2]/.066);
  for(const g of [left,right])g.scale.setScalar(.001*wheelScale);
  links.body.add(core);links.left.add(left);links.right.add(right);
  const buckets=new Map(),helper=new T.Object3D(),euler=new T.Euler();
  function place(parent,geo,mat,p=[0,0,0],r=[0,0,0],size=[1,1,1]){
    const key=parent.uuid+geo.uuid+mat;
    if(!buckets.has(key))buckets.set(key,{parent,geo,mat,transforms:[]});
    helper.position.fromArray(p);helper.scale.fromArray(size);
    helper.quaternion.setFromEuler(euler.set(...r));helper.updateMatrix();
    buckets.get(key).transforms.push(helper.matrix.clone());
  }
  // Four radiused corners form each horizontal section of a single casting.
  // Duplicated cap rings retain a flat machined shoulder beside the formed edge.
  function casting(layers){
    const vertices=[],indices=[],sides=28;
    function ring([z,length,width,r,dx=0,dy=0]){
      const start=vertices.length/3;
      for(let corner=0;corner<4;corner++){
        const sx=corner===0||corner===3?1:-1,sy=corner<2?1:-1;
        for(let i=0;i<7;i++){
          const a=corner*Math.PI/2+i*Math.PI/12;
          vertices.push(dx+sx*(length/2-r)+r*Math.cos(a),dy+sy*(width/2-r)+r*Math.sin(a),z);
        }
      }
      return start;
    }
    let previous;
    layers.forEach(layer=>{
      const current=ring(layer);
      if(previous!==undefined)for(let i=0;i<sides;i++){
        const j=(i+1)%sides;indices.push(previous+i,previous+j,current+j,previous+i,current+j,current+i);
      }
      previous=current;
    });
    for(const [layer,top] of [[layers[0],false],[layers.at(-1),true]]){
      const edge=ring(layer),center=vertices.length/3;vertices.push(layer[4]||0,layer[5]||0,layer[0]);
      for(let i=0;i<sides;i++){
        const j=(i+1)%sides;indices.push(center,edge+(top?i:j),edge+(top?j:i));
      }
    }
    const g=new T.BufferGeometry();g.setAttribute("position",new T.Float32BufferAttribute(vertices,3));
    g.setIndex(indices);g.computeVertexNormals();return g;
  }
  function turned(profile,count=48){return new T.LatheGeometry(profile.map(([r,y])=>new T.Vector2(r,y)),count);}
  function annulus(r,inside,half,count=48){
    return turned([[inside,-half],[r-.20,-half],[r,-half+.18],[r,half-.18],[r-.20,half],[inside,half],[inside,-half]],count);
  }
  const cube=new T.BoxGeometry(1,1,1);
  const screw=turned([[.80,-.32],[1.73,-.32],[1.94,-.09],[1.94,.26],[1.55,.53],[.81,.53],[.72,.29],[.72,-.12]],12);
  const socket=new T.CylinderGeometry(.75,.75,.25,6);
  function screwAt(parent,p,rotation=[Math.PI/2,0,0],size=1){
    place(parent,screw,"alloy",p,rotation,[size,size,size]);
    place(parent,socket,"ink",p,rotation,[size,size,size]);
  }
  function line(points,radius){return new T.TubeGeometry(new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p))),34,radius,8,false);}
  // The lower pan and bumper leave 4 mm between the case and the optical axle plane.
  place(core,casting([[4,56,101,11],[5.5,61,105,11],[10.5,69,116,10],[20,70,120,9]]),"belly");
  place(core,casting([[15.6,69,118,9],[17.0,74,124,10],[19.2,75,125,10],[21,71,121,9]]),"ink");
  place(core,casting([[20,69,121,8],[24,73,127,9],[44,73,127,11],[50.7,67,120,10]]),"frame");
  place(core,casting([[49.7,66,119,10],[51,68,121,10],[52,66,120,10]]),"ink");
  place(core,casting([[51.8,66,120,10],[54.8,70,124,11],[59.7,66,121,11],[64.1,57,110,10],[66.4,51,102,9]]),"belly");
  // The removable pressed cover wraps only the upper service aperture. Exposed
  // graphite shoulders, silver clips and a rear service plate remain visible.
  place(core,casting([[64.0,47,89,7,-2],[65.4,49,92,8,-2],[68.3,44,86,7,-2],[69.7,39,82,6,-2]]),"amber");
  place(core,casting([[69.55,25,49,4,-3],[70,24,48,4,-3]]),"belly");
  for(const y of [-49.5,49.5])for(const x of [-20.8,19.3])screwAt(core,[x,y,64.2],undefined,.78);
  for(const y of [-48,48]){
    place(core,casting([[61,12,7,2],[65.8,10,5.7,2]]),"blackAlloy",[-.8,y,0]);
    place(core,cube,"alloy",[-.8,y,66.05],[0,0,0],[5.4,2.4,.55]);
  }
  for(const y of [-5.6,0,5.6])place(core,cube,"etched",[-3.8,y,70.1],[0,0,-.32],[8.1,1.12,.24]);
  // Forward is +X during outbound travel. Two precision apertures share a sealed bezel.
  const xFace=[0,0,-Math.PI/2];
  const eyering=turned([[2.45,-.5],[4.2,-.5],[4.56,-.15],[4.56,.65],[3.95,1.25],[2.8,1.25],[2.5,.75],[2.45,-.5]]);
  const glass=turned([[0,-.27],[2.52,-.27],[2.38,.04],[1.65,.19],[0,.21]],32);
  place(core,casting([[0,42,14,3],[1.0,43,14.8,3],[2.0,41,13.8,3]]),"ink",
    [35.1,0,42],[0,Math.PI/2,Math.PI/2]);
  for(const [y,s] of [[-11,1],[10.2,.75]]){
    place(core,eyering,"blackAlloy",[36.78,y,42],xFace,[s,s,s]);
    place(core,glass,"lens",[37.58,y,42],xFace,[s,s,s]);
  }
  place(core,annulus(2.05,.90,.47,24),"alloy",[36.45,20.8,42],xFace);
  place(core,glass,"witness",[37.03,20.8,42],xFace,[.40,.52,.40]);
  for(const s of [-1,1]){
    const motor=turned([[2,-11],[6.6,-11],[9,-8.9],[9.4,-5.5],[9.4,5.6],[8.4,7],[5.8,7],[5.8,8.8],[2,8.8]],40);
    place(core,motor,"blackAlloy",[0,s*56.2,3.0],[s<0?Math.PI:0,0,0]);
    const rail=turned([[0,-12],[2.7,-12],[3.5,-11.2],[3.5,10.7],[2.8,12],[0,12]],32);
    place(core,rail,"alloy",[0,s*65,0]);
    const strain=turned([[0,-1.3],[2.0,-1.3],[2.65,-.78],[2.65,.9],[1.65,1.4],[0,1.4]],16);
    place(core,strain,"bronze",[-18,s*60.0,30],[s<0?Math.PI:0,0,0]);
    place(core,line([[-18,s*60.1,30],[-21,s*62,29],[-21.8,s*63.5,23],[-14,s*63,19],[-8.2,s*60,12]],1.06),"cable");
    const cartridge=casting([[0,31,10,2],[1.4,29,8.8,2]]);
    place(core,cartridge,"edge",[-7,s*62.3,35],[Math.PI/2*s,0,0]);
    for(let j=0;j<5;j++)place(core,cube,"ink",[-16.4+j*4.5,s*63.52,35],[0,.27,0],[1.46,.48,5.52]);
  }
  // A rotating tire is built around the source wheel's Y axis. Its shoulder
  // tread reaches the measured 24 mm radius; recessed hub openings are real gaps.
  const tire=turned([[11.7,-14.8],[15.3,-15.6],[19.3,-14.6],[21.8,-12.6],[22.75,-9.2],
    [22.95,1.8],[22.85,11.2],[22.05,15.6],[20.4,17.5],[17.5,18.9],[13.6,18.9],[11.7,17.0],[11.7,-14.8]],72);
  const rim=turned([[9.0,-13],[12.1,-13],[13.45,-10],[13.60,13.1],[15.65,15.55],[16.1,16.0],
    [15.82,17.23],[14.5,17.65],[12.1,16.15],[11.35,12.9],[9.0,12.45],[9.0,-13]],64);
  const hub=turned([[0,13.4],[5.7,13.4],[7.3,15.1],[7.15,18.2],[4.9,19.1],[4.1,21.1],[3.15,21.45],[0,21.45]],40);
  const chevron=(side)=>{
    const outline=[[-.101,1.35],[.067,1.35],[.218,10.4],[.203,14.4],[.099,14.4],[-.068,6.2]];
    const verts=[],idx=[];
    for(const radius of [22.24,24])for(const [a,v] of outline){
      const r=radius-Math.pow(v/15.5,3)*1.8;verts.push(r*Math.sin(a),1.3+side*v,r*Math.cos(a));
    }
    const n=outline.length;
    for(let i=1;i<n-1;i++)idx.push(0,i+1,i,n,n+i,n+i+1);
    for(let i=0;i<n;i++){const j=(i+1)%n;idx.push(i,j,n+j,i,n+j,n+i);}
    if(side<0)for(let j=0;j<idx.length;j+=3)[idx[j],idx[j+1]]=[idx[j+1],idx[j]];
    const g=new T.BufferGeometry();g.setAttribute("position",new T.Float32BufferAttribute(verts,3));g.setIndex(idx);
    const flat=g.toNonIndexed();flat.computeVertexNormals();return flat;
  };
  const lugs=[chevron(-1),chevron(1)],bead=annulus(18.27,17.78,.25,64),rimLip=annulus(14.85,14.30,.29,64);
  const spoke=casting([[0,4.8,8.2,1.65],[1.7,4.3,7.9,1.5]]);
  for(const [parent,sign] of [[left,1],[right,-1]]){
    const face=new T.Group();face.name="Rotating wheel assembly";if(sign<0)face.rotation.x=Math.PI;parent.add(face);
    place(face,tire,"tread");place(face,rim,"blackAlloy");place(face,hub,"alloy");
    place(face,bead,"bead",[0,18.68,0]);place(face,rimLip,"alloy",[0,16.98,0]);
    for(let j=0;j<24;j++)for(let k=0;k<2;k++)place(face,lugs[k],"tread",[0,0,0],[0,Math.PI*(2*j+.38*k)/24,0]);
    for(let j=0;j<5;j++){
      const a=j*2*Math.PI/5;
      place(face,spoke,"blackAlloy",[9*Math.sin(a),15.4,9*Math.cos(a)],[-Math.PI/2,0,a]);
      screwAt(face,[9.9*Math.sin(a),17.24,9.9*Math.cos(a)],[0,0,0],.72);
    }
    place(face,annulus(3.7,2.65,.30,24),"blackAlloy",[0,21.41,0]);
    place(face,new T.CylinderGeometry(2.46,2.68,1.85,6),"bronze",[0,22.09,0]);
  }
  for(const {parent,geo,mat,transforms} of buckets.values()){
    const object=new T.InstancedMesh(geo,materials[mat],transforms.length);
    transforms.forEach((transform,i)=>object.setMatrixAt(i,transform));
    object.castShadow=true;object.receiveShadow=true;parent.add(object);
  }
  return {body:core,left,right};
}
