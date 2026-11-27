// The rack, rail deck and surveyed floor link all use factory metres and +X-forward yaw.
// Travel is kinematic. Each change of drive direction requires a complete stop.
function freightRouteMotion(route, control, reverse=false) {
  const legs=reverse ? [...route.legs].reverse() : route.legs;
  const groups=legs.map(leg=>({gear:leg.gear,start:reverse?leg.end_s_m:leg.start_s_m,
    length:leg.end_s_m-leg.start_s_m,limit:leg.max_speed_mps}));
  let duration=0;
  for(const group of groups){
    group.motion=railLoadingStroke(group.length,Math.min(control.max_speed_mps,group.limit),
      Math.min(control.acceleration_mps2,control.service_brake_mps2));
    group.begin=duration;duration+=group.motion.duration;
  }
  function pose(s) {
    if(s<=0)return [...route.origin_pose];
    if(s>=route.length_m)return [...route.west_pose];
    const seg=route.segments.find(row=>s<row.s_m+row.length_m) || route.segments.at(-1);
    const [x,y,a]=seg.start_pose, k=seg.curvature_per_m, d=seg.direction*(s-seg.s_m), yaw=a+k*d;
    return k ? [x+(Math.sin(yaw)-Math.sin(a))/k,y+(Math.cos(a)-Math.cos(yaw))/k,yaw] :
      [x+d*Math.cos(a),y+d*Math.sin(a),a];
  }
  function sample(t){
    const group=groups.find(row=>t<row.begin+row.motion.duration) || groups.at(-1);
    const k=group.motion.sample(t-group.begin);
    const station=group.start+(reverse ? -k.position : k.position);
    return {pose:pose(station),station_m:station,speed_m_s:(reverse?-1:1)*group.gear*k.speed};
  }
  return {duration,sample,pose};
}

// Concept for the packing station, sampled on the browser clock. Positions refer
// to the carton centre. Only the carton crosses from rack pallet to freight pallet.
function freightRepackMotion(from, to, size) {
  const travelZ=Math.max(from[2],to[2],1.35+size[2]/2);
  const steps=[];let end=0;
  function move(id,a,b,v,acc){
    const distance=Math.hypot(...a.map((n,i)=>b[i]-n));
    if(distance===0)return;
    const stroke=railLoadingStroke(distance,v,acc);
    steps.push({id,a,b,distance,stroke,begin:end});end+=stroke.duration;
  }
  const raised=[from[0],from[1],travelZ],above=[to[0],to[1],travelZ];
  move("lift_carton",from,raised,.24,.35);
  move("cross_to_pallet",raised,above,.50,.40);
  move("seat_carton",above,to,.24,.35);
  function sample(t){
    const step=steps.find(row=>t<row.begin+row.stroke.duration) || steps.at(-1);
    const fraction=step.stroke.sample(t-step.begin).position/step.distance;
    return {phase:step.id,turn:step.id==="lift_carton"?0:step.id==="seat_carton"?1:fraction,
      xyz:step.a.map((v,i)=>v+(step.b[i]-v)*fraction)};
  }
  return {duration:end,sample};
}

function freightPalletCenter(pose, forkTop, input, carton) {
  const [x,y,yaw]=pose, [ahead,side]=input.feeder.load.offset_xy_m;
  return [x+Math.cos(yaw)*ahead-Math.sin(yaw)*side,
    y+Math.sin(yaw)*ahead+Math.cos(yaw)*side,
    Math.max(0,forkTop-input.feeder.load.entry_top_m)+input.board_top_m+carton.cargo_size_m[2]/2];
}

