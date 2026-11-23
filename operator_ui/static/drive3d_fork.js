// Compare two executions of the interactive yard from one tick, in simulation time.
(() => {
  "use strict";
  const tick=1/120, forward=new Set(["forward"]);
  const poses=walker=>walker.people.map(p=>({id:p.id,x_m:p.x,y_m:p.y}));
  function vehicle(run) {
    return {x_m:run.x,y_m:run.y,yaw_rad:run.yaw,speed_mps:run.speed};
  }
  function frame(branch,t,action) {
    return {t_s:t,...vehicle(branch.car),people:poses(branch.walker),action};
  }
  function separation(branch) {
    return Math.min(...branch.walker.people.map(a=>LoadWisePedestrians.clearance(branch.car,a.x,a.y)));
  }
  function branch(run,walker,touchId,mode) {
    const b={car:run.clone(),walker:walker.clone(),mode,touchId,contacts:[],frames:[],duration_s:0};
    b.initial=vehicle(b.car);
    b.min_clearance_m=separation(b);
    if(b.car.contact){
      b.contacts.push({kind:"static",t_s:0,x_m:b.car.x,y_m:b.car.y,obstacle:b.car.contact,ongoing_at_fork:true});
    }
    if(touchId){
      const person=b.walker.people.find(p=>p.id===touchId);
      if(!person)throw new Error("Unknown live worker contact "+touchId);
      b.contacts.push({kind:"pedestrian",actor_id:person.id,t_s:0,x_m:b.car.x,y_m:b.car.y,
        actor_x_m:person.x,actor_y_m:person.y,ongoing_at_fork:true});
    }
    b.frames.push(frame(b,0,mode==="assist"?b.walker.decision.action:"route"));
    return b;
  }
  function advance(b,index,actorTriggerX,last) {
    if(b.car.delivered)return;
    const t=index*tick, previousContacts=b.car.contacts;
    const step=LoadWisePractice.advance(b.car,b.walker,{dt:tick,mode:b.mode,keys:forward,
      touchId:b.touchId,actorTriggerX});
    b.touchId=step.touchId;
    b.duration_s=t;
    b.min_clearance_m=Math.min(b.min_clearance_m,step.minClearance,step.contactPoint?.clearance_m??Infinity);
    const changed=b.car.contacts-previousContacts;
    if(changed){
      // One tick may encounter a static obstacle and a walker in the same attempted motion.
      if(changed>Number(Boolean(step.personContact))){
        b.contacts.push({kind:"static",t_s:t,x_m:b.car.x,y_m:b.car.y,obstacle:b.car.contact});
      }
      if(step.personContact){
        const person=b.walker.people.find(p=>p.id===step.personContact);
        b.contacts.push({kind:"pedestrian",actor_id:person.id,t_s:t,x_m:b.car.x,y_m:b.car.y,
          actor_x_m:person.x,actor_y_m:person.y,contact_point:step.contactPoint});
      }
    }
    if(index%12===0||changed||b.car.delivered||last){
      b.frames.push(frame(b,t,b.mode==="assist"?step.snapshot.action:"route"));
    }
  }
  function result(b) {
    return {outcome:b.contacts.length?"contact":b.car.delivered?"docked":"horizon",
      delivered:b.car.delivered,duration_s:b.duration_s,contacts:b.contacts,min_clearance_m:b.min_clearance_m,
      initial:b.initial,final:vehicle(b.car),frames:b.frames};
  }
  function compare(run,walker,{touchId=null,horizon_s=8}={}) {
    const ticks=Math.round(horizon_s/tick);
    if(!Number.isFinite(horizon_s)||ticks<1||ticks>3600||Math.abs(ticks*tick-horizon_s)>1e-8){
      throw new RangeError("Choose a horizon of 1 to 3600 whole simulation ticks at 120 Hz.");
    }
    const assisted=branch(run,walker,touchId,"assist"),route=branch(run,walker,touchId,"route");
    for(let index=1;index<=ticks;index++){
      // Both worlds release walkers at the same ticks. Each controller still sees its own observations.
      const actorTriggerX=assisted.car.x;
      advance(assisted,index,actorTriggerX,index===ticks);
      advance(route,index,actorTriggerX,index===ticks);
      if(assisted.car.delivered&&route.car.delivered)break;
    }
    return {start:{time_s:walker.time,...vehicle(run),people:poses(walker),active_person_contact:touchId,
      active_static_contact:run.contact||null},horizon_s,assisted:result(assisted),route:result(route)};
  }
  function encounter(actorId,options={}) {
    if(!["picker","inspector"].includes(actorId))throw new RangeError("Unknown crossing worker.");
    const car=new LoadWisePractice.Run(),walker=LoadWisePedestrians.create();
    let touchId=null;
    for(let n=0;n<3600&&!car.delivered;n++){
      const next=LoadWisePractice.advance(car,walker,{dt:tick,mode:"assist",keys:forward,touchId});
      touchId=next.touchId;
      if(next.snapshot.conflictId===actorId&&["left","right","brake"].includes(next.snapshot.action)){
        return compare(car,walker,{...options,touchId});
      }
    }
    throw new Error("No observed avoidance decision for "+actorId);
  }
  window.LoadWiseForks={compare,encounter};
})();
