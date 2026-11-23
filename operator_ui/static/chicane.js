"use strict";
const el=id=>document.getElementById(id),labels={early:"Early steering",late:"Late steering",hold:"Hold straight",empty:"Open-floor control"};
const verdict={clean:"Clean delivery",contact:"Barrier contact",incomplete:"Other failure"};
let data,run,ghost,caseKey,stepKey,index=0,playing=false,anim=0,prediction=null,revealed=false,receipt="";
const faces=[[0,1,3,2],[4,6,7,5],[0,4,5,1],[2,3,7,6],[0,2,6,4],[1,5,7,3]];
function qpoint(p,v){
  const [x,y,z,a,b,c,d]=p,[u,k,w]=v,tx=2*(b*w-c*k),ty=2*(c*u-a*w),tz=2*(a*k-b*u);
  return [x+u+d*tx+b*tz-c*ty,y+k+d*ty+c*tx-a*tz,z+w+d*tz+a*ty-b*tx];
}
function setup(canvas){
  const box=canvas.getBoundingClientRect(),w=box.width,h=box.height,r=Math.min(2,devicePixelRatio||1);
  if(canvas.width!==Math.round(w*r)||canvas.height!==Math.round(h*r)){canvas.width=Math.round(w*r);canvas.height=Math.round(h*r);}
  const c=canvas.getContext("2d");c.setTransform(r,0,0,r,0,0);c.clearRect(0,0,w,h);return {c,w,h};
}
function seg(c,points,color,width=1,dash=[]){
  c.beginPath();points.forEach((p,i)=>i?c.lineTo(p[0],p[1]):c.moveTo(p[0],p[1]));c.setLineDash(dash);c.lineWidth=width;c.strokeStyle=color;c.stroke();c.setLineDash([]);
}
function poly(c,p,color,edge){
  c.beginPath();p.forEach((v,i)=>i?c.lineTo(v[0],v[1]):c.moveTo(v[0],v[1]));c.closePath();c.fillStyle=color;c.fill();
  if(edge){c.lineWidth=.9;c.strokeStyle=edge;c.stroke();}
}
function text(c,x,y,s,color,align="left",size=11){c.fillStyle=color;c.textAlign=align;c.font=size+"px Consolas,monospace";c.fillText(s,x,y);}
function targetGhost(){return ghost&&el("ghost").checked&&index<ghost.frames.length?ghost.frames[index]:null;}
function chase(){
  const {c,w,h}=setup(el("track")),now=run.frames[index],base=now[1][0],plan=data.plan,road=plan.road;
  const cx=base[0]-2.67,cy=base[1]*.27,cz=2.10,cos=.901,sin=.434,focal=Math.min(w*.84,h*1.25);
  function project(p){
    const dx=p[0]-cx,dy=p[1]-cy,dz=p[2]-cz,d=dx*cos-dz*sin;
    if(d<.23)return null;
    return [w*.5-focal*dy/d,h*.48-focal*(dx*sin+dz*cos)/d,d];
  }
  function ground(a,b,color,width=1,dash=[]){const p=project([...a,.003]),q=project([...b,.003]);if(p&&q)seg(c,[p,q],color,width,dash);}
  function floorPrimitive(pts,color){const pp=pts.map(v=>project([...v,.002]));if(pp.every(Boolean))poly(c,pp,color);}
  const grad=c.createLinearGradient(0,0,0,h);grad.addColorStop(0,"#87a9a7");grad.addColorStop(.28,"#5e7571");grad.addColorStop(1,"#3b504e");
  c.fillStyle=grad;c.fillRect(0,0,w,h);
  const near=Math.max(road.x_min_m,cx-.34),far=road.x_max_m;
  floorPrimitive([[near,road.right_edge_m],[far,road.right_edge_m],[far,road.left_edge_m],[near,road.left_edge_m]],"#35484b");
  for(let x=Math.ceil(cx);x<=far+1;x++)ground([x,-4.2],[x,4.2],"#586d68");
  for(let y=-4;y<=4;y++)ground([cx, y],[far+1,y],"#5b6b68");
  for(const side of [road.left_edge_m,road.right_edge_m]){ground([near,side],[far,side],"#cdd7b9",2);}
  for(let x=Math.ceil(near*2)/2;x<far;x+=.75)ground([x,0],[Math.min(far,x+.30),0],"#82938b",1);
  const finish=plan.acceptance.dock_x_m;
  for(let j=0;j<14;j++)for(let i=0;i<2;i++){
    const y=-1.40+j*.20,x=finish+i*.10;
    floorPrimitive([[x,y],[x+.10,y],[x+.10,y+.20],[x,y+.20]],(i+j)%2?"#aabcae":"#3b4949");
  }
  for(const [k,g] of plan.gates.entries()){
    if(caseKey==="empty")continue;
    ground([g.x_m,g.min_y_m],[g.x_m,g.max_y_m],"#d4ec8d",4);
    const p=project([g.x_m,(g.max_y_m+g.min_y_m)/2,.02]);
    if(p&&p[1]>10&&p[1]<h)text(c,p[0],p[1]-4,["GATE A","GATE B","CENTER"][k],"#d9efad","center",Math.max(9,Math.min(13,57/p[2])));
  }
  // Past centerline only. The preview never shows a future trace.
  for(let j=Math.max(2,index-200);j<=index;j+=2){
    const s=run.frames[j][1][0],p=run.frames[j-2][1][0];ground(p.slice(0,2),s.slice(0,2),"#91b6a2",2);
  }
  const objs=[];
  function boxShape(center,size,pose,colors,barrier,isGhost){
    const pts=[];
    for(const i of [-.5,.5])for(const j of [-.5,.5])for(const k of [-.5,.5]){
      const v=[center[0]+i*size[0],center[1]+j*size[1],center[2]+k*size[2]];
      pts.push(project(pose?qpoint(pose,v):v));
    }
    for(const [i,ids] of faces.entries()){
      const face=ids.map(j=>pts[j]);if(!face.every(Boolean))continue;
      const [a,b,d]=face;if((b[0]-a[0])*(d[1]-a[1])-(b[1]-a[1])*(d[0]-a[0])>=0)continue;
      objs.push({d:face.reduce((acc,p)=>acc+p[2],0)/4,draw:()=>{
        c.save();if(isGhost)c.globalAlpha=.37;
        poly(c,face,colors[i],isGhost?"#def9f2":"#293d3e");
        if(barrier&&i===0){
          c.clip();c.strokeStyle="#5a4939";c.lineWidth=5;
          const lo=Math.min(...face.map(v=>v[0])),hi=Math.max(...face.map(v=>v[0])),y=Math.min(...face.map(v=>v[1])),bottom=Math.max(...face.map(v=>v[1]));
          c.beginPath();for(let x=lo-(bottom-y);x<hi;x+=15){c.moveTo(x,bottom);c.lineTo(x+bottom-y,y);}c.stroke();
        }c.restore();
      }});
    }
  }
  for(const b of run.barriers)boxShape(b.center_m,b.size_m,null,["#df8654","#ac6846","#c27a48","#9c6147","#825743","#e8ad72"],true,false);
  function vehicle(r,f,isGhost){
    const deck=r.parts.find(p=>p.name==="deck"),load=r.parts.find(p=>p.name==="cargo");
    if(deck&&load){
      const pose=f[1][0],baseTop=deck.center[2]+deck.size[2]/2,crateBottom=load.center[2]-load.size[2]/2;
      for(const dx of [-.5,.5])for(const dy of [-.5,.5]){
        const x=load.center[0]+dx*load.size[0],y=load.center[1]+dy*load.size[1];
        const a=project(qpoint(pose,[x,y,baseTop])),b=project(qpoint(pose,[x,y,crateBottom]));
        if(a&&b)objs.push({d:(a[2]+b[2])/2,draw:()=>seg(c,[a,b],isGhost?"#aacac5":"#b4c5a7",1.3,[4,3])});
      }
    }
    for(const shape of r.parts){
      const p=f[1][shape.link],v=shape.center;
      if(shape.radius){
        const a=project(qpoint(p,v));if(!a)continue;
        const radius=focal*shape.radius/a[2],marker=project(qpoint(p,[v[0]+.7*shape.radius,v[1],v[2]]));
        objs.push({d:a[2],draw:()=>{c.save();c.globalAlpha=isGhost?.42:1;c.beginPath();c.arc(a[0],a[1],radius,0,Math.PI*2);c.fillStyle=isGhost?"#7fd4cd":"#18282b";c.fill();if(marker)seg(c,[a,marker],"#b2c2b0",1.8);c.restore();}});
      }else{
        const palette=isGhost?Array(6).fill("#87c6cb"):shape.name==="cargo"?
          ["#b99555","#af7a43","#c49a57","#97834e","#816b46","#ebcd76"]:
          ["#4f8e86","#549b91","#376e70","#407678","#34565b","#8eb0a0"];
        boxShape(v,shape.size,p,palette,false,isGhost);
      }
    }
  }
  const g=targetGhost();if(g)vehicle(ghost,g,true);vehicle(run,now,false);
  objs.sort((a,b)=>b.d-a.d).forEach(o=>o.draw());
  if(run.events.contact_s!==null&&now[0]>=run.events.contact_s){
    c.fillStyle="#8f412b";c.fillRect(12,h-30,152,22);text(c,20,h-14,"BARRIER CONTACT","#ffe6c8");
  }
}
function map(){
  const {c,w,h}=setup(el("map")),p=data.plan,road=p.road,L=7,R=w-9,T=7,B=h-5;
  const X=x=>L+(x-road.x_min_m)/(road.x_max_m-road.x_min_m)*(R-L),Y=y=>B-(y-road.right_edge_m)/(road.left_edge_m-road.right_edge_m)*(B-T);
  c.fillStyle="#273c3e";c.fillRect(L,T,R-L,B-T);seg(c,[[L,T],[R,T]],"#7c9187");seg(c,[[L,B],[R,B]],"#7c9187");
  for(const b of run.barriers){const [x,y]=b.center_m,[dx,dy]=b.size_m;c.fillStyle="#c98a5b";c.fillRect(X(x-dx/2),Y(y+dy/2),X(x+dx/2)-X(x-dx/2),Y(y-dy/2)-Y(y+dy/2));}
  for(const g of p.gates)if(caseKey!=="empty")seg(c,[[X(g.x_m),Y(g.min_y_m)],[X(g.x_m),Y(g.max_y_m)]],"#c7e48e",2);
  seg(c,run.frames.slice(0,index+1).map(f=>[X(f[1][0][0]),Y(f[1][0][1])]),"#c6de8d",1.5);
  const dot=(r,color)=>{if(!r)return;const pos=r[1][0];c.beginPath();c.arc(X(pos[0]),Y(pos[1]),4,0,Math.PI*2);c.fillStyle=color;c.fill();};
  dot(targetGhost(),"#8acfd0");dot(run.frames[index],"#ecdb80");
}
function earned(){
  const t=run.frames[index][0],end=index===run.frames.length-1;
  const required=data.plan.cases[caseKey].required_gates,result=[];
  for(const key of required){
    const hit=run.gates.find(g=>g.name===key),name={gate_a:"Gate A",gate_b:"Gate B",return:"Recenter"}[key];
    result.push([name,hit&&hit.time_s<=t?(hit.passed?"done":"fail"):end?"fail":"open"]);
  }
  result.push(["Contact-free",run.events.contact_s!==null&&run.events.contact_s<=t?"fail":end?"done":"open"]);
  result.push(["Upright ≤15°",end?(run.checks.upright?"done":"fail"):"open"]);
  result.push(["Dock dwell",run.events.docked_s!==null&&run.events.docked_s<=t?"done":end?"fail":"open"]);return result;
}
function paint(){
  const f=run.frames[index],checks=earned();el("speed").textContent=f[2].toFixed(2);el("clock").textContent=f[0].toFixed(2)+" s";
  el("scrub").value=index;el("score").textContent=checks.filter(x=>x[1]==="done").length+" / "+checks.length;
  el("checks").innerHTML=checks.map(([key,s])=>'<li class="'+s+'"><span>'+key+'</span><span>'+({done:"PASS",fail:"MISS",open:"·"}[s])+'</span></li>').join("");
  if(revealed){
    el("title").textContent=verdict[run.result];el("question").textContent=prediction?(prediction===run.result?"Prediction matched.":"Recorded outcome: "+verdict[run.result]+"."):"Result revealed.";
    const clear=run.minimum_gap_m===null?"":(" Minimum swept envelope clearance "+(run.minimum_gap_m*1000).toFixed(0)+" mm.");
    el("description").textContent="The physical run ended "+run.terminal+" at "+run.frames.at(-1)[0].toFixed(2)+" s."+clear+
      (run.contacts.length?" Named solver contact: "+run.contacts.join(", ")+".":" No named barrier contact.")+
      (run.checks.in_road?"":" Road-boundary criterion failed.")+(run.checks.sweep?"":" Swept-clearance criterion failed.");
  }else{
    el("title").textContent="Run setup";const release=data.plan.cases[caseKey].request_x_m;
    el("description").textContent=(caseKey==="empty"?"Open-floor calibration with no required gates.":release===null?"The nominal path holds straight.":"Steering is released when the rover reaches X = "+release.toFixed(2)+" m.")+" Raised, centered payload; ground speed and course position come from the recorded drive.";
    el("question").textContent=prediction?"Prediction locked: "+verdict[prediction]+".":"Choose a finish prediction.";
  }
  for(const b of document.querySelectorAll("[data-call]")){b.setAttribute("aria-pressed",String(b.dataset.call===prediction));b.disabled=revealed||prediction!==null;}
  el("ghost").parentElement.style.display=caseKey==="empty"?"none":"flex";
  const source=run.native?"QNX "+run.native.guest.release+" · "+run.native.replies+" verified speed/steering replies. ":"Host C++ drive. ";
  el("ghost-note").textContent=source+(caseKey==="empty"?"Open-floor calibration.":"Ghost: "+labels[ghost.case]+", same barriers and timestep.");
  chase();map();
}
function state(){if(!run)return {ready:false};const f=run.frames[index];return {ready:true,case:caseKey,step:stepKey,index,time_s:f[0],poses:f[1],speed_mps:f[2],
  ghost_run:targetGhost()?ghost.run_id:null,run_id:run.run_id,steering_reply:run.steering_replies?.[index]||null,playing,prediction,revealed,checks:earned(),result:revealed?run.result:null};}
