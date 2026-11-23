const field = id => document.getElementById(id);
const scene = new RobotScene(field('scene'));
const caseNames = {clear:'Clear aisle',yield:'Yield',late:'Late reveal'};
// Paint directly in the face coordinates of the cart's unmodified SDF box.
// Each simulated pose and every collision surface remains owned by Gazebo.
function paintCartFace(side,uv,poly){
  const point=(h,z)=>(side===3||side===5)?uv(z,h):uv(h,z);
  const stamp=(outline,ink)=>poly(outline.map(([h,z])=>point(h,z)),ink);
  const rect=(left,bottom,right,top,ink)=>stamp([[left,bottom],[right,bottom],[right,top],[left,top]],ink);
  if(side===1){
    rect(.04,.04,.96,.96,'rgba(59,45,39,.22)');
    rect(.055,.06,.945,.94,'rgba(228,160,114,.18)');
    rect(.49,.07,.51,.93,'rgba(72,48,38,.3)');
    return;
  }
  rect(0,.065,1,.19,'#313c36');
  for(let k=0;k<5;k++){
    const h=.02+k*.195;
    stamp([[h,.076],[h+.077,.076],[h+.16,.18],[h+.083,.18]],'#e8af49');
  }
  rect(0,.72,1,.78,'#e9e7cd');
  rect(0,.68,1,.697,'rgba(250,239,200,.82)');
  rect(.12,.39,.37,.55,'rgba(77,41,32,.38)');
  for(const h of [.145,.194,.243])stamp([[h,.422],[h+.024,.422],[h+.066,.525],[h+.042,.525]],'#f2e8cd');
}
const markerNames = {detect:'Detection',reply:'QNX reply',brake:'Brake applied',stop:'Stopped',closest:'Closest',clear:'Lane clear',resume:'Moving again',overrun:'Reserve crossed',contact:'Physical contact',dock:'Docked'};
const orderedMarkers = ['detect','reply','brake','stop','closest','overrun','contact','clear','resume','dock'];
const outcomeText = {
  docked:'Docked', collision:'Contact', cart_contact:'Contact', boundary_overrun:'Reserve crossed',
  protected_boundary_overrun:'Reserve crossed', occupied_boundary_overrun:'Reserve crossed', reserve_overrun:'Reserve crossed', timeout:'Timed out'
};
const labelOutcome = word => outcomeText[word] || String(word).replaceAll('_',' ');
let trials, trial, selected, index=0, playing=false, request=0, clockStart=0, timeStart=0;
let chosen=null, view='crossing', downloadUrl, poster=false;
const read = (i,k) => trial.samples[i][trial.columns.indexOf(k)];
const eventTime = (run,k) => Object.hasOwn(run.events,k) ? run.events[k] : null;
const formattedTime = t => t===null ? '—' : t.toFixed(2)+' s';