// Reciprocal reservation with the five ordinary map vehicles. Fixed vehicles
// retain their oriented rectangles. Moving jobs use the fleet scheduler's
// conservative swept radius, including rotations at waypoint turns.
function freightTrafficReservation(route, motion, feeder, layout) {
  const stride=.08, v=feeder.vehicle, load=feeder.load;
  const radius=Math.hypot(v.length_m/2,Math.max(v.width_m,load.size_m[1])/2);
  const maxCurvature=Math.max(...route.segments.map(s=>Math.abs(s.curvature_per_m)));
  // Any corner between sampled poses travels at most (1 + r|k|) ds.
  const coverPad=.5*stride*(1+radius*maxCurvature);
  function box(pose,length,width,pad=0) {
    return {x:pose[0],y:pose[1],c:Math.cos(pose[2]),s:Math.sin(pose[2]),a:length/2+pad,b:width/2+pad};
  }
  const cover=[];
  // Use the full envelope and separately offset freight pallet, retaining the
  // narrow shoulder in front of and behind the loaded pallet when parked.
  function add(p){
    cover.push(box(p,v.length_m,v.width_m,coverPad));
    cover.push(box([p[0]+Math.cos(p[2])*load.offset_xy_m[0]-Math.sin(p[2])*load.offset_xy_m[1],
      p[1]+Math.sin(p[2])*load.offset_xy_m[0]+Math.cos(p[2])*load.offset_xy_m[1],p[2]],
      load.size_m[0],load.size_m[1],coverPad));
  }
  for(let s=0;s<route.length_m;s+=stride)add(motion.pose(s));add(route.west_pose);
  const approach=Math.abs(layout.dock_y_m-layout.home_y_m);
  for(let d=0;d<approach;d+=stride)add([layout.inlet_x_m,layout.home_y_m+d,Math.PI/2]);
  add([layout.inlet_x_m,layout.dock_y_m,Math.PI/2]);
  const parked=[box(route.west_pose,v.length_m,v.width_m)];
  let mode="";
  function crossing(points,r,boxes) {
    for(let i=1;i<points.length;i++){
      const p=points[i-1],q=points[i];
      for(const b of boxes){
        const dx=p[0]-b.x,dy=p[1]-b.y,ex=q[0]-b.x,ey=q[1]-b.y;
        const x=b.c*dx+b.s*dy,y=-b.s*dx+b.c*dy;
        const vx=b.c*ex+b.s*ey-x,vy=-b.s*ex+b.c*ey-y;
        let enter=0,exit=1;
        for(const [start,delta,half] of [[x,vx,b.a+r],[y,vy,b.b+r]]){
          if(Math.abs(delta)<1e-12){if(Math.abs(start)>half){exit=-1;break;}}
          else{
            const lo=(-half-start)/delta,hi=(half-start)/delta;
            enter=Math.max(enter,Math.min(lo,hi));exit=Math.min(exit,Math.max(lo,hi));
          }
        }
        if(enter<=exit)return true;
      }
    }
    return false;
  }
  function overlaps(a,b) {
    const dx=b.x-a.x,dy=b.y-a.y;
    for(const [x,y] of [[a.c,a.s],[-a.s,a.c],[b.c,b.s],[-b.s,b.c]]){
      const span=t=>t.a*Math.abs(t.c*x+t.s*y)+t.b*Math.abs(t.c*y-t.s*x);
      if(Math.abs(dx*x+dy*y)>span(a)+span(b))return false;
    }
    return true;
  }
  return {get mode(){return mode;},occupy(){mode="transfer";},park(){mode="parked";},clear(){mode="";},
    blocker(actors){
      for(const a of actors){
        const body=box([...a.xy,a.yaw],a.size[0],a.size[1],.06);
        if(cover.some(b=>overlaps(body,b)))return a.id+" occupies the PT1 route. Move it to a clear station before collecting.";
        if(a.path.length>1 && crossing(a.path,a.radius,cover))return a.id+" has a conflicting route. Wait for it to clear, then collect.";
      }
      return "";
    },
    issue(points,r){
      if(!mode || !points?.length)return "";
      return crossing(points,r,mode==="parked"?parked:cover)
        ?(mode==="parked"?"PT1 is parked at West.":"PT1 has reserved the Shipping F–West transfer route.")+" Choose a clear route or retry after release.":"";
    }
  };
}
