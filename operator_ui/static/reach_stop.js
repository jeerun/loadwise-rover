"use strict";
(() => {
  const $=id=>document.getElementById(id), book=JSON.parse($("book").textContent);
  const colors=["#ffb66f","#73e4cd"], names=["Front left","Front right","Rear left","Rear right"];
  const wheels=["fl","fr","rl","rr"];
  const keys=[["direct-high","direct-low"],["direct-high-fine","direct-low-fine"],["native-high","native-low"]];
  const checks=condition=>{if(!condition)throw Error("The archived timing or vehicle does not match.")};
  const fixed=(v,n=3)=>Math.abs(v)<.5*10**-n?(0).toFixed(n):v.toFixed(n);
  const show=(e,txt)=>{if(e.textContent!==txt)e.textContent=txt};
  const press=(el,v)=>el.setAttribute("aria-pressed",String(v));
  const bytes=s=>{
    const bin=atob(s),data=new Uint8Array(bin.length);
    for(let i=0;i<bin.length;i++)data[i]=bin.charCodeAt(i);
    return data;
  };
  const raw=async(text,sha)=>{
    const data=bytes(text);
    const hashed=await crypto.subtle.digest("SHA-256",data);
    const hex=Array.from(new Uint8Array(hashed),v=>v.toString(16).padStart(2,"0")).join("");
    if(hex!==sha)throw Error("A source digest does not match. Open a fresh copy.");
    const stream=new Response(data).body.pipeThrough(new DecompressionStream("gzip"));
    return new Response(stream).json();
  };
  const reads={};
  let stage=null, set=0, selected=2, pos=14, running=false, tick=0, last=0, lookup=0;
  let pair=[], animation=0, pending=0, active=false, resume=false;
  const end=75;
  const cards=[0,1].map(j=>{
    const holder=$("trial").content.firstElementChild.cloneNode(true);
    $("comparison").append(holder);
    const ui=Object.fromEntries(Array.from(holder.querySelectorAll("[data-id]"),e=>[e.dataset.id,e]));
    ui.scene=holder.querySelector(".scene");
    ui.row=wheels.map((w,i)=>{
      const b=document.createElement("button");
      b.className="tire";b.type="button";
      b.innerHTML='<span><span class="full">'+names[i]+'</span><abbr title="'+names[i]+'">'+w.toUpperCase()+'</abbr></span><span></span><span></span>';
      b.addEventListener("click",()=>{selected=i;draw()});
      ui.tires.append(b);
      return b;
    });
    return ui;
  });
  const panel=()=>$("detail").open;
  function at(run, offset=pos) {
    return run.frames[run.meta.stop-run.meta.request+offset];
  }
  function validate(run,key){
    const {meta:m,frames}=run,q=book.runs[key];
    checks(m.run===q.run&&m.key===key&&m.first===q.first&&m.stop===q.stop&&m.last===q.last&&
      m.stop-m.first===200&&m.last-m.stop===75&&m.order.length===13&&frames.length===m.last-m.request+1);
    const idx=wheels.map(w=>m.order.indexOf("rover/wheel_"+w));
    frames.forEach((r,i)=>{
      checks(r.seq===m.request+i&&Math.abs(r.t-.02*r.seq)<1e-8&&r.pose.length===13&&
        r.pose.every(p=>p.length===7&&p.every(Number.isFinite)&&Math.abs(Math.hypot(...p.slice(3))-1)<1e-6));
      checks(r.gap.length===4&&r.forces.length===4&&r.forces.every(v=>v===null||Number.isFinite(v))&&
        idx.every((j,k)=>j>=0&&Math.abs((r.pose[j][2]-m.floor-m.radii[wheels[k]])*1000-r.gap[k])<1e-8));
      if(m.mode==="QNX"){
        const p=r.wire[0].split(" "), a=r.wire[1].split(" ");
        checks(p.slice(0,4).join(" ")==="LWLT1 "+m.run+" "+m.sources["world.sdf"]+" "+r.seq&&
          +p[4]===r.t&&+p[5]===r.requested_speed_mps&&+p[7]===r.speed_mps&&+p[8]===r.mast_m&&
          a.slice(0,5).join(" ")==="LWLT1 C "+m.run+" "+r.seq+" "+r.phase&&+a[5]===r.approved_speed_mps);
      }else checks(r.wire===null);
    });
    checks(at(run,14).gap[2]===q.marker_gaps_mm[2]&&at(run,0).approved_speed_mps===0);
    return run;
  }
  async function choose(mode){
    const id=++lookup;
    pause();
    active=false;
    $("app").setAttribute("aria-busy","true");
    try{
      const runs=await Promise.all(keys[mode].map(key=>{
        if(!reads[key])reads[key]=raw($("trial-"+key).textContent,book.runs[key].sha).then(t=>validate(t,key));
        return reads[key];
      }));
      if(id!==lookup)return;
      checks(runs.every(run=>JSON.stringify(run.meta.shapes)===JSON.stringify(reads.first??runs[0].meta.shapes)));
      reads.first=runs[0].meta.shapes;
      set=mode;pair=runs;
      document.querySelectorAll("[data-set]").forEach(e=>press(e,+e.dataset.set===mode));
      $("hold").hidden=mode!==2;
      const r=pair[0].meta, native=mode===2;
      const high=book.runs[r.key];
      const tip=pair.some(t=>t.meta.verdict.overturned);
      show($("note"),(tip?"Overturn recorded. ":"Both stayed upright. ")+(native?
        "QNX held the raised truck for "+fixed((r.first-r.request)*.02,2)+" s. Both turned with low forks.":
        "Peak rear-left gap was "+fixed(high.max_rl_mm)+" mm with the load high and "+
          fixed(book.runs[pair[1].meta.key].max_rl_mm)+" mm with it low."));
      cards.forEach((ui,i)=>show(ui.name,(i?"Low":"Raised")+(native?" start":" load")));
      active=true;
      $("play").disabled=false;
      $("app").setAttribute("aria-busy","false");
      draw();queue();
    }catch(e){problem(e)}
  }
  function problem(e){
    active=false;
    pause();
    $("error").hidden=false;
    show($("error"),"Playback unavailable. "+e.message);
  }
  function queue(){
    if(!pending)pending=requestAnimationFrame(()=>{pending=0;draw()});
  }
  function surface(canvas){
    const w=canvas.clientWidth,h=canvas.clientHeight;
    const d=Math.min(3,devicePixelRatio||1);
    if(canvas.width!==Math.round(w*d)||canvas.height!==Math.round(h*d)){
      canvas.width=Math.round(w*d);canvas.height=Math.round(h*d);
    }
    const g=canvas.getContext("2d");
    g.setTransform(d,0,0,d,0,0);g.clearRect(0,0,w,h);
    return {g,w,h};
  }
  function line(g,x1,y1,x2,y2,c,l=1){
    g.strokeStyle=c;g.lineWidth=l;
    g.beginPath();g.moveTo(x1,y1);g.lineTo(x2,y2);g.stroke();
  }
  function tireProfile(canvas,gap,radius,color) {
    // Circle section of the sphere. Scale is identical on both axes. No exaggerated lift.
    const {g,w,h}=surface(canvas);
    if(!w||!h)return;
    const mid=w*.5,baseline=h-10,scale=(baseline-4)/4.35,R=radius*1000*scale;
    const bottom=baseline-gap*scale;
    g.fillStyle="#0a131a";g.fillRect(0,0,w,h);
    const shade=g.createLinearGradient(0,0,0,baseline);
    shade.addColorStop(0,"#30404b");shade.addColorStop(1,"#18252e");
    g.fillStyle=shade;g.strokeStyle=color;g.lineWidth=1.35;
    g.beginPath();g.arc(mid,bottom-R,R,0,2*Math.PI);g.fill();g.stroke();
    g.fillStyle="#263843";g.fillRect(0,baseline,w,h-baseline);
    for(let i=-10;i<w;i+=9)line(g,i,baseline+10,i+9,baseline+1,"#425765");
    line(g,0,baseline,w,baseline,"#f0ece0",1.2);
    const y=baseline-2*scale;
    g.setLineDash([4,4]);line(g,0,y,w,y,"#94afbe77");g.setLineDash([]);
    line(g,8,y,8,baseline,"#cdd9de");
    for(let i=0;i<3;i++)line(g,5,baseline-i*scale,12,baseline-i*scale,"#cdd9de");
    g.fillStyle="#0a131a";g.fillRect(14,y-12,35,13);
    g.font="11px Segoe UI, sans-serif";g.fillStyle="#e4eaec";
    g.fillText("2 mm",16,y-2);
    if(gap>.06){
      line(g,mid,bottom+1,mid,baseline-1,color,1.5);
      line(g,mid-4,bottom+1,mid+4,bottom+1,color);
      line(g,mid-4,baseline-1,mid+4,baseline-1,color);
    }
    canvas.dataset.gap=String(gap);
    canvas.dataset.px=String(scale);
  }
  function peak(run,index){
    let best=-200;
    for(let i=-199;i<=75;i++)if(at(run,i).gap[index]>at(run,best).gap[index])best=i;
    return best;
  }
  function chart(){
    const {g,w,h}=surface($("plot"));
    if(!w||!h)return;
    const a=40, b=w-15, bottom=h-19, top=9;
    const x=offset=>a+(offset+200)*(b-a)/275;
    const y=v=>top+(3-v)*(bottom-top)/3.15;
    const xp=x(pos);
    const s=g.createLinearGradient(0,top,0,bottom);
    s.addColorStop(0,"#ffb66f16");s.addColorStop(1,"#ffb66f05");
    g.fillStyle=s;g.fillRect(x(0),top,b-x(0),bottom-top);
    g.font="12px Consolas, monospace";g.textAlign="right";g.fillStyle="#a3b7c1";
    for(const k of [0,1,2,3]){
      if(k===2)g.setLineDash([4,5]);
      line(g,a,y(k),b,y(k),k===2?"#627783":"#2a3944");
      g.setLineDash([]);
      if(h>81||k!==1)g.fillText(String(k),a-12,y(k)+4);
    }
    for(const t of [-200,-150,-100,-50,0,50]){
      if(w<480&&t!==0&&t!==50&&t%100)continue;
      line(g,x(t),top,x(t),bottom,t?"#2a3944":"#ffb66f90");
      g.fillStyle=t?"#a3b7c1":"#ffc489";g.textAlign="center";
      g.fillText(t?(t>0?"+":"")+t/50+"s":"Brake",x(t),h-3);
    }
    const dots=[];
    pair.forEach((run,j)=>{
      const color=colors[j];
      g.beginPath();
      for(let i=-200;i<=75;i++){
        const u=x(i),v=y(at(run,i).gap[selected]);
        if(i===-200)g.moveTo(u,v);else g.lineTo(u,v);
      }
      const glow=g.createLinearGradient(0,top,0,bottom);
      glow.addColorStop(0,color+"62");glow.addColorStop(1,color+"04");
      g.lineWidth=j?1.8:2.3;g.strokeStyle=color;
      if(j)g.setLineDash([6,4]);
      g.stroke();g.setLineDash([]);
      g.lineTo(b,y(0));g.lineTo(a,y(0));g.fillStyle=glow;g.fill();
      dots.push(y(at(run).gap[selected]));
      const n=peak(run,selected);
      show($(j?"pk-low":"pk-high"),(j?"Low":"Raised")+" peak "+fixed(at(run,n).gap[selected])+" mm");
    });
    line(g,xp,2,xp,bottom+1,"#ebf4fa",1.4);
    dots.forEach((v,i)=>{
      g.beginPath();g.arc(xp,v,i?3.4:5.5,0,Math.PI*2);
      g.fillStyle=colors[i];g.fill();g.lineWidth=1.5;g.strokeStyle="#101a22";g.stroke();
    });
    show($("metric"),names[selected]);
    const t=pos===0?"Brake request":fixed(Math.abs(pos)/50,2)+(pos>0?" s after brake":" s before brake");
    show($("offset"),t);$("seek").setAttribute("aria-valuetext",t);
  }
  function draw(){
    if(!active)return;
    const frames=pair.map(t=>at(t));
    cards.forEach((ui,j)=>{
      const f=frames[j],run=pair[j];
      show(ui.time,f.t.toFixed(2)+" s");
      show(ui.mast,fixed(f.mast_m)+" m");
      show(ui.speed,fixed(f.speed_mps,2)+" m/s");
      show(ui.mode,(set===2?"QNX":"Host")+" #"+f.seq);
      show(ui.phase,f.phase.replace("HOST_","").replaceAll("_"," "));
      show(ui.label,names[selected]+" gap");
      show(ui.gap,fixed(f.gap[selected])+" mm");
      ui.row.forEach((button,k)=>{
        const v=f.forces[k],gap=fixed(f.gap[k]),n=v===null?"—":v.toFixed(1);
        show(button.children[1],gap);show(button.children[2],n);
        press(button,k===selected);
        button.setAttribute("aria-label",names[k]+" · "+gap+" mm · "+(v===null?"No force sample":n+" N"));
      });
      tireProfile(ui.profile,f.gap[selected],run.meta.radii[wheels[selected]],colors[j]);
    });
    $("seek").value=pos;
    $("minus").disabled=pos<=-200;$("plus").disabled=pos>=75;
    chart();
    if(stage)stage.draw(pair,frames,selected);
  }
  function pause(keep=false){
    resume=keep&&running;
    if(running)cancelAnimationFrame(animation);
    running=false;
    show($("play"),resume?"Resume":"Play stop");show($("turn"),"Full turn");
  }
  function jump(k){
    if(!active||!Number.isInteger(k))return;
    pause();
    pos=Math.max(-200,Math.min(75,k));
    draw();
  }
  function play(whole=false){
    if(!active)return;
    if(running&&!whole){pause(true);return}
    if(whole){
      pause();pos=-200;$("rate").value="1";
    }else if(!resume)pos=-18;
    tick=pos;last=performance.now();running=true;
    show($("play"),"Pause");
    function advance(now){
      if(!running)return;
      tick+=Math.max(0,now-last)*Number($("rate").value)/20;last=now;
      const next=Math.min(end,Math.floor(tick+1e-6));
      if(pos!==next){pos=next;draw()}
      if(next===end)pause();else animation=requestAnimationFrame(advance);
    }
    draw();
    animation=requestAnimationFrame(advance);
  }
  function evidence(){
    open("evidence","What did the wheels do?");
    add("p","The two runs share a 12 kg carton on a 4 kg pallet and a level floor. We align each vehicle to its own brake request. The 3D view uses all thirteen body transforms sampled every 20 ms.");
    add("p","Select any tire. Its cross-section uses the spherical collision radius at the wheel center. The horizontal and vertical scales match. A visual tire or a shadow is not a contact sensor.");
    add("p","Load is the vertical floor reaction for that tire, in newtons. A dash means no retained reading at that exact time. The recorder kept the first nonempty packet for each set of contact pairs per 10 ms. No values are carried forward or filled with zero.");
    add("p","The registered sustained-lift test needs a gap above 2 mm for at least 100 ms. A tip requires the base up vector to become horizontal or turn downward. These observations apply only to the recorded turns. The rack handoff and the 30 straight picks are separate experiments.");
    pair.forEach((run,j)=>{
      const m=run.meta,f=at(run),q=book.runs[m.key],who=j?"Low start":"Raised start";
      add("h3",who+" · "+f.t.toFixed(2)+" s · #"+f.seq);
      add("p","Peak absolute roll during the plotted window was "+fixed(q.max_abs_roll_deg,4)+"°. "+
        q.above_2mm.length+" rear-left samples exceeded 2 mm. "+
        (m.verdict.stopped?"Stopped. ":"Did not stop. ")+(m.verdict.overturned?"Overturned. ":"Stayed upright. ")+
        (m.verdict.sustained_wheel_lift?"Sustained lift.":"No sustained lift."));
      add("pre",[
        "Measured roll  "+fixed(f.roll_rad*180/Math.PI,5)+"°",
        "Pitch          "+fixed(f.pitch_rad*180/Math.PI,5)+"°",
        "Requested      "+fixed(f.requested_speed_mps)+" m/s",
        (m.mode==="QNX"?"QNX target     ":"Host target    ")+fixed(f.approved_speed_mps)+" m/s",
        "Measured       "+fixed(f.speed_mps)+" m/s",
        "Drive effort   "+fixed(f.drive_force_n,2)+" N",
        "Mast effort    "+fixed(f.mast_force_n,2)+" N",
        ...names.map((label,k)=>label.padEnd(15)+fixed(f.gap[k]).padStart(6)+" mm    "+
          (f.forces[k]===null?"—":fixed(f.forces[k])+" N"))
      ].join("\n"));
      if(f.wire)add("code","Recorded request\n"+f.wire[0]+"\n\nQNX reply\n"+f.wire[1]);
      const data=document.createElement("details");
      add("summary","Source · "+m.run,data);
      add("code",["Archive  "+m.key,"Step     "+m.step*1000+" ms",
        ...(m.guest?["QNX ELF  "+m.guest.guest_elf_sha256]:[]),
        ...Object.entries(m.sources).flatMap(([k,v])=>[k,v])].join("\n"),data);
      $("body").append(data);
    });
    add("p","On this machine, inspect the straight rack pickups separately.");
    const links=add("div","");links.className="links";
    add("a","Open 30 recorded pickups →",links).href="LoadWise-Wheel-Loads.html";
  }
  function add(tag,value,parent=$("body")){
    const el=document.createElement(tag);el.textContent=value;parent.append(el);return el;
  }
  function open(view,title){
    if(running)pause(true);
    const d=$("detail");d.dataset.view=view;
    $("body").replaceChildren();show($("heading"),title);
    d.showModal();d.scrollTop=0;
  }
  function inspectHold(){
    if(!active||set!==2)return;
    open("qnx","Before the turn");
    const {meta,frames}=pair[0];
    const span=meta.first-meta.request;
    add("p","The raised-start run received "+span+" replies requesting travel height. The QNX target stayed at zero during lowering. The first turn approval came "+fixed(span/50,2)+" s after the first request.");
    const heading=add("h3","");
    const slider=add("input","");slider.type="range";slider.min=0;slider.max=span;slider.value=0;
    slider.setAttribute("aria-label","Select a recorded QNX reply");
    const line=add("div","");line.className="line";
    const detail=add("pre",""),wire=add("code","");
    const refresh=()=>{
      const f=frames[+slider.value];
      show(heading,"#"+f.seq+"   ·   "+f.phase.replaceAll("_"," ")+"   ·   "+f.t.toFixed(2)+" s");
      show(detail,["Request      "+fixed(f.requested_speed_mps)+" m/s","QNX target   "+fixed(f.approved_speed_mps)+" m/s",
        "Measured     "+fixed(f.speed_mps)+" m/s","Fork stroke  "+fixed(f.mast_m,5)+" m"].join("\n"));
      show(wire,"Request\n"+f.wire[0]+"\n\nQNX reply\n"+f.wire[1]);
      slider.setAttribute("aria-valuetext",heading.textContent);
    };
    for(const [k,label] of [[0,"Request"],[Math.floor(span/2),"Lowering"],[span-1,"Last hold"],[span,"First grant"]]){
      add("button",label,line).onclick=()=>{slider.value=k;refresh()};
    }
    slider.oninput=refresh;refresh();
    add("p","The host applied finite effort in Gazebo. A speed target can change before the measured speed responds. These commands came from a recorded QNX 8.0 virtual machine run.");
  }
  $("close").onclick=()=>$("detail").close();
  $("detail").addEventListener("close",()=>{
    const v=$("body").querySelector("video");
    if(v){v.pause();v.removeAttribute("src");v.load()}
    $("body").replaceChildren();
  });
  $("watch").onclick=()=>{
    open("film","Could it tip?");
    $("body").append($("movie").content.cloneNode(true));
    const v=$("body").querySelector("video");
    v.onplay=()=>{if(!panel())v.pause()};
    if(!matchMedia("(prefers-reduced-motion: reduce)").matches)v.play().catch(()=>{});
  };
  $("info").onclick=()=>{if(active)evidence()};
  $("hold").onclick=inspectHold;
  $("seek").oninput=e=>jump(Number(e.target.value));
  $("brake").onclick=()=>jump(0);
  $("minus").onclick=()=>jump(pos-1);
  $("plus").onclick=()=>jump(pos+1);
  $("peak").onclick=()=>{if(active)jump(peak(pair[0],selected))};
  $("play").onclick=()=>play();
  $("turn").onclick=()=>play(true);
  $("allTires").onclick=()=>{
    const on=$("comparison").classList.toggle("expanded");
    $("allTires").setAttribute("aria-expanded",String(on));
    queue();
  };
  $("tires").onclick=()=>{
    const on=$("tires").getAttribute("aria-pressed")!=="true";
    press($("tires"),on);stage?.setZoom(on);draw();
  };
  $("simple").onclick=()=>{
    const on=$("simple").getAttribute("aria-pressed")!=="true";
    press($("simple"),on);stage?.setSource(on);draw();
  };
  $("reset").onclick=()=>{
    for(const id of ["simple","tires"])press($(id),false);
    stage?.reset();draw();
  };
  document.querySelectorAll("[data-set]").forEach(el=>el.onclick=()=>{
    if(active)choose(+el.dataset.set);
  });
  document.addEventListener("keydown",e=>{
    if(panel()||!active||e.altKey||e.metaKey||e.ctrlKey||e.target.closest("input,select,button,a,textarea"))return;
    if(e.code==="Space"&&!e.repeat){e.preventDefault();play()}
    if(e.key==="ArrowRight"||e.key==="ArrowLeft"){
      e.preventDefault();jump(pos+(e.key==="ArrowRight"?1:-1));
    }
  });
  document.addEventListener("visibilitychange",()=>{if(document.hidden&&running)pause(true)});
  window.addEventListener("resize",queue);
  new ResizeObserver(queue).observe($("comparison"));
  window.LoadWiseRackTruck=async code=>{
    try{
      if(!crypto?.subtle||!window.DecompressionStream)throw Error("Use a current desktop browser.");
      const skin=await raw(code,book.truck);
      function fallback(){
        stage=null;$("noweb").hidden=false;
        for(const id of ["simple","tires","reset"])$(id).disabled=true;
      }
      try {
        stage=makeBrakeStage({canvas:$("world"),screens:cards.map(c=>c.scene),T:THREE,skin,bytes,onReady:queue});
      }catch {fallback()}
      $("world").addEventListener("webglcontextlost",e=>{e.preventDefault();fallback()});
      await choose(0);
    }catch(e){problem(e)}
  };
})();
