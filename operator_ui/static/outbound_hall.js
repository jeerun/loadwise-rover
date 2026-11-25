/* The E shipping hall is a layout study in the same Z-up metre frame as A–D. */
function outboundHall(T, parent, floor, ext, surveyMaterials={}) {
  const env=ext.envelopes;
  const [seam,end,south,north]=floor, depth=north-south, mid=(north+south)/2;
  const box=new T.BoxGeometry(1,1,1), cylinder=new T.CylinderGeometry(.5,.5,1,24);
  const hex=new T.CylinderGeometry(.5,.5,1,6);
  const transform=new T.Object3D(), parts=new Map(), materials={};
  let owner="building";
  const finishes={
    slab:[0xa2aaa4,.79,.02],base:[0x3a4c51,.48,.45],galv:[0xb8bdba,.31,.76],
    blue:[0x396371,.45,.44],beam:[0xc27138,.44,.38],wood:[0xa58361,.76,.02],
    kraft:[0xb69a73,.84,0],tape:[0xc6b38e,.58,.02],label:[0xe1dcca,.68,0],
    graphite:[0x323b3c,.55,.28],yellow:[0xdfb05a,.44,.19],shell:[0x9ea89e,.57,.21],
    teal:[0x55796d,.45,.34],rubber:[0x293131,.76,.02],window:[0x637d84,.25,.62]
  };
  for(const [key,[color,roughness,metalness]] of Object.entries(finishes))
    materials[key]=new T.MeshStandardMaterial({color,roughness,metalness});
  // Material indices belong to the optical A–D survey used by the mixed orbit.
  // D's top-surface UVs are (world X/2, world Y/2), so the concrete continues
  // across the seam with the same grain, normal map, tint, scale and orientation.
  const survey={slab:68,wood:52,kraft:53,galv:11,beam:55,graphite:16};
  for(const [key,id] of Object.entries(survey)){
    const source=surveyMaterials["/World/GuardianFinish/Dispatch_"+String(id).padStart(3,"0")];
    if(source)materials[key]=source;
  }
  function identification(key,code,copy){
    const cv=document.createElement("canvas");cv.width=384;cv.height=144;
    const cx=cv.getContext("2d");
    cx.fillStyle="#e9e3ce";cx.fillRect(0,0,384,144);
    cx.fillStyle="#264b4e";cx.fillRect(0,0,26,144);
    cx.font="700 78px Arial";cx.fillText(code,44,82);
    cx.font="600 25px Arial";cx.fillText(copy,48,122);
    cx.fillStyle="#61716c";
    for(let i=0;i<17;i++)if(i%3!==1)cx.fillRect(275+i*4,27,2+i%2,66);
    const map=new T.CanvasTexture(cv);map.colorSpace=T.SRGBColorSpace;map.anisotropy=4;
    materials[key]=new T.MeshStandardMaterial({map,roughness:.66,metalness:.04});
  }
  function part(g,m,x,y,z,w,d,h,q) {
    const key=owner+g.uuid+m;
    if(!parts.has(key)) parts.set(key,{g,m,owner,poses:[]});
    transform.position.set(x,y,z);transform.scale.set(w,d,h);
    if(q) transform.quaternion.copy(q); else transform.quaternion.identity();
    transform.updateMatrix();parts.get(key).poses.push(transform.matrix.clone());
  }
  const rect=(...a)=>part(box,...a);
  const up=new T.Vector3(0,1,0);
  function strut(m,a,b,w,d,g=box) {
    const A=new T.Vector3(...a),B=new T.Vector3(...b),v=B.clone().sub(A),c=A.lerp(B,.5);
    part(g,m,c.x,c.y,c.z,w,v.length(),d,new T.Quaternion().setFromUnitVectors(up,v.normalize()));
  }
  function pallet(x,y,z,w=1.14,d=.9) {
    for(const k of [-1,0,1])rect("wood",x+k*w*.36,y,z+.043,.095,d,.086);
    for(let i=0;i<7;i++)rect("wood",x,y+(i-3)*d/7,z+.1,w,d*.122,.031);
  }
  function carton(x,y,z,w,d,h) {
    rect("kraft",x,y,z+h/2,w,d,h);rect("tape",x,y,z+h+.001,.051,d,.002);
    rect("label",x+w*.19,y-d/2-.001,z+h*.59,.104,.003,.052);
    for(let k=0;k<4;k++)rect("graphite",x+w*.19-.035+k*.010,y-d/2-.003,z+h*.58,.004,.002,.021);
  }
  rect("base",(seam+end)/2,mid,-.105,end-seam,depth,.13);
  // The vertical plinth remains visible at the cutaway's edge.
  const concrete=new T.PlaneGeometry(end-seam,depth),uv=concrete.attributes.uv,pos=concrete.attributes.position;
  for(let i=0;i<uv.count;i++)uv.setXY(i,(pos.getX(i)+(seam+end)/2)*.5,(pos.getY(i)+mid)*.5);
  part(concrete,"slab",(seam+end)/2,mid,0,1,1,1);
  const half=ext.entry_width_m/2, gateY=1.5, clear=env.portal_clear_height_m, lintel=env.portal_lintel_depth_m;
  for(const [a,b] of [[south,gateY-half],[gateY+half,north]]){
    rect("shell",seam,(a+b)/2,clear/2,env.portal_wall_thickness_m,b-a,clear);
    for(let y=a+.36;y<b;y+=.85)rect("galv",seam+.082,y,clear/2,.016,.022,clear);
  }
  rect("beam",seam,gateY,clear+lintel/2,env.portal_wall_thickness_m,ext.entry_width_m,lintel);
  for(const y of [gateY-half-.057,gateY+half+.057]){
    rect("blue",seam,y,clear/2,.158,.11,clear);rect("yellow",seam+.083,y,.53,.012,.11,.67);
  }
  for(let x=seam+3;x<end;x+=3)rect("base",x,mid,.001,.007,depth,.002);
  for(let y=south+3;y<north;y+=3)rect("base",(seam+end)/2,y,.002,end-seam,.006,.002);
  for(const y of [.46,2.54]){
    for(let x=seam+.47;x<end-.35;x+=1.15)rect("yellow",x,y,.003,.68,.035,.003);
  }
  // North cutaway wall and daylight band. The transfer aisle is open at the west seam.
  for(let x=seam+1.5;x<end;x+=3){
    rect("shell",x,north-.04,1.22,2.98,.08,2.44);
    rect("window",x,north-.05,2.98,2.96,.07,1.06);
    for(const offset of [-1.45,0,1.45])rect("galv",x+offset,north-.10,2.98,.055,.08,1.07);
    rect("blue",x+1.42,north-.19,2.06,.15,.23,4.12);
    rect("galv",x,north-.13,3.57,3,.15,.13);
    rect("base",x,north-.08,.14,3,.15,.28);
    rect("galv",x,north-.15,3.98,3,.10,.09);
    for(let i=0;i<6;i++){
      const a=x-1.5+i*.5;
      strut("blue",[a,north-.17,i%2?3.60:3.97],[a+.5,north-.17,i%2?3.97:3.60],.041,.032);
      rect("galv",a+.24,north-.093,1.37,.024,.031,2.04);
    }
  }
  // A closed sectional shutter occupies the stock-free end bay of the existing
  // north wall. Its guides, glazing and sill stay inside that wall's 0.32 m depth.
  const doorX=end-1.49, doorY=north-.21;
  rect("rubber",doorX,doorY,1.54,2.63,.09,3.08);
  for(let j=0;j<12;j++){
    const z=.175+j*.25;
    rect("galv",doorX,doorY-.05,z,2.51,.052,.237);
    if(j===7)for(const dx of [-.78,0,.78]){
      rect("rubber",doorX+dx,doorY-.078,z,.49,.018,.16);
      rect("window",doorX+dx,doorY-.09,z,.436,.012,.114);
    }
  }
  rect("base",doorX,doorY-.035,3.18,2.82,.135,.27);
  for(const dx of [-1.32,1.32]){
    rect("blue",doorX+dx,doorY-.02,1.55,.085,.14,3.10);
    rect("yellow",doorX+dx,doorY-.095,.50,.089,.013,.75);
  }
  for(const [rackNumber,[x,y]] of ext.racks.entries()){
    const [w,d,h]=ext.rack_size_m;
    for(const dx of [-w/2,0,w/2])for(const dy of [-d/2,d/2]){
      rect("galv",x+dx,y+dy,.025,.21,.20,.05);rect("blue",x+dx,y+dy,h/2,.083,.091,h);
      rect("yellow",x+dx,y+dy-.006,.268,.124,.109,.426);
      rect("base",x+dx,y+dy-.062,.39,.122,.008,.094);
      for(let z=.23;z<h-.05;z+=.25)rect("graphite",x+dx,y+dy-.047,z,.018,.003,.035);
    }
    for(const sign of [-1,1])for(let level=0;level<3;level++)
      strut("galv",[x+sign*w/2,y-d/2,.17+level*1.05],[x+sign*w/2,y+d/2,1.2+level*1.05],.036,.031);
    for(const z of [.17,1.37,2.56]){
      for(const dy of [-d/2,d/2]){
        rect("beam",x,y+dy,z,w+.1,.080,.115);
        rect("graphite",x,y+dy-.041,z-.046,w+.086,.005,.014);
        for(const dx of [-w/2,0,w/2]){
          rect("beam",x+dx,y+dy,z,.112,.103,.21);
          for(const dz of [-.069,.069])strut("galv",[x+dx,y+dy-.054,z+dz],[x+dx,y+dy-.063,z+dz],.024,.024,hex);
        }
      }
      rect("galv",x,y,z-.024,w,d-.12,.032);
      for(let j=0;j<3;j++){
        const px=x+(j-1)*1.47;pallet(px,y,z+.066);
        const industrialBin=(j+rackNumber+(z>2?1:0))%4===2;
        if(industrialBin){
          rect("teal",px,y,z+.53,1.04,.78,.69);
          for(const dy of [-.39,.39]){
            rect("base",px,y+dy,z+.858,1.07,.036,.056);
            for(let r=0;r<6;r++)rect("blue",px-.46+r*.182,y+dy,z+.48,.031,.032,.53);
          }
          rect("label",px+.24,y-.398,z+.61,.20,.013,.113);
        }else{
          const layers=(j+rackNumber)%2?2:1;
          for(let k=0;k<2;k++)for(let row=0;row<2;row++)for(let tier=0;tier<layers;tier++){
            const boxHeight=layers===1?.57+.12*((j+row)%2):.365;
            carton(px+(k-.5)*.52,y+(row-.5)*.42,z+.185+tier*boxHeight,.50,.395,boxHeight);
          }
        }
      }
    }
    const tag="rack-id-"+rackNumber;
    identification(tag,"E"+String(rackNumber+1).padStart(2,"0"),"OUTBOUND STOCK");
    rect("blue",x,y-d/2,h-.14,1.06,.09,.26);
    rect(tag,x,y-d/2-.052,h-.14,.72,.015,.24);
  }
  const [bx,by]=ext.belt_xy_m;
  for(const s of [-1,1]){
    rect("teal",bx,by+s*.44,.57,4.5,.085,.19);
    strut("galv",[bx-2.15,by+s*.49,.70],[bx+2.15,by+s*.49,.70],.026,.026,cylinder);
    for(const t of [-1,0,1]){
      rect("base",bx+t*1.91,by+s*.35,.28,.083,.08,.56);
      rect("galv",bx+t*1.91,by+s*.35,.022,.16,.17,.044);
      for(const a of [-.051,.051])
        strut("graphite",[bx+t*1.91+a,by+s*.35,.043],[bx+t*1.91+a,by+s*.35,.055],.023,.023,hex);
    }
    rect("blue",bx,by+s*.35,.21,3.91,.052,.075);
    for(const t of [-1,1])
      strut("galv",[bx+t*1.91,by+s*.35,.22],[bx+t*1.57,by+s*.35,.505],.046,.032);
    for(let i=0;i<19;i++)strut("galv",[bx-2.12+i*.23,by+s*.475,.625],[bx-2.12+i*.23,by+s*.487,.625],.029,.029,hex);
  }
  for(let i=0;i<38;i++)
    strut("galv",[bx-2.12+i*.115,by-.395,.626],[bx-2.12+i*.115,by+.395,.626],.067,.067,cylinder);
  strut("blue",[bx+1.72,by+.53,.44],[bx+1.72,by+.89,.44],.22,.22,cylinder);
  for(let i=0;i<6;i++)rect("base",bx+1.72,by+.57+i*.043,.44,.245,.012,.23);
  rect("base",bx+1.43,by+.43,.39,.64,.13,.28);
  rect("yellow",bx-1.87,by-.472,.567,.255,.065,.13);
  strut("graphite",[bx-1.87,by-.50,.573],[bx-1.87,by-.51,.573],.066,.066,cylinder);
  carton(bx-.42,by,.661,.52,.33,.35);carton(bx+.65,by,.661,.38,.31,.26);
  const [sx,sy]=ext.service_xy_m;
  for(const side of [-1,1]){
    const x=sx+side*(ext.service_gap_m/2+env.service_side_center_offset_from_gap_m);
    rect("base",x,sy,.083,.80,1.7,.166);rect("teal",x,sy,.70,.82,1.70,1.10);
    rect("label",x,sy-.855,.84,.15,.005,.08);
    for(let i=0;i<8;i++)rect("graphite",x-.2+i*.048,sy-.859,.57,.02,.01,.16);
    rect("galv",x,sy,1.29,.86,1.76,.072);
    strut("blue",[x,sy-.46,1.42],[x,sy+.39,1.42],.20,.20,cylinder);
    for(const v of [-.58,.58]){
      rect("graphite",x-.214,sy+v,.44,.018,.028,.32);
      rect("galv",x,sy+v,.625,.68,.026,.026);
    }
    for(const dy of [-.38,.33])rect("base",x,sy+dy,1.366,.31,.081,.13);
    rect("graphite",x+.13,sy-.853,.84,.21,.017,.108);
    rect("window",x+.13,sy-.866,.84,.16,.008,.066);
  }
  const [dx,dy]=ext.dock_xy_m;
  for(let j=0;j<2;j++){
    const px=dx+j*env.pallet_spacing_m;
    const [w,d]=env.pallet_size_m;
    pallet(px,dy,.008,w,d);carton(px,dy,.128,.90,.71,.82);
    for(const sx of [-1,1]){
      rect("graphite",px+sx*.26,dy,.95,.025,.71,.004);
      for(const sy of [-1,1]){
        rect("graphite",px+sx*.26,dy+sy*.355,.536,.025,.007,.815);
        rect("yellow",px+sx*(w/2-.08),dy+sy*(d/2-.015),.002,.16,.03,.004);
      }
    }
  }
  for(const [x,y] of env.bench_centers_xy_m){
    for(const a of [-.69,.69])for(const b of [-.33,.33]){
      rect("galv",x+a,y+b,.46,.053,.053,.74);
      rect("galv",x+a,y+b,.096,.085,.043,.10);
      strut("rubber",[x+a,y+b-.026,.06],[x+a,y+b+.026,.06],.11,.11,cylinder);
      strut("galv",[x+a,y+b-.031,.06],[x+a,y+b+.031,.06],.038,.038,hex);
    }
    for(const b of [-.33,.33])rect("blue",x,y+b,.29,1.43,.042,.068);
    rect("base",x,y,.29,1.40,.66,.036);
    rect("teal",x,y,.84,1.61,.83,.10);
    if(x===env.bench_centers_xy_m.at(-1)[0]&&y===env.bench_centers_xy_m.at(-1)[1])owner="replaceableTooling";
    rect("blue",x+.37,y,.99,.46,.38,.21);rect("rubber",x-.38,y,.905,.41,.34,.023);
    rect("galv",x+.37,y-.198,.99,.32,.029,.065);
    strut("graphite",[x+.23,y-.228,.985],[x+.51,y-.228,.985],.021,.021,cylinder);
    owner="building";
  }
  const group=new T.Group();group.name="Outbound E · layout study";parent.add(group);
  const tools=new T.Group();tools.name="Far tooling bench / previous fixture setup";
  group.add(tools);group.userData.toolingTableAccessories=tools;
  for(const {g,m,owner,poses} of parts.values()){
    const mesh=new T.InstancedMesh(g,materials[m],poses.length);
    poses.forEach((p,i)=>mesh.setMatrixAt(i,p));mesh.receiveShadow=true;mesh.castShadow=m!=="slab";
    (owner==="replaceableTooling"?tools:group).add(mesh);
  }
  return group;
}
