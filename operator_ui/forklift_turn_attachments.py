"""Opt the current map into browser forklift kinematics while keeping archived JS immutable."""


def scheduler_edits():
    return {
        "function squareFleetSchedule(site,cases,inventory,runId,catalog=null){":
            "function squareFleetSchedule(site,cases,inventory,runId,catalog=null,cornerMotion=null){",
        "angle:0,\n        radius:":
            'angle:cornerMotion && s.kind==="forklift"?cornerMotion.parkedYaw(s.origin):0,\n        radius:',
        "  function itinerary(a,start){":
            """  function itinerary(a,start){
    if(a.turnPlan)return cornerMotion.schedule(a.turnPlan,start);""",
        "const first=plan[0],last=plan.at(-1),out=plan.filter(s=>s.t1>clock);":
            """const first=plan[0],last=plan.at(-1);
    const reserved=cornerMotion && first.motion?cornerMotion.reservations(plan):plan;
    const out=reserved.filter(s=>s.t1>clock);""",
        "Math.hypot(dx+frac*vx,dy+frac*vy)<gap;":
            "Math.hypot(dx+frac*vx,dy+frac*vy)<gap+(a.pad||0)+(b.pad||0);",
        "  function reserve(a){":
            """  function reserve(a){
    if(cornerMotion && a.kind==="forklift"){
      if(a.turnHold)return;
      if(!a.turnPlan){
        const prepared=cornerMotion.prepare(a);
        if(prepared.error){a.turnHold=prepared.error;a.waitFor=null;a.state="Waiting";return;}
        a.turnPlan=prepared;
      }
    }""",
        "a.job={ordinal:++serial,route:c,manifest:ticket};":
            "a.turnHold=null;a.turnPlan=null;a.job={ordinal:++serial,route:c,manifest:ticket};",
        'if(s){a.state="Moving";a.xy=position(s,clock);a.angle=Math.atan2(s.b[1]-s.a[1],s.b[0]-s.a[0]);}':
            """if(s){
        a.state="Moving";
        if(s.motion){
          a.turnState=cornerMotion.pose(s,clock);a.xy=a.turnState.xy;a.angle=a.turnState.yaw;
        }else{a.xy=position(s,clock);a.angle=Math.atan2(s.b[1]-s.a[1],s.b[0]-s.a[0]);}
      }""",
        "a.xy=plan.at(-1).b.slice();":
            """if(plan.at(-1).motion){
          const last=plan.at(-1);
          a.turnState=cornerMotion.pose(last,last.t1);a.turnState.phase="docked";
          a.wheelRoll=a.turnState.roll.slice();a.angle=a.turnState.yaw;
        }
        a.xy=plan.at(-1).b.slice();""",
        'a.job=null;a.waitFor=null;a.state="Ready";return true;':
            'a.turnHold=null;a.turnPlan=null;a.job=null;a.waitFor=null;a.state="Ready";return true;',
        "heading_rad:a.angle,\n      state:a.state":
            """heading_rad:a.angle,
      ...(cornerMotion && a.kind==="forklift"?{turn_motion:{phase:a.turnState?.phase||"parked",
        speed_m_s:a.turnState?.speed||0,gear:a.turnState?.gear||1,curvature_1pm:a.turnState?.k||0,
        radius_m:a.turnState?.radius??null,waypoint:a.turnState?.waypoint??null,
        steer_rad:a.turnState?.steer||[0,0,0,0],wheel_roll_rad:a.turnState?.roll||[0,0,0,0],
        turns:a.turnPlan?.turns||[],hold:a.turnHold||null}}:{}),
      state:a.state""",
        "const inventory=shipping.squareFleet.inventory.equipment,model=squareFleetSchedule(site,cases,inventory,runId,shipping.fleetCargo);":
            """const inventory=shipping.squareFleet.inventory.equipment;
  if(!globalThis.fleetCornerMotion)throw Error("The forklift driving model is unavailable. Reload the factory map.");
  const cornerMotion=globalThis.fleetCornerMotion.create(site,inventory,shipping.pilotSolids);
  const model=squareFleetSchedule(site,cases,inventory,runId,shipping.fleetCargo,cornerMotion);""",
        "g.rotation.z=a.angle;}":
            'g.rotation.z=a.angle;if(a.kind==="forklift")cornerMotion?.wheels(T,g,a);}',
        'state="Waiting for "+(model.actors.get(a.waitFor)?.name||"aisle clearance");':
            'state=a.turnHold||("Waiting for "+(model.actors.get(a.waitFor)?.name||"aisle clearance"));',
        'text="Waiting for "+(a.waitFor?model.actors.get(a.waitFor).name:"aisle clearance");':
            'text=a.turnHold||("Waiting for "+(a.waitFor?model.actors.get(a.waitFor).name:"aisle clearance"));',
        'a.state==="Waiting"?"Waiting for "+(a.waitFor?model.actors.get(a.waitFor).name:"the reserved aisle")+". ":':
            'a.state==="Waiting"?(a.turnHold||("Waiting for "+(a.waitFor?model.actors.get(a.waitFor).name:"the reserved aisle")+". ")):',
    }
