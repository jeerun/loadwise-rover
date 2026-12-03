// Browser handling kinematics for the compact four-wheel-steer forklift.
// QNX owns the authorised graph edges. This module fits the browser's path inside them.
globalThis.fleetCornerMotion = (() => {
  const limits = Object.freeze({half_length_m:.34,half_track_m:.22,wheel_radius_m:.08,
    steer_limit_rad:1.4,steer_rate_rad_s:2,preferred_radius_m:.60,
    accel_m_s2:.58,brake_m_s2:.78,lateral_m_s2:.55,clearance_step_m:.025,reservation_step_s:.30});
  const tags=["fl","fr","rl","rr"], offsets=tags.map(t=>[(t[0]==="f"?1:-1)*limits.half_length_m,
    (t[1]==="l"?1:-1)*limits.half_track_m]);
  const pi=Math.PI, eps=1e-7;
  const length=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
  const heading=(a,b)=>Math.atan2(b[1]-a[1],b[0]-a[0]);
  const angle=a=>Math.atan2(Math.sin(a),Math.cos(a));
  const along=(p,a,s)=>[p[0]+Math.cos(a)*s,p[1]+Math.sin(a)*s];
  // Five-point Gauss integration of smooth functions on one ramp. The
  // intervening circle is integrated analytically. Units here are radii.
  const nodes=[0,-.5384693101056831,.5384693101056831,-.906179845938664,.906179845938664];
  const weights=[.5688888888888889,.4786286704993665,.4786286704993665,.2369268850561891,.2369268850561891];
  function integral(f,a,b) {
    const mid=(a+b)/2, half=(b-a)/2;
    return half*nodes.reduce((sum,n,i)=>sum+weights[i]*f(mid+half*n),0);
  }
  function transition(deflection) {
    const ramp=Math.min(.85,deflection*.55), total=deflection+ramp, coreEnd=total-ramp;
    const rampHeading=s=>s*s/(2*ramp);
    const spiral=s=>[integral(t=>Math.cos(rampHeading(t)),0,s),integral(t=>Math.sin(rampHeading(t)),0,s)];
    const e=spiral(ramp), a=ramp/2, b=deflection-a, c=Math.cos(deflection),sn=Math.sin(deflection);
    const end=[e[0]+Math.sin(b)-Math.sin(a)+c*e[0]+sn*e[1],
      e[1]+Math.cos(a)-Math.cos(b)+sn*e[0]-c*e[1]];
    function at(s) {
      if(s<ramp) return {p:spiral(s),yaw:rampHeading(s),k:s/ramp,phase:"entry"};
      if(s<=coreEnd) {
        const yaw=a+s-ramp;
        return {p:[e[0]+Math.sin(yaw)-Math.sin(a),e[1]+Math.cos(a)-Math.cos(yaw)],yaw,k:1,phase:"core"};
      }
      const u=Math.max(0,total-s),v=spiral(u);
      return {p:[end[0]-c*v[0]-sn*v[1],end[1]-sn*v[0]+c*v[1]],yaw:deflection-rampHeading(u),k:u/ramp,phase:"exit"};
    }
    return {at,total,ramp,curvature:s=>Math.max(0,Math.min(1,s/ramp,(total-s)/ramp)),
      trim:end[0]/(1+c),offset:at(total/2).p[1]};
  }
  function geometry(piece,s) {
    if(!piece.turn) return {xy:along(piece.a,piece.yaw,s),yaw:piece.yaw,k:0,phase:"straight"};
    const f=piece.turn, q=f.shape.at(s/f.radius), x=f.radius*q.p[0],y=f.radius*q.p[1]*f.sign;
    const c=Math.cos(piece.yaw),sn=Math.sin(piece.yaw);
    return {xy:[piece.a[0]+c*x-sn*y,piece.a[1]+sn*x+c*y],yaw:piece.yaw+f.sign*q.yaw,
      k:f.sign*q.k/f.radius,phase:q.phase};
  }
  function profile(piece,v0,v1) {
    const {accel_m_s2:a,brake_m_s2:b}=limits;
    const peak=Math.min(piece.cap,Math.sqrt((2*a*b*piece.length+b*v0*v0+a*v1*v1)/(a+b)));
    const rise=Math.max(0,(peak-v0)/a),fall=Math.max(0,(peak-v1)/b);
    const near=(peak+v0)*rise/2,far=(peak+v1)*fall/2, cruise=Math.max(0,(piece.length-near-far)/peak);
    function motion(time){
      const t=Math.max(0,Math.min(time,rise+cruise+fall));
      if(t<rise) return [v0*t+a*t*t/2,v0+a*t];
      if(t<rise+cruise) return [near+peak*(t-rise),peak];
      const remaining=rise+cruise+fall-t;
      return [piece.length-v1*remaining-b*remaining*remaining/2,v1+b*remaining];
    }
    return {motion,duration:rise+cruise+fall};
  }
  function withTime(pieces) {
    const speed=[0,...pieces.slice(1).map((p,i)=>p.gear===pieces[i].gear?Math.min(p.cap,pieces[i].cap):0),0];
    for(let i=0;i<pieces.length;i++)speed[i+1]=Math.min(speed[i+1],Math.sqrt(speed[i]**2+2*limits.accel_m_s2*pieces[i].length));
    for(let i=pieces.length-1;i>=0;i--)speed[i]=Math.min(speed[i],Math.sqrt(speed[i+1]**2+2*limits.brake_m_s2*pieces[i].length));
    let t=0;
    for(const [i,p] of pieces.entries()){
      Object.assign(p,profile(p,speed[i],speed[i+1]));
      p.t0=t;t+=p.duration;p.t1=t;
    }
    return pieces;
  }
  function wheelTravel(p,s) {
    if(!p.turn) return offsets.map(()=>s*p.gear);
    // Integrate distance travelled by each rolling contact. Split at
    // curvature transitions so an integral never spans a derivative corner.
    const f=p.turn, r=f.radius, bounds=[0,f.shape.ramp*r,(f.shape.total-f.shape.ramp)*r,s];
    return offsets.map(([x,y])=>{
      let sum=0, a=0;
      for(const bound of bounds.slice(1)){
        const b=Math.min(s,bound);
        if(b>a)sum+=integral(t=>{
          const k=f.sign*f.shape.curvature(t/r)/r*p.gear;
          return Math.hypot(1-k*y,k*x);
        },a,b);
        a=b;if(a>=s)break;
      }
      return p.gear*sum;
    });
  }
  function pose(p,time,wheels=true) {
    const [s,speed]=p.motion(time-p.t0), q=geometry(p,s), bodyK=q.k*p.gear;
    const state={xy:q.xy,yaw:angle(q.yaw+(p.gear<0?pi:0)),speed,gear:p.gear,k:bodyK,phase:q.phase,
      radius:p.turn?.radius??null,waypoint:p.turn?.waypoint??null};
    if(wheels){
      state.steer=offsets.map(([x,y])=>Math.atan2(bodyK*x,1-bodyK*y));
      state.roll=wheelTravel(p,s).map((d,i)=>p.rollStart[i]+d/limits.wheel_radius_m);
    }
    return state;
  }
  function clearance(pieces,size,margin,solids) {
    const halfL=size[0]/2,halfW=size[1]/2, radius=Math.hypot(halfL,halfW);
    for(const p of pieces){
      const n=Math.max(1,Math.ceil(p.length/limits.clearance_step_m));
      // Every point on the oriented box sweeps by at most ds*(1+r*k).
      const pad=margin+p.length/(2*n)*(1+radius/(p.turn?.radius??Infinity));
      const l=halfL+pad,w=halfW+pad;
      for(let j=0;j<=n;j++){
        const q=geometry(p,p.length*j/n),c=Math.cos(q.yaw),s=Math.sin(q.yaw),ac=Math.abs(c),as=Math.abs(s);
        for(const [id,[x,y,z],[bx,by,bz]] of solids){
          if(z-bz/2>size[2]+eps)continue;
          const dx=x-q.xy[0],dy=y-q.xy[1],hx=bx/2,hy=by/2;
          if(Math.abs(dx)>hx+l*ac+w*as || Math.abs(dy)>hy+l*as+w*ac ||
             Math.abs(dx*c+dy*s)>l+hx*ac+hy*as || Math.abs(-dx*s+dy*c)>w+hx*as+hy*ac)continue;
          return id;
        }
      }
    }
    return null;
  }
  function create(site,inventory,solids){
    const nodesById=new Map(site.nodes.map(n=>[n.id,n.xy_m]));
    const stations=new Map(site.stations.map(s=>[s.id,s.node]));
    const edges=new Map(site.edges.map(e=>[e.id,e]));
    const envelope=inventory.find(item=>item.id==="forklift_d").envelope_m, margin=site.vehicles.forklift.margin_m;
    const cached=new WeakMap(),rigLinks=new WeakMap();
    function parkedYaw(station){
      const n=stations.get(station),edge=site.edges.find(e=>e.a===n||e.b===n);
      return edge?heading(nodesById.get(n),nodesById.get(edge.a===n?edge.b:edge.a)):0;
    }
    function prepare(actor){
      const route=actor.job.route, pts=route.xy_m, pieces=[],turns=[];
      const widths=route.edge_ids.map(id=>edges.get(id)?.width_m);
      if(!solids?.length || widths.some(w=>!Number.isFinite(w)||w<envelope[1]+2*margin))return {error:"The survey does not clear this load."};
      const first=heading(pts[0],pts[1]),diff=Math.abs(angle(first-actor.angle));
      if(Math.min(diff,pi-diff)>.001)return {error:"Forklift heading does not align with its departure aisle."};
      let gear=diff>pi/2?-1:1, start=pts[0],roll=actor.wheelRoll?.slice()??[0,0,0,0];
      // Adjacent bends share a segment. A collinear graph node consumes no
      // turn space, so the end next to it can use essentially the whole segment.
      const trimShare=j=>{
        if(j===0||j===pts.length-1)return .99;
        const d=Math.abs(angle(heading(pts[j],pts[j+1])-heading(pts[j-1],pts[j])));
        return d<eps||pi-d<eps?.99:.49;
      };
      function straight(end,yaw){
        const d=length(start,end);
        if(d>eps)pieces.push({a:start,b:end,yaw,gear,length:d,cap:actor.speed});
        start=end;
      }
      for(let i=1;i<pts.length;i++){
        const at=pts[i],yaw=heading(pts[i-1],at);
        if(i===pts.length-1){straight(at,yaw);break;}
        const outgoing=heading(at,pts[i+1]),bend=angle(outgoing-yaw),deflection=Math.abs(bend);
        if(deflection<eps || pi-deflection<eps){straight(at,yaw);if(deflection>pi/2)gear=-gear;continue;}
        const shape=transition(deflection);
        const residual=(Math.min(widths[i-1],widths[i])-envelope[1])/2-margin-.004;
        const radius=Math.min(limits.preferred_radius_m,residual/shape.offset,
          Math.min(trimShare(i-1)*length(pts[i-1],at),trimShare(i+1)*length(at,pts[i+1]))/shape.trim);
        const minRadius=limits.half_track_m+limits.half_length_m/Math.tan(limits.steer_limit_rad);
        if(radius<minRadius)return {error:"Aisle "+route.waypoints[i]+" is too tight for the steering limit."};
        const trim=radius*shape.trim, sign=Math.sign(bend), a=along(at,yaw,-trim),b=along(at,outgoing,trim);
        straight(a,yaw);
        // Maximum d(steer)/dk over either wheel side is (x²+y²)/|x|.
        const lever=(limits.half_length_m**2+limits.half_track_m**2)/limits.half_length_m;
        const cap=Math.min(actor.speed,Math.sqrt(limits.lateral_m_s2*radius),
          limits.steer_rate_rad_s*shape.ramp*radius*radius/lever);
        const turn={shape,radius,sign,waypoint:route.waypoints[i]};
        pieces.push({a,b,yaw,gear,turn,length:shape.total*radius,cap});start=b;
        turns.push({waypoint:turn.waypoint,radius_m:radius,entry_xy_m:a,exit_xy_m:b,trim_m:trim,
          spiral_length_m:radius*shape.ramp,deflection_rad:bend,speed_limit_m_s:cap});
      }
      const blocked=clearance(pieces,envelope,margin,solids);
      if(blocked)return {error:"The loaded forklift envelope reaches "+blocked+"."};
      withTime(pieces);
      for(const p of pieces){
        p.rollStart=roll;const delta=wheelTravel(p,p.length);
        roll=roll.map((v,i)=>v+delta[i]/limits.wheel_radius_m);
      }
      return {pieces,turns};
    }
    function reserveSegments(p){
      if(!p.motion)return [p];
      const n=Math.max(1,Math.ceil(p.duration/limits.reservation_step_s)),dt=p.duration/n;
      // The linear chord encloses the curved, accelerating centreline within
      // max(|x''|)*dt²/8. Inflate each existing analytic disc-pair test by this bound.
      const pad=Math.hypot(limits.brake_m_s2,limits.lateral_m_s2)*dt*dt/8+.00001;
      let a=p.a;
      return Array.from({length:n},(_,i)=>{
        const t0=p.t0+i*dt,t1=i===n-1?p.t1:p.t0+(i+1)*dt,b=i===n-1?p.b:pose(p,t1,false).xy;
        const part={a,b,t0,t1,pad};a=b;return part;
      });
    }
    function reservations(plan){
      if(!cached.has(plan))cached.set(plan,plan.flatMap(reserveSegments));
      return cached.get(plan);
    }
    function wheels(T,rig,actor){
      const state=actor.turnState;if(!state)return;
      if(!rigLinks.has(rig)){
        const z=new T.Vector3(0,0,1), y=new T.Vector3(0,1,0),spin=new T.Quaternion();
        const links=tags.map(t=>{
          const k=rig.getObjectByName("rover/knuckle_"+t), w=rig.getObjectByName("rover/wheel_"+t);
          // Remove the photographed steering pose but retain the wheel's optical spin datum.
          return {k,w,datum:k.quaternion.clone().invert().multiply(w.quaternion)};
        });
        rigLinks.set(rig,{z,y,spin,links});
      }
      const {z,y,spin,links}=rigLinks.get(rig);
      links.forEach(({k,w,datum},i)=>{
        k.quaternion.setFromAxisAngle(z,state.steer[i]);
        w.quaternion.copy(k.quaternion).multiply(spin.setFromAxisAngle(y,state.roll[i])).multiply(datum);
      });
    }
    return {parkedYaw,prepare,pose,reservations,wheels,
      schedule:(prepared,start)=>prepared.pieces.map(p=>({...p,t0:start+p.t0,t1:start+p.t1}))};
  }
  return {create,limits};
})();
