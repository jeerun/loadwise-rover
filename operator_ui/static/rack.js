/* The two policies run in separate recorded worlds. Only their simulation clocks are shared here. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const names = {low_centered:'Low, centered', raised_centered:'Raised, centered', raised_offset:'Raised, offset'};
  const policies = ['adaptive','conservative'];
  const policyName = {adaptive:'Adaptive', conservative:'Fixed'};
  const color = {adaptive:'#72e1c5',conservative:'#ffc183'};
  const ink = {adaptive:'#08675b',conservative:'#885d31'};
  const ids = Object.keys(names);
  let data, col, profileId = ids[0], profile, pair, seconds = 0, duration, budget = 6;
  let view = 'front', playing = false, requestId = 0, anchor = 0, plotBounds;

  function node(tag, text, className) {
    const item = document.createElement(tag);
    if (text !== undefined) item.textContent = text;
    if (className) item.className = className;
    return item;
  }
  const fmt = number => Number(number).toFixed(2);
  function signed(number) { return (number > 0 ? '+' : number < 0 ? '−' : '') + fmt(Math.abs(number)); }
  function budgetText(number) { return String(number); }
  function policyKey(key) { return node('i', undefined, 'policy-key ' + (key === 'conservative' ? 'fixed' : '')); }

  function chooseSample(run, time) {
    const rows = run.samples;
    let lo = 0, hi = rows.length - 1;
    while (lo < hi) {
      const mid = Math.ceil((lo + hi) / 2);
      if (rows[mid][col.time_s] <= time + 1e-9) lo = mid;
      else hi = mid - 1;
    }
    return lo;
  }
  function reading(run) {
    const row = run.samples[chooseSample(run, seconds)];
    const result = Object.fromEntries(data.columns.map((name, index) => [name, row[index]]));
    return {...result, held: seconds > run.terminal_sim_s + 1e-9, run_id:run.run_id,
      command_source:result.command_seq > 0 && result.reason !== 'HOST_EXPIRED' ? 'QNX' : 'Host'};
  }
  function state() {
    if (!pair) return {ready:false};
    return {ready:true, profile:profileId, block:pair.block, time_s:seconds, end_s:duration,
      playing, view, budget_s:budget, budget_result:budget === null ? null : rackBudget.assess(profile,budget),
      direction:profile.direction, median_delta_s:profile.median_delta_s,
      adaptive:reading(pair.adaptive), conservative:reading(pair.conservative)};
  }
  function metadata(run) {
    const {samples, ...meta} = run;
    return meta;
  }
  function evidence() {
    if (budget === null) throw Error('Enter a valid delivery budget before exporting a decision.');
    const {pairs, nominal, ...configuration} = profile;
    return {schema:'loadwise-rack-decision-export/1', archive_schema:data.schema, profile:profileId, block:pair.block,
      budget_s:budget, budget_result:rackBudget.assess(profile,budget),
      scoring_rule:'Docked with terminal simulation time at or before the selected delivery budget.',
      clock:data.clock, columns:data.columns, geometry:data.geometry, route:data.route, provenance:data.provenance,
      configuration, direction:profile.direction, median_delta_s:profile.median_delta_s,
      pairs:pairs.map(p=>({block:p.block,delta_s:p.delta_s,adaptive:metadata(p.adaptive),conservative:metadata(p.conservative)})),
      selection:{adaptive:pair.adaptive,conservative:pair.conservative}, nominal_reference:metadata(nominal),
      viewer_sample:state(), scope:'One Gazebo route, three matched blocks per known cargo placement and one QNX guest.'};
  }
  function save() {
    const file = new Blob([JSON.stringify(evidence(),null,2)],{type:'application/json'});
    const url = URL.createObjectURL(file), link = node('a');
    link.href = url; link.download = `loadwise-${profileId}-block${pair.block}-${budgetText(budget)}s.json`;
    document.body.append(link); link.click(); link.remove(); setTimeout(()=>URL.revokeObjectURL(url),1000);
  }

  function context(id) {
    const canvas = $(id), box = canvas.getBoundingClientRect();
    if (box.width < 2 || box.height < 2) return null;
    const dpr = Math.min(devicePixelRatio || 1, 2);
    const width = Math.round(box.width*dpr), height = Math.round(box.height*dpr);
    if (canvas.width !== width || canvas.height !== height) {canvas.width = width; canvas.height = height;}
    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr,0,0,dpr,0,0); ctx.clearRect(0,0,box.width,box.height);
    ctx.lineJoin = 'round'; ctx.lineCap = 'round'; ctx.textBaseline = 'middle'; ctx.textAlign = 'left';
    ctx.font = '11px "Segoe UI", Arial, sans-serif';
    return {ctx,w:box.width,h:box.height};
  }
  function line(ctx, points, stroke, width=1, dash=[]) {
    if (!points.length) return;
    ctx.beginPath(); ctx.setLineDash(dash); ctx.strokeStyle=stroke; ctx.lineWidth=width;
    for(let i=0;i<points.length;i++) {const [x,y]=points[i]; if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);}
    ctx.stroke();ctx.setLineDash([]);
  }
  function text(ctx, str, x, y, fill, align='left') {
    ctx.fillStyle=fill;ctx.textAlign=align;ctx.fillText(str,x,y);ctx.textAlign='left';
  }
  function round(ctx,x,y,r,fill,stroke) {
    ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);
    if(fill){ctx.fillStyle=fill;ctx.fill();} if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=1;ctx.stroke();}
  }

  function geometry() {
    const box=context('rack-geometry'); if(!box)return;
    const {ctx,w,h}=box, g=data.geometry, front=view==='front', axis=front?1:0;
    const scale=Math.min((h-27)/1.18,(w-46)/1.05), originX=w*.46, floor=h-13;
    const x=v=>originX+v*scale, z=v=>floor-v*scale;
    for(let level=0;level<=1.0;level+=.25)line(ctx,[[6,z(level)],[w-4,z(level)]],'#e1e4d9');
    line(ctx,[[x(0),z(1.08)],[x(0),floor]],'#9aaca1',1,[3,4]);
    line(ctx,[[4,floor],[w-4,floor]],'#71867c');
    const rect=(cx,cz,dx,dz,fill,stroke)=>{
      ctx.fillStyle=fill;ctx.fillRect(x(cx-dx/2),z(cz+dz/2),dx*scale,dz*scale);
      ctx.strokeStyle=stroke;ctx.lineWidth=1;ctx.strokeRect(x(cx-dx/2),z(cz+dz/2),dx*scale,dz*scale);
    };
    const radius=g.wheel_radius_m,half=profile.support_half_m[axis];
    for(const sign of [-1,1]){
      round(ctx,x(sign*half),z(radius),radius*scale,'#29423f','#19332d');
      round(ctx,x(sign*half),z(radius),radius*scale*.42,'#9faea2','#465956');
    }
    rect(g.base_center_m[axis],g.base_center_m[2],g.base_dimensions_m[axis],g.base_dimensions_m[2],'#79a79e','#355953');
    const [cx,cz]=[profile.payload_center_m[axis],profile.payload_center_m[2]], width=profile.payload_dimensions_m[axis];
    line(ctx,[[x(cx),z(cz)],[x(cx),z(g.base_center_m[2])]],'#93a89c',1,[2,4]);
    rect(cx,cz,width,profile.payload_dimensions_m[2],'#ecb768','#88612e');
    ctx.fillStyle='#c98f48';ctx.fillRect(x(cx-width*.11),z(cz+profile.payload_dimensions_m[2]/2),width*.22*scale,profile.payload_dimensions_m[2]*scale);
    round(ctx,x(cx),z(cz),2.1,'#583e25');
    const dim=x(.49);line(ctx,[[dim,z(cz)],[dim,floor]],'#657f73');
    for(const yy of [z(cz),floor])line(ctx,[[dim-3,yy],[dim+3,yy]],'#657f73');
    if(w>215)text(ctx,fmt(cz)+' m',dim+5,(floor+z(cz))/2,'#354f46');
    const cm=profile.com_m,cmx=x(cm[axis]),cmy=z(cm[2]);
    round(ctx,cmx,cmy,3.5,'#fcfff5','#215d52');
    line(ctx,[[cmx-5,cmy],[cmx+5,cmy]],'#215d52');line(ctx,[[cmx,cmy-5],[cmx,cmy+5]],'#215d52');
    text(ctx,'Loaded COM '+fmt(cm[2])+' m',4,11,'#3f6054');
    if (front && cx!==0 && w>205) text(ctx,'Robot right',5,z(.65),'#4a6459');
  }

  function route() {
    const box=context('rack-route'); if(!box)return;
    const {ctx,w,h}=box, r=data.route;
    const endX=r.turn_start_m+r.radius_m, endY=r.radius_m+r.end_m-r.turn_end_m;
    const angle=w>h*1.5?.58:0,cs=Math.cos(angle),sn=Math.sin(angle);
    const rotate=(x,y)=>[cs*x+sn*y,sn*x-cs*y];
    const centers=[[0,0]];
    for(let k=0;k<=32;k++) {const a=Math.PI*k/64;centers.push([r.turn_start_m+r.radius_m*Math.sin(a),r.radius_m*(1-Math.cos(a))]);}
    centers.push([endX,endY]);const rotated=centers.map(p=>rotate(...p));
    const xs=rotated.map(p=>p[0]),ys=rotated.map(p=>p[1]);
    const minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys);
    const scale=Math.min((w-56)/(maxX-minX+.28),(h-42)/(maxY-minY+.32));
    const ox=(w-(minX+maxX)*scale)/2,oy=(h-(minY+maxY)*scale)/2;
    const project=(x,y)=>{const [rx,ry]=rotate(x,y);return [ox+rx*scale,oy+ry*scale];};
    for(let k=-22;k<=22;k++){
      line(ctx,[project(k,-22),project(k,22)],'#244143');line(ctx,[project(-22,k),project(22,k)],'#244143');
    }
    const path=centers.map(p=>project(...p));
    line(ctx,path,'#324c49',Math.max(7,scale*.36));line(ctx,path,'#82968a',1,[3,5]);
    line(ctx,[project(endX-.3,endY),project(endX+.3,endY)],'#d0ddcb',2);
    const dock=project(endX,endY), start=project(0,0);
    ctx.font='600 10px "Segoe UI", Arial, sans-serif';
    text(ctx,'DOCK',dock[0]-2,dock[1]-10,'#ccdbca','center');text(ctx,'START',start[0],start[1]+15,'#a6bcb1','center');
    for(const key of policies){
      const run=pair[key], end=chooseSample(run,seconds);
      const trail=run.samples.slice(0,end+1).map(row=>project(row[col.x_m],row[col.y_m]));
      line(ctx,trail,color[key],key==='adaptive'?2.4:1.8,key==='conservative'?[4,5]:[]);
    }
    // Concentric symbols preserve both policies when they occupy the same position.
    for(const key of ['conservative','adaptive']){
      const run=pair[key],row=run.samples[chooseSample(run,seconds)], [xx,yy]=project(row[col.x_m],row[col.y_m]);
      if(key==='conservative') {ctx.strokeStyle=color[key];ctx.lineWidth=2;ctx.setLineDash([3,1.5]);ctx.strokeRect(xx-6,yy-6,12,12);ctx.setLineDash([]);}
      else round(ctx,xx,yy,4,color[key],'#092e2c');
    }
    if(w>200){line(ctx,[[8,h-11],[8+scale,h-11]],'#91aa9e',1.5);text(ctx,'1 m',10,h-20,'#a9c0b5');}
  }

  function speedPlot() {
    const box=context('rack-speed'); if(!box)return;
    const {ctx,w,h}=box, left=24, right=w-11, top=10, bottom=h-19;
    const max=Math.max(1,Math.ceil(Math.max(...policies.map(key=>pair[key].peak_speed_mps))));
    const x=t=>left+t/duration*(right-left), y=v=>bottom-v/max*(bottom-top);
    plotBounds={left,right};ctx.font='10px "Segoe UI", Arial, sans-serif';
    for(let v=0;v<=max;v+=max/2){line(ctx,[[left,y(v)],[right,y(v)]],'#dce1d7');text(ctx,String(v),left-5,y(v),'#53645b','right');}
    for(let t=0;t<duration-.4;t+=2){text(ctx,t+' s',x(t),bottom+11,'#53645b','center');}
    text(ctx,fmt(duration)+' s',right,bottom+11,'#53645b','right');
    for(const key of policies){
      const rows=pair[key].samples;
      line(ctx,rows.map(row=>[x(row[col.time_s]),y(row[col.speed_mps])]),ink[key],2,key==='conservative'?[4,4]:[]);
    }
    line(ctx,[[x(seconds),top],[x(seconds),bottom]],'#4d655e',1,[2,3]);
    for(const key of policies){
      const run=pair[key];if(seconds>run.terminal_sim_s+1e-9)continue;
      const row=run.samples[chooseSample(run,seconds)];round(ctx,x(row[col.time_s]),y(row[col.speed_mps]),3,ink[key],'#fff');
    }
  }

  function gauges() {
    const host=$('rack-gauges');host.replaceChildren();
    for(const key of policies){
      const box=node('div',undefined,'gauge');
      const name=node('span',undefined,'policy-name');name.append(policyKey(key),policyName[key]);
      const speed=node('div',undefined,'gauge-number');const value=node('span');value.id=key+'-speed';
      speed.append(value,node('small',' m/s'));
      const target=node('p',undefined,'gauge-detail');target.id=key+'-target';
      const reason=node('p',undefined,'gauge-detail gauge-code');reason.id=key+'-reason';
      box.append(name,speed,target,reason);host.append(box);
    }
  }
  function draw() {
    route();speedPlot();$('rack-scrub').value=String(seconds);
    $('rack-scrub').setAttribute('aria-valuetext',fmt(seconds)+' simulated seconds');
    $('rack-time').textContent=fmt(seconds)+' s';$('rack-end').textContent=fmt(duration)+' s';
    for(const key of policies){
      const sample=reading(pair[key]);$(key+'-speed').textContent=fmt(sample.speed_mps);
      $(key+'-target').textContent='Target '+fmt(sample.target_mps)+' m/s';
      const reason=sample.held?'Final sample · '+fmt(sample.time_s)+' s':sample.command_source+' · '+sample.reason+' / '+sample.steer_reason;
      $(key+'-reason').textContent=reason;
      $(key+'-reason').title=sample.held?'Holding the last recorded observation.':'Speed / steering reasons; command sequence '+sample.command_seq;
    }
  }
  function pause() {
    playing=false;cancelAnimationFrame(requestId);$('rack-play').textContent='Play';
    $('rack-play').setAttribute('aria-label','Play synchronized replay');return state();
  }
  function seek(value) {
    if(!Number.isFinite(value))throw Error('Choose a finite simulation time.');
    pause(); seconds=Math.min(duration,Math.max(0,value));draw(); return state();
  }
  function start() {
    if(playing){pause();return;}
    if(seconds>=duration)seconds=0;
    anchor=performance.now()-seconds*1000;playing=true;
    $('rack-play').textContent='Pause';$('rack-play').setAttribute('aria-label','Pause synchronized replay');
    let last=-Infinity;
    function advance(now){
      if(!playing)return;
      if(now-last>=30 || now-anchor>=duration*1000){
        last=now;seconds=Math.min(duration,(now-anchor)/1000);draw();
        if(seconds>=duration){pause();return;}
      }
      requestId=requestAnimationFrame(advance);
    }
    requestId=requestAnimationFrame(advance);
  }
  function choosePair(number) {
    const next=profile.pairs.find(p=>p.block===number);
    if(!next)throw Error('The selected matched block is unavailable.');
    pair=next;duration=Math.max(...policies.map(key=>pair[key].terminal_sim_s));
    $('rack-block').value=String(number);$('rack-scrub').max=String(duration);
    sources();seek(0);
  }
  function chooseProfile(id) {
    const block=pair?.block??1;profileId=id;profile=data.profiles[id];
    for(const button of $('rack-profiles').querySelectorAll('button'))button.setAttribute('aria-pressed',String(button.dataset.profile===id));
    $('config-name').textContent=names[id];
    $('rack-height').textContent=fmt(profile.payload_center_m[2])+' m';
    const offset=profile.payload_center_m[1];$('rack-offset').textContent=offset ? fmt(Math.abs(offset))+' m '+(offset<0?'right':'left') : 'Centered';
    $('rack-mass').textContent=profile.mass_kg+' kg';
    $('rack-block').replaceChildren(...profile.pairs.map(p=>{
      const opt=node('option','Block '+p.block);opt.value=String(p.block);return opt;
    }));
    choosePair(block);geometry();budgetScores();
  }
  function sources() {
    const table=node('table'),header=node('tr');
    for(const label of ['Block','Fixed','Adaptive','Adaptive − fixed'])header.append(node('th',label));
    const thead=node('thead');thead.append(header);table.append(thead);
    const tbody=node('tbody');
    for(const p of profile.pairs){
      const row=node('tr',undefined,p.block===pair.block?'selected':undefined);
      row.append(node('td',String(p.block)));
      for(const key of ['conservative','adaptive']) row.append(node('td',p[key].outcome==='docked'?fmt(p[key].terminal_sim_s)+' s':p[key].outcome));
      row.append(node('td',Number.isFinite(p.delta_s)?signed(p.delta_s)+' s':'—'));tbody.append(row);
    }
    table.append(tbody);$('rack-pairs').replaceChildren(table);
    $('rack-ablation').textContent=`Separate nominal ablation, block 1: ${profile.nominal.outcome} at ${fmt(profile.nominal.terminal_sim_s)} s.`;
    const links=$('rack-sources'); links.replaceChildren();
    for(const key of policies){
      const run=pair[key], line=node('div',undefined,'source-row');
      line.append(node('strong',policyName[key]+' · '+run.run_id),node('code',run.source_dir),node('code','Trace SHA-256 '+run.hashes['trace.csv']));
      links.append(line);
    }
  }
  function budgetScores() {
    const input=$('rack-budget');
    budget=input.value.trim()!=='' && rackBudget.validate(input.valueAsNumber)?input.valueAsNumber:null;
    input.setAttribute('aria-invalid',String(budget===null));$('rack-export').disabled=budget===null;
    for(const id of ids){
      const button=$('rack-profiles').querySelector(`[data-profile="${id}"] .profile-score`);
      if(budget===null){button.textContent='Budget needed';continue;}
      const scores=rackBudget.assess(data.profiles[id],budget);
      button.textContent=`Adaptive ${scores.adaptive.within}/${scores.adaptive.total} · Fixed ${scores.conservative.within}/${scores.conservative.total}`;
      button.title='Recorded runs docked within budget';
    }
    const verdict=$('rack-verdict'), detail=$('rack-budget-result'), bars=$('rack-scores');bars.replaceChildren();
    if(budget===null){verdict.textContent='Enter a delivery budget';detail.textContent='Use a positive, finite number of simulated seconds.';return;}
    const scores=rackBudget.assess(profile,budget),a=scores.adaptive,c=scores.conservative;
    if(!a.within && !c.within)verdict.textContent='Neither policy met budget';
    else if(a.within===a.total && c.within===c.total)verdict.textContent='Both met budget in all '+a.total+' runs';
    else if(a.within===a.total)verdict.textContent='Adaptive met budget in all '+a.total+' runs';
    else if(c.within===c.total)verdict.textContent='Fixed met budget in all '+c.total+' runs';
    else verdict.textContent='Budget results vary by run';
    const judgment=profile.direction==='adaptive-faster'?`Adaptive docked ${fmt(-profile.median_delta_s)} s earlier at the median.`:
      profile.direction==='fixed-faster'?`Fixed docked ${fmt(profile.median_delta_s)} s earlier at the median.`:
      profile.direction==='mixed'?'Adaptive was quicker in some pairs and slower in another.':'Paired completion times show no consistent advantage.';
    detail.textContent=`Within ${budgetText(budget)} s: adaptive ${a.within}/${a.total}, fixed ${c.within}/${c.total}. ${judgment}`;
    for(const key of policies){
      const entry=scores[key], group=node('div',undefined,'score '+(key==='conservative'?'fixed':''));
      group.append(node('span',policyName[key])); const pips=node('span',undefined,'pips');
      pips.setAttribute('aria-hidden','true');
      for(const p of profile.pairs){
        const r=p[key],hit=r.outcome==='docked' && r.terminal_sim_s<=budget;
        const pip=node('i',undefined,hit?'hit':undefined);pip.title=`Block ${p.block} · ${fmt(r.terminal_sim_s)} s · ${r.outcome}`;pips.append(pip);
      }
      group.append(pips,node('strong',entry.within+'/'+entry.total));bars.append(group);
    }
  }
  function controls() {
    for(const id of ids){
      const button=node('button',undefined,'profile');button.type='button';button.dataset.profile=id;
      const icon=node('span',undefined,'profile-icon');icon.setAttribute('aria-hidden','true');
      const copy=node('span');copy.append(node('span',names[id],'profile-name'),node('span','','profile-score'));
      button.append(icon,copy);button.addEventListener('click',()=>chooseProfile(id));$('rack-profiles').append(button);
    }
    for(const button of document.querySelectorAll('[data-view]'))button.addEventListener('click',()=>{
      view=button.dataset.view;for(const b of document.querySelectorAll('[data-view]'))b.setAttribute('aria-pressed',String(b===button));geometry();
    });
    $('rack-export').addEventListener('click',save);
    $('rack-budget').addEventListener('input',budgetScores);
    $('rack-block').addEventListener('change',e=>choosePair(Number(e.target.value)));
    $('rack-scrub').addEventListener('input',e=>seek(Number(e.target.value)));
    $('rack-play').addEventListener('click',start);
    $('rack-turn').addEventListener('click',()=>{
      const first=policies.map(key=>pair[key].samples.find(row=>row[col.command_seq]>0 && row[col.reason]==='TURN'));
      const times=first.filter(Boolean).map(row=>row[col.time_s]);if(times.length)seek(Math.min(...times));
    });
    $('rack-speed').addEventListener('click',event=>{
      if(!plotBounds)return;
      const xx=event.clientX-$('rack-speed').getBoundingClientRect().left;
      seek(duration*(xx-plotBounds.left)/(plotBounds.right-plotBounds.left));
    });
    document.addEventListener('visibilitychange',()=>{if(document.hidden && playing)pause();});
    const observer=new ResizeObserver(()=>{if(pair){geometry();draw();}});
    for(const id of ['rack-geometry','rack-route','rack-speed'])observer.observe($(id));
  }
  async function init() {
    if(document.readyState==='loading')await new Promise(resolve=>document.addEventListener('DOMContentLoaded',resolve,{once:true}));
    try {
      if(window.RACK_DATA)data=window.RACK_DATA;
      else {
        const response=await fetch('/api/rack');
        if(!response.ok)throw Error('Rack records are unavailable.');
        data=await response.json();
      }
      if(data.schema!=='loadwise-rack-decision/1' || !data.geometry)throw Error('Unsupported rack record format.');
      col=Object.fromEntries(data.columns.map((name,i)=>[name,i]));
      controls();gauges();$('rack-notice').hidden=true;$('rack-workspace').hidden=false;
      chooseProfile(profileId);return true;
    } catch(error) {
      $('rack-workspace').hidden=true;$('rack-notice').hidden=false;$('rack-notice').textContent='Could not load the rack comparison. '+error.message;
      throw error;
    }
  }
  window.rackReplay={ready:init(),state,seek,pause,evidence};
})();