function state() {
  if(!trial) return {ready:false};
  const frame = trial.poses.frames[index];
  const data = Object.fromEntries(trial.columns.map((key,i) => [key,trial.samples[index][i]]));
  return {...data,case:selected,ready:true,playing,camera:view,run_id:trial.mission.run_id,index,
    time_s:frame.time_s,end_s:trial.poses.frames.at(-1).time_s,events:{...trial.events},outcome:trial.mission.outcome,
    frame_count:trial.poses.frames.length,selected_event:chosen,selected_event_s:chosen?eventTime(trial,chosen):null,source:'QNX '+trial.receipt.guest_identity.release};
}
function setTime(t) {
  if(!Number.isFinite(t)) throw Error('Select a finite simulation time.');
  const frames=trial.poses.frames;
  let lo=0,hi=frames.length-1;
  while(lo<hi){
    const m=Math.ceil((lo+hi)/2);
    if(frames[m].time_s<=t+1e-8)lo=m;else hi=m-1;
  }
  index=lo;
}
function phaseAt(s) {
  if (chosen) return chosen;
  if (index === s.frame_count-1) return 'terminal';
  const occurred = key => s.events[key]!=null && s.time_s>=s.events[key]-1e-9;
  if(s.hold) {
    if(occurred('contact')) return 'contact';
    if(occurred('overrun')) return 'overrun';
    return occurred('stop') ? 'stop' : occurred('brake') ? 'brake' : 'detect';
  }
  if(occurred('resume')) return 'resume';
  return s.phase;
}
function narrative(s) {
  const stage=phaseAt(s);
  if(stage==='terminal') return [labelOutcome(s.outcome), 'The replay has reached the last measured physics sample.'];
  const copy={
    settle:['Settling','The rover and free pallet settle on the flat floor.'],
    insert:['Inserting tines','The rover enters the pallet pockets before collecting the load.'],
    lift:['Raising the pallet','The host controls the carriage while the wheels hold the pickup position.'],
    carry:['On delivery','The loaded rover follows the measured route.'],
    detect:['Cart detected','The cart is within the selected visibility range and occupies the approach band. The host supplies a temporary stopping boundary.'],
    reply:['QNX lowers the target','The native speed reply now limits the nominal request at the crossing. The current applied target may still be higher.'],
    brake:['Braking target applied','The reduced speed command has passed through the 80 ms drive queue. Finite wheel forces slow the rover.'],
    stop:['Rover stopped','The recorded speed meets the experiment’s stop criterion while the cart occupies the lane.'],
    closest:['Closest approach','Inspect the recorded positions and the available spacing at this trial’s closest marker.'],
    clear:['Crossing clears','The host releases its hold after five consecutive clear observations.'],
    resume:['Moving again','Measured speed has risen above 0.05 m/s after clearance.'],
    overrun:['Reserve crossed','The loaded front entered the 120 mm spacing reserve while its footprint overlapped the cart laterally.'],
    contact:['Tine contacts cart','The Gazebo contact solver first recorded the cart body against the right tine at '+(s.events.contact??0).toFixed(3)+' s. Poses are sampled every 20 ms.'],
    dock:['Docked','The loaded rover has reached the end of the delivery and met the docking criterion.']
  };
  return copy[stage] || [String(stage).replaceAll('_',' '),'Measured pose and speed from the Gazebo trial.'];
}
const plotBox = {left:45,right:10,top:7,bottom:18};
function plot() {
  const canvas=field('plot'),c=canvas.getContext('2d');
  const rect=canvas.getBoundingClientRect(),w=rect.width,h=rect.height;
  if(!w||!h)return;
  const dpr=Math.min(devicePixelRatio||1,2);
  if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
    canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);
  }
  c.setTransform(dpr,0,0,dpr,0,0);c.clearRect(0,0,w,h);
  const frames=trial.poses.frames, end=frames.at(-1).time_s, {left,right,top,bottom}=plotBox;
  const x=t=>left+(w-left-right)*t/end, y=v=>top+(h-top-bottom)*(1-v/trial.plotMax);
  let begin=null;
  for(let i=0;i<frames.length;i++){
    if(read(i,'hold')&&begin===null)begin=frames[i].time_s;
    if(begin!==null&&(!read(i,'hold')||i===frames.length-1)){
      c.fillStyle='#f4dec9';c.fillRect(x(begin),top,x(frames[i].time_s)-x(begin),h-top-bottom);begin=null;
    }
  }
  c.font='10px Consolas,monospace';c.textBaseline='middle';
  for(const v of [0,trial.plotMax/2,trial.plotMax]){
    c.strokeStyle='#d6ded2';c.beginPath();c.moveTo(left,y(v));c.lineTo(w-right,y(v));c.stroke();
    c.fillStyle='#52685a';c.fillText(v===0?'0 m/s':v.toFixed(1),2,y(v));
  }
  for(const t of [0,end/2,end]){
    c.textAlign=t===0?'left':t===end?'right':'center';c.fillText(t.toFixed(1)+' s',x(t),h-6);
  }
  c.textAlign='left';
  function curve(key,color,dash) {
    c.strokeStyle=color;c.setLineDash(dash);c.lineWidth=2;c.beginPath();
    for(let i=0;i<frames.length;i++){
      const px=x(frames[i].time_s),py=y(read(i,key));
      if(i===0)c.moveTo(px,py);
      else{if(key==='issued_target_mps')c.lineTo(px,y(read(i-1,key)));c.lineTo(px,py);}
    }
    c.stroke();c.setLineDash([]);
  }
  curve('issued_target_mps','#ae552d',[4,3]);curve('speed_mps','#176858',[]);
  const here=x(frames[index].time_s);c.strokeStyle='#1d3931';c.lineWidth=1;c.beginPath();c.moveTo(here,top);c.lineTo(here,h-bottom);c.stroke();
  c.fillStyle='#145d50';c.beginPath();c.arc(here,y(read(index,'speed_mps')),3.4,0,Math.PI*2);c.fill();
}
function draw() {
  if(!trial)return;
  const s=state();scene.draw(trial.poses.frames[index]);plot();
  const [title,copy]=narrative(s);
  field('case-name').textContent=caseNames[selected]+' / '+trial.mission.reveal_gap_m.toFixed(2)+' m visibility';
  field('event-title').textContent=title;field('event-copy').textContent=copy;
  field('speed').textContent=s.speed_mps.toFixed(2);field('issued').textContent=s.issued_target_mps.toFixed(2);
  field('gap').textContent=String(Math.round(1000*s.gap_m));
  field('pallet').textContent=String(Math.round(s.pallet_bottom_m*1000));
  field('occupancy-dot').classList.toggle('active',s.hold);
  field('occupancy').textContent=s.hold?'Host crossing hold':s.sensor_visible?'Host observation active':'Host hold inactive';
  field('command').textContent='QNX · '+s.issued_reason+'   /   '+(s.applied_tick<0?'Host startup hold':'Applied '+s.target_mps.toFixed(2)+' m/s');
  field('clock').textContent=s.time_s.toFixed(2)+' / '+s.end_s.toFixed(2)+' s';
  field('scrub').value=index;field('scrub').setAttribute('aria-valuetext',formattedTime(s.time_s));
  field('play').textContent=playing?'Pause':index===s.frame_count-1?'Replay':'Play';
  const current=phaseAt(s);
  for(const b of field('events').children) {
    if(b.dataset.event===current)b.setAttribute('aria-current','step');
    else b.removeAttribute('aria-current');
  }
}
function pause(){ cancelAnimationFrame(request);playing=false;draw(); }
function seek(t){pause();poster=false;chosen=null;setTime(t);draw();return state();}
function jump(key){
  const t=eventTime(trial,key);
  if(t===null)throw Error('This event did not occur in the selected trial.');
  seek(t);
  if(key==='contact' && trial.poses.frames[index].time_s<t-1e-8 && index<trial.poses.frames.length-1)index++;
  chosen=key;draw();return state();
}
function play(){
  if(playing)return;
  chosen=null;
  if(index===trial.poses.frames.length-1)setTime(0);
  else if(poster)setTime(Math.max(0,(eventTime(trial,'detect')??0)-1.2));
  poster=false;playing=true;clockStart=performance.now();timeStart=trial.poses.frames[index].time_s;
  const loop=now=>{
    setTime(timeStart+(now-clockStart)/1000);
    if(index===trial.poses.frames.length-1)playing=false;
    draw();if(playing)request=requestAnimationFrame(loop);
  };
  request=requestAnimationFrame(loop);
}
function camera(name){
  const cameras={crossing:[-76,26,1.10],overhead:[-90,80,1.04],route:[-53,54,1]};
  if(!Object.hasOwn(cameras,name))throw Error('Unknown camera');
  view=name;scene.camera=name==='route'?'route':'follow';[scene.azimuth,scene.elevation,scene.zoom]=cameras[name];
  for(const b of document.querySelectorAll('[data-camera]'))b.setAttribute('aria-pressed',String(b.dataset.camera===name));
  draw();return state();
}
function table() {
  field('summary').replaceChildren();
  for(const [name,run] of Object.entries(trials)){
    const row=document.createElement('tr');row.setAttribute('aria-current',String(selected===name));
    for(const value of [caseNames[name],formattedTime(eventTime(run,'detect')),formattedTime(eventTime(run,'stop')),
      eventTime(run,'overrun')!==null?'Crossed':'Maintained',eventTime(run,'contact')===null?'No report':'Tine / cart · '+run.events.contact.toFixed(3)+' s',labelOutcome(run.mission.outcome)]){
      const td=document.createElement('td');td.textContent=value;row.append(td);
    }
    field('summary').append(row);
  }
}
function select(name){
  if(!Object.hasOwn(trials,name))throw Error('Unknown obstacle trial.');
  cancelAnimationFrame(request);playing=false;selected=name;trial=trials[name];index=0;chosen=null;
  trial.plotMax=1;
  for(const row of trial.samples){
    const maximum=Math.max(row[trial.columns.indexOf('speed_mps')],row[trial.columns.indexOf('issued_target_mps')]);
    trial.plotMax=Math.max(trial.plotMax,Math.ceil(maximum*2)/2);
  }
  scene.model(trial,trial.poses);
  field('scrub').max=trial.samples.length-1;
  for(const b of document.querySelectorAll('[data-case]'))b.setAttribute('aria-pressed',String(b.dataset.case===name));
  field('events').replaceChildren();
  for(const key of [...orderedMarkers].sort((a,b)=>(eventTime(trial,a)??Infinity)-(eventTime(trial,b)??Infinity))){
    if(eventTime(trial,key)===null)continue;
    const b=document.createElement('button');b.type='button';b.dataset.event=key;b.textContent=markerNames[key];
    b.title=formattedTime(trial.events[key]);b.onclick=()=>jump(key);field('events').append(b);
  }
  field('scope').textContent='Gazebo models a 30 kg box secured to a 3 kg free pallet. The host uses simulated poses and a '+trial.mission.reveal_gap_m.toFixed(2)+' m visibility range. The QNX 8 guest computes speed and steering in lockstep. Speed replies pass through an 80 ms host queue. The chart uses simulation seconds. Cart footprint gap measures planar separation of projected body bounds. The cart’s reflective markings are painted on its measured body for this replay. An empty contact journal alone cannot establish separation.';
  field('run-id').textContent=trial.mission.run_id+' · '+trial.source_dir;
  if(downloadUrl)URL.revokeObjectURL(downloadUrl);
  downloadUrl=URL.createObjectURL(new Blob([JSON.stringify({case:name,mission:trial.mission,native:trial.receipt,
    source_sha256:trial.hashes,source_dir:trial.source_dir},null,2)+'\n'],{type:'application/json'}));
  field('download').href=downloadUrl;field('download').download='LoadWise-Crossing-'+name+'-evidence.json';
  table();
  const key=(name==='yield'&&eventTime(trial,'stop')!==null)?'stop':name==='late'&&eventTime(trial,'overrun')!==null?'overrun':eventTime(trial,'closest')!==null?'closest':null;
  if(key!==null){chosen=key;setTime(trial.events[key]);}
  poster=true;draw();return state();
}
field('play').onclick=()=>playing?pause():play();
field('scrub').oninput=e=>seek(trial.poses.frames[Number(e.target.value)].time_s);
field('plot').onclick=e=>{
  if(!trial)return;const rect=field('plot').getBoundingClientRect();
  const f=(e.clientX-rect.left-plotBox.left)/(rect.width-plotBox.left-plotBox.right);
  seek(Math.max(0,Math.min(1,f))*trial.poses.frames.at(-1).time_s);
};
for(const btn of document.querySelectorAll('[data-case]'))btn.onclick=()=>select(btn.dataset.case);
for(const btn of document.querySelectorAll('[data-camera]'))btn.onclick=()=>camera(btn.dataset.camera);
new ResizeObserver(()=>draw()).observe(field('scene'));
const ready=(async()=>{
  const bytes=Uint8Array.from(atob(field('data').textContent),c=>c.charCodeAt(0));
  trials=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
  select('yield');camera('crossing');return true;
})();
ready.catch(e=>{field('error').textContent=e.message;});
globalThis.crossingReplay={ready,state,select,seek,jump,play,pause,camera};
