/* Original architectural shell for eye-level cameras. Coordinates and parts are in metres. */
function factoryInterior(T,scene,annex=null) {
  const group=new T.Group();
  group.name="Assembly hall interior";
  group.visible=false;
  const box=new T.BoxGeometry(1,1,1), tube=new T.CylinderGeometry(.5,.5,1,12);
  const palette={
    panel:[0xb5b8ae,.68,.15], lower:[0x899691,.75,.09],
    frame:[0x394d51,.44,.54], galvanized:[0x94a2a0,.42,.59],
    seam:[0x596a68,.69,.27], gasket:[0x313e3d,.82,.06],
    shutter:[0x7a8b88,.45,.51], door:[0x526f6e,.52,.29],
    flashing:[0xb18b40,.60,.22], roof:[0xa3a9a2,.67,.27],
    glazing:[0xa0bec7,.38,.12,0x3b4e54], opal:[0xe8e5d3,.43,.04,0xb0ac92]
  };
  const batches=new Map(), matrix=new T.Object3D(), yAxis=new T.Vector3(0,1,0);
  function instance(shape,finish,center,size,rotation) {
    const key=finish+(shape===box?"-box":"-round");
    if(!batches.has(key))batches.set(key,{shape,finish,matrices:[]});
    matrix.position.fromArray(center);matrix.scale.fromArray(size);
    if(rotation)matrix.quaternion.copy(rotation);else matrix.quaternion.identity();
    matrix.updateMatrix();batches.get(key).matrices.push(matrix.matrix.clone());
  }
  function part(finish,x,y,z,a,b,c){instance(box,finish,[x,y,z],[a,b,c]);}
  function member(finish,a,b,width,depth=width,shape=box) {
    const p=new T.Vector3(...a),d=new T.Vector3(...b).sub(p),length=d.length();
    const center=p.addScaledVector(d,.5).toArray();
    instance(shape,finish,center,[width,length,depth],new T.Quaternion().setFromUnitVectors(yAxis,d.normalize()));
  }
  // Wall coordinates are distance along the wall, distance into the room, and height.
  // The slab footprint is x -6.6..12.6 and y -5.55..9.35. Fixed bays leave all
  // equipment and independently measured vehicle and Scout trajectories inside.
  function wall(which,edge,start,end,count) {
    const pitch=(end-start)/count;
    const world=(s,d,z)=>which==="south"?[s,edge+d,z]:[edge+(which==="east"?-d:d),s,z];
    function panel(f,s,d,z,w,t,h) {
      const [x,y]=world(s,d,z);
      if(which==="south")part(f,x,y,z,w,t,h);else part(f,x,y,z,t,w,h);
    }
    const opening=which==="east"&&annex?annex.transfer_aisle_bounds_xy_m.slice(2):null;
    function face(f,s,d,z,w,t,h) {
      const a=s-w/2,b=s+w/2,bottom=z-h/2,top=z+h/2;
      if(!opening||bottom>=annex.clear_height_m||b<=opening[0]||a>=opening[1]){
        panel(f,s,d,z,w,t,h);return;
      }
      // Separate solids on both sides and above the clear opening.
      const lo=Math.max(a,opening[0]),hi=Math.min(b,opening[1]);
      if(lo>a)panel(f,(a+lo)/2,d,z,lo-a,t,h);
      if(b>hi)panel(f,(hi+b)/2,d,z,b-hi,t,h);
      if(top>annex.clear_height_m)panel(f,(lo+hi)/2,d,(top+annex.clear_height_m)/2,hi-lo,t,top-annex.clear_height_m);
    }
    function bar(f,s,d,z,e,n,h,r){
      if(opening&&Math.min(z,h)-r/2<annex.clear_height_m&&Math.max(s,e)+r/2>opening[0]&&Math.min(s,e)-r/2<opening[1])return;
      member(f,world(s,d,z),world(e,n,h),r,r,tube);
    }
    if(opening){
      const [low,high]=opening,mid=(low+high)/2,clear=annex.clear_height_m;
      for(const p of [low-.065,high+.065]){
        panel("frame",p,0,clear/2,.13,.28,clear);
        panel("flashing",p,-.16,.52,.12,.028,1.04);
      }
      panel("frame",mid,0,clear+.12,high-low+.26,.32,.24);
      panel("opal",mid,-.17,clear+.12,high-low-.24,.025,.046);
    }
    for(let i=0;i<count;i++) {
      const s=start+(i+.5)*pitch,w=pitch-.030;
      const dock=(which==="west"&&i===2)||(which==="east"&&i===4);
      const personnel=(which==="south"&&i===3)||(which==="east"&&i===1);
      // A backing in the jamb recess closes all openings optically. Lower
      // panels, stem wall and actual door leaves have separate return depths.
      face("gasket",s,-.061,1.48,w+.032,.085,2.96);
      if(!dock&&!personnel) {
        face("lower",s,.013,.48,w,.10,.93);
        face("panel",s,.005,1.96,w,.085,1.96);
        for(const h of [.18,.94,1.96,2.88])face("seam",s,.06,h,w,.022,.018);
        for(let j=0;j<6;j++)face("panel",s+(j-2.5)*w/6,.061,1.96,.033,.021,1.79);
      } else if(dock) {
        // Goods shutter: stacked sections, insulated vision ports,
        // brush guides, end stops, bottom seal and covered overhead barrel.
        for(let j=0;j<16;j++)face("shutter",s,.018,.097+j*.170,w-.17,.094,.164);
        for(const offset of [-.57,0,.57]){
          face("gasket",s+offset,.070,1.71,.46,.024,.173);
          face("glazing",s+offset,.085,1.71,.413,.012,.128);
        }
        for(const sign of [-1,1]){
          face("frame",s+sign*(w*.5-.035),.092,1.41,.073,.17,2.82);
          face("flashing",s+sign*(w*.5-.035),.183,.38,.073,.012,.67);
        }
        face("gasket",s,.102,.037,w-.16,.045,.065);
        face("galvanized",s,.10,2.83,w+.09,.26,.30);
        if(which==="east"){
          for(const sign of [-1,1]){
            const p=s+sign*(w/2-.19);
            face("gasket",p,.35,.033,.19,.22,.064);
            bar("flashing",p,.35,.055,p,.35,.67,.11);
          }
          face("frame",s+w*.48,.203,1.35,.19,.095,.32);
          face("opal",s+w*.48,.258,1.43,.095,.015,.053);
        }
      } else {
        face("panel",s,.018,1.45,w,.10,2.89);
        face("frame",s,.087,1.08,1.10,.092,2.15);
        face("door",s,.142,1.05,.96,.035,2.04);
        face("gasket",s,.169,1.54,.57,.018,.55);
        face("glazing",s,.185,1.54,.50,.012,.48);
        face("galvanized",s,.166,.17,.96,.020,.26);
        face("galvanized",s+.30,.210,.98,.18,.07,.025);
      }
      // Translucent north-light glazing is a light diffuser with real opaque
      // mullions; it remains legible under both real-time and path-traced light.
      face("frame",s,-.031,3.47,w+.05,.14,.93);
      for(const sign of [-1,1])face("glazing",s+sign*w*.25,.049,3.47,w*.5-.050,.025,.78);
      face("galvanized",s,.085,3.47,.035,.049,.86);
      for(const h of [3.03,3.91])face("galvanized",s,.087,h,w+.01,.13,.054);
      face("panel",s,-.027,4.16,w+.01,.10,.43);
      face("frame",s,.038,4.38,w+.04,.17,.09);
      // Pressed-steel columns with flanges, grouted footings and two anchors.
      const p=start+i*pitch+.028;
      face("frame",p,.113,2.20,.067,.17,4.35);
      face("frame",p,.196,2.20,.132,.031,4.35);
      face("galvanized",p,.138,.033,.23,.25,.057);
      if(i%2===0&&!dock&&!personnel){
        bar("galvanized",s-w*.48,.094,2.64,s+w*.48,.094,2.64,.044);
        face("seam",s,.110,2.64,.035,.11,.095);
      }
    }
  }
  wall("west",-6.57,-5.52,9.04,6);
  wall("south",-5.51,-6.57,12.52,8);
  wall("east",12.53,-5.52,9.04,6);
  // Retain a short roof apron down the west storage edge. A clear opening
  // spans the operating aisle and both receiving cells. No gallery roof is
  // lowered over the model merely to fit the plan view.
  const west=-6.52,inner=-3.62,roofZ=4.39;
  for(let j=0;j<6;j++) {
    const y=-5.49+j*2.42,cy=y+1.21;
    const roofWidth=inner-west;
    part("roof",west+roofWidth/2,cy,roofZ,roofWidth,2.39,.064);
    for(let k=0;k<5;k++)part("galvanized",west+roofWidth/2,y+.21+k*.49,roofZ-.063,roofWidth,.058,.067);
    member("frame",[west,y,3.94],[inner,y,3.94],.085,.09);
    member("frame",[west,y,4.30],[inner,y,4.30],.085,.085);
    for(let k=0;k<4;k++){
      const step=roofWidth/4;
      member("frame",[west+step*k,y,3.96+(k%2)*.32],[west+step*(k+1),y,4.28-(k%2)*.32],.045,.041);
    }
    if(j%2===0){
      const x=inner-.48;
      for(const s of [-.47,.47])member("galvanized",[x,cy+s,4.33],[x,cy+s,3.78],.022,.022,tube);
      part("frame",x,cy,3.76,.19,1.26,.095);
      part("opal",x,cy,3.703,.145,1.17,.024);
    }
  }
  part("frame",inner,-5.49+7.26,4.27,.11,14.54,.19);
  // North return sits above the original north windows, well behind the racks.
  for(let i=0;i<8;i++){
    const x=-5.37+i*2.38;
    part("roof",x,8.56,4.39,2.35,.95,.069);
    part("glazing",x,9.045,2.92,2.35,.044,.72);
    part("panel",x,9.025,3.85,2.355,.11,.95);
    part("frame",x,8.095,4.28,2.39,.087,.150);
    member("frame",[x-1.16,8.97,3.29],[x-1.16,8.10,4.25],.061,.063);
  }
  for(const {shape,finish,matrices} of batches.values()){
    const [color,roughness,metalness,emissive=0]=palette[finish];
    const material=new T.MeshStandardMaterial({name:"Hall "+finish,color,roughness,metalness,emissive});
    const mesh=new T.InstancedMesh(shape,material,matrices.length);
    mesh.name="Hall interior "+finish;
    matrices.forEach((transform,index)=>mesh.setMatrixAt(index,transform));
    mesh.castShadow=finish!=="opal";mesh.receiveShadow=true;group.add(mesh);
  }
  scene.add(group);return group;
}
