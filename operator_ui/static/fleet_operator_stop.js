// Retime the untravelled part of an admitted path. Every curve, including the
// steering and wheel travel, is sampled in the original piece's metre frame.
function createFleetOperatorStop({actors, now, order, motion, limits, timeline, intersects}) {
  const brake = limits.brake_m_s2, accel = limits.accel_m_s2;
  const eps = 1e-8, cache = new WeakMap();
  function original(piece) { return piece.sourcePiece || piece; }
  function originalLength(piece) {
    return piece.length ?? Math.hypot(piece.b[0]-piece.a[0],piece.b[1]-piece.a[1]);
  }
  function travel(piece, time) {
    if (piece.motion) return piece.motion(time-piece.t0);
    const speed = originalLength(piece)/(piece.t1-piece.t0);
    return [Math.min(originalLength(piece),Math.max(0,time-piece.t0)*speed),speed];
  }
  function pose(piece,time,wheels=true) {
    const source=original(piece), [distance,speed]=travel(piece,time);
    if (source.motion) return motion.pose({...source,t0:0,motion:()=>[distance,speed]},0,wheels);
    const fraction=distance/originalLength(source);
    return {xy:source.a.map((n,i)=>n+(source.b[i]-n)*fraction),
      yaw:Math.atan2(source.b[1]-source.a[1],source.b[0]-source.a[0]),speed};
  }
  function setPose(a,piece,time) {
    const state=pose(piece,time);
    a.xy=state.xy;a.angle=state.yaw;
    if(a.kind==="forklift")a.turnState=state;
  }
  function untravelled(plan,time) {
    return plan.filter(p=>p.t1>time).map(p=>({
      source:original(p),lo:travel(p,Math.max(time,p.t0))[0],
      hi:p.arcEnd??originalLength(p),cap:original(p).cap??originalLength(original(p))/(original(p).t1-original(p).t0)
    })).filter(p=>p.hi-p.lo>eps);
  }
  function segment(part,t0,time,fn,end) {
    const p={sourcePiece:part.source,arcEnd:end,t0,t1:t0+time,duration:time,
      motion:elapsed=>fn(Math.max(0,Math.min(time,elapsed)))};
    p.a=pose(p,t0,false).xy;p.b=pose(p,p.t1,false).xy;
    return p;
  }
  function braking(parts,speed,start) {
    const plan=[],tail=[];let t=start,v=speed;
    for(const part of parts) {
      const available=part.hi-part.lo;
      const d=Math.min(available,v*v/(2*brake));
      if(d>eps) {
        const v0=v, v1=Math.sqrt(Math.max(0,v*v-2*brake*d)), duration=2*d/(v0+v1);
        plan.push(segment(part,t,duration,dt=>[part.lo+dt*(v0-brake*dt/2),Math.max(0,v0-brake*dt)],part.lo+d));
        t+=duration;v=v1;
      }
      if(available-d>eps)tail.push({...part,lo:part.lo+d});
    }
    return {plan,tail};
  }
  function restart(parts,start) {
    // Rest at release and docking. Look ahead and back over remaining joins,
    // respecting curvature speed caps and a zero-speed change of gear.
    const speeds=[0,...parts.slice(1).map((p,i)=>p.source.gear===parts[i].source.gear?
      Math.min(p.cap,parts[i].cap):0),0];
    for(const [i,p] of parts.entries())speeds[i+1]=Math.min(speeds[i+1],Math.sqrt(speeds[i]**2+2*accel*(p.hi-p.lo)));
    for(let i=parts.length-1;i>=0;i--)speeds[i]=Math.min(speeds[i],Math.sqrt(speeds[i+1]**2+2*brake*(parts[i].hi-parts[i].lo)));
    let t=start;
    return parts.map((p,i)=>{
      const v0=speeds[i],v1=speeds[i+1],length=p.hi-p.lo;
      const peak=Math.min(p.cap,Math.sqrt((2*accel*brake*length+brake*v0*v0+accel*v1*v1)/(accel+brake)));
      const up=Math.max(0,(peak-v0)/accel),down=Math.max(0,(peak-v1)/brake);
      const first=(peak+v0)*up/2,last=(peak+v1)*down/2,cruise=Math.max(0,(length-first-last)/peak);
      const duration=up+cruise+down;
      const result=segment(p,t,duration,dt=>{
        if(dt<up)return [p.lo+dt*(v0+accel*dt/2),v0+accel*dt];
        if(dt<up+cruise)return [p.lo+first+peak*(dt-up),peak];
        const remaining=duration-dt;
        return [p.hi-remaining*(v1+brake*remaining/2),v1+brake*remaining];
      },p.hi);
      t+=duration;return result;
    });
  }
  function reservations(plan) {
    if(cache.has(plan))return cache.get(plan);
    const result=[];
    for(const p of plan) {
      const n=Math.max(1,Math.ceil(p.duration/limits.reservation_step_s)),step=p.duration/n;
      const pad=Math.hypot(brake,limits.lateral_m_s2)*step*step/8+.00001;
      for(let i=0;i<n;i++) {
        const t0=p.t0+i*step,t1=i===n-1?p.t1:t0+step;
        result.push({a:pose(p,t0,false).xy,b:pose(p,t1,false).xy,t0,t1,pad});
      }
    }
    cache.set(plan,result);return result;
  }
  function event(a,action,source) {
    const record=order(a);
    (record.browser_motion_events??=[]).push({time_s:now(),action,source,xy_m:a.xy.slice()});
  }
  function hold(a,manual,blocker) {
    const clock=now(),active=a.plan.find(p=>p.t0<=clock&&clock<p.t1);
    const speed=active?travel(active,clock)[1]:0, remaining=untravelled(a.plan,clock);
    const {plan,tail}=braking(remaining,speed,clock);
    a.resumePath=tail;
    a.operatorStop={manual,blocker,phase:plan.length?"braking":manual?"held":"traffic-wait",issued_s:clock};
    a.plan=plan.length?plan:null;
    a.waitFor=blocker;
    a.state=plan.length?"Moving":manual?"Stopped":"Waiting";
    if(!plan.length && a.turnState)a.turnState.speed=0;
    event(a,manual?"stop":"yield",manual?"browser operator":"browser traffic");
  }
  function overlaps(a,b) {
    const end=Math.max(now(),a.plan?.at(-1).t1??0,b.plan?.at(-1).t1??0)+1;
    const left=timeline(a,a.plan,end),right=timeline(b,b.plan,end);
    // A continuing peer must still have room to request its own stop later.
    const movingAllowance=(b.speed*b.speed+(a.plan?a.speed*a.speed:0))/(2*brake);
    return left.some(p=>right.some(q=>intersects(p,q,a.radius+b.radius+movingAllowance)));
  }
  function stop(id) {
    const a=actors.get(id);
    if(a?.kind!=="forklift"||!a.plan||a.state!=="Moving"||a.operatorStop) return false;
    hold(a,true,null);
    // Recheck already-issued reservations against the braking path and its
    // indefinitely occupied endpoint. An independent route keeps its timing.
    const changed=[a];
    for(let i=0;i<changed.length;i++)for(const peer of actors.values()) {
      if(peer===changed[i]||!peer.plan||peer.operatorStop||!overlaps(changed[i],peer))continue;
      hold(peer,false,changed[i].id);changed.push(peer);
    }
    return true;
  }
  function arrive(a,time=now()) {
    a.plan=null;a.resumePath=null;a.operatorStop=null;a.waitFor=null;
    a.station=a.job.route.destination;a.state="Arrived";
    if(a.turnState){a.turnState.speed=0;a.turnState.phase="docked";a.wheelRoll=a.turnState.roll.slice();}
    order(a).arrived_at=time;
  }
  function resume(id) {
    const a=actors.get(id),s=a?.operatorStop;
    if(!s?.manual||s.phase!=="held")return false;
    event(a,"resume","browser operator");
    if(!a.resumePath.length)arrive(a);
    else {s.phase="traffic-wait";s.manual=false;a.waitFor=null;a.state="Waiting";}
    return true;
  }
  function advance(a,time) {
    if(!a.plan?.[0]?.sourcePiece)return false;
    const p=a.plan.find(piece=>time<piece.t1);
    if(p){if(time>=a.plan[0].t0){setPose(a,p,time);a.state="Moving";a.waitFor=null;}return true;}
    const last=a.plan.at(-1);setPose(a,last,last.t1);a.plan=null;
    if(a.operatorStop?.phase==="braking") {
      const s=a.operatorStop;
      if(a.turnState)a.turnState.speed=0;
      s.phase=s.manual?"held":"traffic-wait";a.state=s.manual?"Stopped":"Waiting";
      if(!s.manual&&!a.resumePath.length)arrive(a,last.t1);
    }else arrive(a,last.t1);
    return true;
  }
  function headroom(a,b) {
    // Two authorised movers must be able to brake concurrently even if
    // approaching from opposite directions. Stationary, unscheduled fixtures
    // retain the surveyed footprint check.
    return b.plan ? (a.speed*a.speed+b.speed*b.speed)/(2*brake) : 0;
  }
  return {stop,resume,restart,reservations,advance,headroom};
}
