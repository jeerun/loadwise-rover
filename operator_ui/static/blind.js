const byId = id => document.getElementById(id);
const keys = ['normal','limited'];
const names = {normal:'Normal approach',limited:'Limited approach'};
const labels = {zone:'Zone cap',detect:'Observed',reply:'QNX reply',brake:'Brake applied',overrun:'Reserve breach',contact:'Contact',stop:'Stopped',closest:'Closest',clear:'Clear',resume:'Resumed',dock:'Docked'};
const order = ['zone','detect','reply','brake','overrun','contact','stop','closest','clear','resume','dock'];
const mm = m => Math.round(m*1000);
let records, prediction=null, shown=false, time=0, limit=0, previewTime=0, camera='crossing', selected=null, playing=false, previous=0;
let resolveReady, rejectReady;
const ready = new Promise((resolve,reject)=>{resolveReady=resolve;rejectReady=reject;});
const canvases = Object.fromEntries(keys.map(k=>[k,byId(k+'-scene')]));
function indexAt(frames,t) {
  let low=0,high=frames.length-1;
  while(low<high){const mid=Math.ceil((low+high)/2);if(frames[mid][0]<=t+1e-8)low=mid;else high=mid-1;}
  return low;
}
function info(k) {
  const run=records.moving[k], i=indexAt(run.frames,time), [stamp,poses,values]=run.frames[i];
  const sample=Object.fromEntries(records.columns.map((v,j)=>[v,values[j]]));
  return {run_id:run.run_id,index:i,time_s:stamp,poses,...sample,ended:time>run.terminal_s+1e-8};
}
function world(p,v) {
  const [x,y,z,qx,qy,qz,qw]=p, [vx,vy,vz]=v;
  const tx=2*(qy*vz-qz*vy),ty=2*(qz*vx-qx*vz),tz=2*(qx*vy-qy*vx);
  return [x+vx+qw*tx+qy*tz-qz*ty,y+vy+qw*ty+qz*tx-qx*tz,z+vz+qw*tz+qx*ty-qy*tx];
}
function draw(k,s) {
  const canvas=canvases[k], ctx=canvas.getContext('2d'), rect=canvas.getBoundingClientRect(), w=rect.width,h=rect.height;
  const dpr=Math.min(2,window.devicePixelRatio||1);
  if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}
  ctx.setTransform(dpr,0,0,dpr,0,0);
  const {links,shapes,plan}=records, cart=s.poses[links.indexOf('cart')], cartBody=shapes.find(g=>g.name==='cart_body');
  const broad=camera==='route', scale=broad?Math.min(w/8.4,h/7.8):Math.min(w/4.45,h/2.23);
  const reference=records.moving.limited.frames, jointCart=reference[indexAt(reference,time)][1][links.indexOf('cart')];
  const cx=broad?3:2.82, cy=broad?1.65:jointCart[1]*.43, X=x=>w/2+(x-cx)*scale, Y=y=>h/2-(y-cy)*scale;
  const cartHalf=cartBody.size[1]/2,near=cart[0]-cartBody.size[0]/2;
  const stroke=(a,b,color,width=1,dash=[])=>{ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.stroke();ctx.setLineDash([]);};
  ctx.fillStyle='#173633';ctx.fillRect(0,0,w,h);
  const gx=Math.floor(cx-w/(2*scale)),gx2=Math.ceil(cx+w/(2*scale)),gy=Math.floor(cy-h/(2*scale)),gy2=Math.ceil(cy+h/(2*scale));
  for(let x=gx;x<=gx2;x+=.5)stroke([X(x),0],[X(x),h],Number.isInteger(x)?'#34524a':'#29443e');
  for(let y=gy;y<=gy2;y+=.5)stroke([0,Y(y)],[w,Y(y)],Number.isInteger(y)?'#34524a':'#29443e');
  if(k==='limited'){
    const lo=records.station_origin_m+plan.approach_zone.start_s_m,hi=records.station_origin_m+plan.approach_zone.end_s_m;
    ctx.fillStyle='#8ab99630';ctx.fillRect(X(lo),Y(.44),(hi-lo)*scale,.88*scale);
    for(const z of [lo,hi])stroke([X(z),Y(-.44)],[X(z),Y(.44)],'#84b492',1.5);
  }
  const frames=records.moving[k].frames, base=links.indexOf('base');
  ctx.beginPath();for(let i=0;i<=s.index;i+=3){const p=frames[i][1][base];if(i===0)ctx.moveTo(X(p[0]),Y(p[1]));else ctx.lineTo(X(p[0]),Y(p[1]));}
  ctx.strokeStyle='#8ec8a5';ctx.lineWidth=2;ctx.stroke();
  stroke([X(near-plan.reveal_gap_m),Y(-.55)],[X(near-plan.reveal_gap_m),Y(.55)],'#f8ca76',2,[3,4]);
  ctx.fillStyle='#e7785db3';ctx.fillRect(X(near-.12),Y(cart[1]+cartHalf),.12*scale,2*cartHalf*scale);
  const items=shapes.map(shape=>{
    const link=s.poses[links.indexOf(shape.link)], local=shape.pose, h2=shape.size?shape.size[2]/2:shape.radius;
    const point=(dx,dy,dz)=>world(link,[local[0]+dx,local[1]+dy,local[2]+dz]);
    return {shape,point,top:point(0,0,h2)[2]};
  }).sort((a,b)=>a.top-b.top);
  for(const {shape:g,point} of items){
    ctx.fillStyle='rgb('+g.color.map(c=>Math.round(255*Math.pow(c,.82))).join(',')+')';
    ctx.strokeStyle='#163831';ctx.lineWidth=1;
    if(g.shape==='sphere'){const p=point(0,0,0);ctx.beginPath();ctx.arc(X(p[0]),Y(p[1]),g.radius*scale,0,2*Math.PI);ctx.fill();ctx.stroke();continue;}
    const [dx,dy,dz]=g.size.map(t=>t/2),corner=(u,v)=>{const p=point(u*dx,v*dy,dz);return [X(p[0]),Y(p[1])];};
    const face=(pairs)=>{ctx.beginPath();pairs.forEach((p,i)=>{const at=corner(...p);if(i)ctx.lineTo(...at);else ctx.moveTo(...at);});ctx.closePath();ctx.fill();};
    face([[-1,-1],[1,-1],[1,1],[-1,1]]);ctx.stroke();
    if(g.name==='cargo'){
      for(const u of [-.54,.45]){ctx.fillStyle='#ffd685';face([[u,-1],[u+.14,-1],[u+.14,1],[u,1]]);}
    }
    if(g.name==='cart_body'){ctx.fillStyle='#f9e7c2';face([[-.82,-.78],[.82,-.78],[.82,-.63],[-.82,-.63]]);
      for(const u of [-.52,.04]){ctx.fillStyle='#f6ba76';face([[u,-.13],[u+.25,-.13],[u+.01,.26],[u-.24,.26]]);}
    }
  }
  if(!broad && shown && !s.ended && s.lateral_gap_m<=0 && s.front_gap_m>=-.001 && s.s_m<4.5){
    const x1=X(near-s.front_gap_m),x2=X(near),y=Y(.57);
    stroke([x1,y],[x2,y],'#f7f2d7',1.5);for(const x of [x1,x2])stroke([x,y-3],[x,y+3],'#f7f2d7',1);
  }
  if(!broad){
    const basePose=s.poses[base], anchor=Y(basePose[1]+.28), bx=X(basePose[0]);
    ctx.textAlign='center';ctx.font='600 10px Consolas,monospace';ctx.fillStyle='#e0eddd';
    if(bx>30&&bx<w-30&&anchor>22&&anchor<h-8)ctx.fillText('ROVER',bx,anchor-5);
    const cartY=Y(cart[1]+cartHalf),cartX=X(cart[0]);if(cartY>19)ctx.fillText('CART',cartX,cartY-6);
    ctx.textAlign='left';
  }
  ctx.font='11px Consolas,monospace';ctx.fillStyle='#dce9dc';ctx.fillText(broad?'ROUTE · TOP VIEW':'CROSSING · TOP VIEW',12,17);
  if(s.ended){const tag='Final recorded pose';ctx.fillStyle='#193b33e8';ctx.fillRect(9,24,120,18);ctx.fillStyle='#e9dec5';ctx.fillText(tag,12,37);}
  const bar=broad?1:.5, left=12,bottom=h-10;
  stroke([left,bottom],[left+bar*scale,bottom],'#e3f0df',2);ctx.fillStyle='#e3f0df';ctx.fillText(bar+' m',left,bottom-5);
}
function note(k,s) {
  if(!shown)return 'Forecast before the cart becomes visible.';
  const r=records.moving[k];
  if(selected?.policy===k) {
    const e=selected.event, at=r.events[e], descriptions={
      zone:'The mapped host planner caps its request before the cart is observed.',
      detect:'First observed occupied crossing at '+r.chronology.detected_speed_mps.toFixed(3)+' m/s.',
      reply:'QNX returns a lower speed for the occupied crossing.',
      brake:'The first crossing-brake target reaches the finite actuator.',
      overrun:'Front gap passes below the 120 mm reserve during lateral overlap.',
      contact:'Gazebo reports tine–cart solver contact. The pose is the next 20 ms sample.',
      stop:'Measured speed falls below the declared stop threshold.',
      closest:'Closest sampled separation during the encounter.',
      clear:'Five consecutive clear samples release the obstacle hold.',
      resume:'Measured speed exceeds 0.05 m/s after clearance.',
      dock:'The loaded rover completes its route.'};
    return at.toFixed(e==='contact'?3:2)+' s · '+descriptions[e];
  }
  if(s.ended)return 'Recording ended at '+r.terminal_s.toFixed(2)+' s. The last pose is held.';
  return k==='normal'?'Recorded outcome · tine–cart contact, mission incomplete.':'Recorded outcome · stopped, resumed and docked with the load.';
}
function render(){
  if(!records)return;
  byId('time').textContent=time.toFixed(2)+' s';byId('scrub').value=time;byId('play').textContent=playing?'Pause':'Play';
  for(const k of keys){
    const sample=info(k);draw(k,sample);
    byId(k+'-speed').textContent=sample.speed_mps.toFixed(2)+' m/s';byId(k+'-target').textContent=sample.target_mps.toFixed(2)+' m/s';
    const gap=sample.front_gap_m;
    byId(k+'-gap').textContent=sample.lateral_gap_m>0||sample.s_m>4.5?'No overlap':
      (gap>0 && gap<.001?'<1 mm':mm(gap)+' mm');
    byId(k+'-note').textContent=note(k,sample);
  }
}
function pause(){playing=false;previous=0;render();}
function seek(t){if(!shown||!Number.isFinite(Number(t)))return false;selected=null;time=Math.min(limit,Math.max(.02,Math.round(Number(t)*50)/50));eventsSelected();render();return true;}
function jump(e,k){
  if(!shown||!keys.includes(k)||!Object.hasOwn(records.moving[k].events,e))return false;
  pause();const t=records.moving[k].events[e],f=records.moving[k].frames;
  const i=f.findIndex(row=>row[0]>=t-1e-8);
  seek(f[i][0]);selected={event:e,policy:k,time_s:t};setCamera(e==='dock'?'route':'crossing');eventsSelected();render();return true;
}
function setCamera(v){if(!['route','crossing'].includes(v))return;camera=v;document.querySelectorAll('[data-camera]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.camera===v));render();}
function eventsSelected(){document.querySelectorAll('[data-event]').forEach(b=>{
  if(b.dataset.event===selected?.event&&b.dataset.k===selected?.policy)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current');
});}
function events(k){
  const el=byId(k+'-events');el.replaceChildren();
  if(!shown){const msg=document.createElement('span');msg.className='waiting';msg.textContent='Outcome hidden';el.append(msg);return;}
  for(const e of order){
    if(!Object.hasOwn(records.moving[k].events,e))continue;
    const b=document.createElement('button');b.textContent=labels[e];b.dataset.k=k;b.dataset.event=e;b.title=labels[e]+' · '+records.moving[k].events[e].toFixed(e==='contact'?3:2)+' s';b.onclick=()=>jump(e,k);el.append(b);
  }
}
function choose(k){if(!records||shown||!keys.includes(k))return false;prediction=k;
  document.querySelectorAll('[data-pick]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.pick===k));byId('reveal').disabled=false;return true;}
function reveal(){
  if(!prediction||shown)return false;shown=true;
  byId('question').textContent='You chose the '+(prediction==='normal'?'normal':'limited')+' approach.';
  byId('choice-copy').textContent='Compare the same cart schedule and the same 30 kg cargo on each recorded trajectory.';
  byId('reveal').hidden=true;byId('reset').hidden=false;byId('result').hidden=false;byId('play').disabled=false;byId('scrub').disabled=false;
  document.querySelectorAll('[data-pick]').forEach(b=>{b.disabled=true;});keys.forEach(events);
  return jump('contact','normal');
}
function reset(){
  pause();selected=null;shown=false;prediction=null;time=previewTime;setCamera('crossing');
  byId('question').textContent='Which approach would you release?';byId('choice-copy').textContent='Choose a policy before revealing both recorded missions.';
  document.querySelectorAll('[data-pick]').forEach(b=>{b.disabled=false;b.setAttribute('aria-pressed','false');});
  byId('reveal').hidden=false;byId('reveal').disabled=true;byId('play').disabled=true;byId('scrub').disabled=true;byId('reset').hidden=true;byId('result').hidden=true;
  keys.forEach(events);render();
}
function playback(stamp){
  if(!playing)return;
  if(previous){const dt=Math.min(.2,(stamp-previous)/1000);time=Math.min(limit,time+dt);}
  previous=stamp;render();if(time>=limit)pause();else requestAnimationFrame(playback);
}
function play(){if(!shown)return false;if(playing){pause();return true;}if(time>=limit)seek(.02);
  selected=null;eventsSelected();playing=true;previous=0;render();requestAnimationFrame(playback);return true;}
function state(){if(!records)return {ready:false};
  return {ready:true,shown,prediction,time_s:time,camera,playing,selected,...Object.fromEntries(keys.map(k=>[k,info(k)]))};}
window.blindCorner={ready,choose,reveal,seek,jump,state,play,pause,reset};
async function boot(){
  const bytes=Uint8Array.from(atob(byId('data').textContent.trim()),c=>c.charCodeAt(0));
  records=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
  const {moving:m,parked:p}=records;
  limit=Math.max(...keys.map(k=>m[k].terminal_s));previewTime=m.limited.events.zone-.02;
  byId('scrub').min=.02;byId('scrub').max=limit;
  byId('finding').textContent='Both runs observed the moving cart overlapping the loaded approach. Normal speed led to tine–cart contact at '+m.normal.events.contact.toFixed(3)+' s. The limited approach stopped with '+mm(m.limited.closest_overlap_m)+' mm minimum sampled clearance and docked at '+m.limited.terminal_s.toFixed(2)+' s.';
  byId('cost').textContent='+'+(p.limited.terminal_s-p.normal.terminal_s).toFixed(2)+' s';
  byId('cost-detail').textContent='Normal '+p.normal.terminal_s.toFixed(2)+' s · Limited '+p.limited.terminal_s.toFixed(2)+' s. Both docked with the load. The parked cart never overlapped either approach.';
  byId('scope').textContent='The host limits its mapped approach request before sensing the cart. Gazebo supplies the limited-range occupancy observation. QNX 8 governs the final speed and steering in lockstep. Times are Gazebo simulation seconds, with 2 ms physics and 20 ms pose samples. This comparison covers one selected crossing.';
  for(const traffic of ['moving','parked'])for(const k of keys){
    const r=records[traffic][k], li=document.createElement('li');
    li.textContent=traffic+' / '+names[k]+' · '+r.run_id+' · '+r.native_replies+' native replies';byId('ids').append(li);
  }
  const summaries=Object.fromEntries(['moving','parked'].map(t=>[t,Object.fromEntries(keys.map(k=>{
    const {frames,...summary}=records[t][k];return [k,summary];
  }))]));
  byId('export').href=URL.createObjectURL(new Blob([JSON.stringify({schema:records.schema,plan:records.plan,plan_sha256:records.plan_sha256,...summaries},null,2)],{type:'application/json'}));
  byId('export').download='loadwise-blind-corner-evidence.json';
  document.querySelectorAll('[data-pick]').forEach(b=>{b.onclick=()=>choose(b.dataset.pick);});
  document.querySelectorAll('[data-camera]').forEach(b=>{b.onclick=()=>setCamera(b.dataset.camera);});
  byId('reset').onclick=reset;byId('reveal').onclick=reveal;byId('play').onclick=play;byId('scrub').oninput=e=>{const t=Number(e.target.value);pause();seek(t);};
  new ResizeObserver(()=>render()).observe(document.querySelector('.pair'));reset();resolveReady(true);
}
boot().catch(error=>{byId('error').textContent='Unable to read the recorded experiment. '+error.message;rejectReady(error);});
