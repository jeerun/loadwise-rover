const el=id=>document.getElementById(id);
const SLOTS=['A','B'], modes=['host-2ms','qnx-2ms','host-1ms'];
const sources={'host-2ms':'Host C++ · 2 ms','qnx-2ms':'QNX guest · 2 ms','host-1ms':'Host C++ · 1 ms'};
const outcomes={
  contact:['Contact','Cart contact','risk','×'], reserve_breach:['Reserve','120 mm reserve breached','risk','!'],
  yielded:['Yield','Stopped during occupancy, then docked','yield','■'],
  passed_before_cart:['Rover first','Rover cleared before cart','pass','↗'],
  passed_after_cart:['Cart first','Cart cleared before rover','pass','↘'],
  moving_clearance:['Moving','Passed while moving','pass','→'],
  incomplete:['Unfinished','Delivery incomplete','risk','□'],unresolved:['Review','Encounter order unresolved','pass','?']
};
const events={zone_entry_s:'Zone entry',detected_s:'Observed',reply_s:'Brake reply',applied_brake_s:'At wheels',breach_s:'Reserve',contact_s:'Contact',
  stopped_s:'Stop',release_s:'Release',resumed_s:'Resume',docked_s:'Dock'};
const groups={A:'#214e6c',B:'#a3422d'};
const active={A:{},B:{}};
let data, lookup, mode='qnx-2ms',slot='A',clock=.02,maxTime=0,view='follow',selected=null,playing=false,last=0,drawToken=0;
let resolveReady,rejectReady;
const ready=new Promise((resolve,reject)=>{resolveReady=resolve;rejectReady=reject;});
const offset=n=>n===0?'0.0 s':(n>0?'+':'−')+Math.abs(n).toFixed(1)+' s';
const policyName=p=>p==='ordinary'?'Normal':'Mapped';
const modeOf=r=>r.backend==='qnx'?'qnx-2ms':(r.step_s<.0015?'host-1ms':'host-2ms');
const key=(m,o,p)=>[m,Number(o),p].join('|');
const run=id=>lookup.get(key(mode,active[id].offset,active[id].policy));
const getOutcome=key=>outcomes[key]||[key,key,'pass','·'];
const fNum=(n,d=2)=>Number.isFinite(n)?n.toFixed(d):'—';
const mm=n=>{const v=n*1000;return (v!==0&&Math.abs(v)<1?v.toFixed(3):Math.round(v))+' mm';};
const near=(a,b)=>Math.abs(a-b)<1e-7;

