// Exercise the downloaded artifact with the network disabled against the source traces.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,mkdtemp,readFile,readdir,rm,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {withBrowser,until} from './chromium.mjs';

const [python,chrome,html='submission/Aisle-Crossing.html',out='results/crossing',variant='cart']=process.argv.slice(2);
assert.ok(['cart','shuttle'].includes(variant));
if(!chrome)throw Error('Pass project Python, Chrome, optional HTML and output directory.');
const digest=b=>createHash('sha256').update(b).digest('hex');
const source={};
for(const scenario of (variant==='shuttle'?['yield','late']:['clear','yield','late'])){
  const dir=variant==='shuttle'?path.join('results/shuttle-crossing','qnx-'+scenario+'-2ms'):path.join('results/crossing','qnx-'+scenario);
  const mission=JSON.parse(await readFile(path.join(dir,'mission.json'),'utf8'));
  const lines=(await readFile(path.join(dir,'trace.csv'),'utf8')).trim().split(/\r?\n/);
  const fields=lines.shift().split(',');
  const rows=lines.map(line=>Object.fromEntries(line.split(',').map((v,i)=>[fields[i],v])));
  source[scenario]={mission,rows};
}
const downloads=await mkdtemp(path.join(tmpdir(),'loadwise-crossing-export-'));
try{
  await withBrowser(python,chrome,async({cdp,evaluate,click,info,exceptions})=>{
    await cdp('Network.enable');
    await cdp('Network.setBlockedURLs',{urls:['http://*','https://*','ws://*','wss://*']});
    await cdp('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await cdp('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
    await cdp('Emulation.setDeviceMetricsOverride',{width:1360,height:780,deviceScaleFactor:1,mobile:false});
    await cdp('Page.navigate',{url:pathToFileURL(path.resolve(html)).href});
    await until(()=>evaluate('Boolean(window.crossingReplay)'), 'crossing API',10000);
    await evaluate('window.crossingReplay.ready.then(()=>true)');
    assert.equal(await evaluate('navigator.onLine'),false);
    if(variant==='shuttle'){
      await until(()=>evaluate('!!window.shuttleWarehouse?.painted'),'same-sample WebGL renderer',30000);
      await evaluate("document.getElementById('diagram-mode').click()");
      assert.equal(await evaluate('shuttleWarehouse.displayed'),false);
      await evaluate("document.getElementById('warehouse-mode').click()");
      assert.equal(await evaluate('shuttleWarehouse.displayed'),true);
    }
    const cases={};
    for(const [scenario,{mission,rows}] of Object.entries(source)){
      await evaluate(`document.querySelector('[data-case=${scenario}]').click()`);
      const result=await evaluate('crossingReplay.state()');
      assert.equal(result.run_id,mission.run_id);
      assert.equal(result.case,scenario);
      const times={...mission.events};
      const reply=rows.find(row=>row.hold==='True' && ['DOCK','INFEASIBLE'].includes(row.issued_reason) &&
        Number(row.issued_target_mps)<Number(row.nominal_mps)-.005);
      times.reply=reply?Number(reply.time_s):null;
      times.contact=mission.contacts.contacts.length?Math.min(...mission.contacts.contacts.map(c=>c.sim_s)):null;
      const seen={};
      for(const [event,at] of Object.entries(times)){
        const selector=JSON.stringify('[data-event="'+event+'"]');
        if(at===null){
          assert.equal(await evaluate(`document.querySelector(${selector})===null`),true);
          continue;
        }
        await evaluate(`document.querySelector(${selector}).click()`);
        const state=await evaluate('crossingReplay.state()');
        assert.equal(state.selected_event_s,at);
        if(event==='contact'){
          assert.ok(state.time_s>=at-1e-9 && state.time_s-at<.020001);
          assert.ok((await evaluate("document.getElementById('event-copy').textContent")).includes(at.toFixed(3)));
        }else assert.equal(state.time_s,at);
        const raw=rows[state.index];
        for(const key of ['time_s','speed_mps','target_mps','issued_target_mps','front_gap_m','gap_m','pallet_bottom_m'])
          assert.equal(state[key],Number(raw[key]),scenario+'/'+event+'/'+key);
        assert.equal(state.issued_reason,raw.issued_reason);
        assert.equal(state.selected_event,event);
        if(variant==='shuttle'){
          const seen=await until(()=>evaluate("shuttleWarehouse.painted?.run===crossingReplay.state().run_id&&shuttleWarehouse.painted?.frame===crossingReplay.state().index&&shuttleWarehouse.painted"),
            'warehouse render at '+scenario+'/'+event,5000);
          assert.ok(Math.abs(seen.time_s-state.time_s)<2e-5&&seen.triangles>1000&&seen.links===8);
        }
        assert.equal(await evaluate("document.getElementById('pallet').textContent"),String(Math.round(1000*Number(raw.pallet_bottom_m))));
        seen[event]=at;
      }
      cases[scenario]={run_id:mission.run_id,outcome:mission.outcome,markers:seen};
    }
    await evaluate("document.querySelector('[data-case=yield]').focus()");
    for(const type of ['rawKeyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,key:' ',code:'Space',windowsVirtualKeyCode:32});
    assert.equal((await evaluate('crossingReplay.state()')).case,'yield');
    await evaluate("document.querySelector('[data-event=stop]').click();document.getElementById('scrub').focus()");
    const prev=(await evaluate('crossingReplay.state()')).index;
    for(const type of ['keyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,key:'ArrowRight',code:'ArrowRight',windowsVirtualKeyCode:39});
    assert.equal((await evaluate('crossingReplay.state()')).index,prev+1);
    await click('play');await until(async()=>(await evaluate('crossingReplay.state()')).index>prev+4,'real-time playback',3000);
    await click('play');assert.equal((await evaluate('crossingReplay.state()')).playing,false);
    for(const camera of ['overhead','route','crossing']){
      await evaluate(`document.querySelector('[data-camera=${camera}]').click()`);
      assert.equal((await evaluate('crossingReplay.state()')).camera,camera);
    }
    await evaluate("document.querySelector('[data-event=stop]').click()");
    await click('download');
    const filename=await until(async()=>(await readdir(downloads)).find(n=>n.endsWith('.json')),'downloaded evidence',5000);
    const evidence=JSON.parse(await readFile(path.join(downloads,filename),'utf8'));
    assert.equal(evidence.case,'yield');
    assert.equal(evidence.mission.run_id,source.yield.mission.run_id);
    assert.equal(evidence.source_sha256['trace.csv'],source.yield.mission.artifact_sha256['trace.csv']);
    await evaluate('document.activeElement.blur();true');
    const captureState=variant==='shuttle'?await until(()=>evaluate('shuttleWarehouse.painted?.run===crossingReplay.state().run_id&&shuttleWarehouse.painted.frame===crossingReplay.state().index&&shuttleWarehouse.painted'),
      'warehouse screenshot synchronization',5000):null;
    const screenshot=Buffer.from((await cdp('Page.captureScreenshot',{format:'png'})).data,'base64');
    const extraShots={};
    if(variant==='shuttle'){
      async function still(name,state){
        const bytes=Buffer.from((await cdp('Page.captureScreenshot',{format:'jpeg',quality:88})).data,'base64');
        const filename=name+'.jpg';
        await mkdir(out,{recursive:true});await writeFile(path.join(out,filename),bytes);
        extraShots[name]={file:filename,sha256:digest(bytes),run:state.run_id,time_s:state.time_s,frame:state.index};
      }
      await evaluate("document.getElementById('diagram-mode').click()");
      await still('diagram',await evaluate('crossingReplay.state()'));
      await evaluate("document.getElementById('warehouse-mode').click();crossingReplay.select('late');crossingReplay.jump('contact')");
      await until(()=>evaluate('shuttleWarehouse.painted?.run===crossingReplay.state().run_id&&shuttleWarehouse.painted.frame===crossingReplay.state().index'),
        'late contact camera',5000);
      await still('late-contact',await evaluate('crossingReplay.state()'));
    }
    await cdp('Emulation.setDeviceMetricsOverride',{width:390,height:844,mobile:true,deviceScaleFactor:1});
    await evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))');
    assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'));
    await evaluate("document.querySelector('[data-case=late]').click();document.querySelector('[data-event=overrun]').click()");
    assert.equal((await evaluate('crossingReplay.state()')).selected_event,'overrun');
    const requests=await evaluate("performance.getEntriesByType('resource').filter(x=>/^https?:/.test(x.name)).length");
    assert.equal(requests,0);assert.deepEqual(exceptions,[]);
    await mkdir(out,{recursive:true});
    await writeFile(path.join(out,'preview.png'),screenshot);
    const receipt={schema:'loadwise-offline-crossing-browser/1',browser:info.product,
      html_sha256:digest(await readFile(html)),screenshot_sha256:digest(screenshot),http_requests:requests,
      mobile_viewport_px:390,horizontal_overflow:false,keyboard_selector_and_scrub:true,
      exported_run_id:evidence.mission.run_id,cases};
    if(variant==='shuttle'){receipt.warehouse=captureState;receipt.additional_views=extraShots;}
    await writeFile(path.join(out,'browser.json'),JSON.stringify(receipt,null,2)+'\n');
    console.log(JSON.stringify(receipt,null,2));
  });
}finally{
  await rm(downloads,{recursive:true,force:true});
}
