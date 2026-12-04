(() => {
  "use strict";
  const replay = new URL("Packing-Fleet.html", location.href);
  let dialog, video, play, status, fullLink, opener, trial, source, loading;
  let chapter = "cable";
  const element = id => dialog.querySelector("#" + id);
  const label = {cable: "Cable cover", ramp: "Service ramp"};

  function build() {
    dialog = document.createElement("dialog");
    dialog.id = "packingFloorCamera";
    dialog.setAttribute("aria-labelledby", "floorCameraTitle");
    dialog.innerHTML = `
      <header><div><small>Packing D · North aisle</small><h2 id="floorCameraTitle">Floor camera</h2></div>
        <button id="floorCameraClose" type="button" aria-label="Close floor camera" autofocus>Close</button></header>
      <div class="pfc-screen"><video id="floorCameraFilm" muted playsinline preload="none" aria-label="Recorded camera of a loaded carrier crossing the packing floor"></video>
        <p id="floorCameraStatus" role="status"></p></div>
      <div class="pfc-content"><div class="pfc-controls" role="group" aria-label="Camera playback">
        <button id="floorCameraPlay" type="button" disabled>Play</button>
        <button id="floorChapterCable" type="button">Cable cover</button>
        <button id="floorChapterRamp" type="button">Service ramp</button></div>
      <div class="pfc-caption"><span id="floorCameraSubject">Recorded simulation</span><span id="floorCameraEvent"></span></div>
      <dl><div><dt>Camera frame</dt><dd id="floorCameraTime"></dd></div>
        <div><dt>Body rise</dt><dd id="floorCameraRise"></dd></div>
        <div><dt>QNX approved</dt><dd id="floorCameraApproved"></dd></div>
        <div><dt>Measured speed</dt><dd id="floorCameraMeasured"></dd></div></dl>
      <a id="floorCameraFull" target="_blank" rel="noopener">Open full replay ↗</a></div>`;
    document.body.append(dialog);
    video = element("floorCameraFilm");
    status = element("floorCameraStatus");
    play = element("floorCameraPlay");
    fullLink = element("floorCameraFull");
    element("floorCameraClose").onclick = () => dialog.close();
    element("floorChapterCable").onclick = () => select("cable");
    element("floorChapterRamp").onclick = () => select("ramp");
    dialog.addEventListener("keydown", event => {
      if (event.key === "Escape") event.stopPropagation();
    });
    dialog.addEventListener("close", () => {
      if (dialog.open) return;
      video.pause();
      if (opener?.isConnected) opener.focus({preventScroll: true});
    });
    play.onclick = () => {
      if (!video.paused) { video.pause(); return; }
      if (video.ended) seek();
      video.play().catch(error => {
        if (error.name !== "AbortError") message("Playback unavailable. Open the full replay below.");
      });
    };
    video.onplay = () => { play.textContent = "Pause"; };
    video.onpause = () => { play.textContent = "Play"; };
    video.onloadedmetadata = seek;
    video.onseeked = () => {
      if (!video.seeking && trial) {
        showFrame(video.currentTime);
        message("");
        play.disabled = false;
      }
    };
    video.onerror = () => {
      play.disabled = true;
      message("This browser could not play the recorded camera. Open the full replay below.");
    };
    if (video.requestVideoFrameCallback) {
      const update = (_, frame) => {
        if (dialog.open && !video.seeking) showFrame(frame.mediaTime);
        video.requestVideoFrameCallback(update);
      };
      video.requestVideoFrameCallback(update);
    } else video.ontimeupdate = () => {
      if (dialog.open && !video.seeking) showFrame(video.currentTime);
    };
  }

  function message(text) {
    status.textContent = text;
    status.hidden = !text;
  }

  function showFrame(seconds) {
    if (!trial) return;
    const {fps, samples} = trial.movie;
    const frame = Math.min(samples.length - 1, Math.floor(seconds * fps + 0.00001));
    const [time, tick, command, , approved, speed, , poses] = trial.samples[samples[frame]];
    const rise = (poses[0][3] - trial.samples[0][7][0][3]) * 1000;
    element("floorCameraTime").textContent = time.toFixed(2) + " s";
    element("floorCameraRise").textContent = (Math.abs(rise) < 0.05 ? "0.0" : rise.toFixed(1)) + " mm";
    element("floorCameraApproved").textContent = trial.commands[command] ? approved.toFixed(3) + " m/s" : "—";
    element("floorCameraMeasured").textContent = speed.toFixed(3) + " m/s";
    dialog.dataset.tick = tick;
    dialog.dataset.frame = frame;
  }

  function seek() {
    if (!trial || !video.readyState || !dialog.open) return;
    const event = trial[chapter + "_index"];
    const frame = trial.movie.samples.findLastIndex(index => index <= event);
    const seconds = frame / trial.movie.fps;
    element("floorCameraEvent").textContent = label[chapter] + " entry · " + trial.samples[event][0].toFixed(2) + " s";
    video.pause();
    if (video.currentTime !== seconds || video.readyState < 2) video.currentTime = seconds;
    else video.onseeked();
  }

  async function load() {
    const response = await fetch(replay, {mode: "same-origin"});
    if (!response.ok) throw new Error("Replay request failed");
    const doc = new DOMParser().parseFromString(await response.text(), "text/html");
    const data = JSON.parse(doc.getElementById("trialData").textContent);
    if (data.schema !== "loadwise-packing-review/1" || !data.movie?.samples?.length ||
        !data.samples[data.cable_index] || !data.samples[data.ramp_index]) throw new Error("Invalid packing recording");
    const film = atob(doc.getElementById("filmData").textContent.trim());
    const bytes = Uint8Array.from(film, ch => ch.charCodeAt(0));
    if (window.crypto?.subtle) {
      const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
      const hash = Array.from(digest, byte => byte.toString(16).padStart(2, "0")).join("");
      if (hash !== data.movie.sha256) throw new Error("Camera digest mismatch");
    }
    source = URL.createObjectURL(new Blob([bytes], {type: "video/mp4"}));
    trial = data;
    dialog.dataset.runId = trial.run_id;
    element("floorCameraSubject").textContent = "Recorded simulation · " + trial.payload_kg + " kg · Orange case";
  }

  async function select(name) {
    chapter = name;
    fullLink.href = replay.href + "#" + name;
    element("floorChapterCable").setAttribute("aria-pressed", String(name === "cable"));
    element("floorChapterRamp").setAttribute("aria-pressed", String(name === "ramp"));
    if (source && video.hasAttribute("src") && !video.error) { seek(); return; }
    message("Loading the recorded camera…");
    play.disabled = true;
    try {
      if (!source) {
        if (!loading) loading = load().finally(() => { loading = null; });
        await loading;
      }
      if (dialog.open && (!video.hasAttribute("src") || video.error)) {
        video.preload = "auto";
        video.src = source;
      }
    } catch {
      message("Camera unavailable. Try the chapter again or open the full replay below.");
    }
  }

  window.openPackingFloorCamera = (eventName, trigger) => {
    if (!dialog) build();
    if (!dialog.open) {
      opener = trigger || document.activeElement;
      dialog.showModal();
    }
    select(eventName === "ramp" || eventName === "#ramp" ? "ramp" : "cable");
  };
})();
