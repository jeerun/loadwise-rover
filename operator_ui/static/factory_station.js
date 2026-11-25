/* Receiving-station playback. Every actuator label follows the same solver sample as the scene. */
function stationDesk(records) {
  const panel = document.getElementById("shelftransfer");
  if (!panel || !records?.length) return;
  const byId = id => document.getElementById(id);
  const canvas = byId("handoffMap"), source = byId("handoffCase");
  const level = byId("handoffLevel"), condition = byId("handoffCondition");
  const timeline = byId("handoffTime"), play = byId("handoffPlay"), camera = byId("handoffCamera");
  const beltDecision = byId("beltDecision");
  const titles = {
    low: "A · shelf at 260 mm", raised: "A · shelf at 680 mm",
    misaligned: "A · shelf height mismatch", conveyor: "B · outgoing conveyor", occupied: "B · occupied line"
  };
  const reasons = {
    DOCK_SETTLING: "Checking the stopped carrier", DRIVE_RECEIVER: "Push onto the receiver",
    VERIFY_RETENTION: "Verify retained contact", WITHDRAW_PUSHER: "Wait for the pusher to clear",
    OUTFEED_DRIVE: "Run the outgoing conveyor", OUTBOUND_RECEIVED: "Downstream arrival confirmed",
    SHELF_RETAINED: "Shelf retention confirmed", DECK_HEIGHT: "Hold · shelf height mismatch",
    SHELF_OCCUPIED: "Hold · receiving line occupied", OUTFEED_OCCUPIED: "Hold · outgoing line occupied"
  };
  const catalog = new Map(records.map(record => [record.key,record]));
  const buttons = [...panel.querySelectorAll("[data-handoff-dest]")];
  let current, index = 0, position = 0, running = false, lastPaint = 0;
  let animation = 0, visible = false, scene, loading, sceneError = "";
  let savedLevel = "low";
  let beltDecisionIndex = -1;

  function selectRecord(key, scroll = false) {
    const next = catalog.get(key);
    if (!next) return false;
    stopPlayback();
    current = next;
    index = 0;
    position = 0;
    const belt = current.station === "cell-b", blocked = !current.complete;
    beltDecisionIndex = belt ? current.samples.findIndex(([,phase,reason,pusher,beltSpeed]) => blocked
      ? (reason === "SHELF_OCCUPIED" || reason === "OUTFEED_OCCUPIED") && pusher === 0 && beltSpeed === 0
      : phase === "CONVEY" && reason === "OUTFEED_DRIVE" && beltSpeed > 0) : -1;
    beltDecision.hidden = beltDecisionIndex < 0;
    beltDecision.textContent = blocked ? "Inspect occupied-line refusal" : "Inspect first belt command";
    source.value = key;
    buttons.forEach(button => button.setAttribute("aria-pressed", String((button.dataset.handoffDest === "conveyor") === belt)));
    if (level) {
      level.value = current.profile === "raised_centered" ? "high" : "low";
      level.querySelector('[value="high"]').disabled = belt || blocked;
      level.disabled = belt || blocked;
      if (!belt && !blocked) savedLevel = level.value;
    }
    if (condition) condition.value = blocked ? "fault" : "clear";
    timeline.max = String(current.samples.at(-1)[0]);
    timeline.value = "0";
    const summary = {
      low: "The stopped carrier transferred its 30 kg case to the low shelf.",
      raised: "The same 30 kg case transferred to the raised shelf.",
      conveyor: "The pusher fed the case onto the line. The belt waited for the pusher to withdraw.",
      misaligned: "The shelf was 90 mm above the deck. QNX withheld the pusher command throughout.",
      occupied: "A second crate occupied the line. QNX held both drives at zero throughout."
    };
    byId("handoffResult").textContent = summary[key];
    panel.dataset.run = current.run_id;
    panel.dataset.key = key;
    panel.dataset.station = current.station;
    const heading = panel.querySelector(".sheetHead .eyebrow");
    if (heading) heading.textContent = belt ? "Receiving B / Outgoing conveyor" : "Receiving A / Storage shelf";
    if (scroll) panel.scrollIntoView({block:"start"});
    redraw();
    return true;
  }

  function keyFor(destination, setting, height) {
    if (destination === "conveyor") return setting === "fault" ? "occupied" : "conveyor";
    return setting === "fault" ? "misaligned" : (height === "high" ? "raised" : "low");
  }

  function stopPlayback() {
    running = false;
    lastPaint = 0;
    cancelAnimationFrame(animation);
    play.textContent = "▶ Play";
    play.setAttribute("aria-pressed","false");
    panel.dataset.playing = "false";
  }

  function project() {
    if (!visible || !current || sceneError) return;
    if (scene) {
      scene([{run:current,index}],camera.value,false);
      canvas.dataset.run = current.run_id;
      canvas.dataset.seq = String(current.samples[index][8]);
      canvas.dataset.camera = camera.value;
      return;
    }
    if (loading) return;
    loading = Promise.all([assets(),bytes("stationMesh").then(JSON.parse)]).then(([carrier,release]) => {
      if (release.model_sha256 !== data.model_sha256 || release.schema !== "loadwise-released-case-mesh/1")
        throw Error("The station and vehicle assets identify different models.");
      const asset = {...carrier,release,geometry:{...carrier.geometry,...release.geometry}};
      scene = recordedScene(canvas,asset,{});
      project();
    }).catch(error => {
      sceneError = "3D view unavailable. Measurements and replay controls remain available.";
      canvas.dataset.error = error.message;
      byId("handoffStamp").textContent = sceneError;
    });
  }

  function redraw() {
    const s = current.samples[index], [t,phase,reason,pusher,belt,contact,retreat,progress,seq] = s;
    timeline.value = String(t);
    timeline.setAttribute("aria-valuetext",t.toFixed(2)+" seconds, "+(reasons[reason] || reason));
    byId("handoffStamp").textContent = sceneError || ("Recorded · "+t.toFixed(2)+" / "+current.samples.at(-1)[0].toFixed(2)+" s");
    byId("handoffPhase").textContent = reasons[reason] || reason;
    byId("handoffTarget").textContent = pusher.toFixed(2)+" m/s";
    byId("beltTarget").textContent = belt.toFixed(2)+" m/s";
    byId("handoffContact").textContent = contact ? "Contact measured" : "No contact";
    byId("handoffRetreat").textContent = Math.max(0,retreat).toFixed(3)+" m";
    const next = byId("handoffNext");
    if (next) {
      next.dataset.source = current.run_id;
      next.textContent = phase === "COMPLETE"
        ? (current.station === "cell-b" ? "Case available for downstream pickup." : "Case stored on the receiving shelf.")
        : (!current.complete ? "Station inhibited. Case remains on the carrier." : "Awaiting confirmed transfer.");
    }
    byId("handoffProof").textContent = JSON.stringify({
      mode:"RECORDED REPLAY", station:current.station, run_id:current.run_id, arrival_run_id:current.arrival,
      native_decision:reason, source_seq:seq, simulation_time_s:t, measured_case_travel_m:progress,
      pusher_command_mps:pusher, belt_command_mps:belt,
      recorded_receiver_contacts:current.contacts, qnx_elf_sha256:current.binary, receipt_sha256:current.receipt_sha256,
      source:current.source
    },null,2);
    panel.dataset.seq = String(seq);
    panel.dataset.phase = phase;
    panel.dataset.received = String(current.complete && phase === "COMPLETE");
    project();
    panel.dispatchEvent(new CustomEvent("factory:handoff",{bubbles:true,detail:{
      key:current.key,run_id:current.run_id,index,time_s:t,phase,complete:phase==="COMPLETE",
      station:current.station,playing:running
    }}));
  }

  function seek(t) {
    position = Math.max(0,Math.min(current.samples.at(-1)[0],t));
    index = idx(current,position);
    redraw();
  }

  function step(now) {
    if (!running) return;
    const dt = lastPaint ? Math.max(0,(now-lastPaint)/1000) : 0;
    lastPaint = now;
    const end = current.samples.at(-1)[0];
    if (position+dt >= end) {
      stopPlayback();
      seek(end);
    } else {
      seek(position+dt);
      animation = requestAnimationFrame(step);
    }
  }

  function showBeltDecision() {
    if (beltDecisionIndex < 0) return;
    // A playing film can also drive this timeline. Leave just one clock active.
    byId("stationMovie").pause();
    byId("stationCamera").open = false;
    stopPlayback();
    seek(current.samples[beltDecisionIndex][0]);
  }

  function openConveyorLink() {
    if (location.hash !== "#conveyor") return;
    selectRecord("conveyor");
    showBeltDecision();
    const focusReading = () => {
      if (location.hash !== "#conveyor") return;
      panel.scrollIntoView({block:"start"});
      beltDecision.focus({preventScroll:true});
    };
    const dialog = document.querySelector("dialog[open]");
    if (dialog) dialog.addEventListener("close",focusReading,{once:true});
    else requestAnimationFrame(focusReading);
  }

  source.replaceChildren(...records.map(record => new Option(titles[record.key],record.key)));
  source.onchange = () => selectRecord(source.value);
  buttons.forEach(button => button.onclick = () => selectRecord(keyFor(button.dataset.handoffDest,condition?.value,savedLevel)));
  if (level) level.onchange = () => selectRecord(keyFor("shelf",condition?.value,level.value));
  if (condition) condition.onchange = () => selectRecord(keyFor(current.station === "cell-b" ? "conveyor" : "shelf",condition.value,savedLevel));
  timeline.oninput = () => {stopPlayback();seek(Number(timeline.value));};
  camera.onchange = project;
  beltDecision.onclick = showBeltDecision;
  play.onclick = () => {
    if (running) {stopPlayback();redraw();return;}
    if (index === current.samples.length-1) seek(0);
    running = true;
    play.textContent = "Ⅱ Pause";
    play.setAttribute("aria-pressed","true");
    panel.dataset.playing = "true";
    animation = requestAnimationFrame(step);
  };
  new ResizeObserver(project).observe(canvas.parentElement);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible) project(); else if (running) {stopPlayback();redraw();}
  },{rootMargin:"120px"}).observe(canvas);
  document.addEventListener("visibilitychange",() => {if (document.hidden && running) {stopPlayback();redraw();}});
  window.factoryHandoffSelect = selectRecord;
  selectRecord("low");
  window.addEventListener("hashchange",openConveyorLink);
  // A second click on the current fragment does not dispatch hashchange.
  document.addEventListener("click",event=>{
    if (location.hash === "#conveyor" && event.target.closest?.('a[href="#conveyor"]')
        && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) openConveyorLink();
  });
  openConveyorLink();
}
