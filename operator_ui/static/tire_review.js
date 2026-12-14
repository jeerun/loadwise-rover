"use strict";
(()=>{
const $=key=>document.getElementById(key);
const data=JSON.parse($("context").textContent);
const photos=JSON.parse($("pictures").textContent);
$("pictures").remove();
const frames=data.rows[0].length;
const full=photos.length===4&&photos.every(group=>group.length===frames);
const hi="#ffb672",lo="#87e9d2",sub="#a9bfcb";
const svg="http://www.w3.org/2000/svg";
const clock=i=>data.rows[0][i].time_s;
const brakeIndex=data.rows[0].findIndex(r=>r.time_s===data.sources[0].stop_s);
const largest=data.rows[0].reduce((n,r,i,list)=>r.gap_mm>list[n].gap_mm?i:n,0);
const rightPeak=data.rows[0].reduce((n,r,i,list)=>r.tires[3].gap_mm>list[n].tires[3].gap_mm?i:n,0);
const cache=new Map();
const metric=$("metric"),graph=$("curve"),time=$("timeline");
let playing=false,token=0,timer=0,position=-1,requested=largest,zoom=false,guide=true,firstPlay=true;
const fields=[
  ["Pallet on forks",s=>mm(s.pallet_mm)],["Box on pallet",s=>mm(s.box_mm)],
  ["To tine tip",s=>mm(s.tip_mm)],["Contact age",s=>Object.values(s.recent_ms).includes(null)?"—":Math.max(...Object.values(s.recent_ms)).toFixed(1)+" ms"],
  ["Left rear force",s=>s.force==null?"—":s.force.toFixed(1)+" N"],
  ["Tread vertex",s=>mm(s.mesh_mm)]
];
const axes={
  gap_mm:[-.25,2.5,"Left rear only. The dotted line marks 2 mm. Each dot is one trial at the cursor."],
  pallet_mm:[0,5,"Pallet position relative to the forks. The low run had more pallet movement."],
  box_mm:[0,.125,"Carton position relative to its pallet. This uses a smaller scale than the pallet trace."],
  roll_deg:[-.25,.25,"Signed roll of the truck body. The greatest tilt and the largest wheel gap occurred at different times."],
  tip_mm:[68,73,"Distance to the projected tine ends. Positive means the combined load center is behind the tips."]
};
function fmt(v,unit,places=3){
  const near=Math.pow(10,-places);
  if(v!==0&&Math.abs(v)<near)return (v<0?">−":"<")+near.toFixed(places)+unit;
  return v.toFixed(places).replace("-","−")+unit;
}
const mm=n=>fmt(n," mm");
const val=(v,k)=>k==="roll_deg"?fmt(v,"°"):mm(v);
function child(parent,tag,label,cls){
  const e=document.createElement(tag);
  if(label!=null)e.textContent=label;
  if(cls)e.className=cls;
  parent.append(e);
  return e;
}
const panels=["Raised","Low"].map((name,j)=>{
  const card=$("trial").content.firstElementChild.cloneNode(true);
  card.className=j?"low":"high";
  const el=s=>card.querySelector(s);
  el("h2").textContent=name;
  el(".rig").setAttribute("aria-label",name+" load on the recorded turn");
  el(".wheel").setAttribute("aria-label",name+" load, left rear tire above the level pad");
  $("pair").append(card);
  // Keep the same WebP colour conversion on repeated draws and pixel reads.
  const context={alpha:false,willReadFrequently:false};
  return {card,el,wide:el(".rig").getContext("2d",context),
          tight:el(".wheel").getContext("2d",context)};
});
const numbers=fields.map(([title])=>{
  const tr=child($("readings").tBodies[0],"tr");
  child(tr,"th",title).scope="row";
  return [child(tr,"td"),child(tr,"td")];
});
function axleCard(name,j){
  const card=$("print").content.firstElementChild.cloneNode(true);
  card.classList.add(j?"low":"high");
  const q=s=>card.querySelector(s);
  q("h3").textContent=name;
  const probes=["Front left","Front right","Rear left","Rear right"].map((label,i)=>{
    const cell=child(q(".layout"),"div",null,"gaugeRead");
    child(cell,"div",label);
    const gap=child(cell,"b"),load=child(cell,"span");
    function line(r,fill){
      const dot=document.createElementNS(svg,"circle");
      // Wheelbase 0.68 m, track 0.44 m, scaled to 150 drawing units per metre.
      const props={cx:i%2?91:25,cy:i<2?34:136,r,fill};
      for(const [attr,v] of Object.entries(props))dot.setAttribute(attr,v);
      q(".axleMarks").append(dot);
      return dot;
    }
    const ring=line(21,"#0b1720"),dot=line(0,"currentColor");
    ring.setAttribute("stroke-width",1.5);
    return tire=>{
      const f=tire.force_n;
      gap.textContent=mm(tire.gap_mm);
      load.textContent=f==null?"—":f.toFixed(1)+" N";
      load.classList.toggle("empty",f==null);
      dot.setAttribute("r",f==null?0:Math.sqrt(f)/2);
      ring.setAttribute("stroke",f==null?"#849dab":"currentColor");
      ring.setAttribute("stroke-dasharray",f==null?"4 4":"none");
    };
  });
  $("feet").append(card);
  return row=>{
    q(".stamp").textContent=row.time_s.toFixed(2)+" s";
    probes.forEach((paint,i)=>paint(row.tires[i]));
  };
}
const footprints=["Raised","Low"].map(axleCard);
function register(){
  const head=child($("trials"),"div",null,"run-grid");
  for(const t of ["Start · step","Gap, mm","Roll, °","Pallet, mm","Box, mm"])child(head,"span",t);
  for(const run of data.trials){
    const panel=child($("trials"),"details");
    const row=child(panel,"summary",null,"run-grid");
    const high=run.case.includes("high"),qnx=run.case.startsWith("native");
    const title=(qnx?"QNX":run.repeat?"Repeat":"Host")+" · "+(high?"raised":"low")+" · "+run.step_s*1000+" ms";
      const option=child($("afterRun"),"option",title);
      option.value=run.run;
      option.selected=run.run===data.sources[0].run;
    child(row,"span",title);
    const times=[];
    for(const [k,short] of [["gap_mm","Gap"],["roll_deg","Roll"],["pallet_mm","Pallet"],["box_mm","Box"]]){
      const r=run.extremes[k];
      child(row,"span",Math.abs(r[k]).toFixed(3),"extreme");
      times.push(short+" at "+r.time_s.toFixed(2)+" s");
    }
    child(panel,"span",run.run,"run-id");
    child(panel,"p",times.join("  ·  "));
    const tip=run.extremes.tip_mm;
    child(panel,"p","Closest to the tip line was "+mm(tip.tip_mm)+" behind at "+tip.time_s.toFixed(2)+" s.");
  }
}
function paintReturn(){
  const run=data.trials.find(t=>t.run===$("afterRun").value);
  const {strip,rest,brake,peak,coverage}=run.after;
  const seconds=i=>(i/50).toFixed(2)+" s";
  const stays=coverage.all_through_end;
  const top=mm(strip[peak-brake][0])+" at "+seconds(peak);
  $("afterID").textContent=run.run;
  $("afterPeak").textContent=top;
  $("afterComplete").textContent=rest.complete+" / 51";
  $("afterSpeed").textContent=(rest.peak_speed_mps*1000).toFixed(4)+" mm/s";
  $("afterCount").textContent="All four readings appear together at every sample from "+seconds(stays)+
    " to 33.00 s. The brake request came at "+seconds(brake)+".";
  document.querySelectorAll(".endCheck td").forEach((cell,i)=>cell.textContent=rest.final_n[i].toFixed(1)+" N");
  const plot=$("returnTrace"),width=plot.clientWidth;
  if(width<150)return;
  plot.replaceChildren();
  const left=44,right=width-7,w=(right-left)/strip.length;
  const X=i=>left+i*w,Y=gap=>106-gap*37;
  const add=(tag,attrs,txt)=>{
    const element=document.createElementNS(svg,tag);
    for(const [k,v] of Object.entries(attrs))element.setAttribute(k,v);
    if(txt!=null)element.textContent=txt;
    plot.append(element);
  };
  const label=(x,y,s,anchor="end")=>add("text",{x,y,fill:sub,"font-size":12,"text-anchor":anchor},s);
  const path=(d,stroke,size,dash="none")=>add("path",{d,stroke,fill:"none","stroke-width":size,"stroke-dasharray":dash});
  plot.setAttribute("viewBox","0 0 "+width+" 243");
  plot.setAttribute("aria-label","Six seconds from braking. Peak gap "+top+". "+$("afterCount").textContent);
  for(const tick of [0,1,2]){
    const y=Y(tick);
    path("M"+left+" "+y+"H"+right,tick===2?sub:"#435361",1,tick===2?"4 5":"none");
    label(left-7,y+4,tick+(tick===2?" mm":""));
  }
  const offset=peak-brake;
  path(strip.map(([v],i)=>(i?"L":"M")+X(i+.5)+" "+Y(v)).join(""),hi,2);
  add("circle",{cx:X(offset+.5),cy:Y(strip[offset][0]),r:3.6,fill:hi});
  for(const [idx,corner] of ["FL","FR","RL","RR"].entries()){
    const y=124+idx*20;
    label(left-7,y+12,corner);
    add("rect",{x:left,y,width:right-left,height:14,fill:"#223744"});
    // Consecutive measurements share an edge. Do not bridge a missing packet.
    for(let start=0;start<strip.length;){
      if(!(strip[start][1]&(1<<idx))){start++;continue}
      let i=start+1;
      while(i<strip.length&&(strip[i][1]&(1<<idx)))i++;
      add("rect",{x:X(start),y,width:w*(i-start),height:14,fill:lo,"data-range":[idx,start,i-1].join("/")});
      start=i;
    }
  }
  for(let s=0;s<=6;s+=width<400?2:1){
    const x=X(50*s+.5);
    path("M"+x+" 204v5",sub,1);
    label(x,227,s?"+"+s+" s":"Brake",s===6?"end":s?"middle":"start");
  }
}
function paintGraph(){
  if(position<0)return;
  const metricKey=metric.value;
  const [min,max,hint]=axes[metricKey];
  const w=graph.clientWidth,h=graph.clientHeight;
  if(w<150||h<80)return;
  const start=metricKey==="box_mm"?49:42,end=w-8,top=13,bottom=h-29;
  time.style.left=(start-1)+"px";time.style.width=(end-start+2)+"px";
  const x=j=>start+(end-start)*j/(frames-1);
  const y=q=>bottom-(bottom-top)*(q-min)/(max-min);
  graph.setAttribute("viewBox","0 0 "+w+" "+h);
  graph.replaceChildren();
  function add(name,attrs,txt){
    const e=document.createElementNS(svg,name);
    for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);
    if(txt!=null)e.textContent=txt;
    graph.append(e);
  }
  function text(tx,ty,t,anchor="end",color=sub){
    add("text",{x:tx,y:ty,"text-anchor":anchor,"font-size":"12.5px",fill:color,"font-family":"Consolas,monospace"},t);
  }
  function line(a,b,c,d,color,dash="none"){
    add("line",{x1:a,y1:b,x2:c,y2:d,stroke:color,"stroke-dasharray":dash});
  }
  for(const v of [min,(min+max)/2,max])line(start,y(v),end,y(v),"#354c5c");
  const labelMin=metricKey==="gap_mm"?0:min;
  text(start-8,y(labelMin)+4,labelMin);
  text(start-8,y(max)+4,max);
  if(min<0)line(start,y(0),end,y(0),"#67818c");
  if(metricKey==="gap_mm"){
    line(start,y(2),end,y(2),"#b4c7d0","4 5");
    text(start-8,y(2)+4,2);
  }
  for(const i of (w<445?[0,22,45]:[0,8,18,28,38,45])){
    if(i!==brakeIndex)line(x(i),top,x(i),bottom,"#2b424f");
    text(x(i),h-5,clock(i).toFixed(2)+" s",!i?"start":i===45?"end":"middle");
  }
  line(x(brakeIndex),top,x(brakeIndex),bottom,sub,"5 4");
  text(x(brakeIndex)+4,top+12,"Brake","start");
  line(x(position),top-6,x(position),bottom+3,"white");
  for(const [j,color] of [hi,lo].entries()){
    const samples=data.rows[j];
    const points=samples.map((r,i)=>x(i)+","+y(r[metricKey])).join(" ");
    add("polyline",{points,fill:"none",stroke:color,"stroke-width":2.5,"stroke-linejoin":"round","stroke-dasharray":j?"7 4":"none"});
    add("circle",{cx:x(position),cy:y(samples[position][metricKey]),r:5,fill:color,stroke:"#071019","stroke-width":1.5});
    $(j?"low":"high").textContent=val(samples[position][metricKey],metricKey);
  }
  $("hint").textContent=hint;
}
function load(i){
  if(!full)return Promise.resolve([]);
  if(!cache.has(i)){
    const task=Promise.all(photos.map(async strip=>{
      const im=new Image();
      im.src="data:image/webp;base64,"+strip[i];
      await im.decode();
      return im;
    }));
    cache.set(i,task);
    while(cache.size>4)cache.delete(cache.keys().next().value);
  }
  return cache.get(i);
}
function show(i,images){
  position=requested=i;
  $("zoom").setAttribute("aria-pressed",zoom);
  $("pair").classList.toggle("zoom",zoom);
  for(const [j,view] of panels.entries()){
    const s=data.rows[j][i];
    const {wide,tight,el}=view;
    const region=zoom?[384,456,768,480]:[0,0,1536,960];
    if(full){
      wide.drawImage(images[j],0,0);
      tight.drawImage(images[j+2],...region,0,0,1536,960);
    }
    el(".glass").setAttribute("viewBox",region.join(" "));
    el(".arc").setAttribute("cy",864-12*(80+s.gap_mm));
    el(".stroke").textContent=s.stroke.toFixed(3)+" m";
    el(".gap").textContent=mm(s.gap_mm);
    el(".roll").textContent=fmt(s.roll_deg,"°");
    el(".speed").textContent=s.speed.toFixed(2)+" m/s";
    fields.forEach(([,read],k)=>numbers[k][j].textContent=read(s));
    footprints[j](s);
    view.card.dataset.seq=s.seq;
    view.card.dataset.run=data.sources[j].run;
  }
  time.value=i;
  const now=clock(i);
  const offset=Math.round((now-clock(brakeIndex))*1000);
  $("clock").textContent=now.toFixed(2)+" s";
  for(const [id,s] of [["atBrake",brakeIndex],["rightPeak",rightPeak],["leftPeak",largest]]){
    $(id).setAttribute("aria-pressed",i===s);
  }
  $("offset").textContent=!offset?"Brake":offset<0?(0-offset)+" ms before":"+"+offset+" ms";
  $("sample").textContent="Sample "+data.rows[0][i].seq+"    /    "+$("clock").textContent;
  time.setAttribute("aria-valuetext",now.toFixed(2)+" seconds");
  $("prev").disabled=!i;$("next").disabled=i===frames-1;
  paintGraph();
}
function pause(){
  // Discard a frame still decoding when the viewer presses Pause. Keep all
  // four pictures, both probes and the ruler on the last committed sample.
  if(playing&&position>=0){
    ++token;
    requested=position;
    zoom=$("pair").classList.contains("zoom");
    time.value=position;
  }
  playing=false;
  clearTimeout(timer);
  $("play").textContent="Play 0.1×";
}
async function seek(i){
  const seq=++token;
  requested=Math.min(frames-1,Math.max(0,i));
  const began=performance.now();
  try{
    const images=await load(requested);
    if(token!==seq)return;
    show(requested,images);
    if(playing){
      if(position===frames-1)return pause();
      load(position+1).catch(()=>{});
      timer=setTimeout(()=>{if(playing&&token===seq)seek(position+1)},Math.max(0,200-(performance.now()-began)));
    }
  }catch(err){
    if(token!==seq)return;
    pause();
    $("problem").textContent="Could not decode both views. Reopen the complete file in a browser with WebP support.";
    $("problem").hidden=false;
    console.error(err);
  }
}
function jump(i){firstPlay=false;pause();seek(i)}
$("prev").onclick=()=>jump(requested-1);
$("next").onclick=()=>jump(requested+1);
$("brake").onclick=$("atBrake").onclick=()=>jump(brakeIndex);
$("rightPeak").onclick=()=>jump(rightPeak);
$("peak").onclick=$("leftPeak").onclick=()=>jump(largest);
$("play").onclick=()=>{
  if(playing)return pause();
  playing=true;
  $("play").textContent="Pause";
  seek(firstPlay||position===frames-1||position<0?0:position);
  firstPlay=false;
};
$("zoom").onclick=()=>{
  zoom=!zoom;
  clearTimeout(timer);
  seek(requested);
};
$("outline").onclick=()=>{
  guide=!guide;
  $("outline").setAttribute("aria-pressed",guide);
  $("pair").classList.toggle("plain",!guide);
};
time.oninput=()=>jump(+time.value);
time.onpointerdown=pause;
metric.onchange=paintGraph;
document.addEventListener("visibilitychange",()=>{if(document.hidden)pause()});
new ResizeObserver(paintGraph).observe(graph);
if(!full){
  $("source").textContent="Layout only · No camera data";
  $("problem").hidden=false;
  $("problem").textContent="The optical files are missing.";
}
register();
$("seeReturn").onclick=pause;
$("afterRun").onchange=paintReturn;
new ResizeObserver(paintReturn).observe($("returnTrace"));
paintReturn();
seek(largest);
})();
