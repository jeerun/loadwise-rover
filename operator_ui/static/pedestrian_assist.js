// Practice-only map, cross-traffic shuttles and a constant-velocity crossing predictor.
// World x points forward down the aisle, +y is left. SI units throughout.
(() => {
  "use strict";
  const clamp=(n,lo,hi)=>Math.min(hi,Math.max(lo,n));
  const approach=(a,b,limit)=>a+clamp(b-a,-limit,limit);
  const wrap=a=>Math.atan2(Math.sin(a),Math.cos(a));
  // A continuous circular bumper bounds both transfer vehicles, including their wheel stations.
  const cartSpec=Object.freeze({bumperRadius:.21,wheelRadius:.043,acceleration:2.25});
  const stations=[[0,0],[.45,0],[2.3,.92],[3.65,.92],[6.35,-.92],[7.65,-.92],[9.83,0],[11,0]];
  function centerline(x) {
    for(let i=1;i<stations.length;i++){
      const [b,yb]=stations[i], [a,ya]=stations[i-1];
      if(x<=b){const q=clamp((x-a)/(b-a),0,1);return ya+(yb-ya)*q*q*(3-2*q);}
    }
    return 0;
  }
  function pilot(car) {
    const look=.58+Math.abs(car.speed)*.29, x=Math.min(11.03,car.x+look);
    const dx=Math.max(.08,x-car.x),dy=centerline(x)-car.y;
    const error=wrap(Math.atan2(dy,dx)-car.yaw);
    return {steering:clamp(Math.atan(1.36*Math.sin(error)/Math.max(.25,Math.hypot(dx,dy)))/.61,-1,1),
      speedCap:Math.min(1.10,Math.max(0,(10.99-car.x)*1.25))};
  }
  function initialActors(){
    return [
      {id:"shuttle",x:4.9,y:-1.74,trigger:2.80,age:0,yaw:Math.PI/2,speedY:0,wheelAngle:0,visible:false},
      {id:"returner",x:8.85,y:1.76,trigger:6.8,age:0,yaw:-Math.PI/2,speedY:0,wheelAngle:0,visible:false}
    ];
  }
  function moveActors(actors,dt,carX) {
    for(const p of actors){
      if(p.age===0 && carX<p.trigger)continue;
      p.age+=dt;
      let v=0;
      if(p.id==="shuttle")v=p.y<2.55?.68:0;
      else if(p.age<2.35)v=-.72;
      else if(p.age<2.80)v=0;
      else if(p.y<2.55)v=.72;
      if(v>0)v=Math.min(v,Math.sqrt(2*cartSpec.acceleration*Math.max(0,2.55-p.y)));
      const old=p.speedY;p.speedY=approach(old,v,cartSpec.acceleration*dt);
      const dy=.5*(old+p.speedY)*dt;
      p.y+=dy;p.wheelAngle+=dy*Math.sin(p.yaw)/cartSpec.wheelRadius;
    }
  }
  // Visibility of a point in a limited cone, with occlusion by solid gate boxes.
  function observable(car,p) {
    const dx=p.x-car.x,dy=p.y-car.y,range=Math.hypot(dx,dy);
    if(range>5.8 || (range>.65 && Math.cos(wrap(Math.atan2(dy,dx)-car.yaw))<.13))return false;
    for(const box of (window.LoadWisePractice?.obstacles||[])){
      let enter=0,exit=1;
      for(const [origin,delta,c,h] of [[car.x,dx,box.x,box.length/2],[car.y,dy,box.y,box.width/2]]){
        if(Math.abs(delta)<1e-9){if(Math.abs(origin-c)>h){exit=-1;break;}continue;}
        const a=(c-h-origin)/delta,b=(c+h-origin)/delta;
        enter=Math.max(enter,Math.min(a,b));exit=Math.min(exit,Math.max(a,b));
      }
      if(enter<exit && exit>0 && enter<1)return false;
    }
    return true;
  }
  function gap(car,px,py){
    const dx=px-car.x,dy=py-car.y,c=Math.cos(car.yaw),s=Math.sin(car.yaw);
    const along=c*dx+s*dy-.13, across=-s*dx+c*dy;
    return Math.hypot(Math.max(0,Math.abs(along)-.52),Math.max(0,Math.abs(across)-.255))-cartSpec.bumperRadius;
  }
  function updateTracks(memory,carts,car,time){
    for(const p of carts){
      p.visible=observable(car,p);
      if(!p.visible)continue;
      const old=memory.get(p.id),dt=old?time-old.seen:0;
      const previous=old&&dt>0&&dt<=.45;
      const w=previous?1-Math.exp(-dt/.14):0;
      memory.set(p.id,{id:p.id,x:p.x,y:p.y,vx:previous?old.vx+w*((p.x-old.x)/dt-old.vx):0,
        vy:previous?old.vy+w*((p.y-old.y)/dt-old.vy):0,seen:time,observations:previous?old.observations+1:1});
    }
    const result=[];
    for(const [id,t] of memory){
      const age=time-t.seen;
      if(age>.65){memory.delete(id);continue;}
      const track={...t,x:t.x+t.vx*age,y:t.y+t.vy*age,age};
      track.forecast=[0,.5,1,1.5,2].map(h=>[track.x+h*t.vx,track.y+h*t.vy]);
      result.push(track);
    }
    return result;
  }
  // Evaluate the same finite bicycle and rate-limited steering against every observed track.
  function rollout(car,intent,speed,tracks,blockedAt,lateral){
    const v={x:car.x,y:car.y,yaw:car.yaw,speed:car.speed,steer:car.steer};
    let min=Infinity,conflictId=null,staticHit=false,steering=intent;
    const path=[[v.x,v.y]],dt=.1;
    for(let i=1;i<=24;i++){
      const t=i*dt;
      const base=pilot(v);
      const steer=lateral===0?(t<.30?intent:base.steering):clamp(base.steering+lateral*Math.max(.05,1-(t-.6)/1.4),-1,1);
      if(i===1)steering=steer;
      v.steer=approach(v.steer,steer*.61,1.9*dt);v.speed=approach(v.speed,speed,(v.speed>speed?2.2:.85)*dt);
      const dyaw=v.speed*Math.tan(v.steer)/.68*dt;
      v.x+=dt*v.speed*Math.cos(v.yaw+dyaw/2);v.y+=dt*v.speed*Math.sin(v.yaw+dyaw/2);v.yaw+=dyaw;
      if(blockedAt?.(v.x,v.y,v.yaw))staticHit=true;
      for(const cart of tracks){
        const clearance=gap(v,cart.x+cart.vx*t,cart.y+cart.vy*t)-(.10+.035*t+.16*cart.age);
        if(clearance<min){min=clearance;conflictId=cart.id;}
      }
      path.push([v.x,v.y]);
    }
    return {path,clearance:min,conflictId,staticHit,steering};
  }
  function decide(car,intent,speed,tracks,blockedAt,previous){
    const baseline=rollout(car,intent,speed,tracks,blockedAt,0);
    const pass={action:"clear",steering:intent,speedCap:speed,conflictId:null,path:baseline.path};
    if(baseline.clearance>.08 || !tracks.length)return pass;
    const candidates=[];
    for(const sign of [-1,1]){
      for(const effort of [.5,.9]){
        const target=Math.min(speed,.78), trial=rollout(car,intent,target,tracks,blockedAt,sign*effort);
        if(trial.staticHit || trial.clearance<.10)continue;
        const action=sign>0?"left":"right", score=Math.min(.45,trial.clearance)-.08*effort+(previous===action?.15:0);
        candidates.push({score,action,steering:trial.steering,speedCap:target,path:trial.path,conflictId:baseline.conflictId});
      }
    }
    if(candidates.length)return candidates.sort((a,b)=>b.score-a.score)[0];
    const stopping=rollout(car,intent,0,tracks,blockedAt,0);
    return {action:"brake",steering:intent,speedCap:0,path:stopping.path,conflictId:baseline.conflictId};
  }
  class Crossing {
    constructor(){this.reset();}
    clone(){return Object.assign(new Crossing(),structuredClone(this));}
    reset(){
      this.carts=initialActors();this.memory=new Map();this.time=0;this.nextSample=0;this.tracks=[];
      this.decision={action:"clear",steering:0,speedCap:1.10,conflictId:null,path:[]};
    }
    pilot(car){return pilot(car);}
    step(dt,car,intent=0,blockedAt,requestedSpeed=1.1,actorTriggerX=car.x){
      this.time+=dt;moveActors(this.carts,dt,actorTriggerX);
      if(this.time+1e-8>=this.nextSample){
        this.nextSample=this.time+.10;
        this.tracks=updateTracks(this.memory,this.carts,car,this.time);
        this.decision=decide(car,intent,Math.max(0,requestedSpeed),this.tracks,blockedAt,this.decision.action);
      }
      return {...this.decision,carts:this.carts,tracks:this.tracks};
    }
    touching(car){return this.carts.find(p=>gap(car,p.x,p.y)<=0)?.id||null;}
  }
  function trafficCamera(carts,run,cam){
    const target=carts.reduce((best,p)=>Math.abs(p.x-run.x)<Math.abs(best.x-run.x)?p:best);
    const floor=surface(target.x,target.y);
    const at=[target.x,target.y,floor+.155],orbit=(target.id==="shuttle"?1.06:-1.06)+cam.pan,elev=clamp(.23+cam.tilt,.10,1.2),d=cam.distance;
    const eye=[at[0]+d*Math.cos(elev)*Math.cos(orbit),at[1]+d*Math.cos(elev)*Math.sin(orbit),at[2]+d*Math.sin(elev)];
    return {eye,at,id:target.id};
  }
  function surface(x,y){
    const weight=1-clamp((Math.abs(y)-2.225)/.90,0,1);
    return LoadWisePractice.terrain(x)*weight-.070*(1-weight);
  }
  function floorPose(cart){
    const c=Math.cos(cart.yaw),s=Math.sin(cart.yaw);
    const z=(x,y)=>surface(cart.x+c*x-s*y,cart.y+s*x+c*y);
    const fl=z(.096,.109),fr=z(.096,-.109),rl=z(-.096,.109),rr=z(-.096,-.109);
    return {z:(fl+fr+rl+rr)/4,pitch:-Math.atan2((fl+fr-rl-rr)/2,.192),
      roll:Math.atan2((fl+rl-fr-rr)/2,.218)};
  }
  window.LoadWiseTraffic={create:()=>new Crossing(),pilot,decide,clearance:gap,cartSpec,trafficCamera,surface,floorPose};

  // Live practice and both decision branches advance the same plant and contact response.
  const forwardKeys=new Set(["forward"]);
  window.LoadWisePractice.advance=(run,walker,{dt,mode,keys=forwardKeys,touchId=null,actorTriggerX=run.x})=>{
    const manual=mode==="manual",planned=walker.pilot(run);
    const intent=manual?Number(keys.has("left"))-Number(keys.has("right")):planned.steering;
    const requestedSpeed=manual?Math.max(.15,Math.abs(run.speed)):planned.speedCap;
    const snapshot=walker.step(dt,run,intent,window.LoadWisePractice.hit,requestedSpeed,actorTriggerX);
    const intervene=mode==="assist" && ["left","right","brake"].includes(snapshot.action);
    const command=manual?null:{
      steering:intervene?snapshot.steering:planned.steering,
      speedCap:intervene?Math.min(planned.speedCap,snapshot.speedCap):planned.speedCap
    };
    const distances=walker.carts.map(p=>gap(run,p.x,p.y));
    const before=[run.x,run.y,run.yaw,run.checkpoint,run.distance,run.wheel,run.delivered];
    run.step(dt,manual?keys:forwardKeys,command);
    const cart=walker.touching(run);
    const cartContact=cart!==touchId?cart:null;
    let contactPoint=null;
    if(cart){
      const index=walker.carts.findIndex(p=>p.id===cart),who=walker.carts[index];
      const clearance=gap(run,who.x,who.y);
      contactPoint={x:run.x,y:run.y,yaw:run.yaw,actor_id:cart,actor_x:who.x,actor_y:who.y,clearance_m:clearance};
      if(cartContact){
        run.contacts++;run.lastContact="Transfer cart";run.contactFlash=1.3;
      }
      if(clearance<=distances[index]+1e-7){
        [run.x,run.y,run.yaw,run.checkpoint,run.distance,run.wheel,run.delivered]=before;
        run.speed=0;run.dockHold=0;
      }
    }
    const minClearance=Math.min(...walker.carts.map(p=>gap(run,p.x,p.y)));
    return {snapshot,touchId:cart,cartContact,contactPoint,minClearance,command};
  };
})();
