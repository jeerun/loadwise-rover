// Proposed plant layout in world metres. None of these fixtures is a recorded actor.
function packingFloorBounds(zone){
  const [x0,x1,y0,y1]=zone.bounds_xy_m,[a,b,c,d]=zone.original_bounds_xy_m;
  return [Math.min(a,x0),Math.max(b,x1),Math.min(c,y0),Math.max(d,y1)];
}

function drawPackingPlan(c,zone,x,y,scale,selected){
  const [x0,x1,y0,y1]=zone.bounds_xy_m,[entryX]=zone.entry_xy_m,[ax0,ax1,ay0,ay1]=zone.transfer_aisle_bounds_xy_m;
  c.save();c.fillStyle=selected?"#293f47":"#1d303b";c.fillRect(x(x0),y(y1),(x1-x0)*scale,(y1-y0)*scale);
  c.strokeStyle=selected?"#e6b670":"#779497";c.lineWidth=selected?1.7:1;c.setLineDash([5,4]);c.beginPath();
  c.moveTo(x(entryX),y(ay0));for(const [a,b] of [[x0,y0],[x1,y0],[x1,y1],[x0,y1],[entryX,ay1]])c.lineTo(x(a),y(b));
  c.stroke();c.setLineDash([]);
  c.strokeStyle="#987d58";c.setLineDash([3,4]);c.beginPath();
  for(const edge of [ay0,ay1]){c.moveTo(x(ax0),y(edge));c.lineTo(x(ax1),y(edge));}c.stroke();c.setLineDash([]);
  for(const feature of zone.floor_features||[]){
    const profile=feature.profile_xz_m,lo=feature.center_y_m-feature.width_y_m/2,hi=lo+feature.width_y_m;
    for(let i=1;i<profile.length;i++){
      const [a,h0]=profile[i-1],[b,h1]=profile[i];
      c.fillStyle=feature.power_lead_xy_m?(i===2?"#d7a647":"#927b54"):(h0===h1?"#50646a":"#62757a");
      c.beginPath();c.moveTo(x(a),y(lo));c.lineTo(x(b),y(lo));c.lineTo(x(b),y(hi));c.lineTo(x(a),y(hi));c.closePath();c.fill();
    }
    c.strokeStyle="#cbad7e";c.lineWidth=.8;
    c.strokeRect(x(profile[0][0]),y(hi),(profile.at(-1)[0]-profile[0][0])*scale,(hi-lo)*scale);
    if(feature.power_lead_xy_m){
      c.strokeStyle="#a4ac9e";c.beginPath();
      feature.power_lead_xy_m.forEach(([a,b],i)=>{if(i)c.lineTo(x(a),y(b));else c.moveTo(x(a),y(b));});c.stroke();
    }
  }
  for(const item of zone.fixtures){
    const [a,b]=item.center_xy_m,[w,d]=item.size_xy_m;
    c.fillStyle={outfeed:"#456164",bench:"#7b7562",pallet:"#816849","supply-rack":"#925b39"}[item.kind];
    c.fillRect(x(a-w/2),y(b+d/2),w*scale,d*scale);
    c.lineWidth=1;c.strokeStyle="#a8af9e";
    c.strokeRect(x(a-w/2),y(b+d/2),w*scale,d*scale);
    if(item.kind==="outfeed"){c.beginPath();
      for(let t=-w/2+.18;t<w/2;t+=.30){c.moveTo(x(a+t),y(b-d*.42));c.lineTo(x(a+t),y(b+d*.42));}c.stroke();
    } else if(item.kind==="pallet"){
      c.beginPath();c.moveTo(x(a),y(b-d/2));c.lineTo(x(a),y(b+d/2));c.stroke();
    }
  }
  c.restore();
}

