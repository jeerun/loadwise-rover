/* Fixed optical equipment of the cutaway. Metres, Z up. */
function factoryEquipment(part, rod) {
  // Service access faces point into the marked pedestrian lane.
  function cabinet(x,y,w,h) {
    part("graphite",x,y,.07,w,.46,.14);
    part("paint",x,y,.13+h/2,w,.46,h);
    for(const dx of [-.24,.24]){
      part("ivory",x+dx*w,y-.236,.13+h*.50,w*.465,.018,h-.055);
      part("graphite",x+dx*w+.10*w,y-.259,.68,.016,.032,.115);
      for(const z of [.25,.27,.29,.31])part("steel",x+dx*w,y-.248,z,w*.27,.009,.008);
    }
    part("light",x-w*.28,y-.252,h*.80,.11,.01,.062);
  }
  for(const [x,y] of [[7,7.46],[8.67,7.46],[10.34,7.46],[7,3.7],[8.67,3.7],[10.34,3.7],[-5.45,-2.56],[-2,-2.55]]){
    for(const z of [.28,.318,.356,.394])part("graphite",x,y-.547,z,.73,.012,.011);
    part("line",x-.47,y+.14,1.41,.22,.51,.09);
    for(let i=0;i<6;i++)part("steel",x-.47,y-.030+i*.064,1.458,.18,.017,.007);
    for(const dx of [-.45,.45])for(const dy of [-.37,.37])part("graphite",x+dx,y+dy,.045,.162,.15,.09);
  }
  // Fixed overhead power and compressed-air distribution behind the line.
  for(const y of [8.40,6.75]){
    for(const h of [2.78,2.95])rod("steel",[6.20,y,h],[11.48,y,h],.057,true);
    for(let i=0;i<=10;i++)rod("zinc",[6.20+i*.48,y,i%2?2.95:2.78],[6.68+i*.48,y,i%2?2.78:2.95],.032,true);
    for(const x of [6.20,11.48]){
      part("line",x,y,1.42,.083,.091,2.85);part("yellow",x,y,.27,.105,.112,.54);
      part("steel",x,y,.035,.25,.26,.068);
    }
  }
  for(const x of [6.2,7.96,9.72,11.48]){
    rod("steel",[x,6.73,2.93],[x,8.43,2.93],.055,true);
    part("light",x,7.55,2.88,.15,1.23,.035);
  }
  for(const dy of [0,.11])rod("zinc",[.28,8.71,2.59+dy],[11.90,8.71,2.59+dy],.043);
  for(const x of [.65,2.77,4.89,7.01,9.13,11.25])part("steel",x,8.76,2.64,.032,.16,.22);
  // A shutter in the retained wall; ribbed leaves sit inside the frame.
  const dx=3.7,dy=8.88;
  part("graphite",dx,dy,1.23,2.65,.11,2.46);
  for(let i=0;i<19;i++)part("zinc",dx,dy-.068,.09+i*.12,2.52,.046,.110);
  for(const x of [dx-1.33,dx+1.33]){
    part("steel",x,dy-.12,1.23,.09,.17,2.46);
    part("graphite",x,dy-.38,.031,.17,.17,.062);
    rod("yellow",[x,dy-.38,.055],[x,dy-.38,.67],.095);
  }
  cabinet(11.61,7.35,.76,1.31);
  cabinet(-5.17,-3.70,.81,1.08);
  // Finished-goods staging lies outside all recorded trajectories.
  for(const [x,y] of [[8.51,-2.28],[9.76,-2.28],[10.99,-2.28],[10.99,-3.67]]){
    for(const a of [-.38,0,.38])part("wood",x+a,y,.066,.105,.85,.132);
    for(let j=0;j<6;j++)part("wood",x,y-.36+j*.144,.147,1.02,.118,.032);
    for(let row=0;row<2;row++)for(const yy of [-.20,.20])for(const xx of [-.24,.24]){
      const cx=x+xx,cy=y+yy,cz=.172+.27*(row+.5);
      part(row?"kraft":"carton",cx,cy,cz,.46,.38,.262);
      part("wood",cx,cy,cz+.133,.025,.377,.002);
      if(yy<0)part("light",cx+.082,cy-.191,cz+.015,.105,.003,.054);
    }
    for(const a of [-.26,.26]){
      part("graphite",x+a,y,.705,.013,.782,.004);
      part("graphite",x+a,y-.392,.438,.013,.004,.534);
    }
  }
  for(const x of [7.85,11.65])part("yellow",x,-2.95,.009,.032,2.65,.006);
  for(const y of [-4.28,-1.62])part("yellow",9.75,y,.009,3.83,.032,.006);
}