function pause(){playing=false;cancelAnimationFrame(anim);el("play").textContent="Play replay";}
function set(i){index=Math.max(0,Math.min(i,run.frames.length-1));if(index===run.frames.length-1)revealed=true;paint();}
function seek(t){if(!Number.isFinite(t))return false;pause();set(Math.round(t/.02)-1);return state();}
function reveal(){pause();revealed=true;set(run.frames.length-1);return state();}
function play(){
  if(playing){pause();return;}if(index===run.frames.length-1)set(0);
  const origin=index,stamp=performance.now();playing=true;el("play").textContent="Pause";
  function advance(now){if(!playing)return;const next=origin+Math.floor((now-stamp)/20);if(next!==index)set(next);
    if(index===run.frames.length-1)pause();else anim=requestAnimationFrame(advance);}
  anim=requestAnimationFrame(advance);
}
function predict(v){if(!Object.hasOwn(verdict,v)||revealed||prediction!==null)return false;prediction=v;pause();set(0);play();return state();}
function select(k,s){
  if(!data||!Object.hasOwn(data.runs,k+"-"+s))return false;pause();caseKey=k;stepKey=s;run=data.runs[k+"-"+s];
  ghost=k==="empty"?null:data.runs[(k==="early"?"late":"early")+"-"+s];index=0;revealed=false;prediction=null;el("case").value=k;el("step").value=s;
  el("step").querySelector('[value="qnx-2ms"]').disabled=k!=="early"&&k!=="late";
  el("scrub").max=run.frames.length-1;
  const {frames,parts,barriers,steering_replies,...record}=run;
  if(receipt)URL.revokeObjectURL(receipt);
  receipt=URL.createObjectURL(new Blob([JSON.stringify({schema:data.schema,plan_sha256:data.plan_sha256,...record},null,2)],{type:"application/json"}));
  el("save").href=receipt;el("save").download="chicane-"+k+"-"+s+".json";paint();return state();
}
const ready=(async()=>{
  const b=Uint8Array.from(atob(el("data").textContent.trim()),c=>c.charCodeAt(0));
  data=await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
  el("case").onchange=()=>{const k=el("case").value;select(k,data.runs[k+"-"+stepKey]?stepKey:"2ms");};el("step").onchange=()=>select(caseKey,el("step").value);
  el("scrub").oninput=()=>{pause();set(Number(el("scrub").value));};el("ghost").onchange=paint;el("play").onclick=play;el("reveal").onclick=reveal;
  for(const btn of document.querySelectorAll("[data-call]"))btn.onclick=()=>predict(btn.dataset.call);
  select("early","qnx-2ms");new ResizeObserver(()=>paint()).observe(el("track"));return true;
})().catch(e=>{el("error").textContent="Unable to load recorded chicane. "+e.message;throw e;});
window.chicaneChallenge={ready,state,select,seek,play,pause,reveal,predict};
