"use strict";
const rackElement=id=>document.getElementById(id);
const desk=rackElement("rackDesk"),book=JSON.parse(rackElement("index").textContent);
const addressBook=new Map(book.slots.map(s=>[s.id,s]));
const embedded=parent!==window&&new URLSearchParams(location.search).get("embedded")==="1";
function tellMap(type,fields={}){
  if(embedded)parent.postMessage({type,...fields},location.protocol==="file:"?"*":location.origin);
}
if(embedded){
  for(const id of ["dispatchLink","fleet"]){
    const a=document.getElementById(id);
    a.textContent="Return to map";
    a.onclick=e=>{e.preventDefault();tellMap("loadwise-workcell-close")};
  }
  document.getElementById("qnxLink").target="_blank";
  document.getElementById("qnxLink").rel="noopener";
  document.addEventListener("keydown",e=>{
    if(e.key==="Escape"){e.preventDefault();tellMap("loadwise-workcell-close")}
  });
}
const rackBytes=value=>Uint8Array.from(atob(value),c=>c.charCodeAt(0));
const elementNS=(tag,attrs={},text)=>{
  const e=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);
  if(text!==undefined)e.textContent=text;
  return e;
};
const words=(id,msg)=>{rackElement(id).textContent=msg};
const phases={
  CHECK:["Check the load","QNX checks the address, source support and wheel contact."],
  PRELIFT:["Raise the carriage","The empty forks move to this tier’s pocket height."],
  APPROACH:["Enter the pallet","Wheel motors bring the forks into the timber pallet."],
  LIFT:["Lift from the shelf","The mast lifts as both tines support the pallet."],
  RETRACT:["Clear the orange beam","The truck reverses with the pallet at shelf height."],
  TRAVEL_HEIGHT:["Lower for travel","The truck holds position clear of the rack while the carriage lowers."],
  CARRY:["Carry to the receiver","The truck reverses with the load at transport height."],
  LOWER:["Place the pallet","The receiving stand takes the load as the forks lower."],
  WITHDRAW:["Withdraw the forks","The wheels reverse after the pallet settles on the receiver."],
  STOW:["Stow the mast","The empty carriage returns near its home position."],
  PARKED:["Delivery complete","The truck is parked. The receiver supports the pallet and its carton."]
};
const movie=document.createElement("video");
movie.id="film";movie.hidden=true;movie.muted=true;movie.playsInline=true;movie.preload="metadata";
movie.setAttribute("aria-label","Recorded reach-truck film at four times simulation speed");rackElement("stage").append(movie);
const startViews=new Set(["rack","entry","carry","placed","orbit","film"]);
let selected,view="rack",run=null,cols=null,index=0,playing=false,generation=0,animation=0,loading=false,orbit=null;
let activeOrbitRun="",skinPromise=null,skinPayload=null,graphTimes=null;
const loaded=new Map(),pending=new Map();