function factoryStationAnchors(records) {
  const anchors={service:[-3.52,-1.23,.32]};
  for(const key of ["raised","conveyor"]){
    const r=records.find(rec=>rec.key===key), p=r.poses[0][1][r.links.indexOf("shelf")];
    const plate=r.fixture.find(f=>f.link==="shelf" && f.shape==="box");
    anchors[r.station]=[p[0],p[1],p[2]+plate.size[2]/2];
  }
  return anchors;
}

// Align each optical support directly to the stored post-dock fixture link.
function installFactoryReceivers(T, records, box, tube, instance){
  for(const key of ["low","raised","conveyor"]){
    const r=records.find(rec=>rec.key===key),shelf=r.fixture.find(f=>f.link==="shelf"&&f.shape==="box");
    const pose=r.poses[0][1][r.links.indexOf("shelf")],q=new T.Quaternion().fromArray(pose,3),origin=new T.Vector3().fromArray(pose);
    const [w,l,h]=shelf.size,center=new T.Vector3();
    function local(g,material,x,y,z,a,b,c,rotation){
      center.set(x,y,z).applyQuaternion(q).add(origin);
      instance(g,material,center.x,center.y,center.z,a,b,c,rotation?q.clone().multiply(rotation):q);
    }
    local(box,"steel",0,0,0,w,l,h);
    receiverFittings(T,box,tube,local,w,l,h,pose[2],key==="conveyor",key!=="low");
  }
}

function receiverFittings(T,box,tube,local,w,l,h,ground,belt,legs=true){
  const plate=(m,x,y,z,a,b,c)=>local(box,m,x,y,z,a,b,c);
  const axle=new T.Quaternion().setFromAxisAngle(new T.Vector3(0,0,1),Math.PI/2);
  const vertical=new T.Quaternion().setFromAxisAngle(new T.Vector3(1,0,0),Math.PI/2);
  // Keep all optical hardware outside the measured receiving contact plane.
  // The top skin stays coplanar with its archived Gazebo support surface.
  plate(belt?"graphite":"store",0,0,h/2-.0005,w-.023,l-.019,.001);
  for(const sign of [-1,1]){
    const side=sign*(w/2+.012);
    plate("beam",side,0,-.022,.024,l+.012,.075);
    if(belt)plate("zinc",side+sign*.013,0,-.009,.003,l-.024,.011);
    for(const end of [-1,1]){
      const x=sign*(w/2-.045),y=end*(l/2-.075),leg=ground-.108;
      if(legs){
        plate("steel",x,y,-.042-leg/2,.042,.052,leg);
        local(tube,"zinc",x,y,-ground+.039,.023,.058,.023,vertical);
        local(tube,"graphite",x,y,-ground+.010,.074,.020,.074,vertical);
      }
      if(belt){
        const bearingY=end*(l/2-.025);
        plate("steel",side+sign*.014,bearingY,-.012,.016,.066,.056);
        local(tube,"zinc",side+sign*.024,bearingY,-.004,.028,.012,.028,axle);
        plate("graphite",side+sign*.024,bearingY-end*.055,-.018,.009,.055,.012);
      }
    }
  }
  if(!belt)return;
  for(const end of [-1,1])local(tube,"zinc",0,end*(l*.5-.022),-.001,.045,w-.046,.045,axle);
  plate("graphite",0,0,-.050,w-.045,l-.082,.005);
  const x=-w*.5-.070, y=l*.5-.075;
  plate("steel",x,y,-.046,.112,.148,.135);
  local(tube,"motor",x-.10,y,-.054,.094,.141,.094,axle);
  for(let j=0;j<6;j++)local(tube,"zinc",x-.054-j*.018,y,-.054,.100,.006,.100,axle);
  local(tube,"graphite",x-.180,y,-.054,.097,.022,.097,axle);
  plate("line",x-.100,y,-.001,.064,.064,.03);
}
