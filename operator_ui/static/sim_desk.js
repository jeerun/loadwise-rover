(() => {
  "use strict";
  const $=id=>document.getElementById(id);
  const NS="http://www.w3.org/2000/svg", earlyColor="#007b71", lateColor="#b44a2c";
  const cases=["early","late"], names={early:"Early",late:"Late"};
  let data,t,lastTime=0,playing=false,follow=matchMedia("(max-width:720px)").matches,detail=true,events=[];
  const runs=()=>data.runs, rows=k=>runs()[k].rows;
  const end=k=>rows(k).at(-1).values[0];
  const last=()=>Math.max(...cases.map(end));
  const controller=()=>data.native?"QNX":"Host";
  const active=(k,s)=>rows(k)[Math.max(0,Math.min(rows(k).length-1,Math.floor((s+1e-9)/.02)-1))];
  const color=k=>k==="early"?earlyColor:lateColor;
  const fmt=(n,d=3)=>Number(n).toFixed(d).replace(/^-0(?:\.0+)?$/,x=>x.slice(1));
  function svg(parent,tag,attrs={},content=""){
    const element=document.createElementNS(NS,tag);
    for(const [key,v] of Object.entries(attrs))element.setAttribute(key,v);
    if(content)element.textContent=content;
    parent.append(element);return element;
  }
  function viewport(id){
    const s=$(id),w=s.clientWidth,h=s.clientHeight;s.replaceChildren();s.setAttribute("viewBox",`0 0 ${w} ${h}`);
    return [s,w,h];
  }
  function point(p,u,v,z){
    const [x,y,,qx,qy,qz,qw]=p;
    return [x+(1-2*(qy*qy+qz*qz))*u+2*(qx*qy-qz*qw)*v+2*(qx*qz+qy*qw)*z,
            y+2*(qx*qy+qz*qw)*u+(1-2*(qx*qx+qz*qz))*v+2*(qy*qz-qx*qw)*z];
  }
  function hull(points){
    const sorted=points.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
    function side(p){
      const turn=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
      const out=[];
      for(const a of p){while(out.length>1 && turn(out.at(-2),out.at(-1),a)<=0)out.pop();out.push(a);}
      return out.slice(0,-1);
    }
    return side(sorted).concat(side(sorted.slice().reverse()));
  }
  function drawMap(){
    const [s,w,h]=viewport("map"),p=data.plan,ee=active("early",t),ll=active("late",t);
    const mobile=w<600, pad=mobile?12:34;
    const sceneWidth=follow?(mobile?4.7:7.1):13.45;
    const scale=Math.min((w-2*pad)/sceneWidth,(h-37)/3.80);
    const focus=t>end("late")?ee.poses[0][0]:(ee.poses[0][0]+ll.poses[0][0])/2;
    const mid=follow?Math.max(1,Math.min(10.1,focus+.53)):5.57;
    const X=x=>w/2+(x-mid)*scale,Y=y=>h/2-y*scale+2;
    const poly=(points)=>points.map(([x,y])=>[X(x),Y(y)].join(",")).join(" ");
    const path=(pts,attr={})=>svg(s,"polyline",{points:poly(pts),fill:"none",...attr});
    const label=(x,y,word,attr={})=>svg(s,"text",{x:X(x),y:Y(y),fill:"#4b645a","font-size":mobile?10:12,"font-family":"Segoe UI,Arial,sans-serif",...attr},word);
    const rect=(x,y,l,b,attr)=>svg(s,"rect",{x:X(x),y:Y(y+b),width:l*scale,height:b*scale,...attr});
    const defs=svg(s,"defs"),hatch=svg(defs,"pattern",{id:"stripes",patternUnits:"userSpaceOnUse",width:9,height:9,patternTransform:"rotate(35)"});
    svg(hatch,"rect",{width:9,height:9,fill:"#826c4a"});svg(hatch,"rect",{width:3,height:9,fill:"#d5ad68"});
    rect(-.75,-1.65,12.75,3.3,{fill:"#f3f3e9",stroke:"#899b8d"});
    for(let x=0;x<=12;x++){path([[x,-1.64],[x,1.64]],{stroke:"#dce2d5"});if(!mobile||x%2===0)label(x,-1.86,x+" m",{"text-anchor":"middle","font-size":10});}
    for(const y of [-1,0,1])path([[-.75,y],[12,y]],{stroke:y===0?"#abbbad":"#dce2d5","stroke-dasharray":y===0?"5 5":"none"});
    for(const g of p.gates){
      path([[g.x_m,g.min_y_m],[g.x_m,g.max_y_m]],{stroke:"#748b70","stroke-width":2,"stroke-dasharray":"4 3"});
      for(const y of [g.min_y_m,g.max_y_m])path([[g.x_m-.075,y],[g.x_m+.075,y]],{stroke:"#73896d","stroke-width":2});
    }
    for(const [i,b] of p.obstacles.entries()){
      const [x,y]=b.center_m,[l,breadth]=b.size_m;
      rect(x-l/2,y-breadth/2,l,breadth,{fill:"url(#stripes)",stroke:"#725f43"});
      label(x+(mobile?.18:.27),y+(i?.38:-.52),i?"Barrier B":"Barrier A",{"font-weight":"600",fill:"#6b5a42"});
    }
    rect(10.61,-.32,.82,.64,{fill:"#e2e7d2",stroke:"#64794e","stroke-dasharray":"3 2"});
    label(11.03,.49,"Dock",{"text-anchor":"middle","font-weight":"600"});label(-.48,.47,"Start",{"font-size":10});
    for(const k of cases){
      const all=rows(k),f=active(k,t),last=all.indexOf(f);
      const pts=all.map(frame=>frame.poses[0].slice(0,2));
      path(pts,{stroke:color(k),"stroke-width":1.4,"stroke-opacity":.31,"stroke-dasharray":k==="late"?"4 5":"3 4"});
      path(pts.slice(0,last+1),{stroke:color(k),"stroke-width":2.6,"stroke-dasharray":k==="late"?"7 4":"none"});
    }
    const paintVehicle=k=>{
      const f=active(k,t),ink=color(k),parts=runs()[k].parts;
      const group=svg(s,"g",{"data-vehicle":k});
      const overlap=k==="late" && Math.hypot(ee.poses[0][0]-ll.poses[0][0],ee.poses[0][1]-ll.poses[0][1])<.04;
      if(overlap)group.setAttribute("opacity",".73");
      for(const part of parts){
        const pose=f.poses[part.link],cc=part.center;
        if(part.radius){
          const center=point(pose,...cc);
          svg(group,"circle",{cx:X(center[0]),cy:Y(center[1]),r:scale*part.radius,fill:k==="early"?"#274942":"#703e2d",
            "fill-opacity":overlap?.2:.94,stroke:ink,"stroke-width":.9,"data-wheel":part.link});
          const tip=point(pose,part.radius*.75,0,0);
          svg(group,"line",{x1:X(center[0]),y1:Y(center[1]),x2:X(tip[0]),y2:Y(tip[1]),stroke:"#f1ebcb","stroke-width":.85});
          if(k==="late" && part.link===2 && runs().late.events.contact_s!==null &&
             Math.abs(t-runs().late.events.contact_s)<.0201 && runs().late.contacts.some(n=>n.includes("wheel_fr::tire")))
            svg(group,"circle",{cx:X(center[0]),cy:Y(center[1]),r:scale*part.radius+4,fill:"none",stroke:"#943519","stroke-width":2});
        }else{
          const [l,b,z]=part.size,corners=[];
          for(const x of [-l/2,l/2])for(const y of [-b/2,b/2])for(const h of [-z/2,z/2])corners.push(point(pose,cc[0]+x,cc[1]+y,cc[2]+h));
          svg(group,"polygon",{points:poly(hull(corners)),fill:part.name==="cargo"?(k==="early"?"#82a99a":"#db9e7c"):ink,
            "fill-opacity":overlap?.10:(part.name==="cargo"?.95:.27),stroke:ink,"stroke-width":overlap?1.4:1.7,"stroke-dasharray":k==="late"?"3 2":"none"});
        }
      }
      const front=point(f.poses[0],.30,0,.19),cx=X(front[0]),cy=Y(front[1]);
      svg(group,"circle",{cx,cy,r:1.7,fill:ink});
    };
    cases.forEach(paintVehicle);
    const meter=scale,ax=12,ay=h-8;
    svg(s,"path",{d:`M${ax},${ay-4}v4h${meter}v-4`,fill:"none",stroke:"#52695a"});
    svg(s,"text",{x:ax+meter/2,y:ay-3,"text-anchor":"middle","font-size":9,fill:"#405845"},"1 m");
  }
  function drawGraph(){
    const [s,w,h]=viewport("graph"),max=Math.max(...cases.map(end)),left=33,top=11,right=w-9,bottom=h-18;
    const from=detail?Math.max(0,Math.min(max-.8,t-.4)):0,to=detail?from+.8:max;
    const X=v=>left+(right-left)*(v-from)/(to-from),Y=v=>(top+bottom)/2-v*(bottom-top)/4.6;
    for(const v of [-2,0,2]){
      svg(s,"line",{x1:left,y1:Y(v),x2:right,y2:Y(v),stroke:v===0?"#a0afa2":"#d6ded3"});
      svg(s,"text",{x:left-5,y:Y(v)+3,"font-size":10,"text-anchor":"end",fill:"#4d6356"},String(v));
    }
    for(const k of cases)for(const governed of [true,false]){
      const coords=rows(k).filter(r=>r.values[0]>=from && r.values[0]<=to).map(r=>[X(r.values[0]),Y(governed?r.reply[1]:r.values[5])].join(",")).join(" ");
      svg(s,"polyline",{points:coords,fill:"none",stroke:color(k),"stroke-width":governed?1:2.2,"stroke-dasharray":governed?"2 2":"none"});
    }
    const ticks=detail?[.04,.22,.40,.58,.76].map(dt=>from+dt):[0,3,6,9,12];
    for(const v of ticks)svg(s,"text",{x:X(v),y:h-3,"text-anchor":"middle","font-size":10,fill:"#4d6356"},(detail?fmt(v,2):v)+" s");
    svg(s,"line",{x1:X(t),x2:X(t),y1:top-4,y2:bottom+1,stroke:"#283e35","stroke-width":1.5});
  }
  function show(){
    drawMap();drawGraph();$("time").value=t;$("timeLabel").textContent=fmt(t)+" s";$("time").setAttribute("aria-valuetext",fmt(t)+" simulated seconds");
    $("play").textContent=playing?"Ⅱ Pause":t>=last()?"↺ Replay":"▶ Play";
    $("zoom").setAttribute("aria-pressed",follow);
    $("scope").setAttribute("aria-pressed",detail);
    const ev=events.filter(e=>e.s<=t+1e-8).at(-1);
    $("moment").textContent=ev?.name||"Both rovers approach on the same line.";
    $("explain").textContent=ev?.note||"The two trials use identical starting conditions.";
    for(const button of $("events").children)button.setAttribute("aria-pressed",Math.abs(t-Number(button.dataset.t))<.0001);
    const e=active("early",t),l=active("late",t);
    $("sample").textContent=e.values[0]===l.values[0]?"Pose "+fmt(e.values[0])+" s":"Poses "+fmt(e.values[0])+" / "+fmt(l.values[0])+" s";
    const values=[["Actual speed (m/s)",r=>r.values[1]],[controller()+" speed → applied (m/s)",r=>[r.reply[0],r.values[3]]],
      ["Requested turn (m⁻¹)",r=>r.values[4]],[controller()+" turn → applied (m⁻¹)",r=>[r.reply[1],r.values[5]]],
      ["Swept clearance (m)",r=>r.values[6]]];
    $("values").innerHTML=values.map(([name,get])=>"<tr><th scope='row'>"+name+"</th>"+[e,l].map(r=>{
      const v=get(r);return "<td>"+(Array.isArray(v)?v.map(a=>fmt(a,2)).join(" → "):fmt(v,3))+"</td>";}).join("")+"</tr>").join("");
    if($("details").open)$("wire").textContent=cases.map(k=>names[k]+" · "+fmt(active(k,t).values[0])+" s\n"+active(k,t).wire.join("\n")).join("\n\n");
  }
  function seek(value){playing=false;t=Math.max(.02,Math.min(last(),Number(value)));show();}
  function loop(now){if(!playing)return;t=Math.min(last(),t+(now-lastTime)*.001*Number($("rate").value));lastTime=now;
    if(t>=last())playing=false;show();if(playing)requestAnimationFrame(loop);}
  function toggle(){if(playing){playing=false;show();return;}if(t>=last())t=.02;playing=true;lastTime=performance.now();show();requestAnimationFrame(loop);}
  function exportCsv(){
    const src=data.native?"qnx":"host";
    const cols=["case","run_id",...data.fields,src+"_speed_mps",src+"_curvature_1pm","x_m","y_m"];
    const lines=[cols.join(",")];
    for(const k of cases)for(const r of rows(k))lines.push([k,runs()[k].run_id,...r.values,...r.reply,...r.poses[0].slice(0,2)].join(","));
    const a=document.createElement("a"),url=URL.createObjectURL(new Blob([lines.join("\r\n")+"\r\n"],{type:"text/csv;charset=utf-8"}));
    a.href=url;a.download="loadwise-"+(data.native?"native":"host")+"-chicane.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  async function prepareLaunch(){
    if(!["http:","https:"].includes(location.protocol)||!["127.0.0.1","localhost","[::1]"].includes(location.hostname))return;
    $("scout").href="/scout";
    try{
      const response=await fetch("/api/catalog",{cache:"no-store"});
      if(!response.ok)return;
      const catalog=await response.json();
      if(!catalog.gazebo_ready||!catalog.token)return;
      const button=$("launch"),status=$("launchStatus");button.hidden=false;
      button.onclick=async()=>{
        button.disabled=true;status.textContent="Running two host-controlled Gazebo simulations…";
        try{
          const res=await fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json","X-Console-Token":catalog.token},
            body:JSON.stringify({action:"chicane_pair"})});
          const body=await res.json();
          if(!res.ok)throw Error(body.error||"The simulation service returned HTTP "+res.status);
          const links=[[body.replay_url,"Open new host pair"],[body.download_url,"Download evidence"]];
          if(links.some(([href])=>typeof href!=="string"||new URL(href,location.origin).origin!==location.origin))throw Error("Invalid local evidence link");
          status.textContent="Completed. ";
          for(const [href,label] of links){const a=document.createElement("a");a.href=new URL(href,location.origin).href;a.textContent=label;status.append(a," ");}
        }catch(error){status.textContent=error.message;}
        finally{button.disabled=false;}
      };
    }catch{/* Standalone use remains available when the local simulator is offline. */}
  }
  async function ready(){
    const packed=Uint8Array.from(atob($("records").textContent),c=>c.charCodeAt(0));
    data=await new Response(new Blob([packed]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
    const a=runs().early,b=runs().late,q=data.plan.cases;
    $("sourceLabel").textContent=data.source_label;
    events=[
      {s:data.first_change_s,short:"Early request",name:"Early turn requested",note:`The planner enables steering after x = ${q.early.request_x_m.toFixed(2)} m. Both rovers still occupy the same recorded pose.`},
      {s:b.events.release_s,short:"Late request",name:"Late turn requested",note:`The second run holds its line until x = ${q.late.request_x_m.toFixed(2)} m. Barrier A is at x = 3.00 m.`},
      {s:b.events.contact_s,short:"Tire contact",name:b.contacts.some(n=>n.includes("block_a::")&&n.includes("wheel_fr::"))?"Front-right tire contacts Barrier A":"Late rover contacts an obstacle",note:"The contact comes from a Gazebo solver packet. The displayed body pose is the last 20 ms sample at or before contact."},
      {s:a.events.gate_b_s,short:"Gate B",name:"Early rover crosses Gate B",note:"The crossing time comes from the vehicle center passing the second gate station."},
      {s:a.events.docked_s,short:"Dock",name:"Early rover docks",note:"The early run met the stationary dock dwell. Late run outcome: "+b.terminal+"."}
    ].filter(e=>Number.isFinite(e.s)).sort((a,b)=>a.s-b.s);
    $("time").min=.02;$("time").max=last();$("play").disabled=false;
    for(const e of events){const btn=document.createElement("button");btn.dataset.t=e.s;btn.textContent=e.short+" · "+fmt(e.s,3)+" s";btn.onclick=()=>seek(e.s);$("events").append(btn);}
    $("ids").textContent=cases.map(k=>`${names[k]} · ${runs()[k].run_id} · ${runs()[k].rows.length*2} recorded ${controller()} replies · ${runs()[k].terminal}`).join(" / ");
    $("play").onclick=toggle;$("time").oninput=()=>seek($("time").value);$("zoom").onclick=()=>{follow=!follow;show();};
    $("scope").onclick=()=>{detail=!detail;drawGraph();$("scope").setAttribute("aria-pressed",detail);};
    $("details").ontoggle=()=>{if(data)show();};$("csv").onclick=exportCsv;
    new ResizeObserver(()=>{if(Number.isFinite(t))show();}).observe($("map"));
    seek(data.first_change_s);
    window.simDesk={seek,state:()=>({t,playing,follow,frames:cases.map(k=>({case:k,run_id:runs()[k].run_id,
      sample:active(k,t).values[0],poses:active(k,t).poses,wire:active(k,t).wire,reply:active(k,t).reply}))})};
    prepareLaunch();
  }
  ready().catch(e=>{$("moment").textContent="Could not load the recorded trials.";console.error(e);});
})();
