/* Link-local optics for the two independently actuated parallel pickup arms.
   The shoulder, elbow and wrist rotate around the physical +Y axes. Dimensions
   of each boom and its endpoint are taken from its own two joint centres. */
function pivotScoutTooling(T) {
  const coat=(name,color,roughness,metalness)=>new T.MeshStandardMaterial({name,color,roughness,metalness});
  const enamel=coat("Warm white cast aluminium",0xdcdcd2,.32,.36);
  const ivory=coat("Pearl inspection cover",0xe8e6dd,.28,.27);
  const iron=coat("Graphite motor casting",0x38484b,.37,.68);
  const insert=coat("Vapour-blasted aluminium",0x8d9d9d,.33,.72);
  const bright=coat("Turned steel",0xc5cbca,.22,.86);
  const tread=coat("Jaw nitrile insert",0x2e3535,.83,.025);
  const cable=coat("Lead insulation",0x394341,.59,.025);
  const amber=coat("Torque witness ochre",0xd99331,.46,.24);
  const steel=new T.CylinderGeometry(1,1,1,36),hex=new T.CylinderGeometry(1,1,1,6),cache=new Map();
  function place(parent,geo,mat,xyz,name,scale) {
    const m=new T.Mesh(geo,mat);m.name=name;m.position.fromArray(xyz);
    if(scale)m.scale.fromArray(scale);
    parent.add(m);return m;
  }
  function roundedRect(x0,z0,x1,z1,r) {
    const s=new T.Shape();
    r=Math.min(r,(x1-x0)/2,(z1-z0)/2);
    s.moveTo(x0+r,z0);s.lineTo(x1-r,z0);s.quadraticCurveTo(x1,z0,x1,z0+r);
    s.lineTo(x1,z1-r);s.quadraticCurveTo(x1,z1,x1-r,z1);
    s.lineTo(x0+r,z1);s.quadraticCurveTo(x0,z1,x0,z1-r);
    s.lineTo(x0,z0+r);s.quadraticCurveTo(x0,z0,x0+r,z0);s.closePath();return s;
  }
  function profile(parent,shape,y,t,mat,label,bevel=.55) {
    const b=Math.min(bevel,t*.22);
    const g=new T.ExtrudeGeometry(shape,{depth:t-2*b,bevelThickness:b,bevelSize:b,
      bevelSegments:3,curveSegments:7,steps:1});
    g.translate(0,0,-t/2+b);g.rotateX(Math.PI/2);
    return place(parent,g,mat,[0,y,0],label);
  }
  function disk(parent,x,y,z,r,thick,finish,label,bolt=false) {
    return place(parent,bolt?hex:steel,finish,[x,y,z],label,[r,thick,r]);
  }
  function annulus(outer,inner,thickness) {
    const k=[outer,inner,thickness].join("/");
    if(!cache.has(k)) {
      const s=new T.Shape();s.absarc(0,0,outer,0,2*Math.PI,false);
      const h=new T.Path();h.absarc(0,0,inner,0,2*Math.PI,true);s.holes.push(h);
      const b=Math.min(.18,thickness*.15),g=new T.ExtrudeGeometry(s,{depth:thickness-2*b,
        bevelThickness:b,bevelSize:b,bevelSegments:2,curveSegments:22});
      g.translate(0,0,-thickness/2+b);g.rotateX(Math.PI/2);cache.set(k,g);
    }
    return cache.get(k);
  }
  function bearing(parent,x,z,sign,y0,r) {
    const piece=(outer,inner,width,mat,dist,label)=>place(parent,annulus(outer,inner,width),mat,
      [x,sign*(y0+dist),z],label);
    disk(parent,x,sign*(y0+.15),z,r,1.3,iron,"Servo access flange");
    piece(r*.91,r*.73,1.18,insert,.82,"Turned bearing retainer");
    piece(r*.69,r*.58,.61,tread,1.14,"Dust lip");
    disk(parent,x,sign*(y0+1.38),z,r*.54,.68,bright,"Pivot end journal");
    disk(parent,x,sign*(y0+1.81),z,r*.25,.40,iron,"Spindle locking hex",true);
    for(let j=0;j<5;j++){
      const a=2*Math.PI*(j+.125)/5,px=x+r*.813*Math.cos(a),pz=z+r*.813*Math.sin(a);
      disk(parent,px,sign*(y0+1.49),pz,.69,.20,iron,"Flange socket",true);
    }
  }
  function pathTube(parent,points,r,finish,label) {
    const curve=new T.CatmullRomCurve3(points.map(v=>new T.Vector3(...v)));
    return place(parent,new T.TubeGeometry(curve,22,r,8,false),finish,[0,0,0],label);
  }
  function boom(parent,tag,delta,side) {
    const group=new T.Group();group.scale.setScalar(.001);parent.add(group);
    const [dx,dy,dz]=delta.map(v=>v*1000),length=Math.hypot(dx,dz);
    if(Math.abs(dy)>.01||length<48||length>145)throw Error("Unexpected pivot geometry "+tag);
    group.rotation.y=-Math.atan2(dz,dx);
    const upper=tag==="upper",large=upper?11.2:9.5,small=upper?9.2:7.6,t=upper?10.8:9.7;
    const s=new T.Shape();s.moveTo(-large,0);
    s.bezierCurveTo(-large,large*.73,-large*.64,large,0,large);
    s.bezierCurveTo(length*.18,large*1.04,length*.35,7.8,length*.53,7.45);
    s.bezierCurveTo(length*.78,6.7,length-small,small,length,small);
    s.bezierCurveTo(length+small*1.31,small,length+small*1.31,-small,length,-small);
    s.bezierCurveTo(length*.85,-small,length*.59,-4.8,length*.46,-5.0);
    s.bezierCurveTo(length*.23,-5.2,length*.15,-large,0,-large);
    s.bezierCurveTo(-large*.62,-large,-large,-large*.62,-large,0);s.closePath();
    const window=roundedRect(length*.27,-1.12,length*.61,2.18,1.37);
    s.holes.push(window);
    profile(group,s,0,t,enamel,"Hollow die-cast "+tag+" arm",.79);
    // Separate dark gasket and curved flush inspection plate follow the casting.
    const cover=new T.Shape();
    cover.moveTo(length*.14,6.25);cover.bezierCurveTo(length*.28,7.8,length*.54,6.1,length*.76,5.3);
    cover.quadraticCurveTo(length*.815,4.95,length*.80,2.87);
    cover.bezierCurveTo(length*.58,3.37,length*.34,5.0,length*.16,4.30);
    cover.quadraticCurveTo(length*.12,4.30,length*.14,6.25);
    profile(group,cover,side*(t/2+.31),.65,iron,"Access cover gasket",.13);
    profile(group,cover,side*(t/2+.71),.40,ivory,"Powder-coated access cover",.12);
    for(const [x,z] of [[.18,5.35],[.745,4.3]]){
      disk(group,length*x,side*(t/2+1.02),z,.72,.22,iron,"Countersunk cover screw",true);
    }
    // Cable and gland are both rigidly mounted on this member. No animated
    // hose spans the hinge, and the renderer never computes inverse kinematics.
    const inner=-side*(t/2+.71);
    pathTube(group,[[length*.13,inner,-6.2],[length*.22,inner,-5.4],[length*.48,inner,-3.5],
      [length*.74,inner,-4.45],[length*.86,inner,-5.7]],.73,cable,"Encased motor supply");
    for(const f of [.23,.66]){
      profile(group,roundedRect(length*f-.88,-6.1,length*f+.88,-3.1,.40),inner,.7,iron,"Cable keeper",.13);
    }
    bearing(group,0,0,side,t/2+.33,large*.85);
    // A narrower bronze/steel eye is visible behind the next motor joint.
    place(group,annulus(small*.86,small*.54,1.38),insert,[length,-side*(t/2+.37),0],"Distal pivot eye");
    disk(group,length,-side*(t/2+.59),0,small*.47,.9,iron,"Captured cross pin");
    const mark=roundedRect(length*.805,2.72,length*.86,3.65,.33);
    profile(group,mark,side*(t/2+.20),.35,amber,"Handed torque witness",.09);
  }
  function wrist(parent,side,vis) {
    const g=new T.Group();g.scale.setScalar(.001);parent.add(g);
    // The opposed slider axis is transverse; reference pose is the hinge centre.
    const w=Math.max(10,Math.min(19,(vis?.size?.[0]||.013)*1000));
    profile(g,roundedRect(-8,-6.7,w*.65,6.7,3.1),0,10.1,iron,"Wrist reducer");
    profile(g,roundedRect(-5.8,-5.1,w*.55,5.1,2.6),side*5.6,1.2,enamel,"Wrist end cover",.30);
    bearing(g,0,0,side,6.2,5.55);
    disk(g,2.3,-side*4.3,-2.0,2.25,9.5,insert,"Sliding-jaw guide ferrule");
  }
  function pad(parent,side,visuals){
    const p=new T.Group();parent.add(p);p.scale.setScalar(.001);
    const face=visuals.find(v=>v.name==="face"),cross=visuals.find(v=>v.name==="cross");
    if(!face||!cross||visuals.length!==2)throw Error("A friction jaw requires its face and transverse slide");
    const [x,y,z]=face.size.map(v=>v*1000),hx=x/2,hz=z/2;
    const faceGroup=new T.Group();faceGroup.position.fromArray(face.pose.slice(0,3).map(v=>v*1000));
    faceGroup.quaternion.fromArray(face.pose,3);p.add(faceGroup);
    // The nitrile contact surface is at the measured inner y face. Its lowest
    // edge stays within the jaw. There is no shelf extending below the part.
    profile(faceGroup,roundedRect(-hx+.45,-hz+.45,hx-.45,hz-.45,2.1),
      -side*(y/2-.88),1.76,tread,"Friction pad / inner contact face",.23);
    profile(faceGroup,roundedRect(-hx+.54,-hz+.53,hx-.54,hz-.53,2.1),
      0,2.66,iron,"Jaw backing shoe",.27);
    const cheek=roundedRect(-hx+1.43,-hz+1.80,hx-1.43,hz-1.80,3.1);
    cheek.holes.push(roundedRect(-hx*.42,-1.40,hx*.42,1.40,1.35));
    profile(faceGroup,cheek,side*(y/2-.88),1.66,insert,"Palm access plate",.27);
    for(const dir of [-1,1])disk(faceGroup,dir*(hx-4.7),side*(y/2-.17),hz-4.2,
      .89,.30,iron,"Jaw face retainer",true);
    const [sx,sy,sz]=cross.size.map(v=>v*1000),slide=new T.Group();
    slide.position.fromArray(cross.pose.slice(0,3).map(v=>v*1000));slide.quaternion.fromArray(cross.pose,3);p.add(slide);
    profile(slide,roundedRect(-sx/2+.15,-sz/2+.15,sx/2-.15,sz/2-.15,.55),0,sy,bright,
      "Transverse prismatic jaw runner",.12);
  }
  return {boom,wrist,pad};
}