function sample(r,t) {
  const fs=r.frames;let l=0,h=fs.length-1;
  while(l<h){const mid=Math.ceil((l+h)/2);if(fs[mid][0]<=t+1e-7)l=mid;else h=mid-1;}
  const [stamp,poses,v]=fs[l];
  return {index:l,time_s:stamp,poses,values:Object.fromEntries(data.columns.map((n,i)=>[n,v[i]])),ended:t>r.terminal_s+.00001};
}
function point(p,v){
  const [x,y,z,qx,qy,qz,qw]=p, [a,b,c]=v,
    tx=2*(qy*c-qz*b),ty=2*(qz*a-qx*c),tz=2*(qx*b-qy*a);
  return [x+a+qw*tx+qy*tz-qz*ty,y+b+qw*ty+qz*tx-qx*tz,z+c+qw*tz+qx*ty-qy*tx];
}
function setup(canvas){
  const b=canvas.getBoundingClientRect(),ratio=Math.min(devicePixelRatio||1,2),w=b.width,h=b.height;
  const width=Math.round(w*ratio),height=Math.round(h*ratio);
  if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height;}
  const ctx=canvas.getContext('2d');ctx.setTransform(ratio,0,0,ratio,0,0);
  return {ctx,w,h};
}
const faces=[[0,1,3,2],[4,5,7,6],[0,1,5,4],[2,3,7,6],[0,2,6,4],[1,3,7,5]];
function drawing(id,s,r){
  const {ctx:c,w,h}=setup(el('stage-'+id));if(!w||!h)return;
  const base=s.poses[data.links.indexOf('base')],cart=s.poses[data.links.indexOf('cart')],close=view==='follow';
  const dist=Math.hypot(base[0]-cart[0],base[1]-cart[1]);
  const weight=dist<2.8?.45:Math.max(0,.45-(dist-2.8)*.32);
  const focus=close?[base[0]+.28+(cart[0]-base[0])*.6*weight,base[1]+(cart[1]-base[1])*weight,.28]:[3.2,1.35,.08];
  const scale=close?Math.min(w/2.75,h/1.77):Math.min(w/8.65,h/4.1);
  const project=p=>{const x=p[0]-focus[0],y=p[1]-focus[1],z=p[2]-focus[2];return [w*.50+scale*(.866*x+.5*y),h*.55+scale*(.26*x-.45*y-.85*z)];};
  const depth=p=>.425*p[0]-.736*p[1]+.52*p[2];
  function line(a,b,stroke,width=1,dash=[]){c.beginPath();c.moveTo(...a);c.lineTo(...b);c.strokeStyle=stroke;c.lineWidth=width;
    c.setLineDash(dash);c.stroke();c.setLineDash([]);}
  function polygon(pts,fill,border,width=.8){c.beginPath();pts.forEach((p,i)=>i?c.lineTo(...p):c.moveTo(...p));c.closePath();
    c.fillStyle=fill;c.fill();if(border){c.strokeStyle=border;c.lineWidth=width;c.stroke();}}
  const surface=(x0,y0,x1,y1,color)=>polygon([[x0,y0,0],[x1,y0,0],[x1,y1,0],[x0,y1,0]].map(project),color);
  const floor=(a,b,stroke,width=1,dash=[])=>line(project([...a,.001]),project([...b,.001]),stroke,width,dash);
  c.fillStyle='#ebeae0';c.fillRect(0,0,w,h);
  // Measured route, guide rail and a ground grid give both experiments a common drawing scale.
  for(let n=-8;n<=14;n+=.5){const col=Number.isInteger(n)?'#cbd0c3':'#dcdfd3';floor([n,-8],[n,12],col,.65);floor([-8,n],[14,n],col,.65);}
  const [turn,radius,finishY]=data.route;
  const route=[[0,0],[turn,0]];
  for(let i=1;i<=24;i++){const a=Math.PI*i/48;route.push([turn+radius*Math.sin(a),radius*(1-Math.cos(a))]);}
  route.push([turn+radius,finishY]);for(let i=1;i<route.length;i++)floor(route[i-1],route[i],'#939e8e',1.1,[5,4]);
  floor([turn+radius-.4,finishY],[turn+radius+.4,finishY],'#3b5050',2);
  surface(3.8-.11,-1.38,3.8+.11,1.42,'#d8dbcf');
  for(const dx of [-.1,.1])floor([3.8+dx,-1.38],[3.8+dx,1.42],'#9ca596',.9);
  if(r.policy==='zoned'){for(const x of [.61+.95,.61+4.00])floor([x,-.40],[x,.40],'#596e66',1.6,[3,2]);}
  const tr=r.frames, baseIndex=data.links.indexOf('base');
  for(let i=8;i<=s.index;i+=8){floor(tr[i-8][1][baseIndex].slice(0,2),tr[i][1][baseIndex].slice(0,2),groups[id],1.4);}
  function projected(link,shape,a,b,d){const p=shape.pose;return point(link,[p[0]+a,p[1]+b,p[2]+d]);}
  const objects=[];
  for(const shape of data.shapes){
    const lp=s.poses[data.links.indexOf(shape.link)], center=projected(lp,shape,0,0,0);
    if(shape.shape==='sphere'){
      const [x,y]=project(center),rr=shape.radius*scale;
      objects.push({z:depth(center)+rr/scale*.2,paint:()=>{c.beginPath();c.arc(x,y,Math.max(.3,rr),0,Math.PI*2);c.fillStyle='#37403e';c.fill();
        c.strokeStyle='#212d2a';c.lineWidth=.7;c.stroke();c.beginPath();c.ellipse(x+rr*.21,y+rr*.06,rr*.36,rr*.5,-.25,0,2*Math.PI);c.fillStyle='#737c74';c.fill();}});
      continue;
    }
    const [hx,hy,hz]=shape.size.map(x=>x/2),corners=[];
    for(const z of [-hz,hz])for(const y of [-hy,hy])for(const x of [-hx,hx])corners.push(projected(lp,shape,x,y,z));
    // Only visible faces help keep the fork tip, pallet hatch and both clearances legible at phone scale.
    const colors=shape.name==='cart_body'?['#ae4a31','#dc744b','#ae4a31','#aa4f31','#cd6745','#a5432e']:
      shape.name==='cargo'?['#b58b2d','#f0c665','#d9a445','#cc9841','#d5a23c','#bd8629']:
      shape.name.includes('pallet')||shape.name.includes('runner')?['#8c714d','#b39569','#9d825a','#ae9069','#b99a6c','#947754']:
      shape.link==='fork'?['#65716c','#a5ad98','#78877c','#738073','#77887c','#657a70']:
      ['#475c61','#889fa0','#586f74','#61787b','#5e7477','#4c656c'];
    for(let f=0;f<faces.length;f++){
      if(f===0)continue;
      const vi=faces[f],pts=vi.map(i=>project(corners[i]));
      const signed=(pts[1][0]-pts[0][0])*(pts[2][1]-pts[0][1])-(pts[1][1]-pts[0][1])*(pts[2][0]-pts[0][0]);
      // Face arrays 0/3/4 have reversed winding relative to 1/2/5.
      if((f===3||f===4)?signed<=0:signed>=0)continue;
      const z=vi.reduce((total,i)=>total+depth(corners[i]),0)/vi.length;
      objects.push({z,paint:()=>{polygon(pts,colors[f],'#48504c',close?.65:.48);
        if(f!==1)return;
        const band=(u0,v0,u1,v1,col)=>polygon([[u0,v0],[u1,v0],[u1,v1],[u0,v1]].map(([x,y])=>project(projected(lp,shape,x*hx,y*hy,hz))),col);
        if(shape.name==='cargo'){band(-.65,-1,-.51,1,'#796443');band(.49,-1,.63,1,'#796443');band(-1,-.05,1,.025,'#d6a751');}
        if(shape.name==='cart_body'){band(-.76,.55,.76,.65,'#f3d6a0');band(-.74,-.65,-.58,.28,'#f3d6a0');band(-.25,-.65,-.09,.28,'#f3d6a0');}
      }});
    }
  }
  objects.sort((a,b)=>a.z-b.z).forEach(o=>o.paint());
  const at=project([base[0],base[1],.98]),ct=project([cart[0],cart[1],.98]);
  c.font='10px Consolas, monospace';c.fillStyle='#3f4944';c.textAlign='center';
  if(close&&w>230){if(at[0]>28&&at[0]<w-25&&at[1]>20)c.fillText('FORKLIFT',at[0],at[1]);
    if(ct[0]>22&&ct[0]<w-22&&ct[1]>21&&Math.hypot(at[0]-ct[0],at[1]-ct[1])>40)c.fillText('CART',ct[0],ct[1]);}
  const p=close?.5:1, bar=scale*p,x=11,y=h-12;c.textAlign='left';
  line([x,y],[x+bar,y],'#4b564e',1.5);for(const xx of [x,x+bar])line([xx,y-3],[xx,y+2],'#4b564e',1);
  c.fillStyle='#3c4843';c.fillText(p+' m',x,y-5);
}
function signal(a,b) {
  const {ctx:c,w,h}=setup(el('signal'));if(!w||!h)return;
  c.clearRect(0,0,w,h);const lx=32,rx=w-12,t=7,bot=h-15;
  const sx=x=>lx+(rx-lx)*x/maxTime,sy=y=>bot-(bot-t)*y/1.0;
  c.font='10px Consolas,monospace';c.textAlign='right';
  for(const y of [0,.5,1]){c.fillStyle='#59635e';c.fillText(String(y),lx-4,sy(y)+3);c.strokeStyle='#cdd0c8';c.lineWidth=.8;c.beginPath();c.moveTo(lx,sy(y));c.lineTo(rx,sy(y));c.stroke();}
  c.textAlign='center';for(let x=0;x<=maxTime;x+=5){c.fillText(String(x),sx(x),h-2);}
  const speed=data.columns.indexOf('speed_mps');
  for(const [id,r] of [['A',a],['B',b]]){
    c.beginPath();for(let i=0;i<r.frames.length;i+=2){const [ts,,v]=r.frames[i];i?c.lineTo(sx(ts),sy(v[speed])):c.moveTo(sx(ts),sy(v[speed]));}
    c.lineWidth=1.8;c.strokeStyle=groups[id];c.setLineDash(id==='B'?[5,3]:[]);c.stroke();c.setLineDash([]);
  }
  c.strokeStyle='#343a36';c.lineWidth=1;c.beginPath();c.moveTo(sx(clock),t);c.lineTo(sx(clock),bot+2);c.stroke();
}
function state(){
  if(!data)return {ready:false};
  const snapshot=id=>({run_id:run(id).run_id,offset_s:active[id].offset,policy:active[id].policy,classification:run(id).classification,...sample(run(id),clock)});
  return {ready:true,slot,mode,view,time_s:clock,playing,selected,A:snapshot('A'),B:snapshot('B')};
}
function render(){
  if(!data)return;
  el('clock').textContent=clock.toFixed(2)+' s';el('time').value=clock;el('play').textContent=playing?'Ⅱ Pause':'▶ Play';
  for(const id of SLOTS){
    const r=run(id),s=sample(r,clock),v=s.values;drawing(id,s,r);
    el('speed-'+id).textContent=v.speed_mps.toFixed(2)+' m/s';
    el('target-'+id).textContent=v.target_mps.toFixed(2)+' m/s';
    el('gap-'+id).textContent=v.lateral_gap_m>0||v.s_m>=4.5?'—':mm(v.front_gap_m);
    el('stamp-'+id).textContent=(selected?.side===id?events[selected.event]+' '+selected.time_s.toFixed(selected.event==='contact_s'?3:2)+' · ':'')+
      (s.ended?'Final frame · ':'')+s.time_s.toFixed(2)+' s';
  }
  signal(run('A'),run('B'));
}
function note(text){el('message').textContent=text||'';}
function pause(){playing=false;last=0;cancelAnimationFrame(drawToken);if(data)el('play').textContent='▶ Play';}
function seek(t){if(!Number.isFinite(t))return false;clock=Math.max(.02,Math.min(maxTime,Math.round(t*50)/50));render();return true;}
function tick(stamp){if(!playing)return;if(last)clock=Math.min(maxTime,clock+Math.min(.2,(stamp-last)/1000));last=stamp;
  render();if(clock>=maxTime)pause();else drawToken=requestAnimationFrame(tick);}
