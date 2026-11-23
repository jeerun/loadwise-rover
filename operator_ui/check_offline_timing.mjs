// Exercise the shipped file without network access, then compare both mobile and desktop displays with the runs.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile,writeFile,readdir,mkdtemp,mkdir,rm} from 'node:fs/promises';
import {gunzipSync} from 'node:zlib';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {withBrowser,until} from './chromium.mjs';

const [python,chrome,html='submission/Crossing-Timing.html',out='results/timing-sweep']=process.argv.slice(2);
if(!chrome)throw Error('Pass Python, Chrome, optional exhibit path and output directory.');
const root='results/timing-sweep';
const report=JSON.parse(await readFile(path.join(root,'report.json'),'utf8'));
const records=Object.values(report.runs), downloads=await mkdtemp(path.join(tmpdir(),'loadwise-timing-download-'));
const hash=b=>createHash('sha256').update(b).digest('hex'), close=(a,b,tol=5.1e-7)=>Math.abs(a-b)<=tol;
const tested={};
try{
  await withBrowser(python,chrome,async({cdp,evaluate,info,exceptions,click})=>{
    await cdp('Network.enable');await cdp('Network.setBlockedURLs',{urls:['http://*','https://*','ws://*','wss://*']});
    await cdp('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await cdp('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
    const viewport=(width,height,mobile)=>cdp('Emulation.setDeviceMetricsOverride',{width,height,mobile,deviceScaleFactor:1});
    await viewport(1440,900,false);await cdp('Page.navigate',{url:pathToFileURL(path.resolve(html)).href});
    await until(()=>evaluate('Boolean(window.timingBench)'),'timing API',15000);await evaluate('timingBench.ready');
    const initial=await evaluate('timingBench.state()');
    assert.deepEqual([initial.A.offset_s,initial.B.offset_s],report.selected_offsets_s);
    assert.equal(initial.A.policy,initial.B.policy);assert.equal(initial.mode,'qnx-2ms');
    assert.equal(await evaluate('navigator.onLine'),false);
    assert.equal(await evaluate('document.querySelectorAll("#grid button").length'),14);
    await click('play');await until(async()=>(await evaluate('timingBench.state()')).A.index>initial.A.index+2,'initial playback',3500);await click('play');
    const key=async(key,code,which)=>{for(const type of ['rawKeyDown','keyUp'])await cdp('Input.dispatchKeyEvent',{type,key,code,windowsVirtualKeyCode:which});};
    for(const row of records){
      const mode=(row.backend==='qnx'?'qnx-2ms':row.step_s<.0015?'host-1ms':'host-2ms');
      assert.ok(await evaluate('timingBench.choose("A",'+row.offset_s+','+JSON.stringify(row.policy)+')'));
      assert.ok(await evaluate('timingBench.choose("B",'+row.offset_s+','+JSON.stringify(row.policy)+')'));
      assert.ok(await evaluate('timingBench.source('+JSON.stringify(mode)+')'));
      const folder=path.join(root,row.folder), mission=JSON.parse(await readFile(path.join(folder,'mission.json'),'utf8'));
      const poses=JSON.parse(gunzipSync(await readFile(path.join(folder,'poses.json.gz'))));
      const csv=(await readFile(path.join(folder,'trace.csv'),'utf8')).trim().split(/\r?\n/);
      const hdr=csv.shift().split(',');
      let checked=0;
      for(const [event,t] of Object.entries(row.events)){
        if(!Number.isFinite(t))continue;
        const selector='[data-id=A][data-event='+event+']';
        if(!await evaluate('Boolean(document.querySelector('+JSON.stringify(selector)+'))'))continue;
        await evaluate('document.querySelector('+JSON.stringify(selector)+').click()');
        const state=await evaluate('timingBench.state()'),snap=state.A;
        assert.equal(snap.run_id,row.run_id);assert.equal(snap.classification,row.classification);
        assert.ok(close(state.selected.time_s,t));assert.ok(snap.time_s>=t-1e-7 && snap.time_s<t+.020001);
        const original=poses.frames[snap.index];assert.ok(close(original.time_s,snap.time_s));
        for(let l=0;l<original.poses.length;l++)for(let k=0;k<7;k++)assert.ok(close(snap.poses[l][k],original.poses[l][k]));
        const values=csv[snap.index].split(',');
        for(const k of ['target_mps','speed_mps','issued_target_mps','lateral_gap_m','front_gap_m']){
          assert.ok(close(snap.values[k],Number(values[hdr.indexOf(k)])),row.run_id+' '+k);
        }
        checked++;
      }
      assert.ok(checked>0);tested[row.run_id]={folder:row.folder,checked_events:checked,poses_sha256:mission.artifact_sha256['poses.json.gz']};
    }
    for(const id of ['A','B'])await evaluate('timingBench.choose('+JSON.stringify(id)+','+initial[id].offset_s+','+JSON.stringify(initial[id].policy)+')');
    await evaluate('timingBench.source("qnx-2ms");timingBench.seek('+initial.time_s+');true');
    await evaluate('document.getElementById("time").focus()');await key('ArrowRight','ArrowRight',39);
    assert.ok(close((await evaluate('timingBench.state()')).time_s-initial.time_s,.02));
    if(initial.selected)await evaluate('timingBench.jump('+JSON.stringify(initial.selected.side)+','+JSON.stringify(initial.selected.event)+')');
    else await evaluate('timingBench.seek('+initial.time_s+')');
    await evaluate('document.activeElement.blur();true');
    const noScroll=()=>evaluate('document.documentElement.scrollWidth <= innerWidth+1');
    assert.ok(await noScroll());
    const screen=async()=>Buffer.from((await cdp('Page.captureScreenshot',{format:'png'})).data,'base64');
    const desktop=await screen();
    await click('export');
    const filename=await until(async()=>(await readdir(downloads)).find(n=>n.endsWith('.json')),'JSON download',5000);
    const exported=JSON.parse(await readFile(path.join(downloads,filename),'utf8'));
    for(const id of ['A','B']){
      const row=records.find(r=>r.run_id===initial[id].run_id);
      assert.equal(exported[id].run_id,row.run_id);assert.equal(exported[id].artifact_sha256['poses.json.gz'],row.poses_sha256);
      assert.equal(exported[id].native_reply_count,row.native_reply_count);
      assert.equal(exported[id].events.contact_s,row.events.contact_s);
      assert.equal(exported[id].min_approach_gap_m,row.min_approach_gap_m);
    }
    await viewport(390,844,true);await evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))');
    assert.ok(await noScroll());
    const mobile=await screen();
    await evaluate('document.querySelector("[data-slot=B]").click();document.querySelector("#grid [data-offset=\\\"5\\\"][data-policy=zoned]").click();true');
    const secondary=await evaluate('timingBench.state()');assert.equal(secondary.B.offset_s,5);assert.equal(secondary.B.policy,'zoned');
    assert.equal(secondary.mode,'host-2ms');assert.equal(secondary.A.offset_s,initial.A.offset_s);
    assert.equal(await evaluate('timingBench.source("qnx-2ms")'),false);
    await click('late-case');
    const reversal=await evaluate('timingBench.state()');assert.equal(reversal.A.offset_s,5);
    assert.equal(reversal.A.classification,'passed_before_cart');assert.equal(reversal.B.classification,'contact');
    assert.ok(close(reversal.selected.time_s,14.904));assert.equal(reversal.B.policy,'zoned');assert.equal(reversal.mode,'host-2ms');
    await evaluate('document.querySelector("[data-view=route]").click();true');assert.equal((await evaluate('timingBench.state()')).view,'route');
    const requests=await evaluate("performance.getEntriesByType('resource').filter(x=>/^https?:/.test(x.name)).length");
    assert.equal(requests,0);assert.deepEqual(exceptions,[]);
    await mkdir(out,{recursive:true});await writeFile(path.join(out,'preview.png'),desktop);await writeFile(path.join(out,'mobile.png'),mobile);
    const receipt={schema:'loadwise-timing-browser/1',browser:info.product,html_sha256:hash(await readFile(html)),
      screenshot_sha256:hash(desktop),mobile_sha256:hash(mobile),mobile_viewport_px:390,horizontal_overflow:false,
      native_opening_pair:[initial.A.run_id,initial.B.run_id],opening_sim_s:initial.time_s,http_requests:requests,
      keyboard_scrub:true,export_matched:true,source_switch_checked:true,late_cart_reversal:true,grid_choices:14,runs:tested};
    await writeFile(path.join(out,'browser.json'),JSON.stringify(receipt,null,2)+'\n');
    console.log('Offline comparison passed. '+records.length+' runs, '+Object.values(tested).reduce((n,r)=>n+r.checked_events,0)+' witnesses. '+receipt.html_sha256);
  });
}finally{await rm(downloads,{recursive:true,force:true});}
