"use strict";
const el=id=>document.getElementById(id),directions=["ascent","descent"],cards={};
let data,pair,policy,step,mode="station",value=2,playing=false,anim=0,receipt="";
const yaw=.37,elev=.245,cy=Math.cos(yaw),sy=Math.sin(yaw),ce=Math.cos(elev),se=Math.sin(elev);
const roll=Math.atan2(sy*se,cy),cr=Math.cos(roll),sr=Math.sin(roll);
const indices=[[0,1,3,2],[4,6,7,5],[0,4,5,1],[2,3,7,6],[0,2,6,4],[1,5,7,3]];
function point(p,v){
  const [x,y,z,a,b,c,d]=p,[u,k,w]=v,tx=2*(b*w-c*k),ty=2*(c*u-a*w),tz=2*(a*k-b*u);
  return [x+u+d*tx+b*tz-c*ty,y+k+d*ty+c*tx-a*tz,z+w+d*tz+a*ty-b*tx];
}
function nearest(run,v,by){
  const rows=run.frames;let idx=0,delta=Infinity;
  for(let i=0;i<rows.length;i++){
    const n=by==="time"?rows[i][0]:rows[i][1][0][0],dist=Math.abs(n-v);
    if(dist<delta){idx=i;delta=dist;}if(n>=v)break;
  }return idx;
}
function capture(key){
  const r=pair[key],i=nearest(r,value,mode),[t,poses,pitch,speed,front,rear,torque]=r.frames[i];
  return {index:i,run_id:r.run_id,time_s:t,poses,pitch_deg:pitch,speed_mps:speed,front,rear,torque_nm:torque,reply:r.wire[i]||null};
}
function fmt(n,d=1){
  const v=Math.abs(n)<.5*10**-d?0:n;
  return (v>0?"+":"")+v.toFixed(d);
}
function draw(key,record){
  const canvas=cards[key].querySelector("canvas"),box=canvas.getBoundingClientRect(),w=box.width,h=box.height,ratio=Math.min(devicePixelRatio||1,2);
  if(canvas.width!==Math.round(w*ratio)||canvas.height!==Math.round(h*ratio)){canvas.width=Math.round(w*ratio);canvas.height=Math.round(h*ratio);}
  const c=canvas.getContext("2d");c.setTransform(ratio,0,0,ratio,0,0);
  const run=pair[key],poses=record.poses,cx=poses[0][0]+.025,scale=Math.min(w/1.65,h/.91),mid=h*.55;
  function project([x,y,z]){
    const dx=x-cx,depth=dx*sy+y*cy,u=dx*cy-y*sy,v=depth*se-(z-.26)*ce;
    // Roll the orthographic view to give level travel a horizontal world X axis.
    return [w*.5+scale*(u*cr+v*sr),mid+scale*(v*cr-u*sr),depth*ce+z*se];
  }
  function polygon(vertices,fill,stroke){
    c.beginPath();vertices.forEach(([x,y],i)=>i?c.lineTo(x,y):c.moveTo(x,y));c.closePath();c.fillStyle=fill;c.fill();
    c.strokeStyle=stroke;c.lineWidth=.8;c.stroke();
  }
  function line(a,b,color,lw=1,dash=[]){
    c.beginPath();c.moveTo(a[0],a[1]);c.lineTo(b[0],b[1]);c.strokeStyle=color;c.lineWidth=lw;c.setLineDash(dash);c.stroke();c.setLineDash([]);
  }
  function annotate(x,y,s,align="left"){c.textAlign=align;c.font="10px Consolas,monospace";c.fillStyle="#e0e7da";c.fillText(s,x,y);}
  const sky=c.createLinearGradient(0,0,0,h);sky.addColorStop(0,"#243c43");sky.addColorStop(1,"#162b32");c.fillStyle=sky;c.fillRect(0,0,w,h);
  const solids=run.road;
  function height(x){
    const part=solids.find(p=>x>=p.corners[1][0]-1e-6&&x<=p.corners[2][0]+1e-6)||solids[0];
    const [a,b]=part.corners.slice(1,3);return a[1]+(b[1]-a[1])*(x-a[0])/(b[0]-a[0]);
  }
  for(const solid of solids){
    const [a,b]=solid.corners.slice(1,3),half=solid.width_m/2;
    const corners=[[a[0],-half,a[1]],[b[0],-half,b[1]],[b[0],half,b[1]],[a[0],half,a[1]]];
    polygon(corners.map(project),solid.name===key?"#52696a":"#465d60","#768c89");
    for(let x=Math.ceil(Math.max(a[0],cx-2)*2)/2;x<=Math.min(cx+2,b[0]);x+=.5){
      line(project([x,-half,height(x)]),project([x,half,height(x)]),"#647b79",.7);
    }
    for(const y of [-1,-.5,0,.5,1])line(project([a[0],y,a[1]]),project([b[0],y,b[1]]),"#637978",.6);
    line(project([a[0],-.62,a[1]+.001]),project([b[0],-.62,b[1]+.001]),"#cad1a6",1.2,[7,5]);
  }
  if(Math.abs(cx-data.dock_x_m)<1.6){
    const x=data.dock_x_m,z=height(x);line(project([x,-.65,z+.002]),project([x,.65,z+.002]),"#e8b46b",2);
  }
  const objects=[];
  function faces(verts,colors,edge){
    for(let i=0;i<indices.length;i++){
      const face=indices[i].map(j=>project(verts[j]));
      const [a,b,d]=face,area=(b[0]-a[0])*(d[1]-a[1])-(b[1]-a[1])*(d[0]-a[0]);
      if(area<=0)continue;
      objects.push({depth:face.reduce((s,v)=>s+v[2],0)/4,render:()=>polygon(face,colors[i],edge)});
    }
  }
  for(const [i,sgn] of [[1,1],[2,-1]]){
    const a=project(point(poses[0],[sgn*data.wheelbase_m/2,0,0])),b=project(poses[i].slice(0,3));
    objects.push({depth:(a[2]+b[2])/2,render:()=>{line(a,b,"#182c30",4);line(a,b,"#90b9ac",1.7,[4,2]);}});
  }
  for(const sh of run.parts){
    const pose=poses[data.links.indexOf(sh.link)],v=sh.pos;
    if(sh.radius!==undefined){
      const center=project(point(pose,v)),r=sh.radius*scale,mark=project(point(pose,[v[0]+sh.radius*.74,v[1],v[2]]));
      objects.push({depth:center[2],render:()=>{
        const fill=c.createRadialGradient(center[0]-r*.4,center[1]-r*.5,r*.05,center[0],center[1],r);
        fill.addColorStop(0,"#76857f");fill.addColorStop(.49,"#394b4e");fill.addColorStop(1,"#15272c");
        c.beginPath();c.arc(center[0],center[1],r,0,Math.PI*2);c.fillStyle=fill;c.fill();c.strokeStyle="#182e32";c.stroke();
        line(center,mark,"#c0cba8",1.8);
      }});
    }else{
      const verts=[];for(const sx of [-.5,.5])for(const sy of [-.5,.5])for(const sz of [-.5,.5])
        verts.push(point(pose,[v[0]+sx*sh.size[0],v[1]+sy*sh.size[1],v[2]+sz*sh.size[2]]));
      const colors=sh.name==="secured_cargo"?["#975e35","#a96d42","#9d683e","#c38b54","#93572f","#e7b97c"]:
        sh.name==="deck"?["#185056","#387f86","#285a62","#43838a","#21434c","#76a7a6"]:Array(6).fill("#768781");
      faces(verts,colors,sh.name==="secured_cargo"?"#775533":"#27464b");
    }
  }
  objects.sort((a,b)=>a.depth-b.depth).forEach(o=>o.render());
  for(let x=Math.ceil((cx-.9)*2)/2;x<=cx+.9;x+=.5){
    const p=project([x,.57,height(x)]);
    if(p[0]>20&&p[0]<w-20&&p[1]<h-7)annotate(p[0],p[1]+7,x.toFixed(1)+" m","center");
  }
  annotate(9,15,"WORLD +X  →");annotate(w-9,15,"ORTHOGRAPHIC","right");
}
function paint(){
  for(const k of directions){
    const s=capture(k),card=cards[k],r=pair[k];draw(k,s);
    card.querySelector(".pitch").textContent=fmt(s.pitch_deg,2)+"°";
    card.querySelector(".timing").textContent=s.poses[0][0].toFixed(3)+" m   ·   "+s.time_s.toFixed(2)+" s   ·   "+s.speed_mps.toFixed(2)+" m/s";
    for(const side of ["front","rear"]){
      const val=s[side][0],g=card.querySelector('[data-axle="'+side+'"]'),bar=g.querySelector("i");
      g.querySelector("strong").textContent=fmt(val*1000)+" mm";
      const pct=Math.min(50,Math.abs(val/data.plot_limit_m)*50);
      bar.style.width=pct+"%";bar.style.left=(val<0?50-pct:50)+"%";bar.classList.toggle("negative",val<0);
    }
    const src=card.querySelector(".native");
    src.textContent=r.native?("QNX "+r.native.identity.release+"  ·  LWEXT1 reply "+(s.index+1)+" / "+r.native.samples):"Host controller  ·  Gazebo / DART";
    src.title=s.reply||r.run_id;
  }
  el("scrub").value=Math.round(value*(mode==="time"?100:1000));el("value").textContent=value.toFixed(2)+(mode==="time"?" s":" m");
}
function state(){return pair?{ready:true,policy,step,mode,value,playing,ascent:capture("ascent"),descent:capture("descent")}:{ready:false};}
function pause(){playing=false;cancelAnimationFrame(anim);el("play").textContent="Play";}
function setting(kind){
  mode=kind;el("by").value=kind;
  const bound=kind==="time"?Math.max(...directions.map(k=>pair[k].terminal_s))*100:
    Math.min(...directions.map(k=>Math.max(...pair[k].frames.map(f=>f[1][0][0]))))*1000;
  el("scrub").max=Math.round(bound);el("scrub").step=kind==="time"?2:5;
}
function set(kind,n){if(!Number.isFinite(n))return false;pause();setting(kind);value=Math.max(0,Math.min(n,Number(el("scrub").max)/(kind==="time"?100:1000)));paint();return state();}
function station(x){return set("station",x);}function seek(t){return set("time",t);}
function jump(key){if(key==="end")return seek(Math.max(...directions.map(k=>pair[k].terminal_s)));return station({entry:1,grade:2,exit:3}[key]);}
function select(p,s){
  if(!["active","host-active","locked"].includes(p)||!["2ms","1ms"].includes(s))return false;
  pause();policy=p;step=s;el("policy").value=p;el("step").value=s;const key=p==="active"?"qnx":p==="host-active"?"active":"locked";
  pair=Object.fromEntries(directions.map(k=>[k,data.runs[k+"-"+key+"-"+s]]));
  el("result").textContent="Across 41 matched stations from 1.60 to 2.40 m, RMS deck pitch was "+pair.ascent.rms_pitch_deg.toFixed(3)+"° uphill and "+pair.descent.rms_pitch_deg.toFixed(3)+"° downhill.";
  el("docking").textContent=directions.map(k=>{const r=pair[k],mm=(r.terminal_x_m-data.dock_x_m)*1000;return (k==="ascent"?"Uphill":"Downhill")+" "+r.outcome+" at "+r.terminal_s.toFixed(2)+" s, "+Math.abs(mm).toFixed(0)+" mm "+(mm>=0?"past":"short of")+" dock center.";}).join(" ");
  const report={schema:data.schema,policy,step,runs:{}};
  for(const k of directions){const {frames,parts,road,wire,...summary}=pair[k];report.runs[k]=summary;}
  if(receipt)URL.revokeObjectURL(receipt);receipt=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));
  el("receipt").href=receipt;el("receipt").download="grade-"+p+"-"+s+"-receipt.json";return station(2);
}
function play(){
  if(playing){pause();return;}let stamp=performance.now(),start=capture("ascent").time_s;
  if(start>=pair.ascent.terminal_s-.03)start=pair.ascent.frames[0][0];
  playing=true;el("play").textContent="Pause";const max=mode==="time"?Math.max(...directions.map(k=>pair[k].terminal_s)):pair.ascent.terminal_s;
  function advance(now){if(!playing)return;const t=Math.min(max,start+(now-stamp)/1000),f=pair.ascent.frames[nearest(pair.ascent,t,"time")];
    value=mode==="time"?t:Math.max(0,f[1][0][0]);paint();if(t>=max)pause();else anim=requestAnimationFrame(advance);}
  anim=requestAnimationFrame(advance);
}
const ready=(async()=>{
  const bytes=Uint8Array.from(atob(el("data").textContent.trim()),c=>c.charCodeAt(0));
  data=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
  for(const k of directions){
    const card=el("view").content.firstElementChild.cloneNode(true);cards[k]=card;card.id=k;
    card.querySelector("h2").textContent=k==="ascent"?"Climbing":"Descending";card.querySelector(".grade").textContent=k==="ascent"?"+7% · 140 mm rise":"−7% · 140 mm fall";el("views").append(card);
  }
  el("play").onclick=play;el("policy").onchange=()=>select(el("policy").value,step);el("step").onchange=()=>select(policy,el("step").value);
  el("by").onchange=()=>{const s=capture("ascent");el("by").value==="time"?seek(s.time_s):station(s.poses[0][0]);};
  el("scrub").oninput=()=>{pause();value=Number(el("scrub").value)/(mode==="time"?100:1000);paint();};
  for(const id of ["entry","grade","exit","end"])el(id).onclick=()=>jump(id);
  select("active","2ms");new ResizeObserver(()=>paint()).observe(el("views"));return true;
})().catch(e=>{el("error").textContent="Could not open the grade records. "+e.message;throw e;});
window.gradeDrive={ready,select,seek,station,jump,state,play,pause};
