"use strict";
const $=id=>document.getElementById(id);
const data=JSON.parse($("data").textContent);
const {ticket,events,positions,gate,balance}=data;
const last=positions.length-1, video=$("film"), fps=30;
const t=i=>events[i][0], time=i=>events[i][1].toFixed(2)+" s";
const mint="#86ecd7",orange="#ffb36a";
const fields=positions.map(([clock,key,x,y,yaw,mast,u,v,turn,station,speed,a,b,z])=>
  ({clock,phase:data.phases[key],x,y,yaw,mast,u,v,turn,station,speed,a,b,z}));
const chapters=[[0,"Line up"],[1,"Pickup"],[2,"Travel low"],[3,"On PT1"],[4,"Forks clear"],[5,"Hold"],[8,"Set down"],[9,"Delivered"]];
const phase={
  align:"Line up with bay five",reach:"Raise the empty forks",insert:"Enter the pallet",
  lift:"Lift from tier three",extract:"Withdraw in a straight line",lower:"Lower the carton",
  cross:"Cross the aisle",turn:"Turn at travel height",approach:"Approach the carrier",
  seat:"Lower onto PT1",release:"Release the small pallet",withdraw:"Withdraw the forks",
  retire:"Return to the aisle",check:"Awaiting release",transit:"Carry to West",dock:"Line up with the pad",
  setdown:"Lower the stack",backout:"Back away from the stack",delivered:"Delivery complete"
};
let frame=0, policy="ready", full=false, captions=false, released=false, clockTicket=null, retry=false;
let plan="",chart="", active=-1, loading=true, currentQuality=0, lastDraw=-1;
$("bar").max=last;
$("item").textContent=ticket.contents;
$("stock").textContent=ticket.unit_id+"   /   "+ticket.net_kg+" kg carton";
const xy=(x,y)=>[x,-y];
function road(rows,x,y){return rows.map(r=>xy(r[x],r[y]).join(",")).join(" ")}
const travel=road(fields.slice(0,gate+1),"x","y");
const deliveryPath=road(fields.slice(gate),"u","v");
const mapLabels=[
  ["near","Shipping F",[43.4,-8.95,11.75,9.2]],
  ["wide","South floor",[22.68,-15.08,36.6,17.9]],
  ["west","West receiving",[23.85,-14.3,9.65,6.27]]
];
function updatePlan(i,row){
  const [id,location,box]=mapLabels[full||i>gate&&i<1690?1:i>=1690?2:0];
  const [x,y,w,h]=box;
  if(plan!==id){
    plan=id;
    $("zone").textContent=location;
    const map=$("map");
    // Uniform XY metres. Keep heading and scale separate from the glyph sizes.
    const [bw,bh]=[Math.max(w,2*h),Math.max(h,w/2)];
    map.setAttribute("viewBox",[x+(w-bw)/2,y+(h-bh)/2,bw,bh].join(" "));
    const size=bw/360;
    const rect=(x,y,w,h,fill,line="none",stroke=0)=>
        `<rect x="${x}" y="${-y-h}" width="${w}" height="${h}" fill="${fill}" stroke="${line}" stroke-width="${stroke}"/>`;
    const label=(x,y,text)=>`<text x="${x}" y="${-y}" font-size="${size*11.8}" font-family="Consolas,monospace" text-anchor="middle" fill="#cbd8db">${text}</text>`;
    const banks=data.banks.map(b=>{
      const [u,v,y,z]=b.bounds_xy_m;
      return rect(u,y,v-u,z-y,"#192a34","#405763",size*1.4);
    }).join("");
    const fixtures=data.fixtures.map(r=>{
      const [x0,y0]=r.center_xy_m,[dx,dy]=r.size_m;
      const rack=r.kind==="rack";
      return rect(x0-dx/2,y0-dy/2,dx,dy,rack?"#454b44":"#2b3c44","#677782",size)
        +(rack?Array.from({length:4},(_,j)=>rect(x0-dx/2+(j+1)*dx/5,y0-dy/2,size,dy,"#7e877d")).join(""):"");
    }).join("");
    const [[door,dock],gap]=[data.portal.xy_m,data.portal.width_m];
    const sign=id==="near"?label(46.05,7.37,"N1")+label(50.97,7.37,"N2")+label(48.26,1.89,"Transfer"):
      id==="wide"?label(27.6,13.6,"WEST")+label(49.45,4.37,"F")+label(34,5.0,"OUTBOUND E"):
      label(27.6,13.35,"RECEIVING PAD");
    const path=(points,c)=>`<polyline fill="none" points="${points}" stroke="${c}" stroke-width="${size*1.9}" opacity=".74" stroke-linecap="round" stroke-linejoin="round" />`;
    const glyph=(name,c)=>`<g id="${name}"><g transform="scale(${size})"><path d="M11 0-8-7-6 0-8 7Z" fill="${c}" stroke="#091217" stroke-width="2"/></g></g>`;
    map.innerHTML=`<defs><pattern id="grid" width="1" height="1" patternUnits="userSpaceOnUse"><path d="M1 0H0V1" stroke="#364952" fill="none" stroke-width="${.65*size}"/></pattern></defs>`+
      banks+rect(19,-2,42,20,"url(#grid)")+rect(door-.2,dock-gap/2,.4,gap,"#0c161d")+fixtures+
      rect(26.93,11.89,1.34,.9,"#1b4540",mint,size)+sign+
      path(travel,orange)+path(deliveryPath,mint)+glyph("small",orange)+glyph("large",mint)+
      `<circle id="parcel" r="${size*4.4}" stroke="#11171c" stroke-width="${size*1.6}" fill="white"/>`;
  }
  const point=(x,y,a)=>"translate("+x+" "+(-y)+")rotate("+(-a*180/Math.PI)+")";
  $("small").setAttribute("transform",point(row.x,row.y,row.yaw));
  $("large").setAttribute("transform",point(row.u,row.v,row.turn));
  $("parcel").setAttribute("transform",point(row.a,row.b,0));
}
function trace(i,r){
  const second=i>gate, key=second?"speed":"mast";
  const lo=second?gate:0,hi=second?last:gate;
  const min=second?Math.min(...speeds):0, max=second?Math.max(...speeds):maxHeight;
  const x=n=>1+337*(n-lo)/(hi-lo), y=v=>68-64*(v-min)/(max-min);
  const col=second?mint:orange;
  if(key!==chart){
    chart=key;
    $("metric").textContent=second?"PT1 · signed speed":"F-RT · fork stroke";
    $("from").textContent=fields[lo].clock.toFixed(2)+" s";
    $("to").textContent=fields[hi].clock.toFixed(2)+" s";
    let points="";
    for(let k=lo;k<=hi;k++)points+=(k===lo?"M":"L")+x(k).toFixed(2)+" "+y(fields[k][key]).toFixed(2);
    const fill=points+"L338 "+y(0)+"H1Z";
    $("graph").innerHTML=`
    <defs><linearGradient id="wash" x1="0" y1="0" x2="0" y2="1"><stop stop-color="${col}" stop-opacity=".33"/><stop offset="1" stop-color="${col}" stop-opacity=".04"/></linearGradient><clipPath id="elapsed"><rect id="progress" width="0" y="-3" height="80"/></clipPath></defs>
    <path d="M1 4H338M1 36H338M1 68H338" fill="none" stroke="#30444e" stroke-dasharray="2 3"/>
    <path d="M1 ${y(0)}H338" stroke="#668191"/>
    <path d="${points}" fill="none" stroke="#77868c" stroke-width="1.4" opacity=".82"/>
    <g clip-path="url(#elapsed)"><path d="${fill}" fill="url(#wash)"/><path d="${points}" fill="none" stroke="${col}" stroke-width="2"/></g>
    <path id="hair" d="M0 1V72" stroke="#f1efe7"/><circle r="3.4" id="spot" stroke-width="1.5" stroke="#10202a" fill="#fbf9f2"/>`;
  }
  const percent=x(i);
  $("progress").setAttribute("width",percent);
  $("hair").setAttribute("transform","translate("+percent+" 0)");
  $("spot").setAttribute("cx",percent);
  $("spot").setAttribute("cy",y(r[key]));
  $("value").textContent=r[key].toFixed(second?2:3)+(second?" m/s":" m");
}
const speeds=fields.slice(gate).map(r=>r.speed),maxHeight=Math.max(...fields.map(r=>r.mast));
function explain(i,r){
  if(r.phase==="reach"||r.phase==="insert")return ["On the shelf",ticket.rack_kg,
    "The tall rails stay in place. The empty forks rise to the pallet. The model includes "+balance.rear+" kg of ballast at the rear."];
  if(i<t(1))return ["On the shelf",ticket.rack_kg,
    "F-RT can reach the shelf at "+ticket.height_m.toFixed(3)+" m. PT1 waits with the larger pallet for the trip to West."];
  if(r.phase==="lower")return ["On F-RT",ticket.rack_kg,
    "The truck stops to lower the load. The estimated center of mass drops from "+balance.pick.toFixed(3)+" m to "+balance.low.toFixed(3)+" m."];
  if(i<t(2))return ["On F-RT",ticket.rack_kg,
    "At full reach the estimated center of mass is "+balance.pick.toFixed(3)+" m high. F-RT backs straight out at up to "+balance.speed.toFixed(3)+" m/s."];
  if(i<t(3))return ["On F-RT",ticket.rack_kg,
    "F-RT turns only after lowering the forks to "+ticket.travel_mast_m.toFixed(3)+" m of stroke. PT1 holds still to receive the pallet."];
  if(i<t(4))return ["On PT1",ticket.transport_kg,
    "The small pallet now rests on PT1’s "+ticket.base_kg+" kg base. The forks still need "+(events[4][1]-events[3][1]).toFixed(2)+" s from touchdown to clear the load."];
  if(i<=gate)return ["On PT1",ticket.transport_kg,"The forks cleared at "+time(4)+". PT1 needs a release after F-RT has moved away."];
  if(i<t(7))return ["On PT1",ticket.transport_kg,(ticket.route_m-r.station).toFixed(2)+" m left to the West approach. "+
     (i<1690?"The reach truck stays in Shipping F.":"The speed drops below zero when the carrier backs up.")];
  if(i<t(8))return ["On PT1",ticket.transport_kg,"The carrier approaches the pad and lowers both pallets together."];
  return ["At West",ticket.transport_kg,"The stack reached the pad at "+time(8)+". "+(i===last?"PT1 is clear. The order is complete.":"Wait for PT1 to back away.")];
}
function draw(n,force=false){
  frame=Math.min(last,Math.max(0,released?n:Math.min(n,gate)));
  if(!force&&lastDraw===frame)return;
  lastDraw=frame;
  const row=fields[frame],phaseName=phase[row.phase];
  $("clock").textContent=row.clock.toFixed(2)+" s";
  $("bar").value=frame;
  $("bar").setAttribute("aria-valuetext",phaseName+" at "+row.clock.toFixed(2)+" seconds");
  $("current").textContent=phaseName;
  const section=chapters.findLastIndex(([k])=>frame>=t(k));
  if(active!==section){
    active=section;
    Array.from($("chapters").children).forEach((el,j)=>{
      if(j===active)el.setAttribute("aria-current","step");else el.removeAttribute("aria-current");
    });
    const strip=$("chapters"),hot=strip.children[section];
    if(strip.scrollWidth>strip.clientWidth)
      strip.scrollLeft=hot.offsetLeft-strip.offsetLeft-(strip.clientWidth-hot.offsetWidth)/2;
    document.documentElement.style.setProperty("--key",frame>=t(3)?mint:orange);
  }
  const [label,weight,info]=explain(frame,row);
  $("custody").textContent=label;$("mass").textContent=weight+" kg";
  $("purpose").textContent=info;
  $("weights").classList.toggle("joined",frame>=t(3));
  $("testLink").textContent=frame>=t(3)?"Wheel loads ↗":"Brake tests ↗";
  $("testLink").href=frame>=t(3)?"LoadWise-Wheel-Loads.html":"Open-Lift-Review.html";
  const line=captions&&data.captions.find(([a,b])=>frame/fps>=a&&frame/fps<b);
  $("sub").hidden=!line;$("sub").textContent=line?line[2]:"";
  updatePlan(frame,row);trace(frame,row);
}

