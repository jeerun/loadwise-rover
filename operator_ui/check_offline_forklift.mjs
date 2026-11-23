// Verify the shipped file and its controls against both independent raw Gazebo journals.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile, writeFile} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {withBrowser, until} from './chromium.mjs';

const [python, chromium, html = 'submission/Forklift-Replay.html', output = 'results/forklift'] = process.argv.slice(2);
if (!chromium) throw Error('Pass the project Python and the desktop Chromium executable.');
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const traces = {};
for (const profile of ['low','high']) {
  const folder = path.resolve('results/forklift', 'qnx-' + profile);
  const mission = JSON.parse(await readFile(path.join(folder, 'mission.json')));
  const lines = (await readFile(path.join(folder, 'trace.csv'), 'utf8')).trimEnd().split(/\r?\n/);
  const fields = lines.shift().split(',');
  traces[profile] = {mission, rows: lines.map(line => Object.fromEntries(line.split(',').map((v,i) => [fields[i], v])))};
}
const seen = {};
await withBrowser(python, chromium, async ({cdp, evaluate, click, info, exceptions}) => {
  await cdp('Network.enable');
  await cdp('Network.setBlockedURLs', {urls:['http://*','https://*']});
  await cdp('Emulation.setDeviceMetricsOverride', {width:1360,height:780,deviceScaleFactor:1,mobile:false});
  await cdp('Page.navigate', {url:pathToFileURL(path.resolve(html)).href});
  await until(() => evaluate('Boolean(window.forkReplay)'), 'forklift module', 15000);
  await evaluate('window.forkReplay.ready');
  assert.equal(await evaluate('location.protocol'), 'file:');
  for (const profile of ['low','high']) {
    const {mission, rows} = traces[profile];
    await evaluate(`document.querySelector('[data-profile=${profile}]').click()`);
    let state = await evaluate('forkReplay.state()');
    assert.equal(state.run_id, mission.run_id);
    assert.equal(state.profile, profile);
    assert.equal(state.frame_count, rows.length);
    assert.match(state.producer, /^QNX 8\.0\.0/);
    await evaluate('forkReplay.seek(0)');
    assert.equal((await evaluate('forkReplay.state()')).drive_source, 'host-startup-hold');
    assert.equal(await evaluate("document.getElementById('drive').textContent"), 'Host startup drive hold');
    const markers = {};
    for (const event of ['insert','lift','carry','turn','dock']) {
      await evaluate(`document.querySelector('[data-event=${event}]').click()`);
      state = await evaluate('forkReplay.state()');
      const raw = rows[state.index];
      assert.equal(state.phase, event);
      assert.equal(state.time_s, Number(raw.time_s));
      assert.equal(state.carriage_m, Number(raw.fork_q_m));
      assert.equal(state.speed_mps, Number(raw.speed_mps));
      assert.equal(state.pallet_bottom_m, Number(raw.pallet_bottom_m));
      assert.equal(state.reason, raw.reason);
      assert.equal(state.drive_source, 'qnx-lockstep');
      markers[event] = {time_s:state.time_s, phase:state.phase};
    }
    assert.equal(state.time_s, mission.terminal.time_s);
    assert.ok(await evaluate("document.querySelector('#download').href.startsWith('blob:')"));
    await evaluate("document.querySelector('#scrub').value=30; document.querySelector('#scrub').dispatchEvent(new Event('input'))");
    assert.equal((await evaluate('forkReplay.state()')).index, 30);
    await click('play');
    await until(() => evaluate('forkReplay.state().index>32'), 'recorded playback');
    await click('play');
    assert.equal((await evaluate('forkReplay.state()')).playing, false);
    seen[profile] = {run_id:mission.run_id, markers, frames:rows.length, terminal_s:mission.terminal.time_s};
  }
  for (const view of ['route','detail','follow']) {
    await evaluate(`document.querySelector('[data-camera=${view}]').click()`);
    assert.equal((await evaluate('forkReplay.state()')).camera, view);
  }
  await evaluate("forkReplay.select('high'); forkReplay.jump('carry')");
  const screenshot = Buffer.from((await cdp('Page.captureScreenshot', {format:'png'})).data, 'base64');
  await writeFile(path.join(output, 'preview.png'), screenshot);
  await cdp('Emulation.setDeviceMetricsOverride', {width:390,height:820,deviceScaleFactor:1,mobile:true});
  assert.ok(await evaluate('document.documentElement.scrollWidth<=innerWidth+1'));
  const http = await evaluate("performance.getEntriesByType('resource').filter(e => /^https?:/.test(e.name)).length");
  assert.equal(http, 0); assert.deepEqual(exceptions, []);
  const result = {schema:'loadwise-offline-forklift-replay/1', browser:info.product, html_sha256:sha(await readFile(html)),
    screenshot_sha256:sha(screenshot), http_requests:http, origin:'file:', transport:'HTTP and HTTPS blocked',
    startup_hold_attributed_to_host:true, camera_modes:['route','detail','follow'], mobile_viewport_px:390,
    horizontal_overflow:false, trials:seen};
  await writeFile(path.join(output, 'browser.json'), JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify(result));
});
