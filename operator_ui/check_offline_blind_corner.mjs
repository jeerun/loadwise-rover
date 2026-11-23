// Verify predictions and recorded poses in the shipped, disconnected browser artifact.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,mkdtemp,readFile,readdir,rm,writeFile} from 'node:fs/promises';
import {gunzipSync} from 'node:zlib';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {until,withBrowser} from './chromium.mjs';

const [python,chrome,html='submission/Blind-Corner.html',out='results/blind-corner']=process.argv.slice(2);
if(!chrome)throw Error('Pass Python, Chrome, optional HTML path and output directory.');
const hash=b=>createHash('sha256').update(b).digest('hex');
const root='results/blind-corner', audit=JSON.parse(await readFile(path.join(root,'audit.json'),'utf8'));
const arrivals={}, parked={}, records={};
for(const [k,v] of Object.entries({normal:'ordinary',limited:'zoned'})){
  for(const [traffic,prefix] of [['moving','blind'],['parked','clear']]){
    const dir=path.join(root,'qnx-'+prefix+'-'+v), mission=JSON.parse(await readFile(path.join(dir,'mission.json'),'utf8'));
    if(traffic==='parked'){parked[k]=mission;continue;}
    const poses=JSON.parse(gunzipSync(await readFile(path.join(dir,'poses.json.gz'))));
    const csv=(await readFile(path.join(dir,'trace.csv'),'utf8')).trim().split(/\r?\n/);
    const columns=csv.shift().split(','), rows=csv.map(line=>Object.fromEntries(line.split(',').map((x,i)=>[columns[i],x])));
    records[k]={mission,poses,rows,stats:audit.runs[path.basename(dir)]};
  }
}
const downloads=await mkdtemp(path.join(tmpdir(),'loadwise-blind-export-'));
try{
  await withBrowser(python,chrome,async({cdp,evaluate,click,info,exceptions})=>{
    await cdp('Network.enable');await cdp('Network.setBlockedURLs',{urls:['http://*','https://*','ws://*','wss://*']});
    await cdp('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await cdp('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
    const viewport=(width,height,mobile)=>cdp('Emulation.setDeviceMetricsOverride',{width,height,mobile,deviceScaleFactor:1});
    await viewport(1360,780,false);await cdp('Page.navigate',{url:pathToFileURL(path.resolve(html)).href});
    await until(()=>evaluate('Boolean(window.blindCorner)'), 'challenge API',10000);
    await evaluate('blindCorner.ready');assert.equal(await evaluate('navigator.onLine'),false);
    assert.equal(await evaluate('document.getElementById("result").hidden && !blindCorner.reveal() && !blindCorner.seek(21)'),true);
    await evaluate("document.querySelector('[data-pick=normal]').focus()");
    async function key(name,code,which){
      for(const type of ['rawKeyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,key:name,code,windowsVirtualKeyCode:which});
    }
    await key(' ','Space',32);assert.equal((await evaluate('blindCorner.state()')).prediction,'normal');
    await click('reveal');assert.equal((await evaluate('blindCorner.state()')).selected.event,'contact');
    for(const [policy,{mission,stats,poses,rows}] of Object.entries(records)){
      const events=Object.fromEntries(Object.entries(mission.events).filter(([,v])=>v!==null));
      if(policy==='limited')events.zone=stats.mapped_approach.first_zone_s;
      if(mission.contacts.contacts.length)events.contact=Math.min(...mission.contacts.contacts.map(v=>v.sim_s));
      events.reply=Number(rows[stats.command_check.first_brake_reply_tick].time_s);
      for(const [event,at] of Object.entries(events)){
        const selector='[data-k="'+policy+'"][data-event="'+event+'"]';
        await evaluate('document.querySelector('+JSON.stringify(selector)+').click()');
        const state=await evaluate('blindCorner.state()'), observed=state[policy], row=rows[observed.index];
        assert.ok(Math.abs(state.selected.time_s-at)<1e-7);assert.equal(state.selected.event,event);
        assert.ok(observed.time_s>=at-1e-8 && observed.time_s<at+.020001);
        for(const f of ['speed_mps','front_gap_m','target_mps','issued_target_mps'])assert.equal(observed[f],Number(row[f]));
        assert.deepEqual(observed.poses,poses.frames[observed.index].poses);
        assert.equal(await evaluate('document.getElementById('+JSON.stringify(policy+'-speed')+').textContent'),Number(row.speed_mps).toFixed(2)+' m/s');
        if(event==='dock')assert.ok(state.normal.ended);
      }
      arrivals[policy]={run_id:mission.run_id,events,terminal_s:mission.terminal.time_s,
        overlap_samples:stats.encounter.samples_inside_range_and_overlap,minimum_gap_m:stats.closest_longitudinal_gap_while_overlapping_m};
    }
    assert.equal(await evaluate("document.getElementById('cost').textContent"),'+'+(parked.limited.terminal.time_s-parked.normal.terminal.time_s).toFixed(2)+' s');
    await evaluate("blindCorner.jump('stop','limited');document.getElementById('scrub').focus()");
    const prev=(await evaluate('blindCorner.state()')).limited.index;
    await key('ArrowRight','ArrowRight',39);
    assert.equal((await evaluate('blindCorner.state()')).limited.index,prev+1);
    await click('play');await until(async()=>(await evaluate('blindCorner.state()')).limited.index>prev+4,'advancing replay',3000);
    await click('play');assert.equal((await evaluate('blindCorner.state()')).playing,false);
    await evaluate("document.querySelector('details').open=true;document.getElementById('export').click()");
    const name=await until(async()=>(await readdir(downloads)).find(x=>x.endsWith('.json')),'downloaded challenge evidence',5000);
    const proof=JSON.parse(await readFile(path.join(downloads,name),'utf8'));
    for(const k of Object.keys(records)){
      assert.equal(proof.moving[k].run_id,records[k].mission.run_id);assert.equal(proof.parked[k].run_id,parked[k].run_id);
      assert.equal(proof.moving[k].artifact_sha256['trace.csv'],records[k].mission.artifact_sha256['trace.csv']);
    }
    await evaluate("document.querySelector('details').open=false;blindCorner.jump('contact','normal');document.activeElement.blur();window.scrollTo(0,0);true");
    const image=Buffer.from((await cdp('Page.captureScreenshot',{format:'png'})).data,'base64');
    await viewport(390,844,true);await evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))');
    assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'));
    await evaluate("document.getElementById('reset').click();document.querySelector('[data-pick=limited]').click();document.getElementById('reveal').click()");
    assert.equal((await evaluate('blindCorner.state()')).prediction,'limited');
    await evaluate("document.querySelector('[data-k=limited][data-event=stop]').click()");
    assert.equal((await evaluate('blindCorner.state()')).selected.event,'stop');
    const requests=await evaluate("performance.getEntriesByType('resource').filter(x=>/^https?:/.test(x.name)).length");
    assert.equal(requests,0);assert.deepEqual(exceptions,[]);
    await mkdir(out,{recursive:true});await writeFile(path.join(out,'preview.png'),image);
    const receipt={schema:'loadwise-blind-corner-browser/1',browser:info.product,html_sha256:hash(await readFile(html)),
      screenshot_sha256:hash(image),http_requests:requests,mobile_viewport_px:390,horizontal_overflow:false,
      matched_poses_and_commands_at_every_event:true,keyboard_prediction_and_scrub:true,both_predictions:true,
      outcome_locked_before_reveal:true,late_sample_hold:true,summary_export_verified:true,runs:arrivals,
      parked_cost_s:Number((parked.limited.terminal.time_s-parked.normal.terminal.time_s).toFixed(2))};
    await writeFile(path.join(out,'browser.json'),JSON.stringify(receipt,null,2)+'\n');console.log(JSON.stringify(receipt,null,2));
  });
}finally{await rm(downloads,{recursive:true,force:true});}