function mode(next,message){
  policy=next;
  $("release").hidden=policy!=="gate";
  $("over").hidden=policy!=="ready"&&policy!=="done";
  $("bigLabel").textContent=policy==="done"?"Replay delivery":"Start delivery";
  $("play").textContent=({ready:"Play",done:"Replay",gate:"Release",run:"Pause",pause:"Resume",wait:"Loading",error:"Retry"})[policy];
  for(const el of [$("play"),$("prev"),$("next"),$("bar"),...$("chapters").children])el.disabled=loading;
  if(message!==undefined)$("status").textContent=message;
  document.body.dataset.state=policy;
}
function stopTimer(){
  if(clockTicket!==null){
    if(video.cancelVideoFrameCallback)video.cancelVideoFrameCallback(clockTicket);
    else cancelAnimationFrame(clockTicket);
    clockTicket=null;
  }
}
function pause(){
  stopTimer();
  video.pause();
  if(policy==="run"){
    const n=Math.floor(video.currentTime*fps+.001);
    draw(n);
    if(!released&&n>=gate){
      if(n>gate)video.currentTime=(gate+.16)/fps;
      mode("gate","PT1 is waiting. Release the carrier to continue this replay.");
    }
    else mode("pause","Paused. Use the timeline to compare the two vehicles.");
  }
}
function seek(n){
  if(loading)return;
  pause();
  n=Math.min(last,Math.max(0,Math.round(n)));
  if(n<=gate)released=false;
  if(!released&&n>=gate)n=gate;
  draw(n,true);
  video.currentTime=(frame+.16)/fps;
  if(n===gate&&!released)mode("gate","PT1 is waiting. Release the carrier to continue this replay.");
  else if(n===last)mode("done","Delivered. The two vehicles have finished the handoff.");
  else{
    const event=events.find(([index])=>index===n);
    const paused=event?"Event at "+event[1].toFixed(2)+" s. First sampled frame at "+fields[n].clock.toFixed(2)+" s.":"Paused. Drag the timeline or press Resume.";
    mode(n===0?"ready":"pause",n===0?"Choose a moment or play the order. You will release PT1 after the handoff.":paused);
  }
}
function tick(now,meta){
  clockTicket=null;
  if(policy!=="run")return;
  const n=Math.floor((meta?.mediaTime??video.currentTime)*fps+.001);
  if(n>=gate&&!released){seek(gate);return}
  draw(n);
  clockTicket=video.requestVideoFrameCallback?video.requestVideoFrameCallback(tick):requestAnimationFrame(tick);
}
async function run(){
  if(loading||$("alignment").open)return;
  if(policy==="error"){selectSource(0);return}
  if(policy==="run"){pause();return}
  if(frame===last)seek(0);
  if(frame===gate&&!released)released=true;
  mode("run",released?"PT1 released. Follow the stack to West receiving.":"The carrier will wait for your release before it leaves Shipping F.");
  try{
    video.playbackRate=Number($("rate").value);
    await video.play();
    if(policy==="run"&&clockTicket===null)tick();
  }catch{
    if(policy==="run")mode("pause","Playback paused. Press Resume or mute the audio and try again.");
  }
}
function selectSource(q){
  pause();
  loading=true;currentQuality=q;
  $("fault").hidden=true;
  $("quality").value=String(q);
  mode("wait","Loading local movie…");
  video.src=data.videos[q];
  video.load();
}
function problem(){
  if(currentQuality===1&&!retry){retry=true;selectSource(0);return}
  stopTimer();
  loading=false;
  $("fault").hidden=false;
  $("fault").textContent="Keep "+data.videos[0]+" beside this page and open it in Chrome or Edge.";
  mode("error","The local H.264 movie is missing or unavailable.");
  for(const el of [$("prev"),$("next"),$("bar"),...$("chapters").children])el.disabled=true;
}
video.addEventListener("error",problem);
video.addEventListener("loadeddata",()=>{
  if(Math.abs(video.duration-fields.length/fps)>.06||video.videoWidth!==[1920,3840][currentQuality]){
    problem();return;
  }
  loading=false;
  seek(frame);
  if(retry)$("status").textContent="4K unavailable. Switched to 1080p.";
});
video.addEventListener("ended",()=>{
  if(policy!=="run")return;
  if(!released){seek(gate);return}
  stopTimer();draw(last);
  mode("done","Delivered at "+time(9)+". The carrier has backed away from the pad.");
});
video.addEventListener("pause",()=>{if(policy==="run"&&video.paused&&!video.ended)pause()});
video.addEventListener("click",()=>{if(policy!=="gate"&&policy!=="error")run()});
for(const k of ["play","letGo","over"])$(k).onclick=run;
$("bar").oninput=event=>seek(Number(event.target.value));
$("prev").onclick=()=>seek(frame-1);
$("next").onclick=()=>seek(frame+1);
$("quality").onchange=()=>{retry=false;selectSource(Number($("quality").value))};
$("rate").onchange=()=>video.playbackRate=Number($("rate").value);
$("fit").onclick=()=>{full=!full;$("fit").setAttribute("aria-pressed",String(full));
  $("fit").textContent=full?"Follow":"Pin route";draw(frame,true)};
