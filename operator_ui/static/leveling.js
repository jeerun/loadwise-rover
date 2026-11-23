"use strict";
const byId=id=>document.getElementById(id), policies=["locked","active"];
const sections=Object.fromEntries(policies.map(p=>[p,document.querySelector(".bench."+p)]));
let data,pair,stepKey,index=0,playing=false,timer=0,receiptURL="";
const meterPx=307, screenX=x=>250+meterPx*x, screenY=z=>219-meterPx*z;
const f=n=>Number(n).toFixed(2);
function line(x1,y1,x2,y2,style){return '<line x1="'+f(x1)+'" y1="'+f(y1)+'" x2="'+f(x2)+'" y2="'+f(y2)+'" '+style+'/>';}
function label(x,y,s,anchor="start"){return '<text x="'+f(x)+'" y="'+f(y)+'" text-anchor="'+anchor+'">'+s+'</text>';}
function worldXZ(p,v){
  const [x,y,z,a,b,c,d]=p,[vx,vy,vz]=v;
  const tx=2*(b*vz-c*vy),ty=2*(c*vx-a*vz),tz=2*(a*vy-b*vx);
  return [x+vx+d*tx+b*tz-c*ty,z+vz+d*tz+a*ty-b*tx];
}
function hull(points){
  const pts=points.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
  const cross=(o,a,b)=>(a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0]);
  function chain(list){const p=[];for(const x of list){while(p.length>=2&&cross(p.at(-2),p.at(-1),x)<=0)p.pop();p.push(x);}p.pop();return p;}
  return chain(pts).concat(chain(pts.toReversed()));
}
function elev(policy,frame){
  const section=sections[policy],run=pair[policy], poses=frame[3],deck=poses[0],cfg=data.plan.inputs;
  const ink=policy==="locked"?"#804a35":"#17686c";
  let s="";
  for(const z of [0,.2,.4,.6]){
    const y=screenY(z);s+=line(35,y,483,y,'stroke="#ccd5cc"')+label(31,y+3,z.toFixed(1),"end");
  }
  s+=label(9,13,"Z / m")+label(144,17,"REAR","middle")+label(355,17,"FRONT","middle");
  for(const [i,sign] of [[1,1],[2,-1]]){
    const [x,z]=worldXZ(deck,[sign*cfg.wheelbase_m/2,0,0]);
    // The joint connects these two measured frames. The spindle is a diagram line.
    s+=line(screenX(x),screenY(z),screenX(poses[i][0]),screenY(poses[i][2]),
            'stroke="'+ink+'" stroke-width="3.2" stroke-dasharray="5 2"');
  }
  const solids=run.parts.toSorted((a,b)=>Number(!a.link.endsWith("_pad"))-Number(!b.link.endsWith("_pad")));
  for(const shape of solids){
    const p=poses[data.links.indexOf(shape.link)],v=shape.pos;
    if(shape.radius!==undefined){
      // Paired tires at different Y overlap in this orthographic view.
      const [x,z]=worldXZ(p,v),px=screenX(x),py=screenY(z),r=meterPx*shape.radius;
      s+='<circle class="face" cx="'+f(px)+'" cy="'+f(py)+'" r="'+f(r)+'" fill="#354346"/>'+
         '<circle cx="'+f(px)+'" cy="'+f(py)+'" r="'+f(r*.22)+'" fill="#9daaa1"/>';
    }else{
      const corners=[];
      for(const sx of [-.5,.5])for(const sy of [-.5,.5])for(const sz of [-.5,.5]){
        const [x,z]=worldXZ(p,[v[0]+sx*shape.size[0],v[1]+sy*shape.size[1],v[2]+sz*shape.size[2]]);
        corners.push([screenX(x),screenY(z)]);
      }
      const fill=shape.name==="secured_cargo"?"#d5a15a":shape.name==="deck"?ink:shape.name==="contact_plate"?"#92a998":"#667a76";
      s+='<polygon class="face" fill="'+fill+'" points="'+hull(corners).map(p=>p.map(f).join(",")).join(" ")+'"/>';
    }
  }
  const [cx,cz]=worldXZ(deck,[0,0,.12]);
  s+=label(screenX(cx),screenY(cz)+3,"30 kg","middle");
  section.querySelector(".elevation").innerHTML=s;
  section.querySelector('[data-field="pitch"]').textContent=frame[2].toFixed(2)+"°";
  for(const [ix,name,unit] of [[0,"stroke","mm"],[1,"setpoint","mm"],[2,"force","N"],[3,"pad","mm"]]){
    for(const [side,a] of [["front",frame[4]],["rear",frame[5]]]){
      const value=a[ix]*(unit==="mm"?1000:1),cell=section.querySelector('[data-value="'+side+'-'+name+'"]');
      cell.textContent=Math.abs(value)<.05?"0.0":value.toFixed(1);
    }
  }
}
function instruments(section){
  const rows=[["stroke","Stroke (mm)"],["setpoint","Delayed setpoint (mm)"],["force","Issued force (N)"],["pad","Measured pad top (mm)"]];
  section.querySelector(".instruments").innerHTML='<table><thead><tr><th scope="col">Axle measurement</th><th scope="col">Rear</th><th scope="col">Front</th></tr></thead><tbody>'+
    rows.map(([key,title])=>'<tr><th scope="row">'+title+'</th><td data-value="rear-'+key+'"></td><td data-value="front-'+key+'"></td></tr>').join("")+'</tbody></table>';
}
let chartMap;
function chart(){
  if(!pair)return;
  const svg=byId("history"),w=Math.max(285,svg.getBoundingClientRect().width),h=125,L=35,R=w-19,top=15,bottom=103;
  const frames=pair.locked.frames, tMax=frames.at(-1)[0];
  const all=policies.flatMap(p=>pair[p].frames.map(row=>row[2]));
  const low=Math.min(-1,Math.floor(Math.min(...all))),high=Math.max(1,Math.ceil(Math.max(...all)));
  const x=t=>L+t/tMax*(R-L),y=v=>bottom-(v-low)/(high-low)*(bottom-top),[lo,hi]=data.plan.acceptance.window_s;
  svg.setAttribute("viewBox","0 0 "+w+" "+h);
  let s='<rect x="'+x(lo)+'" y="'+top+'" width="'+(x(hi)-x(lo))+'" height="'+(bottom-top)+'" fill="#dee8df"/>';
  s+=label((x(lo)+x(hi))/2,10,"RMS window","middle");
  for(let v=low;v<=high;v++){
    s+=line(L,y(v),R,y(v),v===0?'stroke="#8d9f94"':'stroke="#dce3da"')+label(L-5,y(v)+3,v+"°","end");
  }
  for(let t=0;t<tMax;t+=2){s+=label(x(t),h-4,t+" s","middle");}
  for(const p of policies){
    const pts=pair[p].frames.map(row=>f(x(row[0]))+","+f(y(row[2]))).join(" ");
    s+='<polyline points="'+pts+'" fill="none" stroke="'+(p==="locked"?"#984c2d":"#09656b")+'" stroke-width="2.3" '+(p==="locked"?'stroke-dasharray="6 3"':'')+'/>';
  }
  svg.innerHTML=s+'<g id="cursor"></g>';chartMap={x,y,top,bottom};
  markChart();
}
function markChart(){
  if(!chartMap)return;
  const {x,y,top,bottom}=chartMap,px=x(pair.locked.frames[index][0]);
  let s=line(px,top,px,bottom,'stroke="#344842" stroke-width="1"');
  for(const p of policies){s+='<circle cx="'+f(px)+'" cy="'+f(y(pair[p].frames[index][2]))+'" r="3.1" fill="'+(p==="locked"?"#974b2d":"#09656b")+'" stroke="#fff"/>';}
  byId("cursor").innerHTML=s;
}
function paint(){
  const fr=pair.locked.frames[index];
  for(const p of policies)elev(p,pair[p].frames[index]);
  byId("scrub").value=index;byId("clock").textContent=fr[0].toFixed(2)+" / "+pair.locked.frames.at(-1)[0].toFixed(2)+" s";
  byId("station").textContent="Equivalent travel "+fr[1].toFixed(2)+" m";
  markChart();
}
function state(){
  if(!pair)return {ready:false};const current={};
  for(const p of policies){const f=pair[p].frames[index];current[p]={run_id:pair[p].run_id,poses:f[3],pitch_deg:f[2],front:f[4],rear:f[5]};}
  return {ready:true,step:stepKey,index,time_s:pair.locked.frames[index][0],equivalent_distance_m:pair.locked.frames[index][1],playing,...current};
}
function pause(){playing=false;cancelAnimationFrame(timer);byId("play").textContent="Play";}
function set(i){index=Math.max(0,Math.min(pair.locked.frames.length-1,i));paint();}
function seek(t){if(!Number.isFinite(t))return false;pause();const records=pair.locked.frames;
  let at=0;for(let i=1;i<records.length;i++)if(Math.abs(records[i][0]-t)<Math.abs(records[at][0]-t))at=i;
  set(at);return state();}
