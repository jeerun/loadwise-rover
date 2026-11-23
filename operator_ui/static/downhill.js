"use strict";
const el=id=>document.getElementById(id), names=["locked","active"], cards={};
let data,study,pair,approach,step,sync="station",value=0,playing=false,anim=0,url="";
const palette={locked:"#975438",active:"#18676c"};
function surface(canvas){
  const box=canvas.getBoundingClientRect(),w=box.width,h=box.height,d=Math.min(devicePixelRatio||1,2);
  if(canvas.width!==Math.round(w*d)||canvas.height!==Math.round(h*d)){canvas.width=Math.round(w*d);canvas.height=Math.round(h*d);}
  const c=canvas.getContext("2d");c.setTransform(d,0,0,d,0,0);c.clearRect(0,0,w,h);return {c,w,h};
}
function line(c,points,color,width=1,dash=[]){
  c.beginPath();points.forEach(([x,y],i)=>i?c.lineTo(x,y):c.moveTo(x,y));c.strokeStyle=color;c.lineWidth=width;
  c.setLineDash(dash);c.stroke();c.setLineDash([]);
}
function polygon(c,pts,fill,edge){
  c.beginPath();pts.forEach(([x,y],i)=>i?c.lineTo(x,y):c.moveTo(x,y));c.closePath();
  c.fillStyle=fill;c.fill();c.strokeStyle=edge;c.lineWidth=1;c.stroke();
}
function dot(c,x,y,r,color){c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fillStyle=color;c.fill();}
function txt(c,x,y,s,align="left"){c.font="11px Consolas, monospace";c.textAlign=align;c.fillStyle="#465850";c.fillText(s,x,y);}
function nearest(p,key,target){
  const frames=pair[p].frames;let best=0,d=Infinity;
  for(let i=0;i<frames.length;i++){
    const n=key==="time"?frames[i][0]:frames[i][1][0],diff=Math.abs(target-n);
    if(diff<d){best=i;d=diff;}
    // Use the first forward crossing for position matching. Later standstill or rollback cannot replace it.
    if(n>=target)break;
  }return best;
}
function shot(p){
  const i=nearest(p,sync,value),f=pair[p].frames[i];
  return {index:i,time_s:f[0],xyz:f[1],pitch_deg:f[2],speed_mps:f[3],front:f[4],rear:f[5],torque_nm:f[6],drawing:f[7],run_id:pair[p].run_id,wire:pair[p].wire?.[i]||null};
}
function drawVehicle(p,s){
  const {c,w,h}=surface(cards[p].querySelector(".side")),run=pair[p],base=s.xyz,road=study.plan.route;
  // Both axes have one common metres-to-pixels scale; the moving camera follows measured deck X.
  const scale=Math.min((w-22)/1.9,(h-44)/.66),center=base[0]+.03,zero=h-24;
  const X=x=>w/2+(x-center)*scale,Y=z=>zero-z*scale,P=([x,z])=>[X(x),Y(z)];
  c.fillStyle="#edf1e9";c.fillRect(0,0,w,h);
  for(let x=Math.ceil((center-w/(2*scale))*2)/2;X(x)<w;x+=.5){
    line(c,[[X(x),17],[X(x),h-18]],"#d6ded2");txt(c,X(x),h-5,x.toFixed(1)+" m","center");
  }
  for(const item of run.road)polygon(c,item.corners.map(P),item.name==="descent"?"#9bae9c":"#b9c6b5","#6e8271");
  const gate=road.dock_target_x_m,band=road.dock_tolerance_x_m;
  if(X(gate)>0&&X(gate)<w){
    c.fillStyle="#acc8bc";c.fillRect(X(gate-band),Y(.04),2*band*scale,3);
    line(c,[[X(gate),Y(.04)],[X(gate),Y(.35)]],"#8b5536",1,[4,3]);txt(c,X(gate),Y(.37),"dock","center");
  }
  for(const axle of [s.front,s.rear])line(c,[P(axle[3]),P(axle[4])],palette[p],2.8,[3,2]);
  for(let j=0;j<run.shapes.length;j++){
    const sh=run.shapes[j],points=s.drawing[j].map(P);
    if(sh.radius!==undefined){
      const [x,y]=points[0],r=sh.radius*scale;dot(c,x,y,r,"#324246");dot(c,x,y,r*.28,"#8c9f97");
      line(c,points,"#cad3c0",1.6);
    }else{
      const fill=sh.name==="secured_cargo"?"#d8a35f":sh.name==="deck"?palette[p]:"#698077";
      polygon(c,points,fill,"#324641");
    }
  }
  const title=base[0]<road.entry_x_m?"UPPER LANDING":base[0]>road.exit_x_m?"LOWER LANDING":"7% DESCENT";
  txt(c,10,13,title);txt(c,w-9,13,"X–Z  /  1:1","right");
}
function readout(p,s){
  const card=cards[p];drawVehicle(p,s);
  card.querySelector(".pitch").textContent=s.pitch_deg.toFixed(2)+"°";
  card.querySelector(".sample").textContent="X "+s.xyz[0].toFixed(3)+" m  ·  "+s.time_s.toFixed(2)+" s  ·  "+s.speed_mps.toFixed(2)+" m/s";
  for(const [label,ax,i] of [["front",s.front,0],["rear",s.rear,2]]){
    const vals=[ax[0]*1000,ax[1]*1000,ax[2],s.torque_nm[i].toFixed(2)+" / "+s.torque_nm[i+1].toFixed(2)];
    vals.forEach((v,j)=>{card.querySelector('[data-field="'+label+j+'"]').textContent=typeof v==="string"?v:(Math.abs(v)<.05?0:v).toFixed(1);});
  }
}
function chart(shots){
  const {c,w,h}=surface(el("course")),L=36,R=w-18,T=9,B=h-22,route=study.plan.route;
  const end=route.dock_target_x_m+.36;
  const all=names.flatMap(p=>pair[p].frames.map(f=>f[2]));
  const low=Math.min(-1,Math.floor(Math.min(...all))),high=Math.max(1,Math.ceil(Math.max(...all)));
  const X=x=>L+x/end*(R-L),Y=p=>B-(p-low)/(high-low)*(B-T);
  const [lo,hi]=study.plan.acceptance.grade_grid_from_to_increment_m;
  c.fillStyle="#dce7dc";c.fillRect(X(lo),T,X(hi)-X(lo),B-T);txt(c,(X(lo)+X(hi))/2,T,"RMS","center");
  for(let d=low;d<=high;d+=2){line(c,[[L,Y(d)],[R,Y(d)]],"#dce3d9");txt(c,L-4,Y(d)+3,d+"°","right");}
  for(let x=0;x<end;x++){txt(c,X(x),h-4,x+" m","center");}
  for(const x of [route.entry_x_m,route.exit_x_m,route.dock_target_x_m])line(c,[[X(x),T],[X(x),B]],"#a1afa4",1,[2,3]);
  for(const p of names){
    const r=pair[p].frames;line(c,r.map(f=>[X(f[1][0]),Y(f[2])]),palette[p],2,p==="locked"?[6,3]:[]);
    const s=shots[p];dot(c,X(s.xyz[0]),Y(s.pitch_deg),3.5,palette[p]);
  }
}
function paint(){
  const shots=Object.fromEntries(names.map(p=>[p,shot(p)]));for(const p of names)readout(p,shots[p]);chart(shots);
  el("scrub").value=Math.round(value*(sync==="time"?100:1000));el("clock").textContent=value.toFixed(2)+(sync==="time"?" s":" m");
  if(shots.active.wire){
    const n=pair.active.native;
    el("guest").textContent=n.guest_identity.system+" "+n.guest_identity.release+" / "+n.guest_identity.processor;
    el("reply-count").textContent="Axle reply "+(shots.active.index+1)+" of "+n.samples+" · Applied after 4 samples";
    el("wire").textContent=shots.active.wire[1];
  }
}
function state(){
  if(!pair)return {ready:false};return {ready:true,approach,step,mode:sync,value,playing,locked:shot("locked"),active:shot("active")};
}
function pause(){playing=false;cancelAnimationFrame(anim);el("play").textContent="Play";}
function setMode(key){
  sync=key;el("match").value=key;
  const bound=key==="time"?Math.max(...names.map(p=>pair[p].terminal_time_s))*100:
    Math.min(...names.map(p=>Math.max(...pair[p].frames.map(f=>f[1][0]))))*1000;
  el("scrub").max=Math.round(bound);el("scrub").step=key==="time"?2:5;
}
function seekValue(key,v){
  if(!Number.isFinite(v))return false;pause();setMode(key);
  value=Math.max(0,Math.min(v,Number(el("scrub").max)/(key==="time"?100:1000)));paint();return state();
}
function seek(t){return seekValue("time",t);}
function station(x){return seekValue("station",x);}
function jump(which){
  const r=study.plan.route;if(which==="end")return seek(Math.max(...names.map(p=>pair[p].terminal_time_s)));
  const x={entry:r.entry_x_m,grade:(r.entry_x_m+r.exit_x_m)/2,exit:r.exit_x_m}[which];
  return x===undefined?false:station(x);
}
function select(a,s){
  if(!data||!Object.hasOwn(data.studies,a)||!["1ms","2ms"].includes(s))return false;
  pause();approach=a;step=s;study=data.studies[a];pair=Object.fromEntries(names.map(p=>[p,study.runs[p+"-"+s]||data.studies.revised.runs[p+"-"+s]]));
  el("native-proof").hidden=a!=="qnx";cards.active.querySelector("h2").textContent=a==="qnx"?"Active leveling · QNX":"Active leveling";
  el("approach").value=a;el("step").value=s;
  const [lo,hi]=study.plan.acceptance.grade_grid_from_to_increment_m;
  const num=p=>pair[p].rms_deg===null?"unavailable":pair[p].rms_deg.toFixed(3)+"°";
  el("pitch-result").textContent="Over 41 matched stations from "+lo.toFixed(2)+" to "+hi.toFixed(2)+" m, deck pitch RMS was "+num("locked")+" locked and "+num("active")+" active.";
  const route=study.plan.route;
  function outcome(p){
    const r=pair[p],residual=(r.terminal_x_m-route.dock_target_x_m)*1000,verb=r.outcome==="docked"?"docked":"ended with "+r.outcome;
    return (p==="locked"?"Locked":"Active")+" "+verb+" at "+r.terminal_time_s.toFixed(2)+" s, "+Math.round(Math.abs(residual))+" mm "+(residual>=0?"past":"short of")+" center.";
  }
  el("dock-result").textContent=outcome("locked")+" "+outcome("active")+" Dock tolerance ±"+Math.round(route.dock_tolerance_x_m*1000)+" mm.";
  const receipt={schema:data.schema,approach,step,plan_sha256:study.plan_sha256,runs:{}};
  for(const p of names){const {frames,shapes,road,wire,...meta}=pair[p];receipt.runs[p]=meta;}
  if(url)URL.revokeObjectURL(url);url=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:"application/json"}));
  el("save").href=url;el("save").download="downhill-"+a+"-"+s+".json";return jump("grade");
}
function play(){
  if(playing){pause();return;}let base=shot("active").time_s;
  if(base>=pair.active.terminal_time_s-.025){base=pair.active.frames[0][0];}
  const start=performance.now();playing=true;el("play").textContent="Pause";
  function update(now){
    if(!playing)return;const target=base+(now-start)/1000,max=sync==="time"?Math.max(...names.map(p=>pair[p].terminal_time_s)):pair.active.terminal_time_s;
    const t=Math.min(max,target),f=pair.active.frames[nearest("active","time",t)];
    value=sync==="time"?t:Math.max(0,f[1][0]);paint();
    if(target>=max)pause();else anim=requestAnimationFrame(update);
  }anim=requestAnimationFrame(update);
}
const ready=(async()=>{
  const bin=Uint8Array.from(atob(el("data").textContent.trim()),c=>c.charCodeAt(0));
  data=await new Response(new Blob([bin]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
  for(const p of names){
    const section=el("card").content.firstElementChild.cloneNode(true);cards[p]=section;section.id=p;
    section.querySelector("h2").textContent=p==="locked"?"Locked axles":"Active leveling";
    const desc=["Stroke (mm)","Delayed setpoint (mm)","Issued strut force (N)","Wheel torque L / R (N·m)"];
    section.querySelector("tbody").innerHTML=desc.map((d,i)=>'<tr><th scope="row">'+d+'</th><td data-field="rear'+i+'"></td><td data-field="front'+i+'"></td></tr>').join("");
    el("pair").append(section);
  }
  el("play").onclick=play;el("approach").onchange=()=>select(el("approach").value,step);el("step").onchange=()=>select(approach,el("step").value);
  el("match").onchange=()=>{const s=shot("active");if(el("match").value==="time")seek(s.time_s);else station(s.xyz[0]);};
  el("scrub").oninput=()=>{pause();value=Number(el("scrub").value)/(sync==="time"?100:1000);paint();};
  for(const id of ["entry","grade","exit","end"])el(id).onclick=()=>jump(id);
  select("qnx","2ms");new ResizeObserver(()=>paint()).observe(el("pair"));return true;
})().catch(e=>{el("error").textContent="Unable to load measured drive. "+e.message;throw e;});
window.downhillDrive={ready,select,seek,station,jump,state,play,pause};