$("cc").onclick=()=>{captions=!captions;$("cc").setAttribute("aria-pressed",String(captions));draw(frame,true)};
$("sound").onclick=()=>{video.muted=!video.muted;$("sound").setAttribute("aria-pressed",String(!video.muted))};
function expand(on){
  document.body.classList.toggle("expanded",on);
  $("zoom").setAttribute("aria-pressed",String(on));
  $("zoom").setAttribute("aria-label",on?"Exit expanded view":"Expand viewer");
  $("zoom").title=on?"Exit expanded view":"Expand viewer";
  document.querySelectorAll("header,.brief,aside,#chapters,details").forEach(el=>el.inert=on);
  $("zoom").focus({preventScroll:true});
}
$("zoom").onclick=()=>expand(!document.body.classList.contains("expanded"));
document.addEventListener("visibilitychange",()=>{if(document.hidden)pause()});
document.addEventListener("keydown",e=>{
  if($("alignment").open||$("support").open)return;
  if(e.key==="Escape"&&document.body.classList.contains("expanded")){expand(false);return}
  if(loading||policy==="error"||e.metaKey||e.altKey||e.ctrlKey||e.target.tagName==="SELECT")return;
  if(e.key===" "&&!e.target.closest("a,button,input,summary")){
    e.preventDefault();if(!e.repeat&&policy!=="gate")run();
  }
  if(e.key===","||e.key==="."){e.preventDefault();seek(frame+(e.key===","?-1:1))}
});
for(const [title,kg] of [["Carton",ticket.net_kg],["Pallet",ticket.rack_kg-ticket.net_kg],["PT1 base",ticket.base_kg]]){
  const part=document.createElement("span"),mass=document.createElement("b");
  mass.textContent=kg+" kg";part.textContent=title;part.append(mass);$("weights").append(part);
}
for(const [event,title] of chapters){
  const button=document.createElement("button");
  button.textContent=title;
  const label=document.createElement("small");label.textContent=time(event);button.append(label);
  button.dataset.event=event;button.onclick=()=>seek(t(event));
  button.title="Event at "+time(event)+". First replay frame at "+fields[t(event)].clock.toFixed(2)+" s.";
  $("chapters").append(button);
  const line=document.createElement("i");
  line.style.left=100*t(event)/last+"%";$("marks").append(line);
}
draw(0,true);
selectSource(0);