function buildPackingAnnex(T,scene,zone){
  const group=new T.Group();group.name="D · packing annex / planning layout";scene.add(group);
  const cube=new T.BoxGeometry(1,1,1),tube=new T.CylinderGeometry(.5,.5,1,16);
  const finishes={
    skirt:[0x425258,.57,.18],concrete:[0xb9b6a8,.83,.02],seam:[0x868c80,.84,.02],
    steel:[0x354c53,.51,.48],rail:[0x8d9e9c,.38,.74],wood:[0xad8560,.71,.05],beam:[0xad602f,.52,.30],
    despatch:[0x526f67,.62,.22],kraft:[0xbe9365,.92,.02],tape:[0xe4c996,.73,.04],
    rubber:[0x29353a,.81,.04],amber:[0xe3a44c,.61,.14],paper:[0xefedde,.84,.02]
  };
  const batches=new Map(),matrix=new T.Object3D(),axis=new T.Vector3(0,1,0),delta=new T.Vector3();
  function add(g,mat,x,y,z,w,d,h,rotation){
    const id=mat+(g===cube?"-flat":"-round");
    if(!batches.has(id))batches.set(id,{g,mat,items:[]});
    matrix.position.set(x,y,z);matrix.scale.set(w,d,h);matrix.quaternion.identity();
    if(rotation)matrix.quaternion.copy(rotation);
    matrix.updateMatrix();batches.get(id).items.push(matrix.matrix.clone());
  }
  function box(mat,x,y,z,w,d,h){add(cube,mat,x,y,z,w,d,h);}
  function shaft(mat,a,b,diameter){
    delta.set(b[0]-a[0],b[1]-a[1],b[2]-a[2]);const len=delta.length();
    const q=new T.Quaternion().setFromUnitVectors(axis,delta.normalize());
    add(tube,mat,(a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2,diameter,len,diameter,q);
  }
  function floorFeature(f){
    const root=new T.Group();root.name="Floor feature · "+f.id;root.userData.floorFeatureId=f.id;group.add(root);
    const faces=new Map(),lo=f.center_y_m-f.width_y_m/2,hi=lo+f.width_y_m;
    const points=f.profile_xz_m,cable=!!f.power_lead_xy_m;
    function quad(mat,...v){
      if(!faces.has(mat))faces.set(mat,{vertices:[],indices:[]});
      const {vertices,indices}=faces.get(mat),i=vertices.length/3;
      vertices.push(...v.flat());indices.push(i,i+1,i+2,i,i+2,i+3);
    }
    for(let n=1;n<points.length;n++){
      const [a,za]=points[n-1],[b,zb]=points[n],Z=x=>za+(x-a)/(b-a)*(zb-za);
      // All changes of material partition the exact surface, including the nosing and flush edging.
      const xs=[a,b],ys=[lo,hi];
      if(cable){
        for(let y=lo+.12;y<hi-.01;y+=.245)ys.push(y);
      }else{
        xs.push(a+.027,b-.027);ys.push(lo+.036,hi-.036);
        for(let x=a+.60;x<b-.10;x+=.6)xs.push(x,x+.004);
      }
      xs.sort((v,w)=>v-w);ys.sort((v,w)=>v-w);
      for(let j=1;j<xs.length;j++)for(let k=1;k<ys.length;k++){
        const u=xs[j-1],v=xs[j],s=ys[k-1],t=ys[k];
        let mat;
        if(cable)mat=(n===2&&k%2)?"amber":"rubber";
        else if(k===1||k===ys.length-1)mat="amber";
        else if(j===1||j===xs.length-1)mat="rail";
        else mat=(v-u<.006)?"rubber":"tread";
        quad(mat,[u,s,Z(u)],[v,s,Z(v)],[v,t,Z(v)],[u,t,Z(u)]);
      }
      // Real vertical side and underside close the thin extrusion at zero-elevation toes.
      quad("rubber",[a,lo,0],[b,lo,0],[b,lo,zb],[a,lo,za]);
      quad("rubber",[a,hi,za],[b,hi,zb],[b,hi,0],[a,hi,0]);
      quad("rubber",[a,hi,0],[b,hi,0],[b,lo,0],[a,lo,0]);
    }
    for(const [mat,face] of faces){
      const g=new T.BufferGeometry();g.name=f.id+"-"+mat;
      g.setAttribute("position",new T.Float32BufferAttribute(face.vertices,3));g.setIndex(face.indices);g.computeVertexNormals();
      const [color,roughness,metalness]=finishes[mat],surface=new T.Mesh(g,new T.MeshStandardMaterial({name:mat,color,roughness,metalness}));
      surface.name=f.id+" / "+mat;surface.userData.floorFeatureId=f.id;surface.receiveShadow=true;surface.castShadow=true;root.add(surface);
    }
    if(cable){
      const path=f.power_lead_xy_m.map(([x,y])=>[x,y,f.cable_radius_m]);
      const lead=new T.Group();lead.name="Power lead · "+f.id;lead.userData.pathXYZ=path;root.add(lead);
      const wireMat=new T.MeshStandardMaterial({name:"rubber",color:finishes.rubber[0],roughness:.84});
      for(let i=1;i<path.length;i++){
        const a=new T.Vector3(...path[i-1]),b=new T.Vector3(...path[i]),d=b.clone().sub(a),len=d.length();
        const wire=new T.Mesh(tube,wireMat);wire.position.copy(a.clone().lerp(b,.5));wire.scale.set(2*f.cable_radius_m,len,2*f.cable_radius_m);
        wire.quaternion.setFromUnitVectors(axis,d.normalize());wire.castShadow=true;lead.add(wire);
      }
      const [x,y,z]=path.at(-1);
      // Floor-anchored gland box and guarded riser serving the first roller frame.
      box("rubber",x+.016,y,.031,.078,.075,.061);
      shaft("steel",[x+.024,y,.052],[x+.024,y,.411],.022);
      box("despatch",x+.024,y,.407,.082,.11,.081);
      for(const s of [-1,1]){
        const xx=(points[1][0]+points[2][0])/2,yy=f.center_y_m+s*(f.width_y_m/2-.054),top=points[1][1];
        shaft("rail",[xx,yy,top-.002],[xx,yy,top+.0001],.018);
      }
    }
  }
  function label(x,y,z,w){
    box("paper",x,y,z,w,.006,.055);
    for(const k of [-3,-1.5,-.25,1.5,3])box("rubber",x+k*w*.095,y-.004,z+.002,w*.032,.003,.029);
  }
  function carton(x,y,bottom,w,d,h){
    box("kraft",x,y,bottom+h/2,w,d,h);
    box("tape",x,y,bottom+h+.001,w*.12,d+.003,.003);
    box("tape",x,y-d/2-.001,bottom+h*.83,w*.12,.003,h*.34);
    label(x+w*.20,y-d/2-.004,bottom+h*.46,Math.min(.112,w*.25));
  }
  function stationTable(x,y,w,d,ordinal){
    const top=.88;
    for(const sign of [-1,1]){
      for(const side of [-1,1]){
        const xx=x+sign*(w/2-.08),yy=y+side*(d/2-.08);
        box("steel",xx,yy,.425,.052,.052,.80);box("rubber",xx,yy,.026,.08,.08,.052);
      }
      box("steel",x,y+sign*(d/2-.08),.76,w-.11,.055,.095);
      box("steel",x+sign*(w/2-.08),y,.22,.05,d-.11,.05);
    }
    box("wood",x,y,top-.028,w,d,.056);
    box("despatch",x,y,.233,w-.22,d-.20,.035);
    // Paper roll, tubular spindle, guard and ticket printer.
    const py=y+d*.27,run=w*.26,middle=x-w*.13;
    for(const sign of [-1,1])box("steel",middle+sign*(run*.5+.018),py,top+.12,.03,.12,.24);
    shaft("wood",[middle-run*.5,py,top+.16],[middle+run*.5,py,top+.16],.224);
    shaft("rail",[middle-run*.5-.042,py,top+.16],[middle+run*.5+.042,py,top+.16],.032);
    const printer=x+w*.33;
    box("rubber",printer,y+d*.17,top+.056,.23,.18,.112);
    box("despatch",printer,y+d*.17,top+.115,.225,.165,.035);
    box("paper",printer,y+d*.17-.102,top+.065,.12,.065,.006);
    if(ordinal%2===0)carton(x-w*.23,y-d*.18,top,.33,.25,.205);
    else for(let i=0;i<4;i++)box(i%2?"kraft":"wood",x-w*.23,y-d*.14,top+.008+i*.009,w*.29,d*.37,.009);
  }
  function pallet(x,y,w,d,ordinal){
    for(const side of [-1,0,1]){
      box("wood",x+side*w*.35,y,.068,w*.10,d-.012,.10);
      box("wood",x+side*w*.35,y,.015,w*.13,d,.028);
    }
    for(let n=0;n<6;n++)box("wood",x+(n-2.5)*w/6,y,.129,w*.145,d,.033);
    for(let j=0;j<2;j++)for(let i=0;i<2;i++){
      const cx=x+(i-.5)*w*.43,cy=y+(j-.5)*d*.44;
      carton(cx,cy,.146,w*.405,d*.415,.245);
      if((i+j+ordinal)%3!==1)carton(cx,cy,.391,w*.405,d*.415,.245);
    }
  }
  function outfeed(x,y,w,d){
    // Fixed roller bed with a covered drive on the service side. Every roller is stationary in layout mode.
    const upper=.532,radius=.038,yEdge=d/2;
    const count=Math.max(2,Math.min(96,Math.round(w/.115)));
    for(let i=0;i<count;i++){
      const xx=x-w/2+(i+.5)*w/count;
      shaft("rail",[xx,y-yEdge+.037,upper-radius],[xx,y+yEdge-.037,upper-radius],radius*2);
    }
    for(const sign of [-1,1]){
      box("steel",x,y+sign*(yEdge-.017),upper-.063,w,.05,.145);
      box("rail",x,y+sign*(yEdge+.007),upper+.057,w,.024,.026);
      const legs=Math.max(2,Math.ceil(w/1.30));
      for(let i=0;i<legs;i++){
        const xx=x-w/2+.15+i*(w-.30)/(legs-1),yy=y+sign*(yEdge-.075);
        box("steel",xx,yy,.216,.057,.057,.41);box("rubber",xx,yy,.021,.12,.12,.042);
        box("rail",xx,y+sign*yEdge,upper,.019,.032,.139);
      }
    }
    const drive=x+w*.30;
    box("despatch",drive,y-yEdge-.09,.38,.26,.18,.16);
    shaft("steel",[drive,y-yEdge-.04,.38],[drive,y-yEdge-.30,.38],.13);
    for(let i=0;i<5;i++)shaft("rail",[drive,y-yEdge-.16-i*.022,.38],[drive,y-yEdge-.17-i*.022,.38],.141);
    for(const sign of [-1,1])box("amber",x+sign*(w*.5-.10),y-yEdge-.044,.53,.18,.023,.057);
  }
  function supplyRack(x,y,w,d,rollStock){
    const left=x-w/2+.06,right=x+w/2-.06;
    for(const xx of [left,right]){
      for(const side of [-1,1]){
        const yy=y+side*(d/2-.045);
        box("steel",xx,yy,.965,.060,.070,1.93);
        box("rail",xx,yy,.022,.115,.09,.044);
      }
      for(const z of [.28,.91,1.54]){
        shaft("rail",[xx,y-d*.40,z],[xx,y+d*.40,z+.39],.025);
      }
    }
    for(const [tier,z] of [.17,.87,1.57].entries()){
      for(const side of [-1,1])box("beam",x,y+side*(d/2-.066),z-.044,w-.10,.066,.088);
      box("wood",x,y,z-.013,w-.16,d-.14,.026);
      for(let bin=0;bin<4;bin++){
        const cx=left+(right-left)*(bin+.5)/4;
        if(rollStock&&(bin+tier)%2===0){
          // Kraft rolls in stop blocks, their open cores face the packing benches.
          for(let j=0;j<2;j++){
            const rx=cx+(j-.5)*.30;
            box("wood",rx-.095,y,z+.017,.050,d*.59,.034);
            box("wood",rx+.095,y,z+.017,.050,d*.59,.034);
            shaft("kraft",[rx,y-d*.32,z+.147],[rx,y+d*.32,z+.147],.264);
            shaft("rubber",[rx,y-d*.326,z+.147],[rx,y-d*.318,z+.147],.071);
          }
        }else if(!rollStock&&bin%2===0){
          for(let sheet=0;sheet<6+tier;sheet++)
            box(sheet%3===0?"wood":"kraft",cx+(sheet%2)*.004,y,z+.014+sheet*.026,.66,d*.76,.025);
        }else carton(cx,y,z,.55-.025*bin,d*.72,.24+.047*tier);
      }
      box("paper",x-w*.39,y-d/2+.026,z-.043,.38,.008,.052);
    }
  }
  const [x0,x1,y0,y1]=zone.bounds_xy_m,w=x1-x0,h=y1-y0,cx=(x0+x1)/2,cy=(y0+y1)/2;
  box("skirt",cx,cy,-.156,w,h,.284);box("concrete",cx,cy,-.037,w,h,.074);
  for(let x=x0+2.4;x<x1-.02;x+=2.4)box("seam",x,cy,.002,.012,h,.003);
  for(let y=y0+2.4;y<y1-.02;y+=2.4)box("seam",cx,y,.002,w,.012,.003);
  const [ex]=zone.entry_xy_m,[ax0,ax1,ay0,ay1]=zone.transfer_aisle_bounds_xy_m;
  // A through aisle at the seam; its paint and protection finish outside the opening.
  for(const side of [-1,1]){
    const edge=side<0?ay0:ay1;
    for(let xx=ax0+.32;xx<ax1-.45;xx+=1.05)box("amber",xx,edge,.007,.51,.036,.005);
    const py=edge+side*.18;
    box("steel",ex+.18,py,.025,.19,.19,.05);
    shaft("amber",[ex+.18,py,.03],[ex+.18,py,.69],.104);shaft("paper",[ex+.18,py,.52],[ex+.18,py,.58],.108);
    box("steel",ex+.09,py,.98,.07,.12,1.96);
  }
  // North-side cutaway only: the observer can see through the other edges.
  const bays=Math.max(2,Math.ceil(w/2.5)),pitch=w/bays;
  for(let n=0;n<bays;n++){
    const a=x0+pitch*n,m=a+pitch/2,wy=y1-.18;
    box("despatch",m,wy,1.00,pitch-.04,.09,1.93);
    box("rail",m,wy-.011,2.27,pitch-.06,.056,.56);
    for(const sign of [-1,1])box("steel",m+sign*pitch*.25,wy-.047,2.29,.023,.036,.63);
    box("steel",a+.05,wy-.058,1.54,.084,.13,3.08);
    box("steel",m,wy-.058,2.65,pitch,.07,.063);
    box("steel",m,wy-.058,3.10,pitch,.07,.084);
    shaft("steel",[a+.025,wy-.06,2.67],[m,wy-.06,3.09],.039);
    shaft("steel",[m,wy-.06,3.09],[a+pitch-.025,wy-.06,2.67],.039);
  }
  finishes.tread=[0x657174,.72,.43];
  for(const feature of zone.floor_features||[])floorFeature(feature);
  for(const [ordinal,item] of zone.fixtures.entries()){
    const [x,y]=item.center_xy_m,[a,b]=item.size_xy_m;
    if(item.kind==="outfeed")outfeed(x,y,a,b);
    if(item.kind==="bench")stationTable(x,y,a,b,ordinal);
    if(item.kind==="supply-rack")supplyRack(x,y,a,b,item.id==="packing-materials");
    if(item.kind==="pallet"){
      pallet(x,y,a,b,ordinal);
      for(const side of [-1,1]){
        box("amber",x+side*(a*.5+.13),y,.007,.031,b+.25,.005);
        box("amber",x,y+side*(b*.5+.11),.007,a+.26,.031,.005);
      }
    }
  }
  for(const {g,mat,items} of batches.values()){
    const [color,roughness,metalness]=finishes[mat];
    const mesh=new T.InstancedMesh(g,new T.MeshStandardMaterial({name:mat,color,roughness,metalness}),items.length);
    items.forEach((m,i)=>mesh.setMatrixAt(i,m));mesh.castShadow=true;mesh.receiveShadow=true;group.add(mesh);
  }
  group.userData.fixtureIds=zone.fixtures.map(f=>f.id);
  group.userData.instanceCount=0;
  group.traverse(node=>{if(node.isMesh)group.userData.instanceCount+=node.isInstancedMesh?node.count:1;});
  return group;
}
