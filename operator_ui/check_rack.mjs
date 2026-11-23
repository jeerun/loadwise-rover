// Test the delivered offline page against the original Gazebo and LW2 records.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir, mkdtemp, readFile, readdir, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {gunzipSync} from 'node:zlib';
import {until, withBrowser} from './chromium.mjs';

const [python, chromium, documentFile, out] = process.argv.slice(2);
if (!out) throw Error('Pass Python, Chromium, the standalone HTML file and the output directory.');
const root = fileURLToPath(new URL('../', import.meta.url));
const planDir = path.join(root, 'results/qnx_curved_replicates');
const profiles = ['low_centered', 'raised_centered', 'raised_offset'];
const policies = ['adaptive', 'conservative'];
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const parseJson = async file => JSON.parse(await readFile(file, 'utf8'));
const plan = await parseJson(path.join(planDir, 'plan.json'));

// These journals use only numeric fields and discrete identifiers; the packet
// field is space-delimited ASCII. Refuse a changed dialect instead of misreading it.
function records(csv) {
  assert.ok(!csv.includes('"'), 'Unexpected quoted field in evidence journal');
  const [head, ...rows] = csv.trimEnd().split(/\r?\n/);
  const columns = head.split(',');
  return rows.map(line => {
    const fields = line.split(',');
    assert.equal(fields.length, columns.length);
    return Object.fromEntries(columns.map((name, index) => [name, fields[index]]));
  });
}

const trials = new Map();
for (const entry of plan.order.filter(row => row.scenario === 'mission' && policies.includes(row.policy))) {
  const directory = path.resolve(planDir, entry.directory);
  const [csv, compressed, receipt] = await Promise.all([readFile(path.join(directory, 'trace.csv'), 'utf8'),
    readFile(path.join(directory, 'packets.csv.gz')), parseJson(path.join(directory, 'native.json'))]);
  const trace = records(csv);
  assert.equal(receipt.guest_identity.system, 'QNX');
  assert.equal(receipt.status, 'passed');
  assert.equal(receipt.run_id.startsWith('curve-'), true);
  assert.equal(receipt.policy, entry.policy);
  assert.equal(receipt.profile, entry.profile);
  assert.equal(receipt.wire_sha256, digest(compressed));
  const replies = new Map();
  for (const row of records(gunzipSync(compressed).toString('ascii'))) {
    const fields = row.datagram_ascii.split(' ');
    if (row.direction === 'rx' && fields[0] === 'LW2' && fields[1] === 'C') {
      assert.equal(fields[2], receipt.run_id);
      assert.equal(fields[16], entry.policy);
      // Command sequence numbers are local to this run.
      replies.set(Number(fields[3]), fields);
    }
  }
  assert.equal(trace.at(-1).complete, 'True');
  trials.set(`${entry.profile}/${entry.block}/${entry.policy}`, {trace, replies, run: receipt.run_id,
    trace_sha256: digest(csv), packets_sha256: digest(compressed)});
}
assert.equal(trials.size, 18);

function atTime(trace, seconds) {
  return trace.findLast(row => Number(row.time_s) <= seconds + 1e-9);
}

const joined = new Set();
function checkSample(displayed, trial, seconds) {
  const row = atTime(trial.trace, seconds);
  for (const key of ['time_s', 'x_m', 'y_m', 'speed_mps', 'target_mps', 'curvature_1pm', 'command_seq']) {
    assert.equal(displayed[key], Number(row[key]), `${trial.run} at ${seconds} s / ${key}`);
  }
  assert.equal(displayed.reason, row.reason);
  assert.equal(displayed.steer_reason, row.steer_reason);
  assert.equal(displayed.held, seconds > Number(trial.trace.at(-1).time_s) + 1e-9);
  assert.equal(displayed.command_source, Number(row.command_seq) > 0 && row.reason !== 'HOST_EXPIRED' ? 'QNX' : 'Host');
  if (displayed.command_seq > 0 && Number(row.lease_remaining_ms) > 0 && !row.reason.startsWith('HOST_')) {
    const wire = trial.replies.get(displayed.command_seq);
    assert.ok(wire, `Missing received command ${trial.run} #${displayed.command_seq}`);
    assert.equal(Number(wire[4]), Number(row.source_seq));
    assert.equal(Number(wire[8]), displayed.target_mps);
    assert.equal(wire[9], displayed.reason);
    assert.equal(Number(wire[11]), displayed.curvature_1pm);
    assert.equal(wire[15], displayed.steer_reason);
    joined.add(`${trial.run}/${displayed.command_seq}`);
  }
}

