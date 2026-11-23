const element = id => document.getElementById(id);
const scene = new RobotScene(element('scene'));
const descriptions = {
  settle: ['Settling', 'The free pallet rests on three floor runners while the rover settles.'],
  insert: ['Inserting tines', 'The rover drives its two tines into the open pallet pockets.'],
  lift: ['Lifting the pallet', 'The carriage applies finite force while the drive holds the pickup position.'],
  carry: ['Carrying the load', 'The secured box and pallet ride together on the tines under contact forces.'],
  turn: ['Loaded turn', 'The wheels steer through the left turn with the free pallet supported on the tines.'],
  approach: ['Dock approach', 'The drive slows the loaded rover on the final straight.'],
  dock: ['Docked', 'The rover has reached the docking zone with the pallet still above the floor.']
};
let records, record, height, index = 0, playing = false, poster = true, request = 0;
let downloadUrl, startClock, startSim, ready;

function phaseName() {
  const row = record.samples[index];
  if (index === record.samples.length - 1) return 'dock';
  if (row[0] !== 'carry' || row[1] < record.route.turn_start_m - pickupX()) return row[0];
  return row[1] <= record.route.turn_end_m - pickupX() ? 'turn' : 'approach';
}
function pickupX() { return record.route.turn_start_m - record.loaded_turn_start_m; }

function state() {
  const row = record.samples[index], frame = record.poses.frames[index];
  return {profile: height, time_s: frame.time_s, phase: phaseName(), recorded_phase: row[0], carriage_m: row[3],
    pallet_bottom_m: row[4], speed_mps: row[2], target_mps: row[5], reason: row[6], steer_reason: row[7],
    terminal_s: record.events.dock, frame_count: record.samples.length, index, events: {...record.events},
    producer: record.producer, drive_source: row[6] === 'SETTLE' ? 'host-startup-hold' : record.mission.producer,
    run_id: record.mission.run_id, playing, camera: scene.camera};
}
function render() {
  if (!record) return;
  const data = state(), [heading, copy] = descriptions[data.phase];
  scene.draw(record.poses.frames[index]);
  const starting = data.drive_source === 'host-startup-hold';
  element('phase').textContent = heading;
  element('phase-copy').textContent = starting
    ? `The host holds zero drive while the first speed replies wait out the ${Math.round(1000*record.mission.drive_command_delay_s)} ms actuation delay.`
    : copy;
  element('clearance').textContent = Math.round(data.pallet_bottom_m * 1000).toFixed(0);
  element('carriage').textContent = Math.round(data.carriage_m * 1000).toFixed(0);
  element('speed').textContent = data.speed_mps.toFixed(2);
  element('reason').textContent = data.reason;
  element('target').textContent = `Target ${data.target_mps.toFixed(2)} m/s`;
  element('drive').textContent = starting ? 'Host startup drive hold' : record.producer + ' drive';
  element('time').textContent = `${data.time_s.toFixed(2)} / ${data.terminal_s.toFixed(2)} s`;
  element('scrub').value = index; element('scrub').setAttribute('aria-valuetext', `${data.time_s.toFixed(2)} simulation seconds`);
  element('play').textContent = playing ? 'Pause' : poster ? 'Play mission' : index === data.frame_count - 1 ? 'Replay' : 'Play';
  const activeMarker = data.phase === 'approach' ? 'turn' : data.phase;
  for (const button of document.querySelectorAll('[data-event]')) {
    if (button.dataset.event === activeMarker) button.setAttribute('aria-current', 'step');
    else button.removeAttribute('aria-current');
  }
}
function setTime(seconds) {
  const frames = record.poses.frames;
  const delta = record.poses.sample_step_s;
  index = Math.min(frames.length - 1, Math.max(0, Math.floor((seconds - frames[0].time_s)/delta + 1e-7)));
}
function pause() { playing = false; cancelAnimationFrame(request); render(); }
function seek(seconds) {
  if (!Number.isFinite(seconds)) throw Error('Choose a finite simulation time.');
  playing = poster = false; cancelAnimationFrame(request); setTime(seconds); render(); return state();
}
function jump(event) {
  if (!Object.hasOwn(record.events, event)) throw Error('Unknown phase marker.');
  return seek(record.events[event]);
}
function animate(now) {
  if (!playing) return;
  const previous = index;
  setTime(startSim + (now - startClock)/1000);
  if (index === record.samples.length - 1) playing = false;
  if (index !== previous || !playing) render();
  if (playing) request = requestAnimationFrame(animate);
}
function play() {
  if (playing) return;
  if (poster || index === record.samples.length - 1) index = 0;
  poster = false; playing = true; startClock = performance.now(); startSim = record.poses.frames[index].time_s;
  render(); request = requestAnimationFrame(animate);
}
function camera(view) {
  const modes = {follow: [-64, 21], detail: [-90, 8], route: [-57, 50]};
  if (!Object.hasOwn(modes, view)) throw Error('Choose a recorded-scene camera.');
  scene.camera = view; [scene.azimuth, scene.elevation] = modes[view];
  for (const b of document.querySelectorAll('[data-camera]')) b.setAttribute('aria-pressed', String(b.dataset.camera === view));
  render();
}
function select(profile) {
  if (!Object.hasOwn(records, profile)) throw Error('Unknown carriage target.');
  cancelAnimationFrame(request); playing = false; poster = true;
  height = profile; record = records[profile];
  scene.model(record, record.poses);
  element('scrub').max = record.samples.length - 1;
  setTime(record.events.carry);
  for (const b of document.querySelectorAll('[data-profile]')) b.setAttribute('aria-pressed', String(b.dataset.profile === height));
  element('scope').textContent = `${record.mission.engine} simulated a 30 kg box secured to a 3 kg pallet. ` +
    `The ${record.mission.loaded_parameters.mass_kg} kg loaded machine used finite wheel torque and a host-controlled lift. ` +
    `${record.producer} supplied drive and steering decisions. ` +
    `Positions are measured every ${Math.round(record.poses.sample_step_s * 1000)} ms of simulation time. This run models a level floor and one left turn.`;
  element('run-id').textContent = `${record.mission.run_id} · ${record.source_dir}`;
  if (downloadUrl) URL.revokeObjectURL(downloadUrl);
  const payload = {mission: record.mission, native: record.native, source_dir: record.source_dir, hashes: record.hashes};
  downloadUrl = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)+'\n'], {type:'application/json'}));
  element('download').href = downloadUrl; element('download').download = `LoadWise-Forklift-${height}-record.json`;
  render(); return state();
}

for (const b of document.querySelectorAll('[data-profile]')) b.addEventListener('click', () => select(b.dataset.profile));
for (const b of document.querySelectorAll('[data-camera]')) b.addEventListener('click', () => camera(b.dataset.camera));
for (const b of document.querySelectorAll('[data-event]')) b.addEventListener('click', () => jump(b.dataset.event));
element('play').addEventListener('click', () => playing ? pause() : play());
element('scrub').addEventListener('input', e => seek(record.poses.frames[Number(e.target.value)].time_s));
new ResizeObserver(render).observe(element('scene'));
ready = (async () => {
  const bytes = Uint8Array.from(atob(element('fork-data').textContent), c => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
  records = await new Response(stream).json();
  select('high'); camera('follow'); return true;
})().catch(error => { element('error').textContent = `Replay unavailable: ${error.message}`; throw error; });
window.forkReplay = {ready, state, select, seek, jump, camera, play, pause};
