/* Production B operator practice. Timing, decisions and case travel come from two archived trials. */
(() => {
  "use strict";
  const names = {WAIT:"Docking", TRANSFER:"Pushing", SETTLE:"Securing", CONVEY:"Conveying", COMPLETE:"Received"};
  function create(record) {
    const {equipment, trial} = record;
    if (equipment.id !== "sorter_b" || !trial.clear.samples.length || !trial.occupied.samples.length)
      throw new Error("Production B requires its registered station and both recordings.");
    let queue = [], active = null, output = null, completed = 0, clock = 0, sampleIndex = 0, held = false, serial = 0;
    const used = new Set(), limit = 4;
    function start() {
      if (active || output || held || !queue.length) return;
      active = queue.shift();
      clock = 0;
      sampleIndex = 0;
    }
    function enqueue(job) {
      if (queue.length >= limit) return false;
      if (job === undefined) {
        let id;
        do { id = "B-" + String(++serial).padStart(3, "0"); } while (used.has(id));
        job = {id, mass_kg:trial.clear.mass_kg};
      }
      if (!job || typeof job.id !== "string" || !job.id.trim() || used.has(job.id)
          || job.mass_kg !== trial.clear.mass_kg) return false;
      used.add(job.id);
      queue.push({id:job.id, mass_kg:job.mass_kg});
      start();
      return true;
    }
    function advance(seconds) {
      if (!active || held || !Number.isFinite(seconds) || seconds <= 0) return;
      clock = Math.min(clock + seconds, trial.clear.complete_s);
      if (trial.clear.complete_s - clock < 1e-9) clock = trial.clear.complete_s;
      const rows = trial.clear.samples;
      while (sampleIndex + 1 < rows.length && rows[sampleIndex + 1][0] <= clock + 1e-9) sampleIndex++;
      if (clock >= trial.clear.complete_s) {
        output = active;
        active = null;
        completed++;
      }
    }
    function release() {
      if (!output || held) return false;
      output = null;
      clock = 0;
      sampleIndex = 0;
      start();
      return true;
    }
    function snapshot() {
      const blocked = Boolean(output && queue.length);
      const sampleSource = blocked ? trial.occupied : trial.clear;
      const row = blocked ? sampleSource.samples[0] : sampleSource.samples[sampleIndex];
      const [phase, reason, pusher, belt, contact, retained] = sampleSource.states[row[3]];
      const observed = Boolean(active || output);
      return {equipment:equipment.id, phase:held ? "Held" : blocked ? "Outfeed occupied" :
        active ? names[phase] : output ? "Ready to collect" : "Ready",
        held, blocked, queued:queue.map(x => x.id), capacity:limit, active:active?.id ?? null,
        receiver:output?.id ?? null, completed, elapsed_s:clock, remaining_s:active ? Math.max(0, trial.clear.complete_s-clock) : 0,
        sample:observed ? {run_id:sampleSource.run_id, seq:row[1], t:row[0], travel_mm:row[2],
          phase, reason, pusher, belt, contact, retained} : null};
    }
    return {enqueue, advance, release, snapshot, hold(){held=true;}, resume(){held=false;start();}};
  }

  function mount(container, record) {
    const machine = create(record);
    const root = document.createElement("section");
    root.className = "factoryConveyor";
    root.setAttribute("aria-label","Production B conveyor controls");
    root.innerHTML = `<header><div><p>Production B · Browser line control</p><h3>Roller infeed</h3></div><strong data-status role="status">Ready</strong></header>
      <div class="conveyorTrack" role="img" aria-label="Schematic of the pusher, powered rollers and outfeed">
        <div class="conveyorRail"></div><span class="conveyorCase" hidden></span><span class="conveyorNext" hidden></span>
      </div>
      <div class="conveyorSections" role="group" aria-label="Inspect a section">
        <button type="button" data-section="pusher">Pusher</button><button type="button" data-section="belt">Roller bed</button><button type="button" data-section="outfeed">Outfeed</button>
      </div><p data-detail></p>
      <dl><div><dt>Moving case</dt><dd data-active></dd></div><div><dt>Outfeed</dt><dd data-receiver></dd></div><div><dt>Delivered</dt><dd data-completed></dd></div></dl>
      <p data-queue></p><div class="conveyorActions">
        <button type="button" data-action="queue"></button><button type="button" data-action="hold">Hold line</button>
        <button type="button" data-action="release">Collect case</button></div>
      <details><summary>Recorded QNX cycle</summary><p>Operator controls replay the registered cycle. The host applied belt traction when the QNX guest granted outfeed.</p><p data-source></p><a data-study target="_blank" rel="noopener">Open station experiment</a></details>`;
    container.append(root);
    const get = s => root.querySelector(s);
    const elements = Object.fromEntries(["status","detail","active","receiver","completed","queue","source"].map(k => [k,get("[data-"+k+"]")]));
    const sections = [...root.querySelectorAll("[data-section]")], actions = Object.fromEntries(
      [...root.querySelectorAll("[data-action]")].map(b=>[b.dataset.action,b]));
    const cargo = get(".conveyorCase"), nextCase = get(".conveyorNext");
    const finalTravel = record.trial.clear.samples.at(-1)[2];
    let selected = "pusher", previous = "", disposed = false;
    get("[data-study]").href=record.equipment.href;
    actions.queue.textContent="Queue "+record.trial.clear.mass_kg+" kg case";
    function render() {
      if(disposed)return;
      const s=machine.snapshot(), sample=s.sample;
      const signature=[selected,s.phase,s.held,s.queued.join("|"),s.active,s.receiver,s.completed,sample?.seq,Math.ceil(s.remaining_s)].join("/");
      if(signature===previous)return;
      previous=signature;
      if(elements.status.textContent!==s.phase)elements.status.textContent=s.phase;
      root.dataset.held=String(s.held || s.blocked);
      const progress=s.receiver?1:sample?Math.min(1,Math.max(0,sample.travel_mm/finalTravel)):0;
      cargo.hidden=!(s.active || s.receiver);cargo.style.left=(7+85*progress)+"%";
      nextCase.hidden=!s.blocked;
      for(const b of sections)b.setAttribute("aria-pressed",String(b.dataset.section===selected));
      if(selected==="pusher"){
        let detail="Pusher waiting for a docked case and an available receiver.";
        if(s.held)detail="Pusher replay paused.";
        else if(s.blocked)detail="Outfeed occupied. QNX withheld the pusher permit.";
        else if(sample?.pusher)detail="Recorded QNX pusher permit is active.";
        else if(sample?.phase==="SETTLE")detail="Transfer permit released. The station checks retention and pusher clearance.";
        else if(sample?.phase==="CONVEY" || s.receiver)detail="Pusher clear. The case rests on the receiving bed.";
        elements.detail.textContent=detail;
      }else if(selected==="belt"){
        let detail="Belt waits for case retention and pusher clearance.";
        if(s.held)detail="Belt replay paused.";
        else if(s.blocked)detail="Outfeed occupied. QNX withheld the belt permit.";
        else if(s.receiver)detail="Transfer complete. The belt stopped at the receiver.";
        else if(sample?.belt)detail="Outfeed granted. The receiver supports the case.";
        elements.detail.textContent=detail;
      }else{
        elements.detail.textContent=s.receiver?"Collect "+s.receiver+" to free the receiver for the next case.":"Downstream receiving position is clear.";
      }
      elements.active.textContent=s.active? s.active+" · "+Math.ceil(s.remaining_s)+" s" : "None";
      elements.receiver.textContent=s.receiver ?? "Clear";
      elements.completed.textContent=String(s.completed);
      elements.queue.textContent=s.queued.length?"Waiting · "+s.queued.join(", "):"Queue empty";
      actions.queue.disabled=s.queued.length>=s.capacity;
      actions.hold.textContent=s.held?"Resume line":"Hold line";
      actions.release.disabled=!s.receiver || s.held;
      elements.source.textContent=sample?(s.blocked?"Occupied-lane recording":"Clear-lane recording")+" · "+sample.run_id+" · sample "+
        sample.seq+" · "+sample.t.toFixed(2)+" s · "+sample.reason:"Select a case to replay the clear-lane handoff.";
    }
    function perform(method,...args) {
      if(disposed)return false;
      const result=machine[method](...args);
      render();
      return result;
    }
    root.addEventListener("click",event=>{
      const button=event.target.closest("button");if(!button || button.disabled)return;
      if(button.dataset.section){selected=button.dataset.section;render();return;}
      if(button===actions.queue)perform("enqueue");
      else if(button===actions.release)perform("release");
      else if(button===actions.hold)perform(machine.snapshot().held?"resume":"hold");
    });
    render();
    return {enqueue:job=>perform("enqueue",job),advance:dt=>perform("advance",dt),hold:()=>perform("hold"),
      resume:()=>perform("resume"),release:()=>perform("release"),snapshot:machine.snapshot,
      destroy(){disposed=true;root.remove();}};
  }
  window.LoadWiseConveyor=Object.freeze({create,mount});
})();