function jump(id){
  pause();const rows=pair.locked.frames;let best=0;
  if(id==="end")best=rows.length-1;
  else if(id==="peak"||id==="split"){
    const calc=r=>id==="peak"?Math.abs(r[2]):Math.abs(r[4][3]-r[5][3]);
    for(let i=1;i<rows.length;i++)if(calc(rows[i])>calc(rows[best]))best=i;
  }else return false;
  set(best);return state();
}
function select(step){
  if(!data||!["1ms","2ms"].includes(step))return false;
  pause();stepKey=step;pair=Object.fromEntries(policies.map(p=>[p,data.runs[p+"-"+step]]));
  index=0;byId("step").value=step;byId("scrub").max=pair.locked.frames.length-1;
  const [lo,hi]=data.plan.acceptance.window_s;
  byId("finding").textContent="During the common 7% descent ("+lo.toFixed(1)+"–"+hi.toFixed(1)+" s), deck pitch RMS was "+
    pair.locked.grade_rms_deg.toFixed(3)+"° locked and "+pair.active.grade_rms_deg.toFixed(3)+"° active. The active deck reached "+
    pair.active.peak_abs_deg.toFixed(2)+"° across the full record.";
  byId("scope").textContent="Host-only Gazebo / DART fixture, 30 kg secured to the deck. Dashed struts mark the physical joint axes. Positive stroke extends toward the pad. Issued force acts on the next physics step.";
  const receipt={schema:data.schema,plan_sha256:data.plan_sha256,window_s:[lo,hi],physics_step:step,runs:{}};
  for(const p of policies){const {frames,parts,...summary}=pair[p];receipt.runs[p]=summary;}
  if(receiptURL)URL.revokeObjectURL(receiptURL);
  receiptURL=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)],{type:"application/json"}));
  byId("receipt").href=receiptURL;byId("receipt").download="suspension-"+step+"-receipt.json";
  chart();return jump("peak");
}
function play(){
  if(playing){pause();return;}if(index===pair.locked.frames.length-1)set(0);
  let first=index,stamp=performance.now();playing=true;byId("play").textContent="Pause";
  function advance(now){
    if(!playing)return;const i=first+Math.floor((now-stamp)/(1000*data.plan.inputs.control_period_s));
    if(i!==index)set(i);if(index===pair.locked.frames.length-1)pause();else timer=requestAnimationFrame(advance);
  }timer=requestAnimationFrame(advance);
}
const ready=(async()=>{
  const raw=Uint8Array.from(atob(byId("data").textContent.trim()),c=>c.charCodeAt(0));
  data=await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
  for(const p of policies)instruments(sections[p]);
  byId("step").onchange=()=>select(byId("step").value);
  byId("scrub").oninput=()=>{pause();set(Number(byId("scrub").value));};
  byId("play").onclick=play;
  for(const id of ["peak","split","end"])byId(id).onclick=()=>jump(id);
  select("2ms");new ResizeObserver(chart).observe(byId("history"));return true;
})().catch(e=>{byId("error").textContent="Unable to load suspension recording. "+e.message;throw e;});
window.suspensionLab={ready,select,seek,jump,state,play,pause};