function budgetCounts(profile, budget) {
  return Object.fromEntries(policies.map(policy => {
    const times = [1, 2, 3].map(block => Number(trials.get(`${profile}/${block}/${policy}`).trace.at(-1).time_s));
    return [policy, {within: times.filter(t => t <= budget).length, total: times.length}];
  }));
}

const html = await readFile(documentFile);
const downloads = await mkdtemp(path.join(tmpdir(), 'loadwise-rack-evidence-'));
const testedPairs = [];
try {
  await mkdir(out, {recursive: true});
  await withBrowser(python, chromium, async ({origin, cdp, evaluate, click, info, exceptions}) => {
    const state = () => evaluate('window.rackReplay.state()');
    const resize = (width, height, mobile) => cdp('Emulation.setDeviceMetricsOverride', {width, height, mobile, deviceScaleFactor: 1});
    const selectProfile = profile => evaluate(`document.querySelector('[data-profile="${profile}"]').click(); true`);
    const change = (id, value, event) => evaluate(`{
      const input = document.getElementById(${JSON.stringify(id)});
      input.value = ${JSON.stringify(String(value))};
      input.dispatchEvent(new Event(${JSON.stringify(event)}, {bubbles:true}));
    } true`);
    const getVisibleText = id => evaluate(`document.getElementById(${JSON.stringify(id)}).innerText`);
    await cdp('Network.enable');
    await cdp('Network.setBlockedURLs', {urls: ['http://*', 'https://*', 'ws://*', 'wss://*']});
    await cdp('Network.emulateNetworkConditions', {offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0});
    await cdp('Browser.setDownloadBehavior', {behavior: 'allow', downloadPath: downloads});
    await resize(1440, 960, false);
    await cdp('Page.navigate', {url: pathToFileURL(path.resolve(documentFile)).href});
    await until(() => evaluate('Boolean(window.rackReplay)'), 'offline rack page', 15000);
    await evaluate('window.rackReplay.ready');
    assert.equal(await evaluate('location.protocol'), 'file:');
    assert.equal(await evaluate('navigator.onLine'), false);

    for (const profile of profiles) {
      await selectProfile(profile);
      for (const block of [1, 2, 3]) {
        await change('rack-block', block, 'change');
        const current = await state();
        assert.equal(current.profile, profile);
        assert.equal(current.block, block);
        const pair = Object.fromEntries(policies.map(policy => [policy, trials.get(`${profile}/${block}/${policy}`)]));
        const terminalTimes = policies.map(policy => Number(pair[policy].trace.at(-1).time_s));
        assert.equal(current.end_s, Math.max(...terminalTimes));
        for (const t of [0, 2.16, Math.min(...terminalTimes), Math.max(...terminalTimes)]) {
          await change('rack-scrub', t, 'input');
          const sample = await state();
          assert.ok(Math.abs(sample.time_s - t) < 1e-9);
          for (const policy of policies) {
            checkSample(sample[policy], pair[policy], t);
            assert.equal(await getVisibleText(policy+'-speed'), sample[policy].speed_mps.toFixed(2));
            const source = sample[policy].held ? 'Final sample' : sample[policy].command_source;
            assert.ok((await getVisibleText(policy+'-reason')).startsWith(source));
          }
        }
        testedPairs.push({profile, block, adaptive_s: terminalTimes[0], conservative_s: terminalTimes[1]});
      }
    }
    assert.ok(joined.size >= trials.size * 2, 'Expected independent wire joins in every trial');

    for (const limit of [6, 5, 4]) {
      await change('rack-budget', limit, 'input');
      for (const profile of profiles) {
        await selectProfile(profile);
        const s = await state();
        assert.equal(s.budget_s, limit);
        assert.deepEqual(s.budget_result, budgetCounts(profile, limit));
        assert.ok((await getVisibleText('rack-budget-result')).trim().length > 0);
      }
    }
    assert.equal(budgetCounts('raised_centered', 6).adaptive.within, 3);
    assert.equal(budgetCounts('raised_centered', 5.99).adaptive.within, 2);
    await selectProfile('raised_centered');
    await change('rack-budget', 5.99, 'input');
    assert.deepEqual((await state()).budget_result, budgetCounts('raised_centered', 5.99));
    await change('rack-budget', 0, 'input');
    assert.equal((await state()).budget_result, null);
    assert.equal(await evaluate('document.getElementById("rack-export").disabled'), true);

    await selectProfile('raised_offset');
    await change('rack-block', 3, 'change');
    await change('rack-scrub', 0, 'input');
    await click('rack-play');
    await until(async () => (await state()).time_s > 0.10, 'play advances real trace', 5000);
    await click('rack-play');
    assert.equal((await state()).playing, false);
    await change('rack-scrub', 2.16, 'input');
    const before = await state();
    await change('rack-budget', 6, 'input');
    const after = await state();
    assert.deepEqual(after.adaptive, before.adaptive);
    assert.deepEqual(after.conservative, before.conservative);

    await click('rack-export');
    const exportedFile = await until(async () => (await readdir(downloads)).find(name => name.endsWith('.json')),
      'downloaded evidence', 10000);
    const exported = await parseJson(path.join(downloads, exportedFile));
    assert.equal(exported.profile, 'raised_offset');
    assert.equal(exported.block, 3);
    assert.equal(exported.schema, 'loadwise-rack-decision-export/1');
    assert.equal(exported.budget_s, 6);
    assert.deepEqual(exported.budget_result, budgetCounts('raised_offset', 6));
    assert.deepEqual(exported.viewer_sample, after);
    for (const policy of policies) {
      const trial = trials.get(`raised_offset/3/${policy}`);
      const payload = exported.selection[policy];
      assert.equal(payload.run_id, trial.run);
      assert.equal(payload.hashes['trace.csv'], trial.trace_sha256);
      assert.equal(payload.hashes['packets.csv.gz'], trial.packets_sha256);
      assert.equal(payload.samples.length, trial.trace.length);
      assert.equal(payload.samples.at(-1)[exported.columns.indexOf('time_s')], Number(trial.trace.at(-1).time_s));
    }

    await selectProfile('low_centered');
    await change('rack-block', 1, 'change');
    await click('rack-turn');
    const firstTurn = Math.min(...policies.map(p => Number(trials.get(`low_centered/1/${p}`).trace.find(
      r => Number(r.command_seq) > 0 && r.reason === 'TURN').time_s)));
    assert.equal((await state()).time_s, firstTurn);
    await change('rack-scrub', 2.60, 'input');
    const shot = await cdp('Page.captureScreenshot', {format: 'png'});
    await writeFile(path.join(out, 'preview.png'), Buffer.from(shot.data, 'base64'), {flag: 'wx'});
    await resize(390, 844, true);
    assert.ok(await evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), 'mobile horizontal overflow');
    await selectProfile('raised_centered');
    await change('rack-block', 2, 'change');
    await change('rack-scrub', 2.16, 'input');
    checkSample((await state()).adaptive, trials.get('raised_centered/2/adaptive'), 2.16);
    await evaluate('document.querySelector("[data-view=side]").click()');
    assert.equal((await state()).view,'side');
    assert.deepEqual(await evaluate("performance.getEntriesByType('resource').map(r => r.name).filter(u => /^(https?|wss?):/.test(u))"), []);
    assert.deepEqual(exceptions, []);
    await cdp('Network.setBlockedURLs', {urls: []});
    await cdp('Network.emulateNetworkConditions', {offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1});
    await cdp('Page.navigate', {url: origin+'/rack'});
    await until(()=>evaluate('location.protocol === "http:" && Boolean(window.rackReplay)'), 'served rack page', 15000);
    await evaluate('window.rackReplay.ready');
    await selectProfile('raised_offset');await click('rack-turn');
    const served=await state();
    for(const p of policies)checkSample(served[p], trials.get(`raised_offset/1/${p}`), served.time_s);
    assert.deepEqual(exceptions, []);
    const result = {schema: 'loadwise-offline-rack-browser-check/1', utc: new Date().toISOString(), browser: info.product,
      html_sha256: digest(html), html_bytes: html.length, transport: 'Local file, browser offline, HTTP(S) and WebSocket blocked',
      compared_to: 'Original trace.csv and received LW2 C datagrams from packets.csv.gz indexed by run and command sequence',
      selected_pairs: testedPairs, unique_native_commands_checked: joined.size, budgets_s: [4, 5, 5.99, 6],
      mobile_width_css_px: 390, exported_block: exported.block, exported_profile: exported.profile, downloaded_file: exportedFile,
      exported_sha256:digest(await readFile(path.join(downloads,exportedFile))), served_route:'/rack', served_profile:served.profile,
      inspected_turn_s:firstTurn, rejected_invalid_zero_budget:true};
    await writeFile(path.join(out, 'browser.json'), JSON.stringify(result, null, 2) + '\n', {flag: 'wx'});
    console.log(`Verified ${testedPairs.length} matched pairs, ${joined.size} independent native command joins and the offline download.`);
  });
} finally {
  await rm(downloads, {recursive: true, force: true});
}