function play(){if(playing){pause();return;}if(clock>=maxTime)clock=.02;playing=true;last=0;drawToken=requestAnimationFrame(tick);}
function pickSlot(id){if(!SLOTS.includes(id))return false;slot=id;el('slot-copy').textContent='Replay '+id;
  document.querySelectorAll('[data-slot]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.slot===id)));return true;}
function camera(name){if(!['follow','route'].includes(name))return false;view=name;
  document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===name)));render();return true;}
function marker(){document.querySelectorAll('[data-event]').forEach(b=>{if(selected&&selected.side===b.dataset.id&&selected.event===b.dataset.event)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current');});}
function jump(id,event){
  if(!SLOTS.includes(id))return false;const r=run(id),t=r.events[event];
  if(!Number.isFinite(t))return false;
  pause();selected={side:id,event,time_s:t};const q=Math.ceil((t-1e-8)*50)/50;
  seek(q);marker();const bodies=event==='contact_s'?r.contacts.filter(x=>near(x.sim_s,t)).map(x=>x.links.join(' × ')).join(', '):'';
  note(id+' · '+events[event]+' at '+t.toFixed(event==='contact_s'?3:2)+' s. Displayed sample '+sample(r,clock).time_s.toFixed(2)+' s.'+(bodies?' '+bodies:''));return true;
}
function evidence(){
  const record=id=>{const r=run(id);const {frames,...summary}=r;return {...summary,
    displayed_sample_s:sample(r,clock).time_s};};
  return {schema:'loadwise-timing-comparison/1',plan_sha256:data.plan_sha256,report_sha256:data.report_sha256,
    simulation_clock_s:clock,mode,selected_witness:selected,A:record('A'),B:record('B')};
}
function save(){const url=URL.createObjectURL(new Blob([JSON.stringify(evidence(),null,2)+'\n'],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='loadwise-cart-comparison.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);}
function trialsTable(){
  const body=el('grid').tBodies[0];body.replaceChildren();
  for(const n of data.offsets){const row=body.insertRow(),th=document.createElement('th');th.scope='row';th.textContent=offset(n);row.append(th);
    for(const p of ['ordinary','zoned']){const r=lookup.get(key('host-2ms',n,p)),[short,title,kind,icon]=getOutcome(r.classification);
      const b=document.createElement('button');b.type='button';b.dataset.offset=n;b.dataset.policy=p;
      b.setAttribute('aria-label',offset(n)+', '+policyName(p)+', '+title);b.title=b.getAttribute('aria-label');
      const mark=document.createElement('b');mark.className=kind;mark.textContent=icon;mark.setAttribute('aria-hidden','true');
      const word=document.createElement('span');word.className='kind '+kind;word.textContent=short;
      b.append(mark,word);b.onclick=()=>choose(slot,n,p);row.insertCell().append(b);
    }}
}
function sync(){
  pause();selected=null;note('');
  const allowed=modes.filter(m=>SLOTS.every(id=>lookup.has(key(m,active[id].offset,active[id].policy))));
  if(!allowed.includes(mode))mode='host-2ms';
  const select=el('source');select.replaceChildren();
  for(const m of modes){const op=document.createElement('option');op.value=m;op.textContent=sources[m];op.disabled=!allowed.includes(m);select.append(op);}
  select.value=mode;el('source-note').textContent=allowed.length===1?'Guest and 1 ms runs are available at '+data.selected.map(offset).join(' and ')+'.':
    'This pair also has independent guest and finer-step runs.';
  document.querySelectorAll('#grid button').forEach(b=>{const ids=SLOTS.filter(id=>active[id].offset===Number(b.dataset.offset)&&active[id].policy===b.dataset.policy);
    b.querySelector('.tag')?.remove();if(ids.length){b.dataset.mark=ids.join('');const tag=document.createElement('span');tag.className='tag '+(ids[0]==='B'?'b':'');tag.textContent=ids.join('/');b.append(tag);}
    else delete b.dataset.mark;
    b.classList.toggle('validated',data.selected.includes(Number(b.dataset.offset)));
  });
  const ledger=el('witness');ledger.replaceChildren();const ids=[];
  for(const id of SLOTS){const r=run(id),summary=getOutcome(r.classification);
    el('title-'+id).textContent=offset(r.offset_s)+' / '+policyName(r.policy);
    el('meta-'+id).textContent=sources[mode];el('result-'+id).textContent=summary[1];el('result-'+id).className=summary[2];
    const cell=document.createElement('div');cell.className='witness-unit';cell.dataset.side=id;
    const title=document.createElement('div');title.className='witness-title';const letter=document.createElement('span');letter.className='letter';letter.textContent=id;
    const gap=r.min_approach_gap_m===null?'No sampled approach overlap':'Closest approach '+mm(r.min_approach_gap_m);
    title.append(letter,document.createTextNode(gap+' · '+(r.docked?'Docked ':'Ended ')+r.terminal_s.toFixed(2)+' s'));cell.append(title);
    const actions=document.createElement('div');actions.className='witness-actions';
    const available=Object.entries(r.events).filter(([e,t])=>Object.hasOwn(events,e)&&Number.isFinite(t)).sort((a,b)=>a[1]-b[1]);
    for(const [event,t] of available){const btn=document.createElement('button');btn.type='button';btn.dataset.id=id;btn.dataset.event=event;
      btn.textContent=events[event]+' '+t.toFixed(event==='contact_s'?3:2);btn.onclick=()=>jump(id,event);actions.append(btn);}
    cell.append(actions);ledger.append(cell);
    ids.push(id+' / '+r.folder+' / '+r.run_id+(r.native_reply_count?' / '+r.native_reply_count+' guest replies':''));
  }
  maxTime=Math.max(...SLOTS.map(id=>run(id).terminal_s));el('time').max=maxTime;el('ids').textContent=ids.join('  •  ');seek(clock);
}
function choose(id,n,p){if(!SLOTS.includes(id)||!lookup.has(key('host-2ms',n,p)))return false;
  const prior=mode;active[id]={offset:Number(n),policy:p};sync();
  if(mode!==prior)note('Showing the 2 ms host grid. This offset has no '+sources[prior]+' recording.');return true;}
function source(m){if(!modes.includes(m)||!SLOTS.every(id=>lookup.has(key(m,active[id].offset,active[id].policy))))return false;
  mode=m;sync();return true;}
window.timingBench={ready,state,choose,pickSlot,source,camera,jump,seek,play,pause,evidence};
async function boot(){
  const bytes=Uint8Array.from(atob(el('records').textContent.trim()),c=>c.charCodeAt(0));
  data=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
  lookup=new Map(data.runs.map(r=>[key(modeOf(r),r.offset_s,r.policy),r]));
  const [a,b]=data.selected;const candidates=['ordinary','zoned'].map(p=>{
    const left=lookup.get(key('qnx-2ms',a,p)),right=lookup.get(key('qnx-2ms',b,p));
    const diff=left.classification!==right.classification;
    return {p,score:(diff?4:0)+(diff&&[left,right].some(r=>r.classification==='contact')?2:0)+(p==='ordinary'?0.1:0)};});
  const initial=candidates.sort((a,b)=>b.score-a.score)[0].p;
  active.A={offset:a,policy:initial};active.B={offset:b,policy:initial};
  el('reference').textContent=data.runs.find(r=>r.offset_s===0).cart_start_s.toFixed(2);
  trialsTable();sync();
  const witness=['contact_s','breach_s','stopped_s','detected_s'].flatMap(e=>SLOTS.map(id=>[id,e])).find(([id,e])=>Number.isFinite(run(id).events[e]));
  if(witness)jump(...witness);else seek(9.8);
  const reversal=data.offsets.find(n=>{
    const a=lookup.get(key('host-2ms',n,'ordinary')),b=lookup.get(key('host-2ms',n,'zoned'));
    return a.docked && a.classification!=='contact' && b.classification==='contact' && Number.isFinite(b.events.contact_s);
  });
  if(reversal!==undefined){
    const button=el('late-case');button.hidden=false;button.textContent='Compare both approaches at '+offset(reversal)+' ↗';
    button.onclick=()=>{active.A={offset:reversal,policy:'ordinary'};active.B={offset:reversal,policy:'zoned'};mode='host-2ms';
      sync();jump('B','contact_s');if(matchMedia('(max-width:760px)').matches)document.querySelector('.recordings').scrollIntoView({block:'start'});};
  }
  document.querySelectorAll('[data-slot]').forEach(b=>b.onclick=()=>pickSlot(b.dataset.slot));
  document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>camera(b.dataset.view));
  el('source').onchange=e=>source(e.target.value);el('play').disabled=false;el('play').onclick=play;
  el('export').disabled=false;el('export').onclick=save;
  const scrub=t=>{pause();selected=null;marker();note('');seek(t);};el('time').oninput=e=>scrub(Number(e.target.value));
  el('back').onclick=()=>scrub(clock-.02);el('next').onclick=()=>scrub(clock+.02);
  new ResizeObserver(render).observe(el('signal'));resolveReady(true);
}
boot().catch(error=>{el('message').textContent='Could not open this recording. '+error.message;rejectReady(error);});