// The carrier remains parked. Only the drawing in the fit dialog changes.
function installRegistration({boards,deck}){
  const dialog=$("alignment"),[width,height]=deck;
  const rect=(parent,[x,y,w,h])=>{
    const node=document.createElementNS("http://www.w3.org/2000/svg","rect");
    node.setAttribute("width",w);node.setAttribute("height",h);
    node.setAttribute("x",x-w/2);node.setAttribute("y",y-h/2);
    parent.append(node);
  };
  const table=$("tabletop"), base=$("plinth"), ink=$("boards"),crop=$("crop");
  const field=width*1.1,detail=field/8;
  table.setAttribute("viewBox",[-field/2,-field/3,field,field*2/3].join(" "));
  base.setAttribute("width",width);base.setAttribute("height",height);
  base.setAttribute("x",-width/2);base.setAttribute("y",-height/2);
  $("unitLabel").textContent=ticket.unit_id;
  $("unitMass").textContent=ticket.rack_kg+" kg";
  $("baseMass").textContent=ticket.base_kg+" kg";
  for(const part of boards)rect(ink,part);
  crop.setAttribute("width",detail);crop.setAttribute("height",detail/3);
  const cases=[...dialog.querySelectorAll("[data-placement]")];
  const signed=(value,precision)=>(value>0?"+":"")+value.toFixed(precision);
  const render=()=>{
    const d=$("shift").valueAsNumber,angle=$("skew").valueAsNumber;
    const theta=angle*Math.PI/180,s=Math.sin(theta),c=Math.cos(theta);
    ink.setAttribute("transform","translate(0 "+d+") rotate("+angle+")");
    $("rackLabel").setAttribute("transform",ink.getAttribute("transform"));
    let gap=Infinity,q,b;
    // Locate the extreme corner of all three runners and the upper deck.
    for(const [x,y,w,h] of boards)for(const i of [-1,1])for(const j of [-1,1]){
      const u=x+i*w/2,v=y+j*h/2;
      const px=c*u-s*v,py=d+s*u+c*v;
      const nearest=height/2-Math.abs(py);
      if(nearest<gap){gap=nearest;q=px;b=py}
    }
    const edge=Math.sign(b)*height/2,left=q-detail/2,top=edge-detail/6;
    for(const p of [$("corner"),$("point")]){p.setAttribute("cx",q);p.setAttribute("cy",b)}
    crop.setAttribute("x",left);crop.setAttribute("y",top);
    $("cornerDetail").setAttribute("viewBox",[left,top,detail,detail/3].join(" "));
    $("limit").setAttribute("d","M"+left+" "+edge+"h"+detail);
    const label=$("detailLabel"),dir=Math.sign(b);
    label.setAttribute("transform","translate("+(q+51*Math.sign(q))+" "+(edge+13*dir)+")");
    label.querySelector("path").setAttribute("d",dir<0?"M0 3V11":"M0 -7V-11");
    $("measure").setAttribute("d","M"+q+" "+b+"V"+edge);
    $("offsetValue").textContent=signed(d,0)+" mm";
    $("rotationValue").textContent=signed(angle,1)+"°";
    dialog.dataset.edge=gap<0?"out":gap===0?"flush":"in";
    $("testCase").textContent=!d&&!angle?"Replay alignment":"Hypothetical alignment";
    $("clearance").textContent=gap===0?"Flush with edge":Math.abs(gap).toFixed(2)+" mm "+(gap>0?"inside":"past end");
    for(const btn of cases)btn.setAttribute("aria-pressed",String(btn.dataset.placement===d+","+angle));
    $("footprint").textContent="Top view · The "+boards[0][3]+" mm pallet sits on an "+height+
      " mm base. The outline includes the three runners. The dashed line marks the end of the base.";
  };
  const choose=(offset,rotation)=>{
    $("shift").value=offset;$("skew").value=rotation;render();
  };
  $("shift").oninput=$("skew").oninput=render;
  for(const btn of cases)btn.onclick=()=>choose(...btn.dataset.placement.split(","));
  $("tolerance").onclick=()=>{
    if(policy!=="gate")return;
    choose(0,0);
    dialog.showModal();
    dialog.scrollTop=0;
  };
  $("closeFit").onclick=$("returnFit").onclick=()=>dialog.close();
}
installRegistration(data.registration);

