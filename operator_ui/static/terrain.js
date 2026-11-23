"use strict";
const el=id=>document.getElementById(id);
const labels={flat:"Flat control",ramp:"7% ramp",seam:"12 mm raised seam"};
let records, run, key, index=0, playing=false, startStamp=0, startIndex=0, receiptURL="";
const plot=el("drawing"), inset=el("profile");
function transform(p,v){
  const [x,y,z,qx,qy,qz,qw]=p,[vx,vy,vz]=v;
  const tx=2*(qy*vz-qz*vy),ty=2*(qz*vx-qx*vz),tz=2*(qx*vy-qy*vx);
  return [x+vx+qw*tx+qy*tz-qz*ty,z+vz+qw*tz+qx*ty-qy*tx];
}
function hull(pts){
  const list=pts.toSorted((a,b)=>a[0]-b[0]||a[1]-b[1]);
  const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
  function chain(src){
    const points=[];
    for(const p of src){while(points.length>=2&&cross(points.at(-2),points.at(-1),p)<=0)points.pop();points.push(p);}
    points.pop();return points;
  }
  return chain(list).concat(chain(list.toReversed()));
}
function canvasBox(canvas){
  const box=canvas.getBoundingClientRect(),d=Math.min(2,devicePixelRatio||1),w=box.width,h=box.height;
  if(canvas.width!==Math.round(w*d)||canvas.height!==Math.round(h*d)){
    canvas.width=Math.round(w*d);canvas.height=Math.round(h*d);
  }
  const ctx=canvas.getContext("2d");ctx.setTransform(d,0,0,d,0,0);ctx.clearRect(0,0,w,h);
  return {ctx,w,h};
}
function poly(ctx,points,color,outline,close=true){
  ctx.beginPath();points.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));
  if(close)ctx.closePath();if(color){ctx.fillStyle=color;ctx.fill();}
  if(outline){ctx.strokeStyle=outline;ctx.lineWidth=1;ctx.stroke();}
}
function circle(ctx,x,y,r,color){
  ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fillStyle=color;ctx.fill();
}
function text(ctx,s,x,y,color="#384d4f",align="left"){
  ctx.font="11px Consolas, monospace";ctx.fillStyle=color;ctx.textAlign=align;ctx.fillText(s,x,y);
}
function metres(m){return m.toFixed(3)+" m";}
function mm(m){return (m*1000).toFixed(1)+" mm";}
function frame(){return run.frames[index];}
function currentBase(){return frame()[1][run.order.indexOf("base")];}
function elevation(){
  const {ctx,w,h}=canvasBox(plot),base=currentBase(),t=frame()[0],poses=frame()[1];
  const scale=Math.min(w/3.65,(h-62)/1.11);
  const center=base[0]+.36, ground=h-35;
  const X=x=>(x-center)*scale+w*.5,Z=z=>ground-z*scale,P=([x,z])=>[X(x),Z(z)];
  const lo=center-w/(2*scale),hi=center+w/(2*scale);
  ctx.fillStyle="#edf2ee";ctx.fillRect(0,0,w,h);
  for(let x=Math.ceil(lo/.5)*.5;x<=hi;x+=.5){
    poly(ctx,[[X(x),35],[X(x),ground+8]],null,"#d7dfd9",false);
  }
  for(let z=.25;Z(z)>33;z+=.25){poly(ctx,[[0,Z(z)],[w,Z(z)]],null,"#dfe6df",false);}
  const level=Z(0);
  ctx.fillStyle="#ced5c7";ctx.fillRect(0,level,w,h-level);
  poly(ctx,[[0,level],[w,level]],null,"#536c5c",false);
  for(const panel of run.solids){poly(ctx,panel.corners.map(P),"#b6c4ad","#657969");}
  for(let x=Math.ceil(lo/.5)*.5;x<=hi;x+=.5){
    text(ctx,x.toFixed(1)+" m",X(x),h-8,"#526153","center");
  }
  // Project all eight box corners to a true-scale X-Z orthographic view.
  const order={base:0,load:2,fork:1,wheel_fl:3,wheel_fr:3,wheel_rl:3,wheel_rr:3};
  const parts=run.parts.toSorted((a,b)=>order[a.link]-order[b.link]);
  for(const part of parts){
    const pose=poses[run.order.indexOf(part.link)],[x,y,z]=part.pose, pos=transform(pose,[x,y,z]);
    if(part.shape==="sphere"){
      const radius=part.radius*scale, px=X(pos[0]), pz=Z(pos[1]);
      circle(ctx,px,pz,radius,"#273b3d");circle(ctx,px,pz,radius*.51,"#677d78");circle(ctx,px,pz,radius*.15,"#d5d9ce");
      const dir=P(transform(pose,[x+part.radius*.58,y,z]));
      poly(ctx,[[px,pz],dir],null,"#acbbb1",false);
    }else{
      const vertices=[];
      for(const dx of [-.5,.5])for(const dy of [-.5,.5])for(const dz of [-.5,.5])
        vertices.push(P(transform(pose,[x+dx*part.size[0],y+dy*part.size[1],z+dz*part.size[2]])));
      const color=part.name==="cargo"?"#d9993d":part.name==="pallet_deck"||part.name.startsWith("runner")?"#9c7950":
        part.link==="fork"?"#bd903e":part.name==="deck"?"#45676a":"#435658";
      poly(ctx,hull(vertices),color,"#354b49");
    }
  }
  const goal=X(run.goal_x_m);
  if(goal>=10&&goal<w-18){ctx.setLineDash([4,3]);poly(ctx,[[goal,Z(0)+2],[goal,Z(.38)]],null,"#ad5227",false);ctx.setLineDash([]);text(ctx,"dock line",goal-3,Z(.39),"#8f4b2a","right");}
  const bar=Math.max(0.25,scale>200?.25:.5),xx=16,yy=h-45;
  poly(ctx,[[xx,yy-4],[xx,yy],[xx+bar*scale,yy],[xx+bar*scale,yy-4]],null,"#254a4a",false);
  text(ctx,bar.toFixed(2)+" m",xx,yy-7);
  text(ctx,frame()[4].toUpperCase()+"  "+t.toFixed(2)+" s",w-12,w<510?36:19,"#3e5b58","right");
}
function profile(){
  const {ctx,w,h}=canvasBox(inset),pts=run.line,start=pts[0][0],end=pts.at(-1)[0],base=currentBase()[0];
  const top=Math.max(...pts.map(p=>p[1])),left=44,right=18,bottom=h-25,mark=13;
  const sx=(w-left-right)/(end-start);
  // A separate surveyed profile deliberately enlarges Z. Print the actual ratio for this viewport.
  const sz=(h-51)/Math.max(.018,top);
  const X=x=>left+(x-start)*sx,Z=z=>bottom-z*sz;
  ctx.fillStyle="#f9f9f4";ctx.fillRect(0,0,w,h);
  const screen=pts.map(([x,z])=>[X(x),Z(z)]);
  poly(ctx,[[left,bottom],...screen,[X(end),bottom]],"#c9d7c1",null);
  poly(ctx,screen,null,"#546e57",false);
  for(let x=Math.ceil(start);x<=end;x++){poly(ctx,[[X(x),bottom],[X(x),bottom+4]],null,"#7a887c",false);text(ctx,x+" m",X(x),h-6,"#51605b","center");}
  if(top>0)text(ctx,Math.round(1000*top)+" mm",left-5,Z(top)+3,"#5e706c","right");
  text(ctx,"0",left-5,bottom,"#5e706c","right");
  const px=Math.max(left,Math.min(X(end),X(base)));
  ctx.setLineDash([3,3]);poly(ctx,[[px,mark],[px,bottom]],null,"#aa552b",false);ctx.setLineDash([]);
  poly(ctx,[[px-4,mark],[px+4,mark],[px,mark+6]],"#994927",null);
  text(ctx,"base",px+5,mark+3,"#994927");
  text(ctx,"Z scale ×"+(sz/sx).toFixed(1),w-8,12,"#4c6460","right");
}
function state(){
  if(!run)return {ready:false};
  const [time,poses,pitch,shift,phase]=frame();
  return {ready:true,key,run_id:run.run_id,index,time_s:time,poses,pitch_deg:pitch,shift_m:shift,phase,
    terminal:run.terminal,step_s:run.step_s,playing};
}
function paint(){
  if(!run)return;const s=state(),b=currentBase();
  el("x").textContent=metres(b[0]);el("z").textContent=metres(b[2]);el("pitch").textContent=s.pitch_deg.toFixed(2)+"°";
  el("shift").textContent=s.shift_m===null?"Before carry":mm(s.shift_m);
  el("scrub").value=index;el("clock").textContent=s.time_s.toFixed(2)+" / "+run.frames.at(-1)[0].toFixed(2)+" s";
  elevation();profile();
}
function pause(){playing=false;el("play").textContent="Play";}
function setIndex(i){index=Math.max(0,Math.min(run.frames.length-1,i));paint();}
function seek(s){pause();if(!Number.isFinite(s))return false;setIndex(Math.round(s/.02)-1);return state();}
function jump(event){
  const i={carry:run.carry_index,peak:run.peak_index,end:run.frames.length-1}[event];
  if(!Number.isInteger(i))return false;pause();setIndex(i);return state();
}
function select(name){
  if(!records||!Object.hasOwn(records.runs,name))return false;
  pause();key=name;run=records.runs[name];index=run.peak_index;
  document.querySelectorAll("[data-surface]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.surface===run.surface)));
  el("step").value=String(run.step_s);el("step").querySelector('option[value="0.001"]').disabled=run.surface==="flat";
  el("run-title").textContent=labels[run.surface];el("trial-id").textContent=run.run_id;
  el("scrub").max=run.frames.length-1;
  el("surface-note").textContent={flat:"Level plane throughout the route.",ramp:"140 mm rise along a 2.00 m run, then a level plateau.",seam:"12 mm vertical step spanning 120 mm along the route."}[run.surface];
  const maxPitch=run.peak_abs_pitch_deg.toFixed(2)+"°";
  const terminal=run.terminal==="docked"?"Docked":"Ended with "+run.terminal.replaceAll("_"," ");
  const finalBase=run.frames.at(-1)[1][run.order.indexOf("base")];
  const deviation=run.terminal==="timeout"&&Math.abs(finalBase[1])>.12
    ?" The final lateral offset was "+mm(Math.abs(finalBase[1]))+" against the 120 mm docking tolerance.":"";
  el("outcome").textContent=terminal+" at "+run.frames.at(-1)[0].toFixed(2)+" s. "+
    (run.retained?"Pallet retained. ":"Pallet retention failed. ")+"Peak absolute chassis pitch "+maxPitch+"."+deviation;
  if(receiptURL)URL.revokeObjectURL(receiptURL);
  const {frames,parts,order,...receipt}=run;
  receiptURL=URL.createObjectURL(new Blob([JSON.stringify({schema:records.schema,plan_sha256:records.plan_sha256,...receipt},null,2)],{type:"application/json"}));
  el("export").href=receiptURL;el("export").download=name+"-receipt.json";paint();return state();
}
function play(){
  if(playing){pause();return;}if(index===run.frames.length-1)setIndex(0);
  playing=true;el("play").textContent="Pause";startIndex=index;startStamp=performance.now();
  function step(now){
    if(!playing)return;setIndex(startIndex+Math.floor((now-startStamp)/20));
    if(index===run.frames.length-1)pause();else requestAnimationFrame(step);
  }requestAnimationFrame(step);
}
const ready=(async()=>{
  const bytes=Uint8Array.from(atob(el("data").textContent.trim()),c=>c.charCodeAt(0));
  records=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
  document.querySelectorAll("[data-surface]").forEach(b=>{b.onclick=()=>{
    const s=b.dataset.surface,step=s==="flat"?.002:run.step_s;select(s+"-"+Math.round(step*1000)+"ms");
  };});
  el("step").onchange=()=>select(run.surface+"-"+Math.round(Number(el("step").value)*1000)+"ms");
  el("scrub").oninput=()=>{pause();setIndex(Number(el("scrub").value));};
  el("play").onclick=play;for(const a of ["carry","peak","end"])el(a).onclick=()=>jump(a);
  new ResizeObserver(()=>paint()).observe(plot);new ResizeObserver(()=>paint()).observe(inset);
  select("ramp-2ms");return true;
})().catch(e=>{el("error").textContent="Unable to read recorded floor trial. "+e.message;throw e;});
window.floorTrials={ready,select,seek,jump,state,pause,play};