async function unpack(encoded,signature){
  const bytes=rackBytes(encoded);
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
  if(hash!==signature)throw Error("The resource differs from its registered digest.");
  const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return JSON.parse(await new Response(stream).text());
}
window.LoadWiseRackRun=(slot,encoded)=>{
  const metadata=addressBook.get(slot);
  if(!metadata)throw Error("Unknown carton address.");
  loaded.set(slot,unpack(encoded,metadata.dataSha256).then(r=>{
    if(r.slot!==slot||r.run!==metadata.run||r.world!==metadata.world||r.elf!==metadata.elf)throw Error("Mismatched native recording.");
    r.poseValues=new Float64Array(rackBytes(r.poses).buffer);delete r.poses;
    if(r.poseValues.length!==r.samples.length*r.order.length*7)throw Error("Incomplete recorded link transforms.");
    return r;
  }));
};
window.LoadWiseRackTruck=encoded=>{skinPayload=unpack(encoded,book.truckSha256)};
function loadScript(src){
  return new Promise((resolve,reject)=>{
    const s=document.createElement("script");s.src=src;
    s.onload=()=>{s.remove();resolve()};s.onerror=()=>{s.remove();reject(Error("The local recording could not be loaded."))};
    document.head.append(s);
  });
}
async function getRun(slot){
  if(!loaded.has(slot.id)){
    if(!pending.has(slot.id))pending.set(slot.id,loadScript(slot.dataPath).finally(()=>pending.delete(slot.id)));
    await pending.get(slot.id);
  }
  if(!loaded.has(slot.id))throw Error("Recording registration missing.");
  const result=await loaded.get(slot.id);
  if(loaded.size>3){for(const key of loaded.keys()){if(key!==slot.id&&key!==selected.id&&!pending.has(key)){loaded.delete(key);break}}}
  return result;
}
async function getOrbit(){
  if(!skinPromise)skinPromise=loadScript(book.truck).then(()=>skinPayload).catch(e=>{skinPromise=null;throw e});
  const skin=await skinPromise;
  if(!orbit)orbit=makeRackOrbit(rackElement("orbit"),skin);
  return orbit;
}
function stop(){playing=false;cancelAnimationFrame(animation);animation=0;movie.pause()}
function addressURL(){
  const q=new URLSearchParams(location.search);q.set("carton",selected.id);
  if(view==="rack")q.delete("view");else q.set("view",view);
  try{history.replaceState(null,"",location.pathname+"?"+q)}catch{}
}
function frame(){return run.samples[index]}
function buttons(){
  for(const [id,key] of [["rackHome","rack"],["entry","entry"],["carry","carry"],["placed","placed"],["orbitView","orbit"],["filmView","film"]])
    rackElement(id).setAttribute("aria-pressed",String(view===key));
}
function graph(){
  if(!run||view==="rack")return;
  const svg=rackElement("heightPlot"),w=Math.max(175,svg.clientWidth),x0=31,x1=w-12,y0=52,y1=6;
  const end=Math.ceil(run.samples.at(-1)[cols.time_s]);
  const x=t=>x0+(x1-x0)*t/end,y=z=>y0-(y0-y1)*(z+.04)/3.08;
  svg.replaceChildren();svg.setAttribute("viewBox","0 0 "+w+" 76");
  Object.assign(svg.dataset,{slot:selected.id,endS:end,minM:-.04,maxM:3.04});
  for(const m of [0,1.5,3]){
    svg.append(elementNS("line",{x1:x0,x2:x1,y1:y(m),y2:y(m),stroke:"#bdc7ba"}),
      elementNS("text",{x:x0-4,y:y(m)+3,"text-anchor":"end",fill:"#4b5c51","font-size":10},m));
  }
  for(const t of [0,end/2,end])svg.append(elementNS("text",{x:x(t),y:70,"text-anchor":t===0?"start":t===end?"end":"middle",
    fill:"#4b5c51","font-size":10},t+" s"));
  svg.append(elementNS("polyline",{id:"mastTrace",fill:"none",stroke:"#387359","stroke-width":2,
    points:run.samples.map(f=>x(f[cols.time_s])+","+y(f[cols.mast_m])).join(" ")}));
  const marker=elementNS("g",{id:"marker"});
  marker.append(elementNS("line",{y1,y2:y0,stroke:"#a95023"}),elementNS("circle",{r:3.3,fill:"#ad531c"}));
  svg.append(marker);graphTimes={x,y};updateMarker();
}
function updateMarker(){
  const mark=rackElement("marker");if(!mark||!graphTimes||!run)return;
  const f=frame(),t=f[cols.time_s],m=f[cols.mast_m];
  mark.setAttribute("transform","translate("+graphTimes.x(t)+" 0)");mark.lastChild.setAttribute("cy",graphTimes.y(m));
  Object.assign(mark.dataset,{seq:f[cols.seq],timeS:t,mastM:m});
}
function shell(){
  const stock=view==="rack",rot=view==="orbit";
  rackElement("rackPhoto").hidden=!stock;rackElement("hotspots").toggleAttribute("hidden",!stock);
  rackElement("hero").hidden=stock||rot||view==="film";rackElement("orbit").hidden=!rot;movie.hidden=view!=="film";
  rackElement("filmView").hidden=!selected.film;
  rackElement("rackHelp").hidden=!stock;rackElement("orbitTools").hidden=!rot;rackElement("transport").hidden=stock;
  rackElement("inspect").hidden=!stock;rackElement("stockData").hidden=!stock;rackElement("liveData").hidden=stock;
  Object.assign(desk.dataset,{slot:selected.id,view,seq:stock||!run?"":frame()[cols.seq],index:stock||!run?"":index});
  buttons();
}
function renderFrame(){
  if(!run||view==="rack")return;
  const f=frame(),s=f[cols.phase],phrases=phases[s]||["Motion held",s.toLowerCase().replaceAll("_"," ")+"."];
  words("phase",s);words("title",phrases[0]);words("summary",phrases[1]);
  for(const [id,key,suffix,precision] of [["speed","speed_mps"," m/s",3],["mast","mast_m"," m",3],["boxHeight","carton_bottom_m"," m",3],
                                         ["drive","drive_n"," N",1],["mastForce","mast_n"," N",1]])
    words(id,f[cols[key]].toFixed(precision)+suffix);
  const mask=f[cols.wheels];words("wheel",[1,2,4,8].filter(b=>mask&b).length+" / 4");rackElement("wheel").dataset.mask=mask;
  const left=f[cols.left],right=f[cols.right];
  words("tines",(left+right)+" / 2");Object.assign(rackElement("tines").dataset,{left,right,on:Number(!!(left&&right))});
  for(const [id,key] of [["cartonContact","carton_on_pallet"],["receiver","receiver"]]){
    const flag=f[cols[key]];rackElement(id).dataset.on=flag;words(id,flag?"Contact":"Clear");
  }
  words("seq",f[cols.seq]);words("wire",f[cols.reply]);words("clock",f[cols.time_s].toFixed(2)+" s");
  const last=view==="film"?(selected.film.seq.at(-1)-1)/2:run.samples.length-1;
  words("play",playing?"Pause":index>=last?"Replay":"Play");
  const scrub=rackElement("scrub");scrub.value=index;scrub.setAttribute("aria-valuetext",f[cols.time_s].toFixed(2)+" seconds");
  Object.assign(desk.dataset,{index,seq:f[cols.seq]});updateMarker();
  if(view==="orbit"&&orbit)orbit.setFrame(index);
}
function events(){
  const e=rackElement("events");e.replaceChildren();
  for(const [phase,caption] of [["CHECK","Start"],["APPROACH","Enter"],["LIFT","Lift"],["RETRACT","Clear rack"],
                                ["TRAVEL_HEIGHT","Lower for travel"],["LOWER","Place"],["PARKED","Park"]]){
    const at=run.samples.findIndex(f=>f[cols.phase]===phase);if(at<0)continue;
    const b=document.createElement("button");b.textContent=caption;b.dataset.phase=phase;b.onclick=()=>show("orbit",at);e.append(b);
  }
}
function wholeRack(){
  view="rack";shell();words("caption","4K rack survey · select a carton");
  words("title",selected.rack+" · Tier "+selected.level+" · Bay "+selected.bay);
  words("summary",selected.summary.transferred?"A recorded reach-truck delivery is available for this pallet.":"Inspect the native decision and physical outcome for this address.");
  words("wire","Select a pickup view to inspect its native command.");words("seq","—");
}
async function show(next,target,update=true){
  if(!startViews.has(next))next="rack";
  if(next==="film"&&!selected.film)next="rack";
  stop();const token=++generation,choice=selected;
  if(next==="rack"){loading=false;words("loading","");wholeRack();if(update)addressURL();return}
  loading=true;words("loading","Loading the recorded pickup…");
  try{
    const r=await getRun(choice);if(token!==generation)return;
    if(next==="orbit")await getOrbit();
    if(token!==generation)return;
    const same=run?.run===r.run;run=r;cols=Object.fromEntries(r.columns.map((k,i)=>[k,i]));
    if(next==="orbit"){
      index=Math.max(0,Math.min(r.samples.length-1,Math.round(target??(same?index:0))));
      if(activeOrbitRun!==r.run){orbit.stage(r);activeOrbitRun=r.run;rackElement("sourceShapes").checked=false}
      words("caption","Recorded simulation · orbitable 3D");
    }else if(next==="film"){
      const film=choice.film;
      const i=Math.max(0,Math.min(film.seq.length-1,Math.round((target??(same?index:0))/4)));
      index=(film.seq[i]-1)/2;
      if(movie.getAttribute("src")!==film.url){movie.src=film.url;movie.load()}
      if(movie.readyState<1)await new Promise((resolve,reject)=>{
        movie.addEventListener("loadedmetadata",resolve,{once:true});movie.addEventListener("error",()=>reject(Error("Film unavailable.")),{once:true});
      });
      if(token!==generation)return;
      if(Math.abs(movie.currentTime-i/film.fps)>.00001)movie.currentTime=i/film.fps;
      words("caption","Recorded simulation · film plays at 4×");
    }else{
      const p=choice.photos[next];index=(p.seq-1)/2;
      if(r.samples[index][cols.time_s]!==p.time_s||r.samples[index][cols.phase]!==p.phase)throw Error("Photograph and recorded instant differ.");
      const photo=rackElement("hero");
      photo.src=p.url;photo.alt=choice.id+" at "+p.time_s.toFixed(2)+" s, "+p.phase.toLowerCase();
      await photo.decode();
      if(token!==generation)return;
      words("caption","Recorded simulation · RTX photograph");
    }
    view=next;loading=false;words("loading","");shell();rackElement("scrub").max=r.samples.length-1;
    if(!same||!rackElement("events").children.length)events();
    graph();renderFrame();if(update)addressURL();
    tellMap("loadwise-workcell-ready",{slot:choice.id,run:r.run,world:r.world});
  }catch(error){
    if(token===generation){loading=false;wholeRack();words("loading",error.message+" Use the registered photograph or another view.");console.error(error)}
  }
}
function select(slot,key="rack",update=true){
  stop();generation++;selected=addressBook.get(slot)||book.slots[0];run=null;index=0;cols=null;graphTimes=null;
  rackElement("stock").value=selected.id;rackElement("events").replaceChildren();rackElement("heightPlot").replaceChildren();
  if(movie.hasAttribute("src")&&movie.getAttribute("src")!==selected.film?.url){movie.removeAttribute("src");movie.load()}
  for(const path of rackElement("hotspots").children)path.classList.toggle("selected",path.dataset.id===selected.id);
  words("address",selected.id);words("runId",selected.run);words("worldId",selected.world);words("elf",selected.elf);
  words("wireHash",selected.wireSha256);words("poseHash",selected.posesSha256);
  words("rackHeight",selected.summary.original_board_top_m.toFixed(3)+" m");
  words("freight",selected.summary.carton_mass_kg+" + "+selected.summary.pallet_mass_kg+" kg");
  words("outcome",selected.summary.transferred?"Transferred":"Held");words("count",book.slots.length+" recorded");
  const result=selected.summary;
  words("supportMin",result.transferred?result.minimum_loaded_wheel_contact_count+" / 4":"—");
  words("clearance",result.transferred?(result.minimum_rack_clearance_while_lowering_m*1000).toFixed(1)+" mm":"—");
  words("placementError",result.transferred?(result.receiver_center_error_m*1000).toFixed(1)+" mm":"—");
  const chart=rackElement("stabilityPlot");
  chart.hidden=!selected.stability;
  if(selected.stability)chart.href=selected.stability.url;else chart.removeAttribute("href");
  rackElement("fleet").href="Pallet-Fleet.html?section=F&carton="+encodeURIComponent(selected.id);
  wholeRack();return show(key,undefined,update);
}
async function toggle(){
  if(playing){stop();renderFrame();return}if(!run)return;
  if(view==="film"){
    const film=selected.film,token=generation;
    if(movie.ended||index>=(film.seq.at(-1)-1)/2)movie.currentTime=0;
    playing=true;renderFrame();
    try{await movie.play()}catch{if(token===generation){stop();renderFrame();words("loading","Film playback is unavailable.")}return}
    const advance=(_,entry)=>{
      if(!playing||token!==generation||view!=="film")return;
      const i=Math.max(0,Math.min(film.seq.length-1,Math.floor((entry?.mediaTime??movie.currentTime)*film.fps+.000001)));
      index=(film.seq[i]-1)/2;renderFrame();
      if(movie.requestVideoFrameCallback)movie.requestVideoFrameCallback(advance);else animation=requestAnimationFrame(advance);
    };
    if(movie.requestVideoFrameCallback)movie.requestVideoFrameCallback(advance);else animation=requestAnimationFrame(advance);
    return;
  }
  const startIndex=index===run.samples.length-1?0:index,choice=selected;
  const nextToken=generation+1;await show("orbit",startIndex);if(selected!==choice||view!=="orbit"||generation!==nextToken)return;
  playing=true;renderFrame();
  const token=generation,start=performance.now()-index*1000/run.fps;
  const advance=t=>{
    if(!playing||token!==generation)return;
    index=Math.max(0,Math.min(run.samples.length-1,Math.floor((t-start)*run.fps/1000)));
    if(index===run.samples.length-1)stop();renderFrame();
    if(playing)animation=requestAnimationFrame(advance);
  };animation=requestAnimationFrame(advance);
}
for(const slot of book.slots){
  rackElement("stock").add(new Option(slot.id,slot.id));
  const path=elementNS("path",{"data-id":slot.id,d:slot.hit+(slot.beam_hit?" "+slot.beam_hit:"")});
  path.addEventListener("click",()=>select(slot.id,"entry"));rackElement("hotspots").append(path);
}
const viewButtons={rackHome:"rack",entry:"entry",carry:"carry",placed:"placed",orbitView:"orbit",filmView:"film"};
let pendingView=null;
async function chooseView(button){
  const next=viewButtons[button.id];
  if(!next||button.disabled||button.hidden)return;
  if((view===next&&!loading&&!playing)||(pendingView?.key===next&&pendingView.slot===selected.id))return;
  const request={key:next,slot:selected.id};pendingView=request;
  try{await show(next)}finally{if(pendingView===request)pendingView=null}
}
for(const id of Object.keys(viewButtons)){
  const button=rackElement(id);button.onclick=()=>chooseView(button);
}
// Touch after an orbit drag can deliver pointerup on a view button without a synthesized click.
const viewBar=document.querySelector(".views");
let viewTouch=null;
viewBar.addEventListener("pointerdown",e=>{
  const button=e.target.closest("button");
  if(button&&e.isPrimary&&e.pointerType==="touch")
    viewTouch={button,id:e.pointerId,x:e.clientX,y:e.clientY,scroll:scrollY};
});
viewBar.addEventListener("pointercancel",()=>{viewTouch=null});
viewBar.addEventListener("pointerup",e=>{
  const start=viewTouch;viewTouch=null;
  if(!start||e.pointerId!==start.id||Math.abs(scrollY-start.scroll)>2||Math.hypot(e.clientX-start.x,e.clientY-start.y)>8)return;
  if(start.button.contains(document.elementFromPoint(e.clientX,e.clientY)))chooseView(start.button);
});
movie.addEventListener("ended",()=>{if(view==="film"){stop();index=(selected.film.seq.at(-1)-1)/2;renderFrame()}});
rackElement("inspect").onclick=()=>show("entry");rackElement("play").onclick=toggle;
rackElement("stock").onchange=e=>select(e.target.value,"entry");
rackElement("scrub").oninput=e=>{
  const at=+e.target.value;
  show(view==="film"&&at<=(selected.film.seq.at(-1)-1)/2?"film":"orbit",at);
};
rackElement("rotateL").onclick=()=>orbit.rotate(-.25);rackElement("rotateR").onclick=()=>orbit.rotate(.25);
rackElement("zoomIn").onclick=()=>orbit.zoom(.8);rackElement("zoomOut").onclick=()=>orbit.zoom(1.25);
rackElement("sourceShapes").onchange=e=>orbit.source(e.target.checked);
new ResizeObserver(graph).observe(rackElement("heightPlot"));
window.inspectPalletRack=()=>({slot:selected?.id,view,index,seq:run&&view!=="rack"?frame()[cols.seq]:null,
  run:selected?.run,orbit:activeOrbitRun===selected?.run?orbit?.inspect():null});
rackElement("rackPhoto").src=book.photo;
words("scope","Recorded QNX 8.0 control and Gazebo physics. Each address has an independent run with one rolling forklift, a free pallet and a free carton. The other 29 pallets and cartons are fixed stock. The three photographs and the orbit view follow the same recorded link poses.");
const q=new URLSearchParams(location.search);select(q.get("carton")||"F-N1-L1-B4",q.get("view")||"rack",false);