function installSupport({cases,geometry}){
  const dialog=$("support"),stages=Array.from($("stages").children);
  const ballast=$("withBallast"),sketch=$("truckProfile");
  const notes=[
    ["On the forks","The "+(geometry.frame.mast_left[5]/1000).toFixed(2)+" m rails stay fixed. The carriage lifts the carton and pallet together."],
    ["Travel position",""],
    ["Above the deck","F-RT still carries all "+ticket.rack_kg+" kg. The small pallet is "+
      (cases[2].bottom-cases[2].deck_z-geometry.deck[2]-geometry.deck[5]/2).toFixed(2)+" mm above PT1’s deck."],
    ["PT1 takes the load","PT1 now supports "+ticket.transport_kg+" kg including its base pallet. The tines are still inside the pockets, "+cases[3].fork_gap.toFixed(2)+" mm below the small pallet’s deck."]
  ];
  let chosen=0;
  function show(i){
    chosen=i;
    const row=cases[i],t=row.time.toFixed(2)+" s",actual=ballast.checked;
    const key=actual?"model":"excluded",q=row[key],past=q.gap<0;
    const drop=(cases[0][key].z-cases[1][key].z)/1000;
    for(const [k,s] of stages.entries())s.setAttribute("aria-pressed",String(k===i));
    dialog.dataset.projection=past?"past":"within";
    sketch.innerHTML=actual?row.nominal_svg:row.excluded_svg;
    sketch.setAttribute("aria-label",stages[i].textContent+", center of gravity "+(q.z/1000).toFixed(3)+" m above the floor.");
    $("poseTime").textContent=t;
    $("balanceLabel").textContent=notes[i][0];
    $("balanceNote").textContent=i===1?
      "Lowering the forks drops the combined center of gravity by "+drop.toFixed(3)+" m. Its horizontal position stays the same.":
      notes[i][1];
    $("distance").textContent=Math.abs(q.gap).toFixed(1)+" mm";
    $("relative").textContent=(past?"past":"behind")+" the front axle";
    $("rearMass").textContent=geometry.ballast+" kg ballast";
    $("assembly").textContent="F-RT total "+q.kg+" kg";
    $("meaning").textContent=past?"Without that mass, gravity would tip the loaded truck forward in this model. No fall is animated.":
      !actual?"Without the load, the empty truck’s center of gravity still falls between the axles. Only the calculation changes.":
      i===3?"The fixed ballast pulls the center of gravity back as the box leaves the forks.":
      "The ballast keeps the projection between the axles. Switch it off to test the same pose without that mass.";
    $("goToFrame").textContent="View original frame at "+t;
    $("goToFrame").disabled=loading||policy==="error";
  }
  $("seeSupport").onclick=()=>{
    if(policy==="run")pause();
    ballast.checked=true;
    show(frame>=cases[3].index?3:["seat","release"].includes(fields[frame].phase)?2:frame>=cases[1].index?1:0);
    dialog.showModal();dialog.scrollTop=0;
  };
  $("closeSupport").onclick=()=>dialog.close();
  ballast.onchange=()=>show(chosen);
  for(const [i,button] of stages.entries())button.onclick=()=>show(i);
  $("goToFrame").onclick=()=>{
    if(loading||policy==="error")return;
    dialog.close();
    seek(cases[chosen].index);
    $("player").scrollIntoView({block:"nearest"});
    $("play").focus({preventScroll:true});
  };
}
installSupport(data.support);
